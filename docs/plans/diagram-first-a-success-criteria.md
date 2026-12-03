状態: 進行中

# 図解と成功条件（段階 A: 設計図の書式と R36・R37）実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 設計図に成功条件（K1…）を書かせ、原稿の各ページとの対応を `lint-script` と `consulting.evaluate` の R37 で検査し、R36（図の自立性。AI）を登録簿に足す。

**Architecture:** 検査は `script_lint.consulting_findings` に R37 の指摘を足す形で入れる。`lint` はその指摘を自動で拾い、`consulting.evaluate` は既存の仕組み（`_SCRIPT_PAGE_RULES`・資料全体の結果）で出す。`design.md` に「## 資料全体」がない 1 枚物は、検査しない（`_design_problems` と同じ扱い）。

**Tech Stack:** Python 3（標準ライブラリのみ。`script_lint.py`・`consulting.py`）、pytest、ruff。

**Spec:** `docs/spec/diagram-first-success-criteria.md`（この計画は、進め方の段階 A に当たる。B〜D は別の計画にする）

## 段階 A の範囲（設計書の区切りからの変更）

設計書は A で R37 だけを足し、R36 を C に置いていた。登録簿の ID が連続しなくなり（`R01〜{最後の ID}` の件数の検査も崩れる）、文書の件数を 2 回直すことになるので、**A で R36 と R37 を両方足す**。R36 の採点表は設計書の本文（流れの 4）のとおり全部書く。R36 は AI 判定なので、足した直後から、`finalize` は R36 の判定が済むまで止まる（create の 4.1 が登録簿の AI ルールを判定する既存の手順に乗る）。設計書の区切り（C に R36）は、この計画の最終タスクで直す。

## Global Constraints

- 登録簿は R01〜R37 の 37 件（R36＝AI・必須・ページごと、R37＝機械・必須・`where` は `script_lint`）。文書の件数は「37 件」。
- ID の並びは連続（`test_登録簿は_R01_から_R35_まで重複なくそろう` は R01〜R37 に直す）。
- コメント・コミットメッセージ・文書は日本語。コミットの type は英語（Conventional Commits）。行末は LF。
- `create` の SKILL.md は本文 6000 字・500 行以内（`tests/test_docs.py`）。詳細は `references/` に書き、SKILL.md は触らない。
- 検査は、`design.md` に「## 資料全体」の節があるときだけ働く（1 枚物と、`design` 未指定の `lint(md)` は検査しない）。
- 互換は設けない。`成功条件:` のない設計図は R37 で止まる（利用者の決定）。
- ruff・pytest は、リポジトリのルートで実行する（`ruff check`・`ruff format --check`・`pytest -q`）。

## Review Focus

- 「成功条件」を HTML コメント（`<!-- -->`）の中にだけ書いた設計図は、書いたことにしない（書き方の例を残す慣習があるため）。
- 原稿が存在しない成功条件（`成功条件: K9`）を指したときは、ページ側のエラーにする（黙って通さない）。
- 全ページが `成功条件: 付録` のとき、すべての成功条件が「紐づくページなし」になり、止まる。
- 求める決定の行にページ番号（`S02`）がないときは、「承認の成功条件が決定のページにある」検査を飛ばす（誤検知より見逃しを選ぶ）。
- 全角のコロン・カンマ・読点、箇条書きの `*`、太字（`**成功条件**`）でも読む（既存の `_design_problems` と同じ寛容さ）。
- `/pptx-maker:rules` で R37 を無効にしたとき、`evaluate` に R37 が出ない（`lint-script` の出力は変えない。R13 などの既存の扱いと同じ）。

---

### Task 1: 成功条件の解析と、設計図・資料全体の R37 検査

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/script_lint.py`（`_design_problems` の直前に追加。`consulting_findings` の末尾で呼ぶ）
- Test: `tests/test_success_criteria.py`（新規）

**Interfaces:**
- Produces（Task 2・3 が使う）:
  - `overall_section(design: str | None) -> str | None` — 「## 資料全体」の節の本文（`<!-- -->` を除いたもの）。節がなければ `None`。`_design_problems` の同じ処理をこの関数に置き換える（振る舞いは変えない）。
  - `success_criteria(design: str | None) -> list[dict]` — `{"id": "K1", "tag": "理解" | "承認" | "", "text": str}` の一覧。節・項目がなければ空。
  - `_success_findings(md: str, design: str | None) -> list[dict]` — `{"rule": "R37", "slide": "S03" | None, "message": str}`。`slide` が `None` は資料全体。`consulting_findings` の戻り値に足す。

- [ ] **Step 1: 失敗するテストを書く**（`tests/test_success_criteria.py`）。ヘルパー `_design(criteria: list[str], decision="4つの打ち手の一括承認（決定は S02 の 1 か所に書く）")` は、`tests/test_script_lint.py` の `_OVERALL` と同じ 5 項目に、`- 成功条件:` と、その下の `  - {criteria の各行}` を足した設計図の文字列を返す。`_md(pages: dict[str, dict])` は、S01 表紙と、`pages` の各本文ページ（`layout: content`・題・ヘッドメッセージ・章名・本文・主役の図表・読み手にさせたいこと・渡されたフィールド）を持つ原稿を返す。テスト名と主な assertion:
  - `test_成功条件が2個未満だと資料全体で指摘する`: K1 だけの設計図 → `"設計図: 成功条件が 1 個です（2 個以上。「- 成功条件:」の下に「  - K1 [理解] …」「  - K2 [承認] …」の形で 3〜5 個書く）"` が `lint` の出力にある。
  - `test_成功条件がない設計図も止まる`: `- 成功条件:` の行がない設計図 → 同じ形で「0 個です」。
  - `test_理解と承認のタグがないと指摘する`: `K1 [理解]`・`K2 [理解]` → `"設計図: 成功条件に [承認] がありません（読み手が何を承認できるかを 1 個以上、「K2 [承認] …」の形で書く）"`。`[理解]` も同様（文言は「何を共有できるか」「K1 [理解] …」）。
  - `test_成功条件に紐づくページがないと指摘する`: K1・K2 を定義し、全ページが `成功条件: K1` → `"設計図: 成功条件 K2 に紐づくページがありません（ページに「- 成功条件: K2」を書くか、設計図の成功条件を直す）"`。
  - `test_承認の成功条件が求める決定のページにないと指摘する`: 求める決定の行に `S02`、K2 [承認] が S03 だけ → `"設計図: [承認] の成功条件 K2 が、求める決定のページ（S02）に紐づいていません"`。求める決定の行に `S02` のような番号がなければ、この指摘は出ない。
  - `test_コメントの中の成功条件は書いたことにならない`: `<!-- - 成功条件:\n  - K1 [理解] x -->` だけの設計図 → 「0 個です」。
  - `test_書き方の揺れを読む`: 全角コロン `成功条件：`、`* ` の箇条書き、`**成功条件**:` のそれぞれで、K1・K2 が 2 個と数えられる（`success_criteria` の戻りの長さが 2）。
  - `test_資料全体の節がない設計図_1枚物は検査しない`: `lint(md, "## ページごと\n### S02 本文\n")` に R37 の指摘が出ない。`design=None` でも出ない。

- [ ] **Step 2: 失敗を確かめる** — `pytest tests/test_success_criteria.py -q` が、上のテストの `AttributeError` か assertion で失敗する。

- [ ] **Step 3: 実装する**。`overall_section`・`success_criteria`・`_success_findings`（資料全体の指摘だけ。ページごとの指摘は Task 2）を `script_lint.py` に書く。
  - 項目の読み方: `- 成功条件:`（コロンは全角も可。`*`・太字も可）の次の行から、字下げした `- ` の項目を、字下げのない行が来るまで集める。各項目は `K\d+` で始まり、続く `[理解]`・`[承認]`（全角の `［］` も可）をタグにする。
  - 資料全体の指摘は、成功条件の数・タグ・「紐づくページなし」・「承認の成功条件が決定のページにない」の 4 種。ページ側の `成功条件` は、`parse(md)` の `fields["成功条件"]` を、カンマ・読点（`,，、`）と空白で分けて読み、`付録` は紐づけに数えない。求める決定のページは、設計図の `求める決定` の行にある最初の `S\d{2}`。
  - `consulting_findings` は、設計図に資料全体の節があるときだけ `_success_findings` の結果を足す。
  - 既存のテストが落ちたら（`design` に資料全体を持つ `tests/test_script_lint.py` の `_OVERALL` の利用箇所、`tests/test_review_page_color.py`）、その設計図に最小の成功条件（K1 [理解]・K2 [承認] と、原稿側の紐づけ）を足して通す。振る舞いを変えるテストは書き換えない。

- [ ] **Step 4: 通ることを確かめる** — `pytest tests/test_success_criteria.py tests/test_script_lint.py tests/test_review_page_color.py -q` がすべて通る。

- [ ] **Step 5: コミット**

```bash
git add plugins/pptx-maker/pptx_maker/script_lint.py tests/
git commit -m "feat: 設計図の成功条件を読み、資料全体の R37 を検査する"
```

---

### Task 2: ページごとの R37 検査（成功条件・図だけで伝わること・図表・図の設計）

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/script_lint.py`（`_success_findings` にページの検査を足す。定数 `PICTURE_KINDS` を足す）
- Test: `tests/test_success_criteria.py`

**Interfaces:**
- Consumes: Task 1 の `overall_section`・`success_criteria`・`_success_findings`。
- Produces: `PICTURE_KINDS: tuple[str, ...] = ("traffic-flow", "network", "failure", "annotate", "proportion-bar", "impact-timeline", "layers-bandwidth", "path-overlay", "payback-curve", "自由")`（`絵/<種類>` に書ける名前。追加 5 本の見本ファイルは段階 C で作る）。

- [ ] **Step 1: 失敗するテストを書く**（同じファイル）。本文ページ S02 の `fields` を変えて、`lint` の出力を確かめる。
  - `test_本文ページに成功条件がないと指摘する`: S02 に `成功条件` なし → `"S02: 成功条件がありません（「- 成功条件: K1,K2」の形で書く。付録なら「- 成功条件: 付録」）"`。付録の印（`成功条件: 付録`）なら出ない。表紙・区切り・裏表紙には出ない。
  - `test_存在しない成功条件を指すと指摘する`: `成功条件: K9` → `"S02: 成功条件 K9 は設計図にありません"`。
  - `test_図だけで伝わることがないと指摘する`: 本文ページに欄がない → `"S02: 図だけで伝わること（1 文）がありません"`。付録のページにも必要。
  - `test_絵のページには図の設計が要る`: `図表: 絵/network — …` で `図の設計` なし → `"S02: 図表が絵/ のページには「図の設計」（主張の種類・選んだ表現・理由）が必要です"`。`図の設計` があれば出ない。`図表: 絵/自由 — …` も同じく `図の設計` が要る。
  - `test_絵の種類名は決まった集合だけ`: `絵/ふしぎ` → `"S02: 絵の種類 'ふしぎ' は使えません（traffic-flow, network, failure, annotate, proportion-bar, impact-timeline, layers-bandwidth, path-overlay, payback-curve, 自由）"`。`絵/自由`・`絵/payback-curve` は通る。
  - `test_文字のみの図表は止める`: `図表: 文字のみ — …`・`図表: 箇条書き — …` → `"S02: 図表が「文字のみ」「箇条書き」です。図・表・グラフにするか、「図表: なし（理由: …）」と書いてください"`。`図表: なし（理由: 定義の説明だけのため）` は通る。
  - `test_自由設計の図表は今までどおり通る`: `図表: 自由設計 — …`・`図表: 表 — …`・`図表: グラフ/waterfall — …` は、図表についての指摘が出ない。

- [ ] **Step 2: 失敗を確かめる** — `pytest tests/test_success_criteria.py -q` が、新しいテストで失敗する。

- [ ] **Step 3: 実装する**。`_success_findings` に、本文ページ（`_BODY_LAYOUTS`）ごとの検査を足す。`図表` は文字列の先頭で見る（`絵/` で始まる・`文字のみ`／`箇条書き` で始まる）。`図表` の値がリストのとき（サブリスト書き）は文字列にそろえてから見る（`_text` を使う）。
  - 既存の `tests/test_script_lint.py` のサンプル検査（`assets/sample/script.md` に `design=None` で `lint` する）は、設計図を渡さないので影響しない。`assets/sample/design.md` を使うテスト（`pytest -q` で落ちたもの）は、サンプルの設計図に成功条件 3 個（K1 [理解]・K2 [理解]・K3 [承認]）を足し、サンプルの原稿の各本文ページに `成功条件`・`図だけで伝わること` を足して通す。サンプルは架空の会社の見本で、内容は既存の主張に合わせる。

- [ ] **Step 4: 通ることを確かめる** — `pytest -q` 全体が通る。`ruff check` と `ruff format --check` も通る。

- [ ] **Step 5: コミット**

```bash
git add plugins/pptx-maker tests/
git commit -m "feat: 原稿のページごとの R37（成功条件・図だけで伝わること・図の設計）を検査する"
```

---

### Task 3: 登録簿に R36・R37 を足し、`evaluate` に出す

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/consulting.py`（`RULES` の末尾に R36・R37。`_AI_PAGE_RULES` に `"R36"`。`_SCRIPT_PAGE_RULES` に `"R37"`。`evaluate` の資料全体の結果。モジュールの docstring の「R01〜R35」）、`plugins/pptx-maker/pptx_maker/rulebook.py`（docstring の `R01〜R35`）
- Test: `tests/test_consulting.py`、`tests/test_docs.py`、`tests/test_success_criteria.py`

**Interfaces:**
- Consumes: Task 1・2 の `script_lint.consulting_findings`（R37 の指摘。`slide` が `None` は資料全体）。
- Produces: 登録簿の R36・R37。`evaluate` の `deck` に R37 の資料全体の結果、`pages[nn]["deck_rules"]` に R37 のページごとの結果。

- [ ] **Step 1: 失敗するテストを書く**。
  - `tests/test_consulting.py`: `test_登録簿は_R01_から_R35_まで重複なくそろう` を `range(1, 38)`（名前も R37 まで）に直す。`test_検査を実装する8件の区分と場所が固定どおり` の `len(others) == 27` を 29 にする。`rows` の件数の検査のコメント（`# R01〜R35`）も R37 に直す。
  - `tests/test_success_criteria.py` に、`evaluate` のテストを足す（`tests/test_consulting.py` の作業フォルダを作るヘルパーに倣う。成功条件つきの `design.md` と `script.md` を書く）:
    - `test_evaluate_は資料全体の_R37_をdeckに出す`: 成功条件が足りない設計図 → `deck` に `rule == "R37"`・`status == "ng"` の項目がある。そろっていれば `status == "ok"`。
    - `test_evaluate_はページごとの_R37_を出す`: `成功条件` のない本文ページ S02 → `pages["02"]["deck_rules"]` に R37 の ng。
    - `test_R36_はページごとのAI判定で_判定がなければ_pending`: `pages["02"]["deck_rules"]` に `rule == "R36"`・`status == "pending"`・`by == "AI"`。
    - `test_R37_を無効にすると_evaluate_に出ない`: `rulebook` の上書き（`overrides: {"R37": {"enabled": false}}`）を `home` の `rules/custom.json` に書く → `deck` にも `deck_rules` にも R37 がない。
  - `tests/test_docs.py`: `test_文書とコードの鉄板ルールの件数が登録簿と一致する` は、`last` が R37 になるので、Step 3 の文書の更新で通る（テストの書き換えは不要）。

- [ ] **Step 2: 失敗を確かめる** — `pytest tests/test_consulting.py tests/test_success_criteria.py tests/test_docs.py -q` が失敗する。

- [ ] **Step 3: 実装する**。
  - `RULES` の末尾に足す（`_m`・`_ai` を使う）。R36: `_ai("R36", "図の自立性", "必須", "本文と注釈を隠しても、ヘッドと図だけで、主張・比較の基準・判断材料が分かる。", rubric)`。`rubric` は、`R35` と同じ形式（ok・warn・ng・証拠の 4 行）で、設計書の「流れ」4 の R36 の採点表（図だけで分かるか。分からない要素を挙げる。表現がそのページの主張の種類に合っているか。見本の構図をなぞっていないか）を書く。R37: `_m("R37", "成功条件との対応", "必須", "script_lint", "設計図の成功条件（[理解]・[承認]）と、各ページの対応を確かめる。…")`（description は、検査する 7 項目を 1 文にまとめる）。
  - `evaluate`: R37 の資料全体の指摘（`slide is None`）を `deck` に足す。設計図に資料全体の節があって指摘がなければ `ok`。節がなければ出さない。ページ側は `_SCRIPT_PAGE_RULES` に `"R37"` を足し、`applicable["R37"]` は「設計図に資料全体の節がある」にする。`R37` が無効なら、どちらも出さない（既存の `on(rid)` の扱い）。
  - 文書: `plugins/pptx-maker/references/consulting-rules.md` の「35 件（R01〜R35）」を「37 件（R01〜R37）」にし、表に R36・R37 の行を足し（`test_文書の表と登録簿は…一致する` が列を検査する）、AI の採点表の節に R36 を足す（R35 の節に倣う。AI のルールの件数も 15 → 16 にし、ページごとのルールの列挙に R36 を足す）。`R37` は機械の一覧にも足す。`README.md` の「35 件」2 か所、`docs/images/overview.svg` の「35 件」、`CLAUDE.md` の「R01〜R35」「15 件」などの数、`plugins/pptx-maker/skills/rules/SKILL.md` の「R01〜R35」を、37 件・16 件に直す。数は `grep -rn "35 件\|R01〜R35\|15 件" README.md CLAUDE.md docs plugins` で洗い出して直す（`docs/spec/`・`docs/plans/archive/` の過去の記述は直さない）。

- [ ] **Step 4: 通ることを確かめる** — `pytest -q` 全体と、`ruff check`・`ruff format --check` が通る。

- [ ] **Step 5: コミット**

```bash
git add plugins/pptx-maker README.md CLAUDE.md docs/images tests/
git commit -m "feat: 登録簿に R36（図の自立性）と R37（成功条件との対応）を足す"
```

---

### Task 4: 設計図の書式の文書（design-script.md）と、完了条件

**Files:**
- Modify: `plugins/pptx-maker/references/design-script.md`、`docs/spec/diagram-first-success-criteria.md`（A の区切りの直し）、`docs/README.md`
- Create: `docs/adr/0005-success-criteria-gate-purpose-fit.md`
- Test: `tests/test_docs.py`（既存の検査が通ることを確かめる。新しいテストは足さない）

**Interfaces:** なし（文書のみ）。

- [ ] **Step 1: `design-script.md` を直す**。「設計図」の節に、次を足す（SKILL.md は触らない）。
  - 資料全体に `成功条件:` を書く。3〜5 個、`K1`… の番号と `[理解]`・`[承認]` のタグ（各 1 個以上）。書式は、Task 1 のテストの形（`- 成功条件:` の下に字下げした `- K1 [理解] …`）。`lint-script` が読む書き方と、エラー文の例を 1 つ載せる。
  - 求める決定の行に、決定を書くページの番号（`S02`）を書く（[承認] の紐づけの検査が読む）。
  - 台帳に「成功条件」の列を足す（ページごとに `K1,K2` か `付録`。読むための記録で、検査は原稿のページの `成功条件` を読む）。
  - 目的に効かない素材の扱い（付録行き・削除）を、設計図に 1 行ずつ書く。
  - 「原稿」の節の項目に、本文ページの `成功条件`（`K1,K2` か `付録`）・`図だけで伝わること`（1 文）・`図表`（`絵/<種類>`・`絵/自由`・型・`なし（理由: …）`。「文字のみ」「箇条書き」は書けない）・`絵/*` のときの `図の設計`（主張の種類・選んだ表現・理由）を足す。`絵/<種類>` の種類名の一覧は `PICTURE_KINDS` と同じにする。
  - 読む鉄板ルールの範囲「R01〜R35」を「R01〜R37」にする（文書の別の箇所の件数も、Task 3 の `grep` で直しきれていなければ直す）。

- [ ] **Step 2: ADR を書く**（`docs/adr/0005-success-criteria-gate-purpose-fit.md`）。先頭は `状態: 採用`。題は「目的を成功条件に分け、ページとの対応を `lint-script` で止める」。決めたこと（成功条件・R37 を原稿の検査で止める。互換は設けない。R36 を A で足す）と、理由（目的は空欄しか検査されず、できあがりが目的とずれたため）、退けた案（R35 の AI 判定だけに任せる。互換のために warn にとどめる）を、各数行で書く。

- [ ] **Step 3: 設計書の区切りを直す**（`docs/spec/diagram-first-success-criteria.md` の「進め方（案）」の A・C と「35 件 → 37 件」の行）。A に「R36 の登録簿への追加と採点表」を足し、C から R36 を外す（C は R35 の採点表の追記と、R36 の採点表の見本への言及だけ）。件数の行は「A で 37 件にする」に直す。

- [ ] **Step 4: 台帳を直す**（`docs/README.md`）。ADR の表に `adr/0005-success-criteria-gate-purpose-fit.md` を足し、実装計画の表の「進行中の計画はない」を、この計画（`plans/diagram-first-a-success-criteria.md`）の行に置き換える。

- [ ] **Step 5: 検証して完了する** — `pytest -q` 全体と `ruff check`・`ruff format --check` が通る。この計画の先頭の `状態: 進行中` を `状態: 完了` にし、`docs/plans/archive/` へ移し、台帳の実装計画の表から外す（「進行中の計画はない」に戻す）。

- [ ] **Step 6: コミット**

```bash
git add docs plugins/pptx-maker/references
git commit -m "docs: 設計図の成功条件の書式と ADR 0005 を足し、段階 A を完了する"
```
