// 창구 시험 공용: Miniflare 로 워커·D1·KV 를 띄우고 가짜 PC·가짜 허브를 붙인다.
// 한글 경로에서 workerd 가 파일을 못 찾는 일을 피하려고 소스를 글로 읽어 넘긴다(허브 시험과 같은 모양).
import { Miniflare } from "miniflare";
import { readFileSync } from "node:fs";
import { createHash, randomBytes } from "node:crypto";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { 가짜PC, 가짜허브, 시험열쇠 } from "./가짜PC.mjs";

export const 창구 = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
export const sha = (t) => createHash("sha256").update(t).digest("hex");
export const HWPX = Buffer.concat([Buffer.from("PK\x03\x04", "latin1"), randomBytes(5000)]);
export const PDF = Buffer.from("%PDF-1.7 시험");
export const HWP = Buffer.concat([Buffer.from([0xd0, 0xcf, 0x11, 0xe0]), Buffer.alloc(100)]);

export async function 띄우기(덧 = {}, { 물음 = true, 입구 = "" } = {}) {
  const PC = 가짜PC();
  const 허브 = await 가짜허브();
  const 로그 = [];
  const mf = new Miniflare({
    handleStructuredLogs: (l) => { 로그.push(l.message); },
    // 입구: 창구 앞에 세울 워커 글(왕복 수 세기). 비우면 창구를 바로 띄운다.
    modules: [...(입구 ? [{ type: "ESModule", path: "/w/src/entry.js", contents: 입구 }] : []), ...["index", "common", "files", "page", "art", "pc"].map((f) => ({
      type: "ESModule", path: `/w/src/${f}.js`, contents: readFileSync(path.join(창구, "src", `${f}.js`), "utf8"),
    }))],
    modulesRoot: "/",
    compatibilityDate: "2026-08-01",
    d1Databases: { DB: "window-test" },
    kvNamespaces: { FILES: "window-test" },
    bindings: {
      SENDER: "보낸이", SOURCE_URL: "https://example.com/source", PC_KEY_HASH: sha(시험열쇠),
      MATHMETRY_HUB_URL: 허브.url, MATHMETRY_HUB_TOKEN: "hub-FAKE", ...덧,
    },
  });
  const db = await mf.getD1Database("DB");
  const sql = readFileSync(path.join(창구, "schema.sql"), "utf8").replace(/--.*$/gm, "");
  for (const s of sql.split(";").map((x) => x.trim()).filter(Boolean)) await db.prepare(s).run();
  const kv = await mf.getKVNamespace("FILES");
  const url = (await mf.ready).toString().replace(/\/$/, "");
  const h = { mf, db, kv, url, PC, 허브, 로그 };
  h.남은것 = async (id) => (await kv.list({ prefix: `jobs/${id}/` })).keys.map((k) => k.name.split("/")[2]).sort();
  if (물음) PC.붙이기(url);
  h.닫기 = async () => { PC.닫기(); 허브.닫기(); await mf.dispose(); };
  h.부르기 = (p, { 쿠키, ...o } = {}) => fetch(url + p, {
    redirect: "manual", ...o, headers: { ...(쿠키 ? { cookie: 쿠키 } : {}), ...(o.headers || {}) },
  });
  return h;
}

export async function 새링크(h) {
  const 값 = randomBytes(32).toString("base64url"), id = randomBytes(4).toString("hex");
  await h.db.prepare("INSERT INTO links (id, link_hash, created_at) VALUES (?, ?, ?)").bind(id, sha(값), Math.floor(Date.now() / 1000)).run();
  return { 값, id };
}

export async function 새기기(h) {
  const l = await 새링크(h);
  const r = await h.부르기(`/l/${l.값}/start`, { method: "POST" });
  return { ...l, 쿠키: r.headers.get("set-cookie").split(";")[0] };
}

export async function 작업올리기(h, 쿠키, { 이름 = "수열 해설", 해설 = HWPX, 문제 = null, 시작 = true, 길 } = {}) {
  const r = await h.부르기("/api/jobs", { 쿠키, method: "POST", body: JSON.stringify({ title: 이름, mode: 길 }) });
  const { id } = await r.json();
  const 답 = [await h.부르기(`/api/jobs/${id}/solution`, { 쿠키, method: "PUT", body: 해설 })];
  if (문제) 답.push(await h.부르기(`/api/jobs/${id}/problem`, { 쿠키, method: "PUT", body: 문제 }));
  if (시작) 답.push(await h.부르기(`/api/jobs/${id}/start`, { 쿠키, method: "POST" }));
  return { id, 답 };
}

export const 보기 = async (h, 쿠키, id) => (await h.부르기(`/api/jobs/${id}`, { 쿠키 })).json();

export async function 기다림(f, ms = 30000) {
  const 끝 = Date.now() + ms;
  for (;;) {
    const v = await f();
    if (v) return v;
    if (Date.now() > 끝) throw new Error("시간 안에 안 됨: " + f);
    await new Promise((r) => setTimeout(r, 20));
  }
}
export const 될때까지 = (h, 쿠키, id, state) => 기다림(async () => { const j = await 보기(h, 쿠키, id); return j.state === state && j; });
