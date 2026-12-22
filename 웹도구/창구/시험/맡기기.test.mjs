// 맡기기 시험: PC 가 물어 가는 차례·끊김·횟수·내려놓기와, 나눠 올린 파일·하루 한도. 가짜 PC 는 스스로 묻지 않고 여기서 하나씩 부른다.
import { test, before, after, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { 띄우기, 새기기, 작업올리기, 보기, HWPX, PDF, sha } from "./도구.mjs";

let h, d;
const PC1 = "1".repeat(16), PC2 = "2".repeat(16);
before(async () => { h = await 띄우기({}, { 물음: false }); });
after(async () => { await h?.닫기(); });
beforeEach(async () => { await h.db.batch(["jobs", "files", "pcs"].map((t) => h.db.prepare(`DELETE FROM ${t}`))); d = await 새기기(h); });

const 열쇠 = "local-pc-key-not-a-secret";
const 부르기 = async (길, b, k = 열쇠) => h.부르기("/pc/" + 길, { method: "POST", headers: { authorization: "Bearer " + k }, body: typeof b === "string" ? b : JSON.stringify(b) });
const 묻기 = async (job = null, pc = PC1) => (await 부르기("next", { pc, job })).json();
const 일꾼 = (b, path, o = {}) => h.부르기(`/worker/jobs/${b.job}/${path}`, { ...o, headers: { authorization: `Bearer ${b.key}` } });
const 소식 = (b, o) => 일꾼(b, "progress", { method: "POST", body: JSON.stringify(o) });
const 당기기 = (표, 초, 칸 = "seen_at") => h.db.prepare(`UPDATE ${표} SET ${칸} = ${칸} - ?`).bind(초).run();
const 줄 = (id) => h.db.prepare("SELECT * FROM jobs WHERE id = ?").bind(id).first();

test("PC 열쇠가 안 맞거나 비어 있으면 404, 꼴이 틀리면 400", async () => {
  const 없음 = await (await h.부르기("/없는길")).text();
  for (const k of ["", "x", sha(열쇠)]) {
    const r = await 부르기("next", { pc: PC1, job: null }, k);
    assert.equal(r.status, 404); assert.equal(await r.text(), 없음);
  }
  for (const b of ["글", {}, { pc: "짧음" }, { pc: PC1, job: "../x" }]) assert.equal((await 부르기("next", b)).status, 400);
  assert.equal((await h.부르기("/pc/next", { 쿠키: d.쿠키, method: "POST", body: "{}" })).status, 404);
  const 빈창 = await 띄우기({ PC_KEY_HASH: "" }, { 물음: false });
  try { assert.equal((await 빈창.부르기("/pc/next", { method: "POST", headers: { authorization: "Bearer " }, body: "{}" })).status, 404); } finally { await 빈창.닫기(); }
});

test("꺼진 동안 올린 것은 기다리고, 횟수에 안 들어가며, 켜지면 오래된 것부터 하나씩", async () => {
  const a = await 작업올리기(h, d.쿠키), 남 = await 새기기(h);
  assert.equal((await 보기(h, d.쿠키, a.id)).pc, false);
  assert.equal((await (await h.부르기("/api/home", { 쿠키: d.쿠키 })).json()).jobs[0].pc, false);
  await 당기기("jobs", 3 * 86400);
  const b = await 작업올리기(h, 남.쿠키, { 길: "copy" });
  assert.deepEqual([(await 줄(a.id)).attempts, (await 줄(a.id)).state], [0, "queued"]);
  const v = await 묻기();
  assert.deepEqual([v.job.job, v.job.mode, v.job.files], [a.id, "explain", { solution: "hwpx", problem: null }]);
  assert.equal((await 보기(h, d.쿠키, a.id)).pc, true);
  assert.deepEqual(await 묻기(a.id), { job: null, stop: false });
  assert.equal((await 줄(b.id)).key_hash, null);
  await 소식(v.job, { state: "failed", error: "no_items" });
  assert.deepEqual(await 묻기(a.id), { job: null, stop: false });      // 끝낸 작업은 스스로 마치게 둔다
  assert.equal((await 묻기()).job.job, b.id);
  await 당기기("pcs", 91);
  assert.equal((await 보기(h, 남.쿠키, b.id)).pc, false);
});

test("도중에 죽었다 켜지면 새 열쇠로 바로 다시 맡고, 앞 열쇠는 404", async () => {
  const { id } = await 작업올리기(h, d.쿠키);
  const 앞 = (await 묻기()).job;
  await 소식(앞, { state: "writing", done: 5, total: 20 });
  const 뒤 = (await 묻기()).job;
  assert.equal(뒤.job, id);
  assert.notEqual(뒤.key, 앞.key);
  assert.equal((await 소식(앞, { state: "writing", done: 6, total: 20 })).status, 404);
  assert.equal((await 일꾼(앞, "files/work.zip", { method: "PUT", body: "x" })).status, 404);
  assert.deepEqual(await h.남은것(id), ["solution"]);
  assert.equal((await 소식(뒤, { state: "writing", done: 6, total: 20 })).status, 200);
});

test("나아가지 못한 채 네 번 끊기면 실패, 나아가고 있으면 몇 번을 꺼도 이어 감", async () => {
  const { id } = await 작업올리기(h, d.쿠키);
  for (let i = 1; i <= 8; i++) {
    const { job } = await 묻기();
    assert.equal(job?.job, id, i + "번째");
    await 소식(job, { state: "reading", done: 0, total: 0 });
    await 소식(job, { state: "writing", done: i, total: 20 });
  }
  for (let i = 0; i < 4; i++) assert.equal((await 묻기()).job.job, id);
  assert.equal((await 묻기()).job, null);
  const j = await 보기(h, d.쿠키, id);
  assert.deepEqual([j.state, j.error], ["failed", "stalled"]);
  assert.equal((await h.부르기(`/api/jobs/${id}/resume`, { 쿠키: d.쿠키, method: "POST" })).status, 202);
  assert.equal((await 묻기()).job.job, id);
});

test("끄면서 내려놓으면 기다림으로 돌아가고 횟수에 안 들어감", async () => {
  const { id } = await 작업올리기(h, d.쿠키);
  for (let i = 0; i < 10; i++) {
    assert.equal((await 묻기()).job.job, id);
    assert.equal((await 부르기("release", { pc: PC1, job: id })).status, 200);
  }
  const j = await 보기(h, d.쿠키, id), r = await 줄(id);
  assert.deepEqual([j.state, j.pc, r.attempts, r.key_hash], ["queued", false, 0, null]);
  assert.equal((await 부르기("release", { pc: PC1, job: null })).status, 200);
});

test("PC 는 묻는데 작업이 5분 조용하면 멈추라 하고, PC 가 잠들었다 깬 것이면 그대로 둠", async () => {
  const { id } = await 작업올리기(h, d.쿠키);
  await 묻기();
  await 당기기("jobs", 3600); await 당기기("pcs", 3600);
  assert.equal((await 묻기(id)).stop, false);
  assert.equal((await 묻기(id)).stop, true);
});

test("지운 작업은 다음에 물을 때 멈추라 함", async () => {
  const { id } = await 작업올리기(h, d.쿠키);
  await 묻기();
  assert.equal((await h.부르기(`/api/jobs/${id}`, { 쿠키: d.쿠키, method: "DELETE" })).status, 200);
  assert.deepEqual(await 묻기(id), { job: null, stop: true });
  assert.equal((await 묻기()).job, null);
});

test("다른 PC 가 맡은 것은 소식이 3분 끊겨야 가져감", async () => {
  const { id } = await 작업올리기(h, d.쿠키);
  await 묻기();
  assert.equal((await 묻기(null, PC2)).job, null);
  await 당기기("jobs", 181);
  assert.equal((await 묻기(null, PC2)).job.job, id);
  assert.equal((await 묻기(id)).stop, true);
});

test("둘이 한꺼번에 물어도 한 작업은 한 번만 맡김", async () => {
  await 작업올리기(h, d.쿠키);
  const v = await Promise.all(Array.from({ length: 6 }, (_, i) => 묻기(null, String(i).repeat(16))));
  assert.equal(v.filter((x) => x.job).length, 1);
});

test("25MiB 를 넘는 파일은 나눠 올리고, 받을 때는 한 덩어리", async () => {
  const 큰 = Buffer.concat([HWPX, randomBytes(30 * 1024 * 1024)]), 반 = 24 * 1024 * 1024, 쿠키 = d.쿠키;
  const { id } = await (await h.부르기("/api/jobs", { 쿠키, method: "POST", body: '{"title":"큰 것"}' })).json();
  const 올림 = (q, body) => h.부르기(`/api/jobs/${id}/solution${q}`, { 쿠키, method: "PUT", body });
  assert.equal((await 올림("", 큰).catch(() => ({ status: 413 }))).status, 413);        // 본문을 안 읽고 거절해 연결이 끊긴 것으로 올 수도 있음
  assert.deepEqual(await h.남은것(id), []);
  const rev = "a".repeat(16);
  assert.equal((await 올림(`?rev=${rev}&part=0&of=2`, 큰.subarray(0, 반))).status, 202);
  assert.equal((await h.부르기(`/api/jobs/${id}/start`, { 쿠키, method: "POST" })).status, 409);       // 다 모이기 전
  const r = await 올림(`?rev=${rev}&part=1&of=2`, 큰.subarray(반));
  assert.deepEqual([r.status, await r.json()], [200, { type: "hwpx" }]);
  for (const q of ["?rev=x", `?rev=${rev}&part=2&of=2`, `?rev=${rev}&part=0&of=9`, `?rev=${rev}&part=-1&of=2`]) assert.equal((await 올림(q, PDF)).status, 400, q);
  assert.equal((await h.부르기(`/api/jobs/${id}/start`, { 쿠키, method: "POST" })).status, 202);
  const { job } = await 묻기();
  await h.db.prepare("UPDATE files SET at = at - 5 WHERE job_id = ? AND part = 0").bind(id).run();      // 앞 조각이 먼저 올라온 흔한 경우
  const 받 = Buffer.from(await (await 일꾼(job, "files/solution")).arrayBuffer());
  assert.ok(받.equals(큰));
  // 다시 올린 work.zip 은 앞의 것을 치우고, 반만 온 것은 안 쓴다
  const 넣기 = (q, body) => 일꾼(job, "files/work.zip" + q, { method: "PUT", body });
  await 넣기("", "하나"); await 넣기("", "둘");
  assert.equal(await (await 일꾼(job, "files/work.zip")).text(), "둘");
  assert.deepEqual(await h.남은것(id), ["solution", "solution", "work.zip"]);
  await 넣기(`?rev=${rev}&part=0&of=2`, "셋 앞");
  assert.equal(await (await 일꾼(job, "files/work.zip")).text(), "둘");
});

test("KV 가 아직 못 주는 파일은 404 가 아니라 503(다시 부르면 됨)", async () => {
  const { id } = await 작업올리기(h, d.쿠키);
  const { job } = await 묻기();
  const { keys } = await h.kv.list({ prefix: `jobs/${id}/` });
  assert.ok(keys[0].expiration > Date.now() / 1000 + 7 * 86400 && keys[0].expiration < Date.now() / 1000 + 7 * 86400 + 7200);
  await h.kv.delete(keys[0].name);
  const r = await 일꾼(job, "files/solution");
  assert.deepEqual([r.status, await r.json()], [503, { error: "not_yet" }]);
  assert.equal((await 일꾼(job, "files/work.zip")).status, 404);
});

test("보관할 자리가 모자라면 새로 올리는 것만 막음", async () => {
  await h.db.prepare("INSERT INTO files (job_id, name, rev, part, parts, size, at) VALUES ('옛', 'work.zip', 'x', 0, 1, 799999000, 1)").run();
  const { id, 답 } = await 작업올리기(h, d.쿠키, { 시작: false });
  assert.deepEqual([답[0].status, await 답[0].json()], [507, { error: "full" }]);
  assert.deepEqual(await h.남은것(id), []);
  await h.db.prepare("UPDATE files SET size = 800000001").run();
  const r = await h.부르기("/api/jobs", { 쿠키: d.쿠키, method: "POST", body: '{"title":"해설"}' });
  assert.deepEqual([r.status, await r.json()], [507, { error: "full" }]);
});
