<div align="center">

# ✦ NeXchat

### A retrieval-augmented AI knowledge assistant that answers from your documents and cites its sources

[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Supabase](https://img.shields.io/badge/Supabase-pgvector-3FCF8E?logo=supabase&logoColor=white)](https://supabase.com/)
[![Gemini](https://img.shields.io/badge/Google-Gemini-8E75B2?logo=googlegemini&logoColor=white)](https://ai.google.dev/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](Dockerfile)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

<img src="docs/screenshots/02-answer-with-citations.png" alt="NeXchat answering a question with inline citations" width="100%">

</div>

---

## Overview

**NeXchat** is a full-stack RAG (Retrieval-Augmented Generation) application. Ask a question in plain English and NeXchat:

1. **Embeds** the question into a 1536-dimension vector,
2. **Searches** a Postgres + pgvector knowledge base for the most similar document chunks (cosine similarity),
3. **Generates** an answer with an LLM that is grounded *only* in those chunks, with **inline citations** you can click to see the exact source.

It runs entirely on free tiers (Google Gemini + Supabase), and the chat and embedding providers are swappable between **Gemini, OpenAI and Anthropic Claude** with a single environment variable.

## ✨ Features

**AI / backend**
- 🔎 **Semantic search** with pgvector and a cosine-similarity SQL function
- 📚 **Grounded answers with citations** – every claim links back to a `doc_id#chunk` source
- 🔌 **Pluggable providers** – Gemini, OpenAI or Anthropic for chat; Gemini or OpenAI for embeddings
- ✂️ **Smart chunking** with overlap, batched embeddings, and idempotent upserts
- ⚡ **Async FastAPI** with auto-generated OpenAPI docs at `/docs`
- 🐳 **Docker / Cloud Run ready**

**Frontend (NeXchat UI)**
- 🎨 Modern dark & light themes with indigo → violet → cyan gradients
- 🧭 Live system status panel showing the active models, vector store and retrieval settings
- 💬 Clickable citation chips and source cards that jump to the exact document
- 📝 In-app **knowledge base editor** – edit or add documents, then *Save & re-index*
- 📋 Copy / regenerate answers, response latency, conversation persistence
- 📱 Responsive layout, keyboard shortcuts, reduced-motion support, XSS-safe rendering

## 📸 Screenshots

| Welcome screen | Grounded answer with citations |
|:---:|:---:|
| <img src="docs/screenshots/01-home-dark.png" alt="Welcome screen"> | <img src="docs/screenshots/02-answer-with-citations.png" alt="Answer with citations"> |
| **Knowledge base editor** | **Light theme** |
| <img src="docs/screenshots/03-knowledge-base.png" alt="Knowledge base editor"> | <img src="docs/screenshots/04-light-theme.png" alt="Light theme"> |

## 🏗️ Architecture

```mermaid
flowchart LR
    U[User] -->|question| UI[NeXchat UI<br/>static/chat.html]
    UI -->|POST /answer| API[FastAPI]
    API -->|embed query| EMB[Embedding model<br/>gemini-embedding-001]
    API -->|match_chunks| DB[(Supabase<br/>Postgres + pgvector)]
    DB -->|top-k chunks| API
    API -->|context + question| LLM[Chat model<br/>Gemini / OpenAI / Claude]
    LLM -->|answer + citations| API --> UI
    KB[Knowledge base editor] -->|POST /seed| API
    API -->|chunk → embed → upsert| DB
```

## 🧰 Tech Stack

| Layer | Technology |
|---|---|
| API | FastAPI, Uvicorn, Pydantic v2 |
| Vector store | Supabase Postgres + pgvector |
| Embeddings | Google `gemini-embedding-001` (1536-d) · or OpenAI `text-embedding-3-small` |
| LLM | Google `gemini-3.5-flash` · or OpenAI / Anthropic Claude |
| Frontend | Vanilla HTML/CSS/JS (no build step) |
| Deployment | Docker, Google Cloud Run |

## 🚀 Getting Started

### Prerequisites
- Python **3.11**
- A free [Supabase](https://supabase.com/) project
- A free [Google AI Studio](https://aistudio.google.com/apikey) API key (Gemini)

### 1. Clone and install

```bash
git clone https://github.com/RohabAmir/rag-showcase.git
cd rag-showcase

python3.11 -m venv venv_yt_rag
source venv_yt_rag/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Then fill in `.env`:

```env
# Supabase (Project Settings → API)
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=...
SUPABASE_SERVICE_ROLE_KEY=...

# Providers – everything below runs on Gemini's free tier
AI_PROVIDER=gemini            # gemini | openai | anthropic
EMBEDDING_PROVIDER=gemini     # gemini | openai
GEMINI_API_KEY=...
GEMINI_EMBED_MODEL=gemini-embedding-001
GEMINI_CHAT_MODEL=gemini-3.5-flash
```

### 3. Initialise the database

Open the Supabase **SQL Editor**, paste the contents of [`sql/init_supabase.sql`](sql/init_supabase.sql) and run it. This enables pgvector, creates the `rag_chunks` table, the similarity-search functions and the required grants.

### 4. Verify the setup

```bash
python test_setup.py
```

This checks your configuration, connects to the database, seeds the sample documents and runs a test query end-to-end.

### 5. Run

```bash
uvicorn app.main:app --reload --port 8000
```

- Chat UI → <http://localhost:8000/chat>
- API docs → <http://localhost:8000/docs>

## 📡 API

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/healthz` | Health check including database connectivity |
| `GET` | `/config` | Active chat / embedding models (no secrets) |
| `GET` | `/documents` | Default knowledge-base documents |
| `POST` | `/seed` | Chunk, embed and upsert documents |
| `POST` | `/answer` | Ask a question, get an answer with citations |
| `GET` | `/chat` | NeXchat web UI |

**Example**

```bash
curl -X POST http://localhost:8000/answer \
  -H "Content-Type: application/json" \
  -d '{"query": "Can I return shoes after 30 days?"}'
```

```json
{
  "text": "No – returns must be made within 30 days of purchase [policy_returns_v1#1] ...",
  "citations": ["policy_returns_v1#1", "sizing_guide_v1#1"],
  "debug": { "top_doc_ids": ["policy_returns_v1#1", "..."], "latency_ms": 5600 }
}
```

## ⚙️ Configuration

| Variable | Default | Purpose |
|---|---|---|
| `AI_PROVIDER` | `openai` | Chat provider: `gemini`, `openai` or `anthropic` |
| `EMBEDDING_PROVIDER` | `openai` | Embedding provider: `gemini` or `openai` |
| `GEMINI_CHAT_MODEL` | `gemini-3.5-flash` | Gemini chat model |
| `GEMINI_EMBED_MODEL` | `gemini-embedding-001` | Gemini embedding model (output truncated to 1536-d) |
| `OPENAI_API_KEY` | – | Only needed if an OpenAI provider is selected |
| `ANTHROPIC_API_KEY` | – | Only needed if `AI_PROVIDER=anthropic` |

> ⚠️ Embeddings from different models aren't comparable. If you switch `EMBEDDING_PROVIDER`, re-seed the knowledge base.

## 📁 Project Structure

```
├── app/
│   ├── core/          # Settings and Supabase client
│   ├── data/          # Default knowledge-base documents
│   ├── models/        # Pydantic request / response models
│   ├── services/      # Chunking, embeddings, chat, RAG pipeline
│   └── main.py        # FastAPI app and routes
├── static/chat.html   # NeXchat web UI
├── sql/               # Supabase schema, functions and grants
├── docs/screenshots/  # README images
├── test_setup.py      # End-to-end setup check
├── verify_rag.py      # Shows raw vectors and similarity scores
├── chatbot.py         # Terminal chat client
└── Dockerfile
```

## 🐳 Docker

```bash
docker build -t nexchat .
docker run -p 8080:8080 --env-file .env nexchat
```

See [DEPLOYMENT.md](DEPLOYMENT.md) for deploying to Google Cloud Run.

## 🙏 Acknowledgements

NeXchat builds on the open-source [launch-rag](https://github.com/ShenSeanChen/launch-rag) project by **Shen Sean Chen** (MIT). On top of that foundation this fork adds free-tier Gemini support for chat and embeddings, an updated Anthropic integration, a `/config` endpoint, database permission fixes, and a fully redesigned chat interface.

## 📄 License

Released under the [MIT License](LICENSE).
