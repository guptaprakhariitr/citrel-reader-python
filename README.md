# citrel-reader

Read any public web page, PDF or JavaScript app as clean markdown, for AI agents and RAG pipelines. No key needed to start.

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

## Use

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
