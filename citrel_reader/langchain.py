"""LangChain integration: a document loader and a tool.

    pip install "citrel-reader[langchain]"

    from citrel_reader.langchain import CitrelReaderLoader, CitrelReaderTool
    docs = CitrelReaderLoader(["https://example.com", "https://arxiv.org/pdf/1706.03762"]).load()
    tool = CitrelReaderTool()   # give it to an agent: it reads a URL and returns markdown
"""
from __future__ import annotations

from typing import Iterable, Iterator, Optional, Type

from langchain_core.document_loaders import BaseLoader
from langchain_core.documents import Document
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field

from . import Client, Page


def _doc(p: Page) -> Document:
    meta = {"source": p.final_url or p.url, "url": p.url, "title": p.title, "mode": p.mode, "units_charged": p.units_charged}
    if not p.ok:
        meta["problem"] = p.problem
    return Document(page_content=p.markdown, metadata={k: v for k, v in meta.items() if v is not None})


class CitrelReaderLoader(BaseLoader):
    """Load public web pages, PDFs and JavaScript apps as markdown Documents. Pages behind walls are skipped
    (``include_failed=True`` keeps them as empty Documents with ``metadata["problem"]``)."""

    def __init__(self, urls: Iterable[str], api_key: Optional[str] = None, render: str = "auto",
                 full: bool = True, include_failed: bool = False, client: Optional[Client] = None):
        self.urls = list(urls)
        self.client = client or Client(api_key=api_key)
        self.render, self.full, self.include_failed = render, full, include_failed

    def lazy_load(self) -> Iterator[Document]:
        for u in self.urls:
            p = self.client.read_all(u, render=self.render) if self.full else self.client.read(u, render=self.render)
            if p.ok or self.include_failed:
                yield _doc(p)


class ReadWebPageInput(BaseModel):
    """What the model may pass to the tool."""

    url: str = Field(description="The address of the page, PDF or feed.")
    find: Optional[str] = Field(default=None, description="Optional: a word or a short phrase. You get only the passages that hold it. Good for long PDFs.")
    offset: int = Field(default=0, description="Optional: read on in a long page from this character.")


class CitrelReaderTool(BaseTool):
    """Read one public web page, PDF or JavaScript app and return clean markdown."""

    name: str = "read_web_page"
    description: str = ("Read a public web page, PDF or JavaScript app and get its text as markdown. "
                        "If the page is behind a bot check, login, paywall or robots.txt, you get the reason instead.")
    args_schema: Type[BaseModel] = ReadWebPageInput
    client: Client = Field(default_factory=Client, exclude=True)
    max_chars: int = 30000

    model_config = {"arbitrary_types_allowed": True}

    def _run(self, url: str, find: Optional[str] = None, offset: int = 0) -> str:
        p = self.client.read(url.strip(), max_chars=self.max_chars, find=find or None, offset=offset or None)
        if not p.ok:
            reason = p.blocked or p.error or {}
            return f"Could not read {url}: {p.problem}. {reason.get('next_step') or reason.get('message') or ''}".strip()
        more = f"\n\n[More text: read again with offset={p.next_offset}]" if p.next_offset is not None else ""
        return f"{('# ' + p.title + chr(10) + chr(10)) if p.title and not p.markdown.startswith('#') else ''}{p.markdown}{more}"
