# ruff: noqa: S101  # pytest の assert
"""relocate: 元データ（.pptx-maker-source/<名>）を、保存先（template.json の out_dir）の下へ移す。"""

import json
import shutil
from pathlib import Path

import pytest
from pptx_maker import cli, initdir, lifecycle, paths


@pytest.fixture
def work(tmp_path) -> Path:
    base = tmp_path / "out" / ".pptx-maker-source" / "deck"
    initdir.init(base)
    work = paths.resolve_work(base)
    (work / "slides").mkdir(exist_ok=True)
    (work / "slides" / "01-R1.html").write_text("<section>案</section>", encoding="utf-8")
    (work / "choices").mkdir()
    (work / "choices" / "01.json").write_text('{"pick": "R1"}', encoding="utf-8")
    (work / "rule-review.json").write_text('{"reviews": []}', encoding="utf-8")
    return work


@pytest.fixture
def dest(tmp_path) -> Path:
    d = tmp_path / "saved"
    d.mkdir()
    return d


def _set_out_dir(work: Path, dest: Path) -> None:
    paths.write_cfg(work, {**paths.read_cfg(work), "out_dir": str(dest.resolve())})


def _relocate(work, capsys, cmd="relocate"):
    capsys.readouterr()
    rc = cli.main([cmd, str(work)])
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def _tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_保存先の下へ元データを移し_元を消す(work, dest, capsys):
    before = _tree(work)
    _set_out_dir(work, dest)
    before["template.json"] = (work / "template.json").read_bytes()  # out_dir を足したあとの中身
    rc, out, _ = _relocate(work, capsys)
    assert rc == 0
    moved = dest.resolve() / ".pptx-maker-source" / "deck"
    assert json.loads(out) == {"moved": True, "work": str(moved)}
    assert _tree(moved) == before  # 全部そのまま
    assert not work.exists()
    assert not work.parent.exists()  # 空になった .pptx-maker-source も消える
    assert work.parent.parent.exists()  # 元の出力先そのものは消さない


def test_同じ_pptx_maker_source_にほかの成果物があれば_その親は残す(work, dest, capsys):
    other = work.parent / "other"
    other.mkdir()
    (other / "template.json").write_text("{}", encoding="utf-8")
    _set_out_dir(work, dest)
    assert _relocate(work, capsys)[0] == 0
    assert other.is_dir()
    assert not work.exists()


def test_保存先がなければ何もしない(work, capsys):
    before = _tree(work)
    rc, out, _ = _relocate(work, capsys)
    assert rc == 0
    assert json.loads(out) == {"moved": False}
    assert _tree(work) == before


def test_保存先が今の出力先と同じなら何もしない(work, capsys):
    _set_out_dir(work, paths.deck_dir(work))
    before = _tree(work)
    rc, out, _ = _relocate(work, capsys)
    assert rc == 0
    assert json.loads(out) == {"moved": False}
    assert _tree(work) == before


def test_移し先があれば終了コード4で止まり_どちらも変えない(work, dest, capsys):
    _set_out_dir(work, dest)
    existing = dest / ".pptx-maker-source" / "deck"
    existing.mkdir(parents=True)
    (existing / "old.txt").write_text("古い", encoding="utf-8")
    before = _tree(work)
    rc, _, err = _relocate(work, capsys)
    assert rc == 4
    assert "relocate-overwrite" in err
    assert _tree(work) == before
    assert _tree(existing) == {"old.txt": "古い".encode()}


def test_relocate_overwrite_は移し先を置き換える(work, dest, capsys):
    _set_out_dir(work, dest)
    existing = dest / ".pptx-maker-source" / "deck"
    existing.mkdir(parents=True)
    (existing / "old.txt").write_text("古い", encoding="utf-8")
    rc, out, _ = _relocate(work, capsys, cmd="relocate-overwrite")
    assert rc == 0
    moved = Path(json.loads(out)["work"])
    assert not (moved / "old.txt").exists()  # 古い中身は残らない
    assert (moved / "slides" / "01-R1.html").is_file()
    assert not work.exists()


def test_コピーの途中で失敗したら元を残し_半端な移し先も残さない(work, dest, capsys, monkeypatch):
    _set_out_dir(work, dest)
    before = _tree(work)
    real = shutil.copytree

    def fail_midway(src, dst, *a, **k):
        real(src, dst, *a, **k)  # コピーはできたが、そのあとで OS が失敗する状況
        raise OSError("ディスクがいっぱいです")

    monkeypatch.setattr(lifecycle.shutil, "copytree", fail_midway)
    rc, _, err = _relocate(work, capsys)
    assert rc == 1
    assert "ディスクがいっぱいです" in err
    assert "元データは元の場所に残っています" in err
    assert _tree(work) == before
    assert not (dest / ".pptx-maker-source").exists()  # 半端な移し先も、一時の置き場も、作った親も残らない


def test_元を消せなくても移し先は完成していて_注意を出す(work, dest, capsys, monkeypatch):
    _set_out_dir(work, dest)
    real = shutil.rmtree

    def locked(path, *a, **k):
        if Path(path) == work:
            raise OSError("使用中です")
        real(path, *a, **k)

    monkeypatch.setattr(lifecycle.shutil, "rmtree", locked)
    rc, out, _ = _relocate(work, capsys)
    assert rc == 0
    result = json.loads(out)
    assert result["moved"] is True
    assert "使用中です" in result["note"]
    assert (Path(result["work"]) / "slides" / "01-R1.html").is_file()


def test_移したあとの作業フォルダは_pptx_のパスでも解決できる(work, dest, capsys):
    _set_out_dir(work, dest)
    assert _relocate(work, capsys)[0] == 0
    resolved = paths.resolve_work(dest / "deck.pptx")
    assert resolved == dest.resolve() / ".pptx-maker-source" / "deck"
    assert paths.read_cfg(resolved)["out_dir"] == str(dest.resolve())
