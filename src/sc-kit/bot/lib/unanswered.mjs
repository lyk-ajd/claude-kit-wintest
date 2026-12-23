// 답이 안 나간 사용자 글 찾기의 글 규칙(DESIGN 36). 봇 상태는 worker.mjs 가 봄.
//   사용자 글은 답이 있어야 하는 것이 기본이고, 답할 것이 없는 말만 뺌: 고맙다는 말 · 알겠다는 말 · 이모지뿐인 글.
//   「네」 · 「응」 · 「그래」 · 「오케이」 는 빼지 않음: 지난 기록에서 답 글의 물음에 「하라」고 답한 말이 많았음(지휘자가 하고 나서 답함)
const EMOJI = /:[a-z0-9_+'-]+:|[\p{Extended_Pictographic}\p{Emoji_Modifier}\u200d\ufe0f\u20e3]/gu;
const TAIL = '(?:요|용|욤|여|염|습니다|합니다|해|해요|했어|했어요|했습니다|했네|하셨어요|하셨습니다|네|네요|어|어요|아|아요|워|워요|워용|웠어|웠어요)?';
const THANKS = new RegExp(`^(?:(?:정말|진짜|너무|아주|오|와|네|넵|응|웅|어|다들|오늘도)*(?:고마|고맙|감사|수고|고생|굿|굳|최고|ㄱㅅ|땡큐|쌩유|thanks|thankyou|thx|good|nice|잘했|멋지|훌륭)${TAIL}(?:많이|많았어|많으셨어요|많았습니다|드려요|드립니다|ㅎ|ㅋ|ㅠ|ㅜ)*)+$`, 'iu');
const GOT_IT = /^(?:네|넵|응|어|아|오)*(?:알겠|알았)(?:어|어요|습니다|네|네요|음|다)(?:ㅎ|ㅋ)*$/u;
const CLOSING = /^(?:(?:이건|이거|일단|이제|응|네)*(?:완료|끝|처리|됐어|됐다|했어|했음|했습니다|했어요|처리했어|완료했어|완료처리|완료처리하자|완료로하자|처리완료|닫아|닫자|닫아줘|하자|요)+)$/u;
const squash = (s) => String(s || '').replace(EMOJI, '').replace(/[\s.,!~^·ㆍ…"'「」()]+/gu, '');
// shut: 글을 쓰기 전에 이미 닫혀 있고 다시 열지 않는 대화(위험 경고). 거기에 쓴 「완료」 는 더 할 일이 없음
export function noReply(text, { shut = false } = {}) {
  const raw = String(text || '').trim();
  if (!raw) return false; // 글 없이 첨부만: 무엇을 하라는 뜻
  const s = squash(raw);
  if (!s) return true; // 이모지 · 부호뿐(「?」 는 남아 여기에 안 걸림)
  if (s.length > 30) return false;
  return THANKS.test(s) || GOT_IT.test(s) || (shut && CLOSING.test(s));
}
