#!/usr/bin/env bash
# Deploy NeXchat to Google Cloud Run.
#
#   ./deploy.sh <gcp-project-id> [region] [service-name]
#
# Reads settings from .env. API keys go to Secret Manager (never into the
# image or plain env vars); everything else becomes ordinary env vars.
# Uploads go browser -> Supabase Storage, so Cloud Run's 32 MB request limit
# doesn't apply; Cloud Run only serves the UI, Q&A and indexing.
set -euo pipefail

PROJECT="${1:?usage: ./deploy.sh <gcp-project-id> [region] [service-name]}"
REGION="${2:-us-central1}"
SERVICE="${3:-nexchat}"
cd "$(dirname "$0")"
[ -f .env ] || { echo "No .env file found. Copy .env.example to .env and fill it in."; exit 1; }

# Value of KEY from .env, without quotes or trailing "# comments"
env_value() {
  grep -E "^$1=" .env | tail -1 | cut -d= -f2- \
    | sed -E 's/[[:space:]]+#.*$//; s/^[[:space:]]+|[[:space:]]+$//g; s/^["'\'']//; s/["'\'']$//'
}

SECRET_KEYS=(SUPABASE_SERVICE_ROLE_KEY SUPABASE_ANON_KEY GEMINI_API_KEY OPENAI_API_KEY ANTHROPIC_API_KEY)
PLAIN_KEYS=(SUPABASE_URL AI_PROVIDER EMBEDDING_PROVIDER GEMINI_CHAT_MODEL GEMINI_EMBED_MODEL
            OPENAI_CHAT_MODEL OPENAI_EMBED_MODEL ANTHROPIC_CHAT_MODEL APP_TIMEZONE
            MAX_UPLOAD_MB STORAGE_BUCKET)

gcloud config set project "$PROJECT" >/dev/null
echo "› Enabling required APIs…"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com secretmanager.googleapis.com >/dev/null

RUNTIME_SA="$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')-compute@developer.gserviceaccount.com"

# Only ship provider keys the configured providers actually use
PROVIDERS="$(env_value AI_PROVIDER) $(env_value EMBEDDING_PROVIDER)"
needed() {
  case "$1" in
    OPENAI_API_KEY)    [[ "$PROVIDERS" == *openai* ]] ;;
    ANTHROPIC_API_KEY) [[ "$PROVIDERS" == *anthropic* ]] ;;
    GEMINI_API_KEY)    [[ "$PROVIDERS" == *gemini* ]] ;;
    *) true ;;
  esac
}

SECRETS=()
for key in "${SECRET_KEYS[@]}"; do
  needed "$key" || continue
  value="$(env_value "$key")"
  [ -z "$value" ] && continue
  name="nexchat-$(echo "$key" | tr 'A-Z_' 'a-z-')"
  if ! gcloud secrets describe "$name" >/dev/null 2>&1; then
    gcloud secrets create "$name" --replication-policy=automatic >/dev/null
  fi
  printf '%s' "$value" | gcloud secrets versions add "$name" --data-file=- >/dev/null
  gcloud secrets add-iam-policy-binding "$name" --member="serviceAccount:$RUNTIME_SA" \
    --role=roles/secretmanager.secretAccessor >/dev/null
  SECRETS+=("$key=$name:latest")
  echo "› Stored $key in Secret Manager ($name)"
done

ENV_VARS=("ENVIRONMENT=production" "LOG_LEVEL=INFO")
for key in "${PLAIN_KEYS[@]}"; do
  value="$(env_value "$key")"
  [ -n "$value" ] && ENV_VARS+=("$key=$value")
done

join() { local IFS="$1"; shift; echo "$*"; }

echo "› Building and deploying $SERVICE to $REGION (takes a few minutes)…"
# --timeout 3600: indexing a long document streams progress for several minutes
# --memory 1Gi:   PDF parsing, and /tmp on Cloud Run lives in memory
# --max-instances caps cost if the URL gets heavy traffic
gcloud run deploy "$SERVICE" \
  --source . \
  --region "$REGION" \
  --allow-unauthenticated \
  --port 8080 \
  --memory 1Gi \
  --cpu 1 \
  --cpu-boost \
  --timeout 3600 \
  --concurrency 40 \
  --min-instances 0 \
  --max-instances 3 \
  --set-env-vars "^@^$(join @ "${ENV_VARS[@]}")" \
  --set-secrets "$(join , "${SECRETS[@]}")"

URL="$(gcloud run services describe "$SERVICE" --region "$REGION" --format='value(status.url)')"
echo
echo "✓ Deployed: $URL/chat"
curl -fsS "$URL/healthz" && echo
