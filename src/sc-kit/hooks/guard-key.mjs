#!/usr/bin/env node
// 슬랙 지휘 봇의 승인을 세션이 지어내지 못하게 막는 PreToolUse 훅(보안검토 키트 공개 판정, L-192 둘째 판 · 작업 끝 검토 고침).
//   지키는 것 셋:
//   1) 열지도 고치지도 못함: 승인 서명 키(~/.slack-conductor.key), 봇 토큰 파일(~/.slack-conductor.env),
//      설치본 state 의 승인 · 허용 기록 다섯 폴더(approvals · approvals-used · perms · perms-done · perms-used) 안의 것.
//      있는지 보기(ls · stat · test)만 둔다.
//   2) 고치지 못함: 설치본(~/Agents/slack-conductor) 전체. push 훅이 설치본 hooks/slack-approval.mjs 를 불러 쓰므로 한 줄만 바뀌어도
//      push · 머지 · 배포가 다 통한다. 셸 명령이 설치본을 짚으면(글롭 · 변수 · 이어진 cd 로 짚는 것도) 읽는 명령만 둔다.
//      저장소의 install.sh 를 돌리는 명령은 사용자 확인(슬랙 승인 카드가 있으면 그대로, 없으면 묻기).
//   3) 자리를 바꾸지 못함: 셸의 SC_HOME · SC_KEY_FILE · SC_TOKEN_FILE 정하기, sc 와 함께 HOME 정하기, Claude 설정 파일(settings*.json)의
//      env 에 SC_* · HOME · PATH · NODE_OPTIONS · DYLD_* 넣기(설치본은 그 값을 읽지 않고 sc · perm-hook 껍데기는 node 설정을 비우지만 겹으로, store.mjs PINNED).
//      탭 번호(ORCA_TERMINAL_HANDLE)도: sc 는 이 값으로 자기 탭을 알아, 바꿔 부르면 다른 탭의 승인을 「맞음」으로 받고 그 탭의 확인 표시까지 써 버림
//      대화 ID(CLAUDE_CODE_SESSION_ID)도 같은 틀로: 그 대화의 새 탭으로 옮긴 승인을 sc verify 가 이 값으로 가려서.
//      셸 펼침 읽기($X · ${X:-…})를 뺀 뒤 이름이 보이면 읽기 명령 · git 기록 · env 찍기만으로 된 명령일 때만 둠.
//      인터프리터 코드에 이름이 보이면 $ 가 붙어도 막음(셸이 펼치지 않는 글자 그대로라).
//   셸 명령은 따옴표 · 백슬래시 · $( ) · heredoc · 주석을 풀어 조각마다 본다(따옴표 안 글자를 명령으로 보지 않게, 작업 끝 검토).
//   봇(launchd 로 도는 워커)과 sc verify 는 node 안에서 읽으므로 이 훅에 걸리지 않는다.
//   전역 settings 의 PreToolUse 에 거는 것은 전역 훅 변경이라 사용자 「예」 뒤 지휘자가 한다(README 「키 지킴 훅」).
//   글자 검사라 다 막지는 못한다(겹 방어: 세션이 스크립트를 써서 돌리는 길은 못 봄, 진짜 경계는 다른 맥 사용자).
import * as fs from 'node:fs';
import * as os from 'node:os';
import nodePath from 'node:path';
import { fileURLToPath } from 'node:url';

// ---------- 윈도우(DESIGN 22장) ----------
// 윈도우에서는 경로를 Git Bash 꼴(/c/users/x/…, 작은 글자 드라이브)로 바꿔 맥과 같은 판정을 그대로 쓴다. 파일을 실제로 볼 때만 C:\… 로 되돌림.
//   C:\x · C:/x · /cygdrive/c/x · \\?\C:\x · \\localhost\c$\x 는 모두 /c/x 로, Git Bash 의 /tmp 는 사용자 임시 폴더로 봄.
//   맥에서는 아래가 다 그대로(경로 함수 · 파일 함수가 원래 것)라 판정이 바뀌지 않음
export const WIN = process.platform === 'win32';
const PX = WIN ? nodePath.posix : nodePath;
const { dirname, isAbsolute, join, relative } = PX;
// posix.resolve 는 윈도우에서 지금 폴더의 드라이브 글자를 떼므로(드라이브 없는 /… 꼴) 지금 폴더를 /c/… 꼴로 앞에 둠
const resolve = WIN ? (...a) => PX.resolve(toV(process.cwd()), ...a) : PX.resolve;
// 명령 머리의 .exe · .cmd 꼬리는 떼고 봄(grep.exe -r ~ 를 grep 으로)
const basename = WIN ? (p, e) => PX.basename(p, e).replace(/\.(?:exe|com|cmd|bat)$/i, '') : PX.basename;
const LOCAL = new Set(['localhost', '127.0.0.1', '[::1]', '::1', ...(WIN ? [String(os.hostname() || '').toLowerCase()] : [])].filter(Boolean));
export function toV(p) {
  if (!WIN || typeof p !== 'string' || !p) return p;
  let x = p.replace(/\\/g, '/');
  x = x.replace(/^\/\/[?.]\/(?:unc\/)?/i, (m) => (/unc/i.test(m) ? '//' : ''));
  x = x.replace(/^\/\/([^/]+)\/([a-z])\$(?=\/|$)/i, (m, h, d) => (LOCAL.has(h.toLowerCase()) ? `/${d.toLowerCase()}` : m));
  x = x.replace(/^\/(?:cygdrive|mnt)\/([a-z])(?=\/|$)/i, (m, d) => `/${d.toLowerCase()}`); // Git Bash 의 /cygdrive/c, WSL 의 /mnt/c
  x = x.replace(/^([a-z]):(?=\/|$)/i, (m, d) => `/${d.toLowerCase()}`);
  return x;
}
const TMP_V = WIN ? toV(os.tmpdir()) : '';
export function toN(p) {
  if (!WIN || typeof p !== 'string' || !p) return p;
  let x = p;
  if (/^\/tmp(?=\/|$)/i.test(x) && TMP_V) x = TMP_V + x.slice(4);
  const m = /^\/([a-z])(?=\/|$)/i.exec(x);
  if (m) x = `${m[1].toUpperCase()}:${x.slice(2) || '/'}`;
  return x; // 윈도우 파일 함수는 / 도 받음
}
const existsSync = WIN ? (p) => fs.existsSync(toN(p)) : fs.existsSync;
const readFileSync = WIN ? (p, o) => fs.readFileSync(typeof p === 'string' ? toN(p) : p, o) : fs.readFileSync;
const readdirSync = WIN ? (p, o) => fs.readdirSync(toN(p), o) : fs.readdirSync;
const statSync = WIN ? (p, o) => fs.statSync(toN(p), o) : fs.statSync;
// 윈도우는 짧은 이름(SLACK-~1.KEY) · 정션도 실제 긴 경로로 풀리게 native 로
const realpathSync = WIN ? (p) => toV(fs.realpathSync.native(toN(p))) : fs.realpathSync;
const homedir = WIN ? () => toV(os.homedir()) : os.homedir;
const userInfo = WIN ? () => { const u = os.userInfo(); return { ...u, homedir: toV(u.homedir) }; } : os.userInfo;
const envPath = (n) => toV(process.env[n]);

const NAME = 'slack-conductor';
const KEY_BASE = `.${NAME}.key`;
const ENV_BASE = `.${NAME}.env`;
const STATE_DIRS = ['approvals', 'approvals-used', 'perms', 'perms-done', 'perms-used'];
// 이 훅이 설치본(시험 폴더가 없는 판)에서 돌면 자기 폴더도 설치본으로 지킴
const SELF = (() => { try { return resolve(dirname(toV(fileURLToPath(import.meta.url))), '..'); } catch { return ''; } })();
const SELF_PINNED = !!SELF && !existsSync(join(SELF, 'test'));
const ACCT = (() => { try { return userInfo(); } catch { return null; } })();
// 홈은 둘 다(환경 변수 HOME 과 계정 정보): 세션이 HOME 을 바꿔도 진짜 홈의 키 · 설치본을 지킴
const HOMES = () => [...new Set([homedir(), ACCT?.homedir || ''].filter(Boolean))];
export const KEY_PATH = () => envPath('SC_KEY_FILE') || join(homedir(), KEY_BASE);

const real = (p) => { try { return realpathSync(p); } catch { return ''; } };
// 없는 경로도 있는 데까지 실제 경로로(링크 폴더 아래 새 파일 · /tmp 와 /private/tmp). 한 번 본 폴더는 기억함(긴 명령에서 느려지지 않게)
const CANON = new Map();
function canon(p) {
  const hit = CANON.get(p);
  if (hit !== undefined) return hit;
  let r = real(p);
  if (!r) { const d = dirname(p); r = d === p ? p : join(canon(d), basename(p)); }
  if (CANON.size > 20000) CANON.clear();
  CANON.set(p, r);
  return r;
}
// 폴더 안 이름(작은 글자): 낱말 하나짜리 이름이 그 폴더에 없으면 링크일 수 없어 실제 경로를 찾지 않음
const ENTRIES = new Map();
function entries(d) {
  let s = ENTRIES.get(d);
  if (!s) { try { s = new Set(readdirSync(d).map((n) => n.toLowerCase())); } catch { s = new Set(); } ENTRIES.set(d, s); }
  return s;
}

// 지킬 자리. 시험은 자리를 인자로 준다(환경 변수 자리는 지킬 곳을 더하기만 함)
export function places({ key, envFile, install } = {}) {
  const homes = HOMES();
  const uniq = (a) => [...new Set(a.filter(Boolean))];
  const files = uniq([toV(key) || KEY_PATH(), envPath('SC_TOKEN_FILE'), toV(envFile), ...homes.flatMap((h) => [join(h, KEY_BASE), join(h, ENV_BASE)])]);
  const installs = uniq([toV(install), envPath('SC_HOME'), SELF_PINNED ? SELF : '', ...homes.map((h) => join(h, 'Agents', NAME))]);
  const dirs = uniq(installs.flatMap((i) => STATE_DIRS.map((d) => join(i, 'state', d))));
  const vars = (a) => uniq(a.flatMap((p) => [p, canon(p)]));
  const T = { key: toV(key) || KEY_PATH(), files: vars(files), dirs: vars(dirs), installs: vars(installs) };
  const lo = (a) => a.map((p) => low(p).replace(/\/+$/, ''));
  Object.assign(T, { lf: lo(T.files), ld: lo(T.dirs), li: lo(T.installs) });
  // 설치본의 위 폴더(바로 위 폴더와 홈 안의 위 폴더들): 옮기거나 지우면 push 훅이 설치본을 못 불러 그냥 통함(mv ~/Agents …, 작업 끝 검토)
  const anc = [];
  for (const i of T.installs) {
    anc.push(dirname(i));
    for (let a = dirname(dirname(i)); a !== dirname(a); a = dirname(a)) if (homes.some((h) => holds(h, a) && !same(h, a))) anc.push(a);
  }
  T.la = lo([...new Set(anc)]);
  return T;
}

// 아는 도구는 무엇을 열지 정하는 칸만 봄(글 내용 · 찾는 말에 키 이름이 있는 것은 무해: README 고치기 · 이름 찾기를 막지 않게).
const FIELDS = {
  Read: ['file_path'], Write: ['file_path'], Edit: ['file_path'], MultiEdit: ['file_path'], NotebookEdit: ['notebook_path'], NotebookRead: ['notebook_path'],
  Grep: ['path', 'glob'], Glob: ['pattern', 'path'], LS: ['path'], Bash: ['command'], PowerShell: ['command'],
};
// 파일을 열지 않는 도구(지시문 · 할 일 · 메시지 글): 안 봄. 하위 에이전트 · 다른 세션의 도구 호출은 그쪽에서 이 훅을 다시 지남(matcher "*" 로 바꿀 때 지시문에 키 이름이 있다고 막지 않게, 작업 끝 검토)
const SKIP = new Set(['Agent', 'Task', 'TodoWrite', 'TaskCreate', 'TaskUpdate', 'TaskList', 'TaskGet', 'TaskStop', 'TaskOutput', 'SendMessage', 'AskUserQuestion', 'Skill',
  'ToolSearch', 'WebSearch', 'WebFetch', 'Workflow', 'ScheduleWakeup', 'CronCreate', 'CronDelete', 'CronList', 'PushNotification', 'EnterPlanMode', 'ExitPlanMode',
  'ReadNotifications', 'ListAgents', 'SendFeedback', 'ReportFindings', 'EndConversation', 'RemoteTrigger', 'McpTaskCheck', 'ListMcpResourcesTool']);
const WRITERS = new Set(['Write', 'Edit', 'MultiEdit', 'NotebookEdit']);
const SHELL_TOOLS = new Set(['Bash', 'PowerShell']);
// 칸 이름과 글자(모르는 도구용)
function pairs(v, k = '', out = []) {
  if (typeof v === 'string') out.push([k, v]);
  else if (Array.isArray(v)) for (const x of v) pairs(x, k, out);
  else if (v && typeof v === 'object') for (const [kk, x] of Object.entries(v)) pairs(x, kk, out);
  return out;
}
const low = (p) => String(p).toLowerCase(); // 맥 파일 시스템은 대소문자를 가리지 않음
const holds = (dir, p) => { const d = low(dir).replace(/\/+$/, ''); const x = low(p); return x === d || x.startsWith(d + '/'); };
const same = (a, b) => low(a).replace(/\/+$/, '') === low(b).replace(/\/+$/, '');
// 키 이름 꼴: 그대로 · 글롭(* ? [ ] { }) · 따옴표 · 백슬래시로 쪼갠 것(.sl''ack-con\ductor.key)을 붙여 봄
const squash = (s) => s.replace(/['"\\]/g, '');
const PH = '\u0001'; // 셸 펼침 자리(모르는 변수 · 명령 치환): 무엇이든
const ME = ACCT?.username || '';
// 셸 펼침: ~ · ~계정 · $HOME 은 홈으로, 아는 변수(같은 명령의 「이름=값」, 훅 환경)는 그 값으로, 그 밖(명령 치환 · 모르는 변수)은 PH
// \\localhost\c$ · //이 PC/c$ 관리 공유: $ 를 변수로 보기 전에 드라이브로 바꿈(윈도우만)
const unAdmin = (w) => (WIN ? String(w).replace(/^(?:\\\\|\/\/)([^\\/]+)[\\/]([a-z])\$(?=[\\/]|$)/i, (m, hh, d) => (LOCAL.has(hh.toLowerCase()) ? `/${d.toLowerCase()}` : m)) : w);
function expand(w, V = null) {
  const h = homedir();
  w = unAdmin(w);
  let x = w.replace(/^~([A-Za-z0-9._-]*)(?=\/|$)/, (m, u) => (!u ? h : u === ME && ACCT?.homedir ? ACCT.homedir : join(dirname(ACCT?.homedir || h), u)));
  x = x.replace(/\$\{HOME\}|\$HOME(?![\w])/g, h);
  x = x.replace(/\$\{([A-Za-z_]\w*)\}|\$([A-Za-z_]\w*)/g, (m, a, b) => { const v = V ? V(a || b) : undefined; return v === undefined ? PH : v; });
  x = x.replace(/\$\([^)]*\)?|\$\{[^}]*\}?|\$\d|`[^`]*`?|\$/g, PH);
  return WIN ? toV(x) : x;
}
// {a,b} 펼치기(안쪽부터, 64개까지). {1..3} 같은 꼴은 그대로
function braces(x, out = [], depth = 0) {
  const m = /\{([^{}]*,[^{}]*)\}/.exec(x);
  if (!m || out.length >= 64 || depth > 6) { out.push(x); return out; }
  for (const alt of m[1].split(',')) braces(x.slice(0, m.index) + alt + x.slice(m.index + m[0].length), out, depth + 1);
  return out;
}
// 글롭을 정규식으로. * ? [..] 는 한 조각(/ 사이) 안, ** 는 여러 조각. dot=false(셸)면 조각 머리의 * ? [..] 가 점에 맞지 않음
//   (bash 의 ~/* 는 숨은 파일을 펴지 않음). 찾기 도구(ripgrep)는 dot=true. 짝 없는 [ 는 글자 그대로, 못 만들면 null(던지지 않음)
function globRe(g, dot = false, ph = '[^/]*') {
  let r = '';
  for (let i = 0; i < g.length; i++) {
    const c = g[i];
    const nd = !dot && (i === 0 || g[i - 1] === '/') ? '(?!\\.)' : '';
    if (c === PH) r += ph;
    else if (c === '*') {
      let e = i;
      while (g[e + 1] === '*') e++;
      if (e === i) r += `${nd}[^/]*`;
      else if (g[e + 1] === '/') { r += `(?:${nd}.*/)?`; i = e + 1; } // **/ 는 폴더 0개도
      else { r += `${nd}.*`; i = e; }
    } else if (c === '?') r += `${nd}[^/]`;
    else if (c === '[') {
      const e = g.indexOf(']', i + 2);
      if (e < 0) { r += '\\['; continue; }
      const body = g.slice(i + 1, e).replace(/^[!^]/, '^').replace(/\\/g, '\\\\').replace(/\]/g, '\\]');
      r += `${nd}[${body}]`;
      i = e;
    } else r += c.replace(/[.+^$()|\\\]{}]/g, '\\$&');
  }
  try { return new RegExp(`^${r}$`, 'i'); } catch { try { return new RegExp(`^${r.replace(/\[[^\]]*\]/g, '.')}$`, 'i'); } catch { return null; } }
}
const isGlob = (x) => /[*?[\]\u0001]/.test(x);
// 셸이 펼 글롭을 있는 파일로 펴 봄(settin[g]s.json · .cl?ude 처럼 쓴 설정 파일 자리, 작업 끝 검토 둘째 바퀴). PH 는 펴지 않음, 64개까지
function globPaths(x, lim = 64) {
  if (!isAbsolute(x) || x.includes(PH) || !/[*?[]/.test(x)) return [];
  let cur = ['/'];
  for (const part of x.split('/').filter(Boolean)) {
    const re = /[*?[]/.test(part) ? globRe(part) : null;
    const next = [];
    for (const d of cur) {
      if (!re) { next.push(join(d, part)); continue; }
      let ns = [];
      try { ns = readdirSync(d).slice(0, 500); } catch {}
      for (const n of ns) if (re.test(n)) next.push(join(d, n));
    }
    cur = next.slice(0, lim);
    if (!cur.length) break;
  }
  return cur;
}
const isDir = (p) => { try { return statSync(p).isDirectory(); } catch { return false; } };
// 글롭이 맞춰 볼 후보: 지킬 파일은 그 경로, 지킬 폴더는 그 폴더와 그 안 이름(있는 파일 + 기록 꼴 이름. 다섯 폴더는 하위 폴더가 없음)
const PROBES = ['0123456789.json', '0123456789.used', 'x'];
function names(d) { let n = []; try { n = readdirSync(d).slice(0, 300); } catch {} return [...new Set([...n, ...PROBES])]; }
function cands(T) {
  if (!T._cands) T._cands = [...T.files, ...T.dirs.flatMap((d) => [d, ...names(d).map((n) => join(d, n))])];
  return T._cands;
}
// 글롭 낱말의 끝 조각이 키 · 토큰 이름 조각을 담고 그 이름에 맞는가(같은 명령 안 cd 뒤 상대 글롭 · find -name 의 이름 글롭).
//   조각은 3자 넘게(점으로 시작하면 2자), 「.key」 · 「.env」 안의 글자만이면 셈하지 않음(*.key 는 흔함)
const BASES = [KEY_BASE, ENV_BASE];
function fragHit(seg, bases) {
  const frags = seg.toLowerCase().split(/\*+|\?|\[[^\]]*\]|\u0001/).filter((f) => f.length >= 3 || (f.length === 2 && f[0] === '.'));
  if (!frags.some((f) => !['.key', '.env'].some((e) => e.includes(f)) && bases.some((b) => b.includes(f)))) return false;
  const re = globRe(seg, true);
  return !re || bases.some((b) => re.test(b));
}
// 글자 그대로인 낱말 x 를 폴더 d 기준으로 편 경로와 그 실제 경로. 낱말 하나짜리 이름이 d 에 없으면 실제 경로 찾기를 건너뜀
function forms(d, x) {
  const ax = d ? resolve(d, x) : resolve(x);
  if (d && !x.includes('/') && x !== '..' && x !== '.' && !entries(d).has(x.toLowerCase())) return [ax, join(canon(d), x)];
  return [ax, canon(ax)];
}
const isTargetP = (p, T) => { const x = low(p); return T.lf.includes(x) || T.ld.some((d) => x === d || x.startsWith(d + '/')); };
const inInstallP = (p, T) => { const x = low(p); return T.li.some((i) => x === i || x.startsWith(i + '/')); };
const isTarget = (ax, T) => isTargetP(ax, T) || isTargetP(canon(ax), T);
const inInstall = (ax, T) => inInstallP(ax, T) || inInstallP(canon(ax), T);
// 낱말 하나가 지킬 것(키 · 토큰 파일, 다섯 폴더와 그 안)을 짚는가: 글롭이면 폴더(지금 폴더 · 명령 안 cd 자리) 기준 전체 경로로 펴서
//   후보에 맞춰 보고(../ 도 풂), 글자 그대로면 링크를 따라가 봄
function wordHit(w, dirs, c) {
  if (!w) return false;
  if (w.length > 4096) return /[*?[\]$`]/.test(w); // 아주 긴 낱말: 글롭 · 펼침이 보이면 막음(자르면 그 뒤를 못 봄)
  const x0 = expand(w, c.V);
  if (x0 === PH) return false; // 낱말 전체가 모르는 변수 하나(echo $PATH 를 막지 않게)
  for (const x of braces(x0)) {
    if (x === PH) continue;
    const glob = isGlob(x);
    for (const d of isAbsolute(x) ? [''] : dirs) {
      if (glob) {
        const re = globRe(d ? resolve(d, x) : resolve(x), c.dot);
        if (!re || cands(c.T).some((k) => re.test(k))) return true;
      } else if (forms(d, x).some((p) => isTargetP(p, c.T))) return true;
    }
    if (glob && c.frag && fragHit(basename(x), c.bases)) return true; // 경로 칸(찾기 도구 등)은 자리가 정해져 있어 안 봄
  }
  return false;
}
// 설치본 안 파일 · 폴더의 상대 경로(작은 글자). 앞이 모르는 변수인 낱말($D/hooks/x)이 설치본 안을 가리킬 수 있는지 볼 때 씀
let TREE = null;
function tree(T) {
  if (TREE) return TREE;
  const out = new Set();
  const walk = (root, d, depth) => {
    let es = [];
    try { es = readdirSync(d, { withFileTypes: true }); } catch { return; }
    for (const e of es.slice(0, 400)) {
      const p = join(d, e.name);
      out.add(low(relative(root, p)));
      if (e.isDirectory() && depth < 4 && !(depth >= 1 && low(relative(root, d)).startsWith('state'))) walk(root, p, depth + 1);
    }
  };
  for (const i of T.installs) if (existsSync(i)) walk(i, i, 0);
  for (const x of ['hooks/slack-approval.mjs', 'hooks/guard-key.mjs', 'hooks/slack-permission.mjs', 'bot/lib/store.mjs', 'bot/lib/approve.mjs', 'bot/lib/perm.mjs', 'bin/sc', 'bin/perm-hook', 'run.sh', 'state', ...STATE_DIRS.map((s) => `state/${s}`)]) out.add(x);
  TREE = [...out];
  return TREE;
}
// 글롭 · 모르는 변수가 든 경로가 설치본(또는 그 위 폴더)에 맞을 수 있는가: 조각별로 맞춰 봄. ** 와 모르는 변수는 여러 조각도 됨
//   2 = 설치본이나 그 안, 1 = 설치본의 위 폴더만, 0 = 아님
function globTouches(ax, T) {
  const a = ax.split('/').filter(Boolean);
  let best = 0;
  for (const inst of T.installs) {
    const s = inst.split('/').filter(Boolean);
    let ok = true;
    let open = false;
    for (let k = 0; k < Math.min(a.length, s.length); k++) {
      if (a[k] === '**') { open = true; break; } // 여기부터는 무엇이든 될 수 있음: 앞이 맞았으면 맞음
      if (a[k].includes(PH)) { // 모르는 변수는 / 도 담을 수 있음: 그 앞 글자가 이 조각 머리에 맞으면 여기부터 무엇이든
        const re = globRe(`${a[k].slice(0, a[k].indexOf(PH))}*`, true);
        if (!re || re.test(s[k])) open = true;
        else ok = false;
        break;
      }
      const re = globRe(a[k], true);
      if (re && !re.test(s[k])) { ok = false; break; }
    }
    if (ok) best = Math.max(best, open || a.length >= s.length ? 2 : 1);
  }
  return best;
}
// 낱말 하나가 설치본을 짚는가(쓰기 검사용): 2 = 설치본이나 그 안, 1 = 설치본의 위 폴더(~/Agents 등), 0 = 아님.
//   앞이 모르는 변수면($D/hooks/x) 뒤 조각이 설치본 안 경로 끝과 맞는지로 봄. 조각 하나짜리는 설치본에만 있는 이름일 때만(run.sh · README.md 같은 흔한 이름은 아님)
const DISTINCT = /^(?:slack-approval|slack-permission|guard-key|guard-patch|approve|perm|store|perm-hook|approvals(?:-used)?|perms(?:-done|-used)?)(?:\.mjs)?$/i;
function touchWord(w, dirs, c) {
  if (!w) return 0;
  if (w.length > 4096) return /agents|conductor/i.test(w) ? 2 : 0;
  const x0 = expand(w.replace(/^--?[\w-]+=/, ''), c.V);
  if (!x0 || x0 === PH || x0.startsWith('-')) return 0;
  let best = 0;
  for (const x of braces(x0)) {
    if (x.startsWith(PH)) {
      const rest = x.slice(1).replace(/^\/+/, '');
      // 글자 없이 변수 · 글롭 · 확장자뿐이면($a/$b · $D/*.mjs · $G/$g.mjs) 어디든 될 수 있어 셈하지 않음(흔한 꼴을 막지 않게)
      if (rest.replace(/[\u0001*?/]|\[[^\]]*\]|\.[\w]+$/g, '').length < 3) continue;
      if (/slack-?conductor|(?:^|\/)agents\/(?:[*?[\u0001]|slack)|(?:^|\/)bot\/lib\//i.test(rest)) return 2;
      // 조각 가운데 설치본에만 있는 이름(slack-approval.mjs · store.mjs · approvals …)에 맞는 것이 있을 때만(state/*.log · bin/*.mjs · launchd/*.plist 같은 흔한 꼴은 아님)
      const pool = tree(c.T).map((p) => basename(p)).filter((n) => DISTINCT.test(n));
      const lit = (q) => q.replace(/[\u0001*?]|\[[^\]]*\]|\.\w+$/g, '').length >= 3;
      if (rest.split('/').some((q) => { if (!lit(q)) return false; const re = globRe(q, true, '.*'); return !re || pool.some((n) => re.test(n)); })) return 2;
      continue;
    }
    for (const d of isAbsolute(x) ? [''] : dirs) {
      if (isGlob(x)) best = Math.max(best, globTouches(d ? resolve(d, x) : resolve(x), c.T));
      else for (const p of forms(d, x)) best = Math.max(best, inInstallP(p, c.T) ? 2 : c.T.la.includes(low(p).replace(/\/+$/, '')) ? 1 : 0);
      if (best === 2) return 2;
    }
  }
  return best;
}
// 이름으로 보이는 키 · 토큰 파일(.slack-conductor.key · .env, 또는 .slack-conductor 뒤 글롭 · 변수). 실행 이름 com.….slack-conductor.worker 는 아님
const NAME_HIT = (t, kb) => (kb.includes('slack') && t.includes(kb)) || t.includes(`${NAME}.key`) || t.includes(`${NAME}.env`) || /(?<![\w-])\.slack-conductor(?![\w-])/.test(t);
// 폴더를 통째로 읽는 셸 명령(재귀 grep · rg · tar · zip · rsync · cp -r · find -exec): 지킬 것이 든 폴더나 그 위 폴더를 주면 막음
//   명령 머리로 봄(인자의 a.zip 같은 파일 이름에 걸리지 않게). 홈 바로 밑으로 푸는 것(ditto -x -k a.zip ~/)도 열쇠 파일을 덮어쓸 수 있어 막음
const RECUR_HEADS = new Set(['rg', 'ag', 'ack', 'tar', 'gtar', 'bsdtar', 'zip', 'unzip', '7z', '7za', 'rsync', 'ditto', 'pax', 'cpio']);
function recurSeg(g, next) {
  const b = basename(g.rc.head);
  const a = g.rc.args;
  if (RECUR_HEADS.has(b)) return true;
  if (/^[ef]?grep$/.test(b)) return a.some((x) => /^-[a-zA-Z]*[rR]/.test(x) || /^--(?:dereference-)?recursive$/.test(x) || /^--directories=recurse$/.test(x)) || a.includes('recurse');
  if (b === 'cp' || b === 'scp' || b === 'gcp') return a.some((x) => /^-[a-zA-Z]*[rRa]/.test(x) || x === '--recursive' || x === '--archive');
  if (b === 'find') return a.some((x) => /^-(?:exec|execdir|ok|okdir)$/.test(x)) || (!!next && next.words[0] === 'xargs');
  return false;
}

// ---------- 셸 명령 풀기 ----------
// 따옴표 · 백슬래시 · $'…' · $( ) · ` ` · <( ) · heredoc · 주석을 보고 단순 명령 조각 [{ words, reds, hd }] 으로 나눈다.
//   낱말은 따옴표를 뗀 글자(명령 치환 자리는 PH, 변수는 글자 그대로 두고 expand 가 폄). 명령 치환 안 · 셸의 -c 글 · eval 글 ·
//   셸에 넘기는 heredoc 몸 · 따옴표 없는 heredoc 몸의 명령 치환도 조각으로 더한다.
// 명령 자리인지(앞이 여는 자리 · ; & | 줄바꿈이거나 then · do 같은 낱말): case · esac 를 낱말 글자와 가름
const CMD_KW = new Set(['then', 'do', 'else', 'elif', '!', 'time', '{', 'if', 'while', 'until', 'coproc', 'repeat']); // if · while · until 뒤 case 도(작업 끝 검토 둘째 바퀴)
function cmdPos(s, j, start) {
  let k = j - 1;
  while (k > start && (s[k] === ' ' || s[k] === '\t')) k--;
  if (k <= start || '(;&|\n'.includes(s[k])) return true;
  let b = k;
  while (b > start && !/[\s;&|()]/.test(s[b - 1])) b--;
  return CMD_KW.has(s.slice(b, k + 1));
}
// s[i] === '(' 의 짝 ')' 자리(따옴표 · 백슬래시 · 주석 건너뜀). case 의 「패턴)」 은 짝으로 세지 않음:
//   $(case x in a) … ;; esac) 를 패턴의 ) 에서 끊으면 뒤 명령이 앞 명령의 낱말로 붙어 안 보였음(작업 끝 검토)
function closeAt(s, i) {
  let depth = 0;
  const cases = []; // 열린 case 마다 그때의 깊이
  for (let j = i; j < s.length; j++) {
    const c = s[j];
    if (c === '\\') { j++; continue; }
    if (c === "'") { const e = s.indexOf("'", j + 1); if (e < 0) return s.length; j = e; continue; }
    if (c === '"') { let k = j + 1; while (k < s.length && s[k] !== '"') { if (s[k] === '\\') k++; k++; } j = k; continue; }
    if (c === '#' && j > i && /[\s;&|(]/.test(s[j - 1])) { const e = s.indexOf('\n', j); if (e < 0) return s.length; j = e - 1; continue; }
    if ((c === 'c' || c === 'e') && j > i && /[\s;&|(]/.test(s[j - 1])) {
      const w = /^(?:case(?=\s)|esac(?=[\s;&|)]|$))/.exec(s.slice(j, j + 5));
      if (w && cmdPos(s, j, i)) { if (w[0] === 'case') cases.push(depth); else cases.pop(); j += 3; continue; }
    }
    if (c === '(') depth++;
    else if (c === ')') {
      if (cases.length && cases[cases.length - 1] === depth) continue; // case 패턴의 끝
      if (--depth === 0) return j;
    }
  }
  return s.length;
}
// s[j] 가 $( 인 자리: $(( … )) 산술이면 그 안의 $( ) · ` ` 를 명령으로(셸은 산술 안의 치환도 돌림, 작업 끝 검토),
//   아니면($( (…) ) 를 붙여 쓴 것 포함) 안을 명령으로. 닫는 ) 자리를 돌려줌
function substAt(s, j, depth, out) {
  const e = closeAt(s, j + 1);
  if (s[j + 2] === '(' && closeAt(s, j + 2) === e - 1) substs(s.slice(j + 3, e - 1), depth + 1, out);
  else parseShell(s.slice(j + 2, e), depth + 1, out);
  return e;
}
function substs(body, depth, out) { // 따옴표 없는 heredoc 몸 · 글 안의 $( ) · ` ` 만 명령으로
  if (depth > 8) return;
  for (let j = 0; j < body.length; j++) {
    if (body[j] === '\\') { j++; continue; }
    if (body[j] === '$' && body[j + 1] === '(') j = substAt(body, j, depth, out);
    else if (body[j] === '`') { const e = body.indexOf('`', j + 1); const z = e < 0 ? body.length : e; parseShell(body.slice(j + 1, z), depth + 1, out); j = z; }
  }
}
const ANSI_C = { n: '\n', t: '\t', r: '\r', a: '\x07', b: '\b', e: '\x1b', E: '\x1b', f: '\f', v: '\v' };
export function parseShell(src, depth = 0, out = []) {
  if (depth > 8 || out.length > 5000) return out;
  let seg = { words: [], reds: [] };
  let cur = null; // 지금 낱말(null = 낱말 없음)
  let red = null; // 다음 낱말이 넘기기 자리: '>' | '<' | '<<' | '<<-'
  let hdq = false; // heredoc 끝 글자에 따옴표가 있었는지(있으면 몸은 글자 그대로)
  const hds = []; // 이 줄에서 기다리는 heredoc
  const add = (t) => { cur = (cur ?? '') + t; };
  const word = () => {
    if (cur === null) return;
    if (red === '<<' || red === '<<-') hds.push({ delim: cur, quoted: hdq, strip: red === '<<-', seg });
    else if (red === '<<<') { (seg.hs ||= []).push(seg.words.length); seg.words.push(cur); } // here-string 글: 보통 낱말이되 자리를 적어 둠(표준 입력 코드)
    else if (red) seg.reds.push({ out: red === '>', to: cur });
    else seg.words.push(cur);
    cur = null; red = null; hdq = false;
  };
  const end = () => { word(); if (seg.words.length || seg.reds.length) { seg.d = depth; out.push(seg); } seg = { words: [], reds: [] }; };
  const sub = (body) => parseShell(body, depth + 1, out);
  const bodies = (i) => {
    while (hds.length) {
      const h = hds.shift();
      const lines = [];
      while (i < src.length) {
        const e = src.indexOf('\n', i);
        const z = e < 0 ? src.length : e;
        const line = src.slice(i, z);
        i = z + 1;
        if ((h.strip ? line.replace(/^\t+/, '') : line) === h.delim) break;
        lines.push(line);
      }
      const body = lines.join('\n');
      (h.seg.hd ||= []).push(body);
      if (!h.quoted) substs(body, depth, out);
    }
    return i;
  };
  let i = 0;
  while (i < src.length) {
    const c = src[i];
    if (c === '\\') { if (src[i + 1] === '\n') { i += 2; continue; } add(src[i + 1] ?? ''); if (red) hdq = true; i += 2; continue; }
    if (c === "'") { const e = src.indexOf("'", i + 1); const z = e < 0 ? src.length : e; add(src.slice(i + 1, z)); if (red) hdq = true; i = z + 1; continue; }
    if (c === '$' && src[i + 1] === "'") {
      let j = i + 2;
      let s = '';
      // \n · \t · \x2e · \056 · . 같은 이스케이프는 셸처럼 글자로 풂(IFS=$'\n' 을 IFS=n 으로 보던 것, 작업 끝 검토 둘째 바퀴)
      while (j < src.length && src[j] !== "'") {
        if (src[j] !== '\\') { s += src[j++]; continue; }
        const m = /^(?:x([0-9a-fA-F]{1,2})|u([0-9a-fA-F]{1,4})|U([0-9a-fA-F]{1,8})|([0-7]{1,3})|c(.))/s.exec(src.slice(j + 1, j + 10));
        if (m) {
          const cp = m[1] ? parseInt(m[1], 16) : m[2] ? parseInt(m[2], 16) : m[3] ? parseInt(m[3], 16) : m[4] ? parseInt(m[4], 8) : m[5].charCodeAt(0) & 31;
          s += cp <= 0x10ffff ? String.fromCodePoint(cp) : '';
          j += 1 + m[0].length;
          continue;
        }
        const e = src[j + 1] ?? '';
        s += ANSI_C[e] ?? e;
        j += 2;
      }
      add(s); if (red) hdq = true; i = j + 1; continue;
    }
    if (c === '"') {
      let j = i + 1;
      let s = '';
      while (j < src.length && src[j] !== '"') {
        const d = src[j];
        if (d === '\\') { const e = src[j + 1] ?? ''; s += WIN && !/[$`"\\\n]/.test(e) ? `\\${e}` : e; j += 2; continue; } // 윈도우: "C:\x\..\y" 의 \ 를 남김
        if (d === '$' && src[j + 1] === '(') { const e = substAt(src, j, depth, out); s += PH; j = e + 1; continue; }
        if (d === '`') { const e = src.indexOf('`', j + 1); const z = e < 0 ? src.length : e; sub(src.slice(j + 1, z)); s += PH; j = z + 1; continue; }
        s += d; j++;
      }
      add(s); if (red) hdq = true; i = j + 1; continue;
    }
    if (c === '$' && src[i + 1] === '(') { const e = substAt(src, i, depth, out); add(PH); i = e + 1; continue; }
    if (c === '`') { const e = src.indexOf('`', i + 1); const z = e < 0 ? src.length : e; sub(src.slice(i + 1, z)); add(PH); i = z + 1; continue; }
    if ((c === '<' || c === '>') && src[i + 1] === '(') { const e = closeAt(src, i + 1); sub(src.slice(i + 2, e)); add(PH); i = e + 1; continue; } // <( ) >( )
    if (c === '#' && cur === null) { while (i < src.length && src[i] !== '\n') i++; continue; }
    if (c === ' ' || c === '\t' || c === '\r') { word(); i++; continue; }
    if (c === '\n') { end(); i = bodies(i + 1); continue; }
    if (c === '&' && src[i + 1] === '>') { word(); red = '>'; i += src[i + 2] === '>' ? 3 : 2; continue; } // &> &>>
    if (c === ';' || c === '&' || c === '|' || c === '(' || c === ')' || c === '{' && cur === null && /[\s;&|]/.test(src[i + 1] || ' ')) {
      const pipe = c === '|' && src[i + 1] !== '|';
      // name() { … } 함수 정의(이름=() 빈 배열 정하기는 아님, 작업 끝 검토 둘째 바퀴)
      if (c === '(' && (cur !== null || seg.words.length) && !(cur !== null && /^[A-Za-z_]\w*(?:\[[^\]]*\])?\+?=$/.test(cur)) && /^[ \t]*\)/.test(src.slice(i + 1, i + 40))) out.fdef = true;
      end();
      if (pipe) seg.pin = true; // 앞 조각 출력을 받는 조각
      i += (c === ';' || c === '&' || c === '|') && src[i + 1] === c ? 2 : 1;
      if (c === '|' && src[i] === '&') i++;
      continue;
    }
    if (c === '>' || c === '<') {
      if (cur !== null && /^\d+$/.test(cur)) cur = null; // 앞의 fd 번호
      else word();
      if (c === '<' && src.startsWith('<<<', i)) { red = '<<<'; i += 3; continue; } // 다음 낱말은 글(보통 낱말로, seg.hs 에 자리)
      if (c === '<' && src[i + 1] === '<') { red = src[i + 2] === '-' ? '<<-' : '<<'; i += red.length; continue; }
      if (c === '<' && src[i + 1] === '>') { red = '>'; i += 2; continue; } // <> 읽고 쓰기
      let j = i + 1;
      if (c === '>' && src[j] === '>') j++;
      if (src[j] === '|' || src[j] === '!') j++;
      if (src[j] === '&') { // >&2 · <&0 · >&- 은 복사(자리 없음), >&파일 은 파일
        if (/[\d-]/.test(src[j + 1] || '')) { j++; while (/[\d-]/.test(src[j] || '')) j++; i = j; continue; }
        j++;
      }
      red = c === '>' ? '>' : '<';
      i = j;
      continue;
    }
    add(c); i++;
  }
  end();
  if (hds.length) bodies(src.length);
  return out;
}
const KW = new Set(['if', 'then', 'else', 'elif', 'do', 'while', 'until', '!', '{', '}', 'fi', 'done', 'esac', 'in', 'case', 'function', 'select', 'coproc', 'repeat', 'time']);
const ASSIGN = /^[A-Za-z_]\w*(?:\[[^\]]*\])?\+?=/;
// 감싸는 명령(env · nohup · xargs …) 뒤의 진짜 명령. 앞 「이름=값」 은 assigns 로
const WRAP = new Set(['env', 'command', 'builtin', 'exec', 'nohup', 'nice', 'sudo', 'doas', 'caffeinate', 'timeout', 'gtimeout', 'xargs', 'noglob', 'stdbuf', 'arch', 'chronic', 'unbuffer']);
const ARG_OPTS = { env: /^-[uPCS]$/, sudo: /^-[ugpCDhrtTU]$/, nice: /^-n$/, xargs: /^-[IinLPsEdaJR]$/, caffeinate: /^-[tw]$/, timeout: /^-[sk]$/, gtimeout: /^-[sk]$/, stdbuf: /^-[ioe]$/, arch: /^-[a-z]$/ };
export function realCmd(words) {
  let i = 0;
  const assigns = [];
  const unsets = [];
  let loopVar = '';
  while (i < words.length && (KW.has(words[i]) || ASSIGN.test(words[i]))) {
    if (words[i] === 'for' || words[i] === 'select') { loopVar = words[i + 1] || ''; i += 2; continue; }
    if (ASSIGN.test(words[i])) assigns.push(words[i]);
    i++;
  }
  if (words[i] === 'for' || words[i] === 'select') return { head: '', args: [], assigns, loopVar: words[i + 1] || '', unsets };
  let head = words[i] || '';
  let args = words.slice(i + 1);
  for (let n = 0; n < 6 && WRAP.has(basename(head)); n++) {
    const w = basename(head);
    let k = 0;
    while (k < args.length) {
      const a = args[k];
      if (w === 'env' && ASSIGN.test(a)) { assigns.push(a); k++; continue; }
      // env -u 이름 · -u이름 · -iu 이름 · --unset(=)이름: 그 이름을 지우는 정하기(대화 ID · 탭 번호 지우기). 정하기 검사에만 쓰고
      //   변수 표 · runEnv 에는 넣지 않음: 지우기는 자식에게만 닿고 이 셸의 $이름 펼침은 그대로라, 빈 값으로 적으면 설치본 · 설정 파일 경로를
      //   잘못 펼쳐 지나감(env -u D rm -rf "$D/hooks", 작업 끝 검토)
      const um = w === 'env' ? /^(?:-[iv0]*u|--unset=?)(.*)$/.exec(a) : null;
      if (um) { const n = um[1] || args[k + 1] || ''; if (n) unsets.push(n); k += um[1] ? 1 : 2; continue; }
      if (a.startsWith('-') && a !== '-') { k += ARG_OPTS[w]?.test(a) ? 2 : 1; continue; }
      if ((w === 'timeout' || w === 'gtimeout') && /^\d/.test(a)) { k++; continue; }
      if (w === 'nice' && /^\d+$/.test(a)) { k++; continue; }
      break;
    }
    if (k >= args.length) return { head, args, assigns, loopVar, unsets };
    head = args[k];
    args = args.slice(k + 1);
  }
  return { head, args, assigns, loopVar, unsets };
}
// grep · rg · sed · awk 의 첫 글(-e · -f 가 없을 때)이 조각 낱말 몇째인가(없으면 -1). 값을 받는 옵션(-m 1 · -A 3 · -C 2 · -d …)의 값은 건너뜀
const PAT_OPTS = { grep: /^-[ABCDdmf]$|^--(?:context|max-count|after-context|before-context)$/, sed: /^-[f]$/, awk: /^-[fvF]$/, rg: /^-[ABCmgtTMj]$|^--(?:glob|type|max-count)$/ };
function patternAt(g) {
  let b = basename(g.rc.head);
  b = /^[ef]?grep$/.test(b) ? 'grep' : b === 'gsed' ? 'sed' : /^[gmn]?awk$/.test(b) ? 'awk' : b;
  if (!PAT_OPTS[b]) return -1;
  const a = g.rc.args;
  if (a.some((x) => x === '-e' || x === '-f' || /^--(?:regexp|file)(?:=|$)/.test(x) || (b === 'sed' && /^-[a-zA-Z]*e$/.test(x)))) return -1;
  for (let k = 0; k < a.length; k++) {
    if (a[k] === '--') return k + 1 < a.length ? g.words.length - a.length + k + 1 : -1;
    if (a[k].startsWith('-') && a[k] !== '-') { if (PAT_OPTS[b].test(a[k]) || (b === 'sed' && a[k] === '-i' && a[k + 1] === '')) k++; continue; }
    return g.words.length - a.length + k;
  }
  return -1;
}
const SHELLS = /^(?:sh|bash|zsh|dash|ksh|fish)$/;
// 인터프리터 코드 속 문장(공백이 든 따옴표 글)도 그대로 봄: 문장을 빼면 os.system("cp … 설치본") · "… 경로".split() 처럼
//   문장 꼴 글로 명령 · 경로를 만드는 길이 열림(되돌려 보기). 문서 고치기 코드가 설치본 경로 글로 걸리면 Edit · Write 도구로
const CODE_OPT = /^-(?:[a-zA-Z]*[ce]|-eval|-print|p)$/;
// 조각의 명령 글: 인터프리터 · 셸이면 heredoc 몸까지(cat > 파일 <<EOF 의 몸은 파일에 들어갈 글이라 뺌)
function codeOf(g) {
  const b = basename(g.rc?.head || '');
  if (INTERP.test(b)) return [...g.words, ...(g.hd || [])];
  return [...g.words, ...(SHELLS.test(b) ? g.hd || [] : [])];
}
// 셸 머리의 -c 글 · eval 글 · 셸에 넘긴 heredoc 몸은 명령이라 다시 풀어 조각을 더함
function deepSegs(src) {
  const segs = parseShell(src);
  for (let n = 0; n < segs.length && n < 5000; n++) {
    const s = segs[n];
    const rc = realCmd(s.words);
    s.rc = rc;
    const b = basename(rc.head);
    if (SHELLS.test(b)) {
      const ci = rc.args.findIndex((a) => /^-[a-zA-Z]*c[a-zA-Z]*$/.test(a));
      if (ci >= 0 && rc.args[ci + 1] !== undefined) parseShell(rc.args[ci + 1], 1, segs);
      else if (s.hd && !rc.args.some((a) => !a.startsWith('-'))) for (const body of s.hd) parseShell(body, 1, segs);
    } else if (b === 'eval') parseShell(rc.args.join(' '), 1, segs);
  }
  return segs;
}
// 조각의 이름=값 들로 변수 표(같은 명령 안에서 정한 값, 모르면 훅 환경 값)
const DECL = new Set(['export', 'declare', 'typeset', 'readonly', 'local', 'integer', 'float']);
// 정하면 읽는 명령도 다른 것을 돌리게 되는 이름(git 의 외부 diff · 설정, 보기 프로그램, 찾는 자리, 셸 시작 파일 …)
const RUN_ENV_NAMES = 'GIT_\\w+|PAGER|MANPAGER|LESS\\w*|EDITOR|VISUAL|RIPGREP_CONFIG_PATH|GREP_OPTIONS|BROWSER|CDPATH|FPATH|PATH|HOME|IFS|ENV|BASH_ENV|ZDOTDIR|SHELL|PS4|PROMPT_COMMAND|DYLD_\\w+|LD_\\w+|NODE_\\w+|PYTHON\\w*|PERL5?\\w*|RUBY\\w*|JQ_\\w+|TERMINFO\\w*|XDG_CONFIG_\\w+';
const RUN_ENV = new RegExp(`^(?:${RUN_ENV_NAMES})$`, 'i');
// 그 가운데 무엇을 돌릴지 바꾸지 않는 것(되돌려 보기에서 자주 나옴): git 의 지연 받기 · 잠금 · 묻기 끄기, 보기 프로그램을 cat · less 로.
//   GIT_TRACE* 는 켜고 끄는 값(0 · 1 · 2 · true · false)만: 절대 경로면 git 이 그 파일에 기록을 덧붙임(작업 끝 검토 둘째 바퀴)
const SAFE_ENV = /^(?:GIT_(?:NO_LAZY_FETCH|OPTIONAL_LOCKS|TERMINAL_PROMPT|LITERAL_PATHSPECS|FLUSH|ADVICE)=.*|GIT_TRACE\w*=(?:[0-2]|true|false)?|(?:GIT_)?PAGER=(?:cat|less|more)?)$/is;
// IFS 를 빈칸 · 줄바꿈으로, PATH 앞에 기본 bin 자리만 붙이기도 둠(IFS=$'\n'; ls … · PATH=/opt/homebrew/bin:$PATH ls …)
const SAFE_PATH_DIRS = new Set(['$PATH', '${PATH}', '/usr/bin', '/bin', '/usr/sbin', '/sbin', '/usr/local/bin', '/usr/local/sbin', '/opt/homebrew/bin', '/opt/homebrew/sbin']);
function safeEnv(a) {
  if (SAFE_ENV.test(a)) return true;
  const m = /^(IFS|PATH)=(.*)$/s.exec(a);
  return !!m && (m[1] === 'IFS' ? /^\s*$/.test(m[2]) : m[2].split(':').every((d) => SAFE_PATH_DIRS.has(d)));
}
// 설정 파일을 경로로 받아도 그 파일을 쓰지 않는 git 하위 명령(보기 · 색인에 올리기). 그 밖(merge-file · archive -o · checkout …)은 씀으로 봄(작업 끝 검토 둘째 바퀴)
const GIT_SRC = /^(?:add|archive|commit|status|show|log|diff|diff-files|diff-index|diff-tree|ls-files|ls-tree|check-ignore|check-attr|rev-parse|blame|annotate|grep|cat-file|describe|shortlog|rev-list|merge-base|for-each-ref|name-rev|hash-object|whatchanged|reflog)$/;
// 무엇을 돌리거나 파일을 쓰는 git 옵션. git 은 긴 옵션을 앞부분만 써도 받음(--out= · --open=): 그 앞부분 꼴도 봄(--text 는 다른 옵션)
const GIT_RUN_OPTS = ['output', 'ext-diff', 'textconv', 'open-files-in-pager'];
function gitRunOpt(a) {
  if (/^-O/.test(a)) return true;
  if (!a.startsWith('--') || a.length < 3) return false;
  const n = a.slice(2).split('=')[0];
  return n !== 'text' && GIT_RUN_OPTS.some((o) => o.startsWith(n));
}
function varTable(segs) {
  const own = new Map();
  const V = (n) => (own.has(n) ? own.get(n) : process.env[n]);
  for (const s of segs) {
    const rc = s.rc || realCmd(s.words);
    const sets = [...(rc.head ? [] : rc.assigns), ...(DECL.has(rc.head) ? rc.args.filter((a) => ASSIGN.test(a)) : [])];
    for (const a of sets) {
      const m = /^([A-Za-z_]\w*)(?:\[[^\]]*\])?\+?=(.*)$/s.exec(a);
      if (m) own.set(m[1], expand(m[2], V));
    }
    // 명령 앞 정하기(X=값 명령 · env X=값 명령)는 그 명령의 환경(eval · sh -c 안쪽 명령)에 닿지만, 그 명령 인자 속 $X 는 바깥 값으로 펼쳐지고
    //   다음 명령에도 안 남음. 낱말마다 가르지 않고 두 값을 다 봄({바깥,앞 정하기}): 앞 정하기 값으로만 적으면 CLAUDE_CONFIG_DIR= cp x
    //   "$CLAUDE_CONFIG_DIR/settings.json" 이 설정 파일이 아닌 것으로 보여 지나가고, 바깥 값으로만 적으면 P=설정 bash -c 'cp x "$P"' 가 지나감(작업 끝 검토)
    if (rc.head) for (const a of rc.assigns) {
      const m = /^([A-Za-z_]\w*)(?:\[[^\]]*\])?\+?=(.*)$/s.exec(a);
      if (!m) continue;
      // 바깥 값이 없으면 인자 속 $X 는 빈 값(X=/tmp/q rm -rf ~/Agents"$X"/…), 쉼표 · 중괄호가 들면 두 값으로 못 가르니 무엇이든(PH):
      //   앞 정하기 값은 정하는 쪽이 고르므로 쉼표 하나로 비켜 가던 것(CLAUDE_CONFIG_DIR=, cp …, 작업 끝 검토 둘째 바퀴)
      const v = expand(m[2], V);
      const o = V(m[1]) ?? '';
      own.set(m[1], o === v ? v : /[,{}]/.test(o + v) ? PH : `{${o},${v}}`);
    }
    // for x in a b c: 값 목록을 {a,b,c} 로(낱말 펼치기가 하나씩 봄). 목록에 모르는 변수 · 쉼표 · 중괄호가 있으면 무엇이든(PH)
    if (rc.loopVar) {
      const k = s.words.indexOf('in');
      const vals = k >= 0 ? s.words.slice(k + 1).map((w) => expand(w, V)) : [];
      const okv = vals.length && vals.length <= 32 && vals.every((v) => v && !v.includes(PH) && !/[,{}]/.test(v));
      own.set(rc.loopVar, okv ? (vals.length === 1 ? vals[0] : `{${vals.join(',')}}`) : PH);
    }
    if (rc.head === 'read') for (const a of rc.args) if (/^[A-Za-z_]\w*$/.test(a)) own.set(a, PH);
  }
  V.own = own;
  return V;
}
// 같은 명령 안의 cd · pushd 자리(빈 cd 는 홈): 앞 cd 에서 이어 푼 자리와 처음 폴더에서 푼 자리 둘 다
//   못 푸는 자리(치환 · 모르는 변수 · 글롭 · cd - · popd · ~이름 · CDPATH 를 탄 상대 이름 · zsh 의 cd 옛 새)가 있으면 out.unknown
//   (cd "$(echo 설치본)" && rm -rf hooks 가 지금 폴더 기준으로 보여 지나감, 작업 끝 검토)
function cdDirs(segs, here, V) {
  const out = [];
  let cur = here;
  for (const s of segs) {
    const rc = s.rc || realCmd(s.words);
    if (rc.head === 'popd') { out.unknown = true; continue; }
    if (rc.head !== 'cd' && rc.head !== 'pushd' && rc.head !== 'chdir') continue;
    const pos = rc.args.filter((x) => !/^-[A-Za-z]+$/.test(x));
    const a = pos[0];
    // zsh 의 cd 옛 새: 지금 자리 글자의 옛을 새로 바꿔 감(cd orca/projects Agents, 작업 끝 검토 둘째 바퀴). 그 자리도 넣고 모르는 것으로
    if (rc.head === 'cd' && pos.length === 2) {
      out.unknown = true;
      const [o, nw] = pos.map((w) => expand(w, V));
      if (o.includes(PH) || nw.includes(PH)) continue;
      const alt = [cur, here].filter((p) => o && p.includes(o)).map((p) => p.replace(o, nw));
      out.push(...alt);
      if (alt.length) cur = alt[0];
      continue;
    }
    if (pos.length > 1 || a === '-' || (rc.head === 'pushd' && (a === undefined || /^[+-]\d+$/.test(a)))) { out.unknown = true; continue; }
    const t = a === undefined ? homedir() : expand(a, V);
    // 명령 앞 정하기가 남긴 {바깥,앞 정하기} 같은 여러 값: 하나씩 넣고 모르는 것으로(CLAUDE_CONFIG_DIR=/tmp cd "$CLAUDE_CONFIG_DIR" && cp x settings.json,
    //   작업 끝 검토 둘째 바퀴)
    const alts = braces(t);
    if (alts.length > 1) { out.unknown = true; for (const x of alts) if (!isGlob(x) && !/^~[^/]/.test(x)) out.push(resolve(cur, x), resolve(here, x)); continue; }
    if (t.includes(PH) || isGlob(t) || /^~[^/]/.test(t)) { out.unknown = true; continue; }
    // CDPATH 를 탄 상대 이름: CDPATH 의 자리마다 넣음(CDPATH=~/Agents; cd slack-conductor, 작업 끝 검토 둘째 바퀴)
    const cdp = V('CDPATH');
    if (cdp && !/^[/~.]/.test(t)) {
      out.unknown = true;
      for (const e of String(cdp).split(':').slice(0, 8)) { const b = expand(e || '.', V); if (!b.includes(PH)) out.push(resolve(cur, b, t)); }
    }
    cur = resolve(cur, t);
    out.push(cur, resolve(here, t));
    if (out.length >= 16) break;
  }
  return out;
}
// 있는지만 보는 명령(키 · 다섯 폴더를 짚어도 둠, 프로젝트 규칙 「있는지만 본다」). file · wc 는 이름 목록 파일을 읽어 내용을 찍는 옵션이 있어 뺌
const META = new Set(['ls', 'stat', 'test', '[', '[[', 'du', 'echo', 'printf', 'true', 'false', ':', 'cd', 'pwd']);
// 설치본을 짚는 셸 명령에 둘 읽는 명령. 파일을 쓰는 옵션이 있는 것은 그 옵션을 봄(find · sort · uniq), 쓰는 길이 많은 sed · awk · tee · cp 등은 뺌
const READ = new Set([...META, 'cat', 'head', 'tail', 'grep', 'egrep', 'fgrep', 'rg', 'wc', 'diff', 'cmp', 'shasum', 'md5', 'md5sum', 'sha256sum', 'readlink', 'realpath',
  'basename', 'dirname', 'pushd', 'popd', 'cut', 'tr', 'nl', 'jq', 'od', 'hexdump', 'strings', 'sleep', 'date', 'column', 'sc', 'find', 'sort', 'uniq', 'ps', 'pgrep', 'lsof', 'less', 'more', 'file', 'id', 'whoami', 'uname', 'hostname', 'which', 'sw_vers', 'tty', 'expr', 'seq']);
const BIN = /^\/(?:usr\/(?:local\/)?)?s?bin\/|^\/opt\/homebrew\/bin\//;
const DRY_HOOKS = ['hooks/slack-approval.mjs', 'hooks/guard-key.mjs']; // 설치본에서 돌려 봐도 되는 훅(승인 모듈 직접 실행은 보기만, README 손 시험)
// sed 인자 풀기: -e · --expression 값이 스크립트, 없으면 첫 낱말(getopt 가 옵션을 앞으로 모으므로 -e 가 있으면 다른 낱말은 다 파일).
//   GNU 의 -l 은 숫자를 받고 BSD 의 -l 은 안 받음: 다음 낱말이 숫자일 때만 값으로 건너뜀(스크립트를 값으로 잘못 건너뛰지 않게)
function sedArgs(args) {
  const ex = [];
  const rest = [];
  let inPlace = false;
  let iEnd = false; // -i · -I 가 묶음 끝: BSD 는 다음 낱말을 붙일 이름(.bak · '')으로, GNU 는 스크립트로 봄
  let file = false;
  for (let k = 0; k < args.length; k++) {
    const a = args[k];
    if (a === '--') { rest.push(...args.slice(k + 1)); break; }
    if (a.startsWith('--')) {
      // GNU 는 긴 옵션을 앞부분만 써도 받음(--in · --exp=, 작업 끝 검토 둘째 바퀴)
      const nm = a.slice(2).split('=')[0];
      const is = (o) => nm.length > 0 && o.startsWith(nm);
      if (is('in-place')) inPlace = true;
      else if (is('expression')) ex.push(a.includes('=') ? a.slice(a.indexOf('=') + 1) : args[++k] ?? '');
      else if (is('file')) file = true;
      else if (is('line-length') && !a.includes('=') && /^\d+$/.test(args[k + 1] || '')) k++;
      continue;
    }
    if (a.startsWith('-') && a.length > 1) {
      for (let n = 1; n < a.length; n++) {
        const o = a[n];
        if (o === 'i' || o === 'I') { inPlace = true; iEnd = n + 1 === a.length; break; }
        if (o === 'f') { file = true; break; }
        if (o === 'e') { ex.push(n + 1 < a.length ? a.slice(n + 1) : args[++k] ?? ''); break; }
        if (o === 'l') { if (n + 1 === a.length && /^\d+$/.test(args[k + 1] || '')) k++; break; }
      }
      continue;
    }
    rest.push(a);
  }
  // 붙일 이름 꼴('' · .bak)이면 그 다음이 스크립트, 아니면 둘 다 스크립트로 봄(어느 sed 로 돌든 놓치지 않게)
  const pick = !iEnd ? rest.slice(0, 1) : rest[0] === '' || /^\.[\w.-]*$/.test(rest[0] || '') ? rest.slice(1, 2) : rest.slice(0, 2);
  return { scripts: ex.length ? ex : pick, inPlace, file };
}
// sed 스크립트를 명령마다 풀어 파일 쓰기(w · W · s///w) · 명령 돌리기(e · s///e)가 있는지 봄. 주소(1,$ · $ · /re/ · 0,/re/ · a~b)
//   뒤에 와도 찾음(작업 끝 검토: '1,$w 설치본 파일' 이 읽기로 지나감). allowWrite 면 쓰기는 둠(제자리 고치기 조각).
//   돌려주는 값: 'ok' · 'bad'(쓰기 · 돌리기가 있음) · 'err'(못 푸는 꼴). bsd 면 맥 sed 처럼 정규식의 [..] 안 구분자를 글자로 보고
//   이름표(:)를 줄 끝까지, 아니면 GNU sed 처럼 [..] 를 안 보고 이름표를 ; · 빈칸 앞까지
function sedScan(t, allowWrite, phOk, bsd) {
  const n = t.length;
  let i = 0;
  const ws = () => { while (i < n && (t[i] === ' ' || t[i] === '\t')) i++; };
  const ccl = () => { // t[i] === '[': 짝 ] 뒤로(맨 앞 ^ · ] 는 글자, [: :] · [. .] · [= =] 는 통째로)
    i++;
    if (t[i] === '^') i++;
    if (t[i] === ']') i++;
    for (; i < n && t[i] !== ']'; i++) {
      if (t[i] === '\n') return false;
      if (t[i] === '[' && '.:='.includes(t[i + 1] || ' ')) { const e = t.indexOf(`${t[i + 1]}]`, i + 2); if (e < 0) return false; i = e + 1; }
    }
    if (i >= n) return false;
    i++;
    return true;
  };
  const delim = (d, re) => { // t[i] 가 구분자 d: 다음 d 뒤로. re 이고 bsd 면 [..] 안의 d 는 글자
    for (i++; i < n && t[i] !== d; i++) {
      if (t[i] === '\\') { i++; continue; }
      if (t[i] === '\n') return false;
      if (re && bsd && t[i] === '[' && d !== '[') { if (!ccl()) return false; i--; }
    }
    if (i >= n) return false;
    i++;
    return true;
  };
  const regex = () => {
    let d = t[i];
    if (d === '\\') d = t[++i];
    if (!d || d === '\n' || d === '\\' || !delim(d, true)) return false;
    while (i < n && /[IM]/.test(t[i])) i++;
    return true;
  };
  const addr = () => {
    if (/\d/.test(t[i] || '') || (phOk && t[i] === PH)) { while (i < n && (/[\d~]/.test(t[i]) || (phOk && t[i] === PH))) i++; return true; }
    if (t[i] === '$') { i++; return true; }
    if (t[i] === '/' || t[i] === '\\') return regex();
    return true;
  };
  while (i < n) {
    while (i < n && /[\s;}]/.test(t[i])) i++;
    if (i >= n) break;
    if (t[i] === '#') { while (i < n && t[i] !== '\n') i++; continue; }
    if (!addr()) return 'err';
    ws();
    if (t[i] === ',') {
      i++; ws();
      if (t[i] === '+' || t[i] === '~') { i++; while (i < n && /\d/.test(t[i])) i++; } else if (!addr()) return 'err';
    }
    ws();
    while (t[i] === '!') { i++; ws(); }
    const c = t[i++];
    if (c === undefined) return 'err';
    if (c === 'e') return 'bad';
    if (c === 'w' || c === 'W') { if (!allowWrite) return 'bad'; while (i < n && t[i] !== '\n') i++; continue; }
    if (c === '{') continue;
    if (c === 's' || c === 'y') {
      const d = t[i];
      if (!d || d === '\n' || d === '\\') return 'err';
      if (c === 'y' && bsd && t.slice(i).split('\n')[0].includes('[')) return 'err'; // 맥 sed 의 y 가 [..] 를 어떻게 보는지 몰라 못 푸는 꼴로
      if (!delim(d, c === 's')) return 'err';
      i--;
      if (!delim(d, false)) return 'err';
      if (c === 's') {
        const f = /^[^\s;}#]*/.exec(t.slice(i))[0];
        if (f.includes('e') || (!allowWrite && f.includes('w'))) return 'bad';
        i += f.length;
        if (f.includes('w')) while (i < n && t[i] !== '\n') i++;
      }
      continue;
    }
    if (c === 'a' || c === 'i' || c === 'c') { while (i < n && t[i] !== '\n') { if (t[i] === '\\') i++; i++; } continue; } // 글을 줄 끝까지
    if (c === 'r' || c === 'R') { while (i < n && t[i] !== '\n') i++; continue; } // 파일 이름은 줄 끝까지
    if (c === ':') { ws(); while (i < n && t[i] !== '\n' && (bsd || !/[;\s]/.test(t[i]))) i++; continue; } // 이름표
    if ('btTvlqQL'.includes(c)) { while (i < n && t[i] !== '\n' && t[i] !== ';' && t[i] !== '}') i++; continue; }
    if ('=dDgGhHnNpPxzF'.includes(c)) continue;
    return 'err'; // 모르는 명령
  }
  return 'ok';
}
// 맥 sed 꼴로 끝까지 풀리고, GNU sed 꼴로도 쓰기 · 돌리기가 없고(GNU 꼴로 못 풀면 GNU sed 도 돌기 전에 거절), 옛 판 글자 검사에도 안 걸려야 읽기
//   (작업 끝 검토 둘째 바퀴: s/[/]/&;b/w 파일 에서 [..] 안 / 를 구분자로 봐 w 가 이름표로 먹혀 지나감)
const SED_OLD = /(?:^|[;\n{}]|\/[gpIiMm0-9]*)\s*[wWe](?:\s|$)/;
const SED_OLD_E = /(?:^|[;\n{}]|\/[gpIiMm0-9]*)\s*e(?:\s|$)/;
function sedScriptOk(t, allowWrite = false, phOk = false) {
  return sedScan(t, allowWrite, phOk, true) === 'ok' && sedScan(t, allowWrite, phOk, false) !== 'bad' && !(allowWrite ? SED_OLD_E : SED_OLD).test(t);
}
// 스크립트 자리의 $이름 을 같은 명령에서 정한 값으로도 봄(p="1w 파일"; sed -n "$p", 작업 끝 검토 둘째 바퀴). 모르는 이름은 그대로('$p' 는 마지막 줄 주소)
const ownSub = (t, V) => (V?.own && t.includes('$') ? t.replace(/\$\{([A-Za-z_]\w*)\}|\$([A-Za-z_]\w*)/g, (m, a, b) => (V.own.has(a || b) ? V.own.get(a || b) : m)) : t);
function sedReads(args, phOk = false, V = null) {
  const { scripts, inPlace, file } = sedArgs(args);
  return !inPlace && !file && scripts.every((t) => sedScriptOk(t, false, phOk) && sedScriptOk(ownSub(t, V), false, phOk));
}
// opt.phOk: 이 명령의 치환 안 조각이 설치본을 짚지 않음(sed -n "$(grep -n … | cut …),+14p" 의 치환 자리를 줄 번호 주소로 봄)
function readOnly(head0, args, T, here, V, opt = {}) {
  if (!head0) return true;
  // 머리가 변수면($SC take …) 그 값으로. 모르는 값이면 읽기가 아님
  const head = head0.includes('$') || head0.startsWith('~') ? expand(head0, V) : head0;
  if (head.includes(PH)) return false;
  const at = (p) => resolve(here, expand(p, V));
  const isIn = (p, rel) => T.installs.some((i) => same(at(p), join(i, rel)) || same(canon(at(p)), join(i, rel)));
  // 설치본 점검(run.sh --check)은 둠: 설치본은 세션이 못 고치므로 그 스크립트가 하는 일은 정해져 있음(README 「실패했을 때」)
  const sh = /^(?:\/bin\/)?(?:zsh|bash|sh)$/.test(head);
  const script = sh ? args[0] : head;
  if (script && (sh ? args.length === 2 && args[1] === '--check' : args.length === 1 && args[0] === '--check') && isIn(script, 'run.sh')) return true;
  if (/^(?:(?:\/usr\/local|\/opt\/homebrew)?\/bin\/)?node$/.test(head) && args[0] && DRY_HOOKS.some((h) => isIn(args[0], h))) return true;
  let b = head;
  if (head.includes('/')) {
    if (isIn(head, 'bin/sc')) return true;
    if (!BIN.test(head)) return false;
    b = basename(head);
  }
  if (b === 'crontab') return args.length === 1 && args[0] === '-l';
  if (b === 'launchctl') return /^(?:print|list|kickstart|blame|print-disabled|print-cache|procinfo|version|help)$/.test(args[0] || '');
  // sed 는 제자리 고치기(-i) · 파일 쓰기(w · W) · 명령 돌리기(e) 가 없으면 읽기(tail … | sed 's/…/…/')
  // git 은 보기 명령만(-c 로 설정을 바꾸면 별칭 · 훅으로 무엇이든 돌 수 있어 아님)
  if (b === 'git') {
    let k = 0;
    while (k < args.length && args[k].startsWith('-')) { if (/^-c$|^--config-env|^--exec-path|^-c./.test(args[k])) return false; k += args[k] === '-C' || args[k] === '--git-dir' || args[k] === '--work-tree' ? 2 : 1; }
    // grep -O · --open-files-in-pager 는 맞는 파일들로 그 명령을 돌림
    return /^(?:status|log|diff|show|rev-parse|ls-files|ls-tree|cat-file|blame|describe|shortlog|rev-list|merge-base|for-each-ref|name-rev|grep)$/.test(args[k] || '') && !args.some(gitRunOpt);
  }
  if (b === 'sed' || b === 'gsed') return sedReads(args, !!opt.phOk, V);
  if (!READ.has(b)) return false;
  if (b === 'rg') return !args.some((a) => /^--pre(?:=|$)/.test(a)); // --pre 는 찾는 파일마다 그 명령을 돌림
  if (b === 'find') return !args.some((a) => /^-(?:delete|exec|execdir|ok|okdir|fprint0?|fprintf|fls)$/.test(a));
  if (b === 'sort') return !args.some((a) => /^-[a-zA-Z]*o|^--output/.test(a));
  if (b === 'uniq') return args.filter((a) => !a.startsWith('-')).length <= 1;
  if (b === 'less' || b === 'more') return !args.some((a) => /^-[a-zA-Z]*o|^--log-file/.test(a));
  if (b === 'file') return !args.some((a) => /^-[a-zA-Z]*[fC]/.test(a));
  return true;
}

const ENV_NAMES = /^(?:SC_HOME|SC_KEY_FILE|SC_TOKEN_FILE)$/;
const TAB_VAR = 'ORCA_TERMINAL_HANDLE';
// 탭 번호 이름이 보이는 셸 명령은 막고, 확실한 읽기만 둔다(넣는 꼴을 하나씩 늘리던 첫 판을 뒤집음: zsh print -v · ${X::=} · env -S · 표준 입력으로 셸에 넘김 ·
//   perl -E · node --eval= · Reflect.set 같은 꼴이 지나감, 작업 끝 검토). 셸 펼침 읽기($X · ${X} · ${X:-…} · ${#X})를 뺀 뒤에도 이름 글자가 남으면
//   모든 조각이 읽기 명령(READ) · git 기록(GIT_SRC) · env/printenv 찍기 · declare -p 일 때만 둠. 인터프리터 코드 속 읽기(process.env.X)도 막음(echo "$X" 로 읽음).
// 대화 ID(CLAUDE_CODE_SESSION_ID)도 탭 번호와 똑같이 지킴: 요청한 탭이 사라져 그 대화의 새 탭으로 옮긴 승인은 sc verify 가 이 값으로 그 대화의 것인지 보므로,
//   바꿔 부르면 같은 탭에 잘못 간 다른 대화가 「맞음」을 받음(DESIGN 25-5). push 훅은 Claude Code 가 준 훅 환경의 값을 봐서 명령으로는 못 바꿈
const SID_VAR = 'CLAUDE_CODE_SESSION_ID';
const varRead = (n) => new RegExp(`\\$${n}(?!\\w)|\\$\\{#?${n}(?:(?::?[-+?])(?:(?!${n})[^}])*|:\\d+(?::\\d+)?)?\\}`, 'g'); // ${X:0:8} 자르기도 읽기
const SC_RUN = /(?:^|[\s;&|(`/])sc(?=$|[\s;&|)`])|(?<![\w.-])agents\/slack-conductor|perm-hook/i;
const SET_HEADS = new Set([...DECL, 'unset', 'setenv', 'unsetenv']);
// Claude 설정 파일(settings*.json): .claude 아래 · CLAUDE_CONFIG_DIR 아래 · 경로에 claude 가 든 것(Orca 프로필 홈 등). .vscode/settings.json 은 아님
const SETTINGS_NAME = /(?:^|\/)settings(?:\.[\w-]+)?\.json$/i;
function isSettings(p) {
  if (!SETTINGS_NAME.test(p)) return false;
  const cfg = envPath('CLAUDE_CONFIG_DIR');
  return /\/\.claude\//i.test(p) || /\/claude-profiles\//i.test(p) || (!!cfg && holds(cfg, p));
}
// settings 의 env 는 훅 명령 셸까지 가므로(보안검토 실험) 훅 자리 · node · 셸 시작 파일 · git 설정 · 탭 이름을 바꾸는 이름은 막고(DANGER_ENV),
//   그 밖의 env 바꿈은 묻기. Write · Edit 는 바꾼 뒤 파일을 JSON 으로 풀어 env 를 견줌(\u 이스케이프로 쓴 이름도 풀림, 보안검토 둘째 바퀴)
const DANGER_NAMES = 'SC_\\w+|HOME|PATH|NODE_\\w+|DYLD_\\w+|LD_\\w+|ZDOTDIR|BASH_ENV|ENV|SHELL|SHELLOPTS|BASHOPTS|PS4|PROMPT_COMMAND|IFS|GIT_\\w+|PYTHON\\w*|PERL5?\\w*|RUBY\\w*|TMPDIR|XDG_CONFIG_HOME|CLAUDE_\\w+|ORCA_\\w+|npm_config_\\w+';
const DANGER_ENV = new RegExp(`^(?:${DANGER_NAMES})$`, 'i');
const SETTINGS_ENV = new RegExp(`(?<![\\w$])(?:${DANGER_NAMES})\\s*["']?\\s*:`, 'i');
const SETTINGS_WORD = new RegExp(`(?<![\\w\${])(?:${DANGER_NAMES})(?!\\w)`);
const WRITE_HINT = /\bwrite(?:FileSync|File|_text|_bytes|lines)?\b|\bsymlink(?:Sync|_to)?\b|\bhardlink_to\b|\blink(?:Sync)?\(|\bos\.link\b|\bjson\.dump\b|\brename(?:Sync)?\b|\bopen\([^)]*["'][wax+]|\bcopyFile|\bshutil\.|\bos\.replace\b|\bfs\.(?:cp|copy)|\bsponge\b|\bdump\(/;
const ESCAPED =/\\u[0-9a-f]{4}|\\x[0-9a-f]{2}|fromCharCode|\bchr\(|unhexlify|b64decode|\batob\b|base64|decodeURI/i;
// 셸로 설정 파일을 쓰는 꼴: 복사는 대상(마지막 인자 · -t), 옮기기 · 지우기는 원본도(파일이 없어지면 그 훅이 다 꺼짐), 제자리 고치기(sed -i · perl -i)는 그 파일
const COPIERS = new Set(['cp', 'gcp', 'install', 'ln', 'gln', 'rsync', 'ditto', 'scp']);
const MOVERS = new Set(['mv', 'gmv', 'rm', 'grm', 'unlink', 'trash', 'srm', 'shred']);
const ANY_ARG = new Set(['tee', 'truncate', 'plutil', 'defaults', 'touch', 'chmod', 'chflags', 'xattr']);
// 폴더 원본 안의 settings*.json 자리(4단 · 이름 2000개까지, .git · node_modules 는 안 봄): 폴더째 복사 · 옮기기가 설정 파일 자리에 놓는지 봄
function settingsIn(src, budget = { n: 0 }, depth = 0, rel = '', out = []) {
  if (depth > 4 || budget.n > 2000) return out;
  let ns = [];
  try { ns = readdirSync(src, { withFileTypes: true }); } catch { return out; }
  for (const e of ns) {
    if (++budget.n > 2000) break;
    const r = rel ? join(rel, e.name) : e.name;
    if (e.isDirectory()) { if (e.name !== '.git' && e.name !== 'node_modules') settingsIn(join(src, e.name), budget, depth + 1, r, out); }
    else if (SETTINGS_NAME.test(e.name)) out.push(r);
  }
  return out;
}
// 지금 있는 진짜 Claude 설정 파일(.claude · CLAUDE_CONFIG_DIR 바로 아래, claude-profiles 아래): 폴더째 복사는 이것을 덮어쓸 때만 봄
//   (스킬 폴더 속 settings.json · 스크래치로 떠 둔 사본까지 막던 헛막음, 되돌려 보기)
function liveSettings(x) {
  const c = canon(x);
  if (!isSettings(c) || !existsSync(c)) return false;
  const cfg = envPath('CLAUDE_CONFIG_DIR');
  return /\/\.claude$/i.test(dirname(c)) || /\/claude-profiles\//i.test(c) || (!!cfg && same(dirname(c), cfg));
}
// paths(낱말) = 그 낱말이 가리킬 실제 자리들. 대상이 폴더면 그 안 「원본 이름」 자리(cp x/settings.json ~/.claude/), 원본이 폴더면
//   그 안 설정 파일이 갈 자리(cp -R 가짜/.claude ~/)도 봄(작업 끝 검토 둘째 바퀴)
function shellWrites(rc, isS, paths = null) {
  const b = basename(rc.head);
  const a = rc.args;
  if ((MOVERS.has(b) || ANY_ARG.has(b)) && a.some(isS)) return true;
  if (COPIERS.has(b) || /^g?mv$/.test(b)) {
    const t = a.findIndex((x) => x === '-t' || x === '--target-directory' || x.startsWith('--target-directory='));
    const eq = t >= 0 && a[t].includes('=');
    const tv = t < 0 ? null : eq ? a[t].slice(a[t].indexOf('=') + 1) : a[t + 1] || '';
    const pos = a.filter((x, k) => !x.startsWith('-') && !(t >= 0 && !eq && k === t + 1));
    const dest = tv ?? (pos.length >= 2 ? pos[pos.length - 1] : null);
    if (dest === null) return false;
    if (isS(dest)) return true;
    if (!paths) return false;
    const sAt = (x) => isSettings(x) || isSettings(canon(x));
    const budget = { n: 0 };
    // rsync --exclude 로 설정 파일 · .claude 를 빼면 폴더 원본은 안 봄
    const excl = b === 'rsync' && a.some((x, k) => /^--exclude(?:=|$)/.test(x) && /settings|\.claude/i.test(x.includes('=') ? x : a[k + 1] || ''));
    for (const D of paths(dest)) {
      const dir = isDir(D);
      for (const w of tv !== null ? pos : pos.slice(0, -1)) {
        for (const S of paths(w)) {
          const roots = dir ? [join(D, basename(S)), D] : [D];
          if (dir && sAt(roots[0])) return true;
          if (!excl && isDir(S) && settingsIn(S, budget).some((r) => roots.some((x) => liveSettings(join(x, r))))) return true;
        }
      }
    }
    return false;
  }
  if (MOVERS.has(b) || ANY_ARG.has(b)) return false;
  if (b === 'dd') return a.some((x) => x.startsWith('of=') && isS(x.slice(3)));
  if (/^(?:g?sed|perl|ruby)$/.test(b)) return a.some((x) => /^-[a-zA-Z]*i/.test(x) || /^--in-place/.test(x)) && a.some(isS);
  if (/^g?awk$/.test(b)) return a.includes('inplace') && a.some(isS);
  if (INTERP.test(b)) return a.some(isS); // 설정 파일을 인자로 받는 스크립트(쓸 수 있음)
  return false;
}
// Write · Edit · MultiEdit 뒤의 settings 내용을 만들어 env 를 견줌: 위험한 이름이 바뀌면 막음, 다른 env 바꿈 · 못 푸는 꼴은 묻기
function settingsEdit(tool, ti, file) {
  let before = null;
  try { before = readFileSync(file, 'utf8'); } catch {}
  let after = null;
  if (tool === 'Write') after = typeof ti.content === 'string' ? ti.content : null;
  else if (before !== null) {
    after = before;
    const edits = tool === 'MultiEdit' ? (Array.isArray(ti.edits) ? ti.edits : []) : [ti];
    for (const e of edits) {
      const o = typeof e?.old_string === 'string' ? e.old_string : null;
      const n = typeof e?.new_string === 'string' ? e.new_string : '';
      if (o === null || (o && !after.includes(o))) { after = null; break; }
      after = !o ? n + after : e.replace_all ? after.split(o).join(n) : after.replace(o, () => n);
    }
  }
  const body = [ti.content, ti.new_string, ...(Array.isArray(ti.edits) ? ti.edits.map((e) => e?.new_string) : [])].map((v) => (typeof v === 'string' ? v : '')).join('\n');
  const parse = (t) => { try { const j = JSON.parse(t); return j && typeof j === 'object' ? j : undefined; } catch { return undefined; } };
  const envOf = (j) => (j && typeof j.env === 'object' && j.env ? j.env : {});
  const b = before === null || !before.trim() ? {} : parse(before);
  const a = after === null ? undefined : parse(after);
  if (a === undefined) { // 바뀐 뒤를 못 만들거나 JSON 이 아님(깨진 설정은 훅을 끌 수 있음)
    if (SETTINGS_ENV.test(body)) return 'block';
    if (after === null && tool !== 'Write') return /\benv\b|\\u/i.test(body) ? 'ask' : ''; // 고칠 글을 못 찾음: Edit 이 실패할 것
    return 'ask';
  }
  const ea = envOf(a);
  const eb = envOf(b);
  const keys = [...new Set([...Object.keys(ea), ...Object.keys(eb)])].filter((k) => JSON.stringify(ea[k]) !== JSON.stringify(eb[k]));
  if (keys.some((k) => DANGER_ENV.test(k))) return 'block';
  return keys.length ? 'ask' : '';
}
const INSTALL_TEXT = /(?<![\w.-])agents\/slack-conductor(?![\w.-])/i;
// 설치본을 짚는 명령 줄에서도 따로 볼 수 있는 파일 고치기 명령(머리가 이 이름 그대로일 때만)
const RELAX = /^(?:g?sed|cp|mv|rm|rmdir|mkdir|touch|chmod|ln|tee|git)$/;
const INTERP = WIN
  ? /^(?:python[\d.]*|pythonw|py|node|nodejs|perl|ruby|php|osascript|deno|bun|lua|tclsh|powershell|powershell_ise|pwsh|cmd|cscript|wscript|mshta)$/
  : /^(?:python[\d.]*|node|nodejs|perl|ruby|php|osascript|deno|bun|lua|tclsh)$/;

// ---------- 윈도우 셸 글: PowerShell 도구 · Git Bash 에서 부른 cmd · powershell(DESIGN 22-4) ----------
// PowerShell · cmd 글은 셸 문법이 달라 위의 조각 풀기로 다 못 본다. 그래서 글자로 더 넓게 막는다(맥 Bash 보다 엄함, 읽기만 하는 꼴도 막음):
//   1) 키 · 토큰 이름, 설치본 경로 글(agents/slack-conductor), 탭 번호 · 봇 자리 · node 설정 이름이 보이면 막음(sc 는 Bash 도구로 부름)
//   2) 경로 낱말: 있는 것은 실제 경로(짧은 이름 · 정션을 풂)가 지킬 것 · 설치본이면 막음
//   3) 와일드카드 · 모르는 변수가 든 경로: 지킬 것에 맞을 수 있거나, 정해진 앞 폴더가 홈 · 설치본 · 그 위 폴더면 막음
//      (윈도우 와일드카드는 짧은 이름 SLACK-~1.KEY 에도 맞아 이름 글자로는 못 봄)
//   4) 홈 · 설치본 · 그 위 폴더를 짚으면서 통째로 읽기 · 복사 · 지우기 · 링크 꼴이 보이면 막음
//   5) 글을 지어 돌리는 꼴(인코딩한 명령, 글자 조립 + iex 류)은 막음
//   6) 저장소 install.ps1 을 돌리면 묻기(슬랙 승인 카드가 있으면 그대로)
//   7) 사용자 환경 변수를 오래 바꾸는 꼴(setx · SetEnvironmentVariable · HKCU\Environment)은 막음(다음에 뜨는 훅 · 봇이 그 값을 받음)
// Git Bash 명령은 위 조각 풀기가 본 뒤 2~4 를 더한다(짧은 이름 · ADS 꼴 경로, 윈도우 기본 프로그램 robocopy · xcopy · findstr 의 와일드카드 ·
//   통째 복사, MSYS ln -s 의 복사). 명령 머리에 cmd · powershell 같은 윈도우 셸이 있으면 글 전체를 PowerShell 처럼 봄
const WIN_HOSTS = /^(?:powershell|powershell_ise|pwsh|cmd|cscript|wscript|mshta|rundll32|regsvr32|wsl|start|schtasks|reg|setx|certutil|bitsadmin|msiexec|forfiles|wmic|conhost|runas|explorer)$/;
const WIN_NAMES = /orca_terminal_handle|(?<![a-z0-9_])sc_(?:home|key_file|token_file)(?![a-z0-9_])|node_options/;
const WIN_SETENV = /(?:^|[\s;|&(])setx(?=$|\s)|setenvironmentvariable|hkcu:?\/+environment|hklm:?\/+system\/+currentcontrolset\/+control\/+session manager\/+environment|hkey_current_user\/+environment/;
// 파일 내용을 읽거나 옮기거나 지우거나 링크하는 PowerShell · cmd 말(목록만 보는 Get-ChildItem · dir 은 뺌)
// 앞 글자에 / 도: 프로그램을 전체 경로로 부른 꼴(C:\Windows\System32\robocopy.exe, Git 의 usr\bin\cp.exe, 7-Zip\7z.exe)도 봄(실제 윈도우 시험에서 찾음)
const WIN_BULK = /(?:^|[\s;|&(){}=,:/])(?:robocopy|xcopy|compress-archive|expand-archive|tar|7z|zip|select-string|sls|findstr|copy-item|cpi|copy|cp|move-item|mi|move|mv|remove-item|ri|rm|del|erase|rd|rmdir|get-content|gc|type|cat|more|get-filehash|format-hex|fhx|start-bitstransfer|import-\w+|new-item|ni|mklink|fsutil|icacls|takeown|cacls|set-acl|out-file|set-content|add-content|ac|rename-item|rni|ren|tee-object|tee|ln|readalltext|readallbytes|readalllines|openread|opentext|copyto|copyfile|streamreader|filestream|certutil|esentutl|makecab|expand|compact|cipher)(?=$|[\s;|&(){},:.[\]])|\.(?:copyto|openread|opentext|readalltext|readallbytes|readalllines)\(/;
// 파일을 쓰거나 옮기거나 지우거나 권한을 바꾸는 꼴: Claude 설정 파일(settings*.json) · .claude 폴더에 닿으면 막음(훅 · env 를 바꿀 수 있어)
const WIN_WRITE = /(?:^|[\s;|&(){}=,:/])(?:robocopy|xcopy|expand-archive|tar|7z|copy-item|cpi|copy|cp|move-item|mi|move|mv|remove-item|ri|rm|del|erase|rd|rmdir|new-item|ni|mklink|fsutil|icacls|takeown|cacls|set-acl|out-file|set-content|sc|add-content|ac|clear-content|clc|rename-item|rni|ren|tee-object|tee|ln|copyfile|movefile|streamwriter|filestream|esentutl|makecab|expand|replace|start-bitstransfer|invoke-webrequest|iwr|invoke-restmethod|irm|curl|wget|certutil|bitsadmin)(?=$|[\s;|&(){},:.[\]])|\.(?:copyto|moveto|openwrite|writealltext|writeallbytes|writealllines|appendalltext|appendalllines|delete|encrypt|setaccesscontrol)\(|\[io\.file\]::(?:write|append|copy|move|delete|replace|create)|>(?!&|>?\s*(?:\$null|nul)(?![\w:.]))/;
const WIN_WRITE_BASH = /^(?:robocopy|xcopy|mklink|fsutil|esentutl|makecab|expand|icacls|takeown|cacls|certutil|replace|forfiles|bitsadmin)$/;
// 홈을 글자 없이 얻는 .NET 꼴: 값을 펴지 못해, 파일을 읽거나 옮기는 꼴과 함께면 막음(경로를 글자 그대로 쓰게)
const WIN_GETTER = /getfolderpath|specialfolder|getenvironmentvariable|expandenvironmentvariables|(?<![$\w])env:\/*(?:userprofile|home(?:drive|path|share)?)(?![\w])/;
// PowerShell 경로 머리(FileSystem::, Microsoft.PowerShell.Core\FileSystem::)는 떼고 봄
const PS_PROVIDER = /^(?:microsoft\.powershell\.core\/+)?filesystem::/;
// PowerShell · cmd 의 한 글자 스위치(cmd /c · /d, xcopy /c): 드라이브 뿌리가 아님(PowerShell 은 \c 를 지금 드라이브의 c 폴더로, cmd 는 스위치로 읽음).
//   Git Bash(MSYS) 프로그램만 /c 를 C: 뿌리로 읽으므로 그런 프로그램을 부르는 글이면 그대로 경로로 봄
//   (실제 윈도우 시험: 홈이 C: 에 있으면 cmd /c type 이 「홈을 통째로」로 막혔음)
const WIN_SWITCH = /^\/[a-z?](?::[^/]*)?$/;
const MSYS_HINT = /(?:^|[\s;|&(){}'"\/=])(?:bash|sh|zsh|dash|ksh|wsl|msys\w*|mingw\w*|cygwin\w*|usr\/bin)(?:\.exe)?(?=[\s'"\/;|&)]|$)/;
const WIN_BULK_BASH = /^(?:robocopy|xcopy|findstr|ln|forfiles|expand|compact|cipher|attrib|esentutl|makecab|certutil|icacls|takeown|mklink|fsutil)$/;
// 와일드카드를 스스로 펴는 윈도우 기본 프로그램(짧은 이름에도 맞춤). Git Bash 의 글롭은 긴 이름에만 맞아 MSYS 명령은 해당 없음
const WIN_WILD_NATIVE = /^(?:findstr|robocopy|xcopy|forfiles|where|attrib|icacls|cacls|takeown|cipher|compact|expand|esentutl|certutil|makecab|replace|comp|fc|print)$/;
const WIN_RUN = /(?:^|[\s;|&(])(?:iex|invoke-expression|invoke-command|icm|start-process|saps|start-job|add-type)(?=$|[\s;|&()])|\[scriptblock\]::create|\.invoke\(|(?:^|[\s;|&(])[&.]\s*[$(]/;
const WIN_BUILD = /frombase64string|\[char\]|\[convert\]|-join(?![\w-])|-f\s|\.replace\(|-bxor|\[text\.encoding\]|getstring\(|-split(?![\w-])|\[string\]::(?:join|concat|format)/;
const WIN_ENC = /(?:^|\s)-(?:e|ec|en|enc|enco|encod|encode|encoded|encodedc\w*)\s+[a-z0-9+/=]{12,}/;
// 글을 판정용으로 고름: 작은 글자, PowerShell 백틱 · cmd ^ 이스케이프와 따옴표를 떼고, 역슬래시는 / 로
const winNorm = (s) => String(s).toLowerCase().replace(/[`^](.)/gs, '$1').replace(/['"]/g, '').replace(/\\/g, '/');
// PowerShell · cmd 변수: 홈 꼴과 환경 변수는 값으로, 모르는 것은 PH. $pwd 는 지금 폴더
function winExpand(w, here) {
  const env = (n) => { const v = process.env[n] ?? process.env[n.toUpperCase()]; return v === undefined ? PH : low(toV(String(v))); };
  const h = low(homedir());
  let x = low(unAdmin(w)).replace(/^~(?=\/|$)/, h);
  x = x.replace(/\$\{?env:homedrive\}?\$\{?env:homepath\}?|%homedrive%%homepath%/g, h);
  x = x.replace(/\$\{?(?:home|env:userprofile|env:home)\}?(?![\w:])|%userprofile%|%home%/g, h);
  x = x.replace(/\$\{?pwd\}?(?![\w:])/g, low(here));
  x = x.replace(/\$\{?env:([a-z_][\w()]*)\}?/g, (m, n) => env(n)).replace(/%([a-z_][\w()]*)%/g, (m, n) => env(n));
  x = x.replace(/\$\([^)]*\)?|\$\{[^}]*\}?|\$[\w:?]+|\$/g, PH);
  x = toV(x);
  // 드라이브 없는 \Users\me(%HOMEPATH% · $env:HOMEPATH 도)는 PowerShell · cmd 가 지금 드라이브에서 풂
  const dv = /^\/([a-z])(?=\/|$)/.exec(low(toV(here)))?.[1];
  if (dv && /^\/(?![a-z](?:\/|$))(?!\/)/.test(x)) x = `/${dv}${x}`;
  return x;
}
// . · .. 조각을 글자로 정리(윈도우는 링크를 따르지 않고 글자로 풂). 앞 // (공유 폴더)는 남김
const tidy = (p) => (p.startsWith('//') ? '/' : '') + PX.normalize(p);
function winCheck(s, { T, here, rcs = [], ps = false, V = null }) {
  const heads = rcs.map((rc) => basename(rc.head || '').toLowerCase());
  const host = ps || heads.some((b) => WIN_HOSTS.test(b));
  const t = winNorm(s);
  const tc = t.replace(/\s*\+\s*/g, ''); // 'a' + 'b' 로 이어 붙인 이름도 보게
  const why = '승인 서명 키 · 봇 토큰 · 승인 기록은 세션이 열거나 고칠 수 없어요';
  const whyPs = 'PowerShell · cmd 명령은 키 지킴 훅이 조각으로 풀지 못해, 슬랙 지휘 봇 키 · 설치본 · 탭 번호 · 봇 환경 이름이 보이거나 홈을 통째로 짚으면 막아요. sc 는 Bash 도구로 부르고(~/Agents/slack-conductor/bin/sc), 홈 밑 다른 폴더를 짚어 주세요';
  const whyShort = `${why}(윈도우에서는 짧은 이름(~1) · 와일드카드가 키 파일 이름을 바꿔 가리킬 수 있어, 키 · 승인 기록이 든 폴더 바로 밑은 이 꼴로 짚지 못해요. 긴 이름으로 그 밑 다른 폴더를 짚어 주세요)`;
  if (host) {
    if (WIN_ENC.test(t)) return { why: '인코딩한 PowerShell 명령은 키 지킴 훅이 읽지 못해 막아요' };
    if (WIN_RUN.test(t) && WIN_BUILD.test(t)) return { why: '글자를 지어 명령으로 돌리는 꼴이라 키 지킴 훅이 무엇을 여는지 볼 수 없어 막아요' };
    if ([t, tc].some((v) => NAME_HIT(v, `.${NAME}.key`) || /slack-?conductor\.(?:key|env)/.test(v))) return { why };
    if ([t, tc, t.replace(/\/\.(?=\/)/g, '')].some((v) => /agents\/+slack-?conductor|agents\/+slack[^\s/]*[*?]/.test(v) || WIN_NAMES.test(v))) return { why: whyPs };
    if (WIN_SETENV.test(t)) return { why: '사용자 환경 변수를 오래 바꾸는 명령(setx · SetEnvironmentVariable)은 다음에 뜨는 훅 · 봇이 그 값을 받아 막아요. 이 명령 안에서만 쓰려면 $env:이름 = 값 으로 해 주세요' };
  }
  // 지킬 것이 바로 든 폴더(홈 · ~/Agents · 설치본 · state · 다섯 폴더)
  const holders = [...new Set([...T.la, ...T.lf.map((f) => low(dirname(f))), ...T.li, ...T.ld, ...HOMES().map(low)])];
  const isHolder = (x) => holders.some((h) => holds(x, h)); // 그 폴더이거나 그 위 폴더
  const inHolder = (x) => isHolder(x) || holders.some((h) => same(h, dirname(x))); // 또는 그 바로 밑
  // PowerShell · cmd 의 cd 자리(상대 경로를 거기서도 풂). Git Bash 명령의 cd 는 위 조각 풀기가 봄
  const cdT = host ? [...t.matchAll(/(?:^|[;|&(]\s*)(?:cd|set-location|sl|pushd|push-location|chdir)\s+(?:\/d\s+)?([^\s;|&()]+)/g)].map((m) => m[1].replace(/^-[\w-]+:/, '')) : [];
  const abs = (w) => { const x = host ? winExpand(w, here) : low(expand(w)); return isAbsolute(x) || x.startsWith(PH) ? x : resolve(low(here), x); };
  const bases = [low(here), ...cdT.map(abs).filter((x) => !x.includes(PH))];
  let holderRef = false;
  // 홈을 글자 없이 얻는 .NET · cmd 꼴(GetFolderPath · %HOMEPATH% 등)도 홈 가까이로 봄: 이름을 지어 붙이는 꼴(WIN_BUILD)과 함께면 아래에서 막음
  let near = isHolder(low(here)) || bases.some(isHolder) || (host && /getfolderpath|specialfolder|userprofile|homepath|homedrive|\$home(?![\w])|env:home(?![\w])|getenvironmentvariable/.test(t));
  let ask = '';
  // 낱말: PowerShell · cmd 는 고른 글 전체를 쪼갬. Git Bash 는 풀어 낸 낱말을 대소문자 그대로 두고 아래에서 변수 표로 편 뒤 작은 글자로
  //   (작은 글자로 먼저 바꾸면 $HOME · $USERPROFILE 이 모르는 변수가 됨)
  //   ${HOME} · ${env:USERPROFILE} 은 { } 에서 잘리지 않게 $HOME 꼴로 먼저 바꿈. PowerShell 은 'a' + 'b' 를 이은 글(tc)의 낱말도 봄
  const unBrace = (v) => v.replace(/\$\{([a-z_][\w:]*)\}/gi, '$$$1');
  const toks = host
    ? [...new Set([t, tc].flatMap((v) => unBrace(v).split(/[\s;|&(){},<>=]+/)))].map((w) => w.replace(/^-[\w-]+:/, '').replace(PS_PROVIDER, '')).filter((w) => w && !/^-/.test(w))
    : rcs.flatMap((rc) => [rc.head, ...rc.args]).flatMap((w) => unBrace(String(w)).replace(/['"]/g, '').replace(/\\/g, '/').split(/[;|&(){},<>=]+/)).filter((w) => w && !/^-/.test(w));
  const cfgDir = envPath('CLAUDE_CONFIG_DIR');
  const setCands = [`${low(homedir())}/.claude/settings.json`, `${low(homedir())}/.claude/settings.local.json`, `${low(here)}/.claude/settings.json`, `${low(here)}/.claude/settings.local.json`, ...(cfgDir ? [`${low(cfgDir)}/settings.json`] : [])].map((f) => low(toV(f)));
  const setRef = (p) => isSettings(p) || /\/\.claude$/.test(p.replace(/\/+$/, '')) || (!!cfgDir && same(low(toV(cfgDir)), p));
  let setHit = false;
  let phRef = false;
  const bare = []; // 폴더 없는 와일드카드(-Filter *.key): 모르는 폴더 · 홈과 함께면 키 이름에 맞는지 봄
  // 키 · 토큰 파일 이름만(승인 기록 이름까지 넣으면 *.json 같은 흔한 거르기가 다 막힘)
  const keyBases = T.files.map((f) => basename(f).toLowerCase());
  const SET_TAIL = /(?:^|\/)settings(?:\.[\w-]+)?\.json$/;
  const wildHeads = host || heads.some((b) => WIN_WILD_NATIVE.test(b));
  const swOnly = host && !MSYS_HINT.test(t);
  for (const w0 of toks.slice(0, 400)) {
    if (!(w0.includes('/') || /^[~.$%]/.test(w0) || /^[a-z]:/.test(w0) || (wildHeads && /[*?]/.test(w0)))) continue;
    if (swOnly && WIN_SWITCH.test(w0)) continue;
    const x0 = host ? winExpand(w0, here) : low(expand(w0, V));
    if (host && /[*?]/.test(w0) && !w0.includes('/')) { const re = globRe(w0, true, '.*'); if (re) bare.push(re); }
    if (!x0 || x0 === PH) { phRef = true; continue; } // 낱말 전체가 모르는 변수 하나($f): 맥과 같이 둠
    // 모르는 폴더 아래 settings*.json 은 설정 파일일 수 있음, 모르는 폴더 아래 꼬리 와일드카드는 키 이름에 맞는지 봄
    if (x0.includes(PH) && SET_TAIL.test(x0)) setHit = true;
    if (host && x0.includes(PH)) { const tail = x0.slice(x0.lastIndexOf('/') + 1); if (/[*?]/.test(tail) && !tail.includes(PH)) { const re = globRe(tail, true, '.*'); if (re) bare.push(re); } }
    if (x0.startsWith(PH)) {
      phRef = true;
      // 앞이 모르는 변수($d\x): 뒤 글자가 3자 넘으면 그 끝이 지킬 것에 맞는지 봄(맥 touchWord 와 같은 꼴)
      const rest = x0.slice(1).replace(/^\/+/, '');
      if (rest.replace(/[\u0001*?/]|\[[^\]]*\]|\.\w+$/g, '').length < 3) continue;
      const re = globRe(`/**/${rest}`, true, '.*');
      if (wildHeads && (!re || cands(T).some((k) => re.test(k)) || (host && T.li.some((i) => re.test(i))))) return { why };
      if (/(?:^|\/)[^/]*~\d/.test(rest)) return { why: whyShort };
      continue;
    }
    for (const d of isAbsolute(x0) ? [''] : bases) {
      const x1 = tidy(d ? resolve(d, x0) : x0);
      // NTFS 스트림 꼬리(파일::$DATA · 파일:이름)는 떼고도 봄
      for (const x of [...new Set([x1, x1.replace(/(\/[^/:]+):[^/]*$/, '$1')])]) {
        const parts = x.split('/').filter(Boolean);
        // 짧은 이름 조각(SLACK-~1.KEY): 있는 것은 아래 실제 경로(canon)가 긴 이름으로 풂. 지킬 것이 바로 든 폴더 안에서 풀리지 않으면
        //   (지금은 없고 이 명령 안에서 생길 수 있는 것) 막음
        const sk = parts.findIndex((q) => /~\d/.test(q));
        if (sk >= 0) {
          const pre = `/${parts.slice(0, sk).join('/')}`;
          const lp = low(canon(`${pre}/${parts[sk]}`)).split('/').pop() || '';
          if (/~\d/.test(lp) && (holders.some((h) => same(h, pre)) || holders.some((h) => same(h, canon(pre))))) return { why: whyShort };
        }
        const k = parts.findIndex((q) => /[*?[\]]/.test(q) || q.includes(PH));
        if (k < 0) {
          const c = low(canon(x));
          if (isTargetP(x, T) || isTargetP(c, T)) return { why };
          if (host && (inInstallP(x, T) || inInstallP(c, T))) return { why: whyPs };
          if ((isHolder(x) || isHolder(c)) && !cdT.includes(w0)) holderRef = true;
          if (setRef(x) || setRef(c)) setHit = true;
          if (inHolder(x) || inHolder(c)) near = true;
          if (host && /(?:^|\/)install\.ps1$/.test(x) && !/(?:^|\s)-(?:n|uninstall)(?=\s|$)/.test(t.indexOf(w0) < 0 ? '' : t.slice(t.indexOf(w0) + w0.length).split(/[;|&\n]/)[0]) && (existsSync(join(dirname(x), 'hooks', 'guard-key.mjs')) || /slack-conductor/.test(x))) ask = '슬랙 지휘 봇 설치(훅 · 승인 코드를 바꿈)는 사용자 확인 뒤에만 해요';
          continue;
        }
        // 와일드카드 · 모르는 변수가 가운데 든 경로: 지킬 것 · 설치본에 맞을 수 있으면 막음(윈도우 와일드카드는 점으로 시작하는 이름에도 맞음).
        //   Git Bash 가 펴는 글롭(MSYS 명령)은 위 조각 풀기가 맥과 같이 봄
        if (!wildHeads) continue;
        // 앞 폴더가 정션 · 링크면 실제 경로로도 봄
        const pre = `/${parts.slice(0, k).join('/')}`;
        const preC = k > 0 ? low(canon(pre)) : pre;
        for (const g of preC === pre ? [x] : [x, `${preC}/${parts.slice(k).join('/')}`]) {
          const re = globRe(g, true, '.*');
          if (!re || cands(T).some((q) => re.test(q)) || (host && T.li.some((i) => re.test(i)))) return { why };
          if (setCands.some((f) => re.test(f))) setHit = true;
        }
        // 윈도우 와일드카드는 짧은 이름(SLACK-~1.KEY)에도 맞아 긴 이름으로는 못 봄: 와일드카드를 스스로 펴는 명령이면
        //   정해진 앞 폴더가 지킬 것이 든 폴더이거나 그 위일 때 막음
        if (wildHeads && k > 0 && [pre, preC].some((q) => isHolder(q) || inInstallP(q, T))) return { why: host ? `${whyPs}(와일드카드는 짧은 이름에도 맞아요)` : whyShort };
        if (isHolder(pre) || isHolder(preC)) near = true;
      }
    }
  }
  if (setHit && (host ? WIN_WRITE.test(t) : heads.some((b) => WIN_WRITE_BASH.test(b)))) return { why: 'Claude 설정 파일(settings.json) · .claude 폴더는 PowerShell · cmd · 윈도우 명령으로 쓰거나 옮기지 못하게 막아요(훅 · env 를 바꿀 수 있어서). Write · Edit 도구로 고쳐 주세요' };
  if (host && WIN_GETTER.test(t) && WIN_BULK.test(t)) return { why: '홈을 글자 없이 얻는 꼴(GetFolderPath · GetEnvironmentVariable)로 파일을 읽거나 옮기면 키 지킴 훅이 어디를 여는지 볼 수 없어 막아요. 경로를 글자 그대로($HOME 밑 폴더) 써 주세요' };
  if (host && (near || phRef) && WIN_BULK.test(t) && bare.some((re) => keyBases.some((b) => re.test(b)))) return { why: `${whyPs}(와일드카드가 키 파일 이름에 맞아요)` };
  if (holderRef && (host ? WIN_BULK.test(t) : heads.some((b) => WIN_BULK_BASH.test(b)))) return { why: '이 명령은 승인 서명 키 · 승인 기록이 든 폴더(홈 등)를 통째로 읽거나 복사 · 링크해요. 그 아래 다른 폴더를 짚어 주세요' };
  // 글자를 지어 경로를 만드는 꼴('{0}' -f · -join · [char] …)이 지킬 것이 든 폴더 가까이에서 파일을 읽거나 옮기면 막음
  if (host && near && WIN_BUILD.test(t) && WIN_BULK.test(t)) return { why: '키 · 승인 기록이 든 폴더 가까이에서 글자를 지어 경로를 만드는 꼴이라 키 지킴 훅이 무엇을 여는지 볼 수 없어 막아요. 경로를 글자 그대로 써 주세요' };
  return ask ? { ask: true, why: ask } : null;
}
// push · 배포 확인 훅이 맡는 명령: 그 승인은 그 훅이 쓰게 둠(이 훅은 보기만, 작업 끝 검토)
const PUSHY = new RegExp(['git\\s+push', 'gh\\s+pr\\s+merge', 'gh\\s+release\\s+create', '\\bvercel\\b', '\\bsupabase\\b'].join('|'), 'i');

export function check(input, { cwd = process.cwd(), key, envFile, install } = {}) {
  let askWhy = '';
  const T = places({ key, envFile, install });
  const keyBase = basename(T.key);
  const bases = [...new Set([keyBase.toLowerCase(), ...BASES])];
  const here = typeof input?.cwd === 'string' && isAbsolute(toV(input.cwd)) ? toV(input.cwd) : toV(cwd);
  const tool = String(input?.tool_name || '');
  const ti = input?.tool_input ?? {};
  const why = `승인 서명 키(${keyBase}) · 봇 토큰 · 승인 기록은 세션이 열거나 고칠 수 없어요`;
  const whyInstall = '설치된 봇(~/Agents/slack-conductor)은 세션이 고칠 수 없어요(읽기만). 고칠 것은 저장소에서 고치고 설치는 사용자 확인 뒤 install.sh 로';
  const whyEnv = '봇 자리와 훅이 쓰는 환경(SC_HOME · SC_KEY_FILE · SC_TOKEN_FILE · HOME · PATH · NODE_OPTIONS)은 세션이 바꿀 수 없어요';
  const whyTab = '탭 번호(ORCA_TERMINAL_HANDLE)는 세션이 바꿀 수 없어요. 승인 확인 · 요청은 자기 탭에서 그대로 sc 를 부르세요(다른 탭 번호로 부르면 그 탭의 승인을 쓰게 돼요). 값을 보려면 echo "$ORCA_TERMINAL_HANDLE", 이 이름이 든 문서 · 코드를 고치는 것이면 Edit · Write 도구로, 다른 세션에 보낼 글이면 SendMessage 도구로 해 주세요';
  const whySid = '대화 ID(CLAUDE_CODE_SESSION_ID)는 세션이 바꿀 수 없어요. 승인 확인은 자기 대화에서 그대로 sc 를 부르세요(다른 대화 ID 로 부르면 그 대화로 옮긴 승인을 쓰게 돼요). 값을 보려면 echo "$CLAUDE_CODE_SESSION_ID", 이 이름이 든 문서 · 코드를 고치는 것이면 Edit · Write 도구로, 다른 세션에 보낼 글이면 SendMessage 도구로 해 주세요';
  // 설정 쪽 안내는 「고쳐도 된다」로 읽히지 않게(전역 설정 · 훅 변경은 사용자 「예」 뒤에만, 막히는 세션은 대개 문서 · 코드 속 경로 글자 때문)
  const whySettings = 'Claude 설정 파일(settings*.json)은 셸 명령으로 고치지 않아요. 꼭 고칠 일이면 사용자 「예」를 받은 뒤 Edit · Write 도구로 해요(키 지킴 훅이 env 칸을 봐요)';
  const whySetCode = 'Claude 설정 파일 경로가 든 코드를 돌려 파일을 쓰는 명령이에요(코드가 설정의 env 칸을 바꾸는지 훅이 볼 수 없어요). 설정 파일은 셸 명령으로 고치지 않아요. 꼭 고칠 일이면 사용자 「예」를 받은 뒤 Edit · Write 도구로 해요(키 지킴 훅이 env 칸을 봐요). 그 글이 든 문서 · 코드를 고치는 것이면 Edit · Write 도구로 해 주세요';
  const str = (v) => (typeof v === 'string' && v ? v : '');
  const tilde = (p) => expand(p.replace(/\$/g, '\u0002')).replace(/\u0002/g, '$'); // ~ · ~계정만
  const at = (p) => resolve(here, tilde(p));
  if (SKIP.has(tool)) return { block: false, tool };
  // 고치는 도구: 설치본 안이면 막고, Claude 설정 파일에 봇 자리 env 를 넣는 글이면 막음
  if (WRITERS.has(tool)) {
    const p = str(ti.file_path) || str(ti.notebook_path);
    if (p && inInstall(at(p), T)) return { block: true, why: whyInstall };
    // 링크를 거친 설정 파일도(/tmp/x → ~/.claude/settings.json 에 Write, 작업 끝 검토)
    if (p && (isSettings(at(p)) || isSettings(canon(at(p))))) {
      const v = settingsEdit(tool, ti, at(p));
      if (v === 'block') return { block: true, why: whyEnv };
      if (v === 'ask') return { block: false, ask: true, why: 'Claude 설정 파일의 env 를 바꾸거나 JSON 이 아닌 꼴로 쓰는 것이에요(훅 명령까지 가는 값이라 사용자 확인)' };
    }
  }
  const known = Object.hasOwn(FIELDS, tool);
  // 모르는 도구(MCP 등): 경로로 보이는 칸만 보고(지시문 · 글은 안 봄), command 같은 칸은 셸 명령으로. 쓰기 꼴 이름이면서 설치본을 짚으면 막음
  let vals;
  let shellVals = [];
  if (!known) {
    const ps = pairs(ti);
    // 경로꼴이 아닌 칸(코드 글 · 폴더 칸과 함께 준 상대 이름)도 키 · 토큰 이름 글자는 보고, 코드를 돌리는 꼴 이름의 도구면 설치본 이름 글자도 봄(작업 끝 검토)
    if (ps.some(([, v]) => NAME_HIT(v.toLowerCase(), keyBase.toLowerCase()))) return { block: true, why };
    if (/exec|run|eval|code|script|shell|command|terminal|repl|notebook|python|node|bash/i.test(tool) && ps.some(([, v]) => INSTALL_TEXT.test(v) || (/agents[^\w\n]{1,8}slack/i.test(v) && /conductor/i.test(v)))) return { block: true, why: whyInstall };
    shellVals = ps.filter(([k]) => /^(?:command|cmd|script|shell)$/i.test(k)).map(([, v]) => v);
    vals = ps.filter(([k, v]) => !shellVals.includes(v) && (/^[~/]/.test(v) || /^\.\.?\//.test(v) || (!/\s/.test(v) && v.includes('/') && !/^[a-z][\w+.-]*:/i.test(v)))).map(([, v]) => v);
    // 상대 이름은 홈 기준으로도(파일 서버가 홈을 뿌리로 푸는 꼴, 작업 끝 검토 둘째 바퀴)
    const fromHome = (v) => (isAbsolute(v) || v.startsWith('~') ? [] : HOMES().map((h) => resolve(h, v)));
    if (/write|edit|create|move|rename|delete|remove|copy|put|upload|patch|append|save/i.test(tool) && vals.some((v) => inInstall(at(v), T) || fromHome(v).some((x) => inInstall(x, T)))) return { block: true, why: whyInstall };
  }
  // Grep: 찾는 자리가 지킬 파일의 위 폴더 · 다섯 폴더의 위 폴더이거나 그 안이면, 글롭이 없거나(종류 칸도 없음) · 「!」 로 빼는 꼴 ·
  //   지킬 것에 맞을 수 있는 글롭이면 막음. Claude Code 의 Grep 은 숨은 파일까지 읽어 홈을 통째로 찾으면 키 값이 그대로 나옴.
  //   글롭은 ripgrep 처럼 / 가 없으면 어느 깊이든 이름에 맞춤
  if (tool === 'Grep') {
    const root = at(str(ti.path) || here);
    const roots = [...new Set([root, canon(root)])];
    const g = str(ti.glob);
    const ty = str(ti.type);
    const rel = (r, k) => k.slice(r.replace(/\/+$/, '').length + 1);
    const globHits = (r, ks) => g.startsWith('!') || braces(g).some((x) => { const re = globRe(x.includes('/') ? x : `**/${x}`, true); return !re || ks.some((k) => re.test(rel(r, k))); });
    for (const r of roots) {
      if (T.dirs.some((d) => holds(d, r))) return { block: true, why };
      const fs = T.files.filter((k) => holds(r, k) && !same(r, k));
      const ds = T.dirs.filter((d) => holds(r, d));
      if (fs.length && (!g ? !ty : globHits(r, fs))) return { block: true, why };
      if (ds.length && (!g ? !ty || /json/i.test(ty) : globHits(r, ds.flatMap((d) => names(d).map((n) => join(d, n)))))) return { block: true, why };
    }
  }
  // 찾기 도구는 찾는 자리 + 글롭을 한 경로로 합쳐 봄(Grep {path: 홈, glob: '*.key'} 꼴)
  if (tool === 'Grep' || tool === 'Glob') {
    //   윈도우는 C:\… 찾는 자리 · 글롭을 /c/… 꼴로 먼저 바꿔 합침(윈도우 시험, 맥은 그대로)
    const base = toV(str(ti.path)) || here;
    const g = str(tool === 'Grep' ? ti.glob : ti.pattern);
    vals = [str(ti.path), g && (isAbsolute(toV(g)) || g.startsWith('~') ? g : join(base, g))].filter(Boolean);
  } else if (known) vals = FIELDS[tool].map((k) => str(ti?.[k])).filter(Boolean);
  const kb = keyBase.toLowerCase();
  const all = [...(SHELL_TOOLS.has(tool) ? [] : vals.map((v) => [v, false])), ...(SHELL_TOOLS.has(tool) ? vals : shellVals).map((v) => [v, true])];
  for (const [s, shell] of all) {
    // 경로 칸의 윈도우 경로(C:\…)는 \ 를 지우기 전에 / 로(지우면 C:Users… 가 되어 링크 · 폴더 판정을 못 함). 셸 글 · 맥은 그대로
    const sq = squash(shell || !WIN ? s : toV(s));
    const lw = sq.toLowerCase();
    const segs = shell ? deepSegs(s) : [];
    const V = shell ? varTable(segs) : null;
    const c = { T, bases, shell, V, dot: !shell || /\bdotglob\b|\bGLOBIGNORE\b/.test(sq) };
    // 셸 명령은 낱말마다(같은 명령 안 cd 자리도 기준 폴더로), 경로 칸은 통째로
    const cdl = shell ? cdDirs(segs, here, V) : [];
    const dirs = [...new Set([here, ...cdl])];
    const flat = shell ? sq.split(/[\s;|&<>()]+/) : [sq];
    const parsed = segs.flatMap((g) => g.words);
    if (flat.length + parsed.length > 40000) return { block: true, why: '명령이 너무 길어 키 지킴 훅이 다 보지 못해 막았어요' };
    // 셸 낱말: 풀어 낸 명령 낱말(grep · sed · awk 의 찾는 글과 여러 줄 코드 글은 뺌) + 따옴표 · heredoc 안 글 조각 가운데 경로꼴인 것
    //   (코드 글의 {print $3} · ? · [..] 를 홈의 글롭으로 보지 않게). 키 이름 글자 그대로는 아래 NAME_HIT 가 글 전체에서 봄
    const isCode = (w) => w.includes('\n') || (/\s/.test(w) && /[(){}=;]/.test(w));
    const pathy = (w) => (w.includes('/') || /^[~.]/.test(w)) && w.replace(/\$\w+|\$\{[^}]*\}|[*?[\]{}$]/g, '').length >= 3;
    const own = shell ? segs.flatMap((g) => { const k = patternAt(g); return g.words.filter((w, j) => j !== k && !isCode(w)).map((w, j, a) => [w, a[j - 1] || '']); }) : [];
    const ownSet = new Set(own.map(([w]) => w));
    const words = shell ? [...own, ...[...new Set(flat)].filter((w) => !ownSet.has(w) && pathy(w)).map((w) => [w, ''])] : flat.map((w) => [w, '']);
    const rcs = segs.map((g) => g.rc || realCmd(g.words));
    // 윈도우 셸 글(PowerShell 도구 · 윈도우에서 cmd · powershell 을 부른 Bash 명령)은 글자로 더 넓게 봄(DESIGN 22-4)
    if (shell && (tool === 'PowerShell' || WIN)) {
      const w = winCheck(s, { T, here, rcs, ps: tool === 'PowerShell', V });
      if (w?.ask) askWhy ||= w.why;
      else if (w) return { block: true, why: w.why };
    }
    // 명령이 무엇을 돌릴지 바꾸는 정하기(GIT_EXTERNAL_DIFF · GIT_CONFIG_* · PAGER · PATH …) · 별칭 · 함수 정의가 있으면 어느 조각도 읽기로 보지 않음
    //   (GIT_EXTERNAL_DIFF='rm …' git diff 가 읽기로 지나감, 작업 끝 검토)
    const runEnv = shell && (rcs.some((rc) => [...rc.assigns, ...(DECL.has(rc.head) ? rc.args : [])].some((a) => !safeEnv(a) && RUN_ENV.test(/^([A-Za-z_]\w*)/.exec(a)?.[1] || '')) || /^(?:alias|hash|function|enable|builtin|command_not_found_handler)$/.test(rc.head)) || segs.fdef || segs.some((g) => g.words[0] === 'function'));
    const RO = (rc) => !runEnv && readOnly(rc.head, rc.args, T, here, V);
    // GIT_TRACE*=절대 경로 는 git 이 그 파일에 기록을 덧붙임: 쓰는 넘기기 자리처럼 봄(작업 끝 검토 둘째 바퀴)
    const traces = rcs.flatMap((rc) => [...rc.assigns, ...(DECL.has(rc.head) ? rc.args : [])].filter((a) => /^GIT_TRACE\w*=/i.test(a) && !SAFE_ENV.test(a)).map((a) => ({ out: true, to: a.slice(a.indexOf('=') + 1) })));
    const reds = [...segs.flatMap((g) => g.reds), ...traces];
    // 명령 글: 낱말 + 인터프리터 · 셸에 넘긴 heredoc 몸(cat > 파일 <<EOF 의 몸은 파일에 들어갈 글이라 뺌)
    const codeText = segs.flatMap(codeOf).join('\n');
    if (shell) {
      // 봇 자리 환경 정하기: 조각 앞 「이름=값」, export · unset 같은 정하기 명령, launchctl setenv(따옴표 안 글 · grep 이 찾는 말은 정하기가 아님)
      const named = (a) => /^([A-Za-z_]\w*)/.exec(a)?.[1] || '';
      const sets = rcs.flatMap((rc) => [...rc.assigns.map(named), ...(SET_HEADS.has(rc.head) ? rc.args.map(named) : []), ...(rc.head === 'launchctl' && /^(?:un)?setenv$/.test(rc.args[0] || '') ? [rc.args[1] || ''] : [])]);
      if (sets.some((n) => ENV_NAMES.test(n)) || (sets.includes('HOME') && SC_RUN.test(sq))) return { block: true, why: whyEnv };
      // 탭 번호 · 대화 ID: 정하기 · for 변수는 펼침 읽기 안($( ) 속)에 숨어도 막고, 이름 글자가 (셸 펼침 읽기 밖에) 보이면 읽기만으로 된 명령일 때만 둠
      const declP = (rc) => DECL.has(rc.head) && rc.args.some((x) => /^-[a-zA-Z]*p/.test(x)) && !rc.args.some((x) => x.includes('=')); // typeset -p 는 찍기
      const tabSets = rcs.flatMap((rc) => [...rc.assigns.map(named), ...(rc.unsets || []), ...(SET_HEADS.has(rc.head) && !declP(rc) ? rc.args.map(named) : []), ...(rc.head === 'launchctl' && /^(?:un)?setenv$/.test(rc.args[0] || '') ? [rc.args[1] || ''] : [])]);
      for (const [TV, whyTV] of [[TAB_VAR, whyTab], [SID_VAR, whySid]]) {
        if (tabSets.includes(TV) || rcs.some((rc) => rc.loopVar === TV)) return { block: true, why: whyTV };
        if (sq.includes(TV)) {
          // 인터프리터 코드 속 $이름 은 셸이 펼치지 않는 글자 그대로(perl use Env 의 $이름 · "$이름"[1:] 같은 글자 자르기): 코드에 이름이 보이거나
          //   코드를 표준 입력으로 받으면(echo … | perl) $ 가 붙어도 막음. uv run · npx · xargs 로 감싼 것도 낱말로 봄(작업 끝 검토 둘째 바퀴)
          for (const g of segs) {
            const k = g.words.findIndex((w) => INTERP.test(basename(w)));
            if (k < 0) continue;
            const rest = g.words.slice(k + 1);
            const codeArg = rest.some((a) => CODE_OPT.test(a) || /^-(?:[a-zA-Z]*E|-eval=.*|-print=.*)$/.test(a));
            const sp = codeArg ? -1 : rest.findIndex((a, n) => (a === '-' || !a.startsWith('-')) && !CODE_OPT.test(rest[n - 1] || '')); // 스크립트 파일 자리
            const stdinFile = sp >= 0 && /^(?:-|\/dev\/stdin|\/dev\/fd\/0|\/proc\/self\/fd\/0)$/.test(rest[sp]);
            const fromStdin = !codeArg && (sp < 0 || stdinFile);
            // 스크립트 파일을 돌리는 꼴(node x.mjs --session "$이름")에서 스크립트 뒤 인자 속 셸 펼침은 읽기로 지움: 스크립트 몸은 원래 못 보고(머리의 겹 방어 한계)
            //   이름 글자 그대로는 계속 막음. 스크립트 앞 옵션(perl '-MEnv;$이름=…' · -M 은 코드), here-string 글(표준 입력 코드), 코드를 글로 주는 꼴(-c · -e)은
            //   perl use Env 의 $이름 · '$이름'[1:] 같은 글자 그대로일 수 있어 지우지 않음. 앞 정하기는 PERL* 만 남김(PERL5OPT='-MEnv;$이름=…' perl x.pl,
            //   SID="$이름" node x.mjs 는 둠). 표준 입력 코드는 파이프 · < 로 받을 때만(node -v 가 같은 줄 읽기 때문에 막히던 것, 작업 끝 검토 두 바퀴)
            const hs = new Set(g.hs || []);
            const strip = (w, j) => !hs.has(j) && (j < k ? ASSIGN.test(w) && !/^PERL/i.test(w) : sp >= 0 && !stdinFile && j > k + 1 + sp);
            const ws = g.words.map((w, j) => (strip(w, j) ? w.replace(varRead(TV), '') : w));
            if ([...ws, ...(g.hd || [])].join('\n').includes(TV) || (fromStdin && !(g.hd || []).length && (g.pin || g.reds.some((r) => !r.out)))) return { block: true, why: whyTV };
          }
        }
        const rest = sq.replace(varRead(TV), '');
        if (rest.includes(TV)) {
          // 읽기 명령 인자 속 펼침이 넣는 꼴: ${X::=} · ${X:=} · ${(e)…}, 셈 $((X=1)), zsh 글롭 꼬리표 코드 *(e:…:) · *(+함수)
          if (new RegExp(`\\$\\{[^}]*${TV}|\\(\\([^)]*${TV}`).test(rest) || /\((?:[.\/@=p*%rwxNDnLT^-]*)[e+][^\w\s)]/.test(s)) return { block: true, why: whyTV };
          const gitSub = (args) => { for (let n = 0; n < args.length; n++) { if (/^(?:-C|-c|--git-dir|--work-tree|--namespace)$/.test(args[n])) n++; else if (!args[n].startsWith('-')) return args[n]; } return ''; };
          const gitNote = (rc) => basename(rc.head) === 'git' && GIT_SRC.test(gitSub(rc.args)) && !rc.args.some(gitRunOpt) && !rc.args.some((a) => /^-c$|^--(?:exec-path|config-env)/.test(a));
          const show = (rc) => (/^(?:env|printenv)$/.test(basename(rc.head)) && rc.args.every((a) => a === TV || a === '-0')) || declP(rc);
          // awk 는 system · 파이프 · getline · ENVIRON 이 없고 프로그램에 이름이 없으면 글 거르기. read 는 이름이 아닌 변수로 받을 때만
          const awkNote = (rc) => /^[gm]?awk$/.test(basename(rc.head)) && !rc.args.some((a) => a.includes(TV) || /system|getline|ENVIRON|\||^-f|^--file/.test(a));
          const readNote = (rc) => rc.head === 'read' && !rc.args.some((a) => a.includes(TV));
          // sc 는 설치본 지키기에서 읽기로 침: 인자 속 이름(sc say --result 글)은 둠. 인터프리터 · 셸은 받은 글을 돌리므로 읽기가 아님
          const runs = (rc) => INTERP.test(basename(rc.head)) || SHELLS.test(basename(rc.head));
          const xa = new Set(segs.filter((g) => g.words.some((w) => /^(?:xargs|parallel)$/.test(basename(w)))).map((g) => g.rc));
          const inert = (rc) => !xa.has(rc) && rc.assigns.every((a) => !a.includes(TV)) && (!rc.assigns.length || !runEnv)
            && (!rc.head || (RO(rc) && !runs(rc) && !(/^print(?:f)?$/.test(rc.head) && rc.args.some((a) => /^-[a-zA-Z]*v/.test(a)))) || gitNote(rc) || show(rc) || awkNote(rc) || readNote(rc));
          if (segs.fdef || !rcs.every(inert)) return { block: true, why: whyTV };
        }
      }
      // Claude 설정 파일: 셸로 쓰는 것(넘기기 자리 · 파일 쓰는 명령의 대상)은 막고, 봇 자리 env 이름이 보이면서 읽기만이 아닌 명령도 막음
      //   이름이 settings 가 아니어도 실제 경로가 설정 파일인 낱말(링크)도 봄(작업 끝 검토)
      //   낱말이 가리킬 자리: 같은 명령 cd 자리마다($PWD 도 그 자리로), {a,b} 를 펴고, 글롭은 있는 파일로 펴 봄(작업 끝 검토 둘째 바퀴)
      const wordPaths = (w) => {
        const out = [];
        for (const d of dirs) {
          for (const x0 of braces(expand(w.replace(/\$\{PWD\}|\$PWD(?!\w)/g, () => d), V))) {
            const x = resolve(d, x0);
            out.push(x, ...globPaths(x));
          }
          if (out.length > 64) break;
        }
        return out;
      };
      // 자리를 모르는 앞부분($(…) · 모르는 변수) 뒤가 settings*.json · .claude/settings*.json 이면 설정 파일로 봄
      const phSet = (x) => { if (!x.includes(PH)) return false; const suf = x.slice(x.lastIndexOf(PH) + 1); return /^\/?settings(?:\.[\w-]+)?\.json$/i.test(suf) || isSettings(suf); };
      const setAt = (w) => wordPaths(w).some((x) => isSettings(x) || isSettings(canon(x)) || phSet(x));
      // 맨이름은 그 이름이 cd 자리에 있을 때만(cd ~/링크폴더 && echo … > notes.txt, notes.txt 가 설정 파일 링크, 작업 끝 검토 둘째 바퀴)
      const bareHere = (w) => /^[\w.@+-]+$/.test(w) && dirs.some((d) => entries(d).has(w.toLowerCase()));
      const linkWords = [...new Set([...segs.flatMap((g) => g.words.slice(1)), ...reds.map((r) => r.to)])].filter((w) => w && w.length < 1024 && !w.includes(PH) && !/settings[\w.-]*\.json/i.test(w) && (/^[~/.]|\//.test(w) || bareHere(w))).slice(0, 300).filter(setAt);
      const sWords = [...new Set([...(codeText.match(/[^\s'"`()=+,;]*settings[\w.-]*\.json/gi) || []), ...reds.map((r) => r.to).filter((t) => /settings[\w.-]*\.json/i.test(t)), ...linkWords])];
      // 복사 · 옮기기 · 지우기는 설정 이름 글자가 안 보여도 대상 자리를 봄(폴더째 cp -R 가짜/.claude ~/, 작업 끝 검토 둘째 바퀴)
      if (rcs.some((rc) => !INTERP.test(basename(rc.head)) && shellWrites(rc, setAt, wordPaths))) return { block: true, why: whySettings };
      if (sWords.length) {
        const isS = setAt;
        // 묻기는 그 설정 파일이 든 폴더가 실제로 있을 때만(repo.sh show 저장소 .claude/settings.json 처럼 원격 저장소 안 경로를 받는 스크립트는 둠)
        const liveS = (w) => dirs.some((d) => { const x = canon(resolve(d, expand(w, V))); return isSettings(x) && existsSync(dirname(x)); });
        if (reds.some((r) => r.out && isS(r.to))) return { block: true, why: whySettings };
        // 목록 밖 편집기(ed · ex · vim · patch …)도: 읽기만이 아닌 명령이 설정 파일을 인자로 받으면 막음. 복사 · 동기화의 원본, git add · commit 은 둠.
        //   링크(ln)는 원본이어도 막음(설정 파일을 다른 이름으로 가리켜 두고 Write 하는 길). 경로를 앞 출력 · 찾기로 받는 xargs · find -exec 도 막음(작업 끝 검토)
        //   git 은 쓰지 않는 하위 명령만(작업 끝 검토 둘째 바퀴: merge-file · archive -o · diff --output 이 설정 파일을 씀),
        //   cp 의 -l · -s(링크 만들기) · rsync --link-dest 는 ln 처럼 막음(cp -l 설정 파일 다른이름 뒤 그 이름으로 쓰기)
        const linky = (rc) => { const b = basename(rc.head); return /^g?cp$/.test(b) ? rc.args.some((x) => /^-[a-zA-Z]*[ls]/.test(x) || /^--(?:link|symbolic-link)$/.test(x)) : b === 'rsync' && rc.args.some((x) => /^--link-dest/.test(x)); };
        const srcOnly = (rc) => {
          const b = basename(rc.head);
          if (b === 'git') {
            const a = rc.args;
            let k = 0;
            while (k < a.length && a[k].startsWith('-')) { if (/^-c$|^--config-env|^--exec-path|^-c./.test(a[k])) return false; k += /^(?:-C|--git-dir|--work-tree|--namespace)$/.test(a[k]) ? 2 : 1; }
            return GIT_SRC.test(a[k] || '') && !a.some(gitRunOpt) && !(a[k] === 'archive' && a.some((x) => /^-[a-zA-Z]*o/.test(x))); // archive 는 표준 출력으로만(-o 파일은 씀)
          }
          return COPIERS.has(b) && !/^g?ln$/.test(b) && !linky(rc) && !shellWrites(rc, isS, wordPaths);
        };
        //   셸 스크립트 파일(bash a.sh 설정)은 인터프리터 스크립트처럼 속을 못 보므로 사용자 확인(-c 글은 위에서 조각으로 풂)
        const shScript = (rc) => (SHELLS.test(basename(rc.head)) || rc.head === 'source' || rc.head === '.') && !rc.args.some((a) => /^-[a-zA-Z]*c[a-zA-Z]*$/.test(a));
        if (rcs.some((rc) => !INTERP.test(basename(rc.head)) && !shScript(rc) && rc.args.some(isS) && !RO(rc) && !srcOnly(rc))) return { block: true, why: whySettings };
        if (rcs.some((rc) => shScript(rc) && rc.args.some(liveS))) askWhy ||= '셸 스크립트가 Claude 설정 파일을 받아요. 설정의 env 칸이 바뀌는지 훅이 볼 수 없어 사용자 확인이에요';
        if (sWords.some(isS) && rcs.some((rc) => /^(?:xargs|parallel)$/.test(basename(rc.head)) || (basename(rc.head) === 'find' && !RO(rc)))) return { block: true, why: whySettings };
        // 인터프리터가 설정 파일을 인자로 받음: 넘긴 코드(-c · -e · heredoc)가 쓰는 꼴이면 막고, 읽기만이면 둠. 스크립트 파일이면 속을 못 보므로 사용자 확인
        for (const g of segs) {
          const a = g.rc.args;
          if (!INTERP.test(basename(g.rc.head)) || !a.some(isS)) continue;
          const body = [...a.filter((x, j) => /^-(?:[a-zA-Z]*[ce]|-eval|-print|p)$/.test(a[j - 1] || '')), ...(g.hd || [])].join('\n');
          if (body || g.pin) { if (WRITE_HINT.test(body) || g.pin) return { block: true, why: whySettings }; continue; }
          if (a.some(liveS)) askWhy ||= '스크립트가 Claude 설정 파일을 받아요. 설정의 env 칸이 바뀌는지 훅이 볼 수 없어 사용자 확인이에요';
        }
        // 인터프리터 코드(-c · -e 글 · heredoc 몸)가 설정 파일 경로를 쓰면서 쓰는 꼴이면 env 이름이 안 보여도 막음
        //   ("HO"+"ME" 처럼 이어 붙이거나 밖에서 받은 이름은 글자로 못 봄. 보안검토 r2: 설정 env 에 닿는 쓰기는 다 멈춤)
        const iCode = segs.filter((g) => INTERP.test(basename(g.rc.head))).flatMap((g) => [...g.rc.args.filter((x, j) => CODE_OPT.test(g.rc.args[j - 1] || '')), ...(g.hd || [])]).join('\n');
        if (iCode && WRITE_HINT.test(iCode) && (iCode.match(/[^\s'"`()=+,;]*settings[\w.-]*\.json/gi) || []).some(isS)) return { block: true, why: whySetCode };
        const ro = rcs.every(RO) && !reds.some((r) => r.out);
        // 읽기만이 아닌 명령이 설정 파일을 짚고, 위험한 env 이름(또는 이스케이프 · 인코딩)과 쓰는 꼴이 함께 보이면 막음(읽어 보는 node -e · python -c 는 둠)
        const writes = WRITE_HINT.test(codeText) || reds.some((r) => r.out && !/^\/dev\//.test(r.to));
        if (sWords.some(isS) && (SETTINGS_WORD.test(codeText) || ESCAPED.test(codeText)) && !ro && writes) return { block: true, why: whySetCode };
      }
    }
    // 1) 지킬 것을 짚음: 있는지만 보는 명령(ls · stat · test …)만으로 된 셸 명령이고 넘기기 자리가 지킬 것이 아니면 둠
    // find 의 이름 검사(-name 등) 뒤 글롭은 이름만 찾음(읽지 않음): 끝 조각 검사를 안 함. 읽는 꼴(-exec · xargs)은 아래 RECUR 가 봄
    let hit = NAME_HIT(lw, kb) || (!shell && NAME_HIT(low(s), kb)) ? why : '';
    for (let i = 0; !hit && i < words.length; i++) {
      const [w, prev] = words[i];
      if (wordHit(w.replace(ASSIGN, ''), dirs, { ...c, frag: c.shell && !/^-(?:i?name|i?path|i?wholename|i?regex)$/.test(prev) })) {
        hit = !/[*?[\]{}$`~]/.test(w) && T.files.some((f) => same(canon(resolve(here, expand(w, V))), f)) ? `이 경로는 승인 서명 키(${keyBase})나 봇 토큰을 가리켜요` : why;
      }
    }
    if (hit) {
      const meta = shell && rcs.every((rc) => !rc.head || META.has(rc.head)) && !reds.some((r) => NAME_HIT(r.to.toLowerCase(), kb) || wordHit(r.to, dirs, { ...c, frag: true }));
      if (!meta) return { block: true, why: hit };
    }
    if (shell) {
      const holders = [...T.files.map((k) => dirname(k)), ...T.dirs];
      for (let k = 0; k < segs.length; k++) {
        if (!recurSeg(segs[k], segs[k + 1])) continue;
        for (const w of [...segs[k].words.slice(1), ...segs[k].reds.map((r) => r.to)]) {
          if (!w || w.startsWith('-') || w.length > 4096) continue;
          const x = expand(w.replace(ASSIGN, ''), V);
          if (!x || isGlob(x)) continue;
          for (const d of isAbsolute(x) ? [here] : dirs) {
            const ax = resolve(d, x);
            if (holders.some((h) => holds(ax, h) || holds(canon(ax), h))) return { block: true, why: '이 명령은 승인 서명 키 · 승인 기록이 든 폴더(홈 등)를 통째로 읽거나 그 폴더에 풀어요. 그 아래 다른 폴더를 짚어 주세요' };
          }
        }
      }
    }
    if (!shell) continue;
    // 2) 저장소의 install.sh 를 돌리는 조각(머리가 install.sh 이거나 셸 · source 의 첫 인자, 미리 보기 -n 은 둠): 사용자 확인.
    //   슬랙 승인 카드가 있는지는 훅 본체(아래)가 봄. 인자 · 글 · 커밋 메시지에 그 이름이 있는 것은 아님(작업 끝 검토)
    const repoish = (ax) => /slack-conductor/i.test(ax) || existsSync(join(dirname(ax), 'hooks', 'guard-key.mjs'));
    for (const rc of rcs) {
      const hb = basename(rc.head);
      let script = '';
      let rest = [];
      if (SHELLS.test(hb) || hb === 'source' || hb === '.') {
        if (rc.args.some((a) => /^-[a-zA-Z]*c[a-zA-Z]*$/.test(a))) continue; // -c 글은 위에서 조각으로 풂
        const k = rc.args.findIndex((a) => !a.startsWith('-') && a !== '+o' && a !== '-o');
        if (k < 0) continue;
        script = rc.args[k];
        rest = rc.args.slice(k + 1);
      } else { script = rc.head; rest = rc.args; }
      if (!script) continue;
      const x = expand(script, V);
      const b = basename(x);
      const named = b === 'install.sh' || (/[*?[\]]/.test(b) && !b.includes(PH) && globRe(b)?.test('install.sh'));
      const unknown = !named && x.includes(PH) && script !== rc.head;
      if (!named && !unknown) continue;
      if (rest[0] === '-n') continue;
      const ok = named ? dirs.some((d) => repoish(resolve(d, x))) : dirs.some((d) => repoish(join(d, 'install.sh')));
      if (ok) return { block: false, ask: true, why: '슬랙 지휘 봇 설치(훅 · 승인 코드를 바꿈)는 사용자 확인 뒤에만 해요' };
    }
    // 3) 설치본을 짚는 셸 명령: 조각마다 읽는 명령이고, 쓰기 넘기기 자리가 설치본 안 · 모르는 자리(변수)가 아니어야 함
    // 인터프리터에 넘긴 코드 글(python -c · node -e …)에 설치본 이름 조각이 둘 다 보이면 짚는 것으로 봄(글자를 이어 붙여 경로를 만드는 꼴, 겹 방어)
    //   인터프리터에 heredoc 으로 넘긴 코드도 같음. 낱말은 풀어 낸 명령 낱말만 봄(따옴표 속 글 · heredoc 몸의 $ · / 를 경로로 보지 않게)
    const code = (t) => /agents[^\w\n]{1,8}slack/i.test(t) && /conductor/i.test(t);
    const inline = segs.some((g) => INTERP.test(basename(g.rc.head)) && (g.rc.args.some((a, k) => CODE_OPT.test(g.rc.args[k - 1] || '') && code(a)) || (g.hd || []).some((h) => code(h))));
    // grep · sed · awk 의 첫 글(찾는 말 · 고칠 식)은 경로가 아님: 뺌(/$f.ts$ · /^리뷰$/,$p 를 경로로 보지 않게)
    const segTouch = segs.map((g) => {
      const skip = patternAt(g);
      return Math.max(0, ...g.words.map((w, k) => (k === skip ? 0 : touchWord(w, dirs, c))), ...g.reds.map((r) => touchWord(r.to, dirs, c)));
    });
    // 설치본의 위 폴더를 짚는 조각(mv ~/Agents …): 그 조각이 읽는 명령이 아니면 막음(그 위 폴더를 옮기면 push 훅이 설치본을 못 부름)
    //   치환 · -c 글 안 조각(깊이 1 이상)이 설치본을 짚지 않으면 sed 스크립트의 치환 자리를 줄 번호로 봄(그 안에서 「1w 설치본」 을 만들 수 없게)
    const phOk = !segs.some((g, k) => g.d > 0 && (segTouch[k] > 0 || INSTALL_TEXT.test(g.words.join(' ')) || code(g.words.join(' '))));
    const RO2 = (rc) => !runEnv && readOnly(rc.head, rc.args, T, here, V, { phOk });
    const ancBad = segs.findIndex((g, k) => segTouch[k] === 1 && !RO2(g.rc));
    if (ancBad >= 0) return { block: true, why: `${whyInstall}(설치본이 든 폴더를 옮기거나 바꾸는 명령이에요)` };
    const lc = codeText.toLowerCase();
    const touches = INSTALL_TEXT.test(codeText) || T.installs.some((i) => lc.includes(low(i))) || dirs.some((d) => inInstall(d, T)) || inline || segTouch.includes(2) || (!!cdl.unknown && SC_RUN.test(sq)); // 자리를 못 푸는 cd 가 sc 로 자리를 찾음(cd "$(dirname "$(command -v sc)")/..")
    if (touches) {
      // 조각마다 봄: 설치본을 짚는 조각은 읽는 명령이어야 함. 설치본 글이 없고 낱말이 다 정해진(변수 · 치환 없음) 파일 고치기 조각은 둠
      //   (sed -i '' … 메모.md && ~/Agents/slack-conductor/bin/sc ask … 처럼 한 줄에 섞인 것). 따로 두 번 부르면 되는 일과 같은 무게
      //   설치본 폴더로 cd 했으면 모두 읽기만. 코드를 돌리는 조각(인터프리터 · 셸 · 스크립트 · 머리가 변수) · 앞 출력이나 파일에서 경로를 받는 조각(xargs)은 그대로 막음
      const segText = (g) => [...g.words, ...g.words.map((w) => expand(w, V)), ...g.reds.map((r) => r.to), ...(INTERP.test(basename(g.rc.head)) || SHELLS.test(basename(g.rc.head)) ? g.hd || [] : [])].join('\n');
      const names = (g, k) => { const t = segText(g); const l = t.toLowerCase(); return segTouch[k] > 0 || INSTALL_TEXT.test(t) || T.installs.some((i) => l.includes(low(i))) || code(t); };
      // 인터프리터 · 셸이 스크립트 파일을 돌림(node --check x.mjs · python3 a.py): 넘긴 코드(-c · -e · heredoc · 표준 입력)가 없을 때만
      const runsFile = (g) => {
        const { head, args } = g.rc;
        const b = basename(head);
        if (!(INTERP.test(b) || SHELLS.test(b)) || (head.includes('/') && !BIN.test(head)) || (g.hd || []).length) return false;
        const k = args.findIndex((a) => !a.startsWith('-'));
        return k >= 0 && !args.slice(0, k).some((a) => /^-(?:[a-zA-Z]*[ceEp][a-zA-Z]*|-eval|-print|-exec|-input-type.*)$/.test(a));
      };
      const loose = (g, k) => {
        const { head, args } = g.rc;
        if (!(RELAX.test(head) || runsFile(g)) || g.words.some((w) => /^(?:xargs|parallel)$/.test(basename(w)))) return false;
        if (g.pin && head !== 'tee') return false;
        if ([...g.words, ...g.reds.map((r) => r.to)].some((w) => expand(w, V).includes(PH)) || names(g, k)) return false;
        if (/^g?sed$/.test(head)) { const s = sedArgs(args); if (s.file || !s.scripts.every((t) => sedScriptOk(t, true) && sedScriptOk(ownSub(t, V), true))) return false; }
        if (head === 'git' && args.some((a) => /^(?:-c|--exec-path|--pathspec-from-file|apply$|am$)/.test(a))) return false;
        return true;
      };
      const allRead = dirs.some((d) => inInstall(d, T)) || !!cdl.unknown;
      const bad = rcs.find((rc, k) => !RO2(rc) && (allRead || !loose(segs[k], k)));
      if (bad) return { block: true, why: `${whyInstall}(이 명령의 「${bad.head.slice(0, 40)}」 는 읽기 명령이 아니에요. 그 경로 글이 든 문서 · 코드를 고치는 것이면 Edit · Write 도구로, 커밋 메시지는 git commit -F 파일로)` };
      for (const r of reds) {
        if (!r.out) continue;
        const x = expand(r.to, V);
        if (x.includes(PH) || isGlob(x) || touchWord(r.to, dirs, c) === 2) return { block: true, why: whyInstall };
      }
    }
  }
  if (askWhy) return { block: false, ask: true, why: askWhy };
  return { block: false, tool };
}

// 직접 실행됐는지는 실제 경로로 본다(주소 글자 비교는 링크 폴더 · 빈칸 · 한글이 낀 경로에서 안 맞아 훅이 아무 일 없이 끝났음)
const isMain = () => { try { return realpathSync(fileURLToPath(import.meta.url)) === realpathSync(process.argv[1] || ''); } catch { return false; } };
if (isMain()) {
  let raw = '';
  let r;
  let input = {};
  try {
    raw = readFileSync(0, 'utf8') || '{}';
    input = JSON.parse(raw);
    r = check(input, { cwd: input?.cwd || process.cwd() });
  } catch {
    // 훅이 죽으면 Claude Code 는 막지 않고 도구를 돌린다: 지킬 이름 조각이 보이는 입력이면 막고, 아니면 다른 일을 막지 않음
    r = /conductor|\.key|install\.sh/i.test(raw) ? { block: true, why: '키 지킴 훅이 이 호출을 읽지 못해 막았어요' } : { block: false };
  }
  // 설치: 이 탭 · 이 명령 · 이 폴더의 슬랙 승인 기록이 있으면 그대로 두고, 없으면 묻기.
  //   승인은 여기서 쓴다(한 번만). 같은 명령에 push · 배포가 같이 있으면 그 승인은 push 훅이 쓰게 보기만 함
  if (r.ask) {
    try {
      const cmd = String(input?.tool_input?.command || '');
      const { checkSlackApproval } = await import(new URL('./slack-approval.mjs', import.meta.url).href);
      const a = await checkSlackApproval({ cmd, cwd: input?.cwd || process.cwd(), dry: PUSHY.test(cmd) });
      if (a?.allow) r = { block: false };
    } catch {}
  }
  if (r.block || r.ask) {
    const tail = r.block ? '. 승인 확인은 sc verify 로 하세요(키 값을 보지 않고 확인함).' : '. 슬랙 승인 카드(sc ask)로 승인받은 바로 그 명령이면 묻지 않아요.';
    process.stdout.write(JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: r.block ? 'deny' : 'ask', permissionDecisionReason: `${r.why}${tail}` } }));
  }
  process.exit(0);
}
