# ruff: noqa: S101  # pytest の assert
"""案の選択ページの承認の扱い: ゲートの NG（R17・R35・R36・R37）と R35・R36 の判定待ちのページは、
一括承認から外し、個別の承認は警告つきで通す。"""

import json
from contextlib import contextmanager

import pytest
from pptx_maker import review_page

from tests._flow import write_slide
from tests.test_review_page_checks import CLOSING, COVER, SCRIPT, _work, gate_ok
from tests.test_review_page_render import CLIP


@contextmanager
def _open(tmp_path, prep=None):
    from playwright.sync_api import sync_playwright

    work = _work(tmp_path)
    write_slide(work / "slides", "01", COVER)
    write_slide(work / "slides", "03", CLOSING)
    (work / "script.md").write_text(SCRIPT, encoding="utf-8")
    if prep:
        prep(work)
    review_page.build(work, measure=False)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.add_init_script(CLIP)
        pg.goto((work / "review.html").as_uri())
        pg.wait_for_function("document.querySelectorAll('.rvh').length === 9")
        pg.errors = errors
        yield pg
        browser.close()


def _state(pg, nn):
    return pg.text_content(f"#nav a[href='#pg-{nn}'] em")


def _pick(pg, nn, k="R1"):
    pg.click(f"#pg-{nn} .rvthumb[data-k='{k}']")


def _drop_reviews(work):
    gate_ok(work)
    (work / "rule-review.json").unlink()


@pytest.mark.slow
def test_一括承認はゲートの_NG_のページを承認せず理由を出す(tmp_path):
    with _open(tmp_path) as pg:  # 02 は文字だけの案（R17 が ng）
        _pick(pg, "01")
        _pick(pg, "02")
        pg.click("#rv-bulk")
        assert _state(pg, "01") == "承認済み"
        assert _state(pg, "02") != "承認済み"
        msg = pg.text_content("#rv-bulk-msg")
        assert "ゲートの NG あり" in msg
        assert "R17" in msg
        assert pg.errors == []


@pytest.mark.slow
def test_一括承認は_R36_の判定待ちのページも承認しない(tmp_path):
    with _open(tmp_path, _drop_reviews) as pg:
        _pick(pg, "02")
        pg.click("#rv-bulk")
        assert _state(pg, "02") != "承認済み"
        assert "R36（判定待ち）" in pg.text_content("#rv-bulk-msg")


@pytest.mark.slow
def test_ゲートを通るページは一括承認される(tmp_path):
    with _open(tmp_path, gate_ok) as pg:
        _pick(pg, "02")
        pg.click("#rv-bulk")
        assert _state(pg, "02") == "承認済み"
        assert "ゲートの NG" not in pg.text_content("#rv-bulk-msg")


@pytest.mark.slow
def test_個別の承認は警告つきで通る(tmp_path):
    with _open(tmp_path) as pg:
        _pick(pg, "02")
        pg.click("#pg-02 [data-act='approve']")
        assert _state(pg, "02") == "承認済み"
        note = pg.text_content("#pg-02 .rvctl > .rvnote:not(.rv-edit-note)")
        assert "finalize で止まります" in note
        assert "R17" in note


@pytest.mark.slow
def test_案が未選択のページは未選択の理由だけを出す(tmp_path):
    with _open(tmp_path) as pg:
        _pick(pg, "01")
        pg.click("#rv-bulk")
        msg = pg.text_content("#rv-bulk-msg")
        assert "案が未選択" in msg
        assert "ゲートの NG" not in msg


@pytest.mark.slow
def test_ゲートのルールを無効にすると外れない(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / "rules").mkdir(parents=True)
    (home / "rules" / "custom.json").write_text(
        json.dumps({"custom": [], "overrides": {r: {"enabled": False} for r in ("R17", "R35", "R36", "R37")}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("PPTX_MAKER_HOME", str(home))
    with _open(tmp_path / "w") as pg:
        _pick(pg, "02")
        pg.click("#rv-bulk")
        assert _state(pg, "02") == "承認済み"


def test_review_page_は絵のページで絵が主役の案が足りないと警告する(tmp_path, capsys):
    from pptx_maker import cli

    work = _work(tmp_path)
    write_slide(work / "slides", "01", COVER)
    write_slide(work / "slides", "03", CLOSING)
    gate_ok(work)  # 02 の案には、絵を足す
    md = (work / "script.md").read_text(encoding="utf-8").replace("- 図表: 表 — 比較", "- 図表: 絵/自由 — 経路")
    (work / "script.md").write_text(md, encoding="utf-8")
    write_slide(work / "slides", "02", '<div class="pp-text">文字だけ</div>', '<div class="pp-text">文字だけ</div>')
    capsys.readouterr()
    assert cli.main(["review-page", str(work), "--no-open", "--no-measure"]) == 0
    warnings = json.loads(capsys.readouterr().out)["warnings"]
    assert "02: 図表が絵/ のページですが、絵が主役の案が 0 / 2 案です（半数以上＝1 案以上を絵にする）" in warnings


def test_図表を箇条書きで書いても絵のページとして警告する(tmp_path, capsys):
    from pptx_maker import cli

    work = _work(tmp_path)
    write_slide(work / "slides", "01", COVER)
    write_slide(work / "slides", "03", CLOSING)
    gate_ok(work)
    md = (work / "script.md").read_text(encoding="utf-8").replace("- 図表: 表 — 比較", "- 図表:\n  - 絵/自由 — 経路")
    (work / "script.md").write_text(md, encoding="utf-8")
    write_slide(work / "slides", "02", '<div class="pp-text">文字だけ</div>', '<div class="pp-text">文字だけ</div>')
    capsys.readouterr()
    assert cli.main(["review-page", str(work), "--no-open", "--no-measure"]) == 0
    assert any("02: 図表が絵/ のページ" in w for w in json.loads(capsys.readouterr().out)["warnings"])


@pytest.mark.slow
def test_判定待ちだけのページの個別承認は_判定が要るという案内を出す(tmp_path):
    with _open(tmp_path, _drop_reviews) as pg:
        _pick(pg, "02")
        pg.click("#pg-02 [data-act='approve']")
        note = pg.text_content("#pg-02 .rvctl > .rvnote:not(.rv-edit-note)")
        assert "AI 判定がまだ" in note
        assert "止まる指摘" not in note
