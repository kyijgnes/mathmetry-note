// 새 링크 만들기: node 링크.mjs [--remote --주소 https://창구주소]
// 링크 값은 이 창에만 한 번 보이고 DB 에는 해시만 들어간다. 채팅·문서·커밋에 옮기지 않는다.
// 기본은 로컬 DB(wrangler dev). --remote 는 실제 DB 에 쓰므로 사용자가 직접 돌린다.
import { createHash, randomBytes } from "node:crypto";
import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";

const 인자 = process.argv.slice(2);
const remote = 인자.includes("--remote");
const 자리 = 인자.indexOf("--주소");
const 주소 = 자리 >= 0 ? 인자[자리 + 1] : remote ? "" : "http://localhost:8787";
if (!/^https?:\/\/[^/]+$/.test(주소 || "")) { console.error("--주소 https://… 가 있어야 함(끝에 / 없이)"); process.exit(2); }

const 값 = randomBytes(32).toString("base64url");
const id = randomBytes(4).toString("hex");
const hash = createHash("sha256").update(값).digest("hex");
const sql = `INSERT INTO links (id, link_hash, created_at) VALUES ('${id}', '${hash}', ${Math.floor(Date.now() / 1000)})`;
const wrangler = path.join(path.dirname(createRequire(import.meta.url).resolve("wrangler/package.json")), "bin", "wrangler.js");
const r = spawnSync(process.execPath, [wrangler, "d1", "execute", "mathmetry-note-web", remote ? "--remote" : "--local", "--command", sql],
  { cwd: path.dirname(fileURLToPath(import.meta.url)), encoding: "utf8" });
if (r.status !== 0) { console.error(r.stderr || r.stdout); process.exit(1); }
console.log(`줄 번호 ${id}\n${주소}/l/${값}`);
