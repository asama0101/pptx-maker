"""設計図（design.md）の `基調色:`・`強調色:` から配色を作る。"""

import dataclasses
import re
from pathlib import Path

from . import theme

DEFAULT_ACCENT = "#1F3A5F"
_LINE = re.compile(r"^\s*(?:-\s+)?(基調色|強調色)\s*[:：]\s*(.+?)\s*$", re.MULTILINE)


def _hex(value: str, source: str = "設計図の基調色") -> str:
    value = value.strip()
    if not theme._HEX.match(value):
        raise ValueError(f"{source}が #RRGGBB ではありません: {value}")
    return value.upper()


def _read_design(work: Path) -> tuple[str | None, list[str]]:
    path = Path(work) / "design.md"
    if not path.is_file():
        return None, []
    found = dict(_LINE.findall(path.read_text(encoding="utf-8")))
    accent = _hex(found["基調色"]) if "基調色" in found else None
    emphasis = [_hex(c, "設計図の強調色") for c in found["強調色"].split(",")][:2] if "強調色" in found else []
    return accent, emphasis


_DEPTH_LINE = re.compile(r"^\s*(?:-\s+)?パネルの濃さ\s*[:：]\s*(.+?)\s*$", re.MULTILINE)


def check_depth(value: object) -> int:
    """パネルの濃さ（整数）。範囲外・整数でなければ ValueError。"""
    lo, hi = theme.DEPTH_RANGE
    if isinstance(value, bool) or not isinstance(value, (int, str)) or not str(value).strip().isdigit():
        raise ValueError(f"パネルの濃さは {lo}〜{hi} の整数にしてください: {value}")
    n = int(str(value).strip())
    if not lo <= n <= hi:
        raise ValueError(f"パネルの濃さは {lo}〜{hi} の整数にしてください: {value}")
    return n


def read_depth(work: Path) -> int:
    """設計図の `パネルの濃さ:`（なければ既定）。"""
    path = Path(work) / "design.md"
    m = _DEPTH_LINE.search(path.read_text(encoding="utf-8")) if path.is_file() else None
    return check_depth(m.group(1)) if m else theme.DEFAULT_DEPTH


def load(work: Path, cfg: dict, template_accents: tuple[str, ...] = ()) -> theme.Palette:
    """設計図 → cfg の color（旧形式）→ テンプレートの accent1・accent2 → 既定の順で色を決める。"""
    accent, emphasis = _read_design(work)
    if accent is None:
        if cfg.get("color"):
            accent = _hex(cfg["color"], "template.json の color（旧形式の基調色）")
        elif template_accents:
            accent = _hex(template_accents[0])
            if not emphasis and len(template_accents) > 1:
                emphasis = [_hex(template_accents[1])]
        else:
            accent = DEFAULT_ACCENT
    p = theme.derive(accent, emphasis[0] if emphasis else None, read_depth(work))
    return dataclasses.replace(p, emphasis_extra=tuple(theme._readable(c) for c in emphasis[1:]))


def load_for(work: Path, cfg: dict) -> theme.Palette:
    """load に、cfg のテンプレートの accent1・accent2 を渡す。"""
    from . import template

    return load(Path(work), cfg, template.accent_colors(Path(work) / cfg["template"]))


def set_colors(work: Path, accent: str, emphasis: list[str], depth: int | None = None) -> None:
    """設計図の `基調色:`・`強調色:`（渡されたときは `パネルの濃さ:` も）の行を書き換える。
    なければ足す。ほかの行は触らない。設計図がなければ作る。"""
    new = {
        "基調色": _hex(accent, "基調色"),
        "強調色": ", ".join(_hex(c, "強調色") for c in emphasis[:2]),
    }
    if depth is not None:
        new["パネルの濃さ"] = str(check_depth(depth))
    path = Path(work) / "design.md"
    text = path.read_text(encoding="utf-8") if path.is_file() else "# 設計図\n"
    for key, val in new.items():
        pat = re.compile(rf"^(\s*(?:-\s+)?){key}\s*[:：].*$", re.MULTILINE)
        if pat.search(text):
            text = pat.sub(lambda m, k=key, v=val: f"{m.group(1)}{k}: {v}", text, count=1)
        else:
            text = text.rstrip("\n") + f"\n- {key}: {val}\n"
    path.write_text(text, encoding="utf-8", newline="\n")
