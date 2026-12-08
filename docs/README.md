# docs 台帳

## SPEC（今、何がどう動くべきか）
| 文書 | 内容 |
|---|---|
| spec/audit-fixes.md | 点検（2026-11-29）で出た 5 項目のうち、直す 2 項目（CI の slow テスト、final.html の改行）と見送る 3 項目 |
| spec/review-page-approval-and-output.md | 案の選択ページの改修（資料全体の確認の廃止・注意の強調・保存先の指定） |
| spec/pptx-chat-edit.md | edit スキル（作成後の PPTX をチャットで直す・取り込む）と、グラフをネイティブにする規則 |
| spec/review-page-close-and-vertical.md | 案の選択ページの動作確認の修正（build 後にタブを閉じる・縦読みの接続語の列）と、変えない 2 件 |
| spec/diagram-first-success-criteria.md | 図を伝達の主役にし、目的を成功条件に分けて、ページとの対応を検査し `finalize` で止める（R36・R37 の追加、見本 5 本、図読みタブ） |
| spec/chat-fix-replaces-comments.md | ページのコメント欄を廃止し、直したい点はチャットでスライド番号とあわせて Claude に伝える（「このルールで直して」は依頼文のコピーボタンにする） |
| spec/slide-reorder-delete.md | 案の選択ページでのスライドの並べ替え・削除（`slides-apply` が元データの番号を書き換える）、部品の移動・大きさの編集の廃止、文言編集が戻る不具合の対応 |
| spec/shape-text-merge.md | 四角の中に文字が 1 つだけなら、PPTX では四角の図形に文字を入れる（組み立て時にまとめる） |

## ADR（なぜそう決めたか）
| 文書 | 決定 |
|---|---|
| adr/0001-approval-confirms-human-rules.md | 承認が人の確認を兼ねる（資料全体の確認と `checks` を廃止する） |
| adr/0002-relocate-after-build.md | 保存先を、PPTX は `build` が直接、元データは `clean` のあとの `relocate` で移す |
| adr/0003-edit-skill-folds-back-into-html.md | 作成後の修正・取り込みは、PPTX を直接書き換えず、元データ（HTML）へ反映して作り直す |
| adr/0004-charts-are-native-not-pictures.md | グラフはネイティブのグラフで書き、絵（SVG）で描かない |
| adr/0005-success-criteria-gate-purpose-fit.md | 目的を成功条件に分け、ページとの対応を `lint-script` で止める |
| adr/0006-finalize-gates-on-selected-variant-ng.md | 選ばれた案の R17・R35・R36・R37 の NG で `finalize` を止める（一括承認からは外す） |
| adr/0007-reslide-via-single-command.md | スライドの並べ替え・削除を `slides-apply` 1 コマンドに集め、部品の移動は廃止する |
| adr/0008-fix-requests-via-chat-not-comments.md | 直しの依頼を、ページのコメント欄ではなく、チャットで受ける |
| adr/0009-merge-shape-text-at-build.md | 四角と文字は、断片を変えず、組み立て時（`build.py`）にまとめる |

## 実装計画（どの順で作るか）
進行中の計画はない（完了した計画は `plans/archive/`）。
