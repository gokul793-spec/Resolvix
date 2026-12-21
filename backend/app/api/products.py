from typing import Literal

from fastapi import APIRouter, HTTPException

from app.database.firestore import db, now_iso

router = APIRouter(prefix="/api/products", tags=["products"])

SEED_PRODUCTS = [
    {"name":"Pulse Wireless Headphones","description":"Wireless over-ear headphones with long battery life and padded ear cups.","category":"Electronics","price":11913,"currency":"INR","image_url":"https://images.unsplash.com/photo-1505740420928-5e560c06d30e","stock":24,"active":True,"featured":True,"featured_rank":8},
    {"name":"Studio Mechanical Keyboard","description":"A compact mechanical keyboard with tactile switches for work and play.","category":"Electronics","price":8219,"currency":"INR","image_url":"https://images.unsplash.com/photo-1587829741301-dc798b83add3","stock":18,"active":True,"featured":True,"featured_rank":7},
    {"name":"Essential Cotton Overshirt","description":"A relaxed everyday layer made from heavyweight cotton.","category":"Fashion","price":6280,"currency":"INR","image_url":"https://images.unsplash.com/photo-1594938298603-c8148c4dae35","stock":32,"active":True,"featured":True,"featured_rank":6},
    {"name":"Contour Leather Backpack","description":"A streamlined daily backpack with padded laptop storage.","category":"Accessories","price":10343,"currency":"INR","image_url":"https://images.unsplash.com/photo-1553062407-98eeb64c6a62","stock":14,"active":True,"featured":True,"featured_rank":5},
    {"name":"Ceramic Brew Set","description":"A ceramic brew set designed for everyday coffee and tea.","category":"Home and Living","price":4987,"currency":"INR","image_url":"https://images.unsplash.com/photo-1514228742587-6b1558fcca3d","stock":21,"active":True,"featured":False,"featured_rank":4},
    {"name":"Linen Table Collection","description":"Soft linen table textiles for everyday dining.","category":"Home and Living","price":6649,"currency":"INR","image_url":"https://images.unsplash.com/photo-1604014237800-1c9102c219da","stock":16,"active":True,"featured":False,"featured_rank":3},
    {"name":"Botanical Skin Serum","description":"A daily hydrating serum for a simple skincare routine.","category":"Beauty","price":3509,"currency":"INR","image_url":"https://images.unsplash.com/photo-1556228578-8c89e6adf883","stock":40,"active":True,"featured":False,"featured_rank":2},
    {"name":"Minimal Desk Lamp","description":"Adjustable task lighting with a warm neutral finish.","category":"Home and Living","price":8866,"currency":"INR","image_url":"https://images.unsplash.com/photo-1507473885765-e6ed057f782c","stock":12,"active":True,"featured":False,"featured_rank":1},
    {"name":"Pulse Mini Bluetooth Speaker","description":"A compact wireless speaker with room-filling sound for your desk or weekend plans.","category":"Electronics","price":3499,"currency":"INR","image_url":"https://images.unsplash.com/photo-1608043152269-423dbba4e7e1","stock":28,"active":True,"featured":True,"featured_rank":12},
    {"name":"Everyday Running Sneakers","description":"Lightweight everyday sneakers with a cushioned sole for walks and daily commutes.","category":"Fashion","price":5499,"currency":"INR","image_url":"https://images.unsplash.com/photo-1542291026-7eec264c27ff","stock":20,"active":True,"featured":True,"featured_rank":11},
    {"name":"Weekender Travel Duffel","description":"A roomy carry-all bag with practical pockets for short trips and gym days.","category":"Accessories","price":3799,"currency":"INR","image_url":"https://images.unsplash.com/photo-1553062407-98eeb64c6a62","stock":17,"active":True,"featured":True,"featured_rank":10},
    {"name":"Summit Insulated Bottle","description":"A reusable stainless-steel bottle made to keep your drink close throughout the day.","category":"Home and Living","price":1299,"currency":"INR","image_url":"https://images.unsplash.com/photo-1602143407151-7111542de6e8","stock":35,"active":True,"featured":True,"featured_rank":9},
    {"name":"Calm Hydration Moisturizer","description":"A lightweight daily moisturizer for a simple, comfortable skincare routine.","category":"Beauty","price":1149,"currency":"INR","image_url":"https://images.unsplash.com/photo-1608248543803-ba4f8c70ae0b","stock":26,"active":True,"featured":False,"featured_rank":8},
    {"name":"Flow Cork Yoga Mat","description":"A supportive, easy-to-roll mat for stretching and home workouts.","category":"Sports and Outdoors","price":2299,"currency":"INR","image_url":"https://images.unsplash.com/photo-1544367567-0f2fcb009e0b","stock":15,"active":True,"featured":False,"featured_rank":7},
    {"name":"Focus Wireless Mouse","description":"A comfortable wireless mouse with a clean, compact design for work or study.","category":"Electronics","price":1899,"currency":"INR","image_url":"https://images.unsplash.com/photo-1527814050087-3793815479db","stock":22,"active":True,"featured":False,"featured_rank":6},
    {"name":"Soft Knit Throw","description":"A cozy textured throw that adds a warm layer to your sofa or reading corner.","category":"Home and Living","price":2699,"currency":"INR","image_url":"https://images.unsplash.com/photo-1600210492486-724fe5c67fb0","stock":9,"active":True,"featured":False,"featured_rank":5},
]


@router.post("/seed")
def seed_products():
    collection = db.collection("products")
    existing_names = {
        snapshot.to_dict().get("name")
        for snapshot in collection.stream()
    }
    seeded = 0
    for product in SEED_PRODUCTS:
        if product["name"] in existing_names:
            continue
        product = dict(product)
        timestamp = now_iso()
        product["created_at"] = timestamp
        product["updated_at"] = timestamp
        collection.document().set(product)
        existing_names.add(product["name"])
        seeded += 1
    return {
        "seeded": seeded,
        "message": f"Added {seeded} missing products" if seeded else "All sample products already exist",
    }


@router.get("")
def list_products(
    search: str = "",
    category: str = "",
    sort: Literal["all", "newest", "featured"] = "all",
    limit: int = 100,
):
    records = []
    for snapshot in db.collection("products").stream():
        item = snapshot.to_dict()
        item["id"] = snapshot.id
        if item.get("active", True) is False:
            continue
        if search and search.lower() not in f"{item.get('name','')} {item.get('description','')}".lower():
            continue
        if category and item.get("category") != category:
            continue
        records.append(item)
    if sort == "featured":
        records = [item for item in records if item.get("featured")]
        records.sort(key=lambda item: item.get("featured_rank", 0), reverse=True)
    elif sort == "newest":
        records.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    else:
        records.sort(key=lambda item: item.get("featured_rank", 0), reverse=True)
    return {"items": records[:limit], "total": len(records)}


@router.get("/categories")
def categories():
    values = sorted({snapshot.to_dict().get("category") for snapshot in db.collection("products").stream()
                     if snapshot.to_dict().get("category") and snapshot.to_dict().get("active", True) is not False})
    return {"items": values}


@router.get("/{product_id}")
def product_detail(product_id: str):
    snapshot = db.collection("products").document(product_id).get()
    if not snapshot.exists:
        raise HTTPException(status_code=404, detail="Product not found")
    item = snapshot.to_dict()
    if item.get("active", True) is False:
        raise HTTPException(status_code=404, detail="Product not found")
    item["id"] = snapshot.id
    return item
