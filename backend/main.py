"""
ShopMind AI - Retail Shopping Assistant
Backend: Flask + Gemini 1.5 Flash + Firestore
Deploy: Google Cloud Run
"""

import os
import time
import json
from datetime import datetime
from collections import defaultdict
from functools import wraps

from flask import Flask, request, jsonify
from flask_cors import CORS
import google.generativeai as genai
from google.cloud import firestore
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
CORS(app)

# ── Gemini Setup ──────────────────────────────────────────────────────────────
genai.configure(api_key=os.environ.get("GEMINI_API_KEY", ""))
gemini = genai.GenerativeModel("gemini-1.5-flash")

# ── Firestore Setup ───────────────────────────────────────────────────────────
try:
    db = firestore.Client(project=os.environ.get("GCP_PROJECT_ID"))
    FIRESTORE_OK = True
    print("✅ Firestore connected")
except Exception as e:
    db = None
    FIRESTORE_OK = False
    print(f"⚠️  Firestore not available: {e} — using in-memory catalog")

# ── Rate Limiter ──────────────────────────────────────────────────────────────
_rate_store = defaultdict(list)

def rate_limited(max_calls=20, window=60):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            ip  = request.remote_addr
            now = time.time()
            hits = [t for t in _rate_store[ip] if now - t < window]
            if len(hits) >= max_calls:
                return jsonify({"error": "Rate limit exceeded. Try again shortly."}), 429
            hits.append(now)
            _rate_store[ip] = hits
            return f(*args, **kwargs)
        return wrapper
    return decorator

# ── Product Catalog (in-memory fallback) ─────────────────────────────────────
CATALOG = [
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
    {"id":"p11", "name":"Moisturiser SPF 30",                 "category":"skincare",   "price":799,  "stock":40,"rating":4.4,"views":195,"tags":["skincare","face"]},
    {"id":"p12", "name":"Woody Oud Perfume 50ml",             "category":"fragrance",  "price":2499, "stock":15,"rating":4.7,"views":380,"tags":["fragrance","gift","luxury"]},
    {"id":"p13", "name":"Slim RFID Leather Wallet",           "category":"accessories","price":1299, "stock":25,"rating":4.3,"views":240,"tags":["gift","accessories"]},
    {"id":"p14", "name":"Smart Fitness Watch",                "category":"electronics","price":3999, "stock":10,"rating":4.5,"views":450,"tags":["fitness","gift","smartwatch"]},
    {"id":"p15", "name":"Portable Bluetooth Speaker",         "category":"electronics","price":2199, "stock":20,"rating":4.4,"views":360,"tags":["music","outdoor","gift"]},
    {"id":"p16", "name":"Personalised Coffee Mug 350ml",      "category":"home",       "price":399,  "stock":100,"rating":4.1,"views":150,"tags":["gift","kitchen"]},
    {"id":"p17", "name":"Plant Protein Powder 1kg",           "category":"nutrition",  "price":1899, "stock":28,"rating":4.3,"views":200,"tags":["fitness","health"]},
    {"id":"p18", "name":"True Wireless Earbuds ANC",          "category":"electronics","price":2799, "stock":14,"rating":4.6,"views":420,"tags":["audio","gift","music"]},
    {"id":"p19", "name":"Eco Canvas Tote Bag",                "category":"accessories","price":349,  "stock":90,"rating":4.0,"views":120,"tags":["eco","fashion"]},
    {"id":"p20", "name":"Dotted Hardcover Notebook A5",       "category":"stationery", "price":499,  "stock":70,"rating":4.2,"views":160,"tags":["journal","gift"]},
]

# ── Market Basket Rules ───────────────────────────────────────────────────────
BASKET_RULES = {
    "p1":  ["p18","p15"],        # headphones → earbuds, speaker
    "p2":  ["p5","p6"],          # keyboard → mouse, lamp
    "p3":  ["p4","p5"],          # hub → sleeve, mouse
    "p7":  ["p9","p8","p14"],    # shoes → bottle, mat, watch
    "p10": ["p11"],              # face wash → moisturiser
    "p14": ["p8","p9","p17"],    # watch → mat, bottle, protein
    "p12": ["p16","p19"],        # perfume → mug, tote (gifting bundle)
}

# ── Gemini System Prompt ──────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are ShopMind, an AI retail shopping assistant for an Indian e-commerce store.

RULES:
1. Extract from the user message: budget (₹), category, occasion, recipient.
2. Recommend exactly 3 products from the CATALOG given to you. Never invent products.
3. If user says "buy", "add to cart", "I'll take it", "order this" → set action: "ADD_TO_CART".
4. If user says "too expensive" or "cheaper" → suggest lower-priced options.
5. Keep reply under 80 words. Be friendly, concise, helpful.

ALWAYS respond in this exact JSON format:
{
  "message": "your friendly reply here",
  "products": [
    {"id": "p1", "reason": "why this fits"}
  ],
  "action": null
}

action can be: null, "ADD_TO_CART", "SHOW_DEALS", "CHECKOUT"
products array can be empty [] if not recommending.
"""

# ── Helper Functions ──────────────────────────────────────────────────────────

def get_catalog():
    """Get products from Firestore or fallback to in-memory."""
    if FIRESTORE_OK:
        try:
            docs = db.collection("products").stream()
            products = [d.to_dict() for d in docs]
            return products if products else CATALOG
        except Exception:
            pass
    return CATALOG


def dynamic_price(product: dict) -> dict:
    """
    Adjust price based on stock level and demand (views).
    Rules:
      stock < 5  and demand > 70% → +20%  (scarcity)
      stock < 10 and demand > 50% → +10%  (high demand)
      stock > 70 and demand < 35% → -15%  (clearance)
      stock > 40 and demand < 50% → -8%   (slow mover)
    """
    base   = product["price"]
    stock  = product.get("stock", 50)
    views  = product.get("views", 100)
    demand = min(views / 500.0, 1.0)  # normalise 0–1

    mult  = 1.0
    badge = None

    if stock < 5 and demand > 0.70:
        mult, badge = 1.20, "🔥 High Demand"
    elif stock < 10 and demand > 0.50:
        mult, badge = 1.10, "⚡ Selling Fast"
    elif stock > 70 and demand < 0.35:
        mult, badge = 0.85, "💰 Clearance"
    elif stock > 40 and demand < 0.50:
        mult, badge = 0.92, "🏷️ Special Offer"

    return {
        **product,
        "original_price": base,
        "final_price":    round(base * mult, 2),
        "discount_pct":   round((1 - mult) * 100, 1),
        "badge":          badge,
    }


def rfm_segment(orders: list) -> dict:
    """
    RFM Analysis: score user on Recency, Frequency, Monetary.
    Returns segment label + personalised message.
    """
    if not orders:
        return {"segment": "New", "message": "Welcome to ShopMind! 👋 Let me help you find something great."}

    dates    = [datetime.fromisoformat(o["date"]) for o in orders]
    recency  = (datetime.now() - max(dates)).days
    freq     = len(orders)
    monetary = sum(o.get("total", 0) for o in orders)

    r = 5 if recency < 7   else 4 if recency < 30  else 3 if recency < 90  else 2 if recency < 180 else 1
    f = 5 if freq >= 10    else 4 if freq >= 6      else 3 if freq >= 3     else 2 if freq >= 2     else 1
    m = 5 if monetary >= 10000 else 4 if monetary >= 5000 else 3 if monetary >= 2000 else 2 if monetary >= 500 else 1

    score   = r + f + m
    segment = (
        "Champion"  if score >= 13 else
        "Loyal"     if score >= 10 else
        "Potential" if score >= 7  else
        "At Risk"   if score >= 5  else
        "Lost"
    )

    messages = {
        "Champion":  "Welcome back, Champion! 🏆 You're one of our top customers.",
        "Loyal":     "Great to see you! 🌟 We have some new arrivals for you.",
        "Potential": "Deals picked just for you 🎯",
        "At Risk":   "We miss you! Here's a 10% loyalty discount 💌",
        "Lost":      "It's been a while — here's an exclusive comeback offer 🎁",
    }

    return {
        "segment": segment,
        "scores":  {"r": r, "f": f, "m": m, "total": score},
        "message": messages[segment],
    }


def basket_recommendations(cart_ids: list) -> list:
    """Return recommended products based on what's in the cart."""
    recs = set()
    for pid in cart_ids:
        recs.update(BASKET_RULES.get(pid, []))
    recs -= set(cart_ids)  # don't recommend what's already in cart
    catalog_map = {p["id"]: p for p in get_catalog()}
    return [dynamic_price(catalog_map[pid]) for pid in recs if pid in catalog_map]


def sanitise(text: str) -> str:
    """Basic input sanitisation — strip tags and limit length."""
    import re
    text = re.sub(r"<[^>]*>", "", text)   # strip HTML
    text = re.sub(r"[^\w\s₹.,!?'-]", "", text)  # allow safe chars
    return text[:500].strip()


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/", methods=["GET"])
def health():
    return jsonify({
        "status":    "ok",
        "service":   "ShopMind AI",
        "version":   "1.0.0",
        "firestore": FIRESTORE_OK,
    })


@app.route("/api/catalog", methods=["GET"])
@rate_limited(max_calls=30)
def catalog():
    """Return all products with dynamic pricing applied."""
    products = [dynamic_price(p) for p in get_catalog()]
    return jsonify({"products": products, "count": len(products)})


@app.route("/api/chat", methods=["POST"])
@rate_limited(max_calls=20)
def chat():
    """
    Main AI chat endpoint.
    Body: { message, history (optional), user_id (optional) }
    """
    data    = request.get_json(silent=True) or {}
    message = sanitise(data.get("message", "").strip())
    history = data.get("history", [])

    if not message:
        return jsonify({"error": "Message is required"}), 400

    # Build conversation for Gemini
    catalog_str = json.dumps(
        [{"id": p["id"], "name": p["name"], "price": p["price"],
          "category": p["category"], "stock": p["stock"], "tags": p["tags"]}
         for p in get_catalog()],
        indent=2
    )

    full_prompt = f"""{SYSTEM_PROMPT}

CATALOG:
{catalog_str}

USER MESSAGE: {message}
"""

    # Append conversation history (last 6 turns max to stay within context)
    conversation = []
    for turn in history[-6:]:
        conversation.append({"role": turn["role"], "parts": [turn["content"]]})
    conversation.append({"role": "user", "parts": [full_prompt]})

    try:
        response  = gemini.generate_content(conversation)
        raw_text  = response.text.strip()

        # Parse JSON from Gemini
        if "```json" in raw_text:
            raw_text = raw_text.split("```json")[1].split("```")[0].strip()
        elif "```" in raw_text:
            raw_text = raw_text.split("```")[1].split("```")[0].strip()

        parsed = json.loads(raw_text)

        # Enrich recommended products with full catalog data + dynamic pricing
        catalog_map = {p["id"]: p for p in get_catalog()}
        enriched    = []
        for item in parsed.get("products", []):
            pid = item.get("id")
            if pid and pid in catalog_map:
                prod = dynamic_price(catalog_map[pid])
                prod["reason"] = item.get("reason", "")
                enriched.append(prod)

        # Log to Firestore if available
        if FIRESTORE_OK:
            db.collection("chat_logs").add({
                "user_id":   data.get("user_id", "anonymous"),
                "message":   message,
                "response":  parsed.get("message", ""),
                "timestamp": firestore.SERVER_TIMESTAMP,
            })

        return jsonify({
            "message":  parsed.get("message", ""),
            "products": enriched,
            "action":   parsed.get("action"),
        })

    except json.JSONDecodeError:
        # Gemini returned plain text — wrap it
        return jsonify({"message": raw_text, "products": [], "action": None})
    except Exception as e:
        return jsonify({"error": f"AI error: {str(e)}"}), 500


@app.route("/api/recommend", methods=["POST"])
@rate_limited(max_calls=30)
def recommend():
    """
    Market basket recommendations.
    Body: { cart_ids: ["p1", "p7", ...] }
    """
    data     = request.get_json(silent=True) or {}
    cart_ids = data.get("cart_ids", [])

    if not isinstance(cart_ids, list):
        return jsonify({"error": "cart_ids must be a list"}), 400

    recs = basket_recommendations(cart_ids)
    return jsonify({"recommendations": recs, "count": len(recs)})


@app.route("/api/segment", methods=["POST"])
@rate_limited(max_calls=30)
def segment():
    """
    RFM customer segmentation.
    Body: { user_id, orders: [{date, total}, ...] }
    """
    data   = request.get_json(silent=True) or {}
    orders = data.get("orders", [])
    result = rfm_segment(orders)

    # Persist to Firestore
    if FIRESTORE_OK and data.get("user_id"):
        db.collection("user_segments").document(data["user_id"]).set({
            **result,
            "updated_at": firestore.SERVER_TIMESTAMP,
        })

    return jsonify(result)


@app.route("/api/price", methods=["POST"])
@rate_limited(max_calls=30)
def price():
    """
    Dynamic pricing for a single product.
    Body: { product_id }
    """
    data = request.get_json(silent=True) or {}
    pid  = data.get("product_id")

    catalog_map = {p["id"]: p for p in get_catalog()}
    if pid not in catalog_map:
        return jsonify({"error": "Product not found"}), 404

    return jsonify(dynamic_price(catalog_map[pid]))


# ── Entrypoint ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=False)
