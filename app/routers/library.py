"""Paginated archive with local search and review queues."""
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, or_
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import Correspondent, Document, DocType, Tag
from ..services.auth_service import require_permission_flexible

router = APIRouter(dependencies=[Depends(require_permission_flexible("documents.read"))])


@router.get("/")
def library(q: str = Query("", max_length=200),
            queue: Literal["all", "review", "overdue", "failed", "tax"] = "all",
            order: Literal["new", "old", "title"] = "new",
            page: int = Query(1, ge=1), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    queues = {
        "review": Document.is_approved.is_(False),
        "overdue": Document.reminder_date < now,
        "failed": or_(*(field.in_(("failed", "error")) for field in
                        (Document.ocr_status, Document.ai_status, Document.vector_status))),
        "tax": Document.is_tax_relevant.is_(True),
    }
    query = db.query(Document)
    for word in q.split(maxsplit=11):
        # Treat % and _ as literal characters, including in file names.
        def contains(field):
            return field.icontains(word, autoescape=True)
        query = query.filter(or_(
            *(contains(f) for f in (Document.title, Document.original_filename, Document.notes,
                                    Document.full_text, Document.summary)),
            Document.correspondent.has(contains(Correspondent.name)),
            Document.doctype.has(contains(DocType.name)),
            Document.tags.any(contains(Tag.name))))
    counts = query.with_entities(func.count(Document.id), *(
        func.count(case((condition, 1))) for condition in queues.values())).one()
    totals = dict(zip(["all", *queues], counts))
    if queue in queues:
        query = query.filter(queues[queue])
    sort = {"new": Document.created_at.desc(), "old": Document.created_at.asc(),
            "title": func.lower(func.coalesce(Document.title, Document.original_filename))}
    page_size = 24
    pages = max(1, (totals[queue] + page_size - 1) // page_size)
    page = min(page, pages)
    docs = (query.options(joinedload(Document.doctype), joinedload(Document.correspondent))
            .order_by(sort[order], Document.id).offset((page-1)*page_size).limit(page_size).all())
    items = []
    for doc in docs:
        state = "Failed" if any(v in ("error", "failed") for v in (
            doc.ocr_status, doc.ai_status, doc.vector_status)) else (
            "Processing" if doc.ocr_status in ("pending", "processing") else (
                "Approved" if doc.is_approved else "Review"))
        items.append({
            "id": doc.id, "title": doc.title or doc.original_filename,
            "filename": doc.original_filename, "date": doc.document_date or doc.created_at,
            "size": doc.file_size, "sender": doc.correspondent.name if doc.correspondent else None,
            "type": doc.doctype.name if doc.doctype else None, "status": state,
            "excerpt": (doc.summary or doc.full_text or doc.notes or "")[:900],
            "reminder": doc.reminder_date, "tax": doc.is_tax_relevant,
        })
    return {"counts": totals, "page": page, "pages": pages, "items": items}
