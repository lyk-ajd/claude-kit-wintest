// 앞으로의 끝 시각 약속 검사(DESIGN 28).
//   세션 글이 「끝 예상 20:00」 · 「늦어도 08:00 에 올립니다」 · 「12-14 08:15 전에 베타에 올려요」처럼 우리 일이 끝나거나 나갈 시각을
//   스스로 정해 알리면 sc 가 올리지 않고 돌려준다. 규칙 줄만으로는 글에 거듭 나와서 말 대신 문에서 막는다.
//   선례: Claude Code 시스템 지시 「작업이 얼마나 걸릴지 예상을 말하지 않는다」(지시만으로는 새어 나온다는 이슈가 있음),
//   메일 약속 문장 찾기(Microsoft Research Smart To-Do 등): 「하겠다」 약속 말 + 기한 말(까지 · 전에 · 안에)을 함께 본다.
//   좁게 잡는다(잘못 막음 0 이 먼저):
//     1. 시각 + 기한 말 + 같은 마디 안의 「드릴게요 · 올릴게요 · 올려요 · 끝내고 …」(우리 일을 내거나 끝내는 앞으로의 말)
//     2. 「끝 예상 · ETA」 + 시각, 「끝 시각」 + 시각 + 앞으로의 말
//     3. 「늦어도 · 빠르면」 + 시각 + 내는 말
//     4. 「- 내일 오후: 첫 판」처럼 앞으로의 시각으로 시작하는 일정 목록 줄
//   보지 않는 것: 이미 한 일의 시각(「22:19 베타 반영」), 승인 카드가 닫히는 시각, 정해진 자동 작업 시각에 확인하겠다는 말
//   (「0시 10분 자동 최신화가 성공하는지 그때 알려 드릴게요」), 자료가 차는 예상(「12-14 오후에 612줄까지 차요」), 남의 마감 · 회의
//   (「체험이 내일 끝나요」 · 「13시 회의 전에」), 되풀이 일정(「매주 수 20시」), 사용자 글 인용(> 줄 · 「」 안), 사용자가 > 줄에 「~까지」로 정한 시각,
//   글을 쓴 때보다 지난 시각(「22:19 에 반영 끝, 결과를 바로 올려요」), 끝 예상을 거두는 말 · 지난 회고(「실제 19:42」).

const AT = String.raw`(?:\d{1,2}:\d{2}|\d{1,2}\s*시(?!간|각|점|작|도|험|트|스템|켜|키|행|청)(?:\s*\d{1,2}\s*분|\s*반)?)`;
const MD = String.raw`(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])(?!\d)`; // 「12-14」 · 「01-02」. 「1-2」 · 「4-10」 같은 범위는 날로 안 봄(두 자리 달 · 두 자리 날만)
const DAY = String.raw`(?:오늘|내일|모레|글피|어젯밤|지난밤|간밤|엊저녁|어제|엊그제|그제|그저께|${MD}|\d{1,2}월\s*\d{1,2}일|(?:이번|다음)\s*주(?:\s*[월화수목금토일]요일)?|[월화수목금토일]요일)(?:\s*\([^)]{1,8}\))?`;
const PART = String.raw`(?:아침|오전|낮|점심|오후|저녁|밤|새벽|자정|정오)`;
// 시각 한 덩이: 「내일(12-14) 아침 8시」 · 「12-14 08:15」 · 「17:40」 · 「오후 1시 반」 · 「오늘 저녁」 · 「아침」
const WHEN = String.raw`(?:${DAY}(?:\s*${PART})?(?:\s*${AT})?|${PART}\s*${AT}|${AT}|${PART})`;
const WHEN_RE = new RegExp(WHEN, 'u');
const AT_RE = new RegExp(AT, 'u');
// 기한 말: 「까지」 · 「전에」 · 「쯤」 · 「안에」 · 「안팎에」 · 「에」(뒤에 내는 말이 같은 마디에 올 때만 약속으로 봄)
const DUE = String.raw`(?:\s*(?:쯤|즈음|무렵))?\s*(?:까지(?:는)?|전(?:까지)?에?(?:는)?|안에|이전에|(?:쯤|즈음)(?:이면|에|까지)?|(?:안쪽|이내|안팎)(?:에|으로|로)?|께|경에|이면|에(?:는)?)`;
const HEAD_RE = new RegExp(String.raw`(?<![\d:A-Za-z])(${WHEN})(${DUE})(?![가-힣])`, 'gu');
// 조사 없이 쓴 앞날 + 때(「내일 아침 승인으로 올려요」 · 「12-14 오후로 넘겨요」). 「오늘 아침 숫자」처럼 지난 때와 헷갈리는 「오늘」은 뺌
const LATER = String.raw`(?:내일|모레|글피|(?:이번|다음)\s*주(?:\s*[월화수목금토일]요일)?|[월화수목금토일]요일|${MD}|\d{1,2}월\s*\d{1,2}일)(?:\s*\([^)]{1,8}\))?`;
const HEAD2_RE = new RegExp(String.raw`(?<![\d:A-Za-z])(${LATER}\s*${PART}(?:\s*${AT})?)(\s|\s*(?:으로|로)(?![가-힣]))`, 'gu');
// 조사 없는 앞날 + 때 바로 뒤가 정해진 자리 · 남의 일정(「내일 아침 리포트에」 · 「내일 오전 회의 전까지」)이면 그 자리에 붙은 말
const EVENT = /^\s*[가-힣]*(?:리포트|보고|정리|회의|미팅|발표|점검|받기|실행|알림|면담|교육|일정)(?:에|에서|때|전|뒤|후)?(?:[\s,]|까지|에|$)/u;

// 우리 일을 내거나 끝낸다는 앞으로의 말. 지난 말(「올렸어요」 · 「드렸어요」)은 안 맞음.
// 「올려 」 · 「드릴 」 · 「올리고」처럼 끝맺지 않은 말은 문장 뒤에 앞으로의 말(FUTURE_LATER)이 있을 때만
const ACT = String.raw`(?:(?:올려|드려|알려|보내|넘겨|정리해|만들어|채워|붙여|모아|적어|놓아|놔|챙겨|가져다|옮겨|반영해)\s*(?:드릴(?:게|께|\s*거|\s*예정)|드립니다|드리겠|드려요|드리게|둘게|둘께|놓을게)|올릴(?:게|께|\s*거|\s*예정)|올립니다|올리겠|올려요|올리게|올려(?=\s+(?!두었|뒀|둔|놓았|놨|놓은|있|봤|보았|보니|드렸|드린))|알릴게|알려\s*드릴|드릴(?:게|께|\s*거|\s*예정)|드립니다|드리겠|드려요|끝낼(?:게|께|\s*거|\s*예정)|끝내요|끝냅니다|끝내겠|끝내게|마칠(?:게|께|\s*거)|마쳐요|마칩니다|마치겠|마치게|낼게|낼께|내겠|낼\s*예정|보낼게|보낼께|반영할게|반영할께|반영해요|배포할게|배포해요|넘길게|넘겨요|미룰(?:게|께)|미뤄요|미루겠|미룹니다|보고(?:할\s*(?:게|께)|하겠|드릴|드려요|드립니다)|(?:올리|드리|보내|끝내|마치|넘기|반영하|배포하)고(?=[\s,])|드릴(?=\s+(?!수(?![가-힣]))[가-힣]))`;
const ACT_RE = new RegExp(ACT, 'u');
const LOOSE_ACT = /^(?:올려|드릴|[가-힣]+고)$/u;
const FUTURE_LATER = /(?:[릴를할낼볼줄일올갈길칠될]\s*(?:게|께)|겠|드려요|올려요|알려요|예정|(?:릴|를|할|낼|볼|올|갈|길|칠|될|을)\s*거예요)/u;
// 남에게 부탁 · 인사하는 「드립니다」(남에게 보낼 문안의 「16시까지 저에게 DM 으로 부탁드립니다」)는 우리 일을 내는 말이 아님
const NOT_GIVE = /(?:부탁|감사|양해|축하|사과|문의|요청)\s*$/u;

// 끝 예상 · ETA 같은 말(시각이 같은 문장에 있으면 약속). 「접수완료 시각」처럼 낱말 안에 든 것은 안 봄
const ETA_STRONG = /(?<![가-힣])(?:끝|마무리)\s*(?:예상|예정)|(?<![가-힣])완료\s*예상|(?<![가-힣])예상\s*(?:끝|완료|종료)|(?<![가-힣])(?:끝날|마칠)\s*(?:예상\s*)?(?:시각|시간)|(?<![A-Za-z])ETA(?![A-Za-z])/u;
// 「끝 시각」은 「끝 시각: 22:19」(지난 일)도 있어 앞으로의 말이 같이 있을 때만
const ETA_WEAK = /(?<![가-힣])끝\s*시각/u;
const LATEST_RE = new RegExp(String.raw`(?:늦어도|빠르면)\s*(${WHEN})`, 'u');
// 정해진 자동 작업 · 되풀이 일정 설명(「매주 수요일 20시에 공지 문안을 만들어 드려요」)은 약속이 아님
const RECUR = /매주|매일|매달|매월|매시간|매년|(?:날|주|달|해|시간|분)\s*마다|주기적|정기/u;
// 지난 말 끝 글자(「했 · 됐 · 졌 · 봤 · 줬」 …)
const PAST = '었|았|였|했|됐|렸|냈|쳤|났|겼|웠|졌|썼|봤|왔|갔|줬|뒀|놨|켰|섰|챘|꿨|췄|뤘';
const PAST_END = new RegExp(String.raw`(?:${PAST})(?:어요|습니다|다)\s*[.!?]?$`, 'u');
const PAST_GAP = new RegExp(String.raw`(?:${PAST})(?:고|는데|지만|어요|다|던)?(?![가-힣])`, 'u');
// 끝 예상을 거두는 말 · 지난 회고(「끝 예상 20:00 은 거둘게요」 · 「예상 끝 시각 20:00 → 실제 19:42」)
const RETRACT = /거두|거둘|거둬|취소|철회|없어졌|필요\s*없|잘못|뺄게|빼요|뺐|지울게|지워요|지웠|쓰지\s*않|안\s*써|실제/u;
// 우리 일이 아닌 것의 끝 · 예정(「다시 받기 완료 예상: 내일 7시」 · 「체험 끝 예정일: 12-20」 · 「다른 팀 회의」)
const NOT_OURS = /자동|예약|만료|닫혀|닫힘|카드|받기|체험|로그인|갱신|결제|청구|마감|회의|미팅|면담|교육|휴가|출장|행사|발표|공지|일정|오픈|사용자/u;

// 받침 ㄴ · ㄹ 로 끝나는 꾸밈말 + 매인 이름씨(「만든 것」 · 「옮길 때」 · 「깐 뒤」): 시각이 그 안의 다른 움직임에 붙음
const jong = (ch) => { const c = ch.codePointAt(0) - 0xac00; return c >= 0 && c < 11172 ? c % 28 : -1; };
const BOUND = /^(?:것|거|뒤|후|다음|때|수|만큼|대로|줄|적|동안|무렵|즈음|사이)(?:은|는|이|가|을|를|만|도|에|에는|의|으로|로|까지)?(?![가-힣])/u;
const MYEON_NOUN = /(?:화면|전면|측면|표면|정면|반면|단면|국면|지면|방면|당면|이면지)$/u;
const bare = (w) => String(w || '').replace(/[^가-힣]+$/u, '');
// 시각과 내는 말 사이(gap)에서 마디가 끊기거나 시각이 다른 움직임에 붙으면 true
function cutsClause(gap) {
  if (/^[^(\[]*[)\]]/u.test(gap)) return true; // 시각이 괄호 안(「결과(12월 8일쯤)를 드려요」)
  if (/(?:있어서|없어서|돼서|되어서|라서|이라서|이미|지만|는데|니까|더라도)(?![가-힣])/u.test(gap)) return true;
  if (/[가-힣](?:셔서|시면|셨|시고)(?![가-힣])/u.test(gap)) return true; // 사용자가 하는 움직임(「낮에 놓치셔서」)
  if (PAST_GAP.test(gap)) return true; // 이미 한 일
  if (/(?:^|[\s,])(?:지금|방금)(?![가-힣])/u.test(gap)) return true; // 시각은 앞 일에 붙고 내는 것은 지금(「14:05 에 머지, 지금 결과 올려요」)
  if (/(?:끝|완료|마침)\s*[,，]/u.test(gap)) return true; // 「22:19 에 반영 끝, 결과는 …」
  const words = gap.split(/[\s,]+/u).filter(Boolean);
  // 시각 바로 뒤가 꾸밈말 + 「은 · 는」 이름씨(「오늘 낮에 더한 13줄은」): 시각이 그 움직임에 붙음
  const first = bare(words[0]);
  if (first.length >= 2 && first !== '모든' && /(?:한|된|던|낸|온|간|쓴|든|친|본|준|둔|은|운)$/u.test(first) && /[은는]$/u.test(bare(words[1]))) return true;
  for (let i = 0; i < words.length; i += 1) {
    const w = bare(words[i]);
    if (/면$/u.test(w) && !MYEON_NOUN.test(w)) return true; // 조건(「다 채우면」)
    const j = w ? jong(w.at(-1)) : -1;
    if ((j === 4 || j === 8) && words[i + 1] && BOUND.test(words[i + 1])) return true;
  }
  return false;
}

// 시각 덩이의 시(時): 「08:00」 · 「8시」 · 「오후 1시」 → 8 · 8 · 13. 시가 없으면 ''
function hourOf(w) {
  const m = String(w || '').match(/(\d{1,2})(?::\d{2}|\s*시)/u);
  if (!m) return '';
  let h = Number(m[1]);
  if (/(?:오후|저녁|밤)/u.test(w) && h < 12) h += 12;
  return String(h % 24);
}

// 시각 덩이 → 날(Date, 없으면 null) · 분(0시부터, 없으면 null). 「다음 주」는 next
const PART_HOUR = { 새벽: 4, 아침: 8, 오전: 10, 점심: 12, 정오: 12, 낮: 13, 오후: 15, 저녁: 19, 밤: 22, 자정: 24 };
// 때가 시작하는 시(일정 목록 줄 「- 오늘 저녁: 반영 끝」을 그 때 안에 썼는지 볼 때)
const PART_START = { 새벽: 0, 아침: 6, 오전: 6, 점심: 11, 정오: 12, 낮: 11, 오후: 12, 저녁: 17, 밤: 20, 자정: 24 };
const dayKey = (d) => d.getFullYear() * 10000 + (d.getMonth() + 1) * 100 + d.getDate();
const MD_RE = new RegExp(String.raw`(?<!\d)(${MD.replace('(?!\\d)', '')})(?!\d)`, 'u');
function dateOf(when, now) {
  const w = String(when || '');
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const at = (n) => new Date(today.getFullYear(), today.getMonth(), today.getDate() + n);
  let day = null;
  let next = false;
  const off = { 내일: 1, 모레: 2, 글피: 3, 어젯밤: -1, 지난밤: -1, 간밤: -1, 엊저녁: -1, 어제: -1, 엊그제: -2, 그제: -2, 그저께: -2 }[(w.match(/내일|모레|글피|어젯밤|지난밤|간밤|엊저녁|어제|엊그제|그저께|그제/u) || [])[0]];
  if (off) day = at(off);
  else if (/다음\s*주/u.test(w)) next = true;
  else {
    const md = (w.match(MD_RE) || [])[1]?.split('-') || (w.match(/(\d{1,2})월\s*(\d{1,2})일/u) || []).slice(1, 3);
    if (md.length === 2) {
      // 올해 · 작년 · 내년 가운데 지금과 가장 가까운 날(12월에 쓴 「01-02」는 내년, 1월에 쓴 「12-30」은 작년)
      const [mo, da] = md.map(Number);
      day = [-1, 0, 1].map((y) => new Date(today.getFullYear() + y, mo - 1, da)).sort((a, b) => Math.abs(a - today) - Math.abs(b - today))[0];
    } else if (/오늘/u.test(w)) day = today;
  }
  const hm = w.match(/(\d{1,2}):(\d{2})/u) || w.match(/(\d{1,2})\s*시(?:\s*(\d{1,2})\s*분|\s*(반))?/u);
  let mins = null;
  if (hm) {
    let h = Number(hm[1]);
    if (/(?:오후|저녁|밤)/u.test(w) && h < 12) h += 12;
    mins = h * 60 + (hm[3] ? 30 : Number(hm[2] || 0));
  } else {
    const p = (w.match(new RegExp(PART, 'u')) || [])[0];
    if (p) mins = PART_HOUR[p] * 60;
  }
  return { day, next, mins, today };
}
// 그 시각이 글을 쓴 때(now)보다 뒤인지: future · past(날이 지났거나 오늘 지난 시각) · earlier(날 없이 지금보다 이른 시각: 지난 일이거나 다음 날) · unknown
function timeState(when, now) {
  const { day, next, mins, today } = dateOf(when, now);
  if (next) return 'future';
  const nowMins = now.getHours() * 60 + now.getMinutes();
  if (day) {
    if (dayKey(day) > dayKey(today)) return 'future';
    if (dayKey(day) < dayKey(today)) return 'past';
    if (mins === null) return 'unknown';
    return mins > nowMins ? 'future' : 'past';
  }
  if (mins === null) return 'unknown';
  return mins > nowMins ? 'future' : 'earlier';
}
// 그 시각이 지금보다 뒤인지. 모호하면(「오늘」 · 「이번 주」 · 요일 · 시각 없는 오늘 날짜 · 날 없는 시각) false
export function isLater(when, now = new Date()) {
  const { day } = dateOf(when, now);
  return (day !== null || /다음\s*주/u.test(String(when || ''))) && timeState(when, now) === 'future';
}
// 앞으로를 못 박은 끝맺음: 「드릴게 · 올릴께 · 보고할게」(ㄹ 받침 + 게) · 「드리겠」 · 「예정」 · 「올릴 거」. 「올리게 바꿨어요」의 「게」는 아님
function volitional(act) {
  if (/겠|예정/u.test(act)) return true;
  const m = act.match(/([가-힣])\s*(?:게|께|거)$/u);
  return !!m && jong(m[1]) === 8;
}
// 날 없는 시각과 내는 말 사이(gap)에 다른 움직임이 끼면 시각은 그 움직임에 붙음(「13시에 고친 화면을 올릴게요」 · 「22:19 에 반영하고 결과를 드릴게요」).
//   이음 말(「~고 · ~서 · ~니 · ~해 · ~쳐」)은 내는 말 바로 앞 낱말만 봐줌(「확인해서 드릴게요」 · 「받아 드릴게요」)
const CONNECT = /(?:고|서|니|며|해|쳐|져|려|켜|겨|봐|줘|둬|놔|워)$/u;
const MODIFIER = /(?:한|된|던|든|친|낸|온|간|준|둔|본|쓴|은|운|진|린|긴)$/u;
// 꾸밈말이어도 일이 아닌 모양 · 상태 말(「같은 링크에」 · 「남은 것을」)은 시각을 가져가지 않음
const ADJ = /^(?:같은|다른|많은|작은|좋은|높은|낮은|넓은|짧은|긴|모든|새로운|남은|빠른|쉬운|어려운|필요한|중요한|간단한|비슷한|큰)$/u;
function cleanGap(gap) {
  if (/[,，(]/u.test(gap)) return false;
  const words = gap.split(/\s+/u).map(bare).filter(Boolean);
  return words.every((w, i) => !(w.length >= 2 && ((i < words.length - 1 && CONNECT.test(w)) || (!ADJ.test(w) && MODIFIER.test(w)))));
}
// 시각에 붙은 말이 약속이 아니면 true: 글 쓴 때보다 지난 날 · 시각, 날 없는 시각인데 마디가 깨끗하지 않음,
//   날 없이 지금보다 이른 시각(지난 일이거나 다음 날)인데 앞으로를 못 박은 끝맺음이 아님
function notPromise(when, gap, act, now) {
  const st = timeState(when, now);
  if (st === 'past') return true;
  const d = dateOf(when, now);
  if (!d.day && !d.next && !cleanGap(gap)) return true;
  return st === 'earlier' && !volitional(act);
}

// 사용자가 > 줄에 「~까지 · 전에 · 안에」로 정한 시각(「> 내일 08시까지 반복해」 → 「8시 전에 올려요」는 막지 않음). 시와 날(있으면)이 같아야 함
const USER_DUE = new RegExp(String.raw`(?<![\d:A-Za-z])(${WHEN})\s*(?:까지|전(?:까지)?에|안에|이전에)`, 'gu');
function userTimes(text, now) {
  const said = String(text || '').split(/\r?\n/).filter((l) => /^\s*>/.test(l)).join('\n');
  return [...said.matchAll(USER_DUE)].map((m) => ({ h: hourOf(m[1]), day: dateOf(m[1], now).day })).filter((t) => t.h);
}
function userSet(when, said, now) {
  const h = hourOf(when);
  if (!h) return false;
  const d = dateOf(when, now).day;
  return said.some((t) => t.h === h && (!t.day || !d || dayKey(t.day) === dayKey(d)));
}

// 인용 · 코드 · 주소는 빼고 본다(사용자 말을 옮긴 > 줄 · 「」 안 · 코드 칸 · 링크)
export function etaText(text) {
  const lines = [];
  let fence = false;
  for (const raw of String(text || '').replace(/^﻿/u, '').split(/\r?\n/)) {
    if (/^\s*```/.test(raw)) { fence = !fence; continue; }
    if (fence || /^\s*>/.test(raw)) continue;
    lines.push(raw.replace(/`[^`\n]*`/g, ' ').replace(/「[^」\n]*」|『[^』\n]*』|"[^"\n]*"/g, ' ').replace(/<[^>\s]+>|https?:\/\/\S+/g, ' '));
  }
  return lines.join('\n');
}
// 「요」 뒤 빈칸도 문장 끝으로 보되, 「필요 · 중요 · 주요」 같은 이름씨는 빼고(「끝 예상은 이제 필요 없어졌어요」가 둘로 갈리지 않게)
const sentencesOf = (body) => body.split('\n').flatMap((l) => l.split(/(?<=[.!?。])\s+|(?<=(?<![필중수주개소강])요\.?)\s+(?=[^\s])/u)).map((s) => s.replace(/^\s*(?:[-*•◦]|\d{1,2}[.)])\s*/u, '').trim()).filter(Boolean);
// 사용자 승인에 걸린 실행 시각(「승인되면 트래픽이 적은 오늘 밤 10시에 배포할게요」)은 끝 시각 약속이 아님
const ON_APPROVAL = /승인(?:되|하시|해\s*주시)면|누르시면|눌러\s*주시면/u;

// 시각 + 기한 말 뒤 같은 마디 안(45자)에 내는 말이 오면 그 조각. 시각이 여럿이면 내는 말에 가장 가까운 것
function promiseIn(s, said, now) {
  let best = '';
  const heads = [...[...s.matchAll(HEAD_RE)].map((m) => [m, false]), ...[...s.matchAll(HEAD2_RE)].map((m) => [m, true])];
  for (const [m, noParticle] of heads) {
    const rest = s.slice(m.index + m[0].length);
    const a = rest.match(ACT_RE);
    if (!a || a.index > 45) continue;
    const gap = rest.slice(0, a.index);
    if (noParticle && EVENT.test(gap)) continue;
    if (/[.!?]/u.test(gap) || cutsClause(gap) || NOT_GIVE.test(s.slice(0, m.index + m[0].length + a.index))) continue;
    if (ON_APPROVAL.test(s)) continue;
    let act = a[0];
    if (LOOSE_ACT.test(act)) {
      // 「올려 · 드릴 · ~고」 뒤 끝맺음이 있어야 약속. 날 없이 이른 시각이면 「올려 · 드릴」 뒤 사이가 깨끗할 때만(「17:40 쯤 올려 여기에 알려 드릴게요」) 그 끝맺음으로 앞으로를 못 박은 것으로 봄(「올려 두고, 결과를 드릴게요」는 아님)
      const tail = rest.slice(a.index + act.length);
      const f = tail.match(FUTURE_LATER);
      if (!f) continue; // 「18:49 에 올려 지금 배포 중이에요」
      const between = tail.slice(0, f.index).replace(/\S*$/u, ''); // 끝맺음이 든 낱말 앞까지
      act = !/고$/u.test(act) && cleanGap(between) && !cutsClause(between) ? `${act} ${f[0]}` : act; // 「반영하고 … 드릴게요」는 앞 일이 지난 일일 수 있어 끝맺음을 안 씀
    }
    if (userSet(m[1], said, now) || notPromise(m[1], gap, act, now)) continue;
    best = s.slice(m.index, m.index + m[0].length + a.index + a[0].length);
  }
  return best;
}

// 일정 목록 줄: 「- 내일 오후: 첫 판」 · 「2. 내일(12-14): 자동 메시지 조건」 · 「- 17:40 쯤: 1~9번 베타」. 앞으로의 시각 · 우리 일일 때만
const ITEM_RE = new RegExp(String.raw`^\s*(?:[-*•◦]|\d{1,2}[.)])?\s*(${WHEN})(\s*(?:쯤|즈음|까지|전|께))?\s*[:：]\s*(\S.*)$`, 'u');
function scheduleIn(body, now) {
  for (const line of body.split('\n')) {
    const m = line.match(ITEM_RE);
    if (!m || RECUR.test(line) || NOT_OURS.test(m[3]) || /리포트|알림|실행/u.test(m[3]) || PAST_END.test(m[3].trim())) continue; // 남의 일정 · 정해진 작업(「- 내일 08:30: 아침 리포트」) · 이미 한 일(「- 오늘 밤: 반영했어요」)
    const d = dateOf(m[1], now);
    const part = (m[1].match(new RegExp(PART, 'u')) || [])[0];
    if (part && !AT_RE.test(m[1]) && (!d.day || dayKey(d.day) === dayKey(d.today)) && now.getHours() >= PART_START[part]) continue; // 그 때 안에 쓴 정리 줄
    const soon = isLater(m[1], now) || (!new RegExp(DAY, 'u').test(m[1]) && m[2] && /\d/u.test(m[1]) && timeState(m[1], now) === 'future');
    if (soon) return `${m[1]}${m[2] || ''}: ${m[3]}`;
  }
  return '';
}

// 끝 예상 말 바로 뒤(25자 안) 또는 바로 앞의 시각. 시 · 때가 있거나 앞날일 때만(「배송 ETA 칸은 오늘 …」의 「오늘」은 안 봄)
const AT_OR_PART = new RegExp(`${AT}|${PART}`, 'u');
const WHEN_END = new RegExp(String.raw`(${WHEN})\s*$`, 'u');
function etaTime(s, w, now) {
  const after = s.slice(w.index + w[0].length, w.index + w[0].length + 25).match(WHEN_RE);
  const before = s.slice(Math.max(0, w.index - 20), w.index).match(WHEN_END);
  for (const t of [after?.[0], before?.[1]]) {
    if (!t || !(AT_OR_PART.test(t) || timeState(t, now) === 'future')) continue;
    if (['past', 'earlier'].includes(timeState(t, now))) continue; // 「끝 예상 20:00 보다 일찍 끝나서」(23:00 에 씀)
    return t;
  }
  return '';
}
// 끝 예상 말 바로 앞이 다른 이름씨면 그것의 끝 · 예정(「계약 끝 예정일」 · 「설치 완료 예상」 · 「배송 ETA」). 문장 처음 · 조사 · 쉼표 뒤 · 우리 일 말 뒤만 봄
const ETA_OURS = /^(?:작업|일|이|이번|전체|모두|다|이것|이거|그|첫|판|\d+판|제)$/u;
function etaOurs(s, w) {
  const p = (s.slice(0, w.index).match(/(\S+)\s*$/u) || [])[1];
  if (!p || /[,.:;!?)\]」』→]$/u.test(p) || /\d/u.test(p)) return true;
  const b = bare(p);
  return !b || (b.length >= 2 && /(?:은|는|이|가|의|도|고|서|요)$/u.test(b)) || ETA_OURS.test(b);
}

// 걸린 말(사용자에게 보일 짧은 조각) 또는 ''. now 는 그 글을 쓴 때(지난 시각 · 목록 줄이 앞으로인지 볼 때 씀)
export function etaOf(text, now = new Date()) {
  const said = userTimes(text, now);
  const body = etaText(text);
  for (const s of sentencesOf(body)) {
    if (RECUR.test(s)) continue;
    const w = s.match(ETA_STRONG) || s.match(ETA_WEAK);
    if (w && !RETRACT.test(s) && !NOT_OURS.test(s) && etaOurs(s, w)) {
      const t = etaTime(s, w, now);
      const weakOk = ETA_STRONG.test(s) || FUTURE_LATER.test(s.slice(w.index));
      if (t && weakOk && !PAST_END.test(s.slice(w.index)) && !userSet(t, said, now)) return cut(`${w[0]} ${t}`);
    }
    const l = s.match(LATEST_RE);
    if (l) {
      const after = s.slice(l.index + l[0].length);
      const a = after.match(ACT_RE);
      const gap = a ? after.slice(0, a.index) : '';
      if (a && a.index <= 60 && !cutsClause(gap) && !NOT_GIVE.test(gap) && !ON_APPROVAL.test(s) && !userSet(l[1], said, now) && !notPromise(l[1], gap, a[0], now)) {
        return cut(s.slice(l.index, l.index + l[0].length + a.index + a[0].length));
      }
    }
    const p = promiseIn(s, said, now);
    if (p) return cut(p);
  }
  const item = scheduleIn(body, now);
  return item ? cut(item) : '';
}
const cut = (s) => { const t = String(s).replace(/\s+/g, ' ').trim(); return t.length > 60 ? `${t.slice(0, 59)}…` : t; };

export const ETA_ERR = (hit) => `앞으로 끝낼 · 낼 시각을 정해 알리는 말 「${hit}」이 있어 올리지 않았어요. 시각을 정하지 말고 병행 · 우선순위로 되는 대로 베타에 올리고 결과를 바로 올려요. 그 줄을 빼거나 「다 되는 대로 바로 올려요」로 바꿔 다시 내 주세요. 이미 한 일의 시각(「22:19 베타 반영」)은 그대로 둬도 되고, 사용자가 「~까지」로 정한 시각이면 그 사용자 말을 > 줄로 같이 옮기면 돼요`;
