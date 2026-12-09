"""設計図（design.md）から基調色・強調色を取る。"""

# ruff: noqa: S101  # pytest の assert
import pytest
from pptx_maker import design_colors


def _work(tmp_path, text):
    (tmp_path / "design.md").write_text(text, encoding="utf-8")
    return tmp_path


def test_reads_accent_and_emphasis_from_design_md(tmp_path):
    work = _work(tmp_path, "## 配色\n- 基調色: #1F3A5F\n- 強調色: #B85A0B, #0B6E99\n")
    p = design_colors.load(work, {})
    assert p.accent == "#1F3A5F"
    assert p.emphasis == "#B85A0B"


def test_old_cfg_color_is_used_when_design_has_no_colors(tmp_path):
    work = _work(tmp_path, "# 設計図\n")
    assert design_colors.load(work, {"color": "#1E6B52"}).accent == "#1E6B52"


def test_invalid_hex_raises(tmp_path):
    work = _work(tmp_path, "- 基調色: navy\n")
    with pytest.raises(ValueError, match="#RRGGBB"):
        design_colors.load(work, {})


def test_template_accent_used_last(tmp_path):
    work = _work(tmp_path, "# 設計図\n")
    assert design_colors.load(work, {}, ("#2A6F97",)).accent == "#2A6F97"


def test_default_navy(tmp_path):
    assert design_colors.load(tmp_path, {}).accent == "#1F3A5F"


def test_エラーに値の出どころが出る(tmp_path):
    with pytest.raises(ValueError, match="強調色"):
        design_colors.load(_work(tmp_path, "- 強調色: red\n"), {})
    with pytest.raises(ValueError, match="template.json"):
        design_colors.load(_work(tmp_path, "# 設計図\n"), {"color": "navy"})


def test_パネルの濃さを設計図から読む(tmp_path):
    work = _work(tmp_path, "- 基調色: #1F5C99\n- パネルの濃さ: 20\n")
    assert design_colors.read_depth(work) == 20
    assert (
        design_colors.load(work, {}).bg_soft != design_colors.load(_work(tmp_path, "- 基調色: #1F5C99\n"), {}).bg_soft
    )


def test_パネルの濃さは濃いほどパネル地が暗い(tmp_path):
    light = design_colors.load(_work(tmp_path, "- 基調色: #1F5C99\n- パネルの濃さ: 6\n"), {}).bg_soft
    deep = design_colors.load(_work(tmp_path, "- 基調色: #1F5C99\n- パネルの濃さ: 26\n"), {}).bg_soft
    assert sum(int(deep[i : i + 2], 16) for i in (1, 3, 5)) < sum(int(light[i : i + 2], 16) for i in (1, 3, 5))


@pytest.mark.parametrize("bad", ["0", "31", "abc", "-5"])
def test_パネルの濃さが範囲外なら止める(tmp_path, bad):
    with pytest.raises(ValueError, match="パネルの濃さ"):
        design_colors.load(_work(tmp_path, f"- パネルの濃さ: {bad}\n"), {})


def test_set_colorsはパネルの濃さを書き換える(tmp_path):
    work = _work(tmp_path, "- 基調色: #1F5C99\n- パネルの濃さ: 12\n")
    design_colors.set_colors(work, "#1F5C99", ["#B85A0B"], 20)
    assert design_colors.read_depth(work) == 20
    design_colors.set_colors(work, "#1F5C99", ["#B85A0B"])  # depth を渡さなければ触らない
    assert design_colors.read_depth(work) == 20
