状態: 進行中

# 図解と成功条件（段階 C: 絵の見本 5 本・部品・作法）実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 表現の系統ごとの絵の見本 5 本（`proportion-bar`・`impact-timeline`・`layers-bandwidth`・`path-overlay`・`payback-curve`）と部品を足し、`picture-craft.md` に「図の設計の手順」「5 本の作法」「題材と表現の対応表」を書き、R35 の採点表に成功条件の確認を足す。見本にない題材も、主張の種類から表現を選んで描けるようにする。

**Architecture:** 見本は既存の 4 本と同じ形（`assets/components/pictures/<名前>.html`。先頭コメントに用途・差し替える所・守ること・`data-alt`）で足す。部品は `parts.svg` に足し、見本の `<symbol>` は `parts.svg` と一致させる（既存のテストが検査する）。作法・手順は `references/` に書く（create の SKILL.md は字数上限があるので触らない）。R35 の採点表は `consulting.py` の登録簿に足す。

**Tech Stack:** SVG（インライン。色は `sv-f-*`・`sv-s-*` のクラスだけ）、pytest（Playwright を使うテストは `@pytest.mark.slow`）、ruff。

**Spec:** `docs/spec/diagram-first-success-criteria.md`（進め方の段階 C。「流れ」の 3、「受入条件」の (g)）。段階 A・B の計画は `docs/plans/archive/`。

## Global Constraints

- 既存の見本 4 本（`traffic-flow`・`network`・`failure`・`annotate`）は変えない。
- 絵の中の色は `sv-f-*`・`sv-s-*` のクラスだけ。リテラルの色は使わない。文字は 20px 以上。`viewBox` は絵の大きさ（`0 0 1152 366`）。`data-alt` は 1〜2 文。
- 矢印の `marker` は path の終点だけに付くので、矢印は 1 本ずつ別の `<path>`。`<defs>` の `symbol`・`marker` は、絵の `<svg>` の中に置く。
- 素材に無い数字・固有名詞は作らない。見本の数値は「xx」か、形と比率を見せる仮の値（先頭コメントに「差し替える」と書く）。
- 1 つの見本につき、強調色は目立たせたい 1 点だけ。区別は線種・太さ・濃淡・番号で行う。
- 見本の構成は既存と同じ「題 → ヘッドメッセージの帯 → チャートタイトル → 絵 → 注（末尾は「→ 含意」）」。
- コメント・コミットメッセージ・文書は日本語。コミットの type は英語。行末は LF。`PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` と `ruff check plugins tests`・`ruff format --check plugins tests` はリポジトリのルートで実行する。
- `tests/test_docs.py` の制約（SKILL.md のハードコードしたパスなし・LibreOffice を依存として書かない・削除したコマンドの名前を書かない）を守る。

## Review Focus

- 9 本を 1 つの資料にビルドしても、`check` の違反が 0 件（重なり・はみ出し・20px 未満・`data-alt` の抜けがない）。
- 見本の `<symbol>` が `parts.svg` と一致する（見本だけ書き換えると落ちる）。
- 見本の先頭コメントに「用途」「差し替える所」「守ること」「data-alt」がある。
- 文書: `components.md` の一覧と `picture-craft.md` に、5 本の名前がすべて載る。`design-script.md` の `図表` の種類名（段階 A で書いた集合）と、見本の名前が一致する。
- `picture-craft.md` の「一言提案（強制しない）」の記述が、`図だけで伝わること` を書く手順に置き換わり、古い記述が残らない。

---

### Task 1: 部品（ラック・建物・盾）を `parts.svg` に足す

**Files:**
- Modify: `plugins/pptx-maker/assets/pictures/parts.svg`（先頭コメントの種類の一覧にも足す）
- Test: `tests/test_picture.py`（`test_parts_svgは…` の `need` に id を足す）

**Interfaces:**
- Consumes: 既存の部品と矢じり `m-acc`・`m-emph`。
- Produces: `i-rack`（ラックの正面。ユニットの段が並ぶ）、`i-building`（建物。拠点・データセンター）、`i-shield`（盾。防御）の `<symbol viewBox="0 0 64 64">`。色はクラスだけ。

- [ ] **Step 1: 失敗するテストを書く**。`need` に `"i-rack"`・`"i-building"`・`"i-shield"` を足す。
- [ ] **Step 2: 失敗を確かめる** — `pytest tests/test_picture.py -q -k parts_svg` が、足りない id で失敗する。
- [ ] **Step 3: 実装する**。3 つの `<symbol>` を既存のアイコンと同じ作り（64×64）で足し、先頭コメントの「種類」に追記する。
- [ ] **Step 4: 通ることを確かめる** — 同じコマンドが通る（リテラルの色がない検査も）。
- [ ] **Step 5: コミット** — `feat: 絵の部品にラック・建物・盾を足す（図解と成功条件 段階 C）`

### Task 2: 量・時間・曲線の見本 3 本（`proportion-bar`・`impact-timeline`・`payback-curve`）

**Files:**
- Create: `plugins/pptx-maker/assets/components/pictures/proportion-bar.html`、`impact-timeline.html`、`payback-curve.html`
- Test: `tests/test_picture.py`（`SAMPLE_NAMES` に足す。全見本のビルドの枚数 `== 4` を `len(SAMPLE_NAMES)` に直す）

**Interfaces:**
- Consumes: 既存の見本の構成（`failure.html` を手本にする）、`sv-f-*`・`sv-s-*`。部品は使わない（図形とパスだけ）。
- Produces:
  - `proportion-bar`: 工数を帯の長さにして、現行と改善後を同じ軸に並べる。削減分を点線の枠で示し、結論を図の中のラベルに入れる。
  - `impact-timeline`: 時間軸（目盛り）に、影響の大きさを面積で重ねる。検知が遅れた区間を括弧で示し、強調は検知遅れの 1 点だけ。
  - `payback-curve`: 累積の曲線（`C` のベジェ）に、損益の面（濃淡で塗り分け）と社内基準の線（破線）を重ね、回収点だけ強調色の印を付ける。

- [ ] **Step 1: 失敗するテストを書く**。`SAMPLE_NAMES` に 3 本を足す。
- [ ] **Step 2: 失敗を確かめる** — `pytest tests/test_picture.py -q -k "先頭コメント"` が、ファイルがなくて失敗する。
- [ ] **Step 3: 実装する**。3 本を既存の見本と同じ構成で書く。先頭コメントに用途・差し替える所（軸・値・ラベル・`data-alt`・注）・守ること（色はクラスだけ、文字 20px 以上、強調は 1 点）を書く。ラベルに、結論・比較の基準・数値（または xx）・単位・強調の 1 点を入れる。
- [ ] **Step 4: 目で確かめる** — 1 本ずつ絵にして（`build` の PNG かブラウザ）、はみ出し・重なり・読みにくい所がないことを確認し、直す。
- [ ] **Step 5: 通ることを確かめる** — `pytest tests/test_picture.py -q` が通る（`slow` を含む。違反 0 件）。
- [ ] **Step 6: コミット** — `feat: 絵の見本に量・時間・曲線の 3 本を足す（図解と成功条件 段階 C）`

### Task 3: 層と経路の見本 2 本（`layers-bandwidth`・`path-overlay`）

**Files:**
- Create: `plugins/pptx-maker/assets/components/pictures/layers-bandwidth.html`、`path-overlay.html`
- Test: `tests/test_picture.py`（`SAMPLE_NAMES` に足す）

**Interfaces:**
- Consumes: Task 1 の部品と既存の部品、`m-acc`・`m-emph`。見本の `<symbol>` は `parts.svg` と一致させる。
- Produces:
  - `layers-bandwidth`: コア・分配・アクセスの 3 層を帯（パネル地）で重ね、層の間の線の太さで帯域、線種・濃淡で VLAN の系統を示す。太さと帯域の凡例を図の中に入れる。強調は障害の区間 1 つだけ。
  - `path-overlay`: 同じ機器配置の上に、正常時（実線）と障害時（破線）の経路を重ね、番号を付ける。強調は切り替わる点 1 つだけ。

- [ ] **Step 1: 失敗するテストを書く**。`SAMPLE_NAMES` に 2 本を足す。
- [ ] **Step 2: 失敗を確かめる** — `pytest tests/test_picture.py -q -k "先頭コメント"` が失敗する。
- [ ] **Step 3: 実装する**。Task 2 と同じ構成で書く。矢印は 1 本ずつ別の path。凡例の文字も 20px 以上。
- [ ] **Step 4: 目で確かめる** — Task 2 の Step 4 と同じ。
- [ ] **Step 5: 通ることを確かめる** — `pytest tests/test_picture.py -q` が通る（9 本を 1 つの資料にビルドして違反 0 件）。
- [ ] **Step 6: コミット** — `feat: 絵の見本に層と経路の 2 本を足す（図解と成功条件 段階 C）`

### Task 4: 作法・図の設計の手順・対応表を書く

**Files:**
- Modify: `plugins/pptx-maker/references/picture-craft.md`、`plugins/pptx-maker/references/components.md`（絵の見本の一覧）
- Test: `tests/test_docs.py`

**Interfaces:**
- Consumes: Task 2・3 の見本の名前と構図。スペックの「図の設計の手順」（5 段階）と「題材と表現の対応表」。
- Produces: `picture-craft.md` に「図の設計の手順」（主張の種類 → 表現 → 見本の構図を借りる → 数字がなければ `xx` → 箱と矢印なら `pp-shape`）、5 本の作法（既存の 4 種の表に 5 行）、「題材と表現の対応表」、「見本の使い方」（なぞらない・同じページの案どうしで構図を使い回さない・承認された `絵/自由` の図を見本の候補にする）。

- [ ] **Step 1: 失敗するテストを書く**。`tests/test_docs.py` に、`assets/components/pictures/*.html` の名前ごとに、`components.md` と `picture-craft.md` に載っていること、`picture-craft.md` に「図の設計の手順」「題材と表現の対応表」の見出しがあることを検査するテストを足す。
- [ ] **Step 2: 失敗を確かめる** — `pytest tests/test_docs.py -q` が、名前と見出しの不足で失敗する。
- [ ] **Step 3: 文書を書く**。冒頭の見本の列挙に 5 本を足す。「4 種の作法」は「9 種の作法」にして 5 行を足す（見出しを引いている所があれば合わせる）。素材に構造があるときの「一言提案（強制しない）」の段落は、`図だけで伝わること` を書く手順（図で伝える主張を先に決め、絵にするかを決める）に置き換える。`components.md` の一覧に 5 行を足す。
- [ ] **Step 4: 通ることを確かめる** — `pytest tests/test_docs.py -q` が通り、`picture-craft.md` に古い「一言提案」が残っていない（`grep`）。
- [ ] **Step 5: コミット** — `docs: 絵の作法に図の設計の手順・5 本の作法・題材の対応表を書く（図解と成功条件 段階 C）`

### Task 5: R35 の採点表に成功条件の確認を足し、台帳と文書を合わせる

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/consulting.py`（R35 の採点表）、`plugins/pptx-maker/references/consulting-rules.md`、`CLAUDE.md`（絵の節の見本の名前）、`README.md`（見本の記述があれば）、`docs/README.md`（台帳）
- Test: `tests/test_consulting.py`

**Interfaces:**
- Consumes: R35 の登録（`_ai("R35", "読み手への適合", "必須", …, rubric)`）。
- Produces: R35 の採点表に「紐づく成功条件（原稿の `成功条件`）を、この主役の図表が満たすか」を足す（ok: 満たす／warn: 一部／ng: 満たさない。証拠に満たさない成功条件の番号）。判定の記録の形は変えない。

- [ ] **Step 1: 失敗するテストを書く**。`test_R35_の採点表は成功条件を確かめる`: R35 の `rubric` に「成功条件」を含み、`ok:`・`warn:`・`ng:`・`証拠` の行が残っている。
- [ ] **Step 2: 失敗を確かめる** — `pytest tests/test_consulting.py -q -k R35` が失敗する。
- [ ] **Step 3: 実装する**。採点表を書き換え、`consulting-rules.md` の R35 の記述を合わせる。
- [ ] **Step 4: 文書を合わせる** — `CLAUDE.md`・`README.md` の見本の記述を更新する。計画を `docs/plans/archive/` へ移し、状態を「完了」にして、`docs/README.md` の「進行中の計画」を直す。
- [ ] **Step 5: 全体を確かめる** — `ruff check plugins tests`・`ruff format --check plugins tests`・`pytest -q`（約 4 分）がすべて通る。
- [ ] **Step 6: コミット** — `feat: R35 の採点表に成功条件の確認を足し、台帳を合わせる（図解と成功条件 段階 C）`
