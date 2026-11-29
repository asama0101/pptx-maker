"""Windows のフォルダ選択ダイアログ。標準ライブラリだけ（Windows 標準の PowerShell で開く。依存は足さない）。

案の選択ページ（ブラウザ）は、フォルダを選んでも絶対パスを得られない。そこで、ページの「フォルダを選ぶ」を受けた
Claude が `pick-dir` でダイアログを開き、選ばれたパスをページの入力欄に入れる。"""

import os
import subprocess

TIMEOUT_SECONDS = 600  # 人が操作する画面。10 分で切る
INITIAL_ENV = "PPTX_MAKER_PICK_INITIAL"  # 初期フォルダ。スクリプトの文字列に埋め込まず、環境変数で渡す
TITLE_ENV = "PPTX_MAKER_PICK_TITLE"

TITLE = "PPTX と元データの保存先のフォルダを選んでください"

# ASCII だけで書く（日本語やパスは環境変数で渡す）。-STA が要る（FolderBrowserDialog は STA でしか動かない）。
# 持ち主のフォームを最前面にして、ダイアログがほかの窓の後ろに隠れないようにする。
_SCRIPT = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$owner = New-Object System.Windows.Forms.Form
$owner.TopMost = $true
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = $env:PPTX_MAKER_PICK_TITLE
$dialog.ShowNewFolderButton = $true
$initial = $env:PPTX_MAKER_PICK_INITIAL
if ($initial -and (Test-Path -LiteralPath $initial)) { $dialog.SelectedPath = $initial }
if ($dialog.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) {
    [Console]::Out.Write($dialog.SelectedPath)
}
"""


def pick_folder(initial: str = "") -> str | None:
    """ダイアログを開き、選ばれたフォルダのパスを返す。キャンセルは None。
    開けない・時間切れ（10 分）は ValueError（理由つき）。"""
    env = {**os.environ, INITIAL_ENV: initial, TITLE_ENV: TITLE}
    try:
        r = subprocess.run(  # noqa: S603  # 引数は配列。スクリプトは定数で、パスは環境変数で渡す
            ["powershell.exe", "-NoProfile", "-STA", "-Command", _SCRIPT],  # noqa: S607  # Windows 標準の PowerShell
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=TIMEOUT_SECONDS,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise ValueError(
            f"フォルダ選択ダイアログが {TIMEOUT_SECONDS // 60} 分たっても閉じられなかったので、やめました"
        ) from None
    except OSError as e:
        raise ValueError(f"フォルダ選択ダイアログを開けません（PowerShell を起動できません: {e}）") from None
    if r.returncode != 0:
        raise ValueError(f"フォルダ選択ダイアログを開けません（{r.stderr.strip() or f'終了コード {r.returncode}'}）")
    return r.stdout.strip() or None
