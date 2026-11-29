import json
from pathlib import Path

import catalejo


def test_version_is_exposed() -> None:
    assert catalejo.__version__


def test_server_json_matches_package_version() -> None:
    # The MCP registry rejects a server.json whose version isn't on PyPI yet,
    # so it has to move together with __version__.
    server = json.loads((Path(__file__).parents[1] / "server.json").read_text())

    assert server["version"] == catalejo.__version__
    assert {p["version"] for p in server["packages"]} == {catalejo.__version__}


def test_citation_matches_package_version() -> None:
    # GitHub's "Cite this repository" reads CITATION.cff, so it moves with releases too.
    citation = (Path(__file__).parents[1] / "CITATION.cff").read_text(encoding="utf-8")

    assert f"\nversion: {catalejo.__version__}\n" in citation
