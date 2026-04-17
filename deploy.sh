#!/bin/bash
# ═══════════════════════════════════════════════════════════════
#  ShopMind AI — Google Cloud Deploy Script
#  Run: chmod +x deploy.sh && ./deploy.sh
# ═══════════════════════════════════════════════════════════════

set -e  # Exit on any error

# ── Colours ──────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
BLUE='\033[0;34m'; BOLD='\033[1m'; NC='\033[0m'

info()    { echo -e "${BLUE}ℹ️  $1${NC}"; }
success() { echo -e "${GREEN}✅ $1${NC}"; }
warn()    { echo -e "${YELLOW}⚠️  $1${NC}"; }
error()   { echo -e "${RED}❌ $1${NC}"; exit 1; }

echo -e "${BOLD}"
echo "  ███████╗██╗  ██╗ ██████╗ ██████╗ ███╗   ███╗██╗███╗   ██╗██████╗ "
echo "  ██╔════╝██║  ██║██╔═══██╗██╔══██╗████╗ ████║██║████╗  ██║██╔══██╗"
echo "  ███████╗███████║██║   ██║██████╔╝██╔████╔██║██║██╔██╗ ██║██║  ██║"
echo "  ╚════██║██╔══██║██║   ██║██╔═══╝ ██║╚██╔╝██║██║██║╚██╗██║██║  ██║"
echo "  ███████║██║  ██║╚██████╔╝██║     ██║ ╚═╝ ██║██║██║ ╚████║██████╔╝"
echo "  ╚══════╝╚═╝  ╚═╝ ╚═════╝ ╚═╝     ╚═╝     ╚═╝╚═╝╚═╝  ╚═══╝╚═════╝ "
echo -e "${NC}"
echo -e "${BOLD}  ShopMind AI — Google Cloud Deployment${NC}"
echo "  ──────────────────────────────────────"
echo ""

# ── Step 0: Check prerequisites ───────────────────────────────────
info "Checking prerequisites..."
command -v gcloud >/dev/null 2>&1 || error "gcloud CLI not found. Install from https://cloud.google.com/sdk"
command -v python3 >/dev/null 2>&1 || error "Python 3 not found"

# ── Step 1: Load .env ─────────────────────────────────────────────
if [ ! -f "backend/.env" ]; then
  error "backend/.env not found. Copy backend/.env.example to backend/.env and fill in your keys."
fi

export $(grep -v '^#' backend/.env | xargs)

[ -z "$GEMINI_API_KEY" ]   && error "GEMINI_API_KEY is not set in backend/.env"
[ -z "$GCP_PROJECT_ID" ]   && error "GCP_PROJECT_ID is not set in backend/.env"

REGION="us-central1"
BACKEND_SVC="shopmind-api"
FRONTEND_SVC="shopmind-frontend"

info "Project: ${BOLD}$GCP_PROJECT_ID${NC}"
info "Region:  ${BOLD}$REGION${NC}"
echo ""

# ── Step 2: Set project ───────────────────────────────────────────
info "Setting active GCP project..."
gcloud config set project "$GCP_PROJECT_ID"
success "Project set"

# ── Step 3: Enable APIs ───────────────────────────────────────────
info "Enabling required Google Cloud APIs (this may take ~1 min on first run)..."
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  firestore.googleapis.com \
  secretmanager.googleapis.com \
  --project="$GCP_PROJECT_ID" \
  --quiet
success "APIs enabled"

# ── Step 4: Store Gemini key in Secret Manager ────────────────────
info "Storing GEMINI_API_KEY in Secret Manager..."
if gcloud secrets describe shopmind-gemini-key --project="$GCP_PROJECT_ID" >/dev/null 2>&1; then
  echo "$GEMINI_API_KEY" | gcloud secrets versions add shopmind-gemini-key --data-file=- --quiet
  info "Secret updated"
else
  echo "$GEMINI_API_KEY" | gcloud secrets create shopmind-gemini-key \
    --data-file=- \
    --replication-policy=automatic \
    --quiet
fi
success "Secret stored"

# ── Step 5: Deploy Backend to Cloud Run ──────────────────────────
info "Deploying backend to Cloud Run..."
gcloud run deploy "$BACKEND_SVC" \
  --source ./backend \
  --region "$REGION" \
  --platform managed \
  --allow-unauthenticated \
  --memory 512Mi \
  --cpu 1 \
  --min-instances 0 \
  --max-instances 5 \
  --timeout 60 \
  --set-env-vars "GCP_PROJECT_ID=$GCP_PROJECT_ID" \
  --set-secrets "GEMINI_API_KEY=shopmind-gemini-key:latest" \
  --quiet

BACKEND_URL=$(gcloud run services describe "$BACKEND_SVC" \
  --region "$REGION" \
  --format 'value(status.url)')

success "Backend deployed: $BACKEND_URL"

# ── Step 6: Inject backend URL into frontend ──────────────────────
info "Updating frontend with backend URL..."
# Replace placeholder in index.html with real Cloud Run URL
sed -i.bak "s|https://shopmind-api-XXXXXXXXXXXX-uc.a.run.app|$BACKEND_URL|g" \
  frontend/index.html
rm -f frontend/index.html.bak
success "Frontend configured"

# ── Step 7: Deploy Frontend to Cloud Run ─────────────────────────
info "Deploying frontend to Cloud Run..."

# Create a minimal Dockerfile for the static frontend
cat > frontend/Dockerfile <<'DOCKEREOF'
FROM nginx:alpine
COPY index.html /usr/share/nginx/html/index.html
EXPOSE 8080
CMD sed -i 's/listen       80/listen       8080/g' /etc/nginx/conf.d/default.conf && nginx -g 'daemon off;'
DOCKEREOF

gcloud run deploy "$FRONTEND_SVC" \
  --source ./frontend \
  --region "$REGION" \
  --platform managed \
  --allow-unauthenticated \
  --memory 256Mi \
  --cpu 1 \
  --min-instances 0 \
  --max-instances 3 \
  --quiet

FRONTEND_URL=$(gcloud run services describe "$FRONTEND_SVC" \
  --region "$REGION" \
  --format 'value(status.url)')

# Cleanup frontend Dockerfile (keep repo clean)
rm -f frontend/Dockerfile
success "Frontend deployed: $FRONTEND_URL"

# ── Step 8: Seed Firestore with product catalog ───────────────────
info "Seeding Firestore product catalog..."
python3 - <<PYEOF
import os, json
os.environ['GCP_PROJECT_ID'] = '$GCP_PROJECT_ID'
try:
    from google.cloud import firestore
    db = firestore.Client(project='$GCP_PROJECT_ID')
    catalog = [
        {"id":"p1",  "name":"Wireless Noise-Cancelling Headphones","category":"electronics","price":4999, "stock":12,"rating":4.5,"views":320,"tags":["audio","music","gift"]},
        {"id":"p2",  "name":"Mechanical Gaming Keyboard",          "category":"electronics","price":3499, "stock":8, "rating":4.3,"views":210,"tags":["gaming","computer"]},
        {"id":"p3",  "name":"USB-C Hub 7-in-1",                   "category":"electronics","price":1299, "stock":45,"rating":4.2,"views":180,"tags":["laptop","work"]},
        {"id":"p4",  "name":"Laptop Sleeve 15 inch",              "category":"accessories","price":699,  "stock":60,"rating":4.0,"views":140,"tags":["laptop","bag"]},
        {"id":"p5",  "name":"Wireless Ergonomic Mouse",           "category":"electronics","price":1599, "stock":30,"rating":4.4,"views":260,"tags":["computer","office"]},
        {"id":"p6",  "name":"Smart LED Desk Lamp",                "category":"home",       "price":1899, "stock":22,"rating":4.1,"views":170,"tags":["desk","study"]},
        {"id":"p7",  "name":"Running Shoes Men",                  "category":"footwear",   "price":2999, "stock":18,"rating":4.6,"views":400,"tags":["sports","fitness","gift"]},
        {"id":"p8",  "name":"Yoga Mat Premium Non-Slip",          "category":"fitness",    "price":1199, "stock":35,"rating":4.5,"views":290,"tags":["fitness","yoga"]},
        {"id":"p9",  "name":"Stainless Steel Water Bottle 1L",    "category":"fitness",    "price":599,  "stock":80,"rating":4.3,"views":310,"tags":["fitness","eco"]},
        {"id":"p10", "name":"Vitamin C Face Wash",                "category":"skincare",   "price":449,  "stock":55,"rating":4.2,"views":220,"tags":["skincare","gift"]},
    ]
    batch = db.batch()
    for p in catalog:
        ref = db.collection('products').document(p['id'])
        batch.set(ref, p)
    batch.commit()
    print('  ✅ Firestore seeded with', len(catalog), 'products')
except Exception as e:
    print('  ⚠️  Firestore seed skipped:', e)
PYEOF

# ── Step 9: Verify deployment ─────────────────────────────────────
info "Verifying backend health..."
HTTP_STATUS=$(curl -s -o /dev/null -w "%{http_code}" "$BACKEND_URL/")
if [ "$HTTP_STATUS" = "200" ]; then
  success "Backend health check passed (HTTP $HTTP_STATUS)"
else
  warn "Backend returned HTTP $HTTP_STATUS — check Cloud Run logs"
fi

# ── Done ──────────────────────────────────────────────────────────
echo ""
echo -e "${GREEN}${BOLD}═══════════════════════════════════════════════${NC}"
echo -e "${GREEN}${BOLD}  🎉 DEPLOYMENT COMPLETE!${NC}"
echo -e "${GREEN}${BOLD}═══════════════════════════════════════════════${NC}"
echo ""
echo -e "  ${BOLD}Frontend (App):${NC}  $FRONTEND_URL"
echo -e "  ${BOLD}Backend (API):${NC}   $BACKEND_URL"
echo -e "  ${BOLD}API Health:${NC}      $BACKEND_URL/"
echo ""
echo -e "  ${BOLD}Useful Commands:${NC}"
echo "  View logs:   gcloud run services logs read $BACKEND_SVC --region $REGION"
echo "  Open app:    open $FRONTEND_URL"
echo ""
echo -e "  ${YELLOW}📝 Add to README — update the Live Demo section with:${NC}"
echo -e "  Frontend: $FRONTEND_URL"
echo -e "  API:      $BACKEND_URL"
echo ""
