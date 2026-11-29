"""派生ファイルの整理と、一時ファイルの削除。削除は既知の派生ファイルに限る。"""

import shutil
from pathlib import Path

from . import paths

DERIVED_FILES = (
    "review.html",
    "final.html",
    "theme.css",
    "base.css",
    "chart-preview.js",
)
DERIVED_DIRS = ("icons",)


def prune(work: Path) -> list[str]:
    """再生成できる派生ファイルだけを消す。元データ（slides/ など）と未知のファイルは消さない。消した相対パスを返す。"""
    work = Path(work)
    removed: list[str] = []
    for name in DERIVED_FILES:
        p = work / name
        if p.is_file():
            p.unlink()
            removed.append(name)
    for name in DERIVED_DIRS:
        p = work / name
        if p.is_dir():
            shutil.rmtree(p)
            removed.append(name)
    return removed


def clean_temp(name: str, work=None) -> Path:
    """一時フォルダを消し、そのパスを返す。temp_dir は作って返すので、存在しなくても安全。"""
    d = paths.temp_dir(name, work)
    shutil.rmtree(d, ignore_errors=True)
    return d


def ensure_derived(work: Path) -> bool:
    """build や確認ページが使う派生ファイルが欠けていれば、template.json から再生成する。再生成したら True。"""
    from . import design_colors, initdir, rules

    work = Path(work)
    cfg = paths.read_cfg(work)
    if all((work / n).exists() for n in ("theme.css", "base.css", "chart-preview.js", "icons")):
        css = paths.read_text(work / "theme.css")
        # 文字サイズの変数を持たない古い theme.css、設計図の色や rules.json の大きさと違う theme.css は作り直す
        p = design_colors.load_for(work, cfg)
        sizes = rules.load(work)
        wanted = (
            f"--accent: {p.accent};",
            f"--emphasis: {p.emphasis};",
            f"--fs-title: {sizes['title']['size_px']:g}px;",
            f"--fs-lead: {sizes['lead']['size_px']:g}px;",
        )
        if "--fs-title" in css and all(w in css for w in wanted):
            return False
    initdir.write_derived(work, cfg)
    return True


def relocate(work: Path, overwrite: bool = False) -> tuple[Path, str | None] | None:
    """元データ（作業フォルダ）を、template.json の out_dir の下の `.pptx-maker-source/<成果物名>` へ移す。
    out_dir がない・今の出力先と同じなら、何もせず None。移したら（新しい作業フォルダ, 注意）を返す。
    移し先があれば FileExistsError（overwrite なら、コピーできたあとに置き換える）。
    コピーが失敗したら、半端な移し先と、こちらが作った親を消して、元を残したまま OSError を上げる。
    元を消せなかったときは、移し先は完成しているので、注意の文を添えて返す。"""
    work = Path(work).resolve()
    out_dir = paths.read_cfg(work).get("out_dir")
    if not out_dir:
        return None
    dest = Path(out_dir).resolve() / paths.SOURCE_PARENT / work.name
    if dest == work:
        return None
    if dest.exists() and not overwrite:
        raise FileExistsError(dest)
    parent_made = not dest.parent.exists()
    staging = dest.with_name(f"{dest.name}.moving")
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(staging, ignore_errors=True)
        shutil.copytree(work, staging)
        if dest.exists():
            shutil.rmtree(dest)
        staging.replace(dest)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        if parent_made:
            shutil.rmtree(dest.parent, ignore_errors=True)
        raise
    try:
        shutil.rmtree(work)
    except OSError as e:
        return dest, f"元のフォルダを消せませんでした（移し先は完成しています。元は手で消してください）: {e}"
    source_parent = work.parent
    if source_parent.name == paths.SOURCE_PARENT and not any(source_parent.iterdir()):
        source_parent.rmdir()
    return dest, None
