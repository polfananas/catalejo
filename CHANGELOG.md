# Changelog

## 0.3.0 (2026-12-16)

- `catalejo.director_dealings()`: notifications of trades by directors, senior managers and people closely associated with them (art. 19 MAR), since May 2018. Filter by NIF or LEI (done by the CNMV), company name, declarant and dates. `catalejo.dealing_details()` reads each notification's PDF: the transactions (instrument, buy or sell, date, venue, volume, price), the declarant's job title, whether it's an amendment and any free-text note; it fails instead of returning a partial table. Also as `catalejo dealings [--transactions]` in the CLI, a `director_dealings` MCP tool and in `to_frame()`. The `mcp` extra now includes `pypdf` (#5).
- `catalejo.short_positions()`: net short positions in Spanish shares (0.5% of the capital or more), open today or every change since 2010, from the CNMV's daily file. Filter by ISIN, LEI, company or holder name and position date. Duplicate rows, lower-case ISINs and padded dates in the file are cleaned up. Also as `catalejo shorts` in the CLI, a `short_positions` MCP tool and in `to_frame()`. New dependency: `xlrd`, to read the CNMV's `.xls` (#4).
- `CITATION.cff`, so GitHub shows a "Cite this repository" button.
- CI: `actions/checkout` and `actions/setup-python` v6 (Node 24).

## 0.2.0 (2026-11-28)

- `catalejo.to_frame()`: turn filings or securities into a pandas DataFrame, keeping the timezone of `registered_at`. Install with `pip install "catalejo[pandas]"`. Thanks to @8Ashwinee for the first outside contribution (#6).

## 0.1.3 (2026-11-15)

- A page with no results is only trusted when the CNMV says "no data". Anything else (a changed layout, an error page served as HTTP 200) now raises `CNMVParseError` instead of silently returning an empty list. Same for `securities()`.
- Searches that stop at `max_pages` now emit `IncompleteResultsWarning` (also in `securities()`, which used to stop silently). Pass `strict=True` to get an `IncompleteResultsError` instead.
- `filings()` no longer returns the same filing twice when a new one is registered while it pages through the results.
- The exceptions and the warning are importable from `catalejo`.
- MCP: both tools take a `limit` (1-200, default 50) and return `{filings, found, returned, complete, source}`, with a `note` when results are cut short. `latest_filings` covers up to 14 days; inputs are validated before any request. The server now reports catalejo's version.
- CLI: `--strict` for `filings` and `securities`; incomplete results print a clear warning on stderr.
- README: a worked example (the start of BBVA's bid for Sabadell) and the known limits.

## 0.1.2 (2026-11-15)

- Fix: filings whose title mentions the *Registro Mercantil* made `filings()` fail with "no registry number in entry". Found by the new weekly check against the real CNMV website.
- Fix: some filings link to a CNMV page instead of a PDF, with a relative link. `document_url` is now always a full URL.
- A weekly check against the real CNMV website now runs in CI and opens an issue if the CNMV pages change.

## 0.1.1 (2026-11-12)

- `catalejo` command line: `filings`, `securities`, `text` and `mcp`, with table, CSV or JSON output. Also runs as `python -m catalejo`, or without installing via `uvx catalejo`.
- The MCP server can be started with `catalejo mcp` (the `catalejo-mcp` command still works).
- `server.json` for the official MCP registry (`io.github.polfananas/catalejo`).

## 0.1.0 (2026-11-12)

First public release.

- `catalejo.filings()`: price-sensitive (IP) and other regulatory (OIR) announcements from the CNMV register, with full history since 2020, date ranges and server-side filtering by NIF.
- `catalejo.securities()`: ISINs registered under an issuer (shares, bonds...).
- `catalejo.document_text()`: text of the PDF attached to a filing (`catalejo[pdf]`).
- MCP server (`catalejo-mcp`, `catalejo[mcp]`) with `latest_filings` and `issuer_filings` tools.
- Polite by default: identifiable User-Agent, 1 request per second, on-disk cache.
