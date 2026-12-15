"""Build short_positions.xls, a trimmed copy of the CNMV's NetShortPositions.xls.

The real file (1.6 MB) is at
https://www.cnmv.es/DocPortal/Posiciones-Cortas/NetShortPositions.xls
Download it and run, from the repository root:

    uv run --no-project --with xlrd --with xlwt \
        python tests/fixtures/make_short_positions_xls.py NetShortPositions.xls

Cells are copied as they are, quirks included: padded text, dates written as
text, lower-case ISINs and rows that appear more than once.
"""

from __future__ import annotations

import sys
from pathlib import Path

import xlrd  # type: ignore[import-untyped]
import xlwt  # type: ignore[import-untyped]

ROVI = "ES0157261019"  # one open position, values with three decimals (2011)
ACCIONA = "ES0125220311"
ACCIONA_HOLDERS = {"AKO Capital LLP", "AQR Capital Management, LLC"}  # closed at 0.0; duplicates
HEADER_ROWS = 4  # three empty rows, then the column names
LOWER_CASE_ROWS = 5  # rows from "Anteriores" whose ISIN is written in lower case


def keep(sheet: str, row: list[object], lower_case_left: list[int]) -> bool:
    isin = str(row[1]).strip()
    holder = str(row[3]).strip()
    if isin.upper() == ROVI:
        return True
    if isin.upper() == ACCIONA:
        return sheet != "Anteriores_-_Previous" or holder in ACCIONA_HOLDERS
    if isin != isin.upper():
        if sheet == "Serie_-_Series":
            return True
        if lower_case_left[0] > 0:
            lower_case_left[0] -= 1
            return True
    return False


def main(source: str) -> None:
    book = xlrd.open_workbook(source)
    out = xlwt.Workbook(encoding="utf-8")
    lower_case_left = [LOWER_CASE_ROWS]
    for sheet in book.sheets():
        target = out.add_sheet(sheet.name)
        n = 0
        for r in range(sheet.nrows):
            row = sheet.row_values(r)
            if (
                sheet.name in {"Fecha_-_Date"}
                or r < HEADER_ROWS
                or keep(sheet.name, row, lower_case_left)
            ):
                for c, value in enumerate(row):
                    if value != "":
                        target.write(n, c, value)
                n += 1
        print(f"{sheet.name}: {n} rows")
    path = Path(__file__).parent / "short_positions.xls"
    out.save(str(path))
    print(f"-> {path} ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main(sys.argv[1])
