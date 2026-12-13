from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import SearchRequest, SearchResult, RAGRequest, RAGResponse
from ..services.search_service import SearchService
from ..models import User
from ..services.auth_service import require_permission_flexible

router = APIRouter()

@router.post("/", response_model=SearchResult)
def search_documents(
    search_request: SearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission_flexible("documents.read"))
):
    """Search documents using full-text and/or semantic search"""
    search_service = SearchService(db)
    return search_service.search_documents(search_request, db)

@router.get("/suggestions")
def get_search_suggestions(
    q: str = Query(..., min_length=2, description="Partial query for suggestions"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission_flexible("documents.read"))
):
    """Get search suggestions based on partial query"""
    search_service = SearchService(db)
    return search_service.get_search_suggestions(q, db)

@router.post("/rag", response_model=RAGResponse)
def rag_query(
    rag_request: RAGRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission_flexible("documents.read"))
):
    """Answer questions using RAG (Retrieval-Augmented Generation)"""
    search_service = SearchService(db)
    return search_service.rag_query(rag_request, db)

@router.get("/test-semantic")
def test_semantic_search(
    query: str = Query(..., description="Test query for semantic search"),
    limit: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission_flexible("documents.read"))
):
    """Test endpoint for semantic search functionality"""
    try:
        # Create a simple search request
        search_request = SearchRequest(
            query=query,
            limit=limit,
            use_semantic_search=True
        )
        
        search_service = SearchService(db)
        result = search_service.search_documents(search_request, db)
        
        return {
            "query": query,
            "total_results": result.total_count,
            "documents": [
                {
                    "id": doc.id,
                    "title": doc.title,
                    "filename": doc.filename,
                    "summary": doc.summary[:200] if doc.summary else None
                }
                for doc in result.documents
            ]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Semantic search failed: {str(e)}")

@router.get("/test-fulltext")
def test_fulltext_search(
    query: str = Query(..., description="Test query for full-text search"),
    limit: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission_flexible("documents.read"))
):
    """Test endpoint for full-text search functionality"""
    try:
        # Create a simple search request
        search_request = SearchRequest(
            query=query,
            limit=limit,
            use_semantic_search=False
        )
        
        search_service = SearchService(db)
        result = search_service.search_documents(search_request, db)
        
        return {
            "query": query,
            "total_results": result.total_count,
            "documents": [
                {
                    "id": doc.id,
                    "title": doc.title,
                    "filename": doc.filename,
                    "summary": doc.summary[:200] if doc.summary else None
                }
                for doc in result.documents
            ]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Full-text search failed: {str(e)}")

@router.get("/vector-stats")
def get_vector_db_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission_flexible("documents.read"))
):
    """Get statistics about the vector database"""
    try:
        from ..services.vector_db_service import VectorDBService
        vector_db = VectorDBService(db)
        return vector_db.get_collection_stats()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get vector DB stats: {str(e)}")

@router.post("/rebuild-embeddings")
def rebuild_embeddings(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission_flexible("documents.write"))
):
    """Rebuild all document embeddings (admin function)"""
    from ..models import Document, ProcessingLog
    from ..services.document_processor import DocumentProcessor

    processor = DocumentProcessor(db)
    if processor.ai_service is None:
        raise HTTPException(status_code=409, detail="Configure an embedding provider first.")

    # Replace each vector only after its new embedding has been generated.
    # A provider outage must not clear a working index.
    ids = db.query(Document.id).filter(Document.full_text.isnot(None), Document.full_text != "").all()
    processed = errors = 0
    for (document_id,) in ids:
        doc = db.get(Document, document_id)
        if not doc:
            continue
        try:
            processor._store_embeddings(doc, db)
            processed += 1
        except Exception:
            db.rollback()
            errors += 1
    message = f"Updated {processed} documents, {errors} failed."
    db.add(ProcessingLog(document_id=None, operation="reembedding_complete",
                         status="error" if errors else "success", message=message))
    db.commit()
    return {"message": message, "processed": processed, "errors": errors, "total_documents": len(ids)}
