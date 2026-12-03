状態: 進行中

# スライドの並べ替え・削除（段階 2: `slides-apply` と `choices-import` の `slides`）実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 元データ（原稿・設計図・断片・選択・AI 判定の記録）のスライド番号を、並べ替え・削除に合わせて 1 回で書き換えるコマンド `slides-apply` を作り、「Claude に渡す」の JSON の `slides` を `choices-import` が同じ処理で取り込めるようにする。画面（並べ替え・削除の操作）と、create・edit スキルの手順は段階 3 で行う。

**Architecture:** 新しいモジュール `pptx_maker/reslide.py`。`plan(work, ops)` が検査と新旧の番号の対応づけだけを行い（何も書かない）、`apply(work, ops)` が、バックアップ `<元データ>/.undo/reslide-<時刻>/` を取ってから、書く内容を先にすべて計算し、一時の名前を経由して書き換える。途中で失敗したらバックアップから全部戻す。承認時の指紋 `frag` とページ単位の AI 判定の `frag` は、動かす前に今の断片と一致していたものに限り、動かした後の断片（SVG の id の接頭辞を付け直したもの）で計算し直す。`cmd_choices_import` は、`slides` があれば、検査を先に済ませ、バックアップを取り、選択の取り込みのあとに同じ書き換えを呼ぶ。

**Tech Stack:** Python 3（標準ライブラリ中心。`script_lint.parse`・`candidates`・`choices`・`rulebook`・`svgids` を使う）、pytest、ruff。

**Spec:** `docs/spec/slide-reorder-delete.md`（進め方の段階 2。「流れ」の 1・2、受入条件 (a)〜(e)・(g)、リスク、決定ログ Q4・Q7〜Q9）。

## Global Constraints

- `ops.json` は `{"order": ["01","03",…], "delete": ["05",…]}`。`order`（残す並び）と `delete` を合わせると、今のスライドの番号の全部に過不足なく一致する（重複・実在しない番号・2 桁でない番号は断る）。表紙（先頭）と裏表紙（`layout: closing`）は固定で、動かす・削除するは断る。残るスライドは表紙と裏表紙を含めて 2 枚以上。
- 検査はすべて先に済ませ、1 件でも不正なら何も書かず、終了コード 2（`エラー: …`）。
- 書き換えの対象: `script.md` の `## SNN` 見出し、`design.md` の見出し（`## SNN`・`### SNN`）・先頭の列が `SNN` の表の行・求める決定の行の `SNN`、`slides/NN-R*.html` の名前、`choices/NN.json` の名前、`rule-review.json` の `page`。削除するページの節・行・断片・選択・判定は消す。ほかの場所の `SNN` は書き換えず、`warnings` に出す。
- バックアップは `<元データ>/.undo/reslide-<時刻>/`（`script.md`・`design.md`・`slides/`・`choices/`・`rule-review.json` のうち、あるもの）。`clean`・`build` で消えない（`lifecycle.DERIVED_FILES` に入れない）。失敗したら、バックアップから元どおりに戻し、エラーにする。
- 承認と判定の引き継ぎは、動かす前に `choices.fragment_hash(今の断片) == 記録された frag`（ページ単位の判定は `choices.page_frag(今の全案) == 記録された frag`）だったものだけ。一致していなかったものは、そのまま（承認は外れたまま、判定は `pending`）。資料全体（`deck`）の判定は、`rulebook.clear_reviews(work, page="deck")` ですべて消す。
- SVG の id の接頭辞は `candidates.collect` と同じ `s{nn}{案を小文字}-`（新しい番号で計算する）。同じ規則を 2 か所に書かないよう、`candidates` に共有の関数を 1 つ出して、`collect` と `reslide` が使う。
- 出力（標準出力の JSON）: `renamed`（`{"from","to"}` の一覧）、`deleted`、`approvals_kept`、`approvals_dropped`、`predecessor_changed`（直前のページが変わった新しい番号）、`warnings`、`undo`（バックアップのパス）。`warnings` には、`script_lint.lint` の結果（R37 など）と、書き換えなかった `SNN` の表記を出す。
- `check`（FNV-1a）は、`slides` があるときだけ `{"pages": …, "slides": …}` の JSON を対象にする（`slides` がなければ今までの形）。
- コメント・コミットメッセージ・文書は日本語。コミットの type は英語。行末は LF。`PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` と `.venv/Scripts/python.exe -m ruff check plugins tests`・`ruff format --check plugins tests` を通す（全体は約 4 分。バックグラウンドで実行する）。

## Review Focus

- 絵（`pp-picture`）のあるページを動かしても、承認が残り、`finalize` の指紋照合が通る（SVG の id の接頭辞が変わるため）。動かす前から承認が今の断片と合っていなかったページは、承認が外れたまま。
- 途中の失敗（ファイルの置き換え・判定の書き込み）で、`slides/`・`choices/`・`script.md`・`design.md`・`rule-review.json` が元どおりに戻り、一時ファイルが残らない。
- 古い番号で作った `ops.json`（今のスライドの番号と一致しない）は、何も書かずに断られる。`delete` に入れ忘れた番号が、黙って削除されない。
- `design.md` の求める決定の行の `SNN` が新しい番号になり、R37 の `[承認]` の検査が通る。消したページを指していたときは `warnings` に出る。
- 並べ替えのあと、`candidates.collect`（番号の連続）と `script_lint.lint` が通る。表紙・裏表紙が動かない。
- `choices-import` で、選択・承認・編集を取り込んだあとに並べ替えが走り、途中で失敗したら、選択も断片も元に戻る。

---

### Task 1: 検査と、書き換える内容の計算（何も書かない）

**Files:**
- Create: `plugins/pptx-maker/pptx_maker/reslide.py`
- Modify: `plugins/pptx-maker/pptx_maker/candidates.py`（接頭辞を付ける共有の関数を出す）
- Test: `tests/test_reslide.py`（新規）

**Interfaces:**
- Produces: `candidates.prefixed(text: str, nn: str, key: str) -> str`（`svgids.uniquify(text, f"s{nn}{key.lower()}-")`。`collect` もこれを使う）。`reslide.Plan`（`dataclass`: `order: list[str]`, `delete: list[str]`, `mapping: dict[str, str]`（前の番号 → 新しい番号。残るページだけ））。`reslide.plan(work: Path, ops: object) -> Plan`（検査して、誤りは全件まとめて `ValueError`）。`reslide.rewrite_script(md: str, plan: Plan) -> str`。`reslide.rewrite_design(md: str, plan: Plan) -> tuple[str, list[str]]`（書き換えた設計図と、書き換えなかった `SNN` の `warnings`）。`reslide.rewrite_reviews(reviews: list[dict], plan: Plan, page_frags: dict[str, str]) -> list[dict]`（`page` の付け替え・削除するページの除外・`deck` の除外・`page_frags`（新しい番号 → 計算し直した `frag`。動かす前に一致していたページだけ）による `frag` の更新。引き継げないページの `frag` は変えない）。
- Consumes: `script_lint.parse`（`## SNN` の節と `layout`）。

- [ ] **Step 1: 失敗するテストを書く（RED）**（`tests/test_reslide.py`。作業フォルダは、表紙 + 本文 3 枚 + 裏表紙の 5 枚で、各ページ 2 案、`script.md`・`design.md` つき。絵のあるページを 1 つ含める）
  - `test_plan_順序と削除を対応づける`: `{"order": ["01","04","02","05"], "delete": ["03"]}` → `mapping == {"01":"01","04":"02","02":"03","05":"04"}`。
  - `test_plan_誤りは全件まとめて断る`（`parametrize`）: 番号の過不足（`delete` の書き忘れ）・重複・実在しない番号・`"1"`（2 桁でない）・表紙を動かす・裏表紙を末尾から動かす・裏表紙を削除・表紙を削除・`order` が文字列でない・残りが 1 枚。どれも `ValueError`。複数の誤りがあれば、エラー文に全部入る。
  - `test_rewrite_script_見出しだけ付け替える`: `## S04` → `## S02`。節の中身（`成功条件:`・`図の設計` など）は一字も変わらない。削除するページの節（次の `## ` の手前まで）は消える。
  - `test_rewrite_design_見出し・表・求める決定の_SNN_を付け替える`: `## S02`・`### S03` の見出し、`| S04 | …` の表の行、`求める決定: S04 で承認` の `S04`。削除するページの `### S03` の節（次の同じ階層以上の見出しまで）と表の行は消える。それ以外の場所の `S0x`（本文中の「S04 参照」）は書き換えず、`warnings` に `行 N: S04 …` の形で出る。求める決定の行が削除したページを指すときは、`warnings` にも出る。
  - `test_rewrite_reviews_付け替え_deck_削除_frag`: `page` の付け替え・削除するページの判定の除外・`page == "deck"` の除外。`page_frags` に新しい番号がある判定は `frag` が置き換わり、ないものは `frag` が元のまま。
  - `test_prefixed_は_collect_と同じ接頭辞を付ける`: `candidates.collect` の結果と `candidates.prefixed(生のファイル, nn, key)` が一致する（絵のある断片）。
- [ ] **Step 2: 失敗を確かめる** — Run: `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_reslide.py` / Expected: FAIL（`reslide` がない）。
- [ ] **Step 3: 実装** — `candidates.prefixed` を出し、`collect` から使う。`reslide.py` に `Plan`・`plan`・`rewrite_script`・`rewrite_design`・`rewrite_reviews` を書く。`plan` は、`slides/` の断片の番号（`candidates.collect` は呼ばず、ファイル名から数える）・`script.md` の `## SNN`（`script_lint.parse`）・`ops` を突き合わせる（`script.md` がない・番号の集合が断片と違うときもエラー）。設計図は、`^#{2,4}\s+(S\d{2})\b` の見出し・`^\s*\|\s*(S\d{2})\s*\|` の表の行・求める決定の行（`script_lint._DECISION_LINE`）の `S\d{2}` だけを書き換える。
- [ ] **Step 4: 通ることを確かめる** — Run: 上と同じ + `tests/test_candidates.py` / Expected: PASS。
- [ ] **Step 5: コミット** — `git commit -m "feat: スライドの並べ替え・削除の検査と、書き換える内容の計算（スライドの並べ替え・削除 段階 2）"`

### Task 2: バックアップ・書き換え・承認と判定の引き継ぎ・失敗時の復元

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/reslide.py`
- Test: `tests/test_reslide.py`

**Interfaces:**
- Produces: `reslide.backup(work: Path) -> Path`（`<work>/.undo/reslide-<時刻>/` に、あるものだけをコピーして返す。同じ秒に 2 回呼んでも別のフォルダにする）。`reslide.restore(work: Path, undo: Path) -> None`（今の `slides/`・`choices/`・`script.md`・`design.md`・`rule-review.json` を消して、バックアップの中身で置き換える。バックアップに無いファイルは、今もなくす）。`reslide.apply(work: Path, ops: object, *, undo: Path | None = None) -> dict`（出力の JSON の辞書。`undo` が渡されたら、そのバックアップを使い、自分では取らず、失敗時もその `undo` から戻す）。
- Consumes: Task 1 の `plan`・`rewrite_*`・`candidates.prefixed`、`choices.fragment_hash`・`page_frag`・`frag_of`、`rulebook.read_reviews`・`clear_reviews`・`_write_reviews`（`rulebook` に公開の `write_reviews(work, reviews)` を 1 つ出す。中身は今の `_write_reviews`）、`script_lint.lint`。

- [ ] **Step 1: 失敗するテストを書く（RED）**（Task 1 の作業フォルダ。5 枚、承認・判定・絵つき）
  - `test_並べ替え_すべての場所が同じ番号になる`（受入条件 (a)）: 10 枚のサンプルで 5 枚目を 3 枚目の位置へ動かす。`slides/`・`choices/`・`script.md` の見出し・`design.md` の見出しと表と求める決定・`rule-review.json` の `page` が同じ新しい番号。`candidates.collect` が通り、`script_lint.lint` に新しい誤りがない。出力の `renamed` が前 → 新。
  - `test_削除_節と行と断片と選択と判定が消え番号が詰まる`（(b)）: 中ほどの 1 枚を削除。出力の `deleted`。`warnings` に `lint-script` の結果（紐づくページがなくなった成功条件の R37 など）が出る。
  - `test_承認は引き継がれ_絵のあるページも_finalize_の指紋照合が通る`（(c)）: 絵のあるページを動かし、`choices/<新>.json` の `frag` が、動かした後の `candidates.collect` の `fragment_hash` と一致する。`approvals_kept` に出る。
  - `test_動かす前に承認が今の断片と合っていなかったページは承認が外れたまま`（(c)）: 断片を書き換えて `frag` と合わなくしたページは、`frag` が元のまま（動かした後の断片とは一致しない）で `approvals_dropped` に出る。
  - `test_deck_の判定は消え_ページ単位の判定は有効なまま`（(d)）: `deck` の判定が 0 件。ページ単位の判定（絵のあるページを含む）は、動かした後も `consulting.evaluate` が `pending` にしない（`frag` が計算し直されている）。
  - `test_途中で失敗したら元どおりに戻る`（(e)）: 判定の書き込み（`rulebook.write_reviews`）を `monkeypatch` で失敗させる。`slides/`・`choices/`・`script.md`・`design.md`・`rule-review.json` が、実行前のバイト列と同じ。`*.new`・一時ファイルがない。
  - `test_バックアップが残り_clean_と_build_で消えない`（(e)）: 成功後に `.undo/reslide-*/` があり、`lifecycle.clean` のあとも残る。
  - `test_先頭が表紙でなくなる操作は何も書かない`: `plan` の検査が通らない `ops` で、全ファイルが元のまま、`.undo` も作られない。
- [ ] **Step 2: 失敗を確かめる** — Run: `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_reslide.py` / Expected: 新しいテストが FAIL。
- [ ] **Step 3: 実装** — `apply`: ① `plan` ② `backup`（`undo` が渡されていれば取らない）③ 書く内容をすべてメモリ上で計算（`script.md`・`design.md`・各断片のバイト列・各 `choices` の辞書・新しい判定の一覧。承認の `frag`・判定の `frag` は、動かす前に `rulebook.read_reviews`・`choices.frag_of`・今の `candidates.collect` で一致を確かめ、一致したものだけ、`candidates.prefixed(生のファイル, 新しい番号, 案)` から計算）④ 書き込み（`slides/` と `choices/` は、いったん別名 `*.reslide` に移してから最終の名前にする。`script.md`・`design.md`・`rule-review.json` は `.new` に書いて置き換える）⑤ 失敗（`BaseException`）なら `restore` して再送出。`deck` の判定は、`rewrite_reviews` が除く。出力の `predecessor_changed` は、新しい並びで直前のページの前の番号が、元の並びでの直前のページと違うもの。
- [ ] **Step 4: 通ることを確かめる** — Run: 上と同じ + `tests/test_rulebook*.py`（`write_reviews` の公開）/ Expected: PASS。
- [ ] **Step 5: コミット** — `git commit -m "feat: slides-apply の書き換え・バックアップ・承認と判定の引き継ぎ（スライドの並べ替え・削除 段階 2）"`

### Task 3: `slides-apply` コマンドと `choices-import` の `slides`

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/cli.py`（`cmd_slides_apply`・サブコマンドの登録・`cmd_choices_import`）、`plugins/pptx-maker/pptx_maker/choices.py`（`check` の対象・`slides` の取り出し）
- Test: `tests/test_reslide.py`、`tests/test_choices_slides.py`（新規）

**Interfaces:**
- Consumes: Task 2 の `reslide.plan`・`backup`・`restore`・`apply`。
- Produces: `slides-apply "<元データ>" --file ops.json`（成功は標準出力に出力の JSON・終了コード 0、検査・失敗は `エラー: …`・終了コード 2）。`choices.slides_of(text: str) -> dict | None`（貼り付けた JSON の `slides`。なければ `None`）。`choices.checksum` の対象は、`slides` があるときだけ `{"pages": pages, "slides": slides}`（`_parse` が使う。関数の引数は変えず、`_parse` の呼び出しで対象を作る）。`choices-import` の出力に、`slides` があったとき `"slides": <reslide の出力>` を足す。

- [ ] **Step 1: 失敗するテストを書く（RED）**
  - `test_slides_apply_は_ops_を適用して_JSON_を出す`（CLI。終了コード 0・出力の `renamed`・`undo`）。`test_slides_apply_検査に通らなければ終了コード_2_で何も書かない`。`test_slides_apply_ops_のファイルが読めなければ終了コード_2`。
  - `tests/test_choices_slides.py`: `test_slides_つきの貼り付けは_check_が_pages_と_slides_を対象にする`（`slides` があるときの `check` が、`{pages, slides}` の FNV-1a と一致するものだけ通り、`pages` だけの `check` は断る。`slides` がなければ今までの `check`）。`test_choices_import_は選択を書いてから並べ替える`（承認・コメント・選択を取り込み、番号が付け替わり、出力に `slides`）。`test_choices_import_並べ替えが失敗したら選択も断片も元に戻る`（`reslide.apply` の途中を失敗させる。`choices/`・`slides/` が実行前と同じ）。`test_choices_import_slides_が検査に通らなければ選択も書かない`。`test_choices_import_編集と並べ替えを同時に取り込める`（文言の編集をしたページの断片が書き換わり、そのページが動く）。
- [ ] **Step 2: 失敗を確かめる** — Run: `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_reslide.py tests/test_choices_slides.py` / Expected: 新しいテストが FAIL。
- [ ] **Step 3: 実装** — `cmd_slides_apply`（`_no_cfg`・`paths.resolve_work`・`ops.json` を JSON で読む・`reslide.apply`・例外は `OSError`/`ValueError` を `エラー:` で終了コード 2）。`cmd_choices_import`: `slides` があれば、書く前に `reslide.plan` で検査し（失敗は終了コード 2）、`reslide.backup` を取り、`choices.import_text` のあとに `reslide.apply(work, ops, undo=undo)`。どこで失敗しても `reslide.restore(work, undo)` して終了コード 2。`slides` がなければ、今までの処理と出力のまま。
- [ ] **Step 4: 通ることを確かめる** — Run: 上と同じ + `tests/test_choices*.py tests/test_cli*.py` / Expected: PASS。
- [ ] **Step 5: コミット** — `git commit -m "feat: slides-apply コマンドと choices-import の slides を足す（スライドの並べ替え・削除 段階 2）"`

### Task 4: 文書・計画の完了・全体の検証

**Files:**
- Modify: `docs/development.md`（コマンド一覧に `slides-apply`。`test_development_は_cli_のコマンドを網羅している` が見る）、`CLAUDE.md`（`.undo/`・`slides-apply`・`choices-import` の `slides`）、`plugins/pptx-maker/references/review-flow.md`（「Claude に渡す」の JSON の `slides` と `check` の対象。画面の操作は段階 3 と書く）、`docs/README.md`（台帳）
- Move: `docs/plans/slide-reorder-delete-2-slides-apply.md` → `docs/plans/archive/`（状態: 完了）

- [ ] **Step 1: 文書を直す** — `slides-apply` の入力（`ops.json`）・書き換える場所・バックアップ・出力・失敗時の復元・`deck` の判定が消えること・`design.md` の書き換えの範囲（見出し・表の先頭の列・求める決定）を、`docs/development.md` と `CLAUDE.md` に書く。`review-flow.md` の「Claude に渡す」の表に `slides`（`{"order": […], "delete": […]}`。並べ替え・削除があるときだけ。`check` は `{pages, slides}` を対象にする）を足す。README.md は変えない（画面の操作ができる段階 3 で書く）。
- [ ] **Step 2: 計画を完了にする** — 計画を `docs/plans/archive/` へ移し、`状態: 完了` にして、`docs/README.md` の「実装計画」の表から外す。
- [ ] **Step 3: 全体を確かめる** — Run: `.venv/Scripts/python.exe -m ruff check plugins tests`・`ruff format --check plugins tests`、`PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`（バックグラウンド）/ Expected: 通過。
- [ ] **Step 4: コミット** — `git commit -m "docs: slides-apply の説明を書く（スライドの並べ替え・削除 段階 2）"`
