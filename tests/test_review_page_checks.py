# ruff: noqa: S101  # pytest の assert
"""案の選択ページの 2c-2: 測る検査（R20・R23・R26）、AI 判定の表示、承認が人の確認を兼ねること。"""

import json
import re
from pathlib import Path

import pytest
from pptx_maker import choices, cli, consulting, fragcheck, initdir, paths, review_page, rulebook

from tests._flow import write_slide
from tests.test_review_page_render import CLIP

SCRIPT = (
    "# 題\n- 論点:\n  - ① 現状\n\n"
    "## S01 表紙\n- layout: cover\n- ヘッドメッセージ: 表紙\n\n"
    "## S02 本文\n- layout: content\n- 題: 件数\n"
    "- ヘッドメッセージ: 導入により月次の集計作業が半分に縮むため、来期の人員計画を見直す必要がある\n"
    "- 成功条件: K1,K2,K3\n- 図だけで伝わること: 集計時間が半分になる\n\n"
    "## S03 裏表紙\n- layout: closing\n- ヘッドメッセージ: ご承認ください\n- 本文: ①現状\n"
)
GOOD = (
    '<section class="slide" data-layout="content">\n'
    '  <div class="pp-text" data-role="title" style="top:36px;height:50px">題</div>\n'
    '  <div class="pp-text" data-role="body" style="left:64px;top:200px;width:600px;height:60px">本文</div>\n'
    "</section>\n"
)
SMALL = GOOD.replace("height:60px", "height:60px;font-size:11px")
COVER = '<section class="slide" data-layout="cover"><div class="pp-text" data-role="title">表紙</div></section>\n'
CLOSING = '<section class="slide" data-layout="closing"><div class="pp-text" data-role="title">裏</div></section>\n'


def _work(tmp_path: Path, small=SMALL) -> Path:
    base = tmp_path / "out" / ".pptx-maker-source" / "deck"
    initdir.init(base)
    work = paths.resolve_work(base)
    write_slide(work / "slides", "01", COVER)
    write_slide(work / "slides", "02", small, GOOD)
    write_slide(work / "slides", "03", CLOSING)
    (work / "script.md").write_text(SCRIPT, encoding="utf-8")
    return work


PIC = '<div class="pp-picture" data-alt="図" style="left:64px;top:300px;width:600px;height:200px">x</div>\n'


def gate_ok(work: Path, nn: str = "02") -> None:
    """そのページを、ゲート（R17・R35・R36・R37）の NG も判定待ちもない状態にする。
    原稿に図表の欄を足し、断片に絵を足し、R35・R36 を ok で記録する。"""
    md = paths.read_text(work / "script.md")
    if "- 図表:" not in md:
        md = md.replace("- 図だけで伝わること:", "- 図表: 表 — 比較\n- 図だけで伝わること:")
        (work / "script.md").write_text(md, encoding="utf-8")
    for k in ("R1", "R2"):
        f = work / "slides" / f"{nn}-{k}.html"
        f.write_text(f.read_text(encoding="utf-8").replace("</section>", PIC + "</section>"), encoding="utf-8")
    rulebook.import_reviews(
        work, {"reviews": [{"rule": r, "page": nn, "status": "ok", "message": ""} for r in ("R35", "R36")]}
    )


def _status(r, nn, key, rid):
    return [x["status"] for x in r["pages"][nn]["variants"][key] if x["rule"] == rid]


def _data(work):
    html = (work / "review.html").read_text(encoding="utf-8")
    return json.loads(re.search(r'id="rv-data">(.*?)</script>', html, re.S)[1])


# --- (a) 測る検査 ---


def test_summarize_maps_only_rule_violations():
    v = [
        {"rule": "fontMin", "message": "text#2: 8pt は下限 14pt 未満です"},
        {"rule": "overlap", "message": "重なり"},
        {"rule": "colorNeon", "message": "蛍光色"},
        {"rule": "chromeSpec", "message": "規約と違います"},
    ]
    s = fragcheck.summarize(v)
    assert set(s) == {"R26", "R23", "R20"}
    assert s["R26"] == "text#2: 8pt は下限 14pt 未満です（fontMin）"


@pytest.mark.slow
def test_measure_true_reports_r26_on_small_text_only(tmp_path):
    r = consulting.evaluate(_work(tmp_path), measure=True)
    assert _status(r, "02", "R1", "R26") == ["ng"]  # 必須の機械検査
    assert _status(r, "02", "R2", "R26") == ["ok"]
    assert "fontMin" in next(x["message"] for x in r["pages"]["02"]["variants"]["R1"] if x["rule"] == "R26")
    assert _status(r, "02", "R2", "R20") == ["ok"]
    assert not [x for x in r["pages"]["02"]["deck_rules"] if x["status"] == "build"]


@pytest.mark.slow
def test_measure_false_keeps_build(tmp_path):
    r = consulting.evaluate(_work(tmp_path))
    assert {x["status"] for x in r["pages"]["02"]["deck_rules"] if x["rule"] == "R26"} == {"build"}
    assert _status(r, "02", "R1", "R26") == []


@pytest.mark.slow
def test_review_page_cli_measures_and_no_measure_flag(tmp_path):
    work = _work(tmp_path)
    assert cli.main(["review-page", str(work)]) == 0
    data = _data(work)
    assert data["measured"] is True
    assert data["pages"]["02"]["variants"]["R1"]
    assert cli.main(["review-page", str(work), "--no-measure"]) == 0
    assert not _data(work).get("measured")


def test_measure_failure_falls_back_to_build_with_note(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("chromium がありません")

    monkeypatch.setattr(fragcheck, "check_variants", boom)
    work = _work(tmp_path)
    notes: list[str] = []
    review_page.build(work, notes=notes)
    assert any("chromium がありません" in n for n in notes)
    r = consulting.evaluate(work, measure=True)
    assert {x["status"] for x in r["pages"]["02"]["deck_rules"] if x["rule"] == "R26"} == {"build"}


def test_variant_measure_failure_keeps_its_reason(tmp_path, monkeypatch):
    from contextlib import contextmanager

    from pptx_maker import measure

    @contextmanager
    def no_browser(browser=None):
        yield None

    def boom(*a, **k):
        raise RuntimeError("SVG が壊れています")

    monkeypatch.setattr(measure, "open_browser", no_browser)
    monkeypatch.setattr(measure, "measure", boom)
    work = _work(tmp_path)
    failed: dict[str, str] = {}
    assert fragcheck.check_variants(work, {"02": ["R1"]}, failed) == {("02", "R1"): None}
    assert "RuntimeError: SVG が壊れています" in failed["02-R1"]
    assert "02-R1" in consulting.evaluate(work, measure=True)["measure_error"]


# --- (d) ブラウザ ---


@pytest.fixture
def page(tmp_path):
    from playwright.sync_api import sync_playwright

    work = _work(tmp_path)
    reviews = [
        {"rule": "R19", "page": "02", "status": "warn", "message": "主役が 2 つある"},
        {"rule": "R01", "page": "deck", "status": "ok", "message": ""},
    ]
    (work / "rule-review.json").write_text(json.dumps({"reviews": reviews}), encoding="utf-8")
    review_page.build(work, measure=False)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page()
        errors = []
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.add_init_script(CLIP)
        pg.goto((work / "review.html").as_uri())
        pg.wait_for_function("document.querySelectorAll('.rvh').length === 9")
        pg.errors = errors
        pg.work = work
        yield pg
        browser.close()


def _share(pg):
    pg.click("#share")
    pg.wait_for_function("document.getElementById('st').textContent !== ''")
    return json.loads(pg.evaluate("window.__copied"))


NOTE = "承認すると、数値・機密・決定事項（R32〜R34）を確認したものとします"


def _r32(pg, nn="02"):
    """ルール一覧の R32（人の確認）のセルの文字。"""
    pg.click("#rv-tab-rules")
    text = pg.locator(f"#rv-rules tr[data-rule='R32'] td[data-pg='{nn}']").text_content().strip()
    pg.click("#rv-tab-pick")
    return text


@pytest.mark.slow
def test_there_is_no_deck_confirmation_field(page):
    assert page.locator("#rv-deck").count() == 0
    assert page.locator("#rv-deck-btn").count() == 0
    assert page.locator(".rv-hwarn").count() == 0
    assert "資料全体の確認" not in page.inner_text("#rv")
    assert "人の確認 未了" not in page.text_content("#ptxt")


@pytest.mark.slow
def test_approval_note_is_shown_by_the_bulk_button_and_on_each_card(page):
    assert NOTE in page.text_content("#rv-approve-note")
    assert NOTE in page.text_content("#pg-02 .rv-apnote")


@pytest.mark.slow
def test_individual_approval_confirms_the_human_rules_and_undo_reverts(page):
    page.click("#pg-02 .rvthumb[data-k='R1']")
    assert _r32(page) == "未確認"
    page.click("#pg-02 button[data-act='approve']")
    assert _r32(page) == "確認済み"
    page.click("#pg-02 button[data-act='undo']")
    assert _r32(page) == "未確認"
    assert page.errors == []


@pytest.mark.slow
def test_changing_the_pick_or_commenting_reverts_the_confirmation(page):
    page.click("#pg-02 .rvthumb[data-k='R1']")
    page.click("#pg-02 button[data-act='approve']")
    page.click("#pg-02 .rvthumb[data-k='R2']")  # 選び直すと承認が外れる
    assert _r32(page) == "未確認"
    page.click("#pg-02 button[data-act='approve']")
    assert _r32(page) == "確認済み"
    page.fill("#pg-02 .rvta", "直してください")
    assert _r32(page) == "未確認"


@pytest.mark.slow
def test_approval_without_deck_confirmation_has_no_warning(page):
    page.click("#pg-02 .rvthumb[data-k='R2']")
    page.click("#pg-02 button[data-act='approve']")
    assert page.locator("#pg-02 .rv-hwarn").count() == 0
    assert _share(page)["pages"]["02"]["status"] == "approved"


@pytest.mark.slow
def test_payload_has_no_checks_and_the_checksum_matches(page):
    page.click("#pg-02 .rvthumb[data-k='R1']")
    page.click("#pg-02 button[data-act='approve']")
    j = _share(page)
    assert all("checks" not in v for v in j["pages"].values())
    assert j["check"] == choices.checksum(j["pages"])  # JS の fnv と Python の checksum が一致
    stored = json.loads(page.evaluate("localStorage.getItem(Object.keys(localStorage)[0])"))
    assert all("checks" not in v for v in stored.values())
    assert page.errors == []


@pytest.mark.slow
def test_approved_page_stays_confirmed_after_import_and_rebuild(page, tmp_path):
    page.click("#pg-02 .rvthumb[data-k='R1']")
    page.click("#pg-02 button[data-act='approve']")
    f = tmp_path / "paste.txt"
    f.write_text(json.dumps(_share(page), ensure_ascii=False), encoding="utf-8")
    assert cli.entry(["choices-import", str(page.work), "--file", str(f)]) == 0
    review_page.build(page.work, measure=False)
    fresh = page.context.browser.new_page()
    fresh.add_init_script(CLIP)
    fresh.goto((page.work / "review.html").as_uri())
    fresh.wait_for_function("document.querySelectorAll('.rvh').length === 9")
    assert _r32(fresh) == "確認済み"


@pytest.mark.slow
def test_rules_tab_shows_human_status_and_ai_cells(page):
    page.click("#rv-tab-rules")
    cell = page.locator("#rv-rules tr[data-rule='R32'] td[data-pg='02']")
    assert cell.text_content().strip() == "未確認"
    assert "承認すると確認済みになります" in cell.get_attribute("title")
    page.click("#rv-tab-pick")
    page.click("#pg-02 .rvthumb[data-k='R1']")
    page.click("#pg-02 button[data-act='approve']")
    page.click("#rv-tab-rules")
    assert cell.text_content().strip() == "確認済み"
    assert (
        page.locator("#rv-rules tr[data-rule='R32'] td[data-pg='all']")
        .get_attribute("title")
        .endswith("全ページ確認済み")
    )
    ai = page.locator("#rv-rules tr[data-rule='R19'] td[data-pg='02']")
    assert ai.get_attribute("title").startswith("R19: AI 判定: ")
    assert page.locator("#rv-rules tr[data-rule='R21'] td[data-pg='02']").text_content().strip() == "AI判定待ち"
    assert "AI判定待ち" in page.text_content("#rv-legend")
    assert "資料全体の確認" not in page.text_content("#rv-legend")
    page.click("#rv-rules tr[data-rule='R19'] th")
    assert "ok:" in page.text_content("#rv-detail")  # 採点表
    page.click("#rv-rules tr[data-rule='R32'] th")
    assert "事実と社内の基準" in page.text_content("#rv-detail")  # 質問
    assert page.errors == []


@pytest.mark.slow
def test_page_rules_table_has_judge_column_and_fix_button_for_ai(page):
    page.click("#pg-02 details.rv-prules summary")
    row = page.locator("#pg-02 .rv-prules tr[data-rule='R19']")
    assert "AI" in row.text_content()
    assert row.locator("button").count() == 1
    assert "判定者" in page.text_content("#pg-02 .rv-prules thead")


@pytest.mark.slow
def test_comment_only_page_is_in_json_with_null_pick_and_imports(page, tmp_path):
    page.fill("#pg-02 .rvta", "数字を直してください")
    j = _share(page)
    assert j["pages"]["02"] == {"pick": None, "status": "saved", "comment": "数字を直してください"}
    f = tmp_path / "paste.txt"
    f.write_text(json.dumps(j, ensure_ascii=False), encoding="utf-8")
    assert cli.entry(["choices-import", str(page.work), "--file", str(f)]) == 0
    assert choices.load(page.work)["02"]["pick"] is None
