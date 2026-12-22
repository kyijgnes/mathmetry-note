// 창구 시험 하나: 링크·기기·열쇠·거절(설계 6절 W1 끝 조건). 실행: cd 웹도구/창구 && npm test
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { createHash, randomBytes } from "node:crypto";
import { 띄우기, 새링크, 새기기, 작업올리기, 보기, 될때까지, sha, HWPX, PDF, HWP, 기다림 } from "./도구.mjs";

let h;
before(async () => { h = await 띄우기(); });
after(async () => { await h?.닫기(); });
const 꼴 = (o) => Object.assign(h.PC.설정, { 꼴: "끝까지", 걸음ms: 5, 문항: 20, 메모: "" }, o);
const 쉴때까지 = () => 기다림(() => !h.PC.상태.busy);
const 일꾼 = (b, path, o = {}) => h.부르기(`/worker/jobs/${b.job}/${path}`, { ...o, headers: { authorization: `Bearer ${b.key}`, ...(o.headers || {}) } });

test("링크 없는 요청은 전부 같은 404", async () => {
  const id = "a".repeat(32), 답 = new Set(), 머리 = new Set();
  for (const [m, p] of [["GET", "/"], ["GET", "/api/home"], ["POST", "/api/jobs"], ["GET", `/api/jobs/${id}`], ["DELETE", `/api/jobs/${id}`],
    ["GET", "/l/짧음"], ["GET", "/l/" + randomBytes(32).toString("base64url")], ["POST", `/l/${randomBytes(32).toString("base64url")}/start`],
    ["GET", "/app.js"], ["GET", "/favicon.ico"], ["GET", `/worker/jobs/${id}/files/solution`], ["POST", `/worker/jobs/${id}/progress`]]) {
    const r = await h.부르기(p, { method: m });
    assert.equal(r.status, 404, `${m} ${p}`);
    답.add(await r.text());
    머리.add(r.headers.get("content-type") + r.headers.get("content-security-policy"));
  }
  assert.equal(답.size, 1); assert.equal(머리.size, 1);
  const 글 = [...답][0], 스타일 = 글.match(/<style>([^]*)<\/style>/)[1];      // 스타일을 고쳤으면 index.js 의 해시도 이 값으로
  assert.ok([...머리][0].includes(`'sha256-${createHash("sha256").update(스타일).digest("base64")}'`), createHash("sha256").update(스타일).digest("base64"));
  assert.ok(글.includes("열 수 없는 주소") && !/<script|보낸이/.test(글));
  assert.equal((await h.부르기("/", { 쿠키: "__Host-note=" + "0".repeat(64) })).status, 404);
});

test("링크를 여는 것만으로는 안 묶이고, [시작]을 누른 첫 기기에만 묶임. DB 에는 해시만", async () => {
  const l = await 새링크(h);
  for (let i = 0; i < 2; i++) {                        // 메신저 미리보기가 먼저 열어도 그대로
    const r = await h.부르기(`/l/${l.값}`);
    assert.equal(r.status, 200);
    assert.equal(r.headers.get("set-cookie"), null);
  }
  const s = await h.부르기(`/l/${l.값}/start`, { method: "POST" });
  const c = s.headers.get("set-cookie");
  for (const x of ["__Host-note=", "HttpOnly", "Secure", "SameSite=Lax", "Path=/"]) assert.ok(c.includes(x), x);
  const 쿠키 = c.split(";")[0], 비밀 = 쿠키.split("=")[1];

  assert.equal((await h.부르기("/", { 쿠키 })).status, 200);
  const 다시 = await h.부르기(`/l/${l.값}`, { 쿠키 });
  assert.equal(다시.status, 302);
  assert.equal(다시.headers.get("location"), "/");
  assert.equal((await h.부르기(`/l/${l.값}/start`, { 쿠키, method: "POST" })).status, 200);
  // 다른 기기(쿠키 없음, 다른 링크의 쿠키)
  const 남 = await 새기기(h);
  for (const o of [{}, { 쿠키: 남.쿠키 }]) {
    assert.equal((await h.부르기(`/l/${l.값}`, o)).status, 404);
    assert.equal((await h.부르기(`/l/${l.값}/start`, { ...o, method: "POST" })).status, 404);
  }
  const 줄 = await h.db.prepare("SELECT * FROM links WHERE id = ?").bind(l.id).first();
  assert.equal(줄.link_hash, sha(l.값));
  assert.equal(줄.device_hash, sha(비밀));
  assert.ok(!JSON.stringify(줄).includes(l.값) && !JSON.stringify(줄).includes(비밀));

  await h.db.prepare("UPDATE links SET revoked_at = 1 WHERE id = ?").bind(l.id).run();
  assert.equal((await h.부르기("/", { 쿠키 })).status, 404);
  assert.equal((await h.부르기(`/l/${l.값}`, { 쿠키 })).status, 404);
});

test("두 기기가 한꺼번에 [시작]을 눌러도 하나만 묶임", async () => {
  const l = await 새링크(h);
  const r = await Promise.all(Array.from({ length: 6 }, () => h.부르기(`/l/${l.값}/start`, { method: "POST" })));
  assert.deepEqual(r.map((x) => x.status).sort(), [200, 404, 404, 404, 404, 404]);
});

test("화면: 소스 받기 줄, 바깥 자료 없음, 툴팁·긴 짝대기 없음", async () => {
  const d = await 새기기(h);
  const r = await h.부르기("/", { 쿠키: d.쿠키 });
  const t = await r.text();
  assert.match(t, /href="https:&#47;&#47;example|href="https:\/\/example\.com\/source"/);
  assert.match(r.headers.get("content-security-policy"), /default-src 'none'; script-src 'nonce-/);
  assert.equal(r.headers.get("cache-control"), "no-store");
  assert.ok(!/(?:src|href)="(?!data:|https:&#47;&#47;example|https:\/\/example)/.test(t) && !/url\(|@import/.test(t));
  assert.ok(Buffer.byteLength(t) < 150_000, `화면 무게 ${Buffer.byteLength(t)}`);
  assert.ok(!/ title=|\.title = |innerHTML|[—–]/.test(t));
  assert.ok(t.includes("보낸이") && !t.includes("hub-FAKE") && !t.includes(h.허브.url));
});

test("남의 작업 번호는 보기·받기·올리기·이어서·지우기 전부 404", async () => {
  꼴();
  const 나 = await 새기기(h), 남 = await 새기기(h);
  const { id } = await 작업올리기(h, 나.쿠키);
  await 될때까지(h, 나.쿠키, id, "done");
  for (const [m, p] of [["GET", ""], ["GET", "/note.goodnotes"], ["GET", "/note.pdf"], ["PUT", "/solution"], ["POST", "/start"], ["POST", "/resume"], ["DELETE", ""]]) {
    const r = await h.부르기(`/api/jobs/${id}${p}`, { 쿠키: 남.쿠키, method: m, body: m === "PUT" ? HWPX : undefined });
    assert.equal(r.status, 404, m + p);
  }
  assert.equal((await (await h.부르기("/api/home", { 쿠키: 남.쿠키 })).json()).jobs.length, 0);
  assert.equal((await 보기(h, 나.쿠키, id)).state, "done");
});

test("틀린 열쇠·다른 작업의 열쇠는 404, 약속에 없는 것은 거절", async () => {
  꼴({ 꼴: "붙잡음" });
  const d = await 새기기(h);
  const { id } = await 작업올리기(h, d.쿠키);
  await 될때까지(h, d.쿠키, id, "writing");
  const b = h.PC.상태.부름.at(-1);
  for (const key of ["", "x".repeat(64), "0".repeat(64)]) {
    for (const [m, p] of [["GET", "files/solution"], ["PUT", "files/note.pdf"], ["POST", "progress"]]) {
      const r = await 일꾼({ job: id, key }, p, { method: m, body: m === "GET" ? undefined : "{}" });
      assert.equal(r.status, 404, `${key.slice(0, 3)} ${m} ${p}`);
    }
  }
  assert.equal((await h.부르기(`/worker/jobs/${id}/files/solution`, { 쿠키: d.쿠키 })).status, 404);       // 받는 사람 쿠키로도 안 됨
  assert.equal((await 일꾼({ job: "b".repeat(32), key: b.key }, "files/solution")).status, 404);
  assert.equal((await 일꾼(b, "files/problem")).status, 404);
  assert.equal((await 일꾼(b, "files/solution", { method: "PUT", body: "x" })).status, 404);
  assert.equal((await 일꾼(b, "files/..%2F..%2Fx", { method: "PUT", body: "x" })).status, 404);
  assert.equal((await 일꾼(b, "progress", { method: "POST", body: '{"state":"queued"}' })).status, 400);
  assert.equal((await 일꾼(b, "progress", { method: "POST", body: "글" })).status, 400);
  // 이상한 값은 버리고 앞의 값을 지킴
  assert.equal((await 일꾼(b, "progress", { method: "POST", body: JSON.stringify({ state: "writing", done: 7, total: 20, warnings: [{ item: 3, text: "가" }] }) })).status, 200);
  assert.equal((await 일꾼(b, "progress", { method: "POST", body: JSON.stringify({ state: "writing", done: -1, total: "x" }) })).status, 200);
  const j = await 보기(h, d.쿠키, id);
  assert.deepEqual([j.done, j.total, j.warnings], [7, 20, [{ item: "3", text: "가" }]]);
  // 도는 중에 지우면 그 열쇠는 바로 404
  assert.equal((await h.부르기(`/api/jobs/${id}`, { 쿠키: d.쿠키, method: "DELETE" })).status, 200);
  assert.equal((await 일꾼(b, "progress", { method: "POST", body: '{"state":"writing"}' })).status, 404);
  assert.equal((await 일꾼(b, "files/work.zip", { method: "PUT", body: "x" })).status, 404);
  assert.equal((await h.남은것(id)).length, 0);
  h.PC.상태.busy = false;
});

test("받는 파일은 hwpx·PDF. hwp·다른 것·빈 것은 거절하고 남기지 않음", async () => {
  const { 쿠키 } = await 새기기(h);
  for (const [해설, status, error] of [[HWP, 415, "hwp"], [Buffer.from("그냥 글"), 415, "bad_type"], [Buffer.alloc(0), 400, "empty"]]) {
    const { id, 답 } = await 작업올리기(h, 쿠키, { 해설, 시작: false });
    assert.equal(답[0].status, status, error);
    assert.equal((await 답[0].json()).error, error);
    assert.equal((await h.남은것(id)).length, 0);
    assert.equal((await h.부르기(`/api/jobs/${id}/start`, { 쿠키, method: "POST" })).status, 409);      // 해설지 없이는 시작 안 됨
  }
  assert.equal((await (await h.부르기("/api/home", { 쿠키 })).json()).jobs.length, 0);
});

test("한 링크에 도는 작업은 하나, 다른 사이트에서 온 요청은 404", async () => {
  꼴({ 꼴: "붙잡음" });
  const { 쿠키 } = await 새기기(h);
  const a = await 작업올리기(h, 쿠키);
  await 될때까지(h, 쿠키, a.id, "writing");
  const b = await 작업올리기(h, 쿠키);
  assert.equal(b.답[1].status, 409);
  assert.equal((await h.부르기(`/api/jobs/${a.id}`, { 쿠키, method: "DELETE", headers: { origin: "https://evil.example" } })).status, 404);
  assert.equal((await h.부르기(`/api/jobs/${a.id}`, { 쿠키, method: "DELETE", headers: { origin: h.url } })).status, 200);
  h.PC.상태.busy = false;
  await 쉴때까지();
});

test("허브 상태를 화면 말로: 한도 0·하루 상한·멈춤·만료·안 닿음", async () => {
  const { 쿠키 } = await 새기기(h), 원 = { ...h.허브.설정 };
  const 한도 = async (o) => { Object.assign(h.허브.설정, 원, o); return (await (await h.부르기("/api/home", { 쿠키 })).json()).limit.status; };
  assert.equal(await 한도({ remaining_usd: 0 }), "limit");
  assert.equal(await 한도({ daily_cap_reached: true }), "daily_cap");
  assert.equal(await 한도({ status: "paused" }), "stopped");
  assert.equal(await 한도({ status: "expired" }), "expired");
  assert.equal(await 한도({ code: 401 }), "expired");
  assert.equal(await 한도({ code: 500 }), "unknown");
  assert.equal(await 한도({}), "ok");
});
