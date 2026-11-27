"""Exercise one queued investigation against the local API. Not part of pytest."""

from __future__ import annotations

import json
import time
import urllib.request

BASE = "http://127.0.0.1:8000/api/v1"


def main() -> None:
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())

    def call(method: str, path: str, body: dict | None = None, csrf: str | None = None) -> dict:
        data = None if body is None else json.dumps(body).encode()
        headers: dict[str, str] = {}
        if data is not None:
            headers["content-type"] = "application/json"
        if csrf:
            headers["x-csrf-token"] = csrf
        request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
        with opener.open(request) as response:
            raw = response.read().decode()
            return json.loads(raw) if raw else {}

    login = call(
        "POST",
        "/auth/login",
        {"email": "demo@sentinelops.dev", "password": "SentinelDemo!2026"},
    )
    csrf = login["csrf_token"]
    incident = next(item for item in call("GET", "/incidents")["items"] if item["public_id"] == "INC-1042")
    print("open", incident["id"], incident["status"])
    print("queued", call("POST", f"/incidents/{incident['id']}/investigations", {}, csrf))
    detail: dict = {}
    for _ in range(45):
        time.sleep(1)
        detail = call("GET", f"/incidents/{incident['id']}")
        run = (detail.get("run") or {}).get("status")
        print("tick", detail["incident"]["status"], run)
        if run in {"awaiting_approval", "failed", "completed"}:
            break
    approval = detail.get("approval") or {}
    print("hypotheses", len(detail.get("hypotheses") or []), "evidence", len(detail.get("evidence") or []))
    if approval.get("status") == "pending":
        print(
            "decided",
            call(
                "POST",
                f"/incidents/{incident['id']}/approvals/{approval['id']}",
                {"decision": "approve", "comment": "demo"},
                csrf,
            ),
        )
        for _ in range(45):
            time.sleep(1)
            detail = call("GET", f"/incidents/{incident['id']}")
            print("after", detail["incident"]["status"], (detail.get("run") or {}).get("status"))
            if detail["incident"]["status"] in {"resolved", "failed", "escalated"}:
                break
    summary = ((detail.get("report") or {}).get("summary") or "")[:240]
    print("final", detail.get("incident", {}).get("status"))
    print("summary", summary)
    if detail.get("incident", {}).get("status") not in {"resolved", "escalated"}:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
