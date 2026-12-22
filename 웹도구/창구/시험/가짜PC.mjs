// 가짜 PC 일꾼과 가짜 허브. 시험이 불러 쓰고, 로컬 개발에서는 `npm run fake` 로 띄운다(허브 8081, 창구 8787 에 물음).
// PC 의 약속: POST /pc/next 로 묻고, 받은 작업의 열쇠로 /worker/jobs/… 를 부른다. `npm run fake -- 한도` 처럼 꼴을 고른다.
import { randomBytes } from "node:crypto";
import { createServer } from "node:http";
import { pathToFileURL } from "node:url";

const 듣기 = (server, port) => new Promise((ok, no) => server.once("error", no).listen(port, "127.0.0.1", () => ok(server.address().port)));
const 본문 = async (req) => { const c = []; for await (const x of req) c.push(x); return Buffer.concat(c).toString("utf8"); };
const 답 = (res, status, body) => { res.writeHead(status, { "content-type": "application/json" }); res.end(JSON.stringify(body)); };
const 쉼 = (ms) => new Promise((r) => setTimeout(r, ms));

export async function 가짜허브(port = 0) {
  const 설정 = { status: "active", remaining_usd: 86.4, daily_cap_reached: false, code: 200 };
  const 받은 = [];
  const server = createServer(async (req, res) => {
    if (req.url === "/설정" || req.url === encodeURI("/설정")) { Object.assign(설정, JSON.parse(await 본문(req))); return 답(res, 200, 설정); }
    받은.push({ path: req.url, auth: req.headers.authorization });
    답(res, 설정.code, 설정.code === 200 ? 설정 : { error: {} });
  });
  const p = await 듣기(server, port);
  return { 설정, 받은, url: `http://127.0.0.1:${p}`, 닫기: () => { server.closeAllConnections(); server.close(); } };
}

export const 시험열쇠 = "local-pc-key-not-a-secret";

/** 진짜 일꾼의 `한벌.가르기` 흉내: 이름에 「문제」가 들면 문제지, 「흐린」이 들면 모름, 아니면 해설지. */
function 가르기(names, roles) {
  const 역할 = Object.fromEntries(Object.entries(names).map(([k, n]) => [k, roles[k] && roles[k] !== "solution?" ? roles[k]
    : n.includes("문제") ? "problem" : n.includes("흐린") && !roles[k] ? "" : "solution"]));
  const v = Object.values(역할), n = v.filter((r) => r === "solution" || r === "both").length;
  return [역할, v.includes("") ? "choose" : !n ? "need_solution" : n > 1 ? "two_solutions" : ""];
}

export function 가짜PC(처음 = {}, 물음ms = 30) {
  // 꼴: 끝까지 | 한도 | 하루한도 | 멈춤 | 실패 | 죽음(중간에 말없이 멎고 다시 물음) | 노트없음 | 붙잡음(끝나지 않음)
  const 설정 = { 꼴: "끝까지", 걸음ms: 5, 문항: 20, 쪽: 0, 메모: "", ...처음 };
  const 상태 = { busy: false, job: null, 켬: true, 부름: [], 답들: [], 본파일: {}, 물음: 0, 이름: randomBytes(8).toString("hex") };
  let 주소 = "", 끝 = false;

  async function 돌기({ job, key, files, names, roles }) {
    const 꼴 = 설정.꼴;
    const 부르기 = async (method, path, body) => {
      const r = await fetch(`${주소}/worker/jobs/${job}/${path}`, { method, headers: { authorization: `Bearer ${key}` }, body });
      상태.답들.push([method, path, r.status]);
      if (r.status === 404 && path !== "files/work.zip") throw new Error("지워짐");
      if (!상태.켬) throw new Error("꺼짐");
      return r;
    };
    const 소식 = (o) => 부르기("POST", "progress", JSON.stringify({ done: 0, total: 0, warnings: [], notice: "", remaining_usd: 80, error: "", ...o }));
    await 소식({ state: "reading", done: 설정.쪽 ? 1 : 0, total: 설정.쪽 });
    상태.본파일 = { solution: Buffer.from(await (await 부르기("GET", "files/solution")).arrayBuffer()) };
    if (files.problem) 상태.본파일.problem = Buffer.from(await (await 부르기("GET", "files/problem")).arrayBuffer());
    const 앞 = await 부르기("GET", "files/work.zip");
    await 쉼(설정.걸음ms);
    const [역할, 까닭] = 가르기(names, roles);
    if (까닭) return 소식({ state: "stopped", error: 까닭, roles: 역할 });
    await 소식({ state: "reading", roles: 역할, ...(역할.solution === "solution" ? {} : { title: names.problem.replace(/\.[^.]+$/, "") }) });
    let done = 앞.status === 200 ? Number(await 앞.text()) : 0;
    const total = 설정.문항;
    await 쉼(설정.걸음ms);
    if (꼴 === "실패") return 소식({ state: "failed", error: "no_items" });
    const warnings = [];
    for (; done < total;) {
      await 소식({ state: "writing", done, total, warnings });
      await 쉼(설정.걸음ms);
      if (꼴 === "붙잡음") { while (상태.busy) await 쉼(20); return; }
      done++;
      if ([3, 11, 17].includes(done)) warnings.push({ item: String(done), text: ["해설지의 답과 풀이의 답이 다름", "그림 속 글자를 읽지 못함", "식 한 줄이 해설지에 없음"][warnings.length % 3] });
      await 부르기("PUT", "files/work.zip", String(done));
      if (done === Math.ceil(total * 0.6)) {
        if (꼴 === "한도") return 소식({ state: "limit", done, total, remaining_usd: 0 });
        if (꼴 === "하루한도") return 소식({ state: "failed", done, total, error: "daily_cap" });
        if (꼴 === "멈춤") return 소식({ state: "stopped", done, total });
        if (꼴 === "죽음") return;
      }
    }
    await 소식({ state: "building", done, total, warnings });
    await 쉼(설정.걸음ms);
    if (꼴 !== "노트없음") {
      await 부르기("PUT", "files/note.goodnotes", "PK가짜 굿노트");
      await 부르기("PUT", "files/note.pdf", "%PDF-가짜");
    }
    await 소식({ state: "done", done, total, warnings, notice: 설정.메모 });
  }

  const 묻기 = (길, job = 상태.job) => fetch(`${주소}/pc/${길}`, {
    method: "POST", headers: { authorization: `Bearer ${시험열쇠}` }, body: JSON.stringify({ pc: 상태.이름, job }),
  }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  async function 되풀이() {
    for (; !끝; await 쉼(물음ms)) {
      if (!상태.켬) continue;
      const v = await 묻기("next");
      상태.물음++;
      if (v?.stop) 상태.busy = false;
      if (!v?.job || !상태.켬) continue;
      상태.busy = true;
      상태.job = v.job.job;
      상태.부름.push(v.job);
      돌기(v.job).catch(() => {}).finally(() => { 상태.busy = false; 상태.job = null; });
    }
  }
  return { 설정, 상태, 묻기, 붙이기: (u) => { 주소 = u; 되풀이(); }, 닫기: () => { 끝 = true; 상태.켬 = 상태.busy = false; } };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  가짜PC({ 걸음ms: 1500, ...(process.argv[2] ? { 꼴: process.argv[2] } : {}) }, 5000).붙이기("http://127.0.0.1:8787");
  await 가짜허브(8081);
  console.log("가짜 PC → 8787 · 가짜 허브 8081");
}
