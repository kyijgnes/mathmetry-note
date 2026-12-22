// 실제 창구가 요청마다 쓴 CPU 를 잰다. `node 재기.mjs [초=60]`. 보기만 하고 아무것도 바꾸지 않는다.
// 주소에 든 링크와 작업 값은 가려서 적는다.
import { spawn, execFileSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const 초 = Number(process.argv[2] || 60), 목표 = 7;
const 여기 = path.dirname(fileURLToPath(import.meta.url));
const p = spawn(process.execPath, [path.join(여기, "node_modules/wrangler/bin/wrangler.js"), "tail", "mathmetry-note-web", "--format", "json"],
  { cwd: 여기, stdio: ["ignore", "pipe", "inherit"] });
const 표 = new Map();
let 글 = "";
p.stdout.setEncoding("utf8").on("data", (d) => {
  글 += d;
  for (let m; (m = 글.match(/\r?\n\}\r?\n/)); 글 = 글.slice(m.index + m[0].length)) {
    const o = JSON.parse(글.slice(글.indexOf("{"), m.index + m[0].length)), q = o.event?.request;
    const 이름 = q ? `${q.method} ${new URL(q.url).pathname.replace(/REDACTED|[A-Za-z0-9_-]{30,}/g, "*")} ${o.event.response?.status ?? ""}` : "정리(cron)";
    표.set(이름, [...(표.get(이름) || []), { cpu: o.cpuTime, 탈: o.outcome !== "ok" }]);
  }
});
await Promise.race([new Promise((r) => setTimeout(r, 초 * 1000)), new Promise((r) => p.once("exit", r))]);
if (p.exitCode !== null) { console.error("wrangler tail 이 먼저 끝남"); process.exit(1); }
if (process.platform === "win32") execFileSync("taskkill", ["/T", "/F", "/PID", String(p.pid)], { stdio: "ignore" }); else p.kill();
for (const [이름, 줄] of [...표].sort((a, b) => Math.max(...b[1].map((x) => x.cpu)) - Math.max(...a[1].map((x) => x.cpu)))) {
  const c = 줄.map((x) => x.cpu), 최고 = Math.max(...c), 탈 = 줄.filter((x) => x.탈).length;
  console.log(`${이름} · ${c.length}건 · 평균 ${(c.reduce((a, b) => a + b, 0) / c.length).toFixed(1)}ms · 최고 ${최고}ms${최고 > 목표 ? " ← 넘음" : ""}${탈 ? ` · 실패 ${탈}` : ""}`);
}
if (!표.size) console.log("그동안 요청이 없었음");
process.exit(0);
