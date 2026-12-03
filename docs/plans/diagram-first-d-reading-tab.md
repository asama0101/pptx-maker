状態: 進行中

# 図解と成功条件（段階 D: 「図読み」タブ・成功条件の表示・自由設計の確認）実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 案の選択ページに「図読み」タブを足し、本文と注釈を隠してヘッドと図だけを順に並べて、利用者が承認できるかを確かめられるようにする。各ページのルール表示に、紐づく成功条件と `図だけで伝わること` を出す。見本にも対応表にもない題材 3 件で `絵/自由` の図を作り、結果を `docs/diagram-free-check.md` に残す。

**Architecture:** `consulting.vertical_reading` の戻り値に、ページごとの `fig`（図だけで伝わること）・`ks`（紐づく成功条件の番号）と、資料全体の `criteria` を足す。`candidates.variant_meta` に `visual`（R17 と同じ「主役の図表があるか」）を足す。`review_page.py` の JavaScript が、タブ「図読み」を描く（隠す対象は、`data-role` が `body`・`caption` の `pp-text` だけ。選んだ案を、既存の Shadow DOM の枠で描き、隠す CSS を足す）。状態を載せる変数・ID・クラスは `rv-`・`--rv-` の接頭辞。`final.html` には足さない。

**Tech Stack:** Python 3、`review_page.py` 内の JavaScript、pytest（Playwright のテストは `@pytest.mark.slow`）、ruff。

**Spec:** `docs/spec/diagram-first-success-criteria.md`（進め方の段階 D。「流れ」の 5、「受入条件」の (f)・(i)、「実装者の判断に任せる点」の「図読み」の線引きと (i) の確認）。段階 A〜C の計画は `docs/plans/archive/`。

## Global Constraints

- 図読みで隠すのは、`data-role` が `body`・`caption` の `pp-text` だけ。題・ヘッドメッセージ（`title`・`lead`）と、それ以外の部品（`pp-shape`・`pp-line`・`pp-picture`・`pp-chart`・`pp-table`・`pp-image` と、その中の文字）は残す。
- 図があるかは、R17 と同じ判定（`candidates._has_main_visual`）。ないページは、枠を出さず「図なし」と表示する。
- 図読みは表示だけ。選択・コメント・承認・指紋・`check`・「Claude に渡す」の JSON は変えない。
- `final.html`・`build` の出力には何も足さない。
- ページ側の変数・ID・クラスは `rv-`・`--rv-` の接頭辞（スライドのテーマと同名にしない）。
- `script.md` がない・読めないとき（`RV` が `null`）は、タブを出さない（今のルール表示と同じ）。
- 本文のページだけが対象（表紙・区切り・裏表紙は、縦読みと同じ行に出ない）。
- コメント・コミットメッセージ・文書は日本語。コミットの type は英語。行末は LF。`PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` と `.venv/Scripts/python.exe -m ruff check plugins tests`・`ruff format --check plugins tests` はリポジトリのルートで実行する（ruff の行の長さは表示幅 120）。

## Review Focus

- 本文と注釈だけが隠れ、題・ヘッドメッセージと図の部品（絵・グラフ・表・図形）は残る。図の中の文字（絵の SVG・表のセル・図形の中の文字）は隠れない。
- 隠した文字は、見た目だけ隠す（編集モードの本文の文字やタブ「案の選択」には影響しない）。タブを往復しても、選んだ案・編集・承認の状態が変わらない。
- 選んだ案が変わる（案を選び直す）と、図読みの絵も新しい案に変わる。案が未選択のページは、最初の案を見せず「案が未選択」と出す。
- 図がない案（R17 が ng の案）は「図なし」と出る。
- 成功条件の表示: 紐づく成功条件が設計図にない番号でも、落ちずに番号だけを出す。付録のページは「付録」と出す。成功条件のない設計図でも、タブは落ちない。
- `RV` が `null` のとき、タブも表示も出ず、今までの画面のまま。

---

### Task 1: ページごとの成功条件・図だけで伝わること・図の有無のデータを出す

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/consulting.py`（`vertical_reading`）、`plugins/pptx-maker/pptx_maker/candidates.py`（`variant_meta`）
- Test: `tests/test_consulting.py`（`vertical_reading`）、`tests/test_candidates.py`（`variant_meta`。なければ `tests/test_consulting.py` に足す）

**Interfaces:**
- Consumes: `script_lint.success_criteria(design)`・`script_lint._page_links(fields)`（段階 A）・`script_lint.parse`・`candidates._has_main_visual`。
- Produces:
  - `vertical_reading(work)["rows"][i]` に `fig: str`（`図だけで伝わること`。なければ空）と `ks: list[str]`（紐づく成功条件の番号。付録は `["付録"]`。なければ空）を足す。
  - `vertical_reading(work)["criteria"]: list[{"id", "tag", "text"}]`（設計図の成功条件。設計図がない・成功条件がなければ空）。
  - `variant_meta(html)["visual"]: bool`（`_has_main_visual(html)`）。

- [ ] **Step 1: 失敗するテストを書く**。
  - `test_縦読みの行に図だけで伝わることと成功条件の番号が入る`: 成功条件 K1,K2 と、`成功条件: K1,K2` と `図だけで伝わること: …` を持つ本文ページの作業フォルダで、`rows[0]["fig"]` と `rows[0]["ks"] == ["K1", "K2"]`、`criteria` が `[{"id": "K1", "tag": "理解", "text": …}, …]`。
  - `test_付録のページは_ks_が付録になる`: `成功条件: 付録` のページの `ks == ["付録"]`。
  - `test_設計図に成功条件がなくても_縦読みは落ちない`: `design.md` なしで `criteria == []`、`ks` と `fig` は空でもよい。
  - `test_variant_meta_の_visual_は主役の図表の有無`: 文字だけの断片は `visual is False`、絵・グラフ・表・図形で組んだ図は `True`。
- [ ] **Step 2: 失敗を確かめる** — `pytest tests/test_consulting.py tests/test_candidates.py -q -k "縦読み or visual"` が、キーの不足で失敗する。
- [ ] **Step 3: 実装する**。`vertical_reading` の行に `fig`・`ks` を足し、`criteria` を戻り値に足す。`variant_meta` に `visual` を足す。
- [ ] **Step 4: 通ることを確かめる** — 同じコマンドと `tests/test_review_page_*.py`（`rv-data` の形を見るテスト）が通る。
- [ ] **Step 5: コミット** — `feat: 縦読みのデータにページごとの成功条件と図だけで伝わることを足す（図解と成功条件 段階 D）`

### Task 2: 案の選択ページに「図読み」タブを足す

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/review_page.py`（タブのボタン・パネル・CSS・JS: `goTab`・`renderReading`）
- Test: `tests/test_review_page_reading.py`（新規。`test_review_page_gate.py` の `_open` と同じ作り）

**Interfaces:**
- Consumes: Task 1 の `RV.vertical.rows[].fig/ks`・`RV.vertical.criteria`・`RV.meta[nn][k].visual`、既存の `frame(nn, k)`・`shown(nn)`・`goPage`・`tabs`・`goTab`。
- Produces: タブ `data-tab="reading"`（表示は「図読み」。`#rv-tab-reading`、パネル `#rv-reading`）。ページごとのカード `.rv-read-card`（見出し: `S02` ＋題＋ヘッドメッセージ。選んだ案の枠。その下に `図だけで伝わること`）。本文と注釈を隠す CSS は、図読みの枠にだけ効かせる（`rv-reading` クラスを枠に付け、Shadow DOM の中の `.pp-text[data-role="body"]`・`.pp-text[data-role="caption"]` を `visibility:hidden`）。図がない案・案が未選択のカードは枠を出さず、「図なし」「案が未選択」と出す。カードの見出しを押すと、そのページへ移る（`goPage`）。

- [ ] **Step 1: 失敗するテストを書く**（`slow`）。`SCRIPT`・断片は `tests/test_review_page_checks.py` のものを使う。
  - `test_図読みタブは本文と注釈を隠してヘッドと図だけを見せる`: 本文（`data-role="body"`）・注釈（`caption`）の文字と、題・ヘッド・絵（SVG の文字）を持つ案を選び、タブ「図読み」を開く。枠の中で、本文・注釈の文字が見えず（`visibility` が `hidden`）、題・ヘッド・絵の文字は見える。
  - `test_図読みタブは図のない案を図なしと出す`: 文字だけの案を選んだページは、枠がなく「図なし」と出る。
  - `test_図読みタブは未選択のページに案が未選択と出す`: 案を選んでいないページは「案が未選択」。
  - `test_図読みタブは選んだ案に追従し_往復しても状態が変わらない`: 案を選び直すと図読みの枠の案が変わる。「案の選択」「図読み」を往復しても `S[nn]` の選択・承認の状態が変わらない（承認のボタンの状態で確かめる）。
  - `test_図読みタブはルール表示がないときは出ない`: `script.md` がないとき、タブのボタンも出ない（今のタブと同じ）。
- [ ] **Step 2: 失敗を確かめる** — `pytest tests/test_review_page_reading.py -q` が、タブがなくて失敗する。
- [ ] **Step 3: 実装する**。`_PAGE` に、タブのボタン（`#rv-tab-reading`）とパネル（`#rv-reading`）を足し、`tabs` に `reading` を足す。`goTab` から `renderReading()` を呼ぶ。枠は `frame(nn, k)` の流れで作る（`flush` が Shadow DOM に入れる。`flush` の対象はタブを開いた時に足すので、`renderReading` の最後で `flush()` を呼ぶ）。隠す CSS は、図読みの枠のホストにだけ効くよう、Shadow DOM の `<style>` ではなく `rv-reading` を付けた枠の中に `<style>` を足して書く（既存の編集モードの枠〔`rvbig`〕には足さない）。
- [ ] **Step 4: 通ることを確かめる** — `pytest tests/test_review_page_reading.py tests/test_review_page_*.py -q` が通る。
- [ ] **Step 5: 目で確かめる** — 5 本の絵の見本とサンプル（`assets/sample/`）で `review-page` を作り、図読みタブを Playwright で開いて、スクリーンショットを見る。本文・注釈だけが消えて、絵の中の文字が残っている。
- [ ] **Step 6: コミット** — `feat: 案の選択ページに図読みタブを足す（図解と成功条件 段階 D）`

### Task 3: 「このページのルール」に成功条件と図だけで伝わることを出す

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/review_page.py`（`prules`・図読みのカード）
- Test: `tests/test_review_page_reading.py`

**Interfaces:**
- Consumes: Task 1・2。
- Produces: 各ページの「このページのルール」の開閉部分の先頭に、`紐づく成功条件`（`K1 [理解] …` の行。設計図にない番号は番号だけ。付録は「付録」）と `図だけで伝わること`（1 文）の行を出す（`rv-prules-goal`）。図読みのカードにも同じ 2 行を出す。R36・R37 の行は、すでに表に出る（ルール一覧と同じ結果）ので、足さない。

- [ ] **Step 1: 失敗するテストを書く**（`slow`）。
  - `test_このページのルールに紐づく成功条件と図だけで伝わることが出る`: ページの開閉部分に `K1 [理解] …` と `図だけで伝わること` の文が出る。
  - `test_成功条件が設計図にない番号でも落ちない`: 原稿に `成功条件: K9`（設計図に K9 なし）のページで、`K9` だけが出て、ページがエラーなく開く（`pageerror` がない）。
  - `test_付録のページは付録と出る`。
- [ ] **Step 2: 失敗を確かめる** — `pytest tests/test_review_page_reading.py -q -k "成功条件 or 付録"` が失敗する。
- [ ] **Step 3: 実装する**。`prules` の `el` の先頭に、成功条件の行を足す（`RV.vertical.criteria` から番号で引く）。図読みのカードにも、同じ関数で作った要素を足す。
- [ ] **Step 4: 通ることを確かめる** — `pytest tests/test_review_page_reading.py tests/test_review_page_*.py -q` が通る。
- [ ] **Step 5: コミット** — `feat: ページのルール表示に紐づく成功条件と図だけで伝わることを出す（図解と成功条件 段階 D）`

### Task 4: 自由設計の確認（受入条件 (i)）と文書

**Files:**
- Create: `docs/diagram-free-check.md`
- Modify: `plugins/pptx-maker/references/review-flow.md`・`CLAUDE.md`・`README.md`（案の選択ページの説明にタブ「図読み」）、`docs/development.md`（必要なら）、`docs/README.md`（台帳。計画の完了とアーカイブ）
- Test: `tests/test_docs.py`（文書の整合が既存のテストで見られる範囲）

**Interfaces:**
- Consumes: 段階 A〜C の成果（成功条件・`絵/自由`・`図の設計`・R36）、Task 2・3 のタブ。
- Produces: `docs/diagram-free-check.md` — 見本にも対応表にもない 3 題材（容量計画・体制と役割・契約条件の比較）の表。列は「題材・主張の種類・`図の設計`（選んだ表現と理由）・できた図の見た目の確認・R36 の判定（Claude が採点表で判定した結果と、図読みで見た所見）」。

- [ ] **Step 1: 3 題材の図を作る**。使い捨ての作業フォルダ（`%TEMP%` 以下）で、題材ごとに `design.md`（成功条件つき）・`script.md`（`図表: 絵/自由`・`図の設計`・`図だけで伝わること`）・断片 2〜4 案を書き、`lint-script` が終了コード 0、`candidates.collect` が通ることを確かめる。図は `picture-craft.md` の「図の設計の手順」で設計する（見本の構図をなぞらない）。素材に数字がないので、数値は `xx`。
- [ ] **Step 2: 見た目と R36 を確かめる** — `review-page` を作って図読みタブを開き（Playwright）、スクリーンショットで、本文と注釈を隠しても主張・比較の基準・判断材料が分かるかを見る。R36 の採点表で判定し、`rule-review-import` で記録する。`finalize` までは通さなくてよい（ゲートの動作は段階 B で確認済み）。
- [ ] **Step 3: 結果を文書にする** — `docs/diagram-free-check.md` に表を書く。直した点（作法・採点表の不足）があれば、`picture-craft.md` などを直して、その旨を書く。
- [ ] **Step 4: 文書を合わせる** — `review-flow.md`・`CLAUDE.md`・`README.md` の案の選択ページの説明に、タブ「図読み」（本文と注釈を隠し、ヘッドと図だけを見る）と成功条件の表示を足す。README は 140 行以内、`test_docs.py` の制約を守る。
- [ ] **Step 5: 台帳を合わせる** — 計画を `docs/plans/archive/` へ移し、状態を「完了」にして、`docs/README.md` の「進行中の計画」を直す（確認の文書は台帳に載せない）。
- [ ] **Step 6: 全体を確かめる** — `ruff check`・`ruff format --check`・`pytest -q`（約 4 分）が通る。
- [ ] **Step 7: コミット** — `docs: 自由設計の確認の結果と図読みタブの説明を書く（図解と成功条件 段階 D）`
