"""Tiny stdlib HTTP client with retries and secret redaction in error messages."""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "AduanaAlDiaBot/0.1 (trade-rule change alerts)"

_REDACTIONS = [
    (re.compile(r"/bot\d+:[A-Za-z0-9_-]+"), "/bot<redacted>"),
    (re.compile(r"(access_token|key|api_key|token)=[^&\s]+", re.I), r"\1=<redacted>"),
]


def redact(text: str) -> str:
    for pattern, repl in _REDACTIONS:
        text = pattern.sub(repl, text)
    return text


class HttpError(Exception):
    def __init__(self, status: int, body: str, url: str):
        self.status = status
        self.body = body
        self.url = redact(url)
        super().__init__(f"HTTP {status} for {self.url}: {redact(body)[:300]}")


def request(
    method: str,
    url: str,
    *,
    params=None,
    json_body=None,
    form=None,
    data: bytes | None = None,
    headers: dict | None = None,
    timeout: int = 30,
    retries: int = 2,
):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params, doseq=True)
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    hdrs.update(headers or {})
    body = None
    if json_body is not None:
        body = json.dumps(json_body).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    elif form is not None:
        body = urllib.parse.urlencode(form).encode("utf-8")
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"
    elif data is not None:
        body = data

    last_error: Exception | None = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.read(), dict(resp.headers)
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", "replace")
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(2 * (attempt + 1))
                continue
            raise HttpError(exc.code, raw, url) from None
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(2 * (attempt + 1))
                continue
            raise ConnectionError(f"{redact(url)}: {exc}") from None
    raise ConnectionError(str(last_error))


def get_json(url: str, **kw):
    _, raw, _ = request("GET", url, **kw)
    return json.loads(raw.decode("utf-8"))


def post_json(url: str, body: dict, **kw):
    _, raw, _ = request("POST", url, json_body=body, **kw)
    return json.loads(raw.decode("utf-8")) if raw else {}


def post_form(url: str, form: dict, **kw):
    _, raw, _ = request("POST", url, form=form, **kw)
    return json.loads(raw.decode("utf-8")) if raw else {}
