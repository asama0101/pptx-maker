# ruff: noqa: S101  # pytest の assert
"""案の選択ページの編集モードの操作: 文言編集・元に戻す（部品の移動・リサイズは廃止）。"""

import json

import pytest
from pptx_maker import review_page

from tests._flow import write_slide
from tests.test_fragedit import FRAG
from tests.test_review_page_checks import CLOSING, SCRIPT, _work
from tests.test_review_page_render import CLIP

pytestmark = pytest.mark.slow  # ブラウザ（Chromium）で開く

R2_FRAG = FRAG.replace("本文 A", "本文 A2")
BIG = "#pg-01 .rvbig"
TITLE = f"{BIG} .pp-text >> nth=0"  # data-chrome の題
BODY = f"{BIG} .pp-text >> nth=1"  # left:96 top:140 width:500 height:100


@pytest.fixture
def page(tmp_path):
    from playwright.sync_api import sync_playwright

    work = _work(tmp_path)
    write_slide(work / "slides", "01", FRAG, R2_FRAG)
    write_slide(work / "slides", "03", CLOSING)
    (work / "script.md").write_text(SCRIPT, encoding="utf-8")
    review_page.build(work, measure=False)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page(viewport={"width": 1400, "height": 1000})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.add_init_script(CLIP)
        pg.goto((work / "review.html").as_uri())
        pg.wait_for_function("document.querySelectorAll('.rvh').length === 9")
        pg.errors = errors
        pg.work = work
        pg.click("#pg-01 .rvthumb[data-k='R2']")
        yield pg
        browser.close()


def _share(pg):
    pg.evaluate("window.__copied = null")
    pg.click("#share")
    pg.wait_for_function("window.__copied")
    return json.loads(pg.evaluate("window.__copied"))


def _items(pg):
    return _share(pg)["pages"].get("01", {}).get("edits", {}).get("R2", {}).get("items", {})


def _edit_on(pg):
    pg.click("#pg-01 [data-act='edit']")


def _center(pg, sel):
    pg.locator(sel).scroll_into_view_if_needed()
    b = pg.locator(sel).bounding_box()
    return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


def _drag(pg, x, y, dx, dy):
    pg.mouse.move(x, y)
    pg.mouse.down()
    pg.mouse.move(x + dx / 2, y + dy / 2)
    pg.mouse.move(x + dx, y + dy)
    pg.mouse.up()


def test_編集ボタンで編集モードに入り出る(page):
    assert "rv-editing" not in page.get_attribute("#pg-01", "class")
    assert not page.is_visible("#pg-01 .rv-edit-reset")
    _edit_on(page)
    assert "rv-editing" in page.get_attribute("#pg-01", "class")
    assert page.is_visible("#pg-01 .rv-edit-reset")
    _edit_on(page)
    assert "rv-editing" not in page.get_attribute("#pg-01", "class")
    assert page.errors == []


def _retype(pg, sel, text):
    pg.locator(sel).dblclick()
    pg.keyboard.press("Control+a")
    pg.keyboard.type(text)
    pg.click("#pg-01 .rv-chat-hint")  # フォーカスを外す


def test_部品を押しても選択の印もハンドルも出ない(page):
    _edit_on(page)
    x, y = _center(page, BODY)
    page.mouse.click(x, y)
    n = page.evaluate(
        "document.querySelector('#pg-01 .rvbig .rvh').shadowRoot"
        ".querySelectorAll('.rv-sel, .rv-box, .rv-handle').length"
    )
    assert n == 0


def test_ドラッグも矢印キーも位置を変えない(page):
    _edit_on(page)
    x, y = _center(page, BODY)
    _drag(page, x, y, 40, -30)
    page.mouse.click(x, y)
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Shift+ArrowDown")
    assert _items(page) == {}
    assert page.locator(BODY).evaluate("e => e.style.left") == "96px"
    assert page.errors == []


@pytest.mark.parametrize("sel", [BODY, TITLE], ids=["本文", "題"])
def test_少しずれたダブルクリックでも文言が直り位置は変わらない(page, sel):
    _edit_on(page)
    x, y = _center(page, sel)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 1, y + 1)  # マウスが 1px ずれる（以前は移動のドラッグとして扱われ、作り直しで編集が消えた）
    page.mouse.up()
    page.locator(sel).dblclick(position={"x": 5, "y": 5})
    page.keyboard.press("Control+Home")
    page.keyboard.type("直し")
    page.click("#pg-01 .rv-chat-hint")
    items = _items(page)
    assert len(items) == 1
    (item,) = items.values()
    assert list(item) == ["text"]  # left・top などの位置は入らない
    assert item["text"][0].startswith("直し")
    assert page.locator(sel).first.text_content().startswith("直し")
    assert page.errors == []


def test_ダブルクリックで文言を直し確定する(page):
    _edit_on(page)
    page.locator(TITLE).dblclick()
    page.keyboard.press("Control+a")
    page.keyboard.type("新しい題")
    page.click("#pg-01 .rv-chat-hint")  # フォーカスを外す
    assert _items(page) == {"0": {"text": ["新しい題"]}}
    assert page.locator(TITLE).text_content() == "新しい題"
    assert page.errors == []


def test_構造が変わる編集は取り消し_理由を目立たせる(page):
    _edit_on(page)
    page.locator(BODY).dblclick()
    page.keyboard.press("Control+a")  # 2 行の本文を全部置き換えると、改行（構造）が変わる
    page.keyboard.type("x")
    page.click("#pg-01 .rv-chat-hint")
    assert _items(page) == {}
    assert page.locator(BODY).inner_html() == "本文 A2<br>本文 B"
    note = page.locator("#pg-01 .rv-edit-note")
    assert "取り消しました" in note.text_content()
    assert "Claude に依頼してください" in note.text_content()
    assert "rv-flash" in note.get_attribute("class")
    assert page.errors == []


def test_Enterは改行にせず確定する(page):
    _edit_on(page)
    page.locator(TITLE).dblclick()
    page.keyboard.press("Control+End")
    page.keyboard.type("足し")
    page.keyboard.press("Enter")
    assert page.locator(TITLE).get_attribute("contenteditable") is None  # 確定して編集が終わる
    assert _items(page) == {"0": {"text": ["題足し"]}}
    assert page.locator(TITLE).inner_html() == "題足し"  # 改行も <br> も入らない
    assert "取り消しました" not in page.text_content("#pg-01 .rv-edit-note")
    assert page.errors == []


def test_全部消して確定すると元の文言に戻り理由が出る(page):
    _edit_on(page)
    page.locator(TITLE).dblclick()
    page.keyboard.press("Control+a")
    page.keyboard.press("Delete")
    page.click("#pg-01 .rv-chat-hint")
    assert _items(page) == {}
    assert page.locator(TITLE).text_content() == "題"
    note = page.locator("#pg-01 .rv-edit-note")
    assert "取り消しました" in note.text_content()
    assert "空" in note.text_content()
    assert "rv-flash" in note.get_attribute("class")
    for _ in range(40):  # CSP で eval が使えないので、wait_for_function ではなく待って確かめる
        if "rv-flash" not in note.get_attribute("class"):
            break
        page.wait_for_timeout(250)
    assert "rv-flash" not in note.get_attribute("class")  # 数秒で通常の表示に戻る
    assert page.errors == []


def test_ページの上に保存先の注意書きが出る(page):
    note = page.locator(".rv-local-note")
    assert note.count() == 1
    assert "開いたブラウザにだけ" in note.text_content()


def test_元に戻すと編集が消える(page):
    _edit_on(page)
    _retype(page, TITLE, "新しい題")
    assert _items(page) != {}
    page.click("#pg-01 .rv-edit-reset")
    assert _items(page) == {}
    assert page.locator(TITLE).text_content() == "題"
    assert page.errors == []


def test_編集で承認が外れる(page):
    page.click("#pg-01 [data-act='approve']")
    assert page.text_content("#nav a[href='#pg-01'] em") == "承認済み"
    _edit_on(page)
    _retype(page, TITLE, "新しい題")
    assert page.text_content("#nav a[href='#pg-01'] em") != "承認済み"


def test_変換中のEnterでは確定しない(page):
    _edit_on(page)
    page.locator(TITLE).dblclick()
    page.locator(TITLE).evaluate(
        "e => e.dispatchEvent(new KeyboardEvent('keydown',"
        " {key: 'Enter', isComposing: true, bubbles: true, cancelable: true}))"
    )
    assert (
        page.locator(TITLE).get_attribute("contenteditable") == "plaintext-only"
    )  # 変換の確定の Enter は、編集を終えない
    assert page.errors == []
