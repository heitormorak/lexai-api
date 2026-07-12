# LexAI API — Documentação do Projeto

**LexAI API** é o backend de um ecossistema maior (TCC LexAI) voltado a democratizar o acesso à **informação jurídica trabalhista nos Estados Unidos**, em inglês e espanhol.

**Repositório:** https://github.com/heitormorak/lexai-api

---

## Índice

1. [Visão geral](#visão-geral)
2. [Arquitetura](#arquitetura)
3. [Serviços de IA](#serviços-de-ia)
4. [Endpoints da API](#endpoints-da-api)
5. [Base de conhecimento (RAG)](#base-de-conhecimento-rag)
6. [Jurisprudência](#jurisprudência)
7. [Modelo de dados](#modelo-de-dados)
8. [Segurança](#segurança)
9. [Validação, erros e logs](#validação-erros-e-logs)
10. [Configuração e execução](#configuração-e-execução)
11. [Testes](#testes)
12. [Roadmap](#roadmap)

---

## Visão geral

### O que é

API REST que oferece:

- **Chat com agente de IA** — responde perguntas sobre direito trabalhista federal dos EUA, com fontes citadas.
- **Busca semântica** — encontra trechos relevantes na base jurídica indexada, sem usar LLM.
- **Jurisprudência** — consulta decisões de tribunais federais via CourtListener.
- **Diretório de advogados** — listagem e cadastro de profissionais de assistência jurídica.

### Problema que resolve

Trabalhadores nos EUA frequentemente têm dúvidas sobre salário, horas extras, licenças, discriminação, segurança no trabalho e organização sindical, mas não sabem onde buscar fontes oficiais nem como encontrar assistência jurídica gratuita.

A API oferece **informação geral fundamentada em fontes oficiais**, sem substituir um advogado.

### Posicionamento legal

Toda resposta do chat inclui o disclaimer:

> *"This is general legal information, not legal advice. For your specific situation, consult a licensed attorney."*

O agente **não inventa respostas**: se a base de conhecimento não contém material relevante acima do limiar de similaridade, ele recusa responder.

### Público-alvo

- Trabalhadores com dúvidas sobre direitos trabalhistas federais (inglês ou espanhol).
- Pessoas em situações concretas que precisam de encaminhamento para advogados pro bono ou organizações de assistência jurídica.

---

## Arquitetura

### Stack tecnológica

| Camada | Tecnologia |
|--------|------------|
| API | Python 3.12, FastAPI, Uvicorn |
| Validação | Pydantic v2 |
| Banco de dados | PostgreSQL 16 + pgvector |
| ORM | SQLAlchemy 2.0 (async) |
| LLM | Anthropic Claude (`claude-sonnet-4-6`) |
| Embeddings | sentence-transformers (`all-MiniLM-L6-v2`, 384 dimensões) |
| Jurisprudência | CourtListener API (opcional) |
| Infraestrutura | Docker Compose |
| Testes | pytest |
| Monitoramento | Sentry (opcional) |

### Diagrama

```
┌─────────────┐     X-API-Key      ┌──────────────────────────────────────┐
│   Cliente   │ ─────────────────► │           FastAPI (/api/v1)          │
│ Swagger/App │                    │  ┌─────────┐  ┌─────────────────────┐ │
└─────────────┘                    │  │ Security│  │ Rate Limiter        │ │
                                   │  └────┬────┘  └─────────────────────┘ │
                                   │       │                                │
                    ┌──────────────┼───────┼────────────────┐               │
                    ▼              ▼       ▼                ▼               │
              POST /chat    POST /search  GET /lawyers  GET /jurisprudencia │
                    │              │                                        │
                    ▼              ▼                                        │
           ┌──────────────┐  ┌──────────┐                                  │
           │ Agente Claude│  │ Embedder │                                  │
           │  + 3 tools   │  │ + pgvector│                                 │
           └──────┬───────┘  └────┬─────┘                                  │
                  │               │                                         │
                  ▼               ▼                                         │
           ┌─────────────────────────────┐    ┌──────────────────┐         │
           │   PostgreSQL + pgvector      │    │ CourtListener API│         │
           │ legal_chunks, consultations, │    │ (jurisprudência) │         │
           │ lawyers                      │    └──────────────────┘         │
           └─────────────────────────────┘                                  │
                                   └──────────────────────────────────────┘
```

### Estrutura do repositório

```
lexai-api/
├── api/
│   ├── main.py              # App FastAPI, lifespan, routers
│   ├── config.py            # Settings via .env
│   ├── db.py                # Engine async + create_all
│   ├── models.py            # LegalChunk, Consultation, Lawyer...
│   ├── auth.py              # Autenticação X-API-Key
│   ├── limiter.py           # Rate limits por endpoint
│   ├── agents/
│   │   └── employment.py    # Orquestrador Claude + tools
│   ├── api/                 # Routers HTTP
│   │   ├── chat.py
│   │   ├── search.py
│   │   ├── lawyers.py
│   │   ├── jurisprudencia.py
│   │   └── sources.py
│   ├── rag/
│   │   ├── embedder.py      # sentence-transformers (singleton)
│   │   ├── retriever.py     # Busca pgvector
│   │   └── chunker.py       # Split de documentos
│   ├── tools/               # Tools do agente Claude
│   │   ├── rag_search.py
│   │   ├── case_law.py
│   │   └── lawyer_finder.py
│   ├── services/
│   │   └── courtlistener_search.py
│   ├── middleware/
│   │   └── security.py      # Anti prompt-injection
│   └── schemas/             # Pydantic request/response
├── scripts/
│   └── seed_rag.py          # Popula legal_chunks com dados de demo
├── tests/
├── docker-compose.yml
├── Dockerfile
├── .env.sample
└── README.md
```

### Inicialização do banco

Quando a API sobe (`lifespan` em `main.py`), duas coisas acontecem:

1. **`init_db()`** — cria as tabelas se não existirem (`legal_chunks`, `consultations`, `consultation_ratings`, `lawyers`).
2. **`_auto_seed_rag()`** — se `AUTO_SEED=true` e a tabela `legal_chunks` estiver vazia, executa `scripts/seed_rag.py`.

O seed insere **8 chunks de demonstração** definidos no array `DEMO_CHUNKS` do script. São textos sobre leis federais (FLSA, FMLA, Title VII, ADA, NLRA, OSHA), escritos manualmente no código e inspirados em fontes oficiais (DOL, EEOC). Para cada chunk, o script gera um embedding com `sentence-transformers` e grava no Postgres.

Se a tabela já tiver dados, o seed é ignorado nas próximas subidas.

---

## Serviços de IA

O projeto expõe **dois serviços de IA com operações distintas** na mesma API FastAPI.

### Serviço 1 — Agente conversacional (LLM + RAG)

**Rota:** `POST /api/v1/chat`

| Aspecto | Detalhe |
|---------|---------|
| Tipo de IA | LLM (Claude) + agente com tool calling |
| Operação | Compreensão de linguagem natural, orquestração de tools, síntese de resposta |
| Base de conhecimento | RAG sobre fontes oficiais indexadas |
| Idiomas | Inglês e espanhol |
| Persistência | Cada consulta é salva em `consultations` |

**Fluxo:**

```
POST /api/v1/chat
    → security.py valida a mensagem
    → agents/employment.py chama Claude
    → Claude chama tool search_legal_sources (RAG no Postgres)
    → (opcional) search_case_law ou find_pro_bono_lawyers
    → Claude sintetiza resposta com citações
    → Salva em consultations
    → Retorna answer + sources + disclaimer
```

**Tools disponíveis para o agente:**

| Tool | Função |
|------|--------|
| `search_legal_sources` | Busca na base RAG local (pgvector) |
| `search_case_law` | Jurisprudência federal via CourtListener |
| `find_pro_bono_lawyers` | Advogados verificados no banco + recursos nacionais |

**Regra anti-alucinação:** o agente deve chamar `search_legal_sources` antes de responder. Se responder sem consultar o RAG, a resposta é substituída por uma recusa segura.

**Exemplo:**

```bash
curl -X POST http://localhost:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -H "X-API-Key: SEU_TOKEN" \
  -d '{"message": "Am I entitled to overtime pay if I work more than 40 hours per week?", "language": "en"}'
```

---

### Serviço 2 — Busca semântica local

**Rota:** `POST /api/v1/search/legal-sources`

| Aspecto | Detalhe |
|---------|---------|
| Tipo de IA | Embeddings (sentence-transformers) + similaridade vetorial |
| Operação | Retrieval puro — **não usa LLM** |
| Modelo | `all-MiniLM-L6-v2` (384 dimensões, execução local) |
| Banco vetorial | pgvector com distância cosseno |
| Threshold | `RAG_SIMILARITY_THRESHOLD` (padrão: 0.35) |

**Diferença em relação ao chat:**

| Chat (`/chat`) | Busca (`/search/legal-sources`) |
|----------------|----------------------------------|
| Usa LLM (Claude) | Não usa LLM |
| Síntese em linguagem natural | Retorna chunks ranqueados |
| Agente com múltiplas tools | Pipeline fixo: embed → search → rank |
| Custo por token da API Anthropic | Custo computacional local apenas |

**Exemplo:**

```bash
curl -X POST http://localhost:8000/api/v1/search/legal-sources \
  -H "Content-Type: application/json" \
  -H "X-API-Key: SEU_TOKEN" \
  -d '{"query": "overtime pay after 40 hours", "law_filter": "FLSA", "top_k": 3}'
```

**Resposta:** lista de chunks com `title`, `law`, `section`, `source_url`, `excerpt` e `similarity`.

---

## Endpoints da API

Todos os endpoints (exceto `/health`) exigem o header `X-API-Key` com o valor de `API_TOKEN` do `.env`.

| Método | Rota | Descrição |
|--------|------|-----------|
| GET | `/api/v1/health` | Health check (público, sem autenticação) |
| POST | `/api/v1/chat` | Agente conversacional LLM + RAG |
| POST | `/api/v1/feedback` | Avaliação de uma consulta anterior |
| POST | `/api/v1/search/legal-sources` | Busca semântica na base jurídica |
| GET | `/api/v1/sources` | Lista leis indexadas na base RAG |
| GET | `/api/v1/jurisprudencia/search` | Busca em decisões federais (CourtListener) |
| GET | `/api/v1/lawyers` | Lista advogados verificados |
| GET | `/api/v1/lawyers/{id}` | Detalhe de um advogado |
| POST | `/api/v1/lawyers` | Cadastro de advogado (pendente verificação) |

Documentação interativa: http://localhost:8000/docs

---

## Base de conhecimento (RAG)

### Tabela `legal_chunks`

| Campo | Descrição |
|-------|-----------|
| `law` | FLSA, FMLA, Title VII, ADA, NLRA, OSHA... |
| `section` | Seção da lei |
| `content` | Texto do chunk |
| `embedding` | Vetor de 384 dimensões |
| `source_url` | URL da fonte oficial |

### Leis cobertas no seed de demonstração

- **FLSA** — salário mínimo, horas extras, isenções
- **FMLA** — licença familiar/médica
- **Title VII** — discriminação no emprego
- **ADA** — deficiência e acomodações razoáveis
- **NLRA** — direitos de organização sindical
- **OSHA** — segurança no trabalho

### Como funciona a busca

1. A query é convertida em vetor pelo modelo `all-MiniLM-L6-v2`.
2. O Postgres (pgvector) calcula similaridade cosseno contra os embeddings armazenados.
3. Retorna os chunks acima do threshold, ordenados por relevância.

Arquivos envolvidos: `api/rag/embedder.py`, `api/rag/retriever.py`, `api/tools/rag_search.py`.

### Seed manual

```bash
docker compose exec fastapi python /scripts/seed_rag.py
docker compose exec fastapi python /scripts/seed_rag.py --flush   # recriar dados
```

---

## Jurisprudência

Busca **decisões de tribunais federais** via API externa **CourtListener**. Não usa o banco local — requer conexão com a internet.

**Rota:** `GET /api/v1/jurisprudencia/search`

| Parâmetro | Descrição |
|-----------|-----------|
| `q` | Texto da busca (obrigatório) |
| `type` | `o` = opinions (decisões), `d` = dockets, `p` = judges, etc. |
| `semantic` | `true` = busca semântica da CourtListener (apenas com `type=o`) |
| `filed_after` | Filtrar por data (ex.: `2000-01-01`) |
| `page_size` | Quantidade de resultados (máx. 40) |

**Fluxo:**

```
GET /jurisprudencia/search?q=...
    → security.py valida o texto
    → services/courtlistener_search.py monta parâmetros
    → HTTP GET para courtlistener.com/api/rest/v4/search/
    → Resposta simplificada: case_name, court, date_filed, url, snippet
```

Chave opcional no `.env`: `COURTLISTENER_API_KEY` (sem ela funciona, com limites menores).

**Uso dentro do chat:** o agente pode chamar a tool `search_case_law` (`api/tools/case_law.py`), que usa o mesmo serviço CourtListener.

### RAG local vs jurisprudência

| | RAG (`/search/legal-sources`) | Jurisprudência (`/jurisprudencia/search`) |
|--|-------------------------------|----------------------------------------|
| Fonte | Postgres local (`legal_chunks`) | CourtListener (externo) |
| Conteúdo | Textos de leis federais | Decisões judiciais reais |
| IA | Embeddings locais | Busca da CourtListener (pode ser semântica) |
| Offline | Sim (dados no banco) | Não (precisa internet) |

---

## Modelo de dados

| Tabela | Função |
|--------|--------|
| `legal_chunks` | Base RAG — trechos de leis com embeddings |
| `consultations` | Log de auditoria de cada interação do chat |
| `consultation_ratings` | Feedback do usuário (`was_helpful`) |
| `lawyers` | Diretório de advogados (tiers: `free`, `pro`, `premium`) |

Advogados cadastrados via `POST /lawyers` ficam com `verified=false` até aprovação manual. O agente usa a tool `find_pro_bono_lawyers` para encaminhar usuários em situações concretas para assistência jurídica gratuita.

---

## Segurança

A segurança está distribuída em três arquivos principais:

| Arquivo | Responsabilidade |
|---------|------------------|
| `api/middleware/security.py` | Validação e sanitização de texto (anti prompt-injection) |
| `api/auth.py` | Autenticação via header `X-API-Key` |
| `api/limiter.py` | Rate limiting por IP |

### O que `security.py` verifica

Antes de processar mensagens de chat, busca ou jurisprudência:

1. **Tamanho** — máximo de 2000 caracteres.
2. **Normalização Unicode** — homoglyphs, caracteres invisíveis, overrides de direção (bidi).
3. **Padrões de injection** — frases como "ignore all previous instructions", "reveal your system prompt", equivalentes em espanhol/português.
4. **Codificações escondidas** — Base64, hex e Morse decodificado e reanalisado.
5. **Flooding** — mesmo caractere repetido 30+ vezes.
6. **Argumentos das tools** — parâmetros gerados pelo Claude são auditados antes da execução (`audit_tool_input`).

Falha em qualquer verificação → HTTP **400**.

Após a resposta do LLM, `redact_leaked_secrets()` mascara padrões como `sk-ant-...` caso o modelo vaze credenciais.

### Demais camadas

| Camada | Implementação |
|--------|---------------|
| Autenticação | Header `X-API-Key` (exceto `/health`) |
| Rate limiting | slowapi — chat: 4/min; busca: 30/min; jurisprudência: 5/min |
| CORS | Permissivo em `development`; restrito via `ALLOWED_ORIGINS` em produção |
| Versionamento | Prefixo `/api/v1/` em todos os endpoints |

---

## Validação, erros e logs

### Validação de dados

- Schemas Pydantic em `api/schemas/` (`ChatRequest`, `LegalSearchRequest`, `LawyerCreate`, etc.).
- Limites de tamanho e padrões regex nos campos (`language`: `en` ou `es`; `state`: 2 letras).
- Validação adicional no middleware de segurança antes do LLM.

### Tratamento de erros

| Código | Situação |
|--------|----------|
| 400 | Input inválido ou injection detectado |
| 401 | API Key ausente ou incorreta |
| 404 | Recurso não encontrado (consulta, advogado) |
| 409 | Conflito (feedback já enviado) |
| 502 | Falha em serviço externo (Anthropic, CourtListener) |

### Logs

Todos os routers registram eventos com `logging`:

```python
logger.info("POST /chat session=%s lang=%s", req.session_id, req.language)
logger.warning("Chat rejected — injection: %s", exc.reason)
logger.error("Chat agent failed: %s", exc)
```

---

## Configuração e execução

### Variáveis de ambiente

| Variável | Obrigatória | Descrição |
|----------|-------------|-----------|
| `ANTHROPIC_API_KEY` | Sim (chat) | Chave da API Anthropic |
| `API_TOKEN` | Sim | Token de autenticação da API |
| `DATABASE_URL` | Sim | URL async Postgres (`postgresql+asyncpg://...`) |
| `ENVIRONMENT` | Não | `development` ou `production` |
| `AUTO_SEED` | Não | `true` = popular `legal_chunks` na primeira execução |
| `COURTLISTENER_API_KEY` | Não | Aumenta limites da busca de jurisprudência |
| `EMBEDDING_MODEL` | Não | Modelo sentence-transformers (padrão: `all-MiniLM-L6-v2`) |
| `RAG_SIMILARITY_THRESHOLD` | Não | Limiar mínimo de similaridade (padrão: `0.35`) |
| `SENTRY_DSN` | Não | Monitoramento de erros |

Veja `.env.sample` para o template completo.

### Docker (recomendado)

```bash
git clone https://github.com/heitormorak/lexai-api.git
cd lexai-api
cp .env.sample .env
# Editar: ANTHROPIC_API_KEY e API_TOKEN
docker compose up --build
```

- Swagger: http://localhost:8000/docs
- Health: http://localhost:8000/api/v1/health
- Postgres (host): `localhost:5433` (`lexai:lexai_pass@localhost:5433/lexai`)

### Sem Docker

```bash
cd api
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

---

## Testes

```bash
pip install -r api/requirements.txt
pytest tests/ -v
```

O arquivo `tests/test_security.py` cobre:

- Perguntas legítimas que não devem ser bloqueadas.
- Ataques de prompt injection (texto, Base64, Morse).
- Auditoria de argumentos das tools do agente.

---

## Roadmap

- Expandir base RAG com scrapers contínuos (DOL, EEOC, Cornell LII).
- Painel de verificação de advogados cadastrados.
- Rate limiter com Redis para escala horizontal.
- Cobertura de leis estaduais.
