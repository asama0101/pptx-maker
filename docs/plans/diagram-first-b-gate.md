状態: 進行中

# 図解と成功条件（段階 B: R17 の ng 化・絵の検査・finalize のゲート・承認の扱い）実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 選ばれた案に R17・R35・R36・R37 の NG があると `finalize` が止まり、絵の中の文字（20px 未満）と `data-alt` の抜けを `check` が違反にし、案の選択ページの一括承認がゲートの NG のページを承認しない。

**Architecture:** R17 は登録簿の区分を必須にして `_WARN_ONLY` から外し、`evaluate` が ng を出すようにする。`finalize` は `consulting.evaluate` の結果から、選ばれた案のゲートの NG を `problems` に足す（新しい関数 `consulting.gate_problems`）。絵の検査は、`measure.js` が絵の中の文字の実寸を測り、`check.check_model` が違反にする。案の選択ページは、`rv-data` にある結果（`RV`）からゲートの NG を数える。

**Tech Stack:** Python 3、pytest（Playwright のテストは `@pytest.mark.slow`）、ruff、`measure.js`（ブラウザで測る）、`review_page.py` 内の JavaScript。

**Spec:** `docs/spec/diagram-first-success-criteria.md`（進め方の段階 B。「実装者の判断に任せる点」の節の判断を含む）。段階 A は `docs/plans/archive/diagram-first-a-success-criteria.md`（完了）。

## Global Constraints

- ゲートの対象ルールは R17・R35・R36・R37 の 4 つ。`/pptx-maker:rules` で無効にしたルールは、`evaluate` の結果に出ないので、ゲートにも使わない。
- ゲートは、選ばれた案の `status == "ng"` だけを止める。AI 判定待ち（`pending`）は、既存の `consulting.pending_ai` が止めるので、ゲートでは重ねて数えない。
- `TEXT_MAX` は 400。R25 の区分は推奨のままで、超えても `warn`（ng にしない）。
- 絵の中の文字の下限は 20px（描画後の実寸）。`data-alt` が空か欠けていれば違反。
- 一括承認から外すのは、選ばれた案のゲートの NG と、R35・R36 の AI 判定待ち（`pending`）。個別の承認は、警告を出したうえで許す。
- 状態を載せる変数・ID・クラスは `rv-`・`--rv-` の接頭辞。`final.html` には足さない。
- コメント・コミットメッセージ・文書は日本語。コミットの type は英語。行末は LF。ruff と pytest は、リポジトリのルートで `PYTHONUTF8=1 .venv/Scripts/python.exe -m ruff check plugins tests`・`-m ruff format --check plugins tests`・`-m pytest -q -p no:cacheprovider`（全体で約 4 分）。
- 本計画の手順の中の「エスケープの `\n`」は、ファイルに書くときも文字として書く（コマンドの heredoc では、`chr(92)` で作る）。

## Review Focus

- R17 を無効にしたとき、`finalize` は R17 で止まらない（`evaluate` に出ないため）。ほかのルールの NG では止まる。
- ゲートは、選ばれた案だけを見る。選ばれなかった案の ng では止まらない。
- 表紙・区切り・裏表紙のページは、R17 の対象外のまま（ゲートで止まらない）。
- 資料全体の R37 が ng（成功条件が足りない）で、ページごとが ok のときも、`finalize` は止まる。
- 描画されない `svg text`（`<defs>`・`display:none` の中）は、絵の文字の検査に数えない。`viewBox` が拡大・縮小されている絵は、描画後の実寸で測る。
- `data-alt` が空白だけの絵も、違反にする。
- 一括承認で、案が未選択のページは、今までどおり「案が未選択」の理由で外れ、ゲートの理由と重ねて数えない。
- 個別の承認は、ゲートの NG のあるページでも通り、警告が出る。承認を取り消すと警告は消える。

---

### Task 1: R17 を必須（ng）に上げ、`TEXT_MAX` を 400 にする

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/consulting.py`（R17 の登録の区分・説明、`_WARN_ONLY`）、`plugins/pptx-maker/pptx_maker/candidates.py`（`TEXT_MAX`・その説明コメント）、`plugins/pptx-maker/references/consulting-rules.md`（R17・R25 の行、検査の種類の説明、チェックリストの「700 字」）
- Test: `tests/test_consulting.py`、`tests/test_candidates.py`（なければ `tests/test_consulting.py` に足す）

**Interfaces:**
- Consumes: 段階 A の登録簿（R17 は `_m("R17", "本体は視覚的な証拠", "推奨", "candidates", …)`、`_status`、`_WARN_ONLY`）。
- Produces: R17 の `level == "必須"` で、`_status(R17) == "ng"`。`candidates.TEXT_MAX == 400`。

- [ ] **Step 1: 失敗するテストを書く**。
  - `test_R17_は必須で_主役のない本文の案は_ng`: `tests/test_consulting.py` の作業フォルダのヘルパー（`_work`・`_slides`）に倣い、文字だけの案（`pp-text` だけ）の本文ページで `evaluate` の `pages["02"]["variants"][案]` の R17 が `ng`、`pp-table` を持つ案では `ok`。登録簿の R17 は `level == "必須"`。
  - `test_R17_は表紙と区切りと裏表紙では出ない`: 表紙・裏表紙のページの案に R17 が出ない（既存の `_NO_BODY`）。
  - `test_R25_は_400_字を超えると_warn`: `pp-text` の文字数が 400 字の案は R25 が出ず、401 字の案は R25 の `status == "warn"` で、メッセージに「400 字以内」を含む（`candidates.fragment_findings`・`evaluate` のどちらでもよい。`TEXT_MAX` を直接使わず、`"あ" * 400` と `"あ" * 401` で書く）。
  - 既存の登録簿の区分を見るテスト（`tests/test_consulting.py` の `FIXED` や、R17 が `warn` であることを前提にしたテスト）が落ちたら、新しい区分に直す。落ちるテストは `grep -n "R17" tests/*.py` で探す。

- [ ] **Step 2: 失敗を確かめる** — `pytest tests/test_consulting.py -q` が、R17 の `level`・`ng` と R25 の件数で失敗する。

- [ ] **Step 3: 実装する**。R17 の区分を `"必須"` にし、`_WARN_ONLY` から `"R17"` を外す。R17 の説明を「図・絵・表・グラフ（または図形・線で組んだ図）が主役でない案は ng」に直す。`TEXT_MAX = 400` にし、コメントの「最大 314 字」はそのまま残す。文書（`consulting-rules.md`）は、R17 の行の区分を必須、検査の種類の説明（「近似の機械検査（R15・R17・R20・R22・R30）」）から R17 を外す、R25 の説明とチェックリストの「700 字」を 400 に直す。`tests/test_consulting.py` の文書と登録簿の一致のテストが通ることを確かめる。

- [ ] **Step 4: R17 の誤検知を数える**。`candidates._has_main_visual` を、`plugins/pptx-maker/assets/components/` の本文ページ向けの見本と、`plugins/pptx-maker/assets/sample/` の断片（あれば）に当てる。主役なしと判定されたものがあれば、台帳に `Ruling:` で書き、見本として妥当な図なら `_has_main_visual` の判定を直す（直したときは、その見本を使う回帰テストを 1 件足す）。直さずに済むときは、台帳に「誤検知 0 件」と書く。

- [ ] **Step 5: 通ることを確かめる** — 全体の `pytest -q` と `ruff` が通る。

- [ ] **Step 6: コミット**

```bash
git add plugins tests
git commit -m "feat: R17 を必須（ng）に上げ、1 枚の文字量の上限を 400 字にする"
```

---

### Task 2: 絵の中の文字の大きさと `data-alt` を `check` が検査する

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/measure.js`（絵の測定。`pp-picture` の分岐）、`plugins/pptx-maker/pptx_maker/check.py`（`check_model`。定数 `PICTURE_TEXT_MIN_PX = 20`）、`plugins/pptx-maker/pptx_maker/fragcheck.py`（`RULE_OF` に `pictureText: R26` を足す）、`plugins/pptx-maker/references/check-rules.md`・`plugins/pptx-maker/references/picture-craft.md`・`docs/development.md`・`CLAUDE.md`（絵の検査の記述）
- Modify（違反が出たとき）: `plugins/pptx-maker/assets/components/pictures/*.html`（既存の見本 4 本）
- Test: `tests/test_picture_check.py`（新規）

**Interfaces:**
- Consumes: 測定のモデルの `picture` 要素（`{"kind": "picture", "idx", "alt", …}`）。
- Produces: `picture` 要素の `texts: list[{"size_px": float, "text": str}]`（描画された `svg text` 1 つにつき 1 件）。違反のコード `pictureText`（絵の中の文字が 20px 未満）と `pictureAlt`（`data-alt` が空か欠けている）。

- [ ] **Step 1: 失敗するテストを書く**（`tests/test_picture_check.py`）。
  - モデルを直接渡す単体のテスト（`check.check_model` の呼び方は `tests/test_check_core.py` に倣う）:
    - `test_絵の中の文字が20px未満なら_pictureText`: `picture` 要素に `texts: [{"size_px": 18, "text": "凡例"}]` → 違反に `rule == "pictureText"` があり、メッセージに「18px」と「20px」を含む。`size_px: 20` では出ない。
    - `test_data_alt_が空か空白なら_pictureAlt`: `alt: ""`・`alt: "  "` → `pictureAlt`。`alt: "構成図"` では出ない。
  - 測るテスト（`tests/_measure.py` のヘルパー、または `tests/test_picture.py` の見本のビルドの書き方に倣う。ブラウザを使うので `@pytest.mark.slow`）:
    - `test_絵の文字の実寸を測る`: `viewBox="0 0 640 360"` の SVG を幅 1280px の `pp-picture` に入れ、`<text font-size="12">` を置く → 測ったモデルの `texts[0]["size_px"]` が 24（12 × 2）、`<text font-size="9">` は 18。
    - `test_描画されない文字は数えない`: `<defs>`・`display:none` の中の `<text>` が `texts` に入らない。
  - 既存の見本 4 本（`assets/components/pictures/*.html`）を測って `check_model` に通すテスト `test_既存の絵の見本は検査に通る`（`@pytest.mark.slow`）。違反が出る見本は、Step 3 で直す。

- [ ] **Step 2: 失敗を確かめる** — `pytest tests/test_picture_check.py -q` が、`texts` がない・違反が出ない理由で失敗する。

- [ ] **Step 3: 実装する**。
  - `measure.js` の `pp-picture` の分岐で、`el.querySelectorAll('svg text')` のうち描画されるもの（`getScreenCTM()` が `null` でなく、`getBoundingClientRect()` の幅・高さが 0 でない）について、`size_px = parseFloat(getComputedStyle(t).fontSize) * ctm.a`（描画後の実寸。拡大縮小は `getScreenCTM` の `a` で表す）と `text`（最初の 20 字）を集めて `e.texts` に入れる。スライド全体の拡大（`rel` の換算がある場合）は、既存の `fontMin` の `size_px` と同じ基準にそろえる。
  - `check.check_model` に、`k == "picture"` の検査を足す: `alt` が空・空白なら `_v("pictureAlt", n, f"{label}: 絵に data-alt（代替テキスト）がありません")`、`texts` の各 `size_px < PICTURE_TEXT_MIN_PX` なら `_v("pictureText", n, f"{label}: 絵の中の文字 {size:g}px は下限 {PICTURE_TEXT_MIN_PX}px 未満です（「{text}」）")`。
  - `fragcheck.RULE_OF` に `"pictureText": "R26"` を足す（`pictureAlt` は R26 にしない。`build` の検査で止まる）。
  - 既存の見本 4 本で違反が出たら、見本の `font-size` や `data-alt` を直して通す（見本の見た目を大きく変えない）。直した見本は、`tests/test_picture.py` など既存のテストが通ることを確かめる。
  - 文書: `check-rules.md` の違反の表に `pictureText`・`pictureAlt` を足す。`picture-craft.md` の「検査」の節と、`CLAUDE.md` の「絵の中の文字の大きさと範囲は検査されない。`data-alt` の必須も検査しない」を、検査する内容（20px 未満・`data-alt` なし）に直す。`docs/development.md` の検査の表にも足す。

- [ ] **Step 4: 通ることを確かめる** — `pytest tests/test_picture_check.py tests/test_picture.py tests/test_docs.py -q` と、全体の `pytest -q`・`ruff` が通る。

- [ ] **Step 5: コミット**

```bash
git add plugins tests docs CLAUDE.md
git commit -m "feat: 絵の中の文字（20px 未満）と data-alt の抜けを check が違反にする"
```

---

### Task 3: `finalize` が、選ばれた案のゲートの NG で止まる

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/consulting.py`（関数 `gate_problems`・定数 `GATE_RULES`）、`plugins/pptx-maker/pptx_maker/finalize.py`（`problems` に足す）、`plugins/pptx-maker/references/review-flow.md`・`CLAUDE.md`（`finalize` の止まる条件）
- Test: `tests/test_finalize.py`、`tests/test_consulting.py`
- Modify（落ちる既存テストの fixture）: `tests/_flow.py` ほか。文字だけの案を承認して `finalize` するテストは、案に主役（`pp-table` など）を足し、AI 判定の記録（R35・R36）を `ok` で足す。ゲートを弱めて通さない。

**Interfaces:**
- Consumes: 段階 A の `consulting.evaluate(work, home=None, measure=False)` の戻り値（`rules`・`deck`・`pages[nn]["deck_rules"]`・`pages[nn]["variants"][案]`。各項目は `{"rule", "status", "message", "by"}`）。
- Produces: `GATE_RULES = ("R17", "R35", "R36", "R37")`、`gate_problems(work, picked: dict[str, str], home=None) -> list[str]`（`picked` は `{"02": "R1"}` の形で、選ばれた案。ゲートの NG ごとに 1 件の文）。文の形: ページごとは `S02: R17 本体は視覚的な証拠 が NG です（図・絵・表・グラフが主役になっていません）`、資料全体は `資料全体: R37 成功条件との対応 が NG です（設計図: 成功条件が 1 個です…）`。

- [ ] **Step 1: 失敗するテストを書く**。
  - `tests/test_consulting.py`（`gate_problems` の単体。作業フォルダは `tests/test_success_criteria.py` の `_work` に倣う）:
    - `test_gate_problems_は選ばれた案の_R17_ng_を返す`: 案 R1（文字だけ）・R2（`pp-table`）のページで、`picked={"02": "R1"}` → 1 件で `"S02: R17 本体は視覚的な証拠 が NG です"` を含む。`picked={"02": "R2"}` → 空（選ばれなかった案の ng は数えない）。
    - `test_gate_problems_は_R35_R36_の_ng_と資料全体の_R37_も返す`: `rule-review.json`（`{"reviews": [{"rule": "R36", "page": "02", "status": "ng", "message": "基準が読み取れない"}, …]}`）に R35・R36 の ng がある → それぞれ `S02: R36 図の自立性 が NG です（基準が読み取れない）`。成功条件が 1 個の設計図 → `資料全体: R37 …`。
    - `test_gate_problems_は_pending_では返さない`: R35・R36 の記録がない（`pending`）→ 空（`pending_ai` が止める）。
    - `test_gate_problems_は無効にしたルールを数えない`: `custom.json` の `overrides: {"R17": {"enabled": false}}`（`tests/test_success_criteria.py` の無効化のテストに倣う）→ R17 の ng は返らない。表紙・裏表紙のページは返らない。
  - `tests/test_finalize.py`: `test_finalize_はゲートの_ng_で止まる`: 承認済みの選択（`tests/_flow.py` の `write_choices`）で、選ばれた案が文字だけ → `ValueError` のメッセージに `"S02: R17 本体は視覚的な証拠 が NG です"`。CLI（`finalize --choices`）は終了コード 2 で、同じ文を標準エラーに出す（既存の `finalize` の失敗の扱いに倣う）。AI 判定が `pending` のときの文（既存）と、ゲートの文が、同じ `ValueError` に全件まとまる。

- [ ] **Step 2: 失敗を確かめる** — `pytest tests/test_consulting.py tests/test_finalize.py -q` が、`gate_problems` がない・止まらない理由で失敗する。

- [ ] **Step 3: 実装する**。`gate_problems` は `evaluate(work, home)` を 1 回呼び、`picked` の各 `nn` について `pages[nn]["deck_rules"]` と `pages[nn]["variants"][案]` を調べ、`rule in GATE_RULES` かつ `status == "ng"` の項目を文にする。`deck` の R37 の ng も文にする（資料全体）。ルール名は `evaluate` の戻り値の `rules`（有効なルール）から引く。`finalize` は、`pending_ai` の確認のあとで `problems.extend(consulting.gate_problems(work, picked, home))` を呼ぶ（`picked` は、承認済みで通ったページだけの `{nn: 案}` を、そのまま作る）。`script.md` がない作業フォルダでは、`gate_problems` を呼ばない（`evaluate` が `script.md` を要るため）。
  - 落ちる既存テストを、Task の「Modify（fixture）」のとおり直す。

- [ ] **Step 4: 文書を直す**。`CLAUDE.md` の 4 項（`finalize` の確認の列挙）と `references/review-flow.md` に、「選ばれた案が R17・R35・R36・R37 のいずれかで NG なら止まる。無効にしたルールは数えない。直すのは断片・原稿・設計図で、直したら判定をやり直して再承認する」を足す。`tests/test_docs.py` が通ることを確かめる。

- [ ] **Step 5: 通ることを確かめる** — 全体の `pytest -q`・`ruff` が通る。

- [ ] **Step 6: コミット**

```bash
git add plugins tests CLAUDE.md
git commit -m "feat: 選ばれた案に R17・R35・R36・R37 の NG があると finalize が止まる"
```

---

### Task 4: 案の選択ページの承認の扱い（一括承認から外し、個別承認は警告つき）

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/review_page.py`（JS の `bulkApprove`・個別の承認のクリック処理・新しい関数 `gateIssues`）、`plugins/pptx-maker/references/review-flow.md`
- Test: `tests/test_review_page_gate.py`（新規。`@pytest.mark.slow`）
- Modify（落ちる既存テストの fixture）: `tests/test_review_page_bulk_approve.py` ほか。承認するページの案に主役を足し、`rule-review.json`（R35・R36 を `ok`）を書く補助関数を `tests/test_review_page_checks.py` に足して使う。

**Interfaces:**
- Consumes: ページ内の `RV`（`rv-data`）、既存の JS の `pageRules(nn, k)`（`{rule, status, message, by, scope}` の一覧）・`approveOne(nn)`・`bulkApprove()`・`S[nn].pick`。
- Produces: JS `gateIssues(nn)`: 選んだ案（`S[nn].pick`）の `pageRules` のうち、`rule` が `R17`・`R35`・`R36`・`R37` で、`status === "ng"`、または `rule` が `R35`・`R36` で `status === "pending"` のものの配列。`RV` がない（`null`）か、案が未選択なら空。

- [ ] **Step 1: 失敗するテストを書く**（`tests/test_review_page_gate.py`。ページを開く fixture は `tests/test_review_page_bulk_approve.py` の `page` に倣う）。
  - `test_一括承認はゲートの_NG_のページを承認せず理由を出す`: 02 が文字だけの案（R17 が ng）で案を選択済み、01・03 は承認できる → 「選択済みを一括承認」のあと、02 の状態が「承認済み」でなく、`#rv-bulk-msg` に「ゲートの NG あり」と `R17` を含む。
  - `test_一括承認は_R36_の_AI_判定待ちのページも承認しない`: 02 は主役ありで R35・R36 の記録がない → 承認されず、メッセージに `R36`（判定待ち）を含む。R35・R36 を `ok` で記録したページは承認される。
  - `test_個別の承認は警告つきで通る`: ゲートの NG のあるページで「承認」を押すと、状態が「承認済み」になり、そのページの `.rvnote` に「finalize で止まります」と `R17` を含む。「承認を取り消す」で警告が消える。
  - `test_案が未選択のページは未選択の理由だけ`: 案が未選択のページが、「案が未選択」で外れ、ゲートの理由に重ならない。
  - `test_ゲートのルールを無効にすると外れない`: `custom.json` で R17 を無効にして `review-page` を作る → 文字だけの案でも一括承認される（`RV` に R17 が出ないため）。

- [ ] **Step 2: 失敗を確かめる** — `pytest tests/test_review_page_gate.py -q`（slow を含めて実行）が、承認されてしまう・警告が出ない理由で失敗する。

- [ ] **Step 3: 実装する**。`gateIssues` を足し、`bulkApprove` の分岐に `why.gate`（理由の表示は「ゲートの NG あり（直してから承認）」。`edits`・`comment` の後ろ、`nopick` の前の順に並べる。案が未選択のページは `nopick` で先に外す）を足す。個別の承認のクリック処理は、`approveOne(nn)` のあとに、`gateIssues(nn)` が空でなければ `note`（`.rvnote`）に「この案には finalize で止まる指摘があります: R17 …（承認はできますが、直さないと finalize で止まります）」を出す。`refresh()` や `touch()` で `note` が書き換わる既存の動きを確かめ、承認の取り消し・案の選び直しで警告が消えるようにする。JS の変数・ID・クラスは `rv-` の接頭辞（既存の `rv-bulk-msg` などに合わせる）。
  - 落ちる既存テストを、Task の「Modify（fixture）」のとおり直す。

- [ ] **Step 4: 文書を直す**。`references/review-flow.md` と `CLAUDE.md` の 3 項の「選択済みを一括承認」の記述に、ゲートの NG と AI 判定待ち（R35・R36）のページを承認しないこと、個別の承認は警告つきで通ることを足す。

- [ ] **Step 5: 通ることを確かめる** — 全体の `pytest -q`（slow を含む）・`ruff` が通る。

- [ ] **Step 6: コミット**

```bash
git add plugins tests CLAUDE.md
git commit -m "feat: 一括承認はゲートの NG のページを承認せず、個別の承認は警告を出す"
```

---

### Task 5: 文書・ADR・台帳と、段階 B の完了

**Files:**
- Create: `docs/adr/0006-finalize-gates-on-selected-variant-ng.md`
- Modify: `docs/README.md`、`docs/spec/diagram-first-success-criteria.md`（必要なら）
- Move: `docs/plans/diagram-first-b-gate.md` → `docs/plans/archive/`

**Interfaces:** なし（文書のみ）。

- [ ] **Step 1: ADR を書く**（先頭は `状態: 採用`）。題は「選ばれた案のゲートの NG（R17・R35・R36・R37）で `finalize` を止める」。決めたこと（R17 を必須に上げる・ゲートは選ばれた案の ng だけで `pending` は既存の確認に任せる・無効にしたルールは数えない・一括承認は NG と判定待ちを外し個別承認は警告つき）、理由（承認のあとに目的とずれた案が通るのを止める。承認の前に気づけるようにする）、結果（R17 は近似なので誤検知がそのまま止める理由になる。無効にする逃げ道がある）、別案（`finalize` の警告にとどめる。NG のページの承認を禁止する）を書く。
- [ ] **Step 2: 台帳（`docs/README.md`）を直す**。ADR の表に 0006 を足し、実装計画の表の行を外す（「進行中の計画はない」に戻す）。計画の先頭を `状態: 完了` にして `docs/plans/archive/` へ移す。
- [ ] **Step 3: 設計書の整合を確かめる**。`docs/spec/diagram-first-success-criteria.md` の B の記述（R17・`TEXT_MAX`・絵の検査・ゲート・承認）が、実装（Task 1〜4 の台帳の `Ruling:`）と食い違っていれば直す。
- [ ] **Step 4: 検証して完了する** — 全体の `pytest -q`・`ruff check`・`ruff format --check` が通る。
- [ ] **Step 5: コミット**

```bash
git add docs
git commit -m "docs: finalize のゲートの ADR 0006 を足し、段階 B を完了する"
```
