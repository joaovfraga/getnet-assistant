"""Startup order and readiness (US3 AS1, FR-022)."""

import yaml
from qdrant_client import QdrantClient, models

from tests.conftest import ROOT


def _compose():
    return yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))


def test_api_waits_for_ingest_and_ingest_waits_for_qdrant():
    services = _compose()["services"]
    api_deps = services["api"]["depends_on"]
    assert api_deps["ingest"]["condition"] == "service_completed_successfully"
    assert services["ingest"]["depends_on"]["qdrant"]["condition"] == "service_healthy"
    assert "healthcheck" in services["qdrant"]
    assert services["qdrant"]["image"] == "qdrant/qdrant:v1.20.3"
    assert services["ingest"]["command"] == ["python", "-m", "getnet_assistant.rag.ingest"]


def test_secrets_reach_containers_only_through_env_file():
    services = _compose()["services"]
    for name in ("api", "ingest"):
        env_files = services[name]["env_file"]
        assert any((e["path"] if isinstance(e, dict) else e) == ".env" for e in env_files)
    dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert ".env" in dockerignore


async def _readyz(harness):
    async with harness.client() as client:
        return await client.get("/readyz")


async def test_readyz_collection_missing(harness):
    harness.qdrant = QdrantClient(":memory:")
    response = await _readyz(harness)
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "reason": "collection_missing"}


async def test_readyz_collection_empty(harness):
    client = QdrantClient(":memory:")
    client.create_collection(
        "getnet_kb", vectors_config=models.VectorParams(size=4, distance=models.Distance.COSINE)
    )
    harness.qdrant = client
    response = await _readyz(harness)
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "reason": "collection_empty"}


async def test_readyz_ready_with_points(harness):
    client = QdrantClient(":memory:")
    client.create_collection(
        "getnet_kb", vectors_config=models.VectorParams(size=4, distance=models.Distance.COSINE)
    )
    client.upsert("getnet_kb", points=[models.PointStruct(id=1, vector=[0.1, 0.2, 0.3, 0.4])])
    harness.qdrant = client
    response = await _readyz(harness)
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "collection": "getnet_kb", "points": 1}


async def test_readyz_qdrant_unreachable(harness):
    class Broken:
        def collection_exists(self, name):
            raise ConnectionError("down")

    harness.qdrant = Broken()
    response = await _readyz(harness)
    assert response.status_code == 503
    assert response.json()["reason"] == "qdrant_unreachable"
