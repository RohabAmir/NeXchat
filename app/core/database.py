# Copyright 2024
# Directory: yt-rag/app/core/database.py

"""
Database connection and schema management using Supabase SDK.
Handles Supabase Postgres with pgvector extension for RAG operations.
"""

import logging
from typing import Dict, List, Any, Optional
from supabase import create_client, Client
from .config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class Database:
    """Supabase database operations manager for RAG functionality."""
    
    def __init__(self):
        """Initialize Supabase client."""
        self.supabase: Optional[Client] = None
        self._admin_client: Optional[Client] = None
    
    async def connect(self) -> None:
        """Initialize Supabase clients."""
        try:
            # Regular client with anon key (for future frontend compatibility)
            self.supabase = create_client(
                settings.supabase_url,
                settings.supabase_anon_key
            )
            
            # Admin client with service role key (for backend operations)
            self._admin_client = create_client(
                settings.supabase_url,
                settings.supabase_service_role_key
            )
            
            logger.info("Supabase clients initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Supabase clients: {e}")
            raise
    
    async def disconnect(self) -> None:
        """Close Supabase connections (cleanup if needed)."""
        # Supabase clients don't need explicit disconnection
        logger.info("Supabase clients cleaned up")
    
    def get_client(self, admin: bool = True) -> Client:
        """
        Get Supabase client instance.
        
        Args:
            admin: If True, returns admin client with service role key.
                   If False, returns regular client with anon key.
        """
        if not self.supabase or not self._admin_client:
            raise RuntimeError("Database not connected. Call connect() first.")
        
        return self._admin_client if admin else self.supabase
    
    async def initialize_schema(self) -> None:
        """
        Check if database schema is initialized.
        
        Note: The actual schema setup must be done manually in Supabase.
        Run the SQL script: sql/init_supabase.sql in your Supabase SQL Editor.
        """
        try:
            client = self.get_client(admin=True)
            
            # Check if the table exists and has the required structure
            result = client.table('rag_chunks').select('id').limit(1).execute()
            
            if result.data is not None:
                logger.info("Database schema is properly initialized")
                
                # Test the vector search function
                try:
                    stats_result = client.rpc('get_chunk_stats').execute()
                    if stats_result.data:
                        stats = stats_result.data[0]
                        logger.info(f"Database stats: {stats['total_chunks']} chunks, {stats['unique_sources']} sources")
                except Exception:
                    logger.warning("get_chunk_stats function not available - some features may not work")
                    
            else:
                logger.error("Database schema not initialized!")
                logger.error(
                    "Please run the SQL initialization script:\n"
                    "1. Open your Supabase project dashboard\n"
                    "2. Go to SQL Editor\n"
                    "3. Run the script: sql/init_supabase.sql\n"
                    "4. Restart your application"
                )
                
        except Exception as e:
            logger.error(f"Database schema check failed: {e}")
            logger.error(
                "Please ensure you've run sql/init_supabase.sql in your Supabase dashboard"
            )
    
    async def upsert_chunks(self, chunks: List[Dict[str, Any]]) -> int:
        """Upsert document chunks (chunk_id, source, text, embedding)."""
        try:
            return self.upsert_chunks_sync(chunks)
        except Exception as e:
            logger.error(f"Failed to upsert chunks: {e}")
            raise

    def upsert_chunks_sync(self, chunks: List[Dict[str, Any]]) -> int:
        """Blocking upsert; run it in a thread from async code."""
        if not chunks:
            return 0
        client = self.get_client(admin=True)
        chunk_data = [
            {
                'chunk_id': c['chunk_id'],
                'source': c['source'],
                'text': c['text'],
                'embedding': c['embedding'],  # Supabase handles vector serialization
            }
            for c in chunks
        ]
        result = client.table('rag_chunks').upsert(chunk_data, on_conflict='chunk_id').execute()
        inserted_count = len(result.data) if result.data else 0
        logger.info(f"Upserted {inserted_count} chunks to database")
        return inserted_count

    def delete_document_sync(self, doc_id: str) -> int:
        """Delete every chunk of one document (chunk ids '<doc_id>#<n>')."""
        client = self.get_client(admin=True)
        result = client.table('rag_chunks').delete().like('chunk_id', f'{doc_id}#%').execute()
        return len(result.data) if result.data else 0

    def list_documents_sync(self, prefix: str) -> List[Dict[str, Any]]:
        """Group stored chunks whose id starts with prefix into documents."""
        client = self.get_client(admin=True)
        docs: Dict[str, Dict[str, Any]] = {}
        page, start = 1000, 0
        while True:
            rows = (client.table('rag_chunks')
                    .select('chunk_id, source, created_at')
                    .like('chunk_id', f'{prefix}%')
                    .order('id')
                    .range(start, start + page - 1)
                    .execute().data or [])
            for r in rows:
                doc_id = r['chunk_id'].split('#')[0]
                d = docs.setdefault(doc_id, {
                    'doc_id': doc_id,
                    'name': r['source'].split(' · ')[0],
                    'chunks': 0,
                    'created_at': r['created_at'],
                })
                d['chunks'] += 1
                d['created_at'] = min(d['created_at'], r['created_at'])
            if len(rows) < page:
                break
            start += page
        return sorted(docs.values(), key=lambda d: d['created_at'], reverse=True)

    def library_rows_sync(self, prefix: str) -> List[Dict[str, Any]]:
        """Every chunk of the uploaded documents (id, source, text, timestamp)."""
        client = self.get_client(admin=True)
        rows: List[Dict[str, Any]] = []
        page, start = 1000, 0
        while True:
            batch = (client.table('rag_chunks')
                     .select('chunk_id, source, text, created_at')
                     .like('chunk_id', f'{prefix}%')
                     .order('id')
                     .range(start, start + page - 1)
                     .execute().data or [])
            rows.extend(batch)
            if len(batch) < page:
                return rows
            start += page

    # ---- Question log (optional table, see sql/add_query_log.sql) ----

    query_log_available: bool = False

    def probe_query_log_sync(self) -> bool:
        """Detect whether the rag_queries table exists."""
        try:
            self.get_client(admin=True).table('rag_queries').select('id').limit(1).execute()
            self.query_log_available = True
        except Exception:
            self.query_log_available = False
            logger.info("Question log disabled: run sql/add_query_log.sql to enable dashboard activity")
        return self.query_log_available

    def log_query_sync(self, row: Dict[str, Any]) -> None:
        if not self.query_log_available:
            return
        try:
            self.get_client(admin=True).table('rag_queries').insert(row).execute()
        except Exception as e:
            logger.warning(f"Couldn't log question: {e}")

    def query_rows_sync(self, since_iso: str, limit: int = 5000) -> List[Dict[str, Any]]:
        """Logged questions since a timestamp, newest first."""
        client = self.get_client(admin=True)
        rows: List[Dict[str, Any]] = []
        page, start = 1000, 0
        while len(rows) < limit:
            batch = (client.table('rag_queries')
                     .select('created_at, question, answered, latency_ms, top_similarity, cited_docs')
                     .gte('created_at', since_iso)
                     .order('created_at', desc=True)
                     .range(start, start + page - 1)
                     .execute().data or [])
            rows.extend(batch)
            if len(batch) < page:
                break
            start += page
        return rows[:limit]

    async def vector_search(self, query_embedding: List[float], top_k: int = 6) -> List[Dict[str, Any]]:
        """
        Perform vector similarity search using Supabase SDK.
        
        Args:
            query_embedding: Query vector embedding
            top_k: Number of results to return
            
        Returns:
            List of matching chunks with similarity scores
        """
        try:
            client = self.get_client(admin=True)
            
            # Use RPC call for vector similarity search
            # This requires creating a PostgreSQL function in Supabase
            result = client.rpc('match_chunks', {
                'query_embedding': query_embedding,
                'match_count': top_k
            }).execute()
            
            # No fallback to unranked rows: handing the model unrelated chunks
            # labelled as relevant produces confident wrong answers.
            logger.info(f"Vector search returned {len(result.data or [])} results")
            return result.data or []

        except Exception as e:
            logger.error(f"Vector search failed: {e}")
            return []
    
    async def health_check(self) -> bool:
        """Check Supabase connection health."""
        try:
            client = self.get_client(admin=True)
            
            # Simple query to test connection
            result = client.table('rag_chunks').select('id').limit(1).execute()
            
            return True  # If no exception, connection is healthy
            
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return False


# Global database instance
db = Database()