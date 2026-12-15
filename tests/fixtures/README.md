# Test fixtures

Real result pages from cnmv.es, captured on 2026-11-06, so the parser tests run offline.

To keep them small they were trimmed: only `section#maincontent` is kept (no
site header, menus, scripts or ASP.NET viewstate), and the result list keeps
2-3 of the 10 entries per page. The markup of each entry is untouched.

| File | Source URL |
|---|---|
| `oir_dias3_page1.html` | `/portal/Otra-Informacion-Relevante/Resultado-OIR?dias=3` |
| `oir_dias3_page8_last.html` | `/portal/otra-informacion-relevante/resultado-oir.aspx?dias=3&page=7` |
| `ip_dias7_page1.html` | `/portal/Informacion-Privilegiada/Resultado-IP?dias=7` |
| `oir_registro_in_title.html` | `/portal/Otra-Informacion-Relevante/Resultado-OIR?fechaDesde=06/11/2026&fechaHasta=06/11/2026&page=1&lang=es` (captured 2026-11-14; titles that mention the Registro Mercantil) |
| `oir_no_results.html` | `/portal/Otra-Informacion-Relevante/Resultado-OIR?dias=7&nif=A00000000&lang=es` (captured 2026-11-15; the CNMV's "no data" page) |
| `isin_not_found.html` | `/portal/ancv/isin.aspx?nif=A00000000` (captured 2026-11-15; "not found or deregistered") |
| `isin_sabadell_page1.html` | `/portal/ancv/isin.aspx?nif=A08000143` (captured 2026-11-11, 4 of 20 rows) |
| `isin_hbx_foreign.html` | `/portal/ancv/isin.aspx?nif=N0289673F` (captured 2026-11-11) |

Note: `page` in the URL is zero-based (`page=7` is "Página 8 de 8").

## Short positions

`short_positions.xls` is a trimmed copy of the CNMV's
`/DocPortal/Posiciones-Cortas/NetShortPositions.xls` of 14 Dec 2026 (1.6 MB), built by
`make_short_positions_xls.py`: ACCIONA and ROVI rows, plus a few rows whose ISIN is in
lower case. Cells are copied as they are, so it keeps the file's quirks (padded text,
dates as text, repeated rows).

## Directors' dealings

Captured on 2026-12-15, trimmed like the IP/OIR pages (`section#maincontent`, a few entries):

| File | Source |
|---|---|
| `directivos_page1.html` | `/portal/Consultas/Directivos-Resultado?lang=es&fechad=08/12/2026&fechah=15/12/2026` (entries 1, 2 and 8; the 8th corrects an earlier notification) |
| `directivos_page4_last.html` | same, `&page=3` ("Página 4 de 4", 2 entries) |
| `directivos_no_results.html` | `...?lang=es&fechad=01/01/2017&fechah=31/01/2017` (before May 2018: "no data") |
| `directivos_amendment.pdf` | ACS, notified 19/08/2026: an amendment, one purchase |
| `directivos_two_tables.pdf` | Nyesa, notified 03/03/2026: two tables, sales and a purchase |
| `directivos_other_pln.pdf` | AmRest, notified 30/10/2018: "Otros", off venue, in PLN, with a note |

The PDFs are as the CNMV serves them (padded with zero bytes after `%%EOF`).
