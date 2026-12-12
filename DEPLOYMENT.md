# Deploying NeXchat to Google Cloud Run

## How the pieces fit

```mermaid
flowchart LR
    B[Browser] -->|1 · POST /uploads/sign| CR[Cloud Run<br/>FastAPI]
    B -->|2 · PUT file via signed URL| ST[(Supabase Storage<br/>private bucket)]
    B -->|3 · POST /ingest · streamed progress| CR
    CR -->|download, then delete staged file| ST
    CR -->|chunks + embeddings| DB[(Supabase Postgres<br/>pgvector)]
    B -->|POST /answer| CR
```

**Files never pass through Cloud Run.** Cloud Run rejects request bodies over 32 MB, so the browser uploads each file straight to a private Supabase Storage bucket using a short-lived signed URL. Cloud Run then pulls the file from Storage, indexes it while streaming progress back, and deletes the staged copy. Cloud Run only handles the UI, indexing and Q&A.

The bucket (`nexchat-uploads` by default) is created automatically on startup. If Storage is unavailable, the UI falls back to direct uploads through `POST /upload`, which on Cloud Run limits files to 32 MB.

> **File size limit:** Supabase's free plan caps stored files at **50 MB**, which is why `MAX_UPLOAD_MB` defaults to 50. On a paid plan, raise the global limit in Supabase (*Storage → Settings*) and set `MAX_UPLOAD_MB` to match.

## One-time setup

1. **Install the gcloud CLI:** <https://cloud.google.com/sdk/docs/install>
2. **Log in:**
   ```bash
   gcloud auth login
   ```
3. **Have a GCP project with billing enabled.** Cloud Run's free tier covers light use, but billing must be on.
4. **Database:** make sure `sql/init_supabase.sql` has been run, or `sql/migrate_hnsw_index.sql` for databases created before the upload feature. Optionally run `sql/add_query_log.sql` to turn on the dashboard's question analytics.

## Deploy

```bash
./deploy.sh <your-gcp-project-id> [region] [service-name]
# e.g.
./deploy.sh my-project-123 us-central1 nexchat
```

The script:

- enables Cloud Run, Cloud Build, Artifact Registry and Secret Manager
- stores the API keys from `.env` in **Secret Manager** (only the providers you use) and grants the Cloud Run runtime account access
- passes the non-secret settings (`SUPABASE_URL`, models, `MAX_UPLOAD_MB`, …) as environment variables
- builds the `Dockerfile` with Cloud Build and deploys it
- prints the URL and runs a health check

Re-running the script is safe: it adds new secret versions and deploys a new revision.

### Service settings and why

| Setting | Value | Why |
|---|---|---|
| `--timeout` | `3600` | Indexing a long document streams progress for several minutes |
| `--memory` | `1Gi` | PDF parsing; `/tmp` on Cloud Run is in-memory, and staged files land there |
| `--cpu-boost` | on | Faster cold starts |
| `--concurrency` | `40` | Streaming ingests are long-lived requests |
| `--max-instances` | `3` | Caps cost if the URL gets heavy traffic |

## Verify

```bash
URL=$(gcloud run services describe nexchat --region us-central1 --format='value(status.url)')
curl $URL/healthz        # {"status":"ok","database_connected":true}
curl $URL/config         # ..."storage_uploads":true
open $URL/chat
```

## Updating secrets

```bash
printf '%s' "new-key" | gcloud secrets versions add nexchat-gemini-api-key --data-file=-
gcloud run services update nexchat --region us-central1   # picks up :latest
```

## Logs

```bash
gcloud run services logs read nexchat --region us-central1 --limit 100
```

## 🔐 Security notes

- The service role key stays on the server. The browser only ever receives a signed URL that can upload one file to one path, and the URL expires.
- The staging bucket is **private**; staged files are deleted right after indexing.
- **The app has no login.** Anyone with the URL can upload, ask questions and delete documents, which also spends your Gemini quota. For anything beyond a demo, put it behind authentication (for example Cloud Run IAM or Identity-Aware Proxy), or add an access key.
