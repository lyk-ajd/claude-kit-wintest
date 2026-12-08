// Orca 탭 찾기 · 한 줄 넣기(작성자 맥 보류 봇의 운영 교훈을 그대로 가져옴).
// 탭에 넣는 글은 사용자가 친 것처럼 들어가고 그 탭은 승인 생략 모드다. 그래서 이 파일은 줄을 만들지 않고,
// 워커가 만든 고정 줄(값은 꼴 검사를 거친 스레드 번호 · 요청 번호 · 파일 경로)만 받아 넣는다. 첫 글자는 늘 봇 표시이고,
// 여러 줄은 사용자 원문을 그대로 넣는 줄(원문 스위치, DESIGN 20장)을 Claude 탭에 넣을 때만.
import { execFile } from 'node:child_process';
import { accessSync, constants, statSync } from 'node:fs';
import { homedir } from 'node:os';
import { join, resolve, sep, win32 } from 'node:path';

// 찾는 순서: SC_ORCA_BIN, /Applications, ~/Applications(관리자 권한 없이 깐 맥), PATH(키트 다른 도구와 같은 순서, 키트 시험).
//   PATH 는 절대 경로만 본다(「.」 같은 상대 칸이면 지금 폴더에 놓인 orca 를 집을 수 있어서)
// 윈도우(DESIGN 22-2): SC_ORCA_BIN, Orca 가 자기 탭에 넣어 주는 ORCA_CLI_COMMAND(같은 폴더의 orca.exe), 사용자별 설치
//   %LOCALAPPDATA%\Programs\orca\resources\bin\orca.exe, 모든 사용자 설치 %ProgramFiles%\Orca\…, PATH(; 로 가름, 절대 경로만).
//   orca.cmd 는 cmd 가 %* 를 다시 풀어 글이 바뀔 수 있어(Orca 의 orca.cmd 주석) orca.exe 를 바로 부름
const WIN = process.platform === 'win32';
const IN_APP = 'Orca.app/Contents/Resources/bin/orca';
const runnable = (p) => {
  try { accessSync(p, constants.X_OK); return statSync(p).isFile(); } catch { return false; }
};
export function winOrcaCandidates(env = process.env) {
  const out = [];
  const cli = env.ORCA_CLI_COMMAND || '';
  if (win32.isAbsolute(cli)) out.push(/\.(?:cmd|bat)$/i.test(cli) ? win32.join(win32.dirname(cli), 'orca.exe') : cli);
  if (env.LOCALAPPDATA) out.push(win32.join(env.LOCALAPPDATA, 'Programs', 'orca', 'resources', 'bin', 'orca.exe'));
  for (const pf of [env.ProgramFiles || env.PROGRAMFILES, env['ProgramFiles(x86)']]) if (pf) out.push(win32.join(pf, 'Orca', 'resources', 'bin', 'orca.exe'));
  for (const d of String(env.Path || env.PATH || '').split(';')) if (win32.isAbsolute(d) && /^[a-z]:\\/i.test(d)) out.push(win32.join(d, 'orca.exe'));
  return [...new Set(out)];
}
export const ORCA_BIN = process.env.SC_ORCA_BIN
  || (WIN
    ? winOrcaCandidates().find(runnable) || winOrcaCandidates()[0] || 'orca.exe'
    : ['/Applications', join(homedir(), 'Applications')].map((d) => join(d, IN_APP)).find(runnable)
      || (process.env.PATH || '').split(':').filter((d) => d.startsWith('/')).map((d) => join(d, 'orca')).find(runnable)
      || join('/Applications', IN_APP));
// 윈도우는 .mjs(시험의 가짜 Orca)를 바로 못 돌리고, .cmd · .bat 은 셸 없이 부르면 node 가 막으니(CVE-2024-27980) node 로 돌리거나 옆 orca.exe 로
export function orcaCall(bin, args) {
  if (!WIN) return [bin, args];
  if (/\.m?js$/i.test(bin)) return [process.execPath, [bin, ...args]];
  if (/\.(?:cmd|bat)$/i.test(bin)) return [win32.join(win32.dirname(bin), 'orca.exe'), args];
  return [bin, args];
}
export const MARK = '[슬랙 지휘 봇]';

function run(bin, args, timeoutMs) {
  return new Promise((res) => {
    const [b, a] = orcaCall(bin, args);
    execFile(b, a, { timeout: timeoutMs, maxBuffer: 4 * 1024 * 1024, windowsHide: true }, (err, stdout, stderr) => {
      res({ ok: !err, timedOut: !!(err && (err.killed || err.signal)), stdout: String(stdout || ''), err: err ? String(stderr || err.message || err).slice(0, 300) : '' });
    });
  });
}

// 윈도우 경로는 대소문자를 가리지 않음
const samePath = (a, b) => typeof a === 'string' && a !== '' && (WIN ? resolve(a).toLowerCase() === resolve(b).toLowerCase() : resolve(a) === resolve(b));

// Claude 화면 가르기.
//   예전에는 맨 아래 줄이 권한 모드 줄(bypass permissions on 등)일 때만 입력 칸을 찾았다. Claude Code 가 바뀌며 그 아래에 줄이 붙자
//   (「✔ Update installed」 · 「new task? /clear …」 · 「/rc」 · 백그라운드 에이전트 목록, 「⏸ manual mode on」 같은 새 모드 이름)
//   쉬는 탭 25개 중 2개만 쉼으로 보여 글이 2시간 넘게 묵었다(탭 69개 화면 실측).
//   그래서 바닥 줄 글자는 보지 않고 입력 칸 꼴만 본다: 아래에서 가장 가까운 가로줄(─) 둘 사이의 첫 줄이 맨 앞 「❯」이면 입력 칸.
//   그 아래 줄은 몇 줄이든 글자는 상관없다(들여 쓴 줄이고 창 표시만 없으면, 맨 앞 칸 줄은 셸로 돌아간 탭). 허용 창 · 질문 창은 입력 칸 자리를 차지해 이 꼴이 아님.
const SEP_RE = /^\s*─{8,}/;
const PROMPT_RE = /^❯(?:\s|$)/u;
const BUSY_RE = /esc to interrupt/i;
const SPIN_RE = /^\S\s+\S[^(]*…\s*\(/u; // 「· Marinating… (8s · ↓ 211 tokens)」(끝난 줄 「✻ Worked for 2m · done」은 아님)
// 창(허용 · 질문 · 고르기): 입력 칸이 없을 때만 본다(대화 글에 같은 말이 있어도 입력 칸이 보이면 창이 아님)
const DIALOG_RE = /Do you want to proceed\?|Esc to cancel|Enter to select|Enter to confirm|↑\/↓ to navigate|Tab to amend|^\s*❯\s*\d+\.\s|^\s+❯\s+\S|^\s*[☐☒]\s/u;
// 칸 바로 위 창 표시는 창이 그리는 줄 꼴 그대로만(대화 글 끝에 같은 낱말이 있어도 쉬는 칸을 창으로 보지 않게, 둘째 검토)
const DIALOG_ABOVE_RE = /^\s*(?:Do you want to proceed\?|(?:Esc to cancel|Enter to select|Enter to confirm|Tab to amend)(?:\s+·\s.*)?)\s*$/u;
const nonEmpty = (tail) => (Array.isArray(tail) ? tail : []).map((l) => String(l)).filter((l) => l.trim());
// 입력 칸 안이 비었나(흐린 안내 글 「Try "…"」는 빈 칸)
const emptyBox = (box) => box.length === 1 && /^❯\s*(Try ".*)?$/u.test(box[0]);

// 돌려주는 것: { state, box, ready }
//   state: idle(쉼) · working(일하는 중, 입력 칸 빔) · typing(입력 칸에 쓰던 글) · dialog(허용 · 질문 창) · unknown(입력 칸도 창도 못 알아봄)
//   · ours(입력 칸에 봇이 붙여 넣고 Enter 를 못 넣은 봇 줄만 있음, 넣을 때 지우고 다시 넣음)
//   ready: 지금 줄을 넣어도 되나. 쉼과 일하는 중(입력 칸 빔)은 넣는다: 일하는 중에 넣은 줄은 Claude Code 가 「Queued」로 받아
//   다음 도구 호출 사이에 같은 차례 안에서 전한다(시험 탭 실측). 쓰던 글 · 창 · 못 알아봄은 넣지 않는다.
// draft: 입력 칸 글. 지금 Orca 는 입력 칸 글을 화면 줄(tail)에서 빼고 draft 로 따로 준다(시험 탭 실측: 친 글이 tail 의 「❯」 줄에 안 보임).
//   그런데 draft 에는 Claude Code 의 흐린 다음 말 제안(「계속 진행해」 같은 것, Claude 탭 62개 중 17개)과 「Press up to edit queued messages」 안내도
//   그대로 담겨 사람이 친 글과 가를 수 없다. 그래서 봇 표시가 든 draft 만 본다: 맨 앞이면 봇이 넣다 만 줄(ours), 가운데면 사람이 쓰던 글에 봇 줄이 붙은 것(typing).
//   draft 가 없는 옛 Orca 는 tail 의 입력 칸 글로 같은 것을 가른다(예전 그대로)
const OURS_RE = /^❯\s*\[슬랙 지휘 봇\]/u;
// Orca 는 칸 글을 화면 폭으로 접어 줄바꿈을 넣으니(봇 표시 「[슬랙 지\n휘 봇]」처럼 갈릴 수 있음) 빈칸 · 줄바꿈을 빼고 견줌(둘째 검토)
const squash = (s) => String(s ?? '').replace(/\s+/g, '');
const MARK_Q = squash(MARK);
export function screenOf(tail, draft = '') {
  const ne = nonEmpty(tail);
  const seps = [];
  for (let i = 0; i < ne.length; i++) if (SEP_RE.test(ne[i])) seps.push(i);
  const below = (i) => ne.slice(i + 1);
  if (seps.length >= 2) {
    const top = seps[seps.length - 2];
    const bot = seps[seps.length - 1];
    const box = ne.slice(top + 1, bot);
    // 입력 칸: 첫 줄이 맨 앞 「❯」(창의 고르기 줄 「❯ 1. 예」 꼴은 아님), 나머지는 들여 쓴 이어지는 줄
    const isBox = box.length >= 1 && PROMPT_RE.test(box[0]) && !/^❯\s*\d+\.\s/u.test(box[0]) && box.slice(1).every((l) => /^\s/.test(l));
    // 아래 가로줄 밑은 모두 들여 쓴 줄이어야 함(바닥 줄 · 알림 · 에이전트 목록은 다 들여 씀, 탭 69개 실측).
    //   Claude 가 끝나 셸로 돌아간 탭은 옛 화면(빈 칸 · 바닥 줄) 밑에 맨 앞 칸 줄(「Resume this session with:」 · 셸 프롬프트)이 뜸: 칸으로 안 침(작업 끝 검토)
    // 위 가로줄 바로 위 두 줄에 창 표시가 있으면 창 안의 글 칸(허용 창 고쳐 쓰기 · 질문 창 「직접 쓰기」)으로 봄
    const shellBelow = below(bot).some((l) => !/^\s/.test(l));
    const dialogAbove = ne.slice(Math.max(0, top - 2), top).some((l) => DIALOG_ABOVE_RE.test(l));
    if (isBox && dialogAbove) return { state: 'dialog', box: null, ready: false };
    if (isBox && !shellBelow && !below(bot).some((l) => DIALOG_RE.test(l))) {
      const busy = below(bot).some((l) => BUSY_RE.test(l)) || ne.slice(Math.max(0, top - 3), top).some((l) => BUSY_RE.test(l) || SPIN_RE.test(l));
      const d = String(draft || '');
      const dq = squash(d);
      if (dq.startsWith(MARK_Q) || (!d && OURS_RE.test(box[0]))) return { state: 'ours', box, ready: true, busy };
      // 「[Pasted text #N …]」은 붙여 넣은 글이 칸에 있다는 뜻(흐린 제안에는 없음): 사람이 붙인 글이거나 봇 붙여 넣기가 하나로 접힌 것이라 기다림(둘째 검토)
      if (dq.includes(MARK_Q) || /\[Pastedtext#\d+/.test(dq) || !emptyBox(box)) return { state: 'typing', box, ready: false };
      return { state: busy ? 'working' : 'idle', box, ready: true };
    }
  }
  // 창 표시는 아래에서 둘째 가로줄부터 봄. 가로줄이 하나뿐이면(큰 허용 창은 위 테두리가 화면 밖으로 밀림) 맨 아래 20줄도 봄(작업 끝 검토)
  const from = seps.length >= 2 ? seps[seps.length - 2] : Math.max(0, Math.min(seps.length ? seps[0] : Infinity, ne.length - 20));
  if (ne.slice(from).some((l) => DIALOG_RE.test(l))) return { state: 'dialog', box: null, ready: false };
  return { state: 'unknown', box: null, ready: false };
}
export const inputBox = (tail) => screenOf(tail).box;
// 예전 이름(쉼만 참): 다른 곳 · 시험이 씀
export const idleClaudeScreen = (tail) => screenOf(tail).state === 'idle';
// 못 알아본 화면을 기록에 남길 때: 아래 몇 줄만, 한 줄 160자까지
export const screenTail = (tail, n = 8) => nonEmpty(tail || []).slice(-n).map((l) => l.slice(0, 160));

// 화면 읽기: { tail, draft } 또는 null. draft 는 입력 칸 글(없으면 '', screenOf 위 설명)
// 주인 없는 탭은 다른 프로세스가 목록을 받기만 해도 손잡이가 바뀜(아래 sameTerminal 설명): 읽기 · 넣기가 terminal_handle_stale 로 막히면
//   목록을 다시 받아 같은 ptyId 의 지금 손잡이로 한 번 더(막힌 손잡이로는 아무것도 들어가지 않아 다시 넣어도 두 번 들어가지 않음).
//   전에는 넣는 사이 다른 세션의 sc · orca 가 목록을 받으면 글 · Enter 넣기가 막혀 주인 없는 지휘자 탭에 Enter 없는 줄이 남을 수 있었음
const staleOf = (r) => {
  if (/terminal_handle_stale/.test(r.err || '')) return true;
  try { return JSON.parse(r.stdout || '{}')?.error?.code === 'terminal_handle_stale'; } catch { return false; }
};
async function onTab(bin, tab, argv, ms) {
  const r = await run(bin, argv(tab.handle), ms);
  if (!tab.orphaned || !ptyOf(tab) || !staleOf(r)) return r;
  const { terms } = await list(bin);
  const y = terms?.find((x) => ptyOf(x) === tab.ptyId);
  if (!y) return r;
  tab.handle = y.handle;
  return run(bin, argv(tab.handle), ms);
}
async function readScreen(bin, tab) {
  const s = await onTab(bin, tab, (h) => ['terminal', 'read', '--terminal', h, '--screen', '--json'], 15000);
  try {
    const t = JSON.parse(s.stdout || '{}')?.result?.terminal;
    return s.ok && t?.source === 'screen' && t?.status === 'running' && Array.isArray(t.tail) ? { tail: t.tail, draft: typeof t.draft === 'string' ? t.draft : '' } : null;
  } catch {
    return null;
  }
}
const UNSEEN = { state: 'unknown', box: null, ready: false };
const look = (r) => (r ? screenOf(r.tail, r.draft) : UNSEEN);

// 탭 제목 앞의 상태 표시를 뗀 제목. Claude Code 가 탭 제목 앞에 쉼 「✳」, 일하는 중 「◐ ◑ ◒ ◓」 · 점자 돌기 같은 글자를 붙임
//   (계정 전환 뒤 지휘자 탭이 「◐ 지휘자」가 되어 지휘자로 못 알아보고 메모 둘이 봇 기록에만 남음).
//   글자 · 숫자가 없는 조각 + 빈칸이 맨 앞에 올 때만 뗌(「(베타) 무엇」 · 「지휘자 - 당번」은 그대로)
export const cleanTitle = (s) => String(s ?? '').replace(/^\s*(?:[^\p{L}\p{N}\s]+\s+)+/u, '').trim();
async function list(bin) {
  const r = await run(bin, ['terminal', 'list', '--json'], 20000);
  if (!r.ok) return { terms: null, why: `Orca 목록 실패(${r.err.replace(/\s+/g, ' ').slice(0, 120)})` };
  try {
    // 제목은 여기서 한 번 상태 표시를 떼어 둠: 지휘자 · 알림 탭 판단, 넘길 탭 고르기, --from 탭 찾기가 모두 제목을 견줌
    // 성공 코드로 끝나도 목록이 없는 답(꺼진 앱의 오류 글 · 빈 출력)은 못 읽음으로: 빈 목록으로 치면 모든 탭이 닫힌 탭이 되어 sc 가
    //   「Orca 를 찾지 못함」 대신 「탭 다시 열기」를 안내하고 봇은 승인 줄을 들고 있기로 돌림(작업 끝 검토)
    const raw = JSON.parse(r.stdout || '{}')?.result?.terminals;
    if (!Array.isArray(raw)) return { terms: null, why: 'Orca 탭 목록을 읽지 못함(목록이 없는 답)' };
    const terms = raw.filter((x) => x && typeof x.handle === 'string').map((x) => ({ ...x, rawTitle: x.title, title: cleanTitle(x.title) }));
    learnPtys(terms);
    return { terms, why: '' };
  } catch {
    return { terms: null, why: 'Orca 탭 목록을 읽지 못함' };
  }
}

// 같은 터미널의 지금 탭 찾기(DESIGN 26). 연결이 끊겼다 이어지면 탭이 주인 없는 탭(orphaned)이 되어 손잡이가 Orca 목록을 받을
//   때마다 새로 바뀌고 앞 손잡이는 terminal_handle_stale 로 막힘(12-06 실측: 다른 목록을 한 번 받자 바로 막힘, 두 번 받으니 14개 중 13개가 바뀜).
//   tabId · leafId 는 pty:<ptyId> 가 되고, 그 터미널이 있던 칸 값(tabId:leafId, 세션 환경의 ORCA_PANE_KEY 와 같은 꼴)은 recordedPaneKey 에 남음.
//   세션 환경의 손잡이는 옛 번호 그대로라 손잡이로는 못 찾음. 그래서 터미널 번호 ptyId(Orca 가 터미널마다 매기는 번호, 주인 없는 탭이 되어도
//   그대로)로 찾고, ptyId 를 모를 때만 처음 칸 값이 같은 주인 없는 탭으로 찾음. 같은 칸의 보통 탭은 그 칸에 새로 연 다른 터미널일 수 있어
//   칸 값으로는 고르지 않음. Orca 목록에는 대화 ID 가 없음(orca agent list 도 Orca 세션 ID 뿐, 12-06 확인)
export const PANE_KEY = /^[0-9A-Za-z-]{8,80}:[0-9A-Za-z-]{8,80}$/;
export const PTY_ID = /^[^\u0000-\u001f\u007f-\u009f\u2028\u2029]{8,400}$/u;
export const ptyOf = (x) => (x && typeof x.ptyId === 'string' && PTY_ID.test(x.ptyId) ? x.ptyId : '');
// 손잡이 → ptyId(이 프로세스가 목록에서 본 보통 탭, 500개까지): 봇이 옛 손잡이로 넣을 곳을 찾을 때. 봇이 bot.json 에 적어 두고(seenPtys)
//   켤 때 되살림(restoreSeen): 꺼졌다 켜지면 이미 주인 없는 탭이 된 지휘자 탭을 못 알아보던 것(작업 끝 검토)
const seenPty = new Map();
let seenChanged = false;
const HANDLE_OK = /^term_[0-9A-Za-z-]{6,80}$/;
function learnPtys(terms) {
  const orph = new Set();
  for (const x of terms) {
    if (!ptyOf(x)) continue;
    if (x.orphaned) { orph.add(x.ptyId); continue; }
    if (seenPty.get(x.handle) !== x.ptyId) seenChanged = true;
    seenPty.delete(x.handle);
    seenPty.set(x.handle, x.ptyId);
  }
  // 주인 없는 탭이 된 터미널의 옛 손잡이는 목록에 다시 안 나와도 그 터미널이 있는 동안 뒤로 옮겨 밀려나지 않게(오래 사는 지휘자 탭, 작업 끝 검토)
  if (orph.size) for (const [h, p] of [...seenPty]) if (orph.has(p)) { seenPty.delete(h); seenPty.set(h, p); }
  while (seenPty.size > 500) seenPty.delete(seenPty.keys().next().value);
}
// 목록에 없는 손잡이의 같은 터미널 후보: 그 손잡이로 본 ptyId · 넘겨받은 ptyId 가 있으면 그것으로만(그 터미널이 없으면 후보 없음),
//   없으면 넘겨받은 칸 값을 처음 칸으로 가진 주인 없는 탭. 꼭 하나일 때만 쓰는 것은 부르는 쪽
// 손잡이로 찾고, 목록에 없으면 이 프로세스가 그 손잡이로 본 터미널 번호로만(세션이 적은 값은 안 씀): 지휘자 탭인지 가르기 · 탭 이름에 씀.
//   지휘자 탭이 주인 없는 탭이 되면 그 탭이 낸 글이 다른 탭 글로 보여 슬랙에 못 올리던 것(DESIGN 26). 세션이 적은 칸 값으로는 가르지 않음:
//   ORCA_PANE_KEY 는 세션이 바꿀 수 있어 다른 탭이 지휘자 칸 값을 적으면 지휘자로 보임
export const seenPtys = (n = 200) => [...seenPty].slice(-n);
export function takeSeenChanged() {
  const c = seenChanged;
  seenChanged = false;
  return c;
}
// 비우고 되살림(봇 init). 이 프로세스가 그새 본 것이 있으면 그것이 앞섬
export function restoreSeen(arr) {
  const now = [...seenPty];
  seenPty.clear();
  for (const e of Array.isArray(arr) ? arr : []) if (Array.isArray(e) && HANDLE_OK.test(String(e[0])) && typeof e[1] === 'string' && PTY_ID.test(e[1])) seenPty.set(e[0], e[1]);
  for (const [h, p] of now) { seenPty.delete(h); seenPty.set(h, p); }
  seenChanged = false;
}
export function clearSeen() {
  seenPty.clear();
  seenChanged = false;
}
// 그 터미널을 봇이 보통 탭일 때 본 손잡이(마지막 것). 주인 없는 지휘자 탭의 세션 환경 손잡이를 지휘자로 적을 때
export function handleOfPty(pty) {
  let h = '';
  if (pty) for (const [k, v] of seenPty) if (v === pty) h = k;
  return h;
}
function byHandle(terms, handle) {
  const t = terms.find((x) => x.handle === handle);
  if (t || !handle) return t || null;
  const c = sameTerminal(terms, handle);
  return c.length === 1 ? c[0] : null;
}
export function sameTerminal(terms, handle, { ptys = [], panes = [] } = {}) {
  const ids = [...new Set([seenPty.get(handle), ...ptys].filter((p) => typeof p === 'string' && PTY_ID.test(p)))];
  if (ids.length) return terms.filter((x) => ids.includes(ptyOf(x)));
  const ps = [...new Set(panes.filter((p) => typeof p === 'string' && PANE_KEY.test(p)))];
  return ps.length ? terms.filter((x) => x.orphaned && ps.includes(x.recordedPaneKey)) : [];
}

// 넣을 탭 고르기. 화면을 읽어 지금 넣어도 되는 탭(쉼, 또는 일하는 중이고 입력 칸이 빔)만 고른다. 쓰던 글 · 창 · 못 알아본 화면이면 기다림.
//   handle 이 있으면 그 탭 하나(승인 · 맡은 세션), 없으면 worktree 폴더의 Claude 탭. 제목(conductor.title)을 정했으면 제목이 맞는 탭만.
//   돌려주는 것: { tab, why, busy, state, screen } busy 는 탭은 있는데 지금 못 넣는 경우(다시 해 볼 만함).
//   state 는 사용자에게 「언제 넘어가는지」를 말하려고 가른 까닭: ok · closed(탭 없음) · locked(글을 넣을 수 없음) · input(입력 칸에 쓰던 글)
//   · dialog(허용 · 질문 창) · none(입력 칸도 창도 못 알아봄, screen 에 그 화면 아래 줄) · many(어느 탭인지 모름) · error(Orca 목록 실패)
const SCREEN_STATE = { typing: 'input', dialog: 'dialog', unknown: 'none' };
const WAIT_WHY = { input: '탭 입력 칸에 쓰던 글이 있음', dialog: '탭에 허용 창 · 질문 창이 떠 있음', none: '탭 화면을 알아보지 못함(입력 칸도 창도 아님)' };
// 이 탭 번호가 지금 Orca 목록에 있는지(sc 가 답 · 승인을 받을 탭을 적기 전에, 지휘자 12-06).
//   손잡이가 목록에 없어도 같은 터미널(ptys · panes, sameTerminal)이 꼭 하나면 ok(via: 'pty'). pty 는 찾은 탭의 터미널 번호(sc 가 적어 봇이 씀).
//   돌려주는 것: { ok: true, pty } · { ok: false, state: 'closed', why }(목록에 없음, 같은 터미널 후보가 둘 이상이면 why) · { ok: false, state: 'error', why }(목록을 못 읽음)
export async function tabListed(handle, { bin = ORCA_BIN, ptys = [], panes = [] } = {}) {
  const { terms, why } = await list(bin);
  if (!terms) return { ok: false, state: 'error', why };
  const me = terms.find((x) => x.handle === handle);
  if (me) return { ok: true, pty: ptyOf(me) };
  const c = sameTerminal(terms, handle, { ptys, panes });
  if (c.length === 1) return { ok: true, via: 'pty', pty: ptyOf(c[0]), orphaned: !!c[0].orphaned };
  return { ok: false, state: 'closed', why: c.length > 1 ? `같은 터미널로 보이는 탭이 ${c.length}개라 어느 쪽인지 모름` : '' };
}
// 지금 목록의 손잡이들(봇이 승인 카드를 올릴 때 적어 둠, sameSessionTab 의 known). 못 읽으면 null
export async function listedHandles({ bin = ORCA_BIN } = {}) {
  const { terms } = await list(bin);
  return terms ? terms.map((x) => x.handle).filter((h) => /^term_[0-9A-Za-z-]{6,80}$/.test(h)).slice(0, 300) : null;
}

// 승인 줄을 받을 탭이 목록에서 사라졌을 때, 그 요청을 낸 세션의 지금 탭(DESIGN 25). 차례대로:
//   pane: 요청 때 그 세션이 있던 Orca 칸(탭 번호 · 칸 번호가 든 값). 연결이 끊겼다 이어져 손잡이만 바뀐 같은 칸이면 그 칸(세션 환경의 손잡이는 옛 번호 그대로)
//   seen: 그 세션(대화 ID)이 요청 뒤 sc 를 부른 손잡이(같은 대화로 다시 연 탭)
//   title · home: 요청 때의 Orca 탭 이름과 폴더. 같은 이름이고 그 폴더를 품은 워크트리의 Claude 탭이 꼭 하나면 그 탭
//   셸 · 주인 없는 탭 · 옛 손잡이는 고르지 않음. 카드를 올릴 때 이미 목록에 있던 손잡이(known)도 고르지 않음: 손잡이만 바뀐 칸 · 같은 대화로
//   다시 연 탭은 그 뒤에 생긴 손잡이라서(작업 끝 검토: 같은 워크트리의 다른 대화 탭은 Orca 이름이 같아 이름으로 골리던 것).
//   skip 은 다른 대화가 마지막으로 sc 를 부른 손잡이 · 다른 대화라고 알려 온 손잡이.
//   돌려주는 것: { tab, by: 'pane' | 'session' | 'name' } · { tab: null, state: 'none' | 'error', why }
const insidePath = (c, p) => {
  if (typeof c !== 'string' || typeof p !== 'string' || !c || !p) return false;
  const k = (x) => (WIN ? resolve(x).toLowerCase() : resolve(x));
  const a = k(c);
  const b = k(p);
  return a === b || a.startsWith(b.endsWith(sep) ? b : b + sep);
};
export async function sameSessionTab({ old = '', pane = '', seen = '', title = '', home = '', skip = [], known = null, bin = ORCA_BIN } = {}) {
  const { terms, why } = await list(bin);
  if (!terms) return { tab: null, state: 'error', why };
  const out = new Set([old, ...(Array.isArray(skip) ? skip : [])]);
  const before = Array.isArray(known) ? new Set(known) : null;
  const live = terms.filter((x) => !out.has(x.handle) && !before?.has(x.handle) && x.agentIdentity === 'claude' && !x.orphaned);
  if (pane) {
    const p = live.find((x) => typeof x.tabId === 'string' && typeof x.leafId === 'string' && x.tabId.length >= 8 && x.leafId.length >= 8 && pane.includes(x.tabId) && pane.includes(x.leafId));
    if (p) return { tab: p, by: 'pane' };
  }
  if (seen && !out.has(seen)) {
    const s = live.find((x) => x.handle === seen);
    if (s) return { tab: s, by: 'session' };
  }
  const t = cleanTitle(title);
  if (t) {
    const n = live.filter((x) => x.title === t && (!home || insidePath(home, x.worktreePath)));
    if (n.length === 1) return { tab: n[0], by: 'name' };
    if (n.length > 1) return { tab: null, state: 'none', why: `같은 이름의 탭이 ${n.length}개라 고르지 않음` };
  }
  return { tab: null, state: 'none', why: '같은 세션의 탭을 못 찾음' };
}

export async function findTab({ handle = '', worktree = '', title = '', ptys = [], panes = [], bin = ORCA_BIN } = {}) {
  const { terms, why } = await list(bin);
  if (!terms) return { tab: null, why, busy: true, state: 'error' };
  const name = handle ? `탭 ${handle.slice(0, 14)}` : `「${title || worktree}」`;
  let here = handle ? terms.filter((x) => x.handle === handle) : terms.filter((x) => samePath(x.worktreePath, worktree));
  // 손잡이가 목록에 없으면 같은 터미널의 지금 탭(꼭 하나일 때만, sameTerminal): 돌려주는 tab.handle 은 지금 손잡이, 승인 기록 · 결정의 탭은
  //   옛 손잡이 그대로(그 터미널 안 세션 환경도 옛 손잡이라 verify · push 훅이 그대로 통함)
  //   그 터미널이 끊겨 있거나, 화면이 Claude 가 아니고 Orca 도 Claude 로 보지 않으면(Claude 가 꺼지고 셸만 남음) 예전처럼 닫힌 탭: 승인은 그 대화의
  //   지금 탭 찾기(25장), 답은 지휘자에게(작업 끝 검토: 기다림에 머물러 25장 찾기가 한 번도 돌지 않던 것). 화면 한 번 못 알아본 것만으로는
  //   닫지 않음(Claude 화면 꼴이 바뀌어 쉬는 탭 대부분을 못 알아본 적이 있음 12-01, 둘째 검토). via 는 부르는 쪽이 「그 대화가 옮겨 갔나」를 볼 때
  let via = false;
  if (handle && !here.length) {
    const c = sameTerminal(terms, handle, { ptys, panes });
    if (c.length > 1) return { tab: null, why: `${name} 탭이 목록에 없고 같은 터미널로 보이는 탭이 ${c.length}개라 고르지 않음`, busy: false, state: 'closed' };
    here = c;
    via = c.length === 1;
  }
  if (!here.length) return { tab: null, why: `${name} 탭이 열려 있지 않음`, busy: false, state: 'closed' };
  if (via && !here[0].connected) return { tab: null, why: `${name} 탭이 목록에 없고 같은 터미널이 끊겨 있음`, busy: false, state: 'closed' };
  here = here.filter((x) => x.connected && x.writable);
  if (!here.length) return { tab: null, why: `${name} 탭에 글을 넣을 수 없음`, busy: true, state: 'locked' };
  // 지휘자 폴더로 찾을 때 다른 세션 탭에 넣지 않게: 제목을 정했으면 늘 제목이 맞는 탭만 본다
  if (!handle && title) {
    here = here.filter((x) => x.title === cleanTitle(title));
    if (!here.length) return { tab: null, why: `제목 「${title}」 탭이 없음(제목이 바뀌었거나 닫힘)`, busy: true, state: 'notab', screen: [] };
  }
  const seen = [];
  for (const x of here.slice(0, 6)) {
    const r = await readScreen(bin, x);
    seen.push({ x, s: look(r), tail: r?.tail || [], read: !!r });
  }
  if (via && seen[0].read && seen[0].s.state === 'unknown' && seen[0].x.agentIdentity !== 'claude') return { tab: null, why: `${name} 탭이 목록에 없고 같은 터미널에 Claude 가 없음`, busy: false, state: 'closed' };
  // 제목 없이 폴더로 찾을 때는 Claude 탭만 센다(같은 폴더의 셸 탭은 못 알아본 화면이라 빠짐).
  //   그런 Claude 탭이 둘 이상이면 어느 쪽이 지휘자인지 모르니 넣지 않음(설정의 conductor.title 로 가름)
  const cand = handle || title ? seen : seen.filter((v) => v.s.state !== 'unknown' || v.x.agentIdentity === 'claude');
  if (!cand.length) return { tab: null, why: `${name} 탭에 Claude 가 없음`, busy: false, state: 'notab', screen: screenTail(seen[0]?.tail) };
  if (!handle && !title && cand.length > 1) return { tab: null, why: `${name} 에 Claude 탭이 ${cand.length}개라 어느 쪽이 지휘자인지 모름(설정의 conductor.title 로 가름)`, busy: false, state: 'many' };
  const ready = cand.filter((v) => v.s.ready);
  if (ready.length === 1) return { tab: ready[0].x, why: '', busy: false, state: 'ok', screen: ready[0].s.state, ...(via ? { via: 'pty', handles: terms.map((x) => x.handle) } : {}) };
  if (ready.length > 1) return { tab: null, why: `제목 「${title}」 탭이 ${ready.length}개`, busy: false, state: 'many' };
  const pick = ['dialog', 'typing', 'unknown'].map((k) => cand.find((v) => v.s.state === k)).find(Boolean);
  const state = SCREEN_STATE[pick.s.state];
  return { tab: null, why: `${name} ${WAIT_WHY[state]}`, busy: true, state, ...(state === 'none' ? { screen: screenTail(pick.tail) } : {}) };
}

// 줄 넣고 Enter.
//   Orca 가 Claude 로 아는 탭: 붙여 넣기(Enter 없이) → 입력 칸에 봇 줄이 보이고 창이 없는지 다시 봄 → Enter 따로 → 입력 칸에서 봇 줄이 빠졌나 봄.
//     붙여 넣기는 둘로 나눈다: 첫 줄(봇 표시로 시작, 600자까지)과 나머지. Claude Code 는 3줄이 넘거나 긴 붙여 넣기를 「[Pasted text #N]」로 접고
//     대화 기록에 <pasted_content> 로 감싸 남기는데, 줄 전체를 한 번에 붙이면 기록이 <pasted_content> 로 시작해 봇(typedText)과
//     push 확인 훅이 봇 줄을 사람 말로 친다(시험 탭 실측: 6줄 · 900자 줄이 감싸임, 2줄 · 440자는 안 감싸임).
//     첫 줄을 따로 붙이면 기록 · 줄 선 글(queue-operation)이 늘 「[슬랙 지휘 봇]」으로 시작한다(같은 날 실측).
//     orca 의 --enter 는 붙여 넣기와 Enter 를 한 번에 해 사이에 볼 틈이 없어 쓰지 않고, 붙여 넣기 표시(ESC[200~ · ESC[201~)를 직접 감싼다.
//     그래서 줄에 제어 글자(ESC 등)가 있으면 넣지 않는다(원문은 워커의 cleanRaw 가 이미 뺌).
//   그 밖 탭은 한 줄을 넣고 0.8초 뒤 Enter 따로(시험).
//   multi: 여러 줄을 넣어도 되나(사용자 원문을 그대로 넣는 줄, Claude 탭에만). 첫 글자는 늘 봇 표시
const pause = (ms) => new Promise((r) => setTimeout(r, ms));
const ESC = String.fromCharCode(27);
const CTRL_U = String.fromCharCode(21);
const PASTE = (s) => `${ESC}[200~${s}${ESC}[201~`;
const CTRL_RE = new RegExp(`[${String.fromCharCode(0)}-${String.fromCharCode(8)}${String.fromCharCode(11)}-${String.fromCharCode(31)}${String.fromCharCode(0x7f)}-${String.fromCharCode(0x9f)}]`);
const HEAD_MAX = 600;
// 첫 붙여 넣기(첫 줄, 600자까지)와 나머지. 짝 글자(이모지 반쪽)는 가르지 않음
// 봇이 붙여 넣고 넘겼다고 아직 확인 못 한 줄(탭마다). 입력 칸의 봇 표시 글이 이것으로 설명될 때만 봇 것으로 보고 지움(둘째 검토:
//   봇 줄 뒤에 사람이 덧붙인 글, 사람이 위 화살표로 불러온 줄 선 봇 줄을 지우지 않게). 봇이 다시 켜지면 비고, 칸이 비면 잊음
const lastPaste = new Map();
const PASTE_KEEP_MS = 10 * 60000;
export const forgetPastes = () => lastPaste.clear(); // 시험용
const draftOf = (r, s) => (r?.draft ? r.draft : s?.box && OURS_RE.test(s.box[0]) ? s.box.join('\n').replace(/^❯\s*/u, '') : '');
// 입력 칸 글이 붙여 넣은 조각들로 설명되나. 줄바꿈이 셋쯤 넘는 조각은 「[Pasted text #N +k lines]」로 접혀 보임(k 는 그 조각의 줄바꿈 수, 실측).
//   prefix: 앞쪽만 남은 것도 참(Ctrl+U 로 지우는 중). Orca 는 칸 글을 화면 폭으로 접어 줄바꿈을 넣으니 빈칸 · 줄바꿈은 빼고 견줌
function explains(draft, parts, { prefix = false } = {}) {
  const d = squash(String(draft ?? '').replace(/Press up to edit queued messages/g, ''));
  if (!d.startsWith(MARK_Q)) return false;
  const full = squash(parts.join(''));
  if (d === full || (prefix && full.startsWith(d))) return true;
  const m = /\[Pastedtext#\d+(?:\+(\d+)lines)?\]$/.exec(d);
  const last = parts[parts.length - 1];
  return parts.length > 1 && !!m && Number(m[1] || 0) === (last.match(/\n/g) || []).length && d.slice(0, m.index) === squash(parts.slice(0, -1).join(''));
}
export function splitHead(text) {
  const t = String(text);
  const nl = t.indexOf('\n');
  let cut = Math.min(nl < 0 ? t.length : nl, HEAD_MAX);
  const c = t.charCodeAt(cut - 1);
  if (cut < t.length && c >= 0xd800 && c <= 0xdbff) cut -= 1;
  return [t.slice(0, cut), t.slice(cut)];
}
export async function sendLine(tab, text, { bin = ORCA_BIN, multi = false } = {}) {
  const claudeTab = tab.agentIdentity === 'claude' && !tab.orphaned;
  text = String(text);
  if (!text.startsWith(MARK) || CTRL_RE.test(text) || (/[\t\n]/.test(text) && !(multi && claudeTab))) return { ok: false, timedOut: false, err: '고정 줄 꼴이 아님(여러 줄 · 제어 글자 · 표시 없음)' };
  const wait = (s, how) => {
    const state = s.state === 'ours' ? 'input' : SCREEN_STATE[s.state] || 'none';
    return { ok: false, timedOut: false, busy: true, state, err: `${how} ${WAIT_WHY[state]}`, ...(state === 'none' ? { screen: screenTail(s.tail) } : {}) };
  };
  // 넣기 바로 전에 화면을 두 번(잠깐 사이) 다시 봄: 탭을 고른 뒤 창이 떴거나 사람이 쓰던 글에 봇 줄이 붙어 있으면 넣지 않고 기다림
  //   (치는 중인 글 사이에 봇 줄이 끼어 섞임). 두 번 다 넣어도 되는 화면일 때만 넣음.
  //   일하는 중이어도 넣는다: 돌림 표시 · 위 대화는 일하는 중에 늘 바뀌니 입력 칸만 본다.
  //   예전의 「탭 출력이 20초 조용할 때만」은 일하는 내내 기다리게 만들어 뺐다. 그때 걱정한 것은 사용자가 대기열에 넣은 글과
  //   봇 줄이 한 글로 붙어 들어가는 것인데, 둘 다 사용자 뜻이고 봇 줄은 늘 「[슬랙 지휘 봇]」 줄로 시작해 그대로 가려진다(DESIGN 20장)
  //   입력 칸에 봇이 넣다 만 줄만 있으면(ours: 붙여 넣은 뒤 창이 떠 Enter 를 안 넣음) 한 번 지우고 넣는다(그 줄의 글은 아직 큐에 남아 있음)
  const settle = Number(process.env.SC_SEND_SETTLE_MS ?? 700);
  const lookMs = Number(process.env.SC_SEND_LOOK_MS ?? 150);
  const old = lastPaste.get(tab.handle);
  if (old && Date.now() - old.at > PASTE_KEEP_MS) lastPaste.delete(tab.handle);
  let cleared = false;
  for (let n = 0; n < 2; n++) {
    if (n) await pause(settle);
    let r = await readScreen(bin, tab);
    let s = look(r);
    if (claudeTab && r && !draftOf(r, s) && s.state !== 'dialog') lastPaste.delete(tab.handle); // 칸이 비면 봇 줄은 칸에 없음
    if (s.state === 'ours' && claudeTab) {
      const mine = lastPaste.get(tab.handle);
      if (mine && !cleared && explains(draftOf(r, s), mine.parts, { prefix: true })) {
        // 봇이 넣다 만 줄만 칸에 있음: 지우고 다시 넣음(그 줄의 글은 아직 큐에 있음). Ctrl+U 는 화면에 접힌 한 줄씩 지우고 줄바꿈도 한 번씩 먹음(실측)
        cleared = true;
        for (let k = 0; k < 3; k++) {
          const lines = (draftOf(r, s).match(/\n/g) || []).length + 1;
          await onTab(bin, tab, (h) => ['terminal', 'send', '--terminal', h, '--text', CTRL_U.repeat(Math.min(200, lines * 2 + 4))], 30000);
          await pause(lookMs * 2);
          r = await readScreen(bin, tab);
          s = look(r);
          if (!r || s.state !== 'ours' || !explains(draftOf(r, s), mine.parts, { prefix: true })) break;
        }
        if (s.state === 'ours') return wait({ ...s, state: 'typing', tail: r?.tail }, '넣다 만 봇 줄을 지우려 했는데'); // 다 못 지웠거나 다른 글이 섞임
        if (r && !draftOf(r, s)) lastPaste.delete(tab.handle);
      } else if (mine || s.busy || cleared) {
        // 봇 표시로 시작하지만 봇이 넣다 만 줄로 설명이 안 됨: 사람이 덧붙였거나 줄 선 봇 줄을 불러와 고치는 중. 기다림
        return wait({ ...s, state: 'typing', tail: r?.tail }, '넣기 바로 전에 보니');
      }
      // 쉬는 탭에 기억 없는 봇 표시 글: 흐린 다음 말 제안이거나 봇이 다시 켜지기 전에 남은 줄. 붙여 넣으면 제안은 사라지고,
      //   남은 줄이면 붙인 뒤 칸 글이 이 줄만이 아니어서 Enter 를 넣지 않고 기다림(아래)
    }
    if (!s.ready) return wait({ ...s, tail: r?.tail }, '넣기 바로 전에 보니');
  }
  if (claudeTab) {
    const parts = splitHead(text).filter(Boolean);
    lastPaste.set(tab.handle, { parts, at: Date.now() });
    const p = await onTab(bin, tab, (h) => ['terminal', 'send', '--terminal', h, '--text', parts.map(PASTE).join('')], 30000);
    let s = UNSEEN, r = null, d = '';
    for (let n = 0; n < 5; n++) {
      await pause(n ? lookMs * 2 : lookMs);
      r = await readScreen(bin, tab);
      s = look(r);
      d = draftOf(r, s);
      if (s.state === 'dialog' || s.state === 'typing' || explains(d, parts)) break;
    }
    // Enter 는 칸 글이 방금 붙인 이 줄뿐일 때만(사람 글 · 남은 옛 줄이 함께 있거나 창이 뜨면 넣지 않음)
    if (s.state === 'dialog' || !explains(d, parts)) {
      const w = wait({ ...s, state: s.state === 'dialog' ? 'dialog' : 'typing', tail: r?.tail }, '붙여 넣은 뒤 보니');
      if (s.state === 'dialog' || squash(d).includes(MARK_Q)) return { ...w, err: `${w.err}(Enter 안 넣음)` };
      lastPaste.delete(tab.handle);
      if (!p.ok) return { ok: false, timedOut: false, err: `붙여 넣기 실패(${p.err})` };
      return { ...wait({ ...s, tail: r?.tail }, '붙여 넣은 뒤 보니'), err: '붙여 넣은 봇 줄이 입력 칸에 안 보임(Enter 안 넣음)' };
    }
    // Enter 는 입력 칸에 봇 줄이 남아 있을 때만 다시 넣는다(빈 칸 Enter 는 흐린 다음 말 제안을 보낼 수 있음)
    const confirm = Number(process.env.SC_SEND_CONFIRM_MS ?? 600);
    for (let n = 0; n < 2; n++) {
      await onTab(bin, tab, (h) => ['terminal', 'send', '--terminal', h, '--text', '\r'], 30000);
      r = null;
      for (let k = 0; k < 3 && !r; k++) { await pause(confirm); r = await readScreen(bin, tab); }
      // entered: Enter 를 넣은 뒤라 줄이 들어갔을 수 있음(부르는 쪽은 승인 기록을 지우지 않음, 둘째 검토)
      if (!r) return { ok: false, timedOut: false, busy: true, entered: true, state: 'none', err: 'Enter 뒤 화면을 못 읽음(다시 봄)' };
      s = look(r);
      // Enter 뒤 창이 보이면 줄이 들어갔는지 모름: 넘김으로 치지 않고 창이 닫힌 뒤 다시 본다(남아 있으면 지우고 다시, 들어갔으면 한 번 더 감)
      if (s.state === 'dialog') return { ok: false, timedOut: false, busy: true, entered: true, state: 'dialog', err: 'Enter 뒤 허용 · 질문 창이 보여 넘겼는지 모름(창이 닫히면 다시 봄)' };
      if (!explains(draftOf(r, s), parts)) { lastPaste.delete(tab.handle); return { ok: true, timedOut: false, err: '' }; }
    }
    return { ok: false, timedOut: false, busy: true, entered: true, state: 'input', err: 'Enter 를 두 번 넣어도 봇 줄이 입력 칸에 남음' };
  }
  const gap = Number(process.env.SC_SEND_GAP_MS || 800);
  const check = Number(process.env.SC_SEND_CHECK_MS || 4000);
  const a = await onTab(bin, tab, (h) => ['terminal', 'send', '--terminal', h, '--text', text], 30000);
  if (!a.ok) return { ok: false, timedOut: a.timedOut, err: a.err };
  let why = '';
  for (let n = 0; n < 2; n++) {
    await pause(gap);
    const b = await onTab(bin, tab, (h) => ['terminal', 'send', '--terminal', h, '--text', '\r'], 30000);
    if (!b.ok) return { ok: false, timedOut: true, err: 'Enter 넣기 실패' };
    await pause(check);
    const tail = (await readScreen(bin, tab))?.tail;
    const s = screenOf(tail);
    if (!s.box) return { ok: false, timedOut: true, err: 'Enter 뒤 화면을 못 읽음' };
    if (s.state === 'working') return { ok: true, timedOut: false, err: '' };
    if (s.box.some((l) => l.includes(MARK) || l.includes('[Pasted text'))) { why = 'Enter 를 두 번 넣어도 입력 칸에 남음'; continue; }
    const ne = nonEmpty(tail);
    if (ne.slice(0, Math.max(0, ne.length - s.box.length - 3)).join('').includes(MARK)) return { ok: true, timedOut: false, err: '' };
    why = '입력 칸은 비었는데 제출된 흔적이 안 보임';
  }
  return { ok: false, timedOut: true, err: why };
}

// 탭 이름(세션 이름 알림용). 못 찾으면 ''
export async function tabTitle(handle, { bin = ORCA_BIN } = {}) {
  const { terms } = await list(bin);
  const t = terms ? byHandle(terms, handle) : null;
  return t ? String(t.title || '').slice(0, 60) : '';
}
// 탭들이 마지막으로 화면에 뭔가 낸 때(목표 스레드 머리의 「멈춤」 반응). 제목이 꼭 같은 탭 또는 번호로 고름.
//   돌려주는 것: [{ handle, at }](없는 탭은 빠짐) · null(목록을 못 읽음)
// 모든 탭의 마지막 출력 때(머리 반응의 멈춤 보기). 목록을 못 읽으면 null
export async function tabActivity({ bin = ORCA_BIN } = {}) {
  const { terms } = await list(bin);
  if (!terms) return null;
  return terms.map((t) => ({ handle: t.handle, title: String(t.title || ''), at: Number(t.lastOutputAt) || 0 }));
}
// 제목이 꼭 같은 탭들의 번호(알림판 글 · 결과가 같은 세션 것인지 볼 때). 목록을 못 읽으면 null
export async function tabsByTitle(title, { bin = ORCA_BIN } = {}) {
  const { terms } = await list(bin);
  const want = cleanTitle(title);
  return terms ? terms.filter((t) => want && t.title === want).map((t) => t.handle) : null;
}
// 지휘자로 칠 탭들(점검 · 설치 뒤 확인): 지휘자 폴더의 탭 가운데 제목을 정했으면 제목까지 맞는 것. 목록을 못 읽으면 null.
//   Claude 가 아닌 탭도 센다: 결과 통과 문(conductorTab)이 그 폴더의 탭을 모두 지휘자로 보기 때문(같은 기준)
export async function conductorTabs({ worktree = '', title = '', bin = ORCA_BIN } = {}) {
  const { terms } = await list(bin);
  return terms ? terms.filter((t) => samePath(t.worktreePath, worktree) && (!title || t.title === cleanTitle(title))) : null;
}

// 「프로젝트 - 워크트리」 꼴 탭 이름들(슬랙 글 검사: 사용자에게 보이는 글에 세션 이름을 쓰지 않게). 못 읽으면 빈 목록
export async function tabTitles({ bin = ORCA_BIN } = {}) {
  const { terms } = await list(bin);
  return terms ? [...new Set(terms.map((t) => String(t.title || '').trim()).filter((t) => / - /.test(t) && t.length <= 80))] : [];
}

// 그 탭이 지휘자 탭인지(결과 검토 문, 2단계). 지휘자 폴더의 탭이고, 설정에 제목(conductor.title)이 있으면 제목까지 맞아야 한다
//   (지휘자 폴더에 Claude 탭이 둘이면 넘기기도 제목으로 가르므로 같은 기준, 첫 검토).
//   돌려주는 것: 'yes' · 'no' · 'gone'(목록은 읽었는데 그 번호가 없음: 닫혔거나 Orca 를 다시 켜 번호가 바뀜) · 'unknown'(목록을 못 읽음, 다음에 다시)
export async function conductorTab(handle, { worktree = '', title = '', bin = ORCA_BIN } = {}) {
  if (!handle) return 'no';
  const { terms } = await list(bin);
  if (!terms) return 'unknown';
  const t = byHandle(terms, handle);
  if (!t) return 'gone';
  return samePath(t.worktreePath, worktree) && (!title || t.title === cleanTitle(title)) ? 'yes' : 'no';
}

// ---------- 세션 상태(「어디까지 했어?」 답, 2단계) ----------
// Orca 가 이미 계산해 둔 세션 상태만 읽는다(orca worktree ps). Claude 를 부르지 않고 탭에 아무것도 넣지 않아 쉬는 세션을 깨우지 않는다.
// 지휘자 층의 sessions.sh 와 같은 자료 · 같은 판정(허용 · 작업 · 확인 · 대기)인데, 그 출력에는 탭 번호가 없어
//   한 워크트리에 세션이 둘이면 맡은 탭을 가를 수 없고 키트 맥에는 그 스크립트가 없을 수 있어 여기서 직접 읽는다.
//   sessions.sh 의 트래커 백그라운드 셸 세기는 뺐다(그 셸만 남은 세션은 「대기」로 보임).
export function agentLabel(w, a) {
  const state = a?.state;
  if (state === 'blocked' || state === 'waiting') return '허용';
  const main = a?.mainAgent || {};
  if (state === 'working' && main.state !== 'done' && main.workingMode !== 'monitoring') return '작업';
  if (state === 'working') {
    if (a.subagentObservation === 'live' && (a.subagents || []).some((s) => s?.state === 'working')) return '작업';
    if (a.programStatus?.state === 'working' && main.workingMode !== 'monitoring') return '작업';
  }
  return w?.unread ? '확인' : '대기';
}
const RANK = { 작업: 0, 허용: 1, 확인: 2, 대기: 3 };
// 돌려주는 것: null(못 읽음) 또는 { byHandle(handle), byWorktree(path) } 각각 { label, at, last, topic } 또는 null(그 탭 · 폴더에 세션 없음)
export async function sessionStates({ bin = ORCA_BIN } = {}) {
  const r = await run(bin, ['worktree', 'ps', '--json'], 20000);
  if (!r.ok) return null;
  let ws;
  try {
    ws = JSON.parse(r.stdout || '{}')?.result?.worktrees;
  } catch {
    return null;
  }
  if (!Array.isArray(ws)) return null;
  const rows = [];
  for (const w of ws) {
    if (!w || w.isArchived) continue;
    for (const a of Array.isArray(w.agents) ? w.agents : []) {
      if (!a || (a.agentType && a.agentType !== 'claude')) continue;
      rows.push({ handle: typeof a.address === 'string' ? a.address : '', path: w.path, label: agentLabel(w, a), at: Number(a.updatedAt || w.lastOutputAt || w.lastActivityAt || 0) || 0, last: String(a.lastAssistantMessage || ''), topic: String(a.conversationName || a.taskTitle || ''), project: String(w.repo || ''), worktree: String(w.displayName || '') });
    }
  }
  return {
    byHandle: (h) => rows.find((x) => h && x.handle === h) || null,
    byWorktree: (p) => rows.filter((x) => samePath(x.path, p)).sort((a, b) => RANK[a.label] - RANK[b.label] || b.at - a.at)[0] || null,
    // 세션 이름(알림판 --from: 「프로젝트 - 워크트리」 · Orca 대화 이름 · 워크트리 표시 이름)으로 찾기. 하나로 갈리지 않으면 null
    byName: (n) => {
      const k = String(n || '').trim();
      if (!k) return null;
      const hit = rows.filter((x) => x.topic === k || `${x.project} - ${x.worktree}` === k || (x.project === k && x.worktree === k));
      const one = hit.length ? hit : rows.filter((x) => x.worktree === k && x.worktree !== 'main');
      return new Set(one.map((x) => `${x.project}\0${x.worktree}`)).size === 1 ? one[0] : null;
    },
  };
}
