状態: 進行中

# コメント欄の廃止とチャットでの修正 実装計画

> **実行する人へ:** superpowers:subagent-driven-development（推奨）か superpowers:executing-plans で、タスクごとに実装する。手順は `- [ ]` で追う。

**Goal:** 案の選択ページのコメント欄と、コメントに関わる状態・関門・出力を廃止し、直したい点をチャットで受ける。「このルールで直して」は依頼文のコピーボタンにする。

**Architecture:** Python 側（`choices`・`cli`・`finalize`）がコメントを読み書きしないようにし（古いページの中身のあるコメントは全件エラー）、`choices-resolve` を「渡したページの承認と AI 判定を外す」に変える。次にページ（`review_page.py`）の欄・状態・出力を直す。最後にスキル・参照文書・利用者向け文書を、チャットでの修正に書き換える。

**Tech Stack:** Python 3、pytest（slow は Playwright の Chromium）、ruff（行 120 字）。コメント・コミット・文書は日本語。

**Spec:** `docs/spec/chat-fix-replaces-comments.md`（決定は `docs/adr/0008-fix-requests-via-chat-not-comments.md`）

## Global Constraints

- コマンドはリポジトリのルートで、`PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` と `.venv/Scripts/python.exe -m ruff check plugins tests`・`ruff format plugins tests`。速い検査は `-m "not slow"`。slow は、失敗した選択子が 30 秒ずつ待つので、ファイルごとに `timeout 300` を付けて走らせる。
- `skills/create/SKILL.md` の本文は 6000 字以内（今 5999）。コメントの記述を消して空いた分だけ足す。create の 3 の手順には `browser_navigate` の語が残る（既存の検査が見る）。
- `README.md` は 140 行以内（画像の行を除く）。`tests/test_docs.py` が、削除したコマンド名・ハードコードのパス・LibreOffice の記述を見る。
- コミットは Conventional Commits（type は英語、説明は日本語）。末尾に `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`。作業ブランチは `feat/chat-fix-no-comments`（設計書・ADR・この計画は、ここにコミットする）。
- 古い `comment` を持つ `choices/*.json` は、読んでも落ちない（`checks`・`direction` と同じ扱い）。
- `review-page.png`（案の選択ページの画面写真。「3 コメント欄」の注記つき）は、この計画では撮り直さない（Task 3 の裁定）。

## Review Focus

- 古いページ（コメント欄あり）から中身のあるコメントが渡されたとき、`choices-import` は何も書かずに全件エラーにする（Task 1）。
- `comment` を持つ古い `choices/<NN>.json` が残っていても、`load`・`finalize`・`review-page` が落ちない（Task 1）。
- まだ「Claude に渡す」を押していないページ（選択結果の file がない）を `choices-resolve` に渡しても成功し、AI 判定だけが消える。断片のない番号はエラー（Task 1）。
- `localStorage` に、`comment` を持つ古い保存状態があっても、ページが落ちずに選択を復元する（Task 2）。
- クリップボードへのコピーに失敗したとき、依頼文が選んでコピーできる欄に出る（Task 2）。

---

### Task 1: Python 側（choices・cli・finalize）

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/choices.py`（`load`・`_parse`・`import_text`・`resolve`・モジュールの docstring）、`cli.py`（`cmd_choices_import`・`cmd_choices_resolve` と、`choices-resolve` の help）、`finalize.py`（コメントの検査と docstring）
- Test: `tests/test_choices.py`・`test_cli_f2.py`・`test_finalize.py`・`test_choices_slides.py`・`test_choices_edits.py`・`test_outdir_import.py`・`test_review_page_color.py`・`_flow.py`（`comment` を前提にした行を直す）

**Interfaces:**
- Consumes: なし。
- Produces:
  - `choices.load(base) -> dict[str, dict]`: 各ページは `{"pick", "status"}`（`comment` を含まない）。
  - `choices.import_text(...) -> None`（今まではコメントのあるページの一覧を返していた）。取り込み出力の `comments` も、なくなる。
  - `choices.resolve(base: Path, slides: list[str]) -> list[str]`: 選択結果があって承認済みのページを `saved`（`frag` なし。`pick` は残す）に戻し、戻したページの番号を返す。選択結果がないページは、飛ばす（エラーにしない）。
  - 取り込みの検査: `pages[nn].comment` が、中身のある文字列か、文字列でないとき、全件エラー（メッセージに「古いページ」を含む）。空文字と、キーがないことは通す。

- [ ] **Step 1: 失敗するテストを書く**
  - `test_choices.py`:
    - `test_load_は_comment_を返さない`: `{"pick": "R1", "comment": "古い", "status": "saved"}` の `choices/01.json` を `load` すると `{"01": {"pick": "R1", "status": "saved"}}`。
    - `test_import_は中身のある_comment_を_古いページ_として全件エラーで断る`: `copied(work, {"02": {"pick": "R1", "status": "saved", "comment": "直す"}})` が `ValueError`（`古いページ` を含む）で、`choices/` に何も書かれない。
    - `test_import_は空の_comment_と_comment_なしを通し_comment_を書かない`: 書いた `choices/02.json` に `comment` キーがなく、`import_text` は `None` を返す。
    - `test_resolve_はコメントなしの承認済みを_saved_に戻す`: 承認済み 01・保存済み 02・選択結果なし 09 を渡すと `["01"]` を返し、01 は `status == "saved"`・`frag` なし・`pick` あり、02 は変わらず、例外なし。
  - `test_cli_f2.py`:
    - `test_choices_resolve_は渡した全ページの_AI_判定を消す`: 01（選択結果あり・承認済み）と 02（選択結果なし。断片 `slides/02-R1.html` はある）に AI 判定を記録して渡すと、両方の判定が消え、01 は `saved`。
    - `test_choices_resolve_は断片のない番号でエラー`: `slides/` に断片のない `09` を渡すと終了コード 2。標準エラーに `断片` を含む。何も書き換えない。
  - `test_finalize.py`: 「コメント未反映」の検査を消し、流れの検査を `ページがコピーした JSON → choices-import → 承認 → 断片を直す → finalize が「承認のあとで断片が変わっています」で終了コード 2 → choices-resolve → 再承認 → finalize が通る` に書き換える。`choices-import` の標準出力は `{}`。
  - 出力の `comments` を前提にした検査（`test_choices_slides.py` の 96・160 行、`test_choices_edits.py` の `{"comments"}`、`test_outdir_import.py` の `{"comments": []}`、`test_review_page_color.py` の `{"comments": []}`）は、`comments` がない出力に直す。`_flow.py` と、`comment` キーを書いているテストの入力（`test_cli_f2.py`・`test_reslide.py`）は、`comment` を除く。

- [ ] **Step 2: 失敗を確かめる**
  Run: `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -m "not slow" tests/test_choices.py tests/test_cli_f2.py tests/test_finalize.py`
  Expected: 上の新しい検査と書き換えた検査が FAIL（コメントを返す・`comments` を出す・断片のない番号を断らない、が理由）。

- [ ] **Step 3: `choices.py` を直す**
  `load` は `comment` を返さない。`_parse` は、`comment` の検査を上の Produces のとおりにし、承認と `comment` の組み合わせの検査を外し、ページを `{"pick", "status"}` で作る。`import_text` はコメントの一覧を返さない（docstring の該当文も消す）。`resolve` は上のとおり。モジュールの docstring の JSON の形（`comment`）を直す。

- [ ] **Step 4: `cli.py`・`finalize.py` を直す**
  - `cmd_choices_import`: `commented` と、出力の `comments`、`slides` の付け替えで `commented` を触る行を消す（`edited` の付け替えは残す）。
  - `cmd_choices_resolve`: 先に、`slides/<NN>-R*.html` が 1 つもない番号があれば `エラー: 断片（slides/NN-R*.html）がないスライド: <番号>` を出して終了コード 2。次に `choices.resolve` を呼び、渡した全ページに `rulebook.clear_reviews(work, page=nn)` を行う（判定の記録が壊れていれば、選択を書き換える前に止める今の順序は保つ）。help を「渡したページの承認を外し（`pick` は残す）、AI 判定の記録を消す」に直す。
  - `finalize`: `elif c["comment"]` の枝と docstring のコメントの語を消す。

- [ ] **Step 5: 通ることを確かめて、コミットする**
  Run: `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -m "not slow"` と `ruff check plugins tests`・`ruff format plugins tests`
  Expected: 速い検査がすべて PASS、ruff が通る。
  ```bash
  git add -A && git commit -m "refactor: choices-import・choices-resolve・finalize からコメントを外す"
  ```

---

### Task 2: 案の選択ページ（review_page.py）

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/review_page.py`
- Test: `tests/test_review_page_rules.py`・`test_review_page_render.py`・`test_review_page_bulk_approve.py`・`test_review_page_checks.py`・`test_review_page_edit_ui.py`・`test_review_page_reorder.py`・`test_review_page_build.py`

**Interfaces:**
- Consumes: Task 1 の取り込み（`comment` なしの `pages`。中身のあるコメントは断る）。
- Produces:
  - 渡す JSON の `pages[nn]` は `{pick, status, （承認のページだけ）fr, （任意）edits}`。`comment` を含めない。`check` はこの形で計算する。
  - 各カードに、案内 `.rv-chat-hint`（「直したい点は、チャットでスライド番号（`S<NN>`）とあわせて Claude に伝えてください」）。コメント欄 `.rvta` はない。
  - 「このページのルール」の NG・注意の行のボタン「依頼文をコピー」: 押すと `S<NN> の <ルール ID>（<名前>）: <メッセージ>。直してください` をクリップボードに入れ、状態は変えない。コピーに失敗したときは、ボタンの隣に `input[readonly]`（値は同じ文。選択済み）を出す。

- [ ] **Step 1: 失敗するテストを書く（slow）**
  - `test_review_page_rules.py`: `test_badges_and_page_rules_fix_button_adds_comment_only` を `test_ルールの依頼文コピーボタンはクリップボードに入れ状態を変えない` に書き換える。`#pg-02 .rv-prules tr[data-rule='R12'] button` を押すと、`window.__copied`（`CLIP`）が `S02 の R12（現在位置の表示）: ` で始まり `直してください` で終わる。`_share(page)` の `base`・`pages`・`check` は、押す前と同じで、`pages["02"]` に `comment` がない。
  - 同じファイルに追加: `test_コピーに失敗したら読み取り専用の欄に依頼文を出す`（`CLIP_FAIL`。`#pg-02 .rv-prules input[readonly]` の値が依頼文）、`test_カードにコメント欄がなくチャットで伝える案内がある`（`#pg-02 .rvta` が 0 個。`#pg-02 .rv-chat-hint` が `チャット` と `S02` を含む）、`test_保存済みの古い状態を復元しても落ちない`（`comment` を持つ、今のページの `localStorage` の保存形式の状態を `add_init_script` で先に入れてから開き、選んだ案が復元される。キーと形は、`review_page.py` の復元の処理〔`S[nn] = {pick: x.pick …`〕から取る）。
  - 既存のテストを直す: `test_review_page_render.py` の「コメントあり」のバッジ・状態の検査（187・188・253・391 行付近）は、その部分を消す（コメントを入れた `choices/` の準備ごと）。`test_review_page_bulk_approve.py` の 65〜70 行（コメントあり 1 件）は消す。`test_review_page_checks.py` は、`test_changing_the_pick_or_commenting_reverts_the_confirmation` の「コメントを書く」半分と、`test_comment_only_page_is_in_json_with_null_pick_and_imports` を消す。`test_review_page_reorder.py` の 73・82 行の `.rvta` への入力を消し、期待を合わせる。`test_review_page_build.py` の `test_page_has_comment_box_share_button_and_no_artifact_runtime` は、コメント欄の確認を外して名前を直す（`comment` の埋め込みの検査〔48・52 行〕も消す）。`test_review_page_edit_ui.py` の `.rvta` を押す「フォーカスを外す」は、カードの中の編集できない要素（案内 `.rv-chat-hint`）を押す形に替える。

- [ ] **Step 2: 失敗を確かめる**
  Run（ファイルごと）: `timeout 300 env PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_review_page_rules.py`
  Expected: 新しい検査が FAIL（ボタンがコメント欄に書く・`.rv-chat-hint` がない・`comment` が JSON に入る、が理由）。

- [ ] **Step 3: `review_page.py` を直す**
  - カードのコメント欄（`textarea.rvta` とその入力処理・CSS `.rvta`）を、案内 `.rv-chat-hint` に替える。ページ冒頭の説明文（「直したい点があればコメント欄に書き」）も、チャットで伝える案内に直す。
  - 状態: `コメントあり`（`stateOf` の分岐）、一覧・カードの印、一括承認の理由 `why.comment`、承認を止める条件 `cm`、ステータス行の文言を消す。`S[nn]` の状態から `comment` を外す。
  - 渡す JSON: `pages[nn]` に `comment` を入れない（`pages[nn] = {pick, status}` の形。承認の `fr`・`edits` は今のまま）。保存状態の復元では、`comment` を要求せず、あっても捨てる。
  - 「このページのルール」のボタンを「依頼文をコピー」にし、上の Produces のとおり動かす（クリップボードは「Claude に渡す」と同じ `navigator.clipboard.writeText`。失敗時の欄は `input[readonly]`）。モジュールの docstring の JSON の形も直す。
  - 終わったら `grep -n "コメント\|comment" plugins/pptx-maker/pptx_maker/review_page.py` は、HTML の注釈・CSS のコメントの語だけを残す。

- [ ] **Step 4: 通ることを確かめて、コミットする**
  Run（Step 1 に挙げたファイルを 1 つずつ。`timeout 300`）と、`-m "not slow"` の全体、`ruff check`・`ruff format`
  Expected: すべて PASS。
  ```bash
  git add -A && git commit -m "feat: 案の選択ページのコメント欄を廃止し、依頼文のコピーボタンにする"
  ```

---

### Task 3: スキル・参照文書・利用者向け文書

**Files:**
- Modify: `plugins/pptx-maker/skills/create/SKILL.md`・`skills/edit/SKILL.md`・`references/review-flow.md`、`CLAUDE.md`、`README.md`、`docs/usage.md`・`docs/development.md`、`docs/images/flow.svg`（「5 直す（コメントがあるときだけ）」の文）、`docs/spec/` のうち、現行の動作を述べている文書（`review-page-approval-and-output.md`・`review-page-close-and-vertical.md`・`diagram-first-success-criteria.md`・`pptx-chat-edit.md`・`slide-reorder-delete.md` の、コメントに触れた箇所）
- Test: `tests/test_docs.py`

**Interfaces:**
- Consumes: Task 1・2 の動作（`comments` 出力なし、`choices-resolve` の新しい意味、依頼文のコピーボタン、案内 `.rv-chat-hint`）。
- Produces: 文書の中に、コメント欄の説明が残らない。

- [ ] **Step 1: 失敗するテストを書く**
  `tests/test_docs.py`:
  - `test_create_はコメントで直したページの印を_choices_resolve_で戻す` を `test_create_はチャットで直したページの印を_choices_resolve_で戻す` に改名し、今の 3 つの検査（`choices-resolve`・`` `pick` は残る``・`` `review-page` をやり直す``）は残す。
  - 追加 `test_コメント欄を前提にした記述が文書に残らない`: `skills/create/SKILL.md`・`skills/edit/SKILL.md`・`references/review-flow.md`・`README.md`・`docs/usage.md`・`CLAUDE.md` のどれにも、`コメント欄`・`コメントあり`・`コメント未反映`・`comments` がない。
  - 追加 `test_review_flow_にチャットでの修正の節がある`: `review-flow.md` に `## チャットでの修正` があり、`## コメントの修正ループ` がない。
  Run: `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_docs.py`
  Expected: 上の追加・改名した検査が FAIL。

- [ ] **Step 2: スキルと参照文書を直す**
  - `references/review-flow.md`: 「コメントの修正ループ」を「チャットでの修正」に書き換える（手順: 番号と内容を確かめ、曖昧なら聞き返す → そのページの断片だけを、求められたことだけ直す → `choices-resolve "<元データ>" NN…` → `review-page` をやり直し、開き直してもらう → 4.1 でそのページの AI 判定をやり直す）。最初に 1 回だけ伝える案内文の「直したい点はコメント欄に書き」を「直したい点は、チャットで私に伝えてください（スライド番号と内容を。ページの『依頼文をコピー』も使えます）」に直す。承認の条件・一括承認・状態・取り込みの出力（`comments`）・`finalize` の止まり方（コメント未反映）の記述から、コメントを外す。取り込みで中身のあるコメントが断られること、古い `comment` は読まないことを、取り込みの節に 1 文ずつ書く。
  - `skills/create/SKILL.md`: 「承認は案の選択だけ。内容の直しは、…`comment`で受ける」を「内容の直しは、チャットでの依頼で受ける」に、「次の動き」から `comments` の分岐を消し、5 章を「チャットでの修正」に直す。取り込みを待っているときにチャットで依頼が来たら、待ち受けを中断して依頼に応え、`review-page` をやり直したあと、待ち受けに戻る、を足す。6000 字を超えないようにし、超える分は `review-flow.md` へ移す。`skills/edit/SKILL.md` は、コメントで頼む旨をチャットで頼むに直す。
  - `CLAUDE.md`: 案の選択ページの段落と、「コメントのあるページは…`choices-resolve` でコメントを空にし」の段落を、チャットでの修正に書き換える。承認・一括承認の説明からコメントを外す。

- [ ] **Step 3: 利用者向け文書と図を直す**
  - `README.md`（13・82〜93 行付近）・`docs/usage.md`（12・13・27 行付近）・`docs/development.md`（31・32・63 行付近）: コメント欄の説明を、チャットで伝える説明に直す。README は 140 行以内を保つ。
  - `docs/images/flow.svg` の「（コメントがあるときだけ）」を「（直したい点を伝えたときだけ）」に、README の `flow.svg` の `alt` を同じ内容に直す。`review-page.png` は撮り直さない。README の `alt` の「3 コメント欄に直したい点を書く」は「3 直したい点の欄（今は廃止。直したい点はチャットで伝える）」に直し、写真が古い旨は `docs/usage.md` に 1 行で断る（どちらにも「コメント欄」の語は書かない。Step 4 の grep が通るため）。
  - `docs/spec/` の該当箇所は、現行の動作に合わせて直す（`chat-fix-replaces-comments.md` 自身は直さない）。

- [ ] **Step 4: 全体を確かめて、コミットする**
  Run: `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`（全体。バックグラウンドで約 5 分）と `ruff check plugins tests`・`ruff format plugins tests`
  Expected: すべて PASS。`grep -rln "コメント欄\|コメントあり\|コメント未反映" plugins README.md docs/usage.md docs/development.md CLAUDE.md` が何も出さない。
  ```bash
  git add -A && git commit -m "docs: コメント欄の廃止に合わせて、スキル・参照文書・利用者向け文書を直す"
  ```
