## 概要
pptx-maker プラグイン（リポジトリ `D:\claude\local-repo\pptx-maker`）を実際に動かして見つかった、案の選択ページ（`review.html`）まわりの 4 件を扱う。実際に変えるのは件 1 と件 4 で、件 2 と件 3 は変えない。

### 入力
- 依頼文の要約: 動作確認で修正したい箇所が 4 つある。(1) PPTX 作成になったら review.html は自動的に閉じる。(2) 修正したらコメント欄は空白にする。(3) 「フォルダを選ぶ」を押しても反応がない（PPTX を作ったあとの review.html で試した）。(4) 縦読みの「直前からの接続語」は、ヘッドメッセージの左に配置する。
- 参考資料: なし。確認に使ったコード: `plugins/pptx-maker/pptx_maker/review_page.py`、`plugins/pptx-maker/skills/create/SKILL.md`、`plugins/pptx-maker/skills/edit/SKILL.md`、`plugins/pptx-maker/references/review-flow.md`、`tests/test_docs.py`。

### 決定の要約
- 件 1: build が成功したあと、Claude が review.html のタブだけを `browser_tabs` で閉じる手順を、create と edit のスキルに足す。
- 件 2: 変更しない。作り直したページはすでにコメント欄が空で開くので、修正は要らない。
- 件 3: 変更しない（いまの仕組みのまま）。
- 件 4: 縦読みタブの表の列を、題｜直前からの接続語｜ヘッドメッセージ の順にする。

決定の木: 2026-12-01-review-page-fixes-design-tree.svg

## 流れ
1. 件 1: create の 6 章で、`build`（または `build-overwrite`）が成功したあとに、review.html のタブを閉じる 1 行を足す。手順の詳細は `references/review-flow.md` に書く（create の SKILL.md は本文が上限の 6000 字に達しているため）。edit の SKILL.md にも、build-overwrite 成功後に同じ 1 行を足す。
   手順は、`browser_tabs` で review.html のタブを選んで閉じる。既定のブラウザで開いたタブは Claude から閉じられないので、「手で閉じてください」と案内する。
   `allowed-tools`（create・edit の frontmatter）に `mcp__playwright__browser_tabs` を足し、`tests/test_docs.py` の `_MCP` を合わせる。
2. 件 2: コードもテストも変えない。作り直したページが空で開くことは、この会話の 07 と 11 で確かめ済みで、利用者の回答は「すでにコメント欄が空で開くなら修正不要」だった。利用者に、その旨を報告する。
3. 件 4: `plugins/pptx-maker/pptx_maker/review_page.py` の `renderVert` で、列の見出し `cols` と行の `td` の並びを、「ページ｜題｜直前からの接続語｜ヘッドメッセージ｜論点｜指摘｜人の確認」にする。`references/review-flow.md` の縦読みの記述と、`tests/test_review_page_rules.py` の列の順の確認を合わせる。README に縦読みの記述はないので、README は変えない。
4. 検証: `ruff` と `pytest` を実行する。

## 受入条件
- (a) create と edit の SKILL.md に、build 成功後に review.html のタブを閉じる 1 行があり、`references/review-flow.md` に、`browser_tabs` で閉じる手順と、既定のブラウザで開いたタブを手で閉じる案内がある。`allowed-tools` に `mcp__playwright__browser_tabs` がある。
- (b) 縦読みタブの表で、「直前からの接続語」の列が「ヘッドメッセージ」の列の直前（左）にある。テストで列の順を確かめる。
- (c) 「フォルダを選ぶ」の処理（`review_page.py` の `__pickdir` を置く処理と、`pick-dir`）の行が変わらない。
- (d) 件 2 の対応は、コードの差分を含まない。
- (e) `ruff` と `pytest`（`tests/test_docs.py` を含む）が通る。

## 非目標
- 「フォルダを選ぶ」の挙動の変更（Claude が応答しないときの表示、中継サーバー、ボタンの廃止を含む）。利用者が「いまのままで変更無し」と決めた。
- ページ側で自動的に閉じる仕組み、または build の成功をページに知らせる仕組み。
- 版（`plugin.json` など）の更新。
- 件 2 の回帰テストと、コメント欄を空にする追加の処理。

## リスク
- 既定のブラウザで開いたタブは Claude から閉じられず、残る。残ったタブでは「フォルダを選ぶ」は引き続き無反応になる（件 3 は変更しない決定のため）。
- 件 2 で利用者が見た場面は、確認できていない。同じことが再び起きたら、そのときの操作を教えてもらい、原因を探し直す。
- `browser_tabs` で review.html のタブを選び間違えると、別のタブを閉じる。手順に「review.html の URL のタブだけを閉じる」と書く。

## 決定ログ
- Q1: A（build 成功後に Claude が Playwright のタブを閉じる）。閉じる道具は Q5 で決めた。
- Q2: 利用者の回答は「すでにコメント欄が空で開くなら修正不要」。
- Q3: 利用者の回答は「いまのままで変更無し」。
- Q4: A（列を入れ替え、題｜直前からの接続語｜ヘッドメッセージ の順）。
- Q5: A（`browser_tabs` で、review.html のタブだけを閉じる）。
