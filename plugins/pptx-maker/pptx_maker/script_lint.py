"""原稿（script.md）の書式を検査する。内容の良し悪しは見ない。"""

import re

LAYOUTS = {"cover", "content", "diagram", "table", "chart", "divider", "closing"}
_SLIDE = re.compile(r"^## (S\d{2})(?!\d)\s*(.*)$")
_TOO_MANY = re.compile(r"^## S\d{3,}")
_NEAR_MISS = re.compile(r"^#{2,3}\s*[Ss]\d+")
_FIELD = re.compile(r"^- ([^:：]+)[:：]\s*(.*)$")
_ITEM = re.compile(r"^\s+- (.*)$")

_JUDGE = [
    "すべきだ",
    "べきだ",
    "に限られる",
    "に値する",
    "を左右しない",
    "ではなく",
    "にすぎず",
    "が見込める",
    "できる",
    "が必要だ",
    "必要がある",
    "縮む",
    "減る",
    "増える",
    "高い",
    "低い",
    "切れる",
]
# 「ある」「ない」は、部分一致だと「あるべき姿」「あるいは」まで拾うので、文末のときだけ判断語とみなす
_END_JUDGE = re.compile(r"(ある|ない)。?$")
_CONNECT = ["ため", "だが", "ことで", "ば、", "が、", "ので"]
_BODY_LAYOUTS = {"content", "diagram", "table", "chart"}
_DASH = re.compile("[—―─]")
_SELF = re.compile(r"本ページ|この1枚|この１枚|本スライド")
_TITLE_END = re.compile(
    r"(する|した|される|できる|だ|である|です|ます|ある|ない|べき|れる|なる|か|よう|減る|増える|縮む)$"
)
_CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩"
# R30: 比較・水準を示す語があるのに、基準を示す語がヘッド・判断の枠・本文のどこにもないとき知らせる（要確認の程度）
COMPARE_WORDS = [
    "最大", "最も", "最小", "最多", "最少", "最高", "最低", "大きい", "小さい", "高い", "低い", "水準", "十分", "不十分",  # noqa: E501
]  # fmt: skip
BASIS_WORDS = [
    "目標", "基準", "前年", "前期", "他案", "現状", "SLA", "あたり", "比", "割合", "％", "%", "倍", "件", "円",
]  # fmt: skip
_TYPES = [
    ("提言", re.compile(r"べきだ|必要がある|が必要だ")),
    ("逆接", re.compile(r"だが|が、")),
    ("条件", re.compile(r"ば、")),
    ("起因", re.compile(r"ではなく")),
    ("評価", re.compile(r"を左右しない|の範囲にあり")),
    ("因果", re.compile(r"ため、|ことで")),
]


def sentence_type(head: str) -> str:
    for name, rx in _TYPES:
        if rx.search(head):
            return name
    return "その他"


def _layout(fields) -> str:
    """layout が空・サブリストのときは文字列でないので、不正な値として空文字にそろえる。"""
    v = fields.get("layout")
    return v if isinstance(v, str) else ""


def _issues(md: str):
    items, cur = [], False
    for line in md.splitlines():
        if line.startswith("## "):
            break
        m = _FIELD.match(line)
        if m:
            cur = m.group(1).strip() == "論点"
            continue
        it = _ITEM.match(line)
        if it and cur:
            items.append(it.group(1).strip())
    return items


def _title_problems(sid, title):
    """題（短い名詞句・20 字以内）。判断は書かない（判断はヘッドメッセージに）。"""
    out = []
    if len(title) > 20:
        out.append(f"{sid}: 題の字数が {len(title)} です（20 字以内の短い名詞句）")
    if re.search(r"[。！？、]", title):
        out.append(f"{sid}: 題に句読点・文末記号は使えません（短い名詞句にする。判断はヘッドメッセージに書く）")
    elif _TITLE_END.search(title):
        out.append(f"{sid}: 題が文の形です（名詞句にする。判断はヘッドメッセージに書く）: {title}")
    return out


def title_notes(md: str) -> list[str]:
    """本文スライドに「題」がないときの案内。エラーではない（ヘッドメッセージはそのまま題の代わりになる）。"""
    slides = parse(md)
    missing = [s["id"] for s in slides if _layout(s["fields"]) in _BODY_LAYOUTS and not s["fields"].get("題")]
    if not missing:
        return []
    return [
        f"案内: 本文スライド {len(missing)} 枚（{', '.join(missing[:6])}{' ほか' if len(missing) > 6 else ''}）"
        "に「題」がありません。"
        "ページ枠は 題（20 字以内の短い名詞句）＋ヘッドメッセージ（判断を言い切る 30〜60 字）の 2 段です。"
        "「- 題: …」を足してください。"
    ]


def _head_problems(sid, head):
    out = []
    n = len(head)
    if not (30 <= n <= 60):
        out.append(f"{sid}: ヘッドメッセージの字数が {n} です（30〜60 字。まず 1 行 36 字幅で書く）")
    if "。" in head.rstrip("。"):
        out.append(f"{sid}: ヘッドメッセージが「A。B」の二段構えです（接続語で 1 文に畳む）")
    if _DASH.search(head):
        out.append(f"{sid}: ヘッドメッセージにダッシュを使わないでください")
    if _SELF.search(head):
        out.append(f"{sid}: ヘッドメッセージに自己言及（本ページ・この1枚）を書かないでください")
    if not (any(j in head for j in _JUDGE) or any(c in head for c in _CONNECT) or _END_JUDGE.search(head)):
        out.append(f"{sid}: ヘッドメッセージに判断語か接続語がありません（題名ではなく、判断を言い切る一文に）")
    return out


def parse(md: str) -> list[dict]:
    slides, cur, field = [], None, None
    for line in md.splitlines():
        m = _SLIDE.match(line)
        if m:
            cur = {"id": m.group(1), "title": m.group(2).strip(), "fields": {}}
            slides.append(cur)
            field = None
            continue
        if cur is None:
            continue
        f = _FIELD.match(line)
        if f:
            field = f.group(1).strip()
            cur["fields"][field] = f.group(2).strip() if f.group(2).strip() else []
            continue
        it = _ITEM.match(line)
        if it and field is not None:
            if not isinstance(cur["fields"][field], list):
                cur["fields"][field] = [cur["fields"][field]]
            cur["fields"][field].append(it.group(1).strip())
    return slides


def exempt_ids(md: str) -> set[str]:
    """図表の主役の警告を免除するスライド番号（layout が cover・closing・divider。S02 なら "02"）。"""
    return {s["id"][1:] for s in parse(md) if _layout(s["fields"]) in {"cover", "closing", "divider"}}


def issue_numbers(md: str) -> list[str]:
    """原稿ヘッダーの論点の一覧から、番号（①〜⑩）を順に返す。番号つきの項目がなければ空（古い原稿）。"""
    return [i[0] for i in _issues(md) if i and i[0] in _CIRCLED]


def _text(v) -> str:
    return " ".join(v) if isinstance(v, list) else (v or "")


def _evidence_rows(design: str) -> dict[str, int]:
    """設計図の「### S03 …」ごとの証拠対応表の行数（見出し行と区切り行を除く）。表のないページは入れない。"""
    rows: dict[str, int] = {}
    sid, in_table = None, False
    for line in design.splitlines():
        m = re.match(r"^###\s*(S\d{2})(?!\d)", line)
        if m:
            sid, in_table = m.group(1), False
            continue
        if sid is None:
            continue
        if re.match(r"^\s*-\s*証拠対応表", line):
            in_table, rows[sid] = True, -2
        elif in_table and line.strip().startswith("|"):
            rows[sid] += 1
        elif in_table and line.strip():
            in_table = False
    return {k: max(v, 0) for k, v in rows.items()}


def consulting_findings(md: str, design: str | None = None) -> list[dict]:
    """鉄板ルール（R06・R12・R30・R16）の指摘。{"rule", "slide"（None はファイル全体）, "message"} の一覧。
    論点の一覧がない原稿には R06・R12 を、設計図・証拠対応表がなければ R16 を出さない。"""
    out: list[dict] = []
    slides = parse(md)
    nums = issue_numbers(md)
    rows = _evidence_rows(design) if design else {}
    for s in slides:
        sid, f = s["id"], s["fields"]
        if _layout(f) not in _BODY_LAYOUTS:
            continue
        if nums:
            got = _text(f.get("論点"))
            if not got.strip():
                out.append(
                    {
                        "rule": "R12",
                        "slide": sid,
                        "message": f"{sid}: 論点の欄がありません（「- 論点: ①」の形で番号を書く）",
                    }
                )
            else:
                bad = [c for c in got if c in _CIRCLED and c not in nums]
                if bad or not any(c in nums for c in got):
                    out.append(
                        {
                            "rule": "R06",
                            "slide": sid,
                            "message": f"{sid}: 論点 {got!r} は、ヘッダーの論点（{''.join(nums)}）にありません",
                        }
                    )
        head = f.get("ヘッドメッセージ")
        if isinstance(head, str):
            if any(w in head for w in COMPARE_WORDS):
                basis = _text(head) + _text(f.get("判断の枠")) + _text(f.get("本文"))
                if not any(w in basis for w in BASIS_WORDS):
                    out.append(
                        {
                            "rule": "R30",
                            "slide": sid,
                            "message": f"{sid}: 基準が見当たらない（要確認。目標・前年・他案などを添える）",
                        }
                    )
            if sid in rows:
                # 最後の節は結論（判断）で、本体の要素が「証明する」のはその前の節。節は読点で区切る
                clauses = [c for c in re.split(r"[、，]", head) if c.strip()]
                need = max(1, len(clauses) - 1)
                if rows[sid] < need:
                    out.append(
                        {
                            "rule": "R16",
                            "slide": sid,
                            "message": f"{sid}: 証拠対応表が {rows[sid]} 行（ヘッドは {need} 節。節ごとに 1 行）",
                        }
                    )
    closing = [s for s in slides if _layout(s["fields"]) == "closing"]
    if nums and closing:
        body = _text(closing[-1]["fields"].get("本文"))
        miss = [n for n in nums if n not in body]
        if miss:
            out.append(
                {
                    "rule": "R06",
                    "slide": None,
                    "message": f"{closing[-1]['id']}: 裏表紙に論点 {''.join(miss)} が出ていません（回収する）",
                }
            )
    out.extend(_success_findings(md, design))
    return out


_DESIGN_REQUIRED = ("目的", "読み手", "読み手の前提知識", "求める決定")
_CRITERIA_HEAD = re.compile(r"^[ \t]*(?:[-*][ \t]+)?\*{0,2}成功条件\*{0,2}[ \t]*[:：]")
_CRITERIA_ITEM = re.compile(r"^[ \t]+[-*][ \t]+(K\d+)[ \t]*(?:[\[［](理解|承認)[\]］])?[ \t]*(.*)$")
_DECISION_LINE = re.compile(
    r"^[ \t]*(?:[-*][ \t]+)?\*{0,2}求める決定\*{0,2}[ \t]*[:：]\*{0,2}[ \t]*(.*)$", re.MULTILINE
)
# 絵/<種類> に書ける名前。追加 5 本（proportion-bar 以降）の見本ファイルは、あとの段階で足す
PICTURE_KINDS = (
    "traffic-flow",
    "network",
    "failure",
    "annotate",
    "proportion-bar",
    "impact-timeline",
    "layers-bandwidth",
    "path-overlay",
    "payback-curve",
    "自由",
)


def overall_section(design: str | None) -> str | None:
    """設計図の「## 資料全体」の節の本文（コメントを除く）。節がない設計図（1 枚物）は None。"""
    if not design:
        return None
    m = re.search(r"^##\s*資料全体[^\n]*\n(.*?)(?=^##\s|\Z)", design, re.MULTILINE | re.DOTALL)
    if not m:
        return None
    return re.sub(r"<!--.*?-->", "", m.group(1), flags=re.DOTALL)  # コメントの中の書き方の例は、書いたことにしない


def success_criteria(design: str | None) -> list[dict]:
    """資料全体の「成功条件」の項目。{"id": "K1", "tag": "理解" | "承認" | "", "text": str} の一覧（なければ空）。"""
    section = overall_section(design)
    if section is None:
        return []
    out, inside = [], False
    for line in section.splitlines():
        if _CRITERIA_HEAD.match(line):
            inside = True
        elif inside:
            m = _CRITERIA_ITEM.match(line)
            if m:
                out.append({"id": m.group(1), "tag": m.group(2) or "", "text": m.group(3).strip()})
            elif line.strip() and not line[0].isspace():
                inside = False  # 字下げのない行（次の項目）で終わる
    return out


def _page_links(fields) -> tuple[set[str], bool]:
    """ページの「成功条件」欄が指す成功条件の番号の集合と、付録の印があるか。"""
    toks = [t for t in re.split(r"[,，、\s]+", _text(fields.get("成功条件"))) if t]
    return {t for t in toks if re.fullmatch(r"K\d+", t)}, "付録" in toks


def _success_findings(md: str, design: str | None) -> list[dict]:
    """R37（成功条件との対応）の指摘。{"rule", "slide"（None は資料全体）, "message"}。
    資料全体の節がない設計図（1 枚物）は検査しない。"""
    section = overall_section(design)
    if section is None:
        return []
    criteria = success_criteria(design)
    slides = parse(md)
    body = [s for s in slides if _layout(s["fields"]) in _BODY_LAYOUTS]
    linked = {s["id"]: _page_links(s["fields"])[0] for s in body}
    out: list[dict] = []

    def deck(message):
        out.append({"rule": "R37", "slide": None, "message": f"設計図: {message}"})

    if len(criteria) < 2:
        deck(
            f"成功条件が {len(criteria)} 個です（2 個以上。「- 成功条件:」の下に「  - K1 [理解] …」"
            "「  - K2 [承認] …」の形で 3〜5 個書く）"
        )
    if criteria:
        tags = {c["tag"] for c in criteria}
        if "理解" not in tags:
            deck("成功条件に [理解] がありません（読み手が何を共有できるかを 1 個以上、「K1 [理解] …」の形で書く）")
        if "承認" not in tags:
            deck("成功条件に [承認] がありません（読み手が何を承認できるかを 1 個以上、「K2 [承認] …」の形で書く）")
    for c in criteria:
        if not any(c["id"] in ids for ids in linked.values()):
            deck(
                f"成功条件 {c['id']} に紐づくページがありません"
                f"（ページに「- 成功条件: {c['id']}」を書くか、設計図の成功条件を直す）"
            )
    m = _DECISION_LINE.search(section)
    decision = re.search(r"S\d{2}", m.group(1)) if m else None
    if decision:
        for c in criteria:
            if c["tag"] == "承認" and c["id"] not in linked.get(decision.group(0), set()):
                deck(f"[承認] の成功条件 {c['id']} が、求める決定のページ（{decision.group(0)}）に紐づいていません")

    known = {c["id"] for c in criteria}
    for s in body:
        sid, f = s["id"], s["fields"]

        def page(message, sid=sid):
            out.append({"rule": "R37", "slide": sid, "message": f"{sid}: {message}"})

        ids, appendix = _page_links(f)
        if not ids and not appendix:
            page("成功条件がありません（「- 成功条件: K1,K2」の形で書く。付録なら「- 成功条件: 付録」）")
        for k in sorted(ids - known):
            page(f"成功条件 {k} は設計図にありません")
        if not _text(f.get("図だけで伝わること")).strip():
            page("図だけで伝わること（1 文）がありません")
        fig = _text(f.get("図表")).strip()
        if not fig:
            page("図表がありません（絵/<種類>・型（表・グラフ・自由設計）・「なし（理由: …）」のどれかで書く）")
        elif fig.startswith("なし") and not re.match(r"なし[（(]理由[:：]\s*\S.*[)）]", fig):
            page("図表が「なし」だけです。理由を「図表: なし（理由: …）」の形で書いてください")
        elif fig.startswith(("文字のみ", "箇条書き")):
            page(
                "図表が「文字のみ」「箇条書き」です。図・表・グラフにするか、「図表: なし（理由: …）」と書いてください"
            )
        elif fig.startswith("絵/"):
            kind = re.split(r"[\s—―:：（(]", fig[2:], maxsplit=1)[0]
            if kind not in PICTURE_KINDS:
                page(f"絵の種類 {kind!r} は使えません（{', '.join(PICTURE_KINDS)}）")
            if not _text(f.get("図の設計")).strip():
                page("図表が絵/ のページには「図の設計」（主張の種類・選んだ表現・理由）が必要です")
    return out


def _design_problems(design: str) -> list[str]:
    """設計図の「## 資料全体」の必須項目（目的・読み手・読み手の前提知識・求める決定）が、空欄か欠けていれば指摘する。
    「## 資料全体」がない設計図（1 枚物）は検査しない。"""
    section = overall_section(design)
    if section is None:
        return []
    return [
        f"設計図: 資料全体に「{name}」がありません"
        for name in _DESIGN_REQUIRED
        if not re.search(
            rf"^[ \t]*(?:[-*][ \t]+)?\*{{0,2}}{name}\*{{0,2}}[ \t]*[:：]\*{{0,2}}[ \t]*\S", section, re.MULTILINE
        )
    ]


def lint(md: str, design: str | None = None) -> list[str]:
    slides = parse(md)
    if not slides:
        return ["スライド（## S01 …）がありません"]
    out = _design_problems(design) if design else []
    for (
        line
    ) in md.splitlines():  # 見出しの書き損じ（## S1・### S02・##S02・## s02）は、前のスライドに混ざるので先に知らせる
        if _TOO_MANY.match(line):
            out.append(f"スライドは 99 枚までです（S100 以降は扱えません）: {line.strip()!r}")
        elif _NEAR_MISS.match(line) and not _SLIDE.match(line):
            out.append(f"見出しの書式が不正です: {line.strip()!r}（`## S01 名前` の形にしてください）")
    for i, s in enumerate(slides, start=1):
        sid, f = s["id"], s["fields"]
        if sid != f"S{i:02d}":
            out.append(f"{sid}: 番号が連番ではありません（{i} 番目は S{i:02d}）")
        layout = _layout(f)
        if layout not in LAYOUTS:
            out.append(f"{sid}: layout が不正です: {layout!r}（{', '.join(sorted(LAYOUTS))}）")
        if i == 1 and layout != "cover":
            out.append(f"{sid}: 最初のスライドは表紙（layout: cover）にしてください")
        if layout == "divider":
            continue  # 区切りは題だけ（任意）。ヘッドメッセージ・章名・本文は要らない
        if not f.get("ヘッドメッセージ"):
            out.append(f"{sid}: ヘッドメッセージがありません")
        elif not isinstance(
            f["ヘッドメッセージ"], str
        ):  # サブリスト書きは文字列でないので、字数などの検査はせず書き方だけ知らせる
            out.append(f"{sid}: ヘッドメッセージは 1 行で書いてください（リストにしない）")
        elif layout in _BODY_LAYOUTS:
            out.extend(_head_problems(sid, f["ヘッドメッセージ"]))
            if isinstance(f.get("題"), str) and f["題"]:
                out.extend(_title_problems(sid, f["題"]))
        if layout not in ("cover", "closing") and not f.get("章名"):
            out.append(f"{sid}: 章名（そのスライドが答える問い）がありません")
        if layout not in ("cover", "closing") and not (f.get("本文") or f.get("図表")):
            out.append(f"{sid}: 本文か図表のどちらかが必要です")
        if layout in ("diagram", "table", "chart") and not f.get("図表"):
            out.append(f"{sid}: layout が {layout} のときは図表（型と理由）が必要です")
        if layout in _BODY_LAYOUTS:
            for name in ("主役の図表", "読み手にさせたいこと"):
                if not f.get(name):
                    out.append(f"{sid}: {name}がありません")
    issues = _issues(md)
    if issues and not (3 <= len(issues) <= 6):
        out.append(f"論点は 3〜6 個にしてください（今は {len(issues)} 個）")
    run, prev = 0, None
    for s in slides:
        h = s["fields"].get("ヘッドメッセージ")
        if _layout(s["fields"]) not in _BODY_LAYOUTS or not isinstance(h, str):
            run, prev = 0, None
            continue
        t = sentence_type(h)
        run = run + 1 if t == prev and t != "その他" else 1
        prev = t
        if run == 3:
            out.append(f"{s['id']}: 隣り合う 3 枚のヘッドメッセージが同じ文型（{t}）です。文型を散らしてください")
    out.extend(f["message"] for f in consulting_findings(md, design))
    return out
