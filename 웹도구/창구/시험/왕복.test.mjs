// 요청마다 D1 과 KV 를 몇 번 부르나. 부를 때마다 CPU 를 1ms 안팎 쓰는데 무료 플랜은 요청마다 10ms 다(12-23 실측).
// 로컬에서는 CPU 를 믿을 만하게 못 재므로 횟수로 지킨다. 늘려야 하면 실제 주소에서 `node 재기.mjs` 로 다시 잰다.
import { test } from "node:test";
import assert from "node:assert/strict";
import { HWPX, 띄우기, 새기기 } from "./도구.mjs";
import { 시험열쇠 } from "./가짜PC.mjs";

const 입구 = `
import app from "./index.js";
export default { async fetch(req, env, ctx) {
  const n = { d1: 0, kv: 0 };
  const seen = (s) => new Proxy(s, { get(t, k) {
    if (k === "raw_") return t;
    if (k === "bind") return (...a) => seen(t.bind(...a));
    if (["first", "all", "run", "raw"].includes(k)) return (...a) => { n.d1++; return t[k](...a); };
    return t[k];
  } });
  const DB = { prepare: (q) => seen(env.DB.prepare(q)), batch: (l) => { n.d1++; return env.DB.batch(l.map((s) => s.raw_)); } };
  const FILES = Object.fromEntries(["get", "put", "delete"].map((k) => [k, (...a) => { n.kv++; return env.FILES[k](...a); }]));
  const r = await app.fetch(req, { ...env, DB, FILES }, ctx);
  const h = new Headers(r.headers);
  h.set("x-count", n.d1 + "," + n.kv);
  return new Response(r.body, { status: r.status, headers: h });
} };`;

test("요청마다 D1 은 두 번, KV 는 한 번까지", async () => {
  const h = await 띄우기({}, { 물음: false, 입구 });
  try {
    const { 쿠키 } = await 새기기(h);
    const 셈 = {};
    const 부름 = async (이름, method, 길, { body, 열쇠 } = {}) => {
      const r = await h.부르기(길, { ...(열쇠 ? { headers: { authorization: `Bearer ${열쇠}` } } : { 쿠키 }), method, body });
      assert.ok(r.status < 300, `${이름} ${r.status}`);
      셈[이름] = r.headers.get("x-count");
      return r;
    };
    const 물음 = (o) => ({ 열쇠: 시험열쇠, body: JSON.stringify({ pc: "a".repeat(16), ...o }) });
    await 부름("화면", "GET", "/");
    await 부름("빈손 물음", "POST", "/pc/next", 물음());
    const { id } = await (await 부름("작업 만들기", "POST", "/api/jobs", { body: JSON.stringify({ title: "수열" }) })).json();
    await 부름("파일 올리기", "PUT", `/api/jobs/${id}/solution`, { body: HWPX });
    await 부름("시작", "POST", `/api/jobs/${id}/start`);
    const { job } = await (await 부름("맡기", "POST", "/pc/next", 물음())).json();
    const 일 = (이름, method, 길, body) => 부름(이름, method, `/worker/jobs/${id}/${길}`, { body, 열쇠: job.key });
    await 일("일꾼 받기", "GET", "files/solution");
    await 일("진행", "POST", "progress", JSON.stringify({ state: "writing", done: 1, total: 2, roles: { solution: "solution" } }));
    await 부름("도는 중 물음", "POST", "/pc/next", 물음({ job: id }));
    await 부름("작업 보기", "GET", `/api/jobs/${id}`);
    await 부름("첫 화면 자료", "GET", "/api/home");
    await 일("일꾼 올리기", "PUT", "files/note.goodnotes", HWPX);
    await 일("끝", "POST", "progress", JSON.stringify({ state: "done", done: 2, total: 2 }));
    await 부름("받기", "GET", `/api/jobs/${id}/note.goodnotes`);
    await 부름("지우기", "DELETE", `/api/jobs/${id}`);
    assert.deepEqual(셈, {
      "화면": "1,0", "빈손 물음": "1,0", "작업 만들기": "2,0", "파일 올리기": "2,1", "시작": "2,0", "맡기": "2,0", "일꾼 받기": "1,1", "진행": "2,0",
      "도는 중 물음": "1,0", "작업 보기": "1,0", "첫 화면 자료": "1,0", "일꾼 올리기": "2,1", "끝": "2,0", "받기": "1,1", "지우기": "2,2",
    });
  } finally { await h.닫기(); }
});
