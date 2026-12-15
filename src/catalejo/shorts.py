"""Net short positions in Spanish shares, from the CNMV's daily file.

The CNMV publishes every net short position of 0.5% or more in one Excel file,
updated every working day: the positions open today and every change since
2010. This module downloads it, cleans it up and lets you filter it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date
from typing import Any

import xlrd  # type: ignore[import-untyped]

from catalejo._http import HttpClient
from catalejo._parse import CNMVParseError
from catalejo.filings import _default_client, _fold
from catalejo.models import ShortPosition

SHORTS_URL = "https://www.cnmv.es/DocPortal/Posiciones-Cortas/NetShortPositions.xls"
CACHE_TTL = 6 * 3600.0  # the file changes once a day

DATE_SHEET = "Fecha_-_Date"
CURRENT_SHEET = "Última_-_Current"
SERIES_SHEET = "Serie_-_Series"  # every change of the positions open today
PREVIOUS_SHEET = "Anteriores_-_Previous"  # every change of the positions already closed
# Start of each column name, e.g. "Tenedor de la Posición / Position holder".
COLUMNS = ("LEI", "ISIN", "Emisor", "Tenedor", "Fecha", "Posición")


@dataclass(frozen=True, slots=True)
class ShortPositionsFile:
    published_on: date
    """Date of the file, as the CNMV writes it in the "Fecha" sheet."""
    current: list[ShortPosition]
    """Positions open today, one per holder and company."""
    history: list[ShortPosition]
    """Every published change, newest first, without the file's duplicate rows."""


def short_positions(
    issuer: str | None = None,
    *,
    holder: str | None = None,
    since: date | None = None,
    until: date | None = None,
    current_only: bool = False,
    client: HttpClient | None = None,
) -> list[ShortPosition]:
    """Net short positions published at the CNMV, newest first.

    By default every published change since 2010. ``current_only=True`` keeps
    only the positions open today, one per holder and company.

    `issuer` is an ISIN, an LEI or part of the company name ("acciona"); the
    file has no NIF. `holder` is part of the holder's name ("blackrock").
    `since` / `until` filter by position date.

    >>> catalejo.short_positions("ES0125220311", current_only=True)  # doctest: +SKIP
    [ShortPosition(issuer='ACCIONA, S.A.', isin='ES0125220311', ...)]
    """
    return select(
        load(client),
        issuer=issuer,
        holder=holder,
        since=since,
        until=until,
        current_only=current_only,
    )


def load(client: HttpClient | None = None) -> ShortPositionsFile:
    """Download (or read from the cache) and parse the CNMV's file."""
    client = client or _default_client()
    return parse_short_positions(client.get(SHORTS_URL, ttl=CACHE_TTL).content)


def select(
    file: ShortPositionsFile,
    *,
    issuer: str | None = None,
    holder: str | None = None,
    since: date | None = None,
    until: date | None = None,
    current_only: bool = False,
) -> list[ShortPosition]:
    found = file.current if current_only else file.history
    if issuer is not None:
        found = [p for p in found if _matches_issuer(p, issuer)]
    if holder is not None:
        query = _fold(holder.strip())
        if not query:
            raise ValueError("holder can't be empty")
        found = [p for p in found if query in _fold(p.holder)]
    if since is not None:
        found = [p for p in found if p.position_date >= since]
    if until is not None:
        found = [p for p in found if p.position_date <= until]
    return found


def parse_short_positions(content: bytes) -> ShortPositionsFile:
    """Parse the CNMV's NetShortPositions.xls."""
    try:
        book = xlrd.open_workbook(file_contents=content)
    except Exception as e:  # xlrd raises several kinds of errors on a bad file
        raise CNMVParseError(f"the short positions file isn't the Excel we expected ({e})") from e

    current = _sort(_read(book, CURRENT_SHEET, is_current=True))
    # Compared without the flag, so a history row matches its open position.
    open_now = {replace(p, is_current=False) for p in current}
    # The same row can appear up to four times; a dict keeps the first, in order.
    unique: dict[ShortPosition, None] = {}
    for p in [*_read(book, SERIES_SHEET), *_read(book, PREVIOUS_SHEET)]:
        unique.setdefault(p)
    # Flag the rows of the history that are the positions open today.
    history = [replace(p, is_current=True) if p in open_now else p for p in unique]
    return ShortPositionsFile(
        published_on=_published_on(book), current=current, history=_sort(history)
    )


def _sort(positions: list[ShortPosition]) -> list[ShortPosition]:
    positions = sorted(positions, key=lambda p: (p.issuer, p.holder))
    return sorted(positions, key=lambda p: p.position_date, reverse=True)


def _sheet(book: Any, name: str) -> Any:
    try:
        return book.sheet_by_name(name)
    except xlrd.XLRDError:
        raise CNMVParseError(f"sheet {name!r} is missing from the short positions file") from None


def _read(book: Any, name: str, *, is_current: bool = False) -> list[ShortPosition]:
    sheet = _sheet(book, name)
    # The column names are in the first row that starts with "LEI" (today, the fourth).
    header = next(
        (r for r in range(min(sheet.nrows, 20)) if _text(sheet.cell_value(r, 0)) == "LEI"), None
    )
    if header is None:
        raise CNMVParseError(f"no column names in sheet {name!r}")
    columns = [_text(v) for v in sheet.row_values(header)]
    if len(columns) < len(COLUMNS) or not all(
        c.startswith(expected) for c, expected in zip(columns[: len(COLUMNS)], COLUMNS, strict=True)
    ):
        raise CNMVParseError(f"unexpected columns in sheet {name!r}: {columns}")

    out: list[ShortPosition] = []
    for r in range(header + 1, sheet.nrows):
        lei, isin, issuer, holder, when, pct = sheet.row_values(r, 0, len(COLUMNS))
        if not _text(isin):
            continue  # blank line
        out.append(
            ShortPosition(
                issuer=_text(issuer),
                isin=_text(isin).upper(),
                issuer_lei=_text(lei).upper(),
                holder=_text(holder),
                position_date=_date(when, book.datemode, name),
                net_short_pct=_pct(pct, name),
                is_current=is_current,
            )
        )
    return out


def _published_on(book: Any) -> date:
    sheet = _sheet(book, DATE_SHEET)
    for r in range(sheet.nrows):
        for value in sheet.row_values(r):
            try:
                return date.fromisoformat(_text(value))
            except ValueError:
                continue
    raise CNMVParseError(f"no date in sheet {DATE_SHEET!r}")


def _text(value: object) -> str:
    return str(value).strip()


def _date(value: object, datemode: int, sheet: str) -> date:
    if isinstance(value, float):  # a real Excel date, in case the CNMV starts using them
        return xlrd.xldate_as_datetime(value, datemode).date()  # type: ignore[no-any-return]
    try:
        return date.fromisoformat(_text(value))  # today they are text: " 2026-12-14 "
    except ValueError:
        raise CNMVParseError(f"unexpected date {value!r} in sheet {sheet!r}") from None


def _pct(value: object, sheet: str) -> float:
    try:
        return float(value if isinstance(value, float) else _text(value).replace(",", "."))
    except ValueError:
        raise CNMVParseError(f"unexpected percentage {value!r} in sheet {sheet!r}") from None


def _matches_issuer(p: ShortPosition, query: str) -> bool:
    q = query.strip()
    if not q:
        raise ValueError("issuer can't be empty")
    code = q.upper().replace(" ", "")
    if code in (p.isin, p.issuer_lei):
        return True
    return _fold(q) in _fold(p.issuer)
