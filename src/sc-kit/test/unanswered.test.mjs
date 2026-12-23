// 답이 안 올라간 사용자 글을 지휘자에게 알림(DESIGN 36). 
//   글마다 한 번만, 답이 하나라도 올라가면 안 울림, 고맙다는 말 · 버튼 누름 · 닫힌 대화는 뺌, 잠든 동안은 안 셈.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, writeFileSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { setOrca, sent, calls, resetSlack, msg, OWNER, CHANNEL, CONDUCTOR, CONDUCTOR_DIR, WORKER, NOTIFIER, WORK_DIR, HOLD } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const { P, writeJson, readJson } = await import('../bot/lib/store.mjs');
const { noReply } = await import('../bot/lib/unanswered.mjs');
const MIN = 60000;
const CONF = join(process.env.SC_HOME, 'config.json');
const base = { ...JSON.parse(readFileSync(CONF, 'utf8')), verbatim: true }; // 실제 설치본처럼 원문 스위치를 켬

let clock = Date.now();
globalThis.__scNow = () => clock;
beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  writeFileSync(CONF, JSON.stringify(base));
  W.init();
  resetSlack();
  globalThis.__slackFailFn = null;
  setOrca();
  clock = Math.max(Date.now(), clock + 120000);
  W.watchUnanswered();
});
const st = () => W.state();
let n = 0;
function outbox(o) {
  const id = (0xe000000000 + ++n).toString(16);
  writeJson(join(P.outbox(), `${Date.now() + n}-${id}.json`), { id, cwd: WORK_DIR, created: clock, ...o });
  return id;
}
// 봇처럼 30초마다 확인하며 시간을 보냄
async function pass(min) {
  for (const end = clock + min * MIN; clock < end;) {
    clock = Math.min(end, clock + 30000);
    W.watchUnanswered();
  }
  for (let i = 0; i < 6 && st().queue.length; i++) await W.deliverOnce();
}
async function write(text, ts) {
  const m = msg({ text, ...(ts ? { thread_ts: ts } : {}) });
  await W.onMessage(m);
  await W.deliverOnce();
  return m.ts;
}
const note = async (ts, body, tab = CONDUCTOR.handle) => { const id = outbox({ kind: 'say', sort: 'note', thread: ts, body, tab }); await W.processOutbox(); return id; };
const alerts = () => sent().filter((l) => /답이 없어요\(스레드/.test(l.text));

test('6분이 지나도록 답이 없으면 지휘자 탭에 한 줄(스레드 · 글 번호 · 첫 줄 · 넘긴 시각 · 파일), 한 번만, 슬랙에는 아무것도 안 올림', async () => {
  const ts = await write('접지정 화면 언제 볼 수 있어?\n둘째 줄');
  const posts = calls().length;
  await pass(5.5);
  assert.equal(alerts().length, 0);
  await pass(1);
  const [a, ...more] = alerts();
  assert.equal(more.length, 0);
  assert.equal(a.handle, CONDUCTOR.handle);
  assert.match(a.text, /^\[슬랙 지휘 봇\] 사용자가 슬랙에 쓴 글에 6분 넘게 답이 없어요/);
  for (const w of [ts, '1번째 글 「접지정 화면 언제 볼 수 있어?」', '이 탭으로 넘김', '.md']) assert.ok(a.text.includes(w), w);
  assert.ok(!a.text.includes('둘째 줄'));
  assert.equal(calls().length, posts);
  await pass(60);
  assert.equal(alerts().length, 1);
  // 새 글을 쓰면 그 글로 다시 한 번(앞 글은 다시 안 적음)
  await write('왜 대답 안 해?', ts);
  await pass(7);
  assert.equal(alerts().length, 2);
  assert.match(alerts()[1].text, /2번째 글 「왜 대답 안 해\?」/);
  assert.doesNotMatch(alerts()[1].text, /1번째 글/);
});

test('답이 하나 올라가면 앞 글은 모두 답한 것: 지휘자 메모 · 결과 · 알림판 답 글 · 승인 카드 어느 것이든', async () => {
  const ways = {
    메모: (ts) => note(ts, '지금 고치고 있어요.'),
    결과: async (ts) => { outbox({ kind: 'say', sort: 'result', thread: ts, body: '**다 고쳤어요**\n\n직접 하실 일은 없어요.', tab: CONDUCTOR.handle }); await W.processOutbox(); },
    알림판: async (ts) => { outbox({ kind: 'notice', notice: '답', thread: ts, text: '오늘 저녁에 보실 수 있어요', tab: CONDUCTOR.handle }); await W.processOutbox(); },
    카드: async (ts) => {
      const id = (0xf000000000 + ++n).toString(16);
      writeJson(join(P.requests(), `${id}.json`), { id, status: 'pending', thread: ts, tab: WORKER.handle, what: '운영에 올리기', cmd: `cd '${WORK_DIR}' && ls`, cwd: WORK_DIR, home: WORK_DIR, created: clock, expires: clock + 12 * 60 * MIN, detail: '' });
      await W.processRequests();
      assert.ok(st().cards[id], '카드가 오름');
    },
  };
  for (const [name, way] of Object.entries(ways)) {
    const ts = await write(`${name} 일 해 줘`);
    await pass(1);
    await write('색도 바꿔 줘', ts);
    await pass(1);
    assert.equal(Object.values(st().unanswered).filter((u) => u.thread === ts).length, 2, name);
    await way(ts);
    assert.equal(Object.values(st().unanswered).filter((u) => u.thread === ts).length, 0, name);
    await pass(10);
    assert.equal(alerts().length, 0, name);
  }
});

test('답으로 치지 않는 것: 진행 기록 · 받아 둔 결과 · 다른 대화의 답 · 글을 넘기자마자(6초 안) 올라간 앞 글의 답', async () => {
  const ts = await write('화면 고쳐 줘');
  const other = await write('다른 일 해 줘');
  await pass(1);
  outbox({ kind: 'say', sort: 'progress', thread: ts, body: '시험 도는 중', tab: CONDUCTOR.handle });
  await W.processOutbox();
  await note(other, '다른 일은 다 했어요.');
  assert.equal(Object.values(st().unanswered).filter((u) => u.thread === ts).length, 1);
  await write('아 그리고 색도', ts);
  clock += 2000;
  await note(ts, '화면은 고쳤어요.');
  assert.deepEqual(Object.values(st().unanswered).map((u) => u.n), [2], '앞 글만 답함');
  await pass(7);
  assert.equal(alerts().length, 1);
  assert.match(alerts()[0].text, /2번째 글 「아 그리고 색도」/);
});

test('맡은 세션이 결과를 내 지휘자가 보는 중이면 그때부터 다시 셈', async () => {
  const ts = await write('목록 고쳐 줘');
  outbox({ kind: 'take', thread: ts, tab: WORKER.handle });
  await W.processOutbox();
  await pass(5);
  const id = outbox({ kind: 'say', sort: 'result', thread: ts, body: '**목록을 고쳤어요**\n\n직접 하실 일은 없어요.', tab: WORKER.handle });
  await W.processOutbox();
  assert.ok(st().threads[ts].heldResult, `받아 둠 ${id}`);
  await pass(5);
  assert.equal(alerts().length, 0);
  await pass(2);
  assert.equal(alerts().length, 1);
});

test('같은 대화의 밀린 글은 한 줄로, 물어본 세션 탭으로 간 글은 그 탭 이름을 적음', async () => {
  const ts = await write('배포 준비해 줘');
  await pass(1);
  await note(ts, '준비하고 있어요.');
  const id = (0xf100000000 + ++n).toString(16);
  writeJson(join(P.requests(), `${id}.json`), { id, status: 'pending', thread: ts, tab: WORKER.handle, what: '운영에 올리기', cmd: `cd '${WORK_DIR}' && ls`, cwd: WORK_DIR, home: WORK_DIR, created: clock, expires: clock + 12 * 60 * MIN, detail: '' });
  await W.processRequests();
  await pass(1);
  await write('이거 올리면 손님 화면도 바뀌어?', ts);
  assert.ok(sent().some((l) => l.handle === WORKER.handle), '카드를 낸 탭으로 감');
  await pass(2);
  await write('급해', ts);
  await pass(8);
  assert.equal(alerts().length, 1);
  const { text, handle } = alerts()[0];
  assert.equal(handle, CONDUCTOR.handle);
  assert.match(text, /2번째 글 「이거 올리면 손님 화면도 바뀌어\?」\(\d\d:\d\d에 「일하는 세션」 탭으로 넘김\)/);
  assert.match(text, /3번째 글 「급해」/);
});

test('빼는 것: 고맙다는 말 · 이모지, 버튼 누름, 글을 넘긴 뒤 닫힌 대화', async () => {
  const ts = await write('목록 고쳐 줘');
  await pass(1);
  await note(ts, '고쳤어요.');
  await pass(1);
  await write('고마워!', ts);
  await write('👍', ts);
  assert.deepEqual(st().unanswered, {});
  outbox({ kind: 'say', sort: 'question', thread: ts, body: '운영에도 올릴까요?', tab: CONDUCTOR.handle, userShare: true });
  await W.processOutbox();
  const yn = st().threads[ts].yn;
  const before = sent().length;
  assert.ok(yn, '예 · 아니오 버튼이 붙음');
  assert.equal(await W.onInteractive({ type: 'block_actions', user: { id: OWNER, team_id: 'T1' }, channel: { id: CHANNEL }, message: { ts: yn.ts, thread_ts: ts }, actions: [{ action_id: 'sc_yn_yes', value: yn.id }] }), 'yes');
  await pass(0.5);
  assert.equal(sent().length, before + 1, '누름은 탭에 넘어감');
  assert.deepEqual(st().unanswered, {});
  await pass(10);
  assert.equal(alerts().length, 0);
  await write('다음 주에 다시 볼게', ts);
  await pass(2);
  st().threads[ts].status = 'done';
  st().threads[ts].closedAt = clock;
  await pass(10);
  assert.equal(alerts().length, 0);
  assert.deepEqual(st().unanswered, {});
});

test('맥이 잠들었거나 봇이 꺼져 있던 동안은 세지 않음', async () => {
  await write('화면 고쳐 줘');
  await pass(2);
  clock += 120 * MIN;
  assert.equal(W.watchUnanswered(), 0);
  await pass(5);
  assert.equal(alerts().length, 0);
  await pass(1.5);
  assert.equal(alerts().length, 1);
  const ts2 = await write('둘째 일 해 줘');
  await pass(2);
  W.init();
  clock += 30 * MIN;
  assert.equal(W.watchUnanswered(), 0, '다시 켠 직후');
  await pass(7);
  assert.equal(alerts().length, 2);
  assert.ok(alerts()[1].text.includes(ts2));
});

test('알림 줄이 탭에 들어가기 전에 답이 올라가면 버림', async () => {
  const ts = await write('화면 고쳐 줘');
  setOrca({ screens: { [CONDUCTOR.handle]: HOLD } });
  await pass(7);
  assert.equal(st().queue.filter((x) => x.kind === 'unanswered').length, 1);
  await note(ts, '지금 고치고 있어요.');
  setOrca();
  await pass(1);
  assert.equal(alerts().length, 0);
  assert.equal(st().queue.length, 0);
  assert.match(readFileSync(P.log(), 'utf8'), /답이 올라간 답 없는 글 알림 버림/);
});

test('답을 냈는데 아직 못 올라간 동안(슬랙 오류)은 기다렸다가, 올라가면 안 울림', async () => {
  const ts = await write('화면 고쳐 줘');
  await pass(3);
  globalThis.__slackFailFn = (m) => (m === 'chat.postMessage' ? 'service_unavailable' : '');
  await note(ts, '고쳤어요.');
  assert.equal(calls('chat.postMessage').filter((c) => /고쳤어요/.test(JSON.stringify(c.args))).length > 0, true);
  await pass(6);
  assert.equal(alerts().length, 0);
  globalThis.__slackFailFn = null;
  clock += 20 * MIN;
  await W.processOutbox();
  await pass(8);
  assert.equal(alerts().length, 0);
});

test('「승인 요청 다시 받기」를 눌렀는데 새 카드도 답도 없으면 그것도 알림', async () => {
  const ts = await write('배포해 줘');
  await pass(1);
  const id = (0xf200000000 + ++n).toString(16);
  writeJson(join(P.requests(), `${id}.json`), { id, status: 'pending', thread: ts, tab: WORKER.handle, what: '운영에 올리기', cmd: `cd '${WORK_DIR}' && ls`, cwd: WORK_DIR, home: WORK_DIR, created: clock, expires: clock + 60 * MIN, detail: '' });
  await W.processRequests();
  clock += 61 * MIN;
  await W.processRequests();
  W.watchUnanswered();
  assert.equal(await W.onInteractive({ type: 'block_actions', user: { id: OWNER, team_id: 'T1' }, channel: { id: CHANNEL }, message: { ts: st().expired[id].cardTs }, actions: [{ action_id: 'sc_again', value: id }] }), 'again');
  await W.deliverOnce();
  await pass(7);
  assert.equal(alerts().length, 1);
  assert.match(alerts()[0].text, /승인 요청 다시 받기: 운영에 올리기/);
});

test('원문 스위치를 끄면 알림 줄에 사용자 글자를 넣지 않음(번호 · 파일만)', async () => {
  writeFileSync(CONF, JSON.stringify({ ...base, verbatim: false }));
  W.init();
  W.watchUnanswered();
  await write('비밀스러운 색 바꿔 줘');
  await pass(7);
  assert.equal(alerts().length, 1);
  assert.ok(!alerts()[0].text.includes('비밀스러운'), alerts()[0].text);
  assert.match(alerts()[0].text, /번째 글\(\d\d:\d\d에 이 탭으로 넘김\)/);
});

test('이어 연 대화를 지휘자가 다시 이어도(앞 대화는 닫힘) 답이 없으면 알림. 끝 대화를 닫으면 안 알림', async () => {
  for (const shut of [false, true]) {
    const ts = await write(`이어진 글 ${shut}`);
    const to = await write(`이어 받을 대화 ${shut}`);
    delete st().unanswered[`${to}-1`];
    const a = st().threads[ts];
    // carryLink 가 넘기며 적는 것과 같음
    Object.assign(a, { carry: { ts: to, day: '2026-12-22' }, status: 'done', resultAt: clock + 1000, closedAt: clock + 1000 });
    if (shut) Object.assign(st().threads[to], { status: 'done', resultAt: clock + 1000, closedAt: clock + 1000 });
    await pass(7);
    assert.equal(alerts().filter((l) => l.text.includes(`이어진 글 ${shut}`)).length, shut ? 0 : 1);
  }
});

test('탭에 넣는 중 봇이 꺼져 들어갔는지 모르는 글, 24시간 못 넘겨 포기한 글도 답이 없으면 알림(어떻게 됐는지 적음)', async () => {
  await W.onMessage(msg({ text: '꺼진 글 고쳐 줘' }));
  st().queue[0].sending = clock;
  writeJson(P.bot(), st());
  W.init();
  W.watchUnanswered();
  await W.deliverOnce();
  await pass(7);
  assert.equal(alerts().length, 1);
  assert.match(alerts()[0].text, /「꺼진 글 고쳐 줘」\(\d\d:\d\d에 이 탭으로 넘기려 했는데 넣는 중 봇이 꺼져 들어갔는지 모름\)/);
  setOrca({ screens: { [CONDUCTOR.handle]: HOLD } });
  await W.onMessage(msg({ text: '막힌 글 고쳐 줘' }));
  await W.deliverOnce();
  clock += 24 * 60 * MIN + MIN;
  await W.deliverOnce();
  setOrca();
  W.watchUnanswered();
  await pass(7);
  assert.match(alerts().at(-1).text, /「막힌 글 고쳐 줘」\([^)]*24시간 동안 못 넘김\)/);
});

test('설정으로 끄기 · 분 바꾸기, 오래된 기록 정리', async () => {
  writeFileSync(CONF, JSON.stringify({ ...base, unansweredMin: 0 }));
  W.init();
  await write('화면 고쳐 줘');
  assert.deepEqual(st().unanswered, {}, '껐으면 적지도 않음');
  await pass(30);
  assert.equal(alerts().length, 0);
  assert.deepEqual(st().unanswered, {});
  // 켜 둔 동안 적힌 글이 있어도 끄면 바로 조용함
  writeFileSync(CONF, JSON.stringify(base));
  W.init();
  W.watchUnanswered();
  await write('끄기 전에 쓴 글 고쳐 줘');
  assert.equal(Object.keys(st().unanswered).length, 1);
  writeJson(P.bot(), st());
  writeFileSync(CONF, JSON.stringify({ ...base, unansweredMin: 0 }));
  W.init();
  await pass(30);
  assert.equal(alerts().length, 0);
  assert.deepEqual(st().unanswered, {});
  writeFileSync(CONF, JSON.stringify({ ...base, unansweredMin: 15 }));
  W.init();
  W.watchUnanswered();
  await write('둘째 화면 고쳐 줘');
  await pass(14);
  assert.equal(alerts().length, 0);
  await pass(2);
  assert.equal(alerts().length, 1);
  assert.equal(Object.keys(st().unanswered).length, 1);
  W.cleanup(clock + 3 * 24 * 60 * MIN);
  assert.deepEqual(st().unanswered, {});
});

test('답이 필요 없는 글 가르기', () => {
  for (const t of ['고마워', '고마워!', '고마워 수고했어', '감사합니다 ㅎㅎ', '굿굿', '👍', ':+1:', '알겠어', '네 알겠습니다', '땡큐~']) assert.equal(noReply(t), true, t);
  for (const t of ['?', '응', '네', '그래', '오케이', '완료', '했어요', '고마운데 이거 왜 이래', '감사 메일 보내줘', '알겠어 그럼 진행해', '굿 이제 배포해', '왜대답안해?', '아직?', '']) assert.equal(noReply(t), false, t || '(첨부만)');
  assert.equal(noReply('완료', { shut: true }), true);
  assert.equal(noReply('완료. 근데 이건 왜 이래', { shut: true }), false);
});
