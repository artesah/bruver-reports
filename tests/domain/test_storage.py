from datetime import date

import httpx
import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import HttpWaitStrategy

from daily_reports.clients import storage
from daily_reports.config import settings


@pytest.fixture(scope="module")
def s3_server():
    container = (
        DockerContainer("adobe/s3mock:latest")
        .with_exposed_ports(9090)
        .waiting_for(HttpWaitStrategy(9090, "/"))
    )
    with container:
        yield f"http://{container.get_container_host_ip()}:{container.get_exposed_port(9090)}"


@pytest.fixture
def s3(s3_server, monkeypatch):
    monkeypatch.setattr(settings, "s3_endpoint_url", s3_server)
    monkeypatch.setattr(settings, "s3_region", "us-east-1")
    monkeypatch.setattr(settings, "s3_bucket", "voices")
    monkeypatch.setattr(settings, "s3_access_key_id", "test")
    monkeypatch.setattr(settings, "s3_secret_access_key", "test")
    storage.client.cache_clear()
    if "voices" not in [b["Name"] for b in storage.client().list_buckets()["Buckets"]]:
        storage.client().create_bucket(Bucket="voices")
    yield
    storage.client.cache_clear()


async def test_upload_and_listen_by_link(s3):
    await storage.upload("project/voice/1.ogg", b"OggS-data", "audio/ogg")
    response = httpx.get(storage.link("project/voice/1.ogg"))
    assert response.status_code == 200
    assert response.content == b"OggS-data"
    assert response.headers["content-type"] == "audio/ogg"


@pytest.mark.parametrize(
    "prefix,expected",
    [
        ("", "voice/2026-01-05/7/42.ogg"),
        ("reports", "reports/voice/2026-01-05/7/42.ogg"),
        ("/team/reports/", "team/reports/voice/2026-01-05/7/42.ogg"),
    ],
)
def test_voice_key_uses_prefix(monkeypatch, prefix, expected):
    monkeypatch.setattr(settings, "s3_prefix", prefix)
    assert storage.voice_key(date(2026, 1, 5), 7, 42) == expected
