from datetime import date
from pathlib import Path

import httpx
import pytest

import catalejo
from catalejo._http import HttpClient
from catalejo._parse import CNMVParseError
from catalejo.shorts import SHORTS_URL, parse_short_positions, select

FIXTURE = (Path(__file__).parent / "fixtures" / "short_positions.xls").read_bytes()
ACCIONA = "ES0125220311"
ACCIONA_LEI = "54930002KP75TLLLNO21"


@pytest.fixture(scope="module")
def file() -> catalejo.shorts.ShortPositionsFile:
    return parse_short_positions(FIXTURE)


def test_current_positions(file: catalejo.shorts.ShortPositionsFile) -> None:
    assert file.published_on == date(2026, 12, 14)
    assert [(p.issuer, p.holder) for p in file.current] == [
        ("ACCIONA, S.A.", "BlackRock Investment Management (UK) Limited"),
        ("LABORATORIOS FARMACEUTICOS ROVI, S.A.", "JPMorgan Asset Management (UK) Limited"),
    ]
    acciona = file.current[0]
    assert acciona.isin == ACCIONA
    assert acciona.issuer_lei == ACCIONA_LEI
    assert acciona.position_date == date(2026, 8, 4)  # the file has " 2026-08-04 "
    assert acciona.net_short_pct == 0.62
    assert acciona.is_current


def test_history_cleans_up_the_file(file: catalejo.shorts.ShortPositionsFile) -> None:
    history = file.history
    # Newest first.
    dates = [p.position_date for p in history]
    assert dates == sorted(dates, reverse=True)
    # The file repeats some rows up to four times: each one only once here.
    assert len(history) == len(set(history))
    # Some ISINs are written in lower case ("es0132945017").
    assert all(p.isin == p.isin.upper() for p in history)
    assert any(p.isin == "ES0132945017" for p in history)
    # No padding left anywhere.
    assert all(p.holder == p.holder.strip() and p.issuer == p.issuer.strip() for p in history)
    # The open positions are flagged in the history too, and only them.
    assert {p for p in history if p.is_current} == set(file.current)


def test_history_keeps_closing_updates(file: catalejo.shorts.ShortPositionsFile) -> None:
    ako = [p for p in file.history if p.holder == "AKO Capital LLP"]
    assert ako[0].position_date == date(2021, 2, 19)
    assert ako[0].net_short_pct == 0.0  # closed
    assert any(0 < p.net_short_pct < 0.5 for p in file.history)
    assert any(p.net_short_pct == 0.609 for p in file.history)  # three decimals, 2011


def test_select_by_isin_lei_and_name(file: catalejo.shorts.ShortPositionsFile) -> None:
    by_isin = select(file, issuer=ACCIONA)
    assert by_isin
    assert select(file, issuer=ACCIONA.lower()) == by_isin
    assert select(file, issuer=ACCIONA_LEI) == by_isin
    assert select(file, issuer="acciona") == by_isin
    assert select(file, issuer="Laboratorios Farmacéuticos Rovi", current_only=True) == [
        file.current[1]
    ]


def test_select_by_holder_and_dates(file: catalejo.shorts.ShortPositionsFile) -> None:
    aqr = select(file, holder="aqr", since=date(2026, 1, 1), until=date(2026, 6, 30))
    assert aqr
    assert all("AQR" in p.holder for p in aqr)
    assert all(date(2026, 1, 1) <= p.position_date <= date(2026, 6, 30) for p in aqr)
    with pytest.raises(ValueError):
        select(file, issuer=" ")
    with pytest.raises(ValueError):
        select(file, holder="")


def test_short_positions_downloads_the_file_once(tmp_path: Path) -> None:
    requests: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        return httpx.Response(200, content=FIXTURE)

    client = HttpClient(cache_dir=tmp_path, transport=httpx.MockTransport(handler), min_interval=0)
    current = catalejo.short_positions("acciona", current_only=True, client=client)
    history = catalejo.short_positions("acciona", client=client)

    assert [p.holder for p in current] == ["BlackRock Investment Management (UK) Limited"]
    assert len(history) > len(current)
    assert requests == [SHORTS_URL]  # the second call comes from the cache


def test_not_the_expected_file() -> None:
    with pytest.raises(CNMVParseError):
        parse_short_positions(b"<html><body>Error</body></html>")
    with pytest.raises(CNMVParseError):
        parse_short_positions(FIXTURE[:1000])  # truncated download
