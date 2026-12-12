# Deploying to Google Cloud Run

The app also runs as a container on [Cloud Run](https://cloud.google.com/run), next to the
Streamlit Community Cloud copy. This is step 3 of
[ADR-0001](adr/0001-keep-streamlit-and-grow-it-step-by-step.md); the own domain and analytics
come after it.

Everything below runs in **Cloud Shell** (the terminal inside the Google Cloud console), so
nothing has to be installed locally: Cloud Build builds the image from the `Dockerfile`.

## Settings, and why

| Setting | Value | Why |
|---|---|---|
| Region | `europe-west1` | Tier 1 price, close to the users, supports domain mappings |
| Memory / CPU | `2Gi` / `1` | a 50 MB CSV read as text needs well over 1 GiB in pandas |
| Max instances | `1` | caps the bill (see below); one instance serves several users |
| Concurrency | `20` | users per instance before a second one would be needed |
| Timeout | `3600` s | Streamlit keeps a WebSocket open; the browser reconnects after it |
| Session affinity | on | keeps a user on the same instance if more are allowed later |
| Upload limit | 30 MB | Cloud Run rejects HTTP/1 requests over 32 MiB (`.streamlit/config.toml`) |

## Cost

Cloud Run charges while a request is open, and an open Streamlit tab keeps a WebSocket
request open. So the cost depends on how long the app is open, not on how many people use it:

- Light use stays inside the monthly free tier.
- The ceiling, with one instance kept busy 24/7 (for example a tab left open), is roughly
  70 USD a month at the time of writing. `--max-instances 1` is what keeps it there.
- Cloud Build and Artifact Registry (the stored images) cost cents; delete old images now and then.

A budget alert only sends emails; it does not stop the service. If an alert arrives, look at
the service and stop it if needed:

```bash
gcloud run services update csv-analyser --region europe-west1 --max-instances 0
```

## First deploy

1. In the [Google Cloud console](https://console.cloud.google.com/), create a project and link
   a billing account.
2. **Billing → Budgets & alerts**: create a budget of 5 EUR with alerts at 50 %, 90 % and 100 %.
3. Open Cloud Shell and run:

```bash
gcloud config set project YOUR_PROJECT_ID
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
git clone https://github.com/jlbou/csv-analyser.git
cd csv-analyser
gcloud run deploy csv-analyser \
  --source . \
  --region europe-west1 \
  --allow-unauthenticated \
  --memory 2Gi --cpu 1 \
  --max-instances 1 \
  --concurrency 20 \
  --timeout 3600 \
  --session-affinity
```

The first build takes a few minutes. At the end the command prints the service URL
(`https://csv-analyser-....run.app`).

If the build fails with a permission error for the Compute Engine default service account
(new projects), grant it the builder role and deploy again:

```bash
PROJECT_ID=$(gcloud config get-value project)
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" \
  --role=roles/run.builder
```

## Updating

```bash
cd ~/csv-analyser && git pull
gcloud run deploy csv-analyser --source . --region europe-west1
```

Settings given in the first deploy are kept; only the code changes.

## Checking it works

- `https://YOUR-URL/_stcore/health` answers `ok`.
- Upload a CSV, look at the charts, download the report.
- Logs: **Cloud Run → csv-analyser → Logs**, or `gcloud run services logs read csv-analyser --region europe-west1`.
