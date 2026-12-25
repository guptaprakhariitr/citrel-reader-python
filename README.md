# citrel-reader

<!-- mcp-name: io.github.guptaprakhariitr/web-to-markdown-mcp -->

Read any public web page, PDF or JavaScript app as clean markdown. This package is an **MCP server** for Claude Code, Cursor and other AI agents, and a **Python client** for scripts and RAG pipelines. The first reads each day need no key; after the free trial you pay per use ($1 per 1,000 pages or PDFs), with no subscription.

```bash
claude mcp add citrel-reader -- uvx citrel-reader
```

It uses [Citrel Reader](https://reader.citrel.ai), a hosted service made by the owner of this repo. The URLs you read are sent to `reader.citrel.ai`. We don't train on your content ([privacy](https://reader.citrel.ai/privacy)).

## Get started with Claude Code

Paste this into Claude Code or Cursor:

```text
Install the Python package citrel-reader (pip install citrel-reader), read its README at
https://github.com/guptaprakhariitr/citrel-reader-python, then show me how to read
https://example.com as markdown with it. No API key is needed for the first reads.
```

## Install

```bash
pip install citrel-reader                 # core (only needs requests)
pip install "citrel-reader[langchain]"    # + LangChain loader and tool
pip install "citrel-reader[llamaindex]"   # + LlamaIndex reader
pip install "citrel-reader[haystack]"     # + Haystack component
```

## MCP server for Claude Code, Cursor and other clients

You need [uv](https://docs.astral.sh/uv/); Node and a browser are not needed.

Claude Code: `claude mcp add citrel-reader -- uvx citrel-reader`

Cursor (`~/.cursor/mcp.json`), Claude Desktop, Windsurf and Cline use the same block:

```json
{
  "mcpServers": {
    "citrel-reader": { "command": "uvx", "args": ["citrel-reader"] }
  }
}
```

| Tool | What it does |
|---|---|
| `read_page` | One URL (page, PDF, Excel, Word or JavaScript app) as markdown. `pages` picks PDF pages, `find` returns only the passages with a phrase |
| `read_pages` | Up to 5 URLs in one call |
| `check_url` | Free: can this page be read, and what does it cost? |
| `get_balance`, `get_account`, `buy_credits` | Units left, usage, and a payment link for a person when the credits are used up |

What it does on your machine: it passes each tool call to `https://reader.citrel.ai/mcp`. When the free reads of the day are used up, it creates a key with a free trial (one call, no email) and saves it in `~/.agent-reader/credentials.json` (mode 600). To use your own key, set `CITREL_READER_API_KEY`. It is not for web search or whole-site crawls.

## Use from Python

```python
from citrel_reader import Client

c = Client()                                   # no key: the first reads each day are free
page = c.read("https://example.com")
print(page.title, page.markdown)

pdf = c.read("https://arxiv.org/pdf/1706.03762", pages="1-2")   # PDFs: only the pages you need
hits = c.read("https://arxiv.org/pdf/1706.03762", find="label smoothing")   # only the passages with this phrase
full = c.read_all("https://en.wikipedia.org/wiki/Markdown")     # follows long pages to the end
info = c.check("https://medium.com/@nodejs/some-post")          # free: readable? cost? wall?
```

For more than the free reads, get a key in one call (free trial, no forms) and keep it:

```python
key = c.signup()          # or set CITREL_READER_API_KEY
pages = c.read_many(["https://a.example", "https://b.example"])  # batches of 5 with a key
```

When credits run out, `OutOfCredits.claim_url` is the page where a person adds credits (one-time packs from $10).

## Walls are reported, never bypassed

Bot checks, logins, paywalls and robots.txt come back as `page.ok == False` with `page.blocked` (a reason and a next step). They cost nothing.

## LangChain

```python
from citrel_reader.langchain import CitrelReaderLoader, CitrelReaderTool
docs = CitrelReaderLoader(["https://example.com"]).load()
tool = CitrelReaderTool()   # an agent tool: URL in, markdown out
```

## LlamaIndex

```python
from citrel_reader.llama_index import CitrelReader
docs = CitrelReader().load_data(["https://example.com"])
```

## Haystack

```python
from citrel_reader.haystack import CitrelFetcher
docs = CitrelFetcher().run(urls=["https://example.com"])["documents"]
```

## Price

1 unit = 1 plain page or PDF, 2 for a page that needs a browser. $10 = 10,000 units. Blocked and failed pages are free. Details: https://reader.citrel.ai/pricing

MIT license.
