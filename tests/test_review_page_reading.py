# ruff: noqa: S101  # pytest の assert
"""案の選択ページの「図読み」タブ: 本文と注釈を隠して、ヘッドと図だけを見せる。紐づく成功条件も出す。"""

from contextlib import contextmanager

import pytest
from pptx_maker import review_page

from tests._flow import write_slide
from tests.test_review_page_checks import CLOSING, COVER, SCRIPT, _work
from tests.test_review_page_render import CLIP

DESIGN = (
    "## 資料全体\n- 成功条件:\n  - K1 [理解] 現状が図だけで共有できる\n  - K2 [承認] 打ち手が図の比較だけで承認できる\n"
    "  - K3 [理解] 効果の根拠が共有できる\n"
)
WITH_FIG = (
    '<section class="slide" data-layout="content">\n'
    '  <div class="pp-text" data-role="title" style="left:64px;top:36px;width:900px;height:50px">題の文字</div>\n'
    '  <div class="pp-text" data-role="lead" style="left:64px;top:96px;width:1100px;height:60px">ヘッドの文字</div>\n'
    '  <div class="pp-text" data-role="body" style="left:64px;top:170px;width:500px;height:60px">本文の文字</div>\n'
    '  <div class="pp-picture" data-alt="図" style="left:64px;top:250px;width:600px;height:200px">'
    '<svg viewBox="0 0 600 200" xmlns="http://www.w3.org/2000/svg">'
    '<text x="10" y="40">図の中の文字</text></svg></div>\n'
    '  <div class="pp-text" data-role="caption" style="left:64px;top:600px;width:900px;height:40px">注釈の文字</div>\n'
    "</section>\n"
)
TEXT_ONLY = (
    '<section class="slide" data-layout="content">\n'
    '  <div class="pp-text" data-role="title" style="left:64px;top:36px;width:900px;height:50px">題</div>\n'
    '  <div class="pp-text" data-role="body" style="left:64px;top:170px;width:500px;height:60px">文字だけ</div>\n'
    "</section>\n"
)


@contextmanager
def _open(tmp_path, script=SCRIPT, design=DESIGN, with_script=True):
    from playwright.sync_api import sync_playwright

    work = _work(tmp_path)
    write_slide(work / "slides", "01", COVER)
    write_slide(work / "slides", "02", WITH_FIG, TEXT_ONLY)
    write_slide(work / "slides", "03", CLOSING)
    if with_script:
        (work / "script.md").write_text(script, encoding="utf-8")
        (work / "design.md").write_text(design, encoding="utf-8")
    else:
        (work / "script.md").unlink()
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


def _pick(pg, nn, k):
    pg.click(f"#pg-{nn} .rvthumb[data-k='{k}']")


def _reading(pg):
    pg.click("#rv-tab-reading")


def _vis(pg, sel):
    """図読みの 02 の枠の中（Shadow DOM）の要素の visibility。要素がなければ None。"""
    return pg.evaluate(
        """(sel) => {
          const h = document.querySelector('#rv-reading .rv-read-card[data-nn="02"] .rvh');
          const e = h && h.shadowRoot.querySelector(sel);
          return e ? getComputedStyle(e).visibility : null;
        }""",
        sel,
    )


@pytest.mark.slow
def test_図読みタブは本文と注釈を隠してヘッドと図だけを見せる(tmp_path):
    with _open(tmp_path) as pg:
        _pick(pg, "02", "R1")
        _reading(pg)
        assert _vis(pg, '.pp-text[data-role="body"]') == "hidden"
        assert _vis(pg, '.pp-text[data-role="caption"]') == "hidden"
        assert _vis(pg, '.pp-text[data-role="title"]') == "visible"
        assert _vis(pg, '.pp-text[data-role="lead"]') == "visible"
        assert _vis(pg, ".pp-picture svg text") == "visible"  # 絵の中の文字は隠さない
        assert pg.errors == []


@pytest.mark.slow
def test_図読みタブは図のない案を図なしと出す(tmp_path):
    with _open(tmp_path) as pg:
        _pick(pg, "02", "R2")
        _reading(pg)
        card = pg.locator('#rv-reading .rv-read-card[data-nn="02"]')
        assert "図なし" in card.inner_text()
        assert card.locator(".rvh").count() == 0


@pytest.mark.slow
def test_図読みタブは未選択のページに案が未選択と出す(tmp_path):
    with _open(tmp_path) as pg:
        _reading(pg)
        card = pg.locator('#rv-reading .rv-read-card[data-nn="02"]')
        assert "案が未選択" in card.inner_text()
        assert card.locator(".rvh").count() == 0


@pytest.mark.slow
def test_図読みタブは選んだ案に追従し_往復しても状態が変わらない(tmp_path):
    with _open(tmp_path) as pg:
        _pick(pg, "02", "R2")
        _reading(pg)
        assert "図なし" in pg.locator('#rv-reading .rv-read-card[data-nn="02"]').inner_text()
        pg.click("#rv-tab-pick")
        _pick(pg, "02", "R1")
        pg.click("#pg-02 [data-act='approve']")
        before = pg.text_content("#nav a[href='#pg-02'] em")
        assert before == "承認済み"
        _reading(pg)
        assert pg.locator('#rv-reading .rv-read-card[data-nn="02"] .rvh').count() == 1
        pg.click("#rv-tab-pick")
        assert pg.text_content("#nav a[href='#pg-02'] em") == before
        assert pg.get_attribute("#pg-02 .rvthumb[data-k='R1']", "class").split().count("on") == 1


@pytest.mark.slow
def test_図読みタブはルール表示がないときは出ない(tmp_path):
    with _open(tmp_path, with_script=False) as pg:
        assert pg.is_hidden("#rv-tab-reading")


def _goal_text(pg, nn="02"):
    pg.evaluate(f"document.querySelector('#pg-{nn} .rv-prules').open = true")
    return pg.inner_text(f"#pg-{nn} .rv-prules .rv-goal")


@pytest.mark.slow
def test_このページのルールに紐づく成功条件と図だけで伝わることが出る(tmp_path):
    with _open(tmp_path) as pg:
        text = _goal_text(pg)
        assert "K1 [理解] 現状が図だけで共有できる" in text
        assert "K2 [承認] 打ち手が図の比較だけで承認できる" in text
        assert "図だけで伝わること　集計時間が半分になる" in text
        _reading(pg)
        card = pg.inner_text('#rv-reading .rv-read-card[data-nn="02"]')
        assert "K1 [理解] 現状が図だけで共有できる" in card
        assert "集計時間が半分になる" in card


@pytest.mark.slow
def test_成功条件が設計図にない番号でも落ちない(tmp_path):
    with _open(tmp_path, script=SCRIPT.replace("K1,K2,K3", "K1,K9")) as pg:
        text = _goal_text(pg)
        assert "K1 [理解] 現状が図だけで共有できる" in text
        assert "K9" in text
        assert "K9 [" not in text
        assert pg.errors == []


@pytest.mark.slow
def test_付録のページは付録と出る(tmp_path):
    with _open(tmp_path, script=SCRIPT.replace("K1,K2,K3", "付録")) as pg:
        assert "付録" in _goal_text(pg)


@pytest.mark.slow
def test_図読みタブを往復しても外れた枠が残らない(tmp_path):
    with _open(tmp_path) as pg:
        _pick(pg, "02", "R1")
        for _ in range(3):
            _reading(pg)
            pg.click("#rv-tab-pick")
        _reading(pg)
        n = pg.evaluate("__rvFrameCount()")
        pg.click("#rv-tab-pick")
        _reading(pg)
        assert pg.evaluate("__rvFrameCount()") == n  # 往復しても、枠の一覧が増えない


@pytest.mark.slow
def test_図読みは大きな表示を隠さず_渡すJSONも変えない(tmp_path):
    with _open(tmp_path) as pg:
        _pick(pg, "02", "R1")
        pg.click("#share")
        before = pg.evaluate("window.__handoff")
        _reading(pg)
        pg.click("#rv-tab-pick")
        big = pg.evaluate(
            """() => getComputedStyle(document.querySelector(
              '#pg-02 .rvbig .rvh').shadowRoot.querySelector('.pp-text[data-role="body"]')).visibility"""
        )
        assert big == "visible"
        pg.click("#share")
        assert pg.evaluate("window.__handoff") == before
