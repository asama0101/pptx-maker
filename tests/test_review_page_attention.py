# ruff: noqa: S101  # pytest の assert
"""案の選択ページの「注意」の強調: 左の一覧の印（B）と、カードのルール欄（C）。"""

import json

import pytest
from pptx_maker import review_page

from tests.test_review_page_checks import _work
from tests.test_review_page_render import CLIP

# 02 のページに AI 判定の注意が 1 件。01（表紙）・03（裏表紙）は注意なし
PAGE_WARN = {"rule": "R19", "page": "02", "status": "warn", "message": "主役が 2 つある"}
DECK_WARN = {"rule": "R02", "page": "deck", "status": "warn", "message": "状況と問いがない"}


def _open(tmp_path, reviews, browser):
    work = _work(tmp_path)
    (work / "rule-review.json").write_text(json.dumps({"reviews": reviews}), encoding="utf-8")
    review_page.build(work, measure=False)
    pg = browser.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.add_init_script(CLIP)
    pg.goto((work / "review.html").as_uri())
    pg.wait_for_function("document.querySelectorAll('.rvh').length === 9")
    pg.errors = errors
    return pg


@pytest.fixture
def browser():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(tmp_path, browser):
    return _open(tmp_path, [PAGE_WARN], browser)


def _lum(rgb):
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (ch(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(fg, bg):
    hi, lo = sorted((_lum(fg), _lum(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.slow
def test_list_row_of_a_page_with_attention_is_marked_and_others_are_not(page):
    row = page.locator("#nav a[href='#pg-02']")
    assert "rv-attn" in row.get_attribute("class")
    badge = row.locator(".rv-attn-badge")
    assert badge.text_content().startswith("注意")  # 色だけで伝えない
    other = page.locator("#nav a[href='#pg-01']")
    assert "rv-attn" not in (other.get_attribute("class") or "")
    assert other.locator(".rv-attn-badge").count() == 0 or other.locator(".rv-attn-badge").text_content() == ""
    assert page.errors == []


@pytest.mark.slow
def test_attention_mark_is_distinct_from_the_approval_state(page):
    page.click("#pg-02 .rvthumb[data-k='R1']")
    page.click("#pg-02 button[data-act='approve']")
    row = page.locator("#nav a[href='#pg-02']")
    assert row.locator("em").text_content() == "承認済み"  # 状態の表示は今のまま
    assert "rv-attn" in row.get_attribute("class")  # 承認しても、注意は残る（承認は止めない）
    assert page.locator("#pg-02 .rvbd").text_content() == "承認済み"


@pytest.mark.slow
def test_card_shows_an_attention_badge_next_to_the_title(page):
    assert page.locator("#pg-02 h2 .rv-attn-badge").text_content().startswith("注意")
    assert (
        page.locator("#pg-01 h2 .rv-attn-badge").count() == 0
        or page.locator("#pg-01 h2 .rv-attn-badge").text_content() == ""
    )


@pytest.mark.slow
def test_page_rules_are_open_from_the_start_when_there_is_attention(page):
    assert page.locator("#pg-02 details.rv-prules").evaluate("e => e.open") is True
    row = page.locator("#pg-02 .rv-prules tr[data-rule='R19']")
    assert row.is_visible()
    assert "rv-attn-row" in row.get_attribute("class")


@pytest.mark.slow
def test_rules_without_attention_are_folded_until_asked(page):
    others = page.locator("#pg-02 .rv-prules tr.rv-quiet")
    assert others.count() > 0
    assert all(not others.nth(i).is_visible() for i in range(others.count()))
    toggle = page.locator("#pg-02 .rv-prules .rv-quiet-toggle")
    assert "件を表示" in toggle.text_content()
    toggle.click()
    assert all(others.nth(i).is_visible() for i in range(others.count()))
    assert "閉じる" in toggle.text_content()


@pytest.mark.slow
def test_attention_colors_keep_the_contrast_at_4_5_or_more(page):
    badge = page.locator("#pg-02 h2 .rv-attn-badge")
    fg, bg = badge.evaluate(
        """e => { const s = getComputedStyle(e);
          const p = v => v.match(/[\\d.]+/g).slice(0, 3).map(Number);
          return [p(s.color), p(s.backgroundColor)]; }"""
    )
    assert _contrast(fg, bg) >= 4.5
    row = page.locator("#pg-02 .rv-prules tr[data-rule='R19']")
    fg, bg = row.evaluate(
        """e => { const s = getComputedStyle(e);
          const p = v => v.match(/[\\d.]+/g).slice(0, 3).map(Number);
          return [p(s.color), p(s.backgroundColor)]; }"""
    )
    assert _contrast(fg, bg) >= 4.5


@pytest.mark.slow
def test_a_page_without_attention_is_left_as_it_was(tmp_path, browser):
    pg = _open(tmp_path, [], browser)  # 02 の注意は、機械の R17 だけかもしれない。AI の注意はない
    assert pg.locator("#nav a[href='#pg-01']").evaluate("e => e.classList.contains('rv-attn')") is False
    assert pg.locator("#nav a[href='#pg-03']").evaluate("e => e.classList.contains('rv-attn')") is False


@pytest.mark.slow
def test_deck_row_appears_only_when_the_whole_deck_has_attention(tmp_path, browser):
    quiet = _open(tmp_path / "a", [PAGE_WARN], browser)
    assert quiet.locator("#rv-nav-deck").count() == 0
    loud = _open(tmp_path / "b", [PAGE_WARN, DECK_WARN], browser)
    row = loud.locator("#rv-nav-deck")
    assert row.count() == 1
    assert "注意" in row.text_content()
    row.click()
    assert loud.locator("#rv-rules").is_visible()  # ルール一覧（全体の列）へ移る
    assert loud.errors == []
