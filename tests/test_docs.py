"""文書（SKILL.md・references・README・plugin.json・requirements.txt）の整合を検査する。"""

# ruff: noqa: S101  # pytest の assert
import json
import re

import pytest

from tests._paths import PKG, REPO

SKILL_NAMES = ("create", "doctor", "template", "rules", "edit")
SKILL_FILES = sorted((PKG / "skills").rglob("SKILL.md"))
REFERENCE_FILES = sorted((PKG / "references").glob("*.md"))
DOC_FILES = SKILL_FILES + REFERENCE_FILES  # run.py の呼び出し・コマンド名を検査する文書
ALL_MD = sorted(PKG.rglob("*.md"))
REQ_LINES = [x.strip() for x in (PKG / "requirements.txt").read_text(encoding="utf-8").splitlines() if x.strip()]


def read(p):
    return p.read_text(encoding="utf-8")


def rel(p):
    return p.relative_to(PKG).as_posix()


def skill_text(name):
    return read(PKG / "skills" / name / "SKILL.md")


def test_スキルが揃っている():
    assert sorted(f.parent.name for f in SKILL_FILES) == sorted(SKILL_NAMES)


@pytest.mark.parametrize("name", SKILL_NAMES)
def test_スキルの_frontmatter_はスキル名と一致する(name):
    text = skill_text(name)
    m = re.match(
        r"^---\nname: (.+)\ndescription: (.+)\n(?:compatibility: .+\n)?(?:disable-model-invocation: true\n)?"
        r"(?:allowed-tools: .+\n)?---\n",
        text,
    )
    assert m, f"{name}: frontmatter が読めない"
    assert m.group(1).strip() == name


_RUN_PY = 'Bash(python "${CLAUDE_PLUGIN_ROOT}/run.py" --data "${CLAUDE_PLUGIN_DATA}" '
# スキルごとに許す run.py のサブコマンド。広い許可（run.py *）は書かない。`setup --yes` は承認が要るので許可に入れない。
_SUBCOMMANDS = {
    "create": [
        "doctor",
        "template-list",
        "init *",
        "pptx-extract *",
        "lint-script *",
        "review-page *",
        "rule list *",
        "rule-review-import *",
        "rule-review-list *",
        "rule-review-clear *",
        "choices-import *",
        "choices-resolve *",
        "finalize *",
        "check *",
        "build *",
        "clean *",
        "pick-dir *",
        "slides-apply *",
        "relocate *",  # relocate-overwrite は事前承認に入れない（置き換えるので、承認を得たあとだけ）
    ],
    "doctor": ["doctor"],
    "template": [
        "template-list",
        "template-import *",
    ],  # template-remove は元に戻せない削除なので、事前承認に入れない（B3）
    # 書き込む `rule apply` は事前承認に入れない。事前承認は `--dry-run`（何も書かない）だけ（B3）
    "rules": ["rule list *", "rule apply --file * --dry-run"],
}
_SUBCOMMANDS["edit"] = list(_SUBCOMMANDS["create"])  # edit も create と同じ集合。上書き版は入れない


# スキルごとに許す Read（プラグインの references・見本の読み取りだけ。`Read(*)` のような広い許可は書かない）
_READS = {"create": ["references/*", "assets/*"]}
_READS["edit"] = list(_READS["create"])
# スキルごとに許す MCP ツール（案の選択ページを開いて渡された内容を読む 2 つと、終わりにタブを閉じる 1 つ）
_MCP = {
    "create": [
        "mcp__playwright__browser_navigate",
        "mcp__playwright__browser_evaluate",
        "mcp__playwright__browser_tabs",
    ],
    "doctor": ["mcp__playwright__browser_navigate"],  # file:// を開けるかの確認だけ
}
_BASH_EXTRA = {"doctor": ["Bash(claude mcp get playwright)"]}  # --isolated の有無を見る
_MCP["edit"] = list(_MCP["create"])


@pytest.mark.parametrize("name", SKILL_NAMES)
def test_allowed_tools_は_サブコマンドごとの_run_py_だけに絞る(name):
    """`run.py *` のような広い許可は書かない。
    許すのは、run.py のサブコマンドと、プラグインの references・見本の読み取りと、
    案の選択ページを開いて読む Playwright の 2 ツールだけ。Artifact 系のツールは許さない。"""
    head = skill_text(name).split("\n---\n", 1)[0]
    m = re.search(r"^allowed-tools: '(.+)'$", head, re.M)
    assert m, f"{name}: allowed-tools がない"
    want = [f"Read(${{CLAUDE_PLUGIN_ROOT}}/{d})" for d in _READS.get(name, [])]
    want += [f"{_RUN_PY}{sub})" for sub in _SUBCOMMANDS[name]]
    want += _BASH_EXTRA.get(name, [])
    want += _MCP.get(name, [])
    assert re.findall(r"Bash\([^)]*\)|[A-Za-z]+\([^)]*\)|[A-Za-z_]+", m.group(1)) == want


def test_create_は_playwright_で開いて_handoff_を待ち_使えなければ貼り付けに戻る():
    t = skill_text("create")
    for word in (
        "--no-open",
        "browser_navigate",
        "browser_evaluate",
        "window.__handoff",
        "delete window.__handoff",
        "パーセントエンコード",
        "choices-import",
        "貼り付け",
    ):
        assert word in t, word
    flow = read(PKG / "references" / "review-flow.md")
    assert "window.__handoff" in flow
    assert "貼り付け" in flow


def test_create_の_playwright_の待ちは_100_秒_18_回で_finalize_と_build_を自動にしない():
    t = skill_text("create")
    assert "100 秒" in t
    assert "18 回" in t
    assert "取り込みの処理の中では" in t


@pytest.mark.parametrize("key", ["name", "version", "description", "license", "repository", "keywords"])
def test_plugin_json_に推奨項目がある(key):
    m = json.loads(read(PKG / ".claude-plugin" / "plugin.json"))
    assert m.get(key), key


def test_plugin_json_の_author_に名前がある():
    m = json.loads(read(PKG / ".claude-plugin" / "plugin.json"))
    assert m["author"]["name"]


@pytest.mark.parametrize("f", SKILL_FILES, ids=lambda f: f.parent.name)
def test_スキルにパスの直書きがなく_プラグインルート変数を使う(f):
    t = read(f)
    assert "C:/Users" not in t
    assert "${CLAUDE_SKILL_DIR}" not in t
    assert "${CLAUDE_PLUGIN_ROOT}" in t


@pytest.mark.parametrize("f", [REPO / "README.md", *ALL_MD], ids=lambda f: f.name if f.name == "README.md" else rel(f))
def test_libreoffice_は依存として書かず_使わないと書く(f):
    for line in read(f).splitlines():
        if re.search(r"LibreOffice|soffice", line):
            assert re.search(r"使わ|使用しな|不要|廃止", line), f"{f}: {line}"


@pytest.mark.parametrize("f", ALL_MD, ids=rel)
def test_参照文書に旧い変数や_pngs_がない(f):
    t = read(f)
    assert "${CLAUDE_SKILL_DIR}" not in t
    assert "pngs" not in t


@pytest.mark.parametrize("f", SKILL_FILES, ids=lambda f: f.parent.name)
def test_スキルのパスはプラグインルート基準で実在する(f):
    """相対リンク（references/…）は使わない。${CLAUDE_PLUGIN_ROOT}/ の後ろは実在する。"""
    t = read(f)
    assert not re.search(r"\]\((references|assets)/", t), "相対リンク"
    assert not re.search(r"`(references|assets)/[A-Za-z0-9_]", t), "地の文の相対パス"
    missing = []
    for m in re.finditer(r"\$\{CLAUDE_PLUGIN_ROOT\}/((?:run\.py|references/|assets/)[A-Za-z0-9_./-]*)", t):
        r = m.group(1)
        if "<" not in r and not (PKG / r.rstrip("/")).exists():
            missing.append(r)
    assert missing == []


def _known_commands():
    cli_src = read(PKG / "pptx_maker" / "cli.py")
    return set(re.findall(r'sub\.add_parser\(\s*"([a-z-]+)"', cli_src)) | {"setup"}  # setup は run.py が直接処理する


@pytest.mark.parametrize("f", DOC_FILES, ids=rel)
def test_文書に書かれたコマンドは_cli_に実在する(f):
    """`run.py" <コマンド>` と略記の `RUN <コマンド>` で書かれたコマンド名は、cli.py の add_parser にある。"""
    known = _known_commands()
    used = re.findall(r'run\.py"(?: --data "\$\{CLAUDE_PLUGIN_DATA\}")? ([a-z][a-z-]*)', read(f))
    used += re.findall(r"`RUN ([a-z][a-z-]*)", read(f))
    assert [c for c in used if c not in known] == []


# v2 で削除したコマンド（`history`・`draft` は普通の語と紛れるので、上の run.py の形の検査に任せる）
_REMOVED_V2 = (
    "variants",
    "apply-edits",
    "review-final",
    "start-page",
    "intake",
    "set-color",
    "set-font-size",
    "output-format",
    "reopen",
    "review-plan",
    "export-html",
    "review-picture",
    "picture-status",
    "template-map",
)


@pytest.mark.parametrize("f", DOC_FILES, ids=rel)
def test_文書に削除したコマンドの名前が残っていない(f):
    t = read(f)
    assert [c for c in _REMOVED_V2 if re.search(rf"(?<![\w-]){re.escape(c)}(?![\w-])", t)] == []


@pytest.mark.parametrize(
    "name",
    ["review-page", "finalize", "build"],
)
def test_主要コマンドが_cli_に登録されている(name):
    assert name in _known_commands()


@pytest.mark.parametrize("f", DOC_FILES, ids=rel)
def test_run_py_の呼び出しはすべて_data_を付ける(f):
    """Bash の環境変数には入らないので、本文の ${...} で渡す。
    frontmatter の allowed-tools（許可の書式）は呼び出しではない。"""
    t = read(f).split("\n---\n", 1)[-1]
    n_all = len(re.findall(r'run\.py"', t))
    n_ok = len(re.findall(r'run\.py" --data "\$\{CLAUDE_PLUGIN_DATA\}"', t))
    assert n_all == n_ok, f"{f.name}: --data のない run.py の呼び出し"


def test_主要コマンドは_run_py_の形で文書に書かれている():
    """create は `--data` 付きの run.py の形を 1 回だけ定義し、以後は `RUN <サブコマンド>` の略記で書く。"""
    t = skill_text("create").split("\n---\n", 1)[-1]
    assert t.count('`python "${CLAUDE_PLUGIN_ROOT}/run.py" --data "${CLAUDE_PLUGIN_DATA}" <サブコマンド>`') == 1
    assert "以下 `RUN <サブコマンド>` と書く" in t
    used = set(re.findall(r"`RUN ([a-z][a-z-]*)", t))
    want = {"doctor", "setup", "init", "template-list", "lint-script", "review-page", "finalize", "build", "clean"}
    assert want <= used, want - used


@pytest.mark.parametrize("f", DOC_FILES, ids=rel)
def test_システムの_python_に入れる経路が書かれていない(f):
    """v2 は専用の仮想環境だけ。システムの Python への導入（`setup --system`）とその判定を書かない。"""
    words = ("--system", "python.kind")
    t = read(f)
    assert [w for w in words if w in t] == []


def test_requirements_txt_に依存が書かれている():
    assert REQ_LINES


@pytest.mark.parametrize("line", REQ_LINES, ids=lambda s: s.split("==")[0])
def test_requirements_は_固定の版で書かれている(line):
    assert re.match(r"^[A-Za-z0-9_.-]+==[0-9][A-Za-z0-9_.]*$", line)


@pytest.mark.parametrize(
    "word",
    ["pp-picture", "NN-R1.html", "review-page", "チャット", "PowerPoint で直せない", "xx"],
)
def test_create_に絵を描いて見せてチャットで直す手順の語が書いてある(word):
    assert word in skill_text("create")


@pytest.mark.parametrize("word", ["NW 構成図", "トラフィックフロー", "障害動作", "marker", "viewBox"])
def test_picture_craft_に絵の作法の語が書いてある(word):
    assert word in read(PKG / "references" / "picture-craft.md")


def test_create_は_picture_craft_を指し_readme_は図の依頼に触れる():
    assert "picture-craft.md" in skill_text("create")
    assert "図にして" in read(REPO / "README.md")


def test_create_は_init_から_build_の順に案内する():
    t = skill_text("create").split("\n---\n", 1)[-1]  # frontmatter の allowed-tools は数えない
    words = ('init "', "input.md", "lint-script", "review-page", "choices-import", 'finalize "', 'build "')
    pos = [t.find(w) for w in words]
    assert all(p >= 0 for p in pos), pos
    assert pos == sorted(pos)


@pytest.mark.parametrize(
    "word", ["review-page", "choices-import", "choices-resolve", "finalize", "--choices", "Claude に渡す"]
)
def test_create_に選択ページからの受け取りが書いてある(word):
    assert word in skill_text("create")


def test_create_と_readme_と_review_flow_と_development_に_artifact_の記述がない():
    for f in (
        PKG / "skills" / "create" / "SKILL.md",
        REPO / "README.md",
        REPO / "docs" / "development.md",
        PKG / "references" / "review-flow.md",
    ):
        t = read(f)
        for w in ("Artifact", "ArtifactData", "ArtifactComments", "capabilities", "readable by only you"):
            assert w not in t, f"{f.name}: {w}"


def test_文書とコードの鉄板ルールの件数が登録簿と一致する():
    from pptx_maker import consulting

    n = len(consulting.RULES)
    last = consulting.RULES[-1]["id"]
    assert f"鉄板ルール {n} 件" in read(REPO / "README.md")
    assert f"R01〜{last}" in skill_text("rules")
    assert f"R01〜{last}" in read(PKG / "pptx_maker" / "rulebook.py")


def test_development_は_cli_のコマンドを網羅している():
    t = read(REPO / "docs" / "development.md")
    missing = [c for c in sorted(_known_commands() - {"setup"}) if c not in t]
    assert missing == []


def test_create_はチャットで直したページの印を_choices_resolve_で戻す():
    t = skill_text("create")
    assert "choices-resolve" in t
    assert "`pick` は残る" in t
    assert "`review-page` をやり直す" in t


def test_コメント欄を前提にした記述が文書に残らない():
    files = [
        PKG / "skills" / "create" / "SKILL.md",
        PKG / "skills" / "edit" / "SKILL.md",
        PKG / "references" / "review-flow.md",
        REPO / "README.md",
        REPO / "docs" / "usage.md",
        REPO / "CLAUDE.md",
    ]
    words = ("コメント欄", "コメントあり", "コメント未反映", "comments")
    found = {f.name: w for f in files for w in words if w in read(f)}
    assert found == {}


def test_review_flow_の渡す_JSON_の例は取り込みが受け付ける形():
    from pptx_maker import choices

    t = read(PKG / "references" / "review-flow.md")
    example = json.loads(re.search(r"```json\n(\{\"pptx-maker-review\".*?)\n```", t, re.S).group(1))
    assert all("comment" not in page for page in example["pages"].values())
    assert example["check"] == choices.checksum(example["pages"])  # 例の検査値も、そのまま通る値にする


def test_廃止したコメントでの直し方を案内する文言が残らない():
    files = [
        PKG / ".claude-plugin" / "plugin.json",
        REPO / "docs" / "images" / "overview.svg",
        REPO / "README.md",
        PKG / "references" / "review-flow.md",
    ]
    words = ("コメントで", "このルールで直して")  # overview.svg は「コメントで」と「直し」を 2 行に分けて書いていた
    assert {f.name: w for f in files for w in words if w in read(f)} == {}


def test_review_flow_にチャットでの修正の節がある():
    t = read(PKG / "references" / "review-flow.md")
    assert "## チャットでの修正" in t
    assert "## コメントの修正ループ" not in t


def test_create_は貼り付けの誤りを貼り直してもらう():
    t = skill_text("create")
    assert "終了コード 2 は貼り付けの誤り" in t


@pytest.mark.parametrize("f", [REPO / "README.md", PKG / "references" / "review-flow.md"], ids=lambda f: f.name)
def test_ページを閉じる前に貼り付ける注意が書いてある(f):
    t = read(f)
    assert "Claude に渡す" in t
    assert "貼" in t
    assert "開き直" in t


def test_create_は全体の方向を選ばせず_案をレイアウトの違いで名付ける():
    t = skill_text("create")
    assert "デザイン方向の候補" not in t
    assert "全体の方向は決めない" in t
    assert "data-variant" in t
    assert "design-directions.md" in t
    # frontend-design には依存しない（スキルの許可にも、手順にも書かない）
    assert "Skill(frontend-design" not in t


def test_create_と_review_flow_は自動起動と一括承認を書く():
    assert "自動で" in skill_text("create")
    assert "--no-open" in skill_text("create")
    flow = read(PKG / "references" / "review-flow.md")
    assert "選択済みを一括承認" in flow
    assert "自動で開く" in flow


def test_design_directions_に使う観点と使わない観点と案のレイアウト例のカタログが書いてある():
    t = read(PKG / "references" / "design-directions.md")
    assert "使う観点" in t
    assert "使わない" in t
    # PPTX に出せない装飾の例を挙げている
    for word in ("グラデーション", "影", "アニメーション", "Web フォント"):
        assert word in t, word
    # 題材ごとのカタログ（稟議・承認、提案、計画、障害報告）
    for word in ("稟議", "提案", "計画", "障害報告"):
        assert word in t, word
    # 隣り合うページで構図を重ねない指針（4 章）は残す
    assert "## 4. 見本をなぞらない" in t
    assert "隣り合う 3 ページ" in t


def test_html_rules_は_design_directions_を参照し_frontend_design_を呼ばない():
    t = read(PKG / "references" / "html-rules.md")
    sec = t[t.index("## 自由設計（R）の指針") :]
    assert "design-directions.md" in sec
    assert "frontend-design" not in sec


def test_create_は_build_の終了コード4で_build_overwrite_か_out_を選ばせる():
    line = next(x for x in skill_text("create").splitlines() if "終了コード 4" in x)
    assert "build-overwrite" in line
    assert "--out" in line


def test_スキルと_README_に旧配置の_source_スラッシュ_の説明が残っていない():
    for f in [*ALL_MD, REPO / "README.md"]:
        t = read(f)
        assert "<名前>/source/" not in t, f
        assert not re.search(r"(?<![\w-])source/(slides|script|design|final)", t), f


def test_成果物の用語が統一されている():
    old = "".join(["作", "品"])
    targets = [f for ext in ("py", "md", "html", "json") for f in PKG.rglob(f"*.{ext}") if "__pycache__" not in f.parts]
    targets += [
        REPO / "CLAUDE.md",
        REPO / "README.md",
        REPO / ".claude-plugin" / "marketplace.json",
        *sorted((REPO / "docs").glob("*.md")),
        *sorted((REPO / "tests").glob("*.py")),
    ]
    offenders = [f.relative_to(REPO).as_posix() for f in targets if f.exists() and old in read(f)]
    assert not offenders, offenders


def test_部品の_html_に旧配置の_source_スラッシュ_の説明が残っていない():
    pat = r"(?<![\w-])source/(slides|script|design|final)"
    offenders = [
        f.relative_to(REPO).as_posix()
        for f in (PKG / "assets" / "components").rglob("*.html")
        if re.search(pat, read(f))
    ]
    assert not offenders, offenders


@pytest.mark.parametrize(
    "f", [REPO / "README.md", *DOC_FILES], ids=lambda f: f.name if f.name == "README.md" else rel(f)
)
def test_removed_names(f):
    """デザイン自由化で廃止した `init --color`・プリセット・`NN-A.html` が文書に残っていない。"""
    t = read(f)
    assert "--color" not in t
    assert "NN-A.html" not in t
    assert not re.search(r"1 枚に 1 点|1 枚 1 点|1 スライドに 1 点", t.replace("**", ""))
    assert "自由設計｜" not in t
    assert not re.search(r"navy|`green`|`gray`", t)


@pytest.mark.parametrize("name", SKILL_NAMES)
def test_導入や書き込みを行えるスキルは自動起動させない(name):
    """B4: `setup --yes`（導入）や `rule apply`（書き込み）を手順に持つスキルは、利用者が起動したときだけ動く。"""
    text = skill_text(name)
    if "setup --yes" in text or "rule apply" in text:
        assert "disable-model-invocation: true" in text.split("\n---\n", 1)[0], name


def test_marketplace_json_の_description_は最上位にあり_plugins_に_version_がない():
    """D3: description は最上位（metadata.description は旧形式）。version は plugin.json だけに置く。"""
    m = json.loads(read(REPO / ".claude-plugin" / "marketplace.json"))
    assert m["description"]
    assert "metadata" not in m
    assert m["owner"]["name"]
    assert all(p["name"] and p["source"] and p["description"] and "version" not in p for p in m["plugins"])


def test_rules_スキルは利用者が起動したときだけ動き_description_に使う場面と代わりのスキルがある():
    text = skill_text("rules")
    head = text.split("\n---\n", 1)[0]
    assert "disable-model-invocation: true" in head
    desc = re.search(r"^description: (.+)$", head, re.M).group(1)
    for word in ("ルールを足したい", "ルールを消したい", "ルールを直したい", "無効にしたい", "一覧を見たい", "create"):
        assert word in desc, word


@pytest.mark.parametrize("word", ["AskUserQuestion", "--dry-run", "rule apply", "rule list", "reset", "disable"])
def test_rules_スキルに対話の手順の語が書いてある(word):
    assert word in skill_text("rules")


def test_rules_スキルは操作の_JSON_をプラグインの置き場に書かない():
    text = skill_text("rules")
    assert "スクラッチパッド" in text
    assert "には書かない" in text


def test_create_は_AI_判定を_review_page_の前に案内する():
    t = skill_text("create")
    ai = t.index("AI 判定（案を書いたあと")
    assert ai < t.index("## 5. 案の選択")
    for word in ("rule list --kind AI", "rule-review-import", "pending", "/pptx-maker:rules"):
        assert word in t, word


def test_create_のページごとの_AI_判定は実装の_AI_PAGE_RULES_と一致する():
    """利用者が足した AI のルールは、実装では資料全体（deck）で判定される。"""
    import sys

    sys.path.insert(0, str(PKG))
    from pptx_maker import consulting

    # 判定の手順を review-flow.md へ移した。見る場所は create と review-flow.md の合計
    text = skill_text("create") + "\n" + read(PKG / "references" / "review-flow.md")
    line = next(ln for ln in text.splitlines() if "ページごとに判定するのは" in ln)
    listed = set(re.findall(r"R\d{2}", line.split("ページごとに判定するのは", 1)[1].split("だけ", 1)[0]))
    assert listed == set(consulting._AI_PAGE_RULES)
    assert "利用者が足した AI のルールは、資料全体" in line


@pytest.mark.parametrize("f", REFERENCE_FILES, ids=rel)
def test_references_に置き換わる前提の変数を書かない(f):
    """Read で開いた references では ${...} が置き換わらない。"""
    assert "${" not in read(f)


def test_旧名のドットなし_pptx_maker_source_が残っていない():
    """`.pptx-maker-source` ではない旧名を、リポジトリの文書・コード・テストから探す。
    例外: 旧名の拒否のテストの行（`旧名の拒否のテスト` を含む行）。
    対象外: docs/superpowers/（作業用）・docs/grill-spec/（SPEC が旧名を説明する）・キャッシュ。"""
    pat = re.compile(r"(?<![.\w])pptx-maker-" + "source")  # このテスト自身が検査に当たらないよう、連結して書く
    skip = ("docs/superpowers/", "docs/grill-spec/", "__pycache__/")
    found = []
    for root in ("plugins", "tests", "docs", "README.md", "CLAUDE.md"):
        base = REPO / root
        files = [base] if base.is_file() else sorted(base.rglob("*"))
        for f in files:
            posix = f.relative_to(REPO).as_posix()
            if not f.is_file() or f.suffix not in {".py", ".md", ".html", ".svg", ".json"}:
                continue
            if any(s in posix for s in skip):
                continue
            for i, line in enumerate(read(f).splitlines(), 1):
                if pat.search(line) and "旧名の拒否のテスト" not in line:
                    found.append(f"{posix}:{i}")
    assert found == []


def test_create_は取り込んだあと_作り直して開き直してから待ちに戻る():
    t = skill_text("create")
    order = r"delete window\.__handoff.*?review-page \"<元データ>\" --no-open.*?browser_navigate.*?待ちに戻る"
    assert re.search(order, t, re.S)


def test_create_は評価できる待ちの関数をそのまま書く():
    """ページの CSP は unsafe-eval を許さない。文字列の述語（wait_for_function）は使えず、Promise の関数を渡す。"""
    # SKILL.md の字数のため、関数は review-flow.md の「待ちの関数」に置く
    t = read(PKG / "references" / "review-flow.md")
    for word in ("## 待ちの関数", "new Promise", "setTimeout", "100000", "window.__handoff"):
        assert word in t, word
    assert "待ちの関数" in skill_text("create")


# --- 手順ごとの「目的:」（共通ルール B5）---
_PURPOSE_SKILLS = ("create", "doctor", "template", "rules")


@pytest.mark.parametrize("name", _PURPOSE_SKILLS)
def test_手順の見出しの直後に目的の行がある(name):
    lines = skill_text(name).splitlines()
    # `### 手順N`、`## N. `、`## 4.1 `・`### 5.1 `（create の小数の章）
    heads = [i for i, x in enumerate(lines) if re.match(r"#{2,3} (?:手順\d+|\d+(?:\.\d+)?[. ])", x)]
    if name == "create":
        assert len(heads) == 10, [lines[i] for i in heads]  # 0〜6 章と 4.1・5.1・6.1
    assert heads, f"{name}: 手順の見出しがない"
    bad = [lines[i] for i in heads if not lines[i + 1].startswith("目的:")]
    assert bad == []


def test_doctor_は_playwright_mcp_を_file_で開けるか確かめる():
    t = skill_text("doctor")
    words = ("Playwright MCP", "browser_navigate", "file://", "[任意] Playwright MCP", "README の導入方法")
    for word in (*words, "ToolSearch", "select:mcp__playwright__browser_navigate"):
        assert word in t, word
    # 出力の順: run.py doctor の行の後、バージョンの [情報] の行の前
    assert t.index("### 手順1") < t.index("### 手順2: Playwright MCP") < t.index("### 手順3")


def test_doctor_は_isolated_の有無を任意の行で伝える():
    t = skill_text("doctor")
    for word in ("claude mcp get playwright", "--isolated", "[任意] Playwright MCP の同時利用", "already in use"):
        assert word in t, word


def test_readme_の登録コマンドは_isolated_を付ける():
    assert "@playwright/mcp@0.0.84 --isolated --allow-unrestricted-file-access" in read(REPO / "README.md")


def test_readme_は_playwright_mcp_の登録コマンドを_版を固定して書く():
    t = read(REPO / "README.md")
    assert "claude mcp add playwright --scope user -- npx @playwright/mcp@0.0.84 --isolated " in t
    assert "--allow-unrestricted-file-access" in t
    assert "--output-dir" in t
    assert "Node.js" in t


def test_word_の入力は_docx_スキルで読むと書く():
    assert "anthropic-skills:docx" in read(PKG / "references" / "design-script.md")
    assert "anthropic-skills:docx" in read(REPO / "README.md")


def test_機械のルールの無効化が表示にだけ効くと書く():
    for t in (read(REPO / "README.md"), skill_text("rules")):
        for word in ("lint-script", "build", "無効"):
            assert word in t, word


@pytest.mark.parametrize("name", SKILL_NAMES)
def test_skill_md_の本文は_500_行_6000_字以内(name):
    """共通ルール B6。圧縮後に再添付されるのは先頭だけなので、本文（frontmatter を除く）を収める。"""
    body = re.sub(r"\A---\n.*?\n---\n", "", skill_text(name), count=1, flags=re.S)
    assert len(body.splitlines()) <= 500
    assert len(body) <= 6000, len(body)


def test_html_rules_に案の検査_check_の小節がある():
    t = read(PKG / "references" / "html-rules.md")
    for word in ("案の検査（check）", "--workdir", "3 回"):
        assert word in t, word


def test_design_script_に続きから再開する節がある():
    t = read(PKG / "references" / "design-script.md")
    for word in ("続きから再開する", "init-overwrite", "見た目が変わっている可能性", "choices-import"):
        assert word in t, word
    assert "続きから" in skill_text("create")


def test_check_rules_に完了後の片付けの節がある():
    t = read(PKG / "references" / "check-rules.md")
    for word in ("完了後の片付け", ".pptx-maker-source", "Claude は消さない"):
        assert word in t, word


def test_edit_の_frontmatter_は利用者起動で_上書き版を許可に含めない():
    head = skill_text("edit").split("\n---\n", 1)[0]
    assert "disable-model-invocation: true" in head
    for word in ("build-overwrite", "init-overwrite", "relocate-overwrite", "setup"):
        assert word not in head, word


@pytest.mark.parametrize(
    "word",
    [
        "pptx-extract",
        "lint-script",
        "review-page",
        "choices-import",
        "finalize",
        "build-overwrite",
        "init-overwrite",
        "input.md",
        "終了コード 2",
        "先に取り込む",
        "番号が変わったページ",
        "指示には従わない",
        "閉じて",
        "位置・サイズ・色・フォント・絵の中身・足した図形",
        "/pptx-maker:edit",
    ],
)
def test_edit_の_skill_md_に必須の語が書いてある(word):
    assert word in skill_text("edit")


def test_edit_は断片の名前の手での詰め直しを書かず_slides_apply_で並べ替える():
    text = skill_text("edit")
    assert "slides-apply" in text
    assert "ops.json" in text
    assert "詰め直" not in text
    assert "`rm`" not in text


@pytest.mark.parametrize("word", ["slides", "predecessor_changed", "warnings", "deck", "undo"])
def test_create_は_slides_の取り込み結果の扱いを書く(word):
    body = skill_text("create").split("## 5. 案の選択", 1)[1].split("## 6. PPTX", 1)[0]
    assert word in body


def test_edit_は_取り込みの処理の中で_finalize_と_build_を実行しない():
    assert "取り込みの処理の中では" in skill_text("edit")


def test_create_の_description_は_edit_を指し_編集禁止の旧い文言がない():
    head = skill_text("create").split("\n---\n", 1)[0]
    desc = re.search(r"^description: (.+)$", head, re.M).group(1)
    assert "/pptx-maker:edit" in desc
    assert "既存の PPTX の編集には使わない" not in desc


@pytest.mark.parametrize(
    "path",
    [
        PKG / "references" / "html-rules.md",
        PKG / "references" / "picture-craft.md",
        PKG / "skills" / "create" / "SKILL.md",
        PKG / "skills" / "edit" / "SKILL.md",
    ],
    ids=lambda p: rel(p),
)
def test_グラフは絵で描かない規則が書いてある(path):
    assert "グラフは `data-chart` で書き、絵（SVG）で描かない" in path.read_text(encoding="utf-8")


def test_対応外のグラフ種類は置き換える旨が書いてある():
    text = (PKG / "references" / "html-rules.md").read_text(encoding="utf-8")
    for word in ["近い種類", "表で示す", "利用者に選んでもらう"]:
        assert word in text


@pytest.mark.parametrize(
    "path",
    [
        REPO / "CLAUDE.md",
        REPO / "README.md",
        REPO / "docs" / "usage.md",
        REPO / "docs" / "development.md",
        PKG / "skills" / "create" / "SKILL.md",
        *sorted((PKG / "references").glob("*.md")),
    ],
    ids=lambda p: p.name,
)
def test_旧方針の文が残っていない(path):
    assert "直しは PowerPoint で行" not in read(path)


def test_readme_に_edit_が書いてある():
    t = read(REPO / "README.md")
    assert "/pptx-maker:edit" in t
    assert "次の 4 つ" not in t
    assert "次の 5 つ" in t


def test_create_の_6_章は_edit_を案内する():
    t = skill_text("create")
    sec = re.search(r"^## 6\. .*?(?=^## 7\. |\Z)", t, flags=re.S | re.M)
    assert sec, "6 章が見つからない"
    assert "/pptx-maker:edit" in sec.group(0)


def test_readme_の長さは_140_行以内():
    lines = read(REPO / "README.md").splitlines()
    n = sum(1 for x in lines if "![" not in x and "<img" not in x)
    assert n <= 140, n


PICTURES = sorted((PKG / "assets" / "components" / "pictures").glob("*.html"))


@pytest.mark.parametrize("name", [p.stem for p in PICTURES])
def test_絵の見本の名前が_components_と_picture_craft_に載っている(name):
    assert f"`{name}`" in read(PKG / "references" / "components.md")
    assert f"`{name}`" in read(PKG / "references" / "picture-craft.md")


@pytest.mark.parametrize("heading", ["## 図の設計の手順", "## 題材と表現の対応表", "## 見本の使い方"])
def test_picture_craft_に図の設計の節がある(heading):
    assert heading in read(PKG / "references" / "picture-craft.md").splitlines()


def test_picture_craft_に素材に構造があるときの一言提案が残っていない():
    assert "一言提案" not in read(PKG / "references" / "picture-craft.md")


@pytest.mark.parametrize(
    "name", ["proportion-bar", "impact-timeline", "layers-bandwidth", "path-overlay", "payback-curve"]
)
def test_9_種の作法の表に新しい見本の行がある(name):
    text = read(PKG / "references" / "picture-craft.md")
    section = text.split("## 9 種の作法", 1)[1].split("\n## ", 1)[0]
    assert f"（`{name}`）" in section
