// 슬랙 글을 읽기 좋게: 공백만 바꾸는 자동 정리.
//   하는 것: 한 줄에 문장이 여럿이면 문장마다 줄을 나눔(불릿 안이면 이어지는 줄을 들여 씀), 글 · 목록 · 제목 · 표가 바뀌는 자리에 빈 줄 하나.
//   안 하는 것: 불릿 만들기, 말 바꾸기, 글자 더하기 · 빼기. 바꾼 앞뒤의 공백 뺀 글자가 한 글자라도 다르면 원래 글 그대로(tidy 끝의 검사).
//   코드 블록 · 백틱 · 굵게 · 기울임 · 괄호 · 낫표 · 슬랙 링크(<…>) 안, 표 · 인용 · 제목 줄은 나누지 않음. 몇 번을 돌려도 같은 글(멱등).
const OPEN = { '(': ')', '[': ']', '「': '」', '『': '』', '<': '>', '（': '）' };
const END_BEFORE = /[가-힣)」』\]）]/u; // 문장 끝 부호 바로 앞 글자(한글 · 닫는 괄호). 숫자 · 영문 뒤 점(1.5 · e.g.)은 나누지 않음
const LIST = /^(\s*)((?:[-*•]|\d+[.)])\s+)/u;
const FENCE = /^\s*```/;
// 코드 칸을 여닫는 줄인가: 줄 머리가 ``` 이고 그 줄의 ``` 가 홀수 개(「```npm test```」 처럼 한 줄에서 닫히면 여닫지 않음, 둘째 검토)
const fenceFlip = (l) => FENCE.test(l) && (l.match(/```/g) || []).length % 2 === 1;
// 새 줄 머리에 오면 슬랙이 다른 꼴로 그리는 것: 제목 · 인용(> · &gt;) · 표 · 불릿 · 번호(2025. 도) · 코드 울타리 · 구분선(--- 은 앞 줄을 제목으로 바꿈)
const BLOCK_HEAD = /^(?:#{1,6}\s|>|&gt;|\||[-*+•]\s|\d+[.)]\s|```|(?:[-=_*]\s*){3,}$)/u;
const strip = (s) => String(s).replace(/\s+/gu, '');

// 한 줄을 문장 조각으로. 나눌 자리가 없으면 [line]
export function sentencesOf(line, { strict = false } = {}) {
  const out = [];
  const stack = [];
  let tick = false;
  const emph = { star: false, under: false, tilde: false };
  let start = 0;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '`') { tick = !tick; continue; }
    if (tick) continue;
    // 굵게 · 기울임(*…* · **…** · _…_) 안에서는 나누지 않음(줄을 넘기면 슬랙이 꾸밈을 못 그림). 짝이 안 맞으면 그 뒤로는 안 나눔
    //   같은 글자가 이어진 것(** · *** · __)은 한 번으로 셈. ~취소선~ 도(숫자 범위 10~20 처럼 양쪽이 글자면 꾸밈 아님)
    if (ch === '*') { while (line[i + 1] === '*') i++; emph.star = !emph.star; continue; }
    if ((ch === '_' || ch === '~')) {
      let e = i;
      while (line[e + 1] === ch) e++;
      // 앞이 / · \ 면 폴더 이름의 밑줄(D:\a\_temp)이라 꾸밈 아님
      if (!/[\p{L}\p{N}/\\]/u.test(line[i - 1] || '') || !/[\p{L}\p{N}]/u.test(line[e + 1] || '')) { emph[ch === '_' ? 'under' : 'tilde'] = !emph[ch === '_' ? 'under' : 'tilde']; i = e; continue; }
      i = e;
      continue;
    }
    if (!strict && (emph.star || emph.under || emph.tilde)) continue; // 꼴 검사(strict)는 꾸밈 안도 셈
    if (OPEN[ch]) { stack.push(OPEN[ch]); continue; }
    if (stack.length) { if (ch === stack.at(-1)) stack.pop(); continue; }
    if (!/[.?!]/u.test(ch) || !END_BEFORE.test(line[i - 1] || '')) continue;
    let j = i;
    while (/[.?!]/u.test(line[j + 1] || '')) j++;
    let k = j + 1;
    while (k < line.length && /[ \t]/u.test(line[k])) k++;
    // 부호 뒤에 공백이 없거나 줄 끝, 뒤가 링크 · 괄호 덧말(「…했어요. <링크|보기>」)이면 앞 문장에 붙여 둠
    if (k === j + 1 || k >= line.length || /[<([（]/u.test(line[k])) { i = j; continue; }
    // 뒤 조각이 줄 머리 꼴(제목 · 인용 · 표 · 불릿 · 번호 · 코드 울타리)로 시작하면 나누지 않음: 새 줄에 놓이면 슬랙이 다른 꼴로 그림
    if (BLOCK_HEAD.test(line.slice(k))) { i = j; continue; }
    // 앞 조각이 두 글자 안(「가.」 · 「네.」)이면 붙여 둠: 「가. 첫째예요.」 의 번호가 홀로 떨어지지 않게
    if ([...line.slice(start, j + 1).trim()].length <= 2) { i = j; continue; }
    out.push(line.slice(start, j + 1));
    start = k;
    i = k - 1;
  }
  out.push(line.slice(start));
  return out;
}

function kindOf(l, prev) {
  if (!l.trim()) return 'blank';
  if (/^\s*#{1,6}\s/u.test(l)) return 'head';
  if (/^\s*\|/u.test(l)) return 'table';
  if (/^\s*(?:>|&gt;)/u.test(l)) return 'quote';
  if (LIST.test(l)) return 'list';
  if (prev === 'list' && /^\s+\S/u.test(l)) return 'list'; // 불릿 안 이어지는 줄
  return 'para';
}

const isLabel = (l) => {
  const t = l.trim();
  return /^(?:\*\*[^*]+\*\*|\*[^*]+\*|_[^_]+_)$/u.test(t) || /[:：]$/u.test(t) || ([...t].length <= 40 && !/[.?!]$/u.test(t));
};

export function tidy(text) {
  const src = String(text ?? '');
  if (!src.trim()) return src;
  const lines = src.replace(/\r\n/g, '\n').split('\n');
  const out = [];
  const kinds = [];
  let inCode = false;
  for (const l of lines) {
    if (FENCE.test(l)) { out.push(l); kinds.push('code'); if (fenceFlip(l)) inCode = !inCode; continue; }
    if (inCode) { out.push(l); kinds.push('code'); continue; }
    const k = kindOf(l, kinds.at(-1));
    if (k === 'para' || k === 'list') {
      const parts = sentencesOf(l);
      if (parts.length > 1) {
        const m = l.match(LIST);
        const pad = k === 'list' ? ' '.repeat((m ? m[1].length + m[2].length : (l.match(/^\s*/u)[0].length))) : (l.match(/^\s*/u)[0]);
        out.push(parts[0]);
        kinds.push(k);
        for (const p of parts.slice(1)) { out.push(pad + p); kinds.push(k); }
        continue;
      }
    }
    out.push(l);
    kinds.push(k);
  }
  // 덩어리(글 · 목록 · 표 · 인용 · 코드)가 바뀌는 자리에 빈 줄 하나.
  //   이름표 줄(제목 · 굵은 글만 · 「…:」로 끝남 · 문장 부호 없이 짧은 줄) 바로 뒤는 그 아래 덩어리에 붙여 둠(「*확인한 것*」 다음 목록)
  for (let i = 0; i < out.length; i++) if (kinds[i] === 'para' && isLabel(out[i])) kinds[i] = 'label';
  const eff = (k) => (k === 'label' ? 'para' : k);
  const res = [];
  for (let i = 0; i < out.length; i++) {
    const k = kinds[i];
    const pk = i ? kinds[i - 1] : 'blank';
    const tail = pk === 'list' && /^\s*외\s*\d+\s*(?:개|건|줄|곳)/u.test(out[i]); // 목록 끝 「외 N개」는 목록에 붙임
    if (i && k !== 'blank' && pk !== 'blank' && pk !== 'head' && pk !== 'label' && !tail && eff(k) !== eff(pk)) res.push('');
    res.push(out[i]);
  }
  const done = res.join('\n');
  return strip(done) === strip(src) ? done : src;
}

// 슬랙에 가는 글자 자리마다(맨 글 · 섹션 · 작은 글 · markdown 블록). 단추 · 머리 글(plain_text)은 그대로
const LIMIT = { section: 3000, context: 3000, markdown: 12000, text: 40000 };
const fit = (s, kind) => {
  const t = tidy(s);
  return t.length > s.length && t.length > LIMIT[kind] ? s : t;
};
export function tidyArgs(args) {
  if (!args || typeof args !== 'object') return args;
  const a = { ...args };
  if (typeof a.text === 'string') a.text = fit(a.text, 'text');
  if (Array.isArray(a.blocks)) {
    a.blocks = a.blocks.map((b) => {
      if (!b || typeof b !== 'object') return b;
      if (b.type === 'markdown' && typeof b.text === 'string') return { ...b, text: fit(b.text, 'markdown') };
      if (b.type === 'section' && b.text?.type === 'mrkdwn' && typeof b.text.text === 'string') return { ...b, text: { ...b.text, text: fit(b.text.text, 'section') } };
      if (b.type === 'context' && Array.isArray(b.elements)) return { ...b, elements: b.elements.map((e) => (e?.type === 'mrkdwn' && typeof e.text === 'string' ? { ...e, text: fit(e.text, 'context') } : e)) };
      return b;
    });
  }
  return a;
}

// 자동 정리로도 안 풀리는 꼴: 한 문장이 너무 긴 것(코드 · 표 · 주소 · 「## 자세한 내용」 아래는 안 봄). 걸린 문장 앞부분을 돌려줌
export const LONG_SENTENCE = 160;
export function longSentences(main, max = LONG_SENTENCE) {
  const hits = [];
  let inCode = false;
  //   나누기는 꾸밈 · 괄호 · 부호 앞 글자와 상관없이 「. ? ! 。 + 공백」 마다(이미 끊어 쓴 글을 한 문장으로 세어 못 올리는 일이 없게, 둘째 검토)
  for (const l of String(main || '').split('\n')) {
    if (FENCE.test(l)) { if (fenceFlip(l)) inCode = !inCode; continue; }
    if (inCode || /^\s*(?:\||>|&gt;|#)/u.test(l)) continue;
    const bareLine = l.replace(LIST, '').replace(/<[^>\s]+>|https?:\/\/\S+|`[^`]*`/gu, '');
    for (const s of bareLine.split(/(?<=[.?!。])\s+/u)) {
      const bare = s.trim();
      if ([...bare].length > max) hits.push(`${[...bare].slice(0, 30).join('')}…(${[...bare].length}자)`);
    }
  }
  return hits;
}
