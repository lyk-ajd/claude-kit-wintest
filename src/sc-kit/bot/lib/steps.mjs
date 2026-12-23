// 사용자가 직접 할 일 안내 꼴: 전체 그림 → 한 단계씩(쓰는 쪽 기억에만 맡겨져 자꾸 빠져서, 따로 말하지 않아도 봇이 잡게 함).
//   규칙은 전역 asking.md 「사용자에게 할 일을 안내할 때」: 두 단계 넘으면 전체 그림 먼저,
//   단계마다 위치(주소 · 메뉴 · 칸 이름) · 넣을 값 · 누를 단추 · 왜(안 하면 어떻게 되는지) · 끝나면 알려 달라는 말.
//   작성자 맥에서 Statbox 키 첫 답이 열 주소 · 누를 단추 없이 흐려 사용자가 더 자세히 다시 물었고, 같은 날 블로그 스킬 처리 순서 ·
//   맥 잠들기 글도 단계마다 위치 · 링크가 빠졌음(쓰는 쪽 기억에 맡겨져 계속 샘).
//   글 속 번호 단계(1. · 1) · 1단계:) 묶음 가운데 사용자에게 해 달라는 묶음을 찾아 넷을 본다:
//     전체 그림(단계가 둘 이상일 때, 단계보다 앞) · 첫 단계의 위치 · 첫 단계의 왜 · 끝나면 할 것(글 어디든, 할 일 알림은 단추가 대신).
//   끝나면 할 것은 「다 하시면 아래 「했어요」를 눌러 주세요」(DESIGN 34): 봇이 그런 글 끝에
//     「했어요」 단추를 붙임(wantsDone). 옛 끝말 「끝나면 여기에 「했어」라고만 남겨 주세요」도 통과하고 단추도 붙음
//   첫 단계만 본다: 둘째 단계 뒤를 자세히 쓰든 이름만 쓰든 막지 않음(사용자가 다 한꺼번에 달라는 때가 있음).
//   번호 없는 불릿 · 문장 속 부탁은 보지 않음(할 일 묶음으로 가를 수 없어 헛걸림이 큼). 헛걸림이면 쓰는 쪽이 --steps-ok "<까닭>" 으로 넘기고 봇 기록에 남김
import { splitDetail } from './voice.mjs';

// 번호 단계 줄: 「1.」 · 「1)」 · 「1단계:」 · 「**1.**」. 맨 바깥 단계는 앞 빈칸 셋까지, 앞 단계 내용 칸만큼 들여 쓴 번호 줄은 그 단계의 하위 목록.
//   「N단계」는 쌍점 · 괄호 · 마침표가 있어야(「2단계 인증 코드는 폰 앱에 떠요」는 단계가 아님, 작업 끝 검토)
const NUM = /^( *)(?:\*\*)?(\d{1,2})(?:[.)]|\s*단계\s*[:：.)])(?:\*\*)?[ \t]+(\S.*)$/u;
const FENCE = /^\s*```/u;
const QUOTE = /^\s*>/u;
// 단계 묶음 바로 위 두 줄 안의 머리말(사용자가 할 일 묶음이라는 표시). 「제가 · 저희가」가 든 줄은 우리 쪽 순서라 뺌
//   「정해 · 골라 · 답해 주실 것」은 고르는 목록이라 뺌(주간 검토 「정해 주실 것 1. … 할까요?」)
const TODO_HEAD = /직접\s*(?:하실|해\s*주실|해\s*주셔야)|(?<![정답])하실\s*(?:일|것|순서)|(?<![정답]|골라\s?)해\s*주실\s*(?:일|것)|처리\s*순서|따라\s*하|순서대로/u;
const OURS = /제가|저희가|우리가|지휘자가|봇이/u;
//   「직접 하실 일은 없어요」 · 「아래 순서대로 고쳤어요」는 할 일 머리가 아님(결과 글 권하는 말 · 우리가 한 일 목록, 작업 끝 검토)
//   (낱말이 줄 어디에 있든 빼면 「키를 바꿨으니 이제 직접 하실 일이에요」 · 「로그인은 필요 없고 직접 하실 일만」이 빠짐, 둘째 검토)
const NEG = /(?:하실|해\s*주실|해\s*주셔야\s*할)\s*(?:일|것)\s*(?:은|이|는)?\s*(?:따로\s*|더\s*|아직\s*)?(?:없|안\s*계)/u;
const PAST_END = /(?:했|하였|고쳤|마쳤|끝냈|바꿨|올렸|만들었|넣었|돌렸|됐|되었|옮겼|지웠|붙였|남겼|봤)(?:어요|어|습니다|음)[.!)]*\s*(?:\*\*)?\s*$/u;
//   약한 머리(순서 말뿐): 단계에 부탁 말이 있어야 할 일
const WEAK_HEAD = /처리\s*순서|따라\s*하|순서대로/u;
// 사용자에게 해 달라는 끝말(단계 줄 · 그 아래 줄)
const REQ = /주세요|주시고|주셔야|주시면\s*(?:돼|됩)|하시면\s*(?:돼|됩)|하셔야|(?:누르|여|넣으|들어가|고르|적으|붙이|보내)세요/u;
// 전체 그림: 그 말, 단계를 잇는 화살표, 「순서: A · B」 · 「세 단계예요: A, B, C」(콜론 뒤에 단계 이름이 둘 넘게).
//   「두 가지가 최종이고, 순서대로」 같은 말은 안 셈(블로그 처리 순서 글이 그 말로 통과했었음)
const WHOLE = /전체\s*그림|큰\s*그림|→|(?:순서|단계|가지)[^:：\n]{0,6}[:：]\s*\S[^\n·,]{0,200}[·,]/u;
// 첫 단계의 위치: 주소 · 코드 칸(따로 셈) · 인라인 코드 · 「이름」(다 했다는 말은 빼고) · 「위치:」 · 메뉴 길(› · >) · 「… 단추 · 버튼 · 메뉴」
const DONE_WORD = /했|넣었|보냈|끝났|마쳤|됐|눌렀|만들었|완료/u;
//   바로 그 자리를 가리키는 말(「이 스레드의 승인 카드」 · 「위 페이지」 · 「화면에 떠 있는 암호 창」)도 셈(지난 글 89개 검토)
const LOC = /https?:\/\/\S|`[^`\n]+`|『[^』\n]{1,60}』|위치\s*[:：]|›|\S\s>\s\S|\S\s*(?:단추|버튼|메뉴)(?:를|을|에서|에|으로|는|가)?(?:\s|$)|(?:승인|올리기|머지)\s*(?:카드|단추|버튼)|(?<![가-힣])(?:이|위|아래|위쪽|아래쪽|바로\s*위|바로\s*아래)\s*(?:의\s*)?(?:스레드|카드|글|단추|버튼|페이지|주소|링크|문안)|(?:화면|창)에\s*떠\s*있는|떠\s*있는\s*(?:\S+\s*)?창/u;
const NAMED = /「([^」\n]{1,60})」/gu;
// 첫 단계의 왜: 「왜:」 · 까닭 말 · 안 하면 · 하면 무엇이 되는지 · 해야 되는 것 · 위해
const WHY = [
  /왜\s*[:：]|왜냐|이유|까닭|때문|그래야|그러면|덕분/u,
  /(?:안|않|못)\s*(?:하면|누르면|넣으면|보내면|만들면|열면|켜면|하시면|누르시면|넣으시면)|않으면|않으시면|없으면|빠지면|늦으면|지나면/u,
  //   「가능하면 · 필요하면」 같은 말은 왜가 아님(앞에 한글이 붙은 하면 · 열면 · 두면은 안 셈, 「가능하면 23시 전에요」가 왜로 셈)
  /(?:(?<![가-힣])하면|누르면|넣으면|(?<![가-힣])열면|만들면|보내면|적용하면|저장하면|(?<![가-힣])두면|올리면|켜면|끄면|바꾸면|고르면|지우면|누르시면|넣으시면|보내시면|만드시면)\s+([^\n]{0,60}?)(?:요|다)(?=[.!)\s]|$)/u,
  /(?:해야|있어야|넣어야|눌러야|돼야|되어야|켜야|보내야|받아야)\s*[^\n]{0,30}?(?:요|다)(?=[.!)\s]|$)/u,
  /하려면|쓰려면|받으려면|보려면|열려면|위해(?:서)?|위한|(?:이라서|라서|여서|이어서|있어서|없어서|돼서|되어서|막혀서|멈춰서|끊겨서|꺼져서|지나서|비어서)(?=[,\s])|(?:으니|니까)(?=[,\s])/u,
  //   「이 길이 열려야 … 없어져요」(인프라 요청 글). 「주셔야 · 하셔야」는 부탁이라 뺌(아래 hasWhy)
  /[가-힣]야\s+[^\n]{0,40}?(?:요|다)(?=[.!)\s]|$)/u,
];
// 끝나면 남길 말: 「끝나면 · 다 하시면 … 남겨 · 알려 · 눌러 주세요」, 「「넣었어」라고만 남겨 주세요」
const RETURN = [
  /(?:끝나면|끝나시면|끝내시면|마치면|마치시면|다\s*(?:하시면|하면|되면|되시면|하신\s*(?:뒤|다음|후))|하시고\s*나면|하신\s*(?:뒤|다음|후)|넣으시면|보내시면|누르시면|되면)[^\n]{0,80}?(?:남겨|알려|말씀해|눌러|적어|답해|써|달아|보내)\s*주/u,
  /「[^」\n]{0,12}(?:했|넣었|보냈|끝났|마쳤|됐|눌렀|만들었|완료)[^」\n]{0,8}」\s*(?:이?라고만?|만|을|를|단추를?)?\s*(?:만\s*)?(?:남겨|적어|답해|보내|써|눌러|달아|하시면|해\s*주|말해|말씀)/u,
  //   「로그인하셨다고 알려 주시면」(로그인 부탁 글)
  /(?:했|하셨|넣었|넣으셨|보냈|보내셨|마쳤|끝났|끝나셨|됐)[가-힣]{0,3}(?:다고|으면|으시면)\s*(?:여기에?\s*|이\s*스레드에\s*)?(?:알려|말씀해|남겨|적어|답해)\s*주/u,
];

// 「했어요」를 눌러 달라는 말
const PRESS = /「했어요」\s*(?:단추|버튼)?\s*(?:을|를)?\s*(?:눌러|누르)/u;

export const saysPress = (text) => PRESS.test(String(text || ''));

// 그대로 따라 쓰면 통과하는 꼴(돌려줄 때 보임)
export const STEPS_SHAPE = [
  '전체 그림: <단계 이름> → <단계 이름> → <단계 이름>. 다 하면 <무엇이 되는지>',
  '',
  '1. <첫 단계 이름>',
  '   - 위치: <https 주소 · 앱 · 화면>에서 「<누를 단추 · 메뉴 이름>」을 눌러 주세요(넣을 값은 바로 아래 코드 칸).',
  '   - 왜: <안 하면 어떻게 되는지 한 마디>',
  '2. <둘째 단계 이름>',
  '3. <셋째 단계 이름>',
  '',
  '다 하시면 아래 「했어요」를 눌러 주세요.',
].join('\n');

// 줄마다 코드 칸 안인지(여닫는 줄 포함)
function marked(text) {
  const out = [];
  let inCode = false;
  // 윈도우 글 파일: 줄바꿈 CRLF, PowerShell 5.1 의 UTF8 쓰기가 붙이는 맨 앞 BOM(남으면 첫 단계 줄이 단계로 안 잡혀 검사를 통째로 지나감)
  for (const t of String(text || '').replace(/^\uFEFF/u, '').replace(/\r\n/g, '\n').split('\n')) {
    if (FENCE.test(t)) {
      const one = !inCode && /^\s*```.*```\s*$/u.test(t);
      out.push({ t, code: true });
      if (!one) inCode = !inCode;
      continue;
    }
    out.push({ t, code: inCode });
  }
  return out;
}
const plain = (s) => String(s).replace(/\*\*|__/gu, '');

// 번호 단계 묶음: 1 로 시작해 하나씩 늘어나는 번호 줄. 단계 몸은 다음 번호 줄까지(빈 줄 뒤 들여 쓰지 않은 말 줄이 오면 묶음 끝)
function listsOf(ls) {
  const lists = [];
  let cur = null;
  let blank = false;
  for (let i = 0; i < ls.length; i++) {
    const { t, code } = ls[i];
    if (code) { if (cur) cur.steps.at(-1).body.push(ls[i]); blank = false; continue; }
    if (!t.trim()) { blank = true; continue; }
    if (QUOTE.test(t)) { cur = null; blank = false; continue; }
    const pt = plain(t).replace(/^[ \t]+/u, (w) => w.replace(/\t/gu, '    '));
    const lead = /^ */u.exec(pt)[0].length;
    const m = pt.match(NUM);
    // 앞 단계 머리보다 두 칸 넘게 들여 쓴 번호 줄은 그 단계의 하위 목록(몸). 「1단계:」 아래 빈칸 셋 「1.」 · 「1.」 아래 두 칸 「1.」(둘째 검토)
    if (m && cur && lead >= cur.steps.at(-1).ind + 2) { cur.steps.at(-1).body.push(ls[i]); cur.end = i; blank = false; continue; }
    // 묶음보다 덜 들여 쓴 번호 줄은 바깥 목록(그 묶음은 끝)
    if (m && cur && lead < cur.base) cur = null;
    if (m && lead <= 3) {
      const n = Number(m[2]);
      const step = { at: i, head: m[3], body: [], ind: lead };
      blank = false;
      if (cur && n === cur.steps.length + 1) { cur.steps.push(step); cur.end = i; continue; }
      if (n === 1) { cur = { at: i, end: i, base: m[1].length, steps: [step] }; lists.push(cur); continue; }
      cur = null;
      continue;
    }
    // 묶음보다 덜 들여 쓴 줄은 바깥 목록의 다음 줄(「- 다른 팀이 줄 것 두 가지」 아래 「  1. 해시」 · 「  2. IP」 뒤의 「- 받으면 …」, 지난 글)
    if (cur && lead < cur.base) { cur = null; blank = false; continue; }
    if (cur && (!blank || /^\s/u.test(t) || /^https?:\/\//u.test(t.trim()))) {
      cur.steps.at(-1).body.push(ls[i]);
      cur.end = i;
      blank = false;
      continue;
    }
    cur = null;
    blank = false;
  }
  return lists;
}

// 묶음 위 말 줄(빈 줄 · 코드 · 인용은 건너뜀, 앞 묶음에 닿으면 멈춤, 여덟 줄까지)
function leadOf(ls, list, lists) {
  const stop = Math.max(-1, ...lists.filter((x) => x.end < list.at).map((x) => x.end));
  const out = [];
  for (let i = list.at - 1; i > stop && out.length < 8; i--) {
    const { t, code } = ls[i];
    if (code || !t.trim() || QUOTE.test(t)) continue;
    out.push(plain(t));
  }
  return out; // 가까운 줄부터
}

const stepText = (s, { code = false } = {}) => [s.head, ...s.body.filter((x) => code || !x.code).map((x) => x.t)].map(plain).join('\n');
const hasLoc = (s) => s.body.some((x) => x.code) || LOC.test(stepText(s)) || [...stepText(s).matchAll(NAMED)].some((m) => !DONE_WORD.test(m[1]));
function hasWhy(s) {
  const p = stepText(s);
  return WHY.some((re, k) => {
    const m = p.match(re);
    // 「하면 … 요」 꼴이 「다 하시면 … 눌러 주세요」 같은 부탁이면 왜가 아님
    return !!m && !(k >= 2 && /주세요|주시면/u.test(m[0])) && !(k === WHY.length - 1 && /^셔야/u.test(m[0]));
  });
}

// 「끝나면 이 스레드에 「했어」라고 써 주세요」뿐인 단계(그 말을 빼면 다른 부탁이 없음)
function onlyReturn(step) {
  const t = stepText(step);
  const m = RETURN.map((re) => t.match(re)).find(Boolean);
  return !!m && !REQ.test(t.slice(0, m.index) + t.slice(m.index + m[0].length).replace(/^\s*(?:세요|시면)/u, ''));
}

// 첫 단계가 묻는 말(「… 할까요?」)이면 고르는 목록. 주소 · 인라인 코드 속 「?」(「?tab=new」)는 안 셈(작업 끝 검토)
function asksBack(head) {
  const h = plain(head).replace(/https?:\/\/\S+/gu, ' ').replace(/`[^`\n]*`/gu, ' ');
  return /\?(?=[\s)」\]]|$)/u.test(h) || /까요(?=[\s.?!)」]|$)/u.test(h);
}
// 슬랙 단추를 누르라는 말(질문 고르기 단추 · 카드 · 했어요)은 해 달라는 할 일로 안 셈(「1. 오늘 하기: 「예」를 눌러 주세요」)
const BUTTONS = ['예', '아니오', '아니요', '승인', '거절', '했어요', '막혔어요'];
const esc = (x) => x.replace(/[.*+?^${}()|[\]\\]/gu, '\\$&');
function reqOf(t, buttons) {
  const names = [...new Set([...BUTTONS, ...buttons.map((b) => String(b || '').trim()).filter((b) => b && b.length <= 30)])].map(esc).join('|');
  const press = new RegExp(`「(?:${names})」\\s*(?:을|를|로|으로)?\\s*(?:(?:단추|버튼)(?:을|를)?\\s*)?(?:(?:눌러|골라|답해)\\s*주(?:세요|시면|시고)?|누르세요|누르시면|고르세요|고르시면|답하세요)`, 'gu');
  return REQ.test(t.replace(press, ' '));
}
// 할 일 머리 줄: 「없어요」 · 지난 일 · 우리 쪽 말이 든 줄은 아님(「」 안 말은 빼고 봄)
const headOk = (l) => {
  const h = l.replace(/「[^」\n]*」/gu, ' ');
  return TODO_HEAD.test(h) && !OURS.test(h) && !NEG.test(h) && !PAST_END.test(h);
};
// 머리 줄이 우리 쪽 말 · 지난 일이면 그 아래 목록은 우리가 한 일(「제가 한 것」 · 「아래 순서대로 고쳤어요」)
const oursHead = (l) => {
  const h = l.replace(/「[^」\n]*」/gu, ' ');
  //   「봇이 채널에서 빠졌어요」 같은 설명 줄은 우리 쪽 목록 머리가 아님(봇 초대 질문). 「제가 할 순서」 · 「한 것:」 · 줄 끝 지난 일만
  //   지난 일은 목록을 가리키는 말(아래 · 다음 · 순서 · 이렇게)과 함께일 때만(「비밀번호는 제가 키체인에 넣었어요」 같은 배경 줄은 아님, SQL 질문)
  return (PAST_END.test(h) && /아래|다음|순서|이렇게/u.test(h)) || /(?:한|했던|해\s*둔|끝낸)\s*(?:것|일)\s*[:：]?\s*$/u.test(h) || /(?:제가|저희가|우리가|봇이|지휘자가)\s*(?:할|한|하는|해\s*둔)\s*(?:것|일|순서)/u.test(h);
};
// 사용자에게 해 달라는 묶음인가
function returnAsk(t) {
  return RETURN.some((re) => {
    const m = t.match(re);
    if (!m) return false;
    const after = t.slice(m.index + m[0].length);
    // 「「했어요」를 눌러요」 · 「남겨 주세요」 · 「알려 주시면」은 부탁, 「알려 주는 알림」 · 「남겨 주게」는 설명
    return /^\s*(?:세요|시면|시고|셔야)/u.test(after) || /하시면$/u.test(m[0]) || (/눌러\s*$/u.test(m[0]) && /^\s*(?:요|주세요|주시면)/u.test(after));
  });
}
function isTodo(list, lead, { kind, buttons = [], doneButton = false, inMain = true }) {
  if (asksBack(list.steps[0].head)) return false;
  if (kind === '할 일') return true;
  // 「했어요」 단추가 붙는 질문, 단계 안에 끝나면 남길 말(「3. 이 스레드에서 「했어요」를 눌러요」)이 있는 묶음은 해요체 단계여도 사용자 할 일(봇 초대 질문).
  //   「## 자세한 내용」 아래 · 우리 말 머리 · 지난 일만 든 묶음(「1. 브랜치를 올렸어요」)은 빼고(둘째 검토)
  const ours = lead.slice(0, 2).some(oursHead) || list.steps.every((x) => PAST_END.test(plain(x.head)));
  if (inMain && !ours && ((kind === 'question' && doneButton) || list.steps.some((x) => returnAsk(stepText(x))))) return true;
  const req = list.steps.map((s) => reqOf(stepText(s), buttons));
  const near = lead.slice(0, 2).filter(headOk);
  if (near.some((l) => !WEAK_HEAD.test(l.replace(/「[^」\n]*」/gu, ' ')) || /직접|하실\s*(?:일|것)|해\s*주실/u.test(l))) return true;
  if (near.length && req.some(Boolean)) return true;
  return req[0] || req.filter(Boolean).length >= 2;
}

// 빠진 것 목록. doneButton: 봇이 「했어요」 · 승인 같은 단추를 붙이는 글(끝나면 남길 말을 단추가 대신)
//   돌려주는 것: { n: 단계 수, first: 첫 단계 줄, miss: [빠진 것 이름 …] } 의 목록(사용자 할 일 묶음마다)
//   buttons: 그 글에 붙는 슬랙 단추 이름(질문 고르기). 그 단추를 누르라는 말은 해 달라는 할 일로 안 셈
//   noButton: 단추를 끈 글(--no-buttons). 없는 단추를 누르라는 말은 끝나면 할 말로 안 셈
export function stepsCheck(text, { cond = false, kind = '', doneButton = false, noButton = false, buttons = [] } = {}) {
  const vis = cond ? String(text || '') : splitDetail(String(text || '')).main;
  const ls = marked(vis);
  const lists = listsOf(ls);
  const prose = ls.filter((x) => !x.code && !QUOTE.test(x.t)).map((x) => plain(x.t)).join('\n');
  const said = noButton ? prose.split('\n').filter((l) => !PRESS.test(l)).join('\n') : prose;
  const back = doneButton || RETURN.some((re) => re.test(said));
  const detailAt = ls.findIndex((x) => !x.code && /^\s*#{1,6}\s*자세한\s*내용/u.test(x.t));
  const out = [];
  for (const list of lists) {
    const lead = leadOf(ls, list, lists);
    if (!isTodo(list, lead, { kind, buttons: Array.isArray(buttons) ? buttons : [], doneButton, inMain: detailAt < 0 || list.at < detailAt })) continue;
    const s1 = list.steps[0];
    const miss = [];
    // 마지막 단계가 「끝나면 「했어」라고 남겨 주세요」뿐이면 단계로 안 셈(그것까지 둘이면 전체 그림 없이 한 단계)
    const n = list.steps.length - (list.steps.length > 1 && onlyReturn(list.steps.at(-1)) ? 1 : 0);
    if (n >= 2 && !lead.some((l) => WHOLE.test(l))) miss.push('전체 그림');
    if (!hasLoc(s1)) miss.push('위치');
    if (!hasWhy(s1)) miss.push('왜');
    if (!back) miss.push('끝나면 남길 말');
    out.push({ n: list.steps.length, first: plain(s1.head).trim(), step1: stepText(s1), miss });
  }
  return out;
}

// 봇이 글 끝에 「했어요」 단추를 붙일 글인가(DESIGN 34): 사용자 할 일 묶음이 있고(위 검사가 알아보는 그 조건) 다 하면 알려 달라는 말이 있는 글.
//   검사를 지난 글은 할 일이 있으면 그 말이 늘 있음. --steps-ok 로 넘긴 글(할 일이 아닌데 걸린 글)은 그 말이 없으면 단추도 없음
export const wantsDone = (text, opts = {}) => stepsCheck(text, { ...opts, doneButton: false }).some((x) => !x.miss.includes('끝나면 남길 말'));
// 「머지 했어」처럼 다 했다는 짧은 답글인가(열린 「했어요」 단추를 닫음). 정해 둔 말만 받음: 답글은 어차피 탭에 가고 안 닫힌 단추는 나중에 눌러도 되지만,
//   「머지 못했어요」 · 「취소했어」 · 「머지는 했어」에 닫히면 정말 하고 눌렀을 때 「이미 누르셨어요」로 막힘(작업 끝 검토)
const ACT = '(?:머지|승인|배포|입력|로그인|설치|등록|저장|추가|설정|변경|수정|전송|클릭|허용|연결|초대|공유|신청|제출|인증|적용|업로드|실행|복사|붙여넣기|교체|발급|완료|처리)';
const DID_END = '(?:어요?|음|습니다|다|네요?)';
const FILL = /^(?:네|넵|넹|예|응|어|다|모두|전부|방금|지금|이미|아까|그리고|이거|그거)$/u;
const ACT_DID = new RegExp(`^(?:${ACT}(?:했|됐|되었)${DID_END}|${ACT}?완료(?:했${DID_END}|됐${DID_END}|함|됨)?)$`, 'u'); // 「머지했어」 · 「머지완료」
const ACT_WORD = new RegExp(`^${ACT}(?:을|를|도)?$`, 'u');
const JUST_DID = new RegExp(`^(?:했|됐|되었)${DID_END}$`, 'u');
const THING_DID = new RegExp(`^(?:넣었|보냈|올렸|눌렀|만들었)${DID_END}$`, 'u'); // 앞에 무엇이든 올 수 있음(「키 넣었어」)
const NOT_THING = /^(?:안|못|잘|덜|아직|먼저|일부|하나|둘|한|두|세|개|번|반|절반|거의|조금|대충|실수로|나머지)$|잘못|[은는만]$|까지$|\d\s*(?:번|단계|개|째)|오류|에러|실패|막[혔혀힘]|취소|말고|대신/u;
const THANKS = /^(?:네|넵|넹|예|응|고마워요?|고맙습니다|감사해요|감사합니다|수고했어요?|수고하셨습니다)$/u;
function didClause(c) {
  const w = c.split(/\s+/u);
  const last = w.pop();
  const left = w.filter((x) => !FILL.test(x));
  if (left.length > 3 || left.some((x) => NOT_THING.test(x))) return false;
  if (THING_DID.test(last) || ACT_DID.test(last)) return true;
  if (!JUST_DID.test(last)) return false;
  if (left.length) return ACT_WORD.test(left.at(-1));
  return last.startsWith('했') || w.some((x) => /^(?:다|모두|전부)$/u.test(x)); // 「됐어」만은 그만두라는 말일 수 있음
}
export const saidDone = (text) => {
  const t = String(text || '').replace(/[ㅋㅎ^]+/gu, ' ').trim();
  if (!t || t.length > 40) return false;
  const cs = t.split(/[.!~,\n]+/u).map((x) => x.trim()).filter(Boolean).filter((x) => !THANKS.test(x));
  return cs.length > 0 && cs.every(didClause);
};

// 돌려줄 때 빠진 것 이름(뒤 조사 이 · 가)과 고친 예 조각. 돌려주는 글은 빠진 것 한 줄 + 고친 예 한 줄(켠 첫 며칠은 자주 돌아오니 짧게)
const MISS_WORD = { '전체 그림': ['전체 그림 줄', '이'], '위치': ['1단계 위치', '가'], '왜': ['1단계 왜', '가'], '끝나면 남길 말': ['다 하면 누를 단추 안내', '가'] };
const MISS_FIX = {
  '전체 그림': (n) => `단계 앞에 「전체 그림: ${Array.from({ length: Math.min(n, 3) }, (_, i) => `<${i + 1}단계 이름>`).join(' → ')}${n > 3 ? ' → …' : ''}」`,
  '위치': () => '1단계 아래 「- 위치: <https 주소 · 앱 화면>에서 「<단추 이름>」」',
  '왜': () => '1단계 아래 「- 왜: <안 하면 어떻게 되는지>」',
  '끝나면 남길 말': (n, o) => (o.noButton ? '글 끝에 「끝나면 여기에 「했어」라고만 남겨 주세요」(단추를 끈 글)' : '글 끝에 「다 하시면 아래 「했어요」를 눌러 주세요」(단추는 봇이 붙여요)'),
};
export const STEPS_OK_HOW = '헛걸림이면 --steps-ok "<까닭>"';
// 고칠 점 두 줄(빠진 것 · 고친 예, 없으면 ''). 목록 안에 넣을 때는 둘째 줄을 들여 씀
export function stepsGap(text, opts = {}) {
  const bad = stepsCheck(text, opts).find((x) => x.miss.length);
  if (!bad) return '';
  const head = bad.first.length > 24 ? `${bad.first.slice(0, 24)}…` : bad.first;
  const words = bad.miss.map((k) => MISS_WORD[k][0]).join(' · ');
  const fix = bad.miss.map((k) => MISS_FIX[k](bad.n, opts)).join(', ');
  return `사용자 할 일 안내(「${head}」부터 ${bad.n}단계)에 ${words}${MISS_WORD[bad.miss.at(-1)][1]} 빠져 안 올렸어요. ${STEPS_OK_HOW}\n고친 예: ${fix}`;
}
// --steps-ok 까닭 꼴: 100자 안 한 줄. 문제면 까닭, 맞으면 ''
export function stepsOkProblem(v) {
  const s = String(v ?? '').trim();
  if (!s) return '--steps-ok 에는 왜 헛걸림인지 까닭을 한 줄로 넣어 주세요';
  if (s.length > 100 || /[\r\n]/u.test(s)) return '--steps-ok 까닭은 100자 안 한 줄';
  return '';
}
