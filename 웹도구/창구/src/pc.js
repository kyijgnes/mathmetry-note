// PC 일꾼에게 작업 맡기기. PC 가 15초마다 물어 가고(바깥으로만), 창구가 PC 를 부르는 길은 없다.
// 맡길 때마다 새 열쇠를 준다. 앞 열쇠는 그때부터 404 라, 죽은 줄 알았던 일꾼이 살아 있어도 겹쳐 쓰지 않는다.

import { ACTIVE, ACTIVE_SQL, log, now, randomHex, sha256 } from "./common.js";
import { DOCS_SQL, KEEP, docsOf } from "./files.js";

export const MAX_ATTEMPTS = 4;          // 만든 문항이 늘지 않은 채로 잇달아 맡긴 횟수
export const SILENT = 5 * 60;           // PC 는 묻는데 작업 소식이 없는 시간(초). 일꾼은 30초마다 소식을 보냄
export const LOST = 3 * 60;             // 다른 PC 가 맡은 작업을 소식이 끊겼다고 보는 시간
export const ONLINE = 90;               // 이 안에 물었으면 켜져 있음

export const PC_SQL = "(SELECT MAX(seen_at) FROM pcs) AS pc_at";
export const isOn = (at) => (at ?? 0) > now() - ONLINE;

export async function isPc(req, env) {
  const a = req.headers.get("authorization") || "";
  return /^[0-9a-f]{64}$/.test(env.PC_KEY_HASH || "") && a.startsWith("Bearer ") && await sha256(a.slice(7).trim()) === env.PC_KEY_HASH;
}

async function ask(req) {
  let b;
  try { b = await req.json(); } catch { return null; }
  if (!/^[0-9a-f]{16}$/.test(b?.pc ?? "") || (b.job != null && !/^[0-9a-f]{32}$/.test(b.job))) return null;
  return { pc: b.pc, job: b.job || null };
}

/** PC 가 묻는다. job 은 지금 하고 있는 것. 하고 있으면 {stop}, 놀고 있으면 {job: 맡길 것 또는 null}. */
export async function next(req, env) {
  const b = await ask(req);
  if (!b) return { status: 400, body: { error: "bad_body" } };
  const t = now();
  // 15초마다 오는 물음이라 D1 을 한 번만 부른다.
  const [was, , found] = await env.DB.batch([
    env.DB.prepare("SELECT seen_at FROM pcs WHERE id = ?").bind(b.pc),
    env.DB.prepare("INSERT INTO pcs (id, seen_at) VALUES (?, ?) ON CONFLICT (id) DO UPDATE SET seen_at = excluded.seen_at").bind(b.pc, t),
    b.job ? env.DB.prepare("SELECT state, seen_at FROM jobs WHERE id = ? AND pc = ?").bind(b.job, b.pc) : waiting(env, b.pc, t),
  ]);
  const j = found.results[0];
  if (b.job) {
    const before = was.results[0]?.seen_at ?? 0;
    // 앞서 물었을 때 이미 오래 조용했어야 끊는다. PC 가 잠들었다 깬 것이면 둘 다 멎어 있던 것이라 안 끊는다.
    const stop = !j || (ACTIVE.includes(j.state) && before - j.seen_at > SILENT);
    if (stop) log({ ev: "job_stop", job: b.job, why: j ? "silent" : "gone" });
    return { status: 200, body: { job: null, stop } };
  }
  return { status: 200, body: { job: await claim(env, b.pc, t, j), stop: false } };
}

// 놀고 있다는 PC 가 맡았던 작업은 끊긴 것이다(한 PC 에 일꾼은 하나). 오래 기다린 것부터.
const waiting = (env, pc, t) => env.DB.prepare(
  `SELECT id, title, mode, solution_type, problem_type, key_hash, attempts, done, tried_done, ${DOCS_SQL} FROM jobs
   WHERE state IN ${ACTIVE_SQL} AND created_at > ? AND (key_hash IS NULL OR pc = ? OR seen_at < ?) ORDER BY seen_at, rowid LIMIT 1`,
).bind(t - KEEP, pc, t - LOST);

async function claim(env, pc, t, first) {
  for (let i = 0; i < 10; i++) {
    const j = i ? await waiting(env, pc, t).first() : first;
    if (!j) return null;
    const attempts = j.done > j.tried_done ? 1 : j.attempts + 1;          // 나아가고 있으면 PC 를 몇 번 껐든 다시 센다
    if (attempts > MAX_ATTEMPTS) {
      await env.DB.prepare(
        `UPDATE jobs SET state = 'failed', error = 'stalled', key_hash = NULL, pc = NULL, finished_at = ? WHERE id = ? AND key_hash IS ? AND state IN ${ACTIVE_SQL}`,
      ).bind(t, j.id, j.key_hash).run();
      log({ ev: "stalled", job: j.id });
      continue;
    }
    const key = randomHex(32);
    const r = await env.DB.prepare(
      `UPDATE jobs SET key_hash = ?, pc = ?, attempts = ?, tried_done = MAX(tried_done, done), seen_at = ?
       WHERE id = ? AND key_hash IS ? AND state IN ${ACTIVE_SQL}`,
    ).bind(await sha256(key), pc, attempts, t, j.id, j.key_hash).run();
    if (r.meta.changes !== 1) continue;                                   // 그사이 지워졌거나 남이 가져감
    log({ ev: "claimed", job: j.id, attempts });
    const docs = docsOf(j), each = (k) => Object.fromEntries(docs.map((d) => [d.slot, d[k]]));
    return { job: j.id, key, title: j.title, mode: j.mode, files: { solution: j.solution_type, problem: j.problem_type || null }, names: each("name"), roles: each("role") };
  }
  return null;
}

/** PC 를 끄면서 하던 것을 내려놓는다. 일부러 끈 것이라 횟수에서 뺀다. */
export async function release(req, env) {
  const b = await ask(req);
  if (!b) return { status: 400, body: { error: "bad_body" } };
  await env.DB.batch([
    env.DB.prepare("UPDATE pcs SET seen_at = 0 WHERE id = ?").bind(b.pc),
    env.DB.prepare(
      `UPDATE jobs SET state = 'queued', key_hash = NULL, pc = NULL, attempts = MAX(attempts - 1, 0) WHERE id = ? AND pc = ? AND state IN ${ACTIVE_SQL}`,
    ).bind(b.job, b.pc),
  ]);
  return { status: 200, body: { ok: true } };
}
