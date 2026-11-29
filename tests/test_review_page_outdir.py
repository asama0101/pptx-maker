# ruff: noqa: S101  # pytest の assert
"""案の選択ページの「保存先」の行: 表示・入力・フォルダ選択の受け渡し・渡す JSON の outdir。"""

import json
from pathlib import Path

import pytest
from pptx_maker import choices, cli, paths, review_page

from tests.test_review_page_checks import _share, _work
from tests.test_review_page_render import CLIP


@pytest.fixture
def browser():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def _open(browser, work: Path):
    review_page.build(work, measure=False)
    pg = browser.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.add_init_script(CLIP)
    pg.goto((work / "review.html").as_uri())
    pg.wait_for_function("document.querySelectorAll('.rvh').length === 9")
    pg.errors = errors
    pg.work = work
    return pg


@pytest.fixture
def page(tmp_path, browser):
    return _open(browser, _work(tmp_path))


def _type(pg, value):
    pg.fill("#rv-out-input", value)


@pytest.mark.slow
def test_既定は今の出力先を絶対パスで表示する(page):
    assert page.input_value("#rv-out-input") == str(paths.deck_dir(page.work.resolve()))
    assert "保存先" in page.text_content("#rv-out")
    assert ".pptx-maker-source" in page.text_content("#rv-out-note")
    assert page.errors == []


@pytest.mark.slow
def test_template_json_の_out_dir_があればそれを表示する(tmp_path, browser):
    work = _work(tmp_path)
    dest = tmp_path / "saved"
    dest.mkdir()
    paths.write_cfg(work, {**paths.read_cfg(work), "out_dir": str(dest.resolve())})
    pg = _open(browser, work)
    assert pg.input_value("#rv-out-input") == str(dest.resolve())


@pytest.mark.slow
def test_保存先の行は案の選択のタブだけに出る(page):
    assert page.locator("#rv-out").is_visible()
    page.click("#rv-tab-rules")
    assert page.locator("#rv-out").is_hidden()
    page.click("#rv-tab-pick")
    assert page.locator("#rv-out").is_visible()


@pytest.mark.slow
def test_変えたときだけ_outdir_を渡し_検査値には含めない(page):
    assert "outdir" not in _share(page)  # 変えていなければ付かない
    _type(page, r"  D:\saved\deck  ")  # 前後の空白は除く
    j = _share(page)
    assert j["outdir"] == r"D:\saved\deck"
    assert j["check"] == choices.checksum(j["pages"])  # outdir は pages に入らない
    assert j["base"] == choices.stamp(page.work)


@pytest.mark.slow
def test_既定の値に戻せば_outdir_は付かない(page):
    default = page.input_value("#rv-out-input")
    _type(page, r"D:\saved")
    assert "outdir" in _share(page)
    _type(page, default)
    assert "outdir" not in _share(page)


@pytest.mark.slow
@pytest.mark.parametrize(
    ("value", "reason"),
    [("", "空です"), (r"saved\deck", "絶対パス"), (r"\\nas\share\out", "UNC"), ("//nas/share/out", "UNC")],
)
def test_不正な入力はその場でエラーを出し_渡さない(page, value, reason):
    _type(page, value)
    assert reason in page.text_content("#rv-out-err")
    page.click("#share")
    assert page.evaluate("window.__handoff") is None  # 渡さない（黙って捨てない）
    assert reason in page.text_content("#st")
    _type(page, r"D:\saved")
    assert page.text_content("#rv-out-err").strip() == ""  # 直せばエラーは消える


@pytest.mark.slow
def test_入力はこのブラウザに残り_開き直しても戻る(page):
    _type(page, r"D:\saved\deck")
    page.reload()  # 同じページ（同じ指紋）を開き直す
    page.wait_for_function("document.querySelectorAll('.rvh').length === 9")
    assert page.input_value("#rv-out-input") == r"D:\saved\deck"
    assert _share(page)["outdir"] == r"D:\saved\deck"


@pytest.mark.slow
def test_Claude_が開いていないページでは_フォルダを選ぶが案内を出し何も置かない(page):
    page.click("#rv-out-pick")
    assert "Claude が開いたページでだけ使えます" in page.text_content("#rv-out-err")
    assert page.evaluate("window.__pickdir") is None


@pytest.mark.slow
def test_Claude_が開いたページでは_フォルダを選ぶが_pickdir_を置き_setOutdir_で入力欄に入る(page):
    page.evaluate("window.__claudeDriven = true")
    page.click("#rv-out-pick")
    assert isinstance(page.evaluate("window.__pickdir"), int | float)
    assert page.text_content("#rv-out-err").strip() == ""
    page.evaluate(r"window.__setOutdir('D:\\選んだ\\保存先')")
    assert page.input_value("#rv-out-input") == r"D:\選んだ\保存先"
    assert _share(page)["outdir"] == r"D:\選んだ\保存先"
    assert page.errors == []


@pytest.mark.slow
def test_setOutdir_に不正な値が来てもエラーを出して渡さない(page):
    page.evaluate(r"window.__setOutdir('relative\\path')")
    assert "絶対パス" in page.text_content("#rv-out-err")


@pytest.mark.slow
def test_渡した_outdir_は_choices_import_で_template_json_に書かれる(page, tmp_path, capsys):
    dest = tmp_path / "saved"
    dest.mkdir()
    _type(page, str(dest))
    f = tmp_path / "paste.txt"
    f.write_text(json.dumps(_share(page), ensure_ascii=False), encoding="utf-8")
    capsys.readouterr()
    assert cli.entry(["choices-import", str(page.work), "--file", str(f)]) == 0
    assert json.loads(capsys.readouterr().out)["outdir"] == str(dest.resolve())
    assert paths.read_cfg(page.work)["out_dir"] == str(dest.resolve())
