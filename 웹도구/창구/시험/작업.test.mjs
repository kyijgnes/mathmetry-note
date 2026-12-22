// 창구 시험 둘: 올리기부터 받기·이어서·지우기·청소까지(설계 6절 W1 끝 조건). 실행: cd 웹도구/창구 && npm test
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { 띄우기, 새기기, 작업올리기, 보기, 될때까지, 기다림, sha, HWPX, PDF } from "./도구.mjs";

let h;
before(async () => { h = await 띄우기(); });
after(async () => { await h?.닫기(); });
const 꼴 = (o) => Object.assign(h.PC.설정, { 꼴: "끝까지", 걸음ms: 5, 문항: 20, 메모: "" }, o);
const 쉴때까지 = () => 기다림(() => !h.PC.상태.busy);
const 일꾼 = (b, path, o = {}) => h.부르기(`/worker/jobs/${b.job}/${path}`, { ...o, headers: { authorization: `Bearer ${b.key}`, ...(o.headers || {}) } });

test("올리기 → 진행 → 받기 → 지난 7일 목록 → 지금 지우기", async () => {
  꼴({ 메모: "스캔한 해설지라 읽은 줄만 옮김" });
  const d = await 새기기(h), { 쿠키 } = d;
  const 큰해설 = Buffer.concat([HWPX, randomBytes(3_000_000)]);
  const { id, 답 } = await 작업올리기(h, 쿠키, { 이름: "2026 수열/급수: 해설", 해설: 큰해설, 문제: PDF });
  assert.deepEqual(답.map((r) => r.status), [200, 200, 202]);
  assert.deepEqual(await 답[0].json(), { type: "hwpx" });
  const j = await 될때까지(h, 쿠키, id, "done");
  assert.equal(j.done, 20); assert.equal(j.total, 20);
  assert.deepEqual(j.warnings.map((w) => w.item), ["3", "11", "17"]);
  assert.equal(j.notice, "스캔한 해설지라 읽은 줄만 옮김");
  assert.ok(!("key_hash" in j) && !("link_id" in j));
  assert.ok(h.PC.상태.본파일.solution.equals(큰해설) && h.PC.상태.본파일.problem.equals(PDF));
  const b = h.PC.상태.부름.at(-1);
  assert.deepEqual(Object.keys(b).sort(), ["files", "job", "key", "mode", "names", "roles", "title"]);
  assert.equal(b.mode, "explain");                    // 고른 길을 안 보내는 옛 화면
  assert.equal(j.mode, "explain");
  assert.equal(b.title, "2026 수열 급수 해설");
  assert.deepEqual(b.files, { solution: "hwpx", problem: "pdf" });
  const 줄 = await h.db.prepare("SELECT * FROM jobs WHERE id = ?").bind(id).first();
  assert.equal(줄.key_hash, sha(b.key));
  assert.ok(!JSON.stringify(줄).includes(b.key));

  for (const [n, t] of [["note.goodnotes", "PK가짜 굿노트"], ["note.pdf", "%PDF-가짜"]]) {
    const r = await h.부르기(`/api/jobs/${id}/${n}`, { 쿠키 });
    assert.equal(r.status, 200);
    assert.match(decodeURIComponent(r.headers.get("content-disposition")), /attachment; .*2026 수열 급수 해설 손풀이\.(goodnotes|pdf)/);
    assert.equal(await r.text(), t);
  }
  const g = await (await h.부르기("/api/home", { 쿠키 })).json();
  assert.deepEqual(g.jobs.map((x) => x.id), [id]);
  assert.deepEqual(g.limit, { status: "ok", remaining_usd: 86.4 });
  assert.equal(h.허브.받은.at(-1).auth, "Bearer hub-FAKE");
  // 끝난 뒤 되부른 것: 진행은 바뀌지 않고, 파일은 안 받음
  assert.equal((await 일꾼(b, "progress", { method: "POST", body: '{"state":"failed"}' })).status, 200);
  assert.equal((await 보기(h, 쿠키, id)).state, "done");
  assert.equal((await 일꾼(b, "files/note.pdf", { method: "PUT", body: "x" })).status, 409);

  assert.equal((await h.부르기(`/api/jobs/${id}`, { 쿠키, method: "DELETE" })).status, 200);
  assert.equal((await h.부르기(`/api/jobs/${id}`, { 쿠키 })).status, 404);
  assert.equal((await h.남은것(id)).length, 0);
});

test("글씨만 바꾸기를 고르면 일꾼까지 그대로 가고, 모르는 길은 거절", async () => {
  꼴();
  const { 쿠키 } = await 새기기(h);
  const { id } = await 작업올리기(h, 쿠키, { 길: "copy" });
  assert.equal((await 될때까지(h, 쿠키, id, "done")).mode, "copy");
  assert.equal(h.PC.상태.부름.at(-1).mode, "copy");
  assert.equal((await (await h.부르기("/api/home", { 쿠키 })).json()).jobs[0].mode, "copy");
  for (const mode of ["", "other", null, 1]) {
    const r = await h.부르기("/api/jobs", { 쿠키, method: "POST", body: JSON.stringify({ title: "해설", mode }) });
    assert.equal(r.status, mode === null ? 201 : 400);
  }
});

test("한도 참·하루 한도·멈춤·실패·노트 없음이 그대로 보이고, 한도가 늘면 남은 문항부터 이음", async () => {
  const { 쿠키 } = await 새기기(h);
  for (const [이름, state, error] of [["하루한도", "limit", "daily_cap"], ["멈춤", "stopped", ""], ["실패", "failed", "no_items"], ["노트없음", "failed", "no_note"], ["한도", "limit", ""]]) {
    꼴({ 꼴: 이름, 쪽: 이름 === "실패" ? 9 : 0 });
    await 쉴때까지();
    const { id } = await 작업올리기(h, 쿠키);
    const j = await 될때까지(h, 쿠키, id, state);
    assert.equal(j.error, error, 이름);
    if (이름 === "실패") assert.deepEqual([j.done, j.total], [0, 0]);       // 쪽수가 문항 수로 남지 않음
    assert.equal((await h.부르기(`/api/jobs/${id}/note.goodnotes`, { 쿠키 })).status, 404);
    if (이름 !== "한도") continue;
    assert.equal(j.done, 12);
    await 쉴때까지();
    꼴();
    const 부름 = h.PC.상태.부름.length;
    h.허브.설정.remaining_usd = 0;
    const r = await h.부르기(`/api/jobs/${id}/resume`, { 쿠키, method: "POST" });
    assert.equal(r.status, 402);
    assert.equal((await r.json()).error, "limit");
    assert.equal(h.PC.상태.부름.length, 부름);
    h.허브.설정.remaining_usd = 50;
    h.PC.상태.답들.length = 0;
    assert.equal((await h.부르기(`/api/jobs/${id}/resume`, { 쿠키, method: "POST" })).status, 202);
    await 될때까지(h, 쿠키, id, "done");
    assert.equal(h.PC.상태.답들.filter(([, p]) => p === "files/work.zip").length, 1 + 8);     // 되받기 한 번 + 남은 여덟
    assert.equal((await h.부르기(`/api/jobs/${id}/resume`, { 쿠키, method: "POST" })).status, 409);
  }
});

test("7일 지난 작업은 안 보이고, 청소가 줄과 파일을 지움", async () => {
  꼴();
  const { 쿠키 } = await 새기기(h);
  await 쉴때까지();
  const { id } = await 작업올리기(h, 쿠키);
  await 될때까지(h, 쿠키, id, "done");
  const 새 = await 작업올리기(h, 쿠키, { 시작: false });
  await h.db.prepare("UPDATE jobs SET created_at = created_at - 604801 WHERE id = ?").bind(id).run();
  assert.equal((await h.부르기(`/api/jobs/${id}/note.pdf`, { 쿠키 })).status, 404);
  const w = await h.mf.getWorker();
  await w.scheduled({ cron: "17 * * * *" });
  assert.equal(await h.db.prepare("SELECT 1 FROM jobs WHERE id = ?").bind(id).first(), null);
  assert.equal((await h.남은것(id)).length, 0);
  assert.equal((await h.남은것(새.id)).length, 1);
});

test("기록에 링크·쿠키·열쇠·파일 이름이 없음", async () => {
  꼴();
  const d = await 새기기(h);
  await 쉴때까지();
  const { id } = await 작업올리기(h, d.쿠키, { 이름: "비밀이름" });
  await 될때까지(h, d.쿠키, id, "done");
  const 글 = await 기다림(() => { const t = h.로그.join("\n"); return t.includes(id) && t; });
  for (const x of [d.값, d.쿠키.split("=")[1], h.PC.상태.부름.at(-1).key, "비밀이름", "hub-FAKE"]) assert.ok(!글.includes(x));
});
