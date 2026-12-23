// 시간이 지나 닫힌 승인 카드의 「승인 요청 다시 받기」(DESIGN 35).
//   늦게 본 사용자가 누를 버튼이 남는지, 누르면 그 카드를 낸 탭이 아는지, 옛 승인이 되살아나지 않는지, 새 카드가 오르면 옛 버튼이 거둬지는지.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, sent, calls, resetSlack, msg, OWNER, CHANNEL, CONDUCTOR, WORKER, NOTIFIER, WORK_DIR, ROOT, HOLD } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const { P, readJson, writeJson, jsonFiles } = await import('../bot/lib/store.mjs');
const run = promisify(execFile);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const H = 3600000;

let clock = Date.now();
globalThis.__scNow = () => clock;
const OTHER = { ...WORKER, handle: 'term_worker00002', title: '다른 세션' };
beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  W.init();
  resetSlack();
  globalThis.__slackFailFn = null;
  setOrca({ terminals: [CONDUCTOR, WORKER, NOTIFIER, OTHER] });
  clock = Math.max(Date.now(), clock + 120000);
});
async function sc(args, tab = WORKER.handle, cwd = WORK_DIR) {
  let done = false;
  const p = run(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), ...args], { cwd, env: { ...process.env, ORCA_TERMINAL_HANDLE: tab, SC_WAIT_MS: '8000' } }).then(
    (r) => ({ code: 0, out: r.stdout, err: r.stderr }),
    (x) => ({ code: x.code, out: x.stdout, err: x.stderr }),
  );
  p.finally(() => { done = true; });
  while (!done) {
    await W.processOutbox();
    await W.processRequests();
    await sleep(40);
  }
  return p;
}
const st = () => W.state();
const WHAT = '꽃집 앱을 운영에 올리기';
const bare = (b) => ['git', 'push', 'origin', b].join(' '); // sc 는 지금 폴더로 가는 cd 를 스스로 붙임
const push = (b) => `cd '${WORK_DIR}' && ${bare(b)}`;
let n = 0;
async function ask(ts, { tab = WORKER.handle, what = WHAT, cmd = push('main'), ttl = 12 * H, ...o } = {}) {
  const id = (0xa000000000 + ++n).toString(16);
  writeJson(join(P.requests(), `${id}.json`), { id, status: 'pending', thread: ts, tab, what, cmd, cwd: WORK_DIR, home: WORK_DIR, created: clock, expires: clock + ttl, detail: '', ...o });
  await W.processRequests();
  return id;
}
async function thread(text = '꽃집 앱 올려 줘') {
  const m = msg({ text });
  await W.onMessage(m);
  await W.deliverOnce();
  return m.ts;
}
const drain = async () => { for (let i = 0; i < 8 && st().queue.length; i++) await W.deliverOnce(); };
const tap = (action, id, at, { user = OWNER } = {}) => W.onInteractive({ type: 'block_actions', user: { id: user, team_id: 'T1' }, channel: { id: CHANNEL }, message: { ts: at }, actions: [{ action_id: action, value: id }] });
const again = (id, at = st().expired[id]?.cardTs, o) => tap('sc_again', id, at, o);
const drawn = (at) => calls('chat.update').filter((c) => c.args.ts === at).at(-1)?.args || calls('chat.postMessage').find((c) => c.ts === at)?.args;
const btn = (a) => (a?.blocks || []).flatMap((b) => (b.type === 'actions' ? b.elements : [])).map((e) => `${e.action_id}:${e.text.text}:${e.value}`);
const lines = (tab) => sent().filter((l) => l.handle === tab && /승인 요청 다시 받기/.test(l.text)).map((l) => l.text);
const said = () => calls('chat.postEphemeral').at(-1)?.args.text || '';
async function late(o = {}, text) {
  const ts = await thread(text);
  const id = await ask(ts, o);
  clock += (o.ttl || 12 * H) + 60000;
  await W.processRequests();
  return { ts, id, x: st().expired[id] };
}

test('시간이 지나면: 카드와 스레드 맨 아래 글 둘 다 버튼 하나, 멘션 없음, 승인 버튼은 없음, 세션 탭은 깨우지 않음', async () => {
  const { ts, id, x } = await late();
  assert.equal(readJson(join(P.requestsDone(), `${id}.json`)).status, 'expired');
  assert.deepEqual(Object.keys(st().cards), []);
  assert.equal(st().threads[ts].status, 'working', '승인을 기다리는 중이 아님');
  const card = drawn(x.cardTs);
  assert.deepEqual(btn(card), [`sc_again:승인 요청 다시 받기:${id}`]);
  assert.match(JSON.stringify(card.blocks), /시간이 지나 닫았어요\([^)]*\d\d:\d\d\)/);
  assert.match(JSON.stringify(card.blocks), /승인하지 않았어요/);
  const note = calls('chat.postMessage').filter((c) => c.args.thread_ts === ts).at(-1);
  assert.equal(note.ts, x.noteTs);
  assert.match(note.args.text, new RegExp(`승인 요청 「${WHAT}」이 시간이 지나 닫혔어요`));
  assert.deepEqual(btn(note.args), [`sc_again:승인 요청 다시 받기:${id}`]);
  assert.doesNotMatch(JSON.stringify(note.args), /<@/, '알림 글로 다시 부르지 않음');
  await drain();
  assert.deepEqual(lines(WORKER.handle), []);
  assert.deepEqual(lines(CONDUCTOR.handle), []);
});

test('누르면: 그 카드를 낸 탭에 확인하고 새 카드를 내라는 한 줄, 승인 기록은 안 생김, 버튼은 두 글 모두 거둠, 두 번째 누름은 안 전함', async () => {
  const { ts, id, x } = await late();
  clock += 2 * H;
  assert.equal(await again(id), 'again');
  await drain();
  const [line, ...more] = lines(WORKER.handle);
  assert.equal(more.length, 0);
  assert.deepEqual(lines(CONDUCTOR.handle), [], '지휘자 탭에는 안 감');
  assert.match(line, /^\[슬랙 지휘 봇\] \[슬랙 사용자 답\] 시간이 지나 닫힌 승인 요청 /);
  for (const w of [id, WHAT, '승인은 아님', '지금도 맞는 요청인지', `sc ask ${ts} … --replaces ${id}`, `say ${ts} --result`, 'verify']) assert.ok(line.includes(w), w);
  assert.doesNotMatch(line, /승인했어요/);
  const file = /verify (\S+?\.md)/.exec(line)[1];
  const body = readFileSync(file, 'utf8');
  assert.match(body, /실행 승인은 아님/);
  assert.match(body, /승인이 아니니 그 일을 실행하지 않는다/);
  assert.match((await sc(['verify', file])).out, /맞음/);
  const v = await sc(['verify', id]);
  assert.notEqual(v.code, 0, '옛 승인 번호는 승인이 아님');
  assert.ok(!existsSync(join(P.approvals(), `${id}.json`)));
  for (const at of [x.cardTs, x.noteTs]) {
    assert.deepEqual(btn(drawn(at)), []);
    assert.match(JSON.stringify(drawn(at).blocks), /다시 올려 달라고 전했어요/);
  }
  assert.equal(await again(id, x.noteTs), 'already');
  assert.match(said(), /다시 올려 달라고 전했어요/);
  await drain();
  assert.equal(lines(WORKER.handle).length, 1);
});

test('맨 아래 글의 버튼도 같고, 지휘자가 낸 카드 · 탭이 닫힌 카드는 지휘자 탭으로(누가 낸 것인지 적음)', async () => {
  const a = await late({ tab: CONDUCTOR.handle });
  assert.equal(await again(a.id, a.x.noteTs), 'again');
  await drain();
  assert.equal(lines(CONDUCTOR.handle).length, 1);
  const b = await late({ what: '카드 앱을 운영에 올리기', cmd: push('card') }, '카드 앱 올려 줘');
  setOrca({ terminals: [CONDUCTOR, NOTIFIER] });
  assert.equal(await again(b.id), 'again');
  await drain();
  const l = lines(CONDUCTOR.handle).at(-1);
  assert.ok(l?.includes(b.id), l);
  assert.match(l, /그 카드를 낸 탭\(「[^」]+」\)에 전하거나, 탭이 닫혔으면 지휘자가/);
  assert.match(l, /verify \S+\.md/);
});

test('안 통하는 누름: 주인 아닌 사람 · 다른 글의 버튼 · 모르는 번호', async () => {
  const { id, x } = await late();
  await again(id, x.cardTs, { user: 'UOTHER0001' });
  assert.ok(!st().expired[id].askedAt);
  assert.equal(await again(id, '1732400000.999999'), 'stale');
  assert.equal(await tap('sc_again', 'ffffffffff', x.cardTs), 'stale');
  assert.match(said(), /이 스레드에 다시 올려 달라고 써 주세요/);
  await drain();
  assert.deepEqual(lines(WORKER.handle), []);
  assert.equal(await again(id), 'again');
});

test('시간이 막 지난 카드의 「승인」을 누름: 승인하지 않고 닫으며 다시 받기 버튼이 남음(봇이 아직 못 닫은 카드 · 이미 닫혔는데 옛 모습인 카드)', async () => {
  const ts = await thread();
  const id = await ask(ts);
  const at = st().cards[id].cardTs;
  clock += 12 * H + 1000;
  assert.equal(await tap('sc_approve', id, at), 'expired');
  assert.match(said(), /승인하지 않았어요/);
  assert.match(said(), /승인 요청 다시 받기/);
  assert.ok(!existsSync(join(P.approvals(), `${id}.json`)));
  assert.deepEqual(btn(drawn(at)), [`sc_again:승인 요청 다시 받기:${id}`]);
  assert.equal(st().threads[ts].status, 'working');
  assert.ok(st().expired[id].noteTs);
  const before = calls('chat.update').length;
  assert.equal(await tap('sc_approve', id, at), 'expired');
  assert.ok(calls('chat.update').length > before, '옛 모습으로 남은 카드를 다시 그림');
  assert.ok(!existsSync(join(P.approvals(), `${id}.json`)));
});

test('sc ask --replaces <닫힌 번호>: 새 카드가 오르고 옛 카드 · 맨 아래 글에 새 카드 링크, 옛 버튼은 없음, 새 카드는 승인됨', async () => {
  const { ts, id, x } = await late();
  await again(id);
  await drain();
  clock = Date.now();
  const r = await sc(['ask', ts, '--what', '꽃집 앱을 운영에 올리기(고친 것 하나 더)', '--cmd', bare('main2'), '--replaces', id]);
  assert.equal(r.code, 0, r.err);
  assert.match(r.out, new RegExp(`시간이 지나 닫힌 승인 요청 ${id} 카드에는 새 승인 요청 링크를 달고`));
  const [B] = Object.keys(st().cards);
  assert.equal(st().expired[id].renewed.id, B);
  for (const at of [x.cardTs, x.noteTs]) {
    assert.match(JSON.stringify(drawn(at).blocks), /새 승인 요청을 올렸어요: <https?:[^|]+\|새 승인 요청 보기>/);
    assert.deepEqual(btn(drawn(at)), []);
  }
  assert.equal(st().threads[ts].status, 'waiting');
  assert.equal(await again(id), 'already');
  assert.match(said(), /새 승인 요청을 올렸어요/);
  const twice = await sc(['ask', ts, '--what', '또 올리기', '--cmd', bare('main3'), '--replaces', id]);
  assert.notEqual(twice.code, 0);
  assert.match(twice.err, new RegExp(`이미 새 승인 요청 ${B} 로 다시 올렸어요`));
  assert.equal(await tap('sc_approve', B, st().cards[B].cardTs), 'approved');
});

test('--replaces 없이 다시 내도 같은 탭의 같은 명령 · 같은 이름이면 옛 버튼을 거둠. 다른 탭 · 다른 일은 그대로', async () => {
  const a = await late();
  await ask(a.ts, { tab: OTHER.handle });
  assert.ok(!st().expired[a.id].renewed, '다른 탭');
  await ask(a.ts, { what: '다른 일 하기', cmd: push('etc') });
  assert.ok(!st().expired[a.id].renewed, '다른 일');
  const c = await ask(a.ts, { what: '이름만 바꿈' });
  assert.equal(st().expired[a.id].renewed?.id, c, '같은 명령');
  const b = await late({ what: '설치하기', cmd: push('v1') }, '설치해 줘');
  const d = await ask(b.ts, { what: '설치하기', cmd: push('v2') });
  assert.equal(st().expired[b.id].renewed?.id, d, '같은 이름');
});

test('이름만 같은 다른 대화의 새 카드는 옛 버튼을 거두지 않음(「운영에 반영하기」 둘)', async () => {
  const a = await late({ what: '운영에 반영하기', cmd: push('v10') });
  const other = await thread('카드 앱도 올려 줘');
  await ask(other, { what: '운영에 반영하기', cmd: push('v11') });
  assert.ok(!st().expired[a.id].renewed);
  assert.equal(await again(a.id), 'again');
  await drain();
  assert.equal(lines(WORKER.handle).length, 1);
});

test('누른 것이 탭에 안 들어갔으면(넣는 중 꺼짐 · 24시간 못 넘김) 버튼이 되살아나 또 누를 수 있고, 지휘자도 앎', async () => {
  for (const how of ['꺼짐', '포기']) {
    const { ts, id, x } = await late({ what: `${how} 시험 올리기`, cmd: push(how === '꺼짐' ? 'k1' : 'k2') }, `${how} 앱 올려 줘`);
    assert.equal(await again(id), 'again');
    assert.deepEqual(btn(drawn(x.cardTs)), []);
    if (how === '꺼짐') {
      st().queue.find((q) => q.again).sending = clock;
      writeJson(P.bot(), st());
      W.init();
      await W.deliverOnce();
    } else {
      setOrca({ terminals: [CONDUCTOR, WORKER, NOTIFIER, OTHER], screens: { [WORKER.handle]: HOLD } });
      await W.deliverOnce();
      assert.ok(st().expired[id].askedAt, '기다리는 동안은 전하는 중');
      clock += 24 * H + 60000;
      await W.deliverOnce();
      setOrca({ terminals: [CONDUCTOR, WORKER, NOTIFIER, OTHER] });
    }
    assert.equal(lines(WORKER.handle).filter((l) => l.includes(id)).length, 0, how);
    assert.ok(!st().expired[id].askedAt, how);
    assert.deepEqual(btn(drawn(x.cardTs)), [`sc_again:승인 요청 다시 받기:${id}`]);
    const notes = calls('chat.postMessage').filter((c) => c.args.thread_ts === ts).map((c) => c.args.text);
    assert.ok(notes.some((t) => /닫힌 카드의 「승인 요청 다시 받기」를 다시 눌러 주세요/.test(t)), how);
    assert.ok(Object.values(st().unanswered).some((u) => u.again === id && u.how), how);
    assert.equal(await again(id), 'again');
    await drain();
    assert.equal(lines(WORKER.handle).filter((l) => l.includes(id)).length, 1, how);
  }
});

test('줄은 넣었는데 제출됐는지 확인하지 못했을 때도 버튼이 되살아남', async () => {
  const { ts, id, x } = await late();
  setOrca({ terminals: [CONDUCTOR, { ...WORKER, agentIdentity: '' }, NOTIFIER, OTHER] });
  assert.equal(await again(id), 'again');
  await W.deliverOnce();
  assert.ok(!st().expired[id].askedAt);
  assert.deepEqual(btn(drawn(x.cardTs)), [`sc_again:승인 요청 다시 받기:${id}`]);
  assert.ok(calls('chat.postMessage').some((c) => c.args.thread_ts === ts && /제출됐는지 확인하지 못했어요.*닫힌 카드의 「승인 요청 다시 받기」를 다시 눌러 주세요/s.test(c.args.text)));
});

test('누른 줄이 기다리는 사이 새 카드가 오르면 그 줄은 버리고(또 내게 하지 않음) 답 없는 글로도 세지 않음', async () => {
  const { ts, id } = await late();
  setOrca({ terminals: [CONDUCTOR, WORKER, NOTIFIER, OTHER], screens: { [WORKER.handle]: HOLD } });
  assert.equal(await again(id), 'again');
  await W.deliverOnce();
  clock += 40000;
  await W.deliverOnce();
  const wait = st().threads[ts].wait;
  assert.ok(wait?.ts, '기다림 줄');
  const b = await ask(ts, { cmd: push('v2'), replaces: id });
  assert.equal(st().expired[id].renewed?.id, b);
  setOrca({ terminals: [CONDUCTOR, WORKER, NOTIFIER, OTHER] });
  await drain();
  assert.equal(lines(WORKER.handle).length, 0);
  assert.equal(st().queue.length, 0);
  assert.match(drawn(wait.ts).text, /새 승인 요청을 올렸어요/);
  assert.ok(!st().threads[ts].wait);
  assert.ok(!Object.values(st().unanswered).some((u) => u.again === id));
  // 넘긴 뒤 6초 안에 새 카드가 올라도(카드는 앞 글에 쓰던 답으로 봄) 그 누름은 끝난 것
  const c = await late({ what: '둘째 올리기', cmd: push('w1') }, '둘째도 올려 줘');
  await again(c.id);
  await drain();
  await ask(c.ts, { what: '둘째 올리기', cmd: push('w2'), replaces: c.id });
  W.watchUnanswered();
  assert.ok(!Object.values(st().unanswered).some((u) => u.again === c.id));
});

test('봇도 --replaces 를 다시 봄: 다른 대화의 닫힌 번호 · 이미 새로 올린 번호는 안 바꿈', async () => {
  const { ts, id } = await late();
  const other = await thread('둘째 일');
  const far = await ask(other, { what: '다른 일', cmd: push('far'), replaces: id });
  assert.ok(!st().expired[id].renewed);
  assert.equal(readJson(join(P.requests(), `${far}.json`)).replaced, '다른 스레드의 카드');
  const first = await ask(ts, { what: '첫째 다시', cmd: push('one'), replaces: id });
  assert.equal(readJson(join(P.requests(), `${first}.json`)).replaced, 'renewed');
  const second = await ask(ts, { what: '둘째 다시', cmd: push('two'), replaces: id });
  assert.equal(st().expired[id].renewed.id, first);
  assert.match(readJson(join(P.requests(), `${second}.json`)).replaced, new RegExp(`이미 새 승인 요청 ${first}`));
});

test('--replaces 를 낼 수 있는 탭: 그 카드를 낸 탭 · 지휘자 탭만, 같은 대화에서만', async () => {
  const { ts, id } = await late();
  const other = await thread('둘째 일');
  clock = Date.now();
  const args = (t) => ['ask', t, '--what', '꽃집 앱 다시 올리기', '--cmd', bare('x'), '--replaces', id];
  const no = await sc(args(ts), OTHER.handle);
  assert.notEqual(no.code, 0);
  assert.match(no.err, /다른 탭이 낸 것/);
  const far = await sc(args(other));
  assert.notEqual(far.code, 0);
  assert.match(far.err, /다른 스레드/);
  // sc 를 거치지 않은 요청 파일도 봇이 다시 봄
  await ask(ts, { tab: OTHER.handle, what: '몰래 바꾸기', cmd: push('y'), replaces: id });
  assert.ok(!st().expired[id].renewed);
  st().conductors[CONDUCTOR.handle] = clock;
  writeJson(P.bot(), st());
  const yes = await sc(args(ts), CONDUCTOR.handle, CONDUCTOR.worktreePath);
  assert.equal(yes.code, 0, yes.err);
  assert.ok(st().expired[id].renewed);
});

test('승인 · 거절 · 새 카드로 바뀐 카드에는 버튼이 없고 기록도 안 남음. 카드를 못 올린 요청이 시간이 지나면 조용히 닫음', async () => {
  const ts = await thread();
  const a = await ask(ts);
  const at = st().cards[a].cardTs;
  await tap('sc_reject', a, at);
  assert.deepEqual(btn(drawn(at)), []);
  const b = await ask(ts, { cmd: push('b') });
  const bt = st().cards[b].cardTs;
  await ask(ts, { cmd: push('c'), replaces: b });
  assert.deepEqual(btn(drawn(bt)), []);
  assert.deepEqual(st().expired, {});
  const posts = calls('chat.postMessage').length;
  const c = await ask(ts, { cmd: push('d'), what: '늦은 요청', created: clock - 2 * H, expires: clock - H });
  assert.equal(readJson(join(P.requestsDone(), `${c}.json`)).status, 'expired');
  assert.equal(calls('chat.postMessage').length, posts);
  assert.deepEqual(st().expired, {});
});

test('끝난 대화에서 눌러도 말없이 다시 열지 않고, 열린 질문도 닫지 않음', async () => {
  const { ts, id } = await late();
  const t = st().threads[ts];
  t.status = 'done';
  t.closedAt = clock;
  t.question = { id: 'bbbbbbbbbb', tab: WORKER.handle, text: '어느 쪽으로 할까요?', at: clock };
  await again(id);
  await drain();
  assert.equal(lines(WORKER.handle).length, 1);
  assert.equal(st().threads[ts].status, 'done');
  assert.equal(st().threads[ts].question?.id, 'bbbbbbbbbb');
  // 지휘자가 낸 카드라 지휘자 탭으로 가도 같음
  const b = await late({ tab: CONDUCTOR.handle, what: '카드 앱을 운영에 올리기', cmd: push('b') }, '카드 앱 올려 줘');
  st().threads[b.ts].question = { id: 'cccccccccc', tab: CONDUCTOR.handle, text: '어느 쪽으로 할까요?', at: clock };
  await again(b.id);
  await drain();
  assert.equal(lines(CONDUCTOR.handle).length, 1);
  assert.equal(st().threads[b.ts].question?.id, 'cccccccccc');
});

test('다른 카드를 정하면 남은 목록에 시간이 지난 요청도 보이고, 다시 받은 것은 빠짐', async () => {
  const { ts, id, x } = await late();
  const b = await ask(ts, { what: '카드 앱을 운영에 올리기', cmd: push('b') });
  const from = () => calls().length;
  let k = from();
  const since = () => JSON.stringify(calls().slice(k).filter((c) => /^chat\./.test(c.method)));
  await tap('sc_approve', b, st().cards[b].cardTs);
  assert.match(since(), /시간이 지나 닫힌 승인 요청이 1개 있어요/);
  assert.ok(since().includes(WHAT));
  assert.equal(await again(id, x.cardTs), 'again');
  const c = await ask(ts, { what: '셋째 앱을 운영에 올리기', cmd: push('c') });
  k = from();
  await tap('sc_approve', c, st().cards[c].cardTs);
  assert.doesNotMatch(since(), /시간이 지나 닫힌 승인 요청이/);
});

test('sc close: Orca 에서 답했으면 다시 받기 버튼도 거둠, 새 카드가 아니라 처리됨으로 보임', async () => {
  const { ts, id, x } = await late();
  const see = await sc(['close', ts, '--check']);
  assert.match(see.out, new RegExp(`시간 지난 승인 요청 ${id}`));
  assert.ok(!st().expired[id].shut);
  const r = await sc(['close', ts, '--item', id]);
  assert.equal(r.code, 0, r.err);
  assert.ok(st().expired[id].shut);
  assert.deepEqual(btn(drawn(x.cardTs)), []);
  assert.match(JSON.stringify(drawn(x.cardTs).blocks), /이 요청은 처리됐어요/);
  assert.equal(await again(id), 'already');
});

test('정리: 14일이 지나거나 대화가 없어지면 기록을 지우고, 그 전에는 봇을 다시 켜도 눌림', async () => {
  const { ts, id } = await late();
  W.init();
  assert.ok(st().expired[id], '다시 켜도 남음');
  clock += 13 * 24 * H;
  st().threads[ts].touched = clock;
  W.cleanup(clock);
  assert.ok(st().expired[id]);
  assert.equal(await again(id), 'again');
  clock += 2 * 24 * H;
  st().queue = [];
  W.cleanup(clock);
  assert.ok(!st().expired[id]);
});

test('짧은 --ttl 은 막지 않고 알려 주기만', async () => {
  clock = Date.now();
  const ts = await thread();
  const r = await sc(['ask', ts, '--what', WHAT, '--cmd', bare('main'), '--ttl', '240']);
  assert.equal(r.code, 0, r.err);
  assert.match(r.err, /카드가 240분 뒤에 닫혀요/);
  const b = await sc(['ask', ts, '--what', '다른 앱을 운영에 올리기', '--cmd', bare('b')]);
  assert.doesNotMatch(b.err, /뒤에 닫혀요/);
  assert.equal(jsonFiles(P.requests()).length, 2);
});
