// 받는 사람 손풀이 도구의 창구: 화면 한 장, 링크·기기 확인, 파일 보관(KV), 작업 줄(D1), PC 일꾼과 주고받기.
// 열쇠가 안 맞는 요청은 무엇이 틀렸는지 알려 주지 않고 전부 같은 404 로 답한다.

import { ACTIVE_SQL, FINAL, log, now, parse, randomHex, sha256 } from "./common.js";
import { DAY, DOCS_SQL, KEEP, MINE_SQL, StoreError, USED_SQL, checkRoom, docsOf, filesSql, hasRoom, partOf, purge, read, rolesSql, store } from "./files.js";
import { LOST, page } from "./page.js";
import { PC_SQL, isOn, isPc, next, release } from "./pc.js";

const COOKIE = "__Host-note";
const COOKIE_AGE = 400 * DAY;                 // 브라우저가 받아 주는 가장 긴 기간
const TYPES = {
  "note.goodnotes": "application/octet-stream",
  "note.pdf": "application/pdf",
};

const SAFE = {
  "cache-control": "no-store",
  "x-content-type-options": "nosniff",
  "x-robots-tag": "noindex, nofollow",
  "referrer-policy": "same-origin",
};

function json(status, body, headers = {}) {
  return new Response(JSON.stringify(body), {
    status, headers: { "content-type": "application/json; charset=utf-8", ...SAFE, ...headers },
  });
}

// 언제나 같은 글이라 nonce 대신 스타일의 해시를 적어 둔다. 스타일을 고치면 시험이 새 값을 알려 준다.
const missing = () => new Response(LOST, {
  status: 404, headers: {
    "content-type": "text/html; charset=utf-8",
    "content-security-policy": "default-src 'none'; style-src 'sha256-EuGMTjvqSuJYTKnCrVHI+Zr58otGZ99W/u16AWgq7io='; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    ...SAFE,
  },
});

// ── 링크와 기기 ──────────────────────────────────────────

function cookieOf(req) {
  for (const part of (req.headers.get("cookie") || "").split(";")) {
    const i = part.indexOf("=");
    if (i > 0 && part.slice(0, i).trim() === COOKIE) return part.slice(i + 1).trim();
  }
  return "";
}

const setCookie = (secret) => `${COOKIE}=${secret}; Path=/; Max-Age=${COOKIE_AGE}; HttpOnly; Secure; SameSite=Lax`;

// D1 은 부를 때마다 CPU 를 1ms 안팎 쓰고 무료 플랜은 요청마다 10ms 다. 그래서 기기 확인을 따로 하지 않고
// 하려는 물음에 LINK_SQL 로 끼우거나 batch 로 같이 보낸다. 시험 「왕복」이 요청마다 부르는 횟수를 지킨다.
const LINK_SQL = "(SELECT id FROM links WHERE device_hash = ? AND revoked_at IS NULL)";

/** 쿠키의 해시. 쿠키가 없거나 꼴이 다르면 null. 맞는 기기인지는 D1 이 가린다. */
async function deviceHash(req) {
  const secret = cookieOf(req);
  return /^[0-9a-f]{64}$/.test(secret) ? sha256(secret) : null;
}

const deviceSql = (env, hash) => env.DB.prepare(`SELECT ${LINK_SQL} AS id, ${USED_SQL} AS used`).bind(hash);

async function device(req, env) {
  const hash = await deviceHash(req);
  return hash && env.DB.prepare("SELECT id FROM links WHERE device_hash = ? AND revoked_at IS NULL").bind(hash).first();
}

const linkOf = async (env, token) => env.DB.prepare(
  "SELECT id, device_hash FROM links WHERE link_hash = ? AND revoked_at IS NULL",
).bind(await sha256(token)).first();

// 링크를 여는 것(GET)만으로는 묶지 않는다. 메신저가 미리보기를 만들려고 먼저 열기 때문이다.
async function openLink(req, env, token) {
  const link = await linkOf(env, token);
  if (!link) return missing();
  if (!link.device_hash) return html(env, "first");
  const dev = await device(req, env);
  return dev?.id === link.id ? new Response(null, { status: 302, headers: { location: "/", ...SAFE } }) : missing();
}

async function bindLink(req, env, token) {
  const link = await linkOf(env, token);
  if (!link) return missing();
  if (link.device_hash) return (await device(req, env))?.id === link.id ? json(200, { ok: true }) : missing();
  const secret = randomHex(32);
  const r = await env.DB.prepare(
    "UPDATE links SET device_hash = ?, bound_at = ? WHERE id = ? AND device_hash IS NULL AND revoked_at IS NULL",
  ).bind(await sha256(secret), now(), link.id).run();
  if (r.meta.changes !== 1) return missing();
  log({ ev: "bound", link: link.id });
  return json(200, { ok: true }, { "set-cookie": setCookie(secret) });
}

function html(env, mode, headers = {}) {
  const nonce = randomHex(16);
  return new Response(page({ mode, nonce, sender: env.SENDER || "", source: env.SOURCE_URL || "" }), {
    headers: {
      "content-type": "text/html; charset=utf-8",
      "content-security-policy":
        `default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'; img-src data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`,
      ...SAFE, ...headers,
    },
  });
}

// ── 허브의 남은 한도 ─────────────────────────────────────

/** @returns {{status: "ok"|"limit"|"daily_cap"|"stopped"|"expired"|"unknown", remaining_usd: number|null}} */
async function hubMe(env) {
  const none = { status: "unknown", remaining_usd: null };
  if (!env.MATHMETRY_HUB_URL || !env.MATHMETRY_HUB_TOKEN) return none;
  try {
    const r = await fetch(env.MATHMETRY_HUB_URL.replace(/\/+$/, "") + "/v1/hub/me", {
      headers: { authorization: `Bearer ${env.MATHMETRY_HUB_TOKEN}` }, signal: AbortSignal.timeout(5000),
    });
    if (r.status === 401) return { status: "expired", remaining_usd: null };
    if (!r.ok) return none;
    const b = await r.json();
    const left = Number.isFinite(b.remaining_usd) ? b.remaining_usd : null;
    let status = "ok";
    if (b.status === "expired") status = "expired";
    else if (b.status !== "active") status = "stopped";
    else if (left !== null && left <= 0) status = "limit";
    else if (b.daily_cap_reached) status = "daily_cap";
    return { status, remaining_usd: left };
  } catch {
    return none;
  }
}

const canRun = (h) => h.status === "ok" || h.status === "unknown";

// ── 받는 사람 화면이 부르는 것 ────────────────────────────────

const JOB_COLUMNS = "id, title, mode, state, done, total, warnings, notice, error, has_note, has_pdf, created_at, link_id, " + DOCS_SQL + ", " + PC_SQL;
// 사람이 고르거나 더 넣어야 이어 가는 멈춤(state 'stopped')
const CHECKS = ["need_solution", "choose", "two_solutions"];
const CHECKS_SQL = "('need_solution','choose','two_solutions')";

function publicJob(j) {
  return {
    id: j.id, title: j.title, mode: j.mode, state: j.state, done: j.done, total: j.total, warnings: parse(j.warnings, []), files: docsOf(j), notice: j.notice, error: j.error,
    pc: isOn(j.pc_at), note: !!j.has_note, pdf: !!j.has_pdf, created_at: j.created_at, expires_at: j.created_at + KEEP,
  };
}

const myJobSql = (env, dev, id) => env.DB.prepare(
  `SELECT ${JOB_COLUMNS} FROM jobs WHERE id = ? AND link_id = ${LINK_SQL} AND created_at > ?`,
).bind(id, dev, now() - KEEP);
const myJob = (env, dev, id) => myJobSql(env, dev, id).first();

async function home(env, dev) {
  const [link, jobs] = await env.DB.batch([
    env.DB.prepare(`SELECT ${LINK_SQL} AS id`).bind(dev),
    env.DB.prepare(
      `SELECT ${JOB_COLUMNS} FROM jobs WHERE link_id = ${LINK_SQL} AND state != 'uploading' AND created_at > ?
       ORDER BY created_at DESC, rowid DESC LIMIT 100`,
    ).bind(dev, now() - KEEP),
  ]);
  if (!link.results[0].id) return missing();
  return json(200, { limit: await hubMe(env), jobs: jobs.results.map(publicJob) });
}

const clean = (t) => String(t).replace(/[\u0000-\u001f\u007f\\/:*?"<>|]/g, " ").replace(/\s+/g, " ").trim().slice(0, 120);

async function newJob(req, env, dev) {
  const link = await deviceSql(env, dev).first();
  if (!link.id) return missing();
  let title = "", mode = "explain";
  try {
    const body = await req.json();
    title = String(body?.title ?? "");
    mode = body?.mode ?? mode;                       // 안 보내면(옛 화면) 설명까지 더하기
  } catch { return json(400, { error: "bad_body" }); }
  if (mode !== "copy" && mode !== "explain") return json(400, { error: "bad_mode" });
  if (!hasRoom(link.used)) return json(507, { error: "full" });
  title = clean(title) || "해설지";
  const id = randomHex(16);
  await env.DB.prepare(
    "INSERT INTO jobs (id, link_id, title, mode, state, created_at, seen_at) VALUES (?, ?, ?, ?, 'uploading', ?, ?)",
  ).bind(id, link.id, title, mode, now(), now()).run();
  return json(201, { id });
}

/** 확장자가 아니라 앞머리로 가른다. hwpx 는 zip 이다. */
function kindOf(b) {
  const at = (...x) => x.every((v, i) => b[i] === v);
  if (at(0x50, 0x4b, 0x03, 0x04)) return "hwpx";
  if (at(0x25, 0x50, 0x44, 0x46)) return "pdf";
  if (at(0xd0, 0xcf, 0x11, 0xe0)) return "hwp";
  return "";
}

function nameOf(req) {
  try { return clean(decodeURIComponent(req.headers.get("x-name") || "")); } catch { return ""; }
}

/** slot 은 넣은 차례일 뿐이다. 해설지인지 문제지인지는 PC 가 가린다. 멈춘 작업에 더 넣은 것은 해설지로 넣은 것이다. */
async function upload(req, env, dev, id, slot) {
  let p = null, wrong = null;
  try { p = partOf(req); } catch (e) { wrong = e; }              // 남의 요청이면 이것 말고 404 로 답한다
  const job = await env.DB.prepare(
    `SELECT id, state, error, created_at, ${MINE_SQL} AS mine, ${USED_SQL} AS used FROM jobs WHERE id = ? AND link_id = ${LINK_SQL} AND created_at > ?`,
  ).bind(id, slot, p?.rev ?? "", p?.part ?? 0, id, dev, now() - KEEP).first();
  if (!job) return missing();
  const more = job.state === "stopped" && CHECKS.includes(job.error);
  if (job.state !== "uploading" && !more) return json(409, { error: "already_started" });
  const open = `id = ? AND (state = 'uploading' OR (state = 'stopped' AND error IN ${CHECKS_SQL}))`;
  const look = (head) => {
    const kind = kindOf(head);
    if (kind !== "hwpx" && kind !== "pdf") throw new StoreError(415, kind === "hwp" ? "hwp" : "bad_type");
    return JSON.stringify({ k: kind, n: nameOf(req), r: more ? "solution?" : "" });
  };
  if (wrong) throw wrong;
  checkRoom(p, job.mine, job.used);
  const typed = (whole) => env.DB.prepare(
    `UPDATE jobs SET ${slot}_type = (SELECT json_extract(kind, '$.k') FROM files WHERE job_id = ? AND name = ? AND rev = ? AND part = 0) WHERE ${open} AND ${whole.sql}`,
  ).bind(id, slot, p.rev, id, ...whole.args);
  const r = await store(req, env, job, slot, { sql: open, args: [id] }, p, typed, look);
  if (!r) return missing();                                     // 올리는 사이에 지워짐
  if (!r.complete) return json(202, {});
  return json(200, { type: parse(r.kind, {}).k });
}

const ROLES = ["solution", "problem", "both", "unused", "broken", ""];
function rolesOf(v) {
  const out = Object.fromEntries(["solution", "problem"].filter((s) => ROLES.includes(v?.[s])).map((s) => [s, v[s]]));
  return Object.keys(out).length ? out : null;
}

/** 처음 시작과 이어서 만들기. from 은 넘어올 수 있는 상태들. 한 링크에 도는 작업은 하나뿐이다. */
async function begin(req, env, dev, id, from) {
  const job = await myJob(env, dev, id);
  if (!job) return missing();
  const picked = job.state === "stopped" && CHECKS.includes(job.error) ? rolesOf((await req.json().catch(() => null))?.roles) : null;
  const hub = await hubMe(env);
  if (!canRun(hub)) return json(402, { error: hub.status, limit: hub });
  const marks = from.map(() => "?").join(",");
  const done = await env.DB.batch([
    ...(picked ? rolesSql(env, id, picked) : []),               // 화면에서 사람이 고른 것
    env.DB.prepare(
      `UPDATE jobs SET state = 'queued', error = '', notice = '', attempts = 0, tried_done = 0, key_hash = NULL, pc = NULL, finished_at = NULL, seen_at = ?
       WHERE id = ? AND link_id = ? AND solution_type IS NOT NULL AND state IN (${marks})
         AND NOT EXISTS (SELECT 1 FROM jobs WHERE link_id = ? AND state IN ${ACTIVE_SQL})`,
    ).bind(now(), id, job.link_id, ...from, job.link_id),
    myJobSql(env, dev, id),
  ]);
  if (done.at(-2).meta.changes !== 1) return json(409, { error: "busy" });
  log({ ev: "start", job: id });
  return json(202, publicJob(done.at(-1).results[0]));
}

// 줄이 지워지면 도는 일꾼이 그때부터 404 를 받고, PC 가 다음에 물을 때 멈추라는 답을 받는다.
async function remove(env, dev, id) {
  if (!(await myJob(env, dev, id))) return missing();
  await purge(env, id);
  log({ ev: "deleted", job: id });
  return json(200, { ok: true });
}

async function download(env, ctx, dev, id, name) {
  const [mine, files] = await env.DB.batch([myJobSql(env, dev, id), filesSql(env, id, name)]);
  const job = mine.results[0];
  if (!job || job.state !== "done") return missing();
  const o = await read(env, id, name, files.results, [1000, 2000, 4000]);
  if (!o) return missing();
  if (o.done) ctx.waitUntil(o.done);
  const file = `${job.title} 손풀이${name.slice(name.lastIndexOf("."))}`;
  const encoded = encodeURIComponent(file).replace(/['()*]/g, (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase());
  return new Response(o.body, {
    headers: {
      ...SAFE, "content-type": TYPES[name], "content-length": String(o.size),
      "content-disposition": `attachment; filename="note${name.slice(name.lastIndexOf("."))}"; filename*=UTF-8''${encoded}`,
    },
  });
}

// ── PC 일꾼이 부르는 것 ───────────────────────────────

async function keyOf(req) {
  const a = req.headers.get("authorization") || "";
  return a.startsWith("Bearer ") && a.length >= 20 ? sha256(a.slice(7).trim()) : null;
}

async function workerJob(req, env, id) {
  const key = await keyOf(req);
  return key && env.DB.prepare("SELECT id, state, key_hash, has_note, created_at FROM jobs WHERE id = ? AND key_hash = ?").bind(id, key).first();
}

async function workerGet(req, env, ctx, id, name) {
  const key = await keyOf(req);
  if (!key) return missing();
  const [seen, files] = await env.DB.batch([
    env.DB.prepare("UPDATE jobs SET seen_at = ? WHERE id = ? AND key_hash = ?").bind(now(), id, key),
    filesSql(env, id, name),
  ]);
  if (!seen.meta.changes) return missing();
  const o = await read(env, id, name, files.results);
  if (!o) return missing();
  if (o.done) ctx.waitUntil(o.done);
  return new Response(o.body, {
    headers: { ...SAFE, "content-type": "application/octet-stream", "content-length": String(o.size) },
  });
}

async function workerPut(req, env, id, name) {
  const job = await workerJob(req, env, id);
  if (!job) return missing();
  if (FINAL.includes(job.state)) return json(409, { error: "finished" });
  const p = partOf(req), flag = { "note.goodnotes": "has_note", "note.pdf": "has_pdf" }[name];
  const seen = (whole) => env.DB.prepare(`UPDATE jobs SET seen_at = ?${flag ? `, ${flag} = MAX(${flag}, ${whole.sql})` : ""} WHERE id = ? AND key_hash = ?`)
    .bind(now(), ...(flag ? whole.args : []), id, job.key_hash);
  const r = await store(req, env, job, name, { sql: "id = ? AND key_hash = ?", args: [id, job.key_hash] }, p, seen);
  if (!r) return missing();                                     // 올리는 사이에 지워졌거나 열쇠가 바뀜
  return json(200, { ok: true });
}

const REPORTED = ["reading", "writing", "building", ...FINAL];
const count = (v) => (Number.isInteger(v) && v >= 0 && v < 10000 ? v : null);

async function workerProgress(req, env, id) {
  const job = await workerJob(req, env, id);
  if (!job) return missing();
  let b;
  try { b = await req.json(); } catch { return json(400, { error: "bad_body" }); }
  if (!REPORTED.includes(b?.state)) return json(400, { error: "bad_state" });
  if (FINAL.includes(job.state)) return json(200, { state: job.state });      // 답을 못 받아 다시 보낸 것
  const roles = rolesOf(b.roles);
  let { state } = b;
  let error = typeof b.error === "string" ? b.error.slice(0, 40) : "";
  if (state === "done" && !job.has_note) { state = "failed"; error = "no_note"; }
  if (state === "failed" && error === "daily_cap") state = "limit";            // 하루 상한도 화면에서는 한도 참
  // 읽는 동안의 수는 쪽수라서, 읽다가 멎으면 「몇 문항까지」로 남기지 않는다.
  const pages = job.state === "reading" && FINAL.includes(state) && state !== "done";
  const warnings = Array.isArray(b.warnings)
    ? JSON.stringify(b.warnings.slice(0, 300).map((w) => ({
      item: String(w?.item ?? "").slice(0, 20), text: String(w?.text ?? "").slice(0, 200),
    })))
    : null;
  const r = (await env.DB.batch([...(roles ? rolesSql(env, id, roles) : []), env.DB.prepare(
    `UPDATE jobs SET state = ?, done = COALESCE(?, done), total = COALESCE(?, total), warnings = COALESCE(?, warnings),
            title = COALESCE(?, title), notice = COALESCE(?, notice), error = ?, remaining_usd = COALESCE(?, remaining_usd), seen_at = ?, finished_at = ?
     WHERE id = ? AND key_hash = ? AND state IN ${ACTIVE_SQL}`,
  ).bind(state, pages ? 0 : count(b.done), pages ? 0 : count(b.total), warnings, clean(b.title ?? "") || null, typeof b.notice === "string" ? b.notice.slice(0, 200) : null,
    error, Number.isFinite(b.remaining_usd) ? b.remaining_usd : null, now(), FINAL.includes(state) ? now() : null,
    id, job.key_hash)])).at(-1);
  if (r.meta.changes !== 1) return missing();
  if (FINAL.includes(state)) log({ ev: "finished", job: id, state, error: error || undefined, items: count(b.total) ?? undefined });
  return json(200, { state });
}

// ── 기간이 지난 작업 지우기 ──────────────────────────────

// KV 의 값은 기간이 되면 저절로 사라진다. 여기서는 줄을 지우고, 올리다 만 것은 하루 만에 거둔다. 남은 것은 다음 시간에.
export async function sweep(env) {
  const t = now();
  const { results } = await env.DB.prepare(
    "SELECT id FROM jobs WHERE created_at <= ? OR (state = 'uploading' AND created_at <= ?) LIMIT 20",
  ).bind(t - KEEP, t - DAY).all();
  for (const j of results) await purge(env, j.id);
  if (results.length) log({ ev: "sweep", n: results.length });
}

// ── 길잡이 ───────────────────────────────────────────────

async function route(req, env, ctx) {
  const url = new URL(req.url);
  const p = url.pathname;
  const get = req.method === "GET";
  const post = req.method === "POST";
  let m;

  if ((m = p.match(/^\/worker\/jobs\/([0-9a-f]{32})\/(.+)$/))) {
    const [, id, rest] = m;
    if (post && rest === "progress") return workerProgress(req, env, id);
    if (get && /^files\/(solution|problem|work\.zip)$/.test(rest)) return workerGet(req, env, ctx, id, rest.slice(6));
    if (req.method === "PUT" && /^files\/(note\.goodnotes|note\.pdf|work\.zip)$/.test(rest)) return workerPut(req, env, id, rest.slice(6));
    return missing();
  }
  if (post && (p === "/pc/next" || p === "/pc/release")) {
    if (!(await isPc(req, env))) return missing();
    const r = await (p === "/pc/next" ? next : release)(req, env);
    return json(r.status, r.body);
  }

  // 다른 사이트의 화면이 이 기기의 쿠키로 무엇을 바꾸지 못하게 한다.
  const origin = req.headers.get("origin");
  if (!get && origin && origin !== url.origin) return missing();

  if ((m = p.match(/^\/l\/([A-Za-z0-9_-]{43})(\/start)?$/))) {
    if (get && !m[2]) return openLink(req, env, m[1]);
    if (post && m[2]) return bindLink(req, env, m[1]);
    return missing();
  }

  const dev = await deviceHash(req);
  if (!dev) return missing();
  if (get && p === "/") return (await device(req, env)) ? html(env, "app", { "set-cookie": setCookie(cookieOf(req)) }) : missing();     // 열 때마다 기간을 늘림
  if (get && p === "/api/home") return home(env, dev);
  if (post && p === "/api/jobs") return newJob(req, env, dev);
  if ((m = p.match(/^\/api\/jobs\/([0-9a-f]{32})(?:\/(.+))?$/))) {
    const [, id, rest] = m;
    if (!rest && get) {
      const job = await myJob(env, dev, id);
      return job ? json(200, publicJob(job)) : missing();
    }
    if (!rest && req.method === "DELETE") return remove(env, dev, id);
    if (req.method === "PUT" && (rest === "solution" || rest === "problem")) return upload(req, env, dev, id, rest);
    if (post && rest === "start") return begin(req, env, dev, id, ["uploading"]);
    if (post && rest === "resume") return begin(req, env, dev, id, ["failed", "limit", "stopped"]);
    if (get && (rest === "note.goodnotes" || rest === "note.pdf")) return download(env, ctx, dev, id, rest);
  }
  return missing();
}

export default {
  async fetch(req, env, ctx) {
    try {
      return await route(req, env, ctx);
    } catch (e) {
      if (e instanceof StoreError) return json(e.status, { error: e.code });
      log({ ev: "crash", err: e?.name || "Error" });
      return json(500, { error: "internal" });
    }
  },
  async scheduled(_event, env) {
    await sweep(env);
  },
};
