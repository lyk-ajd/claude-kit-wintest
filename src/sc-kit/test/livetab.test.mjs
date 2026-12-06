// 답 · 승인을 이 탭으로 받는 명령(sc ask · take · say --question)은 이 탭 번호가 지금 Orca 목록에 있어야 냄(지휘자 12-06).
//   연결이 끊겼다 이어지면 Orca 는 탭에 새 번호를 주는데 세션은 옛 번호를 들고 있어, 봇이 그 탭을 닫힌 탭으로 보고 승인 줄을 못 전했음
//   (12-06 설치 승인이 그렇게 사라짐). Orca 목록을 못 읽을 때도 줄을 못 전하니 실패
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, readdirSync, existsSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, resetSlack, msg, CONDUCTOR, WORKER, WORK_DIR, ROOT } from './helpers.mjs';

const W = await import('../bot/worker.mjs');
const { P } = await import('../bot/lib/store.mjs');
const run = promisify(execFile);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const STALE = 'term_stale00000001';
const FAKE = join(ROOT, 'test', 'fake-orca.mjs');

let clock = Date.now();
globalThis.__scNow = () => clock;
beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  W.init();
  resetSlack();
  setOrca();
  clock = Math.max(Date.now(), clock + 120000);
});
async function sc(args, tab = WORKER.handle, env = process.env) {
  let done = false;
  const cwd = { [CONDUCTOR.handle]: CONDUCTOR.worktreePath }[tab] || WORK_DIR;
  const p = run(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), ...args], { cwd, env: { ...env, ORCA_TERMINAL_HANDLE: tab, SC_WAIT_MS: '8000' } }).then(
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
const files = (dir) => (existsSync(dir) ? readdirSync(dir).filter((f) => f.endsWith('.json')) : []);
// 봇이 sc 가 도는 동안 글을 처리해 옮길 수 있어 처리 뒤 폴더까지 셈(작업 끝 검토 12-06)
const written = () => [P.requests(), P.requestsDone(), P.outbox(), P.outboxDone(), P.outboxFailed()].map((d) => files(d).length).join(' · ');
async function work() {
  const m = msg({ text: '꽃집 앱 올려 줘' });
  await W.onMessage(m);
  await W.deliverOnce();
  assert.equal((await sc(['take', m.ts])).code, 0);
  return m;
}
const PUSH = ['git', 'push', 'origin', 'main'].join(' ');

test('탭 번호가 Orca 목록에 없으면 sc ask · take · say --question 은 아무것도 안 쓰고 실패, 할 일(이 탭 다시 열기)을 알려 줌', async () => {
  const m = await work();
  const before = written();
  const a = await sc(['ask', m.ts, '--what', '꽃집 앱을 저장소에 올리기', '--cmd', PUSH], STALE);
  assert.notEqual(a.code, 0);
  assert.match(a.err, /승인 요청: 이 탭 번호\(term_stale0000…\)가 Orca 목록에 없어요/);
  assert.match(a.err, /지휘자에게 이 탭 다시 열기\(같은 대화로 claude --resume\)를 부탁하세요/);
  const t = await sc(['take', m.ts], STALE);
  assert.notEqual(t.code, 0);
  assert.match(t.err, /맡기: 이 탭 번호.*Orca 목록에 없어요/);
  const q = await sc(['say', m.ts, '--question', '테스트 키로 먼저 붙일까요?'], STALE);
  assert.notEqual(q.code, 0);
  assert.match(q.err, /질문: 이 탭 번호.*Orca 목록에 없어요/);
  assert.equal(written(), before, '요청 · 글 파일을 안 씀(처리 뒤 폴더 포함)');
  // 목록에 있는 탭은 그대로 냄
  const ok = await sc(['ask', m.ts, '--what', '꽃집 앱을 저장소에 올리기', '--cmd', PUSH]);
  assert.equal(ok.code, 0, ok.err);
});

test('Orca 목록을 못 읽으면 실패(어차피 승인 줄을 못 전함), 진행 · 결과처럼 탭으로 답을 받지 않는 글은 막지 않음', async () => {
  const m = await work();
  setOrca({ failList: true });
  const a = await sc(['ask', m.ts, '--what', '꽃집 앱을 저장소에 올리기', '--cmd', PUSH]);
  assert.notEqual(a.code, 0);
  assert.match(a.err, /승인 요청: 이 탭에 답을 전할 수 있는지 몰라요\(Orca 목록 실패\(목록 실패\(가짜\)/);
  assert.equal(files(P.requests()).length + files(P.requestsDone()).length, 0);
  const t = await sc(['take', m.ts]);
  assert.notEqual(t.code, 0);
  assert.match(t.err, /맡기: 이 탭에 답을 전할 수 있는지 몰라요/);
  setOrca();
  const p = await sc(['say', m.ts, '--progress', '꽃 사진을 고르는 중이에요.'], STALE);
  assert.equal(p.code, 0, p.err);
});

test('탭 번호 없이 낸 질문은 막지 않음(답은 처음부터 지휘자에게 감)', async () => {
  const m = await work();
  const q = await sc(['say', m.ts, '--question', '테스트 키로 먼저 붙일까요?'], '');
  assert.equal(q.code, 0, q.err);
});

test('Orca 명령: SC_ORCA_BIN 이 없으면 설치 때 적은 state/orca-path 를 씀(봇과 같은 Orca)', async () => {
  const m = await work();
  writeFileSync(join(process.env.SC_HOME, 'state', 'orca-path'), `${FAKE}\n`);
  const env = { ...process.env };
  delete env.SC_ORCA_BIN;
  // 가짜 Orca 목록에만 있는 탭 번호: 기본 자리의 Orca(진짜 · 없음)를 보면 실패, 적힌 가짜 Orca 를 보면 통과
  const q = await sc(['say', m.ts, '--question', '테스트 키로 먼저 붙일까요?'], WORKER.handle, env);
  assert.equal(q.code, 0, q.err);
  const s = await sc(['say', m.ts, '--question', '운영 키는 다음 주에 바꿀까요?'], STALE, env);
  assert.match(s.err, /질문: 이 탭 번호\(term_stale0000…\)가 Orca 목록에 없어요/);
});

test('ask up: 요청한 탭이 그새 목록에서 빠졌으면 카드로 올리지 않고 지휘자에게 할 일을 알려 줌', async () => {
  const m = await work();
  const a = await sc(['ask', m.ts, '--what', '검토 요청 설명 고치기', '--cmd', 'gh pr edit 12 --body-file body.md']);
  assert.equal(a.code, 0, a.err);
  const id = a.out.match(/승인 요청 ([0-9a-f]{10})/)[1];
  setOrca({ terminals: [CONDUCTOR] });
  const up = await sc(['ask', 'up', id], CONDUCTOR.handle);
  assert.notEqual(up.code, 0);
  assert.match(up.err, /카드로 올리기: 요청한 탭\(term_worker000…\)이 지금 Orca 목록에 없어요/);
  assert.equal(W.state().cards[id], undefined, '카드 없음');
  setOrca();
  const ok = await sc(['ask', 'up', id], CONDUCTOR.handle);
  assert.equal(ok.code, 0, ok.err);
  assert.equal(W.state().cards[id].tab, WORKER.handle);
});
