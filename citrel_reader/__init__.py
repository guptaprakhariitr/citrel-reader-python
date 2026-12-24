"""Citrel Reader: read any public web page, PDF or JavaScript app as clean markdown.

No key needed to start: the first reads each day are free (per network). For more, get a key in one call
(free trial, no forms) with ``Client.signup()``, or set ``CITREL_READER_API_KEY``.

    from citrel_reader import Client
    page = Client().read("https://example.com")
    print(page.title, page.markdown)

Walls (bot checks, logins, paywalls, robots.txt) are reported, never bypassed: ``page.blocked`` gives the reason
and a next step.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any, Iterable, Iterator, Optional
from urllib.parse import quote

import requests

__version__ = "0.1.2"
__all__ = ["Client", "Page", "CitrelError", "FreeLimitReached", "OutOfCredits", "RateLimited"]

DEFAULT_BASE = "https://reader.citrel.ai"
USER_AGENT = f"citrel-reader-python/{__version__}"


class CitrelError(Exception):
    """A request failed in a way the caller should handle (not a blocked or unreadable page)."""

    def __init__(self, message: str, body: Optional[dict] = None, status: Optional[int] = None):
        super().__init__(message)
        self.body = body or {}
        self.status = status


class FreeLimitReached(CitrelError):
    """Free reads without a key are paused for now (daily limit or high demand). Get a key: ``Client.signup()``."""


class OutOfCredits(CitrelError):
    """The key has no credits left. ``claim_url`` is the page where a person can add credits."""

    @property
    def claim_url(self) -> Optional[str]:
        return self.body.get("claim_url")


class RateLimited(CitrelError):
    """Too many requests right now. ``retry_after`` is in seconds."""

    @property
    def retry_after(self) -> int:
        return int(self.body.get("retry_after") or 5)


@dataclass
class Page:
    """One read. ``ok`` is False for walls (``blocked``) and unreadable pages (``error``); those cost nothing."""

    url: str
    ok: bool
    markdown: str = ""
    title: Optional[str] = None
    mode: Optional[str] = None
    final_url: Optional[str] = None
    total_chars: Optional[int] = None
    next_offset: Optional[int] = None
    units_charged: Optional[int] = None
    balance_units: Optional[int] = None
    links: Optional[list] = None
    tables: Optional[list] = None
    blocked: Optional[dict] = None
    error: Optional[dict] = None
    note: Optional[str] = None
    raw: dict = field(default_factory=dict, repr=False)
    passages: Optional[list] = None

    @classmethod
    def from_json(cls, url: str, d: dict) -> "Page":
        return cls(url=d.get("url") or url, ok=bool(d.get("ok")), markdown=d.get("markdown") or "", title=d.get("title"),
                   mode=d.get("mode"), final_url=d.get("finalUrl"), total_chars=d.get("total_chars"),
                   next_offset=d.get("next_offset"), units_charged=d.get("units_charged"), balance_units=d.get("balance_units"),
                   links=d.get("links"), tables=d.get("tables"), blocked=d.get("blocked"), error=d.get("error"),
                   note=d.get("note") or d.get("pages_note"), raw=d, passages=(d.get("find") or {}).get("passages"))

    @property
    def problem(self) -> Optional[str]:
        """The reason a page was not read (a wall or an error code), or None."""
        if self.blocked:
            return self.blocked.get("reason")
        if self.error:
            return self.error.get("code")
        return None


class Client:
    """Citrel Reader client. ``api_key`` is optional: without it, reads use the free daily allowance."""

    def __init__(self, api_key: Optional[str] = None, base_url: str = DEFAULT_BASE, timeout: float = 90.0,
                 session: Optional[requests.Session] = None):
        self.api_key = api_key if api_key is not None else os.environ.get("CITREL_READER_API_KEY")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", USER_AGENT)

    # ---- account ----
    def signup(self) -> str:
        """Create a key with a free trial (one call, no forms) and use it from now on. Returns the key; store it."""
        r = self.session.post(f"{self.base_url}/v1/agent/signup", timeout=self.timeout)
        body = _json(r)
        if r.status_code >= 400 or not body.get("api_key"):
            raise CitrelError((body.get("error") or {}).get("message") or f"Signup failed (HTTP {r.status_code}).", body, r.status_code)
        self.api_key = body["api_key"]
        return self.api_key

    def balance(self) -> dict:
        """Units left and the account link for a person. Needs a key."""
        return self._keyed("GET", "/v1/balance")

    # ---- reading ----
    def read(self, url: str, *, render: str = "auto", max_chars: Optional[int] = None, offset: Optional[int] = None,
             pages: Optional[str] = None, extract: Optional[list] = None, include_images: Optional[bool] = None,
             wait_ms: Optional[int] = None, find: Optional[str] = None) -> Page:
        """Read one page. ``pages`` (PDFs): "3-7". ``extract``: ["links", "tables"]. ``find``: a word or a
        short phrase; you get only the passages that hold it (``page.passages`` has their positions). Long pages come in parts:
        pass ``page.next_offset`` as ``offset`` (parts of a page read in the last 10 minutes are free)."""
        opts = {k: v for k, v in {"render": render, "max_chars": max_chars, "offset": offset, "pages": pages,
                                  "extract": extract, "include_images": include_images, "wait_ms": wait_ms,
                                  "find": find}.items() if v is not None}
        if self.api_key:
            return Page.from_json(url, self._keyed("POST", "/v1/read", {"url": url, **opts}, allow_page_errors=True))
        q = {"url": url, "format": "json", **{k: (",".join(v) if isinstance(v, list) else str(v).lower() if isinstance(v, bool) else v) for k, v in opts.items()}}
        r = self.session.get(f"{self.base_url}/r", params=q, timeout=self.timeout)
        body = _json(r)
        if r.status_code == 429 and (body.get("error") or {}).get("code") == "keyless_limit":
            raise FreeLimitReached(((body.get('error') or {}).get('message') or 'Free reads without a key are paused for now.') + ' Call Client.signup() to get a key with a free trial.', body, 429)
        _raise_for(r, body)
        return Page.from_json(url, body)

    def read_all(self, url: str, **kwargs) -> Page:
        """Read a long page in full by following ``next_offset`` (later parts are free within 10 minutes)."""
        first = self.read(url, **kwargs)
        if not first.ok:
            return first
        parts, page = [first.markdown], first
        while page.next_offset is not None:
            page = self.read(url, **{**kwargs, "offset": page.next_offset})
            if not page.ok:
                break
            parts.append(page.markdown)
        first.markdown = ("\n\n" if kwargs.get("find") else "").join(parts)
        first.next_offset = None
        return first

    def read_many(self, urls: Iterable[str], **kwargs) -> list:
        """Read several pages. With a key: batches of 5 per call (/v1/read_pages). Without: one by one."""
        urls = list(urls)
        if not self.api_key:
            return [self.read(u, **kwargs) for u in urls]
        out = []
        opts = {k: v for k, v in kwargs.items() if v is not None}
        for i in range(0, len(urls), 5):
            chunk = urls[i:i + 5]
            body = self._keyed("POST", "/v1/read_pages", {"urls": chunk, **opts})
            out.extend(Page.from_json(r.get("url") or u, r) for u, r in zip(chunk, body.get("results") or []))
        return out

    def iter_read(self, urls: Iterable[str], **kwargs) -> Iterator[Page]:
        """Read pages one by one, waiting when the service asks to slow down."""
        for u in urls:
            while True:
                try:
                    yield self.read(u, **kwargs)
                    break
                except RateLimited as e:
                    time.sleep(min(e.retry_after, 60))

    def check(self, url: str) -> dict:
        """Free preflight, no key: status, type, size, wall, robots.txt, needs a browser, and the read cost."""
        r = self.session.get(f"{self.base_url}/v1/check", params={"url": url}, timeout=self.timeout)
        body = _json(r)
        _raise_for(r, body)
        return body

    # ---- internals ----
    def _keyed(self, method: str, path: str, payload: Optional[dict] = None, allow_page_errors: bool = False) -> dict:
        headers = {"Authorization": f"Bearer {self.api_key}"}
        r = self.session.request(method, f"{self.base_url}{path}", json=payload, headers=headers, timeout=self.timeout)
        body = _json(r)
        _raise_for(r, body)
        return body


def _json(r: requests.Response) -> dict:
    try:
        v = r.json()
        return v if isinstance(v, dict) else {"value": v}
    except ValueError:
        return {"error": {"message": r.text[:300]}}


def _raise_for(r: requests.Response, body: dict) -> None:
    if r.status_code < 400:
        return
    err = body.get("error") or {}
    msg = err.get("message") or f"HTTP {r.status_code}"
    if r.status_code == 402:
        raise OutOfCredits(msg, body, 402)
    if r.status_code == 429:
        raise RateLimited(msg, body, 429)
    raise CitrelError(msg, body, r.status_code)
