# vala-contagion

Your "diversified" portfolio might share a single point of failure. This agent finds it.

`vala-contagion` maps supply chain dependencies across your stock holdings and identifies shared dependencies — companies that, if disrupted, would hit multiple positions simultaneously. Every relationship is backed by SEC 10-K filing evidence.

## Quick start

```bash
git clone https://github.com/vala-fi/vala-contagion.git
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
  CONTAGION NODES (shared single points of failure)
----------------------------------------------------------------------

  #1  TSM (TSMC)
      Affects: AAPL, NVDA, AMD, AVGO
      Impact:  4/6 holdings (67% of portfolio)
      Risk:    CRITICAL -- Sole supplier for 2+ holdings
      Source:  "TSMC manufactures our custom silicon..." (AAPL 10-K)

  #2  INTC (Intel Corporation)
      Affects: MSFT, GOOGL, AMD
      Impact:  3/6 holdings (50% of portfolio)
      Risk:    HIGH -- High concentration risk for 2 holdings

----------------------------------------------------------------------
  HIDDEN CONNECTIONS
----------------------------------------------------------------------

  TSLA <-> NVDA: TSLA -> TSM -> NVDA (2 hops)

----------------------------------------------------------------------
  SUMMARY
----------------------------------------------------------------------

  Portfolio contagion score: 83%
  (5/6 holdings share at least one dependency)

  Worst-case scenario: If TSM goes offline,
  4 of your 6 holdings are directly affected.

  Data source: SEC 10-K annual filings via Vala-Fi API
  Every relationship is traceable to a specific filing.
======================================================================
```

## Why structured data matters

An LLM cannot do this analysis with raw SEC filings. A 10-company portfolio means 800+ pages of 10-K text. The model will hallucinate relationships, miss connections, and exhaust its context window trying to cross-reference suppliers across companies.

This agent works because it uses pre-extracted, structured relationship data from the [Vala-Fi API](https://valafi.dev). Every edge in the graph has a ticker, a relationship type, a strength score, and a citation. The agent chains multiple API calls, reasons about intermediate results, and computes answers that would be impossible with raw text.

The same information exists in raw filings. But in that form, it's scattered and unstructured — high entropy. The API concentrates it into a form an agent can actually reason over.

## Use with OpenClaw

Copy the skill into your OpenClaw skills folder:

```bash
cp -r openclaw/vala-contagion ~/.openclaw/skills/
```

Then ask your agent: *"Analyze my portfolio for shared supply chain dependencies: AAPL, NVDA, AMD, MSFT, GOOGL"*

### Or connect via MCP

Vala-Fi has a remote MCP server. Add it to your OpenClaw (or Claude Desktop, Cursor, etc.) config:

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

The agent gets direct access to all Vala-Fi tools — supply chain traversal, competitor mapping, path finding, exposure scoring — and can run the contagion analysis conversationally.

## API limits

Free tier: 50 requests/day, 10 unique tickers/day. No credit card.

A 9-ticker portfolio uses roughly 25 API calls (well within the daily limit).

- **Sign up**: [valafi.dev/signup](https://valafi.dev/signup)
- **Docs**: [valafi.dev/docs](https://valafi.dev/docs)

## License

MIT
