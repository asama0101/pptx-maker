"""選択結果から最終 HTML（final.html）を作る。"""

import html as _html
from pathlib import Path

from . import candidates, choices, consulting, paths, script_lint

HEAD = (
    '<!doctype html><html lang="ja"><head><meta charset="utf-8">' + paths.CSP_FILE + "<title>{title}</title>"
    '<link rel="stylesheet" href="theme.css"><link rel="stylesheet" href="base.css">'
    '<script src="chart-preview.js" defer></script></head><body>'
)


def finalize(work: Path, choices_dir: Path, home=None) -> Path:
    """`choices_dir`（choices/ を含むフォルダ）の選択結果から `final.html` を書いて返す。
    承認されていない・案が決まっていない・コメント未反映・承認のあとで断片が変わった（承認の記録に断片の指紋がない）・選択結果がないスライドがあるか、原稿（script.md）にあるのに断片がないスライドがあるか、
    AI の判定が済んでいないルールがあれば、全件まとめて ValueError。"""
    work = Path(work)
    cands = candidates.collect(work)
    ch = choices.load(choices_dir)
    if not ch:
        raise ValueError("選択結果が空です（選択ページで選んで承認し、choices-import で取り込んでください）")
    problems: list[str] = []
    if (work / "script.md").is_file():  # 原稿にあるのに断片がないスライドは、PPTX から黙って落ちる
        slides = script_lint.parse(paths.read_text(work / "script.md"))
        if not slides:
            problems.append("script.md にスライドの見出し（## S01 …）が見つかりません")
        for sl in slides:
            if sl["id"][1:] not in cands:
                problems.append(
                    f"{sl['id']}: 原稿にありますが、slides/ に断片（{sl['id'][1:]}-R1.html など）がありません"
                )
    picked: dict[str, str] = {}
    for nn in sorted(cands):
        c = ch.get(nn)
        if c is None:
            problems.append(f"S{nn}: 選択結果がありません")
        elif c["status"] != "approved":
            problems.append(f"S{nn}: 承認されていません（状態: {c['status'] or '不明'}）")
        elif not isinstance(c["pick"], str) or c["pick"] not in cands[nn]:
            problems.append(f"S{nn}: 選ばれた案 {c['pick']} が slides/ にありません（候補: {', '.join(cands[nn])}）")
        elif c["comment"]:
            problems.append(f"S{nn}: コメント未反映です: {c['comment']}")
        elif (frag := choices.frag_of(choices_dir, nn)) is None:
            problems.append(
                f"S{nn}: 古い形式の承認のため、断片の指紋がありません。review-page を作り直し、承認し直してください"
            )
        elif frag != choices.fragment_hash(cands[nn][c["pick"]]):
            problems.append(f"S{nn}: 承認のあとで断片が変わっています。review-page をやり直し、承認し直してください")
        else:
            picked[nn] = cands[nn][c["pick"]]
    pending = consulting.pending_ai(work, home)
    if pending:
        problems.append(
            "AI 判定が済んでいません（記録がない、または「断片が変わった」ため判定し直しが要る）: "
            + "、".join(pending)
            + "（採点表で判定して rule-review-import で記録する。使わないルールは /pptx-maker:rules で無効にできる）"
        )
    if (work / "script.md").is_file():
        problems += consulting.gate_problems(work, {nn: c["pick"] for nn, c in ch.items() if nn in picked}, home)
    if problems:
        raise ValueError("\n".join(problems))
    body = "\n".join(picked[nn] for nn in sorted(picked))
    out = work / "final.html"
    paths.write_text(out, HEAD.format(title=_html.escape(paths.deck_name(work))) + body + "</body></html>")
    return out
