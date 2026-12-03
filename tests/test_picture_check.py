"""絵（pp-picture）の検査: 絵の中の文字の実寸（20px 未満）と data-alt の抜け。"""

# ruff: noqa: S101  # pytest の assert
import pytest
from pptx_maker import check, paths, template

from tests._measure import model_of

PICTURES = paths.ASSETS / "components" / "pictures"


def _info():
    return template.analyze(paths.ASSETS / "template" / "standard.potx")


def _pic(idx=0, alt="構成図", texts=()):
    box = {"x": 80, "y": 120, "w": 600, "h": 300}
    return {
        "kind": "picture",
        "idx": idx,
        "overlap": False,
        "chrome": False,
        "ph": None,
        "box": box,
        "rect": box,
        "alt": alt,
        "texts": list(texts),
    }


def _violations(el):
    model = [{"index": 1, "layout": "content", "bg": "FFFFFF", "elements": [el]}]
    return check.check_model(model, _info())


def test_絵の中の文字が20px未満なら_pictureText():
    v = [x for x in _violations(_pic(texts=[{"size_px": 18, "text": "凡例"}])) if x["rule"] == "pictureText"]
    assert len(v) == 1
    assert "18px" in v[0]["message"]
    assert "20px" in v[0]["message"]


def test_絵の中の文字が20pxなら出ない():
    assert not [x for x in _violations(_pic(texts=[{"size_px": 20, "text": "凡例"}])) if x["rule"] == "pictureText"]


@pytest.mark.parametrize("alt", ["", "   "])
def test_data_alt_が空か空白なら_pictureAlt(alt):
    assert [x["rule"] for x in _violations(_pic(alt=alt)) if x["rule"] == "pictureAlt"] == ["pictureAlt"]


def test_data_alt_があれば_pictureAlt_は出ない():
    assert not [x for x in _violations(_pic(alt="構成図")) if x["rule"] == "pictureAlt"]


def _svg(body, alt='data-alt="図"'):
    return (
        f'<div class="pp-picture" {alt} style="position:absolute;left:80px;top:120px;width:1280px;height:360px">'
        f'<svg viewBox="0 0 640 180" width="100%" height="100%">{body}</svg></div>'
    )


@pytest.mark.slow
def test_絵の文字の実寸を測る():
    html = _svg('<text x="10" y="40" font-size="12">大</text><text x="10" y="100" font-size="9">小</text>')
    pics = [e for e in model_of(html)[0]["elements"] if e["kind"] == "picture"]
    sizes = {t["text"]: t["size_px"] for t in pics[0]["texts"]}
    assert sizes == {"大": pytest.approx(24, abs=0.5), "小": pytest.approx(18, abs=0.5)}


@pytest.mark.slow
def test_描画されない文字は数えない():
    html = _svg(
        '<defs><text id="d" font-size="9">定義</text></defs>'
        '<text x="10" y="40" font-size="12" display="none">隠れ</text>'
        '<text x="10" y="100" font-size="12">見える</text>'
    )
    pics = [e for e in model_of(html)[0]["elements"] if e["kind"] == "picture"]
    assert [t["text"] for t in pics[0]["texts"]] == ["見える"]


@pytest.mark.slow
@pytest.mark.parametrize("name", ["traffic-flow", "network", "failure", "annotate"])
def test_既存の絵の見本は検査に通る(name):
    html = (PICTURES / f"{name}.html").read_text(encoding="utf-8")
    model = model_of(html)
    bad = [x for x in check.check_model(model, _info()) if x["rule"] in ("pictureText", "pictureAlt")]
    assert bad == []


def _sizes(html):
    pics = [e for e in model_of(html)[0]["elements"] if e["kind"] == "picture"]
    return {t["text"]: t["size_px"] for t in pics[0]["texts"]}


@pytest.mark.slow
def test_tspan_の小さい文字は_tspan_の実寸で測る():
    html = _svg('<text x="10" y="40" font-size="24">大<tspan font-size="6">小</tspan></text>')
    sizes = _sizes(html)
    assert sizes["小"] == pytest.approx(12, abs=0.5)  # 2 倍に拡大された絵の 6px


@pytest.mark.slow
def test_縦横の倍率が違う絵は縦の実寸で測る():
    html = (
        '<div class="pp-picture" data-alt="図" style="position:absolute;left:80px;top:120px;width:800px;height:100px">'
        '<svg viewBox="0 0 400 100" width="100%" height="100%" preserveAspectRatio="none">'
        '<text x="10" y="40" font-size="15">字</text></svg></div>'
    )
    assert _sizes(html)["字"] == pytest.approx(15, abs=0.5)  # 横 2 倍・縦 1 倍
