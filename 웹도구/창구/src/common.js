// 창구와 깨우기가 같이 쓰는 작은 도구.

export const ACTIVE = ["queued", "reading", "writing", "building"];
export const FINAL = ["done", "failed", "limit", "stopped"];
export const ACTIVE_SQL = "('queued','reading','writing','building')";

export const now = () => Math.floor(Date.now() / 1000);

export async function sha256(text) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return hex(new Uint8Array(buf));
}

export const hex = (bytes) => [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
export const randomHex = (n) => hex(crypto.getRandomValues(new Uint8Array(n)));

// 기록에는 작업 번호·상태·수만 남긴다. 링크·쿠키·열쇠·파일 이름은 안 남긴다.
export function log(event) {
  console.log(JSON.stringify(event));
}
export function parse(text, or) {
  try { return JSON.parse(text) ?? or; } catch { return or; }
}
