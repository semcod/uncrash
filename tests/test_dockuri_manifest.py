from __future__ import annotations

import importlib
import json
import sys
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
PKG_DIR = SRC_DIR / "uncrash"
MANIFEST_PATH = SRC_DIR / "dockuri.json"

EXPECTED_OPERATION_IDS = {
    "parse_uncrash_restore_action",
    "canonicalize_uncrash_event",
    "compute_uncrash_event_digest",
    "parse_uncrash_duration",
    "match_uncrash_path",
    "read_uncrash_version_report",
}
ALLOWED_EFFECTS = {"pure", "read"}


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            msg = f"Duplicate JSON key: {key}"
            raise ValueError(msg)
        result[key] = value
    return result


def _load_manifest() -> dict[str, Any]:
    raw = MANIFEST_PATH.read_text(encoding="utf-8")
    data = json.loads(raw, object_pairs_hook=_reject_duplicate_keys)
    if not isinstance(data, dict):
        msg = "Manifest root must be a JSON object"
        raise TypeError(msg)
    return data


def _resolve_runtime_ref(runtime_ref: str) -> Callable[..., Any]:
    rel_path, attr_name = runtime_ref.split(":", 1)
    target = (ROOT / rel_path).resolve()
    pkg_root = PKG_DIR.resolve()
    if not target.is_relative_to(pkg_root) or not target.is_file():
        msg = f"runtimeRef outside src/uncrash/ or missing: {runtime_ref}"
        raise AssertionError(msg)
    module = importlib.import_module(f"uncrash.{target.stem}")
    fn = getattr(module, attr_name)
    if not callable(fn):
        msg = f"runtimeRef target is not callable: {runtime_ref}"
        raise TypeError(msg)
    return cast(Callable[..., Any], fn)


class TestDockuriManifest(unittest.TestCase):
    def test_manifest_is_closed_pure_and_non_authoritative(self) -> None:
        manifest = _load_manifest()
        self.assertEqual(manifest.get("schema"), "wellmanifest.dockuri/manifest/v1")
        self.assertEqual(manifest.get("app"), "semcod-uncrash")
        self.assertEqual(manifest.get("repository"), "https://github.com/semcod/uncrash")
        self.assertEqual(manifest.get("authority"), "catalog_only_no_execution_grant")
        self.assertIs(manifest.get("grants_execution_authority"), False)

        operations = manifest.get("operations")
        self.assertIsInstance(operations, list)
        assert isinstance(operations, list)
        self.assertEqual(len(operations), 6)

        seen_ids: set[str] = set()
        seen_uris: set[str] = set()
        for op in operations:
            self.assertIsInstance(op, dict)
            assert isinstance(op, dict)
            op_id = op.get("id")
            uri = op.get("uri")
            effects = op.get("effects")
            schema = op.get("inputSchema")

            self.assertIsInstance(op_id, str)
            assert isinstance(op_id, str)
            self.assertNotIn(op_id, seen_ids)
            seen_ids.add(op_id)

            self.assertIsInstance(uri, str)
            assert isinstance(uri, str)
            self.assertTrue(uri.startswith("proc://semcod-uncrash/"))
            self.assertTrue(uri.endswith("/v1"))
            self.assertNotIn(uri, seen_uris)
            seen_uris.add(uri)

            self.assertIsInstance(effects, list)
            assert isinstance(effects, list)
            self.assertTrue(effects)
            self.assertTrue(set(effects).issubset(ALLOWED_EFFECTS))

            self.assertIsInstance(schema, dict)
            assert isinstance(schema, dict)
            self.assertEqual(schema.get("type"), "object")
            self.assertIs(schema.get("additionalProperties"), False)

        self.assertEqual(seen_ids, EXPECTED_OPERATION_IDS)

    def test_runtime_refs_resolve_and_invoke_all_six_operations(self) -> None:
        if str(SRC_DIR) not in sys.path:
            sys.path.insert(0, str(SRC_DIR))

        from uncrash.store import RecoveryError

        manifest = _load_manifest()
        operations = manifest["operations"]
        callables: dict[str, Callable[..., Any]] = {
            str(op["id"]): _resolve_runtime_ref(str(op["runtimeRef"]))
            for op in operations
        }
        self.assertEqual(set(callables.keys()), EXPECTED_OPERATION_IDS)

        parse_action = callables["parse_uncrash_restore_action"]
        snapshot_id, dest = parse_action(
            "action://uncrash/restore?snapshot=latest&destination=/tmp/restore-target"
        )
        self.assertEqual(snapshot_id, "latest")
        self.assertEqual(dest, Path("/tmp/restore-target"))
        with self.assertRaises(RecoveryError):
            parse_action("https://example.invalid")

        canonical = callables["canonicalize_uncrash_event"]
        self.assertEqual(canonical({"b": 2, "a": 1}), '{"a":1,"b":2}')

        digest = callables["compute_uncrash_event_digest"]
        digest_a = digest({"b": 2, "a": 1})
        digest_b = digest({"a": 1, "b": 2})
        digest_c = digest({"a": 2})
        self.assertEqual(len(digest_a), 64)
        self.assertEqual(digest_a, digest_b)
        self.assertNotEqual(digest_a, digest_c)
        self.assertTrue(all(ch in "0123456789abcdef" for ch in digest_a))

        parse_duration = callables["parse_uncrash_duration"]
        self.assertEqual(parse_duration("2h"), 7200)
        self.assertEqual(parse_duration("30m"), 1800)
        with self.assertRaises(RecoveryError):
            parse_duration("invalid")

        matches_path = callables["match_uncrash_path"]
        self.assertTrue(matches_path("a/b/c.py", "**/*.py"))
        self.assertFalse(matches_path("a/b/c.txt", "**/*.py"))

        version_report = callables["read_uncrash_version_report"]
        report = version_report()
        self.assertIsInstance(report, str)
        self.assertIn("source VERSION:", report)
        self.assertIn("parity:", report)

    def test_all_six_output_schemas_are_closed_and_match_live_outputs(self) -> None:
        if str(SRC_DIR) not in sys.path:
            sys.path.insert(0, str(SRC_DIR))

        manifest = _load_manifest()
        by_id = {str(op["id"]): op for op in manifest["operations"]}
        self.assertEqual(set(by_id.keys()), EXPECTED_OPERATION_IDS)
        for op_id, op in by_id.items():
            self.assertIn("outputSchema", op, f"missing outputSchema for {op_id}")
            self.assertIsInstance(op["outputSchema"], dict)

        callables: dict[str, Callable[..., Any]] = {
            op_id: _resolve_runtime_ref(str(op["runtimeRef"]))
            for op_id, op in by_id.items()
        }

        parse_schema = by_id["parse_uncrash_restore_action"]["outputSchema"]
        self.assertEqual(parse_schema.get("type"), "array")
        self.assertEqual(parse_schema.get("minItems"), 2)
        self.assertEqual(parse_schema.get("maxItems"), 2)
        self.assertEqual(len(parse_schema.get("prefixItems", [])), 2)
        snapshot_id, dest = callables["parse_uncrash_restore_action"](
            "action://uncrash/restore?snapshot=latest&destination=/tmp/restore-target"
        )
        pair = [snapshot_id, str(dest)]
        self.assertEqual(len(pair), 2)
        for item, item_schema in zip(pair, parse_schema["prefixItems"], strict=True):
            self.assertIsInstance(item, str)
            self.assertGreaterEqual(len(item), item_schema["minLength"])

        canon_out = callables["canonicalize_uncrash_event"]({"b": 2, "a": 1})
        self.assertIsInstance(canon_out, str)
        self.assertGreaterEqual(
            len(canon_out),
            by_id["canonicalize_uncrash_event"]["outputSchema"]["minLength"],
        )

        digest_schema = by_id["compute_uncrash_event_digest"]["outputSchema"]
        digest_out = callables["compute_uncrash_event_digest"]({"a": 1})
        self.assertIsInstance(digest_out, str)
        self.assertRegex(digest_out, digest_schema["pattern"])

        dur_schema = by_id["parse_uncrash_duration"]["outputSchema"]
        dur_out = callables["parse_uncrash_duration"]("30m")
        self.assertIsInstance(dur_out, int)
        self.assertNotIsInstance(dur_out, bool)
        self.assertGreaterEqual(dur_out, dur_schema["minimum"])

        match_out = callables["match_uncrash_path"]("a/b.py", "**/*.py")
        self.assertIsInstance(match_out, bool)
        self.assertEqual(by_id["match_uncrash_path"]["outputSchema"], {"type": "boolean"})

        rep_out = callables["read_uncrash_version_report"]()
        self.assertIsInstance(rep_out, str)
        self.assertGreaterEqual(
            len(rep_out),
            by_id["read_uncrash_version_report"]["outputSchema"]["minLength"],
        )
