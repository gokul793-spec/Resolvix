from __future__ import annotations
import os
from datetime import datetime
from pathlib import Path
from threading import RLock

import firebase_admin
from firebase_admin import credentials, firestore

from app.config import settings

_db = None
_firebase_ready = False


def init_firebase():
    global _db, _firebase_ready
    if _firebase_ready:
        return _db
    try:
        if firebase_admin._apps:
            app = firebase_admin.get_app()
        elif settings.firebase_service_account_path:
            path = Path(settings.firebase_service_account_path)
            if not path.exists():
                raise RuntimeError(f"Firebase service account not found: {path}")
            app = firebase_admin.initialize_app(credentials.Certificate(str(path)))
        elif settings.firebase_project_id:
            app = firebase_admin.initialize_app(
                credentials.ApplicationDefault(),
                {"projectId": settings.firebase_project_id},
            )
        else:
            return None
        _db = firestore.client(app)
        _firebase_ready = True
        return _db
    except Exception as exc:
        print(f"Firebase not initialized: {exc}")
        return None


class MemoryStore:
    def __init__(self):
        self.data = {}
        self.lock = RLock()

    def collection(self, name):
        return Collection(self, name)


class Collection:
    def __init__(self, store, name):
        self.store = store
        self.name = name
        self.store.data.setdefault(name, {})

    def document(self, document_id=None):
        import uuid
        if document_id is None:
            document_id = str(uuid.uuid4())
        return Document(self.store, self.name, document_id)

    def stream(self):
        with self.store.lock:
            return [Snapshot(doc_id, data) for doc_id, data in self.store.data[self.name].items()]

    def where(self, field, operator, value):
        if operator != "==":
            raise NotImplementedError("MemoryStore supports equality filters only.")
        return Query(self.store, self.name, [(field, value)])

    def get(self):
        return self.stream()


class Query:
    def __init__(self, store, name, filters):
        self.store = store
        self.name = name
        self.filters = filters

    def where(self, field, operator, value):
        if operator != "==":
            raise NotImplementedError("MemoryStore supports equality filters only.")
        return Query(self.store, self.name, self.filters + [(field, value)])

    def stream(self):
        with self.store.lock:
            return [
                Snapshot(doc_id, data)
                for doc_id, data in self.store.data.setdefault(self.name, {}).items()
                if all(data.get(field) == value for field, value in self.filters)
            ]


class Document:
    def __init__(self, store, collection, document_id):
        self.store = store
        self.collection = collection
        self.id = document_id

    def set(self, data, merge=False):
        with self.store.lock:
            target = self.store.data.setdefault(self.collection, {})
            if merge:
                target.setdefault(self.id, {}).update(data)
            else:
                target[self.id] = dict(data)

    def get(self):
        with self.store.lock:
            data = self.store.data.setdefault(self.collection, {}).get(self.id)
            return Snapshot(self.id, data) if data is not None else Snapshot(self.id, None)

    def collection(self, name):
        raise NotImplementedError

    def update(self, data):
        self.set(data, merge=True)


class Snapshot:
    def __init__(self, document_id, data):
        self.id = document_id
        self._data = data
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data or {})


memory_store = MemoryStore()
db = init_firebase() or memory_store


def now_iso():
    return datetime.utcnow().isoformat() + "Z"
