// 사용자 할 일 단계가 든 글에는 봇이 글 끝에 「했어요」 단추를 붙인다(DESIGN 34).
//   이 파일은 어느 글에 붙는지, done-press.test.mjs 는 누른 뒤를 본다
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, calls, resetSlack, msg, CONDUCTOR, WORKER, NOTIFIER, WORK_DIR, ROOT } from './helpers.mjs';
process.env.SC_FOLLOW_CHECK = '1'; // 할 일 단계 검사를 켬
const W = await import('../bot/worker.mjs');
const S = await import('../bot/lib/steps.mjs');
const { P, readJson } = await import('../bot/lib/store.mjs');
const run = promisify(execFile);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let clock = Date.now();
globalThis.__scNow = () => clock;
beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  W.init();
  resetSlack();
  globalThis.__slackFailFn = null;
  setOrca();
  clock = Math.max(Date.now(), clock + 120000); // 지휘자 탭 기억은 1분에 한 번 새로 봄
});
async function sc(args, tab = WORKER.handle) {
  let done = false;
  const cwd = { [CONDUCTOR.handle]: CONDUCTOR.worktreePath, [NOTIFIER.handle]: NOTIFIER.worktreePath }[tab] || WORK_DIR;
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
const inThread = (ts) => calls('chat.postMessage').filter((c) => c.args.thread_ts === ts);
const actionsOf = (c) => (c?.args.blocks || []).filter((b) => b.type === 'actions');
const btns = (c) => actionsOf(c).flatMap((b) => b.elements.map((e) => e.text.text));
const said = (ts, re) => inThread(ts).filter((c) => re.test(JSON.stringify(c.args.blocks || []) + (c.args.text || '')));
const dones = (ts) => W.state().threads[ts].dones || [];
const file = (name, text) => {
  const p = join(process.env.SC_HOME, `${name}.md`);
  writeFileSync(p, text);
  return p;
};
async function work(text = '키 연결 준비해 줘') {
  const m = msg({ text });
  await W.onMessage(m);
  await W.deliverOnce();
  assert.equal((await sc(['take', m.ts])).code, 0);
  return m.ts;
}

const NEW_END = '다 하시면 아래 「했어요」를 눌러 주세요.';
const OLD_END = '끝나면 여기에 「했어」라고만 남겨 주세요.';
const todo = (name, end = NEW_END, more = '') => [
  `**${name} 준비가 끝나서 두 가지만 해 주시면 돼요.**`,
  '',
  '전체 그림: PR 머지 → 키 넣기. 다 하면 베타에서 바로 켜져요.',
  '',
  '1. PR 머지',
  '   - 위치: https://example.com/pr/12 에서 「Merge」를 눌러 주세요.',
  '   - 왜: 안 하면 고친 화면이 베타에 안 올라가요.',
  '2. 금고에 키 넣기',
  ...(more ? ['', more] : []),
  ...(end ? ['', end] : []),
].join('\n');
const PLAIN = (name) => `**${name} 확인을 끝냈어요.**\n- 화면 셋이 모두 정상이에요.\n- 지금 하실 일은 없어요.`;

test('답 · 결과(say --result) · pass 세 갈래: 할 일 단계가 든 글 끝에 「했어요」 하나, 할 일 없는 글에는 안 붙음', async () => {
  const ts = await work();
  // 답
  const a = await sc(['notify', '답', '--thread', ts, '--text', todo('답 글')], CONDUCTOR.handle);
  assert.equal(a.code, 0, a.err);
  assert.match(a.out, /글 끝에 「했어요」 단추를 붙였어요/);
  // 지휘자 결과
  const r = await sc(['say', ts, '--result', file('r', todo('결과 글'))], CONDUCTOR.handle);
  assert.equal(r.code, 0, r.err);
  assert.match(r.out, /글 끝에 「했어요」 단추를 붙였어요/);
  // 일하는 탭 결과 → pass
  const h = await sc(['say', ts, '--result', file('h', todo('세션 글'))]);
  assert.equal(h.code, 0, h.err);
  assert.equal(said(ts, /세션 글 준비가/).length, 0, '받아 둔 글은 슬랙에 안 올라감');
  assert.equal(dones(ts).length, 2, '받아 둔 글에는 단추를 안 적음');
  const p = await sc(['pass', ts, h.out.trim().match(/([0-9a-f]{10})$/)[1], '--as', file('p', todo('고쳐 쓴 글'))], CONDUCTOR.handle);
  assert.equal(p.code, 0, p.err);
  assert.match(p.out, /글 끝에 「했어요」 단추를 붙였어요/);
  for (const re of [/답 글 준비가/, /결과 글 준비가/, /고쳐 쓴 글 준비가/]) {
    const [c, ...rest] = said(ts, re);
    assert.equal(rest.length, 0);
    assert.equal(btns(c).filter((b) => b === '했어요').length, 1, String(re));
    assert.equal(c.args.blocks.filter((b) => b.type !== 'context').at(-1).block_id, 'sc_yn', '단추는 글 맨 끝(알림판 글은 아래에 작은 안내 줄)');
  }
  const ds = dones(ts);
  assert.deepEqual(ds.map((d) => [d.src, d.kind, !!d.done]), [['notice', 'done', false], ['say', 'done', false], ['say', 'done', false]]);
  assert.equal(new Set(ds.map((d) => d.id)).size, 3);
  assert.equal(ds[2].tab, WORKER.handle, 'pass 로 올린 글은 원래 세션 탭');
  // 할 일 없는 글 세 갈래
  const n = calls('chat.postMessage').length;
  assert.equal((await sc(['notify', '답', '--thread', ts, '--text', PLAIN('답')], CONDUCTOR.handle)).code, 0);
  const r2 = await sc(['say', ts, '--result', file('r2', PLAIN('결과'))], CONDUCTOR.handle);
  assert.equal(r2.code, 0, r2.err);
  assert.doesNotMatch(r2.out, /했어요」 단추/);
  const h2 = await sc(['say', ts, '--result', file('h2', PLAIN('세션'))]);
  assert.equal((await sc(['pass', ts, h2.out.trim().match(/([0-9a-f]{10})$/)[1], '--as', file('p2', PLAIN('고쳐 쓴'))], CONDUCTOR.handle)).code, 0);
  const plain = calls('chat.postMessage').slice(n).filter((c) => /확인을 끝냈어요/.test(JSON.stringify(c.args)));
  assert.equal(plain.length, 3);
  for (const c of plain) assert.deepEqual(btns(c), []);
  assert.equal(dones(ts).length, 3);
});

test('옛 끝말도 통과하고 단추가 붙음, 할 일 묶음이 둘이어도 단추는 하나, 끝말이 없으면 새 끝말로 고치라고 돌려줌', async () => {
  const ts = await work();
  const old = await sc(['say', ts, '--result', file('o', todo('옛 끝말', OLD_END))], CONDUCTOR.handle);
  assert.equal(old.code, 0, old.err);
  assert.equal(btns(said(ts, /옛 끝말 준비가/)[0]).at(-1), '했어요');
  const two = `${todo('묶음 둘', '')}\n\n**그다음 해 주실 것**\n\n전체 그림: 설정 열기 → 켜기\n\n1. 설정 열기\n   - 위치: https://example.com/set 에서 「설정」을 눌러 주세요.\n   - 왜: 안 켜면 알림이 안 와요.\n2. 「알림」을 켜 주세요.\n\n${NEW_END}`;
  assert.equal(S.stepsCheck(two, { cond: true, kind: 'result' }).length, 2, '사용자 할 일 묶음 둘');
  const t = await sc(['say', ts, '--result', file('t', two)], CONDUCTOR.handle);
  assert.equal(t.code, 0, t.err);
  assert.equal(btns(said(ts, /묶음 둘 준비가/)[0]).filter((b) => b === '했어요').length, 1);
  const no = await sc(['say', ts, '--result', file('n', todo('끝말 없음', ''))], CONDUCTOR.handle);
  assert.notEqual(no.code, 0);
  assert.match(no.err, /다 하면 누를 단추 안내가 빠져/);
  assert.match(no.err, /글 끝에 「다 하시면 아래 「했어요」를 눌러 주세요」\(단추는 봇이 붙여요\)/);
  // 할 일이 아닌데 걸린 글(--steps-ok)에는 끝말이 없으니 단추도 없음
  const ok = await sc(['say', ts, '--result', file('k', todo('넘긴 글', '')), '--steps-ok', '참고로만 적은 순서'], CONDUCTOR.handle);
  assert.equal(ok.code, 0, ok.err);
  assert.ok(!btns(said(ts, /넘긴 글 준비가/)[0]).includes('했어요'));
  assert.equal(dones(ts).length, 2);
});

test('--no-buttons: 단추가 없으니 누르라는 말로는 안 되고(sc · 봇 둘 다), 옛 끝말이면 단추 없이 올라감', async () => {
  const ts = await work();
  for (const args of [['notify', '답', '--thread', ts, '--text', todo('단추 끔')], ['say', ts, '--result', file('b', todo('단추 끔'))], ['say', ts, '--note', todo('단추 끔')]]) {
    const r = await sc([...args, '--no-buttons'], CONDUCTOR.handle);
    assert.notEqual(r.code, 0, args[0]);
    assert.match(r.err, /글 끝에 「끝나면 여기에 「했어」라고만 남겨 주세요」\(단추를 끈 글\)/);
    assert.doesNotMatch(r.err, /봇이 올리지 못함/, 'sc 가 먼저 돌려줌');
  }
  // sc 를 거치지 않은 파일도 봇이 다시 봄
  const raw = (id, o) => writeFileSync(join(P.outbox(), `${Date.now()}-${id}.json`), JSON.stringify({ id, thread: ts, buttons: false, tab: CONDUCTOR.handle, cwd: CONDUCTOR.worktreePath, created: Date.now(), ...o }));
  raw('cccccccc01', { kind: 'say', sort: 'result', body: todo('단추 끔') });
  raw('cccccccc02', { kind: 'notice', notice: '답', text: todo('단추 끔') });
  await W.processOutbox();
  for (const id of ['cccccccc01', 'cccccccc02']) assert.match(readJson(join(P.outboxFailed(), `${id}.json`)).error, /단추를 끈 글/, id);
  assert.equal((await sc(['notify', '답', '--thread', ts, '--text', todo('끈 답', OLD_END), '--no-buttons'], CONDUCTOR.handle)).code, 0);
  assert.equal((await sc(['say', ts, '--result', file('b2', todo('끈 결과', OLD_END)), '--no-buttons'], CONDUCTOR.handle)).code, 0);
  for (const re of [/끈 답 준비가/, /끈 결과 준비가/]) assert.ok(!btns(said(ts, re)[0]).includes('했어요'));
  assert.equal(dones(ts).length, 0);
  // 목표 첫 글도 끌 수 있음
  const no = await sc(['goal', 'new', '--topic', '끈 목표', '--text', todo('끈 목표 글'), '--no-buttons'], CONDUCTOR.handle);
  assert.notEqual(no.code, 0);
  assert.match(no.err, /단추를 끈 글/);
  raw('cccccccc03', { kind: 'goal', op: 'new', topic: '끈 목표', text: todo('끈 목표 글'), thread: undefined });
  await W.processOutbox();
  assert.match(readJson(join(P.outboxFailed(), 'cccccccc03.json')).error, /단추를 끈 글/);
  const g = await sc(['goal', 'new', '--topic', '끈 목표', '--text', todo('끈 목표 글', OLD_END), '--no-buttons'], CONDUCTOR.handle);
  assert.equal(g.code, 0, g.err);
  const gts = Object.values(W.state().threads).find((t) => t.goal?.topic === '끈 목표').ts;
  assert.deepEqual(btns(said(gts, /끈 목표 글 준비가/)[0]), []);
  assert.equal(dones(gts).length, 0);
});

test('지휘자 메모 · 목표 첫 글에도 붙고, 긴 결과는 마지막 조각에만', async () => {
  const ts = await work();
  assert.equal((await sc(['say', ts, '--note', todo('메모')], CONDUCTOR.handle)).code, 0);
  assert.deepEqual(btns(said(ts, /메모 준비가/)[0]), ['했어요']);
  const g = await sc(['goal', 'new', '--topic', '키 연결', '--text', todo('목표 글')], CONDUCTOR.handle);
  assert.equal(g.code, 0, g.err);
  const gts = Object.values(W.state().threads).find((t) => t.goal?.topic === '키 연결').ts;
  assert.deepEqual(btns(said(gts, /목표 글 준비가/)[0]), ['했어요']);
  assert.equal(dones(gts)[0].what, '목표 첫 글');
  // 긴 글(조각 여럿)
  const long = todo('긴 글', NEW_END, Array.from({ length: 260 }, (_, i) => `- ${i + 1}째 확인한 화면은 정상이고 숫자도 어제와 같아요. 자세한 숫자는 표에 적어 두었어요.`).join('\n'));
  const before = inThread(ts).length;
  const l = await sc(['say', ts, '--result', file('l', long)], CONDUCTOR.handle);
  assert.equal(l.code, 0, l.err);
  const parts = inThread(ts).slice(before);
  assert.ok(parts.length >= 2, `조각 ${parts.length}개`);
  assert.deepEqual(parts.map((c) => btns(c).filter((b) => b === '했어요').length), [...parts.slice(1).map(() => 0), 1]);
});

test('결과물 링크 단추가 붙는 결과: 링크 단추와 「했어요」가 같이, 슬랙이 링크 단추를 거부하면 「했어요」만이라도, 둘 다 거부하면 안내 한 줄', async () => {
  const ts = await work();
  const body = (n) => todo(n, NEW_END, '결과물: [고친 화면](https://claude.ai/artifact/abc)');
  const r = await sc(['say', ts, '--result', file('a', body('링크 글'))], CONDUCTOR.handle);
  assert.equal(r.code, 0, r.err);
  const c = said(ts, /링크 글 준비가/)[0];
  assert.ok(btns(c).length >= 2, `단추 ${btns(c)}`);
  assert.equal(btns(c).at(-1), '했어요');
  globalThis.__slackFailFn = (m, a) => (m === 'chat.postMessage' && (a.blocks || []).some((b) => b.type === 'actions' && b.block_id !== 'sc_yn') ? 'invalid_blocks' : null);
  assert.equal((await sc(['say', ts, '--result', file('b', body('거부 하나'))], CONDUCTOR.handle)).code, 0);
  assert.deepEqual(btns(said(ts, /거부 하나 준비가/).at(-1)), ['했어요']);
  const had = dones(ts).length;
  assert.equal(had, 2);
  globalThis.__slackFailFn = (m, a) => (m === 'chat.postMessage' && (a.blocks || []).some((b) => b.type === 'actions') ? 'invalid_blocks' : null);
  const d = await sc(['say', ts, '--result', file('d', body('거부 둘'))], CONDUCTOR.handle);
  assert.equal(d.code, 0, d.err);
  assert.doesNotMatch(d.out, /했어요」 단추를 붙였어요/);
  assert.deepEqual(btns(said(ts, /거부 둘 준비가/).at(-1)), []);
  assert.equal(dones(ts).length, had, '안 붙은 단추는 안 적음');
  assert.equal(said(ts, /「했어요」 버튼을 붙이지 못했어요\.\s*다 하시면 이 스레드에 「했어」라고 써 주세요/).length, 1);
});

test('알림 탭 글: 단계 든 답은 「했어요」 안내와 함께, 알림이 몰려도 묶음에 넣지 않음(묶음에는 단추가 없음)', async () => {
  for (let i = 0; i < 4; i++) {
    const x = await sc(['notify', '답', '--new', '--text', `**${i + 1}번째 화면 확인을 끝냈어요.**\n- 모두 정상이에요.`], NOTIFIER.handle);
    assert.equal(x.code, 0, x.err);
  }
  assert.ok(W.state().noticeBundle?.items?.length, '넷째부터 묶음');
  const r = await sc(['notify', '답', '--new', '--text', todo('묶음 때')], NOTIFIER.handle);
  assert.equal(r.code, 0, r.err);
  assert.doesNotMatch(r.out, /모아서 올림/);
  const ts = r.out.match(/스레드 (\d+\.\d+)/)[1];
  const c = said(ts, /묶음 때 준비가/)[0];
  assert.deepEqual(btns(c), ['했어요']);
  assert.equal(JSON.stringify(c.args.blocks).split('다 하시면 아래 「했어요」를 눌러 주세요').length, 2, '같은 안내를 두 번 붙이지 않음');
  assert.match(JSON.stringify(c.args.blocks), /하다가 막히면 어디서 막혔는지/);
});

test('질문에 할 일 단계가 들었으면 질문 단추 줄에 「했어요」도, 이미 「넣었어요」 같은 안이 있으면 그대로', async () => {
  const q = (n) => `${todo(n)}\n\n사용자만: 금고에 비밀값을 넣는 일이라 직접 하셔야 해요.`;
  for (const [n, choices, want] of [['질문 하나', [], ['했어요']], ['질문 둘', ['넣었어요', '막혔어요'], ['넣었어요', '막혔어요']], ['질문 셋', ['오늘 할게요', '내일 할게요'], ['오늘 할게요', '내일 할게요', '했어요']]]) {
    const ts = await work(n);
    const a = await sc(['say', ts, '--question', q(n), ...choices.flatMap((c) => ['--choice', c]), '--user-share'], CONDUCTOR.handle);
    assert.equal(a.code, 0, a.err);
    assert.deepEqual(btns(said(ts, new RegExp(`${n} 준비가`))[0]), want, n);
  }
});

test('단추를 붙일 글 · 다 했다는 짧은 답글 가르기', () => {
  assert.equal(S.wantsDone(todo('가'), { cond: true }), true);
  assert.equal(S.wantsDone(todo('가', OLD_END), { cond: true }), true);
  assert.equal(S.wantsDone(todo('가', ''), { cond: true }), false, '끝말 없음(넘긴 글)');
  assert.equal(S.wantsDone(PLAIN('가'), { cond: true }), false);
  assert.equal(S.wantsDone('**고친 순서예요.**\n\n1. 화면을 고쳤어요.\n2. 시험을 돌렸어요.\n\n궁금한 점은 여기에 남겨 주세요.', { cond: true }), false, '우리가 한 일 목록');
  assert.equal(S.wantsDone(`**끝났어요.**\n\n## 자세한 내용\n${todo('가')}`, { cond: false }), false, '안 보이는 부분의 단계');
  for (const x of ['머지 했어', '했어', '했어요', '다 했어요!', '키 넣었어', '머지 했어. 그리고 했어', '완료', '보냈습니다', '네 머지했어요', '키 입력했어 ㅎㅎ', '승인 버튼 눌렀어', '머지 완료했습니다. 감사합니다', '이미 했음', '배포도 됐어', '다 됐어요']) assert.equal(S.saidDone(x), true, x);
  for (const x of ['', '머지했는데 오류 나', '했어?', '아직 안 했어', '1번은 했어', '머지까지 했어', '어디서 눌러?', '했어 이제 배포해 줘', '못 했어', '하나만 했어', '완료되면 알려줘', '했는데 막혔어', '머지 못했어요', '안했어', '로그인 못했어요', '키 못넣었어', '취소했어', '머지 취소했어', '머지는 했어', '첫번째는 했어', '나중에 하기로 했어', '잘못 눌렀어', '실수로 눌렀어', '아직 로그인 안됐어', '키는 넣었어', '깜빡했어', '됐어', '이제 됐어', '머지 했어 근데 안 보여', '머지 했어. 배포는 나중에', '고마워', '확인했어', '이거 어제 했어야 하는 거 아니었나 싶은데 일단 확인은 해 볼게 나중에 했어']) assert.equal(S.saidDone(x), false, x);
});
