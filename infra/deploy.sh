#!/usr/bin/env bash
# One-command deploy. Safe to re-run: existing resources are reused, images are rebuilt and redeployed.
set -euo pipefail
cd "$(dirname "$0")/.."

PROJECT=complaint-intel
REGION=us-central1
REPO=complaint-intel
BUCKET=$(grep '^BUCKET=' .env | cut -d= -f2)
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')
IMG="$REGION-docker.pkg.dev/$PROJECT/$REPO"
APP_SA="app-runtime@$PROJECT.iam.gserviceaccount.com"
PIPE_SA="pipeline-runner@$PROJECT.iam.gserviceaccount.com"
SCHED_SA="pipeline-scheduler@$PROJECT.iam.gserviceaccount.com"
BUILD_SA="$PROJECT_NUMBER-compute@developer.gserviceaccount.com"

step() { echo; echo "=== $*"; }
bind() {
  gcloud projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:$1" --role="$2" \
    --condition=None --quiet >/dev/null
  echo "  $2 -> ${1%%@*}"
}

[ -n "$BUCKET" ] || { echo "BUCKET missing from .env"; exit 1; }

step "1/7 Service accounts (least privilege: app reads, pipeline writes, scheduler only triggers)"
for sa in app-runtime pipeline-runner pipeline-scheduler; do
  gcloud iam service-accounts describe "$sa@$PROJECT.iam.gserviceaccount.com" >/dev/null 2>&1 \
    || gcloud iam service-accounts create "$sa" --display-name="$sa"
done

step "2/7 IAM roles"
bind "$APP_SA"  roles/bigquery.jobUser
bind "$APP_SA"  roles/bigquery.dataViewer
bind "$PIPE_SA" roles/bigquery.jobUser
bind "$PIPE_SA" roles/bigquery.dataEditor
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" \
  --member="serviceAccount:$PIPE_SA" --role=roles/storage.objectAdmin --quiet >/dev/null
echo "  roles/storage.objectAdmin on gs://$BUCKET -> pipeline-runner"
bind "$BUILD_SA" roles/artifactregistry.writer
bind "$BUILD_SA" roles/logging.logWriter
bind "$BUILD_SA" roles/storage.objectViewer

step "3/7 Artifact Registry (keeps only the 2 newest images)"
gcloud artifacts repositories describe "$REPO" --location="$REGION" >/dev/null 2>&1 \
  || gcloud artifacts repositories create "$REPO" --repository-format=docker --location="$REGION"
gcloud artifacts repositories set-cleanup-policies "$REPO" --location="$REGION" \
  --policy=infra/ar-cleanup.json --no-dry-run --quiet >/dev/null

step "4/7 Build images in Cloud Build (about 5-8 minutes)"
gcloud builds submit --config=infra/cloudbuild.yaml --substitutions="_IMG=$IMG" .

step "5/7 Deploy the app service"
gcloud run deploy complaint-intel \
  --image="$IMG/app:latest" --region="$REGION" --service-account="$APP_SA" \
  --allow-unauthenticated --min-instances=0 --max-instances=2 \
  --memory=512Mi --cpu=1 --concurrency=40 --set-env-vars="PROJECT=$PROJECT"

step "6/7 Deploy the pipeline job"
gcloud run jobs deploy complaint-pipeline \
  --image="$IMG/pipeline:latest" --region="$REGION" --service-account="$PIPE_SA" \
  --memory=4Gi --cpu=1 --task-timeout=3600 --max-retries=1 \
  --set-env-vars="PROJECT=$PROJECT,BUCKET=$BUCKET,DBT_RUN_CACHE_DISABLED=true"

step "7/7 Daily schedule (06:23 America/New_York)"
gcloud run jobs add-iam-policy-binding complaint-pipeline --region="$REGION" \
  --member="serviceAccount:$SCHED_SA" --role=roles/run.invoker --quiet >/dev/null
URI="https://run.googleapis.com/v2/projects/$PROJECT/locations/$REGION/jobs/complaint-pipeline:run"
if gcloud scheduler jobs describe complaint-pipeline-daily --location="$REGION" >/dev/null 2>&1; then
  ACTION=update
else
  ACTION=create
fi
gcloud scheduler jobs "$ACTION" http complaint-pipeline-daily --location="$REGION" \
  --schedule="23 6 * * *" --time-zone="America/New_York" --uri="$URI" --http-method=POST \
  --oauth-service-account-email="$SCHED_SA"

echo
echo "App URL: $(gcloud run services describe complaint-intel --region="$REGION" --format='value(status.url)')"
