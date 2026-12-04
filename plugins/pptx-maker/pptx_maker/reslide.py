"""スライドの並べ替え・削除（`slides-apply`）: 元データのスライド番号を、まとめて書き換える。

`ops` は `{"order": ["01", "03", …], "delete": ["05", …]}`。`order` は残すスライドの新しい並びを今の番号で書いたもの、
`delete` は削除する番号。2 つを合わせると、今のスライドの番号の全部に過不足なく一致しなければならない
（書き忘れた番号が、黙って削除されないようにする）。表紙（先頭）と裏表紙（`layout: closing`）は固定。
"""

import contextlib
import filecmp
import json
import re
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import candidates, choices, paths, rulebook, script_lint

_NN = re.compile(r"\d{2}")
_FILE = re.compile(r"(\d{2})-R[1-4]\.html")
_HEAD = re.compile(r"^(#{2,4})[ \t]+S(\d{2})(?!\d)")
_ROW = re.compile(r"^(\s*\|\s*)S(\d{2})(?!\d)")
_REF = re.compile(r"(?<![A-Za-z0-9])S(\d{2})(?!\d)")


@dataclass(frozen=True)
class Plan:
    order: list[str]  # 残すページの新しい並び（今の番号）
    delete: list[str]
    mapping: dict[str, str]  # 前の番号 → 新しい番号（残るページだけ）


def _current(work: Path) -> tuple[list[str], dict[str, str]]:
    """今のスライドの番号の一覧（原稿の並び順）と、番号 → layout。断片と原稿の番号が食い違えば ValueError。"""
    script = Path(work) / "script.md"
    if not script.is_file():
        raise ValueError(f"{script} がありません（原稿がないので、並べ替え・削除はできません）")
    slides = script_lint.parse(paths.read_text(script))
    ids = [s["id"][1:] for s in slides]
    layouts = {s["id"][1:]: str(s["fields"].get("layout") or "").strip() for s in slides}
    d = Path(work) / "slides"
    files = {m.group(1) for f in d.iterdir() if (m := _FILE.fullmatch(f.name))} if d.is_dir() else set()
    if set(ids) != files:
        raise ValueError(
            f"原稿のスライド（{', '.join(ids)}）と断片のスライド（{', '.join(sorted(files))}）の番号が合っていません"
        )
    return ids, layouts


def fixed_pages(work: Path) -> list[str]:
    """動かせない・削除できないページの番号（原稿の先頭＝表紙と、`layout: closing`＝裏表紙）。原稿がなければ空。"""
    script = Path(work) / "script.md"
    if not script.is_file():
        return []
    slides = script_lint.parse(paths.read_text(script))
    return [
        s["id"][1:] for i, s in enumerate(slides) if i == 0 or str(s["fields"].get("layout") or "").strip() == "closing"
    ]


def plan(work: Path, ops: object) -> Plan:
    """`ops` を検査して、前の番号 → 新しい番号の対応を作る。何も書かない。誤りは全件まとめて ValueError。"""
    ids, layouts = _current(work)
    if not isinstance(ops, dict):
        raise ValueError('ops は {"order": […], "delete": […]} のオブジェクトにしてください')
    order, delete = ops.get("order"), ops.get("delete", [])
    if not all(isinstance(x, list) and all(isinstance(n, str) for n in x) for x in (order, delete)):
        raise ValueError("order と delete は、スライド番号（文字列）の配列にしてください")
    errors: list[str] = []
    allnn = [*order, *delete]
    errors += [f"{n}: スライド番号は 2 桁にしてください" for n in allnn if not _NN.fullmatch(n)]
    errors += [f"{n}: 重複しています" for n in sorted({n for n in allnn if allnn.count(n) > 1})]
    errors += [f"{n}: このスライドはありません" for n in sorted(set(allnn) - set(ids)) if _NN.fullmatch(n)]
    errors += [
        f"{n}: order にも delete にもありません（削除するなら delete に入れてください）" for n in ids if n not in allnn
    ]
    if ids and ids[0] in delete:
        errors.append(f"{ids[0]}: 表紙（先頭）は削除できません")
    elif ids and (not order or order[0] != ids[0]):
        errors.append(f"{ids[0]}: 表紙（先頭）は動かせません（order の先頭にしてください）")
    closing = [n for n in ids if layouts.get(n) == "closing"]
    for n in closing:
        if n in delete:
            errors.append(f"{n}: 裏表紙は削除できません")
        elif not order or order[-1] != n:
            errors.append(f"{n}: 裏表紙は動かせません（order の末尾にしてください）")
    if len(order) < 2:
        errors.append("残るスライドが 2 枚未満です（表紙と裏表紙を含めて 2 枚以上にしてください）")
    if errors:
        raise ValueError("\n".join(errors))
    return Plan(order=list(order), delete=list(delete), mapping={old: f"{i:02d}" for i, old in enumerate(order, 1)})


def _nl(lines: list[str]) -> list[str]:
    """最後の行に改行がなければ足す（並べ替えで、次の行とつながらないように）。"""
    if not lines or lines[-1].endswith("\n"):
        return lines
    return [*lines[:-1], lines[-1] + "\n"]


def _stale_refs(body: str, plan: Plan, start: int = 0) -> list[str]:
    """行の `start` 以降にある `SNN` のうち、削除したか番号が変わるものを返す。"""
    return [
        m.group(1)
        for m in _REF.finditer(body, start)
        if m.group(1) in plan.delete or plan.mapping.get(m.group(1), m.group(1)) != m.group(1)
    ]


def script_warnings(md: str, plan: Plan) -> list[str]:
    """原稿の見出し以外の行にある `SNN`（書き換えない）のうち、削除したか番号が変わるものを警告にする。"""
    out: list[str] = []
    for no, line in enumerate(md.splitlines(), 1):
        if script_lint._SLIDE.match(line):
            continue
        out += [
            f"script.md の {no} 行目に S{n} があります（書き換えていません）: {line.strip()}"
            for n in _stale_refs(line, plan)
        ]
    return out


def rewrite_script(md: str, plan: Plan) -> str:
    """原稿の `## SNN` の見出しを新しい番号にし、削除するページの節（次の `## SNN` の手前まで）を消して、
    節を新しい番号の順に並べ直す（見出しの前の部分は、そのまま先頭に残す）。"""
    head: list[str] = []
    sections: list[tuple[int, list[str]]] = []
    for line in md.splitlines(keepends=True):
        m = script_lint._SLIDE.match(line.rstrip("\r\n"))
        if m:
            old = m.group(1)[1:]
            if old in plan.mapping:
                sections.append((int(plan.mapping[old]), [f"## S{plan.mapping[old]}" + line[len(f"## S{old}") :]]))
            else:
                sections.append((-1, []))  # 削除するページ（中身は捨てる）
        elif sections:
            if sections[-1][0] >= 0:
                sections[-1][1].append(line)
        else:
            head.append(line)
    kept = sorted((x for x in sections if x[0] >= 0), key=lambda x: x[0])
    return "".join(head) + "".join("".join(_nl(lines)) for _, lines in kept)


def rewrite_design(md: str, plan: Plan) -> tuple[str, list[str]]:
    """設計図の見出し（`## SNN`〜`#### SNN`）・先頭の列が `SNN` の表の行・求める決定の行の `SNN` を付け替える。
    削除するページの節（同じ階層以上の次の見出しまで）と表の行は消す。
    ほかの場所の `SNN` は書き換えず、`warnings` に出す。"""
    out: list[str] = []
    warnings: list[str] = []
    skip_level = 0
    for no, line in enumerate(md.splitlines(keepends=True), 1):
        body = line.rstrip("\r\n")
        h = re.match(r"^(#{1,6})[ \t]", body)
        if skip_level and h and len(h.group(1)) <= skip_level:
            skip_level = 0
        if skip_level:
            continue
        m = _HEAD.match(body)
        if m:
            old = m.group(2)
            if old in plan.delete:
                skip_level = len(m.group(1))
                continue
            warnings += _line_warnings(body, plan, no, m.end(2))
            if old in plan.mapping:
                line = line[: m.start(2)] + plan.mapping[old] + line[m.end(2) :]
            out.append(line)
            continue
        r = _ROW.match(body)
        if r:
            old = r.group(2)
            if old in plan.delete:
                continue
            warnings += _line_warnings(body, plan, no, r.end(2))
            if old in plan.mapping:
                line = line[: r.start(2)] + plan.mapping[old] + line[r.end(2) :]
            out.append(line)
            continue
        if script_lint._DECISION_LINE.match(body):
            for ref in _REF.finditer(body):
                if ref.group(1) in plan.delete:
                    warnings.append(
                        f"求める決定の行の S{ref.group(1)} のページは削除しました（決定を書くページを直してください）"
                    )
            line = _REF.sub(lambda x: f"S{plan.mapping.get(x.group(1), x.group(1))}", line)
            out.append(line)
            continue
        warnings += _line_warnings(body, plan, no, 0)
        out.append(line)
    return "".join(_sort_runs(out)), warnings


def _line_warnings(body: str, plan: Plan, no: int, start: int) -> list[str]:
    return [
        f"design.md の {no} 行目に S{n} があります（書き換えていません）: {body.strip()}"
        for n in _stale_refs(body, plan, start)
    ]


def _sort_runs(lines: list[str]) -> list[str]:
    """続けて並ぶ「SNN の見出しの節」と「先頭の列が SNN の表の行」を、新しい番号の順に並べ直す。"""
    units: list[tuple[str, int, int, list[str]]] = []  # (種類, 見出しの階層, 番号, 行)
    i = 0
    while i < len(lines):
        body = lines[i].rstrip("\r\n")
        if m := _HEAD.match(body):
            level, j = len(m.group(1)), i + 1
            while j < len(lines) and not ((h := re.match(r"^(#{1,6})[ \t]", lines[j])) and len(h.group(1)) <= level):
                j += 1
            units.append(("sec", level, int(m.group(2)), lines[i:j]))
            i = j
        elif r := _ROW.match(body):
            units.append(("row", 0, int(r.group(2)), [lines[i]]))
            i += 1
        else:
            units.append(("other", 0, 0, [lines[i]]))
            i += 1
    out: list[str] = []
    k = 0
    while k < len(units):
        kind, level = units[k][0], units[k][1]
        j = k + 1
        while kind != "other" and j < len(units) and units[j][:2] == (kind, level):
            j += 1
        group = units[k:j] if kind == "other" else sorted(units[k:j], key=lambda u: u[2])
        for u in group:
            out += _nl(u[3]) if kind != "other" else u[3]
        k = j
    return out


def rewrite_reviews(reviews: list[dict], plan: Plan, frag_map: dict[str, dict[str, str]]) -> list[dict]:
    """AI 判定の記録の `page` を新しい番号にする。削除するページと資料全体（`deck`）の判定は除く。
    `frag_map`（新しい番号 → {動かす前の frag: 計算し直した frag}）にある `frag` は置き換える
    （動かす前に今の断片と一致していたものだけを入れる。ないものは元のまま）。"""
    out: list[dict] = []
    for r in reviews:
        page = r["page"]
        if page == "deck" or page in plan.delete:
            continue
        new = plan.mapping.get(page, page)
        r2 = {**r, "page": new}
        if r.get("frag") in frag_map.get(new, {}) and page in plan.mapping:
            r2["frag"] = frag_map[new][r["frag"]]
        out.append(r2)
    return out


UNDO = ".undo"
_ITEMS = ("slides", "choices", "script.md", "design.md", "rule-review.json")


def backup(work: Path) -> Path:
    """書き換える前の元データを `<work>/.undo/reslide-<時刻>/` にコピーする（あるものだけ）。"""
    work = Path(work)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = work / UNDO / f"reslide-{stamp}"
    n = 1
    while dest.exists():
        n += 1
        dest = work / UNDO / f"reslide-{stamp}-{n}"
    dest.mkdir(parents=True)
    for name in _ITEMS:
        src = work / name
        if src.is_dir():
            shutil.copytree(src, dest / name)
        elif src.is_file():
            shutil.copy2(src, dest / name)
    return dest


def _remove(path: Path, quiet: bool = False) -> None:
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=quiet)
    elif path.exists():
        try:
            path.unlink()
        except OSError:
            if not quiet:
                raise


def _same(a: Path, b: Path) -> bool:
    """2 つのファイル・フォルダの中身が同じか（なければ、どちらもない場合だけ同じ）。"""
    if a.is_dir() and b.is_dir():
        cmp = filecmp.dircmp(a, b)
        return (
            not cmp.left_only
            and not cmp.right_only
            and not cmp.funny_files
            and filecmp.cmpfiles(a, b, cmp.common_files, shallow=False)[1:] == ([], [])
            and all(_same(a / d, b / d) for d in cmp.common_dirs)
        )
    if a.is_file() and b.is_file():
        return filecmp.cmp(a, b, shallow=False)
    return not a.exists() and not b.exists()


def _replace_dir(dst: Path, new: Path) -> None:
    """フォルダ `dst` を `new` で置き換える。名前の付け替えで入れ替えるので、開かれたファイルがあって失敗しても、
    `dst` は元のまま（削除してから置くと、途中で止まって半分だけ残る）。"""
    if not dst.exists():
        new.rename(dst)
        return
    old = dst.with_name(dst.name + ".reslide-old")
    _remove(old, quiet=True)
    dst.rename(old)  # 開かれたファイルがあれば、ここで何も変えずに失敗する
    try:
        new.rename(dst)
    except OSError:
        old.rename(dst)  # 入れ替えに失敗したら、元に戻す
        raise
    shutil.rmtree(old, ignore_errors=True)


def restore(work: Path, undo: Path) -> None:
    """今の元データの該当ファイルを消して、バックアップの中身で置き換える（バックアップにないものは、今もなくす）。"""
    work, undo = Path(work), Path(undo)
    for name in _ITEMS:
        _remove(work / f"{name}.reslide", quiet=True)
        _remove(work / f"{name}.reslide-old", quiet=True)
        src, dst = undo / name, work / name
        if _same(src, dst):
            continue  # 変わっていないものには触らない（開かれたファイルがあっても失敗しない）
        if src.is_dir():
            tmp = work / f"{name}.reslide"
            shutil.copytree(src, tmp)
            _replace_dir(dst, tmp)
        elif src.is_file():
            tmp = work / f"{name}.reslide"
            shutil.copy2(src, tmp)
            tmp.replace(dst)
        else:
            _remove(dst)


def apply(work: Path, ops: object, *, undo: Path | None = None) -> dict:
    """`ops` を検査し、バックアップを取って、元データの番号を書き換える。失敗したらバックアップから全部戻す。
    `undo` が渡されたら、そのバックアップを使う（自分では取らない。呼び出し側が失敗時に戻す）。
    戻り値は、`renamed`・`deleted`・`approvals_kept`・`approvals_dropped`・`predecessor_changed`・`warnings`・`undo`。"""
    work = Path(work)
    p = plan(work, ops)
    own = undo is None
    undo = backup(work) if undo is None else Path(undo)
    try:
        out = _apply(work, p)
    except BaseException as e:
        try:
            restore(work, undo)
        except OSError as e2:
            raise OSError(f"元に戻せませんでした（{e2}）。バックアップ: {undo}") from e
        if own:
            shutil.rmtree(undo, ignore_errors=True)
            with contextlib.suppress(OSError):
                (work / UNDO).rmdir()  # 空になったときだけ消える
        raise
    out["undo"] = str(undo)
    return out


def _apply(work: Path, p: Plan) -> dict:
    ids, _ = _current(work)
    old_cands = candidates.collect(work)
    reviews = rulebook.read_reviews(work)
    slides_dir, choices_dir = work / "slides", work / "choices"

    def raw(nn: str, key: str) -> str:
        return paths.read_text(slides_dir / f"{nn}-{key}.html")

    def new_variants(old: str) -> dict[str, str]:
        return {k: candidates.prefixed(raw(old, k), p.mapping[old], k) for k in old_cands[old]}

    # 選択（choices/<NN>.json）: 承認は、動かす前に今の断片と一致していたものだけ、動かした後の断片で指紋を計算し直す
    new_choices: dict[str, dict] = {}
    kept: list[str] = []
    dropped: list[str] = []
    for old, new in p.mapping.items():
        f = choices_dir / f"{old}.json"
        if not f.is_file():
            continue
        data = json.loads(paths.read_text(f))
        if data.get("status") == "approved":
            pick = data.get("pick")
            if pick in old_cands[old] and data.get("frag") == choices.fragment_hash(old_cands[old][pick]):
                data["frag"] = choices.fragment_hash(new_variants(old)[pick])
                kept.append(new)
            else:
                dropped.append(new)
        new_choices[new] = data
    # ページ単位の AI 判定: 動かす前に今の全案と一致していた frag だけ、計算し直す
    frag_map: dict[str, dict[str, str]] = {}
    for old, new in p.mapping.items():
        frag_map[new] = {choices.page_frag(old_cands[old]): choices.page_frag(new_variants(old))}
    old_script = paths.read_text(work / "script.md")
    script_md = rewrite_script(old_script, p)
    design_md, warnings = (
        rewrite_design(paths.read_text(work / "design.md"), p) if (work / "design.md").is_file() else (None, [])
    )
    new_reviews = rewrite_reviews(reviews, p, frag_map)
    # 書き込み（slides・choices は別名のフォルダに組み立ててから置き換える）
    _rebuild_slides(slides_dir, p)
    _rebuild_choices(choices_dir, new_choices)
    paths.write_text(work / "script.md", script_md)
    if design_md is not None:
        paths.write_text(work / "design.md", design_md)
    if reviews or (work / rulebook.REVIEW_FILE).is_file():
        rulebook.write_reviews(work, new_reviews)
    warnings += script_warnings(old_script, p)
    warnings += [f"原稿・設計図の検査: {m}" for m in script_lint.lint(script_md, design_md)]
    return {
        "renamed": [{"from": o, "to": n} for o, n in sorted(p.mapping.items()) if o != n],
        "deleted": list(p.delete),
        "approvals_kept": sorted(kept),
        "approvals_dropped": sorted(dropped),
        "predecessor_changed": _predecessor_changed(ids, p),
        "warnings": warnings,
    }


def _copy(src: Path, dst: Path) -> None:
    """ファイルもフォルダも写す（`slides/old/` のような下書きのフォルダで失敗しないように）。"""
    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)


def _rebuild_slides(src: Path, p: Plan) -> None:
    """`slides/` を、番号を付け替えた断片（削除するページの分は除く）で作り直す。断片でないファイルはそのまま残す。"""
    tmp = src.with_name(src.name + ".reslide")
    _remove(tmp)
    tmp.mkdir()
    for f in sorted(src.iterdir()):
        m = _FILE.fullmatch(f.name)
        if not m:
            _copy(f, tmp / f.name)
        elif m.group(1) in p.mapping:
            shutil.copy2(f, tmp / (p.mapping[m.group(1)] + f.name[2:]))
    try:
        _replace_dir(src, tmp)
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)  # 失敗しても、作りかけの一時フォルダを残さない
        raise


def _rebuild_choices(src: Path, new_choices: dict[str, dict]) -> None:
    """`choices/` を、付け替えた選択で作り直す（`<NN>.json` 以外のファイルはそのまま残す）。"""
    if not src.is_dir() and not new_choices:
        return
    tmp = src.with_name(src.name + ".reslide")
    _remove(tmp)
    tmp.mkdir()
    if src.is_dir():
        for f in sorted(src.iterdir()):
            if not (f.suffix == ".json" and _NN.fullmatch(f.stem)):
                _copy(f, tmp / f.name)
    for new, data in new_choices.items():
        paths.write_json(tmp / f"{new}.json", data)
    try:
        _replace_dir(src, tmp)
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


def _predecessor_changed(ids: list[str], p: Plan) -> list[str]:
    before = {nn: (ids[i - 1] if i else None) for i, nn in enumerate(ids)}
    return [p.mapping[nn] for i, nn in enumerate(p.order) if (p.order[i - 1] if i else None) != before[nn]]
