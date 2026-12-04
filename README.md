# pptx-maker

稟議書・提案書・障害報告を、PowerPoint で直せる PPTX（.pptx ファイル）にする Claude Code プラグイン（Windows 専用）。素材をチャットで渡し、スライドの案を選ぶと、コンサル資料のテイストの資料ができる。

```
/pptx-maker:create 新サーバー導入の稟議資料を作って
```

<img src="docs/images/overview.svg" width="800" alt="全体像。左の素材（テーマ・メモ・文書・データ・Markdown 原稿・PPTX・自分のテンプレート）をチャットで渡すと、中央の案を見比べて選ぶ段階（1 スライドに 2〜4 案、選択と承認、鉄板ルール 37 件の検査結果）を経て、右の PPTX（図形・文字・表・PowerPoint のグラフ。型にない図は画像）になる。">

## 機能

全スライドに 2〜4 案（レイアウトの違う案）を作り、ブラウザの案の選択ページで、スライドごとに選択・承認をする（直したい点は、チャットで Claude に伝える）。コンサル資料の鉄板ルール 37 件の検査結果も、そこで確かめる。

| 項目 | できること | できないこと |
|---|---|---|
| 素材 | テーマ・メモ・文書・データ・Markdown 原稿・PPTX を読む。 | PPTX のノート・非表示スライド・画像を読む。 |
| 出力 | 図形・文字・表・PowerPoint のグラフで、PowerPoint で直せる PPTX を作る。案の選択ページで、スライドの並べ替え・削除もできる（表紙と裏表紙は固定）。 | PowerPoint で動かした位置・色や絵の中身を取り込む。 |
| テンプレート | `.potx`・`.pptx` を登録し、その表紙・本文・裏表紙の上に作る。 | 3 つ以外のレイアウトを使う。 |
| 図 | 型にない図は、`/pptx-maker:create` で「図にして」と頼むと画像で貼る。 | 画像の中身を PowerPoint で直す。 |

## 導入方法

次がそろっていること。

- Windows、Claude Code、Microsoft PowerPoint（最終確認と、PowerPoint での手直しに使う）
- Python 3.12 以上（`venv` と `ensurepip` 付き。`python` が PATH にあること）
- ネットワーク接続（初回に、Python のライブラリとブラウザ（Chromium。数百 MB）を取得する）
- Excel・PDF・Word を素材にするとき: `anthropic-skills:xlsx`・`anthropic-skills:pdf`・`anthropic-skills:docx` が使えること
- Node.js（`npx` で Playwright MCP を動かす。推奨。なくても、案の選択は貼り付けで進められる）
- 推奨: BIZ UDPゴシック（なければ、PowerPoint で文字の折り返しがずれることがある）

Claude Code で、次の 3 つを順に実行する。`/` を入力して、候補に `pptx-maker:create` が出れば完了。初回の `/pptx-maker:create` は、環境を診断し、ライブラリと Chromium がなければ取得の承認を求める。

```
/plugin marketplace add asama0101/pptx-maker
/plugin install pptx-maker@pptx-maker
/reload-plugins
```

Playwright MCP を登録する（推奨）。create が案の選択ページを開き、選択結果を受け取るのに使う。Git Bash で実行する。

> **警告:** `--allow-unrestricted-file-access` を付けると、このブラウザはパソコン内のどのファイルも `file://` で開ける。信頼できないページを開くブラウザと同じものを使うときは注意する。版を固定しているのは、最新の外部コードを無制限の権限で動かさないため。
>
> **削除の警告:** すでに `playwright` を登録していると、上書きされない。先に `claude mcp get playwright` で設定を控え、`claude mcp remove playwright --scope user` で削除してから登録する。元の設定は消えるので、戻すときは控えた内容で `claude mcp add` を実行する。別のスコープで登録済みなら、そのスコープで削除する。

```bash
claude mcp add playwright --scope user -- npx @playwright/mcp@0.0.84 --isolated --allow-unrestricted-file-access --output-dir "$(python -c 'import tempfile; print(tempfile.gettempdir())')/playwright-mcp"
```

`--isolated` は、セッションごとに別のブラウザのプロファイルを使うための指定で、複数の Claude Code のセッションで同時に使えるようにする。登録したら、Claude Code を再起動する。動作を確かめた版は 0.0.84。ほかの版でも動くことがあるが、確かめていない。`--allow-unrestricted-file-access` がなくても、案の選択ページは既定のブラウザで開いてもらい、貼り付けで進められる。

ライブラリは、専用のフォルダ（`~/.claude/plugins/data/pptx-maker-<マーケットプレイス名>/`）に入る。パソコンの Python は変わらない。

### 更新

新しい版は [Releases](https://github.com/asama0101/pptx-maker/releases) で確認できる。次を順に実行し、Claude Code を開き直す。

```
/plugin marketplace update pptx-maker
/plugin update pptx-maker@pptx-maker
```

### アンインストール

> **警告:** 登録したテンプレートと追加したルールが消え、戻せない。元のテンプレートのファイルが手元にないときは、先に専用のフォルダの `templates/` の中身を、別の場所へコピーする。

Claude Code の `/plugin` から行う。ライブラリ・テンプレート・ルールは消える（置き場を自分で指定していたときは残る）。できあがった PPTX・元データ・Chromium は残る。

## 使い方

Claude Code で、コマンドに続けて頼みたいことを書く（例: `/pptx-maker:create 稟議資料を作って`）。打つコマンドは次の 5 つ。内部で使うコマンドは [docs/development.md](docs/development.md#コマンド) にある。

| コマンド | 内容 | 起動 |
|---|---|---|
| `/pptx-maker:create` | 資料や図を新しく作成する。図だけの依頼は、表紙と図のスライドの 2 枚にする | 手動のみ |
| `/pptx-maker:edit` | 作成済みの PPTX をチャットで直す・PowerPoint で直した内容を取り込む。上書きの注意は [docs/usage.md](docs/usage.md#作った-pptx-を直すpptx-makeredit) | 手動のみ |
| `/pptx-maker:doctor` | 環境を診断し、最新版かを確かめる。何も変更しない | 手動のみ |
| `/pptx-maker:template` | 自分のテンプレートの登録・一覧表示・削除をする | 手動のみ |
| `/pptx-maker:rules` | 鉄板ルールを対話で追加・編集・無効化・有効化・削除・既定に戻す・一覧表示をする | 手動のみ |

文章で頼んでも起動しない。`/pptx-maker:create` は、次の図の 7 ステップで進み、直したいスライドをチャットで伝えると、そのスライドだけ 5 で直して 4 に戻る。各ステップの内容は [docs/usage.md](docs/usage.md) にある。

<img src="docs/images/flow.svg" width="800" alt="7 ステップの流れ。1 聞く、2 設計図と原稿、3 案を作る、4 案を選ぶ、5 直す（依頼があるときだけ。4 と往復）、6 PPTX を作る、7 確認する。4 と 7 はあなたが行う。">

案の選択ページ（Claude が Playwright のブラウザで開く）では、スライドごとに次をする。

- 案を選ぶ。直したい点があれば、チャットでスライド番号と内容を Claude に伝える。
- 「承認」を押す。案を選んだページは、「選択済みを一括承認」でまとめて承認できる（図・成功条件などのチェックが NG のページは、一括では承認されない。個別には警告つきで承認できるが、`finalize` で止まる）。上のタブ「図読み」は、本文と注釈を隠してヘッドと図だけを見せるので、図だけで承認できるかを確かめられる。承認すると、数値・機密・決定事項を確認したものとして扱うので、承認の前に画面の数字と内容を見直す。
- 選び終えたら「Claude に渡す」を押す。Claude が自動で受け取る。Playwright が使えないときは、既定のブラウザで開き、コピーされた内容を、ページを閉じる前にチャットへ貼り付ける。
- Claude がページを作り直したら、開き直して承認する。

<img src="docs/images/review-page.png" width="800" alt="案の選択ページの 1 スライド分と、操作の順。上に選んだ案が大きく出る。1 上の「保存先」で、PPTX と元データを置くフォルダを変えられる（パスの入力か、フォルダ選択）。2 案の縮小（2〜4 案）から案を選ぶ。3 直したい点の欄（今は廃止。直したい点はチャットで伝える）。4「承認」ボタンを押す（承認すると、数値・機密・決定事項を確認したものとします）。注意があるページは、一覧とカードに「注意」の印が付き、「このページのルール」が最初から開く。">

### できあがるもの

<img src="docs/images/output.svg" width="800" alt="保存先のフォルダに、<成果物名>.pptx と、元データの .pptx-maker-source/<成果物名>/ が置かれる。同じ名前があるときは、上書きか別名かを聞かれる。">

> **上書きの警告:** 上書きした PPTX は戻せない。PowerPoint で手直しした PPTX を残したいときは、先に別の場所へコピーする。上書きに進むと、Claude Code の権限の確認も出る。`/pptx-maker:edit` も同じ上書きで、取り込んでいない PowerPoint の手直しは消える。

保存先は、既定では Claude Code を起動したフォルダ（ローカルのドライブ。ネットワーク共有は不可）。案の選択ページの「保存先」で、パスを入力するか「フォルダを選ぶ」を押すと、別のフォルダに変えられる。変えると、PPTX と元データ（`.pptx-maker-source/`。名前がドットで始まる隠しフォルダ）がそこに入る。作業中の元データは、起動したフォルダに作られ、PPTX を作ったあとに移される。PPTX にする前の直しは、案の選択ページの「編集」でできる（[docs/usage.md](docs/usage.md#案の選択ページ)）。

## 設定

| 項目 | 内容 |
|---|---|
| 基調色・強調色 | 案の選択ページの「配色」で選ぶ。最初から決めたいときは、チャットで `#RRGGBB` を伝える |
| 保存先 | PPTX と元データを置くフォルダ。既定は、起動したフォルダ。案の選択ページの「保存先」で変える |
| フッター | 左下に入れる文言。作成の最初に伝える |
| テンプレート | `/pptx-maker:template` で登録すると、作成時に名前で選べる |
| 題・リードの文字 | 既定は題 37px・リード 27px で、元データの `rules.json` で変えられる |
| 鉄板ルール | `/pptx-maker:rules` で、追加・編集・無効化できる。無効にした機械のルールは、案の選択ページの表示から消える。原稿の検査（`lint-script`）と書き出し（`build`）の検査は、無効にしても動く |
| `PPTX_MAKER_HOME` | ライブラリとテンプレートの置き場を指定する環境変数。通常は不要 |

テンプレートの条件と文字の下限は、[docs/usage.md](docs/usage.md#設定の補足) にある。

## 困ったとき

### 「実行できる専用の仮想環境がありません」「[NG] 仮想環境: 壊れています」

ライブラリと Chromium がそろっていない、またはライブラリを入れた Python が移動・削除された。Claude の案内に従って、取得を承認する。

### 承認が断られる

承認のあとでスライドの内容が変わった、または古いページから渡している。ページを開き直して、もう一度承認する。メッセージは [docs/usage.md](docs/usage.md#承認が断られるとき) にある。

### Playwright MCP が「already in use」で開けない

複数のセッション（pptx-maker・html-report など）が、同じブラウザのプロファイルを取り合っている。導入方法の削除の警告に従って `playwright` を削除し、`--isolated` 付きで登録し直して、Claude Code を再起動する。`/pptx-maker:doctor` で `--isolated` の有無を確かめられる。

### そのほかの症状

| 症状 | 対処 |
|---|---|
| 「[NG] 実行環境」 | `python` の Python が導入方法の条件を満たしていないので、条件を満たす Python を入れ、それが `python` になるようにして、もう一度実行する。 |
| 「[NG] 保存先」 | 専用のフォルダ（ライブラリの置き場。PPTX の保存先とは別）に書き込めないので、読み取り専用でないかを確かめる。 |
| 「既に存在します」 | 保存先に同じ名前の PPTX があるので、「上書きの警告」に従う（テンプレートの登録で出たときは、同じ登録名がある）。 |
| 「保存先（outdir）が使えません」 | 案の選択ページの「保存先」に、存在しない・書き込めない・ネットワーク共有・相対パスなどを入れたので、メッセージの理由に従って直し、「Claude に渡す」を押し直す。 |

コピー・貼り付け・保存先のほかの症状は、[docs/usage.md](docs/usage.md#案の選択ページで困ったとき) にある。

## ライセンス

MIT。同梱物の出典は [plugins/pptx-maker/NOTICE](plugins/pptx-maker/NOTICE)。
