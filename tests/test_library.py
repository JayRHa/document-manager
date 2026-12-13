from datetime import datetime, timedelta
from types import SimpleNamespace

import bcrypt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.middleware.csrf_middleware import CSRFProtect
from app.models import Document, Tag, User
from app.routers.library import library
from app.services import auth_service, vector_db_service


def test_library_multiword_filters_and_paging():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for i in range(25):
            doc = Document(filename=str(i), original_filename=f"doc{i}.pdf",
                           file_hash=str(i), file_path=str(i), file_size=5,
                           mime_type="application/pdf", is_approved=i > 0)
            if not i:
                doc.tags = [Tag(name="Rent")]
                doc.full_text = "A_30% December"
                doc.reminder_date = datetime(2000, 1, 1)
                doc.is_tax_relevant = True
                doc.ai_status = "failed"
            db.add(doc)
        db.commit()
        data = library("rent december %", "tax", "new", 1, db)
        assert data["counts"] == dict(all=1, tax=1, review=1, overdue=1, failed=1)
        assert data["items"][0]["status"] == "Failed"
        assert not library("A_3_%", "all", "new", 1, db)["items"]
        last = library("", "all", "title", 99, db)
        assert last["page"] == last["pages"] == 2
        assert len(last["items"]) == 1


def test_index_persists_and_preserves_previous_embedding(monkeypatch, tmp_path):
    cfg = SimpleNamespace(data_dir=tmp_path, chroma_collection_name="test")
    monkeypatch.setattr(vector_db_service, "get_settings", lambda db: cfg)
    index = vector_db_service.VectorDBService()
    index.add_document("a", "rent", [1, 0], {"kind": "bill"})
    index.add_document("b", "letter", [0, 1], {"kind": "note"})
    with pytest.raises(ValueError):
        index.update_document("a", "invalid", [0, 0], {})
    reopened = vector_db_service.VectorDBService()
    assert reopened.search_similar([3, 0])[0]["text"] == "rent"
    assert len(reopened.search_similar([3, 0], filters={"kind": "note"})) == 1
    assert not reopened.search_similar([1, 2, 3])
    reopened.delete_document("b")
    assert index.get_collection_stats()["document_count"] == 1


def test_password_compatibility_and_expiry(monkeypatch):
    user = User(hashed_password=bcrypt.hashpw(b"old", bcrypt.gensalt(rounds=4)).decode())
    assert user.verify_password("old")
    user.set_password("new")
    assert user.hashed_password.startswith("$argon2")
    assert user.verify_password("new") and not user.verify_password("old")
    monkeypatch.setattr(auth_service, "get_secret_key", lambda db: "x" * 48)
    auth = auth_service.AuthService(None)
    assert auth.verify_token(auth.create_access_token({"sub": "reader"})) == "reader"
    assert auth.verify_token(auth.create_access_token({"sub": "reader"}, timedelta(days=-1))) is None


def test_token_endpoint_and_middleware_share_state():
    app = FastAPI()
    CSRFProtect(app, secure=False)

    @app.post("/save")
    def save():
        return {"ok": True}

    with TestClient(app) as client:
        assert client.post("/save").status_code == 403
        token = client.get("/api/csrf-token").json()["csrf_token"]
        assert client.post("/save").status_code == 403
        for _ in range(2):
            assert client.post("/save", headers={"X-CSRF-Token": token}).is_success
            assert client.get("/api/csrf-token").json()["csrf_token"] == token
