"""Secret scanner coverage that does not store a live credential in the tree."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location("scan_secrets", ROOT / "ops" / "scan_secrets.py")
assert _SPEC is not None and _SPEC.loader is not None
scan_secrets = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(scan_secrets)


def test_genuine_private_key_provider_token_and_cloud_key() -> None:
    begin, end = scan_secrets._pem_markers()
    private_key = f"{begin}RSA {end}\nline\n"
    token = "gsk_" + ("a" * 20)
    cloud_key = "AKIA" + ("A" * 16)
    assert scan_secrets.issue_kinds(private_key) == ["private key block"]
    assert scan_secrets.issue_kinds(token) == ["live provider token"]
    assert scan_secrets.issue_kinds(f"id={cloud_key}") == ["cloud access key id"]


def test_harmless_placeholders_are_ignored() -> None:
    text = "\n".join(
        [
            "AKIAEXAMPLE",
            "gsk_" + ("a" * 19),
            "fixture-access-key",
            "fixture-secret-key",
            "change-me-in-production",
        ]
    )
    assert scan_secrets.issue_kinds(text) == []


def test_scanner_source_and_tests_do_not_match_themselves() -> None:
    scanner = (ROOT / "ops" / "scan_secrets.py").read_text(encoding="utf-8")
    production = (ROOT / "backend" / "tests" / "test_production.py").read_text(encoding="utf-8")
    own = Path(__file__).read_text(encoding="utf-8")
    assert scan_secrets.issue_kinds(scanner) == []
    assert scan_secrets.issue_kinds(production) == []
    assert scan_secrets.issue_kinds(own) == []
