from urllib.parse import urlsplit, urlunsplit

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database.firestore import db, now_iso
from app.api import products, chat, tickets, customers, admin

app = FastAPI(title="Resolvix API", version="1.0.0")

origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
for origin in tuple(origins):
    parsed = urlsplit(origin)
    if parsed.hostname == "localhost":
        loopback_origin = urlunsplit(parsed._replace(netloc=parsed.netloc.replace("localhost", "127.0.0.1", 1)))
        if loopback_origin not in origins:
            origins.append(loopback_origin)
    elif parsed.hostname == "127.0.0.1":
        localhost_origin = urlunsplit(parsed._replace(netloc=parsed.netloc.replace("127.0.0.1", "localhost", 1)))
        if localhost_origin not in origins:
            origins.append(localhost_origin)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(products.router)
app.include_router(chat.router)
app.include_router(tickets.router)
app.include_router(customers.router)
app.include_router(admin.router)


@app.get("/health")
def health():
    from app.database.firestore import _firebase_ready
    return {
        "status": "ok",
        "firebase": "configured" if _firebase_ready else "not_configured",
        "ai_service": "configured" if settings.gemini_api_key.get_secret_value() else "not_configured",
    }
