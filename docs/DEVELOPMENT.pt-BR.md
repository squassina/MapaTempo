# Guia para desenvolvedores

Este guia descreve a base de código, o desenvolvimento local e as verificações automatizadas. Para implantação, coleta de dados, configuração de IA, backup e operação, consulte o [manual de instalação e operação](MANUAL.md). Para hospedagem pública, consulte o [guia de publicação](PUBLICAR.md).

[English version](DEVELOPMENT.md) · **Português (Brasil)**

## Arquitetura

- **Frontend:** React, TypeScript e Vite.
- **API:** Python 3.13 e FastAPI.
- **Dados relacionais e espaciais:** PostgreSQL com PostGIS.
- **Camada de consultas em grafo:** PuppyGraph lê as tabelas do PostgreSQL; o projeto não mantém uma cópia separada do grafo.
- **Migrações:** Alembic.
- **Orquestração local:** Docker Compose.
- **Ingestão de dados:** módulos do backend coletam e normalizam dados de fontes públicas.

O banco de dados é a fonte de verdade. O SQL implementa as regras que interpretam os registros de origem. A camada de grafo expõe relacionamentos para consultas em grafo; ela não estabelece relações causais entre eventos.

## Estrutura do repositório

| Caminho | Responsabilidade |
| --- | --- |
| `backend/mapatempo/` | API, ingestão de dados, integração com grafo e lógica de domínio |
| `backend/alembic/` | Migrações do banco de dados |
| `backend/tests/` | Testes do backend |
| `frontend/src/` | Aplicação React, mapa, gráficos e cliente da API |
| `frontend/tests/` | Testes do frontend |
| `specs/` | Especificações de funcionalidades, contratos e planos de implementação |
| `infra/` | Configuração de infraestrutura e verificações operacionais |
| `puppygraph/` | Schema do grafo e configurações relacionadas |
| `docs/MANUAL.md` | Manual de instalação e operação |
| `docs/PUBLICAR.md` | Guia de implantação pública |
| `test.sh` | Verificações locais equivalentes às do CI |

## Pré-requisitos

- Docker Engine e Docker Compose
- Node.js e npm (o CI utiliza o lockfile do frontend)
- Python 3.13 para desenvolvimento local do backend, ou as ferramentas Docker fornecidas
- CPU compatível com AVX2 para a stack completa documentada
- 16 GB de RAM e 20 GB de disco como configuração de referência

## Iniciar a stack de desenvolvimento

```bash
cp .env.example .env
# Defina em .env as senhas necessárias para o banco e o grafo
./quick-start.sh --dev
```

Para a coleta inicial de dados:

```bash
./full-load-start.sh --dev
```

A carga completa pode levar horas, e o plano gratuito de dados históricos do Open-Meteo pode levar de 9 a 13 dias para ser concluído. Consulte o [manual](MANUAL.md) antes de executar a ingestão ou alterar o ambiente.

## Executar verificações

O script de testes local equivalente ao CI do repositório é:

```bash
./test.sh
```

Ele verifica a imutabilidade das migrações, executa as verificações de lint e formatação do Ruff, a suíte pytest do backend, valida os tipos de API gerados, executa lint e testes do frontend e compila o frontend.

Os testes de integração com o grafo são excluídos por padrão porque exigem uma instância PuppyGraph em execução. Para executá-los explicitamente:

```bash
./test.sh --graph
```

A suíte de testes do grafo altera e recarrega o schema durante a execução. Não a execute contra uma instância compartilhada ou de produção.

## Princípios de contribuição

- Preserve a procedência das fontes e a distinção entre dados observados, estimados, declarados, reconhecidos e alertas.
- Nunca interprete registros ausentes como zero.
- Não introduza arestas ou afirmações causais sem metodologia justificada separadamente.
- Mantenha imutáveis as migrações após sua publicação; adicione uma nova migração para mudanças no schema.
- Mantenha a ingestão fora do caminho de requisição da API.
- Adicione ou atualize testes para mudanças comportamentais, incluindo casos-limite dos dados.
- Trate separadamente os termos de dados, APIs e serviços de terceiros e a licença AGPL do software.

Consulte as especificações de funcionalidades em `specs/` antes de alterar uma capacidade definida. Vulnerabilidades devem ser reportadas pelo [canal privado de segurança do repositório](https://github.com/squassina/MapaTempo/security/advisories/new), não por uma issue pública.
