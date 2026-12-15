"""The `catalejo` command: filings, securities, shorts, dealings, text and mcp."""

from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import os
import shutil
import sys
import warnings
from collections.abc import Callable, Sequence
from datetime import date, datetime
from typing import Any, Literal

import catalejo
from catalejo.errors import (
    CNMVParseError,
    CNMVRequestError,
    IncompleteResultsError,
    IncompleteResultsWarning,
)
from catalejo.models import DirectorDealing, Filing, FilingKind, Security, ShortPosition


def _start(value: str) -> date:
    """--since accepts a year ("2020", meaning 1 Jan) or a full date ("2020-03-15")."""
    if len(value) == 4 and value.isdigit():
        return date(int(value), 1, 1)
    return _iso(value)


def _end(value: str) -> date:
    """--until accepts a year ("2023", meaning 31 Dec) or a full date."""
    if len(value) == 4 and value.isdigit():
        return date(int(value), 12, 31)
    return _iso(value)


def _iso(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected YYYY or YYYY-MM-DD, got {value!r}") from None


def _plain(item: Filing | Security | ShortPosition | DirectorDealing) -> dict[str, Any]:
    return _dates_as_text(dataclasses.asdict(item))


def _dates_as_text(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v.isoformat() if isinstance(v, (date, datetime)) else v for k, v in d.items()}


def _cut(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 1] + "…"


def _filings_table(found: Sequence[Filing]) -> None:
    width = shutil.get_terminal_size((120, 20)).columns
    for f in found:
        head = f"{f.registered_at:%Y-%m-%d %H:%M}  {f.kind:<3}  {_cut(f.issuer, 28):<28}  "
        print(head + _cut(f.title, max(width - len(head), 20)))


def _securities_table(found: Sequence[Security]) -> None:
    for s in found:
        outstanding = f"{s.outstanding:,.0f}" if s.outstanding is not None else ""
        print(
            f"{s.isin}  {s.fisn or '':<24}  {s.cfi or '':<6}  {s.currency or '':<3}  {outstanding}"
        )


def _shorts_table(found: Sequence[ShortPosition]) -> None:
    for p in found:
        print(
            f"{p.position_date}  {p.net_short_pct:5.2f}%  {_cut(p.issuer, 28):<28}  "
            f"{_cut(p.holder, 44)}"
        )


def _dealings_table(found: Sequence[DirectorDealing]) -> None:
    for d in found:
        who = "close to a manager" if d.is_closely_associated else "manager"
        print(f"{d.notified_on}  {_cut(d.issuer, 28):<28}  {_cut(d.declarant, 34):<34}  {who}")


TRANSACTION_COLUMNS = [
    "notified_on",
    "registry_number",
    "issuer",
    "declarant",
    "position",
    "is_amendment",
    "isin",
    "instrument",
    "nature",
    "traded_on",
    "venue",
    "volume",
    "price",
    "currency",
]


def _transaction_rows(found: Sequence[DirectorDealing]) -> list[dict[str, Any]]:
    """One row per transaction, reading each notification's PDF."""
    rows = []
    for d in found:
        details = catalejo.dealing_details(d)
        for t in details.transactions:
            row = {
                "notified_on": d.notified_on,
                "registry_number": d.registry_number,
                "issuer": d.issuer,
                "declarant": d.declarant,
                "position": details.position,
                "is_amendment": details.is_amendment,
                **dataclasses.asdict(t),
            }
            rows.append(_dates_as_text({k: row[k] for k in TRANSACTION_COLUMNS}))
    return rows


def _transactions_table(rows: Sequence[dict[str, Any]]) -> None:
    for r in rows:
        print(
            f"{r['traded_on']}  {r['nature']:<6}  {r['volume']:>13,.0f} x {r['price']:>9.2f} "
            f"{r['currency']}  {_cut(r['issuer'], 26):<26}  {_cut(r['declarant'], 30)}"
        )


def _emit_rows(rows: list[dict[str, Any]], fmt: str) -> None:
    if fmt == "json":
        json.dump(rows, sys.stdout, ensure_ascii=False, indent=2)
        print()
    elif fmt == "csv":
        writer = csv.DictWriter(sys.stdout, fieldnames=TRANSACTION_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    else:
        _transactions_table(rows)


def _emit(
    items: Sequence[Any],
    fmt: str,
    cls: type[Filing] | type[Security] | type[ShortPosition] | type[DirectorDealing],
    table: Callable[[Sequence[Any]], None],
) -> None:
    if fmt == "json":
        json.dump([_plain(x) for x in items], sys.stdout, ensure_ascii=False, indent=2)
        print()
    elif fmt == "csv":
        writer = csv.DictWriter(sys.stdout, fieldnames=[f.name for f in dataclasses.fields(cls)])
        writer.writeheader()
        writer.writerows(_plain(x) for x in items)
    else:
        table(items)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="catalejo", description="Spanish CNMV public data from the command line."
    )
    parser.add_argument("--version", action="version", version=f"catalejo {catalejo.__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="command")

    p = sub.add_parser(
        "filings", help="price-sensitive (IP) and other regulatory (OIR) announcements"
    )
    p.add_argument("--days", type=int, default=7, help="last N days (default: 7)")
    p.add_argument("--kind", type=str.upper, choices=["IP", "OIR", "ALL"], default="ALL")
    p.add_argument("--issuer", help="NIF (fast) or part of the company name (scans everything)")
    p.add_argument("--since", type=_start, help="YYYY or YYYY-MM-DD, instead of --days")
    p.add_argument("--until", type=_end, help="YYYY or YYYY-MM-DD")
    p.add_argument("--limit", type=int, help="only the N newest")
    p.add_argument("--format", choices=["table", "csv", "json"], default="table")
    p.add_argument(
        "--strict", action="store_true", help="fail instead of warning if results are incomplete"
    )

    p = sub.add_parser("securities", help="ISINs registered under an issuer")
    p.add_argument("nif", help='Spanish tax id, e.g. "A64907306"')
    p.add_argument("--shares", action="store_true", help="only shares")
    p.add_argument("--format", choices=["table", "csv", "json"], default="table")
    p.add_argument(
        "--strict", action="store_true", help="fail instead of warning if results are incomplete"
    )

    p = sub.add_parser("shorts", help="net short positions (0.5%% of the capital or more)")
    p.add_argument("issuer", nargs="?", help="ISIN, LEI or part of the company name")
    p.add_argument("--holder", help="part of the holder's name, e.g. blackrock")
    p.add_argument(
        "--history",
        action="store_true",
        help="every published change since 2010, not just the positions open today",
    )
    p.add_argument("--since", type=_start, help="YYYY or YYYY-MM-DD (position date)")
    p.add_argument("--until", type=_end, help="YYYY or YYYY-MM-DD (position date)")
    p.add_argument("--limit", type=int, help="only the N newest")
    p.add_argument("--format", choices=["table", "csv", "json"], default="table")

    p = sub.add_parser("dealings", help="transactions by managers and people close to them")
    p.add_argument("--issuer", help="NIF or LEI (fast) or part of the company name")
    p.add_argument("--declarant", help="part of the name of whoever notified")
    p.add_argument("--days", type=int, default=7, help="last N days (default: 7)")
    p.add_argument("--since", type=_start, help="YYYY or YYYY-MM-DD, instead of --days")
    p.add_argument("--until", type=_end, help="YYYY or YYYY-MM-DD")
    p.add_argument("--limit", type=int, help="only the N newest notifications")
    p.add_argument(
        "--transactions",
        action="store_true",
        help="read each notification's PDF and list its transactions (needs catalejo[pdf])",
    )
    p.add_argument("--format", choices=["table", "csv", "json"], default="table")
    p.add_argument(
        "--strict", action="store_true", help="fail instead of warning if results are incomplete"
    )

    p = sub.add_parser("text", help="text of a filed document (needs catalejo[pdf])")
    p.add_argument("url", help="the document_url of a filing")

    sub.add_parser("mcp", help="run the MCP server over stdio (needs catalejo[mcp])")
    return parser


def _run_mcp() -> int:
    try:
        from catalejo import mcp_server
    except ImportError:
        print(
            'catalejo: the MCP server needs an extra: pip install "catalejo[mcp]"', file=sys.stderr
        )
        return 1
    mcp_server.main()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "mcp":
        return _run_mcp()
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", IncompleteResultsWarning)
            _run(args)
    except (
        CNMVRequestError,
        CNMVParseError,
        IncompleteResultsError,
        ValueError,
        ImportError,
    ) as e:
        print(f"catalejo: {e}", file=sys.stderr)
        return 1
    except BrokenPipeError:
        # `catalejo filings | head`: the reader went away, that's fine
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    for w in caught:
        if issubclass(w.category, IncompleteResultsWarning):
            print(f"catalejo: warning: {w.message} (--strict to fail instead)", file=sys.stderr)
    return 0


def _run(args: argparse.Namespace) -> None:
    if args.command == "filings":
        kind: FilingKind | Literal["all"] = "all" if args.kind == "ALL" else args.kind
        found = catalejo.filings(
            days=args.days,
            kind=kind,
            issuer=args.issuer,
            since=args.since,
            until=args.until,
            strict=args.strict,
        )
        _emit(found[: args.limit], args.format, Filing, _filings_table)
    elif args.command == "securities":
        secs = catalejo.securities(args.nif, strict=args.strict)
        if args.shares:
            secs = [s for s in secs if s.is_share]
        _emit(secs, args.format, Security, _securities_table)
    elif args.command == "shorts":
        positions = catalejo.short_positions(
            args.issuer,
            holder=args.holder,
            since=args.since,
            until=args.until,
            current_only=not args.history,
        )
        _emit(positions[: args.limit], args.format, ShortPosition, _shorts_table)
    elif args.command == "dealings":
        dealings = catalejo.director_dealings(
            days=args.days,
            issuer=args.issuer,
            declarant=args.declarant,
            since=args.since,
            until=args.until,
            strict=args.strict,
        )[: args.limit]
        if args.transactions:
            _emit_rows(_transaction_rows(dealings), args.format)
        else:
            _emit(dealings, args.format, DirectorDealing, _dealings_table)
    else:
        print(catalejo.document_text(args.url))


if __name__ == "__main__":
    sys.exit(main())
