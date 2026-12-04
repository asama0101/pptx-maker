"""再監査 F2: entry の例外処理（#11・#22）、init-overwrite（#16）、ensure_derived（#25）、
run.py の stderr（#29）、build --out（#30）。"""

# ruff: noqa: S101  # pytest の assert
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from pptx_maker import cli, initdir, lifecycle, paths

from tests._flow import write_slide

PKG = Path(__file__).resolve().parent.parent / "plugins" / "pptx-maker"
STANDARD_POTX = PKG / "assets" / "template" / "standard.potx"


@pytest.fixture
def no_browser(monkeypatch):
    """Playwright を読み込めなくする。測定（ブラウザの起動）まで進んだら ModuleNotFoundError になる。"""
    monkeypatch.setitem(sys.modules, "playwright", None)
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)


def entry(capsys, *argv):
    capsys.readouterr()
    rc = cli.entry(list(argv))
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def custom_template(dst: Path) -> Path:
    """標準テンプレートに余分なエントリを足して、標準とバイト列が違う（利用者の）テンプレートを作る。"""
    with zipfile.ZipFile(STANDARD_POTX) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            zout.writestr(item, zin.read(item.filename))
        zout.writestr("docProps/marker.txt", "custom")
    return dst


@pytest.fixture
def base(tmp_path) -> Path:
    """標準テンプレートで init した成果物の置き場。"""
    b = tmp_path / "out" / ".pptx-maker-source" / "deck"
    initdir.init(b)
    return b


# ---- entry の例外処理 ----


def test_存在しない原稿の_lint_script_は終了コード2で案内する(tmp_path, capsys):
    rc, _, err = entry(capsys, "lint-script", str(tmp_path / "nai.md"))
    assert rc == 2
    assert "エラー" in err
    assert "nai.md" in err


def test_init_が書き込めない場所なら終了コード2で案内する(tmp_path, capsys):
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")  # ファイルの下にはフォルダを作れない
    rc, _, err = entry(capsys, "init", str(blocker / "deck"))
    assert rc == 2
    assert "エラー" in err
    assert blocker.read_text(encoding="utf-8") == "x"


def test_依存のモジュールが無いときは終了コード3で不足しているモジュール名を案内する(base, no_browser, capsys):
    work = paths.resolve_work(base)
    html = work / "a.html"
    html.write_text("<html></html>", encoding="utf-8")
    rc, out, _ = entry(capsys, "check", str(html))  # 測定で playwright を読み込む
    assert rc == 3
    assert "playwright" in out


def test_ブラウザを起動できないときは検査違反の1ではなく終了コード3で案内する(base, monkeypatch, capsys):
    from pptx_maker.measure import BrowserLaunchError

    def boom(browser=None):
        raise BrowserLaunchError("Executable doesn't exist")

    monkeypatch.setattr("pptx_maker.measure.open_browser", boom)
    work = paths.resolve_work(base)
    html = work / "a.html"
    html.write_text("<html></html>", encoding="utf-8")
    rc, out, err = entry(capsys, "check", str(html))
    assert rc == 3
    assert err.startswith("エラー: ブラウザを起動できません")
    assert "Executable doesn't exist" in err
    assert out == ""


def test_ブラウザの起動後の失敗は環境の不備ではなく終了コード2で内容を疑わせる(base, monkeypatch, capsys):
    from playwright.sync_api import Error

    def boom(browser=None):
        raise Error("Timeout 30000ms exceeded")

    monkeypatch.setattr("pptx_maker.measure.open_browser", boom)
    html = paths.resolve_work(base) / "a.html"
    html.write_text("<html></html>", encoding="utf-8")
    rc, out, err = entry(capsys, "check", str(html))
    assert rc == 2
    assert "内容が原因" in err
    assert "setup" not in err
    assert out == ""


def _fragments(work, *names):
    (work / "slides").mkdir(exist_ok=True)
    for n in names:
        (work / "slides" / f"{n}-R1.html").write_text('<section class="slide"></section>', encoding="utf-8")


def test_choices_resolve_は渡した全ページの_AI_判定を消す(base, capsys):
    work = paths.resolve_work(base)
    _fragments(work, "01", "02", "03")
    (work / "choices").mkdir()
    paths.write_json(work / "choices" / "01.json", {"pick": "R1", "status": "approved"})  # 02 は選択結果がない
    review = {"status": "ok", "message": ""}
    paths.write_json(
        work / "rule-review.json",
        {
            "reviews": [
                {"rule": "R05", "page": "01", **review},
                {"rule": "R05", "page": "02", **review},
                {"rule": "R05", "page": "03", **review},
                {"rule": "R01", "page": "deck", **review},
            ]
        },
    )
    rc, _, _ = entry(capsys, "choices-resolve", str(work), "01", "02")
    assert rc == 0
    left = {
        (r["rule"], r["page"]) for r in json.loads((work / "rule-review.json").read_text(encoding="utf-8"))["reviews"]
    }
    assert left == {("R05", "03"), ("R01", "deck")}  # 渡していない 03 と、全体の判定は残る
    assert json.loads((work / "choices" / "01.json").read_text(encoding="utf-8"))["status"] == "saved"
    assert not (work / "choices" / "02.json").exists()


def test_choices_resolve_は断片のない番号でエラーになり何も書き換えない(base, capsys):
    work = paths.resolve_work(base)
    _fragments(work, "01")
    (work / "choices").mkdir()
    paths.write_json(work / "choices" / "01.json", {"pick": "R1", "status": "approved"})
    rc, _, err = entry(capsys, "choices-resolve", str(work), "01", "09")
    assert rc == 2
    assert "断片" in err
    assert "09" in err
    assert json.loads((work / "choices" / "01.json").read_text(encoding="utf-8"))["status"] == "approved"


def test_choices_resolve_は判定の記録が壊れていれば選択を書き換えずに止まる(base, capsys):
    work = paths.resolve_work(base)
    _fragments(work, "01")
    (work / "choices").mkdir()
    paths.write_json(work / "choices" / "01.json", {"pick": "R1", "status": "approved"})
    (work / "rule-review.json").write_text("{壊れている", encoding="utf-8")
    rc, _, err = entry(capsys, "choices-resolve", str(work), "01")
    assert rc == 2
    assert "rule-review.json" in err
    # 承認は残る（先に外れると、再実行しても古い判定が残るため）
    assert json.loads((work / "choices" / "01.json").read_text(encoding="utf-8"))["status"] == "approved"


def test_open_browser_は_launch_の失敗だけを_BrowserLaunchError_にする(monkeypatch):
    from contextlib import contextmanager

    from playwright.sync_api import Error
    from pptx_maker import measure

    class Chromium:
        def launch(self):
            raise Error("Executable doesn't exist")

    class P:
        chromium = Chromium()

    @contextmanager
    def fake_playwright():
        yield P()

    monkeypatch.setattr("playwright.sync_api.sync_playwright", fake_playwright)
    with pytest.raises(measure.BrowserLaunchError, match="Executable doesn't exist"), measure.open_browser():
        pass


def test_出力先に作成権限がないときは繰り返さずに案内する(tmp_path, monkeypatch):
    """tempfile は Windows で PermissionError を繰り返して止まらない。一時ファイルは 1 回だけ作ろうとする。"""
    calls = []

    def deny(*a, **k):
        calls.append(a)
        if len(calls) > 3:
            raise AssertionError("PermissionError のあとも作成を繰り返している")
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(os, "open", deny)
    msg = cli._check_writable(tmp_path / "out" / "deck.pptx")
    assert msg is not None
    assert "書き込めません" in msg
    assert len(calls) == 1


def test_make_tmp_は_1回で排他的に作り_バイトをそのまま書ける(tmp_path):
    fd, tmp = paths.make_tmp(tmp_path, "x-")
    os.write(fd, b"a\nb")  # O_BINARY がないと、Windows では改行が CRLF に変換される
    os.close(fd)
    assert Path(tmp).read_bytes() == b"a\nb"
    assert Path(tmp).parent == tmp_path
    assert paths.make_tmp(tmp_path, "x-")[1] != tmp


def test_check_writable_は作れた一時ファイルを消せなくても書けると答える(tmp_path, monkeypatch):
    real = Path.unlink

    def locked(self, *a, **k):
        if self.name.startswith(".pptx-maker-check-"):
            raise PermissionError(13, "ウイルス対策ソフトが掴んでいる")
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "unlink", locked)
    assert cli._check_writable(tmp_path / "deck.pptx") is None


def test_フォント未導入のときだけ_build_の_notes_に案内を足す(monkeypatch):
    monkeypatch.setattr(cli, "_font_installed", lambda: False)
    assert any("BIZ UDPゴシック" in n for n in cli._font_note())
    monkeypatch.setattr(cli, "_font_installed", lambda: True)
    assert cli._font_note() == []


def test_check_は存在しない_html_なら測定せず終了コード2で止まる(base, no_browser, capsys):
    work = paths.resolve_work(base)
    rc, out, err = entry(capsys, "check", str(work / "nai.html"))
    assert rc == 2  # 測定まで進めば playwright が無く 3 になる
    assert "エラー" in err
    assert out == ""


# ---- init-overwrite とテンプレート ----


def test_利用者のテンプレートが消えた成果物の_init_overwrite_は_template_を求めて終了コード2で止まる(tmp_path, capsys):
    b = tmp_path / "out" / ".pptx-maker-source" / "deck"
    initdir.init(b, template_path=custom_template(tmp_path / "own.potx"))
    work = paths.resolve_work(b)
    assert paths.read_cfg(work)["custom_template"] is True
    (work / paths.read_cfg(work)["template"]).unlink()
    with pytest.raises(ValueError, match="--template"):
        initdir.init(b, force=True)
    rc, _, err = entry(capsys, "init-overwrite", str(b))
    assert rc == 2
    assert "--template" in err


def test_標準テンプレートが消えた成果物の_init_overwrite_は標準テンプレートを作り直す(base):
    work = paths.resolve_work(base)
    assert paths.read_cfg(work)["custom_template"] is False
    (work / paths.read_cfg(work)["template"]).unlink()
    initdir.init(base, force=True)
    cfg = paths.read_cfg(work)
    assert (work / cfg["template"]).read_bytes() == STANDARD_POTX.read_bytes()
    assert cfg["custom_template"] is False


def test_init_overwrite_で作り直しても利用者のテンプレートの印が残り_消えたら求める(tmp_path):
    b = tmp_path / "out" / ".pptx-maker-source" / "deck"
    initdir.init(b, template_path=custom_template(tmp_path / "own.potx"))
    work = paths.resolve_work(b)
    initdir.init(b, force=True)
    assert paths.read_cfg(work)["custom_template"] is True
    (work / paths.read_cfg(work)["template"]).unlink()
    with pytest.raises(ValueError, match="--template"):
        initdir.init(b, force=True)


def test_標準テンプレートを明示して_init_しても利用者のテンプレート扱いにならない(tmp_path):
    b = tmp_path / "out" / ".pptx-maker-source" / "deck"
    initdir.init(b, template_path=STANDARD_POTX)
    assert paths.read_cfg(paths.resolve_work(b))["custom_template"] is False


def test_テンプレートの記録がない古い成果物でテンプレートが消えたら_init_overwrite_は_template_を求める(base):
    work = paths.resolve_work(base)  # 記録のない古い作業フォルダは、利用者のテンプレートかもしれないので止める
    cfg = paths.read_cfg(work)
    del cfg["custom_template"]
    paths.write_cfg(work, cfg)
    (work / cfg["template"]).unlink()
    with pytest.raises(ValueError, match="--template"):
        initdir.init(base, force=True)


def test_テンプレートが消えていても_template_を渡せば_init_overwrite_で復旧できる(base):
    work = paths.resolve_work(base)
    template = work / paths.read_cfg(work)["template"]
    template.unlink()
    initdir.init(base, force=True, template_path=STANDARD_POTX)
    assert template.read_bytes() == STANDARD_POTX.read_bytes()


# ---- ensure_derived ----


def test_消えた_chart_preview_js_は_ensure_derived_で作り直される(base):
    work = paths.resolve_work(base)
    original = (work / "chart-preview.js").read_bytes()
    (work / "chart-preview.js").unlink()
    assert lifecycle.ensure_derived(work) is True
    assert (work / "chart-preview.js").read_bytes() == original
    assert lifecycle.ensure_derived(work) is False  # そろっていれば何もしない


# ---- run.py の標準出力・標準エラー ----


@pytest.mark.parametrize(
    ("argv", "stream", "expected"),
    [
        ([], "stdout", "専用の仮想環境の置き場が指定されていません"),
        (["--data", "rel", "doctor"], "stderr", "エラー: --data は絶対パスで指定してください"),
    ],
    ids=["標準出力_置き場なし", "標準エラー_相対パス"],
)
def test_run_py_は端末が_cp932_でも標準出力と標準エラーを_UTF8_で書く(argv, stream, expected, tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in ("PPTX_MAKER_HOME", "PYTHONUTF8")}
    env["PYTHONIOENCODING"] = "cp932"
    # S603: 自分の入口を sys.executable で起動する（外部入力なし）
    r = subprocess.run([sys.executable, str(PKG / "run.py"), *argv], capture_output=True, env=env, cwd=tmp_path)  # noqa: S603
    assert expected in getattr(r, stream).decode("utf-8")


# ---- build --out の種類 ----


@pytest.fixture
def deck_with_final(base) -> Path:
    work = paths.resolve_work(base)
    write_slide(work / "slides", "01", "<section class='slide'></section>")
    (work / "final.html").write_text("<html></html>", encoding="utf-8")
    return work


def test_出力先がフォルダなら測定の前に終了コード2で止まる(deck_with_final, tmp_path, no_browser, capsys):
    d = tmp_path / "outdir"
    d.mkdir()
    capsys.readouterr()
    rc = cli.main(["build-overwrite", str(deck_with_final), "--out", str(d)])
    cap = capsys.readouterr()
    assert rc == 2
    assert ".pptx" in cap.err
    assert cap.out == ""
    assert list(d.iterdir()) == []


def test_出力先の拡張子が_pptx_でなければ測定の前に終了コード2で止まる(deck_with_final, tmp_path, no_browser, capsys):
    out = tmp_path / "a.html"
    capsys.readouterr()
    rc = cli.main(["build", str(deck_with_final), "--out", str(out)])
    cap = capsys.readouterr()
    assert rc == 2
    assert ".pptx" in cap.err
    assert cap.out == ""
    assert not out.exists()
