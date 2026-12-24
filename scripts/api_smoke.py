"""Check a running backend from the outside (standard library only).

    python scripts/api_smoke.py [--url http://localhost:8000] [--audio tests/fixtures/golden.wav]
    python scripts/api_smoke.py --no-listen     # no worker needed: health and rejections only

Uploads the clip, follows the progress, fetches the tab, then checks the cache hit and access.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def call(url: str, token: str = "", data: bytes | None = None, kind: str = "") -> tuple[int, Any]:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    if kind:
        headers["Content-Type"] = kind
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=120) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def upload(base: str, audio: bytes) -> tuple[int, Any]:
    head = b'--xx\r\nContent-Disposition: form-data; name="file"; filename="a"\r\n\r\n'
    body = head + audio + b"\r\n--xx--\r\n"
    return call(f"{base}/api/jobs", data=body, kind="multipart/form-data; boundary=xx")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--audio", type=Path, default=Path("tests/fixtures/golden.wav"))
    ap.add_argument("--timeout", type=float, default=900)
    ap.add_argument("--no-listen", action="store_true")
    args = ap.parse_args()

    status, health = call(f"{args.url}/api/health")
    print("health", status, health)
    assert status == 200 and health["ok"]
    status, body = upload(args.url, b"not audio")
    print("not audio", status, body["error"]["code"])
    assert (status, body["error"]["code"]) == (422, "NOT_AUDIO")
    if args.no_listen:
        return

    t0 = time.monotonic()
    status, job = upload(args.url, args.audio.read_bytes())
    assert status == 201, job
    url, token, last = f"{args.url}/api/jobs/{job['job_id']}", job["owner_token"], None
    while True:
        _, now = call(url, token)
        if now != last:
            print(f"{time.monotonic() - t0:6.1f} s", now["status"], now["stage"], now["progress"])
        last = now
        if now["status"] in ("done", "failed"):
            break
        assert time.monotonic() - t0 < args.timeout, "gave up waiting"
        time.sleep(0.5)
    assert now["status"] == "done", now
    t1 = time.monotonic()
    status, tab = call(f"{url}/tab?level=1", token)
    assert status == 200 and tab["tab"]["bars"] and tab["alphatex"]
    print(f"tab: {len(tab['tab']['bars'])} bars in {time.monotonic() - t1:.2f} s")
    assert call(url, "wrong")[0] == 403
    status, again = upload(args.url, args.audio.read_bytes())
    _, now = call(f"{args.url}/api/jobs/{again['job_id']}", again["owner_token"])
    assert now["status"] == "done"
    print("wrong token 403, re-upload is a cache hit")


if __name__ == "__main__":
    main()
