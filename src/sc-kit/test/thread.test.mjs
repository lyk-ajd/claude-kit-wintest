// 2단계: 스레드 답글 다듬기 · 「어디까지 했어?」 기록 답 · 결과 글을 폰에서 읽기 좋게
//   · 지휘자가 골라 맡기기(맡김 한 줄 · 새 탭의 sc take) · 결과는 지휘자 검토를 통과한 뒤에.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, mkdirSync, writeFileSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { spawn, execFile } from 'node:child_process';
import { once } from 'node:events';
import { promisify } from 'node:util';
import { setOrca, sent, calls, resetSlack, msg, OWNER, CHANNEL, CONDUCTOR, WORKER, NOTIFIER, CONDUCTOR_DIR, WORK_DIR, BUSY, HOLD, IDLE, PS, ROOT, T } from './helpers.mjs';
import { conductorTabs } from '../bot/lib/orca.mjs';
const W = await import('../bot/worker.mjs');
const { P, STATE, writeJson, readJson, jsonFiles, bodyHash } = await import('../bot/lib/store.mjs');
const { splitResult } = await import('../bot/lib/text.mjs');
const { statusAsk, goalRow, ago } = await import('../bot/lib/report.mjs');
const run = promisify(execFile);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let clock = Date.now();
globalThis.__scNow = () => clock;
beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  rmSync(join(CONDUCTOR_DIR, 'docs'), { recursive: true, force: true });
  W.init();
  resetSlack();
  globalThis.__slackFailFn = null;
  setOrca();
  clock = Date.now();
});

let n = 0;
function outbox(o) {
  const id = (0xe000000000 + ++n).toString(16);
  writeJson(join(P.outbox(), `${Date.now() + n}-${id}.json`), { id, cwd: WORK_DIR, created: clock, ...o });
  return id;
}
const say = (ts, sort, body, tab = WORKER.handle) => outbox({ kind: 'say', sort, thread: ts, body, tab });
async function take(ts, tab = WORKER.handle) {
  outbox({ kind: 'take', thread: ts, tab });
  await W.processOutbox();
}
async function goal(text = '키트 새 판 내 줘') {
  const m = msg({ text });
  await W.onMessage(m);
  await W.deliverOnce();
  return m;
}
const click = (action, value, thread) =>
  W.onInteractive({ type: 'block_actions', user: { id: OWNER, team_id: 'T1' }, channel: { id: CHANNEL }, message: { ts: '1732400000.000001', thread_ts: thread }, actions: [{ action_id: action, value }] });
const posts = (re) => calls('chat.postMessage').filter((c) => re.test(c.args.text || ''));
// 결과 첫 글: 멘션 머리 + 블록이고 질문 · 카드 표시(예 · 아니오 단추 · 승인 단추 · 「물어본 곳」)가 없는 글. 알림 대체 글의 「결과」 머리는 12-08 에 없앰(DESIGN 27)
const notResult = (c) => /물어본 곳/.test(JSON.stringify(c.args.blocks || [])) || (c.args.blocks || []).some((b) => b.type === 'actions' && (b.elements || []).some((e) => !/^sc_link_/.test(e.action_id || '')));
const resultPosts = (ts) => calls('chat.postMessage').filter((c) => c.args.thread_ts === ts && c.args.blocks?.length && /^<@\w+> /.test(c.args.text || '') && !notResult(c));
// 보이는 글(머리 줄 섹션 · markdown 블록)을 한 글로
const shown = (p) => (p.args.blocks || []).map((b) => (b.type === 'markdown' ? b.text : b.type === 'section' ? b.text?.text : '')).filter(Boolean).join('\n');
// sc 도구를 실제로 돌리며, 봇이 도는 것처럼 그동안 대기열을 처리
async function sc(args, tab, cwd = WORK_DIR) {
  let done = false;
  const p = run(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), ...args], { cwd, env: { ...process.env, ORCA_TERMINAL_HANDLE: tab, SC_WAIT_MS: '8000' } }).then(
    (r) => ({ code: 0, out: r.stdout, err: r.stderr }),
    (x) => ({ code: x.code, out: x.stdout, err: x.stderr }),
  );
  p.finally(() => { done = true; });
  while (!done) {
    await W.processOutbox();
    await sleep(60);
  }
  return p;
}

test('물음 가르기 · 장부 줄 찾기: 진행을 묻는 짧은 말만 물음, 시키는 말 · 첨부 · 링크 · 긴 글은 일', () => {
  for (const s of ['어디까지 했어?', '어디까지 됐어', '진행 상황 알려줄래?', '지금 뭐 하고 있어?', '어떻게 돼가?', 'status', '다 됐어?', '언제 끝나?']) assert.ok(statusAsk(s), s);
  for (const s of ['어디까지 했는지 보고 PR 올려 줘', '다 됐어', '다 했어', '진행 상황 정리해서 문서로 만들어 줘', '키트 새 판 내 줘', '어디까지 했어?\n그리고 이것도', '어디까지 했는지 아주 자세하게 하나하나 빠짐없이 단계별로 정리해서 알려 줄 수 있을까?']) assert.ok(!statusAsk(s), s);
  assert.ok(!statusAsk('어디까지 했어?', { files: [{ id: 'F1' }] }), '첨부가 있으면 일');
  assert.ok(!statusAsk('어디까지 했어?', { urls: ['https://example.com'] }), '링크가 있으면 일');
  assert.ok(!statusAsk('얼마나 남았는지 모르겠어', { open: true }), '세션 질문에 답하는 글은 가로채지 않음');
  assert.ok(statusAsk('어디까지 했어?', { open: true }));
  // 첫 검토: 물음 꼴 + 시키는 말 · 멈추라는 말 · 다른 말이 붙으면 일(세션에 감)
  for (const s of ['어디까지 했어? 일단 중단해', '뭐 하고 있어? 운영 DB 는 건드리지 마', '지금 상태로는 배포하면 안 돼', '지금 상태로 커밋', '현재 상태 유지', '지금 상태 그대로 PR', '진척 없으면 다른 방법으로', '진행률 20% 넘으면 알려', '어떻게 돼 가는지 매시간 알려', '진행도 같이 봐', '멈추고 어디까지 했어?', '어디까지 했어? 그리고 로그 봐']) assert.ok(!statusAsk(s), s);
  for (const s of ['진행 상황 알려 줘', '얼마나 남았어?', '로그인 버그 어디까지 했어?', '지금 상태 어때?', '혹시 어디까지 했어요?', '어떻게 되고 있어?']) assert.ok(statusAsk(s), s);
  assert.equal(ago(clock - 30000, clock), '방금');
  assert.equal(ago(clock - 3 * 3600000, clock), '3시간 전');

  const f = join(T, 'goals-unit.md');
  writeFileSync(f, ['| 세션 | 끝 기준 | 다음 | 상태 |', '|---|---|---|---|', '| Terminal 1 | a | 이름 없는 탭 | 진행 |', '| 키트 세팅 - main | 시험 통과 | 설치 안내 쓰기 | 진행 |', `| 슬랙 1732400999.000100 | b | 스레드로 찾음 | 대기 |`].join('\n'));
  assert.equal(goalRow(f, { title: '키트 세팅 - main' }).next, '설치 안내 쓰기');
  assert.equal(goalRow(f, { ts: '1732400999.000100' }).next, '스레드로 찾음');
  assert.equal(goalRow(f, { title: 'Terminal 1' }), null, '이름 없는 탭으로는 찾지 않음');
  assert.equal(goalRow(join(T, '없는-파일.md'), { title: '키트 세팅 - main' }), null);
  // 「다음」 칸은 → 로 이어 붙인 칸이라 「다음:」 · 「남은 것:」 뒤나 끝 쪽을 보인다(첫 검토)
  const long = `11-20 기획 시작 → ${'가'.repeat(260)} → 내보내기는 사용자 몫`;
  writeFileSync(f, ['| 세션 | 다음 | 상태 |', '|---|---|---|', '| 앞 일 하나 | 11-20 시작 → 경우 표 확인. 다음: 사용자 PR 허락 → 시험 뒤 PR | 진행 |', `| 긴 칸 일 하나 | ${long} | 진행 |`].join('\n'));
  assert.equal(goalRow(f, { title: '앞 일 하나' }).next, '다음: 사용자 PR 허락 → 시험 뒤 PR');
  const nx = goalRow(f, { title: '긴 칸 일 하나' }).next;
  assert.ok(nx.startsWith('…') && nx.endsWith('내보내기는 사용자 몫') && nx.length === 220, nx.slice(0, 30));
});

test('스레드에서 「어디까지 했어?」: 세션을 깨우지 않고 기록 네 칸으로 답, 버튼을 누르면 그때 한 번만 넘김', async () => {
  const root = await goal();
  const before = sent().length;
  const q = msg({ thread_ts: root.ts, text: '어디까지 했어?' });
  assert.equal(await W.onMessage(q), 'status');
  await W.deliverOnce();
  assert.equal(sent().length, before, '탭에 아무것도 넣지 않음');
  assert.equal(calls('reactions.add').length, 0);
  const a = calls('chat.postMessage').at(-1);
  assert.equal(a.args.thread_ts, root.ts);
  const body = a.args.blocks[0].text.text;
  for (const h of ['• 세션: ', '• 마지막으로 한 것', '• 다음 할 것', '• 막힌 것']) assert.ok(body.includes(h), h);
  assert.match(body, /^\*지휘자가 하는 중이에요\.\*\n• 세션: 쉬는 중, 마지막 활동 \d+분 전/, '굵은 한 줄 결론 → 불릿(굵은 칸 이름 없이)');
  assert.match(body, /• 다음 할 것: 기록에 없음/);
  const btn = a.args.blocks.at(-1).elements[0];
  assert.equal(btn.action_id, 'sc_forward');
  assert.equal(btn.text.text, '지휘자에게 물어보기');
  assert.equal(await click('sc_forward', btn.value, root.ts), 'forwarded');
  await W.deliverOnce();
  assert.equal(sent().length, before + 1);
  assert.match(sent().at(-1).text, /덧붙였어요/);
  assert.ok(sent().at(-1).text.includes('in-002.md'));
  assert.match(calls('chat.update').at(-1).args.blocks.at(-1).elements[0].text, /지휘자에게 보냈어요\(\d\d:\d\d\)/);
  assert.equal(calls('chat.update').at(-1).args.blocks.some((b) => b.type === 'actions'), false, '버튼은 사라짐');
  assert.equal(await click('sc_forward', btn.value, root.ts), 'already');
  await W.deliverOnce();
  assert.equal(sent().length, before + 1, '두 번 눌러도 한 번만');
  // 안 누른 물음은 일주일 뒤 잊는다
  await W.onMessage(msg({ thread_ts: root.ts, text: '진행 상황은?' }));
  assert.equal(Object.keys(W.state().held).length, 1);
  W.cleanup(clock + 8 * 86400000);
  assert.equal(Object.keys(W.state().held).length, 0);
});

test('채널 새 글로 「지금 뭐 하고 있어?」: 하는 일 목록(누르는 제목)으로 답하고, 버튼을 누르면 새 일로 지휘자에게', async () => {
  const a = await goal('키트 새 판 내 줘');
  await goal('지난주 회의록 정리해 줘');
  const before = sent().length;
  const q = msg({ text: '지금 뭐 하고 있어?' });
  assert.equal(await W.onMessage(q), 'status');
  await W.deliverOnce();
  assert.equal(sent().length, before);
  const p = calls('chat.postMessage').at(-1);
  assert.equal(p.args.thread_ts, q.ts);
  const body = p.args.blocks[0].text.text;
  assert.match(body, /^\*지금 하는 일이 2개예요\.\*/);
  assert.ok(body.includes(`<https://example.slack.com/archives/${CHANNEL}/p${a.ts.replace('.', '')}|키트 새 판 내 줘>`), '제목은 그 스레드로 가는 링크');
  assert.ok(!body.includes('지금 뭐 하고 있어'), '물음 자신은 목록에 없음');
  assert.equal(W.state().threads[q.ts].status, 'asked');
  const btn = p.args.blocks.at(-1).elements[0];
  assert.equal(btn.text.text, '지휘자에게 새 일로 보내기');
  assert.equal(await click('sc_forward', btn.value, q.ts), 'forwarded');
  await W.deliverOnce();
  assert.match(sent().at(-1).text, /새 일을 보냈어요/);
  assert.ok(sent().at(-1).text.includes(join(q.ts, 'in-001.md')));
  assert.equal(W.state().threads[q.ts].status, 'working');
});

test('기록 답: 맡은 세션 상태 · 진행(기록만 남은 것은 봇 말로) · 지휘자 기록 다음 · 받아 둔 질문 · 결과, 세션 이름 · 세션 말은 안 보임', async () => {
  const root = await goal();
  await take(root.ts);
  say(root.ts, 'progress', '시험 고치는 중');
  say(root.ts, 'question', '어느 판으로 낼까요?');
  await W.processOutbox();
  mkdirSync(join(CONDUCTOR_DIR, 'docs'), { recursive: true });
  writeFileSync(join(CONDUCTOR_DIR, 'docs', 'goals.md'), ['## 2. 목표', '', '| 세션 | 사용자 목표(원문 · 날짜) | 끝 기준 | 다음 | 더블체크 | 상태 |', '|---|---|---|---|---|---|', '| 다른 일 | x | y | 다른 다음 | - | 진행 |', `| 키트 (슬랙 ${root.ts}) | 키트 새 판 | 시험 통과 | 시험 고친 뒤 PR | 1바퀴 | 진행 |`].join('\n'));
  assert.equal(await W.onMessage(msg({ thread_ts: root.ts, text: '어디까지 했어?' })), 'status');
  let body = calls('chat.postMessage').at(-1).args.blocks[0].text.text;
  assert.match(body, /^\*맡은 세션이 .+\*\n• 세션: 일하는 중, 마지막 활동 \d+분 전/);
  assert.match(body, /◦ \d\d:\d\d 맡은 세션이 일하는 중이에요\(자세한 진행은 지휘자가 갖고 있어요\)/, '슬랙에 안 올린 진행은 그 말 대신 봇 말로(작업 끝 검토)');
  assert.doesNotMatch(body, /시험 고치는 중/);
  assert.doesNotMatch(body, /일하는 세션|세션 마지막 말|시험 56개/, '세션 이름 · 세션이 쓴 말은 안 보임');
  assert.match(body, /• 다음 할 것: 지휘자 기록: 시험 고친 뒤 PR \(상태 진행\)/);
  assert.match(body, /여쭤볼 것이 생겨 지휘자가 보고 있어요/);
  assert.equal(calls('chat.postMessage').at(-1).args.blocks.at(-1).elements[0].text.text, '지휘자에게 물어보기');
  // 결과를 받아 두었으면 막힌 것에, 진행에 개발 말이 섞이면 그 줄은 가림
  say(root.ts, 'result', '첫 판 결과예요.');
  await W.processOutbox();
  // 예전에 슬랙에 올라간 진행 기록(이제 진행 글은 올리지 않지만 남은 기록은 기록 답에 나옴): 개발 말이 섞이면 가림
  W.state().threads[root.ts].progress.push({ at: (globalThis.__scNow?.() ?? Date.now()) + 1, text: 'bot/worker.mjs 고치는 중' });
  await W.onMessage(msg({ thread_ts: root.ts, text: '진행 상황은?' }));
  body = calls('chat.postMessage').at(-1).args.blocks[0].text.text;
  assert.match(body, /결과가 나와 지휘자가 보고 있어요/);
  assert.match(body, /진행 기록이 있어요\(개발 말이 섞여 여기엔 안 보여요/);
  assert.ok(!body.includes('worker.mjs'));
  // 지휘자 기록 칸에 개발 말이 있으면 그 칸도 가림
  writeFileSync(join(CONDUCTOR_DIR, 'docs', 'goals.md'), ['## 2. 목표', '', '| 세션 | 사용자 목표(원문 · 날짜) | 끝 기준 | 다음 | 더블체크 | 상태 |', '|---|---|---|---|---|---|', `| 키트 (슬랙 ${root.ts}) | 키트 새 판 | 시험 통과 | \`sc pass\` 뒤 커밋 a1b2c3d4e5 | 1바퀴 | 진행 |`].join('\n'));
  await W.onMessage(msg({ thread_ts: root.ts, text: '진행 상황은?' }));
  body = calls('chat.postMessage').at(-1).args.blocks[0].text.text;
  assert.match(body, /• 다음 할 것: 지휘자 기록에 있어요\(개발 말이 섞여/);
  assert.ok(!body.includes('a1b2c3d4e5'));
  // 답하면(물음이 아닌 글) 맡긴 뒤에도 지휘자에게
  assert.equal(await W.onMessage(msg({ thread_ts: root.ts, text: '2판으로 내 줘' })), 'reply');
  await W.deliverOnce();
  assert.equal(sent().at(-1).handle, CONDUCTOR.handle);
});

test('지휘자 탭에 창이 떠 있으면(맡긴 뒤에도 답글은 지휘자에게): 30초 넘으면 받았다는 것과 언제 넘어가는지 한 줄, 더 오면 그 줄을 고치고, 넘기면 「전했어요」, 두 번 넘기지 않음', async () => {
  const root = await goal();
  await take(root.ts);
  setOrca({ screens: { [CONDUCTOR.handle]: HOLD } });
  await W.onMessage(msg({ thread_ts: root.ts, text: '아 그리고 이것도' }));
  await W.deliverOnce();
  const notes = () => posts(/^받았어요\(덧붙인 글/);
  assert.equal(notes().length, 0, '30초 안에는 안 씀');
  clock += 31000;
  await W.deliverOnce();
  assert.equal(notes().length, 1);
  assert.equal(notes()[0].args.text, '받았어요(덧붙인 글 1개).\n지휘자 탭에 허용 창이나 질문 창이 떠 있어, 닫히면 바로 넘겨요.', '세션 이름 없음');
  await W.deliverOnce();
  assert.equal(calls('chat.update').filter((c) => /덧붙인 글/.test(c.args.text)).length, 0, '같으면 고치지 않음');
  await W.onMessage(msg({ thread_ts: root.ts, text: '하나 더' }));
  await W.deliverOnce();
  assert.equal(notes().length, 1, '새 줄 없이 그 줄을 고침');
  const up = calls('chat.update').at(-1);
  assert.match(up.args.text, /^받았어요\(덧붙인 글 2개\)/);
  assert.equal(up.args.ts, W.state().threads[root.ts].wait.ts);
  clock += 25 * 60000;
  await W.deliverOnce();
  assert.match(calls('chat.update').at(-1).args.text, /20분 넘게 기다리는 중이에요\.\s24시간이 지나면 그만두고 알려요\./);
  setOrca({ screens: { [CONDUCTOR.handle]: IDLE } });
  await W.deliverOnce();
  assert.equal(sent().length, 1, '두 글을 한 줄로');
  assert.equal(sent()[0].handle, CONDUCTOR.handle);
  assert.ok(sent()[0].text.includes('in-002.md') && sent()[0].text.includes('in-003.md'));
  assert.match(calls('chat.update').at(-1).args.text, /^지휘자에게 덧붙인 글 2개를 전했어요\(\d\d:\d\d\)\.$/);
  assert.equal(W.state().threads[root.ts].wait, null);
  await W.deliverOnce();
  assert.equal(sent().length, 1, '같은 답글이 두 번 넘어가지 않음');
});

test('넣는 중에 꺼졌던 줄은 다시 넣지 않고 알림, 받아 처리하다 오류가 나면 다시 보내 달라고 알리고 같은 글은 또 받지 않음', async () => {
  const root = msg();
  await W.onMessage(root);
  W.state().queue[0].sending = clock;
  await W.deliverOnce();
  assert.equal(sent().length, 0);
  assert.equal(W.state().queue.length, 0);
  assert.equal(posts(/들어갔는지 확인하지 못했어요/).length, 1);
  const bad = msg({ files: { slice() { throw new Error('시험 오류'); } } });
  assert.equal(await W.onMessage(bad), 'error');
  assert.equal(posts(/처리하다 오류가 나 넘기지 못했어요/).length, 1);
  assert.equal(await W.onMessage(bad), 'dup');
  assert.equal(W.state().queue.length, 0);
});

test('긴 결과(알림 탭): 첫 글은 굵은 결론 · 사용자 할 일 · 버튼만, 자세한 것은 아래 글로 이어서, 채널에는 안 뿌림(맨 주소는 누르는 링크). 지휘자 탭 글은 쓴 그대로', async () => {
  const root = await goal();
  const body = ['## 결과', '', '결론: 키트 11판을 냈어요.', '', '## 결과물', '- PR: https://github.com/o/r/pull/7', '', '## 확인한 것', ...Array.from({ length: 60 }, (_, i) => `- ${i}번째 시험 통과`), '', '## 사용자 할 일', '- 슬랙 앱 설치 예 누르기', '', '## 남은 위험', '- 없음'].join('\n');
  say(root.ts, 'result', body, NOTIFIER.handle);
  assert.equal(await W.processOutbox(), 1);
  const ps = calls('chat.postMessage').filter((c) => c.args.thread_ts === root.ts && c.args.blocks?.some((b) => b.type === 'markdown'));
  assert.equal(ps.length, 2);
  const [head, rest] = ps.map((p) => p.args.blocks.find((b) => b.type === 'markdown').text);
  assert.equal(ps[0].args.blocks[0].text.text, '<@UOWNER0001> *키트 11판을 냈어요.*', '결론은 머리 줄 굵은 한 문장(「결과:」 머리말 없이)');
  assert.equal(head, '**사용자 할 일**\n- 슬랙 앱 설치 예 누르기\n\n_자세한 보고는 아래 글에 이어서 있어요._');
  assert.match(ps[0].args.text, /^<@UOWNER0001> (?:[^:\n]+: )?키트 11판을 냈어요\./);
  assert.ok(ps.every((p) => !p.args.reply_broadcast), '채널에 안 뿌림');
  assert.ok(ps[0].args.blocks.some((b) => b.type === 'actions'), '버튼은 첫 글');
  assert.ok(!rest.includes('사용자 할 일') && !rest.includes('결론:'));
  assert.match(rest, /- PR: \[github\.com\/o\/r\/pull\/7\]\(https:\/\/github\.com\/o\/r\/pull\/7\)/);
  const th = W.state().threads[root.ts];
  assert.equal(th.result.line, '키트 11판을 냈어요.');
  assert.match(th.result.link, /^https:\/\/example\.slack\.com\//);
  await W.onMessage(msg({ thread_ts: root.ts, text: '어디까지 했어?' }));
  assert.match(calls('chat.postMessage').at(-1).args.blocks[0].text.text, /결과 올림: 키트 11판을 냈어요\.\s<https:\/\/example\.slack\.com\/[^|]+\|보기>/);
  // 지휘자 탭이 같은 글을 내면 Orca 에서 쓴 그대로(결론 머리 · 칸 옮기기 없이, 자세한 내용도 숨기지 않음)
  const r2 = await goal('다른 일');
  const mine = '키트 11판을 냈어요.\n\n## 확인한 것\n- 시험 다 통과\n\n## 자세한 내용\n- 고친 곳 셋';
  say(r2.ts, 'result', mine, CONDUCTOR.handle);
  assert.equal(await W.processOutbox(), 1);
  const cp = resultPosts(r2.ts);
  assert.equal(cp.length, 1, '한 글');
  assert.equal(cp[0].args.blocks[0].text.text, '<@UOWNER0001> *키트 11판을 냈어요.*', '첫 줄은 굵은 머리 줄로');
  assert.equal(cp[0].args.blocks.find((b) => b.type === 'markdown').text, '**확인한 것**\n- 시험 다 통과\n\n**자세한 내용**\n- 고친 곳 셋', '제목은 슬랙이 못 그려 굵은 줄로만');
});

const passFor = (ts, rid, body, tab = CONDUCTOR.handle) => outbox({ kind: 'pass', thread: ts, tab, result: rid, hash: bodyHash(body) });
// 지휘자가 받아 둔 글을 자기 말로 다시 써서 올림(sc pass <스레드> <글 번호> --as <글>)
const asFor = (ts, rid, body, tab = CONDUCTOR.handle, sort = 'result') => outbox({ kind: 'say', sort, thread: ts, body, tab, as: rid });

test('결과는 지휘자 검토 뒤에: 받아 두고 → 같은 글을 고쳐 내면 마지막 것만 → 지휘자가 자기 말로 다시 쓴 글(--as)이 바로 올라가고 그 글은 닫힘, 다음 결과는 다시 검토, 직접 올려도 다른 받아 둔 글은 남음', async () => {
  const root = await goal();
  await take(root.ts);
  const first = say(root.ts, 'result', '첫 판 결과예요.');
  await W.processOutbox();
  assert.equal(resultPosts(root.ts).length, 0, '아직 안 올림');
  assert.equal(posts(/지휘자 검토를 거쳐 올라와요/).length, 0, '「검토를 거쳐」 줄은 슬랙에 안 씀');
  assert.equal(W.state().threads[root.ts].heldResult.id, first);
  await W.deliverOnce();
  const line = sent().at(-1);
  assert.equal(line.handle, CONDUCTOR.handle, '지휘자 탭에 한 줄');
  assert.match(line.text, new RegExp(`「일하는 세션」 탭이 사용자에게 보낼 결과 글을 냈어요\\(스레드 ${root.ts.replace('.', '\\.')}, 글 ${first}\\)`));
  assert.match(line.text, /sc show .+sc pass /);
  await W.processOutbox();
  // 결론 줄이 같으면 같은 글을 고쳐 낸 것(다른 글은 쌓음: held.test.mjs)
  const second = say(root.ts, 'result', '첫 판 결과예요.\n\n- 고친 곳 하나');
  await W.processOutbox();
  assert.match(readJson(join(P.outboxFailed(), `${first}.json`)).error, new RegExp(`같은 글을 고쳐 다시 낸 결과 ${second} 로 바뀜`));
  await W.deliverOnce();
  assert.ok(sent().at(-1).text.includes(`글 ${second}`), '고쳐 내면 새 번호로 한 줄 더');
  assert.ok(sent().at(-1).text.includes(`같은 탭이 앞서 낸 결과 글 ${first} 는 같은 글을 고쳐 낸 것이라 닫았어요`));
  // 남의 탭 · 받아 둔 적 없는 번호 · 이미 닫힌 글 대신으로는 안 올라감, 세션 글을 그대로 올리던 옛 통과는 없어짐
  const bad = asFor(root.ts, second, '지휘자 말로 쓴 결과예요.', WORKER.handle);
  const none = asFor(root.ts, 'ffffffffff', '지휘자 말로 쓴 결과예요.');
  const old = asFor(root.ts, first, '지휘자 말로 쓴 결과예요.');
  const raw = passFor(root.ts, second, '고친 결과예요.');
  await W.processOutbox();
  assert.match(readJson(join(P.outboxFailed(), `${bad}.json`)).error, /지휘자 탭의 질문 · 결과만/);
  assert.match(readJson(join(P.outboxFailed(), `${none}.json`)).error, /받아 둔 글 ffffffffff 가 없어요/);
  assert.match(readJson(join(P.outboxFailed(), `${old}.json`)).error, /받아 둔 글 \w+ 가 없어요/);
  assert.match(readJson(join(P.outboxFailed(), `${raw}.json`)).error, /그대로 통과는 없어졌어요/);
  assert.equal(resultPosts(root.ts).length, 0);
  assert.ok(jsonFiles(P.outbox()).some((x) => readJson(x).id === second), '받아 둔 글은 그대로 남음');
  asFor(root.ts, second, '지휘자가 다시 쓴 결과예요.');
  await W.processOutbox();
  const rp = resultPosts(root.ts);
  assert.equal(rp.length, 1, '지휘자 글이 바로(세션을 다시 깨우지 않음)');
  assert.equal(shown(rp[0]), '<@UOWNER0001> *지휘자가 다시 쓴 결과예요.*', '지휘자가 쓴 그대로(첫 줄은 굵은 머리 줄)');
  assert.match(readJson(join(P.outboxFailed(), `${second}.json`)).error, /지휘자가 자기 말로 다시 써서 올려/, '받아 둔 세션 글은 닫힘');
  const th = W.state().threads[root.ts];
  assert.equal(th.status, 'done');
  assert.equal(th.heldResult, null);
  const third = say(root.ts, 'result', '덧붙인 결과예요.');
  await W.processOutbox();
  assert.equal(resultPosts(root.ts).length, 1, '다음 결과는 다시 검토(통과는 그 결과 하나에만)');
  // 지휘자가 고쳐 직접 낸 결과는 바로 올라가지만, 그때 받아 둔 결과는 닫지 않음(다른 일의 결과가 검토 전에 빠지지 않게).
  //   필요 없으면 지휘자가 sc close --item 으로 닫고, 그대로 두면 24시간 뒤 닫힘(슬랙에는 안 씀)
  say(root.ts, 'result', '지휘자가 고쳐 직접 낸 결과예요.', CONDUCTOR.handle);
  await W.processOutbox();
  assert.equal(resultPosts(root.ts).length, 2);
  assert.ok(jsonFiles(P.outbox()).some((x) => readJson(x).id === third), '받아 둔 결과는 그대로');
  assert.equal(W.state().threads[root.ts].heldResult.id, third);
  clock += 25 * 3600000;
  await W.processOutbox();
  assert.match(readJson(join(P.outboxFailed(), `${third}.json`)).error, /지휘자 통과 없이 24시간이 지나 안 올림/);
  assert.equal(jsonFiles(P.outbox()).length, 0);
  assert.equal(W.state().threads[root.ts].heldResult, null);
  assert.equal(posts(/지휘자 검토를 통과하지 못해/).length, 0);
});

test('결과 검토 문 경계: 한 차례에 지휘자 글 · 새 결과가 함께 와도 지휘자 글만, 24시간, Orca 목록을 못 읽으면 다시 봄, 목록에 없는 번호 · 제목이 다른 탭은 지휘자 아님', async () => {
  const root = await goal();
  await take(root.ts);
  const v1 = say(root.ts, 'result', '첫 판이에요.');
  await W.processOutbox();
  asFor(root.ts, v1, '지휘자가 쓴 첫 판이에요.');
  const v2 = say(root.ts, 'result', '둘째 판이에요.');
  await W.processOutbox();
  const rp = resultPosts(root.ts);
  assert.equal(rp.length, 1);
  assert.match(shown(rp[0]), /지휘자가 쓴 첫 판이에요/);
  assert.equal(W.state().threads[root.ts].heldResult.id, v2, '둘째 판은 다시 검토를 기다림');
  clock += 25 * 3600000;
  await W.processOutbox();
  assert.equal(posts(/지휘자 검토를 통과하지 못해/).length, 0, '못 올린 것도 슬랙에 안 씀(지휘자 쪽 기록에만)');
  assert.match(readJson(join(P.outboxFailed(), `${v2}.json`)).error, /지휘자 통과 없이 24시간이 지나 안 올림/);
  assert.equal(W.state().threads[root.ts].heldResult, null);
  assert.equal(jsonFiles(P.outbox()).length, 0);

  // Orca 목록을 못 읽으면 지휘자 결과도 받아 둔다고 알리지 않고 다음에 다시(첫 검토)
  const r2 = await goal('다른 일');
  // 위에서 지휘자 글을 올려 봇이 지휘자 탭을 기억함: 처음 보는 탭인 꼴로 지움(본 적 있는 지휘자 탭은 목록을 못 읽어도 7일 동안 지휘자로 봄)
  delete W.state().speakers[CONDUCTOR.handle];
  delete W.state().conductors[CONDUCTOR.handle];
  setOrca({ failList: true });
  assert.equal(await conductorTabs({ worktree: CONDUCTOR_DIR }), null, '목록을 못 읽으면 모름');
  say(r2.ts, 'result', '지휘자 결과예요.', CONDUCTOR.handle);
  await W.processOutbox();
  assert.equal(resultPosts(r2.ts).length, 0);
  assert.equal(posts(/지휘자 검토를 거쳐/).filter((c) => c.args.thread_ts === r2.ts).length, 0);
  assert.equal(W.state().threads[r2.ts].heldResult || null, null);
  setOrca();
  clock += 20000;
  await W.processOutbox();
  assert.equal(resultPosts(r2.ts).length, 1, '읽히면 바로');

  // 설정에 지휘자 탭 제목이 있으면 같은 폴더의 다른 제목 탭은 지휘자 아님 · 목록에 없는 번호(Orca 다시 켬)도 아님
  const cfgFile = join(process.env.SC_HOME, 'config.json');
  const cfg = JSON.parse(readFileSync(cfgFile, 'utf8'));
  const SECOND = { ...CONDUCTOR, handle: 'term_conductor02', title: 'claude-agents 둘째' };
  try {
    writeFileSync(cfgFile, JSON.stringify({ ...cfg, conductor: { ...cfg.conductor, title: CONDUCTOR.title } }));
    W.init();
    setOrca({ terminals: [CONDUCTOR, SECOND, WORKER] });
    // 점검의 「지휘자 탭 찾음」: 제목 없이는 그 폴더 탭 둘 다, 제목이 있으면 한 곳(설치 뒤 확인)
    assert.equal((await conductorTabs({ worktree: CONDUCTOR_DIR, title: '' })).length, 2);
    assert.equal((await conductorTabs({ worktree: CONDUCTOR_DIR, title: CONDUCTOR.title })).length, 1);
    const r3 = await goal('셋째 일');
    const s1 = say(r3.ts, 'result', '둘째 탭 결과예요.', SECOND.handle);
    await W.processOutbox();
    assert.equal(resultPosts(r3.ts).length, 0, '제목이 다른 탭 결과는 받아 둠');
    const p2 = asFor(r3.ts, s1, '둘째 탭이 쓴 글이에요.', SECOND.handle);
    const p3 = asFor(r3.ts, s1, '없는 탭이 쓴 글이에요.', 'term_gone0000001');
    await W.processOutbox();
    assert.match(readJson(join(P.outboxFailed(), `${p2}.json`)).error, /지휘자 탭의 질문 · 결과만/);
    assert.match(readJson(join(P.outboxFailed(), `${p3}.json`)).error, /지휘자 탭의 질문 · 결과만/);
    say(r3.ts, 'result', '번호가 바뀐 탭 결과예요.', 'term_gone0000001');
    await W.processOutbox();
    assert.equal(resultPosts(r3.ts).length, 0, '목록에 없는 번호의 결과도 받아 둠');
    const s3 = W.state().threads[r3.ts].heldResult.id;
    asFor(r3.ts, s3, '지휘자가 쓴 결과예요.');
    await W.processOutbox();
    assert.equal(resultPosts(r3.ts).length, 1);
  } finally {
    writeFileSync(cfgFile, JSON.stringify(cfg));
    W.init();
  }
});

test('sc 도구: 맡은 세션의 --result · --question 은 「받아 둠」, --progress · --note 는 기록만, sc show 는 세션 글 그대로, 지휘자 탭의 sc pass --as 로 지휘자 글이 올라감, 다른 탭 · 없는 글 · --as 없음은 거부', async () => {
  const root = await goal();
  await take(root.ts);
  let r = await sc(['pass', root.ts], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.equal(r.code, 1);
  assert.match(r.err, /받아 둔 질문 · 결과 글이 없음/);
  const f = join(T, 'result-thread.md');
  writeFileSync(f, '키트 12판을 냈어요.\n\n- PR: https://github.com/o/r/pull/12');
  r = await sc(['say', root.ts, '--result', f], WORKER.handle);
  assert.equal(r.code, 0, r.err);
  assert.match(r.out, /^받아 둠: 결과 글은 지휘자를 거쳐 사용자에게 가요/);
  const rid = r.out.trim().split(': ').at(-1);
  assert.match(rid, /^[0-9a-f]{10}$/);
  writeFileSync(f, '세션이 나중에 고친 파일(올라가지 않음)');
  const asf = join(T, 'as-thread.md');
  writeFileSync(asf, '키트 12판을 냈어요. 지휘자가 다시 썼어요.');
  r = await sc(['pass', root.ts, rid, '--as', asf], WORKER.handle);
  assert.equal(r.code, 1);
  assert.match(r.err, /지휘자 탭의 질문 · 결과만/);
  r = await sc(['pass', root.ts], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.equal(r.code, 1);
  assert.match(r.err, /글 번호를 함께 넣으세요/, '번호 없이 하나뿐인 것을 고르지 않음(둘째 검토)');
  // 진행 · 메모는 슬랙에 안 올리고 기록에만, 질문은 받아 둠
  const before = calls('chat.postMessage').length;
  r = await sc(['say', root.ts, '--progress', '사진 고르는 중'], WORKER.handle);
  assert.match(r.out, /^봇 기록에만 남김\(슬랙에는 안 올림/);
  r = await sc(['say', root.ts, '--note', '사진은 열두 장이에요.'], WORKER.handle);
  assert.match(r.out, /^봇 기록에만 남김/);
  r = await sc(['say', root.ts, '--question', '사진을 밝게 고칠까요?'], WORKER.handle);
  assert.match(r.out, /^받아 둠: 질문 글은 지휘자를 거쳐 사용자에게 가요/);
  const qid = r.out.trim().split(': ').at(-1);
  assert.equal(calls('chat.postMessage').length, before, '슬랙에는 아무것도 안 올라감');
  r = await sc(['show', root.ts], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.match(r.out, /최근 진행:\n {2}\d\d:\d\d 사진 고르는 중/);
  assert.match(r.out, /메모\(슬랙에 안 올림\):\n {2}\d\d:\d\d 사진은 열두 장이에요\./);
  assert.match(r.out, new RegExp(`질문 ${qid} \\(\\d\\d:\\d\\d, 받아 둠, \\d+자\\) -----\\n사진을 밝게 고칠까요\\?`));
  r = await sc(['pass', root.ts, qid], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.equal(r.code, 1);
  assert.match(r.err, /올라가는 글은 지휘자 말로 써요/, '세션 글을 그대로 올리지 않음');
  const qf = join(T, 'as-question.md');
  writeFileSync(qf, '사진을 조금 밝게 고칠까요?');
  r = await sc(['pass', root.ts, qid, '--as', qf, '--user-share'], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.equal(r.code, 0, r.err);
  assert.match(r.out, new RegExp(`^지휘자 글로 슬랙에 올림\\(질문 ${qid} 「사진을 밝게 고칠까요\\?」 대신`));
  const qp = calls('chat.postMessage').filter((c) => c.args.thread_ts === root.ts).at(-1);
  assert.match(qp.args.text, /^<@\w+> (?:[^:\n]+: )?사진을 조금 밝게 고칠까요\?/);
  assert.equal(W.state().threads[root.ts].heldQuestion, null);
  r = await sc(['show', root.ts], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.match(r.out, new RegExp(`결과 ${rid} \\(\\d\\d:\\d\\d, 받아 둠, \\d+자\\)`));
  assert.ok(r.out.includes('키트 12판을 냈어요.\n\n- PR: https://github.com/o/r/pull/12'), '올라갈 글 그대로');
  r = await sc(['pass', root.ts, 'ffffffffff'], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.equal(r.code, 1);
  assert.match(r.err, /글 ffffffffff 가 없음/);
  r = await sc(['pass', root.ts, rid, '--as', asf], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.equal(r.code, 0, r.err);
  assert.match(r.out, new RegExp(`^지휘자 글로 슬랙에 올림\\(결과 ${rid} 「키트 12판을 냈어요\\.」 대신`));
  const rp = resultPosts(root.ts);
  assert.equal(rp.length, 1);
  assert.equal(shown(rp[0]), '<@UOWNER0001> *키트 12판을 냈어요. 지휘자가 다시 썼어요.*', '지휘자가 쓴 글이 그대로(줄 나누기 없이 첫 줄 전체가 굵은 머리 줄, 지휘자 탭 글과 같게)');
  assert.ok(readJson(join(P.outboxFailed(), `${rid}.json`)), '세션 글은 닫힘');
});

test('둘째 검토 고침: 결과 파일에 세션이 넣은 통과 칸은 믿지 않음, 올리던 지휘자 글은 새 결과가 와도 끝까지, 새 결과는 지휘자 글이 다 올라가도 남음', async () => {
  const root = await goal();
  await take(root.ts);
  const forged = say(root.ts, 'result', '검토 안 받은 결과예요.');
  const f = jsonFiles(P.outbox()).find((x) => readJson(x).id === forged);
  writeJson(f, { ...readJson(f), passed: { at: clock, by: CONDUCTOR.handle } });
  await W.processOutbox();
  assert.equal(resultPosts(root.ts).length, 0, '파일의 passed 칸으로는 안 올라감');
  // 긴 결과를 통과시켰는데 이어지는 조각이 슬랙 속도 제한에 걸림 → 그 사이 새 결과가 와도 닫지 않고 끝까지 올림
  const long = ['결론: 긴 결과예요.', '', ...Array.from({ length: 60 }, (_, i) => `- ${i}번째 줄 ${'나'.repeat(300)}`)].join('\n');
  const A = say(root.ts, 'result', long);
  await W.processOutbox();
  globalThis.__slackFailFn = (m, a) => (m === 'chat.postMessage' && a.text === '(이어서)' ? 'ratelimited' : '');
  const A2 = asFor(root.ts, A, long);
  await W.processOutbox();
  assert.equal(resultPosts(root.ts).filter((c) => /긴 결과예요/.test(c.args.text || '')).length, 1, '첫 조각은 올라감');
  const B = say(root.ts, 'result', '그 뒤에 낸 결과예요.');
  await W.processOutbox();
  assert.ok(jsonFiles(P.outbox()).some((x) => readJson(x).id === A2), '올리던 지휘자 글은 닫지 않음');
  globalThis.__slackFailFn = null;
  clock += 70000;
  await W.processOutbox();
  assert.ok(readJson(join(P.outboxDone(), `${A2}.json`))?.ok, '지휘자 글은 끝까지 올라감');
  assert.ok(readJson(join(P.outboxFailed(), `${A}.json`)), '받아 둔 세션 글 A 는 닫힘');
  assert.ok(jsonFiles(P.outbox()).some((x) => readJson(x).id === B), '지휘자 글보다 뒤에 낸 B 는 남아 검토를 기다림');
  assert.equal(Object.keys(W.state().passed).length, 0, '올린 뒤 통과 기록은 지움');
});

test('첫 검토 고침: 기록 답의 개인정보 꼴은 뺌, 물음 답을 못 올리면 지휘자에게 넘김, 탭 제목 글자는 슬랙에 안 나감, 잠깐 오류면 기다림 줄을 다시 고침', async () => {
  const root = await goal();
  await take(root.ts);
  const MAIL = ['a', 'b.com'].join('@'); // 정리 검사가 메일 꼴로 잡지 않게 나눠 씀
  for (const last of [`고객 ${MAIL} 주문 취소했어요`, '카드 4111111111111111 결제 취소', '+82 10-1234-5678 로 연락', '비밀번호는 abcd1234 로 바꿈', '010 1234 5678 고객', '4111-1111-1111-1111 확인']) {
    W.state().threads[root.ts].progress.push({ at: (globalThis.__scNow?.() ?? Date.now()) + 1, text: last }); // 예전에 슬랙에 올라간 진행 기록(다른 탭 진행 · 이제의 진행은 기록 답에 그 말이 아예 안 보임)
    await W.onMessage(msg({ thread_ts: root.ts, text: '어디까지 했어?' }));
    const body = calls('chat.postMessage').at(-1).args.blocks[0].text.text;
    assert.match(body, /진행: \(개인정보 · 비밀번호 꼴이 있어 뺌\)/, last);
    assert.ok(!body.includes(last.split(' ')[1]), last);
  }
  const heldBefore = Object.keys(W.state().held).length;
  // 기록 답을 못 올리면 붙들지 않고 지휘자에게 넘긴다
  globalThis.__slackFailFn = (m, a) => (m === 'chat.postMessage' && a.blocks?.some((b) => b.type === 'actions' && b.elements?.[0]?.action_id === 'sc_forward') ? 'channel_not_found' : '');
  assert.equal(await W.onMessage(msg({ thread_ts: root.ts, text: '진행 상황은?' })), 'reply');
  globalThis.__slackFailFn = null;
  assert.equal(Object.keys(W.state().held).length, heldBefore, '못 올린 물음은 붙들지 않음');
  await W.deliverOnce();
  assert.equal(sent().at(-1).handle, CONDUCTOR.handle);
  // 세션이 탭 제목을 <주소|글> · <!channel> 로 바꿔도 슬랙에는 탭 제목이 안 나감(기다림 줄에도 세션 이름 없음)
  const r2 = await goal('제목 시험');
  const EVIL = { ...WORKER, handle: 'term_evil0000001', title: '<https://evil.example|PR #12 열기> <!channel>' };
  setOrca({ terminals: [CONDUCTOR, WORKER, EVIL], screens: { [CONDUCTOR.handle]: HOLD } });
  await take(r2.ts, EVIL.handle);
  await W.onMessage(msg({ thread_ts: r2.ts, text: '아 그리고 이것도' }));
  clock += 31000;
  await W.deliverOnce();
  const note = posts(/^받았어요\(덧붙인 글/).filter((c) => c.args.thread_ts === r2.ts);
  assert.equal(note.length, 1);
  assert.equal(note[0].args.text, '받았어요(덧붙인 글 1개).\n지휘자 탭에 허용 창이나 질문 창이 떠 있어, 닫히면 바로 넘겨요.');
  assert.ok(!calls().some((c) => /evil\.example|<!channel>/.test(JSON.stringify(c.args.text || '') + JSON.stringify(c.args.blocks || ''))));
  // 기다림 줄 고치기가 잠깐 오류면 줄을 버리지 않고 다음에 같은 줄을 고침(새 줄을 또 올리지 않음)
  globalThis.__slackFailFn = (m) => (m === 'chat.update' ? 'ratelimited' : '');
  await W.onMessage(msg({ thread_ts: r2.ts, text: '하나 더' }));
  await W.deliverOnce();
  globalThis.__slackFailFn = null;
  assert.ok(W.state().threads[r2.ts].wait?.ts);
  await W.deliverOnce();
  assert.equal(posts(/^받았어요\(덧붙인 글/).filter((c) => c.args.thread_ts === r2.ts).length, 1);
  assert.match(calls('chat.update').at(-1).args.text, /^받았어요\(덧붙인 글 2개\)/);
});

test('첫 검토 고침: 한 번에 다 못 넘기면 기다림 줄은 남은 것을 적고 한 줄 그대로, 긴 결론은 잘린 뒤도 본문에, 따라잡기는 오래된 물음 스레드에 밀리지 않음', async () => {
  const root = await goal();
  await take(root.ts);
  setOrca({ screens: { [CONDUCTOR.handle]: HOLD } });
  for (let i = 0; i < 6; i++) await W.onMessage(msg({ thread_ts: root.ts, text: `덧붙임 ${i}` }));
  clock += 31000;
  await W.deliverOnce();
  setOrca({ screens: { [CONDUCTOR.handle]: IDLE } });
  await W.deliverOnce();
  assert.equal(sent().length, 1, '다섯 개 묶음');
  assert.match(calls('chat.update').at(-1).args.text, /^지휘자에게 덧붙인 글 5개를 전했어요\(\d\d:\d\d\)\.\s남은 덧붙인 글 1개도 이어서 전할게요\.$/);
  assert.ok(W.state().threads[root.ts].wait, '줄을 계속 씀');
  await W.deliverOnce();
  assert.equal(sent().length, 2);
  assert.match(calls('chat.update').at(-1).args.text, /^지휘자에게 덧붙인 글 1개를 전했어요\(\d\d:\d\d\)\.$/);
  assert.equal(W.state().threads[root.ts].wait, null);
  assert.equal(posts(/^받았어요\(덧붙인 글/).filter((c) => c.args.thread_ts === root.ts).length, 1, '기다림 줄은 하나');

  const longLine = '가'.repeat(260);
  const sp = splitResult(`${longLine}\n\n본문 한 줄`);
  assert.ok(sp.head.startsWith(`**${'가'.repeat(199)}…**`));
  assert.ok(sp.head.includes(longLine), '잘린 결론도 본문에 통째로');

  // 오래된 물음 스레드 31개가 있어도 하는 일 스레드의 밀린 답글을 찾는다
  const st = W.state();
  st.threads[root.ts].created = clock - 10 * 86400000;
  for (let i = 0; i < 31; i++) {
    const ts = `${1732300000 + i}.000100`;
    st.threads[ts] = { ts, created: clock - 2 * 86400000, status: 'asked', owner: '', ownerTitle: '', n: 1, ackTs: '', lastReply: ts, progress: [], title: '', link: '' };
  }
  await W.catchup();
  assert.ok(calls('conversations.replies').some((c) => c.args.ts === root.ts));
  assert.ok(!calls('conversations.replies').some((c) => c.args.ts === '1732300000.000100'), '하루 지난 물음 스레드는 안 봄');
});

test('지휘자가 골라 맡김: 고정 줄 · 하는 법에 고르는 순서, 맡김은 봇 기록용 sc take(슬랙엔 맡김 말 · 세션 이름 없이), 그 뒤 답글도 지휘자에게', async () => {
  const root = msg({ text: '새 앱 하나 만들어 줘' });
  await W.onMessage(root);
  await W.deliverOnce();
  assert.match(sent().at(-1).text, /맞는 프로젝트 · 세션을 골라 맡기세요\(짧은 답만 직접\)/);
  const doc = readFileSync(join(P.thread(root.ts), 'in-001.md'), 'utf8');
  assert.match(doc, /그 일을 하던 세션 → 주인 프로젝트\(탭이 닫혔으면 연다\) → 새 워크트리 → 새 프로젝트/);
  assert.match(doc, /맡기는 첫 지시 맨 앞에 `take` 를 넣는다\(봇 기록용, 슬랙에는 안 올라감\)\.\s맡겼다는 말 · 세션 이름은 슬랙에 쓰지 않는다/);
  assert.match(doc, /슬랙은 사용자와 지휘자의 1:1 대화다/);
  assert.ok(doc.includes(`take ${root.ts}`) && doc.includes(`pass ${root.ts}`) && doc.includes(`show ${root.ts}`));
  // 지휘자가 새 프로젝트 · 워크트리를 만들고 연 새 탭: 첫 지시 맨 앞의 sc take
  const NEW_DIR = join(T, 'orca', 'projects', 'new-app');
  mkdirSync(NEW_DIR, { recursive: true });
  const NEW = { ...WORKER, handle: 'term_newapp00001', worktreePath: NEW_DIR, title: 'new-app - 첫 워크트리' };
  setOrca({ terminals: [CONDUCTOR, WORKER, NEW] });
  const r = await sc(['take', root.ts], NEW.handle, NEW_DIR);
  assert.equal(r.code, 0, r.err);
  const th = W.state().threads[root.ts];
  assert.equal(th.owner, NEW.handle);
  assert.equal(th.ownerTitle, 'new-app - 첫 워크트리');
  assert.match(calls('chat.update').at(-1).args.text, /^맡아서 하고 있어요\(\d\d:\d\d\)\.\s끝나면 이 스레드로 알려 드려요\.$/, '받음 글만 고침(세션 이름 없이)');
  assert.ok(!calls().some((c) => /new-app/.test(JSON.stringify(c.args.text || '') + JSON.stringify(c.args.blocks || ''))), '세션 이름은 슬랙에 안 나감');
  await W.onMessage(msg({ thread_ts: root.ts, text: '색은 파란색으로' }));
  await W.deliverOnce();
  assert.equal(sent().at(-1).handle, CONDUCTOR.handle);
  const d2 = readFileSync(join(P.thread(root.ts), 'in-002.md'), 'utf8');
  assert.match(d2, /지금 맡은 탭: 「new-app - 첫 워크트리」, 번호 term_newapp00001/);
});

test('워커는 하나만: 남은 번호가 worker.mjs 면 멈추고, 다른 프로그램 · 죽은 번호면 이어서', async () => {
  const f = join(STATE(), 'worker.pid');
  const keep = ['-e', 'setTimeout(() => {}, 120000)']; // 끝에서 끔. 느린 PC 에서 판정 전에 저절로 끝나지 않게 넉넉히(전에는 20초)
  const twin = spawn(process.execPath, [...keep, join(T, 'x', 'bot', 'worker.mjs')], { stdio: 'ignore' });
  const other = spawn(process.execPath, keep, { stdio: 'ignore' });
  const near = spawn(process.execPath, [...keep, 'worker.mjs'], { stdio: 'ignore', cwd: T });
  try {
    // 자식이 뜰 때까지 기다림(짧게 정한 잠깐 기다림은 바쁜 PC 에서 흔들림). 'spawn' 은 프로그램이 바뀐 뒤 옴
    await Promise.all([twin, other, near].map((c) => once(c, 'spawn')));
    writeFileSync(f, `${twin.pid}\n`);
    assert.equal(W.otherWorker(), twin.pid);
    writeFileSync(f, `${near.pid}\n`);
    assert.equal(W.otherWorker(), near.pid, 'bot 폴더에서 node worker.mjs 로 켠 것도');
    writeFileSync(f, `${other.pid}\n`);
    assert.equal(W.otherWorker(), 0, '다른 프로그램이 번호를 다시 씀');
    assert.equal(readFileSync(f, 'utf8').trim(), String(process.pid));
    writeFileSync(f, '999999\n');
    assert.equal(W.otherWorker(), 0, '죽은 번호');
  } finally {
    twin.kill();
    other.kill();
    near.kill();
  }
});

test('설치 때 지휘자 탭 제목: 설정 파일이 이미 있어도 제목만 바꾸고 다른 칸은 그대로(작업 끝 검토)', async () => {
  const cfgFile = join(process.env.SC_HOME, 'config.json');
  const before = readFileSync(cfgFile, 'utf8');
  try {
    assert.equal(W.setConductorTitle('  지휘자 '), 0);
    const c = JSON.parse(readFileSync(cfgFile, 'utf8'));
    assert.equal(c.conductor.title, '지휘자');
    assert.equal(c.channel, JSON.parse(before).channel);
    assert.equal(c.conductor.worktree, JSON.parse(before).conductor.worktree);
    if (process.platform !== 'win32') assert.equal(statSync(cfgFile).mode & 0o777, 0o600);
    assert.equal(W.setConductorTitle(''), 0);
    assert.equal(JSON.parse(readFileSync(cfgFile, 'utf8')).conductor.title, '');
  } finally {
    writeFileSync(cfgFile, before);
    W.init();
  }
});

test('윈도우 trash(봇 상태 폴더 안): 옮긴 지 7일 지난 것만 지우고 다른 이름은 둠', () => {
  const d = join(T, 'purge-trash');
  rmSync(d, { recursive: true, force: true });
  mkdirSync(d, { recursive: true });
  const at = Date.now();
  const old = `slack-conductor-x-${at - 8 * 86400000}`;
  const young = `slack-conductor-y-${at - 86400000}`;
  mkdirSync(join(d, old));
  writeFileSync(join(d, old, 'a.json'), '{}');
  writeFileSync(join(d, young), 'x');
  writeFileSync(join(d, 'other'), 'x');
  assert.equal(W.purgeTrash(at, d), 1);
  assert.deepEqual(readdirSync(d).sort(), ['other', young].sort());
});
