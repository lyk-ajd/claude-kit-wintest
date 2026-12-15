// 허용 창 · 질문 창을 슬랙으로(DESIGN.md 11장).
// 훅(hooks/slack-permission.mjs)과 워커가 같이 쓰는 요청 꼴 · 입력 해시 · 결정 서명.
// 결정은 요청 하나에 묶인 한 번용: 번호 · 세션 · 탭 · 도구 · 입력 전문 해시 · 폴더 · 모드 · 결과 · 답 해시 · 거절 까닭 · 요청 만료 · 정한 시각(지휘자 조건 3).
//   폴더 · 모드는 카드에 보이는 「상황」이라 같이 묶는다(첫 검토: 요청 파일의 폴더만 바꿔 다른 곳의 명령을 허용받지 못하게)
import { createHash, createHmac, timingSafeEqual } from 'node:crypto';

// 키를 정렬한 JSON(같은 입력이면 키 순서가 달라도 같은 글자)
export function canon(v) {
  if (Array.isArray(v)) return `[${v.map(canon).join(',')}]`;
  if (v && typeof v === 'object') return `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${canon(v[k])}`).join(',')}}`;
  return JSON.stringify(v === undefined ? null : v);
}
const sha = (s) => createHash('sha256').update(s).digest('hex');
export const inputHash = (input) => sha(canon(input ?? {}));
export const answersHash = (a) => (a && typeof a === 'object' && Object.keys(a).length ? sha(canon(a)) : '');

const hmac = (key, text) => createHmac('sha256', Buffer.from(key, 'hex')).update(text).digest('hex');
const same = (a, b) => typeof a === 'string' && /^[0-9a-f]{64}$/.test(a) && timingSafeEqual(Buffer.from(a, 'hex'), Buffer.from(b, 'hex'));
// 칸은 JSON 배열로 잇는다(칸 속 「|」 로 칸을 밀어 서명을 맞추지 못하게, 첫 검토)
export const permFields = (d) => JSON.stringify(['perm', d.id, d.session, d.tab, d.tool, d.inputHash, String(d.cwd ?? ''), String(d.mode ?? ''), d.status, d.answersHash || '', sha(String(d.message || '')), d.expires, d.decidedAt]);
export const signPerm = (key, d) => hmac(key, permFields(d));
export const permOk = (key, d) => !!key && same(d?.sig, signPerm(key, d));

export const ASK = 'AskUserQuestion';
// 요청 파일에 두는 입력 전문 상한(넘으면 슬랙으로 받지 않고 Orca 창 그대로)
export const MAX_INPUT = 200000;
export const MAX_REASON = 200;
// 슬랙으로 받지 않는 도구: 계획 끝(입력을 바꿔 돌려줘야 하는데 시험 안 함, 11-5)
export const SKIP_TOOLS = new Set(['ExitPlanMode']);

// 질문 창 꼴(Claude Code: 질문 1~4개, 선택지 2~4개)
export function askOk(input) {
  const qs = input?.questions;
  if (!Array.isArray(qs) || qs.length < 1 || qs.length > 4) return false;
  return qs.every((q) => q && typeof q.question === 'string' && q.question.trim() && q.question.length <= 500
    && Array.isArray(q.options) && q.options.length >= 2 && q.options.length <= 4
    && q.options.every((o) => o && typeof o.label === 'string' && o.label.trim() && o.label.length <= 200)
    && new Set(q.options.map((o) => o.label)).size === q.options.length)
    && new Set(qs.map((q) => q.question)).size === qs.length;
}

// 훅이 쓴 요청 꼴 검사(워커가 카드를 올리기 전에). '' 이면 맞음
// 보이는 것과 실제가 달라질 수 있는 글자(서식 문자 · 보통이 아닌 빈칸 · 줄 · 문단 나눔 · 줄바꿈 · 탭 아닌 제어 글자). 카드 입력 · 폴더 이름에 씀
export const HIDDEN = /[\p{Cf}\u2028\u2029]|(?![ \u3000])\p{Zs}|[\x00-\x08\x0b-\x1f\x7f]/u;
export function checkPerm(q) {
  if (!q || typeof q !== 'object') return '꼴이 아님';
  if (!/^[0-9a-f]{10}$/.test(q.id || '')) return '번호 꼴이 아님';
  if (!/^term_[0-9A-Za-z-]{6,80}$/.test(q.tab || '')) return '탭 번호 꼴이 아님';
  if (typeof q.session !== 'string' || !q.session || q.session.length > 200) return '세션 꼴이 아님';
  if (typeof q.tool !== 'string' || !/^[\w.:-]{1,120}$/.test(q.tool)) return '도구 이름 꼴이 아님';
  if (SKIP_TOOLS.has(q.tool)) return '슬랙으로 받지 않는 도구';
  if (!q.input || typeof q.input !== 'object' || Array.isArray(q.input)) return '입력 꼴이 아님';
  if (canon(q.input).length > MAX_INPUT) return '입력이 너무 김';
  if (q.inputHash !== inputHash(q.input)) return '입력 해시가 안 맞음';
  if (q.tool === ASK && !askOk(q.input)) return '질문 창 꼴이 아님';
  // 폴더 이름은 카드 「상황」에 보이고 서명에 묶이니, 뒤집힘 글자 · 백틱이 있으면 카드 없이 Orca 창으로(둘째 바퀴)
  if (typeof q.cwd !== 'string' || /[\x00-\x1f`]/.test(q.cwd) || HIDDEN.test(q.cwd) || q.cwd.length > 1000) return '폴더 꼴이 아님';
  if (typeof q.mode !== 'string' || !/^[A-Za-z]{0,40}$/.test(q.mode)) return '모드 꼴이 아님';
  if (!Number.isInteger(q.pid) || q.pid <= 1) return '훅 pid 꼴이 아님';
  if (!(Number(q.expires) > Number(q.created))) return '시간 꼴이 아님';
  return '';
}

// 질문 창 답: 질문 문장 → 고른 선택지 이름(여럿이면 ", " 로 이음, 직접 쓴 답은 그 글). Claude Code 공식 꼴(updatedInput.answers)
export function answersOk(input, answers) {
  if (!answers || typeof answers !== 'object') return false;
  const qs = input.questions;
  if (Object.keys(answers).length !== qs.length) return false;
  return qs.every((q) => typeof answers[q.question] === 'string' && answers[q.question].trim() && answers[q.question].length <= 1000);
}
