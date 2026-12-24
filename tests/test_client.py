"""Offline tests: a fake HTTP layer stands in for reader.citrel.ai."""
import json

import pytest
import requests

from citrel_reader import Client, FreeLimitReached, OutOfCredits, Page


class FakeResp:
    def __init__(self, status, body):
        self.status_code, self._body, self.text = status, body, json.dumps(body)

    def json(self):
        return self._body


class FakeSession(requests.Session):
    def __init__(self, routes):
        super().__init__()
        self.routes, self.calls = routes, []

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        for key, fn in self.routes.items():
            if key in url:
                return fn(method, url, kw)
        return FakeResp(404, {"error": {"message": "no route"}})

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def post(self, url, **kw):
        return self.request("POST", url, **kw)


def test_keyless_read_ok():
    s = FakeSession({"/r": lambda m, u, kw: FakeResp(200, {"ok": True, "url": kw["params"]["url"], "markdown": "# Hi", "title": "Hi", "mode": "plain"})})
    p = Client(api_key="", session=s).read("https://example.com", extract=["links"], pages="1-2")
    assert p.ok and p.markdown == "# Hi" and p.title == "Hi"
    params = s.calls[0][2]["params"]
    assert params["extract"] == "links" and params["pages"] == "1-2" and params["format"] == "json"


def test_keyless_limit_raises():
    s = FakeSession({"/r": lambda m, u, kw: FakeResp(429, {"error": {"code": "keyless_limit", "message": "used up"}})})
    with pytest.raises(FreeLimitReached):
        Client(api_key="", session=s).read("https://example.com")


def test_keyed_read_and_out_of_credits():
    s = FakeSession({"/v1/read": lambda m, u, kw: FakeResp(402, {"error": {"code": "out_of_credits", "message": "0 left"}, "claim_url": "https://x/claim/c"})})
    with pytest.raises(OutOfCredits) as e:
        Client(api_key="ar_live_x", session=s).read("https://example.com")
    assert e.value.claim_url == "https://x/claim/c"
    assert s.calls[0][2]["headers"]["Authorization"] == "Bearer ar_live_x"


def test_blocked_page_is_not_an_exception():
    s = FakeSession({"/v1/read": lambda m, u, kw: FakeResp(200, {"ok": False, "url": "https://m", "blocked": {"reason": "bot_check", "next_step": "Use the API"}})})
    p = Client(api_key="k", session=s).read("https://m")
    assert not p.ok and p.problem == "bot_check"


def test_read_all_follows_next_offset():
    parts = {0: ("aaa", 3), 3: ("bbb", None)}

    def route(m, u, kw):
        off = kw["json"].get("offset") or 0
        md, nxt = parts[off]
        return FakeResp(200, {"ok": True, "markdown": md, "next_offset": nxt})
    p = Client(api_key="k", session=FakeSession({"/v1/read": route})).read_all("https://long")
    assert p.markdown == "aaabbb" and p.next_offset is None


def test_read_many_batches_of_five():
    def route(m, u, kw):
        return FakeResp(200, {"results": [{"ok": True, "url": x, "markdown": x} for x in kw["json"]["urls"]]})
    s = FakeSession({"/v1/read_pages": route})
    out = Client(api_key="k", session=s).read_many([f"https://e/{i}" for i in range(7)])
    assert len(out) == 7 and len(s.calls) == 2 and all(isinstance(p, Page) for p in out)


def test_find_is_sent_and_passages_come_back():
    body = {"ok": True, "url": "https://p", "markdown": "...", "find": {"passages": [{"offset": 5, "end": 9, "matches": 1, "page": 2}]}}
    s = FakeSession({"/v1/read": lambda m, u, kw: FakeResp(200, body)})
    p = Client(api_key="k", session=s).read("https://p", find="pump")
    assert s.calls[0][2]["json"]["find"] == "pump" and p.passages[0]["page"] == 2


def test_langchain_tool_can_find_and_read_on():
    lc = pytest.importorskip("citrel_reader.langchain")
    s = FakeSession({"/v1/read": lambda m, u, kw: FakeResp(200, {"ok": True, "url": "https://p", "markdown": "text", "next_offset": 40})})
    tool = lc.CitrelReaderTool(client=Client(api_key="k", session=s))
    assert set(tool.args) == {"url", "find", "offset"}
    assert "offset=40" in tool.invoke({"url": "https://p"})
    tool.invoke({"url": "https://p", "offset": 40, "find": "x"})
    assert s.calls[0][2]["json"].get("find") is None and s.calls[1][2]["json"]["offset"] == 40 and s.calls[1][2]["json"]["find"] == "x"
    assert tool.invoke("https://p").startswith("text")
