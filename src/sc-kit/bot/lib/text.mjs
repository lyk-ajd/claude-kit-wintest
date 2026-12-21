import { sentencesOf } from './tidy.mjs';
// 글 바꾸기 · 검사(작성자 맥 보류 봇의 글 바꾸기 · 검사에서 가져와 줄임).
// - fromSlack: 슬랙 글 → 평문(멘션 → @이름, <주소|글> → 글(주소), 이스케이프 풀기)
// - links: 슬랙 글 속 주소 목록
// - forMarkdownBlock · toMrkdwn: 세션이 쓴 마크다운 → 슬랙 markdown 블록 · 예비 mrkdwn
// - findSecret: 비밀값(토큰 · 키) 꼴, cleanDashes: 긴 줄표 · 엔 대시 바꾸기
const EM = String.fromCharCode(0x2014);
const EN = String.fromCharCode(0x2013);

export function unescapeSlack(s) {
  return String(s).replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
}

export function fromSlack(text, names = {}) {
  const s = String(text || '')
    .replace(/<@([UW][A-Z0-9]+)(?:\|[^>]*)?>/g, (_, id) => `@${names[id] || id}`)
    .replace(/<#[A-Z0-9]+\|([^>]*)>/g, '#$1')
    .replace(/<#([A-Z0-9]+)>/g, '#$1')
    .replace(/<!subteam\^[A-Z0-9]+(?:\|([^>]*))?>/g, (_, n) => n || '@그룹')
    .replace(/<!(here|channel|everyone)(?:\|[^>]*)?>/g, '@$1')
    .replace(/<((?:https?|mailto):[^|>]+)\|([^>]+)>/g, (_, u, t) => (t === u ? u : `${t}(${u})`))
    .replace(/<((?:https?|mailto):[^>]+)>/g, '$1');
  return unescapeSlack(s);
}

export function links(text) {
  const out = [];
  for (const m of String(text || '').matchAll(/<(https?:[^|>\s]+)(?:\|[^>]*)?>/g)) out.push(unescapeSlack(m[1]));
  return [...new Set(out)];
}

const KEEP = /<@[UW][A-Z0-9]+>|<#C[A-Z0-9]+(?:\|[^>]*)?>|<(?:https?|mailto):[^>\s]+>/g;
function escapeSlack(s) {
  return s.replace(/&(?!(?:amp|lt|gt);)/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function tableToCode(lines) {
  const rows = lines
    .filter((l) => !/^\s*\|?\s*:?-{2,}/.test(l))
    .map((l) => l.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim().replace(/\*\*/g, '')));
  const w = [];
  const width = (t) => [...t].reduce((n, ch) => n + (/[ᄀ-ᇿ　-鿿가-힯＀-￯]/.test(ch) ? 2 : 1), 0);
  for (const r of rows) r.forEach((c, i) => { w[i] = Math.max(w[i] || 0, width(c)); });
  const out = rows.map((r) => r.map((c, i) => (i === r.length - 1 ? c : c + ' '.repeat(w[i] - width(c)))).join('  ').trimEnd());
  return ['```', ...out, '```'];
}

function inline(line) {
  let l = line;
  const h = l.match(/^\s*#{1,6}\s+(.*)$/);
  if (h) l = `*${h[1].replace(/\*\*/g, '').replace(/\*/g, '')}*`;
  if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(l)) return '';
  l = l.replace(/\[([^\]]+)\]\(((?:https?|mailto):[^)\s]+)\)/g, (_, t, u) => `<${u}|${t.replace(/\\([\\_*~`])/g, '$1')}>`);
  l = l.replace(/\*\*([^*\n]+)\*\*/g, '*$1*').replace(/__([^_\n]+)__/g, '*$1*');
  l = l.replace(/^(\s*)\*\s+/, '$1- ');
  const keep = [];
  l = l.replace(/<((?:https?|mailto):[^|>\s]+)\|([^>]+)>/g, (m) => { keep.push(m); return `\u0001${keep.length - 1}\u0001`; });
  l = l.replace(KEEP, (m) => { keep.push(m); return `\u0001${keep.length - 1}\u0001`; });
  l = escapeSlack(l);
  return l.replace(/\u0001(\d+)\u0001/g, (_, i) => keep[Number(i)]);
}

// 예비 길: markdown 블록이 거절되면 mrkdwn 글로(굵게 · 제목 · 링크 · 표 바꾸기, < > & 이스케이프)
export function toMrkdwn(md) {
  const src = String(md || '').replace(/\r\n/g, '\n').split('\n');
  const out = [];
  let inCode = false;
  let table = [];
  const flush = () => {
    if (table.length >= 2) out.push(...tableToCode(table));
    else out.push(...table.map(inline));
    table = [];
  };
  for (const line of src) {
    if (/^\s*```/.test(line)) {
      flush();
      inCode = !inCode;
      out.push('```');
      continue;
    }
    if (inCode) { out.push(escapeSlack(line)); continue; }
    if (/^\s*\|.*\|\s*$/.test(line)) { table.push(line); continue; }
    flush();
    out.push(inline(line));
  }
  flush();
  if (inCode) out.push('```');
  return out.join('\n').replace(/\n{3,}/g, '\n\n').trim();
}

// 코드 칸을 여닫는 줄인가(「```echo a```」 처럼 한 줄에서 열고 닫으면 아님, 둘째 검토)
export const fenceFlip = (l) => /^\s*```/.test(l) && !/^\s*```.*```\s*$/.test(l);

// markdown 블록용: 채널 전체 알림 · 그룹 멘션은 글자로, 제목은 굵은 줄로, 맨 주소는 누르는 링크로
//   코드 칸(```) 안의 줄은 그대로(할 일 명령 칸의 「# 메모」 줄 · 빈 줄이 바뀌면 복사 글과 달라짐, 작업 끝 검토). 전체 알림 · 그룹 멘션은 칸 안에서도 글자로
export function forMarkdownBlock(md) {
  const src = String(md || '')
    .replace(/\r\n/g, '\n')
    .replace(/<!(here|channel|everyone)(?:\|[^>]*)?>/g, '@$1')
    .replace(/<!subteam\^[A-Z0-9]+(?:\|([^>]*))?>/g, (_, n) => n || '@그룹');
  let inCode = false;
  let blank = 0;
  const out = [];
  for (const line of src.split('\n')) {
    if (fenceFlip(line)) { inCode = !inCode; blank = 0; out.push(line); continue; }
    if (inCode) { out.push(line); continue; }
    if (line === '') { if (++blank > 1) continue; out.push(line); continue; } // 빈 줄은 하나까지(예전 \n{3,} → \n\n 과 같음)
    blank = 0;
    out.push(line.replace(/^[ \t]*#{1,6}[ \t]+(.+)$/, (_, h) => `**${h.replace(/\*\*/g, '')}**`)); // 빈칸 · 탭만
  }
  return linkify(out.join('\n').trim());
}

// 맨 주소 · 주소만 든 코드 조각(`https://…`)을 [주소](주소) 꼴로(2단계 「링크는 누르는 링크」). markdown 블록이 맨 주소를
//   링크로 바꾸는지는 슬랙 문서에 없어(찾아봄) 표준 링크 꼴로 바꿔 둔다. 보이는 글은 앞의 https:// 만 떼고 60자까지.
//   이미 [글](주소) · <주소> 인 것, 코드 울타리 안, 주소 아닌 코드 조각은 그대로.
const URL_RE = /https?:\/\/[^\s)>\]|`*"'<\u0080-\uffff]+/g;
const mdLabel = (u) => {
  const t = u.replace(/^https?:\/\//, '');
  return (t.length > 60 ? t.slice(0, 59) + '…' : t).replace(/([\\_*~`])/g, '\\$1');
};
export function linkify(md) {
  let inCode = false;
  return String(md || '').split('\n').map((line) => {
    if (fenceFlip(line)) { inCode = !inCode; return line; }
    if (inCode) return line;
    const keep = [];
    const hold = (m) => { keep.push(m); return `\u0001${keep.length - 1}\u0001`; };
    let l = line.replace(/\[[^\]]*\]\([^)\s]*\)|<[^>\s]+>/g, hold);
    l = l.replace(/`([^`\n]*)`/g, (m, inner) => (/^https?:\/\/\S+$/.test(inner) ? inner : hold(m)));
    l = l.replace(URL_RE, (u) => {
      const [, url, tail] = u.match(/^(.*?)([.,;:!?]*)$/);
      return /^https?:\/\/[^/\s]+\.[^/\s]+/.test(url) ? hold(`[${mdLabel(url)}](${url})`) + tail : u;
    });
    return l.replace(/\u0001(\d+)\u0001/g, (_, i) => keep[Number(i)]);
  }).join('\n');
}

// 결과 글을 폰에서 읽기 좋게(2단계): 첫 줄은 한 줄 결론, 길면 채널에 보이는 첫 글은 짧게(결론 · 사용자 할 일 · 링크 버튼)
//   자세한 보고는 스레드에만 이어서. 결론은 세션이 쓴 첫 줄(「결과」 · 「요약」 같은 빈 제목, 표 · 코드 · 가로줄은 건너뜀).
const GENERIC_HEAD = /^(결과|결과\s*보고|최종\s*보고|보고|요약|한\s*줄\s*결론|결론|summary|result)\s*[:：]?\s*$/i;
const plainLine = (raw) => raw.trim().replace(/^#{1,6}\s+/, '').replace(/^[-*]\s+/, '').replace(/\*\*|__/g, '').trim();
// 「## 결과」 · 「요약:」 처럼 내용 없는 칸 이름 줄(굵은 머리 줄로 올리지 않음)
export const isGenericHead = (raw) => GENERIC_HEAD.test(plainLine(String(raw || '')));
const skippable = (raw) => !raw.trim() || /^\s*(\||-{3,}\s*$|\*{3,}\s*$|_{3,}\s*$)/.test(raw);
export function conclusion(md) {
  const lines = String(md || '').replace(/\r\n/g, '\n').split('\n');
  let inCode = false;
  for (const [i, raw] of lines.entries()) {
    if (/^\s*```/.test(raw)) { inCode = !inCode; continue; }
    if (inCode || skippable(raw)) continue;
    const p = plainLine(raw);
    if (!p || GENERIC_HEAD.test(p)) continue;
    const line = p.replace(/^(한\s*줄\s*결론|결론|요약)\s*[:：]\s*/, '');
    if (line) return { line, index: i };
  }
  return { line: '', index: -1 };
}
const HEADING = /^\s*(#{1,6}\s+\S|\*\*[^*\n]+\*\*\s*[:：]?\s*$)/;
export function splitResult(md, { short = 1500, shortLines = 20, todoMax = 900 } = {}) {
  const lines = String(md || '').replace(/\r\n/g, '\n').trim().split('\n');
  const { line: whole, index } = conclusion(lines.join('\n'));
  // 결론 줄과 그 앞의 빈 제목 줄(「결과」 등) · 빈 줄은 본문에서 뺀다(첫 줄에 굵게 따로 보임)
  //   머리 줄은 첫 문장만이라 결론 줄의 뒷문장은 그 자리에 본문으로 남긴다.
  //   첫 문장이 200자를 넘어 잘리면 그 줄 통째로 본문에 남긴다(잘린 뒤가 어디에도 안 올라가지 않게, 첫 검토)
  const [s1 = '', ...sMore] = whole ? sentencesOf(whole) : [];
  const line = s1.trim();
  const long = line.length > 200;
  const after = long ? lines[index] : sMore.join(' ').trim();
  const rest = lines.flatMap((l, i) => (i === index ? (after ? [after] : []) : i < index && (!l.trim() || GENERIC_HEAD.test(plainLine(l))) ? [] : [l]));
  // 결론 줄은 굵은 한 줄로만(「결과:」 같은 머리말 없이)
  const title = line ? `**${long ? line.slice(0, 199) + '…' : line}**` : '';
  const total = lines.join('\n');
  if (total.length <= short && lines.length <= shortLines) return { line, head: [title, rest.join('\n').trim()].filter(Boolean).join('\n\n'), rest: '' };
  // 사용자 할 일 절(제목에 「할 일」)이 짧으면 첫 글로 올린다
  let todo = [];
  const h = rest.findIndex((l) => HEADING.test(l) && /(?:할|하실)\s*일/.test(l));
  if (h >= 0) {
    let e = h + 1;
    while (e < rest.length && !HEADING.test(rest[e])) e++;
    const sec = rest.slice(h, e);
    if (sec.join('\n').length <= todoMax) {
      todo = sec;
      rest.splice(h, e - h);
    }
  } else {
    // 칸 이름 없이 불릿으로 쓴 글: 「직접 하실 일 · 사용자 할 일」 줄(그 아래 들여 쓴 줄까지)을 첫 글로
    const t = rest.findIndex((l) => /(?:사용자\s*할|하실)\s*일/.test(l));
    if (t >= 0) {
      let e = t + 1;
      while (e < rest.length && /^\s{2,}\S/.test(rest[e])) e++;
      const sec = rest.slice(t, e);
      if (sec.join('\n').length <= todoMax) {
        todo = sec;
        rest.splice(t, e - t);
      }
    }
  }
  const head = [title, todo.join('\n').trim(), '_자세한 보고는 아래 글에 이어서 있어요._'].filter(Boolean).join('\n\n');
  return { line, head, rest: rest.join('\n').trim() };
}

// 알림 미리보기 한 줄
export function preview(md, fallback = '슬랙 지휘 봇') {
  const line = String(md || '').split('\n').map((l) => l.trim()).find((l) => l && !/^(\||```|-{3,})/.test(l)) || fallback;
  const t = line.replace(/\*\*|__|`|^#+\s*|^[-*]\s+/g, '').replace(/\[([^\]]+)\]\([^)]+\)/g, '$1');
  return t.length > 150 ? t.slice(0, 150) + '…' : t;
}

// 마크다운 속 결과물 링크(아티팩트 · PR · 배포 주소 등)를 버튼으로 보여 주려고 뽑는다. [글](주소) 는 글을 이름으로.
export function resultLinks(md, max = 5) {
  const seen = new Set();
  const out = [];
  const add = (url, label) => {
    const u = url.replace(/[).,;:!?]+$/, '');
    if (!/^https?:\/\/[^/\s]+\.[^/\s]+/.test(u)) return;
    if (seen.has(u) || out.length >= max) return;
    seen.add(u);
    out.push({ url: u, label: (label || linkLabel(u)).slice(0, 70) });
  };
  for (const m of String(md || '').matchAll(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g)) add(m[2], m[1].replace(/\*\*/g, ''));
  // 맨 주소: 마크다운 링크 안(](…)) 것은 위에서 이미 봤다. 백틱 · 별표 · 따옴표 · 한글 같은 비 ASCII 에서 끊는다(「https://x에서」, `**https://x**`)
  for (const m of String(md || '').matchAll(/(?<!\]\()https?:\/\/[^\s)>\]|`*"'<\u0080-\uffff]+/g)) add(m[0]);
  return out;
}
export function linkLabel(u) {
  try {
    const x = new URL(u);
    if (/claude\.ai$/.test(x.hostname) && /artifact/.test(x.pathname)) return '아티팩트 열기';
    const pr = x.pathname.match(/\/pull\/(\d+)/);
    if (x.hostname === 'github.com' && pr) return `PR #${pr[1]}`;
    if (x.hostname.endsWith('vercel.app')) return '배포 미리보기';
    return x.hostname.replace(/^www\./, '');
  } catch {
    return '링크';
  }
}

export function cleanDashes(s) {
  return String(s)
    .replace(new RegExp(`(\\d)\\s*${EN}\\s*(\\d)`, 'g'), '$1~$2')
    .replace(new RegExp(`\\s*${EM}\\s*`, 'g'), ', ')
    .replace(new RegExp(EN, 'g'), '-');
}

// 슬랙 글 하나 길이로 나눔. 코드 블록 안에서 잘리면 닫고 다음 조각에서 다시 연다.
export function splitForSlack(text, limit = 11000) {
  const lines = [];
  for (const l of String(text).split('\n')) {
    for (let i = 0; i < l.length || i === 0; i += limit - 100) lines.push(l.slice(i, i + limit - 100));
  }
  const chunks = [];
  let cur = '';
  let inCode = false;
  for (const line of lines) {
    const add = (cur ? '\n' : '') + line;
    if ((cur + add).length + 4 > limit) {
      chunks.push(inCode ? cur + '\n```' : cur);
      cur = inCode ? '```\n' + line : line;
    } else {
      cur += add;
    }
    if (/^\s*```/.test(line)) inCode = !inCode;
  }
  if (cur.trim()) chunks.push(cur);
  return chunks;
}

// 비밀값(슬랙 · Supabase · GitHub · OpenAI · Anthropic 토큰, JWT, 개인 키) 꼴. 앞에 글자 · 숫자가 붙지 않은 것만.
const SECRET_RES = [
  /(?<![0-9A-Za-z])xox[abposr]-[0-9A-Za-z-]{8,}/,
  /(?<![0-9A-Za-z])xapp-[0-9A-Za-z-]{8,}/,
  /(?<![0-9A-Za-z])sbp_[0-9a-f]{16,}/,
  /(?<![0-9A-Za-z])gh[pousr]_[0-9A-Za-z]{20,}/,
  /(?<![0-9A-Za-z])github[_]pat_[0-9A-Za-z_]{20,}/,
  /(?<![0-9A-Za-z])sk-(?:ant-|proj-)?(?=[0-9A-Za-z_-]*[0-9])(?=[0-9A-Za-z_-]*[A-Z])[0-9A-Za-z_-]{20,}/,
  /(?<![0-9A-Za-z])eyJ[0-9A-Za-z_-]{8,}\.eyJ[0-9A-Za-z_-]{8,}/,
  /-----BEGIN [A-Z ]*PRIVATE KEY-----/,
  /(?<![0-9A-Za-z])sb_secret_[0-9A-Za-z_-]{16,}/,
  /(?<![0-9A-Za-z])(?:sk|rk)_live_[0-9A-Za-z]{16,}/,
  /(?<![0-9A-Z])AKIA[0-9A-Z]{16}(?![0-9A-Z])/,
  /(?<![0-9A-Za-z])AIza[0-9A-Za-z_-]{35}/,
  /hooks\.slack\.com\/(?:services|workflows|triggers)\/[0-9A-Za-z/_-]{10,}/,
  /(?<![a-z0-9+.-])[a-z][a-z0-9+.-]*:\/\/[^\s:/@]+:[^\s@/]{3,}@/i,
];
// 이 맥에서만 아는 비밀값(승인 열쇠 등)도 그대로 나가지 않게
const EXTRA = [];
export function addSecret(v) {
  if (typeof v === 'string' && v.length >= 16 && !EXTRA.includes(v)) EXTRA.push(v);
}
export function findSecret(s) {
  for (const re of SECRET_RES) {
    const m = String(s || '').match(re);
    if (m) return `${m[0].slice(0, 6)}…`;
  }
  for (const v of EXTRA) if (String(s || '').includes(v)) return '승인 열쇠…';
  return '';
}

// 허용 창 카드에 보일 글의 비밀값 · 개인정보를 가린다(지휘자 조건 4: 전문은 보이되 비밀값은 가리고 가렸다고 적음). { text, n, unsafe }
//   열쇠 블록은 처음부터 끝까지, 인증 머리 · 이름이 비밀값인 칸(DB_PASSWORD= · "password": 등)은 값만, 주소 속 비밀번호는 비밀번호만.
//   unsafe: 가린 자리에 글자 · 숫자 · 「_ . + @ -」 말고 다른 것(; | $ 빈칸 등)이 든 수. 그런 가림 속에는 명령이 숨을 수 있어 허용을 막는 데 씀(첫 · 셋째 검토).
//   값은 같은 줄에서만 찾고, 이름과 값 사이에 빈칸이 끼었는데 따옴표로 묶이지 않았으면 unsafe(다음 셸 낱말을 가린 것일 수 있음, 둘째 바퀴).
//   이름 앞뒤 글자는 30자까지, 꼴마다 시작 자리를 낱말 앞으로 묶음(긴 글자 덩어리에서 제곱으로 느려지지 않게)
const PEM = /-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)/g;
const NAMED = /((?<![\w-])authorization[ \t]*:[ \t]*(?:bearer|basic|token)[ \t]+|(?<![\w-])[\w-]{0,30}?(?:password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|private[_-]?key)[\w-]{0,30}?["']?[ \t]*[=:][ \t]*["']?)([^\s"'&]{4,})/gi;
const URL_PASS = /((?<![a-z0-9+.-])[a-z][a-z0-9+.-]*:\/\/[^\s:/@]+:)([^\s@/]{3,})(@)/gi;
const MAIL = /(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g;
const PLAIN = /^[0-9A-Za-z_.+@-]*$/;
// 이메일 꼴이어도 가리지 않는 것: 끝 마디가 숫자(react@18.2.0 · deploy@10.0.0.5), 바로 뒤가 「:」(git@github.com:org), 같은 명령 줄의 ssh · scp 대상(셋째 검토)
const HOST_CMD = /(?:^|[\s;&|(])(?:ssh|scp|sftp|rsync|mosh)\b[^\n;&|]*$/;
export function maskSecrets(s) {
  let t = String(s ?? '');
  let n = 0;
  let unsafe = 0;
  const tag = (kind, orig = '') => { n++; if (!PLAIN.test(orig)) unsafe++; return `«가림:${kind}»`; };
  t = t.replace(PEM, () => tag('열쇠', ' ')); // 열쇠 블록은 늘 허용을 막음
  t = t.replace(URL_PASS, (m, head, pass, at) => `${head}${tag('비밀값', pass)}${at}`);
  t = t.replace(NAMED, (m, head, v) => (v.startsWith('«가림') ? m : `${head}${tag('비밀값', /[ \t]$/.test(head) && !/^authorization/i.test(head) ? ' ' : v)}`));
  for (const re of SECRET_RES) t = t.replace(new RegExp(re.source, re.flags.replace('g', '') + 'g'), (m) => (m.includes('«가림') ? m : tag('비밀값', m)));
  for (const v of EXTRA) {
    const parts = t.split(v);
    if (parts.length > 1) { n += parts.length - 1; if (!PLAIN.test(v)) unsafe += parts.length - 1; t = parts.join('«가림:승인 열쇠»'); }
  }
  t = t.replace(MAIL, (m, at, all) => {
    if (TEST_MAIL.test(m) || /\.\d+$/.test(m) || all[at + m.length] === ':') return m;
    const line = all.slice(Math.max(0, all.lastIndexOf('\n', at) + 1), at);
    return HOST_CMD.test(line) ? m : tag('이메일', m);
  });
  t = t.replace(/(?<!\d)01[016789][-. ]?\d{3,4}[-. ]?\d{4}(?!\d)/g, (m) => tag('휴대폰 번호', m));
  t = t.replace(/(?<!\d)\d{6}[- ]?[1-4]\d{6}(?!\d)/g, (m) => tag('주민등록번호', m));
  t = t.replace(/(?<!\d)\d{4}[- ]\d{4}[- ]\d{4}[- ]\d{2,7}(?!\d)/g, (m) => tag('카드 번호', m));
  return { text: t, n, unsafe };
}

// 알림판 글(sc notify) 길이 상한: 한 항목 한 글, 짧게
export const MAX_NOTICE = 1500;
// 알림판 원문(--detail-file): 세션이 Orca 에서 보낸 내용 그대로를 상세 댓글에 싣는 칸. 한 댓글의 markdown 블록(슬랙 상한 12000자) 안에 들게
//   (사용자 결정: 슬랙에서 원문을 보고 바로 처리하게)
export const MAX_DETAIL = 8000;
// 지휘자 탭 알림판 글이 슬랙 markdown 블록에 들어가는 길이(첫 줄은 굵은 머리 칸이라 빼고, 링크를 [이름](주소) 로 바꾼 뒤). worker noticeBlocks 와 같은 계산(DESIGN 33)
// 첫 줄은 굵은 머리 칸(section 블록, 슬랙 상한 3,000자)에 들어감: mrkdwn 으로 바꾼 길이(작업 끝 검토)
export const condNoticeHeadLen = (text) => toMrkdwn(cleanDashes(String(text || '')).split('\n')[0].trim()).length;
export const condNoticeBodyLen = (text) => forMarkdownBlock(cleanDashes(String(text || '')).split('\n').slice(1).join('\n').trim()).length;

// 손님 개인정보 값 꼴(알림판 글 · 결과 이미지 속 글자). 찾으면 종류 이름만 돌려준다(값은 어디에도 찍지 않음).
//   이메일은 시험용 도메인(example.com · .test 등, RFC 2606)만 통과. 휴대폰은 가린 꼴(010-****-1234)이면 통과.
const TEST_MAIL = /@(?:[\w-]+\.)*(?:example\.(?:com|org|net)|[\w-]+\.(?:test|example|invalid|localhost))$/i;
export function findPii(s) {
  // 글자 읽기(OCR)는 「010 - 2345 - 6789」처럼 빼기표 앞뒤에 빈칸을 넣기도 해 붙여서 본다
  const t = String(s || '').replace(/[ \t]*([-.])[ \t]*(?=\d)/g, '$1');
  for (const m of t.matchAll(/(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g)) if (!TEST_MAIL.test(m[0])) return '이메일';
  if (/(?<!\d)01[016789][-. ]?\d{3,4}[-. ]?\d{4}(?!\d)|\+82[-. ]?\(?0?\)?1[016789][-. ]?\d{3,4}[-. ]?\d{4}(?!\d)/.test(t)) return '휴대폰 번호';
  if (/(?<!\d)\d{6}[- ]?[1-4]\d{6}(?!\d)/.test(t)) return '주민등록번호';
  if (/(?<!\d)\d{4}[- ]\d{4}[- ]\d{4}[- ]\d{2,7}(?!\d)/.test(t)) return '카드 번호';
  if (/(?<![\d.])\d{13,19}(?![\d.])/.test(t)) return '긴 숫자(카드 · 계좌)';
  return '';
}
