"""
HTML parsers for CRAN's check-results pages (internal; backs ``r:cran-status``).

Reads two public CRAN pages and returns plain dicts. No network, no R, no
imports from other ``lib`` modules: the caller fetches the HTML and passes it in.

``parse_flavors(html)``
    ``https://cran.r-project.org/web/checks/check_flavors.html`` ->
    ``{flavor: {r_version, os_type, cpu_type, os_info, cpu_info, compilers,
    lc_ctype}}``. The unlabeled last column (a per-flavor "Details" link) is
    recognized and not returned.

``parse_package_page(html)``
    ``https://cran.r-project.org/web/checks/check_results_<pkg>.html`` ->
    ``{"rows": [Row, ...], "details": [Detail, ...]}``.

    Row: ``flavor, version, status, flags, t_install, t_check, t_total, log_url``.
    ``status`` is the status link text (``OK|NOTE|WARN|ERROR|FAIL``),
    ``log_url`` the link's href, the three times are floats. An empty cell is
    ``None``: the fedora rows carry only ``T_total``.

    Detail (one per "Check Details" block): ``version, check, result, output,
    flavors``. ``output`` is the dedented monospace text, or ``None`` when the
    block has none. ``flavors`` lists the flavor names from the
    ``Flavor:``/``Flavors:`` link text. To attach a detail to a row, match on
    ``(row["version"], row["flavor"])`` against ``(detail["version"], name in
    detail["flavors"])``. Never join on the URLs: the table links use
    ``www.R-project.org`` and the detail links ``www.r-project.org``.

Contract (fail closed). Tables are read with stdlib ``html.parser``; columns
are mapped by header text, never by position, and cells are never flattened to
page text or matched by regex. An unrecognized or missing header, a page
without exactly one table, a table without data rows, a duplicate flavor, a
row with a missing or extra cell, an unknown status, a non-numeric time, a
malformed details block, text under "Check Details" outside a block, a details
block whose ``(version, flavor)`` matches no table row, or a truncated page (no
closing ``</table>``, ``</p>`` or ``</html>``) raises ``CranParseError``. Nothing is skipped and
nothing defaults to OK. CRAN's "Object not found" page raises the subclass
``CranPageNotFound``, so a caller can tell "not on CRAN" from "unreadable".

Fixtures: ``tests/fixtures/cranstatus/`` (captured 2026-12-06).
"""

from __future__ import annotations

import textwrap
from html.parser import HTMLParser
from typing import Optional

__all__ = [
    "STATUSES",
    "CranParseError",
    "CranPageNotFound",
    "parse_flavors",
    "parse_package_page",
]

#: Status words as the web page prints them (the R API says WARNING/FAILURE).
STATUSES = ("OK", "NOTE", "WARN", "ERROR", "FAIL")

_PAGE_COLUMNS = {
    "Flavor": "flavor",
    "Version": "version",
    "Tinstall": "t_install",  # header is T<sub>install</sub>
    "Tcheck": "t_check",
    "Ttotal": "t_total",
    "Status": "status",
    "Flags": "flags",
}

_FLAVOR_COLUMNS = {
    "Flavor": "flavor",
    "R Version": "r_version",
    "OS Type": "os_type",
    "CPU Type": "cpu_type",
    "OS Info": "os_info",
    "CPU Info": "cpu_info",
    "Compilers": "compilers",
    "LC_CTYPE": "lc_ctype",
    "": None,  # unlabeled per-flavor "Details" link column; recognized, not returned
}

_TIME_KEYS = ("t_install", "t_check", "t_total")
_DETAILS_SECTION = "Check Details"
_NOT_FOUND_TITLE = "Object not found!"
_DETAIL_KEYS = ("Version", "Check", "Result", "Flavor", "Flavors")
_ASCII_WS = str.maketrans({c: " " for c in "\t\n\r\f\v"})


class CranParseError(ValueError):
    """A CRAN page whose shape or content was not understood."""


class CranPageNotFound(CranParseError):
    """CRAN served its "Object not found" page (the package has no check page)."""


def _norm(text: str) -> str:
    """Collapse whitespace in a cell. ``&nbsp;`` (CRAN header cells) becomes a space."""
    text = text.replace("\xa0", " ")
    return " ".join(part for part in text.translate(_ASCII_WS).split(" ") if part)


class _Collector(HTMLParser):
    """Collect tables (cell by cell) and the paragraphs under each ``<h3>``."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title: list[str] = []
        self.tables: list[list[list[dict]]] = []
        self.sections: list[str] = []
        self.blocks: list[dict] = []
        self._in_title = False
        self._h3: Optional[list[str]] = None
        self._section: Optional[str] = None
        self._row: Optional[list[dict]] = None
        self._cell: Optional[dict] = None
        self._block: Optional[dict] = None
        self._span_depth = 0  # >0 while inside a details block's output span
        self._link: Optional[dict] = None
        self._table_open = False
        self._div_depth = 0
        self._section_depth = 0  # div depth at which the current <h3> section began
        self.html_closed = False
        self.errors: list[str] = []

    # -- structure -------------------------------------------------------
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "table":
            if self._table_open:
                self.errors.append("nested table")
            self._table_open = True
            self.tables.append([])
        elif tag == "tr":
            if not self._table_open:
                self.errors.append("table row outside a table")
                return
            self._close_row()
            self._row = []
        elif tag == "div":
            self._div_depth += 1
        elif tag in ("td", "th") and self._row is not None:
            self._close_cell()
            self._cell = {"tag": tag, "text": [], "links": []}
        elif tag == "h3":
            self._close_block()
            self._h3 = []
        elif tag == "p" and self._section is not None:
            self._close_block()
            self._block = {"text": [], "output": None, "links": [], "spans": 0}
        elif tag == "span" and self._span_depth:
            self._span_depth += 1  # any span nested in the output, link or not
        elif tag == "span" and self._block is not None and self._link is None:
            self._block["spans"] += 1  # the output span opens
            self._block["output"] = []
            self._span_depth = 1
        elif tag == "a":
            self._link = {"href": attrs.get("href"), "text": []}
        elif tag == "br":
            self._data("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in ("td", "th"):
            self._close_cell()
        elif tag == "tr":
            self._close_row()
        elif tag == "table":
            self._close_row()
            self._table_open = False
        elif tag == "html":
            self.html_closed = True
        elif tag == "h3" and self._h3 is not None:
            self._section = _norm("".join(self._h3))
            self._section_depth = self._div_depth
            self.sections.append(self._section)
            self._h3 = None
        elif tag == "p":
            self._close_block()
        elif tag == "div":
            self._div_depth -= 1
            if self._div_depth < self._section_depth:  # the section's container closed
                self._close_block()
                self._section = None
        elif tag == "span" and self._span_depth:
            self._span_depth -= 1
        elif tag == "a" and self._link is not None:
            link = (self._link["href"], "".join(self._link["text"]))
            if self._cell is not None:
                self._cell["links"].append(link)
            elif self._block is not None and not self._span_depth:
                self._block["links"].append(link)
            self._link = None

    def handle_data(self, data):
        self._data(data)

    def _data(self, data: str) -> None:
        if self._in_title:
            self.title.append(data)
        if self._link is not None:
            self._link["text"].append(data)
        if self._h3 is not None:
            self._h3.append(data)
        if self._cell is not None:
            self._cell["text"].append(data)
        elif self._block is not None:
            if self._span_depth:
                self._block["output"].append(data)
            else:
                self._block["text"].append(data)
        elif (self._section == _DETAILS_SECTION and self._h3 is None
              and _norm(data)):
            self.errors.append(f"text outside a details block: {_norm(data)[:60]!r}")

    def _close_cell(self) -> None:
        if self._cell is not None and self._row is not None:
            self._cell["text"] = "".join(self._cell["text"])
            self._row.append(self._cell)
        self._cell = None

    def _close_row(self) -> None:
        self._close_cell()
        if self._row is not None:
            self.tables[-1].append(self._row)
        self._row = None

    def _close_block(self) -> None:
        if self._block is not None and self._section is not None:
            self._block["section"] = self._section
            self.blocks.append(self._block)
        self._block = None
        self._span_depth = 0


def _collect(html: str) -> _Collector:
    if not isinstance(html, str):
        raise CranParseError(f"expected HTML text, got {type(html).__name__}")
    collector = _Collector()
    collector.feed(html)
    collector.close()
    if collector.errors:
        raise CranParseError(f"page structure: {collector.errors[0]}")
    # A short read must not pass as a smaller page: require the closing tags.
    if collector._table_open or collector._block is not None or not collector.html_closed:
        raise CranParseError("page is truncated (unclosed table, details block or </html>)")
    return collector


def _single_table(col: _Collector, page: str) -> list[list[dict]]:
    if not col.tables:
        if _norm("".join(col.title)) == _NOT_FOUND_TITLE:
            raise CranPageNotFound(f"{page}: CRAN returned its 'Object not found' page")
        raise CranParseError(f"{page}: no table found")
    if len(col.tables) != 1:
        raise CranParseError(f"{page}: expected one table, found {len(col.tables)}")
    table = col.tables[0]
    if len(table) < 2:
        raise CranParseError(f"{page}: table has a header but no data rows")
    return table


def _header_keys(header: list[dict], columns: dict, page: str) -> list[Optional[str]]:
    keys: list[Optional[str]] = []
    seen: set[str] = set()
    for cell in header:
        label = _norm(cell["text"])
        if cell["tag"] != "th":
            raise CranParseError(f"{page}: header row has a non-header cell {label!r}")
        if label not in columns:
            raise CranParseError(f"{page}: unrecognized column header {label!r}")
        if label in seen:
            raise CranParseError(f"{page}: duplicate column header {label!r}")
        seen.add(label)
        keys.append(columns[label])
    missing = [label for label, key in columns.items() if key and label not in seen]
    if missing:
        raise CranParseError(f"{page}: missing column header(s) {missing}")
    return keys


def _cells_by_key(row: list[dict], keys: list[Optional[str]], page: str, n: int) -> dict:
    if len(row) != len(keys):
        raise CranParseError(
            f"{page}: data row {n} has {len(row)} cells, header has {len(keys)}")
    out = {}
    for key, cell in zip(keys, row):
        if cell["tag"] != "td":
            raise CranParseError(f"{page}: data row {n} has a header cell")
        if key is not None:
            out[key] = cell
    return out


def _text_or_none(cell: dict) -> Optional[str]:
    text = _norm(cell["text"])
    return text or None


def parse_flavors(html: str) -> dict:
    """Parse ``check_flavors.html`` into ``{flavor: {r_version, os_type, ...}}``."""
    page = "check_flavors"
    table = _single_table(_collect(html), page)
    keys = _header_keys(table[0], _FLAVOR_COLUMNS, page)
    flavors: dict = {}
    for n, row in enumerate(table[1:], start=1):
        cells = _cells_by_key(row, keys, page, n)
        name = _text_or_none(cells.pop("flavor"))
        if name is None:
            raise CranParseError(f"{page}: data row {n} has an empty Flavor cell")
        if name in flavors:
            raise CranParseError(f"{page}: duplicate flavor {name!r}")
        flavors[name] = {key: _text_or_none(cell) for key, cell in cells.items()}
    return flavors


def _time(cell: dict, key: str, where: str) -> Optional[float]:
    text = _text_or_none(cell)
    if text is None:
        return None
    # Plain decimals only: float() would also take "nan", "inf" and "1_0".
    whole, _dot, frac = text.partition(".")
    if not whole or not all(c in "0123456789" for c in whole + frac) or text.endswith("."):
        raise CranParseError(f"{where}: {key} is not a number: {text!r}")
    return float(text)


def _status(cell: dict, where: str) -> tuple[str, Optional[str]]:
    links = cell["links"]
    if len(links) > 1:
        raise CranParseError(f"{where}: status cell has {len(links)} links")
    if links:
        href, text = links[0]
        status = _norm(text)
    else:
        href, status = None, _norm(cell["text"])
    if status not in STATUSES:
        raise CranParseError(f"{where}: unknown status {status!r}")
    return status, href


def _parse_row(cells: dict, page: str, n: int) -> dict:
    flavor = _text_or_none(cells["flavor"])
    if flavor is None:
        raise CranParseError(f"{page}: data row {n} has an empty Flavor cell")
    where = f"{page}: row {flavor}"
    version = _text_or_none(cells["version"])
    if version is None:
        raise CranParseError(f"{where}: empty Version cell")
    status, log_url = _status(cells["status"], where)
    row = {"flavor": flavor, "version": version, "status": status,
           "flags": _text_or_none(cells["flags"])}
    for key in _TIME_KEYS:
        row[key] = _time(cells[key], key, where)
    row["log_url"] = log_url
    return row


def _parse_detail(block: dict, n: int) -> dict:
    where = f"check details block {n}"
    if block["spans"] > 1:
        raise CranParseError(f"{where}: {block['spans']} output spans")
    fields: dict = {}
    for raw in "".join(block["text"]).split("\n"):
        line = _norm(raw)
        if not line:
            continue
        key, sep, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if not sep or key not in _DETAIL_KEYS:
            raise CranParseError(f"{where}: unrecognized line {line!r}")
        if key in fields or (key.startswith("Flavor") and "flavors" in fields):
            raise CranParseError(f"{where}: repeated {key!r} line")
        if key.startswith("Flavor"):
            fields["flavors"] = value
        else:
            fields[key] = value
    for key in ("Version", "Check", "Result", "flavors"):
        if not fields.get(key):
            raise CranParseError(f"{where}: missing {key!r}")
    if fields["Result"] not in STATUSES:
        raise CranParseError(f"{where}: unknown result {fields['Result']!r}")
    names = [_norm(text) for _href, text in block["links"]]
    if not names or ", ".join(names) != fields["flavors"]:
        raise CranParseError(
            f"{where}: flavor links {names} do not match {fields['flavors']!r}")
    output = None
    if block["output"] is not None:
        output = textwrap.dedent("".join(block["output"])).strip() or None
    return {"version": fields["Version"], "check": fields["Check"],
            "result": fields["Result"], "output": output, "flavors": names}


def _is_blank(block: dict) -> bool:
    return (not _norm("".join(block["text"])) and not block["links"]
            and block["output"] is None)


def parse_package_page(html: str) -> dict:
    """Parse ``check_results_<pkg>.html`` into ``{"rows": [...], "details": [...]}``."""
    page = "check_results"
    col = _collect(html)
    table = _single_table(col, page)
    keys = _header_keys(table[0], _PAGE_COLUMNS, page)
    rows: list[dict] = []
    seen: set[str] = set()
    for n, raw in enumerate(table[1:], start=1):
        row = _parse_row(_cells_by_key(raw, keys, page, n), page, n)
        if row["flavor"] in seen:
            raise CranParseError(f"{page}: duplicate flavor {row['flavor']!r}")
        seen.add(row["flavor"])
        rows.append(row)
    if col.sections.count(_DETAILS_SECTION) > 1:
        raise CranParseError(f"{page}: more than one {_DETAILS_SECTION!r} section")
    blocks = [b for b in col.blocks if b["section"] == _DETAILS_SECTION and not _is_blank(b)]
    details = [_parse_detail(block, n) for n, block in enumerate(blocks, start=1)]
    versions = {row["flavor"]: row["version"] for row in rows}
    for detail in details:
        for name in detail["flavors"]:
            if versions.get(name) != detail["version"]:
                raise CranParseError(
                    f"{page}: details for {name!r} at {detail['version']} match no table row")
    return {"rows": rows, "details": details}
