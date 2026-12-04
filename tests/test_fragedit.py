# ruff: noqa: S101  # pytest の assert
"""断片の pp-* 要素の番号づけ・検査・書き換え（fragedit）のテスト。"""

import pytest
from pptx_maker.fragedit import apply, parts, validate

FRAG = """<section class="slide" data-layout="body" data-type="body">
  <div class="pp-text" data-role="title" data-chrome style="left:96px;top:40px;width:1088px;height:48px">題</div>
  <div class="pp-text" data-role="body" style="left:96px;top:140px;width:500px;height:100px">本文 A<br>本文 B</div>
  <div class="pp-shape" style="left:640px;top:140px;width:300px;height:100px"><div class="pp-text" style="left:10px;top:10px;width:100px;height:30px">入れ子</div></div>
  <div class="pp-line" style="left:96px;top:300px;width:400px;height:0"></div>
  <div class="pp-text" data-ph="title" style="height:120px">表紙の題</div>
</section>"""  # noqa: E501


def test_parts_文書順に番号を振る():
    ps = parts(FRAG)
    assert [p.kind for p in ps] == ["text", "text", "shape", "text", "line", "text"]
    assert [p.index for p in ps] == [0, 1, 2, 3, 4, 5]
    assert [p.nested for p in ps] == [False, False, False, True, False, False]
    assert [p.fixed for p in ps] == [True, False, False, False, False, True]
    assert len(ps[1].texts) == 2
    assert len(ps[2].texts) == 0
    assert len(ps[3].texts) == 1
    assert [FRAG[a:b] for a, b in ps[1].texts] == ["本文 A", "本文 B"]


GONE = "位置・大きさの編集は廃止しました。文言だけを渡してください"


@pytest.mark.parametrize(
    ("index", "item"),
    [
        (1, {"left": 100}),
        (1, {"width": 1}),
        (1, {"top": 1, "text": ["a", "b"]}),
        (0, {"left": 1}),  # 固定部分でも、固定のエラーではなく廃止のエラー
        (4, {"height": 0}),
    ],
)
def test_位置と大きさは廃止のエラーで断る(index, item):
    errs = validate(FRAG, {index: item})
    assert errs == [f"要素 {index}: {GONE}"]
    with pytest.raises(ValueError, match="廃止しました"):
        apply(FRAG, {index: item})


def test_apply_文言を書き換えエスケープする():
    got = apply(FRAG, {1: {"text": ["A & <B> </script>", "本文 B"]}})
    assert "A &amp; &lt;B&gt; &lt;/script&gt;<br>本文 B" in got
    assert got == FRAG.replace("本文 A<br>", "A &amp; &lt;B&gt; &lt;/script&gt;<br>")


def test_apply_実体参照をまたいだ文言は_1_つのテキストとして置き換える():
    html = '<div class="pp-text" style="left:1px">a &amp; b<br>c</div>'
    ps = parts(html)
    assert [html[a:b] for a, b in ps[0].texts] == ["a &amp; b", "c"]
    assert apply(html, {0: {"text": ["x", "y"]}}) == '<div class="pp-text" style="left:1px">x<br>y</div>'


@pytest.mark.parametrize(
    ("html", "items", "index"),
    [
        (FRAG, {99: {"text": ["x"]}}, 99),
        (FRAG, {2: {"text": ["x"]}}, 2),
        (FRAG, {1: {"text": ["x"]}}, 1),
        (FRAG, {1: {"text": ["x", 2]}}, 1),
        (FRAG, {1: {"color": 1}}, 1),
    ],
)
def test_validate_直せないものを断る(html, items, index):
    errs = validate(html, items)
    assert errs
    assert all(e.startswith(f"要素 {index}:") for e in errs)
    with pytest.raises(ValueError, match=f"要素 {index}:"):
        apply(html, items)


def test_validate_題の文言は直せる():
    assert validate(FRAG, {0: {"text": ["新しい題"]}}) == []
    assert validate(FRAG, {5: {"text": ["新"]}}) == []
    assert validate(FRAG, {}) == []


def test_改行コードと_BOM_を保つ():
    crlf = FRAG.replace("\n", "\r\n")
    got = apply(crlf, {1: {"text": ["X", "本文 B"]}})
    assert got == crlf.replace("本文 A", "X")
    bom = "\ufeff" + crlf
    got = apply(bom, {1: {"text": ["X", "Y"]}})
    assert got == bom.replace("本文 A<br>本文 B", "X<br>Y")


def test_開始タグの属性に大なりや単一引用符や大文字の_STYLE_があっても番号がずれない():
    html = '<div class="pp-text" data-note="a>b" STYLE=\'left:1px;top:2px;width:3px;height:4px\'>x</div>'
    assert len(parts(html)) == 1
    assert apply(html, {0: {"text": ["y"]}}) == html.replace(">x<", ">y<")


def test_parts_nbsp_だけの断片は空白として数えない_JS_の_trim_と同じ():
    html = '<div class="pp-text"><span>120</span>&nbsp;<span>億円</span></div>'
    (part,) = parts(html)
    assert len(part.texts) == 2  # ブラウザは NBSP を trim で落とすので、ページは 2 件で送る
