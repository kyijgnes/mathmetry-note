// 올린 파일의 이름·역할, 고르거나 더 넣어야 이어 가는 멈춤. 가리는 일은 가짜 PC 가 이름으로 흉내 낸다.
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { 띄우기, 새기기, 보기, 될때까지, HWPX, PDF, HWP } from "./도구.mjs";

let h;
before(async () => { h = await 띄우기(); });
after(() => h.닫기());

const 넣기 = (쿠키, id, 칸, 이름, body = PDF) => h.부르기(`/api/jobs/${id}/${칸}`, { 쿠키, method: "PUT", body, headers: { "x-name": encodeURIComponent(이름) } });
const 이어서 = (쿠키, id, roles) => h.부르기(`/api/jobs/${id}/resume`, { 쿠키, method: "POST", body: roles && JSON.stringify({ roles }) });
const 역할 = (j) => j.files.map((f) => [f.name, f.role]);
async function 올리기(쿠키, mode, ...이름들) {
  const { id } = await (await h.부르기("/api/jobs", { 쿠키, method: "POST", body: JSON.stringify({ title: 이름들[0].replace(/\.\w+$/, ""), mode }) })).json();
  for (const [i, n] of 이름들.entries()) {
    const r = await 넣기(쿠키, id, ["solution", "problem"][i], n);
    assert.deepEqual([r.status, await r.json()], [200, { type: "pdf" }]);
  }
  assert.equal((await h.부르기(`/api/jobs/${id}/start`, { 쿠키, method: "POST" })).status, 202);
  return id;
}

for (const mode of ["copy", "explain"]) {
  test(`${mode}: 한 개 · 거꾸로 두 개`, async () => {
    const { 쿠키 } = await 새기기(h);
    let j = await 될때까지(h, 쿠키, await 올리기(쿠키, mode, "수열 해설.pdf"), "done");
    assert.deepEqual(역할(j), [["수열 해설.pdf", "solution"]]);
    j = await 될때까지(h, 쿠키, await 올리기(쿠키, mode, "수열 문제.pdf", "수열 해설.pdf"), "done");
    assert.deepEqual([j.title, 역할(j)], ["수열 해설", [["수열 문제.pdf", "problem"], ["수열 해설.pdf", "solution"]]]);
  });

  test(`${mode}: 문제지만 넣으면 멈추고, 해설지를 더 넣으면 이어 감`, async () => {
    const { 쿠키 } = await 새기기(h), id = await 올리기(쿠키, mode, "수열 문제.pdf");
    let j = await 될때까지(h, 쿠키, id, "stopped");
    assert.deepEqual([j.error, 역할(j)], ["need_solution", [["수열 문제.pdf", "problem"]]]);
    assert.equal((await 넣기(쿠키, id, "problem", "해설.hwp", HWP)).status, 415);
    assert.equal((await 넣기(쿠키, id, "problem", "수열 해설.hwpx", HWPX)).status, 200);
    assert.equal((await 이어서(쿠키, id, { solution: "problem" })).status, 202);
    j = await 될때까지(h, 쿠키, id, "done");
    assert.deepEqual([j.title, j.mode, 역할(j)], ["수열 해설", mode, [["수열 문제.pdf", "problem"], ["수열 해설.hwpx", "solution"]]]);
    assert.deepEqual(h.PC.상태.부름.at(-1).files, { solution: "pdf", problem: "hwpx" });
  });

  test(`${mode}: 모르면 고르고, 해설지가 둘이면 하나를 고름`, async () => {
    const { 쿠키 } = await 새기기(h);
    let id = await 올리기(쿠키, mode, "흐린 것.pdf"), j = await 될때까지(h, 쿠키, id, "stopped");
    assert.deepEqual([j.error, 역할(j)], ["choose", [["흐린 것.pdf", ""]]]);
    assert.equal((await 이어서(쿠키, id, { solution: "solution", problem: "solution", 딴것: "x" })).status, 202);
    assert.deepEqual(역할(await 될때까지(h, 쿠키, id, "done")), [["흐린 것.pdf", "solution"]]);
    id = await 올리기(쿠키, mode, "가 해설.pdf", "나 해설.pdf");
    assert.equal((await 될때까지(h, 쿠키, id, "stopped")).error, "two_solutions");
    assert.equal((await 이어서(쿠키, id, { solution: "unused", problem: "solution" })).status, 202);
    j = await 될때까지(h, 쿠키, id, "done");
    assert.deepEqual([j.title, 역할(j)], ["나 해설", [["가 해설.pdf", "unused"], ["나 해설.pdf", "solution"]]]);
  });
}

test("이름을 안 보내는 옛 화면과 예전 줄, 이상한 이름·역할", async () => {
  const { 쿠키 } = await 새기기(h), id = await 올리기(쿠키, "copy", "해설.pdf");
  await 될때까지(h, 쿠키, id, "done");
  assert.equal((await 넣기(쿠키, id, "problem", "늦은 것.pdf")).status, 409);        // 다 된 작업에는 더 못 넣음
  await h.db.prepare("UPDATE files SET kind = 'pdf' WHERE job_id = ? AND name = 'solution'").bind(id).run();
  assert.deepEqual((await 보기(h, 쿠키, id)).files, [{ slot: "solution", type: "pdf", name: "해설", role: "" }]);

  h.PC.설정.꼴 = "붙잡음";
  const { id: b } = await (await h.부르기("/api/jobs", { 쿠키, method: "POST", body: JSON.stringify({ title: "가", mode: "copy" }) })).json();
  assert.equal((await h.부르기(`/api/jobs/${b}/solution`, { 쿠키, method: "PUT", body: PDF, headers: { "x-name": "%E0%A4%A" } })).status, 200);
  assert.equal((await 보기(h, 쿠키, b)).files[0].name, "가");
  assert.equal((await 넣기(쿠키, b, "solution", 'ㄱ/ㄴ\u0001"<b>.pdf')).status, 200);
  assert.equal((await 보기(h, 쿠키, b)).files[0].name, "ㄱ ㄴ b .pdf");
  assert.equal((await h.부르기(`/api/jobs/${b}/start`, { 쿠키, method: "POST" })).status, 202);
  await 될때까지(h, 쿠키, b, "writing");
  const { key } = h.PC.상태.부름.at(-1);
  await h.부르기(`/worker/jobs/${b}/progress`, { method: "POST", headers: { authorization: `Bearer ${key}` }, body: JSON.stringify({ state: "writing", roles: { solution: "해킹", work: "both" }, title: 3 }) });
  assert.equal((await 보기(h, 쿠키, b)).files[0].role, "solution");
  await h.부르기(`/api/jobs/${b}`, { 쿠키, method: "DELETE" });
  h.PC.설정.꼴 = "끝까지";
});
