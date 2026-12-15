#!/usr/bin/env node
// 지난 기록을 새 사용자 몫 문에 다시 대 보는 도구. 슬랙 · 탭에는 아무것도 안 함.
//   node tools/replay-gate.mjs --notices <파일> --requests <파일> --questions <파일> [--cond-tab <지휘자 탭 번호 앞머리>] [--perms <봇 로그 줄 파일>] [--list]
//   파일은 봇 상태 폴더의 JSON 들을 「==> 경로 <==」 머리로 이어 붙인 것(head -n 99999 로 여러 파일을 찍은 꼴)이나 JSON 한 줄씩.
//   기록 자체는 저장소에 넣지 않는다(개인 · 업무 글이 있음). 결과는 숫자와 범주, --list 면 항목마다 첫 줄 40자
import { readFileSync } from 'node:fs';
import { askShareOf, noticeShareOf, userShareOf, yesNoOf } from '../bot/lib/voice.mjs';

const args = process.argv.slice(2);
const opt = (k) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : undefined; };
const LIST = args.includes('--list');

export function objsOf(text) {
  const s = String(text || '');
  if (/^==> .* <==$/m.test(s)) {
    const parts = s.split(/^==> .*? <==\n/m).slice(1);
    return parts.map((p) => { try { return JSON.parse(p); } catch { return null; } }).filter(Boolean);
  }
  return s.split('\n').filter((l) => l.trim()).map((l) => { try { return JSON.parse(l); } catch { return null; } }).filter(Boolean);
}
const first = (t, n = 40) => (String(t || '').split('\n').map((l) => l.replace(/[*#>`_-]/g, '').trim()).find(Boolean) || '').slice(0, n);
const count = (list) => list.reduce((m, x) => ((m[x] = (m[x] || 0) + 1), m), {});
const condTab = (title) => /지휘자/.test(title || '') && !/알림|당번/.test(title || '');

function notices(file) {
  // 사용자에게 올라간(ts 가 있는) 결정 · 할 일 · 위험
  const all = objsOf(readFileSync(file, 'utf8')).filter((o) => o.kind === 'notice' && o.ts && ['결정', '할 일', '위험'].includes(o.notice));
  const rows = all.map((o) => {
    const share = o.userShare === true ? '사용자 몫 표시(--user-share)' : noticeShareOf(o.notice, o.text);
    const btn = !share ? '' : o.notice === '결정' && yesNoOf(o.text) ? '예 · 아니오' : o.notice === '할 일' ? '했어요' : '';
    const oldBtn = o.notice === '결정' && yesNoOf(o.text);
    return { kind: o.notice, share, btn, oldBtn, line: first(o.text) };
  });
  const kept = rows.filter((r) => r.share);
  return {
    전: rows.length,
    뒤: kept.length,
    종류별: Object.fromEntries(['결정', '할 일', '위험'].map((k) => [k, `${rows.filter((r) => r.kind === k).length} → ${kept.filter((r) => r.kind === k).length}`])),
    남은_범주: count(kept.map((r) => (r.share === 'info' ? '알리기만 하는 위험' : r.share))),
    단추_전_사용자몫아님: rows.filter((r) => r.oldBtn && !r.share).length,
    단추_뒤: count(kept.filter((r) => r.btn).map((r) => r.btn)),
    ...(LIST ? { 되돌림: rows.filter((r) => !r.share).map((r) => `${r.kind} · ${r.line}`), 남음: kept.map((r) => `${r.kind} · ${r.share} · ${r.line}`) } : {}),
  };
}

function requests(file) {
  // 카드가 올라간 승인 요청
  const all = objsOf(readFileSync(file, 'utf8')).filter((o) => o.id && o.cardTs);
  const rows = all.map((o) => {
    const share = condTab(o.tabTitle) ? '지휘자 탭' : askShareOf({ cmd: o.cmd || '', what: o.what || '', detail: o.detail || '', cwd: o.cwd || '' });
    return { share, line: first(o.what), tab: o.tabTitle || '' };
  });
  const kept = rows.filter((r) => r.share);
  return {
    전: rows.length,
    뒤: kept.length,
    남은_범주: count(kept.map((r) => r.share)),
    ...(LIST ? { 되돌림: rows.filter((r) => !r.share).map((r) => r.line), 남음: kept.map((r) => `${r.share} · ${r.line}`) } : {}),
  };
}

function questions(file, condTab) {
  // 슬랙에 바로 올라간 질문(say question). 지휘자 탭 것(--cond-tab 으로 그 탭 번호 앞머리)과 다른 탭 것(받아 두기 전)을 나눔.
  //   새 길: 지휘자 탭 질문은 사용자 몫일 때만, 다른 탭 질문은 받아 두어 지휘자가 사용자 몫인 것만 다시 써 올림(지휘자 몫은 지휘자가 정함)
  const all = objsOf(readFileSync(file, 'utf8')).filter((o) => o.kind === 'say' && o.sort === 'question' && (o.ts || o.link || o.ok));
  const rows = all.map((o) => {
    const fromCond = !!condTab && String(o.tab || '').startsWith(condTab);
    const share = o.userShare === true ? '사용자 몫 표시(--user-share)' : userShareOf(o.body || '');
    return { fromCond, share, btn: yesNoOf(o.body || ''), line: first(o.body) };
  });
  const kept = rows.filter((r) => r.share);
  return {
    전: rows.length,
    '전_지휘자 탭 · 다른 탭': `${rows.filter((r) => r.fromCond).length} · ${rows.filter((r) => !r.fromCond).length}`,
    뒤: kept.length,
    남은_범주: count(kept.map((r) => r.share)),
    단추_전_사용자몫아님: rows.filter((r) => r.btn && !r.share).length,
    ...(LIST ? { 되돌림: rows.filter((r) => !r.share).map((r) => `${r.fromCond ? '지휘자' : '다른 탭'} · ${r.line}`), 남음: kept.map((r) => `${r.fromCond ? '지휘자' : '다른 탭'} · ${r.share} · ${r.line}`) } : {}),
  };
}

function perms(file, since) {
  // 봇 로그의 「허용 카드 올림」 줄(시각 ISO 앞머리). since 뒤 것만 「뒤」로
  const lines = readFileSync(file, 'utf8').split('\n').filter((l) => /허용 카드 올림/.test(l));
  const t = (l) => Date.parse(l.split(' ')[0]);
  return { 전: lines.length, '바뀐 뒤 올라간 것': lines.filter((l) => t(l) >= since).length };
}

const out = {};
if (opt('--notices')) out['알림판 결정 · 할 일 · 위험'] = notices(opt('--notices'));
if (opt('--requests')) out['승인 카드(sc ask)'] = requests(opt('--requests'));
if (opt('--questions')) out['질문'] = questions(opt('--questions'), opt('--cond-tab'));
if (opt('--perms')) out['허용 창 카드'] = perms(opt('--perms'), opt('--perm-since') ? Date.parse(opt('--perm-since')) : 0) // --perm-since 가 없으면 모두 「뒤」;
console.log(JSON.stringify(out, null, 2));
