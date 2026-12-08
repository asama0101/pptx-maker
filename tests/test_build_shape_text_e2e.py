"""四角の中の文字が 1 つだけなら、PPTX では四角の図形 1 つになる（ブラウザで測って build まで通す）。"""

# ruff: noqa: S101  # pytest の assert
import pytest
from pptx import Presentation
from pptx_maker import build, check, template

from tests._measure import model_of

pytestmark = pytest.mark.slow  # ブラウザ（Chromium）で測る

BAND = (
    '<div class="pp-shape" style="position:absolute;left:64px;top:90px;width:1152px;height:92px;'
    'background:#eeeeee"></div>'
)
LEAD = (
    '<div class="pp-text" data-role="lead" style="position:absolute;left:84px;top:98px;width:1112px;'
    'height:76px;font-size:24px;line-height:1.35">B案の総費用は5年間で最も低い</div>'
)


def _build(inner, pkg, tmp_path):
    tpl = pkg / "assets" / "template" / "standard.potx"
    info = template.analyze(tpl)
    model = model_of(inner)
    out = build.build(model, tpl, info, None, tmp_path / "o.pptx", base_dir=tmp_path)
    shapes = [s for s in Presentation(str(out)).slides[0].shapes if not s.is_placeholder]  # フッター・番号は除く
    return model, info, out, shapes


def test_リード文の帯は図形1つになる(pkg, tmp_path):
    *_, shapes = _build(BAND + LEAD, pkg, tmp_path)
    assert [s.text_frame.text for s in shapes] == ["B案の総費用は5年間で最も低い"]


def test_見出しと本文のカードは今のまま(pkg, tmp_path):
    head = LEAD.replace("top:98px;width:1112px;height:76px", "top:98px;width:1112px;height:30px")
    body = LEAD.replace("top:98px;width:1112px;height:76px", "top:134px;width:1112px;height:40px").replace(
        "最も低い", "本文"
    )
    *_, shapes = _build(BAND + head + body, pkg, tmp_path)
    assert len(shapes) == 3
    assert not shapes[0].text_frame.text


def test_はみ出す文字は別のオブジェクトのまま(pkg, tmp_path):
    wide = LEAD.replace("width:1112px", "width:1180px")
    *_, shapes = _build(BAND + wide, pkg, tmp_path)
    assert len(shapes) == 2


def test_まとめた図形でも_check_pptx_が通る(pkg, tmp_path):
    _, _, out, _ = _build(BAND + LEAD, pkg, tmp_path)
    assert check.errors(check.check_pptx(out)) == []
