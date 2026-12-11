"""
Supabase Storage staging for uploads.

The browser uploads files straight to a private bucket through a short-lived
signed URL, so large files never pass through the API server (Cloud Run caps
request bodies at 32 MB). The API then downloads the file, indexes it and
deletes the staged copy.
"""

import logging
import os
import re
import uuid
from typing import Dict

import httpx

from ..core.config import get_settings
from ..core.database import db

logger = logging.getLogger(__name__)
settings = get_settings()

STAGING_PREFIX = "incoming/"
_DOWNLOAD_BLOCK = 1 << 20


class StorageStaging:
    def __init__(self):
        self.bucket = settings.storage_bucket
        self.available = False

    def ensure_bucket(self) -> None:
        """Create the private staging bucket if it doesn't exist yet."""
        storage = db.get_client(admin=True).storage
        try:
            storage.get_bucket(self.bucket)
        except Exception:
            try:
                storage.create_bucket(self.bucket, options={"public": False})
                logger.info(f"Created private storage bucket '{self.bucket}'")
            except Exception as e:
                logger.warning(f"Storage bucket '{self.bucket}' unavailable, using direct uploads: {e}")
                return
        self.available = True

    @staticmethod
    def is_staged_path(path: str) -> bool:
        return (path.startswith(STAGING_PREFIX) and ".." not in path
                and re.fullmatch(r"incoming/[0-9a-f]{32}/[A-Za-z0-9._-]{1,120}", path) is not None)

    def create_upload_url(self, filename: str) -> Dict[str, str]:
        stem, ext = os.path.splitext(filename)
        safe = (re.sub(r"[^A-Za-z0-9._-]+", "-", stem).strip("-.")[:100] or "document") + \
            re.sub(r"[^A-Za-z0-9.]", "", ext)[:10]
        path = f"{STAGING_PREFIX}{uuid.uuid4().hex}/{safe}"
        signed = db.get_client(admin=True).storage.from_(self.bucket).create_signed_upload_url(path)
        return {"upload_url": signed["signed_url"], "path": path}

    async def download_to(self, path: str, dest: str) -> int:
        """Stream a staged object to a local file; returns its size in bytes."""
        url = f"{settings.supabase_url.rstrip('/')}/storage/v1/object/{self.bucket}/{path}"
        headers = {
            "Authorization": f"Bearer {settings.supabase_service_role_key}",
            "apikey": settings.supabase_service_role_key,
        }
        size = 0
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, read=300.0)) as client:
            async with client.stream("GET", url, headers=headers) as resp:
                if resp.status_code == 404 or resp.status_code == 400:
                    raise FileNotFoundError(path)
                resp.raise_for_status()
                with open(dest, "wb") as out:
                    async for block in resp.aiter_bytes(_DOWNLOAD_BLOCK):
                        size += len(block)
                        out.write(block)
        return size

    def remove(self, path: str) -> None:
        try:
            db.get_client(admin=True).storage.from_(self.bucket).remove([path])
        except Exception as e:  # best effort: a leftover staged file is harmless
            logger.warning(f"Couldn't delete staged file {path}: {e}")


staging = StorageStaging()
