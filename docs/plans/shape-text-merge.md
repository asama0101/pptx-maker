状態: 進行中

# 四角の中の文字を四角の図形に入れる 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 四角（`pp-shape`）の中に文字（`pp-text`）が 1 つだけのとき、PPTX では四角の図形の文字枠に文字を入れる（オブジェクトを 1 つにする）。

**Architecture:** `build.py` に、測ったモデルの要素列から「四角と文字の組」を決める純粋関数 `pair_shape_text` を足す。`add_shape` が組の文字を受け取り、四角の文字枠に `fill_text_frame` で入れる。`_build_slide` が組の文字を独立して書かない。断片・`measure.js`・`check.py` は変えない。

**Tech Stack:** Python、python-pptx、pytest、ruff。

**Spec:** `docs/spec/shape-text-merge.md`

## Global Constraints

- コメント・コミットメッセージ・文書は日本語。行末は LF。
- `ruff check` と `ruff format --check` が通ること（`pyproject.toml`）。`open` などは `encoding="utf-8"` を明示。
- 断片（HTML）・`assets/components/`・`measure.js`・`check.py`・承認の指紋は変えない。
- 対象は `rect`・`round` の四角だけ。楕円・三角・題・副題（`ph`）・`role == "title"`・`overlap`（`data-overlap`）・`chrome`・はみ出している文字・文字のない `pp-text` はまとめない。
- コミットメッセージの末尾: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`。

## Review Focus

- 文字が四角の外にはみ出す（余白が負になる）組 → まとめず、別のオブジェクトのまま。
- 1 つの四角の上に文字が 2 つ（見出し＋本文）→ 変えない。
- 複数行の文字 → 四角の中で上寄せになり、位置が HTML からずれない。
- 四角にほかの要素（チャート・別の四角）が重なる組 → まとめない。`data-overlap` の四角も同じ。
- 1 行のリード文（`charts/bar.html` の帯）→ PPTX でオブジェクト 1 つ、上下中央。

---

### Task 1: 組を決める `pair_shape_text`

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/build.py`（`add_shape` の前に追加）
- Create: `tests/test_build_shape_text.py`
- Modify: `docs/README.md`（台帳に `spec/shape-text-merge.md` と `plans/shape-text-merge.md` を足す）

**Interfaces:**
- Produces: `pair_shape_text(elements: list[dict]) -> dict[int, int]`。キーは四角の `elements` 内の添字、値はその文字の添字。まとめない要素は含まれない。

- [ ] **Step 1: 失敗するテストを書く**（`tests/test_build_shape_text.py`。要素は手で組む。ヘルパー `_shape(x, y, w, h, **kw)` と `_text(x, y, w, h, **kw)` で、`kind`・`rect`（文字は `box`・`lbox`・`lead`・`paras`・`overflow`・`ph`・`role`・`overlap`・`chrome` も）を持つ辞書を返す。`pytest.mark.slow` は付けない）

  - `test_四角と文字が1つずつなら組になる`: `[_shape(0,0,400,100), _text(20,10,360,80)]` → `{0: 1}`。
  - `test_四角の上に文字が2つなら組にしない`: 文字 2 つ → `{}`。
  - `test_四角に別の要素が重なれば組にしない`: 四角と文字に加え、四角に交わる `kind == "chart"` の要素 → `{}`。
  - `test_四角からはみ出す文字は組にしない`: 文字の `rect` が四角の右端を 10px 超える → `{}`。
  - `test_対象外は組にしない`（`parametrize`）: 四角が `ellipse`、四角が `overlap=True`、文字が `ph="title"`、文字が `role="title"`、文字が `overflow=True`、`paras=[]` の文字 → それぞれ `{}`。

- [ ] **Step 2: 失敗を確かめる**

  Run: `PYTHONUTF8=1 pytest tests/test_build_shape_text.py -v`
  Expected: FAIL（`pair_shape_text` がない）。

- [ ] **Step 3: `pair_shape_text` を `build.py` に実装する**

  四角ごとに、`rect` に完全に収まる（`check._contains` と同じ許容 2px。`check` を import せず、同じ式を `build.py` に小さく書く）対象の文字が**ちょうど 1 つ**で、四角と文字以外のどの要素の位置（文字は `box`、ほかは `rect`）も四角の `rect` と交わらない（面積が正になる）とき、組にする。1 つの文字を複数の四角に割り当てない。

- [ ] **Step 4: 通ることを確かめる**

  Run: `PYTHONUTF8=1 pytest tests/test_build_shape_text.py -v`
  Expected: PASS。

- [ ] **Step 5: 台帳を更新してコミット**

  `docs/README.md` の SPEC の表に `spec/shape-text-merge.md | 四角の中の文字を、四角の図形に入れる`、「実装計画」の節に表（`plans/shape-text-merge.md | 四角の中の文字を四角の図形に入れる実装`）を書く。

  ```bash
  git add docs tests/test_build_shape_text.py plugins/pptx-maker/pptx_maker/build.py
  git commit -m "feat: 四角と文字の組を決める pair_shape_text を足す"
  ```

---

### Task 2: 四角の文字枠に文字を入れ、`_build_slide` につなぐ

**Files:**
- Modify: `plugins/pptx-maker/pptx_maker/build.py`（`add_shape`・`_build_slide`）
- Modify: `tests/test_build_shape_text.py`
- Create: `tests/test_build_shape_text_e2e.py`

**Interfaces:**
- Consumes: Task 1 の `pair_shape_text`。
- Produces:
  - `shape_text_insets(shape_el: dict, text_el: dict) -> tuple[dict, MSO_ANCHOR, bool] | None`。四角の端からの余白（px、キーは `l`・`t`・`r`・`b`）、縦の寄せ、1 行かを返す。余白が負ならまとめられないので `None`。
  - `add_shape(slide, el, text_el: dict | None = None) -> None`。`text_el` があれば、`shape_text_insets` の結果で図形の文字枠に入れる（呼び出し側が先に `None` でないことを確かめる）。
  - `pair_shape_text(elements, skip: frozenset[int] = frozenset()) -> dict[int, int]`（Task 1 の関数に、`skip`＝題・副題として使った添字を足す）。

- [ ] **Step 1: 失敗するテストを書く**（`tests/test_build_shape_text.py` に追加。`pytest.mark.slow` なし）

  - `test_1行の文字は上下中央で余白が四角との差になる`: 四角 `rect=(64,90,1152,92)`、文字 `lbox=(84,110,1112,34)`・1 行（`paras[0]["lines"] == 1`）→ `shape_text_insets` が `(left=20px, top=20px, right=20px, bottom=…)` 相当と `MSO_ANCHOR.MIDDLE`・`single=True` を返す。数値は `emu` 換算ではなく px の辞書 `{"l","t","r","b"}` で返し、その値を assert する（右の余白は折り返しの誤差 2px 分だけ、`add_textbox` と同じ向きに小さくする）。
  - `test_複数行の文字は上寄せで_leadぶん上へずらす`: 2 行の文字（`lead=4`）→ 上の余白が `lbox.y - lead - rect.y`、`MSO_ANCHOR.TOP`、`single=False`。
  - `test_余白が負になれば_None`: 文字の `lbox` が四角の左端より外 → `None`。
  - `test_add_shape_は文字を図形の文字枠に入れる`: 空の `Presentation()` のスライドに `add_shape(slide, shape_el, text_el)` → `len(slide.shapes) == 1`、`slide.shapes[0].text_frame.text == "…"`、`margin_left == emu(20)`。
  - `test_pair_shape_text_を使う_build_slide`: Task 3 の e2e に任せるのでここには書かない。

- [ ] **Step 2: 失敗を確かめる**

  Run: `PYTHONUTF8=1 pytest tests/test_build_shape_text.py -v`
  Expected: 追加分が FAIL。

- [ ] **Step 3: `shape_text_insets` と `add_shape` の拡張を実装する**

  `shape_text_insets` は `text_frame_spec(text_el)` が返す箱（1 行なら `lbox`、複数行なら `lead` 分だけ上へずらした `lbox`）と四角の `rect` の差で、4 方向の余白を作る。どれかが負なら `None`。右の余白は `max(0, 余白 - 2)`。`add_shape` は `text_el` があるとき `fill_text_frame(shp.text_frame, text_el["paras"], anchor, single)` を呼び、そのあと `margin_left/top/right/bottom` を `emu(...)` で上書きする（`fill_text_frame` が 0 にするため、必ず呼んだ後）。図形の既定の文字色・太字などを引きずらないよう、各 run は `set_run_font` が明示するので追加の処理はしない。

- [ ] **Step 4: `_build_slide` につなぐ**

  題・副題の処理のあと、要素を書くループの前で `pairs = pair_shape_text(elements, skip=frozenset(i for i, e in enumerate(elements) if "_done" in e))` を作る（題・副題の文字は組に入れない。`skip` の添字の要素は、四角にも文字にもせず、重なりの判定にも使わない。Task 1 のテストはそのまま通ること）。組のうち `shape_text_insets` が `None` でないものだけを採用し、ループでは、採用した文字の要素は書かず、四角の要素は `add_shape(slide, el, text_el)` で書く。

- [ ] **Step 5: e2e のテストを書く**（`tests/test_build_shape_text_e2e.py`。`pytestmark = pytest.mark.slow`。`tests/test_build_zorder.py` と同じ作りで、`model_of` で測って `build.build` する）

  - `test_リード文の帯は図形1つになる`: `f-soft` 相当の `pp-shape`（`left:64px;top:90px;width:1152px;height:92px;background:#eee`）と、その中の 1 行の `pp-text`（`left:84px;top:98px;width:1112px;height:76px`）→ 1 枚目の図形が 1 つで、`text_frame.text` がその文言。
  - `test_見出しと本文のカードは今のまま`: 四角 1 つ＋文字 2 つ → 図形が 3 つ（四角は文字なし、テキストボックス 2 つ）。
  - `test_はみ出す文字は別のオブジェクトのまま`: 文字が四角の右へはみ出す → 図形が 2 つ。
  - `test_まとめた図形でも_check_pptx_が通る`: `check.check_pptx` のエラーが空。

- [ ] **Step 6: 通ることを確かめる**

  Run: `PYTHONUTF8=1 pytest tests/test_build_shape_text.py tests/test_build_shape_text_e2e.py -v`
  Expected: PASS。続けて `PYTHONUTF8=1 pytest -ra`（全体）と `ruff check . && ruff format --check .` が通る。

- [ ] **Step 7: 目で確かめる**

  既存のサンプルの `charts/bar.html` と `charts/pie.html` を、テスト用の作業フォルダで `build` し、できた PPTX を `python-pptx` で開いて、`bar` のリード文が図形 1 つ、`pie` の見出し＋本文カードが今のままであることを出力で確かめる（結果を報告に添える）。

- [ ] **Step 8: コミット**

  ```bash
  git add plugins/pptx-maker/pptx_maker/build.py tests
  git commit -m "feat: 四角の中に文字が 1 つだけなら、四角の図形に文字を入れる"
  ```

---

### Task 3: 文書と台帳を整える（完了条件）

**Files:**
- Modify: `CLAUDE.md`（アーキテクチャ 5 章の「`pp-text`・`pp-shape`… 以外のクラスは PPTX に出ない」の近くに、四角と文字がまとまる条件を 2 文で足す）
- Modify: `README.md`（利用者に見える違いがあれば 1 行。なければ変えない）
- Create: `docs/adr/0009-merge-shape-text-at-build.md`
- Modify: `docs/spec/shape-text-merge.md`（実装した動作に合わせる）
- Modify: `docs/README.md`（台帳）
- Move: `docs/plans/shape-text-merge.md` → `docs/plans/archive/`

- [ ] **Step 1: SPEC を実装に合わせる**

  `shape_text_insets`・`pair_shape_text` の名前と、まとめない条件（`chrome` を含む）を、実装と食い違わないように直す。

- [ ] **Step 2: ADR 0009 を書く**

  先頭に `状態: 採用`。題は「四角と文字は、組み立て時（`build.py`）にまとめる」。理由は、断片・文書・承認の指紋を変えずに、同じ形のすべての四角に効くため。却下した案（HTML の入れ子、リード文だけ）を 1 行ずつ。

- [ ] **Step 3: `CLAUDE.md`・台帳・計画の移動**

  `CLAUDE.md` に追記。`docs/README.md` に ADR の行を足し、「実装計画」の節を「進行中の計画はない（完了した計画は `plans/archive/`）。」に戻す。計画の先頭を `状態: 完了` にして `git mv docs/plans/shape-text-merge.md docs/plans/archive/`。

- [ ] **Step 4: 確かめてコミット**

  Run: `PYTHONUTF8=1 pytest tests/test_docs.py -v`（文書の検査が通る）、`git diff --check`。

  ```bash
  git add -A docs CLAUDE.md README.md
  git commit -m "docs: 四角と文字をまとめる動作の SPEC・ADR・台帳を更新する"
  ```
