"""Offline tests of the MCP bridge: a fake HTTP layer stands in for reader.citrel.ai."""
import json
import stat

import pytest
import requests

from citrel_reader.mcp import Bridge

READ = {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "read_page", "arguments": {"url": "https://example.com"}}}


class Resp:
    def __init__(self, status, body):
        self.status_code, self.body = status, body

    def json(self):
        if self.body is None:
            raise ValueError("no body")
        return self.body


class Session:
    def __init__(self, fn):
        self.fn, self.calls = fn, []

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append((url, json, headers))
        return self.fn(url, json, headers)


@pytest.fixture(autouse=True)
def cred(tmp_path, monkeypatch):
    f = tmp_path / "sub" / "credentials.json"
    monkeypatch.setenv("READER_CREDENTIALS_FILE", str(f))
    for k in ("CITREL_READER_API_KEY", "READER_API_KEY", "READER_API_URL"):
        monkeypatch.delenv(k, raising=False)
    return f


def ok(msg):
    return Resp(200, {"jsonrpc": "2.0", "id": msg["id"], "result": {"content": [{"type": "text", "text": "# Hi"}]}})


def test_free_reads_need_no_key_and_no_signup(cred):
    s = Session(lambda u, m, h: ok(m))
    assert Bridge(session=s).handle(READ)["result"]["content"][0]["text"] == "# Hi"
    assert len(s.calls) == 1 and "Authorization" not in s.calls[0][2] and not cred.exists()


def test_signs_up_once_when_the_free_reads_are_used_up(cred):
    def fn(u, m, h):
        if u.endswith("/v1/agent/signup"):
            return Resp(201, {"api_key": "k1", "claim_url": "https://x/claim"})
        return ok(m) if h.get("Authorization") == "Bearer k1" else Resp(401, {"error": "sign in"})
    s = Session(fn)
    assert "isError" not in Bridge(session=s).handle(READ)["result"]
    assert stat.S_IMODE(cred.stat().st_mode) == 0o600
    again = Session(fn)  # after a restart the saved key is used
    assert Bridge(session=again).handle(READ)["result"]
    assert len(again.calls) == 1


def test_saved_key_is_not_sent_to_another_server(cred):
    cred.parent.mkdir()
    cred.write_text(json.dumps({"api_url": "https://other.example", "api_key": "k9"}))
    s = Session(lambda u, m, h: ok(m))
    Bridge(session=s).handle(READ)
    assert "Authorization" not in s.calls[0][2]


def test_wrong_key_is_reported_and_never_replaced(monkeypatch):
    monkeypatch.setenv("CITREL_READER_API_KEY", "bad")
    s = Session(lambda u, m, h: Resp(401, {"error": {"message": "unknown key"}}))
    out = Bridge(session=s).handle(READ)
    assert out["result"]["isError"] and "unknown key" in out["result"]["content"][0]["text"]
    assert len(s.calls) == 1


def test_signup_limit_message_reaches_the_model():
    s = Session(lambda u, m, h: Resp(429, {"error": {"message": "Too many signups today."}}) if "signup" in u else Resp(401, {}))
    assert "Too many signups" in Bridge(session=s).handle(READ)["result"]["content"][0]["text"]


def test_notification_has_no_answer_and_network_errors_are_answers():
    s = Session(lambda u, m, h: Resp(202, None))
    assert Bridge(session=s).handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    def down(u, m, h):
        raise requests.ConnectionError("down")
    assert "Could not reach" in Bridge(session=Session(down)).handle(READ)["result"]["content"][0]["text"]
    assert Bridge(session=Session(down)).handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["error"]
