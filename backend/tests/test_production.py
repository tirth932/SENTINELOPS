"""Production controls that do not need a live model or a cloud account."""

from __future__ import annotations

import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

import pytest
from pydantic import BaseModel, ValidationError

from app.agents.provider import complete_json
from app.agents.report import accept_narrative
from app.api.v1.routes import diagnostic_document
from app.backup import apply_retention, assert_safe_target, download_verified, upload_dump
from app.config import Settings
from app.metrics import investigation_label, observe_http, render
from app.s3 import S3Client, S3Error, authorization
from app.storage import LocalStorage, S3Storage


class _Narrative(BaseModel):
    summary: str


class _Memory(dict):
    def __init__(self) -> None:
        super().__init__()
        self.deleted: list[str] = []

    def list_keys(self, prefix: str) -> list[str]:
        return [key for key in self if key.startswith(prefix) and key.endswith(".dump")]

    def delete(self, key: str) -> None:
        self.deleted.append(key)
        self.pop(key, None)


def test_diagnostics_document_omits_secrets():
    body = diagnostic_document(
        {
            "status": "ready",
            "version": "0.1.0",
            "git_sha": "abc",
            "environment": "test",
            "migration_revision": "0006",
            "database": True,
            "redis": True,
            "storage": True,
            "storage_backend": "local",
            "llm_provider": "deterministic",
            "live_llm_configured": False,
            "worker_heartbeat": False,
            "database_url": "postgresql+asyncpg://user:secret@db/app",
            "groq_api_key": "gsk_should_not_appear",
            "cookie": "so_session=token",
        }
    )
    text = json.dumps(body)
    assert "secret" not in text
    assert "gsk_" not in text
    assert "so_session" not in text
    assert body["migration_revision"] == "0006"
    assert set(body) == {
        "status",
        "version",
        "git_sha",
        "environment",
        "migration_revision",
        "database",
        "redis",
        "storage",
        "storage_backend",
        "llm_provider",
        "live_llm_configured",
        "worker_heartbeat",
    }


def test_metrics_use_a_fixed_label_set(monkeypatch):
    monkeypatch.setattr("app.metrics._redis", lambda: None)
    observe_http(201, 0.01)
    observe_http(503, 0.2)
    text = render()
    assert 'status_class="2xx"' in text
    assert 'status_class="5xx"' in text
    assert "11111111-1111-1111-1111-111111111111" not in text
    assert investigation_label("needs_evidence") == "needs_evidence"
    assert investigation_label("org-123") == "other"
    assert "org-123" not in text


def test_storage_keys_stay_inside_one_organization(tmp_path: Path):
    store = LocalStorage(str(tmp_path))
    store.put("org-a/incident/file.txt", b"alpha")
    store.put("org-b/incident/file.txt", b"beta")
    assert store.get("org-a/incident/file.txt") == b"alpha"
    assert store.get("org-b/incident/file.txt") == b"beta"
    with pytest.raises(ValueError):
        store.get("org-a/../../org-b/incident/file.txt")
    with pytest.raises(ValueError):
        store.get("/etc/passwd")
    remote = S3Storage(
        Settings(
            storage_backend="s3",
            storage_s3_endpoint="https://storage.example",
            storage_s3_bucket="uploads",
            storage_s3_access_key_id="local-access",
            storage_s3_secret_access_key="local-secret",
        )
    )
    with pytest.raises(ValueError):
        remote.put("../org-b/incident/file.txt", b"nope")


def test_production_rejects_plaintext_object_storage():
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            secret_key="a" * 40,
            cookie_secure=True,
            seed_demo=False,
            database_url="postgresql+asyncpg://app:not-the-compose-password@db.example:5432/sentinelops?sslmode=require",
            llm_provider="deterministic",
            storage_backend="s3",
            storage_s3_endpoint="http://storage.internal",
            storage_s3_bucket="uploads",
            storage_s3_access_key_id="local-access",
            storage_s3_secret_access_key="local-secret",
        )


def test_restore_target_cannot_be_the_primary_database():
    assert_safe_target("sentinelops_restore", "sentinelops")
    with pytest.raises(ValueError):
        assert_safe_target("sentinelops", "sentinelops")
    with pytest.raises(ValueError):
        assert_safe_target("../sentinelops", "sentinelops")


def test_retention_keeps_the_newest_backup(monkeypatch):
    monkeypatch.setattr(
        "app.backup.get_settings",
        lambda: Settings(backup_retention_days=7),
    )
    store = _Memory()
    store["postgres/sentinelops_20200101T000000Z.dump"] = b"old"
    store["postgres/sentinelops_20990101T000000Z.dump"] = b"new"
    removed = apply_retention(store, keep="postgres/sentinelops_20990101T000000Z.dump")
    assert removed == ["postgres/sentinelops_20200101T000000Z.dump"]
    assert "postgres/sentinelops_20990101T000000Z.dump" in store
    assert apply_retention(store, keep="postgres/sentinelops_20990101T000000Z.dump") == []


def test_signature_for_synthetic_credentials():
    headers = {
        "host": "examplebucket.s3.amazonaws.com",
        "range": "bytes=0-9",
        "x-amz-content-sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "x-amz-date": "20130524T000000Z",
    }
    header = authorization(
        method="GET",
        path="/test.txt",
        query="",
        headers=headers,
        payload_hash=headers["x-amz-content-sha256"],
        access_key="fixture-access-key",
        secret_key="fixture-secret-key",
        region="us-east-1",
        amz_date="20130524T000000Z",
    )
    assert header.endswith(
        "Signature=1fb2ddfef5f958b8496f6b14d0b0232bc8016f8121df0d9a596fed53905f3921"
    )


class _FakeS3(BaseHTTPRequestHandler):
    objects: dict[str, bytes] = {}

    def log_message(self, fmt: str, *args) -> None:
        return None

    def _path(self) -> str:
        return unquote(self.path.split("?", 1)[0])

    def do_PUT(self) -> None:  # noqa: N802
        path = self._path()
        source = self.headers.get("x-amz-copy-source")
        if source:
            self.objects[path] = self.objects[unquote(source)]
            body = b"<CopyObjectResult></CopyObjectResult>"
        else:
            length = int(self.headers.get("Content-Length") or 0)
            self.objects[path] = self.rfile.read(length)
            body = b""
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if "list-type=" in self.path:
            keys = []
            for path in self.objects:
                marker = "/sentinelops-test/"
                if marker in path:
                    keys.append(path.split(marker, 1)[1])
            body = ("<List>" + "".join(f"<Key>{key}</Key>" for key in keys) + "</List>").encode()
        else:
            body = self.objects.get(self._path(), b"")
            if self._path() not in self.objects:
                self.send_response(404)
                self.end_headers()
                return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self) -> None:  # noqa: N802
        path = self._path()
        if path not in self.objects and path.count("/") == 1:
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path not in self.objects:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.objects[path])))
        self.end_headers()

    def do_DELETE(self) -> None:  # noqa: N802
        self.objects.pop(self._path(), None)
        self.send_response(204)
        self.end_headers()


@pytest.fixture
def s3_server():
    _FakeS3.objects = {}
    server = ThreadingHTTPServer(("127.0.0.1", 0), _FakeS3)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    yield f"http://{host}:{port}"
    server.shutdown()


def _scripted_client(statuses: list[int]) -> S3Client:
    client = S3Client("https://example.r2.cloudflarestorage.com", "bucket", "key", "secret", region="auto")
    pending = list(statuses)

    def request(method: str, key: str = "", **kwargs: object) -> object:
        status = pending.pop(0)
        if status >= 300:
            raise S3Error(status, "denied")
        return type("Response", (), {"status_code": status, "headers": {"content-length": "0"}, "text": "", "content": b""})()

    client._request = request  # type: ignore[method-assign]
    return client


def test_stat_reads_the_object_size_without_accepting_compression(s3_server: str):
    client = S3Client(s3_server, "sentinelops-test", "local-access", "local-secret")
    client.put("orgs/notes.log", b"abc")
    seen: dict[str, str] = {}
    original = client._http.request

    def request(method: str, url: str, **kwargs: object):
        if method == "HEAD":
            headers = kwargs.get("headers")
            if isinstance(headers, dict):
                seen["accept"] = headers.get("accept-encoding", "")
        return original(method, url, **kwargs)

    client._http.request = request  # type: ignore[method-assign]
    assert client.stat("orgs/notes.log")["content_length"] == 3
    assert seen["accept"] == "identity"
    client.close()


def test_ensure_bucket_uses_an_existing_bucket_without_creating_it():
    client = _scripted_client([200])
    client.ensure_bucket()
    client.close()


def test_ensure_bucket_accepts_409_when_create_loses_the_race():
    client = _scripted_client([404, 409])
    client.ensure_bucket()
    client.close()


def test_ensure_bucket_reports_403_when_the_bucket_cannot_be_confirmed():
    client = _scripted_client([403, 403, 403])
    with pytest.raises(S3Error) as caught:
        client.ensure_bucket()
    assert caught.value.status == 403
    client.close()


def test_ensure_bucket_reports_a_connectivity_failure():
    client = _scripted_client([500])
    with pytest.raises(S3Error) as caught:
        client.ensure_bucket()
    assert caught.value.status == 500
    client.close()


def test_upload_failure_is_not_reported_as_success(tmp_path: Path, monkeypatch):
    class Broken:
        def ensure_bucket(self) -> None:
            return None

        def put(self, key: str, data: bytes) -> None:
            raise S3Error(403, "denied")

        def delete(self, key: str) -> None:
            return None

        def close(self) -> None:
            return None

    monkeypatch.setattr("app.backup.backup_client", lambda: Broken())
    path = tmp_path / "sentinelops_20990103T000000Z.dump"
    path.write_bytes(b"dump")
    with pytest.raises(S3Error) as caught:
        upload_dump(path, revision="0005")
    assert caught.value.status == 403


def test_s3_upload_verifies_checksum_and_keeps_the_previous_object(tmp_path: Path, s3_server: str, monkeypatch):
    monkeypatch.setattr(
        "app.backup.get_settings",
        lambda: Settings(
            app_version="0.1.0",
            git_sha="abc",
            backup_s3_endpoint=s3_server,
            backup_s3_bucket="sentinelops-test",
            backup_s3_access_key_id="local-access",
            backup_s3_secret_access_key="local-secret",
            backup_retention_days=7,
        ),
    )
    good = tmp_path / "sentinelops_20990101T000000Z.dump"
    good.write_bytes(b"pgdump-good")
    uploaded = upload_dump(good, revision="0006")
    assert uploaded["sha256"] == hashlib.sha256(b"pgdump-good").hexdigest()
    assert uploaded["metadata"]["alembic_revision"] == "0006"
    client = S3Client(s3_server, "sentinelops-test", "local-access", "local-secret")
    assert client.get("postgres/sentinelops_20990101T000000Z.dump") == b"pgdump-good"
    assert not client.exists("postgres/sentinelops_20990101T000000Z.dump.partial")

    def fail_copy(self, source_key: str, dest_key: str) -> None:
        raise S3Error(500, "copy failed")

    monkeypatch.setattr(S3Client, "copy", fail_copy)
    bad = tmp_path / "sentinelops_20990102T000000Z.dump"
    bad.write_bytes(b"pgdump-bad")
    with pytest.raises(S3Error):
        upload_dump(bad, revision="0006")
    assert client.get("postgres/sentinelops_20990101T000000Z.dump") == b"pgdump-good"
    assert not client.exists("postgres/sentinelops_20990102T000000Z.dump")
    client.close()


def test_download_rejects_a_partial_key_and_a_bad_checksum(tmp_path: Path, s3_server: str, monkeypatch):
    monkeypatch.setattr(
        "app.backup.get_settings",
        lambda: Settings(
            backup_s3_endpoint=s3_server,
            backup_s3_bucket="sentinelops-test",
            backup_s3_access_key_id="local-access",
            backup_s3_secret_access_key="local-secret",
        ),
    )
    with pytest.raises(ValueError):
        download_verified("postgres/file.dump.partial", tmp_path / "out.dump")
    client = S3Client(s3_server, "sentinelops-test", "local-access", "local-secret")
    client.put("postgres/sentinelops_20990101T000000Z.dump", b"bytes")
    client.put("postgres/sentinelops_20990101T000000Z.dump.sha256", b"deadbeef\n")
    client.close()
    destination = tmp_path / "restore.dump"
    with pytest.raises(RuntimeError):
        download_verified("postgres/sentinelops_20990101T000000Z.dump", destination)
    assert not destination.exists()


async def test_malformed_model_output_does_not_become_a_narrative():
    class BadJson:
        name = "fake"
        model = "fake-1"

        async def narrate(self, system: str, user: str, *, max_tokens: int | None = None):
            del system, user, max_tokens
            return "this is not json", {"input_tokens": 3, "output_tokens": 1}

    parsed, usage = await complete_json(BadJson(), "system", "user", _Narrative)
    assert parsed is None
    assert usage["input_tokens"] == 6

    class MissingField:
        name = "fake"
        model = "fake-1"

        async def narrate(self, system: str, user: str, *, max_tokens: int | None = None):
            del system, user, max_tokens
            return '{"extra": "kept out of the schema"}', {"input_tokens": 1, "output_tokens": 1}

    parsed, _usage = await complete_json(MissingField(), "system", "user", _Narrative)
    assert parsed is None


async def test_provider_timeout_is_not_swallowed_as_success():
    class Down:
        name = "fake"
        model = "fake-1"

        async def narrate(self, system: str, user: str, *, max_tokens: int | None = None):
            del system, user, max_tokens
            raise TimeoutError("provider timed out")

    with pytest.raises(TimeoutError):
        await complete_json(Down(), "system", "user", _Narrative)


def test_unknown_citation_and_injected_narrative_are_dropped():
    assert accept_narrative("See ev-real for the timeout.", {"ev-real"}, False) == "See ev-real for the timeout."
    assert accept_narrative("See ev-forged for the timeout.", {"ev-real"}, False) == ""
    assert accept_narrative("The cause is a malicious insider.", {"ev-real"}, True) == ""
