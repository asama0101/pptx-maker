# ruff: noqa: S101  # pytest の assert
"""案の選択ページで保存先を指定する: 渡す JSON の `outdir` を、choices-import が検査して template.json に書く。"""

import json
from pathlib import Path

import pytest
from pptx_maker import choices, cli, paths

from tests._flow import copied
from tests.test_review_page_color import _work

PAGES = {"02": {"pick": "R1", "status": "saved", "comment": ""}}


def _import(work: Path, tmp_path: Path, **over) -> Path:
    f = tmp_path / "paste.txt"
    f.write_text(copied(work, over.pop("pages", PAGES), **over), encoding="utf-8")
    return f


def _run(work, f, capsys):
    capsys.readouterr()
    code = cli.entry(["choices-import", str(work), "--file", str(f)])
    cap = capsys.readouterr()
    return code, cap.out, cap.err


def test_outdir_は検査に通れば_template_json_の_out_dir_に書かれ_出力にも出る(tmp_path, capsys):
    work = _work(tmp_path)
    dest = tmp_path / "elsewhere"
    dest.mkdir()
    code, out, _ = _run(work, _import(work, tmp_path, outdir=str(dest)), capsys)
    assert code == 0
    assert json.loads(out)["outdir"] == str(dest.resolve())
    assert paths.read_cfg(work)["out_dir"] == str(dest.resolve())
    assert choices.load(work)["02"]["pick"] == "R1"  # 選択も書かれる


def test_outdir_がなければ_template_json_も出力も変わらない(tmp_path, capsys):
    work = _work(tmp_path)
    before = (work / "template.json").read_text(encoding="utf-8")
    code, out, _ = _run(work, _import(work, tmp_path), capsys)
    assert code == 0
    assert json.loads(out) == {"comments": []}
    assert (work / "template.json").read_text(encoding="utf-8") == before
    assert "out_dir" not in paths.read_cfg(work)


def test_outdir_を足しても_base_と_check_は変わらず取り込める(tmp_path, capsys):
    work = _work(tmp_path)
    dest = tmp_path / "elsewhere"
    dest.mkdir()
    f = _import(work, tmp_path, outdir=str(dest))
    data = json.loads(f.read_text(encoding="utf-8"))
    assert data["base"] == choices.stamp(work)
    assert data["check"] == choices.checksum(data["pages"])  # outdir は pages に入らない
    assert _run(work, f, capsys)[0] == 0


@pytest.mark.parametrize(
    ("kind", "reason"),
    [
        ("unc", "UNC"),
        ("relative", "絶対パス"),
        ("missing", "存在しません"),
        ("plugin", "プラグイン"),
        ("number", "文字列"),
    ],
)
def test_不正な_outdir_は終了コード_2_で理由を出し何も書かない(tmp_path, capsys, kind, reason):
    work = _work(tmp_path)
    bad = {
        "unc": r"\\nas\share\out",
        "relative": r"out\deck",
        "missing": str(tmp_path / "nothing"),
        "plugin": str(paths.SKILL_DIR),
        "number": 5,
    }[kind]
    before = (work / "template.json").read_text(encoding="utf-8")
    code, _, err = _run(work, _import(work, tmp_path, outdir=bad), capsys)
    assert code == 2
    assert reason in err
    assert not (work / "choices").exists()  # 選択も書かない（全部か、何もしないか）
    assert (work / "template.json").read_text(encoding="utf-8") == before


def test_選択が不正なら_outdir_も書かない(tmp_path, capsys):
    work = _work(tmp_path)
    dest = tmp_path / "elsewhere"
    dest.mkdir()
    before = (work / "template.json").read_text(encoding="utf-8")
    bad_pages = {"02": {"pick": "R9", "status": "saved", "comment": ""}}  # 存在しない案
    code, _, err = _run(work, _import(work, tmp_path, pages=bad_pages, outdir=str(dest)), capsys)
    assert code == 2
    assert "R9" in err
    assert (work / "template.json").read_text(encoding="utf-8") == before


def test_outdir_を二度取り込むと後のものが残る(tmp_path, capsys):
    work = _work(tmp_path)
    first, second = tmp_path / "a", tmp_path / "b"
    first.mkdir()
    second.mkdir()
    assert _run(work, _import(work, tmp_path, outdir=str(first)), capsys)[0] == 0
    assert paths.read_cfg(work)["out_dir"] == str(first.resolve())
    assert _run(work, _import(work, tmp_path, outdir=str(second)), capsys)[0] == 0
    assert paths.read_cfg(work)["out_dir"] == str(second.resolve())
