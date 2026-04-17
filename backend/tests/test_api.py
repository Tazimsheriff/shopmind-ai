"""
ShopMind AI - Test Suite
Run: pytest tests/ -v
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import json
import pytest
from unittest.mock import patch, MagicMock

# Patch Firestore and Gemini before importing app
with patch("google.cloud.firestore.Client"), \
     patch("google.generativeai.configure"), \
     patch("google.generativeai.GenerativeModel"):
    from main import app, dynamic_price, rfm_segment, basket_recommendations, CATALOG

@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


# ── Health Check ──────────────────────────────────────────────────────────────

def test_health_endpoint(client):
    res = client.get("/")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "ok"
    assert data["service"] == "ShopMind AI"


# ── Catalog ───────────────────────────────────────────────────────────────────

def test_catalog_returns_products(client):
    res = client.get("/api/catalog")
    assert res.status_code == 200
    data = res.get_json()
    assert "products" in data
    assert data["count"] == 20
    # Every product must have dynamic pricing fields
    for p in data["products"]:
        assert "final_price" in p
        assert "original_price" in p


# ── Dynamic Pricing ───────────────────────────────────────────────────────────

def test_dynamic_price_high_demand():
    """Low stock + high views → price should increase."""
    product = {"id": "p1", "name": "Test", "price": 1000, "stock": 3, "views": 450}
    result  = dynamic_price(product)
    assert result["final_price"] > result["original_price"]
    assert result["badge"] == "🔥 High Demand"


def test_dynamic_price_clearance():
    """High stock + low views → price should decrease."""
    product = {"id": "p2", "name": "Test", "price": 1000, "stock": 80, "views": 50}
    result  = dynamic_price(product)
    assert result["final_price"] < result["original_price"]
    assert result["badge"] == "💰 Clearance"


def test_dynamic_price_standard():
    """Medium stock + medium views → no price change."""
    product = {"id": "p3", "name": "Test", "price": 1000, "stock": 30, "views": 200}
    result  = dynamic_price(product)
    assert result["final_price"] == result["original_price"]
    assert result["badge"] is None


def test_price_endpoint(client):
    res = client.post("/api/price",
                      data=json.dumps({"product_id": "p1"}),
                      content_type="application/json")
    assert res.status_code == 200
    data = res.get_json()
    assert "final_price" in data
    assert "original_price" in data


def test_price_endpoint_invalid(client):
    res = client.post("/api/price",
                      data=json.dumps({"product_id": "invalid"}),
                      content_type="application/json")
    assert res.status_code == 404


# ── RFM Segmentation ──────────────────────────────────────────────────────────

def test_rfm_new_user():
    result = rfm_segment([])
    assert result["segment"] == "New"


def test_rfm_champion():
    orders = [
        {"date": "2025-04-15", "total": 5000},
        {"date": "2025-04-10", "total": 4000},
        {"date": "2025-04-05", "total": 3000},
        {"date": "2025-03-20", "total": 2500},
        {"date": "2025-03-10", "total": 2000},
        {"date": "2025-02-28", "total": 1500},
        {"date": "2025-02-15", "total": 1200},
        {"date": "2025-02-01", "total": 1000},
        {"date": "2025-01-20", "total": 900},
        {"date": "2025-01-10", "total": 800},
    ]
    result = rfm_segment(orders)
    assert result["segment"] in ("Champion", "Loyal")
    assert "scores" in result
    assert result["scores"]["total"] >= 10


def test_rfm_lost_user():
    orders = [{"date": "2023-01-01", "total": 200}]
    result = rfm_segment(orders)
    assert result["segment"] in ("Lost", "At Risk")


def test_rfm_segment_endpoint(client):
    payload = {
        "user_id": "test_user_123",
        "orders":  [{"date": "2025-04-10", "total": 3000}],
    }
    res = client.post("/api/segment",
                      data=json.dumps(payload),
                      content_type="application/json")
    assert res.status_code == 200
    data = res.get_json()
    assert "segment" in data
    assert "message" in data


# ── Market Basket ─────────────────────────────────────────────────────────────

def test_basket_recommendations():
    recs = basket_recommendations(["p7"])   # running shoes
    ids  = [r["id"] for r in recs]
    # Should recommend bottle, mat, or watch
    assert any(i in ids for i in ["p9", "p8", "p14"])


def test_basket_no_dupes():
    """Recommendations must not include items already in cart."""
    cart = ["p7", "p9"]
    recs = basket_recommendations(cart)
    rec_ids = [r["id"] for r in recs]
    for cid in cart:
        assert cid not in rec_ids


def test_basket_endpoint(client):
    res = client.post("/api/recommend",
                      data=json.dumps({"cart_ids": ["p1", "p7"]}),
                      content_type="application/json")
    assert res.status_code == 200
    data = res.get_json()
    assert "recommendations" in data


def test_basket_empty_cart(client):
    res = client.post("/api/recommend",
                      data=json.dumps({"cart_ids": []}),
                      content_type="application/json")
    assert res.status_code == 200
    data = res.get_json()
    assert data["count"] == 0


# ── Input Validation ──────────────────────────────────────────────────────────

def test_chat_empty_message(client):
    res = client.post("/api/chat",
                      data=json.dumps({"message": ""}),
                      content_type="application/json")
    assert res.status_code == 400


def test_chat_missing_body(client):
    res = client.post("/api/chat",
                      data="",
                      content_type="application/json")
    assert res.status_code == 400


def test_basket_invalid_type(client):
    res = client.post("/api/recommend",
                      data=json.dumps({"cart_ids": "not-a-list"}),
                      content_type="application/json")
    assert res.status_code == 400
