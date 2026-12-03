"""スライドの並べ替え・削除（`slides-apply`）: 元データのスライド番号を、まとめて書き換える。

`ops` は `{"order": ["01", "03", …], "delete": ["05", …]}`。`order` は残すスライドの新しい並びを今の番号で書いたもの、
`delete` は削除する番号。2 つを合わせると、今のスライドの番号の全部に過不足なく一致しなければならない
（書き忘れた番号が、黙って削除されないようにする）。表紙（先頭）と裏表紙（`layout: closing`）は固定。
"""

import re
from dataclasses import dataclass
from pathlib import Path

from . import paths, script_lint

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


def rewrite_script(md: str, plan: Plan) -> str:
    """原稿の `## SNN` の見出しを新しい番号にし、削除するページの節（次の `## SNN` の手前まで）を消す。"""
    out: list[str] = []
    skip = False
    for line in md.splitlines(keepends=True):
        m = script_lint._SLIDE.match(line.rstrip("\r\n"))
        if m:
            old = m.group(1)[1:]
            skip = old in plan.delete
            if not skip:
                line = f"## S{plan.mapping[old]}" + line[len(f"## S{old}") :]
        if not skip:
            out.append(line)
    return "".join(out)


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
            if old in plan.mapping:
                line = line[: m.start(2)] + plan.mapping[old] + line[m.end(2) :]
            out.append(line)
            continue
        r = _ROW.match(body)
        if r:
            old = r.group(2)
            if old in plan.delete:
                continue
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
        for ref in _REF.finditer(body):
            old = ref.group(1)
            if old in plan.delete or plan.mapping.get(old, old) != old:
                warnings.append(f"design.md の {no} 行目に S{old} があります（書き換えていません）: {body.strip()}")
        out.append(line)
    return "".join(out), warnings


def rewrite_reviews(reviews: list[dict], plan: Plan, page_frags: dict[str, str]) -> list[dict]:
    """AI 判定の記録の `page` を新しい番号にする。削除するページと資料全体（`deck`）の判定は除く。
    `page_frags`（新しい番号 → 計算し直した `frag`）にあるページは `frag` を置き換える（ないものは元のまま）。"""
    out: list[dict] = []
    for r in reviews:
        page = r["page"]
        if page == "deck" or page in plan.delete:
            continue
        new = plan.mapping.get(page, page)
        r2 = {**r, "page": new}
        if new in page_frags and page in plan.mapping:
            r2["frag"] = page_frags[new]
        out.append(r2)
    return out
