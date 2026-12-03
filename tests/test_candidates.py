# ruff: noqa: S101  # pytest の assert
"""案の収集（candidates.collect）のテスト。"""

import re
from pathlib import Path

import pytest
from pptx_maker import candidates


def _put(work: Path, *names: str, body: str = "<div>x</div>") -> Path:
    d = work / "slides"
    d.mkdir(parents=True, exist_ok=True)
    for n in names:
        (d / n).write_text(body + n, encoding="utf-8")
    return work


def _put_all(work: Path, *nns: str) -> Path:
    return _put(work, *[f"{nn}-R{k}.html" for nn in nns for k in (1, 2)])


def test_collect_accepts_R1_R2(tmp_path):
    _put(tmp_path, "01-R1.html", "01-R2.html")
    assert candidates.collect(tmp_path) == {"01": {"R1": "<div>x</div>01-R1.html", "R2": "<div>x</div>01-R2.html"}}


def test_collect_rejects_A(tmp_path):
    _put(tmp_path, "01-A.html")
    with pytest.raises(ValueError, match="01-A.html: 型のページも 2〜4 案（01-R1.html〜）にしてください"):
        candidates.collect(tmp_path)


def test_collect_requires_two_variants(tmp_path):
    _put(tmp_path, "01-R1.html", "01-R2.html", "02-R1.html")
    with pytest.raises(ValueError, match="02: 2〜4 案"):
        candidates.collect(tmp_path)


def test_collect_free_page(tmp_path):
    _put(tmp_path, "01-R1.html", "01-R2.html")
    assert list(candidates.collect(tmp_path)["01"]) == ["R1", "R2"]


def test_collect_free_page_three(tmp_path):
    _put(tmp_path, "01-R1.html", "01-R2.html", "01-R3.html")
    assert list(candidates.collect(tmp_path)["01"]) == ["R1", "R2", "R3"]


def test_rejects_design_suffix(tmp_path):
    _put(tmp_path, "02-R1.html", "02-R2.html", "02-R1-d2.html")
    with pytest.raises(ValueError, match="-d2"):
        candidates.collect(tmp_path)


def test_rejects_single_free(tmp_path):
    _put(tmp_path, "04-R1.html")
    with pytest.raises(ValueError, match="04: 2〜4 案（04-R1.html〜04-R4.html のうち 2〜4 個）が要ります"):
        candidates.collect(tmp_path)


def test_free_page_accepts_gap(tmp_path):
    _put(tmp_path, "01-R1.html", "01-R3.html")
    assert list(candidates.collect(tmp_path)["01"]) == ["R1", "R3"]


@pytest.mark.parametrize("bad", ["02-R1.HTML", "s02-R1.html", "S02-R1.html", "2-R1.html", "02-r1.html", "02_R1.html"])
def test_digit_names_not_matching_are_reported(tmp_path, bad):
    _put(tmp_path, "01-R1.html", "01-R2.html", bad)
    with pytest.raises(ValueError, match=f"読めないファイルがあります: {re.escape(bad)}（旧形式"):
        candidates.collect(tmp_path)


@pytest.mark.parametrize(
    "other", ["notes.html", "README.HTML", "draft-1.html", "memo2.html", "v2-notes.html", "R1.html"]
)
def test_html_not_starting_with_number_is_ignored(tmp_path, other):
    _put(tmp_path, "01-R1.html", "01-R2.html", other)
    assert list(candidates.collect(tmp_path)) == ["01"]


def test_old_names(tmp_path):
    _put(tmp_path, "05-R.html", "05-B.html")
    with pytest.raises(ValueError, match=r"(?s)05-B.*05-R.*旧形式"):
        candidates.collect(tmp_path)


def test_errors_are_reported_together(tmp_path):
    _put(tmp_path, "03-R1.html", "04-R1.html")
    with pytest.raises(ValueError, match=r"(?s)03.*04"):
        candidates.collect(tmp_path)


def test_missing_slides_dir(tmp_path):
    with pytest.raises(ValueError, match="slides"):
        candidates.collect(tmp_path)


def test_svg_ids_unique_per_candidate(tmp_path):
    svg = '<div class="pp-picture"><svg><defs><marker id="m"/></defs><path marker-end="url(#m)"/></svg></div>'
    _put(tmp_path, "01-R1.html", "01-R2.html", body=svg)
    got = candidates.collect(tmp_path)["01"]
    assert 'id="m"' not in got["R1"]
    assert 'id="s01r1-m"' in got["R1"]
    assert 'id="s01r2-m"' in got["R2"]


def test_rejects_gap_in_numbers(tmp_path):
    _put_all(tmp_path, "01", "02", "04", "06")
    with pytest.raises(ValueError, match="スライド番号が連続していません。足りない番号: 03, 05"):
        candidates.collect(tmp_path)


def test_rejects_numbers_not_starting_at_01(tmp_path):
    _put_all(tmp_path, "02", "03")
    with pytest.raises(ValueError, match="足りない番号: 01$"):
        candidates.collect(tmp_path)


def test_gap_is_reported_with_other_errors(tmp_path):
    _put_all(tmp_path, "01")
    _put(tmp_path, "03-R1.html")
    with pytest.raises(ValueError, match=r"(?s)2〜4 案.*足りない番号: 02"):
        candidates.collect(tmp_path)


def test_rejects_number_00(tmp_path):
    _put_all(tmp_path, "00", "01")
    with pytest.raises(ValueError, match="01 から始めます"):
        candidates.collect(tmp_path)


def test_warns_text_only_variant():
    cands = {"03": {"R1": '<div class="pp-chart"></div>', "R2": '<div class="pp-text">x</div>'}}
    assert candidates.main_visual_warnings(cands, set()) == ["03-R2: 図・絵・表・グラフが主役になっていません"]


def test_exempt_page_not_warned():
    cands = {"01": {"R1": '<div class="pp-text">題</div>', "R2": '<div class="pp-text">題</div>'}}
    assert candidates.main_visual_warnings(cands, {"01"}) == []


def test_main_visual_class_is_matched_by_word():
    cands = {"01": {"R1": '<div class="x pp-table">', "R2": '<div class="pp-tablet">'}}
    assert candidates.main_visual_warnings(cands, set()) == ["01-R2: 図・絵・表・グラフが主役になっていません"]


def test_アイコンの画像は主役の図表に数えない():
    icon = '<img class="pp-image" data-role="icon" src="icons/a.svg" alt="">'
    photo = '<img class="pp-image" data-role="photo" src="p.png" alt="">'
    assert candidates.main_visual_warnings({"02": {"R1": icon, "R2": photo}}, set()) == [
        "02-R1: 図・絵・表・グラフが主役になっていません"
    ]


def _shapes(n, w=200, h=100, cls="pp-shape"):
    return "".join(f'<div class="{cls}" style="left:0px;top:0px;width:{w}px;height:{h}px"></div>' for _ in range(n))


def test_図形と線で組んだ図は主役の図とみなす():
    diagram = _shapes(6) + _shapes(3, w=300, h=3, cls="pp-line") + '<div class="pp-text">x</div>'
    assert candidates.main_visual_warnings({"05": {"R1": diagram, "R2": diagram}}, set()) == []


def test_飾りの図形が少しだけの文字中心の案は図とみなさない():
    text = '<div class="pp-text">x</div>' + _shapes(3)
    many_tiny = _shapes(10, w=20, h=20)  # 数は多いが、本体領域の1割に満たない
    cands = {"04": {"R1": text, "R2": many_tiny}}
    assert candidates.main_visual_warnings(cands, set()) == [
        "04-R1: 図・絵・表・グラフが主役になっていません",
        "04-R2: 図・絵・表・グラフが主役になっていません",
    ]


# --- variant_meta（案のバッジ） ---


def _boxes(n: int, size: str = "width:300px;height:200px") -> str:
    return "".join(f'<div class="pp-shape" style="{size}"></div>' for _ in range(n))


@pytest.mark.parametrize(
    ("html", "kind"),
    [
        ('<div class="pp-chart" data-chart="{}"></div><div class="pp-text">x</div>', "グラフ"),
        ('<div class="pp-table"></div>', "表"),
        ('<div class="pp-picture" data-alt="a"><svg></svg></div>', "絵"),
        (_boxes(8), "図"),
        (_boxes(3, size="width:10px;height:10px"), "構図"),
        ('<div class="pp-text">文だけ</div>', "文章"),
    ],
)
def test_variant_meta_kind(html, kind):
    assert candidates.variant_meta(html)["kind"] == kind


def test_variant_meta_counts_emphasis_and_text_chars():
    html = (
        '<div class="pp-text f-emph">あいう</div>'
        '<div class="pp-text"><span>かき</span><b>くけこ</b></div>'
        '<div class="pp-shape" style="background:var(--emphasis)"></div>'
        '<div class="pp-text t-emph"> さし </div>'
        '<div class="pp-shape">飾り文字</div>'
    )
    m = candidates.variant_meta(html)
    assert m["emph"] == 3
    assert m["chars"] == 3 + 5 + 2  # pp-text の中の文字だけ。前後の空白と pp-shape の文字は数えない


def _dirs(work: Path, line: str) -> Path:
    (work / "design.md").write_text(f"# 設計図\n- デザイン方向の候補: {line}\n", encoding="utf-8")
    return work


def test_collect_は候補の行があっても無視する(tmp_path):
    _dirs(tmp_path, "R1=a, R2=b, R3=c")
    _put(tmp_path, "01-R1.html", "01-R2.html", "01-R3.html", "02-R1.html", "02-R2.html")
    assert list(candidates.collect(tmp_path)) == ["01", "02"]


def test_collect_は壊れた候補の行でもエラーにしない(tmp_path):
    _dirs(tmp_path, "壊れている")
    _put(tmp_path, "01-R1.html", "01-R2.html")
    assert list(candidates.collect(tmp_path)) == ["01"]


def test_collect_は_R4_まで使える(tmp_path):
    _put(tmp_path, *[f"01-R{k}.html" for k in (1, 2, 3, 4)])
    assert list(candidates.collect(tmp_path)["01"]) == ["R1", "R2", "R3", "R4"]


def test_collect_は案が_1_個のページを断る(tmp_path):
    _put(tmp_path, "01-R1.html")
    with pytest.raises(ValueError, match="01: 2〜4 案"):
        candidates.collect(tmp_path)


def test_collect_は_R5_を断る(tmp_path):
    _put(tmp_path, "01-R1.html", "01-R2.html", "01-R5.html")
    with pytest.raises(ValueError, match=r"NN-R1\.html〜NN-R4\.html"):
        candidates.collect(tmp_path)


# --- 図表が「絵/*」のページ: 絵が主役の案が半数（切り上げ）以上 ---

_PIC = '<div class="pp-picture" data-alt="図">x</div>'
_TXT = '<div class="pp-text">x</div>'


@pytest.mark.parametrize(
    ("variants", "warned"),
    [
        ({"R1": _PIC, "R2": _TXT}, False),  # 2 案の半数 = 1
        ({"R1": _TXT, "R2": _TXT}, True),
        ({"R1": _PIC, "R2": _TXT, "R3": _TXT}, True),  # 3 案の半数（切り上げ）= 2
        ({"R1": _PIC, "R2": _PIC, "R3": _TXT}, False),
        ({"R1": _TXT, "R2": _TXT, "R3": _TXT, "R4": _PIC}, True),  # 4 案の半数 = 2
        ({"R1": _PIC, "R2": _PIC, "R3": _TXT, "R4": _TXT}, False),
    ],
    ids=["2案で1", "2案で0", "3案で1", "3案で2", "4案で1", "4案で2"],
)
def test_絵のページで絵が主役の案が半数に満たないと指摘する(variants, warned):
    got = candidates.picture_share_warnings({"02": variants}, {"02": "絵/network — 構成"})
    assert bool(got) is warned


def test_絵のページの指摘は件数とページを示す():
    got = candidates.picture_share_warnings({"02": {"R1": _TXT, "R2": _TXT}}, {"02": "絵/自由 — 経路"})
    assert got == ["02: 図表が絵/ のページですが、絵が主役の案が 0 / 2 案です（半数以上＝1 案以上を絵にする）"]


def test_図表が絵でないページは見ない():
    assert candidates.picture_share_warnings({"02": {"R1": _TXT, "R2": _TXT}}, {"02": "表 — 比較"}) == []


def test_絵に表が混ざる案も絵の案に数える():
    mixed = _PIC + '<div class="pp-table"></div>'
    assert candidates.picture_share_warnings({"02": {"R1": mixed, "R2": _TXT}}, {"02": "絵/自由 — x"}) == []


@pytest.mark.parametrize(
    ("html", "visual"),
    [
        ('<div class="pp-text">文だけ</div>', False),
        ('<div class="pp-chart" data-chart="{}"></div>', True),
        ('<div class="pp-picture" data-alt="a"><svg></svg></div>', True),
        (_boxes(8), True),
    ],
)
def test_variant_meta_の_visual_は主役の図表の有無(html, visual):
    assert candidates.variant_meta(html)["visual"] is visual
