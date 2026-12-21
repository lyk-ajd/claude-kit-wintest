// 받아 둔 질문 · 결과 쌓기(DESIGN 32).
//   다른 탭이 낸 질문 · 결과는 같은 대화에 쌓아 두고 하나씩 지휘자에게 알린다. 같은 탭이 같은 글을 고쳐 다시 낸 것만 앞 글을 닫는다.
//   고쳐 낸 글인가: 결론 줄(첫 줄)이 같고(띄어쓰기 · 문장 부호 · 굵게 표시는 빼고 견줌) 본문 닮음이 0.5 이상이거나, 사용자에게 보이는 본문의 두 글자 묶음 닮음이 0.8 이상.
//   기록(두 주 동안의 봇 기록, 새 글로 닫힌 받아 둔 글 126건): 결론 줄이 같은 것은 모두 고쳐 낸 글이었고(본문 닮음 0.57 ~ 1.0),
//   결론 줄이 다른 것 가운데 닮음 0.8 이상은 본문 그대로 결론 줄만 바꾼 1건뿐. 다른 일의 결과(「화면 쉬운 고침」 → 「업무 4단계」 0.34 등)는 0.6 아래.
import { conclusion } from './text.mjs';
import { splitDetail } from './voice.mjs';

export const DRAFT_LIKE = 0.8;
// 결론 줄이 같아도 본문이 이만큼은 닮아야 고쳐 낸 글(작업 끝 검토: 「어느 쪽으로 할까요?」 · 「베타에 올렸어요」처럼 틀이 같은 첫 줄로 낸 다른 일의 글이 닫히지 않게).
//   기록에서 결론 줄이 같았던 고쳐 낸 글의 본문 닮음은 0.57 ~ 1.0
export const TITLE_LIKE = 0.5;
const norm = (s) => String(s || '').normalize('NFC').replace(/[\s*_`~.,!?:;·…()[\]{}「」『』"'“”‘’<>\\/-]/g, '').toLowerCase();
export const draftTitle = (body) => norm(conclusion(splitDetail(body).main).line);
function grams(s) {
  const t = String(s || '').replace(/\s+/g, '');
  const m = new Map();
  for (let i = 0; i < t.length - 1; i++) {
    const g = t.slice(i, i + 2);
    m.set(g, (m.get(g) || 0) + 1);
  }
  return m;
}
// 보이는 본문(「## 자세한 내용」 위)의 두 글자 묶음 닮음(다이스 계수, 0 ~ 1)
export function draftLike(a, b) {
  const A = grams(splitDetail(a).main);
  const B = grams(splitDetail(b).main);
  let n = 0;
  let t = 0;
  for (const v of A.values()) t += v;
  for (const v of B.values()) t += v;
  for (const [g, v] of A) n += Math.min(v, B.get(g) || 0);
  return t ? (2 * n) / t : 0;
}
// 낸 쪽: 탭, 탭이 없으면 대화 번호. 둘 다 없으면 누구인지 몰라 고쳐 낸 글로 보지 않음
const sid = (x) => (/^[\w-]{8,100}$/.test(x?.session || '') ? x.session : '');
export const senderOf = (x) => (/^term_[0-9A-Za-z-]{6,80}$/.test(x?.tab || '') ? x.tab : sid(x) ? `sid:${sid(x)}` : '');
// a · b: 받아 둔 글({ tab, session, body }). 같은 쪽이 낸 글이고 결론 줄이 같거나 본문이 거의 같으면 고쳐 낸 글
export function sameDraft(a, b) {
  const w = senderOf(a);
  if (!w || w !== senderOf(b)) return false;
  const t = draftTitle(a?.body);
  const like = draftLike(a?.body, b?.body);
  if (t && t === draftTitle(b?.body)) return like >= TITLE_LIKE;
  return like >= DRAFT_LIKE;
}
