// 화면(설계 5절, 1단계). 색·단추·칩·걸음은 메스메트리 앱(`core/창_꾸밈.py`)의 값이다. 고칠 때는 거기부터 본다.
// 사람이 넣은 글(파일 이름·확인할 곳)은 textContent 로만 넣는다. 툴팁과 쓰는 법 문단을 두지 않는다.
// 받침 화면은 아이패드 사파리(세로 744~1024, 가로 1133~1366)와 폰 너비.

import { COPY, EXPLAIN, HERO, LOGO, PRINT } from "./art.js";

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const BRAND = `<span class="brand"><img src="${LOGO}" alt="" width="28" height="28">Mathmetry</span>`;

export function page({ mode, nonce, sender, source }) {
  const link = /^https:\/\//.test(source)
    ? `<footer><a href="${esc(source)}" target="_blank" rel="noopener noreferrer">소스 받기 (AGPL-3.0)</a></footer>` : "";
  const body = mode === "first"
    ? `<div class="hello"><main id="main"></main><div class="art" aria-hidden="true"><img class="print" src="${PRINT}" alt=""><img class="hand" src="${HERO}" alt=""></div></div>`
    : `<div class="wrap" id="wrap"><main id="main"></main><aside id="side" hidden></aside></div>`;
  const ways = mode === "first" ? "" : `<template id="arts"><span class="pic"><img src="${COPY}" alt=""></span><span class="pic"><img src="${EXPLAIN}" alt=""><i>더함</i><i>더함</i></span></template>`;
  return `<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="format-detection" content="telephone=no,date=no,address=no,email=no">
<meta name="theme-color" content="#ffffff">
<title>손풀이 노트</title>
<link rel="icon" href="${LOGO}">
<style nonce="${nonce}">${CSS}</style>
</head>
<body data-mode="${mode}" data-sender="${esc(sender)}">
<header>${BRAND}<ol id="steps" hidden></ol><span class="chip info" id="left" hidden></span></header>
${body}
${link}
<div id="toast" role="status" aria-live="polite"></div>
<dialog id="ask"><p id="ask-text"></p><div class="pair"><button id="ask-no" type="button">그대로 두기</button><button id="ask-yes" type="button" class="danger">지우기</button></div></dialog>
${ways}
<script nonce="${nonce}">${JS}</script>
</body>
</html>`;
}

const BASE = `
:root {
  color-scheme: light;
  --main: #3b5bdb; --main-deep: #3249c2; --main-soft: #eef2ff; --main-line: #c7d2fe;
  --ink: #101828; --ink2: #344054; --dim: #5d6679; --faint: #98a2b3;
  --desk: #f5f6f8; --sheet: #ffffff; --line: #e4e7ec; --line2: #d0d5dd; --gray: #f2f4f7;
  --ok: #067647; --ok-soft: #ecfdf3; --ok-line: #abefc6;
  --warn: #b54708; --warn-soft: #fffaeb; --warn-line: #fedf89;
  --bad: #c8281c; --bad-soft: #fef3f2; --bad-line: #fecdca;
}
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body {
  margin: 0; min-height: 100vh; min-height: 100dvh; display: flex; flex-direction: column;
  background: var(--desk); color: var(--ink);
  font: 16px/1.5 -apple-system, "Apple SD Gothic Neo", "Malgun Gothic", system-ui, sans-serif;
  word-break: keep-all; overflow-wrap: anywhere;
}
header {
  flex: none; display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 16px; min-height: 60px;
  padding: env(safe-area-inset-top) max(20px, env(safe-area-inset-right)) 0 max(20px, env(safe-area-inset-left));
  background: var(--sheet); border-bottom: 1px solid var(--line);
}
.brand { display: flex; align-items: center; gap: 10px; font-size: 18px; font-weight: 700; }
.brand img { display: block; }
h1 { font-size: 24px; line-height: 1.35; font-weight: 700; margin: 0; letter-spacing: -.01em; text-wrap: balance; }
p { margin: 0; }
.card { background: var(--sheet); border: 1px solid var(--line); border-radius: 12px; }
.plain { width: 100%; max-width: 480px; margin: clamp(24px, 12vh, 120px) auto; padding: 32px; text-align: center; }
.plain .mark { margin: 0 auto 16px; }
.plain button { margin-top: 20px; }
.mark { flex: none; display: grid; place-items: center; width: 44px; height: 44px; border-radius: 50%; background: var(--gray); color: var(--dim); }
.mark svg { width: 24px; height: 24px; }
svg { display: block; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
`;

const CSS = BASE + `
[hidden] { display: none !important; }
main, aside { min-width: 0; }
h2 { font-size: 16px; line-height: 24px; margin: 0 0 8px; font-weight: 700; }
.sub { color: var(--dim); margin-top: 4px; text-wrap: balance; }

.two .plain { max-width: none; margin: 0; }
#steps { grid-column: 2; display: flex; align-items: center; margin: 0; padding: 0; list-style: none; font-size: 15px; color: var(--dim); }
#steps li { display: flex; align-items: center; gap: 8px; white-space: nowrap; }
#steps li + li::before { content: ""; width: 32px; height: 2px; margin: 0 4px 0 12px; background: var(--line2); }
#steps b { display: grid; place-items: center; width: 24px; height: 24px; border: 1.5px solid var(--line2); border-radius: 50%; font-size: 13px; line-height: 1; background: var(--sheet); }
#steps .past { color: var(--ink2); }
#steps .past b, #steps .now b { background: var(--main); border-color: var(--main); color: #fff; }
#steps .past + li::before { background: var(--main); }
#steps .now { color: var(--ink); font-weight: 700; }
#steps .now b { box-shadow: 0 0 0 4px var(--main-soft); }
#steps svg { width: 14px; height: 14px; stroke-width: 3; }
.chip { display: inline-flex; align-items: center; min-height: 26px; padding: 0 10px; border: 1px solid var(--line); border-radius: 6px; background: var(--gray); color: var(--dim); font-size: 14px; font-weight: 600; white-space: nowrap; font-variant-numeric: tabular-nums; }
#left { grid-column: 3; justify-self: end; }
.info { background: var(--main-soft); color: var(--main); border-color: var(--main-line); }
.ok { background: var(--ok-soft); color: var(--ok); border-color: var(--ok-line); }
.warn { background: var(--warn-soft); color: var(--warn); border-color: var(--warn-line); }
.bad { background: var(--bad-soft); color: var(--bad); border-color: var(--bad-line); }

button, .button {
  font: inherit; font-weight: 600; min-height: 48px; padding: 8px 20px; border-radius: 8px; border: 1px solid var(--line2);
  background: var(--sheet); color: var(--ink2); cursor: pointer; text-decoration: none;
  display: inline-flex; align-items: center; justify-content: center; gap: 8px; text-align: center; white-space: nowrap;
  -webkit-tap-highlight-color: transparent; touch-action: manipulation;
}
button:hover, .button:hover { background: #f9fafb; border-color: var(--faint); }
button:active, .button:active { background: var(--gray); }
button:focus-visible, .button:focus-visible, .slot:focus-within, summary:focus-visible, a:focus-visible { outline: 3px solid #a5b4fc; outline-offset: 2px; }
.go { background: var(--main); border-color: var(--main); color: #fff; }
.go:hover { background: var(--main-deep); border-color: var(--main-deep); } .go:active { background: #2a3da6; }
.go:disabled { background: #a5b4fc; border-color: #a5b4fc; cursor: default; }
.go.sending:disabled { background: linear-gradient(90deg, var(--main-deep) var(--sent, 0%), #4f6ae0 var(--sent, 0%)); border-color: var(--main-deep); font-variant-numeric: tabular-nums; }
.big { width: 100%; min-height: 54px; font-size: 17px; }
.danger { color: var(--bad); }
.danger:hover { background: var(--bad-soft); border-color: var(--bad-line); }
.small { min-height: 44px; padding: 4px 14px; font-size: 15px; }
.pair { display: flex; gap: 12px; }
.pair > * { flex: 1; }

.wrap { width: 100%; max-width: 800px; margin: 0 auto; padding: 28px max(20px, env(safe-area-inset-right)) 24px max(20px, env(safe-area-inset-left)); display: grid; gap: 28px; align-content: start; }

.hello { flex: 1; display: grid; width: 100%; max-width: 1240px; margin: 0 auto; padding: 0 max(40px, env(safe-area-inset-right)) 0 max(40px, env(safe-area-inset-left)); overflow: hidden; }
.hello { grid-template-rows: auto minmax(0, 1fr); gap: 44px; }
.hello main { padding-top: 56px; }
.hello h1 { font-size: 34px; line-height: 1.3; letter-spacing: -.02em; }
.hello .sub { margin-top: 8px; font-size: 17px; }
.hello .go { width: 100%; max-width: 320px; margin-top: 24px; }
.hello.closed { display: block; }
.hello.closed .art { display: none; }
.art { position: relative; min-height: 320px; }
.art img { position: absolute; display: block; height: auto; background: #fff; border: 1px solid var(--line2); }
.art .print { left: 0; top: 0; width: 52%; border-radius: 6px; }
.art .hand { right: 0; top: 0; margin-top: 22%; width: 82%; border-radius: 8px; box-shadow: 0 2px 4px rgb(16 24 40 / .06), 0 12px 32px rgb(16 24 40 / .12); }

.ways { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin: 16px 0 0; padding: 0; border: 0; min-width: 0; }
.way { position: relative; display: flex; flex-direction: column; border: 1px solid var(--line2); border-radius: 12px; background: var(--sheet); font-weight: 700; cursor: pointer; overflow: hidden; -webkit-tap-highlight-color: transparent; }
.way .pic { position: relative; display: block; border-bottom: 1px solid var(--line); overflow: hidden; }
.way img { display: block; width: 100%; height: auto; }
.pic i { position: absolute; left: 0; right: 0; top: 2.5%; height: 26%; display: grid; align-items: center; justify-items: end; padding-right: 8px; border-left: 4px solid var(--main); background: rgb(59 91 219 / .1); color: var(--main); font-size: 13px; font-style: normal; line-height: 1; }
.pic i + i { top: 41.5%; height: 14.5%; }
.what { display: flex; align-items: center; gap: 12px; flex: 1; padding: 12px 16px; }
.what b { display: block; font-size: 17px; line-height: 1.4; }
.what small { display: block; font-size: 15px; line-height: 1.4; font-weight: 400; color: var(--ink2); }
.way:hover { border-color: var(--faint); }
.way input { appearance: none; -webkit-appearance: none; flex: none; width: 22px; height: 22px; margin: 0; border: 1.5px solid var(--faint); border-radius: 50%; background: var(--sheet); cursor: pointer; }
.way input:checked { border: 7px solid var(--main); }
.way input:focus { outline: none; }
.way:has(:checked) { background: var(--main-soft); border-color: var(--main); box-shadow: 0 0 0 1px var(--main); }
.way:has(:focus-visible) { outline: 3px solid #a5b4fc; outline-offset: 3px; }

.slots { display: grid; gap: 12px; margin: 12px 0; }
.slot { position: relative; display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 16px; min-height: 92px; padding: 16px 20px; border: 1.5px dashed var(--faint); border-radius: 12px; background: var(--sheet); }
.slot:hover { background: var(--main-soft); border-color: var(--main); }
.slot input { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; cursor: pointer; font-size: 17px; }
.slot .mark { background: var(--main-soft); color: var(--main); }
.slot b { display: block; font-size: 17px; }
.slot .kind { color: var(--dim); font-size: 15px; }
.slot .pick { display: inline-flex; align-items: center; min-height: 44px; padding: 4px 16px; border: 1px solid var(--line2); border-radius: 8px; background: var(--sheet); color: var(--ink2); font-size: 15px; font-weight: 600; white-space: nowrap; }
.slot .off { position: relative; }
.slot.full { border: 1px solid var(--line2); }
.slot.full, .slot.no { min-height: 72px; padding-top: 12px; padding-bottom: 12px; }
.slot.full:hover { background: var(--sheet); border-color: var(--line2); }
.slot.full .mark { background: var(--ok-soft); color: var(--ok); }
.slot .name { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; font-weight: 600; }
.slot.no { border: 1px solid var(--bad-line); background: var(--bad-soft); }
.slot.no .mark { background: var(--sheet); color: var(--bad); }
.slot .why { color: var(--bad); font-size: 15px; font-weight: 600; }

.work { padding: 24px; }
.top { display: grid; grid-template-columns: 124px minmax(0, 1fr); gap: 24px; align-items: center; }
.sheet { width: 124px; height: auto; stroke: none; }
.sheet .paper { fill: #fff; stroke: var(--line2); stroke-width: 1; }
.sheet .rule { stroke: #e6e8f2; stroke-width: 1; }
.sheet .ink { stroke: var(--line2); stroke-width: 2; }
.sheet .ink.on { stroke: var(--ink2); }
.sheet .ink.head.on { stroke: var(--main); }
.state { display: flex; align-items: center; gap: 12px; }
.state .mark { width: 36px; height: 36px; }
.state .mark svg { width: 20px; height: 20px; stroke-width: 2.4; }
.state h1 { font-variant-numeric: tabular-nums; }
.name { font-weight: 600; }
.docs { list-style: none; margin: 12px 0 4px; padding: 0; display: grid; gap: 6px; }
.docs li { display: flex; align-items: flex-start; gap: 10px; }
.docs .chip { flex: none; min-width: 64px; justify-content: center; }
.asks { list-style: none; margin: 20px 0 12px; padding: 0; border: 1px solid var(--line2); border-radius: 12px; }
.asks li { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 8px 16px; padding: 12px 12px 12px 16px; }
.asks li + li { border-top: 1px solid var(--line); }
.seg { display: flex; min-width: 0; margin: 0; padding: 0; border: 1px solid var(--line2); border-radius: 8px; overflow: hidden; }
.seg label { position: relative; flex: 1; cursor: pointer; }
.seg label + label { border-left: 1px solid var(--line2); }
.seg input { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; opacity: 0; cursor: pointer; }
.seg span { display: grid; place-items: center; min-height: 44px; min-width: 76px; padding: 0 12px; font-size: 15px; font-weight: 600; color: var(--ink2); white-space: nowrap; }
.seg :checked + span { background: var(--main); color: #fff; }
.seg :focus-visible + span { outline: 3px solid #a5b4fc; outline-offset: -3px; }
.work > .big { margin-top: 12px; }
.meta { color: var(--dim); font-size: 15px; }
.spin { flex: none; width: 26px; height: 26px; border: 3.5px solid var(--main-line); border-top-color: var(--main); border-radius: 50%; animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(1turn); } }
.bar { height: 8px; margin-top: 16px; border-radius: 4px; background: #eaecf0; overflow: hidden; }
.bar i { display: block; height: 100%; border-radius: 4px; background: var(--main); }
.bar.off i { background: var(--faint); }
.bar.run i { width: 30%; animation: run 1.6s ease-in-out infinite alternate; }
@keyframes run { from { transform: translateX(0); } to { transform: translateX(233%); } }
@media (prefers-reduced-motion: reduce) { .spin { animation-duration: 4s; } .bar.run i { animation: none; width: 100%; opacity: .5; } }
.say { margin-top: 12px; }
.take { display: flex; gap: 12px; margin-top: 24px; }
.take > * { flex: 1; min-height: 54px; font-size: 17px; }
.take .go { flex: 2; }
.note { margin-top: 16px; padding: 10px 16px; border: 1px solid var(--main-line); border-radius: 8px; background: var(--main-soft); }
details { margin-top: 16px; border: 1px solid var(--warn-line); border-radius: 8px; overflow: hidden; }
summary { list-style: none; cursor: pointer; min-height: 48px; padding: 8px 16px; font-weight: 700; color: var(--warn); background: var(--warn-soft); display: flex; justify-content: space-between; align-items: center; }
summary::-webkit-details-marker { display: none; }
summary svg { width: 20px; height: 20px; }
details[open] summary svg { transform: rotate(180deg); }
.checks { margin: 0; padding: 0; list-style: none; }
.checks li { display: grid; grid-template-columns: 56px 1fr; gap: 8px; padding: 10px 16px; border-top: 1px solid var(--line); }
.checks li:first-child { border-color: var(--warn-line); }
.checks b { font-variant-numeric: tabular-nums; }
.foot { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-top: 24px; padding-top: 16px; border-top: 1px solid var(--line); color: var(--dim); font-size: 15px; }

.row { width: 100%; min-height: 64px; padding: 10px 12px 10px 16px; border: 1px solid var(--line); border-radius: 10px; display: grid; grid-template-columns: minmax(0, 1fr) auto 18px; align-items: center; gap: 0 10px; text-align: left; color: var(--ink); white-space: normal; }
.row:hover { border-color: var(--main-line); background: #fcfcfd; }
.row > svg { width: 18px; height: 18px; color: var(--faint); }
.row.new { grid-template-columns: auto minmax(0, 1fr) 18px; min-height: 56px; margin-top: 12px; }
.row.new > svg:first-child { width: 22px; height: 22px; margin-right: 2px; color: var(--main); }
aside ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; }
aside .t { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; line-height: 1.4; }
aside .d { display: block; color: var(--dim); font-size: 14px; font-weight: 400; }

footer { margin-top: auto; padding: 0 20px env(safe-area-inset-bottom); text-align: center; font-size: 14px; }
footer a { color: var(--dim); display: inline-flex; align-items: center; min-height: 48px; padding: 0 12px; }
[data-mode="first"] footer { position: relative; background: var(--sheet); border-top: 1px solid var(--line); }
#toast { position: fixed; left: 50%; bottom: max(24px, env(safe-area-inset-bottom)); transform: translateX(-50%); width: max-content; max-width: calc(100vw - 32px); padding: 12px 20px; border-radius: 8px; background: #1d2939; color: #fff; font-weight: 600; }
#toast:empty { display: none; }
dialog { border: 1px solid var(--line); border-radius: 12px; padding: 24px; width: min(420px, calc(100vw - 40px)); color: inherit; box-shadow: 0 16px 48px rgb(16 24 40 / .2); }
dialog::backdrop { background: rgb(16 24 40 / .45); }
dialog .pair { margin-top: 24px; }

@media (min-width: 1000px) {
  .wrap.two { max-width: 1160px; grid-template-columns: minmax(0, 1fr) 352px; gap: 24px; }
  .wrap.two aside ul { max-height: calc(100vh - 190px); overflow-y: auto; }
  .hello { grid-template: minmax(0, 1fr) / minmax(0, 5fr) minmax(0, 7fr); gap: 56px; }
  .hello main { align-self: center; padding: 0 0 72px; }
  .art { margin-top: 56px; }
}
@media (max-width: 620px) {
  header { grid-template-columns: 1fr auto; padding-left: 16px; padding-right: 16px; }
  #steps { display: none; }
  #left { grid-column: 2; }
  .wrap { padding: 20px 16px 16px; gap: 24px; }
  h1 { font-size: 22px; }
  .hello { padding: 0 20px; gap: 32px; }
  .hello main { padding-top: 36px; }
  .hello h1 { font-size: 27px; }
  .hello .sub { font-size: 16px; }
  .hello .go { max-width: none; }
  .art .print { width: 70%; }
  .art .hand { margin-top: 30%; width: 150%; right: auto; left: 8%; }
  .ways { grid-template-columns: 1fr; }
  .way .pic { aspect-ratio: 760 / 292; }
  .way .pic i { top: 3.8%; height: 39%; }
  .way .pic i + i { top: 62.5%; height: 21.8%; }
  .asks li { grid-template-columns: minmax(0, 1fr); }
  .asks .chip { justify-self: start; }
  .slot { gap: 12px; padding: 14px; }
  .slot .mark { width: 36px; height: 36px; }
  .slot .mark svg { width: 20px; height: 20px; }
  .slot .pick, .slot .off { padding: 4px 12px; }
  .work { padding: 20px 16px; }
  .top { grid-template-columns: 72px minmax(0, 1fr); gap: 16px; align-items: start; }
  .sheet { width: 72px; }
  .state { gap: 10px; }
  .plain { padding: 28px 20px; }
}
`;

// 열 수 없는 주소. 없는 것·남의 것·끊긴 것이 구별되지 않게 언제나 이 글 그대로다(바뀌는 값 없음).
export const LOST_CSS = BASE + "header { display: flex; } .plain { width: calc(100% - 40px); }";
export const LOST = `<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>열 수 없는 주소</title>
<link rel="icon" href="${LOGO}">
<style>${LOST_CSS}</style>
</head>
<body>
<header>${BRAND}</header>
<main class="card plain"><div class="mark"><svg viewBox="0 0 24 24"><path d="M12 6v7.5M12 17.6v.1"/></svg></div><h1>열 수 없는 주소</h1></main>
</body>
</html>`;

const JS = String.raw`"use strict";
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var main = $("main"), side = $("side");
  var SENDER = document.body.dataset.sender || "보낸 사람";
  var last = SENDER.charCodeAt(SENDER.length - 1) - 0xac00;
  SENDER += last >= 0 && last < 11172 && last % 28 ? "이" : "가";
  var ACTIVE = ["queued", "reading", "writing", "building"];
  var S = { limit: null, jobs: [], view: null, docs: [], fix: null, busy: false, way: "copy" };
  var timer = 0, toastTimer = 0, drawn = "";

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = String(text);
    for (var i = 3; i < arguments.length; i++) if (arguments[i]) e.appendChild(arguments[i]);
    return e;
  }
  // ── 그림 ──
  function draw(box, list) {
    var s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    s.setAttribute("viewBox", box);
    s.setAttribute("aria-hidden", "true");
    list.forEach(function (p) {
      var e = document.createElementNS(s.namespaceURI, "path");
      e.setAttribute("d", p[0]);
      if (p[1]) e.setAttribute("class", p[1]);
      s.appendChild(e);
    });
    return s;
  }
  var ICON = {
    up: "M12 16V5M7.5 9.5 12 5l4.5 4.5M6 19.5h12", check: "M5.5 12.5 10 17l8.5-9.5", alert: "M12 6v7.5M12 17.6v.1",
    pause: "M9 7.5v9M15 7.5v9", next: "M9.5 6l6 6-6 6", down: "M6 9.5l6 6 6-6"
  };
  function icon(name) { return draw("0 0 24 24", [[ICON[name]]]); }
  function mark(name, tone) { return el("span", "mark" + (tone ? " " + tone : ""), null, icon(name)); }
  function sheet(part) {               // 앱 홈의 노트 견본과 같은 그림. 만든 만큼 줄이 진해진다
    var p = [["M.5 6.5a6 6 0 0 1 6-6h111a6 6 0 0 1 6 6v147a6 6 0 0 1-6 6h-111a6 6 0 0 1-6-6z", "paper"]], i, x, d;
    for (i = 1; i < 10; i++) p.push(["M1 " + (i * 16 + .5) + "h122", "rule"]);
    for (i = 1; i < 8; i++) p.push(["M" + (i * 16 - 1.5) + " 1v158", "rule"]);
    var wide = [40, 92, 76, 84, 58, 40, 88, 70, 92, 48];
    wide.forEach(function (w, n) {
      var y = 17 + n * 14 + (n > 4 ? 2 : 0), head = n % 5 === 0;
      d = "M16 " + y;
      if (head) d += "h" + w;
      else for (x = 0; x < w; x += 8) d += "q2-4 4 0t4 0";
      p.push([d, "ink" + (head ? " head" : "") + (n < Math.round(part * wide.length) ? " on" : "")]);
    });
    var s = draw("0 0 124 160", p);
    s.setAttribute("class", "sheet");
    return s;
  }
  function steps(now) {                // 앱 머리의 걸음. now 가 없으면 안 보인다
    var box = $("steps");
    box.hidden = now === undefined;
    if (box.hidden || box.dataset.now === String(now)) return;
    box.dataset.now = now;
    put.apply(null, [box].concat(["올리기", "만들기", "받기"].map(function (t, i) {
      var li = el("li", i < now ? "past" : i === now ? "now" : "", null, i < now ? el("b", "", null, icon("check")) : el("b", "", i + 1), el("span", "", t));
      if (i === now) li.setAttribute("aria-current", "step");
      return li;
    })));
  }
  function plain(name, tone, title, sub, b) {     // 할 일이 하나뿐인 화면
    put(main, el("div", "card plain", null, mark(name, tone), el("h1", "", title), sub ? el("p", "sub", sub) : null, b));
  }
  function button(text, cls, fn) {
    var b = el("button", cls, text);
    b.type = "button";
    b.onclick = fn;
    return b;
  }
  function put(box) {
    box.replaceChildren.apply(box, Array.prototype.slice.call(arguments, 1).filter(Boolean));
  }
  function toast(text) {
    $("toast").textContent = text;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { $("toast").textContent = ""; }, 4000);
  }
  function day(t, time) {
    var d = new Date(t * 1000);
    var s = (d.getMonth() + 1) + "월 " + d.getDate() + "일";
    return time ? s + " " + d.getHours() + ":" + String(d.getMinutes()).padStart(2, "0") : s;
  }
  function usd(v) {
    return v >= 1 ? Math.floor(v) + "달러" : "1달러 미만";
  }
  function keep(name, v) {
    try {
      if (v === undefined) return localStorage.getItem(name);
      localStorage.setItem(name, v);
    } catch (e) { return null; }
  }
  function saved(v) { return keep("closed", v); }
  var WAY = { copy: "글씨만 바꾸기", explain: "설명까지 더하기" };
  var WAY2 = { copy: "강사 풀이를 한 줄도 안 바꿈", explain: "건너뛴 중간 식과 까닭을 채움" };
  function ask(text, yes) {
    return new Promise(function (done) {
      var d = $("ask");
      $("ask-text").textContent = text;
      $("ask-yes").textContent = yes;
      $("ask-yes").onclick = function () { d.close("yes"); };
      $("ask-no").onclick = function () { d.close("no"); };
      d.onclose = function () { done(d.returnValue === "yes"); };
      d.returnValue = "";
      d.showModal();
    });
  }

  // ── 주고받기 ──
  function Gone() {}
  async function api(method, path, body) {
    var opt = { method: method };
    if (body) { opt.body = JSON.stringify(body); opt.headers = { "content-type": "application/json" }; }
    var r = await fetch(path, opt);
    var data = null;
    try { data = await r.json(); } catch (e) { /* 404 는 글 한 줄 */ }
    return { status: r.status, data: data || {} };
  }
  function send(path, name, file, onPart) {
    return new Promise(function (ok, no) {
      var x = new XMLHttpRequest();
      x.open("PUT", path);
      x.setRequestHeader("x-name", name);
      x.upload.onprogress = function (e) { onPart(e.loaded); };
      x.onload = function () {
        var d = {};
        try { d = JSON.parse(x.responseText); } catch (e) { /* 빈 답 */ }
        ok({ status: x.status, data: d });
      };
      x.onerror = no;
      x.send(file);
    });
  }
  async function sendAll(path, file, onPart) {       // 창구가 한 번에 25MiB 까지만 받아 나눠 보낸다
    var size = 24 * 1024 * 1024, of = Math.ceil(file.size / size), rev = "", u;
    crypto.getRandomValues(new Uint8Array(8)).forEach(function (b) { rev += b.toString(16).padStart(2, "0"); });
    for (var i = 0; i < of; i++) {
      var at = i * size;
      u = await send(path + "?rev=" + rev + "&part=" + i + "&of=" + of, encodeURIComponent(file.name), file.slice(at, at + size), function (n) { onPart(at + n); });
      if (u.status !== (i + 1 < of ? 202 : 200)) return { status: u.status === 202 ? 500 : u.status, data: u.data };
    }
    return u;
  }
  function closedLink() {
    clearTimeout(timer);
    S.gone = true;
    if (side) { side.hidden = true; $("wrap").className = "wrap"; } else main.parentNode.className = "hello closed";
    steps();
    $("left").hidden = true;
    plain("alert", "", "이 링크는 이제 열리지 않음");
  }

  // ── 처음 한 번 ──
  function first() {
    var kakao = /KAKAOTALK/i.test(navigator.userAgent);
    var go;
    if (kakao) {                       // 카톡 안의 창에 묶이면 사파리에서 못 연다
      go = el("a", "button go big", "사파리로 열기");
      go.href = "kakaotalk://web/openExternal?url=" + encodeURIComponent(location.href);
    } else {
      go = button("시작", "go big", async function () {
        go.disabled = true;
        go.textContent = "여는 중";
        try {
          var r = await api("POST", location.pathname + "/start");
          if (r.status === 200) { location.replace("/"); return; }
          if (r.status === 404) { closedLink(); return; }
        } catch (e) { /* 아래 */ }
        toast("연결이 안 됨 · 다시 누르기");
        go.disabled = false;
        go.textContent = "시작";
      });
    }
    put(main, el("h1", "", SENDER + " 보낸 손풀이 도구"),
      el("p", "sub", "올린 파일은 노트를 만드는 데만 쓰고 7일 뒤 삭제"), go);
  }

  // ── 올리기 ──
  var BLOCK = {
    limit: ["한도를 다 씀", SENDER + " 한도를 늘리면 다시 열림"],
    daily_cap: ["오늘 쓸 수 있는 만큼 다 씀", "내일 다시 열림"],
    stopped: ["사용이 멈춤", SENDER + " 다시 켜면 열림"],
    expired: ["사용 기간이 끝남", SENDER + " 기간을 늘리면 다시 열림"]
  };
  var WHY = {
    hwp: "hwp는 hwpx나 PDF로 저장해서 올리기", bad_type: "hwpx나 PDF만 됨", too_large: "90MB까지만 됨", empty: "빈 파일",
    full: "보관할 자리가 모자람 · 지난 노트를 지우고 올리기", full_today: "오늘 올릴 수 있는 만큼 다 올림 · 내일 올리기"
  };
  async function kindError(f) {
    if (!f.size) return "empty";
    if (f.size > 90 * 1024 * 1024) return "too_large";
    var b = new Uint8Array(await f.slice(0, 4).arrayBuffer());
    if (b[0] === 0x50 && b[1] === 0x4b) return /\.hwpx$/i.test(f.name) || !/\.\w{2,5}$/.test(f.name) ? "" : "bad_type";
    if (b[0] === 0x25 && b[1] === 0x50) return "";
    return b[0] === 0xd0 && b[1] === 0xcf && /\.hwp$/i.test(f.name) ? "hwp" : "bad_type";
  }
  function slot(title, kind, max, take) {            // 파일 넣는 칸. 고른 것은 {file, bad} 로 넘긴다
    var input = el("input");
    input.type = "file";
    input.multiple = max > 1;
    input.setAttribute("aria-label", title);
    input.disabled = S.busy;
    input.onchange = async function () {
      var got = Array.prototype.slice.call(input.files);
      if (!got.length) return;
      if (got.length > max) toast(max > 1 ? "두 개까지만 됨" : "하나만 됨");
      take(await Promise.all(got.slice(0, max).map(async function (f) { return { file: f, bad: await kindError(f) }; })));
    };
    return el("div", "slot", null, mark("up"), el("div", "", null, el("b", "", title), el("span", "kind", kind)), el("span", "pick", "파일 고르기"), input);
  }
  function added(d, off) {                           // 넣은 파일 한 줄
    return el("div", "slot " + (d.bad ? "no" : "full"), null, mark(d.bad ? "alert" : "check"),
      el("div", "", null, el("span", "name", d.file.name), d.bad ? el("span", "why", WHY[d.bad]) : null),
      S.busy ? null : button("빼기", "off small", off));
  }
  function ways() {
    var box = el("fieldset", "ways");
    box.setAttribute("aria-label", "만드는 방법");
    Object.keys(WAY).forEach(function (k, i) {
      var input = el("input");
      input.type = "radio";
      input.name = "way";
      input.value = k;
      input.checked = S.way === k;
      input.disabled = S.busy;
      input.onchange = function () {
        S.way = k;
        keep("way", k);
        upload();
        document.querySelector(".way input:checked").focus();
      };
      box.appendChild(el("label", "way", null, $("arts").content.children[i].cloneNode(true),
        el("span", "what", null, input, el("span", "", null, el("b", "", WAY[k]), el("small", "", WAY2[k])))));
    });
    return box;
  }
  function upload() {
    S.view = null;
    drawn = "";
    var st = S.limit ? S.limit.status : "unknown";
    var left = !BLOCK[st] && S.limit && S.limit.remaining_usd !== null;
    $("left").hidden = !left;
    if (left) $("left").textContent = "남은 한도 " + usd(S.limit.remaining_usd);
    if (BLOCK[st]) {
      steps();
      plain(st === "stopped" ? "pause" : "alert", "warn", BLOCK[st][0], BLOCK[st][1]);
      return list();
    }
    steps(0);
    var go = button("노트 만들기", "go big" + (S.busy ? " sending" : ""), make);
    go.id = "make";
    var good = S.docs.filter(function (d) { return !d.bad; });
    go.disabled = !good.length || good.length < S.docs.length || S.busy;
    put(main, el("h1", "page", "해설지를 손풀이 노트로"), ways(),
      el.apply(null, ["div", "slots", null].concat(S.docs.map(function (d) {
        return added(d, function () { S.docs.splice(S.docs.indexOf(d), 1); upload(); });
      }), good.length > 1 || S.busy ? null : slot(good.length ? "하나 더 넣기" : "해설지 · 문제지 넣기", good.length ? "해설지와 문제지가 따로일 때" : "hwpx · PDF, 두 개까지",
        2 - good.length, function (got) { S.docs = good.concat(got); upload(); }))), go);
    list();
  }
  async function make() {
    var docs = S.docs, names = ["solution", "problem"];         // 칸 이름은 넣은 차례일 뿐. 해설지인지는 PC 가 가린다
    var total = docs.reduce(function (n, d) { return n + d.file.size; }, 0), sent = 0, id = "";
    S.busy = true;
    upload();
    function show(n) { sending($("make"), n / total); }
    show(0);
    try {
      var r = await api("POST", "/api/jobs", { title: docs[0].file.name.replace(/\.[^.]+$/, ""), mode: S.way });
      if (r.status === 404) { S.busy = false; return closedLink(); }
      if (r.status === 507) { S.busy = false; docs[0].bad = "full"; return upload(); }
      id = r.data.id;
      for (var i = 0; i < docs.length; i++) {
        var u = await sendAll("/api/jobs/" + id + "/" + names[i], docs[i].file, function (n) { show(sent + n); });
        if (u.status !== 200) {
          S.busy = false;
          if (WHY[u.data.error]) { docs[i].bad = u.data.error; upload(); }
          else { upload(); toast("올리지 못함 · 다시 누르기"); }
          api("DELETE", "/api/jobs/" + id).catch(function () {});
          return;
        }
        sent += docs[i].file.size;
      }
      var s = await api("POST", "/api/jobs/" + id + "/start");
      S.busy = false;
      if (s.status === 202) {
        S.docs = [];
        S.jobs.unshift(s.data);
        return open(s.data);
      }
      api("DELETE", "/api/jobs/" + id).catch(function () {});
      if (s.status === 402) { S.limit = s.data.limit; return upload(); }
      await refresh();
      if (s.status !== 409) toast("시작하지 못함 · 다시 누르기");
    } catch (e) {
      S.busy = false;
      upload();
      toast("연결이 안 됨 · 다시 누르기");
      if (id) api("DELETE", "/api/jobs/" + id).catch(function () {});
    }
  }
  function sending(b, part) {
    var v = Math.min(99, Math.floor(part * 100)) + "%";
    b.classList.add("sending");
    b.textContent = "올리는 중 " + v;
    b.style.setProperty("--sent", v);
  }

  // ── 작업 하나 ──
  var FAIL = {
    bad_file: "파일을 읽지 못함", no_items: "해설지에서 문항을 찾지 못함", need_problem: "문제지도 같이 올려야 함",
    too_big: "문항이 너무 많음 · 나눠서 올리기", hub_down: "클로드에 연결하지 못함",
    no_file: "올린 파일을 찾지 못함", memory: "문항이 많아 중간에 멈춤", network: "클로드에 연결하지 못함", server: "클로드에 연결하지 못함",
    write_failed: "풀이를 다 쓰지 못함", build_failed: "노트로 묶지 못함", update_required: "도구 업데이트가 필요함"
  };
  function bar(j) {
    var i = el("i");
    if (j.pc && (["reading", "writing"].indexOf(j.state) < 0 || !j.total)) return el("div", "bar run", null, i);
    var c = el("div", "bar" + (j.pc ? "" : " off"), null, i);
    c.setAttribute("role", "progressbar");
    c.setAttribute("aria-valuemax", j.total);
    c.setAttribute("aria-valuenow", j.done);
    c.setAttribute("aria-label", j.state === "reading" ? "읽은 쪽" : "만든 문항");
    i.style.width = (j.total ? j.done / j.total * 100 : 0) + "%";
    return c;
  }
  var ROLE = { solution: ["해설지", "info"], both: ["문제 + 해설", "info"], problem: ["문제지", ""], unused: ["안 씀", ""], broken: ["못 읽음", "bad"] };
  ROLE["solution?"] = ROLE.solution;
  function docs(j) {                   // 올린 파일과 무엇으로 보았는지
    var ul = el("ul", "docs");
    (j.files.length ? j.files : [{ name: j.title }]).forEach(function (f) {
      var r = ROLE[f.role];
      ul.appendChild(el("li", "", null, r ? el("span", "chip " + r[1], r[0]) : null, el("span", "name", f.name)));
    });
    return ul;
  }
  function top(j, sign, title) {       // 노트 그림 · 상태 · 파일 이름. 뒤에 오는 것은 이름 아래에 붙는다
    var part = j.state === "done" || j.state === "building" ? 1 : j.state !== "reading" && j.total ? j.done / j.total : 0;
    var box = el("div", "", null, el("div", "state", null, sign, el("h1", "", title)), docs(j), el("p", "meta", WAY[j.mode]));
    for (var i = 3; i < arguments.length; i++) if (arguments[i]) box.appendChild(arguments[i]);
    return el("div", "top", null, sheet(part), box);
  }
  function work() {
    var c = el("div", "card work");
    put.apply(null, [c].concat(Array.prototype.slice.call(arguments)));
    return c;
  }
  function unknown(j) { return !j.total && j.files.some(function (f) { return !f.role; }); }      // 무슨 파일인지 PC 가 아직 안 알림
  function waiting(j) {
    var h = { queued: "준비하는 중", reading: "해설지\u00a0읽는\u00a0중", building: "노트로 묶는 중" }[j.state];
    if (j.state === "reading" && unknown(j)) h = "파일 확인하는 중";
    if (j.state === "writing") h = j.total ? j.done + " / " + j.total + " 문항" : "풀이 쓰는 중";
    if (j.state === "reading" && j.total) h += "\u00a0· " + j.done + "\u00a0/\u00a0" + j.total + "쪽";
    if (!j.pc) h = j.state !== "reading" && j.done ? j.done + " / " + j.total + (j.mode === "copy" ? "쪽" : " 문항") : "기다리는 중";
    return [work(
      top(j, j.pc ? el("span", "spin") : mark("pause"), h, j.pc || (j.state !== "reading" && j.done) ? bar(j) : null,
        el("p", "say", j.pc ? "화면을 닫아도 계속 만들어짐" : j.done || j.state !== "queued" ? "PC가 켜지면 이어서 만듦" : "PC가 켜지면 시작")),
      j.notice ? el("p", "note", j.notice) : null,
      el("div", "foot", null, el("span", "", day(j.created_at, true) + " 올림"),
        button("그만두고 지우기", "small danger", function () { erase(j, "만들던 노트와 올린 파일을 지움", "그만두고 지우기"); })))];
  }
  function checks(j) {
    if (!j.warnings.length) return null;
    var ul = el("ul", "checks");
    j.warnings.forEach(function (w) {
      ul.appendChild(el("li", "", null, el("b", "", w.item ? (/^\d+$/.test(w.item) ? w.item + "번" : w.item) : "전체"), el("span", "", w.text)));
    });
    return el("details", "", null, el("summary", "", "확인할 곳 " + j.warnings.length, icon("down")), ul);
  }
  function foot(j) {
    return el("div", "foot", null, el("span", "", day(j.expires_at) + "에 저절로 삭제"),
      button("지금 지우기", "small danger", function () { erase(j, "「" + j.title + "」 노트와 올린 파일을 지움. 되돌릴 수 없음", "지우기"); }));
  }
  function another(j, plainly) {
    var b = button(plainly ? "다른 해설지 올리기" : null, plainly ? "go" : "row new", function () { saved(j.id); history.replaceState(null, "", "/"); refresh(true); });
    if (!plainly) b.append(icon("up"), el("span", "", "다른 해설지 올리기"), icon("next"));
    return b;
  }
  function file(j, name, text, cls) {
    var a = el("a", cls, text);
    a.href = "/api/jobs/" + j.id + "/" + name;
    a.setAttribute("download", "");
    return a;
  }
  function finished(j) {
    return [work(top(j, mark("check", "ok"), "노트가 다 됨"),
      el("div", "take", null, file(j, "note.goodnotes", "굿노트로 열기", "button go"), j.pdf ? file(j, "note.pdf", "PDF", "button") : null),
      j.notice ? el("p", "note", j.notice) : null, checks(j), foot(j)), another(j)];
  }
  // ── 고르거나 더 넣어야 이어 가는 멈춤 ──
  var CHECK = {
    need_solution: ["풀이가 없는 파일", "해설지를 넣으면 이어서 만듦", "해설지 필요"],
    choose: ["해설지인지 문제지인지 고르기", "", "고르기"],
    two_solutions: ["해설지가 둘", "노트로 만들 해설지 고르기", "고르기"]
  };
  function asking(j) { return j.state === "stopped" && CHECK[j.error]; }
  function choosing(j) {
    var now = JSON.stringify([j.id, j.error, j.files]), p = S.fix;
    if (!p || p.now !== now) {
      p = S.fix = { now: now, add: null, role: {} };
      j.files.forEach(function (f) {
        p.role[f.slot] = f.role === "broken" ? "broken" : ROLE[f.role] === ROLE.solution || f.role === "both" ? (j.error === "two_solutions" ? "" : "solution") : f.role;
      });
    }
    function again() { put.apply(null, [main].concat(choosing(j))); }
    var has = function (r) { return j.files.filter(function (f) { return p.role[f.slot] === r; }); };
    var spare = has("broken").concat(has("unused"), j.files.slice(-1))[0].slot;       // 두 칸이 다 찼으면 이 파일과 바꾼다
    var to = j.files.length > 1 ? spare : j.files[0].slot === "solution" ? "problem" : "solution";
    var rows = j.files.filter(function (f) { return !(p.add && f.slot === to); });
    var picked = rows.every(function (f) { return p.role[f.slot]; }), one = has("solution").length === 1;
    var ul = el("ul", "asks");
    rows.forEach(function (f) {
      var seg = el("fieldset", "seg");
      seg.setAttribute("aria-label", f.name);
      ["solution", "problem"].concat(j.files.length > 1 ? "unused" : []).forEach(function (r) {
        var input = el("input");
        input.type = "radio";
        input.name = "role-" + f.slot;
        input.value = r;
        input.checked = p.role[f.slot] === r;
        input.disabled = S.busy;
        input.onchange = function () {
          p.role[f.slot] = r;
          if (r === "solution") {
            p.add = null;
            j.files.forEach(function (g) {
              if (g !== f && (p.role[g.slot] === "solution" || j.error === "two_solutions" && !p.role[g.slot])) p.role[g.slot] = "unused";
            });
          }
          again();
          document.querySelector("input[name=role-" + f.slot + "]:checked").focus();
        };
        seg.appendChild(el("label", "", null, input, el("span", "", ROLE[r][0])));
      });
      ul.appendChild(el("li", "", null, el("span", "name", f.name), f.role === "broken" ? el("span", "chip bad", ROLE.broken[0]) : seg));
    });
    var go = button("이어서 만들기", "go big", async function () {
      var roles = {};
      rows.forEach(function (f) { roles[f.slot] = p.role[f.slot] === "solution" && f.role === "both" ? "both" : p.role[f.slot]; });
      if (p.add) {
        S.busy = true;
        again();
        go = $("fix");
        sending(go, 0);
        try {
          var file = p.add.file, u = await sendAll("/api/jobs/" + j.id + "/" + to, file, function (n) { sending(go, n / file.size); });
          S.busy = false;
          if (u.status === 404 || u.status === 409) return refresh();
          if (WHY[u.data.error]) { p.add.bad = u.data.error; return again(); }
          if (u.status !== 200) throw 0;
        } catch (e) { S.busy = false; again(); return toast("올리지 못함 · 다시 누르기"); }
        again();
      }
      resume(j, $("fix"), roles);
    });
    go.id = "fix";
    go.disabled = S.busy || !(p.add ? !p.add.bad && picked : picked && one);
    var c = CHECK[j.error];
    return [work(el("div", "state", null, mark("alert", "warn"), el("h1", "", c[0])), c[1] ? el("p", "say", c[1]) : null, ul,
      p.add ? el("div", "slots", null, added(p.add, function () { p.add = null; again(); })) :
        picked && !one ? el("div", "slots", null, slot("해설지 넣기", j.files.length > 1 ? (to === "solution" ? "첫" : "두") + " 번째 파일과 바꿈" : "hwpx · PDF", 1,
          function (got) { p.add = got[0]; again(); })) : null,
      go, foot(j)), another(j)];
  }
  function halted(j) {
    if (asking(j)) return choosing(j);
    var h, sub, again = "이어서 만들기";
    if (j.state === "limit") {
      h = BLOCK[j.error === "daily_cap" ? "daily_cap" : "limit"];
      sub = j.error === "daily_cap" ? "내일 이어서 만들 수 있음" : SENDER + " 한도를 늘리면 이어서 만들 수 있음";
    } else if (j.state === "stopped") {
      h = BLOCK[j.error === "expired" ? "expired" : "stopped"];
      sub = j.error === "expired" ? SENDER + " 기간을 늘리면 이어서 만들 수 있음" : SENDER + " 다시 켜면 이어서 만들 수 있음";
    } else {
      h = ["노트를 만들지 못함"];
      sub = FAIL[j.error] || "만드는 중에 멈춤";
      if (["bad_file", "no_file", "no_items", "need_problem", "too_big"].indexOf(j.error) >= 0) again = "";
    }
    var made = j.total && j.done ? el("p", "meta", j.done + " / " + j.total + (j.mode === "copy" ? "쪽까지 읽어 둠" : " 문항까지 만들어 둠")) : null;
    var next = another(j, !again);
    return [work(top(j, j.state === "stopped" ? mark("pause", "warn") : mark("alert", j.state === "limit" ? "warn" : "bad"), h[0], el("p", "say", sub), made),
      el("div", "take", null, again ? button(again, "go", function (e) { resume(j, e.currentTarget); }) : next), foot(j)), again ? next : null];
  }
  function open(j) {
    S.view = j.id;
    if (location.hash !== "#" + j.id) history.replaceState(null, "", "/#" + j.id);
    var now = JSON.stringify(j);
    if (now !== drawn) {                 // 그대로면 다시 안 그림(펴 둔 목록이 접히지 않게)
      drawn = now;
      steps(j.state === "done" ? 2 : asking(j) ? 0 : 1);
      $("left").hidden = true;
      put.apply(null, [main].concat(ACTIVE.indexOf(j.state) >= 0 ? waiting(j) : j.state === "done" ? finished(j) : halted(j)));
    }
    list();
    plan();
  }
  async function resume(j, b, roles) {
    b.disabled = true;
    b.textContent = "시작하는 중";
    var said = "연결이 안 됨 · 다시 누르기";
    try {
      var r = await api("POST", "/api/jobs/" + j.id + "/resume", roles && { roles: roles });
      if (r.status === 202) { swap(r.data); return open(r.data); }
      if (r.status === 402) said = { limit: "아직 한도가 안 늘어남", daily_cap: "내일부터 다시 됨", stopped: "아직 멈춰 있음", expired: "아직 기간이 안 늘어남" }[r.data.error];
      else if (r.status === 409) said = "다른 노트를 만드는 중 · 끝난 뒤 누르기";
      else if (r.status === 404) return refresh();
    } catch (e) { /* 연결 */ }
    toast(said);
    b.disabled = false;
    b.textContent = "이어서 만들기";
  }
  async function erase(j, text, yes) {
    if (!(await ask(text, yes))) return;
    try {
      var r = await api("DELETE", "/api/jobs/" + j.id);
      if (r.status !== 200 && r.status !== 404) throw 0;
      history.replaceState(null, "", "/");
      S.view = null;
      await refresh(true);
      if (!S.gone) toast("지움");
    } catch (e) { toast("지우지 못함 · 다시 누르기"); }
  }
  function swap(j) { S.jobs = S.jobs.map(function (x) { return x.id === j.id ? j : x; }); }

  // ── 지난 7일 ──
  function list() {
    var rest = S.jobs.filter(function (j) { return j.id !== S.view; });
    side.hidden = !rest.length;
    $("wrap").className = rest.length ? "wrap two" : "wrap";
    if (!rest.length) return;
    var ul = el("ul");
    rest.forEach(function (j) {
      var on = ACTIVE.indexOf(j.state) >= 0;
      var word = on ? (j.pc ? "만드는 중" : "기다림") : { done: "완성", failed: "못 만듦", limit: "한도 참", stopped: "멈춤" }[j.state];
      if (asking(j)) word = CHECK[j.error][2];
      var tone = on ? (j.pc ? "info" : "") : { done: "ok", failed: "bad" }[j.state] || "warn";
      var b = button(null, "row", function () { if (!S.busy) { open(j); scrollTo(0, 0); } });
      b.append(el("span", "", null, el("span", "t", j.title), el("span", "d", day(j.created_at, true) + " · " + WAY[j.mode])), el("span", "chip " + tone, word), icon("next"));
      ul.appendChild(el("li", "", null, b));
    });
    put(side, el("h2", "", "지난 7일의 노트"), ul);
  }

  // ── 살피기 ──
  function plan() {
    clearTimeout(timer);
    var on = S.jobs.find(function (j) { return ACTIVE.indexOf(j.state) >= 0; });
    if (on && !document.hidden && !S.gone) timer = setTimeout(poll, on.pc && unknown(on) ? 3000 : 8000);
  }
  async function poll() {
    var j = S.jobs.find(function (x) { return ACTIVE.indexOf(x.state) >= 0; });
    if (!j || S.busy) return plan();
    try {
      var r = await api("GET", "/api/jobs/" + j.id);
      if (r.status === 404) return refresh();
      if (r.status === 200) {
        swap(r.data);
        if (S.view === j.id) return open(r.data);
        list();
      }
    } catch (e) { /* 다음 번에 다시 */ }
    plan();
  }
  async function refresh(home) {
    var r;
    try { r = await api("GET", "/api/home"); } catch (e) { r = { status: 0 }; }
    if (r.status === 404) return closedLink();
    if (r.status !== 200) {
      if (!S.limit) plain("alert", "warn", "연결이 안 됨", "", button("다시 열기", "go", function () { refresh(); }));
      return plan();
    }
    S.limit = r.data.limit;
    S.jobs = r.data.jobs;
    var on = S.jobs.find(function (j) { return ACTIVE.indexOf(j.state) >= 0; });
    var at = S.jobs.find(function (j) { return j.id === location.hash.slice(1); });
    var last = S.jobs[0] && S.jobs[0].id !== saved() ? S.jobs[0] : null;       // 아직 안 본 마지막 노트
    var j = home ? on : at || on || last;
    if (j) open(j); else { upload(); plan(); }
  }

  if (document.body.dataset.mode === "first") { first(); return; }
  if (WAY[keep("way")]) S.way = keep("way");           // 이 기기에서 지난번에 고른 것
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) clearTimeout(timer);
    else if (!S.busy && !S.gone) { if (S.view) poll(); else if (!S.docs.length) refresh(true); }
  });
  refresh();
})();`;
