-- 창구 D1 표. 시각은 유닉스 초. 링크·기기·작업 열쇠는 전부 해시만 둔다.
CREATE TABLE IF NOT EXISTS links (
  id          TEXT PRIMARY KEY,
  link_hash   TEXT NOT NULL UNIQUE,
  device_hash TEXT UNIQUE,              -- 처음 연 기기. 비어 있으면 아직 아무도 안 엶
  created_at  INTEGER NOT NULL,
  bound_at    INTEGER,
  revoked_at  INTEGER
);
CREATE TABLE IF NOT EXISTS jobs (
  id            TEXT PRIMARY KEY,
  link_id       TEXT NOT NULL,
  title         TEXT NOT NULL,
  solution_type TEXT,                   -- hwpx | pdf
  problem_type  TEXT,
  mode          TEXT NOT NULL DEFAULT 'explain',   -- copy(글씨만 바꾸기) | explain(설명까지 더하기)
  state         TEXT NOT NULL,          -- uploading(창구 안에서만) queued reading writing building done failed limit stopped
  done          INTEGER NOT NULL DEFAULT 0,
  total         INTEGER NOT NULL DEFAULT 0,
  warnings      TEXT NOT NULL DEFAULT '[]',
  notice        TEXT NOT NULL DEFAULT '',
  error         TEXT NOT NULL DEFAULT '',
  remaining_usd REAL,
  has_note      INTEGER NOT NULL DEFAULT 0,
  has_pdf       INTEGER NOT NULL DEFAULT 0,
  key_hash      TEXT,                   -- 지금 맡은 PC 의 작업 열쇠. 비어 있으면 기다리는 중
  pc            TEXT,                   -- 맡은 PC
  attempts      INTEGER NOT NULL DEFAULT 0,   -- 나아가지 못한 채 잇달아 맡긴 횟수
  tried_done    INTEGER NOT NULL DEFAULT 0,   -- 앞서 맡길 때까지 만들어 둔 수
  created_at    INTEGER NOT NULL,
  seen_at       INTEGER NOT NULL,       -- 일꾼 소식이 마지막으로 온 때
  finished_at   INTEGER
);
CREATE INDEX IF NOT EXISTS jobs_link ON jobs (link_id, created_at);
CREATE INDEX IF NOT EXISTS jobs_created ON jobs (created_at);
CREATE INDEX IF NOT EXISTS jobs_state ON jobs (state);
-- 파일은 KV 에 있고 여기에는 어느 것이 최신인지만 적는다. KV 이름은 jobs/<job_id>/<name>/<rev>/<part>
CREATE TABLE IF NOT EXISTS files (
  job_id TEXT NOT NULL,
  name   TEXT NOT NULL,                 -- solution problem(넣은 차례) work.zip note.goodnotes note.pdf
  rev    TEXT NOT NULL,                 -- 올릴 때마다 새 값
  part   INTEGER NOT NULL,
  parts  INTEGER NOT NULL,              -- 이만큼 다 모여야 씀
  size   INTEGER NOT NULL,
  kind   TEXT NOT NULL DEFAULT '',      -- 올린 파일의 첫 조각에만 {k: hwpx|pdf, n: 올린 이름, r: 역할}(src/files.js)
  at     INTEGER NOT NULL,
  PRIMARY KEY (job_id, name, rev, part)
);
-- 변환하는 PC. 90초 안에 물었으면 켜져 있는 것으로 본다
CREATE TABLE IF NOT EXISTS pcs (
  id      TEXT PRIMARY KEY,
  seen_at INTEGER NOT NULL
);
