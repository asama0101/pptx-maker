状態: 完了

# 案の選択ページの改修（確認の一本化・注意の強調・保存先の指定）の実装計画

SPEC: [spec/review-page-approval-and-output.md](../../spec/review-page-approval-and-output.md)。番号（受け入れ条件 1〜10）は SPEC のもの。

## 進め方

- 修正 1 → 修正 2 → 修正 3 の順で、PR を 3 つに分ける（`feat/approval-merge-checks`・`feat/attention-highlight`・`feat/output-dir`）。各 PR の最後に、文書も直す。
- 各タスクは「テストを書く（落ちるのを確かめる）→ 実装 → 通るのを確かめる」。検証はリポジトリのルートで、`.venv\Scripts\python -m ruff check`・`-m ruff format --check`・`-m pytest -m "not slow"`。ページの見た目と Chromium を使うものは `-m slow` も通す。
- 版（0.5.0）は、3 つの PR が入ったあとの別の PR（`chore:`）で上げる。

## 修正 1: 確認の一本化（PR 1）

### タスク 1-1: `checks` を取り込みから外す（`choices.py`）

- 変更: `_parse` の `checks` の検査と保存を消す。`load` が `checks` を返さない（残っているファイルの `checks` は無視）。`resolve` の `_keep_checks` を消す。`checksum` は変えない。
- 検証: `tests/test_choices.py` に、(a) `checks` を含む JSON を取り込んでもエラーにならず、`choices/<NN>.json` に `checks` が書かれない、(b) `checks` を持つ既存ファイルを `load` しても `checks` が出ない、(c) `choices-resolve` のあとにも `checks` が残らない、を足し、落ちるのを確かめてから実装する。（受け入れ 4）

### タスク 1-2: 確認欄と警告を消し、承認＝確認にする（`review_page.py`）

- 消す: `buildDeck` と `rv-deck` の欄・CSS、`unchecked`・`bodyPages`・`deckLeft`・`humanLeft`、`WARN` と `hwarn`、`S[nn].checks`・`cleanChecks`、渡す JSON の `checks`、「人の確認 未了」の表示。
- 直す: `bulkApprove` の理由を 3 種類（編集あり・コメントあり・案が未選択）にする。人のルールのセル（`HUM` を見る箇所）は、承認済み→「確認済み」、それ以外→「未確認」と、承認から導く。資料全体の列は、本文の全ページが承認済みのときだけ「確認済み」。
- 足す: 「選択済みを一括承認」の下と、各カードの承認ボタンの近くに、「承認すると、数値・機密・決定事項（R32〜R34）を確認したものとします」を出す。
- 検証: `tests/test_review_page_checks.py` と `tests/test_review_page_bulk_approve.py` を、次の内容に書き直す。(a) 「資料全体の確認」の ID・文言がページにない、(b) 個別の承認だけで R32〜R34 のセルが「確認済み」になり、承認の取り消し・案の選び直し・コメントで「未確認」に戻る、(c) 一括承認の理由が 3 種類、(d) 渡す JSON に `checks` がない。（受け入れ 1・2・3・4）

### タスク 1-3: 文書を直す

- 直す所: `references/review-flow.md`（人の確認の節・承認の節・伝える文）、`CLAUDE.md`（3 章の「ルール表示」の人の確認の説明）、`README.md`、`docs/usage.md`。
- 検証: `grep -rn "資料全体の確認" --include=*.md --include=*.py .` が、`docs/spec-grill/` と、SPEC・計画（変更の記録として書いたもの）以外に出ない。`pytest tests/test_docs.py` が通る。

## 修正 2: 注意の強調（PR 2）

### タスク 2-1: ページごとの注意の件数を、ページ側で数える（`review_page.py`）

- 数える: ルール検査の注意（`status == "warn"`。選んでいる案の分。未選択は全案のうち最大）＋ `review-page` の警告（主役が図でない案。`build()` が `warnings` から案ごとに埋め込む）。資料全体の注意も数える。
- 検証: 注意が 0・1・複数のページと、案を選び直して件数が変わる場合を、テストで確かめる。

### タスク 2-2: B 左の一覧・C カードを強調する

- B: 注意があるページの行を琥珀色にし、「注意 n」のバッジ（白文字・濃い琥珀地）を付ける。承認済み・コメントありの印と色を分ける。資料全体の行も同様。
- C: 注意があるページは「このページのルール」を最初から開く。注意の行を琥珀色にし、見出しの横に「注意 n」のバッジを付ける。OK の行は閉じる。
- 守ること: 琥珀色の文字のコントラストは 4.5 以上。色だけで伝えず、文字とアイコンを併用する。CSS の変数は `--rv-` の接頭辞（`theme.css` と同名にしない）。注意があっても承認は止めない。
- 検証: `tests/test_review_page_*` に、(a) 注意があるページにだけ B・C の印が出る、(b) 注意が 0 件のページは今のまま、を足す（受け入れ 5）。Playwright で `review.html` を開き、サンプル（注意のあるページ）のスクリーンショットを撮って、Artifact の B・C と見比べる。

### タスク 2-3: 文書を直す

- 直す所: `references/review-flow.md`（ルールのタブ・バッジの節）、`CLAUDE.md`、`docs/usage.md`、`docs/images/review-page.png`（画面が変わるので撮り直す）。

## 修正 3: 保存先の指定（PR 3）

### タスク 3-1: 保存先の検査（`paths.py`）

- 足す: `check_out_dir(path) -> Path`（SPEC の検査の表。失敗は `LayoutError` ではなく `ValueError` で理由つき）。
- 検証: `tests/test_paths.py` に、通る（存在・書ける）と、断られる 5 種（UNC・相対・存在しない・プラグイン内・`.pptx-maker-source` の中）を足す。（受け入れ 6 の前半）

### タスク 3-2: 取り込みが `outdir` を受ける（`choices.py`・`cli.py`）

- 足す: `choices.outdir_of(text)`（`color_of` と同じ形。JSON の `outdir` を取り出して検査する）。`cmd_choices_import` が、選択を書く前に検査し、通れば `template.json` の `out_dir` を書き、出力に `outdir` を足す。通らなければ全件エラー（終了コード 2）で何も書かない。
- 検証: `tests/test_choices.py` に、(a) `outdir` あり・なし、(b) 不正な値で何も書かれない（選択も `template.json` も）、(c) `base`・`check` が `outdir` に影響されない、を足す。（受け入れ 6）

### タスク 3-3: `build` の既定の PPTX の置き場（`cli.py`）

- 変える: `default_out` を、`cfg.get("out_dir")` があれば `<out_dir>/<成果物名>.pptx` にする。`--out` が優先。既存の PPTX の扱い（終了コード 4）は変えない。
- 検証: `tests/test_build_out.py` に、`out_dir` あり／なし／`--out` 併用を足す。（受け入れ 7）

### タスク 3-4: `relocate`・`relocate-overwrite`（`lifecycle.py`・`cli.py`）

- 足す: `lifecycle.relocate(work) -> Path | None`（SPEC の動作。移し先があれば `FileExistsError`、失敗時は半端な移し先を消して元を残す）。サブコマンド 2 つ（`init-overwrite` などと同じ並びで登録する）。
- 検証: 新しいテスト `tests/test_relocate.py`: 移す・元が消える・空になった `.pptx-maker-source` が消える・`out_dir` なしと同じ場所は `{"moved": false}`・移し先ありで終了コード 4・上書き版・途中で失敗しても元が残る（`shutil` を失敗させる）。`tests/test_overwrite_subcommands.py` に 2 つを足す。（受け入れ 8）

### タスク 3-5: `pick-dir`（`cli.py`）

- 足す: `pick-dir [--initial]`。PowerShell（`-NoProfile -STA`）でフォルダ選択ダイアログを開き、`{"path": …}` を出す（キャンセルは `null`）。10 分で切る（終了コード 2）。起動の部分は 1 つの関数にして、テストで差し替えられるようにする。
- 検証: 新しいテスト: 選択・キャンセル・時間切れの出力と終了コード（起動の関数を差し替える）。手で 1 回、実際のダイアログが開いて、選んだパスが返るのを確かめる。（受け入れ 9）

### タスク 3-6: ページの「保存先」の行（`review_page.py`）

- 足す: 保存先の行（表示・入力欄・「フォルダを選ぶ」・説明）、入力値の形の検査（空・相対・UNC）、`localStorage`、変えたときだけ渡す JSON に `outdir`、`window.__pickdir`・`window.__claudeDriven`・`window.__setOutdir`。
- 検証: ページのテストに、(a) 既定が今の保存先（`template.json` の `out_dir`、なければ元データの 2 つ上）、(b) 不正な入力でエラー表示、(c) `outdir` が渡す JSON に出る（変えたときだけ）、(d) `__claudeDriven` がないと「フォルダを選ぶ」が案内を出し、`__pickdir` を置かない、を足す。（受け入れ 10 の一部）

### タスク 3-7: スキルと文書を直す

- 直す所: `skills/create/SKILL.md`（5 章の 2 で `__claudeDriven` を置く・待ちの関数の置き換えと `pickdir` の処理・6 章で `clean` のあとに `relocate`）、`references/review-flow.md`（待ちの関数・渡す JSON の `outdir`・保存先の節）、`references/design-script.md`（作業フォルダの節）、`references/check-rules.md`（完了後の片付け。元データの場所）、`CLAUDE.md`（アーキテクチャの冒頭・選択ページの節）、`README.md`、`docs/usage.md`。
- 検証: `pytest tests/test_docs.py` が通る（`${CLAUDE_PLUGIN_ROOT}` の規則・削除したコマンド名の規則）。待ちの関数は、文字列をそのままページで評価して、`handoff`・`pickdir`・`null` の 3 つの戻りを確かめる。

### タスク 3-8: サンプルで通す（受け入れ 10）

- やること: 新しい作業フォルダで、サンプル（`assets/sample/picture/incident-report.md`）を create で最後まで通す。途中で、(a) パス入力で保存先を指定する、(b) 「フォルダを選ぶ」で指定する、の 2 回。PPTX と `.pptx-maker-source/<名>/` が保存先に入り、元の場所には残らないことを確かめる。確認のあと、作ったファイルは利用者の承認を得て消す。

## 最終タスク（固定）

1. SPEC を、実装した動作に合わせる（`docs/spec/review-page-approval-and-output.md`。「状態」の列は、決定のままでよい。実装で変えたことがあれば本文を直す）。
2. ADR を追加する。候補: (a) 人の確認を承認に統合し、`checks` を廃止した理由、(b) 保存先を `build` のあとの `relocate` で移す方式にした理由（作業フォルダのパスが、一時フォルダの名前と選択の指紋に入るため）。
3. 台帳（`docs/README.md`）を更新する。
4. この計画の状態を `完了` にして、`docs/plans/archive/` へ移す。
