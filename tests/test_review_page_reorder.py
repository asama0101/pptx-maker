# ruff: noqa: S101  # pytest の assert
"""案の選択ページの並べ替え・削除（一覧の操作と、「Claude に渡す」の slides・check）。"""

import json

import pytest
from pptx_maker import choices, initdir, paths, reslide, review_page

from tests._flow import write_slide
from tests.test_reslide import DESIGN, PIC, SCRIPT, _frag
from tests.test_review_page_render import CLIP

pytestmark = pytest.mark.slow  # ブラウザ（Chromium）で開く


def make_work(tmp_path, script=SCRIPT):
    base = tmp_path / "out" / ".pptx-maker-source" / "deck"
    initdir.init(base)
    work = paths.resolve_work(base)
    for nn in ("01", "02", "03", "04", "05"):
        body = _frag(f"ページ{nn}") + (PIC if nn == "03" else "")
        write_slide(work / "slides", nn, body, body + " ")
    (work / "script.md").write_text(script, encoding="utf-8")
    (work / "design.md").write_text(DESIGN, encoding="utf-8")
    return work


def open_page(tmp_path, script=SCRIPT):
    from playwright.sync_api import sync_playwright

    work = make_work(tmp_path, script)
    review_page.build(work, measure=False)
    pw = sync_playwright().start()
    browser = pw.chromium.launch()
    pg = browser.new_page(viewport={"width": 1400, "height": 1000})
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.add_init_script(CLIP)
    pg.goto((work / "review.html").as_uri())
    pg.wait_for_function("document.querySelectorAll('.rvh').length === 15")
    pg.work = work
    pg._stop = lambda: (browser.close(), pw.stop())
    return pg


@pytest.fixture
def page(tmp_path):
    pg = open_page(tmp_path)
    yield pg
    pg._stop()


def share(pg) -> dict:
    pg.evaluate("window.__copied = null")
    pg.click("#share")
    pg.wait_for_function("window.__copied")
    return json.loads(pg.evaluate("window.__copied"))


def set_slides(pg, order, deleted=()):
    """画面の操作の代わりに、状態を直接変える（操作そのものは Task 2 のテスト）。"""
    pg.evaluate("([o, d]) => window.__rvSetSlides(o, d)", [list(order), list(deleted)])


def test_変えていなければ_slides_を持たず_check_は今までの形(page):
    data = share(page)
    assert "slides" not in data
    assert data["check"] == choices.checksum(data["pages"])
    assert page.errors == []


def test_slides_つきの_check_は_Python_と一致する(page):
    page.fill("#pg-02 .rvta", "ここを直してください（日本語のコメント）")
    set_slides(page, ["01", "03", "02", "04", "05"])
    data = share(page)
    assert data["slides"] == {"order": ["01", "03", "02", "04", "05"], "delete": []}
    assert data["check"] == choices.checksum({"pages": data["pages"], "slides": data["slides"]})
    assert list(data["slides"]) == ["order", "delete"]  # キーの順（check の計算に効く）


def test_削除したページは_pages_に入らず_元に戻すと戻る(page):
    page.fill("#pg-03 .rvta", "このページへのコメント")
    set_slides(page, ["01", "02", "04", "05"], ["03"])
    data = share(page)
    assert data["slides"] == {"order": ["01", "02", "04", "05"], "delete": ["03"]}
    assert "03" not in data["pages"]
    set_slides(page, ["01", "02", "03", "04", "05"])
    assert share(page)["pages"]["03"]["comment"] == "このページへのコメント"


def test_slides_の形は_reslide_plan_を通る(page):
    set_slides(page, ["01", "04", "02", "05"], ["03"])
    data = share(page)
    assert reslide.plan(page.work, data["slides"]).mapping == {"01": "01", "04": "02", "02": "03", "05": "04"}
