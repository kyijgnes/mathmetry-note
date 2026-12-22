// 파일 보관: Workers KV(값 하나 25MiB, 전체 1GB) + 어느 것이 최신인지는 D1 `files` 표.
// 올릴 때마다 새 이름으로 쓰고, 읽을 때는 D1 이 알려 준 이름만 연다. KV 는 다른 곳에서 잠깐 옛 값이나 「없음」을 줄 수 있어서다.
// 큰 파일은 보내는 쪽이 24MiB 씩 나눠 올린다: PUT …?rev=<16자리>&part=<0부터>&of=<몇 조각>. 다 모여야 새 것으로 친다.

import { now, parse, randomHex } from "./common.js";

export const DAY = 86400;
export const KEEP = 7 * DAY;                         // 올린 파일과 결과를 두는 기간
export const PART = 25 * 1024 * 1024;                // KV 값 하나의 상한
export const MAX_PARTS = 4;
const MAX_FILE = 90 * 1024 * 1024;
const ROOM = 800_000_000;                            // 새로 올리는 것은 여기까지. 나머지는 만드는 중인 노트가 쓸 자리

/**
 * 사람이 올린 파일의 `kind` 칸: {k: "hwpx"|"pdf", n: 올린 이름, r: 역할}. 표를 안 바꾸려고 한 칸에 담았다.
 * 역할: solution(해설지) problem(문제지) both(같이 든 것) unused(안 씀) broken(못 엶) "solution?"(해설지 자리에 더 넣은 것) ""(아직 모름).
 * 전에 올린 줄은 "hwpx" 처럼 글만 있다.
 */
export const DOCS_SQL = `(SELECT json_group_array(json_array(name, kind)) FROM files
  WHERE files.job_id = jobs.id AND part = 0 AND name IN ('solution', 'problem')) AS docs`;

export function docsOf(j) {
  const m = new Map(parse(j.docs, []).map(([slot, kind]) => [slot, kind[0] === "{" ? parse(kind, {}) : { k: kind }]));
  return ["solution", "problem"].filter((s) => m.has(s)).map((slot) => {
    const { k, n, r } = m.get(slot);
    return { slot, type: k || "", name: n || (slot === "solution" ? j.title : "문제지"), role: r || "" };
  });
}

/** 역할을 적는 문장들. 부른 쪽이 batch 에 넣는다. */
export const rolesSql = (env, id, roles) => (Object.entries(roles).map(([slot, r]) => env.DB.prepare(
  `UPDATE files SET kind = json_set(CASE WHEN json_valid(kind) THEN kind ELSE json_object('k', kind) END, '$.r', ?) WHERE job_id = ? AND name = ? AND part = 0`,
).bind(r, id, slot)));

export class StoreError extends Error {
  constructor(status, code) { super(code); this.status = status; this.code = code; }
}

// 새 작업을 받을 자리가 있나. 본문이 오기 전에 묻는다(큰 본문을 안 읽고 거절하면 브라우저에는 끊긴 것으로 보일 수 있음).
export const USED_SQL = "(SELECT COALESCE(SUM(size), 0) FROM files)";
export const hasRoom = (used, more = 0) => used + more <= ROOM;

export function partOf(req) {
  const q = new URL(req.url).searchParams;
  const rev = q.get("rev") ?? randomHex(8), part = Number(q.get("part") ?? 0), of = Number(q.get("of") ?? 1);
  if (!/^[0-9a-f]{16}$/.test(rev) || !Number.isInteger(part) || !Number.isInteger(of) || of < 1 || of > MAX_PARTS || part < 0 || part >= of) {
    throw new StoreError(400, "bad_part");
  }
  const len = req.headers.get("content-length");
  if (len === null || !req.body) throw new StoreError(411, "no_length");
  if (Number(len) === 0) throw new StoreError(400, "empty");
  if (Number(len) > PART) throw new StoreError(413, "too_large");
  return { rev, part, of, size: Number(len) };
}

/** 앞 몇 바이트만 보고 나머지는 그대로 흘려 넣는다. 무료 플랜은 한 번에 CPU 10ms 라 본문을 손대지 않는다. */
async function pour(env, key, body, size, expiration, look) {
  const reader = body.getReader({ mode: "byob" });
  const { value: head } = await reader.readAtLeast(Math.min(8, size), new Uint8Array(8));
  reader.releaseLock();
  const kind = look ? look(head || new Uint8Array()) : "";
  const { readable, writable } = new FixedLengthStream(size);
  const feed = async () => {
    const w = writable.getWriter();
    await w.write(head);
    w.releaseLock();
    await body.pipeTo(writable);
  };
  try {
    await Promise.all([env.FILES.put(key, readable, { expiration }), feed()]);
  } catch (e) {
    throw /limit exceeded/i.test(e?.message || "") ? new StoreError(507, "full_today") : new StoreError(503, "store");
  }
  return kind;
}

const drop = (env, keys) => Promise.all(keys.map((k) => env.FILES.delete(k).catch(() => {})));     // 못 지워도 기간이 되면 사라짐

/** 이 조각 말고 같은 파일로 이미 올라온 크기. 물음표 넷: 작업, 이름, rev, part */
export const MINE_SQL = "(SELECT COALESCE(SUM(size), 0) FROM files WHERE job_id = ? AND name = ? AND rev = ? AND part != ?)";

export function checkRoom(p, mine, used) {
  if (mine + p.size > MAX_FILE) throw new StoreError(413, "too_large");
  if (!hasRoom(used, p.size)) throw new StoreError(507, "full");
}

/**
 * 조각 하나(p = partOf)를 넣는다. 다 모였으면 앞의 것을 지우고 {complete: true, kind}.
 * guard = {sql, args}: 넣은 뒤에도 작업이 그대로인지 보는 조건. 아니면(지워졌거나 열쇠가 바뀜) 넣은 것을 거두고 null.
 * after(whole) = 같이 할 문장. whole = {sql, args} 는 다 모였는지 보는 조건.
 * D1 은 부를 때마다 CPU 를 1ms 안팎 쓴다(무료 플랜은 요청마다 10ms). 그래서 넣은 뒤의 일은 한 번에 보낸다.
 */
export async function store(req, env, job, name, guard, p, after, look) {
  const key = `jobs/${job.id}/${name}/${p.rev}/${p.part}`;
  const kind = await pour(env, key, req.body, p.size, job.created_at + KEEP + 3600, p.part === 0 ? look : null);
  const whole = {
    sql: "(SELECT COUNT(*) FROM files WHERE job_id = ? AND name = ? AND rev = ?) >= ?",
    args: [job.id, name, p.rev, p.of],
  };
  const [put, all] = await env.DB.batch([
    env.DB.prepare(
      `INSERT OR REPLACE INTO files (job_id, name, rev, part, parts, size, kind, at)
       SELECT ?, ?, ?, ?, ?, ?, ?, ? WHERE EXISTS (SELECT 1 FROM jobs WHERE ${guard.sql})`,
    ).bind(job.id, name, p.rev, p.part, p.of, p.size, kind, now(), ...guard.args),
    env.DB.prepare("SELECT rev, part, kind FROM files WHERE job_id = ? AND name = ?").bind(job.id, name),
    env.DB.prepare(`DELETE FROM files WHERE job_id = ? AND name = ? AND rev != ? AND ${whole.sql} AND EXISTS (SELECT 1 FROM jobs WHERE ${guard.sql})`)
      .bind(job.id, name, p.rev, ...whole.args, ...guard.args),
    after(whole),
  ]);
  if (!put.meta.changes) { await drop(env, [key]); return null; }
  const mine = all.results.filter((x) => x.rev === p.rev);
  if (mine.length < p.of) return { complete: false };
  const old = all.results.filter((x) => x.rev !== p.rev);
  if (old.length) await drop(env, old.map((x) => `jobs/${job.id}/${name}/${x.rev}/${x.part}`));
  return { complete: true, kind: mine.find((x) => x.part === 0).kind };
}

export const filesSql = (env, id, name) => env.DB.prepare(
  "SELECT rev, part, parts, size FROM files WHERE job_id = ? AND name = ? ORDER BY at DESC, part",
).bind(id, name);

/** 다 모인 파일을 연다(results = filesSql 의 줄). 없으면 null, 적혀 있는데 KV 가 아직 못 주면 StoreError 503(다시 부르면 됨). */
export async function read(env, id, name, results, waits = []) {
  const rev = results.find((x) => results.filter((y) => y.rev === x.rev).length === x.parts)?.rev;
  if (!rev) return null;
  const parts = results.filter((x) => x.rev === rev).sort((a, b) => a.part - b.part);      // 조각마다 올린 시각이 다르다
  const bodies = await Promise.all(parts.map(async (x) => {
    for (let i = 0; ; i++) {
      const b = await env.FILES.get(`jobs/${id}/${name}/${rev}/${x.part}`, { type: "stream", cacheTtl: 30 }).catch(() => null);
      if (b) return b;
      if (i >= waits.length) return null;
      await new Promise((r) => setTimeout(r, waits[i]));
    }
  }));
  if (bodies.includes(null)) {
    await Promise.all(bodies.map((b) => b?.cancel()));
    throw new StoreError(503, "not_yet");
  }
  const size = parts.reduce((n, x) => n + x.size, 0);
  if (bodies.length === 1) return { body: bodies[0], size };
  const { readable, writable } = new FixedLengthStream(size);
  const done = (async () => {
    for (const b of bodies) await b.pipeTo(writable, { preventClose: true });
    await writable.close();
  })().catch((e) => writable.abort(e).catch(() => {}));
  return { body: readable, size, done };
}

/** 작업과 그 파일을 전부 지운다. 줄을 먼저 지워야 올리던 것이 다시 안 들어온다. */
export async function purge(env, id) {
  const [, { results }] = await env.DB.batch([
    env.DB.prepare("DELETE FROM jobs WHERE id = ?").bind(id),
    env.DB.prepare("DELETE FROM files WHERE job_id = ? RETURNING name, rev, part").bind(id),
  ]);
  await drop(env, results.map((x) => `jobs/${id}/${x.name}/${x.rev}/${x.part}`));
}
