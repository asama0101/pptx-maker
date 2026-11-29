# ruff: noqa: S101  # pytest の assert
"""review-flow.md に書いた「待ちの関数」を、文書の文字列のまま Chromium で評価して、戻りを確かめる。"""

import re

import pytest

from tests._paths import PKG

pytestmark = pytest.mark.slow  # ブラウザ（Chromium）で評価する

FLOW = (PKG / "references" / "review-flow.md").read_text(encoding="utf-8")


def _wait_fn() -> str:
    section = FLOW.split("## 待ちの関数", 1)[1].split("\n## ", 1)[0]
    m = re.search(r"^`(\(\) => new Promise\(.*\))`$", section, re.M)
    assert m, "待ちの関数が見つからない"
    return m.group(1)


@pytest.fixture
def page():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto("about:blank")
        yield pg
        b.close()


def test_handoff_が置かれていれば_kind_handoff_と値を返す(page):
    page.evaluate("window.__handoff = '{\"pptx-maker-review\": 1}'")
    assert page.evaluate(_wait_fn()) == {"kind": "handoff", "value": '{"pptx-maker-review": 1}'}


def test_pickdir_が置かれていれば_kind_pickdir_を返す(page):
    page.evaluate("window.__pickdir = 1700000000000")
    assert page.evaluate(_wait_fn()) == {"kind": "pickdir"}


def test_両方あれば_handoff_を先に返す(page):
    page.evaluate("window.__handoff = 'x'; window.__pickdir = 1")
    assert page.evaluate(_wait_fn())["kind"] == "handoff"


def test_消したあとは_pickdir_を返さず_時間切れで_null(page):
    page.evaluate("window.__pickdir = 1; delete window.__pickdir")
    short = _wait_fn().replace("100000", "600")  # 100 秒を 0.6 秒にして、時間切れの戻りだけ確かめる
    assert short != _wait_fn()
    assert page.evaluate(short) is None


def test_待ちの関数は_1_回約_100_秒で切る():
    assert "Date.now() - t > 100000" in _wait_fn()
