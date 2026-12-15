// 상태 파일 자리와 쓰기. 모든 파일 권한 600, 폴더 700, 쓰기는 임시 파일 → rename(반쯤 쓴 파일을 읽지 않게).
import { chmodSync, existsSync, mkdirSync, readFileSync, readdirSync, realpathSync, renameSync, writeFileSync } from 'node:fs';
import { homedir, userInfo } from 'node:os';
import { dirname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { randomBytes, createHash } from 'node:crypto';

// 설치본(시험 폴더가 없는 판, install.sh 가 test 를 빼고 복사)은 자리를 환경 변수로 바꾸지 않는다(보안검토: 세션이 아무 폴더의
//   .claude/settings.local.json env 에 SC_HOME · SC_KEY_FILE 을 넣으면 그 폴더 세션의 훅 · sc verify 까지 그 값이 가서, 세션이 만든 키 · 기록으로
//   승인이 확인됐음). 설치본은 자기 폴더와 계정 홈(환경 변수 HOME 이 아닌 사용자 정보)만 쓰고, 저장소 판(시험)만 환경 변수를 따른다
//   계정 홈의 설치 자리(~/Agents/slack-conductor)에서 돌면 그 안에 test 폴더가 생겨도 설치본으로 봄
const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
export const USER_HOME = () => { try { return userInfo().homedir || homedir(); } catch { return homedir(); } };
const realOr = (p) => { try { return realpathSync(p); } catch { return p; } };
export const PINNED = !existsSync(join(ROOT, 'test')) || realOr(ROOT) === realOr(join(USER_HOME(), 'Agents', 'slack-conductor'));
export const HOME = () => (PINNED ? ROOT : process.env.SC_HOME || join(homedir(), 'Agents', 'slack-conductor'));
export const STATE = () => join(HOME(), 'state');
export const P = {
  bot: () => join(STATE(), 'bot.json'),
  log: () => join(STATE(), 'worker.log'),
  beat: () => join(STATE(), 'beat'), // 워커가 나가는 칸을 볼 때마다 고쳐 씀(sc 가 봇이 도는지 봄)
  threads: () => join(STATE(), 'threads'),
  thread: (ts) => join(STATE(), 'threads', ts),
  outbox: () => join(STATE(), 'outbox'),
  outboxDone: () => join(STATE(), 'outbox-done'),
  outboxFailed: () => join(STATE(), 'outbox-failed'),
  requests: () => join(STATE(), 'requests'),
  requestsDone: () => join(STATE(), 'requests-done'),
  approvals: () => join(STATE(), 'approvals'),
  approvalsUsed: () => join(STATE(), 'approvals-used'),
  files: () => join(STATE(), 'files'), // sc say --image 가 확인하고 복사해 둔 결과 이미지
  // 허용 창 · 질문 창(DESIGN.md 11장): 훅이 쓴 요청 → 봇이 쓴 서명 결정 → 훅이 한 번 쓰고 옮긴 것
  perms: () => join(STATE(), 'perms'),
  permsDone: () => join(STATE(), 'perms-done'),
  permsUsed: () => join(STATE(), 'perms-used'),
  // sc 가 결과를 못 보고 기다림을 끝낸 글 번호(봇이 늦게 막으면 보낸 탭에 알릴지 이 표시로 정함, 둘째 검토)
  waitEnded: () => join(STATE(), 'wait-ended'),
};
// 상태 폴더 기준 실제 경로(서명 · 확인이 링크 폴더 · /var 와 /private/var 차이에 흔들리지 않게)
// 서명에 넣는 상태 폴더 안 경로는 늘 / 로 가름(윈도우의 threads\… 를 threads/… 로, 맥은 그대로)
export const stateRel = (f) => relative(realpathSync(STATE()), realpathSync(f)).split(sep).join('/');
export const KEY_FILE = () => (PINNED ? join(USER_HOME(), '.slack-conductor.key') : process.env.SC_KEY_FILE || join(homedir(), '.slack-conductor.key'));

export function ensureDirs() {
  for (const d of [STATE(), P.threads(), P.outbox(), P.outboxDone(), P.outboxFailed(), P.requests(), P.requestsDone(), P.approvals(), P.approvalsUsed(), P.files(), P.perms(), P.permsDone(), P.permsUsed(), P.waitEnded()]) {
    mkdirSync(d, { recursive: true, mode: 0o700 });
    try { chmodSync(d, 0o700); } catch {}
  }
}

export function writeJson(file, obj) {
  writeText(file, JSON.stringify(obj, null, 2) + '\n');
}
// 바꿔 넣기: 윈도우는 다른 프로세스(백신 · 색인 · 막 연 다른 node)가 바꿔 넣을 파일을 잠깐 쥐면 rename 이 EPERM · EACCES · EBUSY 로
//   실패함(윈도우 시험: bot.json 바꿔 넣기 EPERM). 그때만 잠깐 기다렸다 다시(모두 1초 남짓). 맥은 그대로 한 번
const PAUSE = new Int32Array(new SharedArrayBuffer(4));
function replaceFile(from, to) {
  if (process.platform !== 'win32') return renameSync(from, to);
  for (let i = 0; ; i++) {
    try {
      return renameSync(from, to);
    } catch (e) {
      if (i >= 20 || !['EPERM', 'EACCES', 'EBUSY'].includes(e?.code)) throw e;
      Atomics.wait(PAUSE, 0, 0, 10 + i * 5);
    }
  }
}
export function writeText(file, text) {
  const tmp = `${file}.tmp-${process.pid}-${randomBytes(3).toString('hex')}`;
  writeFileSync(tmp, text, { mode: 0o600 });
  replaceFile(tmp, file);
}
export function writeBytes(file, bytes) {
  const tmp = `${file}.tmp-${process.pid}`;
  writeFileSync(tmp, bytes, { mode: 0o600 });
  replaceFile(tmp, file);
}
export function readJson(file, fallback = null) {
  try {
    return JSON.parse(readFileSync(file, 'utf8'));
  } catch {
    return fallback;
  }
}
// 폴더의 .json 만(임시 파일 · 숨김 파일 빼고), 이름 순
export function jsonFiles(dir) {
  if (!existsSync(dir)) return [];
  return readdirSync(dir).filter((f) => f.endsWith('.json') && !f.startsWith('.') && !f.includes('.tmp-')).sort().map((f) => join(dir, f));
}
// 옮기기(이미 옮겨졌으면 false: 두 번 누름 · 두 훅이 동시에 쓰려는 경우 하나만 이김)
export function claim(from, to) {
  try {
    replaceFile(from, to);
    return true;
  } catch {
    return false;
  }
}

export const TS_RE = /^\d{9,12}\.\d{6}$/;
export const ID_RE = /^[0-9a-f]{10}$/;
export const newId = () => randomBytes(5).toString('hex');
// 결과 글 본문 해시(지휘자 sc pass 가 검토한 그 본문일 때만 올리게, 2단계 첫 검토)
export const bodyHash = (b) => createHash('sha256').update(String(b ?? '')).digest('hex');
// 결과 글 + 붙일 이미지의 해시(통과는 본문과 이미지 둘 다 검토한 그대로일 때만). 이미지가 없으면 bodyHash 와 같음
export const resultHash = (o) => {
  const shas = Array.isArray(o?.images) ? o.images.map((x) => String(x?.sha || '')) : [];
  return shas.length ? createHash('sha256').update(`${String(o?.body ?? '')}\0images:${shas.join(',')}`).digest('hex') : bodyHash(o?.body);
};
