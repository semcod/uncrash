from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "src" / "registry" / "uncrash-registries.registry.policy"

ERR_CATALOG_PATH = ROOT / "errors" / "logs-error-catalog.v1.json"
ERR_PROJECTION_PATH = ROOT / "src" / "registry" / "generated" / "uncrash-errors.projection.json"
ERR_META_PATH = ROOT / "src" / "registry" / "generated" / "uncrash-errors.projection.json.meta.json"
ERR_TOON_PATH = ROOT / "src" / "registry" / "generated" / "uncrash-errors.toon"

API_CATALOG_PATH = ROOT / ".governance" / "api-registry.json"
API_PROJECTION_PATH = ROOT / "src" / "registry" / "generated" / "uncrash-api-endpoints.projection.json"
API_META_PATH = ROOT / "src" / "registry" / "generated" / "uncrash-api-endpoints.projection.json.meta.json"
API_TOON_PATH = ROOT / "src" / "registry" / "generated" / "uncrash-api-endpoints.toon"


def _sha256_prefixed(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def test_uncrash_errors_registry_dsl_artifacts_and_digests() -> None:
    for artifact in (SPEC_PATH, ERR_PROJECTION_PATH, ERR_META_PATH, ERR_TOON_PATH, ERR_CATALOG_PATH):
        assert artifact.is_file(), f"Missing artifact: {artifact}"
        assert artifact.stat().st_size > 0, f"Empty artifact: {artifact}"

    catalog = json.loads(ERR_CATALOG_PATH.read_text(encoding="utf-8"))
    expected_codes = sorted(catalog["diagnosticCodes"])
    assert len(expected_codes) == 13

    projection = json.loads(ERR_PROJECTION_PATH.read_text(encoding="utf-8"))
    meta = json.loads(ERR_META_PATH.read_text(encoding="utf-8"))

    assert projection["entry_count"] == 13
    assert projection["grants_execution_authority"] is False
    assert [entry["id"] for entry in projection["entries"]] == expected_codes

    source_digest = _sha256_prefixed(ERR_CATALOG_PATH)
    for entry in projection["entries"]:
        assert entry["source_kind"] == "artifact"
        assert entry["source_path"] == "errors/logs-error-catalog.v1.json"
        assert entry["content_sha256"] == source_digest

    assert meta["projectionId"] == "UNCRASH_ERRORS_V1"
    assert meta["entryCount"] == 13
    assert meta["specSha256"] == _sha256_prefixed(SPEC_PATH)
    assert meta["artifactSha256"] == _sha256_prefixed(ERR_PROJECTION_PATH)

    toon_meta = [item for item in meta["extraArtifacts"] if item["format"] == "toon@1"]
    assert len(toon_meta) == 1
    assert toon_meta[0]["path"] == "src/registry/generated/uncrash-errors.toon"
    assert toon_meta[0]["artifactSha256"] == _sha256_prefixed(ERR_TOON_PATH)

    toon_text = ERR_TOON_PATH.read_text(encoding="utf-8")
    for code in expected_codes:
        assert code in toon_text


def test_uncrash_api_endpoints_registry_dsl_artifacts_and_digests() -> None:
    for artifact in (SPEC_PATH, API_PROJECTION_PATH, API_META_PATH, API_TOON_PATH, API_CATALOG_PATH):
        assert artifact.is_file(), f"Missing artifact: {artifact}"
        assert artifact.stat().st_size > 0, f"Empty artifact: {artifact}"

    catalog = json.loads(API_CATALOG_PATH.read_text(encoding="utf-8"))
    expected_ids = sorted(ep["id"] for ep in catalog["endpoints"])
    assert len(expected_ids) == 36

    projection = json.loads(API_PROJECTION_PATH.read_text(encoding="utf-8"))
    meta = json.loads(API_META_PATH.read_text(encoding="utf-8"))

    assert projection["entry_count"] == 36
    assert projection["grants_execution_authority"] is False
    assert [entry["id"] for entry in projection["entries"]] == expected_ids

    source_digest = _sha256_prefixed(API_CATALOG_PATH)
    for entry in projection["entries"]:
        assert entry["source_kind"] == "soa-service"
        assert entry["source_path"] == ".governance/api-registry.json"
        assert entry["content_sha256"] == source_digest

    assert meta["projectionId"] == "UNCRASH_API_ENDPOINTS_V1"
    assert meta["entryCount"] == 36
    assert meta["specSha256"] == _sha256_prefixed(SPEC_PATH)
    assert meta["artifactSha256"] == _sha256_prefixed(API_PROJECTION_PATH)

    toon_meta = [item for item in meta["extraArtifacts"] if item["format"] == "toon@1"]
    assert len(toon_meta) == 1
    assert toon_meta[0]["path"] == "src/registry/generated/uncrash-api-endpoints.toon"
    assert toon_meta[0]["artifactSha256"] == _sha256_prefixed(API_TOON_PATH)

    toon_text = API_TOON_PATH.read_text(encoding="utf-8")
    for endpoint_id in expected_ids:
        assert endpoint_id in toon_text
