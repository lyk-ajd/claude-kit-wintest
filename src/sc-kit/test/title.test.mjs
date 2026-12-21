// 탭 제목 앞 상태 표시(계정 전환 뒤): Claude Code 가 탭 제목 앞에 「✳」(쉼) · 「◐ ◑」(일하는 중) 같은 글자를 붙여
//   지휘자 탭(「◐ 지휘자」)을 설정 제목 「지휘자」와 다르게 보고, 지휘자 메모 둘이 봇 기록에만 남음.
//   설정에 지휘자 제목을 둔 채로 지휘자 판단 · 넘길 탭 고르기 · 제목으로 탭 찾기를 봄
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, sent, calls, resetSlack, msg, OWNER, CHANNEL, CONDUCTOR, WORKER, NOTIFIER, WORK_DIR, CONDUCTOR_DIR, NOTIFIER_DIR, ROOT } from './helpers.mjs';

const W = await import('../bot/worker.mjs');
const O = await import('../bot/lib/orca.mjs');
const run = promisify(execFile);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const BUSY_C = { ...CONDUCTOR, title: '◐ 지휘자' };
const IDLE_C = { ...CONDUCTOR, title: '✳ 지휘자' };
const DUTY = { handle: 'term_duty000001', worktreePath: CONDUCTOR_DIR, title: '✳ 지휘자 - 당번', connected: true, writable: true, agentIdentity: 'claude', orphaned: false };
const HELPER = { ...DUTY, handle: 'term_helper00001', title: '◑ 지휘자 - 프로덕트 조수' };
const NOTE_TAB = { ...NOTIFIER, title: '✳ 지휘자 - 알림' };

beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  writeFileSync(join(process.env.SC_HOME, 'config.json'), JSON.stringify({ ownerUserId: OWNER, team: 'T1', channel: CHANNEL, conductor: { worktree: CONDUCTOR_DIR, title: '지휘자' }, dutyGraceSec: 0, verbatim: false, carry: false }));
  W.init();
  resetSlack();
  setOrca({ terminals: [IDLE_C, DUTY, HELPER, WORKER, NOTE_TAB] });
});
async function sc(args, tab) {
  let done = false;
  const cwd = { [CONDUCTOR.handle]: CONDUCTOR.worktreePath, [NOTIFIER.handle]: NOTIFIER.worktreePath }[tab] || WORK_DIR;
  const p = run(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), ...args], { cwd, env: { ...process.env, ORCA_TERMINAL_HANDLE: tab, SC_WAIT_MS: '8000' } }).then(
    (r) => ({ code: 0, out: r.stdout, err: r.stderr }),
    (x) => ({ code: x.code, out: x.stdout, err: x.stderr }),
  );
  p.finally(() => { done = true; });
  while (!done) {
    await W.processOutbox();
    await sleep(40);
  }
  return p;
}

test('제목 떼기: 맨 앞 상태 표시만 떼고 나머지는 그대로', () => {
  assert.equal(O.cleanTitle('◐ 지휘자'), '지휘자');
  assert.equal(O.cleanTitle('✳ 지휘자 - 당번'), '지휘자 - 당번');
  assert.equal(O.cleanTitle(`${String.fromCharCode(0x2802)} 슬랙 지휘 봇 - main`), '슬랙 지휘 봇 - main');
  // 글자 목록이 아니라 꼴로 뗌: 일하는 중 표시는 돌아가며 바뀌고(◐ ◓ ◑ ◒), Claude Code 판에 따라 다른 글자일 수 있음
  for (const c of ['◓', '◑', '◒', '✻', '✽', '·', '●', String.fromCharCode(0x280B), String.fromCharCode(0x2839)]) assert.equal(O.cleanTitle(`${c} 지휘자`), '지휘자', c);
  assert.equal(O.cleanTitle('지휘자 - 알림'), '지휘자 - 알림');
  assert.equal(O.cleanTitle('(베타) 무엇'), '(베타) 무엇');
  assert.equal(O.cleanTitle('[지휘자] 메모'), '[지휘자] 메모');
  assert.equal(O.cleanTitle(''), '');
});

test('지휘자 탭 제목 앞에 상태 표시가 붙어도 사용자 글이 지휘자 탭으로 넘어가고, 지휘자 메모는 슬랙에 올라감', async () => {
  const m = msg({ text: '오늘 할 일 정리해 줘' });
  await W.onMessage(m);
  await W.deliverOnce();
  assert.ok(sent().some((x) => x.handle === CONDUCTOR.handle), `「✳ 지휘자」 탭에 넘김: ${JSON.stringify(sent().map((x) => x.handle))}`);
  assert.ok(!sent().some((x) => x.handle === DUTY.handle || x.handle === HELPER.handle), '당번 · 조수 탭에는 안 넣음');
  // 일하는 중 표시(◐)로 바뀐 지휘자 탭이 낸 메모
  setOrca({ terminals: [BUSY_C, DUTY, HELPER, WORKER, NOTE_TAB] });
  const r = await sc(['say', m.ts, '--note', '오늘 일 셋을 맡겼어요.'], CONDUCTOR.handle);
  assert.equal(r.code, 0, r.err);
  const posted = calls('chat.postMessage').filter((c) => c.args.thread_ts === m.ts && /오늘 일 셋을 맡겼어요/.test(String(c.args.text || '')));
  assert.equal(posted.length, 1, `메모가 슬랙에 한 번: ${r.out}`);
  assert.equal(W.state().threads[m.ts].notes?.length || 0, 0, '봇 기록에만 남기지 않음');
});

test('제목으로 탭 찾기 · 지휘자 탭 판단: 상태 표시를 뗀 제목으로 견줌', async () => {
  setOrca({ terminals: [BUSY_C, DUTY, HELPER, WORKER, NOTE_TAB] });
  assert.deepEqual(await O.tabsByTitle('지휘자 - 당번'), [DUTY.handle]);
  assert.deepEqual(await O.tabsByTitle('✳ 지휘자 - 당번'), [DUTY.handle], '찾는 쪽 제목에 표시가 있어도');
  assert.equal(await O.conductorTab(CONDUCTOR.handle, { worktree: CONDUCTOR_DIR, title: '지휘자' }), 'yes');
  assert.equal(await O.conductorTab(DUTY.handle, { worktree: CONDUCTOR_DIR, title: '지휘자' }), 'no', '당번 탭은 지휘자 아님');
  assert.equal(await O.conductorTab(HELPER.handle, { worktree: CONDUCTOR_DIR, title: '지휘자' }), 'no', '조수 탭은 지휘자 아님');
  assert.equal(await O.conductorTab(NOTIFIER.handle, { worktree: NOTIFIER_DIR, title: '' }), 'yes', '알림 탭은 폴더로 가름(제목 표시와 상관없음)');
  assert.deepEqual((await O.conductorTabs({ worktree: CONDUCTOR_DIR, title: '지휘자' })).map((x) => x.handle), [CONDUCTOR.handle]);
  assert.equal(await O.tabTitle(CONDUCTOR.handle), '지휘자');
});

test('알림판 --from 에 상태 표시가 붙어도 같은 세션 일은 한 스레드로 이어 닮, 표시가 붙은 채 저장된 옛 값도(작업 끝 검토)', async () => {
  let r = await sc(['notify', '위험', '--from', '✳ 일하는 세션', '--text', '토큰 사용이 평소의 3배'], NOTIFIER.handle);
  assert.match(r.out, /슬랙에 올림\(위험\)/, r.err);
  const th = Object.values(W.state().threads).find((t) => t.notice?.kind === '위험');
  assert.equal(th.notice.from, '일하는 세션', '표시를 떼고 저장');
  r = await sc(['notify', '위험', '--from', '◐ 일하는 세션', '--text', '토큰 사용이 평소의 4배'], NOTIFIER.handle);
  assert.match(r.out, /같은 일 스레드에 이어 달았어요\(위험\)/, r.err);
  // 설치 전에 표시가 붙은 채 저장된 값
  th.notice.from = '✳ 일하는 세션';
  for (const x of th.subs || []) x.from = '◐ 일하는 세션';
  r = await sc(['notify', '위험', '--from', '일하는 세션', '--text', '토큰 사용이 평소의 5배'], NOTIFIER.handle);
  assert.match(r.out, /같은 일 스레드에 이어 달았어요\(위험\)/, r.err);
});
