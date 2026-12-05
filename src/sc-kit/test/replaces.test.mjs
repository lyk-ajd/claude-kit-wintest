// sc ask --replaces <옛 번호>: 같은 탭이 같은 스레드에 새 카드를 내며 옛 카드 하나만 끝냄(지휘자, 카드를 다시 낼 때 옛 카드가 열린 채 남던 것).
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, calls, resetSlack, msg, OWNER, CHANNEL, CONDUCTOR, WORKER, WORK_DIR, ROOT } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const { P, readJson, writeJson } = await import('../bot/lib/store.mjs');
const run = promisify(execFile);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  W.init();
  resetSlack();
  setOrca();
});

async function sc(args, tab = WORKER.handle) {
  let done = false;
  const p = run(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), ...args], { cwd: WORK_DIR, env: { ...process.env, ORCA_TERMINAL_HANDLE: tab, SC_WAIT_MS: '8000' } }).then(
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
const idOf = (out) => (String(out).match(/승인 요청 ([0-9a-f]{10})/) || [])[1];
const push = (b) => ['git', 'push', 'origin', b].join(' ');
async function thread(text = '꽃집 앱 올려 줘') {
  const root = msg({ text });
  await W.onMessage(root);
  await W.deliverOnce();
  return root.ts;
}
const press = (id) => W.onInteractive({ type: 'block_actions', user: { id: OWNER }, channel: { id: CHANNEL }, message: { ts: W.state().cards[id]?.cardTs || '1.1' }, actions: [{ action_id: 'sc_approve', value: id }] });

test('같은 탭 · 같은 스레드: 새 카드가 오르고 옛 카드는 「새 카드로 바뀜」(단추 없음 · 끝남), 옛 카드 누름은 안 통하고 새 카드는 그대로 됨', async () => {
  const ts = await thread();
  const a = await sc(['ask', ts, '--what', '꽃집 앱을 저장소에 올리기', '--cmd', push('main')]);
  const A = idOf(a.out);
  assert.ok(A, a.out + a.err);
  const aCard = W.state().cards[A].cardTs;
  const b = await sc(['ask', ts, '--what', '꽃집 앱을 저장소 dev 에 올리기', '--cmd', push('dev'), '--replaces', A]);
  assert.equal(b.code, 0, b.err);
  const B = idOf(b.out);
  assert.notEqual(B, A);
  assert.match(b.out, new RegExp(`옛 승인 요청 ${A} 카드는 「새 카드로 바뀜」으로 닫음`));
  // 옛 카드: 고쳐 쓴 글에 단추가 없고 「새 카드로 바뀜」
  const up = calls('chat.update').filter((c) => c.args.ts === aCard).pop();
  assert.ok(up, '옛 카드를 고쳐 씀');
  assert.match(JSON.stringify(up.args.blocks), /새 카드로 바뀜/);
  assert.doesNotMatch(JSON.stringify(up.args.blocks), /sc_approve|"type":"actions"/);
  const done = readJson(join(P.requestsDone(), `${A}.json`));
  assert.equal(done.status, 'replaced');
  assert.equal(done.replacedBy, B);
  assert.ok(!existsSync(join(P.requests(), `${A}.json`)));
  assert.deepEqual(Object.keys(W.state().cards), [B]);
  assert.equal(W.state().threads[ts].status, 'waiting', '새 카드를 기다림');
  assert.equal(await press(A), 'already', '옛 카드는 눌러도 안 통함');
  assert.ok(!existsSync(join(P.approvals(), `${A}.json`)));
  // 옛 번호는 sc verify 로도 「아님」
  const v = await sc(['verify', A]);
  assert.notEqual(v.code, 0);
  assert.match(v.err + v.out, /아님/);
  assert.equal(await press(B), 'approved');
});

test('sc 가 막는 꼴: 다른 탭 카드 · 다른 스레드 · new · 끝난 번호 · 번호 꼴. 막히면 새 카드도 안 오르고 옛 카드는 그대로', async () => {
  const ts = await thread();
  const ts2 = await thread('둘째 일 해 줘');
  const a = await sc(['ask', ts, '--what', '꽃집 앱을 저장소에 올리기', '--cmd', push('main')]);
  const A = idOf(a.out);
  const c = await sc(['ask', ts, '--what', '지휘자 쪽 올리기', '--cmd', push('dev')], CONDUCTOR.handle);
  const C = idOf(c.out);
  assert.ok(A && C, a.out + c.out);
  const cards = () => Object.keys(W.state().cards).sort();
  const before = cards();
  const cases = [
    [['ask', ts, '--what', '다시 올리기', '--cmd', push('main'), '--replaces', C], WORKER.handle, /다른 탭이 낸 것/],
    [['ask', ts2, '--what', '다시 올리기', '--cmd', push('main'), '--replaces', A], WORKER.handle, /다른 스레드/],
    [['ask', 'new', '--what', '다시 올리기', '--cmd', push('main'), '--replaces', A], WORKER.handle, /new 로는/],
    [['ask', ts, '--what', '다시 올리기', '--cmd', push('main'), '--replaces', 'zz'], WORKER.handle, /10자리/],
    [['ask', ts, '--what', '다시 올리기', '--cmd', push('main'), '--replaces', '0123456789'], WORKER.handle, /열려 있지 않음/],
  ];
  for (const [args, tab, re] of cases) {
    const r = await sc(args, tab);
    assert.notEqual(r.code, 0, args.join(' '));
    assert.match(r.err, re, args.join(' '));
  }
  assert.deepEqual(cards(), before, '새 카드 0 · 옛 카드 그대로');
  // 끝난 번호: 승인한 카드는 바꿀 수 없음
  assert.equal(await press(A), 'approved');
  const r = await sc(['ask', ts, '--what', '다시 올리기', '--cmd', push('main'), '--replaces', A]);
  assert.notEqual(r.code, 0);
  assert.match(r.err, /열려 있지 않음/);
});

test('요청 파일을 직접 써서 sc 검사를 건너뛰어도 봇이 다른 탭 · 다른 스레드 카드는 안 닫음(새 카드는 오르고 결과에 까닭)', async () => {
  const ts = await thread();
  const ts2 = await thread('둘째 일 해 줘');
  const c = await sc(['ask', ts, '--what', '지휘자 쪽 올리기', '--cmd', push('dev')], CONDUCTOR.handle);
  const C = idOf(c.out);
  const d = await sc(['ask', ts2, '--what', '둘째 일 올리기', '--cmd', push('two')]);
  const D = idOf(d.out);
  assert.ok(C && D);
  const now = Date.now();
  // 셋의 --what 을 달리 함: 같은 카드가 열려 있으면 다시 안 올리는 문(조르지 않음)은 따로 봄
  const forged = (id, replaces) => ({ id, status: 'pending', thread: ts, tab: WORKER.handle, what: `꽃집 앱을 저장소에 다시 올리기 ${id.slice(-1)}`, cmd: `cd '${WORK_DIR}' && ${push('main')}`, cwd: WORK_DIR, created: now, expires: now + 1800000, detail: '', replaces });
  writeJson(join(P.requests(), 'aaaaaaaaa1.json'), forged('aaaaaaaaa1', C));
  writeJson(join(P.requests(), 'aaaaaaaaa2.json'), forged('aaaaaaaaa2', D));
  writeJson(join(P.requests(), 'aaaaaaaaa3.json'), forged('aaaaaaaaa3', 'aaaaaaaaa3'));
  await W.processRequests();
  assert.equal(readJson(join(P.requests(), 'aaaaaaaaa1.json')).replaced, '다른 탭이 낸 카드');
  assert.equal(readJson(join(P.requests(), 'aaaaaaaaa2.json')).replaced, '다른 스레드의 카드');
  assert.equal(readJson(join(P.requests(), 'aaaaaaaaa3.json')).replaced, '옛 번호 꼴이 아님');
  for (const id of [C, D]) {
    assert.ok(W.state().cards[id], `${id} 카드 그대로`);
    assert.ok(existsSync(join(P.requests(), `${id}.json`)));
  }
});
