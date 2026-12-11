# Copyright 2024
# Directory: yt-rag/app/models/responses.py

"""
Response models for the RAG API endpoints.
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class SeedResponse(BaseModel):
    """Response model for the /seed endpoint."""
    inserted: int = Field(..., description="Number of chunks successfully inserted")


class DebugInfo(BaseModel):
    """Debug information for RAG responses."""
    top_doc_ids: List[str] = Field(..., description="IDs of retrieved chunks")
    latency_ms: int = Field(..., description="Total processing time in milliseconds")


class AnswerError(BaseModel):
    """Machine-readable error details when an answer could not be generated."""
    type: str = Field(..., description="rate_limit | auth | unavailable | internal")
    retry_at: Optional[str] = Field(None, description="ISO-8601 UTC time after which a retry should succeed")


class SourceChunk(BaseModel):
    """A retrieved chunk that was given to the model as context."""
    chunk_id: str
    source: str = Field(..., description="File name or URL, with page/slide when known")
    text: str
    similarity: float


class DocumentInfo(BaseModel):
    """An uploaded document in the knowledge base."""
    doc_id: str
    name: str
    chunks: int
    created_at: Optional[str] = None


class AnswerResponse(BaseModel):
    """Response model for the /answer endpoint."""
    text: str = Field(..., description="Generated answer with inline citations")
    citations: List[str] = Field(..., description="List of chunk IDs used as sources")
    sources: List[SourceChunk] = Field(default_factory=list, description="Retrieved context chunks")
    debug: DebugInfo = Field(..., description="Debug information")
    error: Optional[AnswerError] = Field(None, description="Set when the answer could not be generated")


class HealthResponse(BaseModel):
    """Response model for the /healthz endpoint."""
    status: str = Field(..., description="Health status")
    database_connected: bool = Field(..., description="Database connection status")


class ErrorResponse(BaseModel):
    """Standard error response model."""
    error: str = Field(..., description="Error message")
    detail: str = Field(..., description="Detailed error information")
