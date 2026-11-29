# 点検（ponytail-audit）への対応

対象: リポジトリ全体（CI の設定と `plugins/pptx-maker/pptx_maker/finalize.py`）。点検日: 2026-11-29。

## 結論

点検で出た 5 項目のうち、2 項目だけ直す。残る 3 項目は、直すより放置のほうが費用が小さいので見送る。直す項目は、CI で `slow` テストを走らせること（項目 1）と、`final.html` の改行を LF にすること（項目 5）。番号は点検の報告と同じで、詰めない。

## 背景

`slow` テストは、Chromium と PPTX 生成を実際に動かすテスト（ブラウザのフィクスチャを使うテストに、`tests/conftest.py` が自動で付ける）で、測定（`measure.js`）・書き出し（`build.py`）・絵の画像化（`pymupdf`）を確かめる。今の CI は `pytest -m "not slow"` だけを走らせるので、この 3 つは、マージ前に誰も自動では確かめていない。CI（`windows-latest`）にはすでに Chromium と BIZ UDPゴシックが入っている。

## 判断の一覧

| 番号 | 題 | 判断 | 理由 |
|---|---|---|---|
| 1 | CI で `slow` テストを走らせない | 直す | 依存を上げたとき、PPTX が出なくなっても、利用者が使うまで気づけない |
| 2 | `choices-import` の置き換えが途中で失敗すると、選択と断片が食い違う | 見送り | 失敗はまれ。`finalize` が指紋で止めるので、壊れた PPTX は出ない。復旧の手順は CLAUDE.md にある |
| 3 | カスタムルールの正規表現で、検査が固まりうる | 見送り | 入れるのは利用者本人。不正な式は `rulebook.py:146` が追加時に断っている。残るのは破滅的な逆戻り（ReDoS）だけで、Python の `re` に時間切れがなく、式の形の検査は漏れる。費用に見合う直し方がない |
| 4 | 依存のハッシュを固定していない | 見送り | 版は `==` で固定済み。1 人用のツールで、ハッシュの管理（lock の更新）の手間が上回る |
| 5 | `final.html` が CRLF で書かれる | 直す | 1 行で直る。リポジトリの規約（LF 固定）と、同じコードの `paths.write_text` に合う |

## 項目 1: CI で `slow` テストを走らせる

**あるべき動作**: `main` への push で、`slow` を含む全テストが走る。PR では、今までどおり `slow` を除く（PR の待ち時間を増やさない）。

- `.github/workflows/test.yml` の最後の `pytest -m "not slow"` の行を、次の 2 行にする。
  - `python -m pytest -m "not slow"`（すべてのイベント。今のまま）
  - `python -m pytest -m slow`（`if: github.event_name != 'pull_request'`）
- 別のジョブにしない。フォント導入と Chromium 導入を共有するため、同じジョブの最後の手順にする。
- `slow` の所要時間は、ローカルの実測で 193 件・2 分 53 秒（2026-11-29）。10 分を超えないので、`main` の push で走らせる。CI（`windows-latest`）で 10 分を超えたら、夜間の `schedule` に切り替える。

**受け入れ条件**
1. `main` への push の CI で、`pytest -m slow` が実行され、結果が緑になる（ブラウザ依存で赤くなるなら、原因を直してから入れる。`slow` を外して通すのは不可）。
2. PR の CI の実行時間が、今と変わらない（`slow` が走らない）。

## 項目 5: `final.html` を LF で書く

**あるべき動作**: `finalize` が書く `final.html` に、CRLF（`\r\n`）が入らない。

- `finalize.py` の `out.write_text(..., encoding="utf-8")` を、`paths.write_text(out, ...)` に置き換える（同じフォルダの一時ファイルに書いてから置き換える。改行は LF）。
- `final.html` を LF で読む側（Chromium・テスト）に影響はない。

**受け入れ条件**
1. `tests/test_finalize.py` に、`finalize` の出力を `read_bytes()` で読み、`b"\r\n"` を含まないことを確かめるテストを足す。先に足して、赤を確かめてから直す。
2. `ruff check .`・`ruff format --check .`・`pytest`（`slow` を含む）が通る。

## 見送りの記録

項目 2・3・4 は、上の表のとおり直さない。次のどれかが起きたら、見直す。

- 項目 2: 承認済みなのに断片が古い状態が、実際の利用で報告されたとき。
- 項目 3: 複数人でルールを共有する運用になったとき（今は、利用者ごとの `rules/custom.json`）。
- 項目 4: 配布の方法が変わり、利用者が依存を自分で導入しなくなったとき。

行動: 項目 1 と 5 は実装済み（未コミット）。コミットと push の可否を決める。push 後に、`main` の CI で `slow` が緑になることを確かめる。
