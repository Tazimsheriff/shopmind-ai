# 🛍️ ShopMind AI — Intelligent Retail Shopping Assistant

> **AMD Slingshot Hackathon — Retail & E-commerce Vertical**

ShopMind AI is a full-stack intelligent shopping assistant that combines **Gemini 1.5 Flash**, **Firestore**, and proven retail data science techniques (RFM segmentation, market basket analysis, dynamic pricing) to deliver a personalised shopping experience.

---

## 📌 Chosen Vertical

**Retail & E-commerce** — Enhancing the shopping experience and optimising retailer operations using data, automation, and personalisation.

---

## 🧠 Approach & Logic

### Premium Retail UX Patterns (Inspired by Leaders)

| Feature | Inspiration | UX Benefit |
|---|---|---|
| **Personalized Discovery** | Amazon | Dynamic "Inspired by history" & "Continue shopping" sections. |
| **Premium Aesthetic** | Apple & Nike | Clean card-based UI, high-contrast typography, and smooth transitions. |
| **AI Guided Discovery** | Sephora | Interactive "Find My Match" quiz to narrow down choices. |
| **Frictionless Checkout** | Shopify/Apple | Minimalist slide-out cart with one-click checkout simulation. |

### Core Intelligence Techniques

| Technique | What It Does | Why It Matters |
|---|---|---|
| **RFM Segmentation** | Scores users by Recency, Frequency, Monetary value | Personalises every interaction based on customer lifetime value |
| **Market Basket Analysis** | Association rules: "customers who bought X also bought Y" | Cross-sells relevant products, increases average order value |
| **Dynamic Pricing** | Adjusts prices ±20% based on stock level + demand | Maximises margins on high-demand items, clears slow movers |

### AI Layer (Gemini 1.5 Flash)

The chat assistant uses a structured system prompt that forces Gemini to:
- Extract user intent (budget, category, occasion, recipient)
- Return exactly 3 products from the real catalog
- Detect purchase signals and trigger cart actions
- Adapt tone based on RFM customer segment

---

## 🏗️ Architecture

```
User Browser (index.html)
       │
       ▼
  Chat / Product UI
       │
       ▼
Flask API (Cloud Run)  ←──── Gemini 1.5 Flash (Vertex AI)
       │
       ▼
  Firestore DB
  ├── products/     (catalog)
  ├── chat_logs/    (conversation history)
  └── user_segments/ (RFM scores)
```

### Google Services Used

| Service | Purpose |
|---|---|
| **Gemini 1.5 Flash** | Powers the AI chat assistant and product recommendations |
| **Firestore** | Stores product catalog, user sessions, RFM scores |
| **Cloud Run** | Hosts the Flask backend — auto-scales to zero |
| **Google Analytics 4** | Tracks product views, add-to-cart events, checkout |

---

## ⚙️ How It Works — Step by Step

1. **Page Load** — Frontend fetches `/api/catalog` → renders 20 products with dynamic pricing applied
2. **Segment Detection** — Frontend calls `/api/segment` with order history → backend scores RFM → personalised welcome message shown
3. **User Chats** — Message sent to `/api/chat` → Gemini receives message + full catalog → returns structured JSON with message + product recommendations
4. **Product View** — Clicking a product fires `/api/recommend` (market basket) → related products shown in "AI Picks" section
5. **Add to Cart** — Cart persisted in localStorage → GA4 event fired → basket recs refresh
6. **Dynamic Pricing** — Every product render calls `dynamic_price()` → badge and adjusted price shown in real-time

---

## 📁 File Structure

```
shopmind/
├── frontend/
│   └── index.html          ← Single-file SPA (HTML + CSS + JS)
├── backend/
│   ├── main.py             ← Flask API (all routes)
│   ├── requirements.txt
│   ├── Dockerfile
│   ├── .env.example
│   └── tests/
│       └── test_api.py     ← pytest test suite
├── deploy.sh               ← One-command Google Cloud deploy
└── README.md
```

---

## 🚀 Setup & Deployment

### Prerequisites
- Google Cloud account with billing enabled (credits applied)
- `gcloud` CLI installed and authenticated
- Python 3.11+

### Step 1 — Clone & Configure

```bash
git clone https://github.com/Tazimsheriff/shopmind-ai.git
cd shopmind-ai

# Copy and fill in your credentials
cp backend/.env.example backend/.env
# Edit backend/.env:
#   GEMINI_API_KEY=your_key_from_aistudio.google.com
#   GCP_PROJECT_ID=your_gcp_project_id
```

### Step 2 — Get Your Gemini API Key

1. Go to [aistudio.google.com](https://aistudio.google.com)
2. Click **Get API Key** → **Create API key**
3. Copy it into `backend/.env`

### Step 3 — Deploy to Google Cloud (One Command)

```bash
chmod +x deploy.sh
./deploy.sh
```

This script will:
- Enable required Google Cloud APIs
- Deploy backend to Cloud Run
- Update frontend with the live Cloud Run URL
- Print your live deployment URL

### Step 4 — Deploy Frontend to Cloud Run (Static)

```bash
# The deploy script handles this, but manually:
gcloud run deploy shopmind-frontend \
  --source ./frontend \
  --region us-central1 \
  --allow-unauthenticated
```

### Step 5 — Run Tests

```bash
cd backend
pip install -r requirements.txt pytest
pytest tests/ -v
```

---

## 🔐 Security

- All API keys stored in environment variables — never hardcoded
- Input sanitisation: HTML stripped, length limited to 500 chars
- Rate limiting: 20 requests/minute per IP on chat endpoint
- CORS configured (restrict to your domain in production)
- `.gitignore` excludes `.env` and credential files

---

## ♿ Accessibility

- All interactive elements have ARIA labels
- Keyboard navigable (Enter to send chat, Tab through filters)
- Color contrast ratio > 4.5:1 throughout
- Screen reader announcements for cart updates and chat responses (`aria-live`)
- Semantic HTML: `<header>`, `<main>`, `<aside>`, `<article>`, `<role>` attributes

---

## 🧪 Testing

```bash
pytest tests/test_api.py -v

# Tests cover:
# ✓ Health endpoint
# ✓ Catalog returns 20 products with dynamic pricing
# ✓ Dynamic pricing — high demand, clearance, standard
# ✓ RFM segmentation — New, Champion, Lost users
# ✓ Market basket — correct recs, no cart duplicates
# ✓ All API endpoints with valid + invalid inputs
# ✓ Input validation (empty message, wrong types)
```

---

## 📊 Assumptions

- Product catalog is static (20 products) for the demo — production would sync from a real POS/ERP
- Order history is mocked for RFM demo — production would use real authenticated user sessions
- Prices are in Indian Rupees (₹) — configurable
- No real payment gateway integrated (out of scope for hackathon)
- Dynamic pricing uses view counts as a demand proxy — production would use real sales velocity

---

## 🌐 Live Demo

- **Frontend:** `https://shopmind-frontend-XXXX-uc.a.run.app`
- **API Health:** `https://shopmind-api-XXXX-uc.a.run.app/`

---

## 👤 Author

Built for AMD Slingshot Hackathon — Retail & E-commerce Vertical
