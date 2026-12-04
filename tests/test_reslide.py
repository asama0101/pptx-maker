# ruff: noqa: S101  # pytest の assert
"""スライドの並べ替え・削除（reslide）: 検査・書き換える内容の計算・書き換え・バックアップと復元。"""

from pathlib import Path

import pytest
from pptx_maker import candidates, reslide, script_lint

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


def test_rewrite_script_と_design_は新しい番号の順に並べ直す(work):
    p = reslide.plan(work, {"order": ["01", "03", "02", "04", "05"], "delete": []})
    md = reslide.rewrite_script(SCRIPT, p)
    assert [s["id"] for s in script_lint.parse(md)] == ["S01", "S02", "S03", "S04", "S05"]
    assert [s["title"] for s in script_lint.parse(md)] == ["表紙", "原因", "現状", "打ち手", "まとめ"]
    design, _ = reslide.rewrite_design(DESIGN, p)
    rows = [ln.split("|")[1].strip() for ln in design.splitlines() if ln.startswith("| S")]
    assert rows == ["S01", "S02", "S03", "S04", "S05"]
    assert design.index("### S02\n- 接続語: なぜなら") < design.index("### S03\n- 接続語: はじめに")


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
    # 新しい番号 03（前の 02）の frag だけ計算し直す。一致していなかった frag（ここでは cccc…）は変えない
    got = reslide.rewrite_reviews(reviews, p, {"03": {"aaaaaaaaaaaa": "dddddddddddd"}})
    assert got == [
        {"rule": "R05", "page": "03", "status": "ok", "message": "", "frag": "dddddddddddd"},
        {"rule": "R05", "page": "02", "status": "ok", "message": "", "frag": "cccccccccccc"},
    ]


def test_prefixed_は_collect_と同じ接頭辞を付ける(work):
    cands = candidates.collect(work)
    raw = (work / "slides" / "03-R1.html").read_text(encoding="utf-8")
    assert candidates.prefixed(raw, "03", "R1") == cands["03"]["R1"]
    assert "s03r1-" in cands["03"]["R1"]


# ---- apply: バックアップ・書き換え・承認と判定の引き継ぎ・失敗時の復元 ----

import json  # noqa: E402

from pptx_maker import choices, lifecycle, rulebook  # noqa: E402

OPS = {"order": ["01", "04", "02", "05"], "delete": ["03"]}  # 03（絵のあるページ）を削除
MOVE = {"order": ["01", "03", "02", "04", "05"], "delete": []}  # 02 と 03 を入れ替え（絵のあるページが動く）


@pytest.fixture
def full(work) -> Path:
    """全ページ承認済み（frag つき）・ページ単位の判定 R05 と資料全体の判定 R03 がある作業フォルダ。"""
    cands = candidates.collect(work)
    d = work / "choices"
    d.mkdir()
    for nn in cands:
        page = {"at": "2026-12-04T00:00:00+00:00", "pick": "R1", "status": "approved"}
        page["frag"] = choices.fragment_hash(cands[nn]["R1"])
        (d / f"{nn}.json").write_text(json.dumps(page), encoding="utf-8")
    ok = {"status": "ok", "message": ""}
    reviews = [{"rule": "R03", "page": "deck", **ok}] + [
        {"rule": "R05", "page": nn, "frag": choices.page_frag(cands[nn]), **ok} for nn in ("02", "03", "04")
    ]
    rulebook.write_reviews(work, reviews)
    return work


def _snapshot(work: Path) -> dict[str, bytes]:
    return {
        str(f.relative_to(work)): f.read_bytes()
        for f in sorted(work.rglob("*"))
        if f.is_file() and ".undo" not in f.parts
    }


def test_並べ替え_すべての場所が同じ番号になる(full):
    before = script_lint.lint(SCRIPT, DESIGN)
    out = reslide.apply(full, MOVE)
    assert out["renamed"] == [{"from": "02", "to": "03"}, {"from": "03", "to": "02"}]
    md = (full / "script.md").read_text(encoding="utf-8")
    assert "## S02 原因" in md
    assert "## S03 現状" in md
    design = (full / "design.md").read_text(encoding="utf-8")
    assert "| S02 | 原因 | K1 |" in design
    assert "### S02\n- 接続語: なぜなら" in design
    assert "- 求める決定: S04 で" in design  # 04 は動かない
    assert sorted(p.name for p in (full / "slides").iterdir())[:4] == [
        "01-R1.html",
        "01-R2.html",
        "02-R1.html",
        "02-R2.html",
    ]
    assert "ページ03" in (full / "slides" / "02-R1.html").read_text(encoding="utf-8")  # 前の 03 の中身が 02 に
    assert "ページ02" in (full / "slides" / "03-R1.html").read_text(encoding="utf-8")
    assert {r["page"] for r in rulebook.read_reviews(full)} == {"02", "03", "04"}  # deck は消える
    candidates.collect(full)  # 番号が連続している
    assert len(script_lint.lint(md, design)) == len(before)  # 新しい誤りが出ない


def test_削除_節と行と断片と選択と判定が消え番号が詰まる(full):
    out = reslide.apply(full, OPS)
    assert out["deleted"] == ["03"]
    assert not (full / "slides" / "05-R1.html").exists()
    assert not (full / "choices" / "05.json").exists()
    md = (full / "script.md").read_text(encoding="utf-8")
    assert "原因" not in md
    assert md.count("\n## S") == 4
    assert "原因" not in (full / "design.md").read_text(encoding="utf-8")
    assert {r["page"] for r in rulebook.read_reviews(full)} == {"02", "03"}  # 前の 02・04（03 は削除、deck は消える）
    assert any("S03" in w and "詳しくは" in w for w in out["warnings"])  # 書き換えなかった S03 の表記が warnings に出る
    candidates.collect(full)


def test_承認は引き継がれ_絵のあるページも指紋が今の断片と一致する(full):
    out = reslide.apply(full, MOVE)
    cands = candidates.collect(full)
    for nn in ("02", "03"):  # 03（絵あり）と 02 の入れ替え
        assert choices.frag_of(full, nn) == choices.fragment_hash(cands[nn]["R1"])
    assert sorted(out["approvals_kept"]) == ["01", "02", "03", "04", "05"]
    assert out["approvals_dropped"] == []
    assert "s02r1-" in cands["02"]["R1"]  # 絵の id の接頭辞は新しい番号（絵のあるページは前の 03 → 02）


def test_動かす前に承認が今の断片と合っていなかったページは承認が外れたまま(full):
    stale = full / "slides" / "03-R1.html"
    stale.write_text(stale.read_text(encoding="utf-8") + "<!-- 承認のあとで直した -->", encoding="utf-8")
    out = reslide.apply(full, MOVE)
    cands = candidates.collect(full)
    assert out["approvals_dropped"] == ["02"]  # 前の 03 は、新しい番号 02
    assert "02" not in out["approvals_kept"]
    assert choices.frag_of(full, "02") != choices.fragment_hash(
        cands["02"]["R1"]
    )  # 一致しないまま（承認は有効にならない）


def test_deck_の判定は消え_ページ単位の判定は有効なまま(full):
    reslide.apply(full, MOVE)
    reviews = rulebook.read_reviews(full)
    assert [r for r in reviews if r["page"] == "deck"] == []
    cands = candidates.collect(full)
    for r in reviews:
        assert r["frag"] == choices.page_frag(cands[r["page"]])  # 絵のあるページを含め、今の断片と一致する


def test_途中で失敗したら元どおりに戻る(full, monkeypatch):
    before = _snapshot(full)

    def boom(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr(rulebook, "write_reviews", boom)
    with pytest.raises(OSError, match="disk full"):
        reslide.apply(full, OPS)
    assert _snapshot(full) == before
    assert not list(full.rglob("*.new"))
    assert not list(full.rglob("*.reslide"))
    assert not (full / ".undo").exists() or not list((full / ".undo").iterdir())  # 自分で取ったバックアップは片付ける


def test_バックアップが残り_clean_では消えない(full):
    out = reslide.apply(full, OPS)
    undo = Path(out["undo"])
    assert undo.parent == full / ".undo"
    assert (undo / "script.md").read_text(encoding="utf-8") == SCRIPT
    assert (undo / "slides" / "03-R1.html").is_file()
    assert (undo / "choices" / "03.json").is_file()
    assert (undo / "rule-review.json").is_file()
    assert lifecycle.DERIVED_FILES  # clean が消す一覧に .undo は入っていない
    assert ".undo" not in " ".join(lifecycle.DERIVED_FILES)


def test_検査に通らない_ops_は何も書かずバックアップも作らない(full):
    before = _snapshot(full)
    with pytest.raises(ValueError, match="表紙"):
        reslide.apply(full, {"order": ["02", "01", "03", "04", "05"], "delete": []})
    assert _snapshot(full) == before
    assert not (full / ".undo").exists()


def test_predecessor_changed_は直前のページが変わったページ(full):
    out = reslide.apply(full, OPS)
    # 新しい並び: 01, 04(→02), 02(→03), 05(→04)。直前のページが変わるのは 02・03・04
    assert sorted(out["predecessor_changed"]) == ["02", "03", "04"]


def test_rewrite_design_表の_2_列目と見出しの残りの_SNN_も_warnings_に出す(work):
    p = reslide.plan(work, {"order": ["01", "04", "02", "05"], "delete": ["03"]})
    md = "| S02 | 決定は S04 を参照 |\n### S04 原価（S02 と対）\n"
    got, warnings = reslide.rewrite_design(md, p)
    assert got.startswith("| S03 | 決定は S04 を参照 |")
    assert any("S04" in w and "決定は" in w for w in warnings)
    assert any("S02" in w and "原価" in w for w in warnings)


def test_script_warnings_本文の_SNN_を出す(work):
    p = reslide.plan(work, {"order": ["01", "04", "02", "05"], "delete": ["03"]})
    md = SCRIPT + "- 補足: S03 を参照\n"
    warnings = reslide.script_warnings(md, p)
    assert any("script.md" in w and "S03" in w for w in warnings)
    assert not any("## S0" in w for w in warnings)  # 見出しは書き換えるので警告しない


def test_fixed_pages_先頭と裏表紙を返す(work):
    assert reslide.fixed_pages(work) == ["01", "05"]
    (work / "script.md").write_text(SCRIPT.replace("layout: closing", "layout: content"), encoding="utf-8")
    assert reslide.fixed_pages(work) == ["01"]
    (work / "script.md").unlink()
    assert reslide.fixed_pages(work) == []


def test_挿入は末尾の次の番号で足して_order_で位置へ動かせる(work):
    """edit スキルの手順: 新しいスライドは 06 として足し、slides-apply で好きな位置へ動かす。"""
    (work / "script.md").write_text(
        SCRIPT + "\n## S06 追加\n- layout: content\n- 成功条件: K1\n- ヘッドメッセージ: 追加したページ\n",
        encoding="utf-8",
    )
    write_slide(work / "slides", "06", _frag("ページ06"))
    out = reslide.apply(work, {"order": ["01", "02", "06", "03", "04", "05"], "delete": []})
    assert {"from": "06", "to": "03"} in out["renamed"]
    assert "ページ06" in (work / "slides" / "03-R1.html").read_text(encoding="utf-8")
    assert [s["id"] for s in script_lint.parse((work / "script.md").read_text(encoding="utf-8"))][-1] == "S06"
    candidates.collect(work)


def test_断片を別のプロセスが開いていても_slides_は半分消えずに失敗する(full):
    """Windows では、開かれたファイルがあるとフォルダの削除が途中で止まる。名前の付け替えなら、何も変えずに失敗する。"""
    before = _snapshot(full)
    with (full / "slides" / "01-R1.html").open("rb"):
        with pytest.raises(OSError, match=r"."):
            reslide.apply(full, OPS)
        assert _snapshot(full) == before  # 01〜05 の断片が全部ある（半分消えない）
    assert not list(full.rglob("*.reslide*"))
    reslide.apply(full, OPS)  # 開いたファイルがなくなれば、同じ操作が通る


def test_復元に失敗したら_エラーにバックアップの場所を入れる(full, monkeypatch):
    def boom(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr(rulebook, "write_reviews", boom)
    monkeypatch.setattr(reslide, "restore", lambda *_a, **_k: (_ for _ in ()).throw(OSError("locked")))
    with pytest.raises(OSError, match=r"バックアップ: .*reslide-"):
        reslide.apply(full, OPS)


def test_slides_と_choices_にフォルダがあっても並べ替えられる(full):
    (full / "slides" / "old").mkdir()
    (full / "slides" / "old" / "draft.html").write_text("下書き", encoding="utf-8")
    (full / "choices" / "memo").mkdir()
    (full / "choices" / "memo" / "a.txt").write_text("メモ", encoding="utf-8")
    reslide.apply(full, MOVE)
    assert (full / "slides" / "old" / "draft.html").read_text(encoding="utf-8") == "下書き"
    assert (full / "choices" / "memo" / "a.txt").read_text(encoding="utf-8") == "メモ"
