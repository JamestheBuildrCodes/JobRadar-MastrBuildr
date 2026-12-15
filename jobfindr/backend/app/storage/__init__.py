from pathlib import Path
from ..config import settings

class StorageError(Exception): ...

class Storage:
    def put(self, key: str, data: bytes, content_type: str) -> None: raise NotImplementedError
    def get(self, key: str) -> bytes: raise NotImplementedError
    def delete(self, key: str) -> None: raise NotImplementedError

class LocalStorage(Storage):
    def __init__(self, root: str):
        self.root = Path(root).resolve()
    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root not in p.parents:
            raise StorageError("invalid storage key")
        return p
    def put(self, key, data, content_type):
        p = self._path(key); p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
    def get(self, key):
        try: return self._path(key).read_bytes()
        except FileNotFoundError as e: raise StorageError("file missing") from e
    def delete(self, key):
        self._path(key).unlink(missing_ok=True)

class S3Storage(Storage):
    """S3-compatible private bucket (AWS S3, Cloudflare R2, MinIO, Backblaze B2). Requires `pip install boto3`."""
    def __init__(self):
        import boto3
        self.bucket = settings.s3_bucket
        self.c = boto3.client("s3", endpoint_url=settings.s3_endpoint_url or None, region_name=settings.s3_region or None)
    def put(self, key, data, content_type):
        self.c.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type, ServerSideEncryption="AES256") if not settings.s3_endpoint_url else self.c.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)
    def get(self, key):
        try: return self.c.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        except Exception as e: raise StorageError("file missing") from e
    def delete(self, key):
        self.c.delete_object(Bucket=self.bucket, Key=key)

_storage = None
def get_storage() -> Storage:
    global _storage
    if _storage is None:
        _storage = S3Storage() if settings.storage_backend == "s3" else LocalStorage(settings.storage_local_path)
    return _storage
