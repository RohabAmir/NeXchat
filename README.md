<div align="center">

# ✦ NeXchat

### Stop reading 200-page documents. Upload them and ask.

**NeXchat turns any pile of documents into an assistant you can question in plain English.<br/>Every answer comes with citations to the exact file, page and passage it came from.**

[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Supabase](https://img.shields.io/badge/Supabase-pgvector-3FCF8E?logo=supabase&logoColor=white)](https://supabase.com/)
[![Gemini](https://img.shields.io/badge/Google-Gemini-8E75B2?logo=googlegemini&logoColor=white)](https://ai.google.dev/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](Dockerfile)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

<img src="docs/screenshots/00-dashboard.png" alt="NeXchat dashboard: ask box, document, page and passage counts, and questions answered" width="100%">

</div>

---

## Why NeXchat?

You have a 300-page employee handbook, a 90-page vendor contract, a year of board minutes, and a quarterly review deck. Somewhere in them is the one answer you need: *"What's our notice period for terminating the vendor?"*

**You don't need to read, skim or memorize any of it.** Drop the files into NeXchat and ask your question the way you'd ask a colleague. NeXchat finds the relevant passages across *all* your documents and writes a clear answer in plain English. Every statement is cited, so you can click a citation and see the exact paragraph and page it came from.

- 📤 **Upload as many documents as you want.** Drag in one file or fifty, at once. There's no limit on the number of documents. Files upload straight to cloud storage, up to 50 MB each on Supabase's free plan (more on paid plans).
- 📚 **Long documents are the point.** A 500-page PDF gets split into searchable passages automatically. You ask; NeXchat finds the three paragraphs that matter.
- 🗂️ **Almost any format.** PDF, Word (`.docx`), PowerPoint (`.pptx`), Excel (`.xlsx`), HTML, Markdown, CSV, JSON and plain text.
- 💬 **Plain-English questions, plain-English answers.** No keywords, no search syntax. Ask *"Can I work from home on Fridays?"* and get an actual answer.
- 📍 **Citations you can verify.** Answers carry numbered citations like `Employee_Handbook.pdf · p. 48`. Click one to read the original passage.
- 🛡️ **No made-up answers.** NeXchat answers *only* from your documents. If the answer isn't in them, it says so rather than guessing.
- 💸 **Runs on free tiers.** Google Gemini for the AI, Supabase for storage and vector search.

### Who is it for?

| | Instead of… | Ask NeXchat… |
|---|---|---|
| **HR & employees** | Searching a 200-page handbook | *"How much parental leave do I get, and can I split it?"* |
| **Legal & procurement** | Re-reading a contract for one clause | *"What are the termination terms and notice period?"* |
| **Students & researchers** | Skimming papers and lecture notes | *"What methodology did the 2024 study use?"* |
| **Founders & managers** | Digging through board minutes and decks | *"What did we decide about the Lisbon office?"* |
| **Support teams** | Hunting through product manuals | *"How do I reset the device to factory settings?"* |

## 🎬 How it works

<img src="docs/screenshots/05-upload-progress.png" alt="Three documents uploading in parallel with live progress: embedding, uploading and queued" width="100%">

**1. Upload.** Drag files anywhere onto the page, or click the 📎 button. Files go straight from your browser to a private Supabase Storage bucket. Several upload in parallel, and each shows live progress: *uploading → extracting text → embedding 250/412 chunks → indexed*.

**2. NeXchat reads it for you.** Each document's text is extracted and split into overlapping passages of about 300 words. Each passage remembers which page, slide or sheet it came from. Every passage is converted into a 1,536-dimension *embedding* (a numerical fingerprint of its meaning) and stored in a Postgres vector database.

**3. Ask in plain English.** Your question gets its own embedding. NeXchat finds the passages whose *meaning* is closest to your question, even when they use different words ("time off for a new baby" still finds "parental leave").

**4. Get a grounded, cited answer.** The best-matching passages go to the AI model with strict instructions to answer only from them and cite each claim. Click any numbered citation to read the exact source text:

<img src="docs/screenshots/06-source-preview.png" alt="Source preview showing the exact cited passage, file name, page number and match score" width="100%">

## 📊 The dashboard

NeXchat opens on a dashboard that shows your whole knowledge base at a glance, so you (and your team) can see what's in it and how well it answers.

<img src="docs/screenshots/08-dashboard-analytics.png" alt="Dashboard analytics: questions per day, answer quality, knowledge base growth and library by file type" width="100%">

- **Ask from anywhere.** The box at the top sends your question straight to the chat, with one-click suggestions like *"Summarize Board_Minutes_Q3.pdf"*.
- **Headline figures** for the last 7, 30 or 90 days: documents, pages and slides indexed (and roughly how many words you *didn't* have to read), searchable passages, and questions answered.
- **Questions per day**, split into answered from your documents vs. not found in them. This shows where your library has gaps.
- **Answer quality:** answer rate, median and 95th-percentile response time, and how closely retrieved passages matched the question.
- **Knowledge base growth**, **library by file type**, **most cited documents** and **recent questions** (click one to ask again).
- **Document table** with search, sorting, per-document *Ask* and delete. Drop files anywhere on the dashboard to upload.

Every chart shows exact values on hover and works in light and dark themes. The question panels need one optional table: run [`sql/add_query_log.sql`](sql/add_query_log.sql) once in Supabase.

<img src="docs/screenshots/10-dashboard-documents.png" alt="Dashboard document table with type badges, pages, passages, words and actions" width="100%">

## ✨ Features

**For users**
- 📊 **Dashboard landing page** with library stats, question analytics and a searchable document table.
- 🖱️ **Drag & drop anywhere** on the page, or use the 📎 / upload buttons. Upload many files at once, with per-file progress bars and cancel.
- 📍 **Page-level citations.** Answers cite `file · page` (or slide / sheet). Click a citation to see the passage and its match score.
- 🗂️ **Document library** in the sidebar and Knowledge base drawer, with one-click delete. Re-uploading the same file replaces it instead of duplicating it.
- 💡 **Smart suggestions.** The welcome screen offers to summarize your latest uploads.
- 📋 Copy and regenerate answers, response latency, saved conversation history.
- 🎨 Dark and light themes, responsive layout, keyboard shortcuts, reduced-motion support, XSS-safe rendering.

**Under the hood**
- ☁️ **Direct-to-storage uploads.** The browser uploads to a private Supabase Storage bucket through a short-lived signed URL, so big files never pass through the API (and Cloud Run's 32 MB request limit doesn't apply). Staged files are deleted right after indexing.
- 📤 **Streaming ingestion.** `POST /ingest` streams progress events (NDJSON) while a large file is extracted, chunked, embedded and stored in batches.
- ⏳ **Rate-limit aware.** If the embedding API throttles a big upload, ingestion waits and retries instead of failing.
- 🔎 **Semantic search** with pgvector and an HNSW index (cosine similarity), so recall stays high as the library grows.
- 🔌 **Pluggable AI providers.** Gemini, OpenAI or Anthropic Claude for chat; Gemini or OpenAI for embeddings. Switch with one environment variable.
- ⚡ **Async FastAPI** with auto-generated OpenAPI docs at `/docs`.
- 🐳 **Docker / Cloud Run ready.**

## 📸 Screenshots

| Drop files anywhere | Live upload progress |
|:---:|:---:|
| <img src="docs/screenshots/07-drop-files.png" alt="Drag-and-drop overlay"> | <img src="docs/screenshots/05-upload-progress.png" alt="Upload progress"> |
| **Answer with page-level citations** | **Exact source passage** |
| <img src="docs/screenshots/02-answer-with-citations.png" alt="Answer with citations"> | <img src="docs/screenshots/06-source-preview.png" alt="Source preview"> |
| **Dashboard** | **Dashboard, light theme** |
| <img src="docs/screenshots/00-dashboard.png" alt="Dashboard"> | <img src="docs/screenshots/09-dashboard-light.png" alt="Dashboard in light theme"> |
| **Document library** | **Light theme** |
| <img src="docs/screenshots/03-knowledge-base.png" alt="Knowledge base with uploaded documents"> | <img src="docs/screenshots/04-light-theme.png" alt="Light theme"> |

## 🏗️ Architecture

```mermaid
flowchart LR
    subgraph Ingest["📤 Upload pipeline"]
        F[PDF · DOCX · PPTX<br/>XLSX · HTML · TXT] -->|signed URL · direct PUT| S[(Supabase Storage<br/>private bucket)]
        S -->|POST /ingest| X[Extract text<br/>+ page numbers]
        X --> C[Chunk<br/>~300 words, overlap]
        C --> E1[Embed in batches<br/>gemini-embedding-001]
        E1 -->|upsert| DB
    end
    subgraph Ask["💬 Question answering"]
        U[User question] -->|POST /answer| E2[Embed question]
        E2 -->|match_chunks · HNSW cosine| DB[(Supabase<br/>Postgres + pgvector)]
        DB -->|top-k passages| LLM[Chat model<br/>Gemini / OpenAI / Claude]
        LLM -->|answer + citations + passages| UI[NeXchat UI]
    end
```

## 🧰 Tech Stack

| Layer | Technology |
|---|---|
| API | FastAPI, Uvicorn, Pydantic v2 |
| Vector store | Supabase Postgres + pgvector |
| Embeddings | Google `gemini-embedding-001` (1536-d) · or OpenAI `text-embedding-3-small` |
| LLM | Google `gemini-3.5-flash` · or OpenAI / Anthropic Claude |
| Document parsing | `pypdf`, `python-docx`, `python-pptx`, `openpyxl` |
| Frontend | Vanilla HTML/CSS/JS (no build step) |
| Deployment | Docker, Google Cloud Run |

## 🚀 Getting Started

### Prerequisites
- Python **3.11**
- A free [Supabase](https://supabase.com/) project
- A free [Google AI Studio](https://aistudio.google.com/apikey) API key (Gemini)

### 1. Clone and install

```bash
git clone https://github.com/RohabAmir/NeXchat.git
cd NeXchat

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

> **Dashboard analytics (optional):** run [`sql/add_query_log.sql`](sql/add_query_log.sql) once to log questions. It powers the dashboard's questions-per-day chart, answer quality, most-cited documents and recent questions. Without it the dashboard still shows your library, growth and file types.

> **Upgrading an existing database?** Run [`sql/migrate_hnsw_index.sql`](sql/migrate_hnsw_index.sql) once. Older setups used an IVFFlat index trained on an empty table, which silently misses most chunks once real documents are uploaded.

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
| `POST` | `/answer` | Ask a question, get an answer with citations and source passages |
| `POST` | `/uploads/sign` | Get a signed URL to upload one file straight to Supabase Storage |
| `POST` | `/ingest` | Index a staged file (`{path, filename}`); streams NDJSON progress events |
| `POST` | `/upload` | Fallback: upload one file to the API directly (multipart `file`), same progress stream |
| `GET` | `/library` | List uploaded documents |
| `DELETE` | `/library/{doc_id}` | Remove an uploaded document and its chunks |
| `GET` | `/` | Dashboard (landing page) |
| `GET` | `/stats` | Dashboard figures: per-document stats and question activity |
| `GET` | `/chat` | NeXchat chat UI |
| `GET` | `/api` | API information |

**Example: upload a file** (the direct fallback, handy from the command line)

```bash
curl -N -F "file=@annual_report.pdf" http://localhost:8000/upload
# {"stage": "extracting"}
# {"stage": "chunked", "doc_id": "file_annual-report_6064a55f", "chunks": 42}
# {"stage": "embedding", "done": 42, "total": 42}
# {"stage": "done", "document": {...}}
```

**Example: ask a question**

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
| `MAX_UPLOAD_MB` | `50` | Largest file accepted (Supabase's free plan caps stored files at 50 MB) |
| `STORAGE_BUCKET` | `nexchat-uploads` | Private bucket uploads are staged in (created automatically) |

> ⚠️ Embeddings from different models aren't comparable. If you switch `EMBEDDING_PROVIDER`, re-seed the knowledge base.

## 📁 Project Structure

```
├── app/
│   ├── core/          # Settings and Supabase client
│   ├── data/          # Default knowledge-base documents
│   ├── models/        # Pydantic request / response models
│   ├── services/      # Extraction, ingestion, chunking, embeddings, chat, RAG pipeline
│   └── main.py        # FastAPI app and routes
├── static/
│   ├── dashboard.html # Dashboard (landing page)
│   ├── chat.html      # Chat UI
│   ├── nexchat.js     # Shared upload engine, theme and helpers
│   └── theme.css      # Shared design tokens and components
├── sql/               # Supabase schema, functions, grants and migrations
├── docs/screenshots/  # README images
├── deploy.sh          # One-command Cloud Run deploy (Secret Manager for keys)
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

## ☁️ Deploy to Google Cloud Run

```bash
./deploy.sh <your-gcp-project-id> us-central1 nexchat
```

The script stores your API keys in Secret Manager and deploys from source. See [DEPLOYMENT.md](DEPLOYMENT.md) for details, settings and security notes.

## 🙏 Acknowledgements

NeXchat builds on the open-source [launch-rag](https://github.com/ShenSeanChen/launch-rag) project by **Shen Sean Chen** (MIT). On top of that foundation this fork adds document uploads (drag & drop, multi-format extraction, streamed ingestion, page-level citations), free-tier Gemini support for chat and embeddings, an updated Anthropic integration, an HNSW vector index, a `/config` endpoint, database permission fixes, and a fully redesigned chat interface.

## 📄 License

Released under the [MIT License](LICENSE).
