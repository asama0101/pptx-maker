状態: 進行中

# スライドの並べ替え・削除（段階 1: 部品の移動の廃止と文言編集の修正）実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 案の選択ページの編集モードから、部品の位置・大きさの編集（ドラッグ・ハンドル・矢印キー・`left`/`top`/`width`/`height` の受け渡し）をなくし、文言のダブルクリック編集がその場で戻る不具合を直す。取り消しの理由を見える形にし、編集がそのブラウザにだけ保存されることをページに出す。

**Architecture:** Python 側は `fragedit` が `text` だけを受け付け、位置・大きさが来たら専用のエラーで断る（`choices-import` は `fragedit.validate` を通すので、同じ文言で全件エラーになる）。ページの JS は、選択の印・ドラッグ・ハンドル・矢印キーの処理と、`left`/`top`/`width`/`height` を持つ編集の状態を消し、古い `localStorage` の下書きの位置項目を `cleanEdits` で捨てる。文言編集は、Enter を改行にせず確定として扱い、全部消した確定は元の文言へ戻して理由を見える形で出す。

**Tech Stack:** Python 3、`review_page.py` 内の JavaScript、pytest（Playwright のテストは `@pytest.mark.slow`）、ruff。

**Spec:** `docs/spec/slide-reorder-delete.md`（進め方の段階 1。「流れ」の 4・5、受入条件 (h)・(i)・(k)・(l)。段階 2・3 は別の計画）。

## Global Constraints

- 位置・大きさ（`left`・`top`・`width`・`height`）の編集は、ページからも `fragedit`・`choices-import` からも受け付けない。エラーの文言は「位置・大きさの編集は廃止しました。文言だけを渡してください」。
- 文言のダブルクリック編集（`text`）は、今までの動作（`S[nn].edits`・「Claude に渡す」の `pages[nn].edits`・`ef`・`on_text_edit` による `deck` の判定の削除）を変えない。
- 位置の編集を捨てても、文言の下書きは残す（古い `localStorage` の項目から `left`/`top`/`width`/`height` だけを取り除き、`text` だけの項目が残れば残す。`text` のない項目は消す）。
- 図読みタブ（`.rv-reading`）の枠は、編集の印も受け付けない状態のまま（`wireEdit` は `rvbig` だけ）。
- ページ側の変数・ID・クラスは `rv-`・`--rv-` の接頭辞。`final.html` には何も足さない。
- コメント・コミットメッセージ・文書は日本語。コミットの type は英語。行末は LF。`PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` と `.venv/Scripts/python.exe -m ruff check plugins tests`・`ruff format --check plugins tests` を通す（全体は約 4 分。バックグラウンドで実行する）。

## Review Focus

- マウスが少しずれたまま（`pointermove` が 1 回でも出る）ダブルクリックしても、文言の編集が始まり、直した文言が残り、位置は変わらない（`left`・`top` が保存されない）。固定の部品（`data-chrome`）でも同じ。
- 古い `localStorage` の編集の下書き（`left`・`top` を含む）を開いたとき、その項目だけ捨てられ、文言が残る。ページがエラーを出さない。
- Enter で改行しても段落を足さず、確定として扱われる（`text` が確定し、断片の構造は変わらない）。
- 文字をすべて消して確定すると、元の文言へ戻り、「取り消しました（理由）」が部品の近くに出て、数秒で消える。
- 編集済みのページの「元に戻す」・承認が外れる動作・編集ありのページの一括承認の除外は、変わらない。

---

### Task 1: `fragedit`・`choices-import` が位置・大きさの編集を断る

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/fragedit.py`（`_check`・`apply`・`_GEOMETRY` の使い方）
- Test: `tests/test_fragedit.py`、`tests/test_choices_edits.py`、`tests/test_edit_e2e.py`

**Interfaces:**
- Produces: `fragedit.validate(html, items)` は、`left`・`top`・`width`・`height` のキーがあると、要素ごとに `位置・大きさの編集は廃止しました。文言だけを渡してください` のエラーを返す。`fragedit.apply` は `text` だけを書き換える。`_GEOMETRY` は、断るためのキー名の一覧として残る（`_DECL`・`Part.style_value` で位置の値を書き換える処理は削除する）。
- Consumes: なし。

- [ ] **Step 1: 失敗するテストを書く（RED）**
  - `tests/test_fragedit.py`: `test_validate_位置と大きさは廃止のエラーで断る` — `FRAG` の要素 1 に `{"left": 100}`・`{"width": 1}`・`{"top": 1, "text": ["a", "b"]}` を渡すと、どれも `validate` のエラーに「位置・大きさの編集は廃止しました」を含む。要素 0（題）に `{"left": 1}` を渡しても、固定部分のエラーではなく、同じ廃止のエラーになる。`test_apply_位置とサイズだけ書き換える` は削除し、`test_apply_位置を渡すと_ValueError`（廃止の文言）に置き換える。
  - 同じファイルの位置を使う既存のテスト（パラメータ化の `{0: {"left": 1}}` など、`test_改行コードと_BOM_を保つ`、`test_開始タグの属性に…`）は、`text` だけを使う形に直す。`apply` の `text` の直し（`test_apply_文言を書き換えエスケープする` など）は変えない。
  - `tests/test_choices_edits.py`: 位置を使う `edits` の項目を `text` に直す（`test_edits_断片に書き戻し承認を外す` の期待は文言だけの書き換えにする）。`test_edits_位置だけの直しは_deck_の_AI_判定を残す` は削除する。新しく `test_edits_位置と大きさを含むと全件断り何も書かない`: `{"R2": {"ef": ef, "items": {"1": {"left": 100, "text": ["新A", "本文 B"]}}}}` を渡すと、終了コード 2、出力に「位置・大きさの編集は廃止しました」、断片・選択が元のまま。
  - `tests/test_edit_e2e.py`: `PATCH` から `left`・`width` を除き（`{"text": [NEW_TEXT]}`）、PPTX の位置の確認を削除して、文言が PPTX に出ることだけを確かめる。
- [ ] **Step 2: 失敗を確かめる** — Run: `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_fragedit.py tests/test_choices_edits.py` / Expected: 新しいテストが FAIL（廃止のエラーが出ない）。
- [ ] **Step 3: 実装** — `fragedit._check` の `elif key in _GEOMETRY:` の分岐を、廃止のエラーを 1 件返す形に置き換える（同じ要素に複数のキーがあっても、廃止のエラーは 1 件）。`apply` から `geo` の処理と、使われなくなった `_DECL`・`Part.style_value` の位置の値の処理を削除する（`parts` が `style` を読む処理は、`partsOf` と番号の数え方の一致のため残す）。
- [ ] **Step 4: 通ることを確かめる** — Run: 上と同じ + `tests/test_edit_e2e.py`（slow）/ Expected: PASS。
- [ ] **Step 5: コミット** — `git commit -m "feat: 位置・大きさの編集を fragedit と choices-import で断る（スライドの並べ替え・削除 段階 1）"`

### Task 2: ページの編集モードから部品の移動・大きさの編集を消す

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/review_page.py`（`GEO`・`caps`・`decorate`・`select`・`wireEdit` のドラッグ・ハンドル・`pointermove`・`dragEnd`・矢印キー・`SEL`・`DRAG`・`EDITCSS` の `rv-sel`/`rv-box`/`rv-handle`・`setEdit`・`paint` の位置の反映・`cleanEdits`）
- Test: `tests/test_review_page_edit_ui.py`、`tests/test_review_page_edit_state.py`

**Interfaces:**
- Consumes: Task 1（Python 側の拒否）。
- Produces: `window.__rvEdit.set(nn, k, i, patch)` は `text` だけを受ける（`left` などが来ても無視する）。`cleanEdits(nn, e)` は、各項目から `left`/`top`/`width`/`height` を取り除き、`text` が残る項目だけを返す。編集モードの部品の操作は、ダブルクリックの文言編集だけ。

- [ ] **Step 1: 失敗するテストを書く（RED）**
  - `tests/test_review_page_edit_ui.py`: `test_少しずれたダブルクリックでも文言が直り位置は変わらない` — 編集モードで `BODY` の中心で `mouse.down`・1px 動かす・`up`・続けて `dblclick`（ずれありで 2 回目のクリックを含める）してから、文字を直して範囲外をクリックし、「Claude に渡す」の `edits` が `text` だけで `left`/`top` を含まず、画面の文言が直ったまま。`data-chrome` の題（`TITLE`）でも同じ。ずれなしのダブルクリックの既存テスト（`test_ダブルクリックで文言を直し確定する`）も残す。`test_部品を押しても選択の印もハンドルも出ない`: 編集モードで `BODY` を押しても、`.rv-sel`・`.rv-handle` が Shadow DOM の中に 0 件。`test_矢印キーを押しても何も変わらない`: 押したあと `edits` が空。
  - `tests/test_review_page_edit_state.py`: `test_古い下書きの位置の項目は捨てて文言だけ残す` — `localStorage` に `edits: {R2: {ef, items: {"1": {left: 100, text: [...]}, "2": {left: 5}}}}` を置いて開くと、`S` の編集は `{"1": {text: [...]}}` だけ（要素 2 は消える）。位置だけの項目しかない案は、案ごと消える。ページがエラーを出さない。
  - 既存のテストのうち、`test_ドラッグで移動し…`・`test_編集モードでないときはドラッグしても動かない`・`test_矢印キーで動く`・`test_ハンドルでリサイズする`・`test_題と入れ子と_left_top_のない部品は動かせない` は削除し、ファイルの docstring・`_drag`・`_center` など使われなくなったものを整理する。`left` を使う `__rvEdit.set` のテストは、`text` だけを使う形に直す（`_lefts` は文言を読む形に変える）。
- [ ] **Step 2: 失敗を確かめる** — Run: `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_review_page_edit_ui.py tests/test_review_page_edit_state.py` / Expected: 新しいテストが FAIL（ずれたダブルクリックで文言が残らない・選択の印が出る・古い項目が残る）。タイムアウトが出たら、そのテストを単独で実行して失敗の形を確かめる。
- [ ] **Step 3: 実装** — 次を削除する: `GEO`、`caps`、`decorate`・`select` とその呼び出し（`toggleEdit` の `decorate`、`resetEdits` の `SEL`）、`wireEdit` の `pointerdown`（ハンドル・選択・`DRAG` の開始。`dblclick` は残し、`select` を使わない形にする）、`pointermove`・`pointerup`・`pointercancel`、矢印キーの `keydown`、`SEL`・`DRAG`、`EDITCSS` の `rv-sel`・`rv-box`・`rv-handle`、`paint` で位置を反映する処理、`setEdit` の位置の扱い（`it[g]` の比較）。`wireEdit` は `dblclick` だけを持つ。`cleanEdits` は位置の項目を取り除いて `text` だけにする。`startText` が `el.focus()` の前に作り直されないことを、テストで確かめる。`DONE` の文言「PPTX に反映するには…」は変えない。
- [ ] **Step 4: 通ることを確かめる** — Run: 上と同じ + `tests/test_review_page_reading.py`（図読みの枠が壊れていないこと）/ Expected: PASS。
- [ ] **Step 5: コミット** — `git commit -m "feat: 案の選択ページの部品の移動・大きさの編集を廃止する（スライドの並べ替え・削除 段階 1）"`

### Task 3: 文言編集の取り消しを見える形にし、保存先の注意書きを出す

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/review_page.py`（`startText`・`editNote`・上の帯の注意書き）
- Test: `tests/test_review_page_edit_ui.py`

**Interfaces:**
- Consumes: Task 2（`startText` が残っていること）。
- Produces: `editNote(nn, msg, flash)`（`flash` が真なら、`rv-edit-note` に `rv-flash` を付け、数秒後に外す。`rv-flash` は目立つ配色・太字）。ページの上の帯に `rv-local-note`（文言: 「このページは、開いたブラウザにだけ編集を保存します」）。

- [ ] **Step 1: 失敗するテストを書く（RED）**
  - `test_Enterは改行にせず確定する`: ダブルクリックして末尾に文字を足し、`Enter` を押すと、編集が確定し（`contenteditable` が外れ）、渡す JSON の `text` に足した文字が入り、`\n` を含まない。取り消しの通知は出ない。
  - `test_全部消して確定すると元の文言に戻り理由が出る`: ダブルクリックして全選択・削除して範囲外をクリックすると、文言が元に戻り、`edits` が空で、`.rv-edit-note` に「取り消しました」と「空」を含む文字が出て `rv-flash` が付く。
  - `test_取り消しの通知は数秒で消える`: 上のあと、`wait_for_function` で `rv-flash` が外れる（5 秒以内）。
  - `test_ページの上に保存先の注意書きが出る`: `.rv-local-note` が 1 件あり、文言に「開いたブラウザにだけ」を含む。
- [ ] **Step 2: 失敗を確かめる** — Run: `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_review_page_edit_ui.py -k "Enter or 全部消して or 数秒 or 注意書き"` / Expected: FAIL。
- [ ] **Step 3: 実装** — `startText` に `keydown`（Enter・Shift なし）を足し、`preventDefault` して `el.blur()`（確定）にする。確定の中で、`now` がすべて空（`every(t => t === "")`）なら、`paint` で元に戻し、`editNote(nn, "取り消しました（文字をすべて消したため。元の文言に戻しました）", true)` を出す。構造が変わった取り消し（今ある文言）も `flash` を付ける。`editNote` の `flash` は、`rv-flash` を付けて 4 秒後に外す。CSS は `.rv-flash{font-weight:700;color:var(--rv-attn);background:var(--rv-attn-bg)}`。注意書きは、上の帯（`.rvtop`）に 1 行の `rv-local-note` を足す。
- [ ] **Step 4: 通ることを確かめる** — Run: `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_review_page_edit_ui.py tests/test_review_page_edit_state.py tests/test_review_page_reading.py tests/test_review_page_render.py` / Expected: PASS。
- [ ] **Step 5: コミット** — `git commit -m "feat: 文言編集の取り消しの理由を目立たせ、Enter を確定にする（スライドの並べ替え・削除 段階 1）"`

### Task 4: 文書・計画の完了・全体の検証

**Files:**
- Modify: `CLAUDE.md`（案の選択ページの編集モードの記述）、`plugins/pptx-maker/references/review-flow.md`（13・14・118〜121 行付近）、`docs/usage.md`（27 行）、`docs/development.md`（`fragedit`・`edits` の記述があれば）、`README.md`（位置・サイズを直接直せる旨があれば。140 行以内）、`docs/README.md`（台帳）
- Move: `docs/plans/slide-reorder-delete-1-no-move.md` → `docs/plans/archive/`（状態: 完了）

- [ ] **Step 1: 文書を直す** — 「ドラッグで移動・右下のハンドルでリサイズ・矢印キー」「部品の位置・サイズを直接直せる」「`left`・`top`・`width`・`height`」の記述を、「文言（`pp-text`）のダブルクリック編集だけ。位置・サイズの直しは Claude にコメントで頼む」に直す。`choices-import` の `edits` の項目は `text` だけで、位置・大きさは全件エラーになることを書く。`grep -rn "ドラッグ\|ハンドル\|矢印キー\|位置・サイズ\|位置・大きさ" docs README.md CLAUDE.md plugins` で残りがないことを確かめる（`PowerPoint で動かした位置・サイズ`＝取り込めないものの記述は、そのまま）。
- [ ] **Step 2: 計画を完了にする** — 計画を `docs/plans/archive/` へ移し、`状態: 完了` にして、`docs/README.md` の「実装計画」の表から外す。
- [ ] **Step 3: 全体を確かめる** — Run: `.venv/Scripts/python.exe -m ruff check plugins tests`・`ruff format --check plugins tests`、`PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`（バックグラウンド）/ Expected: 通過。
- [ ] **Step 4: コミット** — `git commit -m "docs: 部品の移動の廃止と文言編集の修正を文書に書く（スライドの並べ替え・削除 段階 1）"`
