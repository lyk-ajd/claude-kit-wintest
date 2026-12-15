#!/usr/bin/env node
// 묻기만 한 글 안내(DESIGN 29)를 실제 새 글로 다시 세는 도구(깐 뒤 일주일쯤 새 글로 안내 붙은 수 · 헛걸림 · 놓침을 다시 셈).
//   슬랙 · 탭에는 아무것도 안 함. 기록 자체는 저장소에 넣지 않는다(개인 · 업무 글이 있음).
//   설치본은 세션이 node 로 못 여니, 받은 글 파일을 head 로 이어 붙여 넘긴다:
//     head -n 99999 ~/Agents/slack-conductor/state/threads/*/in-*.md > <스크래치>/in.txt
//     node tools/ask-count.mjs --in <스크래치>/in.txt --since "2026/1/5 9:30:00" [--list]
//   --since 는 파일의 「받은 때」와 같은 꼴(이 판을 깐 때부터 세려면 설치 뒤 봇이 켜진 때). --list 면 안내 붙은 글과
//   「물음은 있지만 안 붙은 글」을 한 줄씩(80자, 줄바꿈은 ⏎) 찍어 손으로 헛걸림 · 놓침을 가린다.
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { askOnly, askTags } from '../bot/lib/ask.mjs';

// 「받은 때」는 「2026/1/9 9:05:00」처럼 0 을 안 채워 써서, 견주기 전에 「2026/01/09 09:05:00」로 맞춤
export const padAt = (s) => String(s || '').trim().replace(/^(\d{4})\/(\d{1,2})\/(\d{1,2})\s+(\d{1,2}):(\d{2})(?::(\d{2}))?/, (m, y, mo, d, h, mi, se) => `${y}/${mo.padStart(2, '0')}/${d.padStart(2, '0')} ${h.padStart(2, '0')}:${mi}:${se || '00'}`);

// 「==> 경로 <==」 머리로 이어 붙인 받은 글 파일들 → { file, at, text }(사용자가 쓴 글 칸이 없으면 text null)
export function msgsOf(all) {
  const parts = String(all || '').split(/^==> (.+?) <==\n/m);
  const out = [];
  for (let i = 1; i < parts.length; i += 2) {
    const s = parts[i + 1] || '';
    const at = (s.match(/받은 때: (.+)/) || [])[1] || '';
    const m = s.match(/## 사용자가 쓴 글[^\n]*\n\n(`{3,})text\n([\s\S]*?)\n\1\n/);
    out.push({ file: parts[i].split('/threads/')[1] || parts[i], at: padAt(at), text: m ? m[2] : null });
  }
  return out.sort((a, b) => a.at.localeCompare(b.at));
}

// 안내 붙은 글 · 물음은 있지만 안 붙은 글 · 물음 없는 글로 나눔
export function countOf(msgs, since = '') {
  const from = padAt(since);
  const xs = msgs.filter((x) => typeof x.text === 'string' && x.text.trim() && x.at >= from);
  const hit = xs.filter((x) => askOnly(x.text));
  const qNo = xs.filter((x) => !askOnly(x.text) && askTags(x.text).some((t) => t.tag === 'q'));
  return { all: xs.length, hit, qNo, none: xs.length - hit.length - qNo.length, from: xs[0]?.at || '', to: xs.at(-1)?.at || '' };
}

if (import.meta.url === pathToFileURL(process.argv[1] || '').href) {
  const args = process.argv.slice(2);
  const opt = (k) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : undefined; };
  if (!opt('--in')) {
    console.error('쓰는 법: node tools/ask-count.mjs --in <받은 글 파일을 이어 붙인 파일> [--since "YYYY/MM/DD HH:MM:SS"] [--list]');
    process.exit(2);
  }
  const c = countOf(msgsOf(readFileSync(opt('--in'), 'utf8')), opt('--since') || '');
  console.log(`사용자 글 ${c.all}개(${c.from} ~ ${c.to}): 안내 ${c.hit.length} · 물음은 있지만 안 붙음 ${c.qNo.length} · 물음 없음 ${c.none}`);
  if (args.includes('--list')) {
    const line = (x) => `${x.at} ${x.text.replace(/\n/g, '⏎').slice(0, 80)}`;
    console.log('\n[안내 붙음: 헛걸림을 가림]');
    for (const x of c.hit) console.log(line(x));
    console.log('\n[물음은 있지만 안 붙음: 놓침을 가림]');
    for (const x of c.qNo) console.log(line(x));
  }
}
