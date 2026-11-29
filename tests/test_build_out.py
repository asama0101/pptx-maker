"""build の出力先（--out・上書きの確認・書き込めない出力先）。

測定・検査・PPTX の書き出しは実物を通す（ブラウザを使う分は slow）。
「測定の前に止まる」ことは、Playwright を読み込めなくして（no_browser）、測定まで進めば別の失敗になる形で確かめる。
"""

# ruff: noqa: S101  # pytest の assert
import json
import shutil
import stat
import sys
import tempfile
from pathlib import Path

import pytest
from pptx import Presentation
from pptx_maker import cli, paths

from tests._flow import finalize_all, write_slide

PKG = Path(__file__).resolve().parent.parent / "plugins" / "pptx-maker"


@pytest.fixture(scope="module")
def pristine_deck(tmp_path_factory) -> Path:
    """init → 選択結果 → finalize まで進めた成果物（final.html つき）。
    どのテストも変更しない（コピーして使う）。"""
    base = tmp_path_factory.mktemp("pristine") / "out" / ".pptx-maker-source" / "deck"
    assert cli.main(["init", str(base)]) == 0
    work = paths.resolve_work(base)
    cover = (PKG / "assets" / "components" / "layouts" / "cover.html").read_text(encoding="utf-8")
    write_slide(work / "slides", "01", cover)
    assert finalize_all(work, choices_dir=base.parent.parent / "choices-src") == 0
    assert (work / "final.html").is_file()
    return base


@pytest.fixture
def work(pristine_deck, tmp_path) -> Path:
    """final.html まで進んだ成果物（作業フォルダ）。テストごとのコピー。"""
    base = tmp_path / "out" / ".pptx-maker-source" / "deck"
    shutil.copytree(pristine_deck, base)
    return paths.resolve_work(base)


@pytest.fixture
def temp_root(tmp_path, monkeypatch):
    """確認用の画像の置き場（OS の一時フォルダ）を tmp_path の下に向ける。"""
    root = tmp_path / "os-temp"
    root.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(root))
    return root


@pytest.fixture
def no_browser(monkeypatch):
    """Playwright を読み込めなくする。測定（ブラウザの起動）まで進んだら ModuleNotFoundError で落ちる。"""
    monkeypatch.setitem(sys.modules, "playwright", None)
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)


def build(work, out, capsys, overwrite=False):
    """cmd_build を実物のまま呼ぶ。(終了コード, stdout, stderr)。"""
    argv = ["build-overwrite" if overwrite else "build", str(work), "--out", str(out)]
    capsys.readouterr()
    rc = cli.main(argv)
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def _slide_count(pptx: Path) -> int:
    return len(Presentation(str(pptx)).slides)


# ---- --out の上書き ----


def test_既存の出力先は上書きなしで終了コード4で止まり中身を変えない(work, tmp_path, temp_root, no_browser, capsys):
    out = tmp_path / "other.pptx"
    out.write_bytes(b"old")
    rc, stdout, err = build(work, out, capsys)
    assert rc == 4
    assert "build-overwrite" in err
    assert out.read_bytes() == b"old"
    assert stdout == ""  # 測定・書き出しまで進んでいない（進めば結果の JSON が出る）


@pytest.mark.slow
def test_build_overwrite_なら既存の出力先を新しい_pptx_で上書きする(work, tmp_path, temp_root, capsys):
    out = tmp_path / "other.pptx"
    out.write_bytes(b"old")
    rc, stdout, _ = build(work, out, capsys, overwrite=True)
    assert rc == 0
    assert json.loads(stdout)["pptx"] == str(out)
    assert _slide_count(out) == 1


@pytest.mark.slow
def test_出力先が無ければ親フォルダを作って_pptx_を出す(work, tmp_path, temp_root, capsys):
    out = tmp_path / "sub" / "new.pptx"
    rc, _, _ = build(work, out, capsys)
    assert rc == 0
    assert _slide_count(out) == 1


@pytest.mark.slow
def test_できた_pptx_の検査に落ちたら_build_overwrite_でも前の出力先を壊さず残骸も残さない(
    work, tmp_path, temp_root, monkeypatch, capsys
):
    from pptx_maker import check

    out = tmp_path / "other.pptx"
    out.write_bytes(b"old")
    bad = {"rule": "pptxBounds", "slide": 1, "message": "はみ出し", "severity": "error"}
    monkeypatch.setattr(check, "check_pptx", lambda path: [bad])
    rc, stdout, _ = build(work, out, capsys, overwrite=True)
    assert rc == 1
    res = json.loads(stdout)
    assert res["ok"] is False
    assert res["pptx"] is None
    assert bad in res["violations"]
    assert out.read_bytes() == b"old"
    assert sorted(p.name for p in tmp_path.iterdir() if p.is_file()) == ["other.pptx"]


@pytest.mark.slow
def test_できた_pptx_の検査に落ちたら_overwrite_なしでも_pptx_を残さず再実行できる(
    work, tmp_path, temp_root, monkeypatch, capsys
):
    from pptx_maker import check

    out = tmp_path / "new.pptx"
    bad = {"rule": "pptxBounds", "slide": 1, "message": "はみ出し", "severity": "error"}
    with monkeypatch.context() as m:
        m.setattr(check, "check_pptx", lambda path: [bad])
        assert build(work, out, capsys)[0] == 1
    assert not out.exists()
    assert build(work, out, capsys)[0] == 0  # 終了コード 4 にならず、直して再実行できる
    assert _slide_count(out) == 1


# ---- 既定と同じパスを --out に渡す ----


def test_既定と同じパスの_out_が既存なら_overwrite_なしで終了コード4で止まり中身を変えない(
    work, temp_root, no_browser, capsys
):
    out = paths.deck_dir(work) / "deck.pptx"
    out.write_bytes(b"original")
    rc, stdout, err = build(work, out, capsys)
    assert rc == 4
    assert "build-overwrite" in err
    assert "--out" in err
    assert out.read_bytes() == b"original"
    assert stdout == ""


@pytest.mark.slow
def test_既定と同じパスの_out_が既存でも_build_overwrite_なら上書きされる(work, temp_root, capsys):
    out = paths.deck_dir(work) / "deck.pptx"
    out.write_bytes(b"original")
    rc, _, _ = build(work, out, capsys, overwrite=True)
    assert rc == 0
    assert _slide_count(out) == 1


@pytest.mark.slow
def test_初回のビルドは_pptx_が無ければ止まらず出力する(work, temp_root, capsys):
    out = paths.deck_dir(work) / "deck.pptx"
    assert not out.exists()
    rc, _, _ = build(work, out, capsys)
    assert rc == 0
    assert _slide_count(out) == 1


# ---- 保存先（template.json の out_dir） ----


def _set_out_dir(work, dest):
    paths.write_cfg(work, {**paths.read_cfg(work), "out_dir": str(dest)})


def _build_default(work, capsys, *extra):
    """--out を付けずに build を呼ぶ。(終了コード, stdout, stderr)。"""
    capsys.readouterr()
    rc = cli.main(["build", str(work), *extra])
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def test_out_dir_があると既定の_pptx_の置き場がそこになる(work, tmp_path, temp_root, no_browser, capsys):
    dest = tmp_path / "elsewhere"
    dest.mkdir()
    (dest / "deck.pptx").write_bytes(b"old")  # 既定の置き場にある PPTX は、上書きなしでは止まる
    _set_out_dir(work, dest)
    rc, stdout, err = _build_default(work, capsys)
    assert rc == 4
    assert str(dest / "deck.pptx") in err
    assert stdout == ""


def test_out_dir_がなければ既定の置き場は今までどおり出力先の直下(work, temp_root, no_browser, capsys):
    (paths.deck_dir(work) / "deck.pptx").write_bytes(b"old")
    rc, _, err = _build_default(work, capsys)
    assert rc == 4
    assert str(paths.deck_dir(work) / "deck.pptx") in err


@pytest.mark.slow
def test_out_dir_があるとき_pptx_は保存先に出て_元の出力先には出ない(work, tmp_path, temp_root, capsys):
    dest = tmp_path / "elsewhere"
    dest.mkdir()
    _set_out_dir(work, dest)
    rc, stdout, _ = _build_default(work, capsys)
    assert rc == 0
    assert json.loads(stdout)["pptx"] == str(dest / "deck.pptx")
    assert _slide_count(dest / "deck.pptx") == 1
    assert not (paths.deck_dir(work) / "deck.pptx").exists()


@pytest.mark.slow
def test_out_dir_があっても_out_を付ければ_out_が優先する(work, tmp_path, temp_root, capsys):
    dest = tmp_path / "elsewhere"
    dest.mkdir()
    _set_out_dir(work, dest)
    explicit = tmp_path / "explicit.pptx"
    rc, stdout, _ = _build_default(work, capsys, "--out", str(explicit))
    assert rc == 0
    assert json.loads(stdout)["pptx"] == str(explicit)
    assert not (dest / "deck.pptx").exists()


# ---- 書き込めない出力先 ----


def test_書き込めない出力先は測定の前に終了コード2で止まり中身を変えない(work, tmp_path, temp_root, no_browser, capsys):
    out = tmp_path / "locked.pptx"
    out.write_bytes(b"old")
    out.chmod(stat.S_IREAD)  # 読み取り専用（PowerPoint で開いている状態の代わり）
    try:
        rc, stdout, err = build(work, out, capsys, overwrite=True)
    finally:
        out.chmod(stat.S_IWRITE | stat.S_IREAD)
    assert rc == 2
    assert "PowerPoint" in err
    assert stdout == ""
    assert out.read_bytes() == b"old"


def test_書き込み確認は既存の出力先の中身を変えない(tmp_path):
    out = tmp_path / "keep.pptx"
    out.write_bytes(b"old")
    assert cli._check_writable(out) is None
    assert out.read_bytes() == b"old"


def test_書き込み確認は無い出力先を作らず親フォルダだけ用意する(tmp_path):
    out = tmp_path / "sub" / "x.pptx"
    assert cli._check_writable(out) is None
    assert not out.exists()
    assert out.parent.is_dir()
    assert list(out.parent.iterdir()) == []  # 確認用の一時ファイルも残さない


def test_保存に失敗しても前のPPTXを壊さない(tmp_path, monkeypatch):
    from pptx.presentation import Presentation as Prs
    from pptx_maker import build, paths, template, theme

    std = paths.ASSETS / "template" / "standard.potx"
    out = tmp_path / "deck.pptx"
    out.write_bytes(b"previous")

    def broken_save(self, file):
        Path(file).write_bytes(b"half")
        raise OSError("disk full")

    monkeypatch.setattr(Prs, "save", broken_save)
    with pytest.raises(OSError, match="disk full"):
        build.build([], std, template.analyze(std), theme.derive("#1F3A5F"), out, base_dir=tmp_path)
    assert out.read_bytes() == b"previous"
    assert list(tmp_path.glob("*.tmp")) == []
