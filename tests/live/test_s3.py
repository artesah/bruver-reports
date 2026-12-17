import uuid

import httpx
import pytest

from daily_reports.clients import storage
from daily_reports.config import settings

pytestmark = pytest.mark.live


async def test_upload_link_and_delete():
    if not settings.s3_bucket:
        pytest.skip("S3_BUCKET is not set")
    key = f"{settings.s3_prefix.strip('/')}/smoke-test/{uuid.uuid4()}.ogg".lstrip("/")
    await storage.upload(key, b"OggS-smoke", "audio/ogg")
    try:
        response = httpx.get(storage.link(key))
        assert response.status_code == 200
        assert response.content == b"OggS-smoke"
    finally:
        storage.client().delete_object(Bucket=settings.s3_bucket, Key=key)
