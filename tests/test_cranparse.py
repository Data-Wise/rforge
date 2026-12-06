"""#160: HTML parsers for CRAN check pages (lib/_cranparse.py), replayed from fixtures."""
from __future__ import annotations

from pathlib import Path

import pytest

from lib import _cranparse as cp

FIXTURES = Path(__file__).parent / "fixtures" / "cranstatus"
MEDFIT_FAILING = {"r-release-macos-x86_64", "r-oldrel-macos-arm64", "r-oldrel-macos-x86_64"}
HEADER = ("<tr> <th> Flavor </th> <th> Version </th> <th> T<sub>install</sub> </th> "
          "<th> T<sub>check</sub> </th> <th> T<sub>total</sub> </th> <th> Status </th> "
          "<th> Flags </th> </tr>")


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def page_row(flavor="r-release-linux-x86_64", version="1.0.0", t_install="10.00",
             t_check="20.00", t_total="30.00", status="OK", flags=""):
    status_cell = (f'<td class="check_ok"> <a href="https://example.invalid/{flavor}.html"> '
                   f"{status} </a> </td>")
    return (f"<tr> <td> <a href=\"check_flavors.html#{flavor}\"> <span class=\"CRAN\"> {flavor} "
            f"</span> </a> </td> <td> {version} </td> <td class=\"r\"> {t_install} </td> "
            f"<td class=\"r\"> {t_check} </td> <td class=\"r\"> {t_total} </td> {status_cell} "
            f"<td> {flags} </td> </tr>")


def page(*rows, header=HEADER, details=""):
    body = "\n".join(rows) if rows else page_row()
    return (f"<html><head><title>CRAN Package Check Results</title></head><body>"
            f"<div class=\"container\"><table>\n{header}\n{body}\n</table>{details}</div>"
            f"</body></html>")


def detail_block(version="1.0.0", check="tests", result="ERROR",
                 flavors=("r-release-linux-x86_64",), label=None, output="boom"):
    links = ", ".join(f'<a href="https://example.invalid/{f}"><span class="CRAN">{f}</span></a>'
                      for f in flavors)
    label = label or ("Flavor" if len(flavors) == 1 else "Flavors")
    span = (f'<span style="font-family: monospace; white-space: pre;">\n  {output}\n</span>\n'
            if output is not None else "")
    return (f"<p>\nVersion: {version}\n<br>\nCheck: {check}\n<br>\nResult: {result}\n{span}"
            f"{label}: {links}\n</p>")


def details_section(*blocks):
    return "<h3>Check Details</h3>\n" + "\n".join(blocks)


# -- fixtures on disk ---------------------------------------------------------

def test_fixtures_carry_capture_comment():
    names = sorted(p.name for p in FIXTURES.glob("*.html"))
    assert {"medfit.html", "flavors.html", "mixed_version.html", "install_failure.html",
            "not_found.html", "warning_only.html"} <= set(names)
    for name in names:
        first = fixture(name).splitlines()[0]
        assert first.startswith("<!-- captured 2026-12-06 from https://cran.r-project.org/"), name


# -- flavors page -------------------------------------------------------------

def test_flavors_mac_os_info_and_cpu():
    flavors = cp.parse_flavors(fixture("flavors.html"))
    assert len(flavors) == 13
    expect = {
        "r-release-macos-x86_64": ("macOS 13.3.1", "x86_64", "Mac mini (6-Core Intel"),
        "r-oldrel-macos-arm64": ("macOS 13.4", "arm64", "Mac mini (Apple M1)"),
        "r-oldrel-macos-x86_64": ("macOS 13.3.1", "x86_64", "Mac mini (6-Core Intel"),
        "r-release-macos-arm64": ("macOS 15.7.1", "arm64", "Apple M3 Ultra"),
    }
    for name, (os_info, cpu_type, cpu_info) in expect.items():
        entry = flavors[name]
        assert entry["os_info"].startswith(os_info + " "), name
        assert entry["cpu_type"] == cpu_type, name
        assert entry["cpu_info"].startswith(cpu_info), name
        assert entry["os_type"] == "macOS"
        assert entry["lc_ctype"] == "en_US.UTF-8"


def test_flavors_nbsp_headers_map_every_field():
    flavors = cp.parse_flavors(fixture("flavors.html"))
    fedora = flavors["r-devel-linux-x86_64-fedora-clang"]
    assert set(fedora) == {"r_version", "os_type", "cpu_type", "os_info", "cpu_info",
                           "compilers", "lc_ctype"}
    assert fedora["r_version"] == "r-devel"
    assert fedora["os_info"] == "Fedora 44"
    assert fedora["lc_ctype"] == "en_GB.UTF-8"
    assert all(v is not None for v in fedora.values())


def _flavors_html(header_cells, *rows):
    head = "<tr>" + "".join(f"<th> {c} </th>" for c in header_cells) + "</tr>"
    body = "".join("<tr>" + "".join(f"<td> {c} </td>" for c in r) + "</tr>" for r in rows)
    return f"<html><body><table>{head}{body}</table></body></html>"


FLAVOR_HEADER = ("Flavor", "R&nbsp;Version", "OS&nbsp;Type", "CPU&nbsp;Type", "OS&nbsp;Info",
                 "CPU&nbsp;Info", "Compilers", "LC_CTYPE", "")
FLAVOR_ROW = ("f1", "r-devel", "Linux", "x86_64", "Debian", "Xeon", "GCC", "C.UTF-8", "")


def test_flavors_unknown_header_raises():
    header = FLAVOR_HEADER[:-2] + ("Locale", "")
    with pytest.raises(cp.CranParseError, match="unrecognized column header 'Locale'"):
        cp.parse_flavors(_flavors_html(header, FLAVOR_ROW))


def test_flavors_missing_cell_and_duplicate_raise():
    with pytest.raises(cp.CranParseError, match="has 8 cells"):
        cp.parse_flavors(_flavors_html(FLAVOR_HEADER, FLAVOR_ROW[:-1]))
    with pytest.raises(cp.CranParseError, match="duplicate flavor 'f1'"):
        cp.parse_flavors(_flavors_html(FLAVOR_HEADER, FLAVOR_ROW, FLAVOR_ROW))


def test_flavors_empty_cell_is_none():
    row = FLAVOR_ROW[:6] + ("", "C.UTF-8", "")
    assert cp.parse_flavors(_flavors_html(FLAVOR_HEADER, row))["f1"]["compilers"] is None


# -- package page: medfit -----------------------------------------------------

def test_package_page_medfit_rows():
    rows = cp.parse_package_page(fixture("medfit.html"))["rows"]
    assert len(rows) == 13
    assert {r["version"] for r in rows} == {"0.21.3"}
    failing = {r["flavor"] for r in rows if r["status"] == "ERROR"}
    assert failing == MEDFIT_FAILING
    assert {r["status"] for r in rows} == {"OK", "ERROR"}
    by = {r["flavor"]: r for r in rows}
    mac = by["r-release-macos-x86_64"]
    assert (mac["t_install"], mac["t_check"], mac["t_total"]) == (25.0, 877.0, 902.0)
    assert mac["log_url"].endswith("/r-release-macos-x86_64/medfit-00check.html")
    assert all(r["flags"] is None for r in rows)


def test_package_page_fedora_rows_have_only_total():
    by = {r["flavor"]: r for r in cp.parse_package_page(fixture("medfit.html"))["rows"]}
    clang = by["r-devel-linux-x86_64-fedora-clang"]
    gcc = by["r-devel-linux-x86_64-fedora-gcc"]
    assert (clang["t_install"], clang["t_check"], clang["t_total"]) == (None, None, 139.25)
    assert (gcc["t_install"], gcc["t_check"], gcc["t_total"]) == (None, None, 138.33)
    assert clang["status"] == "OK"


def test_package_page_medfit_details_attach_to_failing_rows():
    parsed = cp.parse_package_page(fixture("medfit.html"))
    details = parsed["details"]
    assert len(details) == 3
    index = {(d["version"], f): d for d in details for f in d["flavors"]}
    for row in parsed["rows"]:
        detail = index.get((row["version"], row["flavor"]))
        if row["status"] == "OK":
            assert detail is None
            continue
        assert detail["check"] == "tests"
        assert detail["result"] == "ERROR"
        assert "test-sem-product-token.R:162" in detail["output"]
        assert "[ FAIL 1 |" in detail["output"]


# -- package page: other real shapes ------------------------------------------

def test_package_page_mixed_version_keeps_stale_error_rows():
    parsed = cp.parse_package_page(fixture("mixed_version.html"))
    rows = parsed["rows"]
    assert len(rows) == 13
    assert {r["version"] for r in rows} == {"0.1.1", "0.1.2"}
    assert {r["version"] for r in rows if r["status"] == "ERROR"} == {"0.1.1"}
    (detail,) = parsed["details"]
    assert detail["version"] == "0.1.1"
    assert len(detail["flavors"]) == 4


def test_package_page_mixed_dash_versions():
    rows = cp.parse_package_page(fixture("mixed_version_dash.html"))["rows"]
    assert {r["version"] for r in rows} == {"0.8-3", "0.8-4"}


def test_package_page_install_failure_wording():
    parsed = cp.parse_package_page(fixture("install_failure.html"))
    (detail,) = parsed["details"]
    assert detail["check"] == "whether package can be installed"
    assert detail["result"] == "ERROR"
    assert detail["output"].startswith("Installation failed.")
    errors = {r["flavor"] for r in parsed["rows"] if r["status"] == "ERROR"}
    assert errors == set(detail["flavors"])
    assert {r["version"] for r in parsed["rows"]} == {"1.0.0"}


def test_package_page_warning_only():
    parsed = cp.parse_package_page(fixture("warning_only.html"))
    statuses = [r["status"] for r in parsed["rows"]]
    assert len(statuses) == 13
    assert "WARN" in statuses and "NOTE" in statuses
    assert not {"ERROR", "FAIL"} & set(statuses)
    assert [(d["check"], d["result"]) for d in parsed["details"]] == [
        ("CRAN incoming feasibility", "NOTE"), ("re-building of vignette outputs", "WARN")]


def test_package_page_additional_issues_section_is_not_details():
    parsed = cp.parse_package_page(fixture("additional_issues.html"))
    assert len(parsed["rows"]) == 13
    assert parsed["details"] == []


def test_not_found_page_raises_not_found():
    with pytest.raises(cp.CranPageNotFound):
        cp.parse_package_page(fixture("not_found.html"))
    assert issubclass(cp.CranPageNotFound, cp.CranParseError)


# -- package page: header mapping and fail-closed -----------------------------

def test_package_page_maps_columns_by_header_not_position():
    header = ("<tr> <th> Status </th> <th> Flags </th> <th> T<sub>total</sub> </th> "
              "<th> Flavor </th> <th> T<sub>check</sub> </th> <th> Version </th> "
              "<th> T<sub>install</sub> </th> </tr>")
    row = ('<tr> <td> <a href="log.html"> FAIL </a> </td> <td> --no-tests </td> '
           "<td> 9.5 </td> <td> r-x </td> <td> 7.25 </td> <td> 2.0-1 </td> <td> 2.25 </td> </tr>")
    (parsed,) = cp.parse_package_page(page(row, header=header))["rows"]
    assert parsed == {"flavor": "r-x", "version": "2.0-1", "status": "FAIL",
                      "flags": "--no-tests", "t_install": 2.25, "t_check": 7.25,
                      "t_total": 9.5, "log_url": "log.html"}


def test_package_page_malformed_header_raises():
    bad = HEADER.replace("<th> Flags </th>", "<th> Memo </th>")
    with pytest.raises(cp.CranParseError, match="unrecognized column header 'Memo'"):
        cp.parse_package_page(page(header=bad))
    missing = HEADER.replace(" <th> Flags </th>", "")
    with pytest.raises(cp.CranParseError, match="missing column header"):
        cp.parse_package_page(page(page_row().replace(" <td>  </td> </tr>", " </tr>"),
                                   header=missing))


def test_package_page_row_with_missing_cell_raises():
    html = fixture("medfit.html").replace('<td class="r">  </td> ', "", 1)
    with pytest.raises(cp.CranParseError, match="has 6 cells, header has 7"):
        cp.parse_package_page(html)


@pytest.mark.parametrize("row, message", [
    (page_row(status="BROKEN"), "unknown status 'BROKEN'"),
    (page_row(t_check="n/a"), "t_check is not a number"),
    (page_row(t_total="nan"), "t_total is not a number"),
    (page_row(t_install="1_0"), "t_install is not a number"),
    (page_row(t_install="1."), "t_install is not a number"),
    (page_row(version=""), "empty Version cell"),
    (page_row(flavor=""), "empty Flavor cell"),
    (page_row() + page_row(), "duplicate flavor"),
    (page_row().replace("</tr>", "<td> extra </td> </tr>"), "has 8 cells"),
])
def test_package_page_bad_row_raises(row, message):
    with pytest.raises(cp.CranParseError, match=message):
        cp.parse_package_page(page(row))


def test_package_page_table_shape_raises():
    with pytest.raises(cp.CranParseError, match="no data rows"):
        cp.parse_package_page(f"<html><body><table>{HEADER}</table></body></html>")
    with pytest.raises(cp.CranParseError, match="expected one table, found 2"):
        cp.parse_package_page(page() + page())
    with pytest.raises(cp.CranParseError, match="no table found") as err:
        cp.parse_package_page("<html><title>Maintenance</title><body>later</body></html>")
    assert not isinstance(err.value, cp.CranPageNotFound)
    with pytest.raises(cp.CranParseError, match="expected HTML text"):
        cp.parse_package_page(b"<html></html>")


def test_package_page_without_details_section():
    assert cp.parse_package_page(page())["details"] == []


def test_details_block_without_output_and_with_flavor_group():
    block = detail_block(flavors=("r-a", "r-b"), output=None)
    html = page(page_row(flavor="r-a", status="ERROR"), page_row(flavor="r-b", status="ERROR"),
                details=details_section(block))
    (detail,) = cp.parse_package_page(html)["details"]
    assert detail == {"version": "1.0.0", "check": "tests", "result": "ERROR",
                      "output": None, "flavors": ["r-a", "r-b"]}


def test_details_nested_div_and_link_span_in_output():
    output = 'see <a href="x"><span>q</span></a> tail'
    blocks = "<div>" + detail_block(output=output) + "</div>" + detail_block(check="examples")
    details = cp.parse_package_page(page(details=details_section(blocks)))["details"]
    assert [d["check"] for d in details] == ["tests", "examples"]
    assert details[0]["output"] == "see q tail"


def test_truncated_page_raises():
    html = fixture("medfit.html")
    with pytest.raises(cp.CranParseError, match="truncated"):
        cp.parse_package_page(html[: html.index("</table>") - 200])
    second = html.index("Check: tests", html.index("Check: tests") + 1)
    with pytest.raises(cp.CranParseError, match="truncated"):
        cp.parse_package_page(html[:second])
    with pytest.raises(cp.CranParseError, match="truncated"):
        cp.parse_package_page(html[: html.index("</html>")])


def test_stray_markup_raises():
    stray = details_section("Version: 9", detail_block())
    with pytest.raises(cp.CranParseError, match="text outside a details block"):
        cp.parse_package_page(page(details=stray))
    with pytest.raises(cp.CranParseError, match="table row outside a table"):
        cp.parse_package_page(page(details=page_row(flavor="r-stray")))
    orphan = details_section(detail_block(flavors=("r-ghost",)))
    with pytest.raises(cp.CranParseError, match="'r-ghost' at 1.0.0 match no table row"):
        cp.parse_package_page(page(details=orphan))
    stale = details_section(detail_block(version="0.9.0"))
    with pytest.raises(cp.CranParseError, match="match no table row"):
        cp.parse_package_page(page(details=stale))


@pytest.mark.parametrize("block, message", [
    (detail_block().replace("Check: tests\n<br>\n", ""), "missing 'Check'"),
    (detail_block(result="BROKEN"), "unknown result 'BROKEN'"),
    (detail_block().replace("Version:", "Release:"), "unrecognized line 'Release: 1.0.0'"),
    (detail_block(label="Flavors").replace("r-release-linux-x86_64</span></a>",
                                           "r-release-linux-x86_64</span></a>, r-ghost"),
     "do not match"),
    (detail_block().replace("Result: ERROR", "Result: ERROR\n<br>\nResult: NOTE"),
     "repeated 'Result'"),
])
def test_details_malformed_block_raises(block, message):
    with pytest.raises(cp.CranParseError, match=message):
        cp.parse_package_page(page(details=details_section(block)))
