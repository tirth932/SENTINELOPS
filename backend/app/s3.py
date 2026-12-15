"""Minimal S3-compatible client. Path-style, SigV4, no provider SDK."""

from __future__ import annotations

import hashlib
import hmac
from datetime import UTC, datetime
from urllib.parse import quote, urlencode

import httpx

_EMPTY = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


class S3Error(RuntimeError):
    def __init__(self, status: int, body: str) -> None:
        self.status = status
        super().__init__(f"S3 request failed with status {status}")
        self.body = body[:500]


def _hmac(key: bytes, message: str) -> bytes:
    return hmac.new(key, message.encode("utf-8"), hashlib.sha256).digest()


def signing_key(secret: str, datestamp: str, region: str, service: str = "s3") -> bytes:
    key = _hmac(("AWS4" + secret).encode("utf-8"), datestamp)
    key = _hmac(key, region)
    key = _hmac(key, service)
    return _hmac(key, "aws4_request")


def _encode_path(path: str) -> str:
    return "/".join(quote(part, safe="-_.~") for part in path.split("/"))


def authorization(
    *,
    method: str,
    path: str,
    query: str,
    headers: dict[str, str],
    payload_hash: str,
    access_key: str,
    secret_key: str,
    region: str,
    amz_date: str,
) -> str:
    signed = sorted(name.lower() for name in headers)
    canonical_headers = "".join(f"{name}:{headers[name].strip()}\n" for name in signed)
    canonical = "\n".join(
        [
            method,
            _encode_path(path),
            query,
            canonical_headers,
            ";".join(signed),
            payload_hash,
        ]
    )
    datestamp = amz_date[:8]
    scope = f"{datestamp}/{region}/s3/aws4_request"
    request_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    string_to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, request_hash])
    signature = hmac.new(
        signing_key(secret_key, datestamp, region),
        string_to_sign.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return (
        "AWS4-HMAC-SHA256 "
        f"Credential={access_key}/{scope}, "
        f"SignedHeaders={';'.join(signed)}, "
        f"Signature={signature}"
    )


class S3Client:
    def __init__(
        self,
        endpoint: str,
        bucket: str,
        access_key: str,
        secret_key: str,
        region: str = "us-east-1",
        sse: str = "",
        timeout: float = 30,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.bucket = bucket
        self.access_key = access_key
        self.secret_key = secret_key
        self.region = region or "us-east-1"
        self.sse = sse.strip()
        self._http = httpx.Client(timeout=timeout)

    def close(self) -> None:
        self._http.close()

    def _url(self, key: str = "", query: str = "") -> str:
        path = "/" + self.bucket
        if key:
            path += "/" + key.lstrip("/")
        url = self.endpoint + path
        if query:
            url += "?" + query
        return url

    def _request(
        self,
        method: str,
        key: str = "",
        *,
        query: str = "",
        body: bytes = b"",
        extra: dict[str, str] | None = None,
        stream: bool = False,
    ) -> httpx.Response:
        payload_hash = hashlib.sha256(body).hexdigest() if body else _EMPTY
        path = "/" + self.bucket + (("/" + key.lstrip("/")) if key else "")
        url = httpx.URL(self.endpoint)
        raw_host = url.netloc
        host = raw_host.decode() if isinstance(raw_host, bytes) else str(raw_host)
        now = datetime.now(UTC)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        headers: dict[str, str] = {
            "host": host,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": amz_date,
        }
        if extra:
            headers.update({name.lower(): value for name, value in extra.items()})
        if self.sse and method == "PUT":
            headers["x-amz-server-side-encryption"] = self.sse
        headers["authorization"] = authorization(
            method=method,
            path=path,
            query=query,
            headers={key: value for key, value in headers.items() if key != "authorization"},
            payload_hash=payload_hash,
            access_key=self.access_key,
            secret_key=self.secret_key,
            region=self.region,
            amz_date=amz_date,
        )
        response = self._http.request(method, self._url(key, query), content=body, headers=headers)
        if stream:
            return response
        if response.status_code >= 300:
            raise S3Error(response.status_code, response.text)
        return response

    def ensure_bucket(self) -> None:
        """Confirm the bucket exists. A token that cannot create buckets can still use one that does.

        HTTP 409 means the bucket is already there. HTTP 403 and transport errors stay errors
        unless a following existence check shows the bucket is readable.
        """

        try:
            self.head_bucket()
            return
        except S3Error as head_error:
            if head_error.status not in {403, 404}:
                raise
            create_denied = head_error.status == 403
        try:
            self._request("PUT")
        except S3Error as create_error:
            if create_error.status == 409:
                return
            if create_error.status == 403 and create_denied:
                try:
                    self.head_bucket()
                except S3Error:
                    raise create_error from None
                return
            raise

    def head_bucket(self) -> None:
        self._request("HEAD")

    def put(self, key: str, data: bytes) -> None:
        self._request("PUT", key, body=data)

    def get(self, key: str) -> bytes:
        return self._request("GET", key).content

    def head(self, key: str) -> int:
        return int(self.stat(key)["content_length"])

    def stat(self, key: str) -> dict[str, str | int]:
        """Metadata only. A checksum is present only when the object store returned one.

        Ask for an uncompressed response. Cloudflare otherwise gzips HEAD, drops
        Content-Length, and a missing length is not the object's size.
        """

        response = self._request("HEAD", key, extra={"accept-encoding": "identity"})
        raw_length = response.headers.get("content-length")
        length = int(raw_length) if raw_length not in (None, "") else len(self.get(key))
        return {
            "content_length": length,
            "content_type": response.headers.get("content-type") or "",
            "etag": (response.headers.get("etag") or "").strip('"'),
            "checksum_sha256": response.headers.get("x-amz-checksum-sha256") or "",
        }

    def presign_put(
        self,
        key: str,
        content_type: str,
        content_length: int,
        expires: int = 900,
    ) -> tuple[str, dict[str, str]]:
        """Browser PUT. The signature covers the key, type, and length the API already chose."""

        url = httpx.URL(self.endpoint)
        raw_host = url.netloc
        host = raw_host.decode() if isinstance(raw_host, bytes) else str(raw_host)
        amz_date = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        scope = f"{amz_date[:8]}/{self.region}/s3/aws4_request"
        signed_headers = "content-length;content-type;host"
        params = {
            "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
            "X-Amz-Credential": f"{self.access_key}/{scope}",
            "X-Amz-Date": amz_date,
            "X-Amz-Expires": str(expires),
            "X-Amz-SignedHeaders": signed_headers,
        }
        query = urlencode(sorted(params.items()))
        path = "/" + self.bucket + "/" + key.lstrip("/")
        canonical_headers = f"content-length:{content_length}\ncontent-type:{content_type}\nhost:{host}\n"
        canonical = "\n".join(
            ["PUT", _encode_path(path), query, canonical_headers, signed_headers, "UNSIGNED-PAYLOAD"]
        )
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                scope,
                hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            ]
        )
        signature = hmac.new(
            signing_key(self.secret_key, amz_date[:8], self.region),
            string_to_sign.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        headers = {"content-type": content_type, "content-length": str(content_length)}
        return f"{self._url(key, query)}&X-Amz-Signature={signature}", headers

    def delete(self, key: str) -> None:
        try:
            self._request("DELETE", key)
        except S3Error as exc:
            if exc.status != 404:
                raise

    def copy(self, source_key: str, dest_key: str) -> None:
        source = quote("/" + self.bucket + "/" + source_key.lstrip("/"), safe="/")
        self._request("PUT", dest_key, extra={"x-amz-copy-source": source})

    def exists(self, key: str) -> bool:
        try:
            self.head(key)
            return True
        except S3Error as exc:
            if exc.status == 404:
                return False
            raise

    def list_keys(self, prefix: str) -> list[str]:
        query = "list-type=2&prefix=" + quote(prefix, safe="")
        response = self._request("GET", query=query)
        text = response.text
        keys: list[str] = []
        for chunk in text.split("<Key>")[1:]:
            keys.append(chunk.split("</Key>", 1)[0])
        return keys


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
