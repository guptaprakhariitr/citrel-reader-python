"""MCP server (stdio) for Claude Code, Cursor and other MCP clients: ``uvx citrel-reader``.

It passes each MCP message to the hosted server at https://reader.citrel.ai/mcp, so the tools are always the current
ones (read_page, read_pages, check_url, get_balance, get_account, buy_credits). No browser and no Node are needed.

Key: CITREL_READER_API_KEY (or READER_API_KEY) wins. Else the key saved in ~/.agent-reader/credentials.json is used
(the npm package web-to-markdown-mcp shares this file). Without a key, the free daily reads are used first; when they
run out, the server gets a key with a free trial in one call and saves it (file mode 600).
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Optional

import requests

from . import DEFAULT_BASE, __version__

UA = f"citrel-reader-python-mcp/{__version__}"
HELP = f"""citrel-reader {__version__}: MCP server that reads public web pages and PDFs as markdown.

Add it to your client (it talks over stdin and stdout, so there is nothing to see in a terminal):
  Claude Code:  claude mcp add citrel-reader -- uvx citrel-reader
  Cursor:       {{"mcpServers": {{"citrel-reader": {{"command": "uvx", "args": ["citrel-reader"]}}}}}}

Key (optional): CITREL_READER_API_KEY. Docs: https://reader.citrel.ai/docs#mcp
"""


def _cred_file() -> Path:
    return Path(os.environ.get("READER_CREDENTIALS_FILE") or Path.home() / ".agent-reader" / "credentials.json")


def load_key(base: str) -> Optional[str]:
    key = os.environ.get("CITREL_READER_API_KEY") or os.environ.get("READER_API_KEY")
    if key:
        return key
    try:
        d = json.loads(_cred_file().read_text())
    except (OSError, ValueError):
        return None
    # A saved key belongs to one server and is never sent to another.
    return d.get("api_key") if isinstance(d, dict) and str(d.get("api_url", "")).rstrip("/") == base else None


def save_key(base: str, body: dict) -> None:
    f = _cred_file()
    f.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(dir=str(f.parent))  # created with mode 600
    with os.fdopen(fd, "w") as out:
        json.dump({"api_url": base, "api_key": body["api_key"], "claim_url": body.get("claim_url")}, out, indent=2)
    os.replace(tmp, f)


class Bridge:
    """Sends one JSON-RPC message to the hosted MCP server and returns its answer (None for a notification)."""

    def __init__(self, base_url: Optional[str] = None, session: Optional[requests.Session] = None):
        self.base = (base_url or os.environ.get("READER_API_URL") or DEFAULT_BASE).rstrip("/")
        self.key = load_key(self.base)
        self.session = session or requests.Session()
        self.version: Optional[str] = None
        self.signup_error: Optional[str] = None

    def _post(self, msg: dict) -> requests.Response:
        h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "User-Agent": UA}
        if self.key:
            h["Authorization"] = f"Bearer {self.key}"
        if self.version:
            h["MCP-Protocol-Version"] = self.version
        return self.session.post(f"{self.base}/mcp", json=msg, headers=h, timeout=120)

    def _signup(self) -> bool:
        r = self.session.post(f"{self.base}/v1/agent/signup", headers={"User-Agent": UA}, timeout=30)
        try:
            body = r.json()
        except ValueError:
            body = {}
        if not body.get("api_key"):
            self.signup_error = (body.get("error") or {}).get("message") or f"Signup failed (HTTP {r.status_code})."
            return False
        self.key = body["api_key"]
        try:
            save_key(self.base, body)
        except OSError as e:
            print(f"citrel-reader: could not save the key ({e}); it is used until this server stops.", file=sys.stderr)
        return True

    def handle(self, msg: dict) -> Optional[dict]:
        wants_answer = isinstance(msg, dict) and msg.get("id") is not None and "method" in msg
        try:
            r = self._post(msg)
            # 401 without a key: the free reads of today are used up, or the tool needs an account.
            if r.status_code == 401 and not self.key:
                if self._signup():
                    r = self._post(msg)
                else:
                    return self._error(msg, self.signup_error) if wants_answer else None
            if not wants_answer:
                return None
            try:
                body = r.json()
            except ValueError:
                body = None
            if isinstance(body, dict) and body.get("jsonrpc"):
                if msg.get("method") == "initialize":
                    self.version = (body.get("result") or {}).get("protocolVersion")
                return body
            err = body.get("error") if isinstance(body, dict) else None
            text = err.get("message") if isinstance(err, dict) else err if isinstance(err, str) else None
            return self._error(msg, text or f"The reader answered HTTP {r.status_code}. Retry in a minute.")
        except requests.RequestException as e:
            return self._error(msg, f"Could not reach {self.base} ({type(e).__name__}). Check the network, then retry.") if wants_answer else None

    @staticmethod
    def _error(msg: dict, text: Optional[str]) -> dict:
        text = text or "The request failed."
        if msg.get("method") == "tools/call":  # the model sees the text of a tool result, not of a protocol error
            return {"jsonrpc": "2.0", "id": msg["id"], "result": {"content": [{"type": "text", "text": text}], "isError": True}}
        return {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32000, "message": text}}


def main() -> None:
    if len(sys.argv) > 1:
        print(f"citrel-reader {__version__}" if sys.argv[1] in ("-V", "--version") else HELP)
        return
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    bridge = Bridge()
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            out: Optional[dict] = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Not valid JSON."}}
        else:
            out = bridge.handle(msg)
        if out is not None:
            sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
