"""Regression tests for TDD v2 parser, design checks, proto promote, and PDF renderer security/layout."""

from __future__ import annotations

import importlib.util
import io
from pathlib import Path

import pytest

from dpf.cli import main as cli_main
from dpf.core import Report, Workspace
from dpf.design import check_design, resolution_report, stale_reasons
from dpf.specs import parse_spec
from tests.unit.test_wave1_security_and_gates import ROOT, _make_twin


def _load_pdf_renderer():
    mod_path = ROOT / "framework/templates/src/render_tdd_pdf.py"
    spec = importlib.util.spec_from_file_location("render_tdd_pdf", mod_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_spec_parser_ignores_inline_code_fences_and_non_requirements() -> None:
    md = (
        "# Sample TDD\n\n"
        "## Purpose\n\nPurpose text.\n\n"
        "## Non-Requirements\n\nNo streaming.\n\n"
        "## 1. Overview\n\n"
        "Inline syntax example: `![Fake](assets/fake.png)`.\n\n"
        "~~~\n"
        "## Fake Heading Inside Tilde Fence\n"
        "![TildeFake](assets/tilde_fake.png)\n"
        "~~~\n\n"
        "```markdown\n"
        "## Fake Heading Inside Backtick Fence\n"
        "![BacktickFake](assets/bt_fake.png)\n"
        "```\n\n"
        "![Real Image](assets/real%20diagram.png#view 'title')\n"
        "![Ref Image][ref1]\n"
        '<img src="assets/html_img.png" alt="html"/>\n\n'
        "[ref1]: assets/ref_img.svg\n"
    )
    sp = parse_spec(md)
    assert sp.has_requirements is False
    assert "Fake Heading Inside Tilde Fence" not in sp.sections
    assert "Fake Heading Inside Backtick Fence" not in sp.sections
    assert sp.image_links == ["assets/real diagram.png", "assets/ref_img.svg", "assets/html_img.png"]


def test_tdd_structure_rejects_traversal_and_missing_companion_assets(tmp_path: Path) -> None:
    ws = _make_twin(tmp_path)
    p = ws.product("sales_performance")
    tdd = p.tdd_dir / "spec.md"
    tdd.write_text(
        tdd.read_text(encoding="utf-8")
        + "\n\n![Escape](../../product.yaml)\n\nSource assets: [Missing SVG](assets/missing_vector.svg)\n",
        encoding="utf-8",
    )
    rep = Report(quiet=True, stream=io.StringIO())
    check_design(ws.product("sales_performance"), rep)
    fails = rep.messages(Report.FAIL)
    assert any("escapes specs/tdd/" in f for f in fails)
    assert any("missing_vector.svg" in f for f in fails)


def test_resolution_report_excludes_deferred_brd_requirements(tmp_path: Path) -> None:
    ws = _make_twin(tmp_path)
    p = ws.product("customer_orders")
    brd = p.brd_dir / "spec.md"
    brd.write_text(
        brd.read_text(encoding="utf-8")
        + "\n\n### Requirement: Deferred analytics\n**ID:** R-99 · **Status:** deferred\n\nDeferred.\n",
        encoding="utf-8",
    )
    out = resolution_report(ws.product("customer_orders"))
    assert "R-99" not in out


def test_proto_promote_substitutes_tdd_v2_placeholders(tmp_path: Path) -> None:
    ws = _make_twin(tmp_path)
    rc_init = cli_main(["proto", "init", "retail_kpi", "--domain", "retail", "--root", str(tmp_path)])
    assert rc_init == 0
    rc_prom = cli_main(["proto", "promote", "retail_kpi", "--root", str(tmp_path)])
    assert rc_prom == 0
    tdd_text = (tmp_path / "products/retail_kpi/specs/tdd/spec.md").read_text(encoding="utf-8")
    assert "{nnn}" not in tdd_text
    assert "{x.y.z}" not in tdd_text
    assert "{DOMAIN}" not in tdd_text
    assert "TDD-RETAILKPI-001" in tdd_text
    assert "BRD-RETAILKPI-001@1.0.0" in tdd_text
    reasons = stale_reasons(Workspace(tmp_path).product("retail_kpi"))
    assert all("TDD" not in r and "manifest" not in r for r in reasons)


def test_render_tdd_pdf_security_inline_and_layout() -> None:
    mod = _load_pdf_renderer()
    base_dir = ROOT / "examples/sales_performance/specs/tdd"

    # Path traversal and remote URLs must be rejected
    with pytest.raises(ValueError, match="escapes"):
        mod._resolve_figure("../../../../etc/passwd", base_dir)
    with pytest.raises(ValueError, match="relative local path"):
        mod._resolve_figure("https://example.com/evil.png", base_dir)
    with pytest.raises(ValueError, match="relative local path"):
        mod._resolve_figure("/etc/passwd", base_dir)

    # _inline must NOT corrupt href attributes on SHALL, *italic*, or backticks
    rendered_shall = mod._inline("[spec](https://example.com/SHALL/foo)", highlight_shall=True)
    assert 'href="https://example.com/SHALL/foo"' in rendered_shall
    rendered_star = mod._inline("[docs](https://example.com/a*b*c)")
    assert 'href="https://example.com/a*b*c"' in rendered_star
    rendered_bt = mod._inline("Hello \x00T0\x00 and `code`")
    assert rendered_bt == "Hello \x00T0\x00 and <code>code</code>"

    # Full HTML build renders Section 4's landscape-prose-grid and omits self-referential tdd.pdf cover row
    html_out = mod.build_tdd_html(base_dir / "spec.md")
    assert '<div class="landscape-prose-grid"' in html_out
    assert "Executive PDF Edition" not in html_out
