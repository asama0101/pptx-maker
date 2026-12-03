# ruff: noqa: S101  # pytest の assert
"""スライドの並べ替え・削除（reslide）: 検査・書き換える内容の計算・書き換え・バックアップと復元。"""

from pathlib import Path

import pytest
from pptx_maker import candidates, reslide

from tests._flow import write_slide

SCRIPT = (
    "# 題\n\n"
    "## S01 表紙\n- layout: cover\n- ヘッドメッセージ: 表紙のメッセージです\n\n"
    "## S02 現状\n- layout: content\n- 成功条件: K1\n- ヘッドメッセージ: 現状は遅い\n\n"
    "## S03 原因\n- layout: content\n- 成功条件: K1\n- ヘッドメッセージ: 原因は手作業だ\n\n"
    "## S04 打ち手\n- layout: content\n- 成功条件: K2\n- ヘッドメッセージ: 自動化すべきだ\n\n"
    "## S05 まとめ\n- layout: closing\n- ヘッドメッセージ: 自動化を承認してほしい\n"
)
DESIGN = (
    "## 資料全体\n- 目的: 自動化の承認\n- 求める決定: S04 で自動化を承認する\n\n"
    "## 台帳\n| No | ヘッド | 成功条件 |\n|---|---|---|\n"
    "| S01 | 表紙 | |\n| S02 | 現状 | K1 |\n| S03 | 原因 | K1 |\n| S04 | 打ち手 | K2 |\n| S05 | まとめ | |\n\n"
    "## ページごと\n### S02\n- 接続語: はじめに\n### S03\n- 接続語: なぜなら\n### S04\n- 接続語: だから\n"
    "詳しくは S03 を参照。\n"
)
PIC = '<div class="pp-picture" data-alt="a"><svg><defs><marker id="m"/></defs><path marker-end="url(#m)"/></svg></div>'


def _frag(label: str) -> str:
    return f'<section class="slide"><div class="pp-text">{label}</div></section>'


@pytest.fixture
def work(tmp_path) -> Path:
    w = tmp_path / "work"
    w.mkdir()
    for nn in ("01", "02", "03", "04", "05"):
        body = _frag(f"ページ{nn}") + (PIC if nn == "03" else "")  # 03 は絵のあるページ
        write_slide(w / "slides", nn, body, body + " ")
    (w / "script.md").write_text(SCRIPT, encoding="utf-8")
    (w / "design.md").write_text(DESIGN, encoding="utf-8")
    return w


def test_plan_順序と削除を対応づける(work):
    p = reslide.plan(work, {"order": ["01", "04", "02", "05"], "delete": ["03"]})
    assert p.mapping == {"01": "01", "04": "02", "02": "03", "05": "04"}
    assert p.delete == ["03"]


@pytest.mark.parametrize(
    "ops",
    [
        {"order": ["01", "02", "05"], "delete": []},  # 03・04 の書き忘れ（黙って削除にしない）
        {"order": ["01", "02", "02", "03", "04", "05"], "delete": []},  # 重複
        {"order": ["01", "02", "03", "04", "05", "06"], "delete": []},  # 実在しない
        {"order": ["01", "02", "03", "04", "05"], "delete": ["05"]},  # order と delete に同じ番号
        {"order": ["1", "02", "03", "04", "05"], "delete": []},  # 2 桁でない
        {"order": ["02", "01", "03", "04", "05"], "delete": []},  # 表紙を動かす
        {"order": ["01", "02", "03", "05", "04"], "delete": []},  # 裏表紙が末尾でない
        {"order": ["01", "02", "03", "04"], "delete": ["05"]},  # 裏表紙を削除
        {"order": ["02", "03", "04", "05"], "delete": ["01"]},  # 表紙を削除
        {"order": "01,02", "delete": []},  # 文字列
        {"order": ["01", "05"], "delete": ["02", "03", "04", "06"]},  # 実在しない番号の削除
        {"order": ["01"], "delete": ["02", "03", "04", "05"]},  # 残りが 1 枚
        {"delete": ["03"]},  # order がない
        [],  # オブジェクトでない
    ],
)
def test_plan_誤りは何も書かずに断る(work, ops):
    with pytest.raises(ValueError, match=r"."):
        reslide.plan(work, ops)


def test_plan_誤りは全件まとめて断る(work):
    with pytest.raises(ValueError, match=r"07") as e:
        reslide.plan(work, {"order": ["02", "01", "03", "04", "05", "07"], "delete": []})
    msg = str(e.value)
    assert "07" in msg
    assert "表紙" in msg


def test_plan_原稿がなければ断る(work):
    (work / "script.md").unlink()
    with pytest.raises(ValueError, match="script.md"):
        reslide.plan(work, {"order": ["01", "02", "03", "04", "05"], "delete": []})


def test_rewrite_script_見出しだけ付け替える(work):
    p = reslide.plan(work, {"order": ["01", "04", "02", "05"], "delete": ["03"]})
    got = reslide.rewrite_script(SCRIPT, p)
    assert "## S02 打ち手\n- layout: content\n- 成功条件: K2\n- ヘッドメッセージ: 自動化すべきだ" in got
    assert "## S03 現状\n- layout: content\n- 成功条件: K1" in got
    assert "## S04 まとめ" in got
    assert "原因" not in got  # 削除したページの節は消える
    assert got.startswith("# 題\n\n## S01 表紙")


def test_rewrite_design_見出し_表_求める決定を付け替える(work):
    p = reslide.plan(work, {"order": ["01", "04", "02", "05"], "delete": ["03"]})
    got, warnings = reslide.rewrite_design(DESIGN, p)
    assert "- 求める決定: S02 で自動化を承認する" in got
    assert "| S02 | 打ち手 | K2 |" in got
    assert "| S03 | 現状 | K1 |" in got
    assert "| S04 | まとめ | |" in got
    assert "原因" not in got  # 削除したページの表の行
    assert "### S02\n- 接続語: だから" in got
    assert "### S03\n- 接続語: はじめに" in got
    assert "なぜなら" not in got  # 削除したページの節（次の見出しの手前まで）
    # 本文中の S03（削除したページ）は書き換えず、warnings に出す
    assert "詳しくは S03 を参照。" in got
    assert any("S03" in w and "詳しくは" in w for w in warnings)


def test_rewrite_design_求める決定が削除したページを指すと_warnings_に出る(work):
    p = reslide.plan(work, {"order": ["01", "02", "03", "05"], "delete": ["04"]})
    got, warnings = reslide.rewrite_design(DESIGN, p)
    assert "- 求める決定: S04 で自動化を承認する" in got  # 書き換えない
    assert any("求める決定" in w and "S04" in w for w in warnings)


def test_rewrite_reviews_付け替え_deck_削除_frag(work):
    p = reslide.plan(work, {"order": ["01", "04", "02", "05"], "delete": ["03"]})
    reviews = [
        {"rule": "R05", "page": "02", "status": "ok", "message": "", "frag": "aaaaaaaaaaaa"},
        {"rule": "R05", "page": "03", "status": "ok", "message": "", "frag": "bbbbbbbbbbbb"},
        {"rule": "R05", "page": "04", "status": "ok", "message": "", "frag": "cccccccccccc"},
        {"rule": "R03", "page": "deck", "status": "ok", "message": ""},
    ]
    got = reslide.rewrite_reviews(reviews, p, {"03": "dddddddddddd"})  # 新しい番号 03（前の 02）だけ計算し直す
    assert got == [
        {"rule": "R05", "page": "03", "status": "ok", "message": "", "frag": "dddddddddddd"},
        {"rule": "R05", "page": "02", "status": "ok", "message": "", "frag": "cccccccccccc"},
    ]


def test_prefixed_は_collect_と同じ接頭辞を付ける(work):
    cands = candidates.collect(work)
    raw = (work / "slides" / "03-R1.html").read_text(encoding="utf-8")
    assert candidates.prefixed(raw, "03", "R1") == cands["03"]["R1"]
    assert "s03r1-" in cands["03"]["R1"]
