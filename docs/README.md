# docs 台帳

## SPEC（今、何がどう動くべきか）
| 文書 | 内容 |
|---|---|
| spec/audit-fixes.md | 点検（2026-11-29）で出た 5 項目のうち、直す 2 項目（CI の slow テスト、final.html の改行）と見送る 3 項目 |
| spec/review-page-approval-and-output.md | 案の選択ページの改修（資料全体の確認の廃止・注意の強調・保存先の指定） |

## ADR（なぜそう決めたか）
| 文書 | 決定 |
|---|---|
| adr/0001-approval-confirms-human-rules.md | 承認が人の確認を兼ねる（資料全体の確認と `checks` を廃止する） |
| adr/0002-relocate-after-build.md | 保存先を、PPTX は `build` が直接、元データは `clean` のあとの `relocate` で移す |

## 実装計画（どの順で作るか）
| 文書 | 内容 |
|---|---|
| plans/pptx-chat-edit.md | edit スキル（作成後の PPTX をチャットで直す・取り込む）と、グラフをネイティブにする規則の実装 |

（完了した計画は `plans/archive/`）。
