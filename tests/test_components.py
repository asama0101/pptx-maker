"""部品の見本（assets/components）: 残した断片が検査を通り、デザイン違い・不要なアイコンが残っていない。"""

# ruff: noqa: S101  # pytest の assert
import json
import re

import pytest
from pptx_maker import check, initdir, measure, paths, template

from tests._paths import PKG

COMP = PKG / "assets" / "components"
ICONS = PKG / "assets" / "icons"
KEPT = sorted(COMP.glob("*/*.html"))


@pytest.mark.slow
def test_every_kept_fragment_passes_check(tmp_path):
    base = tmp_path / "out" / ".pptx-maker-source" / "deck"
    initdir.init(base)
    work = paths.resolve_work(base)
    info = template.TemplateInfo.from_dict(json.loads((work / "template.json").read_text(encoding="utf-8"))["info"])
    assert len(KEPT) == 17
    bad = []
    for f in KEPT:
        (work / "final.html").write_text(
            '<!doctype html><html lang="ja"><head><meta charset="utf-8"><link rel="stylesheet" href="theme.css">'
            '<link rel="stylesheet" href="base.css"></head><body>' + f.read_text(encoding="utf-8") + "</body></html>",
            encoding="utf-8",
        )
        bad += [
            (f.relative_to(COMP).as_posix(), v["rule"])
            for v in check.check_model(measure.measure(work / "final.html"), info)
            if v["severity"] == "error"
        ]
    assert bad == []


def test_no_design_variants_remain():
    assert [f.name for f in COMP.rglob("*") if re.search(r"-d[23]\.html$", f.name)] == []


def test_icons_referenced_exist():
    names = {f.stem for f in ICONS.glob("*.svg")}
    assert len(names) <= 30
    refs = set()
    for f in [*KEPT, *(PKG / "references").glob("*.md")]:
        refs |= set(
            re.findall(r"icons/([a-z][a-z-]*?)-(?:accent|emphasis|white|gray)\.svg", f.read_text(encoding="utf-8"))
        )
    assert refs - names == set()
    listed = set(re.findall(r"^\| `([a-z-]+)` \|", (PKG / "references" / "icons.md").read_text(encoding="utf-8"), re.M))
    assert listed == names


@pytest.mark.slow
def test_gantt_and_timeline_build_into_pptx_without_pictures(tmp_path, capsys):
    """断片単体の check では出ない検査（colorContrast など）も、build で通る。PowerPoint で直せる部品だけで作る。"""
    from pptx import Presentation
    from pptx_maker import cli

    from tests._flow import finalize_all, write_slide

    base = tmp_path / "out" / ".pptx-maker-source" / "demo"
    assert cli.main(["init", str(base)]) == 0
    work = paths.resolve_work(base)
    for i, name in enumerate(["tables/gantt", "diagrams/timeline"], 1):
        write_slide(work / "slides", f"{i:02d}", (COMP / f"{name}.html").read_text(encoding="utf-8"))
    assert finalize_all(work) == 0
    capsys.readouterr()
    rc = cli.main(["build", str(base)])
    result = json.loads(capsys.readouterr().out)
    assert rc == 0, result["violations"]
    assert result["violations"] == []
    prs = Presentation(str(base.parent.parent / "demo.pptx"))
    kinds = [{sh.shape_type for sh in s.shapes} for s in prs.slides]
    assert 19 in kinds[0]  # 工程表は表（MSO_SHAPE_TYPE.TABLE）
    assert 9 in kinds[1]  # 時系列は線（MSO_SHAPE_TYPE.LINE）
    assert all(13 not in k for k in kinds)  # 画像（PICTURE）は使わない
