"""四角（pp-shape）の中に文字（pp-text）が 1 つだけなら、四角の図形に文字を入れる。ブラウザなしで動く。"""

# ruff: noqa: S101  # pytest の assert
import pytest
from pptx import Presentation
from pptx.enum.text import MSO_ANCHOR
from pptx_maker import build
from pptx_maker.pptxutil import emu


def _shape(x, y, w, h, **kw):
    el = {"kind": "shape", "shape": "rect", "rect": {"x": x, "y": y, "w": w, "h": h}, "overlap": False}
    el.update(kw)
    return el


def _text(x, y, w, h, **kw):
    box = {"x": x, "y": y, "w": w, "h": h}
    el = {
        "kind": "text",
        "rect": dict(box),
        "box": dict(box),
        "lbox": dict(box),
        "lead": 0,
        "paras": [
            {
                "align": "left",
                "lh": 1.3,
                "bullet": False,
                "lines": 1,
                "runs": [{"text": "文", "size_px": 20, "bold": False, "italic": False, "color": "000000"}],
            }
        ],
        "overflow": False,
        "ph": None,
        "role": None,
        "overlap": False,
        "chrome": False,
    }
    el.update(kw)
    return el


def test_四角と文字が1つずつなら組になる():
    assert build.pair_shape_text([_shape(0, 0, 400, 100), _text(20, 10, 360, 80)]) == {0: 1}


def test_四角の上に文字が2つなら組にしない():
    els = [_shape(0, 0, 400, 100), _text(20, 10, 360, 30), _text(20, 50, 360, 30)]
    assert build.pair_shape_text(els) == {}


def test_四角に別の要素が重なれば組にしない():
    chart = {"kind": "chart", "rect": {"x": 300, "y": 50, "w": 300, "h": 300}}
    els = [_shape(0, 0, 400, 100), _text(20, 10, 200, 80), chart]
    assert build.pair_shape_text(els) == {}


def test_四角からはみ出す文字は組にしない():
    assert build.pair_shape_text([_shape(0, 0, 400, 100), _text(20, 10, 390, 80)]) == {}


@pytest.mark.parametrize(
    ("shape_kw", "text_kw"),
    [
        ({"shape": "ellipse"}, {}),
        ({"overlap": True}, {}),
        ({}, {"ph": "title"}),
        ({}, {"role": "title"}),
        ({}, {"overflow": True}),
        ({}, {"paras": []}),
        ({}, {"chrome": True}),
    ],
    ids=["楕円", "data-overlap の四角", "題の枠", "題の役割", "はみ出す文字", "空の文字", "固定部分の文字"],
)
def test_対象外は組にしない(shape_kw, text_kw):
    els = [_shape(0, 0, 400, 100, **shape_kw), _text(20, 10, 360, 80, **text_kw)]
    assert build.pair_shape_text(els) == {}


def test_skip_した要素は組にも重なりの判定にも使わない():
    chart = {"kind": "chart", "rect": {"x": 300, "y": 50, "w": 300, "h": 300}}
    els = [_shape(0, 0, 400, 100), _text(20, 10, 200, 80), chart]
    assert build.pair_shape_text(els, skip=frozenset({2})) == {0: 1}


def _lines(el, n):
    el["paras"][0]["lines"] = n
    return el


def test_1行の文字は上下中央で_余白が四角との差になる():
    sh = _shape(64, 90, 1152, 92)
    tx = _text(84, 98, 1112, 76, lbox={"x": 84, "y": 110, "w": 1112, "h": 34})
    insets, anchor, single = build.shape_text_insets(sh, tx)
    assert insets == {"l": 20, "t": 20, "r": 18, "b": 38}  # 右は折り返しの誤差の 2px 分だけ小さくする
    assert anchor == MSO_ANCHOR.MIDDLE
    assert single is True


def test_複数行の文字は上寄せで_lead_ぶん上へずらす():
    sh = _shape(64, 90, 1152, 92)
    tx = _lines(_text(84, 98, 1112, 76, lbox={"x": 84, "y": 110, "w": 1112, "h": 60}, lead=4), 2)
    insets, anchor, single = build.shape_text_insets(sh, tx)
    assert insets["t"] == 16
    assert insets["b"] == 16
    assert anchor == MSO_ANCHOR.TOP
    assert single is False


def test_余白が負になれば_None():
    sh = _shape(64, 90, 1152, 92)
    tx = _text(84, 98, 1112, 76, lbox={"x": 50, "y": 110, "w": 1112, "h": 34})
    assert build.shape_text_insets(sh, tx) is None


def test_add_shape_は文字を図形の文字枠に入れる():
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    sh = _shape(64, 90, 1152, 92, shape="rect", radius_px=0, fill=None, line=None)
    tx = _text(84, 98, 1112, 76, lbox={"x": 84, "y": 110, "w": 1112, "h": 34})
    build.add_shape(slide, sh, tx)
    assert len(slide.shapes) == 1
    tf = slide.shapes[0].text_frame
    assert tf.text == "文"
    assert tf.margin_left == emu(20)
    assert tf.margin_top == emu(20)
    assert tf.vertical_anchor == MSO_ANCHOR.MIDDLE
