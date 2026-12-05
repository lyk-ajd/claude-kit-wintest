// 「어디까지 했어?」 같은 물음에 기록으로만 답하기(2단계).
// - statusAsk: 사용자 글이 진행을 묻는 짧은 물음인지(시키는 말 · 첨부 · 링크가 있으면 아님, 애매하면 아님 = 세션에 그대로 감)
// - goalRow: 지휘자 목표 장부(docs/goals.md 2절 표)에서 그 세션 · 스레드의 줄(다음 · 상태 · 끝 기준)
// - ago: 「3분 전」
// 여기 함수는 Claude 를 부르지 않고 탭에 아무것도 넣지 않는다(쉬는 세션을 깨우지 않음).
import { readFileSync, statSync } from 'node:fs';
import { cleanTitle } from './orca.mjs';

// 진행을 묻는 말. 센 꼴은 물음표 없이도, 약한 꼴은 물음표가 있을 때만(「다 했어」는 사용자가 한 일을 알리는 답일 수 있음).
const STRONG = /어디\s*까지\s*(했|됐|되었|왔|갔|진행|하고|가고|가\s*있)|진행\s*(상황|상태|률|도|정도)|진척|(지금|현재)\s*(상태|상황)|(뭐|무엇을?|무얼)\s*하고\s*있|어떻게\s*(돼|되|됐)\s*(가|고|어|나|는)|얼마나\s*(했|됐|진행|남)|^(status|progress)\s*\??$/i;
const WEAK = /(다|거의|좀|어느\s*정도)\s*(했|됐|되었|끝났)|(상태|상황)\s*(는|은)?\s*[?？]*$|언제\s*(끝|돼|되|나와)/;
// 시키는 말 · 멈추라는 말이 섞이면 물음이 아니라 일이다(세션에 그대로 보냄, 2단계 첫 검토: 「어디까지 했어? 일단 중단해」)
const ORDER = /해\s*줘|해\s*주세요|해\s*주라|해\s*라|하자|하세요|해\s*봐|고쳐|만들|바꿔|추가|올려|보내|멈춰|멈추|그만|취소|말고|대신|부탁|지워|빼\s*줘|넣어|지\s*마|마세요|말아|중단|중지|정지|기다려|안\s*돼|안\s*된|보류|되돌|롤백|배포|커밋|머지|푸시|\b(stop|wait|hold|cancel|push|merge|deploy|commit)\b/i;
// 물음 꼴 뒤에 붙어도 되는 말(빈칸 · 문장 부호를 뺀 꼴): 어미 · 「알려 줘」 따위만. 다른 말이 붙으면(「지금 상태로 커밋」) 일로 본다.
const TAIL = /^(?:어때요?|어떄|알려(?:줘요?|주세요|줄래요?)|말해(?:줘요?|주세요)|보여줘|궁금해?요?|있(?:어요?|니|나요?|냐|는지|는거야|음)|[했됐았](?:어요?|니|나요?|냐|는지|음)|되었(?:어요?|나요?)|나왔어|는(?:지|거|거야|거예요|건지|건가요?)|어요|나요|니까|가(?:요|는지)?|[은는이가을를도요어야니나냐지죠음ㅋㅎ])*[?？!.~…]*$/;
// 물음 꼴 앞에는 짧은 이름 · 군말만(「로그인 버그 어디까지 했어?」). 이어 주는 꼴(「멈추고」 · 「끝나면」)이나 문장 부호가 있으면 일로 본다.
const FILLER = /^(그래서|근데|그런데|그럼|그러면|혹시|지금|현재|일단|아까|오늘|그거|이거|저거)$/;
const LINKING = /(고|면|서|며|는데|지만|도록|게|해|해요|줘|마|라)$/;
function prefixOk(p) {
  if (/[.?!？。,，;:]/.test(p)) return false;
  const w = p.trim().split(/\s+/).filter(Boolean);
  return w.length <= 3 && w.every((x) => FILLER.test(x) || !LINKING.test(x));
}
export function statusAsk(text, { files = [], urls = [], open = false } = {}) {
  const s = String(text || '').trim();
  if (!s || s.length > 40 || /\n/.test(s) || (files || []).length || (urls || []).length || ORDER.test(s)) return false;
  const q = /[?？]\s*$/.test(s);
  // 세션이 물은 것이 아직 답을 기다리면(질문 열림) 물음표가 있을 때만: 「얼마나 남았는지 모르겠어」 같은 답을 가로채지 않게
  if (open && !q) return false;
  const m = s.match(STRONG) || (q ? s.match(WEAK) : null);
  if (!m) return false;
  return prefixOk(s.slice(0, m.index)) && TAIL.test(s.slice(m.index + m[0].length).replace(/\s+/g, ''));
}

export function ago(ms, at = Date.now()) {
  if (!ms) return '';
  const m = Math.floor((at - ms) / 60000);
  if (m < 1) return '방금';
  if (m < 60) return `${m}분 전`;
  if (m < 1440) return `${Math.floor(m / 60)}시간 전`;
  return `${Math.floor(m / 1440)}일 전`;
}

const cells = (line) => line.trim().replace(/^\|/, '').replace(/\|$/, '').split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, '|'));
const cut = (s, n) => (s.length > n ? s.slice(0, n - 1) + '…' : s);
// 장부 「다음」 칸은 날짜순으로 → 를 이어 붙여 쓰는 칸이라(지금 할 일이 끝 쪽) 「다음:」 · 「남은 것:」 뒤를, 없으면 끝 쪽을 보인다
function nextOf(s, n) {
  const k = Math.max(s.lastIndexOf('다음:'), s.lastIndexOf('남은 것:'), s.lastIndexOf('남은것:'));
  const x = (k > 0 ? s.slice(k) : s).trim();
  return x.length > n ? '…' + x.slice(x.length - n + 1) : x;
}
// 장부 줄 찾기: 세션 칸에 스레드 번호가 있거나(지휘자가 슬랙 일을 장부에 적을 때 「슬랙 <ts>」), 세션 칸이 그 탭 이름으로 시작.
//   「Terminal 1」 같은 이름 없는 탭 · 너무 짧은 이름으로는 찾지 않는다. 못 찾거나 파일이 없으면 null.
export function goalRow(file, { title = '', ts = '' } = {}) {
  if (!file) return null;
  let text;
  try {
    if (statSync(file).size > 4 * 1024 * 1024) return null;
    text = readFileSync(file, 'utf8');
  } catch {
    return null;
  }
  const t = cleanTitle(String(title || '').normalize('NFC')); // 탭 제목 앞 상태 표시(◐ · ✳)는 떼고 장부 줄을 찾음
  const byTitle = t.length >= 4 && !/^Terminal \d+$/i.test(t);
  let head = null;
  for (const line of text.split('\n')) {
    if (!line.trim().startsWith('|')) { head = null; continue; }
    const c = cells(line);
    if (c.every((x) => /^:?-{2,}:?$/.test(x) || !x)) continue;
    if (!head) {
      if (c.includes('세션') && c.includes('다음')) head = c;
      continue;
    }
    const who = (c[head.indexOf('세션')] || '').normalize('NFC');
    if ((ts && who.includes(ts)) || (byTitle && who.startsWith(t))) {
      const raw = (k) => (c[head.findIndex((h) => h.startsWith(k))] || '').replace(/<br\s*\/?>/gi, ' ');
      const at = (k) => cut(raw(k), 220);
      return { who: cut(who, 80), next: nextOf(raw('다음'), 220), state: at('상태'), end: at('끝 기준') };
    }
  }
  return null;
}
