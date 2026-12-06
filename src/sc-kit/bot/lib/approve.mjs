// 승인 버튼 규칙(승인이 필요한 일은 슬랙 승인 버튼으로).
// 요청(세션이 sc ask 로 씀) → 슬랙 카드 → 사용자 본인이 누름 → 승인 기록(열쇠 서명) → 그 탭에 고정 줄 → 세션이 같은 명령을 그대로 실행
// → push · 배포 훅이 기록을 찾아 한 번만 통과시키고 다 쓴 기록으로 옮긴다.
// 기록은 요청한 탭 · 명령 · 폴더에 묶여 있고(다른 명령 · 다른 탭 · 다른 레포에는 안 통함), 한 번 쓰면 끝, 시간이 지나면 끝.
// 열쇠(~/.slack-conductor.key, 600)는 봇 · 훅만 읽는다. 세션이 기록 파일을 지어내도 서명이 안 맞아 통하지 않는다.
import { createHash, createHmac, randomBytes, timingSafeEqual } from 'node:crypto';
import { existsSync, readFileSync, realpathSync, writeFileSync } from 'node:fs';
import { isAbsolute, resolve, win32 } from 'node:path';

// 명령은 앞뒤 공백만 떼고 글자 그대로 해시한다(공백을 줄이면 카드에 보인 줄과 다른 줄 · 여러 줄이 같은 해시가 됨, 보안 검토).
export const normCmd = (c) => String(c || '').trim();
export const cmdHash = (c) => createHash('sha256').update(normCmd(c)).digest('hex');

export function readKey(file) {
  try {
    const k = readFileSync(file, 'utf8').trim();
    return /^[0-9a-f]{64}$/.test(k) ? k : '';
  } catch {
    return '';
  }
}
export function makeKey(file) {
  if (existsSync(file)) return readKey(file);
  const k = randomBytes(32).toString('hex');
  writeFileSync(file, k + '\n', { mode: 0o600, flag: 'wx' });
  return k;
}

// alsoTab · session 은 있을 때만 끝에 한 칸으로 붙음(없으면 예전 서명과 같은 글자, DESIGN 25). 그 칸은 JSON 배열 하나라 칸 경계가 흔들리지 않음:
//   칸을 따로 이으면 cwd 에 「|」를 넣어 칸을 밀어, 만료를 늘리거나 다른 탭을 끼운 기록이 같은 서명이 되던 것(작업 끝 검토)
const moveFields = (r) => (r.alsoTab || r.session ? [`ext:${JSON.stringify([String(r.alsoTab || ''), String(r.session || '')])}`] : []);
const fields = (r) => [r.id, r.thread, r.tab, r.cmdHash || '', r.cwd || '', r.expires, ...moveFields(r)].join('|');
const hmac = (key, text) => createHmac('sha256', Buffer.from(key, 'hex')).update(text).digest('hex');
const same = (a, b) => typeof a === 'string' && /^[0-9a-f]{64}$/.test(a) && timingSafeEqual(Buffer.from(a, 'hex'), Buffer.from(b, 'hex'));
export const sign = (key, rec) => hmac(key, fields(rec));
export function signed(key, rec) {
  return !!key && same(rec?.sig, sign(key, rec));
}
// 봇이 만든 것임을 세션이 확인하는 서명(sc verify): 받은 글 파일 · 승인 · 거절 결정. 봇이 넣었다는 탭 줄만으로는 다른 세션이 흉내 낼 수 있다.
export const decisionFields = (d) => ['decision', d.id, d.thread, d.tab, d.status, d.cmdHash || '', d.decidedAt, ...moveFields(d)].join('|');
export const signDecision = (key, d) => hmac(key, decisionFields(d));
export const decisionOk = (key, d) => !!key && same(d?.sig, signDecision(key, d));
export const signText = (key, path, text) => hmac(key, `in|${path}|${createHash('sha256').update(text).digest('hex')}`);
export const textOk = (key, path, text, sig) => !!key && same(String(sig || '').trim(), signText(key, path, text));

// 명령이 「cd <절대 경로>」로 시작하면 폴더는 명령에 들어 있으니 지금 폴더는 따지지 않는다.
//   윈도우(Git Bash, DESIGN 22장)는 C:/x · /c/x 와 따옴표 안 C:\x 도 절대 경로(따옴표 없는 C:\x 는 셸이 \ 를 지워 다른 글자가 됨). 맥은 그대로
const WIN = process.platform === 'win32';
const ABS_CD = WIN
  ? /^cd\s+("(?:[A-Za-z]:[\\/]|\/)[^"]+"|'(?:[A-Za-z]:[\\/]|\/)[^']+'|(?:[A-Za-z]:)?\/\S+)\s*(&&|;)/
  : /^cd\s+("\/[^"]+"|'\/[^']+'|\/\S+)\s*(&&|;)/;
export const startsWithAbsCd = (c) => ABS_CD.test(normCmd(c));

// 폴더 비교는 실제 경로로(맥의 /var → /private/var, 링크 폴더)
const real = (p) => {
  try {
    return realpathSync(p);
  } catch {
    return resolve(p);
  }
};

// Claude Code 는 명령 맨 앞의 「cd <지금 폴더> && 」를 떼고 훅에 넘긴다(새 판 설치 승인: 승인한 글자 그대로 돌렸는데
//   훅에는 뒤쪽만 와서 다른 명령으로 보고 창이 뜸). 그래서 받은 명령이 승인 해시와 다르면, 지금 폴더로 그 앞머리를 되붙인 글자만 더 대 본다.
//   되붙인 명령을 지금 폴더에서 돌리는 것과 받은 명령을 지금 폴더에서 돌리는 것은 하는 일이 같아 승인 범위가 넓어지지 않는다
//   (다른 폴더에서는 되붙인 글자가 승인과 달라 안 맞고, 다른 명령도 그대로 안 맞음). 따옴표 꼴도 같은 글자라 함께 본다.
//   실제 경로 꼴은 만들지 않는다(둘째 검토: 링크 폴더에서는 승인 안의 상대 「cd ..」가 다른 곳으로 감. Claude Code 는 cwd 를 이미 실제 경로로 넘김).
//   단, 셸이 그 폴더 이름을 글자 그대로 한 낱말로 읽는 꼴만 만든다(작업 끝 검토: 이름이 「/p/web && pnpm build」인 폴더를 만들어
//   그 안에서 뒤쪽만 돌리면, 되붙인 글자는 승인한 「cd /p/web && pnpm build && …」와 같은데 셸은 빌드를 따로 돌리는 명령으로 읽음).
const SAFE_BARE = /^\/[\p{L}\p{N}._\/@%+,:=-]*$/u; // 따옴표 없이: 빈칸 · 셸 기호 · 글롭 · 역빗금 · ~ 없음
const SAFE_DQ = /^[^"$`\\!]*$/; // "…" 안: 그 안에서 뜻이 있는 글자 없음
const SAFE_SQ = /^[^']*$/; // '…' 안: 따옴표만 없으면 글자 그대로
// 윈도우 Git Bash: 따옴표 없이 C:/x 도 한 낱말. "…" 안의 \ 는 $ ` " \ 앞이 아니면 글자 그대로라 \\ · 끝 \ 만 없으면 됨
const SAFE_BARE_WIN = /^(?:[A-Za-z]:)?\/[\p{L}\p{N}._\/@%+,:=-]*$/u;
const safeDqWin = (d) => /^[^"$`!]*$/.test(d) && !/\\\\/.test(d) && !d.endsWith('\\');
export function cdRestored(cmd, cwd) {
  const c = normCmd(cmd);
  const d0 = String(cwd || '');
  if (!c || !d0 || !(WIN ? win32.isAbsolute(d0) : isAbsolute(d0)) || /[\n\r\0]/.test(d0)) return [];
  if (WIN) {
    // 훅이 받는 폴더(C:\x)를 세션이 썼을 꼴 셋으로: 그대로 · C:/x · /c/x
    const d = d0.replace(/(.)[\\/]+$/, '$1');
    if (/^[A-Za-z]:$/.test(d)) return [];
    const fwd = d.replace(/\\/g, '/');
    const msys = fwd.replace(/^([A-Za-z]):(?=\/)/, (m, l) => `/${l.toLowerCase()}`);
    return [...new Set([d, fwd, msys])].flatMap((f) => [
      ...(SAFE_BARE_WIN.test(f) ? [`cd ${f} && ${c}`] : []),
      ...((f.includes('\\') ? safeDqWin(f) : SAFE_DQ.test(f)) ? [`cd "${f}" && ${c}`] : []),
      ...(SAFE_SQ.test(f) ? [`cd '${f}' && ${c}`] : []),
    ]);
  }
  const d = d0.replace(/(.)\/+$/, '$1');
  return [
    ...(SAFE_BARE.test(d) ? [`cd ${d} && ${c}`] : []),
    ...(SAFE_DQ.test(d) ? [`cd "${d}" && ${c}`] : []),
    ...(SAFE_SQ.test(d) ? [`cd '${d}' && ${c}`] : []),
  ];
}

// 이 명령 · 이 탭 · 이 폴더에 맞는 승인 기록인가. 돌려주는 것: '' 이면 맞음, 아니면 안 맞는 까닭.
export function matches(rec, { cmd, cwd, tab, now, key, session = '' }) {
  if (!rec || rec.status !== 'approved') return '승인 기록 꼴이 아님';
  if (!signed(key, rec)) return '서명이 안 맞음';
  if (!tab || (rec.tab !== tab && rec.alsoTab !== tab)) return '다른 탭의 승인';
  // 같은 세션의 새 탭으로 옮긴 승인(DESIGN 25): 새 손잡이(rec.tab)로 쓰면 대화 ID 가 꼭 같아야 함(Orca 이름 · 대화 기록으로 찾은 탭이
  //   다른 대화일 수 있어서, 대화 ID 가 없으면 막음). 옛 손잡이(카드 탭)로 쓸 때도 기록에 대화 ID 가 있으면 같아야 함(같은 셸에서 새 대화를 열면
  //   그 대화도 옛 손잡이라서). 기록에 대화 ID 가 없는 것(대화 ID 없이 낸 요청을 같은 칸으로 옮김)만 옛 손잡이로 통함(작업 끝 검토)
  if (rec.alsoTab && rec.tab === tab && (!rec.session || rec.session !== session)) return '다른 대화의 승인';
  if (rec.alsoTab && rec.alsoTab === tab && rec.session && rec.session !== session) return '다른 대화의 승인';
  if (!rec.cmdHash) return '다른 명령의 승인';
  // 앞머리가 떼어진 꼴로 맞으면 승인한 명령은 지금 폴더로 가는 「cd <절대 경로> &&」로 시작하니 폴더는 따지지 않는다(아래 startsWithAbsCd 와 같음)
  const viaCd = rec.cmdHash !== cmdHash(cmd) && cdRestored(cmd, cwd).some((x) => cmdHash(x) === rec.cmdHash);
  if (rec.cmdHash !== cmdHash(cmd) && !viaCd) return '다른 명령의 승인';
  if (!(Number(rec.expires) > now)) return '시간이 지난 승인';
  // 윈도우는 폴더 이름의 대소문자를 가리지 않음
  const dirKey = (p) => (WIN ? real(p).toLowerCase() : real(p));
  if (!viaCd && !startsWithAbsCd(cmd) && (!rec.cwd || !cwd || dirKey(rec.cwd) !== dirKey(cwd))) return '다른 폴더의 승인';
  return '';
}

// 세션이 낸 요청 꼴 검사(sc ask · 워커가 둘 다 씀)
export const MAX_WHAT = 200;
export const MAX_CMD = 1000; // 카드 코드 블록에 다 보이는 길이(카드 상한 2,800자보다 작게)
export const MAX_TTL_MIN = 24 * 60;
// 카드에 보이는 것과 셸이 읽는 것이 달라지는 글자: 서식 문자(글자 방향 · 폭 없는 빈칸), 보통 빈칸이 아닌 빈칸(NBSP · 전각), 줄 · 문단 나눔, 코드 블록 울타리
const HIDDEN = /[\p{Cf}\u2028\u2029]|(?! )\p{Zs}|```/u;
export function checkRequest(q) {
  if (!q || typeof q !== 'object') return '꼴이 아님';
  if (!/^[0-9a-f]{10}$/.test(q.id || '')) return '요청 번호 꼴이 아님';
  if (!/^\d{9,12}\.\d{6}$/.test(q.thread || '')) return '스레드 번호 꼴이 아님';
  if (!/^term_[0-9A-Za-z-]{6,80}$/.test(q.tab || '')) return '탭 번호(ORCA_TERMINAL_HANDLE) 꼴이 아님';
  if (typeof q.what !== 'string' || !q.what.trim() || q.what.length > MAX_WHAT || /[\r\n]/.test(q.what)) return `무엇을 하는지(--what)는 ${MAX_WHAT}자 안 한 줄`;
  if (q.cmd !== undefined && (typeof q.cmd !== 'string' || !q.cmd.trim() || q.cmd.length > MAX_CMD)) return `명령(--cmd)은 ${MAX_CMD}자 안`;
  if (q.cmd !== undefined && /[\x00-\x1f\x7f]/.test(q.cmd)) return '명령(--cmd)은 한 줄(줄바꿈 · 탭 · 제어 문자 없이)';
  if (q.cmd !== undefined && / {3,}/.test(q.cmd)) return '명령(--cmd)에 빈칸이 셋 넘게 이어짐(카드에서 뒷부분이 안 보일 수 있음)';
  if (q.cmd !== undefined && HIDDEN.test(q.cmd)) return '명령(--cmd)에 보이지 않는 글자 · 특수 빈칸 · ``` 가 있음(카드에 보이는 것과 실제가 다를 수 있음)';
  if (q.cwd !== undefined && (typeof q.cwd !== 'string' || /[\x00-\x1f\x7f`]/.test(q.cwd) || HIDDEN.test(q.cwd))) return '폴더(cwd)에 제어 문자 · 보이지 않는 글자가 있음';
  if (q.cmd !== undefined && (typeof q.cwd !== 'string' || !isAbsolute(q.cwd))) return '명령을 돌릴 폴더(cwd)가 없음'; // 윈도우는 C:\… 꼴
  if (!(Number(q.expires) > Number(q.created))) return '시간 제한 꼴이 아님';
  if (Number(q.expires) - Number(q.created) > MAX_TTL_MIN * 60000) return `시간 제한은 ${MAX_TTL_MIN / 60}시간까지`;
  return '';
}

// 받은 글 파일의 「## 사용자가 쓴 글」 칸 안 글(봇이 쓴 울타리 ```text … ``` 안). 없으면 null.
//   울타리 밖의 제목만 본다: 앞 칸(알림판 첫 글 등)은 세션이 쓴 값을 울타리에 넣는데, 그 안에 같은 제목을 적어 가짜 글을 찍게 할 수 있어서
export function saidOf(body) {
  const ls = String(body).split('\n');
  let fence = '';
  for (let i = 0; i < ls.length; i++) {
    const l = ls[i];
    if (fence) { if (l === fence) fence = ''; continue; }
    const f = /^(`{3,})\S*$/.exec(l);
    if (f) { fence = f[1]; continue; }
    if (!l.startsWith('## 사용자가 쓴 글')) continue;
    let j = i + 1;
    while (j < ls.length && !ls[j].trim()) j++;
    const m = /^(`{3,})text$/.exec(ls[j] || '');
    if (!m) return null;
    const end = ls.indexOf(m[1], j + 1);
    return end < 0 ? null : ls.slice(j + 1, end).join('\n');
  }
  return null;
}

// 안 보이는 글자를 눈에 보이는 \u{…} 꼴로(verify 가 찍는 글). 꼬리표 글자 · 방향 바꿈 · 제어 글자로 숨긴 글을 사람과 모델이 같게 보게(둘째 검토).
//   이모지를 잇는 ZWJ(U+200D) · 변이 선택자(U+FE0E · U+FE0F) · 줄바꿈 · 탭은 그대로
const HIDDEN_RE = new RegExp(`[${String.fromCharCode(0)}-${String.fromCharCode(8)}${String.fromCharCode(11)}-${String.fromCharCode(31)}${String.fromCharCode(0x7f)}-${String.fromCharCode(0x9f)}\\u00ad\\u034f\\u061c\\u115f\\u1160\\u17b4\\u17b5\\u180b-\\u180f\\u200b\\u200c\\u200e\\u200f\\u2028-\\u202e\\u2060-\\u206f\\u3164\\ufeff\\uffa0\\ufff0-\\ufffb\\u{e0000}-\\u{e007f}\\u{e0100}-\\u{e01ef}]`, 'gu');
export function showHidden(s) {
  let n = 0;
  const text = String(s ?? '').replace(HIDDEN_RE, (c) => { n++; return `\\u{${c.codePointAt(0).toString(16).toUpperCase()}}`; });
  return { text, n };
}
