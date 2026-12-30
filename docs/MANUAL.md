# MapaTempo: manual de instalação e operação

Projeto pessoal e não comercial.

Dashboard público que relaciona clima, exposição e desastres registrados nos 645 municípios de São Paulo. Cada valor leva ao arquivo original da fonte. O sistema aponta possíveis associações e não afirma causa.

- Especificação, plano e contratos: [specs/001-inteligencia-climatica-sp](../specs/001-inteligencia-climatica-sp/)
- Princípios do projeto: [constituição](../.specify/memory/constitution.md)

## Requisitos

Docker com Compose, CPU com AVX2, 16 GB de RAM (o PuppyGraph pede 8 GB livres) e 20 GB de disco.

## Instalar

```bash
cp .env.example .env     # defina as quatro senhas; "openssl rand -hex 16" serve para cada uma
./full-load-start.sh --dev     # sobe o sistema e carrega os dados (a primeira coleta leva horas)
```

Sem `--dev`, os scripts usam só `docker-compose.yml` com o perfil `prod`, como em produção. Depois da primeira vez:

- `./quick-start.sh` sobe o sistema com os dados que já estão carregados.
- `./update-data.sh` atualiza o schema do grafo e todas as fontes.
- `./full-load-start.sh` faz os dois, nessa ordem.

Em desenvolvimento, use `--dev` sempre, nos três scripts. Se uma fonte falhar, `update-data.sh` continua com as outras e termina com erro; o log diz qual falhou.

Os scripts reconstroem as imagens que usam. Depois de atualizar o código, rode `./quick-start.sh` antes de `./update-data.sh`, que não troca a API no ar. A imagem `tools`, dos comandos manuais e dos testes, é reconstruída com `docker compose run --rm --build tools ...`.

Em desenvolvimento, abra `http://127.0.0.1:8000`. A porta só aceita conexões da própria máquina.

Um contêiner **recriado** do PuppyGraph volta sem schema. O serviço `graph-schema` o carrega a cada `docker compose up` completo, e até lá `/api/v1/health` mostra `"graph": "unavailable"`. Se continuar assim, veja `docker compose logs graph-schema` e repita `docker compose run --rm tools python -m mapatempo.graph_schema`. O schema sobrevive a um simples reinício.

## Carregar dados

```bash
docker compose run --rm api python -m mapatempo.ingest ibge     # sempre o primeiro
docker compose run --rm api python -m mapatempo.ingest sidra
docker compose run --rm api python -m mapatempo.ingest atlas
docker compose run --rm api python -m mapatempo.ingest inmet
docker compose run --rm api python -m mapatempo.ingest open_meteo
```

> `open_meteo` sem datas carrega o estado inteiro desde 2023, em parcelas de até 8.000 chamadas por dia. Cada execução continua de onde a anterior parou, e uma por dia completa o histórico em 9 a 13 dias. O projeto usa o plano gratuito do Open-Meteo, que é só para uso não comercial.

Para um teste pequeno: `open_meteo --from 2023-02-01 --to 2023-02-28 --municipality 3550704`.

A coleta é sob demanda, sem agendamento. Rode o comando de uma fonte quando quiser atualizá-la; a tela Fontes mostra quais estão desatualizadas. O INMET só publica avisos vigentes e futuros, então os dias sem coleta ficam sem cobertura, e a tela avisa.

## Idiomas

A interface existe em português, inglês e espanhol. Ela segue o idioma do navegador, e o seletor no topo troca e guarda a escolha. As traduções ficam em `frontend/src/messages.ts`, e a chave é o texto em português. Um texto da interface sem tradução não passa na checagem de tipos. Um texto da API sem tradução aparece em português: ao mudar um no backend ou no banco, atualize a chave.

Nomes de municípios, descrições dos registros, resultados das consultas da IA e erros técnicos aparecem como vieram.

## Dados puros e regras

O Atlas é copiado para o schema `raw` com as colunas e os valores da planilha. O que vira desastre, dano ou prejuízo é definido em SQL, em `app.atlas_item` e nas views da migração `0006_atlas_raw.py`. Para mudar uma regra, crie uma migração que altere o mapeamento ou a view e atualize as views materializadas. Não é preciso baixar o arquivo de novo.

O Open-Meteo também é guardado como veio, em `raw.open_meteo_daily`. As variáveis e os limites plausíveis ficam em `app.weather_variable`, e a abertura em dias, na migração `0007_open_meteo_raw.py`. Depois de mudar uma regra, refaça as observações com `docker compose exec db psql -U mapatempo_owner mapatempo -c "SELECT * FROM app.rebuild_weather()"`.

Do INMET, `raw.inmet_alert` guarda os avisos do país inteiro, e a migração `0008_inmet_raw.py` define o que vale para São Paulo. O comando equivalente é `SELECT app.rebuild_alerts()`.

Do SIDRA, `raw.sidra_cell` guarda cada célula com os símbolos do IBGE. O sentido das variáveis e dos símbolos fica em `app.sidra_variable` e `app.sidra_symbol`, na migração `0009_sidra_raw.py`. Depois de mudar uma regra, atualize as views materializadas `crop`, `municipal_indicator` e `agricultural_production`.

Só os nomes e as malhas do IBGE são gravados direto, em `app.territory`.

## Perguntar com IA

A tela **Perguntar** responde em português, inglês ou espanhol, conforme a pergunta, com consultas ao grafo. Escolha no `.env` um serviço de IA: um servidor seu, Claude, OpenAI ou Gemini.

| Serviço | `AI_BASE_URL` | `AI_MODEL` (exemplo) | Testado |
|---|---|---|---|
| Servidor próprio (llama.cpp) | `http://ENDERECO_DA_MAQUINA:8080/v1` | qualquer nome | sim |
| Claude | `https://api.anthropic.com/v1/` | `claude-opus-5-5` | não |
| OpenAI | `https://api.openai.com/v1` | `gpt-5.6` | não |
| Gemini | `https://generativelanguage.googleapis.com/v1beta/openai/` | `gemini-3.5-flash-lite` | sim |

Em desenvolvimento, preencha também `AI_API_KEY`. Em produção, essa chave é ignorada: cada visitante informa a própria na tela, e ela nunca é gravada. Para pagar o uso de todos, defina `REQUIRE_AI_KEY=0`. Depois, rode `docker compose up -d --wait api`. O `.env.example` traz os mesmos valores.

**Privacidade**: com um servidor seu, nenhum dado sai para outro provedor. Com Claude, OpenAI ou Gemini, as perguntas, as instruções e os dados consultados vão para essa empresa, que pode cobrar pelo uso. Confira os termos do plano antes de usar.

### Servidor próprio

Na máquina do modelo:

```bash
llama-server -m modelo.gguf --jinja -c 16384 -np 1 --host 0.0.0.0 --port 8080 --api-key UMA_CHAVE
```

O `--jinja` é obrigatório: sem ele, o llama.cpp recusa chamadas de ferramenta. Depois, no `.env` da aplicação:

```bash
AI_BASE_URL=http://ENDERECO_DA_MAQUINA:8080/v1     # na mesma máquina: http://host.docker.internal:8080/v1
AI_MODEL=nome-que-aparece-na-tela
AI_API_KEY=UMA_CHAVE
```

```bash
docker compose up -d --wait api
```

Em desenvolvimento, o serviço `llama` do `docker-compose.override.yml` roda o Qwen3-14B com GPU Vulkan (`/dev/dri`). Ligue-o no `.env` com `COMPOSE_PROFILES=llama`, `AI_BASE_URL=http://llama:8080/v1`, `AI_MODEL=local` e uma chave qualquer em `AI_API_KEY`. O modelo (~9 GB) é baixado na primeira vez; `LLAMA_MODELS_VOLUME` aponta para um volume que já tenha modelos.

### Antes de usar

- **Produção**: deixe `AI_BASE_URL` vazio até o modelo acertar pelo menos 8 das 10 perguntas do SC-003 (`specs/002-perguntar-ao-grafo/spec.md`). Ao trocar de modelo, meça de novo. Em desenvolvimento, `docker compose run --rm tools python -m tests.performance.accuracy` faz as perguntas e mostra o resultado conhecido ao lado de cada resposta, para você julgar.
- **Modelo**: use um com suporte a ferramentas. Um de 4B, só na CPU, acertou as consultas simples e levou de 5 a 7 minutos por pergunta. Com GPU e um modelo maior, espere respostas mais rápidas e mais acertos.
- **Rede**: o llama.cpp atende sem criptografia. Use-o em rede de confiança ou atrás de um proxy HTTPS, e sempre com `--api-key`.
- **OpenAI**: use um modelo que aceite ferramentas na API Chat Completions. Os da família GPT-6 exigem outra API e não funcionam aqui.
- **Limite de uso (HTTP 429)**: `AI_MODEL` aceita vários modelos do mesmo serviço, separados por vírgula, como `gemini-3.5-flash-lite,gemini-3.1-flash-lite`. Quando o limite de um acaba, o seguinte continua a pergunta, e a resposta mostra qual a escreveu. Se todos acabarem, a tela diz o que fazer. No plano gratuito do Gemini, o limite é por minuto, e cada pergunta usa vários pedidos. Meça cada modelo da lista antes de usá-lo em produção.
- **Serviço sobrecarregado (HTTP 503, ou 529, código próprio da API do Claude)**: o sistema espera e tenta de novo até 5 vezes, por cerca de 1 minuto.
- **Limites**: 6 consultas, 100 linhas cada, 10 minutos e uma pergunta por vez, ou 10 simultâneas quando cada visitante usa a própria chave.
- **Registro**: perguntas, consultas e respostas ficam em `app.ask_log` por 180 dias, com o usuário. `infra/maintenance.sh` apaga as antigas.

A resposta é sempre marcada como não verificada. Confira com as tabelas, que mostram os dados consultados, a fonte e o link para a origem.

## Consultar o grafo no PuppyGraph

Em desenvolvimento, a interface do PuppyGraph abre em `http://127.0.0.1:8081`, só nesta máquina. Entre com o usuário `puppygraph` e a senha `PUPPYGRAPH_PASSWORD` do `.env`. Em produção ela fica fechada e com a IA desligada.

- **Query**: consultas em openCypher.
- **Chat**: o chat do próprio PuppyGraph, com o mesmo servidor de IA do `.env` ou, com as variáveis `PUPPYGRAPH_AI_*`, com outro (exemplos em `.env.example`). Com um provedor externo, perguntas e amostras dos dados vão para ele. Depois de mudar, rode `docker compose up -d --wait puppygraph` e a carga do schema. Use o modo **Query**, que não altera o grafo.

O chat do PuppyGraph não conhece as regras do projeto: danos materiais e prejuízos não podem ser somados, falta de registro não é zero e proximidade não é causa. A tela Perguntar recebe essas regras e confere as consultas.

Mudanças feitas no grafo pela interface se perdem na próxima carga do `puppygraph/schema.json`.

## Produção

Para publicar em uma VM gratuita, siga o [passo a passo](PUBLICAR.md). Em resumo:

1. Preencha `DOMAIN` no `.env`. O site é público, sem login.
2. Suba sem o arquivo de desenvolvimento. O `-f` é obrigatório: sem ele, valeriam as opções de desenvolvimento, como usar a sua chave de IA para todos.

   ```bash
   docker compose -f docker-compose.yml --profile prod up -d --build
   ```

3. Confira: só o Caddy publica portas (`docker compose ps`), e **Perguntar** pede a chave do visitante.

Cada endereço IP pode fazer 300 pedidos por minuto à API, com até 4 pedidos e 2 perguntas ao mesmo tempo. Pessoas atrás do mesmo IP, como em um escritório, dividem esses limites. O site inteiro faz até 5 consultas simultâneas ao grafo. O IP fica só na memória e não é registrado. Com outro proxy ou CDN na frente do Caddy, siga [Cloudflare](PUBLICAR.md#cloudflare); sem isso, todos os visitantes contam como um só.

Isso não protege contra um ataque distribuído, de milhares de endereços. Antes de divulgar o site, coloque uma proteção na frente, como o [Cloudflare](PUBLICAR.md#cloudflare).

Use o mesmo `-f docker-compose.yml` nos demais comandos de produção.

## Backup e restauração

`infra/maintenance.sh DIRETORIO` grava o banco e os payloads, mantém 14 dias de bancos e apaga registros de acesso e perguntas com mais de 180 dias. Copie o diretório para fora do servidor.

Em produção, agende o script uma vez por dia no próprio servidor, por exemplo no `crontab -e` de um usuário que use o Docker:

```cron
0 3 * * * /opt/MapaTempo/infra/maintenance.sh /backups >> "$HOME/mapatempo-backup.log" 2>&1
```

Sem o agendamento, não há backup, e a retenção de 180 dias não é cumprida. A coleta de dados continua sob demanda.

Para restaurar em um ambiente vazio, com o mesmo `.env`:

```bash
docker compose up -d --wait db
docker compose run --rm tools alembic upgrade head     # cria os papéis do banco
docker compose exec -T db pg_restore -U mapatempo_owner -d mapatempo --clean --if-exists --exit-on-error < DIRETORIO/mapatempo-DATA.dump
tar -C DIRETORIO/raw -cf - . | docker compose run --rm -T --no-deps api tar -C /data/raw -xf -
docker compose up -d --wait puppygraph api
docker compose run --rm tools python -m mapatempo.graph_schema
```

## Testes

```bash
./test.sh             # backend, em um banco separado, e frontend (precisa de Node 22)
./test.sh --graph     # inclui os testes do PuppyGraph: o grafo da aplicação fica fora do ar até o schema original voltar
docker compose run --rm tools python -m tests.performance.measure     # cerca de 10 minutos
```

Ao mudar o contrato da API, rode `npm --prefix frontend run types`.

## Fontes

| Fonte | Uso | Atribuição |
|---|---|---|
| IBGE e SIDRA | territórios, população, PIB e agricultura | Fonte: IBGE |
| Atlas Digital de Desastres no Brasil | desastres, danos e prejuízos | Sedec/MIDR |
| Open-Meteo | reanálise ERA5 | Dados por [Open-Meteo.com](https://open-meteo.com/), CC BY 4.0 |
| INMET | avisos meteorológicos vigentes | Fonte: INMET |

## Fontes de dados, termos de reuso e licenciamento

*Última verificação documental: 13 de dezembro de 2026.*

O **MapaTempo** integra dados públicos governamentais brasileiros sem redistribuir arquivos brutos proprietários. Conforme as diretrizes de governança de dados abertos federais (Lei nº 12.527/2011 — LAI e Decreto nº 8.777/2016), os termos específicos verificados em cada fonte são:

1. **IBGE / SIDRA**
   - **URLs oficiais:** https://sidra.ibge.gov.br/ | https://apisidra.ibge.gov.br/ | [Termos de Uso](https://www.ibge.gov.br/acesso-informacao/acoes-e-programas/politica-de-privacidade.html) | [PDA IBGE 2024–2025](https://www.ibge.gov.br/np_download/novoportal/documentos_institucionais/Plano_de_Dados_Abertos_IBGE_2024_2025.pdf)
   - **Licença / Termos:** Não há licença nominal (ex.: Creative Commons) anexada às tabelas ou endpoints da API SIDRA. A disponibilização é regida pela Lei de Acesso à Informação (Lei nº 12.527/2011), pelo Decreto nº 8.777/2016 e pela Lei do Sigilo Estatístico (Lei nº 5.534/1968), com reprodução autorizada mediante citação da fonte.
   - **Atribuição:** Instituto Brasileiro de Geografia e Estatística (IBGE) — SIDRA.

2. **INMET (Instituto Nacional de Meteorologia / MAPA)**
   - **URLs oficiais:** https://portal.inmet.gov.br/ | https://bdmep.inmet.gov.br/ | [Guia de Acesso](https://portal.inmet.gov.br/noticias/saiba-como-acessar-os-dados-meteorol%C3%B3gicos-dispon%C3%ADveis-no-site-do-inmet) | [PDA MAPA 2025–2027](https://www.gov.br/agricultura/pt-br/acesso-a-informacao/dadosabertos/pda-2025-2027)
   - **Licença / Termos:** Não há licença nominal anexada aos conjuntos de dados meteorológicos. A publicação integra o Plano de Dados Abertos do MAPA (Decreto nº 8.777/2016) para uso público e pesquisa.
   - **Restrições e ressalvas:** Conforme nota oficial do INMET, dados de estações automáticas são brutos (não passam por processo de consistência/validação), registros seguem horário UTC e o uso/aplicação dos dados é de responsabilidade exclusiva do usuário.
   - **Atribuição:** Instituto Nacional de Meteorologia (INMET) / Ministério da Agricultura e Pecuária (MAPA).

3. **Atlas Digital de Desastres no Brasil (SEDEC/MIDR e CEPED/UFSC)**
   - **URLs oficiais:** https://atlasdigital.mdr.gov.br/ | [Página Institucional](https://atlasdigital.mdr.gov.br/paginas/institucional.xhtml)
   - **Licença / Termos:** Cláusula explícita na página Institucional: *"É permitida a reprodução total ou parcial dos dados desta plataforma, desde que citada a fonte."* Os autores, a SEDEC/MIDR e o Banco Mundial não garantem a precisão das informações nem assumem responsabilidade por consequências de seu uso.
   - **Restrições e ressalvas:** Registros de desastres cobrem 1991–2025 (via S2iD), enquanto valores monetários de danos e prejuízos restringem-se ao período 1995–2022 (corrigidos para dezembro de 2022).
   - **Atribuição:** Atlas Digital de Desastres no Brasil — SEDEC/MIDR e CEPED/UFSC.
