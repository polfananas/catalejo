"""MCP server exposing CNMV filings, short positions and directors' dealings to AI agents."""

from __future__ import annotations

import dataclasses
import logging
import warnings
from datetime import date
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field

import catalejo
from catalejo import shorts

mcp = FastMCP("catalejo")
# FastMCP has no `version` argument: without this, clients see the version of the
# `mcp` library instead of catalejo's.
mcp._mcp_server.version = catalejo.__version__

SOURCE = "CNMV official registers (cnmv.es)"
Kind = Literal["IP", "OIR", "all"]
Limit = Annotated[int, Field(ge=1, le=200, description="Max filings returned, newest first.")]


def _as_dict(f: catalejo.Filing) -> dict[str, Any]:
    d = dataclasses.asdict(f)
    d["registered_at"] = f.registered_at.isoformat()  # datetime isn't JSON
    return d


def _search(limit: int, **kwargs: Any) -> dict[str, Any]:
    """Run catalejo.filings and say plainly whether the answer is complete."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", catalejo.IncompleteResultsWarning)
        found = catalejo.filings(**kwargs)
    complete = not any(issubclass(w.category, catalejo.IncompleteResultsWarning) for w in caught)

    result: dict[str, Any] = {
        "filings": [_as_dict(f) for f in found[:limit]],
        "found": len(found),
        "returned": min(len(found), limit),
        "complete": complete,
        "source": SOURCE,
    }
    if not complete:
        result["note"] = (
            "The CNMV search hit catalejo's page limit, so older filings in this window are "
            "missing. Use a shorter window, or search by NIF."
        )
    elif len(found) > limit:
        result["note"] = f"Showing the newest {limit} of {len(found)}. Raise `limit` for more."
    return result


@mcp.tool()
def latest_filings(
    days: Annotated[int, Field(ge=1, le=14, description="Last N days (1-14).")] = 3,
    kind: Kind = "all",
    limit: Limit = 50,
) -> dict[str, Any]:
    """Latest filings published at the Spanish CNMV, newest first.

    kind: "IP" = price-sensitive announcements, "OIR" = other regulatory announcements.
    For one company, or for longer periods, use `issuer_filings`.

    `complete` is false if the search was cut short; `found` counts every match,
    `returned` how many are in `filings`. In each filing, `issuer` is the company
    the filing is about: a bidder's announcements about a takeover, for example,
    are filed under the target.
    """
    return _search(limit, days=days, kind=kind)


@mcp.tool()
def issuer_filings(
    issuer: str,
    days: Annotated[int, Field(ge=1, le=366)] = 7,
    kind: Kind = "all",
    since: date | None = None,
    until: date | None = None,
    limit: Limit = 50,
) -> dict[str, Any]:
    """Filings from one specific company at the Spanish CNMV, newest first.

    issuer: its Spanish tax id / NIF ("A64907306") is best: the CNMV filters by it
    directly, so even years of history come back in seconds. A company name or part
    of it ("Cellnex", "telefonica") also works but scans every filing, so keep
    `days` small (7-14) when searching by name.
    since / until: optional date range (YYYY-MM-DD) for history; overrides `days`.
    Price-sensitive announcements (IP) exist from Feb 2020 onwards.

    `complete` is false if the search was cut short; `found` counts every match,
    `returned` how many are in `filings`.
    """
    return _search(limit, days=days, kind=kind, issuer=issuer, since=since, until=until)


@mcp.tool()
def short_positions(
    issuer: str | None = None,
    holder: str | None = None,
    history: bool = False,
    since: date | None = None,
    until: date | None = None,
    limit: Annotated[
        int, Field(ge=1, le=500, description="Max positions returned, newest first.")
    ] = 100,
) -> dict[str, Any]:
    """Net short positions in Spanish shares, as published by the CNMV.

    Under the EU Short Selling Regulation, a net short position of 0.5% of a
    company's share capital or more must be published, and again with every
    change of 0.1%, including the one that takes it below 0.5%. Positions are
    published the trading day after their date.

    By default, the positions open today (one per holder and company). With
    history=true, every published change since 2010, newest first: use it to see
    how a position built up or was closed. Values below 0.5 in the history are
    the last update of a closed position.

    issuer: ISIN ("ES0125220311"), LEI or part of the company name ("acciona").
    The file has no Spanish NIF. holder: part of the holder's name ("blackrock").
    since / until: filter by position date (YYYY-MM-DD).
    `as_of` is the date of the CNMV file the data comes from.
    """
    file = shorts.load()
    found = shorts.select(
        file, issuer=issuer, holder=holder, since=since, until=until, current_only=not history
    )
    result: dict[str, Any] = {
        "positions": [_short_as_dict(p) for p in found[:limit]],
        "found": len(found),
        "returned": min(len(found), limit),
        "as_of": file.published_on.isoformat(),
        "source": SOURCE,
    }
    if len(found) > limit:
        result["note"] = f"Showing the newest {limit} of {len(found)}. Raise `limit` for more."
    return result


def _short_as_dict(p: catalejo.ShortPosition) -> dict[str, Any]:
    d = dataclasses.asdict(p)
    d["position_date"] = p.position_date.isoformat()
    return d


@mcp.tool()
def director_dealings(
    issuer: str | None = None,
    declarant: str | None = None,
    days: Annotated[int, Field(ge=1, le=366)] = 30,
    since: date | None = None,
    until: date | None = None,
    transactions: bool = False,
    limit: Annotated[
        int, Field(ge=1, le=200, description="Max notifications returned, newest first.")
    ] = 50,
) -> dict[str, Any]:
    """Transactions by managers of Spanish listed companies (directors, senior managers)
    and by people closely associated with them (art. 19 MAR), newest first.

    issuer: NIF ("A47412333") or LEI is best: the CNMV filters by them, so years of
    history come back fast. Part of the company name also works but scans every
    notification in the window, so keep `days` small. declarant: part of the name
    of whoever notified. since / until: date range (YYYY-MM-DD); overrides `days`.
    Notifications exist from May 2018.

    By default you get the notifications (who, which company, when). With
    transactions=true each one also gets its transactions, read from its PDF:
    instrument, nature ("Compra" = buy, "Venta" = sell, "Otros" = other, e.g. shares
    delivered as pay), date, venue (XMAD = Spanish exchange, XOFF = off venue),
    volume, unit price, currency, plus the declarant's job title and any free-text
    note. That's one download per notification, so only the first 20 get them.
    """
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", catalejo.IncompleteResultsWarning)
        found = catalejo.director_dealings(
            days=days, issuer=issuer, declarant=declarant, since=since, until=until
        )
    complete = not any(issubclass(w.category, catalejo.IncompleteResultsWarning) for w in caught)

    items = []
    for i, d in enumerate(found[:limit]):
        item = dataclasses.asdict(d)
        item["notified_on"] = d.notified_on.isoformat()
        if transactions and i < MAX_PDFS:
            item.update(_dealing_details(d))
        items.append(item)
    result: dict[str, Any] = {
        "dealings": items,
        "found": len(found),
        "returned": len(items),
        "complete": complete,
        "source": SOURCE,
    }
    if not complete:
        result["note"] = (
            "The CNMV search hit catalejo's page limit, so older notifications in this window "
            "are missing. Use a shorter window, or search by NIF or LEI."
        )
    elif len(found) > limit:
        result["note"] = f"Showing the newest {limit} of {len(found)}. Raise `limit` for more."
    elif transactions and len(items) > MAX_PDFS:
        result["note"] = f"Only the newest {MAX_PDFS} notifications include their transactions."
    return result


MAX_PDFS = 20


def _dealing_details(d: catalejo.DirectorDealing) -> dict[str, Any]:
    """The PDF's contents for one notification, or why they couldn't be read."""
    try:
        details = catalejo.dealing_details(d)
    except (catalejo.CNMVParseError, catalejo.CNMVRequestError, ValueError, ImportError) as e:
        return {"transactions_error": str(e)}
    out = dataclasses.asdict(details)
    for t in out["transactions"]:
        t["traded_on"] = t["traded_on"].isoformat()
    return out


def main() -> None:
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one INFO line per request is noise
    mcp.run()  # stdio by default


if __name__ == "__main__":
    main()
