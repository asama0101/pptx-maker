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
    page.click("#pg-02 .rvthumb[data-k='R1']")
    set_slides(page, ["01", "03", "02", "04", "05"])
    data = share(page)
    assert data["slides"] == {"order": ["01", "03", "02", "04", "05"], "delete": []}
    assert data["check"] == choices.checksum({"pages": data["pages"], "slides": data["slides"]})
    assert list(data["slides"]) == ["order", "delete"]  # キーの順（check の計算に効く）


def test_削除したページは_pages_に入らず_元に戻すと戻る(page):
    page.click("#pg-03 .rvthumb[data-k='R1']")
    set_slides(page, ["01", "02", "04", "05"], ["03"])
    data = share(page)
    assert data["slides"] == {"order": ["01", "02", "04", "05"], "delete": ["03"]}
    assert "03" not in data["pages"]
    set_slides(page, ["01", "02", "03", "04", "05"])
    assert share(page)["pages"]["03"]["pick"] == "R1"


def test_slides_の形は_reslide_plan_を通る(page):
    set_slides(page, ["01", "04", "02", "05"], ["03"])
    data = share(page)
    assert reslide.plan(page.work, data["slides"]).mapping == {"01": "01", "04": "02", "02": "03", "05": "04"}


# ---- 一覧の操作（↑↓・ドラッグ・削除の 2 段階） ----


def rows(pg) -> list[str]:
    return pg.evaluate("[...document.querySelectorAll('#nav .rv-sl-row')].map(e => e.dataset.nn)")


def row(nn: str) -> str:
    return f"#nav .rv-sl-row[data-nn='{nn}']"


def test_固定ページには操作が出ない(page):
    for nn in ("01", "05"):
        assert page.locator(f"{row(nn)} button, {row(nn)} .rv-sl-handle").count() == 0
    for nn in ("02", "03", "04"):
        assert page.locator(f"{row(nn)} .rv-sl-handle").count() == 1
        assert page.locator(f"{row(nn)} .rv-sl-del").count() == 1


def test_up_down_で行が動き_slides_が変わる(page):
    page.click(f"{row('02')} .rv-sl-down")
    assert rows(page) == ["01", "03", "02", "04", "05"]
    assert share(page)["slides"] == {"order": ["01", "03", "02", "04", "05"], "delete": []}
    assert "新 03" in page.text_content(f"{row('02')} .rv-sl-new")
    assert (
        page.locator(f"{row('04')} .rv-sl-new").count() == 0 or not page.locator(f"{row('04')} .rv-sl-new").is_visible()
    )
    page.click(f"{row('02')} .rv-sl-up")  # 元に戻すと slides は付かない
    assert rows(page) == ["01", "02", "03", "04", "05"]
    assert "slides" not in share(page)


def test_端の行は_up_down_が押せない(page):
    assert page.is_disabled(f"{row('02')} .rv-sl-up")
    assert page.is_disabled(f"{row('04')} .rv-sl-down")
    assert not page.is_disabled(f"{row('02')} .rv-sl-down")


def test_削除は_2_段階で_取り消せる(page):
    page.click(f"{row('03')} .rv-sl-del")
    assert "slides" not in share(page)  # 確認の途中では何も変わらない
    page.click(f"{row('03')} .rv-sl-no")
    assert (
        page.locator(f"{row('03')} .rv-sl-yes").count() == 0 or not page.locator(f"{row('03')} .rv-sl-yes").is_visible()
    )
    page.click(f"{row('03')} .rv-sl-del")
    page.click(f"{row('03')} .rv-sl-yes")
    assert share(page)["slides"] == {"order": ["01", "02", "04", "05"], "delete": ["03"]}
    assert "削除予定" in page.text_content(row("03"))
    page.click(f"{row('03')} .rv-sl-undo")
    assert "slides" not in share(page)


def test_残りが_2_枚未満になる削除はできない(tmp_path):
    pg = open_page(tmp_path, SCRIPT.replace("layout: closing", "layout: content"))  # 裏表紙がない資料
    try:
        for nn in ("02", "03", "04"):
            pg.click(f"{row(nn)} .rv-sl-del")
            pg.click(f"{row(nn)} .rv-sl-yes")
        assert share(pg)["slides"]["order"] == ["01", "05"]
        assert pg.is_disabled(f"{row('05')} .rv-sl-del")  # これを消すと表紙だけになる
        assert pg.errors == []
    finally:
        pg._stop()


def test_ドラッグで行を動かせて_固定ページの外へは落とせない(page):
    def drag(src, dst):
        page.evaluate(
            """([s, d]) => {
              const dt = new DataTransfer();
              const el = n => document.querySelector("#nav .rv-sl-row[data-nn='" + n + "']");
              const ev = type => new DragEvent(type, {dataTransfer: dt, bubbles: true, cancelable: true});
              el(s).querySelector('.rv-sl-handle').dispatchEvent(ev('dragstart'));
              el(d).dispatchEvent(ev('dragover'));
              el(d).dispatchEvent(ev('drop'));
            }""",
            [src, dst],
        )

    drag("02", "04")
    assert rows(page) == ["01", "03", "04", "02", "05"]
    drag("04", "05")  # 裏表紙の位置には落とせない
    drag("03", "01")  # 表紙の位置にも落とせない
    assert rows(page) == ["01", "03", "04", "02", "05"]


def test_本文が_1_枚なら_up_down_はどちらも_disabled(page):
    set_slides(page, ["01", "02", "03", "04", "05"], ["03", "04"])  # 本文は 02 だけ残す状態
    assert page.is_disabled(f"{row('02')} .rv-sl-up")
    assert page.is_disabled(f"{row('02')} .rv-sl-down")


def test_並びの下書きは_localStorage_に残り_壊れたものは捨てる(page):
    page.click(f"{row('02')} .rv-sl-down")
    page.reload()
    page.wait_for_function("document.querySelectorAll('.rvh').length === 15")
    assert rows(page) == ["01", "03", "02", "04", "05"]
    for bad in (
        {"order": ["01", "02", "03"], "del": {}},  # 番号の集合が違う
        {"order": ["02", "01", "03", "04", "05"], "del": {}},  # 表紙が動いている
        {"order": ["01", "02", "03", "04", "05"], "del": {"05": True}},  # 固定ページを削除している
    ):
        page.evaluate(
            "([k, v]) => localStorage.setItem(k, JSON.stringify(v))",
            ["pptx-maker-slides:" + choices.stamp(page.work), bad],
        )
        page.reload()
        page.wait_for_function("document.querySelectorAll('.rvh').length === 15")
        assert rows(page) == ["01", "02", "03", "04", "05"]
    assert page.errors == []


# ---- 一括承認の抑止と、帯・タブの注意 ----


def test_並びが変わると一括承認が押せず帯に注意が出る(page):
    assert not page.is_disabled("#rv-bulk")
    assert not page.is_visible("#rv-sl-note")
    set_slides(page, ["01", "03", "02", "04", "05"])
    assert page.is_disabled("#rv-bulk")
    assert "並びの変更あり" in page.text_content("#rv-sl-note")
    assert page.is_visible("#rv-sl-note")
    set_slides(page, ["01", "02", "03", "04", "05"])
    assert not page.is_disabled("#rv-bulk")
    assert not page.is_visible("#rv-sl-note")


def test_並びが変わっても個別の承認は動く(page):
    set_slides(page, ["01", "03", "02", "04", "05"])
    page.click("#pg-02 .rvthumb[data-k='R1']")
    page.click("#pg-02 [data-act='approve']")
    assert share(page)["pages"]["02"]["status"] == "approved"
    assert "承認 1/5" in page.text_content("#ptxt")


def test_タブに取り込むまで反映されない旨が出る(page):
    for tab in ("rules", "vert", "reading"):
        set_slides(page, ["01", "02", "03", "04", "05"])
        page.click(f"#rv-tab-{tab}")
        assert not page.is_visible("#rv-sl-tabnote")  # 変えていないときは出ない
        set_slides(page, ["01", "03", "02", "04", "05"])
        assert "取り込むまで" in page.text_content("#rv-sl-tabnote")
        assert page.is_visible("#rv-sl-tabnote")
        page.click("#rv-tab-pick")
        assert not page.is_visible("#rv-sl-tabnote")  # 案の選択では、帯の注意だけ


def test_確認を開いたまま全部消そうとしても残りは_2_枚以上(tmp_path):
    pg = open_page(tmp_path, SCRIPT.replace("layout: closing", "layout: content"))  # 裏表紙がない資料
    try:
        for nn in ("02", "03", "04", "05"):
            pg.click(f"{row(nn)} .rv-sl-del")  # 確認を先に全部開く
        for nn in ("02", "03", "04", "05"):
            if pg.locator(f"{row(nn)} .rv-sl-yes").is_visible():
                pg.click(f"{row(nn)} .rv-sl-yes")
        assert len(share(pg)["slides"]["order"]) >= 2
    finally:
        pg._stop()


def test_下書きの_del_が_true_でなければ捨てる(page):
    key = "pptx-maker-slides:" + choices.stamp(page.work)
    bad = {"order": ["01", "02", "03", "04", "05"], "del": {"03": False}}
    page.evaluate("([k, v]) => localStorage.setItem(k, JSON.stringify(v))", [key, bad])
    page.reload()
    page.wait_for_function("document.querySelectorAll('.rvh').length === 15")
    assert "slides" not in share(page)


def _nav_rows(pg):
    """一覧の各行の題の幅と、状態の文字（em）の高さ。縦書きに潰れると、幅が狭く高さが大きくなる。"""
    return pg.evaluate(
        """[...document.querySelectorAll('.rv-sl-row')].map(r => {
            const a = r.querySelector('a'), em = a.querySelector('em');
            return {nn: r.dataset.nn, w: a.getBoundingClientRect().width, emH: em.getBoundingClientRect().height};
        })"""
    )


def test_一覧の題は操作ボタンに潰されず_並べ替えのあとも横書きで読める(page):
    for when in ("前", "後"):
        for r in _nav_rows(page):
            assert r["w"] >= 150, (when, r)  # ボタンが同じ行に並ぶと、題が幅 0 近くまで潰れる
            assert r["emH"] <= 24, (when, r)  # 「未承認」が 1 文字ずつ縦に並ばない
        page.locator(".rv-sl-row[data-nn='02'] .rv-sl-down").click()
    assert page.errors == []
