状態: 進行中

# スライドの並べ替え・削除（段階 3: 案の選択ページの画面、create・edit スキル、文書、ADR）実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 案の選択ページの左の一覧で、スライドを並べ替え（ドラッグ・↑↓）・削除（2 段階）でき、「Claude に渡す」の JSON の `slides` として段階 2 の `choices-import` に渡せるようにする。create・edit スキルを `slides-apply` に切り替え、文書と ADR 0007 を書く。

**Architecture:** 画面の状態 `SL`（今の番号の並び `order` と削除の集合 `del`）を、`review_page.py` のページの JS に足す。`localStorage`（`pptx-maker-slides:<STAMP>`）に自動保存し、開くときに、番号の集合と固定ページの位置を検査して、合わなければ捨てる。固定ページ（表紙＝先頭、`layout: closing`）は `reslide.fixed_pages(work)` が決め、`FIXED` としてページに埋め込む。画面で動くのは左の一覧の行だけで、本文のカード・タブは取り込むまで今の並びのまま。`payload()` は、並び・削除が元と違うときだけ `slides` を足し、そのとき `check` を `{pages, slides}` の FNV-1a にする（段階 2 の `choices.checksum` と同じ形）。削除するページは `pages` に入れない。

**Tech Stack:** Python 3（`review_page.py` に埋め込む JS）、pytest + Playwright（既存の `tests/test_review_page_*.py` の流儀）、ruff。

**Spec:** `docs/spec/slide-reorder-delete.md`（進め方の段階 3。「流れ」の 3・6、受入条件 (f)・(j)・(m)、リスク、決定ログ）。段階 1・2 は PR #49・#50 でマージ済み。

## Global Constraints

- 一覧の各行（固定ページを除く）に、ドラッグの取っ手・「↑」「↓」・「削除」を足す。固定ページ（表紙・裏表紙）には出さず、それらの位置へ動かすこと（先頭より前・裏表紙より後）もできない。残るスライドが 2 枚未満になる削除は押せない。
- 削除は 2 段階: 「削除」→ 行の中に「削除しますか？ [削除する] [やめる]」→「削除する」で、行を薄くして「削除予定」の印と「取り消し」を出す。`confirm()` などのブラウザのダイアログは使わない。画面で消えるのは表示だけで、元データは「Claude に渡す」→ 取り込みまで変わらない。
- 並び・削除は `localStorage` に自動保存する（キーは `STAMP` つき）。元と同じなら `slides` を足さない。
- 「Claude に渡す」の JSON: `slides: {"order": [今の番号, …], "delete": [今の番号, …]}`（`order` が先、`delete` があと。削除を除いた並びが `order`）。`check` は `fnv(JSON.stringify({pages, slides}))`。削除するページは `pages` に入れない（コメント・編集も渡さない）。
- 並びが変わっている間（`slides` を足す状態）は、「選択済みを一括承認」を押せなくする。上の帯に「並びの変更あり。Claude に渡して取り込んでから承認してください」を出す。「ルール一覧」「縦読み」「図読み」のタブに「取り込むまで今の並びのままです」を 1 行出す。
- ページ側の変数・ID・クラスは `--rv-`・`rv-` の接頭辞（テーマの CSS 変数と衝突させない）。CSP（`eval` なし）を守る。DOM への文字は `textContent`（`h()`）で入れる。
- create・edit の SKILL.md は、`slides-apply *` を `allowed-tools` に足し（`tests/test_docs.py` の `_SUBCOMMANDS["create"]` も合わせる。edit は create と同じ集合）、断片の名前の手での詰め直し（`rm` を含む）の記述を残さない。
- README.md は 140 行以内（画像の行を除く）。`docs/development.md` のコマンド一覧には `slides-apply`（段階 2 で記載済み）。新しい決定の理由は `docs/adr/0007-…`。
- コメント・コミットメッセージ・文書は日本語、コミットの type は英語。行末は LF。`PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`（全体は約 4 分、バックグラウンド）と `ruff check`・`ruff format --check plugins tests` を通す。

## Review Focus

- ↑↓・ドラッグ・削除・取り消しを組み合わせたあと、「Claude に渡す」の `slides` が、`reslide.plan` を通る形（`order`＋`delete` が今の番号に過不足なく一致、先頭が表紙、裏表紙が末尾）になっている。
- JS の `check` が、Python の `choices.checksum({"pages": …, "slides": …})` と一致する（日本語のコメント・削除ページあり・`slides` なしの 3 通り）。
- `localStorage` の古い・壊れた `slides` の下書き（番号の集合が違う、固定ページが動いている）は、捨てて元の並びで開く。
- 削除したページに、コメント・編集・承認があっても、`pages` に入らず、取り込みでエラーにならない。削除を取り消すと、元のコメントがそのまま戻る。
- 並びが変わっている間、一括承認が押せず、個別の承認の動作と進捗の表示（`承認 n/N`）は変わらない。
- 固定ページが 1 つだけ（`layout: closing` がない）の資料でも、動く。1 ページだけ動かせる資料（本文が 1 枚）で、↑↓ が両方とも出ない。

---

### Task 1: 固定ページの埋め込みと、`slides` の受け渡し（payload・check）

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/reslide.py`（`fixed_pages`）、`plugins/pptx-maker/pptx_maker/review_page.py`（`FIXED` の埋め込み、状態 `SL`、`payload()`、`fnv` の対象）
- Test: `tests/test_reslide.py`（`fixed_pages`）、`tests/test_review_page_reorder.py`（新規。Playwright）

**Interfaces:**
- Produces: `reslide.fixed_pages(work: Path) -> list[str]`（原稿の並びの先頭の番号と、`layout: closing` の番号。原稿がなければ `[]`）。ページ JS の `FIXED`（番号の配列）、`SL = {order: string[], del: {nn: true}}`、`slidesChanged(): boolean`、`slidesOps(): {order: string[], delete: string[]}`（`delete` は番号の昇順）。`payload()` が `slides` を足し、`check` を `{pages, slides}` にする。
- Consumes: 段階 2 の `choices.checksum`・`reslide.plan`（形の確認用）。

- [ ] **Step 1: 失敗するテストを書く（RED）**
  - `test_fixed_pages_先頭と裏表紙を返す`（表紙＋本文 3 枚＋裏表紙 → `["01", "05"]`。裏表紙なし → `["01"]`。`script.md` なし → `[]`）。
  - `test_review_page_reorder.py`（`tests/test_review_page_edit_ui.py` のページを開く補助を流用）: `test_handoff_は変えていなければ_slides_を持たない`（`window.__handoff` に `slides` がない・`check` は `choices.checksum(pages)`）。`test_slides_つきの_handoff_の_check_は_Python_と一致する`（`SL` を JS から直接変えて「Claude に渡す」。`json.loads(handoff)` の `check == choices.checksum({"pages": data["pages"], "slides": data["slides"]})`。コメントに日本語を入れる）。`test_削除したページは_pages_に入らない`（削除ページにコメントがあっても `pages` にない）。`test_slides_の形は_reslide_plan_を通る`（`reslide.plan(work, data["slides"])` が例外なし）。
- [ ] **Step 2: 失敗を確かめる** — Run: `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_reslide.py tests/test_review_page_reorder.py` / Expected: FAIL（`fixed_pages`・`slides` がない）。
- [ ] **Step 3: 実装** — `fixed_pages` は `reslide._current` と同じ原稿の読み方を使う。`build()` が `FIXED` を埋め込む（`_script_safe(json.dumps(...))`）。JS: `SL` を初期化（`localStorage` の `pptx-maker-slides:<STAMP>` を検査して使う。番号の集合が `order` と違う・固定ページが元の位置にない・`del` に固定ページか実在しない番号がある、のどれかなら捨てる）。`refresh()` で `SL` も保存。`payload()` は、`slidesChanged()` のとき、削除ページを `pages` から除き、`slides` を足し、`check` を `fnv(JSON.stringify({pages: pages, slides: slides}))` にする。
- [ ] **Step 4: 通ることを確かめる** — Run: 上と同じ + `tests/test_review_page_build.py tests/test_review_page_edit_state.py` / Expected: PASS。
- [ ] **Step 5: コミット** — `git commit -m "feat: 案の選択ページに並び・削除の状態と slides の受け渡しを足す（スライドの並べ替え・削除 段階 3）"`

### Task 2: 一覧の並べ替え・削除の操作

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/review_page.py`（一覧の行の部品、CSS、操作の関数）
- Test: `tests/test_review_page_reorder.py`

**Interfaces:**
- Consumes: Task 1 の `SL`・`FIXED`・`slidesChanged`。
- Produces: 一覧の行（`#nav` の `a`）に、`.rv-sl-handle`（取っ手。`draggable`）・`button.rv-sl-up`・`button.rv-sl-down`・`button.rv-sl-del`（削除の入口）・確認の 2 ボタン（`.rv-sl-yes`・`.rv-sl-no`）・`button.rv-sl-undo`（取り消し）。行が動くと `#nav` の並びが変わる。新しい番号の予定を、動いた行に `.rv-sl-new`（「新 NN」）で出す。

- [ ] **Step 1: 失敗するテストを書く（RED）**
  - `test_固定ページには操作が出ない`（表紙・裏表紙の行に `.rv-sl-handle`・`up`・`down`・`del` がない）。
  - `test_up_down_で行が動き_slides_が変わる`（本文 3 枚で、2 枚目の「↓」→ 一覧の順が 01,03,02,04,05、`slidesOps()` が `order == ["01","03","02","04","05"]`、`.rv-sl-new` が動いた行に出る。先頭の本文の「↑」・末尾の本文の「↓」は `disabled`）。
  - `test_削除は_2_段階`（「削除」→ 確認が出て `SL.del` は空 → 「やめる」で戻る / 「削除する」→ `SL.del` に入り、行に「削除予定」の印と「取り消し」→ 取り消しで元に戻る）。
  - `test_残りが_2_枚未満になる削除は押せない`（表紙＋裏表紙＋本文 1 枚の資料では、本文の「削除」は押せるが、本文 0 枚にして表紙＋裏表紙 2 枚が残る。固定ページしかない状態でさらに削除はできない）。
  - `test_ドラッグで行を動かせる`（`dragstart`・`dragover`・`drop` を `dispatchEvent` で送り、固定ページの外へは落とせず、本文の間では動く）。
  - `test_本文が_1_枚なら_up_down_はどちらも_disabled`。
  - `test_並びの下書きは_localStorage_に残り_壊れたものは捨てる`（動かして再読み込みで復元。`order` の集合が違う下書き・固定ページが動いた下書きを入れると、元の並びで開く）。
  - `test_削除を取り消すとコメントが戻る`（削除 → `pages` にない → 取り消し → `pages` に元のコメントがある）。
- [ ] **Step 2: 失敗を確かめる** — Run: `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_review_page_reorder.py` / Expected: 新しいテストが FAIL。
- [ ] **Step 3: 実装** — 行の部品を作る関数 `slideCtl(nn, row)`（固定ページなら何も足さない）を、`order.forEach` の一覧の組み立てに足す。`moveSlide(nn, dir)`・`dropSlide(from, to)`・`markDelete(nn, on)` が `SL` を変えて `refresh()` と `redrawNav()`（`#nav` の行を `SL.order` の順に並べ直す。`deckRow` は末尾のまま）を呼ぶ。範囲の検査（固定ページの外へ出ない・残り 2 枚以上）は 1 か所（`canMove`・`canDelete`）に集める。見た目: 削除予定の行は `opacity` を落とし、`text-decoration` は付けない。ドラッグは HTML5 の `draggable`。
- [ ] **Step 4: 通ることを確かめる** — Run: 上と同じ + `tests/test_review_page_attention.py tests/test_review_page_render.py` / Expected: PASS。
- [ ] **Step 5: コミット** — `git commit -m "feat: 案の選択ページの一覧で、スライドの並べ替え・削除ができるようにする（スライドの並べ替え・削除 段階 3）"`

### Task 3: 一括承認の抑止と、帯・タブの注意

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/review_page.py`
- Test: `tests/test_review_page_reorder.py`、`tests/test_review_page_bulk_approve.py`

**Interfaces:**
- Consumes: Task 1 の `slidesChanged`。
- Produces: 上の帯に `#rv-sl-note`（並びの変更があるときだけ表示。文言「並びの変更あり。Claude に渡して取り込んでから承認してください」）。`#rv-bulk` は `slidesChanged()` の間 `disabled`（`title` に理由）。ルール一覧・縦読み・図読みのタブの先頭に `.rv-sl-tabnote`（「並べ替え・削除は、取り込むまで反映されません（この表示は今の並びです）」。並びの変更があるときだけ）。

- [ ] **Step 1: 失敗するテストを書く（RED）**: `test_並びが変わると一括承認が押せず帯に注意が出る`（変える前は押せて、変えると `disabled`・`#rv-sl-note` が見える。元に戻すと消える）。`test_並びが変わっても個別の承認は動く`。`test_タブに取り込むまで反映されない旨が出る`（3 つのタブ。変えていないときは出ない）。`tests/test_review_page_bulk_approve.py` は既存の動作が変わらないこと（そのまま通る）。
- [ ] **Step 2: 失敗を確かめる** — Run: 上のテストファイル / Expected: 新しいテストが FAIL。
- [ ] **Step 3: 実装** — `syncs` に、`slidesChanged()` で `#rv-bulk.disabled`・`#rv-sl-note.hidden`・タブの注記の表示を切り替える関数を足す。`bulkApprove()` の先頭でも `slidesChanged()` なら何もしない（押せなくしたうえでの二重の防御）。
- [ ] **Step 4: 通ることを確かめる** — Run: `tests/test_review_page_*.py` / Expected: PASS。
- [ ] **Step 5: コミット** — `git commit -m "feat: 並びの変更中は一括承認を止め、帯とタブに注意を出す（スライドの並べ替え・削除 段階 3）"`

### Task 4: create・edit スキルを `slides-apply` に切り替える

**Files:**
- Modify: `plugins/pptx-maker/skills/create/SKILL.md`（`allowed-tools`、5 章の 3）、`plugins/pptx-maker/skills/edit/SKILL.md`（`allowed-tools`、5 章。チャットの依頼の扱い）、`plugins/pptx-maker/references/review-flow.md`（画面の記述、「渡す」の表の `slides`）
- Test: `tests/test_docs.py`

- [ ] **Step 1: 失敗するテストを書く（RED）**: `_SUBCOMMANDS["create"]` に `"slides-apply *"` を足す（edit は create をコピーするので同じ）。`test_edit_は断片の名前の手での詰め直しを書かない`（edit の SKILL.md に「詰め直し」「`rm`」がなく、`slides-apply` と `ops.json` がある）。`test_create_は_slides_の取り込み結果の扱いを書く`（create の SKILL.md の 5 章に `predecessor_changed`・`warnings`・`deck`・`slides` がある）。
- [ ] **Step 2: 失敗を確かめる** — Run: `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_docs.py` / Expected: FAIL。
- [ ] **Step 3: 文書を直す** — create の 5 章の 3: 取り込みの出力に `slides` があれば、`renamed`・`deleted`・`approvals_kept`・`approvals_dropped` を伝える。`predecessor_changed` のページは、設計図の台帳で「直前からの接続語」を書き直し、`lint-script` を通し、`deck` の AI 判定（4.1）をやり直す。`warnings` を伝える。`review-page` をやり直して開き直す。バックアップの場所（`undo`）を伝える。edit: 依頼「3 枚目を消して」「5 枚目を最後から 2 番目へ」は、今の番号で `ops.json`（`{"order": […], "delete": […]}`）を書いて `RUN slides-apply "<元データ>" --file "<ops.json>"` を 1 回実行する（`order` と `delete` で今の番号を過不足なく。表紙・裏表紙は動かさない）。挿入・複製は今までどおり（断片を足す。番号の付け方は、末尾に足して `slides-apply` で動かす）。`review-flow.md`: 画面の記述（一覧の取っ手・↑↓・削除、帯とタブの注意）と、`slides` の項目の「画面の操作は次の段階で足す」を直す。
- [ ] **Step 4: 通ることを確かめる** — Run: 上と同じ / Expected: PASS。
- [ ] **Step 5: コミット** — `git commit -m "docs: create・edit スキルを slides-apply に切り替える（スライドの並べ替え・削除 段階 3）"`

### Task 5: 文書・ADR・計画の完了・全体の検証

**Files:**
- Create: `docs/adr/0007-reslide-via-single-command.md`
- Modify: `CLAUDE.md`、`README.md`（できること・できないこと。140 行以内）、`docs/usage.md`、`docs/development.md`、`docs/README.md`（台帳に ADR 0007。計画を外す）
- Move: `docs/plans/slide-reorder-delete-3-review-ui.md` → `docs/plans/archive/`（状態: 完了）

- [ ] **Step 1: ADR 0007 を書く** — 決めたこと: スライド番号の書き換えを `slides-apply` 1 コマンドに集め、`choices-import` は同じ処理を呼ぶ／表紙・裏表紙は固定／バックアップは `.undo/` に残す（取り消しコマンドは作らない）／承認とページ単位の判定の指紋は、動かす前に合っていたものだけ引き継ぐ／`deck` の判定は消す／部品の移動を廃止した理由。検討した別案（手での詰め直しを続ける、番号を動かさず並びだけを別の表にする）と退けた理由。
- [ ] **Step 2: 文書を直す** — `CLAUDE.md`: 編集モードの記述に位置・大きさが残っていないこと、案の選択ページの並べ替え・削除（`SL`・`FIXED`・`slides`・`check`）、`.undo` を確認して足す。`README.md`: できること・できないことの表に「スライドの並べ替え・削除（案の選択ページ。表紙・裏表紙は固定）」を足し、140 行以内に収める。`docs/usage.md`: 画面の使い方（並べ替え・削除・取り消し・取り込みのあとの流れ）。`docs/README.md`: ADR を足し、計画を外す。
- [ ] **Step 3: 計画を完了にする** — アーカイブへ移し、`状態: 完了` にする。
- [ ] **Step 4: 全体を確かめる** — Run: `.venv/Scripts/python.exe -m ruff check plugins tests`・`ruff format --check plugins tests`、`PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`（バックグラウンド）/ Expected: 通過。
- [ ] **Step 5: コミット** — `git commit -m "docs: 並べ替え・削除の画面の説明と ADR 0007 を書き、段階 3 の計画を完了にする（スライドの並べ替え・削除 段階 3）"`
