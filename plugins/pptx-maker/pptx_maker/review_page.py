"""案を選ぶページの生成。`<作業フォルダ>/review.html` を書く（利用者がローカルのブラウザで開く）。

ページごとに 1 枚のカード（`id="pg-NN"`）に、選んだ案を大きく、案が複数あれば縮小を並べる。案は Shadow DOM の中に
1280x720 のまま入れて縮小して見せる（`theme.css` はページと各案の shadow root の両方に、`base.css` は shadow root に入れる。
`:root` の変数はページから継承し、`.slide[data-layout=…]` の規則は shadow の中で効く）。選択・承認はページの
中に持ち、「Claude に渡す」で `{"pptx-maker-review": 1, "pages": {"<NN>": {pick, status}}[, "color": {name, accent, emphasis}]}` をコピーする
（利用者がチャットに貼り、Claude が `choices-import` で `choices/<NN>.json` にする。`color` は配色セットを変えたときだけで、設計図の色になる）。開いたときの状態は、
`choices/<NN>.json` から埋め込む（Claude が直したあとの作り直しで、選択と承認が残る）。"""

import base64
import html as htmllib
import json
import re
from html.parser import HTMLParser
from pathlib import Path

from . import candidates, choices, color_sets, consulting, paths, reslide

# 題の文字数の上限（左の一覧と見出しに出す）
TITLE_CHARS = 24
# ブラウザで開いて重くならない大きさ（画像は data URI でページに入る）
MAX_PAGE_BYTES = 12 * 1024 * 1024
_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
}
# 画像を指す属性は <img> の src と、SVG <image> の href・xlink:href。タグは引用符の中の > で止まらない
_IMG_TAG = re.compile(r"<(img|image)\b(?:[^>\x22']|\x22[^\x22]*\x22|'[^']*')*>", re.IGNORECASE)
_DATA_URI = re.compile(r"data:[\w.+/-]+;base64,[A-Za-z0-9+/=]+")
_VARIANT = re.compile(r"\bdata-variant\s*=\s*\x22([^\x22]*)\x22")
_PLACEHOLDER = re.compile(r"__(THEME|DATA|RULES|COLORS|CHART|BASE|STATE|FR|STAMP|OUTDIR|FIXED)__")
# shadow root には body がないので、スライドの文字の書体と色は :host から継承させる
_HOST_CSS = (
    ":host{font-family:'BIZ UDPGothic','BIZ UDPゴシック','BIZ UDGothic','Yu Gothic','Meiryo',sans-serif;"
    "color:var(--text)}"
)
_IMG_ATTR = re.compile(r"(?<![\w:-])((?:xlink:)?href|src)(\s*=\s*)([\x22'])(.*?)\3", re.IGNORECASE | re.DOTALL)

_PAGE = """<title>スライド案の選択</title>
<style>
__THEME__
/* 以下はこのページの枠。変数は --rv- を付け、テーマ側（--bg・--line など）と混ぜない */
:root { --rv-attn:#9a5b00; --rv-attn-on:#fff; --rv-attn-bg:#fdf1dc; --rv-bg:#f2f4f7; --rv-surface:#fff; --rv-fg:#17202b; --rv-mut:#566272; --rv-line:#d8dde4; --rv-acc:#1f3a5f; --rv-acc-ink:#fff; --rv-ok:#18743f; --rv-sel:#a8510a; --rv-soft:#e7ecf3; --rv-ng:#b3261e; --rv-warn:#8a5a00; color-scheme:light; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { --rv-attn:#f0b45c; --rv-attn-on:#1b1200; --rv-attn-bg:#3a2a0c; --rv-bg:#0f141a; --rv-surface:#171e27; --rv-fg:#e8edf3; --rv-mut:#9aa7b6; --rv-line:#2a3441; --rv-acc:#8fb2e0; --rv-acc-ink:#0d1722; --rv-ok:#5fd09a; --rv-sel:#f0a85a; --rv-soft:#1f2a38; --rv-ng:#ff8a80; --rv-warn:#f0c060; color-scheme:dark; } }
:root[data-theme="dark"] { --rv-attn:#f0b45c; --rv-attn-on:#1b1200; --rv-attn-bg:#3a2a0c; --rv-bg:#0f141a; --rv-surface:#171e27; --rv-fg:#e8edf3; --rv-mut:#9aa7b6; --rv-line:#2a3441; --rv-acc:#8fb2e0; --rv-acc-ink:#0d1722; --rv-ok:#5fd09a; --rv-sel:#f0a85a; --rv-soft:#1f2a38; --rv-ng:#ff8a80; --rv-warn:#f0c060; color-scheme:dark; }
body { margin:0; background:var(--rv-bg); color:var(--rv-fg); font:15px/1.6 "BIZ UDPGothic","Yu Gothic UI","Meiryo",system-ui,sans-serif; padding-left:max(16px,env(safe-area-inset-left,0px)); padding-right:max(16px,env(safe-area-inset-right,0px)); padding-bottom:48px; }
button { font:inherit; color:inherit; cursor:pointer; }
#rv { max-width:1240px; margin:0 auto; }
.rvtop { position:sticky; top:0; z-index:20; background:var(--rv-bg); padding:14px 0 10px; border-bottom:1px solid var(--rv-line); display:flex; gap:12px 20px; align-items:center; flex-wrap:wrap; justify-content:space-between; }
.rvtop h1 { font-size:19px; margin:0; }
.rvprog { display:flex; align-items:center; gap:12px; font-size:14px; }
.rvbar { width:160px; height:8px; border-radius:4px; background:var(--rv-soft); overflow:hidden; }
.rvbar i { display:block; height:100%; background:var(--rv-ok); width:0; transition:width .25s; }
.rvptxt { color:var(--rv-mut); } .rvptxt b { color:var(--rv-fg); }
.rvintro { padding-top:12px; font-size:14px; color:var(--rv-mut); }
.rvintro p { margin:0 0 4px; }
.rvA { display:grid; grid-template-columns:200px minmax(0,1fr); gap:28px; align-items:start; padding-top:14px; }
.rvA nav { position:sticky; top:calc(var(--rvh, 64px) + 8px); display:grid; gap:2px; max-height:calc(100vh - var(--rvh, 64px) - 16px); overflow-y:auto; align-content:start; }
.rvA nav a { display:grid; grid-template-columns:14px 28px 1fr; gap:6px; align-items:center; padding:7px 10px; border-radius:6px; color:inherit; text-decoration:none; }
.rvA nav a:hover { background:var(--rv-soft); }
.rv-sl-row { display:flex; align-items:center; gap:4px; flex-wrap:wrap; }
.rv-sl-row > a { flex:1 1 100%; min-width:0; order:-1; }  /* 題は 1 行目いっぱい。操作ボタンは 2 行目（幅 200px で題が潰れないように） */
.rv-sl-row { padding-bottom:4px; }
.rv-sl-row .rv-sl-btn { font:inherit; font-size:12px; padding:1px 6px; border:1px solid var(--rv-line); border-radius:4px; background:var(--rv-bg); color:inherit; cursor:pointer; }
.rv-sl-row .rv-sl-btn:disabled { opacity:.35; cursor:default; }
.rv-sl-handle { cursor:grab; color:var(--rv-mut); user-select:none; padding:0 2px; }
.rv-sl-new, .rv-sl-mark { font-size:11px; color:var(--rv-mut); }
.rv-sl-row.rv-sl-gone > a { opacity:.45; }
.rv-sl-row.rv-sl-gone .rv-sl-mark { color:var(--rv-ng, #c0392b); font-weight:600; }
.rv-sl-row.rv-sl-over { outline:2px dashed var(--rv-sel); }
.rv-sl-ask { flex-basis:100%; font-size:12px; display:flex; gap:6px; align-items:center; padding-left:18px; }
.rvA nav b { font-size:13px; } .rvA nav span { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:14px; }
.rvA nav em { grid-column:3; font-style:normal; font-size:12px; color:var(--rv-mut); }
.rvA main { display:grid; gap:22px; min-width:0; }
section.rvpg { background:var(--rv-surface); border:1px solid var(--rv-line); border-radius:10px; padding:18px 20px; display:grid; gap:14px; scroll-margin-top:calc(var(--rvh, 72px) + 12px); min-width:0; }
section.rvpg h2 { margin:0; font-size:16px; display:flex; gap:10px; align-items:center; flex-wrap:wrap; }
.rvbd { font-size:12px; padding:1px 10px; border-radius:11px; border:1px solid var(--rv-line); color:var(--rv-mut); white-space:nowrap; font-weight:400; }
.rvbd.ok { color:var(--rv-ok); border-color:var(--rv-ok); } .rvbd.sel { color:var(--rv-sel); border-color:var(--rv-sel); }
.rv-out { flex-basis:100%; display:flex; align-items:center; gap:6px 10px; flex-wrap:wrap; font-size:13px; }
.rv-out[hidden] { display:none; }
.rv-out input { flex:1 1 360px; min-width:0; font:inherit; padding:5px 8px; border:1px solid var(--rv-line); border-radius:6px; background:var(--rv-surface); color:var(--rv-fg); }
.rv-out p { flex-basis:100%; margin:0; }
.rv-out-err { color:var(--rv-ng); font-weight:700; }
.rv-out-err:empty { display:none; }
.rv-attn-badge { display:inline-block; font-size:12px; font-weight:700; line-height:1.5; padding:0 9px; border-radius:11px; background:var(--rv-attn); color:var(--rv-attn-on); white-space:nowrap; }
.rv-attn-badge:empty { display:none; }
.rvA nav a.rv-attn { background:var(--rv-attn-bg); }
.rvA nav a[hidden] { display:none; }
.rvA nav .rv-attn-badge { grid-column:3; justify-self:start; }
tr.rv-attn-row { background:var(--rv-attn-bg); }
.rvdot { display:inline-block; width:10px; height:10px; border-radius:50%; border:2px solid var(--rv-mut); box-sizing:border-box; }
.rvdot.ok { background:var(--rv-ok); border-color:var(--rv-ok); } .rvdot.sel { background:var(--rv-sel); border-color:var(--rv-sel); }
.rvbig { max-width:980px; }
.rvf { width:100%; aspect-ratio:16/9; overflow:hidden; position:relative; background:#fff; border:1px solid var(--rv-line); border-radius:4px; }
.rvh { position:absolute; left:0; top:0; width:1280px; height:720px; transform-origin:0 0; }
.rvthumbs { display:flex; gap:10px; flex-wrap:wrap; }
.rvthumb { width:min(200px,30%); background:none; border:2px solid transparent; border-radius:8px; padding:3px; text-align:left; display:grid; gap:3px; }
.rvthumb.on { border-color:var(--rv-acc); }
.rvthumb small { font-size:12px; color:var(--rv-mut); } .rvthumb.on small { color:var(--rv-acc); }
.rvctl { display:grid; gap:6px; }
.rvrow { display:flex; gap:10px; flex-wrap:wrap; align-items:center; }
.rvbtn { border-radius:6px; padding:8px 16px; border:1px solid var(--rv-acc); background:transparent; color:var(--rv-acc); }
.rvbtn.pri { background:var(--rv-acc); color:var(--rv-acc-ink); font-weight:700; }
.rvbtn[disabled] { opacity:.4; cursor:not-allowed; }
.rvlnk { background:none; border:0; color:var(--rv-mut); text-decoration:underline; padding:4px; }
.rvmsg, .rvnote { font-size:13px; color:var(--rv-mut); }
.rv-flash { font-weight:700; color:var(--rv-attn); background:var(--rv-attn-bg); padding:4px 8px; border-radius:4px; }
.rv-chat-hint { font-size:13px; color:var(--rv-mut); margin:0 0 8px; }
.rv-copy-text { width:100%; box-sizing:border-box; margin-top:4px; font:inherit; font-size:12px; }
.rvtop .rvmsg { flex-basis:100%; margin:0; text-align:right; }
.rvmsg:empty { display:none; }
.rvout { width:100%; box-sizing:border-box; font:12px/1.4 monospace; height:7em; }
#rv [hidden] { display:none !important; }
.rv-tabs { flex-basis:100%; display:flex; gap:4px; border-bottom:1px solid var(--rv-line); margin-bottom:-11px; }
.rv-tab { background:none; border:0; border-bottom:3px solid transparent; padding:6px 16px; color:var(--rv-mut); }
.rv-tab[aria-selected="true"] { color:var(--rv-acc); border-bottom-color:var(--rv-acc); font-weight:700; }
.rv-panel { padding-top:14px; display:grid; gap:12px; min-width:0; }
.rv-legend { font-size:13px; color:var(--rv-mut); display:grid; gap:4px; }
.rv-legend b { color:var(--rv-fg); }
.rv-detail { border:1px solid var(--rv-line); border-radius:8px; background:var(--rv-surface); padding:10px 14px; font-size:14px; }
.rv-detail p { margin:2px 0; }
.rv-scroll { overflow-x:auto; }
table.rv-t { border-collapse:collapse; width:100%; background:var(--rv-surface); font-size:13px; }
table.rv-t th, table.rv-t td { border:1px solid var(--rv-line); padding:5px 8px; text-align:left; vertical-align:top; }
table.rv-t thead th { background:var(--rv-soft); }
table.rv-t td.rv-c { text-align:center; cursor:pointer; white-space:nowrap; min-width:48px; }
table.rv-t tr.rv-r { cursor:pointer; } table.rv-t tr.rv-r:hover th { background:var(--rv-soft); }
table.rv-t tr.rv-on th { box-shadow:inset 3px 0 0 var(--rv-acc); }
.rv-lv { font-size:11px; color:var(--rv-mut); margin-left:6px; font-weight:400; }
.rv-st { font-weight:700; } .rv-st-ok { color:var(--rv-ok); } .rv-st-ng { color:var(--rv-ng); } .rv-st-warn { color:var(--rv-warn); }
.rv-st-manual, .rv-st-build, .rv-st-none { color:var(--rv-mut); font-weight:400; }
.rv-badges { display:flex; flex-wrap:wrap; gap:3px; }
.rv-badges span { font-size:11px; border:1px solid var(--rv-line); border-radius:9px; padding:0 6px; color:var(--rv-mut); white-space:nowrap; }
details.rv-prules { border:1px solid var(--rv-line); border-radius:8px; padding:6px 12px; font-size:13px; }
details.rv-prules summary { cursor:pointer; } details.rv-prules table { margin-top:8px; }
details.rv-prules .rvbtn { padding:2px 10px; font-size:12px; white-space:nowrap; }
details.rv-prules table.rv-t td:nth-child(-n+4) { white-space:nowrap; }  /* ルール・判定者・対象・結果は折り返さない */
.rv-st-done { color:var(--rv-ok); } .rv-st-undone { color:var(--rv-warn); } .rv-st-pending { color:var(--rv-mut); }
.rv-apnote { font-size:13px; color:var(--rv-mut); margin:2px 0; }
.rv-rubric { white-space:pre-wrap; margin:2px 0; }
.rv-color { flex-basis:100%; display:flex; flex-wrap:wrap; align-items:center; gap:6px 10px; min-width:0; }
.rv-color-label { font-size:13px; font-weight:700; white-space:nowrap; }
.rv-depth { flex-basis:100%; display:flex; align-items:center; gap:8px; white-space:nowrap; }
.rv-depth input { width:140px; }
.rv-color-row { display:flex; flex-wrap:nowrap; gap:6px; overflow-x:auto; padding:3px 3px 5px; min-width:0; }
.rv-cs { display:inline-flex; align-items:center; gap:5px; border:1px solid var(--rv-line); background:var(--rv-surface); color:var(--rv-fg); border-radius:18px; padding:4px 12px 4px 8px; font:inherit; font-size:13px; cursor:pointer; white-space:nowrap; }
.rv-cs[aria-pressed="true"] { border-color:var(--rv-acc); box-shadow:0 0 0 2px var(--rv-acc); font-weight:700; }
.rv-chip { width:14px; height:14px; border-radius:50%; border:1px solid #0003; display:inline-block; }
.rv-read-card { background:var(--rv-surface); border:1px solid var(--rv-line); border-radius:10px; padding:14px 18px; display:grid; gap:10px; min-width:0; }
.rv-read-head { display:grid; gap:2px; color:var(--rv-fg); text-decoration:none; }
.rv-read-head b { font-size:15px; } .rv-read-head span { font-size:14px; color:var(--rv-mut); }
.rv-reading { max-width:980px; }
.rv-goal { display:grid; gap:2px; font-size:13px; padding:6px 2px; }
.rv-read-none { font-size:15px; font-weight:700; }
.rv-vert-closing { background:var(--rv-surface); border:1px solid var(--rv-line); border-radius:8px; padding:10px 14px; font-size:14px; }
@media (max-width:820px) {
  .rvA { grid-template-columns:1fr; }
  .rvA nav { position:static; grid-auto-flow:column; justify-content:start; overflow-x:auto; }
  .rvA nav span, .rvA nav em { display:none; }
}
</style>
<div id="rv">
  <header class="rvtop">
    <h1>スライド案の選択</h1>
    <div class="rvprog"><div class="rvbar"><i id="bar"></i></div><span class="rvptxt" id="ptxt"></span><button class="rvbtn pri" type="button" id="share">Claude に渡す</button><button class="rvbtn" type="button" id="rv-bulk" title="案を選んであり、編集がないページを、まとめて承認します">選択済みを一括承認</button></div>
    <p class="rv-apnote" id="rv-approve-note">承認すると、数値・機密・決定事項（R32〜R34）を確認したものとします</p>
    <p class="rv-apnote rv-local-note">このページは、開いたブラウザにだけ編集を保存します</p>
    <p class="rvmsg rv-sl-note" id="rv-sl-note" hidden>並びの変更あり。Claude に渡して取り込んでから承認してください</p>
    <p class="rvmsg" id="st"></p>
    <p class="rvmsg" id="rv-bulk-msg" role="status"></p>
    <textarea class="rvout" id="out" readonly hidden></textarea>
    <nav class="rv-tabs" id="rv-tabs" role="tablist" hidden>
      <button class="rv-tab" type="button" role="tab" id="rv-tab-pick" data-tab="pick">案の選択</button>
      <button class="rv-tab" type="button" role="tab" id="rv-tab-rules" data-tab="rules">ルール一覧</button>
      <button class="rv-tab" type="button" role="tab" id="rv-tab-vert" data-tab="vert">縦読み</button>
      <button class="rv-tab" type="button" role="tab" id="rv-tab-reading" data-tab="reading">図読み</button>
    </nav>
    <div class="rv-color" id="rv-color-panel"></div>
    <div class="rv-out" id="rv-out">
      <label for="rv-out-input"><b>保存先</b></label>
      <input type="text" id="rv-out-input" spellcheck="false" autocomplete="off" aria-describedby="rv-out-note rv-out-err">
      <button class="rvbtn" type="button" id="rv-out-pick">フォルダを選ぶ</button>
      <p class="rv-apnote" id="rv-out-note">PPTX と元データ（.pptx-maker-source）が、ここに入ります。PPTX を作ったあとに移します</p>
      <p class="rv-out-err" id="rv-out-err" role="alert"></p>
    </div>
  </header>
  <div class="rvintro" id="rv-intro">
    <p>各ページで案を選び、よければ「承認」を押してください。直したい点は、チャットでスライド番号とあわせて Claude に伝えてください。</p>
    <p>終わったら「Claude に渡す」を押して、コピーされた内容をチャットに貼り付けてください。<b>貼り付けたあとは、Claude が作り直したページを開き直してください</b>（古いページから渡した内容は、受け取れません）。</p>
  </div>
  <div class="rvA" id="rv-pick"><nav id="nav"></nav><main id="pages"></main></div>
  <p class="rv-apnote" id="rv-sl-tabnote" hidden>並べ替え・削除は、取り込むまで反映されません（この表示は今の並びです）</p>
  <div class="rv-panel" id="rv-rules" hidden></div>
  <div class="rv-panel" id="rv-vert" hidden></div>
  <div class="rv-panel" id="rv-reading" hidden></div>
</div>
<script type="application/json" id="data">__DATA__</script>
<script type="application/json" id="rv-data">__RULES__</script>
<script type="application/json" id="rv-color">__COLORS__</script>
<script>__CHART__</script>
<script>
var BASE = __BASE__;
var INIT = __STATE__;
var FR = __FR__;  // 各スライド・各案の断片の指紋（choices.fragment_hash）。承認が、見た断片に結びつくように、承認に持たせる
var STAMP = "__STAMP__";
var OUTDIR = __OUTDIR__;  // 今の保存先（template.json の out_dir。なければ今までの出力先）
var FIXED = __FIXED__;  // 動かせない・削除できないページ（表紙と裏表紙）の番号
(function () {
var PAGES = JSON.parse(document.getElementById("data").textContent);
var FRAMES = [], P = {}, S = {}, order = [], syncs = [], pending = [], SHADOWS = [];
var RV = JSON.parse(document.getElementById("rv-data").textContent);  // ルール表示のデータ。原稿がなければ null（タブを出さない）
var HUM = RV ? RV.human : [];  // 人の確認の項目（有効な人のルール）。承認したページは、これを確認したものとする（本文スライドだけ）
var BODY = {};
if (RV) RV.vertical.rows.forEach(function (r) { BODY[r.nn] = true; });
// --- 編集モード（文言の直し）: 断片の文字列から数えた番号（fragedit.parts と同じ規則）で要素を指す ---
var PPKIND = /^pp-(text|shape|line|image|table|chart|picture)$/;
function ppKind(el) {
  var t = (el.getAttribute("class") || "").split(/\\s+/);
  for (var i = 0; i < t.length; i++) { var m = PPKIND.exec(t[i]); if (m) return m[1]; }
  return null;
}
function ppEls(root) { return [].filter.call(root.querySelectorAll("*"), function (e) { return ppKind(e); }); }
function ownTexts(el) {  // 入れ子の pp-* の中を除く、空白だけでないテキストノード
  var o = [];
  (function walk(n) {
    for (var c = n.firstChild; c; c = c.nextSibling) {
      if (c.nodeType === 3) { if (c.nodeValue.trim()) o.push(c); } else if (c.nodeType === 1 && !ppKind(c)) walk(c);
    }
  })(el);
  return o;
}
function partsOf(html) {
  var doc = new DOMParser().parseFromString(html, "text/html");
  return ppEls(doc).map(function (el, i) {
    return {i: i, kind: ppKind(el), texts: ownTexts(el).map(function (n) { return n.nodeValue; })};
  });
}
function cleanEdits(nn, e) {  // 今ある案で、断片の指紋が今と同じ編集だけを残す。位置・大きさの項目（廃止）は捨て、文言（text）の項目だけを残す
  var o = {};
  if (!e || typeof e !== "object") return o;
  Object.keys(e).forEach(function (k) {
    var x = e[k], items = {};
    if (!(P[nn].keys.indexOf(k) >= 0 && x && typeof x === "object" && x.ef === (FR[nn] || {})[k] && x.items && typeof x.items === "object")) return;
    Object.keys(x.items).forEach(function (i) {
      var it = x.items[i];
      if (it && typeof it === "object" && Array.isArray(it.text)) items[i] = {text: it.text};
    });
    if (Object.keys(items).length) o[k] = {ef: x.ef, items: items};
  });
  return o;
}
PAGES.forEach(function (p) {
  var ks = Object.keys(p[1]), i = INIT[p[0]] || {};
  order.push(p[0]);
  P[p[0]] = {keys: ks, c: p[1], labels: p[2], title: p[3]};
  // 開いたときの状態は choices/<NN>.json から。1 案のページは選択済み。案が今はない pick は捨てる
  var had = ks.indexOf(i.pick) >= 0;
  S[p[0]] = {
    pick: had ? i.pick : (ks.length === 1 ? ks[0] : null),
    status: had && (i.status === "approved" || i.status === "saved") ? i.status : null,
    edits: {},
    fr: null
  };
  if (S[p[0]].status === "approved") S[p[0]].fr = (FR[p[0]] || {})[S[p[0]].pick] || null;  // 埋め込み状態の承認は、指紋が今と合うものだけ（_embedded_state）
});
// 選んだ内容はこのブラウザに自動で残す（誤って閉じても戻る）。ページが作り直されると指紋が変わり、使わない
var KEY = "pptx-maker-review:" + STAMP;
try {
  var sv = JSON.parse(localStorage.getItem(KEY) || "null") || {};
  order.forEach(function (nn) {
    var x = sv[nn];
    if (x && (x.pick === null || P[nn].keys.indexOf(x.pick) >= 0) && (x.status === "approved" || x.status === "saved" || x.status === null)) {
      var fr = x.pick === null ? null : (FR[nn] || {})[x.pick] || null;
      // 承認は、見た断片の指紋 fr が今の断片と同じときだけ復元する（断片が直されていたら saved に落とす）
      S[nn] = {pick: x.pick, status: x.status === "approved" && x.fr !== fr ? "saved" : x.status, edits: cleanEdits(nn, x.edits), fr: x.status === "approved" && x.fr === fr ? fr : null};
    }
  });
} catch (e) {}
// --- 並べ替え・削除（一覧の操作）。今の番号の並び order と、削除の集合 del。取り込むまで元データは変わらない ---
var SL0 = order.slice(), SKEY = "pptx-maker-slides:" + STAMP;
var SL = {order: SL0.slice(), del: {}};
function slidesValid(x) {  // 番号の集合が今と同じで、固定ページが元の位置にあり、削除は実在する固定でない番号だけ
  if (!x || !Array.isArray(x.order) || !x.del || typeof x.del !== "object") return false;
  if (x.order.length !== SL0.length || SL0.some(function (n) { return x.order.indexOf(n) < 0; })) return false;
  if (FIXED.some(function (n) { return x.order.indexOf(n) !== SL0.indexOf(n); })) return false;
  return Object.keys(x.del).every(function (n) { return x.del[n] === true && SL0.indexOf(n) >= 0 && FIXED.indexOf(n) < 0; });
}
try { var sl0 = JSON.parse(localStorage.getItem(SKEY) || "null"); if (slidesValid(sl0)) SL = {order: sl0.order, del: sl0.del}; } catch (e) {}
function slidesChanged() { return Object.keys(SL.del).length > 0 || SL.order.join() !== SL0.join(); }
function slidesOps() {  // 渡す形。order は削除を除いた並び、delete は削除する番号（昇順）
  return {order: SL.order.filter(function (n) { return !SL.del[n]; }), "delete": Object.keys(SL.del).sort()};
}
var SHEET = null;  // 同じ CSS を案ごとに複製しないよう、1 枚のシートを全 shadow root で共有する
var EDITCSS = "[contenteditable]{outline:2px solid #e98b2b;cursor:text}";
BASE += "\\n" + EDITCSS;
try { SHEET = new CSSStyleSheet(); SHEET.replaceSync(BASE); } catch (e) { SHEET = null; }
// 要素を作る。文字は必ず textContent で入れる（断片の題・案の特徴を HTML として解釈しない）
function h(t, a, c) {
  var e = document.createElement(t);
  for (var k in (a || {})) { if (k === "class") e.className = a[k]; else if (k === "text") e.textContent = a[k]; else e.setAttribute(k, a[k]); }
  (c || []).forEach(function (x) { if (x) e.appendChild(x); });
  return e;
}
function $(id) { return document.getElementById(id); }
var hdr = new ResizeObserver(function () { document.documentElement.style.setProperty("--rvh", document.querySelector(".rvtop").offsetHeight + "px"); });
hdr.observe(document.querySelector(".rvtop"));
var ro = new ResizeObserver(function (es) { es.forEach(function (en) { var f = en.target; f.firstElementChild.style.transform = "scale(" + (f.clientWidth / 1280) + ")"; }); });
// 案の枠。中身は文書に入れたあとで flush() が入れる（グラフは文書に入った要素から変数を読む）
function frame(nn, k) { var f = h("div", {class: "rvf", "data-k": k}, [h("div", {class: "rvh"})]); pending.push([f, nn, k]); return f; }
// 1 つの案のグラフが描けなくても（data-chart の不備）、ほかの案とページ全体は動かす
function drawChart(c) {
  if (!window.__chartPreview) return;
  try { window.__chartPreview(c); } catch (e) {
    console.error("chart-preview:", e, c.dataset.chart);
    c.textContent = e instanceof SyntaxError ? "グラフを描けません（data-chart が JSON として読めません）" : "グラフを描けません（プレビューの描画に失敗しました: " + e.message + "）";
  }
}
function flush() {
  pending.splice(0).forEach(function (x) {
    var f = x[0], sh = f.firstChild.attachShadow({mode: "open"});
    SHADOWS.push(sh);
    FRAMES.push([sh, x[1], x[2]]);
    if (SHEET) sh.adoptedStyleSheets = [SHEET];
    paint(sh, x[1], x[2]);
    if (f.parentNode.classList.contains("rvbig")) wireEdit(sh, x[1], x[2]);
    ro.observe(f);
  });
}
function paint(sh, nn, k) {  // 断片を入れ、編集を反映してから、グラフ・矢印を描く（編集は描く前の素の DOM に当てる）
  sh.innerHTML = (SHEET ? "" : "<style>" + BASE + "</style>") + P[nn].c[k];
  applyEdits(sh, nn, k);
  sh.querySelectorAll(".pp-chart").forEach(drawChart);
  if (window.__arrows) window.__arrows(sh);
  if (sh.host.closest(".rv-reading")) {  // 図読み: 本文と注釈だけを隠す（見た目だけ。題・ヘッド・図の部品は残す）
    var st = document.createElement("style");
    st.textContent = READ_CSS;
    sh.appendChild(st);
  }
}
var READ_CSS = '.pp-text[data-role="body"], .pp-text[data-role="caption"] { visibility:hidden; }';
function applyEdits(sh, nn, k) {
  var e = S[nn].edits[k];
  if (!e) return;
  var ps = partsOf(P[nn].c[k]), els = ppEls(sh);
  if (els.length !== ps.length) return;  // 数が違うフレームには反映しない
  Object.keys(e.items).forEach(function (key) {
    var it = e.items[key], el = els[+key], p = ps[+key];
    if (!el || !p) return;
    if (it.text) {
      var ns = ownTexts(el);
      if (ns.length !== p.texts.length || ns.length !== it.text.length) return;
      ns.forEach(function (n, j) {
        var raw = n.nodeValue;
        n.nodeValue = raw.slice(0, raw.length - raw.trimStart().length) + it.text[j] + raw.slice(raw.trimEnd().length);
      });
    }
  });
}
function setEdit(nn, k, i, patch) {
  if (!P[nn] || !(FR[nn] || {})[k]) return;
  var ps = partsOf(P[nn].c[k]), p = ps[i], e = S[nn].edits[k] || {ef: FR[nn][k], items: {}};
  if (!p) return;
  var it = Object.assign({}, e.items[i], patch);
  if (it.text && it.text.length === p.texts.length && it.text.every(function (t, j) { return t === p.texts[j]; })) delete it.text;
  if (Object.keys(it).length) e.items[i] = it; else delete e.items[i];
  if (Object.keys(e.items).length) S[nn].edits[k] = e; else delete S[nn].edits[k];
  touch(nn);
  FRAMES.forEach(function (f) { if (f[1] === nn && f[2] === k && f[0].host.isConnected) paint(f[0], nn, k); });
  refresh();
}
window.__rvEdit = {parts: partsOf, set: setEdit};
// --- 編集モードの操作: ダブルクリックでの文言編集（大きな表示の、選んでいる案だけ。部品の移動・リサイズは廃止） ---
var DONE = "PPTX に反映するには、Claude に渡して、再承認してください";
function editing(nn) { return $("pg-" + nn).classList.contains("rv-editing"); }
var FLASH = {};
function editNote(nn, msg, flash) {  // flash が真なら、目立つ形で出し、4 秒後に通常の表示へ戻す（取り消しの理由）
  var e = $("pg-" + nn).querySelector(".rv-edit-note");
  if (!e) return;
  e.textContent = msg;
  e.classList.toggle("rv-flash", !!flash);
  clearTimeout(FLASH[nn]);
  if (flash) FLASH[nn] = setTimeout(function () { e.classList.remove("rv-flash"); }, 4000);
}
function ppOf(sh, t) {  // クリックされた要素を含む、いちばん内側の pp-* 要素の番号
  for (var e = t; e && e !== sh; e = e.parentNode) if (e.nodeType === 1 && ppKind(e)) return ppEls(sh).indexOf(e);
  return -1;
}
function structOf(el) {  // テキストを空にした innerHTML（要素の構造）
  var c = el.cloneNode(true), w = document.createTreeWalker(c, NodeFilter.SHOW_TEXT), n;
  while ((n = w.nextNode())) n.nodeValue = "";
  return c.innerHTML;
}
function lines(el) { return (el.textContent.match(/\\n/g) || []).length; }
function startText(sh, nn, k, i, el) {
  var before = ownTexts(el).map(function (n) { return n.nodeValue.trim(); }), shape = structOf(el), nl = lines(el);
  el.setAttribute("contenteditable", "plaintext-only");
  el.focus();
  el.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); el.blur(); }  // Enter は改行にせず、確定として扱う（IME の変換の確定は除く）
  });
  el.addEventListener("blur", function () {
    var now = ownTexts(el).map(function (n) { return n.nodeValue.trim(); });
    var same = now.length === before.length && structOf(el) === shape && lines(el) === nl;  // Enter は改行の文字を足す（段落の追加）
    el.removeAttribute("contenteditable");
    if (now.every(function (t) { return t === ""; })) { paint(sh, nn, k); editNote(nn, "取り消しました（文字がすべて空になったため、元の文言に戻しました）", true); return; }
    if (!same) { paint(sh, nn, k); editNote(nn, "取り消しました（段落の追加・削除は Claude に依頼してください）", true); return; }
    if (now.every(function (t, j) { return t === before[j]; })) return;
    setEdit(nn, k, i, {text: now.slice()});
    editNote(nn, DONE);
  }, {once: true});
}
function wireEdit(sh, nn, k) {
  var live = function () { return editing(nn) && shown(nn) === k && sh.host.isConnected; };
  sh.addEventListener("dblclick", function (e) {
    if (!live()) return;
    var i = ppOf(sh, e.composedPath()[0]);
    if (i < 0) return;
    var el = ppEls(sh)[i];
    if (ppKind(el) !== "text" || el.isContentEditable) return;
    startText(sh, nn, k, i, el);
  });
}
function toggleEdit(nn) {
  $("pg-" + nn).classList.toggle("rv-editing");
  refresh();
}
function resetEdits(nn) {
  var k = shown(nn);
  delete S[nn].edits[k];
  touch(nn);
  FRAMES.forEach(function (f) { if (f[1] === nn && f[2] === k && f[0].host.isConnected) paint(f[0], nn, k); });
  editNote(nn, "");
  refresh();
}
function info(nn) {
  var s = S[nn];
  if (s.status === "approved") return {c: "ok", t: "承認済み"};
  if (s.pick && P[nn].keys.length > 1) return {c: "sel", t: "選択中（未承認）"};
  return {c: "", t: "未承認"};
}
function refresh() {
  syncs.forEach(function (f) { f(); });
  try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {}
  try { localStorage.setItem(SKEY, JSON.stringify(SL)); } catch (e) {}
}
function shown(nn) { return S[nn].pick || P[nn].keys[0]; }
// --- ルール表示（RV があるときだけ） ---
var RVR = {}, MARK = {ok: "OK", ng: "NG", warn: "注意", manual: "確認", build: "build時", none: "・", pending: "AI判定待ち", done: "確認済み", undone: "未確認"};
if (RV) RV.rules.forEach(function (r) { RVR[r.id] = r; });
function pageRules(nn, k) {  // そのページ（ページ単位）と、案 k（案単位）の検査結果
  var pg = RV && RV.pages[nn];
  if (!pg) return [];
  return pg.deck_rules.map(function (x) { return {rule: x.rule, status: x.status, message: x.message, by: x.by, scope: "ページ"}; })
    .concat(((pg.variants || {})[k] || []).map(function (x) { return {rule: x.rule, status: x.status, message: x.message, by: x.by, scope: "案"}; }))
    .sort(function (a, b) { return a.rule < b.rule ? -1 : a.rule > b.rule ? 1 : 0; });  // R01 から順
}
function cnt(list) { var c = {ok: 0, ng: 0, warn: 0, pending: 0}; list.forEach(function (x) { if (x.status in c) c[x.status]++; }); return c; }
function ngwarn(c) { return (c.ng ? "NG " + c.ng : "") + (c.ng && c.warn ? "／" : "") + (c.warn ? "注意 " + c.warn : ""); }
function attnOf(nn) {  // そのページの注意（NG と注意を合わせた件数。案のバッジと同じ数え方）。選んだ案の分。案が未選択なら、全案のうち最も多いもの
  var none = {n: 0, text: ""}, best = none;
  if (!RV || !RV.pages[nn]) return none;
  (S[nn].pick ? [S[nn].pick] : P[nn].keys).forEach(function (k) {
    var c = cnt(pageRules(nn, k)), n = c.ng + c.warn;
    if (n > best.n) best = {n: n, text: "注意 " + n};
  });
  return best;
}
function stMark(st) { return h("span", {class: "rv-st rv-st-" + st, text: MARK[st]}); }
function goPage(nn) {
  goTab("pick");
  var e = $("pg-" + nn);
  if (e) e.scrollIntoView();
}
function setBig(nn) {
  var big = $("pg-" + nn).querySelector(".rvbig");
  if (big.firstChild && big.firstChild.dataset.k === shown(nn)) return;
  big.textContent = "";
  big.appendChild(frame(nn, shown(nn)));
  flush();
}
// 選び直しは承認をやり直しにする（承認は「今見えている案」への承認）
function touch(nn) { if (S[nn].status === "approved") { S[nn].status = "saved"; S[nn].fr = null; } $("st").textContent = ""; $("rv-bulk-msg").textContent = ""; }
function hasEdits(nn) { return Object.keys(S[nn].edits).length > 0; }
function approveOne(nn) { if (!S[nn].pick) S[nn].pick = shown(nn); S[nn].status = "approved"; S[nn].fr = (FR[nn] || {})[S[nn].pick] || null; }
var GATE = {R17: 1, R35: 1, R36: 1, R37: 1};  // finalize が選んだ案の NG で止めるルール（R35・R36 は判定待ちも一括承認から外す）
function gateIssues(nn) {  // 選んだ案の、ゲートの NG（と R35・R36 の判定待ち）。RV がない・案が未選択なら空
  var k = S[nn].pick;
  if (!RV || !RV.pages[nn] || !k) return [];
  return pageRules(nn, k).filter(function (x) { return (GATE[x.rule] && x.status === "ng") || ((x.rule === "R35" || x.rule === "R36") && x.status === "pending"); });
}
function gateNames(nn) { return gateIssues(nn).map(function (x) { return x.rule + (x.status === "pending" ? "（判定待ち）" : ""); }).join("・"); }
function gateNote(nn) {  // 個別承認のカードの警告。NG は「直さないと止まる」、判定待ちだけなら「承認のあとで判定する」
  var is = gateIssues(nn), ng = is.filter(function (x) { return x.status === "ng"; }), pe = is.filter(function (x) { return x.status === "pending"; });
  var s = "";
  if (ng.length) s += "この案には finalize で止まる指摘があります: " + ng.map(function (x) { return x.rule; }).join("・") + "。承認はできますが、直さないと finalize で止まります。";
  if (pe.length) s += (s ? " " : "") + pe.map(function (x) { return x.rule; }).join("・") + " の AI 判定がまだです。承認のあとで判定を記録すれば finalize できます。";
  return s;
}
function syncSlideNote() {  // 並びの変更があるときの注意（帯・一括承認・タブ）
  var c = slidesChanged();
  $("rv-sl-note").hidden = !c;
  $("rv-bulk").disabled = c;
  $("rv-bulk").title = c ? "並びの変更を取り込んでから承認してください" : "案を選んであり、編集がないページを、まとめて承認します";
  $("rv-sl-tabnote").hidden = !c || (curTab || "pick") === "pick";
}
syncs.push(syncSlideNote);
function bulkApprove() {  // 案を選んであり、編集がないページを承認する（承認が人の確認を兼ねる）。承認済みは変えない
  if (slidesChanged()) return;  // 並びの変更中は承認しない（押せなくしてあるうえでの二重の防御）
  var done = [], why = {edits: [], gate: [], nopick: []};
  order.forEach(function (nn) {
    var s = S[nn];
    if (s.status === "approved") return;
    if (!s.pick) why.nopick.push(nn);
    else if (hasEdits(nn)) why.edits.push(nn);
    else if (gateIssues(nn).length) why.gate.push(nn + " " + gateNames(nn));
    else { approveOne(nn); done.push(nn); }
  });
  refresh();
  var parts = [["編集あり（Claude に渡して取り込んでから承認）", why.edits], ["ゲートの NG あり（直してから承認。個別の承認は警告つきで可）", why.gate], ["案が未選択", why.nopick]].filter(function (x) { return x[1].length; }).map(function (x) { return x[0] + " " + x[1].length + " 件（" + x[1].join("・") + "）"; });
  $("rv-bulk-msg").textContent = "承認 " + done.length + " 件" + (parts.length ? "。承認しなかったページ: " + parts.join("、") : "。");
}
function confirmed(nn) { return !!BODY[nn] && S[nn].status === "approved"; }  // 人の確認は承認で済む（本文のページだけ）
var nav = $("nav"), main = $("pages");
// --- 一覧の並べ替え・削除（固定ページには出さない）。画面で変わるのは一覧の行だけで、元データは取り込みまで変わらない ---
var ROWS = {}, dragNn = null;
function live(nn, dir) {  // nn から dir 方向の、削除予定でない隣のページ（なければ null）
  var i = SL.order.indexOf(nn) + dir;
  while (i >= 0 && i < SL.order.length && SL.del[SL.order[i]]) i += dir;
  return i >= 0 && i < SL.order.length ? SL.order[i] : null;
}
function canMove(nn, dir) { var o = live(nn, dir); return !!o && FIXED.indexOf(o) < 0; }
function canDelete(nn) { return SL.order.length - Object.keys(SL.del).length - 1 >= 2; }
function moveSlide(nn, dir) {
  var o = live(nn, dir);
  if (!o || FIXED.indexOf(o) >= 0) return;
  var a = SL.order.slice(), i = a.indexOf(nn), j = a.indexOf(o);
  a[i] = o; a[j] = nn; SL.order = a; refresh();
}
function dropSlide(from, to) {  // from を to の位置へ（固定ページと削除予定のページは対象外）
  if (!from || from === to || FIXED.indexOf(from) >= 0 || FIXED.indexOf(to) >= 0 || SL.del[from]) return;
  var a = SL.order.slice(), ti = a.indexOf(to);
  a.splice(a.indexOf(from), 1); a.splice(ti, 0, from); SL.order = a; refresh();
}
function slideCtl(nn, rowEl) {
  ROWS[nn] = rowEl;
  if (FIXED.indexOf(nn) >= 0) return;
  var handle = h("span", {class: "rv-sl-handle", draggable: "true", title: "ドラッグして並べ替え", text: "⠿"});
  var mk = function (cls, text, title) { return h("button", {class: "rv-sl-btn " + cls, type: "button", text: text, title: title || text}); };
  var up = mk("rv-sl-up", "↑", "1 つ前へ"), down = mk("rv-sl-down", "↓", "1 つ後ろへ"), del = mk("rv-sl-del", "削除"), undo = mk("rv-sl-undo", "取り消し");
  var nw = h("span", {class: "rv-sl-new"}), mark = h("span", {class: "rv-sl-mark", text: "削除予定"});
  var ask = h("div", {class: "rv-sl-ask"}, [h("span", {text: "削除しますか？"}), mk("rv-sl-yes", "削除する"), mk("rv-sl-no", "やめる")]);
  ask.hidden = true;
  rowEl.insertBefore(handle, rowEl.firstChild);
  [nw, mark, up, down, del, undo, ask].forEach(function (x) { rowEl.appendChild(x); });
  up.addEventListener("click", function () { moveSlide(nn, -1); });
  down.addEventListener("click", function () { moveSlide(nn, 1); });
  del.addEventListener("click", function () { ask.hidden = false; del.hidden = true; });
  ask.querySelector(".rv-sl-no").addEventListener("click", function () { ask.hidden = true; del.hidden = false; });
  ask.querySelector(".rv-sl-yes").addEventListener("click", function () {
    ask.hidden = true;
    if (canDelete(nn)) SL.del[nn] = true;  // 確認を複数開いたままでも、残りが 2 枚未満になる削除は通さない
    refresh();
  });
  undo.addEventListener("click", function () { delete SL.del[nn]; refresh(); });
  handle.addEventListener("dragstart", function (e) { dragNn = nn; try { e.dataTransfer.setData("text/plain", nn); e.dataTransfer.effectAllowed = "move"; } catch (x) {} });
  rowEl.addEventListener("dragover", function (e) { if (dragNn && FIXED.indexOf(nn) < 0 && !SL.del[nn]) { e.preventDefault(); rowEl.classList.add("rv-sl-over"); } });
  rowEl.addEventListener("dragleave", function () { rowEl.classList.remove("rv-sl-over"); });
  rowEl.addEventListener("drop", function (e) { e.preventDefault(); rowEl.classList.remove("rv-sl-over"); var f = dragNn; dragNn = null; dropSlide(f, nn); });
  rowEl.addEventListener("dragend", function () { dragNn = null; rowEl.classList.remove("rv-sl-over"); });
  syncs.push(function () {
    var gone = !!SL.del[nn], live1 = SL.order.filter(function (n) { return !SL.del[n]; }), k = live1.indexOf(nn) + 1;
    var np = ("0" + k).slice(-2);
    rowEl.classList.toggle("rv-sl-gone", gone);
    up.hidden = down.hidden = gone; up.disabled = !canMove(nn, -1); down.disabled = !canMove(nn, 1);
    if (!gone && !canDelete(nn)) ask.hidden = true;
    del.hidden = gone || !ask.hidden; del.disabled = !canDelete(nn);
    undo.hidden = !gone; mark.hidden = !gone;
    handle.hidden = gone;
    nw.hidden = gone || np === nn; nw.textContent = np === nn ? "" : "新 " + np;
    if (gone) ask.hidden = true;
  });
}
syncs.push(function () {  // 一覧の並びを SL.order に合わせる（資料全体の行は末尾のまま）
  SL.order.forEach(function (n) { if (ROWS[n]) nav.appendChild(ROWS[n]); });
  var d = $("rv-nav-deck"); if (d) nav.appendChild(d);
});
syncs.push(function () {
  var ok = order.filter(function (n) { return S[n].status === "approved"; }).length, t = $("ptxt");
  $("bar").style.width = (ok / order.length * 100) + "%";
  t.textContent = "";
  t.appendChild(h("b", {text: "承認 " + ok + "/" + order.length}));
  t.appendChild(document.createTextNode("　未承認 " + (order.length - ok)));
});
order.forEach(function (nn) {
  var p = P[nn], title = p.title || "";
  var dot = h("i", {class: "rvdot"}), em = h("em"), nb = h("strong", {class: "rv-attn-badge"});
  var navA = h("a", {href: "#pg-" + nn}, [dot, h("b", {text: nn}), h("span", {text: title}), em, nb]);
  var rowEl = h("div", {class: "rv-sl-row", "data-nn": nn}, [navA]);
  nav.appendChild(rowEl);
  slideCtl(nn, rowEl);
  var bd = h("span", {class: "rvbd"}), ab = h("strong", {class: "rv-attn-badge"}), big = h("div", {class: "rvbig"});
  var thumbs = null;
  if (p.keys.length > 1) {
    thumbs = h("div", {class: "rvthumbs"});
    p.keys.forEach(function (k) {
      var b = h("button", {class: "rvthumb", type: "button", "data-k": k}, [frame(nn, k), h("small", {text: k + "　" + (p.labels[k] || "")}), RV && RV.meta[nn] ? badges(nn, k) : null]);
      b.addEventListener("click", function () { pick(nn, k); });
      thumbs.appendChild(b);
    });
  }
  var hint = h("p", {class: "rv-chat-hint", text: "直したい点は、チャットでスライド番号（S" + nn + "）とあわせて Claude に伝えてください。"});
  var ok = h("button", {class: "rvbtn pri", type: "button", "data-act": "approve", text: "承認"});
  var undo = h("button", {class: "rvlnk", type: "button", "data-act": "undo", text: "承認を取り消す"});
  var note = h("div", {class: "rvnote"});
  var eb = h("button", {class: "rvlnk rv-edit-btn", type: "button", "data-act": "edit", text: "編集"});
  var er = h("button", {class: "rvlnk rv-edit-reset", type: "button", text: "この案の編集を元に戻す"});
  var en = h("div", {class: "rvnote rv-edit-note"});
  eb.addEventListener("click", function () { toggleEdit(nn); });
  er.addEventListener("click", function () { resetEdits(nn); });
  ok.addEventListener("click", function () { approveOne(nn); $("st").textContent = ""; $("rv-bulk-msg").textContent = ""; refresh(); });
  undo.addEventListener("click", function () { S[nn].status = "saved"; $("st").textContent = ""; $("rv-bulk-msg").textContent = ""; refresh(); });
  var apnote = h("div", {class: "rv-apnote", text: "承認すると、数値・機密・決定事項（R32〜R34）を確認したものとします"});
  var sec = h("section", {class: "rvpg", id: "pg-" + nn}, [
    h("h2", {}, [h("span", {text: "スライド " + nn + (title ? "　" + title : "")}), bd, ab]),
    big, thumbs, RV && RV.pages[nn] ? prules(nn) : null,
    h("div", {class: "rvctl"}, [hint, h("div", {class: "rvrow"}, [ok, undo, eb, er]), apnote, en, note])
  ]);
  main.appendChild(sec);
  big.appendChild(frame(nn, shown(nn)));
  syncs.push(function () {
    var i = info(nn), s = S[nn], appr = s.status === "approved";
    dot.className = "rvdot " + i.c; em.textContent = i.t;
    var at = attnOf(nn);  // 注意は、承認の状態の印とは別に出す（承認しても残る。承認は止めない）
    navA.classList.toggle("rv-attn", at.n > 0);
    navA.title = at.text;
    nb.textContent = at.text; ab.textContent = at.text;
    bd.className = "rvbd " + i.c; bd.textContent = i.t;
    if (thumbs) [].forEach.call(thumbs.children, function (b) { b.classList.toggle("on", b.dataset.k === s.pick); });
    ok.disabled = appr || !s.pick || hasEdits(nn);
    ok.textContent = appr ? "承認済み ✓" : "承認";
    undo.hidden = !appr;
    er.hidden = !editing(nn);
    eb.textContent = editing(nn) ? "編集を終える" : "編集";
    note.textContent = (appr ? "このページは承認済みです。" : !s.pick ? "案を選んでください。" : hasEdits(nn) ? "編集を Claude に渡して取り込んでから承認してください。" : "直したい点はチャットで Claude へ。よければ「承認」。") + (s.pick ? gateNote(nn) : "");
  });
});

// ページに属さないルール（資料全体）に注意があるときだけ、一覧の末尾に行を出す。押すとルール一覧（全体の列）へ移る
if (RV) {
  var dc = cnt(RV.deck);
  if (dc.ng + dc.warn) {
    var deckRow = h("a", {href: "#rv-rules", id: "rv-nav-deck", class: "rv-attn", title: "注意 " + (dc.ng + dc.warn)}, [h("i"), h("b"), h("span", {text: "資料全体"}), h("em", {text: "ルール一覧で確認"}), h("strong", {class: "rv-attn-badge", text: "注意 " + (dc.ng + dc.warn)})]);
    deckRow.addEventListener("click", function (e) { e.preventDefault(); goTab("rules"); });
    nav.appendChild(deckRow);
  }
}
function badges(nn, k) {
  var m = RV.meta[nn][k], c = cnt(pageRules(nn, k));
  var t = ["主役 " + m.kind, "強調 " + m.emph, "文字 " + m.chars + "字"];
  if (RV.pages[nn]) t.push("ルール OK " + c.ok + "／注意 " + (c.ng + c.warn));
  return h("div", {class: "rv-badges"}, t.map(function (x) { return h("span", {text: x}); }));
}
// 紐づく成功条件（設計図の K1…。設計図にない番号は番号だけ）と、図だけで伝わること。本文のページだけ
function goalEl(nn) {
  var r = RV.vertical.rows.filter(function (x) { return x.nn === nn; })[0];
  if (!r) return null;
  var ks = r.ks.map(function (k) {
    var c = RV.vertical.criteria.filter(function (x) { return x.id === k; })[0];
    return c ? c.id + (c.tag ? " [" + c.tag + "]" : "") + " " + c.text : k;
  });
  return h("div", {class: "rv-goal"}, [
    h("div", {}, [h("b", {text: "紐づく成功条件　"}), document.createTextNode(ks.length ? ks.join(" / ") : "（なし）")]),
    h("div", {}, [h("b", {text: "図だけで伝わること　"}), document.createTextNode(r.fig || "（なし）")])
  ]);
}
// 各ページの「このページのルール」: 選んでいる案の検査結果と、チャットに貼る依頼文をコピーするボタン
function prules(nn) {
  var sum = h("summary"), body = h("tbody"), key = null;
  var el = h("details", {class: "rv-prules"}, [sum, goalEl(nn), h("div", {class: "rv-scroll"}, [h("table", {class: "rv-t"}, [
    h("thead", {}, [h("tr", {}, [h("th", {text: "ルール"}), h("th", {text: "判定者"}), h("th", {text: "対象"}), h("th", {text: "結果"}), h("th", {text: "内容"}), h("th")])]), body])])]);
  syncs.push(function () {
    var k = shown(nn);
    if (key === k) return;
    key = k;
    var list = pageRules(nn, k), c = cnt(list), attn = c.ng + c.warn > 0, quiet = [];
    sum.textContent = "このページのルール" + (c.ng + c.warn ? "（" + ngwarn(c) + "）" : "") + (c.pending ? "　AI 判定待ち " + c.pending + " 件" : "");
    el.open = attn;  // 注意があるページは、最初から開く
    body.textContent = "";
    list.forEach(function (x) {
      var r = RVR[x.rule], btn = null;
      if (x.status === "ng" || x.status === "warn") {
        btn = h("button", {class: "rvbtn", type: "button", text: "依頼文をコピー"});
        btn.addEventListener("click", async function () {  // 選択・承認は変えない。コピーできないときは、選んでコピーできる欄に出す
          var t = "S" + nn + " の " + x.rule + "（" + r.name + "）: " + (x.message || "要確認").replace(/^S\\d{2}: /, "") + "。直してください";
          var old = btn.parentNode.querySelector("input.rv-copy-text");
          if (old) old.remove();
          try {
            await navigator.clipboard.writeText(t);
            btn.textContent = "コピーしました";
            setTimeout(function () { btn.textContent = "依頼文をコピー"; }, 2000);
          } catch (e) {
            var box = h("input", {class: "rv-copy-text", type: "text", readonly: "", value: t, "aria-label": "依頼文（選んでコピーしてチャットに貼り付けてください）"});
            btn.parentNode.appendChild(box);
            box.focus(); box.select();
          }
        });
      }
      var hot = x.status === "ng" || x.status === "warn";
      var tr = h("tr", {"data-rule": x.rule, class: hot ? "rv-attn-row" : attn ? "rv-quiet" : ""}, [h("td", {text: x.rule + " " + r.name}), h("td", {text: x.by || r.kind}), h("td", {text: x.scope}), h("td", {}, [stMark(x.status)]), h("td", {text: (x.by === "AI" && x.status !== "pending" ? "AI 判定: " : "") + x.message}), h("td", {}, [btn])]);
      if (attn && !hot) { tr.hidden = true; quiet.push(tr); }  // 注意のあるページは、注意の行だけを見せる
      body.appendChild(tr);
    });
    if (quiet.length) {
      var more = h("button", {class: "rvlnk rv-quiet-toggle", type: "button"}), shown_ = false;
      var paint_ = function () { quiet.forEach(function (t) { t.hidden = !shown_; }); more.textContent = shown_ ? "注意のないルールを閉じる" : "注意のないルール " + quiet.length + " 件を表示"; };
      more.addEventListener("click", function () { shown_ = !shown_; paint_(); });
      paint_();
      body.appendChild(h("tr", {}, [h("td", {colspan: "6"}, [more])]));
    }
  });
  return el;
}
var tabs = {pick: $("rv-pick"), rules: $("rv-rules"), vert: $("rv-vert"), reading: $("rv-reading")};
var curTab = "pick";
function goTab(name) {
  curTab = name;
  syncSlideNote();
  for (var t in tabs) { tabs[t].hidden = t !== name; $("rv-tab-" + t).setAttribute("aria-selected", String(t === name)); }
  $("rv-intro").hidden = name !== "pick";
  $("rv-color-panel").hidden = name !== "pick";
  $("rv-out").hidden = name !== "pick";
  if (name === "rules") renderRules();
  if (name === "vert") renderVert();
  if (name === "reading") renderReading();
}
function cellOf(rid, nn) {  // ルールのセル: [status, message]。nn が null なら「全体」
  var ids = RV.vertical.rows.map(function (r) { return r.nn; }).filter(function (n) { return P[n]; });
  if (RVR[rid].kind === "人") {  // そのページの確認の状態は、承認から決まる。全体は、全ページが確認済みか
    if (nn !== null) return confirmed(nn) ? ["done", "確認済み（承認で確認済みになりました）"] : ["undone", "未確認（承認すると確認済みになります）"];
    var n = ids.filter(function (m) { return confirmed(m); }).length;
    return n === ids.length && n ? ["done", "全ページ確認済み"] : ["undone", "確認済み " + n + "/" + ids.length + " ページ"];
  }
  var src = nn === null ? RV.deck : pageRules(nn, shown(nn));
  if (nn === null && RV.measured && (rid === "R20" || rid === "R23" || rid === "R26")) {  // 測った結果は、選んでいる案で集める
    src = []; ids.forEach(function (m) { src = src.concat(pageRules(m, shown(m))); });
  }
  var list = src.filter(function (x) { return x.rule === rid; });
  if (!list.length) return ["none", "検査なし"];
  if (list.every(function (x) { return x.status === "build"; })) return ["build", list[0].message];
  var ai = RVR[rid].kind === "AI", pend = list.every(function (x) { return x.status === "pending"; });
  var st = list.some(function (x) { return x.status === "ng"; }) ? "ng" : list.some(function (x) { return x.status === "warn"; }) ? "warn" : pend ? "pending" : "ok";
  var msg = list.map(function (x) { return x.message; }).filter(Boolean).join(" / ");
  return [st, (ai && !pend ? "AI 判定: " : "") + (msg || "問題なし")];
}
function renderRules() {
  var box = $("rv-rules"), pages = RV.vertical.rows.map(function (r) { return r.nn; }).filter(function (n) { return P[n]; });
  box.textContent = "";
  var all = RV.deck.slice();
  pages.forEach(function (n) { all = all.concat(pageRules(n, shown(n))); });
  var c = cnt(all);
  var detail = h("div", {class: "rv-detail", id: "rv-detail"}, [h("p", {text: "ルールの行をクリックすると、説明が出ます。セルをクリックすると、そのページへ移ります。"})]);
  var legend = h("div", {class: "rv-legend", id: "rv-legend"}, [
    h("div", {}, [h("b", {text: "凡例　"}), document.createTextNode("OK＝指摘なし　NG＝必須の自動検査の指摘　注意＝推奨・要確認の指摘　確認済み／未確認＝人が確認する項目（承認すると確認済みになります）　build時＝PPTX を作るとき（build）に自動検査　・＝そのページ・案には当たらない")]),
    h("div", {}, [document.createTextNode("AI＝Claude が採点表で判定（誤りうる）　AI判定待ち＝Claude がまだ判定していない（記録がない。案を直して判定を消したときも、この表示になる。判定は rule-review-import で記録する）")]),
    h("div", {}, [h("b", {text: "いまの指摘　"}), document.createTextNode("NG " + c.ng + " 件／注意 " + c.warn + " 件／AI 判定待ち " + c.pending + " 件（案は、各ページで選んでいる案。選んでいなければ先頭の案。AI 判定待ちは NG・注意に数えない）")])
  ]);
  var head = h("tr", {}, [h("th", {text: "ルール"})]);
  pages.forEach(function (n) { head.appendChild(h("th", {text: "S" + n})); });
  head.appendChild(h("th", {text: "全体"}));
  var body = h("tbody"), on = null;
  RV.rules.slice().sort(function (a, b) { return a.id < b.id ? -1 : a.id > b.id ? 1 : 0; }).forEach(function (r) {
    var tr = h("tr", {class: "rv-r", "data-rule": r.id}, [h("th", {}, [document.createTextNode(r.id + " " + r.name), h("span", {class: "rv-lv", text: r.level})])]);
    pages.concat([null]).forEach(function (n) {
      var v = cellOf(r.id, n), td = h("td", {class: "rv-c", "data-pg": n === null ? "all" : n, title: r.id + ": " + v[1]}, [stMark(v[0])]);
      if (n !== null) td.addEventListener("click", function (e) { e.stopPropagation(); goPage(n); });
      tr.appendChild(td);
    });
    tr.addEventListener("click", function () {
      if (on) on.classList.remove("rv-on");
      on = tr; tr.classList.add("rv-on");
      detail.textContent = "";
      detail.appendChild(h("p", {}, [h("b", {text: r.id + " " + r.name})]));
      detail.appendChild(h("p", {text: r.description}));
      if (r.rubric) detail.appendChild(h("p", {class: "rv-rubric", text: "採点表（AI が判定する基準）\\n" + r.rubric}));
      if (r.question) detail.appendChild(h("p", {text: "質問（人が確認する）: " + r.question}));
      detail.appendChild(h("p", {class: "rvnote", text: "区分: " + r.level + "　検査の種類: " + r.kind + "　場所: " + r.where}));
    });
    body.appendChild(tr);
  });
  [legend, detail, h("div", {class: "rv-scroll"}, [h("table", {class: "rv-t"}, [h("thead", {}, [head]), body])])].forEach(function (x) { box.appendChild(x); });
}
// 図読み: 本文と注釈を隠して、題・ヘッドメッセージと図だけを並べる。選んでいる案を見せる（承認できるかを確かめる）
function renderReading() {
  var box = $("rv-reading");
  [].forEach.call(box.querySelectorAll(".rvf"), function (f) { ro.unobserve(f); });  // 前の描画の枠を、監視と枠の一覧から外す（往復で積み上げない）
  box.textContent = "";
  FRAMES = FRAMES.filter(function (f) { return f[0].host.isConnected; });
  SHADOWS = SHADOWS.filter(function (sh) { return sh.host.isConnected; });
  box.appendChild(h("p", {class: "rvnote", text: "本文と注釈を隠して、題・ヘッドメッセージと図だけを並べます。ここだけを読んで、承認できるかを確かめてください（選んでいる案を見せます）。"}));
  RV.vertical.rows.forEach(function (r) {
    var nn = r.nn;
    if (!P[nn]) return;
    var k = S[nn].pick, m = k && RV.meta[nn] ? RV.meta[nn][k] : null;
    var head = h("a", {href: "#pg-" + nn, class: "rv-read-head"}, [h("b", {text: "S" + nn + "　" + r.title}), h("span", {text: r.head})]);
    head.addEventListener("click", function (e) { e.preventDefault(); goPage(nn); });
    var card = h("section", {class: "rv-read-card", "data-nn": nn}, [head]);
    if (!k) card.appendChild(h("p", {class: "rvnote", text: "案が未選択です"}));
    else if (m && m.visual === false) card.appendChild(h("p", {class: "rvnote rv-read-none", text: "図なし（この案には、主役の図表がありません）"}));
    else card.appendChild(h("div", {class: "rv-reading"}, [frame(nn, k)]));
    card.appendChild(goalEl(nn));
    box.appendChild(card);
  });
  flush();
}
window.__rvFrameCount = function () { return [FRAMES.length, SHADOWS.length]; };  // 検査用: 枠の一覧の長さ
function renderVert() {
  var box = $("rv-vert"), body = h("tbody");
  box.textContent = "";
  RV.vertical.rows.forEach(function (r) {
    var c = cnt(P[r.nn] ? pageRules(r.nn, shown(r.nn)) : []);
    var tr = h("tr", {class: "rv-r"}, [h("td", {text: "S" + r.nn}), h("td", {text: r.title}), h("td", {text: r.conn}), h("td", {text: r.head}), h("td", {text: r.issue}), h("td", {text: ngwarn(c) || "指摘なし"}), h("td", {text: P[r.nn] && HUM.length ? "確認済み " + (confirmed(r.nn) ? HUM.length : 0) + "/" + HUM.length : "・"})]);
    if (P[r.nn]) tr.addEventListener("click", function () { goPage(r.nn); });
    body.appendChild(tr);
  });
  var cols = ["ページ", "題", "直前からの接続語", "ヘッドメッセージ", "論点", "指摘", "人の確認"];
  box.appendChild(h("p", {class: "rvnote", text: "ヘッドだけを上から読んで、結論と根拠が「なぜ」「だから」でつながるかを確かめます。行をクリックすると、そのページへ移ります。"}));
  box.appendChild(h("div", {class: "rv-scroll"}, [h("table", {class: "rv-t"}, [h("thead", {}, [h("tr", {}, cols.map(function (x) { return h("th", {text: x}); }))]), body])]));
  box.appendChild(h("div", {class: "rv-vert-closing"}, [h("b", {text: "裏表紙の要点　"}), document.createTextNode(RV.vertical.closing || "（なし）")]));
}
if (RV) {
  $("rv").classList.add("rvhas");
  $("rv-tabs").hidden = false;
  [].forEach.call(document.querySelectorAll(".rv-tab"), function (b) { b.addEventListener("click", function () { goTab(b.dataset.tab); }); });
  goTab("pick");
}
flush();  // 枠をすべて文書に入れてから、中身を入れてグラフを描く
// --- 配色セット: 選ぶとページの CSS 変数を差し替えて、全ページの案の色を変える。選んだ色は「Claude に渡す」の color で渡す ---
var CD = JSON.parse(document.getElementById("rv-color").textContent);
var CKEY = KEY + ":color", COLOR = CD.current, CBTNS = [], DEPTH = CD.current.depth;
function sameColor(a, b) { return a.accent.toUpperCase() === b.accent.toUpperCase() && a.emphasis.toUpperCase() === b.emphasis.toUpperCase(); }
function varsOf(c) { return (c.depths && c.depths[String(DEPTH)]) || c.vars; }
function applyColor(c) {
  var v = varsOf(c);
  Object.keys(v).forEach(function (k) { document.documentElement.style.setProperty("--" + k, v[k]); });
  SHADOWS.forEach(function (sh) {
    sh.querySelectorAll(".pp-chart").forEach(drawChart);
    if (window.__arrows) window.__arrows(sh);
  });
}
function colorList() {
  var l = CD.sets.slice();
  if (!CD.current.name) l.unshift({name: "今の色", note: "設計図・テンプレートの色", accent: CD.current.accent, emphasis: CD.current.emphasis, vars: CD.current.vars, depths: CD.current.depths});
  return l;
}
function paintColorButtons() { CBTNS.forEach(function (b) { b[0].setAttribute("aria-pressed", String(sameColor(b[1], COLOR))); }); }
function chooseColor(c) {
  COLOR = c;
  applyColor(c);
  paintColorButtons();
  saveColor();
}
function saveColor() {
  try { localStorage.setItem(CKEY, JSON.stringify({accent: COLOR.accent, emphasis: COLOR.emphasis, depth: DEPTH})); } catch (e) {}
}
(function () {
  var box = $("rv-color-panel"), row = h("div", {class: "rv-color-row", role: "group", "aria-label": "配色セット"});
  box.appendChild(h("span", {class: "rv-color-label", text: "配色", title: "選ぶと、全ページの案の色が変わります。「Claude に渡す」で、設計図の色に反映します"}));
  colorList().forEach(function (c) {
    var a = h("span", {class: "rv-chip"}), e = h("span", {class: "rv-chip"});
    a.style.background = c.accent; e.style.background = c.emphasis;
    var b = h("button", {class: "rv-cs", type: "button", "data-set": c.name, title: c.note || ""}, [a, e, h("span", {text: c.name})]);
    b.addEventListener("click", function () { chooseColor(c); });
    CBTNS.push([b, c]);
    row.appendChild(b);
  });
  box.appendChild(row);
  var dm = CD.depth, dv = h("span", {class: "rv-depth-val"});
  var dr = h("input", {type: "range", id: "rv-depth", min: String(dm.min), max: String(dm.max), step: "1", "aria-label": "パネルの濃さ"});
  var dl = h("label", {class: "rv-depth", title: "ヘッドメッセージの帯・パネルの地の濃さ。右ほど濃くなります。濃くすると、基調色が自動で暗くなる色があります"}, [h("span", {class: "rv-color-label", text: "パネルの濃さ"}), dr, dv]);
  function paintDepth() { dr.value = String(DEPTH); dv.textContent = String(DEPTH) + (DEPTH === dm.default ? "（標準）" : ""); }
  dr.addEventListener("input", function () { DEPTH = Number(dr.value); paintDepth(); applyColor(COLOR); saveColor(); });
  box.appendChild(dl);
  try {
    var sc = JSON.parse(localStorage.getItem(CKEY) || "null");
    var hit = sc && colorList().filter(function (c) { return sameColor(c, sc); })[0];
    if (hit) COLOR = hit;
    if (sc && Number.isInteger(sc.depth) && sc.depth >= dm.min && sc.depth <= dm.max) DEPTH = sc.depth;
  } catch (e) {}
  paintDepth();
  paintColorButtons();
})();
if (!sameColor(COLOR, CD.current) || DEPTH !== CD.current.depth) applyColor(COLOR);  // 前回選んだ色（グラフは flush のあとに描き直す）
refresh();
function pick(nn, k) {
  var s = S[nn];
  if (s.pick === k) return;
  s.pick = k;
  touch(nn);
  setBig(nn);
  refresh();
}
// 「Claude に渡す」: 選択・承認を JSON にして、クリップボードへ。使えないときは欄に出して手でコピーしてもらう
// 貼り付けの途中で内容が変わっていないかを、取り込みが確かめる検査値（choices.checksum と同じ計算: UTF-8 の FNV-1a）
function fnv(str) {
  var b = new TextEncoder().encode(str), h = 0x811c9dc5;
  for (var i = 0; i < b.length; i++) { h ^= b[i]; h = Math.imul(h, 0x01000193) >>> 0; }
  return ("0000000" + h.toString(16)).slice(-8);
}
function payload() {
  var pages = {};
  order.forEach(function (nn) {
    var s = S[nn];
    if (SL.del[nn]) return;  // 削除するページは、編集も渡さない
    if (s.pick || s.status || INIT[nn]) {
      pages[nn] = {pick: s.pick, status: s.status || "saved"};
      if (s.status === "approved" && s.fr) pages[nn].fr = s.fr;  // 承認したときに見ていた断片の指紋（承認のページだけ）
    }
    if (Object.keys(s.edits).length) {  // 編集のあるページだけ（なければ従来の形）。編集は承認を外す
      pages[nn] = pages[nn] || {pick: s.pick, status: "saved"};
      pages[nn].status = "saved";
      delete pages[nn].fr;
      pages[nn].edits = s.edits;
    }
  });
  var out = {"pptx-maker-review": 1, base: STAMP, check: fnv(JSON.stringify(pages)), pages: pages};
  if (slidesChanged()) {  // 並べ替え・削除があるときだけ。検査値は pages と slides の両方が対象（choices.checksum と同じ）
    out.slides = slidesOps();
    out.check = fnv(JSON.stringify({pages: pages, slides: out.slides}));
  }
  if (!sameColor(COLOR, CD.current) || DEPTH !== CD.current.depth) {  // 設計図の色・濃さと違うときだけ
    out.color = {name: COLOR.name, accent: COLOR.accent, emphasis: COLOR.emphasis};
    if (DEPTH !== CD.current.depth) out.color.depth = DEPTH;
  }
  if (OUT.value.trim() !== OUT.base) out.outdir = OUT.value.trim();  // 今の保存先と違うときだけ
  return JSON.stringify(out);
}
// --- 保存先（PPTX と元データを置くフォルダ）。変えたときだけ「Claude に渡す」の JSON の outdir になる ---
// 最終の検査は取り込み側（choices-import）。ここでは、入力の形（空・UNC・相対パス）だけをその場で教える
var OUT = {base: OUTDIR, value: OUTDIR, key: "pptx-maker-outdir:" + STAMP}, BS = String.fromCharCode(92);
var outIn = $("rv-out-input"), outErr = $("rv-out-err");
try { var ov0 = localStorage.getItem(OUT.key); if (typeof ov0 === "string" && ov0) OUT.value = ov0; } catch (e) {}
function outProblem(v) {
  v = v.trim();
  if (!v) return "保存先が空です";
  if (v.slice(0, 2) === BS + BS || v.slice(0, 2) === "//") return "UNC（ネットワーク共有）は使えません。ローカルのドライブのフォルダを指定してください";
  if (!(/^[A-Za-z]:/.test(v) && (v.charAt(2) === BS || v.charAt(2) === "/"))) return "保存先は、ドライブ文字から始まる絶対パスで指定してください";
  return "";
}
function showOut() { var m = outProblem(outIn.value); outErr.textContent = m; return m; }
function setOut(v) {
  outIn.value = v; OUT.value = v;
  try { localStorage.setItem(OUT.key, v); } catch (e) {}
  showOut();
}
outIn.value = OUT.value; showOut();
outIn.addEventListener("input", function () { setOut(outIn.value); });
window.__rvSetSlides = function (o, d) {  // テスト用: 並びと削除を直接設定する
  SL.order = o.slice(); SL.del = {}; d.forEach(function (n) { SL.del[n] = true; }); refresh();
};
window.__setOutdir = function (v) { setOut(String(v)); };  // Claude が、フォルダ選択ダイアログで選ばれたパスを入れる
$("rv-out-pick").addEventListener("click", function () {
  if (!window.__claudeDriven) { outErr.textContent = "「フォルダを選ぶ」は、Claude が開いたページでだけ使えます。パスを入力してください"; return; }
  outErr.textContent = "";
  window.__pickdir = Date.now();  // Claude が待ちの関数で受け取り、ダイアログを開く
  $("st").textContent = "Claude がフォルダ選択ダイアログを開きます。選ぶと、保存先の欄に入ります。";
});
$("rv-bulk").addEventListener("click", bulkApprove);
$("share").addEventListener("click", async function () {
  var bad = showOut();
  if (bad) { $("st").textContent = "保存先を直してください: " + bad; outIn.focus(); return; }  // 黙って捨てない
  var t = payload(), box = $("out"), st = $("st");
  box.value = t;
  window.__handoff = t;  // Claude が Playwright で読む渡し先（コピーの成否に依存させない）
  try {
    await navigator.clipboard.writeText(t);
    box.hidden = true;
    st.textContent = "コピーしました。Claude が受け取れないときだけ、チャットに貼り付けてください。";
  } catch (e) {
    box.hidden = false;
    box.focus(); box.select();
    st.textContent = "自動でコピーできませんでした。Claude が受け取れないときは、下の欄を全選択してコピーし、チャットに貼り付けてください。";
  }
});
})();
</script>
"""


def _asset(work: Path, name: str) -> str:
    f = work / name
    if not f.exists():
        raise ValueError(f"{f} がありません（init で作業フォルダを作り直してください）")
    return paths.read_text(f)


def _data_uri(work: Path, ref: str, cache: dict[str, str]) -> str:
    """作業フォルダ内の画像を data URI にする。問題があれば ValueError（メッセージは理由だけ）。"""
    if ref in cache:
        return cache[ref]
    f = (work / ref).resolve()
    if not f.is_relative_to(work.resolve()):
        raise ValueError("作業フォルダの外です")
    mime = _MIME.get(f.suffix.lower())
    if mime is None:
        raise ValueError("対応していない拡張子です（PNG・JPEG・GIF・WebP・SVG のみ）")
    if not f.is_file():
        raise ValueError("ファイルがありません")
    cache[ref] = f"data:{mime};base64,{base64.b64encode(f.read_bytes()).decode('ascii')}"
    return cache[ref]


def _embed_images(work: Path, nn: str, key: str, frag: str, cache: dict[str, str], errors: list[str]) -> str:
    """断片の相対パスの画像を data URI に置き換える。data:・#id はそのまま（外部 URL・file: は collect が先に止める）。"""

    def attr(m: re.Match, tag: str) -> str:
        name, eq, q, ref = m.groups()
        is_img = tag.lower() == "img"
        if (name.lower() == "src") != is_img or re.match(r"data:|#", ref, re.IGNORECASE):
            return m.group(0)
        try:
            return f"{name}{eq}{q}{_data_uri(work, ref, cache)}{q}"
        except ValueError as e:
            errors.append(f"スライド {nn} の案 {key}: {ref}（{e}）")
            return m.group(0)

    return _IMG_TAG.sub(lambda t: _IMG_ATTR.sub(lambda m: attr(m, t.group(1)), t.group(0)), frag)


def _label(frag: str) -> str:
    """断片の data-variant（案の特徴。旧形式の「…｜案の特徴」も受ける）から、案の特徴の部分を返す。"""
    m = _VARIANT.search(frag)
    return htmllib.unescape(m.group(1)).split("｜", 1)[-1] if m else ""


_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class _TitleText(HTMLParser):
    """最初の data-role="title"・data-ph="title" の要素の文字を集める。"""

    def __init__(self) -> None:
        super().__init__()
        self.depth = 0  # 題の要素の中の深さ（0 は外）
        self.done = False
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if self.done or tag in _VOID:
            return
        if self.depth:
            self.depth += 1
        elif ("data-role", "title") in attrs or ("data-ph", "title") in attrs:
            self.depth = 1

    def handle_startendtag(self, tag: str, attrs: list) -> None:
        pass  # <br/> などは深さを変えない

    def handle_endtag(self, tag: str) -> None:
        if self.depth and tag not in _VOID:
            self.depth -= 1
            self.done = self.depth == 0

    def handle_data(self, data: str) -> None:
        if self.depth:
            self.parts.append(data)


def _title(frags: dict[str, str]) -> str:
    """案の断片から、ページの題（空白を詰め、TITLE_CHARS 字まで）を返す。なければ空文字。"""
    for frag in frags.values():
        p = _TitleText()
        p.feed(frag)
        text = " ".join("".join(p.parts).split())
        if text:
            return text if len(text) <= TITLE_CHARS else text[: TITLE_CHARS - 1] + "…"
    return ""


def _script_safe(js: str) -> str:
    """<script> の中で終わりを見失わせない（</ と、<!--<script の組み合わせ）。どちらも JSON の文字列の中だけに現れる。"""
    return js.replace("</", "<\\/").replace("<!--", "\\u003c!--")


def _rules_blob(work: Path, cands: dict[str, dict[str, str]], measure: bool, notes: list[str]) -> str:
    """ルール一覧・縦読み・案のバッジのデータ（JSON）。script.md がない・読めないときは null（ページはルール表示を出さない）。
    script.md があるのに出せないとき（ルール設定の破損など）は、理由を notes に足す。"""
    try:
        data = consulting.evaluate(work, measure=measure)
        data["vertical"] = consulting.vertical_reading(work)
    except (ValueError, OSError) as e:
        if (work / "script.md").is_file():
            notes.append(f"ルール表示を出せません: {e}")
        return "null"
    if data.get("measure_error"):
        notes.append(f"R20・R23・R26 を測れませんでした（build のまま出します）: {data['measure_error']}")
    data["meta"] = {nn: {k: candidates.variant_meta(frag) for k, frag in c.items()} for nn, c in cands.items()}
    return _script_safe(json.dumps(data, ensure_ascii=False))


def _embedded_state(work: Path, cands: dict[str, dict[str, str]]) -> dict[str, dict]:
    """ページに埋め込む選択結果。承認した断片の指紋が今の断片と合わない承認済み（旧形式を含む）は、saved にして出す
    （利用者が見ていない断片が、承認のまま「Claude に渡す」で通るのを防ぐ。ディスクの choices/ は変えない）。"""
    state = choices.read_state(work)
    for nn, s in state.items():
        html = cands.get(nn, {}).get(s["pick"]) if isinstance(s["pick"], str) else None
        if s["status"] == "approved" and (html is None or choices.frag_of(work, nn) != choices.fragment_hash(html)):
            state[nn] = {**s, "status": "saved"}
    return state


def _current_outdir(work: Path) -> str:
    """今の保存先。template.json の out_dir（案の選択ページで指定したもの）。なければ、今までの出力先（元データの 2 つ上）。"""
    try:
        out_dir = paths.read_cfg(work).get("out_dir")
    except (OSError, ValueError):
        out_dir = None
    return str(out_dir or paths.deck_dir(Path(work).resolve()))


def build(work: Path, measure: bool = True, notes: list[str] | None = None) -> Path:
    """`<work>/review.html` を書いて、そのパスを返す。案・派生ファイルが足りなければ ValueError。
    measure=True なら、案を測って R20・R23・R26 の結果を載せる（測れなければ build のままにして、理由を notes に足す）。"""
    notes = [] if notes is None else notes
    work = Path(work)
    cands = candidates.collect(work)
    cache: dict[str, str] = {}
    errors: list[str] = []
    embedded = [
        [
            nn,
            {k: _embed_images(work, nn, k, frag, cache, errors) for k, frag in c.items()},
            {k: _label(frag) for k, frag in c.items()},
            _title(c),
        ]
        for nn, c in sorted(cands.items())
    ]
    if errors:
        raise ValueError("画像を埋め込めません:\n" + "\n".join(errors))
    data = _script_safe(json.dumps(embedded, ensure_ascii=False))
    theme = _asset(work, "theme.css")
    subs = {
        "THEME": theme,
        "DATA": data,
        "RULES": _rules_blob(work, cands, measure, notes),
        "COLORS": _script_safe(json.dumps(color_sets.review_data(work), ensure_ascii=False)),
        "CHART": _asset(work, "chart-preview.js").replace("</script", "<\\/script"),
        # shadow root の CSS。テーマ（.slide[data-layout=…] の規則）・base.css・:host の書体
        "BASE": json.dumps(f"{theme}\n{_asset(work, 'base.css')}\n{_HOST_CSS}", ensure_ascii=False).replace(
            "</", "<\\/"
        ),
        "STATE": _script_safe(json.dumps(_embedded_state(work, cands), ensure_ascii=False)),
        "FR": _script_safe(
            json.dumps(
                {nn: {k: choices.fragment_hash(frag) for k, frag in c.items()} for nn, c in cands.items()},
                ensure_ascii=False,
            )
        ),
        "STAMP": choices.stamp(work),
        "OUTDIR": _script_safe(json.dumps(_current_outdir(work), ensure_ascii=False)),
        "FIXED": _script_safe(json.dumps(reslide.fixed_pages(work))),
    }
    # 1 回で置き換える（断片や CSS の中の __BASE__ などを、もう一度置き換えない）
    html = "<!doctype html>\n" + paths.CSP_REVIEW + _PLACEHOLDER.sub(lambda m: subs[m.group(1)], _PAGE)
    size = len(html.encode("utf-8"))
    if size > MAX_PAGE_BYTES:
        images = sum(len(u) for u in _DATA_URI.findall(html))  # 同じ画像も、ページに入った回数だけ数える
        raise ValueError(
            f"案を選ぶページが大きすぎます（{size / 1048576:.1f} MiB。上限 {MAX_PAGE_BYTES / 1048576:.0f} MiB）。"
            f"うち画像が {images / 1048576:.1f} MiB です。画像を小さくしてください"
        )
    out = work / "review.html"
    out.write_text(html, encoding="utf-8", newline="\n")
    return out
