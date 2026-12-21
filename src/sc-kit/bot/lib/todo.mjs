// 할 일 · 직접 하실 일은 받는 그대로 따라 할 수 있게(사용자는 슬랙만 보고 따라 함, 명령도 슬랙에. 우리가 할 수 있는 일은 우리가 함).
//   - 어디서(맥 앞 · 폰 · 어느 앱 · 어느 화면) · 누를 단추 이름(「」) 또는 붙여 넣을 명령(코드 칸) · 다 하면 누를 것(「했어요」 단추는 봇이 붙임)
//   - 「제가 대신 못 하는 까닭」 한 줄: 비밀번호 · 2단계 인증 · 폰 승인 · 비밀값 붙여 넣기 · 맥 앞 실물 · 결제 · 본인 확인 같은 사용자만 하는 까닭.
//     브라우저 클릭 · 설정 화면은 지휘자가 브라우저로 직접 하므로 그 까닭만이면 돌려보냄(전역 규칙 「웹 화면 설정 · 버튼 같은 클릭 작업도 브라우저로 직접」)
//   - 「나중에 드릴게요」 · 「지휘자에게 물어보세요」 · 「지휘자 탭에 준비해 둔 한 줄」 꼴이면 돌려보냄(할 일 글이 명령 대신 이 말을 쓴 일이 있었음)
//   할 일 글의 코드 칸(```)은 「할 일의 실행 명령」 칸이다: 말투 · 꼴 검사(백틱 · 경로 · 명령줄 막기)에서 이 칸만 빼고,
//   비밀값 · 손님 개인정보 거르기는 그대로 하며, 봇이 그 내용만 든 글을 바로 아래에 따로 올려 폰에서 길게 눌러 복사할 수 있게 한다.
import { splitDetail } from './voice.mjs';
import { findSecret, findPii } from './text.mjs';
import { stepsGap } from './steps.mjs';

export const MAX_COPY = 3; // 할 일 한 글의 명령 칸 수
export const MAX_COPY_CHARS = 600;
export const MAX_COPY_LINES = 10;

// 글 안 코드 칸(```) 내용들(여는 줄의 언어 이름은 뺌, 「```한 줄```」 꼴도 셈). 닫히지 않은 칸이 있으면 open: true
export function fencesOf(text) {
  const cmds = [];
  let cur = null;
  for (const l of String(text || '').replace(/\r\n/g, '\n').split('\n')) {
    const m = l.match(/^\s*```(.*)$/u);
    if (m) {
      if (cur !== null) { cmds.push(cur.join('\n')); cur = null; continue; }
      const one = m[1].match(/^(.*?)```\s*$/u);
      if (one) { cmds.push(one[1]); continue; }
      cur = [];
      continue;
    }
    if (cur !== null) cur.push(l);
  }
  return { cmds, open: cur !== null };
}
// 사용자에게 보이는 부분의 명령 칸(지휘자 탭 글은 「## 자세한 내용」도 보이니 전부)
export const visibleOf = (text, cond = false) => (cond ? String(text || '') : splitDetail(String(text || '')).main);
export const copyCmdsOf = (text, cond = false) => fencesOf(visibleOf(text, cond)).cmds.map((c) => c.replace(/^\n+|\s+$/gu, ''));
// 코드 칸을 뺀 말 부분(꾸밈 글자도 뺌): 말 검사는 이것만 봄(명령 속 글자에 걸리지 않게)
export function proseOf(text) {
  const out = [];
  let inCode = false;
  for (const l of String(text || '').replace(/\r\n/g, '\n').split('\n')) {
    const m = l.match(/^\s*```(.*)$/u);
    if (m) { if (inCode) inCode = false; else if (!/```\s*$/u.test(m[1])) inCode = true; continue; }
    if (!inCode) out.push(l);
  }
  return out.join('\n').replace(/[*_`]/g, '');
}

// 명령 칸 하나의 꼴. 문제면 까닭, 맞으면 ''
const HIDDEN = /[\u0000-\u0008\u000b-\u001f\u007f\u00a0\u200b-\u200f\u2028-\u202e\u2060-\u2069\u3000\ufeff]/u;
export function copyProblem(c) {
  const s = String(c ?? '');
  if (!s.trim()) return '빈 명령 칸';
  if (s.length > MAX_COPY_CHARS) return `명령 칸이 ${MAX_COPY_CHARS}자를 넘음(${s.length}자). 긴 것은 파일로 두고 그 파일을 돌리는 한 줄로`;
  if (s.split('\n').length > MAX_COPY_LINES) return `명령 칸이 ${MAX_COPY_LINES}줄을 넘음`;
  // 「! 명령」 은 클로드 탭 안에서만 되는 꼴(슬랙에서 보고 터미널에 붙이면 안 됨)
  if (/^\s*!/mu.test(s)) return '명령이 「!」 로 시작함: 클로드 탭 안에서만 되는 꼴이에요. 맥 「터미널」 앱에 그대로 붙여 넣을 꼴로 써 주세요';
  if (HIDDEN.test(s)) return '명령 칸에 보이지 않는 글자(서식 문자 · 특수 빈칸)가 있음. 보이는 그대로 붙여 넣어지게 지워 주세요';
  const sec = findSecret(s);
  if (sec) return `명령 칸에 비밀값 꼴 「${sec}」이 있음. 비밀값은 글에 넣지 말고 사용자가 금고 · 복사로 넣게`;
  const pii = findPii(s);
  if (pii) return `명령 칸에 개인정보 꼴(${pii})이 있음`;
  return '';
}

// 사용자를 다른 곳으로 보내는 말(어느 글이든): 지휘자에게 묻기 · 지휘자 탭에서 찾기 · 준비해 둔 한 줄 · 「이 탭에」(슬랙에서는 가리킬 탭이 없음)
const SEND_AWAY = /지휘자(?:에게|한테|께)\s*(?:물어|여쭤|달라고|받아)|(?:지휘자|Orca|오르카)\s*탭(?:에|에서|을)[^.\n]{0,30}?(?:보세요|보시면|찾아|찾으|붙여\s*넣어\s*주세요|준비해\s*둔|둔\s*한\s*줄)|준비해\s*둔\s*(?:한\s*줄|명령|글)|(?:지휘자|Orca|오르카)\s*탭을\s*찾|(?<![가-힣])이\s?탭(?:에서|에|을|으로)(?=\s|$)/u;
// 미루는 말(할 일 글): 순서 · 명령을 나중에 줌
const LATER = /(?:명령|한\s*줄|순서|방법|자세한\s*안내|안내)[은는을를]?\s*(?:나중에|따로|다음에|이따)\s*(?:드릴|드려|알려|보내)|나중에\s*(?:드릴게요|드려요|알려\s*드릴게요|보내\s*드릴게요)/u;
export function sendAwayOf(text, { cond = false } = {}) {
  const m = proseOf(visibleOf(text, cond)).match(SEND_AWAY);
  return m ? m[0].trim() : '';
}

// 「제가 대신 못 하는 까닭」 줄과 그 까닭이 사용자만 하는 일인지
const CANT_LINE = /(?:대신|제가|저희가|지휘자가)[^.\n]{0,12}?(?:못\s*[가-힣]|수\s*없|하지\s*못)/u;
const USER_ONLY = /비밀\s*번호|비번|패스워드|2\s*단계|이중\s*인증|인증\s*(?:번호|앱|코드|문자)|OTP|보안\s*키|패스키|지문|얼굴\s*인식|Touch\s*ID|Face\s*ID|휴대폰|핸드폰|(?<![가-힣])폰(?!트)|본인\s*(?:확인|인증|명의)|비밀값|토큰|열쇠\s*값|키\s*값|시크릿|API\s*키|키를?\s*(?:새로\s*)?(?:만들|발급)|발급|붙여\s*넣|맥\s*앞|실물|기기|USB|결제|카드|돈|서명|결재|전화|직접\s*만나|잠겨|잠금|보안\s*규칙|계정\s*주인|관리자\s*권한|사용자\s*(?:계정|권한|만)|로그인|남에게\s*(?:가는|보내는|나가는)\s*슬랙/iu;
const BROWSER_ONLY = /브라우저|클릭|단추|버튼|설정\s*화면|웹\s*화면|화면에서|페이지에서|사이트에서|누르기/u;
export function cantOf(text, { cond = false } = {}) {
  const line = proseOf(visibleOf(text, cond)).split('\n').find((l) => CANT_LINE.test(l));
  if (!line) return { line: '', ok: false, browser: false };
  const why = line.slice(line.search(CANT_LINE));
  return { line: line.trim(), ok: USER_ONLY.test(line), browser: BROWSER_ONLY.test(why) && !USER_ONLY.test(line) };
}

// 「사용자만: <까닭>」 줄: 우리가 할 수 있는 일을 사용자 할 일로 올린 것이
//   하루 세 번(gh 기기 코드 넣기 · 토큰 만들기 · 운영 SQL 붙여 넣기와 Run). 사용자 할 일 꼴 글(할 일 알림 · 사용자 몫 질문 ·
//   다시 쓴 질문)은 「## 자세한 내용」 아래 이 줄이 있어야 올림. 까닭은 아래 일곱 가지 중 하나. 이 줄은 봇만 보고 슬랙에는 빼고 올림
export const USER_ONLY_KINDS = [
  ['비밀번호 · 2FA 입력', /비밀\s*번호|비번|패스워드|password|암호\s*입력|2\s*FA|2\s*단계|이중\s*인증|OTP|일회용\s*(?:번호|코드)|인증\s*(?:번호|문자|앱)/iu],
  ['폰 승인', /(?:(?<![가-힣])폰(?!트)|휴대폰|핸드폰|모바일)[^\n]{0,12}?(?:승인|허용|Approve)|푸시\s*승인/iu],
  ['금고 단추', /금고|1\s*Password|키체인|Keychain|Vault/iu],
  ['공유 범위', /공유\s*범위|공개\s*범위|공유\s*대상|공개\s*여부|누구(?:에게|까지)\s*(?:공유|보일|공개)/u],
  ['돈', /(?<![가-힣])돈|결제|요금|구매|송금|청구|비용|유료/u],
  ['실물 기기', /실물|보안\s*키|USB|유비키|YubiKey|하드웨어\s*키|기기를?\s*(?:꽂|연결|들고|가져)/iu],
  // 남에게 가는 슬랙 메시지는 사용자가 직접 보냄. 「보낼 것: 누구에게 · 무엇 · 링크」 할 일에만
  ['남에게 가는 슬랙 메시지', /남에게\s*(?:가는|보내는|나가는)\s*슬랙/u],
  ['맥 앞 기기 조작', /맥\s*앞\s*기기|기기\s*조작|지문|Touch\s*ID|Face\s*ID|얼굴\s*인식|맥\s*(?:잠금|로그인\s*암호)|시스템\s*(?:설정\s*)?(?:암호|허용\s*창)|물리\s*(?:단추|버튼)/iu],
];
const UO_LINE = /^[ \t]*(?:[-*][ \t]+)?(?:\*\*)?사용자만(?:\*\*)?[ \t]*[:：][ \t]*(.*)$/u;
// 까닭에 이런 말이 있으면 우리가 하는 일(전역 규칙: 운영 SQL 붙여 넣기 · 토큰 범위 바꾸기 · 기기 코드 넣기는 브라우저로 직접)
const WE_DO = /SQL|쿼리|(?<![A-Za-z])Run(?![A-Za-z])|기기\s*코드|device\s*code|토큰\s*(?:의\s*)?(?:범위|권한)/iu;
const SLACK_WHY = /남에게\s*(?:가는|보내는|나가는)\s*슬랙/u;
const SEND_TODO = /^\s*(?:[-•]\s*)?보낼\s*것\s*[:：](.*)$/mu;
const SLACK_PLACE_W = /(?<![A-Za-z])DM(?![A-Za-z])|디엠|채널|스레드|슬랙|slack/iu;
const MAIL_W = /메일|문자|카톡|카카오/u;
// 「보낼 것:」 할 일이 정말 슬랙으로 가는 글인가: 굵은 글씨를 뗀 줄에서 찾고, 까닭 줄 말고 다른 줄에 슬랙 자리가 있고, 「보낼 것」 줄에 메일 · 문자가 없음.
//   메일은 우리가 승인 카드로 보낼 일이라 슬랙 까닭으로 사용자에게 넘기지 않음(작업 끝 검토 둘째 바퀴)
export function slackSendTodo(text) {
  const prose = proseOf(String(text || ''));
  const m = prose.match(SEND_TODO);
  if (!m) return false;
  return SLACK_PLACE_W.test(prose.split('\n').filter((l) => !SLACK_WHY.test(l)).join('\n')) && !MAIL_W.test(m[1]);
}
const SLACK_ONLY_FOR = '「남에게 가는 슬랙 메시지」 까닭은 「보낼 것: 누구에게 · 무엇 · 링크」 할 일(문안 페이지와 받는 곳(DM · 채널 · 스레드)을 만든 뒤 한 번)에만 써요. 질문 · 메일에는 안 써요';
export const USER_ONLY_BACK = '단계마다 우리가 못 하는 까닭을 대고, 못 대는 단계는 직접 하세요(예면 끝까지 해요 한 줄로 묻기)';
const UO_LIST = USER_ONLY_KINDS.map(([k]) => k).join(', ');
export function userOnlyOf(text) {
  const l = String(text || '').split('\n').find((x) => UO_LINE.test(x));
  if (!l) return { line: '', why: '', kind: '' };
  const why = l.match(UO_LINE)[1].trim();
  const k = USER_ONLY_KINDS.find(([, re]) => re.test(why));
  return { line: l.trim(), why, kind: k && !WE_DO.test(why) ? k[0] : '' };
}
// 사용자에게 무엇을 해 달라는 질문인가(예 · 아니오나 고르기로 정하는 질문은 아님): 「했어요」 같은 단추가 있거나, 머리 줄이 해 달라는 말.
//   본문은 안 봄(「예면 제가 해요」 질문도 본문에 단계를 풀어 써서, 고르기 질문 셋이 잘못 걸렸음). 슬랙 단추 · 승인 카드를 누르라는 말은 뺌
const ASK_DO = /(?:붙여\s*넣|실행해|입력해|넣어|더해|만들어|초대해|열어|설치해|로그인해|바꿔|켜|등록해|연결해|추가해|받아|보내|눌러|복사해|옮겨)\s*주(?:세요|시면|셔야)|하셔야|맥\s*앞에\s*오시면|(?<![0-9])[0-9]\s*단계\s*[:：]|단계가\s*있/u;
const DONE_BTN = /^(?:다\s*)?(?:했어요|했습니다|끝냈어요|마쳤어요)$/u;
// 「넣었어요」 · 「눌렀어요」 처럼 지난 일로 끝나는 단추(말끝 앞 글자 받침이 ㅆ)
export const pastBtn = (b) => { const s = String(b).trim().replace(/[.!?]+$/u, ''); const m = s.match(/([가-힣])(?:어요|습니다)$/u); return DONE_BTN.test(s) || (!!m && (m[1].charCodeAt(0) - 0xac00) % 28 === 20); };
export function asksUserToDo(text, { buttons = [] } = {}) {
  if (buttons.some(pastBtn)) return true;
  // 고를 안이 따로 있는데 지난 일 꼴 단추가 없으면 정하는 질문(「어느 쪽으로 할지 아래 단추를 눌러 주세요」, 둘째 검토)
  if (buttons.some((b) => !['예', '아니오', '아니요'].includes(String(b).trim()))) return false;
  const btn = new Set(['예', '아니오', '아니요', '했어요', '막혔어요', ...buttons.map((b) => String(b).trim())]);
  const head = proseOf(String(text || '')).split('\n').find((l) => l.trim() && !UO_LINE.test(l)) || '';
  const p = head
    .replace(/「([^」\n]{1,40})」\s*(?:만|을|를|이나|도)?\s*(?:눌러|누르)[가-힣]*(?:\s*주[가-힣]*)?/gu, (m, l) => (btn.has(l.trim()) ? '' : m))
    .replace(/승인\s*(?:카드|단추|버튼)[^.\n]{0,20}?(?:눌러|누르)[가-힣]*(?:\s*주[가-힣]*)?/gu, '')
    .replace(/(?:(?:아래|위|밑)\s*)?(?:단추|버튼)(?:\s*중\s*하나)?(?:를|을)?\s*(?:눌러|누르)[가-힣]*(?:\s*주[가-힣]*)?/gu, '')
    .replace(/(?<![가-힣])(?:예|아니오|아니요)(?:를|을)?\s*(?:눌러|누르)[가-힣]*(?:\s*주[가-힣]*)?/gu, '');
  return ASK_DO.test(p);
}
// 고칠 점 한 줄(없으면 ''). 할 일은 늘, 질문은 사용자에게 무엇을 해 달라는 꼴일 때만
export function userOnlyGap(text, { kind = '할 일', buttons = [] } = {}) {
  if (kind !== '할 일' && !asksUserToDo(text, { buttons })) return '';
  const u = userOnlyOf(text);
  if (!u.line) return `사용자 할 일 꼴 글에는 「## 자세한 내용」 아래 「사용자만: <까닭>」 줄이 있어야 해요(까닭은 ${UO_LIST} 중 하나, 슬랙에는 안 보임). ${USER_ONLY_BACK}`;
  if (!u.kind) return `「${u.line.slice(0, 60)}」: 사용자만 할 수 있는 까닭이 아니에요(${UO_LIST} 중 하나만). ${USER_ONLY_BACK}`;
  if (u.kind === '남에게 가는 슬랙 메시지' && (kind !== '할 일' || !slackSendTodo(text))) return `「${u.line.slice(0, 60)}」: ${SLACK_ONLY_FOR}. ${USER_ONLY_BACK}`;
  return '';
}
export const hasUserOnly = (text) => String(text || '').split('\n').some((l) => UO_LINE.test(l));
// 슬랙에 올릴 글에서 「사용자만:」 줄을 빼고, 그래서 빈 「## 자세한 내용」 머리만 남으면 그것도 뺌
export function stripUserOnly(text) {
  const s = String(text || '').split('\n').filter((l) => !UO_LINE.test(l)).join('\n');
  return s.replace(/(?:\n+|^)#{1,6}[ \t]*자세한[ \t]*내용[ \t]*\s*$/u, '');
}

// 할 일 글 꼴 검사. 돌려주는 것: 고칠 점 목록(없으면 빈 목록)
const WHERE = /맥|Mac|폰|핸드폰|아이폰|브라우저|크롬|사파리|터미널|앱|화면|탭|슬랙|사이트|페이지|설정|창|메일|카카오|문자|전화|노트북|컴퓨터|PC|GitHub|구글|네이버|금고/u;
const NAMED = /「[^」\n]{1,60}」|『[^』\n]{1,60}』|"[^"\n]{1,60}"|“[^”\n]{1,60}”/u;
const CMD_TALK = /터미널|명령(?:을|어를?)?\s*(?:붙여|넣|입력|치|돌려)|아래\s*(?:한\s*)?줄을?|이\s*한\s*줄을?|붙여\s*넣을\s*(?:글|줄|것|명령)/u;
const DONE_TALK = /했어요|끝나면|다\s*하시면|마치시면|하신\s*뒤|하시고/u;
export const TODO_SHAPE = [
  '**<무엇을 해 주셔야 하는지 한 문장>**',
  '',
  '- 제가 대신 못 하는 이유: <비밀번호 · 2FA 입력, 폰 승인, 금고 단추, 공유 범위, 돈, 실물 기기, 맥 앞 기기 조작 중 무엇인지 쉬운 말로>',
  '',
  '전체 그림: <첫 단계 이름> → <둘째 단계 이름> → 「했어요」. 다 하면 <무엇이 되는지>',
  '',
  '1. <어디서(맥 앞 · 폰 · 어느 앱 · 어느 화면)> 「<누를 단추 이름>」을 눌러요.',
  '   - 왜: <안 하면 어떻게 되는지 한 마디>',
  '2. 맥 「터미널」 앱에 아래 한 줄을 붙여 넣고 엔터를 눌러요.',
  '',
  '```',
  '<붙여 넣을 명령 그대로>',
  '```',
  '',
  '3. 다 하시면 아래 「했어요」를 눌러 주세요.',
  '',
  '## 자세한 내용',
  '사용자만: <비밀번호 · 2FA 입력, 폰 승인, 금고 단추, 공유 범위, 돈, 실물 기기, 맥 앞 기기 조작 중 하나(봇만 봄, 슬랙에는 안 보임)>',
].join('\n');
// stepsOk: 쓰는 쪽이 --steps-ok 로 할 일 안내 꼴(전체 그림 → 한 단계씩, steps.mjs) 검사를 넘김
export function todoGaps(text, { cond = false, buttons = true, userOnlyOk = false, stepsOk = false } = {}) {
  const vis = visibleOf(text, cond);
  const prose = proseOf(vis);
  const { cmds, open } = fencesOf(vis);
  const out = [];
  const away = prose.match(SEND_AWAY);
  if (away) out.push(`「${away[0].trim()}」: 다른 곳에서 찾게 하는 말이에요. 할 일 글 안에 순서와 붙여 넣을 명령을 다 넣어 주세요(사용자는 슬랙만 보고 해요)`);
  const later = prose.match(LATER);
  if (later) out.push(`「${later[0].trim()}」: 나중에 드리는 꼴이에요. 지금 따라 할 수 있는 순서를 다 넣고, 아직 줄 수 없으면 할 일로 올리지 말고 준비된 뒤에 올려 주세요`);
  if (open) out.push('닫히지 않은 코드 칸(```)이 있어요');
  if (cmds.length > MAX_COPY) out.push(`명령 칸은 ${MAX_COPY}개까지예요(${cmds.length}개). 여러 줄이면 한 칸에 이어 쓰거나 할 일을 나눠 주세요`);
  for (const c of cmds) {
    const p = copyProblem(c);
    if (p) out.push(p);
  }
  if (!cmds.length && CMD_TALK.test(prose)) out.push('붙여 넣을 명령 · 글을 말하는데 코드 칸이 없어요. 그 순서 바로 아래에 코드 칸(```)으로 넣어 주세요. 슬랙에 길게 눌러 복사할 글로 따로 한 번 더 올라가요');
  if (!WHERE.test(prose)) out.push('어디서 하는지가 없어요(맥 앞 · 폰 · 어느 앱 · 어느 화면)');
  if (!cmds.length && !NAMED.test(prose.replace(/「했어요」/gu, ''))) out.push('무엇을 누르거나 넣는지가 없어요(단추 · 메뉴 이름은 「」로, 붙여 넣을 것은 코드 칸으로)');
  if (buttons === false && !DONE_TALK.test(prose)) out.push('단추를 끈 할 일이에요. 다 하신 뒤 무엇을 하시면 되는지(이 스레드에 「했어요」) 써 주세요');
  const cant = cantOf(text, { cond });
  if (!cant.line) out.push(`「제가 대신 못 하는 이유: …」 한 줄이 없어요. 사용자만 할 수 있는 이유(${UO_LIST})를 쓰고, 그런 이유가 없으면 지휘자가 직접 해요`);
  else if (cant.browser) out.push(`「${cant.line.slice(0, 60)}」: 브라우저 · 화면 클릭으로 되는 일이에요. 그런 일은 지휘자가 브라우저로 직접 하고, 사용자만 할 수 있는 까닭이 있을 때만 할 일로 올려요`);
  else if (!cant.ok) out.push(`「${cant.line.slice(0, 60)}」: 사용자만 할 수 있는 까닭으로 안 읽혀요(${UO_LIST} 같은 말로)`);
  else if (SLACK_WHY.test(cant.line) && !slackSendTodo(vis)) out.push(`「${cant.line.slice(0, 60)}」: ${SLACK_ONLY_FOR}`);
  const uo = userOnlyOk ? '' : userOnlyGap(text, { kind: '할 일' });
  if (uo) out.push(uo);
  // 전체 그림 → 한 단계씩. 「했어요」 단추가 붙으면 끝나면 남길 말은 단추가 대신
  const st = stepsOk ? '' : stepsGap(text, { cond, kind: '할 일', doneButton: buttons !== false, noButton: buttons === false });
  if (st) out.push(st);
  return out;
}
