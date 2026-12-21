// 시험 준비: 진짜 슬랙 · Orca · 휴지통 · launchctl · 홈 폴더에 닿지 않게 모든 경로를 임시 폴더로 돌린다.
// 이 파일은 worker 등을 import 하기 전에 불러야 한다(모듈이 읽는 환경 변수를 먼저 정함).
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { randomBytes } from 'node:crypto';
import { afterEach } from 'node:test';
import { sentencesOf } from '../bot/lib/tidy.mjs';

const here = dirname(fileURLToPath(import.meta.url));
export const ROOT = join(here, '..');
export const T = mkdtempSync(join(tmpdir(), 'sc-test-'));
export const OWNER = 'UOWNER0001';
export const CHANNEL = 'GCHAN00001';
export const CONDUCTOR_DIR = join(T, 'orca', 'projects', 'claude-agents');
export const WORK_DIR = join(T, 'orca', 'projects', 'other');
export const NOTIFIER_DIR = join(T, 'orca', 'workspaces', 'claude-agents', '알림'); // 설정에 없으면 봇이 지휘자 폴더에서 이 자리를 셈
export const ORCA_STATE = join(T, 'orca-state.json');
mkdirSync(CONDUCTOR_DIR, { recursive: true });
mkdirSync(WORK_DIR, { recursive: true });
mkdirSync(NOTIFIER_DIR, { recursive: true });

Object.assign(process.env, {
  HOME: T,
  SC_HOME: join(T, 'Agents', 'slack-conductor'),
  SC_KEY_FILE: join(T, '.slack-conductor.key'),
  SC_TOKEN_FILE: join(T, '.slack-conductor.env'),
  SC_SLACK_MOCK: '1',
  SC_NO_CAFFEINATE: '1',
  SC_ORCA_BIN: join(here, 'fake-orca.mjs'),
  FAKE_ORCA_STATE: ORCA_STATE,
  SC_SEND_GAP_MS: '5',
  SC_SEND_CHECK_MS: '5',
  SC_SEND_SETTLE_MS: '5',
  SC_SEND_LOOK_MS: '5',
  SC_SEND_CONFIRM_MS: '5',
  SC_WAIT_MS: '300',
  SC_VOICE_CHECK: '0', // 말투 검사는 voice 시험에서만 켬(옛 꼴 글로 다른 기능을 보는 시험)
  SC_PLAIN_CHECK: '0', // 워커의 글 검사(개발 말)도 그 시험에서만 켬
  SC_FOLLOW_CHECK: '0', // 할 일 따라 하기 꼴 검사도 todo 시험에서만 켬
  SC_WORDS_CHECK: '0', // 지은 말 검사도 words 시험에서만 켬(맥의 adm 낱말표가 늘어도 다른 시험이 안 깨지게)
  SC_TRASH: join(T, '.Trash'),
  SC_PROJECTS_DIR: join(T, '.claude', 'projects'), // Orca 쪽 답 맞추기가 읽는 대화 기록(가짜만)
});
if (!process.env.SC_ORCA_BIN.includes('fake-orca')) throw new Error('가짜 orca 가 아님');
mkdirSync(process.env.SC_HOME, { recursive: true });
writeFileSync(process.env.SC_KEY_FILE, randomBytes(32).toString('hex') + '\n', { mode: 0o600 });
writeFileSync(join(process.env.SC_HOME, 'config.json'), JSON.stringify({ ownerUserId: OWNER, team: 'T1', channel: CHANNEL, conductor: { worktree: CONDUCTOR_DIR, title: '' }, dutyGraceSec: 0, verbatim: false, carry: false })); // 당번 기다림은 perm 시험 하나에서만 켬
// verbatim: false = 원문 스위치를 켠 판에서도 옛 시험은 고정 줄 길을 봄(원문 길은 screen.test 가 켜서 봄)

export const CONDUCTOR = { handle: 'term_conductor01', worktreePath: CONDUCTOR_DIR, title: '지휘자', connected: true, writable: true, agentIdentity: 'claude', orphaned: false };
export const WORKER = { handle: 'term_worker00001', worktreePath: WORK_DIR, title: '일하는 세션', connected: true, writable: true, agentIdentity: 'claude', orphaned: false };
// 알림판 세션(지휘자 - 알림 탭): 지휘자 말고 사용자에게 새 글을 낼 수 있는 탭
export const NOTIFIER = { handle: 'term_notifier01', worktreePath: NOTIFIER_DIR, title: '지휘자 - 알림', connected: true, writable: true, agentIdentity: 'claude', orphaned: false };
export const IDLE = ['● 앞 대화', '', '─'.repeat(40), '❯ ', '─'.repeat(40), '  ⏵⏵ bypass permissions on (shift+tab to cycle)'];
export const BUSY = ['✻ Working… (esc to interrupt)', ...IDLE];
// 줄을 넣지 않고 기다리는 화면(실측 꼴): 허용 창이 입력 칸 자리를 차지함 · 입력 칸에 사람이 쓰던 글. 일하는 중(BUSY)은 기다리지 않고 넣음
export const HOLD = ['● 앞 대화', '─'.repeat(40), ' Bash command', ' Do you want to proceed?', ' ❯ 1. Yes', '   2. No', ' Esc to cancel · Tab to amend', `${'─'.repeat(30)} 지휘자 ─`];
export const TYPING = ['● 앞 대화', '─'.repeat(40), '❯ 사용자가 쓰던 글', '─'.repeat(40), '  ⏵⏵ bypass permissions on'];

// orca worktree ps 의 세션 상태(「어디까지 했어?」 답). 지휘자는 쉬는 중, 일하는 세션은 일하는 중
export const PS = () => [
  { path: CONDUCTOR_DIR, unread: false, agents: [{ address: CONDUCTOR.handle, agentType: 'claude', state: 'done', mainAgent: { state: 'done' }, updatedAt: Date.now() - 5 * 60000, lastAssistantMessage: '지휘자의 다른 일 답', conversationName: '지휘자' }] },
  { path: WORK_DIR, unread: false, agents: [{ address: WORKER.handle, agentType: 'claude', state: 'working', mainAgent: { state: 'working' }, updatedAt: Date.now() - 60000, lastAssistantMessage: '시험 56개 돌리는 중이에요.\n둘째 줄', conversationName: '일하는 세션' }] },
];
export function setOrca(st = {}) {
  writeFileSync(ORCA_STATE, JSON.stringify({ terminals: [CONDUCTOR, WORKER, NOTIFIER], screens: {}, worktrees: PS(), ...st }));
  writeFileSync(ORCA_STATE.replace(/\.json$/, '.sent.jsonl'), '');
}
// 넣은 줄. Claude 탭은 붙여 넣기 · Enter('\r') · 지우기(Ctrl+U)를 따로 보내니, 기본은 줄 하나로 묶어 돌려줌(Enter 가 뒤따르면 enter: true).
//   { raw: true } 면 보낸 그대로(Enter · 지우기 기록 포함)
export function sent({ raw = false } = {}) {
  const f = ORCA_STATE.replace(/\.json$/, '.sent.jsonl');
  const all = existsSync(f) ? readFileSync(f, 'utf8').split('\n').filter(Boolean).map((l) => JSON.parse(l)) : [];
  if (raw) return all;
  const out = [];
  for (const x of all) {
    if (x.text && [...x.text].every((c) => c === String.fromCharCode(21))) continue; // 지우기(Ctrl+U, 여러 번 한 번에)
    const prev = out.at(-1);
    if (x.text === '\r' && prev && prev.handle === x.handle) { prev.enter = true; continue; }
    out.push({ ...x });
  }
  return out;
}
export const calls = (method) => (globalThis.__slackCalls || []).filter((c) => !method || c.method === method);

// 고정 글 꼴 검사: 봇이 스레드에 보내거나 고친 글 · 혼자 보는 글은
//   한 줄에 한 문장이어야 함(꾸밈 안도 셈). 이 도우미를 쓰는 시험 파일마다 시험이 끝날 때 그 시험에서 보낸 글을 다 봄.
//   채널 뿌리 글(「*종류* · 이름」 한 줄)은 목록용 한 문장이라 뺌
export function formIssues(list = globalThis.__slackCalls || []) {
  const bad = [];
  const look = (s) => { for (const l of String(s || '').split('\n')) if (!/^\*[^*\n]+\* · /u.test(l) && sentencesOf(l, { strict: true }).length > 1) bad.push(l.slice(0, 120)); };
  let inCode = false;
  const lookText = (s) => { for (const l of String(s || '').split('\n')) { if (/^\s*```/.test(l)) { inCode = !inCode; continue; } if (!inCode) look(l); } inCode = false; };
  for (const { method, args: a = {}, raw } of list) {
    if (!/^chat\.(?:postMessage|update|postEphemeral)$/.test(method) || (method === 'chat.postMessage' && !a.thread_ts)) continue;
    if (raw) continue; // 지휘자 탭 글은 쓴 그대로: 줄 나누기 점검에서 뺌
    lookText(a.text);
    for (const b of a.blocks || []) {
      if (b?.type === 'markdown') lookText(b.text);
      else if (b?.type === 'section') lookText(b.text?.text);
      else if (b?.type === 'context') for (const e of b.elements || []) lookText(e?.text);
    }
  }
  return [...new Set(bad)];
}
// 굵은 칸 이름 틀 검사(orca-roles 「슬랙 지휘 봇」): 봇이 스레드에 보내거나 고친 글 ·
//   혼자 보는 글에 봇이 정한 굵은 칸 이름(「왜 하나요」 · 「답하는 법」 · 「*종류* · 이름」 머리 · 「결과:」 등)이 없어야 함.
//   채널 뿌리 글(스레드 이름 한 줄)과 그 뿌리를 고친 글은 뺌. 블록이 있으면 text 는 폰 알림용 대체 글이라 안 봄
export const FRAME_NAMES = ['왜 하나요', '되돌릴 수 있나요', '답하는 법', '지금 상태', '마지막으로 한 것', '다음 할 것', '막힌 것', '지금 하는 일', '승인 요청', '허용 창', '질문', '결과', '결정', '할 일', '위험', '답', '목표', '알림 묶음', '끝남'];
const FRAME_RE = new RegExp(`^\\*{1,2}(?:\\(\\d+\\)\\s*)?(?:${FRAME_NAMES.join('|')})(?:\\*{1,2}|\\s*[·:]|\\s+\\d+개\\*)`, 'u');
export function frameIssues(list = globalThis.__slackCalls || []) {
  const bad = [];
  const roots = new Set(list.filter((c) => c.method === 'chat.postMessage' && !c.args?.thread_ts && c.ts).map((c) => c.ts));
  const rootShape = (bs) => Array.isArray(bs) && bs.length <= 2 && bs[0]?.type === 'section' && /^\*[^*\n]+\*(?: {2}_[^\n]+_)?$/u.test(bs[0].text?.text || '') && bs.slice(1).every((b) => b?.type === 'context');
  const look = (s) => { for (const raw of String(s || '').split('\n')) { const l = raw.replace(/^\s*(?:<@\w+>\s*)?(?:[-•◦]\s*)?/u, ''); if (FRAME_RE.test(l) || /^\*자세한 내용\* · /u.test(l)) bad.push(raw.slice(0, 120)); } };
  for (const { method, args: a = {} } of list) {
    if (!/^chat\.(?:postMessage|update|postEphemeral)$/.test(method) || (method === 'chat.postMessage' && !a.thread_ts)) continue;
    if (method === 'chat.update' && (roots.has(a.ts) || rootShape(a.blocks))) continue;
    if (!a.blocks?.length) look(a.text);
    for (const b of a.blocks || []) {
      if (b?.type === 'markdown') look(b.text);
      else if (b?.type === 'section') look(b.text?.text);
      else if (b?.type === 'context') for (const e of b.elements || []) look(e?.text);
    }
  }
  return [...new Set(bad)];
}
// 종류 말 머리 검사(DESIGN 27): 스레드 제목(채널 뿌리 글 · 그 고침)과
//   폰 알림 대체 글(text) · 작은 줄(context) · 남은 승인 목록 줄이 「결과 · 」 「*결정* · 」 「질문: 」 「허용함(12:00) · 허용 창 · 」 「(결과 이어서)」 꼴로 시작하지 않아야 함.
//   세션이 쓴 본문(markdown 블록)과 들여쓴 목록 칸(「지금 하는 일」 답의 「    결과: 」 같은 칸 이름)은 보지 않음
export const KIND_WORDS = ['결과', '결정', '할 일', '위험', '답', '승인 요청', '알림 묶음', '목표', '질문', '허용 창', '진행', '끝', '승인', '묶음'];
const KIND_HEAD_RE = new RegExp(`^(?:[^\\s(]{1,6}\\(\\d\\d:\\d\\d\\) · )?\\*?(?:${KIND_WORDS.join('|')})\\*?(?: · |: |$)|^\\((?:${KIND_WORDS.join('|')}) 이어서\\)$`, 'u');
export function kindHeadIssues(list = globalThis.__slackCalls || []) {
  const bad = [];
  const look = (s) => { for (const raw of String(s || '').split('\n')) { const l = raw.replace(/^(?:<@\w+>\s*)?(?:[-•◦]\s*)?/u, ''); if (KIND_HEAD_RE.test(l)) bad.push(raw.slice(0, 120)); } };
  for (const { method, args: a = {} } of list) {
    if (!/^chat\.(?:postMessage|update|postEphemeral)$/.test(method)) continue;
    look(String(a.text || '').split('\n')[0]);
    for (const b of a.blocks || []) {
      if (b?.type === 'section') look(b.text?.text);
      else if (b?.type === 'context') for (const e of b.elements || []) look(e?.text);
    }
  }
  return [...new Set(bad)];
}
afterEach(() => {
  const bad = formIssues();
  if (bad.length) throw new Error(`한 줄에 문장이 둘 넘는 슬랙 글(봇이 공백만 고쳐 올려야 함):\n${bad.join('\n')}`);
  const fr = frameIssues();
  if (fr.length) throw new Error(`봇 글에 굵은 칸 이름 틀이 있음(지휘자 탭 답과 같은 꼴이어야 함):\n${fr.join('\n')}`);
  const kh = kindHeadIssues();
  if (kh.length) throw new Error(`스레드 제목 · 알림 대체 글에 종류 말 머리가 있음(스레드 이름만, DESIGN 27):\n${kh.join('\n')}`);
});
export function resetSlack() {
  globalThis.__slackCalls = [];
  globalThis.__slackFiles = {};
  globalThis.__slackFileInfo = {};
  globalThis.__slackHistory = [];
  globalThis.__slackReplies = {};
  globalThis.__slackFail = new Set();
}
let tsN = 1732400000;
export const nextTs = () => `${++tsN}.000100`;
export const msg = (o = {}) => ({ type: 'message', channel: CHANNEL, user: OWNER, ts: nextTs(), text: '일 하나 해 줘', ...o });
setOrca();
resetSlack();

// 빠르기 시험(입력이 커지면 제곱으로 느려지는 것 막기)은 짧은 초 상한 대신 늘어나는 꼴로 판정한다
//   (초 상한은 느린 PC · 바쁜 PC 에서 흔들리고, 맥 설치는 시험이 하나라도 실패하면 멈춤).
//   같은 일을 입력 크기 k 와 4k 로 세 번씩 돌려 가장 빠른 값끼리 견줌. 곧게 늘면 4배 안팎, 제곱이면 16배라 8배를 넘으면 느려진 것.
//   짧은 값은 윈도우 스케줄러 한 칸(15.6ms)에 흔들려 30ms 아래는 30ms 로 셈(4k 쪽이 240ms 안이면 늘 통과).
//   잡는 힘은 그대로: 20만 자에서 제곱으로 늘면 몇 초.
export const GROWTH_MAX = 8;
export function growth(fn, k, n = 3) {
  fn(k);
  const best = (x) => {
    let m = Infinity;
    for (let i = 0; i < n; i++) {
      const t = performance.now();
      fn(x);
      m = Math.min(m, performance.now() - t);
    }
    return m;
  };
  const a = best(k);
  const b = best(4 * k);
  return { ratio: b / Math.max(a, 30), why: `크기 ${k}: ${a.toFixed(1)}ms, 4배: ${b.toFixed(1)}ms` };
}
