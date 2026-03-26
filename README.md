# vala-contagion

Your "diversified" portfolio might share a single point of failure. This agent finds it.

`vala-contagion` maps supply chain dependencies across your stock holdings and identifies shared dependencies — companies that, if disrupted, would hit multiple positions simultaneously. Every relationship is backed by SEC 10-K filing evidence.

## Quick start

```bash
git clone https://github.com/academicnair009/vala-contagion.git
cd vala-contagion

pip install -r requirements.txt

# Get a free API key at https://valafi.dev/signup
export VALAFI_API_KEY=vfi_your_key_here

python vala_contagion.py AAPL NVDA AMD AVGO MSFT GOOGL
```

## What it does

1. **Maps supply chains** for each holding (suppliers, customers, both directions)
2. **Finds shared dependencies** across your portfolio ("contagion nodes")
3. **Scores concentration risk** — is the shared dependency a sole supplier?
4. **Discovers hidden connections** between seemingly unrelated holdings
5. **Outputs a ranked contagion report** with SEC filing citations

## Sample output

```
======================================================================
  PORTFOLIO CONTAGION REPORT
  Hidden shared dependencies across your holdings
======================================================================

  Portfolio: AAPL, NVDA, AMD, AVGO, MSFT, GOOGL

----------------------------------------------------------------------
  EXTERNAL CONTAGION (outside your portfolio)
----------------------------------------------------------------------

  #1  TSM (Taiwan Semiconductor Manufacturing Company)
      Affects: AAPL, NVDA, AMD, AVGO
      Impact:  4/6 holdings (67% of portfolio)
      Risk:    MODERATE -- Concentration risk in 4 holdings
      Source:   "AMD relies on TSMC for production of ALL wafers for
                microprocessor and GPU products at 7 nanometer or
                smaller nodes..." (AMD 10-K)

  #2  CDW (CDW Corp)
      Affects: AAPL, NVDA, AVGO, MSFT, GOOGL
      Impact:  5/6 holdings (83% of portfolio)
      Risk:    SHARED -- Shared dependency (5 holdings)

----------------------------------------------------------------------
  PORTFOLIO INTERCONNECTIONS (your holdings depend on each other)
----------------------------------------------------------------------

  #15  GOOGL (Alphabet Inc.)
      Affects: AAPL, NVDA
      Risk:    LINKED -- Portfolio holdings depend on each other
      Source:   "Google Cloud is a major buyer of NVIDIA GPUs..." (NVDA 10-K)

----------------------------------------------------------------------
  SUMMARY
----------------------------------------------------------------------

  Portfolio contagion score: 100%
  (6/6 holdings share at least one dependency)

  External contagion nodes: 14
  Portfolio interconnects:  4

  Worst-case scenario: If TSM goes offline,
  4 of your 6 holdings are directly affected.

  Data source: SEC 10-K annual filings via Vala-Fi API
  Every relationship is traceable to a specific filing.
======================================================================
```

## How it works

The agent uses the [Vala-Fi API](https://valafi.dev) — a financial knowledge graph that extracts structured company relationships from SEC 10-K annual filings. It currently covers 5,200+ US public companies and 8,000+ relationships.

**Endpoints used:**

| Endpoint | Purpose |
|---|---|
| `GET /v1/company/{ticker}/supply-chain` | Map suppliers and customers for each holding |
| `GET /v1/exposure/{ticker}` | Check concentration risk (sole supplier detection) |
| `GET /v1/path/{ticker_a}/{ticker_b}` | Find hidden connections between unrelated holdings |

Full API docs: [valafi.dev/docs](https://valafi.dev/docs)

## Why structured data matters

An LLM cannot do this analysis with raw SEC filings. A 10-company portfolio means 800+ pages of 10-K text. The model will hallucinate relationships, miss connections, and exhaust its context window trying to cross-reference suppliers across companies.

This agent works because it uses pre-extracted, structured relationship data. Every edge in the graph has a ticker, a relationship type, a strength score, and a citation. The agent chains multiple API calls, reasons about intermediate results, and computes answers that would be impossible with raw text.

The same information exists in raw filings. But in that form, it's scattered and unstructured — high entropy. The API concentrates it into a form an agent can actually reason over.

## MCP integration

Vala-Fi has a remote MCP server compatible with Claude Desktop, Cursor, Windsurf, and any MCP-compatible client. Add it to your MCP config:

```json
{
  "mcpServers": {
    "vala-fi": {
      "url": "https://mcp.valafi.dev/mcp",
      "headers": {
        "X-API-Key": "vfi_your_key_here"
      }
    }
  }
}
```

This gives your AI assistant direct access to supply chain traversal, competitor mapping, path finding, and exposure scoring — no code needed.

## API limits

Free tier: 50 requests/day, 10 unique tickers/day. No credit card required.

A 6-ticker portfolio uses roughly 18 API calls (well within the daily limit).

- **Sign up**: [valafi.dev/signup](https://valafi.dev/signup)
- **Full docs**: [valafi.dev/docs](https://valafi.dev/docs)

## License

MIT
