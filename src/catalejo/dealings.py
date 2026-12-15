"""Transactions by managers of listed companies and people close to them (art. 19 MAR).

Directors, senior managers and the people and companies closely associated with
them must notify every transaction in the company's shares or related instruments.
The CNMV lists the notifications since 1 May 2018; each one links to a PDF form
with the transactions (instrument, buy or sell, date, venue, volume and price).
"""

from __future__ import annotations

import io
import math
import re
import unicodedata
from datetime import date, datetime, timedelta

from catalejo._http import HttpClient
from catalejo._parse import MADRID, CNMVParseError, parse_dealings_page
from catalejo.filings import _as_nif, _default_client, _fold, incomplete
from catalejo.models import DealingDetails, DealingTransaction, DirectorDealing

RESULTS_URL = "https://www.cnmv.es/portal/Consultas/Directivos-Resultado"
FIRST_DAY = date(2018, 5, 1)  # earlier notifications are in an older, separate register

_LEI = re.compile(r"^[A-Z0-9]{18}\d{2}$")


def director_dealings(
    days: int = 7,
    issuer: str | None = None,
    *,
    declarant: str | None = None,
    since: date | None = None,
    until: date | None = None,
    max_pages: int = 50,
    strict: bool = False,
    client: HttpClient | None = None,
) -> list[DirectorDealing]:
    """Notifications of transactions by managers (and people close to them), newest first.

    By default the last `days` days; `since` / `until` for a date range instead.
    Notifications exist from 1 May 2018.

    `issuer` is a NIF or an LEI (the CNMV filters by them, so years of history
    come back fast) or part of the company name (scans everything in the window).
    `declarant` is part of the name of whoever notified.

    Each notification links to a PDF with the transactions: read it with
    :func:`dealing_details`. Each search reads at most `max_pages` pages of 10;
    if there are more you get an :class:`IncompleteResultsWarning` (or, with
    ``strict=True``, an :class:`IncompleteResultsError`).

    >>> catalejo.director_dealings(since=date(2026, 1, 1), issuer="A47412333")  # doctest: +SKIP
    """
    if days < 1:
        raise ValueError("days must be >= 1")
    window = _window(days, since, until)
    if declarant is not None:
        if not declarant.strip():
            raise ValueError("declarant can't be empty")
        window["declarante"] = declarant.strip()

    name: str | None = None
    searches: list[dict[str, str | int]] = [window]
    if issuer is not None:
        query = issuer.strip()
        if not query:
            raise ValueError("issuer can't be empty")
        code = query.upper().replace(" ", "")
        nif = _as_nif(query)
        if _LEI.match(code):
            searches = [{**window, "lei": code}]
        elif nif:
            # Like the filings search, the CNMV only matches the NIF in the form it stores it.
            searches = [{**window, "nif": v} for v in (nif, f"{nif[0]}-{nif[1:]}")]
        else:
            name = query

    client = client or _default_client()
    found: dict[int, DirectorDealing] = {}
    for params in searches:
        for d in _fetch_all_pages(client, params, max_pages, strict):
            found.setdefault(d.registry_number, d)  # pages can shift while we read them
    result = list(found.values())
    if name is not None:
        result = [d for d in result if _fold(name) in _fold(d.issuer)]
    result.sort(key=lambda d: (d.notified_on, d.registry_number), reverse=True)
    return result


def _window(days: int, since: date | None, until: date | None) -> dict[str, str | int]:
    # Unlike the IP/OIR listings, this one has no `dias` parameter: always a date range.
    until = until or datetime.now(MADRID).date()
    since = since or until - timedelta(days=days)
    if since > until:
        raise ValueError(f"since ({since}) is after until ({until})")
    return {"fechad": f"{since:%d/%m/%Y}", "fechah": f"{until:%d/%m/%Y}", "lang": "es"}


def _fetch_all_pages(
    client: HttpClient, params: dict[str, str | int], max_pages: int, strict: bool
) -> list[DirectorDealing]:
    out: list[DirectorDealing] = []
    for page_index in range(max_pages):  # zero-based
        page = parse_dealings_page(client.get(RESULTS_URL, {**params, "page": page_index}).text)
        out.extend(page.dealings)
        if page.is_last or not page.dealings:
            break
    else:
        incomplete(
            f"directors' dealings: stopped after max_pages={max_pages}, older ones are missing. "
            "Narrow the date range, search by NIF or LEI, or raise max_pages.",
            strict,
        )
    return out


def dealing_details(
    dealing: DirectorDealing | str, *, client: HttpClient | None = None
) -> DealingDetails:
    """The transactions and other details in a notification's PDF.

    Needs the optional dependency: ``pip install "catalejo[pdf]"``. The PDFs never
    change, so they're cached forever after the first download.
    """
    url = dealing.document_url if isinstance(dealing, DirectorDealing) else dealing
    response = (client or _default_client()).get(url, ttl=math.inf)
    if not response.content.startswith(b"%PDF"):
        raise ValueError(f"not a PDF ({response.content_type or 'unknown type'}): {url}")
    return parse_dealing_pdf(response.content)


# --- the PDF form ----------------------------------------------------------------

_NUMBER = r"-?[\d.]*\d(?:,\d+)?"  # Spanish format: "3015,00", "1.234,5"
# One transaction, as laid out in columns by pypdf's layout mode (two or more spaces
# between columns). The instrument code can be missing.
_ROW = re.compile(
    r"^\s*(?:(?P<code>\S+)\s{2,})?(?P<instrument>\S.*?)\s{2,}(?P<nature>\S.*?)\s{2,}"
    r"(?P<date>\d{2}/\d{2}/\d{4})\s{2,}(?P<venue>\S.*?)\s{2,}"
    rf"(?P<volume>{_NUMBER})\s{{2,}}(?P<price>{_NUMBER})\s{{2,}}(?P<currency>[A-Z]{{3}})\s*$"
)
# The "Total Agregado" line of each table: "...    4000,00    17,89"
_AGGREGATE = re.compile(rf"^\s*\.\.\.\s+(?P<volume>{_NUMBER})\s+{_NUMBER}\s*$")


def parse_dealing_pdf(content: bytes) -> DealingDetails:
    """Parse the CNMV's PDF form for a notification (ESMA's standard form)."""
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ImportError('dealing_details() needs pypdf: pip install "catalejo[pdf]"') from None

    try:
        pages = PdfReader(io.BytesIO(content)).pages
        # NFKC turns the "ﬁ" ligatures of the form into "fi".
        plain = unicodedata.normalize("NFKC", "\n".join(p.extract_text() or "" for p in pages))
        layout = unicodedata.normalize(
            "NFKC", "\n".join(p.extract_text(extraction_mode="layout") or "" for p in pages)
        )
    except Exception as e:  # pypdf raises many kinds of errors on a broken file
        raise CNMVParseError(f"can't read the notification PDF ({e})") from e

    kind = _field(r"Initial Notification - Amendment\s*\n\s*(\S+)", plain)
    if kind is None:
        raise CNMVParseError("not a directors' dealings form: no 'Initial Notification' field")
    return DealingDetails(
        declarant=_field(r"Company name\s*\n(.+?)\n\s*2\. MOTIVO", plain),
        position=_field(r"Job title\s*\n(.*?)\n\s*b\) Notificaci", plain),
        is_amendment=kind.lower().startswith(("modif", "amend")),
        issuer=_field(r"Name:\s*\n(.+?)\n\s*b\) LEI", plain),
        issuer_lei=_field(r"LEI:\s*\n\s*([A-Z0-9]{20})", plain),
        transactions=_transactions(layout),
        additional_info=_additional_info(layout),
    )


def _field(pattern: str, text: str) -> str | None:
    match = re.search(pattern, text, re.DOTALL)
    value = " ".join(match.group(1).split()) if match else ""
    return value or None


def _transactions(layout: str) -> list[DealingTransaction]:
    """Every row of every table. Each table ends with "Total Agregado" and the
    total volume, which we check against the rows we read: a row we failed to
    read (say, a value wrapped onto two lines) raises instead of going missing."""
    tables = layout.split("Total Agregado")
    if len(tables) < 2:
        raise CNMVParseError("no transactions table in the notification PDF")
    out: list[DealingTransaction] = []
    for i, table in enumerate(tables[:-1]):
        rows = [m for line in table.splitlines() if (m := _ROW.match(line))]
        total = next(
            (m for line in tables[i + 1].splitlines()[:4] if (m := _AGGREGATE.match(line))), None
        )
        if not rows or total is None:
            raise CNMVParseError(f"can't read transactions table {i + 1} of the notification PDF")
        volume = sum(_number(m["volume"]) for m in rows)
        if abs(volume - _number(total["volume"])) > 0.005 * len(rows):
            raise CNMVParseError(
                f"transactions table {i + 1}: the rows add up to {volume}, "
                f"the PDF says {total['volume']}: some rows weren't read"
            )
        out.extend(
            DealingTransaction(
                isin=m["code"],
                instrument=m["instrument"],
                nature=m["nature"],
                traded_on=datetime.strptime(m["date"], "%d/%m/%Y").date(),
                venue=m["venue"],
                volume=_number(m["volume"]),
                price=_number(m["price"]),
                currency=m["currency"],
            )
            for m in rows
        )
    return out


def _additional_info(layout: str) -> str | None:
    if "Additional information" not in layout:
        return None
    lines = layout.split("Additional information", 1)[1].splitlines()
    kept = [
        line.strip()
        for line in lines
        if line.strip()
        and not re.fullmatch(r"\d+ / \d+", line.strip())  # page number
        and line.strip() not in ("Formulario", "Standard form")  # page header
    ]
    return " ".join(" ".join(kept).split()) or None


def _number(text: str) -> float:
    return float(text.replace(".", "").replace(",", "."))
