"""設計図の成功条件（K1…）と原稿の対応（R37）の検査。"""

# ruff: noqa: S101  # pytest の assert
import re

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
            "- 図表: 表 — 集計時間の前後を並べる\n" + "".join(f"{line}\n" for line in extra) + "\n"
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


# --- ページごとの検査（成功条件・図だけで伝わること・図表・図の設計） ---

FULL = ["- 成功条件: K1,K2", "- 図だけで伝わること: 工数が半分になる"]


def _page(extra):
    """S02 だけ extra を差し替えた原稿を lint した結果（S03 は常にそろっている）。"""
    return script_lint.lint(_md({"S02": extra, "S03": FULL}), _design())


def test_本文ページに成功条件がないと指摘する():
    msg = "S02: 成功条件がありません（「- 成功条件: K1,K2」の形で書く。付録なら「- 成功条件: 付録」）"
    assert msg in _page(["- 図だけで伝わること: x"])
    assert msg not in _page(["- 成功条件: 付録", "- 図だけで伝わること: x"])
    assert not any(m.startswith("S01:") and "成功条件" in m for m in _page(FULL))  # 表紙は対象外


def test_存在しない成功条件を指すと指摘する():
    assert "S02: 成功条件 K9 は設計図にありません" in _page(["- 成功条件: K1,K9", "- 図だけで伝わること: x"])


@pytest.mark.parametrize("links", ["K1,K2", "付録"], ids=["本編", "付録"])
def test_図だけで伝わることがないと指摘する(links):
    assert "S02: 図だけで伝わること（1 文）がありません" in _page([f"- 成功条件: {links}"])
    assert "S02: 図だけで伝わること（1 文）がありません" not in _page(FULL)


@pytest.mark.parametrize("kind", ["network", "自由"])
def test_絵のページには図の設計が要る(kind):
    msg = "S02: 図表が絵/ のページには「図の設計」（主張の種類・選んだ表現・理由）が必要です"
    assert msg in _page([*FULL, f"- 図表: 絵/{kind} — 構成を見せる"])
    assert msg not in _page(
        [*FULL, f"- 図表: 絵/{kind} — 構成を見せる", "- 図の設計: 経路 — 重ね描き — 正常と障害を比べるため"]
    )


def test_絵の種類名は決まった集合だけ():
    design_line = "- 図の設計: 量の差 — 面積 — 差を見せるため"
    kinds = (
        "traffic-flow, network, failure, annotate, proportion-bar, "
        "impact-timeline, layers-bandwidth, path-overlay, payback-curve, 自由"
    )
    assert f"S02: 絵の種類 'ふしぎ' は使えません（{kinds}）" in _page([*FULL, "- 図表: 絵/ふしぎ — x", design_line])
    for ok in ("自由", "payback-curve"):
        assert not any("絵の種類" in m for m in _page([*FULL, f"- 図表: 絵/{ok} — x", design_line]))


@pytest.mark.parametrize("value", ["文字のみ — 定義だけのため", "箇条書き — 要点を並べる"])
def test_文字のみの図表は止める(value):
    msg = "S02: 図表が「文字のみ」「箇条書き」です。図・表・グラフにするか、「図表: なし（理由: …）」と書いてください"
    assert msg in _page([*FULL, f"- 図表: {value}"])


@pytest.mark.parametrize(
    "value",
    ["なし（理由: 定義の説明だけのため）", "自由設計 — x", "表 — x", "グラフ/waterfall — x"],
)
def test_ほかの図表の書き方は図表の指摘が出ない(value):
    assert not any(m.startswith("S02:") and "図表が" in m for m in _page([*FULL, f"- 図表: {value}"]))


def test_見本の原稿は見本の設計図つきで指摘ゼロ():
    from pathlib import Path

    d = Path(__file__).parent.parent / "plugins/pptx-maker/assets/sample"
    got = script_lint.lint((d / "script.md").read_text(encoding="utf-8"), (d / "design.md").read_text(encoding="utf-8"))
    assert got == []


# --- consulting.evaluate への載せ方（R36・R37） ---


def _work(tmp_path, md, design):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "script.md").write_text(md, encoding="utf-8")
    (tmp_path / "design.md").write_text(design, encoding="utf-8")
    slides = tmp_path / "slides"
    slides.mkdir()
    for nn in re.findall(r"^## S(\d\d)", md, re.MULTILINE):
        for k in (1, 2):
            (slides / f"{nn}-R{k}.html").write_text('<div class="pp-text">x</div>', encoding="utf-8")
    return tmp_path


def _status(results, rule):
    return [x["status"] for x in results if x["rule"] == rule]


def test_evaluate_は資料全体の_R37_を_deck_に出す(tmp_path):
    from pptx_maker import consulting

    bad = consulting.evaluate(_work(tmp_path / "a", _md({"S02": FULL, "S03": FULL}), _design(criteria=GOOD[:1])))
    assert _status(bad["deck"], "R37") == ["ng", "ng"]  # 1 個しかない・[承認] がない
    ok = consulting.evaluate(_work(tmp_path / "b", _md({"S02": FULL, "S03": FULL}), _design()))
    assert _status(ok["deck"], "R37") == ["ok"]


def test_evaluate_はページごとの_R37_を出す(tmp_path):
    from pptx_maker import consulting

    r = consulting.evaluate(_work(tmp_path, _md({"S02": ["- 図だけで伝わること: x"], "S03": FULL}), _design()))
    assert _status(r["pages"]["02"]["deck_rules"], "R37") == ["ng"]
    assert _status(r["pages"]["03"]["deck_rules"], "R37") == ["ok"]
    assert "R37" not in {x["rule"] for x in r["pages"]["01"]["deck_rules"]}  # 表紙には当たらない


def test_evaluate_は資料全体の節がない設計図に_R37_を出さない(tmp_path):
    from pptx_maker import consulting

    r = consulting.evaluate(_work(tmp_path, _md({"S02": FULL}), "## ページごと\n"))
    assert _status(r["deck"], "R37") == []
    assert _status(r["pages"]["02"]["deck_rules"], "R37") == []


def test_R36_はページごとの_AI_判定で_判定がなければ_pending(tmp_path):
    from pptx_maker import consulting

    r = consulting.evaluate(_work(tmp_path, _md({"S02": FULL, "S03": FULL}), _design()))
    got = [x for x in r["pages"]["02"]["deck_rules"] if x["rule"] == "R36"]
    assert [(x["status"], x["by"]) for x in got] == [("pending", "AI")]
    assert "R36" not in {x["rule"] for x in r["deck"]}  # 資料全体ではなくページごと


def test_R37_を無効にすると_evaluate_に出ない(tmp_path):
    import json

    from pptx_maker import consulting

    home = tmp_path / "home"
    (home / "rules").mkdir(parents=True)
    (home / "rules" / "custom.json").write_text(
        json.dumps({"custom": [], "overrides": {"R37": {"enabled": False}}}), encoding="utf-8"
    )
    r = consulting.evaluate(_work(tmp_path / "w", _md({"S02": FULL, "S03": FULL}), _design(criteria=None)), home)
    assert "R37" not in {x["rule"] for x in r["deck"]}
    assert "R37" not in {x["rule"] for x in r["pages"]["02"]["deck_rules"]}


def test_図表の欄がないと止める():
    md = _md({"S02": FULL, "S03": FULL}).replace("- 図表: 表 — 集計時間の前後を並べる\n", "", 1)
    msg = "S02: 図表がありません（絵/<種類>・型（表・グラフ・自由設計）・「なし（理由: …）」のどれかで書く）"
    assert msg in script_lint.lint(md, _design())
    assert msg not in _page(FULL)  # 欄がある（_md の既定は表）


@pytest.mark.parametrize("value", ["なし", "なし（理由: ）", "なし — 文字だけで足りる"])
def test_理由のないなしは止める(value):
    msg = "S02: 図表が「なし」だけです。理由を「図表: なし（理由: …）」の形で書いてください"
    assert msg in _page([*FULL, f"- 図表: {value}"])
    assert msg not in _page([*FULL, "- 図表: なし（理由: 定義の説明だけのため）"])


# --- finalize のゲート（consulting.gate_problems） ---

TABLE = '<div class="pp-table"></div><div class="pp-text" data-role="caption">出所: x</div>'


def _gate_work(tmp_path, design=None, pages=None, variants=None):
    from pptx_maker import rulebook

    work = _work(tmp_path, _md(pages or {"S02": FULL, "S03": FULL}), design or _design())
    for name, html in (variants or {}).items():
        (work / "slides" / name).write_text(html, encoding="utf-8")
    rulebook.import_reviews(
        work,
        {
            "reviews": [
                {"rule": r, "page": nn, "status": "ok", "message": ""} for r in ("R35", "R36") for nn in ("02", "03")
            ]
        },
    )
    return work


def test_gate_problems_は選ばれた案の_R17_ng_だけ返す(tmp_path):
    from pptx_maker import consulting

    work = _gate_work(tmp_path, variants={"02-R2.html": TABLE, "03-R1.html": TABLE, "03-R2.html": TABLE})
    got = consulting.gate_problems(work, {"02": "R1", "03": "R1"})
    assert [g for g in got if g.startswith("S02: R17 本体は視覚的な証拠 が NG です")]
    assert not [g for g in got if g.startswith("S03")]
    assert consulting.gate_problems(work, {"02": "R2", "03": "R1"}) == []  # 選ばれなかった案の ng は数えない


def test_gate_problems_は_R36_の_ng_を理由つきで返す(tmp_path):
    from pptx_maker import consulting, rulebook

    work = _gate_work(tmp_path, variants={f"{nn}-R{k}.html": TABLE for nn in ("02", "03") for k in (1, 2)})
    rulebook.import_reviews(
        work, {"reviews": [{"rule": "R36", "page": "02", "status": "ng", "message": "基準が読み取れない"}]}
    )
    assert consulting.gate_problems(work, {"02": "R1", "03": "R1"}) == [
        "S02: R36 図の自立性 が NG です（基準が読み取れない）"
    ]


def test_gate_problems_は資料全体の_R37_ng_を返す(tmp_path):
    from pptx_maker import consulting

    work = _gate_work(
        tmp_path,
        design=_design(criteria=GOOD[:1]),
        variants={f"{nn}-R{k}.html": TABLE for nn in ("02", "03") for k in (1, 2)},
    )
    got = consulting.gate_problems(work, {"02": "R1", "03": "R1"})
    assert got
    assert got[0].startswith("資料全体: R37 成功条件との対応 が NG です")
    assert all("R37 成功条件との対応 が NG です" in g for g in got)  # 紐づく K がないページ側の ng も含む


def test_gate_problems_は_pending_を返さない(tmp_path):
    from pptx_maker import consulting

    work = _work(tmp_path, _md({"S02": FULL, "S03": FULL}), _design())
    for nn in ("02", "03"):
        for k in (1, 2):
            (work / "slides" / f"{nn}-R{k}.html").write_text(TABLE, encoding="utf-8")
    assert consulting.gate_problems(work, {"02": "R1", "03": "R1"}) == []  # R35・R36 は判定待ち（pending_ai が止める）


def test_gate_problems_は無効にしたルールを数えない(tmp_path):
    import json

    from pptx_maker import consulting

    home = tmp_path / "home"
    (home / "rules").mkdir(parents=True)
    (home / "rules" / "custom.json").write_text(
        json.dumps({"custom": [], "overrides": {"R17": {"enabled": False}}}), encoding="utf-8"
    )
    work = _gate_work(tmp_path / "w")
    assert consulting.gate_problems(work, {"02": "R1", "03": "R1"}, home) == []
