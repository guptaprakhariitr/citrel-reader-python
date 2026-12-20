"""LlamaIndex integration: a reader that turns URLs into Documents.

    pip install "citrel-reader[llamaindex]"

    from citrel_reader.llama_index import CitrelReader
    docs = CitrelReader().load_data(["https://example.com"])
"""
from __future__ import annotations

from typing import List, Optional

from llama_index.core.readers.base import BaseReader
from llama_index.core.schema import Document

from . import Client


class CitrelReader(BaseReader):
    """Read public web pages, PDFs and JavaScript apps as markdown. Walls are skipped, never bypassed."""

    def __init__(self, api_key: Optional[str] = None, render: str = "auto", client: Optional[Client] = None):
        self.client = client or Client(api_key=api_key)
        self.render = render

    def load_data(self, urls: List[str], include_failed: bool = False) -> List[Document]:
        out = []
        for u in urls:
            p = self.client.read_all(u, render=self.render)
            if not p.ok and not include_failed:
                continue
            meta = {"url": p.url, "source": p.final_url or p.url, "title": p.title, "mode": p.mode}
            if not p.ok:
                meta["problem"] = p.problem
            out.append(Document(text=p.markdown, metadata={k: v for k, v in meta.items() if v is not None}))
        return out
