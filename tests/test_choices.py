# ruff: noqa: S101  # pytest の assert
"""選択結果の読み込み（choices.load）のテスト。"""

import json

import pytest
from pptx_maker import choices

from tests._flow import copied


def _put(base, name, data):
    d = base / "choices"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


def test_load_reads_files_by_page_number(tmp_path):
    _put(tmp_path, "01.json", {"at": "2026-11-08T06:55:51.860Z", "comment": "", "pick": "R3", "status": "approved"})
    _put(tmp_path, "02.json", {"status": "saved"})
    assert choices.load(tmp_path) == {
        "01": {"pick": "R3", "status": "approved"},
        "02": {"pick": None, "status": "saved"},
    }


def test_load_は_comment_を返さない(tmp_path):
    """更新前の `choices/<NN>.json` に comment が残っていても、読んで落ちず、返さない。"""
    _put(tmp_path, "01.json", {"comment": "古い", "pick": "R1", "status": "saved"})
    assert choices.load(tmp_path) == {"01": {"pick": "R1", "status": "saved"}}


def test_load_requires_choices_folder(tmp_path):
    with pytest.raises(ValueError, match="choices"):
        choices.load(tmp_path)


def test_load_reports_broken_json(tmp_path):
    _put(tmp_path, "01.json", "{broken")
    with pytest.raises(ValueError, match="01.json"):
        choices.load(tmp_path)


def _copied(base, **pages):
    """選択ページの「Claude に渡す」がコピーする JSON（前後に説明があってもよい）。"""
    return "貼ります:\n```json\n" + copied(base, pages) + "\n```"


def test_import_は空の_comment_と_comment_なしを通し_comment_を書かない(tmp_path):
    text = _copied(
        tmp_path,
        **{
            "01": {"pick": "R1", "status": "approved", "comment": ""},
            "03": {"pick": "R2", "status": "saved"},
        },
    )
    assert choices.import_text(tmp_path, text) is None
    assert choices.load(tmp_path) == {
        "01": {"pick": "R1", "status": "approved"},
        "03": {"pick": "R2", "status": "saved"},
    }
    written = json.loads((tmp_path / "choices" / "01.json").read_text(encoding="utf-8"))
    assert "at" in written
    assert "comment" not in written


@pytest.mark.parametrize("comment", ["直す", " 色を落とす ", 3, ["直す"]])
def test_import_は中身のある_comment_を古いページとして全件エラーで断る(tmp_path, comment):
    pages = {
        "01": {"pick": "R1", "status": "saved", "comment": comment},
        "02": {"pick": "R1", "status": "saved"},
    }
    with pytest.raises(ValueError, match="01:.*古いページ"):
        choices.import_text(tmp_path, copied(tmp_path, pages))
    assert not (tmp_path / "choices").exists()  # 02 も書かれない


def test_import_書き込みの途中で失敗したら前のページも書かず元のままにする(tmp_path, monkeypatch):
    _put(tmp_path, "01.json", {"comment": "", "pick": "R2", "status": "saved"})
    before = (tmp_path / "choices" / "01.json").read_bytes()
    text = _copied(
        tmp_path,
        **{
            "01": {"pick": "R1", "status": "approved", "comment": ""},
            "02": {"pick": "R1", "status": "saved", "comment": ""},
        },
    )
    real, calls = choices.paths.write_json, []

    def flaky(target, data):
        calls.append(target)
        if len(calls) == 2:  # 2 ページ目の書き込みでディスクが満杯になる
            raise OSError("disk full")
        real(target, data)

    monkeypatch.setattr(choices.paths, "write_json", flaky)
    with pytest.raises(OSError, match="disk full"):
        choices.import_text(tmp_path, text)
    assert (tmp_path / "choices" / "01.json").read_bytes() == before
    assert sorted(p.name for p in (tmp_path / "choices").iterdir()) == ["01.json"]  # 2 ページ目も一時ファイルも残らない


def test_import_before_write_は選択を書く前に呼ばれ_失敗すれば何も書かない(tmp_path):
    text = _copied(tmp_path, **{"01": {"pick": "R1", "status": "saved", "comment": ""}})
    seen = []

    def boom():
        seen.append((tmp_path / "choices").exists())
        raise OSError("design.md を書けません")

    with pytest.raises(OSError, match="design.md"):
        choices.import_text(tmp_path, text, before_write=boom)
    assert seen == [False]  # 呼ばれた時点では、まだ choices/ もできていない
    assert not (tmp_path / "choices").exists()


def test_import_leaves_pages_not_in_the_json(tmp_path):
    _put(tmp_path, "02.json", {"comment": "", "pick": "R1", "status": "approved"})
    choices.import_text(tmp_path, _copied(tmp_path, **{"01": {"pick": "R1", "status": "saved", "comment": ""}}))
    assert choices.load(tmp_path)["02"]["status"] == "approved"


def test_import_accepts_braces_around_the_json(tmp_path):
    body = copied(tmp_path, {"01": {"pick": "R1", "status": "saved"}})
    assert choices.import_text(tmp_path, "メモ {x}\n" + body + "\n以上です}") is None
    assert choices.load(tmp_path) == {"01": {"pick": "R1", "status": "saved"}}


@pytest.mark.parametrize(
    "text",
    [
        "",
        "ただの文章",
        "{broken",
        '{"pages": {}}',
        '{"pptx-maker-review": 1}',
        '{"pptx-maker-review": 1, "pages": {}}',
    ],
)
def test_import_rejects_other_text(tmp_path, text):
    with pytest.raises(ValueError, match="Claude に渡す|途中で変わっています"):
        choices.import_text(tmp_path, text)
    assert not (tmp_path / "choices").exists()


def test_import_rejects_content_changed_after_copy(tmp_path):
    """チャットからファイルへ写すときに、選んだ案や承認の状態が変わったものは取り込まない。"""
    pages = {"01": {"pick": "R1", "status": "saved"}}
    text = copied(tmp_path, pages)
    for old, new in (('"R1"', '"R2"'), ('"saved"', '"approved"')):
        assert old in text
        with pytest.raises(ValueError, match="途中で変わっています"):
            choices.import_text(tmp_path, text.replace(old, new))
    assert not (tmp_path / "choices").exists()


def test_import_rejects_page_from_before_the_page_was_rebuilt(tmp_path):
    """作り直す前の古いページから渡された内容は、取り消した承認を戻すので取り込まない。"""
    old = copied(tmp_path, {"03": {"pick": "R1", "status": "approved"}})
    choices.import_text(tmp_path, old)
    choices.resolve(tmp_path, ["03"])  # 直した（承認を外して、ページを作り直した）
    with pytest.raises(ValueError, match="古いページ"):
        choices.import_text(tmp_path, old)
    assert choices.load(tmp_path)["03"]["status"] == "saved"


def test_import_same_paste_twice_is_rejected_the_second_time(tmp_path):
    text = copied(tmp_path, {"01": {"pick": "R1", "status": "approved", "comment": ""}})
    choices.import_text(tmp_path, text)
    with pytest.raises(ValueError, match="古いページ"):
        choices.import_text(tmp_path, text)


def test_stamp_differs_between_deliverables_and_after_a_change(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    assert choices.stamp(a) != choices.stamp(b)
    before = choices.stamp(a)
    _put(a, "01.json", {"comment": "", "pick": "R1", "status": "saved"})
    assert choices.stamp(a) != before


def test_import_reports_every_bad_page_and_writes_nothing(tmp_path):
    pages = {
        "1": {"pick": "R1", "status": "saved", "comment": ""},
        "02": {"pick": "R1", "status": "done", "comment": ""},
        "03": {"pick": "R1", "status": "saved", "comment": ""},
        "٠٤": {"pick": "R1", "status": "saved", "comment": ""},  # 全角でない数字（アラビア・インド数字）も断る
    }
    with pytest.raises(ValueError, match="1:.*\n02:") as e:
        choices.import_text(tmp_path, copied(tmp_path, pages))
    assert "03" not in str(e.value)
    assert "٠٤" in str(e.value)
    assert not (tmp_path / "choices").exists()


def test_import_rejects_approved_without_pick(tmp_path):
    pages = {
        "01": {"pick": None, "status": "approved", "comment": ""},
        "02": {"pick": None, "status": "approved"},
    }
    with pytest.raises(ValueError, match="01:.*\n02:"):
        choices.import_text(tmp_path, copied(tmp_path, pages))
    assert not (tmp_path / "choices").exists()


def test_import_checks_slides_and_picks_exist(tmp_path):
    valid = {"01": ["R1", "R2"]}
    pages = {
        "01": {"pick": "R9", "status": "saved", "comment": ""},
        "99": {"pick": "R1", "status": "saved", "comment": ""},
    }
    with pytest.raises(ValueError, match="01: 案 R9 はありません.*\n99: このスライドはありません"):
        choices.import_text(tmp_path, copied(tmp_path, pages), valid)
    ok = {"01": {"pick": "R2", "status": "saved", "comment": ""}}
    assert choices.import_text(tmp_path, copied(tmp_path, ok), valid) is None


def test_resolve_はコメントなしの承認済みを_saved_に戻す(tmp_path):
    _put(tmp_path, "01.json", {"pick": "R2", "status": "approved", "frag": "abc123"})
    _put(tmp_path, "02.json", {"pick": "R1", "status": "saved"})
    _put(tmp_path, "03.json", {"pick": "R1", "status": "approved"})
    assert choices.resolve(tmp_path, ["01", "02", "09"]) == ["01"]  # 09 は選択結果がないので飛ばす
    assert choices.load(tmp_path) == {
        "01": {"pick": "R2", "status": "saved"},
        "02": {"pick": "R1", "status": "saved"},
        "03": {"pick": "R1", "status": "approved"},
    }
    assert choices.frag_of(tmp_path, "01") is None
    assert not (tmp_path / "choices" / "09.json").exists()


def test_resolve_は選択結果がなくてもエラーにしない(tmp_path):
    assert choices.resolve(tmp_path, ["01"]) == []


def test_read_state_is_empty_without_choices_folder(tmp_path):
    assert choices.read_state(tmp_path) == {}


# 人の確認（checks）は廃止した。承認から導くので、選択には持たない。
CHECKS = {"R32": True, "R33": True, "R34": True}


def test_import_accepts_checks_but_does_not_store_them(tmp_path):
    pages = {"01": {"pick": "R1", "status": "saved", "comment": "", "checks": CHECKS}}
    assert choices.import_text(tmp_path, copied(tmp_path, pages), {"01": ["R1"]}) is None
    assert "checks" not in json.loads((tmp_path / "choices" / "01.json").read_text(encoding="utf-8"))


def test_import_does_not_reject_malformed_checks(tmp_path):
    pages = {"01": {"pick": "R1", "status": "saved", "comment": "", "checks": "未確認"}}
    assert choices.import_text(tmp_path, copied(tmp_path, pages), {"01": ["R1"]}) is None


def test_load_ignores_checks_left_in_old_files(tmp_path):
    _put(tmp_path, "01.json", {"comment": "", "pick": "R1", "status": "approved", "checks": CHECKS})
    assert choices.load(tmp_path) == {"01": {"pick": "R1", "status": "approved"}}


def test_resolve_does_not_keep_checks(tmp_path):
    _put(tmp_path, "01.json", {"comment": "直す", "pick": "R2", "status": "approved", "checks": CHECKS})
    assert choices.resolve(tmp_path, ["01"]) == ["01"]
    assert "checks" not in json.loads((tmp_path / "choices" / "01.json").read_text(encoding="utf-8"))


def test_color_ofはパネルの濃さを受け取る():
    base = '{"accent": "#1F5C99", "emphasis": "#B85A0B"'
    text = 'pptx-maker-review {"pptx-maker-review": 1, "color": ' + base + ', "depth": 20}}'
    assert choices.color_of(text)["depth"] == 20
    with pytest.raises(ValueError, match="パネルの濃さ"):
        choices.color_of(text.replace('"depth": 20', '"depth": 99'))
