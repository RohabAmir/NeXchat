# Copyright 2024
# Directory: yt-rag/app/core/config.py

"""
Configuration management for the RAG application.
Handles environment variables and application settings.
"""

import os
from typing import Literal
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Supabase Configuration
    supabase_url: str = Field(..., env="SUPABASE_URL")
    supabase_anon_key: str = Field(..., env="SUPABASE_ANON_KEY")
    supabase_service_role_key: str = Field(..., env="SUPABASE_SERVICE_ROLE_KEY")
    
    # AI Provider Configuration
    ai_provider: Literal["openai", "anthropic", "gemini"] = Field(default="openai", env="AI_PROVIDER")
    
    # Embedding Provider Configuration
    embedding_provider: Literal["openai", "gemini"] = Field(default="openai", env="EMBEDDING_PROVIDER")

    # Gemini Configuration (free tier available for embeddings and chat)
    gemini_api_key: str = Field(default="", env="GEMINI_API_KEY")
    gemini_embed_model: str = Field(default="gemini-embedding-001", env="GEMINI_EMBED_MODEL")
    gemini_chat_model: str = Field(default="gemini-3.5-flash", env="GEMINI_CHAT_MODEL")

    # OpenAI Configuration (only required if used for embeddings or chat)
    openai_api_key: str = Field(default="", env="OPENAI_API_KEY")
    openai_embed_model: str = Field(default="text-embedding-3-small", env="OPENAI_EMBED_MODEL")
    openai_chat_model: str = Field(default="gpt-4o", env="OPENAI_CHAT_MODEL")
    
    # Anthropic Configuration
    anthropic_api_key: str = Field(default="", env="ANTHROPIC_API_KEY")
    anthropic_chat_model: str = Field(default="claude-haiku-5-5", env="ANTHROPIC_CHAT_MODEL")
    
    # Application Configuration
    environment: str = Field(default="development", env="ENVIRONMENT")
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    # Timezone for times shown to users in messages (IANA name, e.g. Asia/Karachi)
    app_timezone: str = Field(default="Asia/Karachi", env="APP_TIMEZONE")
    
    # RAG Configuration
    default_top_k: int = Field(default=6)
    chunk_size: int = Field(default=400)  # Approximate tokens
    chunk_overlap: int = Field(default=60)  # 15% overlap
    temperature: float = Field(default=0.1)
    embedding_dimensions: int = Field(default=1536)  # text-embedding-3-small dimensions

    # Uploads
    # Supabase's free plan caps stored files at 50 MB; raise this on paid plans
    max_upload_mb: int = Field(default=50, env="MAX_UPLOAD_MB")
    # Private bucket where the browser stages uploads before indexing
    storage_bucket: str = Field(default="nexchat-uploads", env="STORAGE_BUCKET")
    
    class Config:
        """Pydantic configuration."""
        env_file = ".env"
        case_sensitive = False


# Global settings instance
settings = Settings()


def get_settings() -> Settings:
    """Get application settings instance."""
    return settings
