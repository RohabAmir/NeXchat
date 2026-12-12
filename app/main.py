# Copyright 2024
# Directory: yt-rag/app/main.py

"""
FastAPI application for RAG (Retrieval-Augmented Generation) backend.
Provides endpoints for document seeding and question answering with citations.
"""

import asyncio
import json
import logging
import os
import tempfile
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, Response, JSONResponse, StreamingResponse

from .core.config import get_settings
from .core.database import db
from .models.requests import SeedRequest, AnswerRequest
from .models.responses import SeedResponse, AnswerResponse, HealthResponse, ErrorResponse, DocumentInfo
from .services.rag import rag_service
from .services.chat import describe_error
from .services.extractor import ExtractionError
from .services.ingest import ingest_file, UPLOAD_PREFIX
from .services.storage import staging
from .services.analytics import dashboard_stats, question_log_row
from pydantic import BaseModel, Field
from .data.default_documents import DEFAULT_DOCUMENTS

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    # Startup
    logger.info("Starting RAG API application")
    
    try:
        # Initialize database connection
        await db.connect()
        
        # Check database schema
        await db.initialize_schema()

        # Private bucket the browser uploads into (falls back to direct uploads)
        await asyncio.to_thread(staging.ensure_bucket)

        # Optional question log that powers the dashboard's activity panels
        await asyncio.to_thread(db.probe_query_log_sync)
        
        logger.info("Application startup completed successfully")
        
    except Exception as e:
        logger.error(f"Application startup failed: {e}")
        raise
    
    yield
    
    # Shutdown
    logger.info("Shutting down RAG API application")
    await db.disconnect()


# Create FastAPI application
app = FastAPI(
    title="RAG AI Agent Backend",
    description="A minimal, production-ready FastAPI backend demonstrating Retrieval-Augmented Generation (RAG) with vector similarity search.",
    version="1.0.0",
    lifespan=lifespan
)

# Configure CORS for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",  # NextJS default
        "http://localhost:3001",  # Alternative port
        "https://yt-rag.vercel.app",  # Production frontend
        "*"  # Allow all for development (remove in production)
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files for the chat interface
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/chat", tags=["General"])
async def chat_interface():
    """Serve the chat interface."""
    # no-cache: browsers must revalidate so UI updates show up without a hard refresh
    return FileResponse("static/chat.html", headers={"Cache-Control": "no-cache"})


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """Browsers ask for /favicon.ico directly."""
    return FileResponse("static/favicon.ico", media_type="image/x-icon", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/", include_in_schema=False)
@app.get("/dashboard", tags=["General"])
async def dashboard():
    """Serve the dashboard (the app's landing page)."""
    return FileResponse("static/dashboard.html", headers={"Cache-Control": "no-cache"})


@app.get("/api", tags=["General"])
async def api_info():
    """API information."""
    return {
        "message": "Welcome to RAG AI Agent Backend",
        "version": "1.0.0",
        "docs": "/docs",
        "endpoints": {
            "health": "/healthz",
            "seed": "/seed",
            "answer": "/answer",
            "documents": "/documents",
            "config": "/config",
            "dashboard": "/",
            "stats": "/stats",
            "chat_ui": "/chat",
            "greet": "/greet/{name}"
        }
    }


@app.get("/greet/{name}", tags=["General"])
async def greet(name: str):
    """
    Greet endpoint that returns a personalized greeting.
    
    Args:
        name (str): Name of the person to greet
        
    Returns:
        Personalized greeting message
    """
    return {"message": f"Hello, {name}! I think you are great!"}


@app.get("/healthz", response_model=HealthResponse, tags=["Health"])
async def health_check():
    """Health check endpoint with database connectivity test."""
    try:
        # Test database connection
        db_healthy = await db.health_check()
        
        return HealthResponse(
            status="ok" if db_healthy else "degraded",
            database_connected=db_healthy
        )
        
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(
            status_code=503,
            detail=f"Service unavailable: {str(e)}"
        )


@app.get("/config", tags=["General"])
async def get_config():
    """Public, non-secret model configuration for the chat UI."""
    chat_models = {
        "openai": settings.openai_chat_model,
        "anthropic": settings.anthropic_chat_model,
        "gemini": settings.gemini_chat_model,
    }
    embed_models = {
        "openai": settings.openai_embed_model,
        "gemini": settings.gemini_embed_model,
    }
    return {
        "chat_provider": settings.ai_provider,
        "chat_model": chat_models[settings.ai_provider],
        "embedding_provider": settings.embedding_provider,
        "embedding_model": embed_models[settings.embedding_provider],
        "embedding_dimensions": settings.embedding_dimensions,
        "top_k": settings.default_top_k,
        "max_upload_mb": settings.max_upload_mb,
        "storage_uploads": staging.available,
    }


@app.get("/documents", tags=["General"])
async def get_documents():
    """
    Get the default documents used for seeding the knowledge base.
    
    Returns:
        List of default documents with their chunk_id, source, and text
    """
    return {"documents": DEFAULT_DOCUMENTS}


@app.post("/seed", response_model=SeedResponse, tags=["RAG"])
async def seed_documents(request: SeedRequest = SeedRequest()):
    """
    Seed the knowledge base with documents.
    
    If no documents are provided, seeds with default policy/FAQ documents.
    Documents are chunked, embedded, and stored in the vector database.
    """
    try:
        logger.info("Starting document seeding process")
        
        # Convert request documents to the format expected by RAG service
        documents = None
        if request.docs:
            documents = [
                {
                    'chunk_id': doc.chunk_id,
                    'source': doc.source,
                    'text': doc.text
                }
                for doc in request.docs
            ]
        
        # Process documents through RAG pipeline
        inserted_count = await rag_service.seed_documents(documents)
        
        logger.info(f"Seeding completed: {inserted_count} chunks inserted")
        
        return SeedResponse(inserted=inserted_count)
        
    except Exception as e:
        logger.error(f"Seeding failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to seed documents: {str(e)}"
        )


@app.post("/answer", response_model=AnswerResponse, tags=["RAG"])
async def answer_question(request: AnswerRequest):
    """
    Answer a question using RAG (Retrieval-Augmented Generation).
    
    Pipeline:
    1. Embed the query
    2. Vector similarity search to find relevant chunks
    3. Generate answer using LLM with context
    4. Return answer with citations and debug info
    """
    try:
        logger.info(f"Processing query: '{request.query[:100]}...'")
        
        # Process query through RAG pipeline
        result = await rag_service.answer_query(
            query=request.query,
            top_k=request.top_k
        )
        
        # Convert to response model
        response = AnswerResponse(
            text=result['text'],
            citations=result['citations'],
            sources=result.get('sources', []),
            debug={
                'top_doc_ids': result['debug']['top_doc_ids'],
                'latency_ms': result['debug']['latency_ms']
            },
            error=result.get('error')
        )
        
        logger.info(f"Query processed successfully in {result['debug']['latency_ms']}ms")

        if not result.get('error') and db.query_log_available:
            _background(asyncio.to_thread(db.log_query_sync, question_log_row(request.query, result)))
        
        return response
        
    except Exception as e:
        logger.error(f"Query processing failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to process query: {str(e)}"
        )


_tasks: set = set()


def _background(coro) -> None:
    """Fire and forget, keeping a reference so the task isn't garbage-collected."""
    task = asyncio.create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


@app.get("/stats", tags=["Documents"])
async def get_stats():
    """Figures for the dashboard: per-document stats and question activity."""
    try:
        return await asyncio.to_thread(dashboard_stats)
    except Exception as e:
        logger.error(f"Dashboard stats failed: {e}")
        raise HTTPException(500, "Couldn't load dashboard statistics.")


UPLOAD_READ_BLOCK = 1 << 20  # 1 MiB


@app.post("/upload", tags=["Documents"])
async def upload_document(file: UploadFile = File(...)):
    """
    Upload one document and index it into the vector store.

    The file is extracted (PDF, DOCX, PPTX, XLSX, HTML, text…), chunked with
    page/slide locations, embedded and upserted. The response is a stream of
    newline-delimited JSON progress events; the last is `done` or `error`.
    """
    filename = os.path.basename(file.filename or "document")
    limit = settings.max_upload_mb * 1024 * 1024
    if file.size is not None and file.size > limit:
        raise HTTPException(413, f"{filename} is larger than the {settings.max_upload_mb} MB limit.")

    # Copy to disk now: FastAPI closes the upload before a streamed response runs
    fd, tmp_path = tempfile.mkstemp(suffix=os.path.splitext(filename)[1])
    size = 0
    try:
        with os.fdopen(fd, "wb") as out:
            while block := await file.read(UPLOAD_READ_BLOCK):
                size += len(block)
                if size > limit:
                    raise HTTPException(413, f"{filename} is larger than the {settings.max_upload_mb} MB limit.")
                out.write(block)
    except BaseException:
        os.unlink(tmp_path)
        raise
    if size == 0:
        os.unlink(tmp_path)
        raise HTTPException(400, f"{filename} is empty.")

    logger.info(f"Upload received: {filename} ({size / 1024:.0f} KB)")
    return _stream_ingest(tmp_path, filename)


def _ndjson(event: dict) -> str:
    return json.dumps(event) + "\n"


def _stream_ingest(tmp_path: str, filename: str, staged_path: str = None) -> StreamingResponse:
    """Index a file, streaming NDJSON progress; always cleans up the temp (and staged) file."""
    async def events():
        try:
            if staged_path:
                yield _ndjson({"stage": "downloading"})
                try:
                    await staging.download_to(staged_path, tmp_path)
                except FileNotFoundError:
                    yield _ndjson({"stage": "error", "message": "The uploaded file wasn't found in storage. Please upload it again."})
                    return
            async for event in ingest_file(tmp_path, filename):
                yield _ndjson(event)
        except ExtractionError as e:
            yield _ndjson({"stage": "error", "message": str(e)})
        except asyncio.CancelledError:
            logger.info(f"Indexing of {filename} cancelled by client")
            raise
        except Exception as e:
            logger.exception(f"Indexing {filename} failed")
            err = describe_error(e)
            yield _ndjson({"stage": "error", "message": err["message"], "retry_at": err["retry_at"]})
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            if staged_path:
                await asyncio.to_thread(staging.remove, staged_path)

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


class SignUploadRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    size: int = Field(..., ge=0)


class IngestRequest(BaseModel):
    path: str = Field(..., description="Staged storage path returned by /uploads/sign")
    filename: str = Field(..., min_length=1, max_length=255)


@app.post("/uploads/sign", tags=["Documents"])
async def sign_upload(request: SignUploadRequest):
    """
    Step 1 of a storage upload: get a signed URL the browser can PUT the file to.
    The file goes straight to a private Supabase Storage bucket, not through this API.
    """
    if not staging.available:
        raise HTTPException(503, "Storage uploads are unavailable; use POST /upload.")
    filename = os.path.basename(request.filename)
    if request.size == 0:
        raise HTTPException(400, f"{filename} is empty.")
    if request.size > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"{filename} is larger than the {settings.max_upload_mb} MB limit.")
    try:
        return await asyncio.to_thread(staging.create_upload_url, filename)
    except Exception as e:
        logger.error(f"Creating signed upload URL failed: {e}")
        raise HTTPException(502, "Couldn't prepare the upload. Please try again.")


@app.post("/ingest", tags=["Documents"])
async def ingest_staged(request: IngestRequest):
    """
    Step 2 of a storage upload: download the staged file, index it, delete the staged copy.
    Streams the same NDJSON progress events as /upload.
    """
    if not staging.is_staged_path(request.path):
        raise HTTPException(400, "Invalid upload path.")
    filename = os.path.basename(request.filename)
    fd, tmp_path = tempfile.mkstemp(suffix=os.path.splitext(filename)[1])
    os.close(fd)
    return _stream_ingest(tmp_path, filename, staged_path=request.path)


@app.get("/library", response_model=list[DocumentInfo], tags=["Documents"])
async def list_library():
    """List uploaded documents in the knowledge base."""
    try:
        return await asyncio.to_thread(db.list_documents_sync, UPLOAD_PREFIX)
    except Exception as e:
        logger.error(f"Listing documents failed: {e}")
        raise HTTPException(500, "Couldn't load the document library.")


@app.delete("/library/{doc_id}", tags=["Documents"])
async def delete_document(doc_id: str):
    """Remove an uploaded document and all of its chunks."""
    if not doc_id.startswith(UPLOAD_PREFIX) or "#" in doc_id or "%" in doc_id:
        raise HTTPException(400, "Only uploaded documents can be deleted here.")
    deleted = await asyncio.to_thread(db.delete_document_sync, doc_id)
    if not deleted:
        raise HTTPException(404, "Document not found.")
    return {"deleted_chunks": deleted}


# Error handlers
@app.exception_handler(404)
async def not_found_handler(request, exc):
    """Handle 404 errors."""
    detail = getattr(exc, "detail", None)
    if detail and detail != "Not Found":  # a route's own 404, e.g. unknown document
        return JSONResponse(status_code=404, content={"detail": detail})
    return JSONResponse(
        status_code=404,
        content={
            "error": "Not Found",
            "detail": "The requested endpoint does not exist",
            "available_endpoints": ["/", "/healthz", "/seed", "/answer", "/docs"]
        }
    )


@app.exception_handler(500)
async def internal_error_handler(request, exc):
    """Handle 500 errors."""
    logger.error(f"Internal server error: {exc}")
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal Server Error",
            "detail": "An unexpected error occurred. Please check the logs."
        }
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
