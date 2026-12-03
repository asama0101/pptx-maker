"""設計図の成功条件（K1…）と原稿の対応（R37）の検査。"""

# ruff: noqa: S101  # pytest の assert
import pytest
from pptx_maker import script_lint

HEAD = "導入により月次の集計作業が半分に縮むため、来期の人員計画を見直す必要がある"
GOOD = ("K1 [理解] 現行構成の弱点が、図だけで共有できる", "K2 [承認] 新構成への移行が、図の比較だけで承認できる")
DECISION = "4つの打ち手の一括承認（決定は S02 の 1 か所に書く）"


def _design(criteria=GOOD, decision=DECISION, header="- 成功条件:", bullet="  - "):
    out = (
        "## 資料全体\n"
        "- ガバニングメッセージ: 原価の打ち手を2費目に絞る\n"
        "- 目的: 打ち手を承認してもらい、初年度の削減を始動する\n"
        "- 読み手: 経営会議の決裁者（製造原価の内訳は知らない）\n"
        "- 読み手の前提知識: 中計の方針は知っている。原価の用語は知らない\n"
        f"- 求める決定: {decision}\n"
    )
    if criteria is not None:
        out += header + "\n" + "".join(f"{bullet}{c}\n" for c in criteria)
    return out


def _md(pages):
    """S01 表紙のあとに、本文ページ（pages: {"S02": ["- 成功条件: K1,K2", …]}）を並べた原稿。"""
    out = "## S01 表紙\n- layout: cover\n- ヘッドメッセージ: 表紙のメッセージです\n\n"
    for sid, extra in pages.items():
        out += (
            f"## {sid} 本文\n- layout: content\n- 題: 本文\n- 章名: 何が変わるか\n- ヘッドメッセージ: {HEAD}\n"
            "- 本文:\n  - 要点\n- 主役の図表: 表 — 集計時間の前後を並べる\n- 読み手にさせたいこと: 承認する\n"
            + "".join(f"{line}\n" for line in extra)
            + "\n"
        )
    return out


def _r37(md, design):
    return [m for m in script_lint.lint(md, design) if "成功条件" in m]


OK_PAGES = {"S02": ["- 成功条件: K1,K2"], "S03": ["- 成功条件: K1"]}


def test_そろった設計図は成功条件の指摘が出ない():
    assert _r37(_md(OK_PAGES), _design()) == []


def test_成功条件が2個未満だと資料全体で指摘する():
    out = _r37(_md(OK_PAGES), _design(criteria=GOOD[:1]))
    assert (
        "設計図: 成功条件が 1 個です（2 個以上。「- 成功条件:」の下に「  - K1 [理解] …」「  - K2 [承認] …」"
        "の形で 3〜5 個書く）"
    ) in out


def test_成功条件がない設計図も止まる():
    out = _r37(_md(OK_PAGES), _design(criteria=None))
    assert any("設計図: 成功条件が 0 個です" in m for m in out)


@pytest.mark.parametrize(
    ("criteria", "expected"),
    [
        (
            ("K1 [理解] 弱点を共有できる", "K2 [理解] 構成を共有できる"),
            "設計図: 成功条件に [承認] がありません（読み手が何を承認できるかを 1 個以上、「K2 [承認] …」の形で書く）",
        ),
        (
            ("K1 [承認] 移行を承認できる", "K2 [承認] 予算を承認できる"),
            "設計図: 成功条件に [理解] がありません（読み手が何を共有できるかを 1 個以上、「K1 [理解] …」の形で書く）",
        ),
    ],
    ids=["承認なし", "理解なし"],
)
def test_理解と承認のタグがないと指摘する(criteria, expected):
    assert expected in _r37(_md(OK_PAGES), _design(criteria=criteria))


def test_成功条件に紐づくページがないと指摘する():
    pages = {"S02": ["- 成功条件: K1"], "S03": ["- 成功条件: K1"]}
    assert (
        "設計図: 成功条件 K2 に紐づくページがありません（ページに「- 成功条件: K2」を書くか、設計図の成功条件を直す）"
    ) in _r37(_md(pages), _design(decision="4つの打ち手の一括承認"))


def test_全ページが付録だとすべての成功条件が紐づかない():
    pages = {"S02": ["- 成功条件: 付録"], "S03": ["- 成功条件: 付録"]}
    out = _r37(_md(pages), _design())
    assert sum("に紐づくページがありません" in m for m in out) == 2


def test_承認の成功条件が求める決定のページにないと指摘する():
    pages = {"S02": ["- 成功条件: K1"], "S03": ["- 成功条件: K1,K2"]}
    assert "設計図: [承認] の成功条件 K2 が、求める決定のページ（S02）に紐づいていません" in _r37(_md(pages), _design())


def test_求める決定にページ番号がなければ決定のページの検査をしない():
    pages = {"S02": ["- 成功条件: K1"], "S03": ["- 成功条件: K1,K2"]}
    assert _r37(_md(pages), _design(decision="4つの打ち手の一括承認")) == []


def test_コメントの中の成功条件は書いたことにならない():
    design = _design(criteria=None) + "<!-- - 成功条件:\n  - K1 [理解] 例 -->\n"
    assert any("設計図: 成功条件が 0 個です" in m for m in _r37(_md(OK_PAGES), design))


@pytest.mark.parametrize(
    "kw",
    [
        {"header": "- 成功条件："},
        {"header": "* 成功条件:", "bullet": "  * "},
        {"header": "- **成功条件**:"},
    ],
    ids=["全角コロン", "アスタリスク", "太字"],
)
def test_書き方の揺れを読む(kw):
    got = script_lint.success_criteria(_design(**kw))
    assert [c["id"] for c in got] == ["K1", "K2"]
    assert [c["tag"] for c in got] == ["理解", "承認"]


def test_資料全体の節がない設計図_1枚物は検査しない():
    md = _md(OK_PAGES)
    assert _r37(md, "## ページごと\n### S02 本文\n- 題: x\n") == []
    assert _r37(md, None) == []
