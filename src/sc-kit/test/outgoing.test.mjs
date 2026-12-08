// 나가는 길: 세션의 진행 · 질문 · 결과 → 정돈된 슬랙 글(결과물 링크 버튼), 비밀값 · 너무 긴 글 거부, sc 도구, 밀린 글 따라잡기.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, writeFileSync, readFileSync, existsSync, realpathSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, sent, calls, resetSlack, msg, nextTs, OWNER, CHANNEL, CONDUCTOR, WORKER, NOTIFIER, WORK_DIR, ROOT, T } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const { P, writeJson, readJson, jsonFiles } = await import('../bot/lib/store.mjs');
const run = promisify(execFile);

let clock = Date.now();
globalThis.__scNow = () => clock;
let root;
beforeEach(async () => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  W.init();
  resetSlack();
  setOrca();
  clock = Date.now();
  root = msg();
  await W.onMessage(root);
  await W.deliverOnce();
  globalThis.__slackCalls = [];
});

let n = 0;
function say(sort, body, o = {}) {
  const id = (0xb000000000 + ++n).toString(16);
  // 지휘자 탭이 낸 것으로(다른 탭 글이 지휘자를 거치는 길은 thread.test.mjs · conductor.test.mjs 에서)
  writeJson(join(P.outbox(), `${clock}-${id}.json`), { id, kind: 'say', sort, thread: root.ts, body, tab: CONDUCTOR.handle, cwd: WORK_DIR, created: clock, ...o });
  return id;
}
const EM = String.fromCharCode(0x2014);

test('진행: 지휘자 탭 것도 슬랙에 안 올리고 진행 보기에만 쌓임(중간 보고 없음)', async () => {
  const id = say('progress', `키트 묶는 중 ${EM} 시험 통과`);
  assert.equal(await W.processOutbox(), 0);
  assert.equal(calls('chat.postMessage').length, 0);
  assert.equal(W.state().threads[root.ts].progress.length, 1);
  assert.ok(!W.state().threads[root.ts].progress[0].text.includes(EM), '긴 줄표는 바꿔 적음');
  const done = readJson(join(P.outboxDone(), `${id}.json`));
  assert.ok(done.ok);
  assert.match(done.quiet, /진행 글은 슬랙에 안 올리고/);
});

// 아래 셋은 알림 탭 글(결론 머리 · 답하는 법 · 첫 글 짧게를 봇이 붙임). 지휘자 탭 글은 지휘자가 쓴 그대로(thread.test.mjs)
const NT = { tab: NOTIFIER.handle };
test('결과: markdown 블록 · 결과물 링크 버튼 · 채널에는 안 뿌림 · 받음 글이 끝남으로', async () => {
  const md = ['키트 10판 수정 3을 냈어요.', '', '- 안내: https://claude.ai/code/artifact/11111111-2222-3333-4444-555555555555', '- PR: https://github.com/o/r/pull/42', '- 미리보기: https://kit-abc.vercel.app', '', '| 시험 | 결과 |', '|---|---|', '| e2e | 34/34 |'].join('\n');
  say('result', md, NT);
  await W.processOutbox();
  const c = calls('chat.postMessage')[0];
  assert.ok(!c.args.reply_broadcast, '스레드 답글을 채널에도 보내지 않음');
  assert.match(c.args.text, new RegExp(`^<@${OWNER}> 키트 10판 수정 3을 냈어요`), '알림 대체 글에 종류 말 없음(DESIGN 27)');
  assert.deepEqual(c.args.blocks[0], { type: 'section', text: { type: 'mrkdwn', text: `<@${OWNER}> *키트 10판 수정 3을 냈어요.*` } }, '사용자가 봐야 하는 댓글이라 보이는 블록 맨 위에 멘션 + 굵은 한 줄 결론(종류 칸 없음)');
  assert.match(c.args.blocks[1].elements[0].text, /^\d+월 \d+일 \d\d:\d\d에 보내신 글 「일 하나 해 줘」$/, '사용자 글로 시작한 스레드는 그 글 첫 줄을 작게');
  assert.equal(c.args.blocks[2].type, 'markdown');
  assert.doesNotMatch(c.args.blocks[2].text, /결과: |키트 10판 수정 3을 냈어요/, '결론 줄은 머리 줄에만');
  assert.match(c.args.text, /키트 10판 수정 3을 냈어요/);
  assert.match(c.args.blocks[2].text, /\[github\.com\/o\/r\/pull\/42\]\(https:\/\/github\.com\/o\/r\/pull\/42\)/, '맨 주소는 누르는 링크');
  assert.equal(calls('chat.postMessage').length, 1, '짧으면 한 글');
  const btns = c.args.blocks.at(-1).elements;
  assert.deepEqual(btns.map((b) => b.text.text), ['아티팩트 열기', 'PR #42', '배포 미리보기']);
  assert.ok(btns.every((b) => b.url.startsWith('https://')));
  assert.equal(W.state().threads[root.ts].status, 'done');
  assert.match(calls('chat.update').at(-1).args.text, /끝났어요/);
});

test('질문: 사용자 알림(멘션) · 상태가 답 기다림', async () => {
  say('question', '새 판 이름을 10판 수정 3 으로 할까요?', NT);
  await W.processOutbox();
  const c = calls('chat.postMessage')[0];
  assert.match(c.args.text, new RegExp(`^<@${OWNER}> 새 판 이름을 10판`), '알림 대체 글에 종류 말 없음(DESIGN 27)');
  assert.deepEqual(c.args.blocks[0].text, { type: 'mrkdwn', text: `<@${OWNER}> *새 판 이름을 10판 수정 3 으로 할까요?*` }, '멘션은 보이는 블록 안에도, 질문 첫 줄을 굵게');
  assert.match(c.args.blocks[2].text, /물어본 곳에 전해져요/, '답은 물어본 곳으로(지휘자가 물었으면 지휘자에게)');
  assert.equal(W.state().threads[root.ts].status, 'waiting');
  // 진행 글은 슬랙에 아예 안 올림
  const before = calls('chat.postMessage').length;
  say('progress', '시험 돌리는 중');
  await W.processOutbox();
  assert.equal(calls('chat.postMessage').length, before);
});

test('아주 긴 결과: 첫 글은 짧게(결론 · 버튼), 나머지는 아래 글로 나눠서, 어느 것도 채널에 안 뿌림', async () => {
  const md = Array.from({ length: 900 }, (_, i) => `- ${i}번째 줄: 이것저것 확인했어요 https://example.com/${i}`).join('\n').slice(0, 29000);
  say('result', md, NT);
  await W.processOutbox();
  const posts = calls('chat.postMessage');
  assert.ok(posts.length >= 4);
  assert.ok(posts.every((p) => p.args.blocks.find((b) => b.type === 'markdown').text.length <= 12000));
  assert.equal(posts.filter((p) => p.args.blocks.some((b) => b.type === 'actions')).length, 1);
  assert.ok(posts[0].args.blocks.some((b) => b.type === 'actions'), '버튼은 첫 글(폰에서 바로 누름)');
  assert.ok(posts[0].args.blocks.find((b) => b.type === 'markdown').text.length < 400, '첫 글은 짧음');
  assert.ok(posts.slice(1).every((p) => !JSON.stringify(p.args.blocks).includes('<@')), '멘션은 첫 글에만');
  assert.ok(posts.every((p) => !p.args.reply_broadcast), '채널에 안 뿌림');
  assert.match(posts[1].args.blocks[0].text, /^- 1번째 줄/, '결론 줄(0번째)은 첫 글로 갔고 이어진 글은 그다음부터');
});

test('비밀값 꼴 · 너무 긴 글 · 빈 글 · 모르는 스레드는 안 올리고 실패 칸으로', async () => {
  const ids = [
    say('note', '토큰은 ' + 'xo' + 'xb-1234567890-abcdefghijkl 이에요'),
    say('note', 'x'.repeat(30001)),
    say('note', '   '),
    say('note', '안녕', { thread: '1700000000.000001' }),
    say('shout', '모르는 종류'),
  ];
  await W.processOutbox();
  assert.equal(calls('chat.postMessage').length, 0);
  for (const id of ids) assert.ok(readJson(join(P.outboxFailed(), `${id}.json`))?.error, id);
  assert.match(readJson(join(P.outboxFailed(), `${ids[0]}.json`)).error, /비밀값/);
  assert.equal(jsonFiles(P.outbox()).length, 0);
});

test('슬랙이 잠깐 실패하면 대기열에 남겨 다음에 다시', async () => {
  globalThis.__slackFail = new Set(['chat.postMessage']);
  const id = say('note', '나중에라도 올라가야 함');
  await W.processOutbox();
  assert.equal(jsonFiles(P.outbox()).length, 1);
  globalThis.__slackFail = new Set();
  assert.equal(await W.processOutbox(), 0, '바로는 다시 안 함(잠깐 기다림)');
  clock += 61000;
  await W.processOutbox();
  assert.ok(readJson(join(P.outboxDone(), `${id}.json`)).ok);
});

const sc = (args, env = {}) =>
  run(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), ...args], { cwd: WORK_DIR, env: { ...process.env, ...env } }).then(
    (r) => ({ code: 0, out: r.stdout, err: r.stderr }),
    (e) => ({ code: e.code, out: e.stdout, err: e.stderr }),
  );

test('sc 도구: say 는 대기열에 쓰고, 비밀값 · 여러 줄 진행 · 모르는 스레드 · 탭 없는 ask 는 거부', async () => {
  let r = await sc(['say', root.ts, '--progress', '묶는 중']);
  assert.equal(r.code, 0);
  assert.match(r.out, /대기열에 둠/);
  assert.equal(jsonFiles(P.outbox()).length, 1);
  r = await sc(['say', root.ts, '--note', 'gh' + 'p_abcdefghijklmnopqrstuvwxyz0123456789 붙임']);
  assert.equal(r.code, 2);
  assert.match(r.err, /비밀값/);
  r = await sc(['say', root.ts, '--progress', '한 줄\n두 줄']);
  assert.equal(r.code, 2);
  r = await sc(['say', '1700000000.000001', '--note', '안녕']);
  assert.match(r.err, /봇이 모르는 스레드/);
  r = await sc(['ask', root.ts, '--what', 'main 에 올리기', '--cmd', 'git push origin main'], { ORCA_TERMINAL_HANDLE: '' });
  assert.match(r.err, /ORCA_TERMINAL_HANDLE/);
  assert.equal(jsonFiles(P.outbox()).length, 1, '거부된 것은 파일을 안 씀');
});

test('sc ask: 요청 파일(탭 · 폴더 · 명령) → 봇이 카드 → 결과 파일 경로', async () => {
  const r = await sc(['ask', root.ts, '--what', 'main 에 올리기', '--cmd', 'git push origin main', '--ttl', '30'], { ORCA_TERMINAL_HANDLE: WORKER.handle });
  assert.equal(r.code, 0, r.err);
  const [f] = jsonFiles(P.requests());
  const q = readJson(f);
  assert.equal(q.tab, WORKER.handle);
  assert.equal(q.cwd, realpathSync(WORK_DIR));
  // 윈도우는 C:/x 꼴(Git Bash 가 그대로 읽음)
  const cdDir = process.platform === 'win32' ? realpathSync(WORK_DIR).replace(/\\/g, '/') : realpathSync(WORK_DIR);
  assert.equal(q.cmd, `cd '${cdDir}' && git push origin main`, '지금 폴더로 가는 cd 를 붙여 승인');
  assert.match(r.out, /승인 뒤 실행할 글자/);
  assert.equal(q.expires - q.created, 30 * 60000);
  clock = q.created;
  assert.equal(await W.processRequests(), 1);
});

test('sc say --result: 파일을 읽어 올림, 봇이 받으면 링크를 찍음', async () => {
  const f = join(T, 'result.md');
  writeFileSync(f, '끝났어요. https://github.com/o/r/pull/9');
  const p = sc(['say', root.ts, '--result', f], { SC_WAIT_MS: '8000', ORCA_TERMINAL_HANDLE: CONDUCTOR.handle });
  // 봇이 도는 것처럼: 대기열에 파일이 생기면 처리. sc 가 끝날 때까지 기다림(4초로 정한 상한은 느린 PC 에서 흔들림)
  let ended = false;
  p.then(() => { ended = true; });
  while (!jsonFiles(P.outbox()).length && !ended) await new Promise((res) => setTimeout(res, 50));
  assert.equal(await W.processOutbox(), 1);
  const r = await p;
  assert.equal(r.code, 0, r.err);
  assert.match(r.out, /슬랙에 올림\(result\): https:\/\/example\.slack\.com/);
});

test('밀린 글 따라잡기: 꺼진 동안 온 새 글 · 아는 스레드 답글을 「늦게 받았어요」로', async () => {
  const late1 = { user: OWNER, ts: nextTs(), text: '꺼져 있을 때 보낸 일' };
  const botMsg = { user: 'UBOT', bot_id: 'B1', ts: nextTs(), text: '봇 글' };
  const other = { user: 'UOTHER0001', ts: nextTs(), text: '남의 글' };
  const reply = { user: OWNER, ts: nextTs(), thread_ts: root.ts, text: '꺼져 있을 때 단 답글' };
  globalThis.__slackHistory = [other, botMsg, late1]; // 슬랙은 새 글부터 줌
  globalThis.__slackReplies = { [root.ts]: [{ user: OWNER, ts: root.ts, text: '뿌리' }, reply] };
  clock = Math.round(Number(reply.ts) * 1000) + 30 * 60000;
  assert.equal(await W.catchup(), 2);
  const ack = calls('chat.postMessage').find((c) => c.args.thread_ts === late1.ts);
  assert.match(ack.args.text, /늦게 받았어요/);
  const doc = readFileSync(join(P.thread(late1.ts), 'in-001.md'), 'utf8');
  assert.match(doc, /봇이 꺼져 있던 동안 온 글/);
  assert.ok(existsSync(join(P.thread(root.ts), 'in-002.md')));
  assert.equal(await W.catchup(), 0, '두 번 돌려도 다시 안 받음');
  await W.deliverOnce();
  assert.match(sent().at(-1).text, /글 2개를 보냈어요/);
});

test('작업 끝 검토 고침: 본문 없이 머리 줄 · 링크 버튼뿐인 결과도 버튼이 거부되면 버튼 없이 올림, 코드 · 표로 시작하는 글은 머리로 떼지 않음', async () => {
  globalThis.__slackFailFn = (m, a) => (m === 'chat.postMessage' && a.blocks?.some((b) => b.type === 'actions') ? 'invalid_blocks' : '');
  const id = say('result', 'PR 을 올렸어요 https://github.com/o/r/pull/9');
  await W.processOutbox();
  globalThis.__slackFailFn = null;
  assert.ok(readJson(join(P.outboxDone(), `${id}.json`)).ok, '실패 칸으로 가지 않음');
  const last = calls('chat.postMessage').at(-1).args;
  assert.ok(last.blocks.length && !last.blocks.some((b) => b.type === 'actions'), '버튼 없이 머리 줄만');
  assert.match(last.blocks[0].text.text, /^<@UOWNER0001> \*PR 을 올렸어요/);
  // 코드 울타리로 시작: 머리 줄은 멘션만, 본문은 울타리 짝 그대로
  say('result', '```\nnpm test\n```\n끝났어요.');
  await W.processOutbox();
  const c = calls('chat.postMessage').at(-1).args;
  assert.equal(c.blocks[0].text.text, '<@UOWNER0001> ');
  assert.match(c.blocks.find((b) => b.type === 'markdown').text, /^```\nnpm test\n```\n+끝났어요\./);
});
