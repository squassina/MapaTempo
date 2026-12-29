# Publicar em uma VM gratuita

Este guia leva o MapaTempo, com os dados que você já carregou, para uma VM gratuita da Oracle Cloud com Docker e HTTPS.

**Ainda não testado em ARM.** A restauração e a subida foram ensaiadas em x86, com a mesma imagem do banco e sem o PuppyGraph. A imagem do PuppyGraph tem versão ARM, mas nunca rodou neste projeto. Se ela falhar, o mapa e as séries funcionam, e as telas Grafo e Perguntar não.

## Antes de começar

**Por que a Oracle**: o PuppyGraph precisa de uns 5 GB de memória. A VM ARM gratuita da Oracle tem 2 OCPUs, 12 GB de RAM e até 200 GB de disco, sem prazo ([limites](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm), conferidos em 2026-12-29). As VMs gratuitas de 1 GB não servem.

Confira dois termos de uso:

- **PuppyGraph**: a versão gratuita é para avaliação, testes e "other non-production or non-commercial purposes" ([MSA, seção 16](https://www.puppygraph.com/msa)). Um site público e não comercial parece caber, mas o texto é ambíguo. Peça a confirmação deles por escrito.
- **Open-Meteo**: o plano gratuito aceita sites sem assinatura nem anúncios ([termos](https://open-meteo.com/en/terms)). Se um dia você cobrar ou anunciar, precisa do plano pago.

## 1. Criar a VM

1. Crie a conta em <https://www.oracle.com/cloud/free/>. Escolha a região com cuidado: **ela não muda depois**, e a VM gratuita só existe nela. Prefira uma no Brasil, porque o INMET pode recusar acessos de fora.
2. Em **Compute > Instances > Create instance**:
   - imagem: Ubuntu 24.04 para ARM (aarch64);
   - shape: `VM.Standard.A1.Flex`, com 2 OCPUs e 12 GB;
   - boot volume: 100 GB;
   - rede: com IP público;
   - SSH: envie a sua chave pública.
3. Se aparecer `out of host capacity`, a região está sem vaga. Tente outro availability domain ou mais tarde.
4. Na rede da VM (**Virtual Cloud Network > Security List**), acrescente duas regras de entrada: origem `0.0.0.0/0`, TCP, portas `80` e `443`. Não abra nenhuma outra.

Anote o IP público. Abaixo, ele aparece como `IP_DA_VM`.

## 2. Apontar um endereço

Com domínio próprio, use um subdomínio, como `mapatempo.exemplo.ia.br`, e deixe o principal livre. No painel de DNS do domínio (no Registro.br, a edição da zona DNS), crie:

| Tipo | Nome | Valor |
|---|---|---|
| `A` | `mapatempo` | `IP_DA_VM` |

Sem domínio próprio, crie um subdomínio gratuito em <https://www.duckdns.org> e informe o `IP_DA_VM`.

Confira antes de seguir, porque o certificado HTTPS depende disso:

```bash
getent hosts SEU_ENDERECO      # deve mostrar o IP_DA_VM
```

## 3. Preparar a VM

```bash
ssh ubuntu@IP_DA_VM
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker ubuntu
exit
```

Entre de novo, para o grupo valer, e baixe o projeto:

```bash
ssh ubuntu@IP_DA_VM
git clone https://github.com/squassina/MapaTempo.git
cd MapaTempo
cp .env.example .env
chmod 600 .env
for v in DB_OWNER_PASSWORD DB_APP_PASSWORD DB_GRAPH_PASSWORD PUPPYGRAPH_PASSWORD; do
  sed -i "s/^$v=.*/$v=$(openssl rand -hex 16)/" .env
done
nano .env
```

No `.env`, ajuste as linhas abaixo. Não copie o `.env` da sua máquina.

```bash
DOMAIN=SEU_ENDERECO
POSTGIS_IMAGE=imresamu/postgis:17-3.6
PUPPYGRAPH_MEMORY=6g
AI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
AI_MODEL=gemini-3.5-flash-lite
AI_API_KEY=
REQUIRE_AI_KEY=1
```

Mude também `COMPOSE_PROFILES` e acrescente `COMPOSE_FILE`, que não existe no arquivo. Assim, nenhum comando carrega por engano as opções de desenvolvimento:

```bash
COMPOSE_PROFILES=prod
COMPOSE_FILE=docker-compose.yml
```

O modelo acima é o que já passou na medição do projeto (SC-003). Meça qualquer outro antes de usar. Para publicar sem a tela Perguntar, deixe `AI_BASE_URL` vazio.

## 4. Levar os dados

Assim você não gasta de novo os dias de coleta do Open-Meteo. **Na sua máquina**, com o sistema no ar e nenhuma carga rodando:

```bash
infra/maintenance.sh ~/mapatempo-backup      # também apaga registros de acesso com mais de 180 dias
rsync -a --info=progress2 ~/mapatempo-backup/ ubuntu@IP_DA_VM:backup/
```

**Na VM**, dentro de `MapaTempo`:

```bash
docker compose build
docker compose up -d --wait db
docker compose run --rm tools alembic upgrade head
docker compose exec -T db dropdb -U mapatempo_owner --force mapatempo
docker compose exec -T db createdb -U mapatempo_owner mapatempo
docker compose exec -T db pg_restore -U mapatempo_owner -d mapatempo --exit-on-error < "$(ls -t ~/backup/mapatempo-*.dump | head -1)"
tar -C ~/backup/raw -cf - . | docker compose run --rm -T --no-deps api tar -C /data/raw -xf -
```

O `alembic` está aí só para criar os papéis do banco, que o backup não traz. **O `dropdb` apaga o banco da VM**: rode este bloco só nesta primeira vez ou para recuperar um backup, e sempre com o `ssh` na VM, nunca na sua máquina.

## 5. Colocar no ar

```bash
./quick-start.sh
```

Sem `--dev`: é isso que liga o Caddy e o HTTPS. Depois confira, **da sua máquina**:

```bash
curl https://SEU_ENDERECO/api/v1/health              # {"database":"ok","graph":"ok"}
curl https://SEU_ENDERECO/api/v1/ask/status          # "key_host" deve trazer o provedor, e não null
curl -m 5 http://IP_DA_VM:8000                       # deve falhar: a API não pode estar exposta
```

No navegador, abra o painel, um evento, o grafo e a tela Perguntar, com uma chave sua do [Google AI Studio](https://aistudio.google.com).

| Problema | O que olhar |
|---|---|
| Certificado não sai | `docker compose logs caddy`. Quase sempre é a porta 80 fechada na Security List ou o endereço apontando para outro IP |
| `"graph": "unavailable"` | `docker compose logs graph-schema puppygraph`. Depois, `docker compose run --rm tools python -m mapatempo.graph_schema` |
| `exec format error` | Falta `POSTGIS_IMAGE` no `.env` |

## 6. Manter

- **Dados**: rode `./update-data.sh` na VM uma vez por dia até completar o histórico do clima, e depois quando quiser atualizar. Pare de rodá-lo na sua máquina: os dois bancos passariam a divergir.
- **Backup**: rode `sudo install -d -o ubuntu /backups` e agende com `crontab -e`:

  ```cron
  0 3 * * * $HOME/MapaTempo/infra/maintenance.sh /backups >> $HOME/mapatempo-backup.log 2>&1
  ```

  Copie de vez em quando para fora da VM: `rsync -a ubuntu@IP_DA_VM:/backups/ ~/mapatempo-vm/`. A Oracle pode encerrar uma conta gratuita ou recolher uma VM ociosa, e esse é o único jeito de recuperar os dados.
- **Versão nova**: `git pull && ./quick-start.sh`. As migrações rodam sozinhas, então faça um backup antes.

## Cloudflare

O site já limita cada visitante, mas não resiste a um ataque de milhares de endereços. O plano gratuito do Cloudflare ajuda, e exige domínio próprio: o DuckDNS não serve. Antes de divulgar o site:

1. Passe o domínio para o Cloudflare, com o proxy ligado e SSL/TLS em **Full (strict)**.
2. Acrescente no início de `infra/Caddyfile`, com as faixas de <https://www.cloudflare.com/ips-v4>:

   ```caddyfile
   {
   	servers {
   		trusted_proxies static FAIXA_1 FAIXA_2 ...
   		client_ip_headers CF-Connecting-IP
   	}
   }
   ```

   Depois, `docker compose up -d --force-recreate caddy`. Sem isso, todos os visitantes dividem um só limite.
3. Na Security List, troque a origem `0.0.0.0/0` das portas 80 e 443 pelas mesmas faixas. Sem isso, dá para atacar a VM direto pelo IP.
4. O Cloudflare abre o HTTPS, então a chave de IA dos visitantes passa por ele. Mude o aviso da tela Perguntar antes de ligar.
