"""Haystack integration: a fetcher component that outputs Documents.

    pip install "citrel-reader[haystack]"

    from citrel_reader.haystack import CitrelFetcher
    result = CitrelFetcher().run(urls=["https://example.com"])
    docs = result["documents"]
"""
from __future__ import annotations

from typing import List, Optional

from haystack import Document, component

from . import Client


@component
class CitrelFetcher:
    """Fetch public web pages, PDFs and JavaScript apps as markdown Documents. Walls are skipped, never bypassed."""

    def __init__(self, api_key: Optional[str] = None, render: str = "auto"):
        self.client = Client(api_key=api_key)
        self.render = render

    @component.output_types(documents=List[Document])
    def run(self, urls: List[str]):
        docs = []
        for u in urls:
            p = self.client.read_all(u, render=self.render)
            if p.ok:
                docs.append(Document(content=p.markdown, meta={"url": p.url, "title": p.title, "mode": p.mode}))
        return {"documents": docs}
