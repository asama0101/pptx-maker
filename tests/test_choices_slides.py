# ruff: noqa: S101  # pytest の assert
"""slides-apply コマンドと、choices-import の slides（並べ替え・削除を選択の取り込みと同時に行う）。"""

import json
from pathlib import Path

import pytest
from pptx_maker import candidates, choices, cli, initdir, paths, reslide

from tests._flow import copied, write_slide
from tests.test_reslide import DESIGN, PIC, SCRIPT, _frag, _snapshot

OPS = {"order": ["01", "04", "02", "05"], "delete": ["03"]}


@pytest.fixture
def work(tmp_path) -> Path:
    base = tmp_path / "out" / ".pptx-maker-source" / "deck"
    initdir.init(base)
    w = paths.resolve_work(base)
    for nn in ("01", "02", "03", "04", "05"):
        body = _frag(f"ページ{nn}") + (PIC if nn == "03" else "")
        write_slide(w / "slides", nn, body, body + " ")
    (w / "script.md").write_text(SCRIPT, encoding="utf-8")
    (w / "design.md").write_text(DESIGN, encoding="utf-8")
    return w


def _paste(work: Path, tmp_path: Path, pages: dict, **over) -> list[str]:
    f = tmp_path / "paste.json"
    f.write_text(copied(work, pages, **over), encoding="utf-8")
    return ["choices-import", str(work), "--file", str(f)]


def _saved(pick: str = "R1", comment: str = "") -> dict:
    return {"pick": pick, "status": "saved", "comment": comment}


def _ops_file(tmp_path: Path, ops) -> Path:
    f = tmp_path / "ops.json"
    f.write_text(json.dumps(ops), encoding="utf-8")
    return f


def test_slides_apply_は_ops_を適用して_JSON_を出す(work, tmp_path, capsys):
    code = cli.main(["slides-apply", str(work), "--file", str(_ops_file(tmp_path, OPS))])
    out = json.loads(capsys.readouterr().out)
    assert code == 0
    assert out["deleted"] == ["03"]
    assert {"from": "04", "to": "02"} in out["renamed"]
    assert Path(out["undo"]).is_dir()
    candidates.collect(work)


def test_slides_apply_検査に通らなければ終了コード_2_で何も書かない(work, tmp_path, capsys):
    before = _snapshot(work)
    bad = {"order": ["02", "01", "03", "04", "05"], "delete": []}
    code = cli.main(["slides-apply", str(work), "--file", str(_ops_file(tmp_path, bad))])
    assert code == 2
    assert capsys.readouterr().err.startswith("エラー")
    assert _snapshot(work) == before
    assert not (work / ".undo").exists()


def test_slides_apply_ops_のファイルが読めなければ終了コード_2(work, tmp_path, capsys):
    f = tmp_path / "ops.json"
    f.write_text("{壊れた", encoding="utf-8")
    assert cli.main(["slides-apply", str(work), "--file", str(f)]) == 2
    assert "エラー" in capsys.readouterr().err
    assert cli.main(["slides-apply", str(work), "--file", str(tmp_path / "none.json")]) == 2


def test_slides_つきの_check_は_pages_と_slides_が対象(work, tmp_path, capsys):
    pages = {"02": _saved()}
    # pages だけの check（slides を足しただけの貼り付け）は、途中で変わったものとして断る
    f = tmp_path / "p2.json"
    data = json.loads(copied(work, pages))
    data["slides"] = OPS
    f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert cli.main(["choices-import", str(work), "--file", str(f)]) == 2
    assert "途中で変わって" in capsys.readouterr().err
    assert not (work / ".undo").exists()
    assert cli.main(_paste(work, tmp_path, pages, slides=OPS)) == 0


def test_slides_がなければ_check_は今までどおり(work, tmp_path, capsys):
    assert cli.main(_paste(work, tmp_path, {"02": _saved()})) == 0
    assert "slides" not in json.loads(capsys.readouterr().out)


def test_choices_import_は選択を書いてから並べ替える(work, tmp_path, capsys):
    pages = {"02": _saved("R2", "あとで見る")}
    assert cli.main(_paste(work, tmp_path, pages, slides=OPS)) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["slides"]["deleted"] == ["03"]
    assert out["comments"]  # コメントがあるページが報告される
    saved = json.loads((work / "choices" / "03.json").read_text(encoding="utf-8"))  # 前の 02 → 新しい 03
    assert saved["pick"] == "R2"
    assert saved["comment"] == "あとで見る"
    assert (
        not (work / "choices" / "02.json").exists()
        or json.loads((work / "choices" / "02.json").read_text(encoding="utf-8"))["pick"] != "R2"
    )


def test_choices_import_並べ替えが失敗したら選択も断片も元に戻る(work, tmp_path, monkeypatch, capsys):
    before = _snapshot(work)

    def boom(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr(reslide, "_rebuild_slides", boom)
    assert cli.main(_paste(work, tmp_path, {"02": _saved("R2")}, slides=OPS)) == 2
    assert "disk full" in capsys.readouterr().err
    assert _snapshot(work) == before
    assert not list(work.rglob("*.new"))
    assert not list(work.rglob("*.reslide"))


def test_choices_import_slides_が検査に通らなければ選択も書かない(work, tmp_path, capsys):
    before = _snapshot(work)
    bad = {"order": ["01", "02", "05"], "delete": []}  # 03・04 の書き忘れ
    assert cli.main(_paste(work, tmp_path, {"02": _saved("R2")}, slides=bad)) == 2
    assert "エラー" in capsys.readouterr().err
    assert _snapshot(work) == before
    assert not (work / ".undo").exists()


def test_choices_import_slides_が配列などなら断る(work, tmp_path, capsys):
    assert cli.main(_paste(work, tmp_path, {"02": _saved()}, slides=["01"])) == 2
    assert "エラー" in capsys.readouterr().err


def test_choices_import_承認と並べ替えを同時に取り込める(work, tmp_path, capsys):
    page = {"pick": "R1", "status": "approved", "comment": ""}
    assert cli.main(_paste(work, tmp_path, {"04": page}, slides=OPS)) == 0
    capsys.readouterr()
    new = candidates.collect(work)
    saved = json.loads((work / "choices" / "02.json").read_text(encoding="utf-8"))  # 前の 04 → 新しい 02
    assert saved["status"] == "approved"
    assert saved["frag"] == choices.fragment_hash(new["02"]["R1"])


def test_choices_import_編集と並べ替えを同時に取り込める(work, tmp_path, capsys):
    ef = choices.fragment_hash(candidates.collect(work)["02"]["R2"])
    page = {**_saved("R2"), "edits": {"R2": {"ef": ef, "items": {"0": {"text": ["直した文言"]}}}}}
    assert cli.main(_paste(work, tmp_path, {"02": page}, slides=OPS)) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["edited"] == [{"slide": "03", "variant": "R2", "items": 1}]  # 出力は新しい番号（前の 02 → 03）
    assert "直した文言" in (work / "slides" / "03-R2.html").read_text(encoding="utf-8")  # 動かした先の 03 に入っている
    assert "直した文言" not in (work / "slides" / "02-R2.html").read_text(encoding="utf-8")


def test_choices_import_出力の_comments_と_edited_は新しい番号になる(work, tmp_path, capsys):
    ef = choices.fragment_hash(candidates.collect(work)["04"]["R2"])
    page4 = {**_saved("R2", "直して"), "edits": {"R2": {"ef": ef, "items": {"0": {"text": ["直した"]}}}}}
    pages = {"03": _saved("R1", "削除するページのコメント"), "04": page4}
    assert cli.main(_paste(work, tmp_path, pages, slides=OPS)) == 0
    out = json.loads(capsys.readouterr().out)
    assert [c["slide"] for c in out["comments"]] == ["02"]  # 前の 04 → 新しい 02。削除した 03 の分は出さない
    assert [e["slide"] for e in out["edited"]] == ["02"]


def test_並べ替えだけの取り込みのあと_同じ_JSON_は断られる(work, tmp_path, capsys):
    move = {"order": ["01", "03", "02", "04", "05"], "delete": []}
    args = _paste(work, tmp_path, {}, slides=move)
    stamp_before = choices.stamp(work)
    assert cli.main(args) == 0
    capsys.readouterr()
    assert choices.stamp(work) != stamp_before  # 番号の付け替えで指紋が変わる
    assert cli.main(args) == 2  # 2 回目の並べ替えがかからない
    assert "古いページ" in capsys.readouterr().err
