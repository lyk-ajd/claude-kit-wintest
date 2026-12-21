// 지난 날짜 대화에 쓴 사용자 글을 그 줄기의 오늘 대화로 이어 가기(DESIGN 30)의 날짜 · 이름 도우미.
//   지휘자는 매일 이어 가는 목표마다 「같은 이름 + 번호」 대화를 연다(orca-roles 「스레드는 하루 단위」). 그 이름 꼴을 읽고 다음 번호를 짓는다.

// 날짜는 한국 시각으로 가른다(봇이 도는 컴퓨터의 시간대와 상관없이 같은 답, 윈도우 시험 PC 도 같음)
const KST = 9 * 3600000;
export const dayKey = (ms) => new Date(Number(ms) + KST).toISOString().slice(0, 10);
export const dayWord = (ms) => {
  const d = new Date(Number(ms) + KST);
  return `${d.getUTCMonth() + 1}월 ${d.getUTCDate()}일`;
};

// 이름 끝의 차례 번호: 「홈 실험 2」 → 줄기 「홈 실험」, 2번. 끝 번호가 없으면 1번으로 본다(「모니터」 다음은 「모니터 2」).
//   네 자리 넘는 끝 수(「정산 2026」)는 차례 번호가 아니라 이름의 일부로 본다. 줄기는 max 에서 번호 칸(공백 + 세 자리)을 뺀 길이로 잘라
//   긴 이름(사용자가 연 대화의 첫 줄)도 「줄기 + 번호」가 목표 이름 한도 안에 들고, 자른 줄기끼리 늘 같게 견준다.
export function streamOf(name, max = 30) {
  const s = String(name || '').replace(/[\u2026]+$/u, '').replace(/\s+/g, ' ').trim();
  const m = s.match(/^(.*\S)\s+(\d{1,3})$/u);
  const base = (m ? m[1] : s).slice(0, Math.max(1, max - 4)).trimEnd();
  return { base, num: m ? Number(m[2]) : 1 };
}

// 다음 이름: 같은 줄기에서 본 가장 큰 번호 + 1
export const nextName = (base, nums = []) => `${base} ${Math.max(1, ...nums.filter((n) => Number.isInteger(n))) + 1}`;

// 한국 시각의 시 · 그날 0시(ms)
export const kstHour = (ms) => new Date(Number(ms) + KST).getUTCHours();
export const dayStart = (ms) => Date.parse(`${dayKey(ms)}T00:00:00+09:00`);

// 새 대화 첫 글 · 기록에 쓰는 사용자 글 한 줄: 첫 글자 줄, 백틱 · 제어 글자 빼고 60자(첨부만이면 「첨부 N개」)
export function lastLine(text, files = []) {
  const l = String(text || '').split('\n').map((x) => x.replace(/[`\u0000-\u001f\u007f]/gu, '').replace(/\s+/gu, ' ').trim()).find(Boolean) || '';
  if (!l) return Array.isArray(files) && files.length ? `첨부 ${files.length}개` : '';
  return l.length > 60 ? `${l.slice(0, 59)}…` : l;
}

// 이어 연 대화의 아침 「현재 상황」 글(DESIGN 33): 봇이 이어 연 오늘 대화에 지휘자 탭이 처음 다는 「답」 글 하나는
//   sc goal new 첫 글처럼 길게 받는다. 결과물 · 이전 대화 링크를 오늘 모든 대화에 붙이는 글인데, 알림판 1500자에 걸려
//   지난 대화 목록을 줄여야 했다(전에는 goal new 첫 글로 올려 30,000자 안). 그 대화의 다른 답 글 · 다른 알림판 글은 1500자 그대로.
//   한 글로 올라가니 슬랙 markdown 블록(12,000자) 안에: 글은 MAX_OPENING, 링크를 [이름](주소) 로 바꾼 뒤 OPENING_BLOCK 까지.
//   sc(먼저)와 봇(올릴 때 다시)이 같은 기준으로 본다. 오늘 대화로 다시 이어진 대화(carry) · 끝낸 목표 · 닫은 대화 · --new 는 아님
export const MAX_OPENING = 8000;
export const OPENING_BLOCK = 11000;
// 첫 줄은 굵은 머리 칸(section 블록 3,000자 안, 멘션이 앞에 붙음). 지금까지는 글 전체가 1500자라 넘을 수 없었음(작업 끝 검토)
export const OPENING_HEAD = 2800;
export const openingOf = (t, { kind, cond, force = false } = {}) =>
  kind === '답' && !!cond && !force && !!t && typeof t === 'object' && !!t.botCarry && !t.carry && !t.closedAt && !t.goal?.done &&
  !(Array.isArray(t.subs) ? t.subs : []).some((x) => !!x?.cond && x.kind === '답');
