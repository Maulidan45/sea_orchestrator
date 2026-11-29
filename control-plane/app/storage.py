"""Adapter penyimpanan artifact (gambar).

Interface sama untuk kedua backend:
- LocalStorage: simpan file di ``storage/images/`` (default).
- S3Storage: boto3 lazy import, aktif hanya bila env S3_BUCKET + kredensial
  AWS tersedia. Bila boto3 tidak terinstall / env tidak lengkap, factory
  jatuh kembali ke LocalStorage.
"""

import os
from pathlib import Path

from app.db import BASE_DIR, STORAGE_DIR

IMAGES_DIR = STORAGE_DIR / "images"
IMAGES_DIR.mkdir(parents=True, exist_ok=True)


class LocalStorage:
    kind = "local"

    def __init__(self, base_dir: Path = IMAGES_DIR):
        self.base_dir = base_dir
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def save(self, task_id: str, filename: str, data: bytes) -> str:
        """Simpan bytes; kembalikan path relatif (disimpan di DB)."""
        ext = Path(filename).suffix or ".png"
        safe_name = f"{task_id}{ext}"
        dest = self.base_dir / safe_name
        dest.write_bytes(data)
        return str(dest.relative_to(BASE_DIR))

    def get_path(self, artifact_path: str) -> Path | None:
        p = BASE_DIR / artifact_path
        return p if p.is_file() else None

    def get_bytes(self, artifact_path: str) -> bytes | None:
        p = self.get_path(artifact_path)
        return p.read_bytes() if p else None


class S3Storage:
    kind = "s3"

    def __init__(self, bucket: str):
        import boto3  # lazy import: boto3 hanya dibutuhkan bila S3 aktif

        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY"),
            region_name=os.environ.get("S3_REGION", "us-east-1"),
        )

    def save(self, task_id: str, filename: str, data: bytes) -> str:
        ext = Path(filename).suffix or ".png"
        key = f"images/{task_id}{ext}"
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data)
        return key

    def get_path(self, artifact_path: str) -> Path | None:
        return None  # S3 tidak punya path lokal

    def get_bytes(self, artifact_path: str) -> bytes | None:
        resp = self.client.get_object(Bucket=self.bucket, Key=artifact_path)
        return resp["Body"].read()


def get_storage():
    """Factory: S3 bila S3_BUCKET + kredensial ada, else LocalStorage."""
    bucket = os.environ.get("S3_BUCKET", "")
    if bucket and os.environ.get("AWS_ACCESS_KEY_ID") and os.environ.get(
        "AWS_SECRET_ACCESS_KEY"
    ):
        try:
            return S3Storage(bucket)
        except Exception:
            pass  # jatuh kembali ke local
    return LocalStorage()


def artifact_url_for(task_id: str) -> str:
    return f"/api/images/{task_id}"
