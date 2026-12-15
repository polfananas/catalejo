from datetime import date
from pathlib import Path

import httpx
import pytest

import catalejo
from catalejo._http import HttpClient
from catalejo._parse import CNMVParseError, parse_dealings_page
from catalejo.dealings import RESULTS_URL, parse_dealing_pdf
from catalejo.errors import IncompleteResultsError, IncompleteResultsWarning

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def pdf(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


# --- the listing ------------------------------------------------------------------


def test_parses_notifications() -> None:
    page = parse_dealings_page(load("directivos_page1.html"))

    assert (page.page, page.total_pages, page.is_last) == (1, 4, False)
    ebro, insur, izertis = page.dealings
    assert ebro.notified_on == date(2026, 12, 15)
    assert ebro.issuer == "EBRO FOODS, S.A."
    assert ebro.issuer_nif == "A47412333"
    assert ebro.declarant == "CORPORACIÓN ECONÓMICA DELTA, S.A."
    assert ebro.reason == "Persona Estrechamente Vinculada"
    assert ebro.is_closely_associated
    assert ebro.registry_number == 2026154922
    assert ebro.document_url.startswith("https://www.cnmv.es/webservices/verdocumento/ver?e=")
    assert ebro.amends is None

    assert insur.issuer_nif == "A41002205"
    assert insur.issuer_nif_raw == "A-41002205"
    assert not insur.is_closely_associated


def test_a_correction_keeps_its_own_registry_number() -> None:
    izertis = parse_dealings_page(load("directivos_page1.html")).dealings[2]
    # The entry has two lines with a number: its own, and the one it corrects.
    assert izertis.registry_number == 2026154122
    assert izertis.amends == 2026090109


def test_last_page_and_no_results() -> None:
    assert parse_dealings_page(load("directivos_page4_last.html")).is_last
    empty = parse_dealings_page(load("directivos_no_results.html"))
    assert empty.dealings == [] and empty.is_last


def test_past_the_last_page() -> None:
    # The CNMV answers 200 with an empty list and "Página 10 de 4".
    html = (
        '<ul id="listaElementosPrimernivel"></ul><span class="PagActivaTXT">Página 10 de 4</span>'
    )
    page = parse_dealings_page(html)
    assert page.dealings == [] and page.is_last


def test_unexpected_page() -> None:
    with pytest.raises(CNMVParseError):
        parse_dealings_page("<html><body>Error</body></html>")


# --- the search -------------------------------------------------------------------


def client_for(pages: dict[str, str], seen: list[httpx.URL], tmp_path: Path) -> HttpClient:
    """A client whose answer depends on the query: `nif`, `lei` or `page`."""

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url)
        params = request.url.params
        key = params.get("nif") or params.get("lei") or f"page={params['page']}"
        return httpx.Response(200, text=load(pages.get(key, "directivos_no_results.html")))

    return HttpClient(cache_dir=tmp_path, transport=httpx.MockTransport(handler), min_interval=0)


def test_pages_until_the_last(tmp_path: Path) -> None:
    seen: list[httpx.URL] = []
    pages = {
        "page=0": "directivos_page1.html",
        "page=1": "directivos_page1.html",
        "page=2": "directivos_page1.html",
        "page=3": "directivos_page4_last.html",
    }
    found = catalejo.director_dealings(
        since=date(2026, 12, 8), until=date(2026, 12, 15), client=client_for(pages, seen, tmp_path)
    )

    assert [u.params["page"] for u in seen] == ["0", "1", "2", "3"]
    assert seen[0].params["fechad"] == "08/12/2026"
    assert seen[0].params["fechah"] == "15/12/2026"
    assert seen[0].params["lang"] == "es"
    assert str(seen[0]).startswith(RESULTS_URL)
    # Repeated entries (the same page served three times here) come back once, newest first.
    assert len(found) == 5
    assert found[0].notified_on == date(2026, 12, 15)
    assert found[-1].notified_on == date(2026, 12, 9)


def test_by_nif_tries_both_forms(tmp_path: Path) -> None:
    seen: list[httpx.URL] = []
    pages = {"A-41002205": "directivos_page4_last.html"}
    found = catalejo.director_dealings(issuer="A41002205", client=client_for(pages, seen, tmp_path))

    assert [u.params["nif"] for u in seen] == ["A41002205", "A-41002205"]
    assert len(found) == 2


def test_by_lei_and_declarant(tmp_path: Path) -> None:
    seen: list[httpx.URL] = []
    pages = {"959800NW6DLQT89M3240": "directivos_page4_last.html"}
    client = client_for(pages, seen, tmp_path)
    catalejo.director_dealings(issuer="959800nw6dlqt89m3240", declarant=" ayala ", client=client)

    assert seen[0].params["lei"] == "959800NW6DLQT89M3240"
    assert seen[0].params["declarante"] == "ayala"
    assert "nif" not in seen[0].params


def test_by_name_filters_locally(tmp_path: Path) -> None:
    seen: list[httpx.URL] = []
    pages = {"page=0": "directivos_page4_last.html"}
    found = catalejo.director_dealings(issuer="renta 4", client=client_for(pages, seen, tmp_path))
    assert {d.issuer for d in found} == {"RENTA 4 BANCO, S.A."}
    assert "nif" not in seen[0].params and "lei" not in seen[0].params


def test_bad_arguments() -> None:
    with pytest.raises(ValueError):
        catalejo.director_dealings(days=0)
    with pytest.raises(ValueError):
        catalejo.director_dealings(issuer=" ")
    with pytest.raises(ValueError):
        catalejo.director_dealings(since=date(2026, 2, 1), until=date(2026, 1, 1))


def test_page_limit_warns_or_fails(tmp_path: Path) -> None:
    seen: list[httpx.URL] = []
    pages = {"page=0": "directivos_page1.html"}  # "Página 1 de 4": there's more
    client = client_for(pages, seen, tmp_path)
    with pytest.warns(IncompleteResultsWarning):
        catalejo.director_dealings(max_pages=1, client=client)
    with pytest.raises(IncompleteResultsError):
        catalejo.director_dealings(max_pages=1, strict=True, client=client)


# --- the PDF ----------------------------------------------------------------------


def test_reads_an_amendment() -> None:
    pytest.importorskip("pypdf")
    details = parse_dealing_pdf(pdf("directivos_amendment.pdf"))

    assert details.declarant == "LOURDES MAIZ CARRO"
    assert details.position == "CONSEJERA"
    assert details.is_amendment
    assert details.issuer_lei == "95980020140005558665"
    (t,) = details.transactions
    assert (t.isin, t.instrument, t.nature) == ("ES0167050915", "Acción", "Compra")
    assert (t.traded_on, t.venue) == (date(2026, 8, 17), "XMAD")
    assert (t.volume, t.price, t.currency) == (1000.0, 108.0, "EUR")
    assert details.additional_info is None


def test_reads_every_table() -> None:
    pytest.importorskip("pypdf")
    details = parse_dealing_pdf(pdf("directivos_two_tables.pdf"))

    assert not details.is_amendment
    assert details.declarant == "Inversiones Río Arnoia, S.L."
    assert [t.nature for t in details.transactions] == ["Venta"] * 3 + ["Compra", "Venta"]
    assert details.transactions[1].volume == 15_000_000.0
    assert details.transactions[-1].traded_on == date(2026, 3, 2)


def test_reads_other_transactions_and_notes() -> None:
    pytest.importorskip("pypdf")
    details = parse_dealing_pdf(pdf("directivos_other_pln.pdf"))

    (t,) = details.transactions
    assert (t.instrument, t.nature, t.venue, t.currency) == ("Otros", "Otros", "XOFF", "PLN")
    assert t.price == 0.0
    assert details.additional_info is not None
    assert details.additional_info.startswith("Acceptance of stock options grant")


def test_not_a_dealings_form() -> None:
    pytest.importorskip("pypdf")
    with pytest.raises(CNMVParseError):
        parse_dealing_pdf(b"%PDF-1.4 not really a pdf")


def test_dealing_details_downloads_the_pdf(tmp_path: Path) -> None:
    pytest.importorskip("pypdf")
    izertis = parse_dealings_page(load("directivos_page1.html")).dealings[2]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=pdf("directivos_amendment.pdf"))

    client = HttpClient(cache_dir=tmp_path, transport=httpx.MockTransport(handler), min_interval=0)
    assert catalejo.dealing_details(izertis, client=client).is_amendment

    html = HttpClient(
        cache_dir=tmp_path / "other",
        transport=httpx.MockTransport(lambda r: httpx.Response(200, text="<html></html>")),
        min_interval=0,
    )
    with pytest.raises(ValueError, match="not a PDF"):
        catalejo.dealing_details("https://www.cnmv.es/x", client=html)
