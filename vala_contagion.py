"""
Portfolio Contagion Agent

Discovers hidden shared dependencies across your stock holdings.
Your "diversified" portfolio might share a single point of failure.

Uses the Vala-Fi financial knowledge graph (SEC 10-K filing data).
Get a free API key: https://valafi.dev/signup
"""

import os
import re
import sys
import httpx
from collections import defaultdict
from itertools import combinations

BASE_URL = "https://api.valafi.dev"
MAX_TICKERS = 20
TICKER_RE = re.compile(r'^[A-Z]{1,5}(\.[A-Z])?$')


def validate_tickers(tickers):
    """Validate and sanitize ticker symbols."""
    clean = []
    for t in tickers:
        t = t.upper().strip()
        if not TICKER_RE.match(t):
            print(f"  Skipping invalid ticker: {t}")
            continue
        clean.append(t)
    if not clean:
        print("No valid tickers provided.")
        print("Tickers must be 1-5 uppercase letters (e.g., AAPL, NVDA, BRK.B)")
        sys.exit(1)
    if len(clean) > MAX_TICKERS:
        print(f"Maximum {MAX_TICKERS} tickers per analysis (you passed {len(clean)}).")
        print("The free tier allows 50 API calls/day; large portfolios exceed this.")
        sys.exit(1)
    return clean


def get_client():
    """Create an authenticated API client."""
    api_key = os.environ.get("VALAFI_API_KEY", "")
    if not api_key:
        print("Set your API key first:")
        print("  export VALAFI_API_KEY=vfi_your_key_here")
        print()
        print("Get a free key at https://valafi.dev/signup")
        sys.exit(1)
    return httpx.Client(
        base_url=BASE_URL,
        headers={"X-API-Key": api_key},
        timeout=30.0,
    )


client = None


def map_holdings(portfolio):
    """Map supply chain relationships for each portfolio holding."""
    print("Mapping supply chains for each holding...\n")
    holding_deps = {}

    for ticker in portfolio:
        print(f"  {ticker}...", end=" ", flush=True)
        try:
            resp = client.get(f"/v1/company/{ticker}/supply-chain", params={
                "direction": "both",
                "hops": 1,
            })
            resp.raise_for_status()
            data = resp.json()

            deps = []
            for edge in data.get("suppliers", []):
                source = edge["source"]
                target = edge["target"]

                dep = target if source["ticker"] == ticker else source
                if dep["ticker"] == ticker:
                    continue

                deps.append({
                    "ticker": dep["ticker"],
                    "name": dep.get("name", dep["ticker"]),
                    "relationship_type": edge.get("relationship_type", ""),
                    "strength": edge.get("strength", 0),
                    "evidence": edge.get("evidence", ""),
                })

            holding_deps[ticker] = deps
            print(f"{len(deps)} connections")
        except httpx.HTTPStatusError as e:
            print(f"error ({e.response.status_code})")
            holding_deps[ticker] = []

    print()
    return holding_deps


def find_contagion_nodes(portfolio, holding_deps):
    """Identify dependencies shared by 2+ portfolio holdings."""
    portfolio_set = set(portfolio)
    dep_map = defaultdict(dict)  # dep_ticker -> {holding: best_entry}
    dep_names = {}
    dep_evidence = {}

    for ticker, deps in holding_deps.items():
        for dep in deps:
            dep_ticker = dep["ticker"]
            dep_names[dep_ticker] = dep["name"]

            # Deduplicate: keep strongest edge per (dep, holding) pair
            existing = dep_map[dep_ticker].get(ticker)
            if not existing or dep["strength"] > existing["strength"]:
                dep_map[dep_ticker][ticker] = {
                    "holding": ticker,
                    "relationship": dep["relationship_type"],
                    "strength": dep["strength"],
                }

            if dep["evidence"] and (
                dep_ticker not in dep_evidence
                or dep["strength"] > dep_evidence[dep_ticker][1]
            ):
                dep_evidence[dep_ticker] = (
                    dep["evidence"], dep["strength"], ticker
                )

    # Split into external contagion (not in portfolio) and internal links
    external = {}
    internal = {}

    for dep_ticker, holdings_dict in dep_map.items():
        if len(holdings_dict) < 2:
            continue
        holdings = list(holdings_dict.values())
        node = {
            "ticker": dep_ticker,
            "name": dep_names[dep_ticker],
            "holdings": holdings,
            "count": len(holdings),
            "pct": len(holdings) / len(portfolio),
            "evidence": dep_evidence.get(dep_ticker),
        }
        if dep_ticker in portfolio_set:
            node["risk"] = "LINKED"
            node["reason"] = f"Portfolio holdings depend on each other"
            internal[dep_ticker] = node
        else:
            external[dep_ticker] = node

    external = dict(sorted(external.items(), key=lambda x: -x[1]["count"]))
    internal = dict(sorted(internal.items(), key=lambda x: -x[1]["count"]))
    return external, internal


def score_exposure(contagion_nodes, portfolio):
    """Check concentration risk for holdings connected to contagion nodes."""
    print("Checking concentration risk...\n")

    holdings_to_check = set()
    for node in contagion_nodes.values():
        for h in node["holdings"]:
            holdings_to_check.add(h["holding"])

    exposure_cache = {}
    for ticker in holdings_to_check:
        print(f"  {ticker}...", end=" ", flush=True)
        try:
            resp = client.get(f"/v1/exposure/{ticker}")
            resp.raise_for_status()
            exposure_cache[ticker] = resp.json()
            score = exposure_cache[ticker].get("exposure_score", 0)
            print(f"exposure {score:.2f}")
        except httpx.HTTPStatusError:
            print("no data")
            exposure_cache[ticker] = None

    print()

    for dep_ticker, node in contagion_nodes.items():
        risk_flags = {}  # holding -> best risk flag (deduplicated)
        for h in node["holdings"]:
            exp = exposure_cache.get(h["holding"])
            if not exp:
                continue
            for risk in exp.get("concentration_risks", []):
                supplier = risk.get("supplier", {})
                if supplier.get("ticker") == dep_ticker:
                    flag = {
                        "holding": h["holding"],
                        "risk_level": risk.get("risk_level", "unknown"),
                        "dependency_type": risk.get("dependency_type", ""),
                    }
                    existing = risk_flags.get(h["holding"])
                    if not existing or flag["dependency_type"] == "sole_supplier":
                        risk_flags[h["holding"]] = flag

        flags = list(risk_flags.values())
        sole_sources = [r for r in flags if r["dependency_type"] == "sole_supplier"]
        high_risks = [r for r in flags if r["risk_level"] in ("high", "critical")]

        if sole_sources:
            node["risk"] = "CRITICAL"
            node["reason"] = (
                f"Sole supplier for {len(sole_sources)} holding"
                + ("s" if len(sole_sources) > 1 else "")
            )
        elif high_risks:
            node["risk"] = "HIGH"
            node["reason"] = (
                f"High concentration risk for {len(high_risks)} holding"
                + ("s" if len(high_risks) > 1 else "")
            )
        elif flags:
            node["risk"] = "MODERATE"
            node["reason"] = (
                f"Concentration risk in {len(flags)} holding"
                + ("s" if len(flags) > 1 else "")
            )
        else:
            node["risk"] = "SHARED"
            node["reason"] = f"Shared dependency ({node['count']} holdings)"

        node["risk_flags"] = flags

    return contagion_nodes


def discover_hidden_paths(portfolio, holding_deps):
    """Find indirect connections between holdings with no shared deps."""
    dep_sets = {}
    for ticker, deps in holding_deps.items():
        dep_sets[ticker] = {d["ticker"] for d in deps}

    unconnected = []
    for a, b in combinations(portfolio, 2):
        shared = dep_sets.get(a, set()) & dep_sets.get(b, set())
        if not shared:
            unconnected.append((a, b))

    if not unconnected:
        return []

    print("Searching for hidden connections...\n")
    hidden = []
    for a, b in unconnected[:5]:
        print(f"  {a} <-> {b}...", end=" ", flush=True)
        try:
            resp = client.get(f"/v1/path/{a}/{b}")
            resp.raise_for_status()
            data = resp.json()
            path = data.get("path", [])
            length = data.get("path_length", 0)
            if path and length > 0:
                route = " -> ".join(p["ticker"] for p in path)
                print(f"connected! ({route})")
                hidden.append({
                    "from": a,
                    "to": b,
                    "path": path,
                    "length": length,
                    "route": route,
                })
            else:
                print("no path found")
        except httpx.HTTPStatusError:
            print("no path found")

    print()
    return hidden


def _print_nodes(nodes, portfolio, start=1):
    """Print a list of contagion nodes."""
    risk_order = {"CRITICAL": 0, "HIGH": 1, "MODERATE": 2, "SHARED": 3}
    sorted_nodes = sorted(
        nodes.values(),
        key=lambda x: (risk_order.get(x.get("risk", "SHARED"), 9), -x["count"]),
    )
    for i, node in enumerate(sorted_nodes, start):
        risk = node.get("risk", "SHARED")
        reason = node.get("reason", "")
        holdings_list = ", ".join(h["holding"] for h in node["holdings"])
        pct = node["pct"] * 100

        print(f"  #{i}  {node['ticker']} ({node['name'][:40]})")
        print(f"      Affects: {holdings_list}")
        print(f"      Impact:  {node['count']}/{len(portfolio)} holdings ({pct:.0f}% of portfolio)")
        print(f"      Risk:    {risk} -- {reason}")

        if node.get("evidence"):
            text, _, source = node["evidence"]
            print(f'      Source:   "{text[:120]}..." ({source} 10-K)')
        print()
    return sorted_nodes


def print_report(portfolio, external_nodes, internal_nodes, hidden_paths):
    """Print the full contagion report."""
    w = 70
    print("=" * w)
    print("  PORTFOLIO CONTAGION REPORT")
    print("  Hidden shared dependencies across your holdings")
    print("=" * w)
    print()
    print(f"  Portfolio: {', '.join(portfolio)}")
    print()

    all_nodes = {**external_nodes, **internal_nodes}
    if not all_nodes:
        print("  No shared dependencies found across your holdings.")
        print("  Your portfolio has no detected single points of failure.")
        print("=" * w)
        return

    # External contagion nodes
    if external_nodes:
        print("-" * w)
        print("  EXTERNAL CONTAGION (outside your portfolio)")
        print("-" * w)
        print()
        ext_sorted = _print_nodes(external_nodes, portfolio)

    # Internal portfolio interconnections
    if internal_nodes:
        print("-" * w)
        print("  PORTFOLIO INTERCONNECTIONS (your holdings depend on each other)")
        print("-" * w)
        print()
        _print_nodes(internal_nodes, portfolio, start=len(external_nodes) + 1)

    # Hidden paths
    if hidden_paths:
        print("-" * w)
        print("  HIDDEN CONNECTIONS")
        print("-" * w)
        print()
        for hp in hidden_paths:
            print(f"  {hp['from']} <-> {hp['to']}: {hp['route']} ({hp['length']} hops)")
        print()

    # Summary
    print("-" * w)
    print("  SUMMARY")
    print("-" * w)
    print()

    exposed = set()
    for node in all_nodes.values():
        for h in node["holdings"]:
            exposed.add(h["holding"])

    score = len(exposed) / len(portfolio) * 100
    critical = [n for n in all_nodes.values() if n.get("risk") == "CRITICAL"]
    high = [n for n in all_nodes.values() if n.get("risk") == "HIGH"]

    print(f"  Portfolio contagion score: {score:.0f}%")
    print(f"  ({len(exposed)}/{len(portfolio)} holdings share at least one dependency)")
    print()
    print(f"  External contagion nodes: {len(external_nodes)}")
    print(f"  Portfolio interconnects:  {len(internal_nodes)}")
    if critical:
        print(f"  CRITICAL nodes:          {len(critical)}")
    if high:
        print(f"  HIGH risk nodes:         {len(high)}")
    print()

    if external_nodes:
        top = list(external_nodes.values())[0]
        # Re-sort by risk
        risk_order = {"CRITICAL": 0, "HIGH": 1, "MODERATE": 2, "SHARED": 3}
        top = min(external_nodes.values(),
                  key=lambda x: (risk_order.get(x.get("risk", "SHARED"), 9), -x["count"]))
        print(f"  Worst-case scenario: If {top['ticker']} goes offline,")
        print(f"  {top['count']} of your {len(portfolio)} holdings are directly affected.")
        print()

    print("  Data source: SEC 10-K annual filings via Vala-Fi API")
    print("  Every relationship is traceable to a specific filing.")
    print("=" * w)
    print()


def analyze(portfolio=None):
    """Run the full portfolio contagion analysis."""
    global client
    client = get_client()

    if not portfolio:
        portfolio = [
            "AAPL", "NVDA", "AMD", "AVGO", "MSFT",
            "GOOGL", "TSLA", "AMZN", "META",
        ]

    portfolio = validate_tickers(portfolio)

    try:
        print()
        print("=" * 70)
        print("  PORTFOLIO CONTAGION AGENT")
        print("  Finding hidden shared dependencies in your holdings")
        print("=" * 70)
        print()

        # Step 1: Map supply chains
        holding_deps = map_holdings(portfolio)

        total = sum(len(d) for d in holding_deps.values())
        print(f"Mapped {total} total connections across {len(portfolio)} holdings.\n")

        # Step 2: Find shared dependencies (external vs internal)
        external, internal = find_contagion_nodes(portfolio, holding_deps)

        total_nodes = len(external) + len(internal)
        if total_nodes:
            print(f"Found {len(external)} external contagion nodes, {len(internal)} portfolio interconnections.\n")
            # Step 3: Score exposure (only for external — the real risk)
            if external:
                external = score_exposure(external, portfolio)
        else:
            print("No shared dependencies detected.\n")

        # Step 4: Discover hidden paths
        hidden_paths = discover_hidden_paths(portfolio, holding_deps)

        # Step 5: Report
        print_report(portfolio, external, internal, hidden_paths)
    finally:
        client.close()


if __name__ == "__main__":
    # Default: tech-heavy portfolio. Replace with your own holdings.
    my_portfolio = [
        "AAPL", "NVDA", "AMD", "AVGO", "MSFT",
        "GOOGL", "TSLA", "AMZN", "META",
    ]

    # Or pass tickers via command line:
    #   python vala_contagion.py AAPL NVDA AMD MSFT GOOGL
    if len(sys.argv) > 1:
        my_portfolio = sys.argv[1:]

    analyze(portfolio=my_portfolio)
