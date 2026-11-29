# ruff: noqa: S101  # pytest の assert
"""pick-dir: Windows のフォルダ選択ダイアログ（PowerShell）を開いて、選ばれたパスを JSON で出す。

ダイアログそのものは手で確かめる（人が操作する画面）。ここでは、OS の呼び出し（subprocess.run）だけを差し替えて、
呼び方（-STA・初期フォルダ・日本語の受け渡し）と、選択・キャンセル・失敗の出力と終了コードを確かめる。
"""

import json
import subprocess

import pytest
from pptx_maker import cli, folderdialog


class Fake:
    """subprocess.run の差し替え。呼ばれた引数を覚え、決めた結果を返す（または例外を上げる）。"""

    def __init__(self, stdout="", returncode=0, stderr="", raises=None):
        self.result = subprocess.CompletedProcess([], returncode, stdout, stderr)
        self.raises = raises
        self.calls: list[tuple[list[str], dict]] = []

    def __call__(self, cmd, **kwargs):
        self.calls.append((cmd, kwargs))
        if self.raises:
            raise self.raises
        return self.result


def _run(capsys, *argv):
    capsys.readouterr()
    rc = cli.main(["pick-dir", *argv])
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def test_選ばれたパスを_JSON_で出す(monkeypatch, capsys):
    fake = Fake(stdout="D:\\保存先\\資料\r\n")  # 日本語のパス。末尾の改行は除く
    monkeypatch.setattr(folderdialog.subprocess, "run", fake)
    rc, out, _ = _run(capsys)
    assert rc == 0
    assert json.loads(out) == {"path": "D:\\保存先\\資料"}


def test_キャンセルは_path_null_で終了コード0(monkeypatch, capsys):
    monkeypatch.setattr(folderdialog.subprocess, "run", Fake(stdout=""))
    rc, out, _ = _run(capsys)
    assert rc == 0
    assert json.loads(out) == {"path": None}


def test_PowerShell_は_STA_で呼び_日本語を_UTF8_で受け取る(monkeypatch, capsys):
    fake = Fake(stdout="C:\\x\n")
    monkeypatch.setattr(folderdialog.subprocess, "run", fake)
    _run(capsys)
    cmd, kwargs = fake.calls[0]
    assert cmd[0].lower().endswith("powershell.exe") or cmd[0].lower() == "powershell"
    assert "-STA" in cmd
    assert "-NoProfile" in cmd
    assert kwargs["encoding"] == "utf-8"
    assert kwargs["capture_output"] is True
    assert kwargs["timeout"] == folderdialog.TIMEOUT_SECONDS == 600  # 10 分


def test_初期フォルダは環境変数で渡し_スクリプトの文字列に埋め込まない(monkeypatch, capsys):
    fake = Fake(stdout="")
    monkeypatch.setattr(folderdialog.subprocess, "run", fake)
    _run(capsys, "--initial", "D:\\a'b\"; Remove-Item x")  # 引用符や命令を含むパスでも、命令として実行されない
    cmd, kwargs = fake.calls[0]
    assert kwargs["env"][folderdialog.INITIAL_ENV] == "D:\\a'b\"; Remove-Item x"
    assert all("Remove-Item" not in part for part in cmd)


def test_初期フォルダを省くと環境変数は空(monkeypatch, capsys):
    fake = Fake(stdout="")
    monkeypatch.setattr(folderdialog.subprocess, "run", fake)
    _run(capsys)
    assert fake.calls[0][1]["env"][folderdialog.INITIAL_ENV] == ""


def test_10_分で切って終了コード2(monkeypatch, capsys):
    monkeypatch.setattr(folderdialog.subprocess, "run", Fake(raises=subprocess.TimeoutExpired("powershell", 600)))
    rc, out, err = _run(capsys)
    assert rc == 2
    assert out == ""
    assert "10 分" in err


@pytest.mark.parametrize(
    "fake",
    [
        Fake(returncode=1, stderr="エラーです"),
        Fake(raises=FileNotFoundError("powershell")),
    ],
    ids=["nonzero", "missing"],
)
def test_ダイアログを開けなければ終了コード2で理由を出す(monkeypatch, capsys, fake):
    monkeypatch.setattr(folderdialog.subprocess, "run", fake)
    rc, out, err = _run(capsys)
    assert rc == 2
    assert out == ""
    assert "フォルダ選択ダイアログを開けません" in err
