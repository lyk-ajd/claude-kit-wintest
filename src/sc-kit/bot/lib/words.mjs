// 슬랙에 올리는 글의 지은 말 · AI 말투 이름 검사(DESIGN 31).
//   사용자가 금지한 「셈」 같은 지은 말이 슬랙 답에 다시 나왔다. 화면 파일만 보던 adm 검사기의 낱말 규칙을
//   sc 가 올리기 전에도 씀. 낱말표는 adm 스킬 것을 그때그때 읽기만 함(사본을 두지 않음: 표에 낱말이 늘면 여기도 바로 잡음).
//   adm 낱말표(knowledge/words.md)의 검사 단계가 scripts/rules.json 이라 그 파일의 words 를 읽고, 낱말 맞추기는 adm 검사기(check.py Words.scan)와 같게:
//   한글 덩어리 하나가 「낱말 + 조사」 통째일 때만(「열어」 · 「늘어」 · 「셈법」은 안 걸림), 앞 · 뒤 낱말 예외(「할 셈」 · 「세 가지」 · 「늘 수」), 둘레 글 예외.
//   번역투(translationese)는 보지 않음(지휘자 지시: 지은 말 · AI 말투 이름만)
import { readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

export const WORDS_FILE = () => process.env.SC_WORDS_FILE || join(homedir(), '.claude', 'skills', 'adm', 'scripts', 'rules.json');

// check.py 와 같은 값
export const NUM_WORDS = new Set(['한', '두', '세', '네', '다섯', '여섯', '일곱', '여덟', '아홉', '열', '스무', '몇', '여러', '이런', '그런', '저런', '모든', '각', '갖은', '온갖', '이', '그', '저', '다른', '두세', '서너', '너덧', '대여섯', '수십', '수백', '몇몇', '어느', '어떤', '첫', '마지막', '새', '헌']);
// skip_prev "count": 한국어로 수를 세는 말 뒤만 건너뜀. num 의 「첫 · 새 · 이 · 그 · 다른 · 마지막」은 「판」을 버전 뜻으로 쓸 때
//   가장 많이 붙는 말이라(「첫 판을 냈어요 · 새 판으로 · 이 판에서」) 빼고, 「한 판 · 두 판」 같은 횟수만 둠. 숫자 뒤(「10판 · 9 판」) · 「30여 판」 ·
//   영문 바로 뒤(「PC판」)도 건너뛰지 않음: 우리 업무 글에서 숫자 + 판은 거의 다 버전 뜻(경기 횟수는 「」로 감싸면 통과).
//   목록은 adm check.py COUNT_WORDS 와 같게(사본이 아니라 같은 값을 적어 둠, check.py 는 읽기만). 낱말표가 아직 num 이면 num 그대로
export const COUNT_WORDS = new Set(['한', '두', '세', '네', '다섯', '여섯', '일곱', '여덟', '아홉', '열', '스무', '몇', '여러', '두세', '서너', '너덧', '대여섯', '수십', '수백', '몇몇']);
// 겹친 수 낱말(열한 · 일흔두 · 한두 · 예닐곱 · 몇십, check.py _MORE): 「열네 가지」 · 「한두 판」을 잡지 않게. num 과 count 둘 다에 더함
for (const t of ['열', '스물', '서른', '마흔', '쉰', '예순', '일흔', '여든', '아흔']) {
  for (const o of ['', '한', '두', '세', '네', '다섯', '여섯', '일곱', '여덟', '아홉']) { NUM_WORDS.add(t + o); COUNT_WORDS.add(t + o); }
}
for (const x of ['한두', '세네', '네다섯', '다섯여섯', '예닐곱', '일여덟', '두어', '열댓', '여남은', '몇십', '몇백', '몇천', '수천', '수만', '백', '천', '만']) { NUM_WORDS.add(x); COUNT_WORDS.add(x); }
// num 에서만: 「30여 가지」 · 「백여 가지」 · 「수십여 가지」(check.py NUM_ABOUT)
const NUM_ABOUT = /(?:\d|[십백천만])여$/u;
const DEGREE = new Set(['많이', '크게', '더', '조금', '점점', '계속', '빨리', '꾸준히', '부쩍', '훨씬', '확', '쑥', '갑자기', '배로', '두배로', '크게는', '조금씩', '많이는', '덜', '좀']);
const PARTICLES = '이|가|을|를|은|는|의|에|에서|에게|으로|로|과|와|도|만|까지|부터|마다|이나|나|랑|이랑|처럼|보다|께|한테|이에요|예요|이다|입니다|이라|라|요|이고|고|이며|며|으로는|로는|에는|에도|으로도|로도|만큼|뿐|별';
// 받침 있는 낱말 뒤에는 오지 않는 조사(받침 없는 말 뒤에만 붙음). 「늘고 · 늘며」는 낱말 「늘」 + 조사가 아니라 움직씨 「늘다」라
//   받침 있는 낱말에서는 뺌(지난 슬랙 글에서 「3대로 늘고」 · 「31건으로 늘며」가 잘못 걸림, DESIGN 31)
//   「로 · 로는 · 로도」는 ㄹ 받침 뒤에도 붙으므로(「꼴로」) 그대로 둠
const AFTER_VOWEL = new Set(['가', '를', '는', '와', '나', '라', '고', '며', '예요', '랑']);
// 다음 낱말 예외(「늘 수」 · 「늘 거」)를 볼 때 다음 낱말 끝의 이음말 · 「도 · 만」을 떼고도 봄(「늘 거라는 가설」 · 「늘 수도 있어요」는 움직씨 「늘다」,
//   지난 글에서 잘못 걸림). 「이 · 요」 같은 조사는 안 뗌: 「늘 줄이 길어요」 · 「늘 수요」는 「늘」이 맞게 걸려야 함(작업 끝 검토)
const NEXT_TAIL = /(?:이에요|예요|이라는|라는|이라고|라고|이라서|라서|이야|야|이지만|지만|도|만)$/u;
//   뒤 낱말이 매인 이름씨 「것 · 거 · 때 · 수」면 조사(이 · 가 · 은 · 는 · 을 · 를 · 으로 · 에)도 뗌: 「늘 때는 · 늘 수가 · 늘 것이」는 움직씨(둘째 검토).
//   「줄」은 안 뗌(「늘 줄이 길어요」), 「수요」는 「요」를 안 떼니 그대로 걸림
const NOUN_STEM = /^(?:것|거|때|수)$/u;
const NOUN_TAIL = /(?:으로|에는|이|가|은|는|을|를|로|도|만|에)$/u;
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const jong = (ch) => {
  const o = ch.codePointAt(0) - 0xac00;
  return o >= 0 && o < 11172 ? o % 28 : -1;
};
// 파이썬 정규식 → 자바스크립트(규칙 파일의 lookbehind · \s 는 그대로 됨). u 깃발이 거부하는 escape(「\-」 같은 것)는 u 없이 한 번 더, 그래도 못 읽는 규칙은 건너뜀
const rx = (s, flags = 'u') => {
  for (const f of [flags, flags.replace('u', '')]) {
    try { return new RegExp(s, f); } catch { /* 다음 */ }
  }
  return null;
};
const str = (v) => (typeof v === 'string' ? v : '');

let cache = null;
// 규칙 읽기: 파일이 없거나 깨졌으면 null(검사를 건너뜀, 슬랙 글을 막지 않음)
export function loadWords(file = WORDS_FILE()) {
  let st = '';
  try { st = readFileSync(file, 'utf8'); } catch { return null; }
  if (cache && cache.file === file && cache.st === st) return cache.items;
  let j;
  try { j = JSON.parse(st); } catch { return null; }
  const items = [];
  for (const w of Array.isArray(j?.words) ? j.words : []) {
    if (!w || typeof w !== 'object') continue;
    const name = str(w.phrase) || str(w.word) || str(w.re);
    if (!name) continue; // 글자가 아닌 값은 그 줄만 건너뜀
    if (str(w.phrase)) {
      // 이름 뒤 조사까지(「정한 타깃이에요」 · 「산 도구를」), adm 검사기는 조사가 붙으면 놓침
      const r = rx(`(?<![가-힣])${esc(String(w.phrase)).replace(/ /g, '\\s*')}(?:${PARTICLES})?(?![가-힣])`, 'gu');
      if (r) items.push({ kind: 'phrase', rx: r, w, name });
    } else if (str(w.re)) {
      const r = rx(String(w.re), 'gu');
      if (r) items.push({ kind: 'phrase', rx: r, w, name });
    } else {
      const j = jong(String(w.word).at(-1));
      const parts = typeof w.particles === 'string' ? w.particles : (j > 0 ? PARTICLES.split('|').filter((x) => !AFTER_VOWEL.has(x)).join('|') : PARTICLES);
      const src = w.prefix ? `^${esc(w.word)}[가-힣]*$` : parts === '' ? `^${esc(w.word)}$` : `^${esc(w.word)}(?:${parts})?$`;
      const r = rx(src);
      const sn = str(w.skip_next) ? rx(`^(?:${w.skip_next})`) : null;
      const sc = str(w.skip_ctx) ? rx(w.skip_ctx) : null;
      if (r) items.push({ kind: 'word', rx: r, w, name, sn, sc });
    }
  }
  cache = { file, st, items };
  return items;
}

// 슬랙에 보이는 글에서 볼 곳만: 인용 줄(> 로 시작, 사용자 글을 옮긴 것) · 코드 칸 · 인라인 코드 · 주소 · 슬랙 링크 · 따옴표 속
//   (「꼴」 대신 「형식」처럼 낱말 자체를 말할 때)은 같은 길이 빈칸으로
//   슬랙 링크 <주소|글자> 는 주소만 가림(글자는 슬랙에 보임), <@사람> · <#채널> · <!here> 는 통째로
const MASKS = [/^[ \t]*(?:>|&gt;).*$/gm, /```[\s\S]*?```/g, /`[^`\n]*`/g, /<[@#!][^>\n]*>/g, /<(?:https?|mailto):[^|>\s]*/g, /https?:\/\/[^\s|>)]+/g, /「[^」\n]*」|『[^』\n]*』|“[^”\n]*”|‘[^’\n]*’|"[^"\n]*"/g];
export const maskText = (s) => MASKS.reduce((t, r) => t.replace(r, (m) => ' '.repeat(m.length)), String(s || ''));

// 걸린 것: [{ at, hit, name, to, level, ctx }]. ctx 는 앞뒤 열두 글자
//   꾸밈 글자(굵게 * · 기울임 _ · 지우기 ~~)는 빼고 맞춤: 「첫 **판**을」의 앞 낱말 「첫」이 그대로 보이게(작업 끝 검토). 걸린 자리는 원문 자리로 돌려 보임.
//   물결 하나는 범위(「1~3위」 · 「한~두」)라 그대로 둠(둘째 검토)
export function scanWords(text, items = loadWords()) {
  if (!items || !text) return [];
  const m0 = maskText(text);
  const at = [];
  let t = '';
  for (let i = 0; i < m0.length; i++) {
    if (m0[i] === '*' || m0[i] === '_') continue;
    if (m0[i] === '~' && m0[i + 1] === '~') { i++; continue; }
    at.push(i);
    t += m0[i];
  }
  at.push(m0.length);
  const out = [];
  const ctx = (a, b) => String(text).slice(Math.max(0, at[a] - 12), at[b - 1] + 1 + 12).replace(/\s+/g, ' ').trim();
  const toks = [...t.matchAll(/[가-힣]+/g)].map((m) => [m.index, m.index + m[0].length, m[0]]);
  toks.forEach(([a, b, tok], idx) => {
    for (const it of items) {
      if (it.kind !== 'word' || !it.rx.test(tok)) continue;
      const w = it.w;
      const before = a > 0 ? t[a - 1] : '';
      if (before && /[\p{L}\p{N}]/u.test(before) && !/[가-힣]/.test(before) && (w.skip_prev === 'num' || w.word === '열')) continue; // adm-ignore R1 (check.py 와 같은 예외)
      let prev = null;
      if (idx > 0 && t.slice(toks[idx - 1][1], a).trim() === '') prev = toks[idx - 1][2];
      const sp = w.skip_prev;
      if (sp === 'count' && prev && COUNT_WORDS.has(prev)) continue;
      if (sp === 'num') {
        if (prev && NUM_WORDS.has(prev)) continue;
        const pre = t.slice(Math.max(0, a - 6), a).trimEnd();
        if (pre && (/\d$/.test(pre) || NUM_ABOUT.test(pre))) continue;
      }
      if (sp === 'adnominal' && prev && [4, 8].includes(jong(prev.at(-1)))) continue;
      if (sp === 'degree' && prev && DEGREE.has(prev)) continue;
      if (it.sn && idx + 1 < toks.length) {
        const [na, , nt] = toks[idx + 1];
        const noun = nt.replace(NOUN_TAIL, '');
        if (t.slice(b, na).trim() === '' && (it.sn.test(nt) || it.sn.test(nt.replace(NEXT_TAIL, '')) || (NOUN_STEM.test(noun) && it.sn.test(noun)))) continue;
      }
      if (it.sc && it.sc.test(t.slice(Math.max(0, a - 15), b + 15))) continue;
      out.push({ at: at[a], hit: tok, name: it.name, to: String(w.to || ''), level: w.level === '오류' ? '오류' : '알림', ctx: ctx(a, b) });
    }
  });
  for (const it of items) {
    if (it.kind !== 'phrase') continue;
    it.rx.lastIndex = 0;
    for (const m of t.matchAll(it.rx)) if (m[0]) out.push({ at: at[m.index], hit: m[0], name: it.name, to: String(it.w.to || ''), level: it.w.level === '오류' ? '오류' : '알림', ctx: ctx(m.index, m.index + m[0].length) });
  }
  return out.sort((x, y) => x.at - y.at);
}

// 슬랙에서 막는 것: 규칙 파일의 「오류」 낱말 가운데 지난 슬랙 글로 잘못 막힘이 나온 것을 뺀 것(DESIGN 31 「측정」).
//   여기 든 낱말은 막지 않고 알림만. 「알림」 낱말(뜻에 따라 맞을 수도 있음)은 항상 알림만.
//   가지: 마인드맵 글 둘(「가지로 나누고」 · 「오른쪽 가지에」)이 브랜치 뜻이 아닌데 걸림
export const SLACK_WARN_ONLY = new Set(['가지']);
export function wordsVerdict(text, items = loadWords()) {
  const hits = scanWords(text, items);
  const block = hits.filter((h) => h.level === '오류' && !SLACK_WARN_ONLY.has(h.name));
  const warn = hits.filter((h) => !block.includes(h));
  return { block, warn };
}
