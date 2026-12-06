// 승인 뒤 요청한 탭이 Orca 목록에서 사라졌을 때(DESIGN 25): 승인 줄을 버리지 않고 그 요청을 낸 세션의 지금 탭을 찾아 넣는다.
//   작성자 맥에서 설치 승인이 연결이 끊겼다 이어진 탭의 옛 번호로 가 「맡은 탭 닫힘 … 못 전한 승인 1」로 버려졌고, 그 세션은 같은 대화로 다시 열린 새 탭에 있었음.
//   찾는 차례: 같은 Orca 칸(손잡이만 바뀜) → 그 대화가 요청 뒤 sc 를 부른 탭 → 같은 이름 · 같은 워크트리의 Claude 탭 하나. 못 찾으면 지휘자 탭(없으면 알림판)에 한 줄.
//   새 탭에서는 결정에 서명한 대화 ID 가 같아야 verify · 훅이 통과(이름으로 찾은 탭이 다른 대화일 수 있어서). 카드 때 이미 있던 탭 · 다른 대화가
//   마지막으로 sc 를 부른 탭은 고르지 않고, 다른 대화 탭에 잘못 갔으면 verify 가 봇에게 알려 다시 찾음(작업 끝 검토)
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, readFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, sent, calls, resetSlack, msg, OWNER, CHANNEL, CONDUCTOR, WORKER, NOTIFIER, WORK_DIR, ROOT } from './helpers.mjs';

const W = await import('../bot/worker.mjs');
const { P, writeJson, readJson, newId, KEY_FILE } = await import('../bot/lib/store.mjs');
const { checkSlackApproval } = await import('../hooks/slack-approval.mjs');
const { sign, signed, readKey, cmdHash } = await import('../bot/lib/approve.mjs');
const run = promisify(execFile);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const S = 'aaaaaaaa-1111-4111-8111-000000000001'; // 승인을 요청한 대화
const OTHER = 'bbbbbbbb-2222-4222-8222-000000000002'; // 다른 대화
const PANE = 'cccccccc-3333-4333-8333-000000000003:dddddddd-4444-4444-8444-000000000004'; // Orca 칸(탭 번호:칸 번호)

let clock = Date.now();
globalThis.__scNow = () => clock;
let root;
beforeEach(async () => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  W.init();
  resetSlack();
  setOrca();
  clock = Math.max(Date.now(), clock + 120000);
  root = msg();
  await W.onMessage(root);
  await W.deliverOnce();
});

const CMD = ['git', 'push', 'origin', 'main'].join(' ');
let n = 0;
function request(o = {}) {
  const id = (0xb000000000 + ++n).toString(16);
  // created 는 sc 가 적는 때(진짜 시계). 봇 시계 clock 은 앞서 감
  const q = { id, status: 'pending', thread: root.ts, tab: WORKER.handle, what: '키트 새 판 main 에 올리기', cmd: CMD, cwd: WORK_DIR, created: Date.now() - 1000, expires: clock + 60 * 60000, detail: '', session: S, ...o };
  writeJson(join(P.requests(), `${q.id}.json`), q);
  return q;
}
const click = (id) =>
  W.onInteractive({ type: 'block_actions', user: { id: OWNER, team_id: 'T1' }, channel: { id: CHANNEL }, message: { ts: readJson(join(P.requests(), `${id}.json`))?.cardTs, thread_ts: root.ts }, actions: [{ action_id: 'sc_approve', value: id }] });
async function sc(args, env) {
  let done = false;
  const p = run(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), ...args], { cwd: WORK_DIR, env: { ...process.env, SC_WAIT_MS: '8000', ...env } }).then(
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
const tabEnv = (handle, sid = S) => ({ ORCA_TERMINAL_HANDLE: handle, CLAUDE_CODE_SESSION_ID: sid });
const lineTo = (handle, id) => sent().filter((s) => s.handle === handle && s.text.includes(`승인 요청 ${id} 를 사용자가 슬랙에서 승인했어요`));
const notes = (re) => calls('chat.postMessage').filter((c) => c.args.thread_ts === root.ts && re.test(c.args.text || ''));
const hook = (env) => checkSlackApproval({ cmd: CMD, cwd: WORK_DIR, env, dry: true });
const moved = (id, by) => existsSync(P.log()) && new RegExp(`승인 줄을 같은 세션의 새 탭으로 ${id} .* ${by}`).test(readFileSync(P.log(), 'utf8'));
async function approveAndDeliver(q) {
  assert.equal(await click(q.id), 'approved');
  await W.deliverOnce();
  await W.deliverOnce();
}

test('같은 대화로 다시 연 탭: 그 대화가 새 탭에서 sc 를 불렀으면 승인 줄은 새 탭으로, verify · 훅은 그 대화에서만 통과', async () => {
  const q = request();
  assert.equal(await W.processRequests(), 1);
  // 옛 탭은 목록에서 사라지고, 같은 대화가 이름이 다른 새 탭에서 진행 글을 냄(이름이 달라도 대화 ID 로 찾음)
  const REOPEN = { ...WORKER, handle: 'term_reopen00001', title: '다시 연 탭' };
  setOrca({ terminals: [CONDUCTOR, REOPEN] });
  const p = await sc(['say', root.ts, '--progress', '설치 승인을 기다리는 중이에요.'], tabEnv(REOPEN.handle));
  assert.equal(p.code, 0, p.err);
  // 옛 탭에서 그보다 먼저 낸 글을 봇이 늦게 처리해도 새 탭 기록을 옛 번호로 덮지 않음
  writeJson(join(P.outbox(), `${Date.now()}-${newId()}.json`), { id: newId(), kind: 'say', sort: 'progress', thread: root.ts, body: '앞서 낸 진행 글이에요.', tab: WORKER.handle, session: S, created: q.created + 1 });
  await W.processOutbox();
  await approveAndDeliver(q);
  assert.equal(lineTo(REOPEN.handle, q.id).length, 1, '새 탭에 승인 줄');
  assert.ok(moved(q.id, 'session'), '대화 ID 로 찾음');
  assert.ok(!sent().some((s) => s.handle === CONDUCTOR.handle && s.text.includes(q.id)), '지휘자에게 「탭 없음」 줄 없음');
  assert.equal(notes(/전하지 못했어요/).length, 0, '스레드에 못 전함 알림 없음');
  const rec = readJson(join(P.approvals(), `${q.id}.json`));
  assert.deepEqual([rec.tab, rec.alsoTab, rec.session], [REOPEN.handle, WORKER.handle, S]);
  const d = readJson(join(P.requestsDone(), `${q.id}.json`)).decision;
  assert.deepEqual([d.tab, d.alsoTab, d.session], [WORKER.handle, REOPEN.handle, S]);
  // 다른 탭의 verify 는 「아님」(확인 표시도 안 남겨 그 대화의 한 번뿐인 「맞음」이 그대로)
  assert.match((await sc(['verify', q.id], tabEnv(CONDUCTOR.handle))).err, /다른 탭의 것/);
  // push 훅: 새 탭에서 그 대화면 통과, 다른 대화 · 대화 ID 없음은 막음
  assert.equal((await hook(tabEnv(REOPEN.handle, OTHER))).why, '다른 대화의 승인');
  assert.equal((await hook({ ORCA_TERMINAL_HANDLE: REOPEN.handle })).why, '다른 대화의 승인');
  assert.equal((await hook(tabEnv(REOPEN.handle))).allow, true);
  const ok = await sc(['verify', q.id], tabEnv(REOPEN.handle));
  assert.equal(ok.code, 0, ok.err);
  assert.match(ok.out, /^맞음: 승인 요청/);
});

test('같은 Orca 칸에서 손잡이만 바뀜(연결이 끊겼다 이어짐): 승인 줄은 그 칸의 새 손잡이로, 세션 환경의 옛 손잡이로 verify · 훅이 통과', async () => {
  const q = request({ pane: PANE });
  await W.processRequests();
  const [tabId, leafId] = PANE.split(':');
  const RENUM = { ...WORKER, handle: 'term_renum000001', title: '이름 바뀐 탭', tabId, leafId };
  // 같은 이름 · 같은 폴더 탭이 따로 있어도 같은 칸이 먼저
  setOrca({ terminals: [CONDUCTOR, { ...WORKER, handle: 'term_other000001' }, RENUM] });
  await approveAndDeliver(q);
  assert.equal(lineTo(RENUM.handle, q.id).length, 1);
  assert.equal(lineTo('term_other000001', q.id).length, 0);
  assert.ok(moved(q.id, 'pane'), '같은 칸으로 찾음');
  // 그 칸의 Claude 는 같은 프로세스라 환경의 손잡이는 옛 번호 그대로. 같은 셸에서 새 대화를 열었으면 손잡이가 같아도 막음
  assert.equal((await hook(tabEnv(WORKER.handle, OTHER))).why, '다른 대화의 승인');
  assert.equal((await hook({ ORCA_TERMINAL_HANDLE: WORKER.handle })).why, '다른 대화의 승인');
  assert.match((await sc(['verify', q.id], tabEnv(WORKER.handle, OTHER))).err, /다른 대화의 것\(이 탭에서 승인을 요청한 대화가 아님\)/);
  assert.equal((await hook(tabEnv(WORKER.handle))).allow, true);
  const ok = await sc(['verify', q.id], tabEnv(WORKER.handle));
  assert.equal(ok.code, 0, ok.err);
});

test('Orca 이름: 같은 이름 · 같은 워크트리의 Claude 탭 하나로, 그 탭이 다른 대화면 verify 가 알려 그 탭은 빼고 다시 들고 찾음, 둘이면 고르지 않음', async () => {
  const q = request();
  await W.processRequests(); // 봇이 요청 때 탭 이름(「일하는 세션」)을 적음
  // 요청한 탭이 닫히고 같은 워크트리에 새 대화(OTHER)를 연 탭: 이름이 같아 골림
  const NAMED = { ...WORKER, handle: 'term_named000001' };
  setOrca({ terminals: [CONDUCTOR, NAMED, { ...WORKER, handle: 'term_shell000001', agentIdentity: '' }] });
  await approveAndDeliver(q);
  assert.equal(lineTo(NAMED.handle, q.id).length, 1);
  assert.ok(moved(q.id, 'name'), 'Orca 이름으로 찾음');
  // 훅은 다른 대화 · 대화 ID 없음 둘 다 막음
  assert.equal((await hook(tabEnv(NAMED.handle, OTHER))).why, '다른 대화의 승인');
  assert.equal((await hook({ ORCA_TERMINAL_HANDLE: NAMED.handle })).why, '다른 대화의 승인');
  const bad = await sc(['verify', q.id], tabEnv(NAMED.handle, OTHER));
  assert.match(bad.err, /다른 대화의 것.*봇이 그 대화의 탭을 다시 찾아요/);
  await W.processOutbox(); // sc 가 끝나며 남긴 글
  assert.ok(W.state().queue.some((x) => x.req === q.id), '봇이 승인을 다시 듦');
  await W.deliverOnce();
  await W.deliverOnce();
  assert.equal(lineTo(NAMED.handle, q.id).length, 1, '그 탭에는 다시 안 넣음');
  assert.ok(sent().some((s) => s.handle === CONDUCTOR.handle && s.text.includes(`승인 요청 ${q.id} 를 사용자가 승인했는데`)), '지휘자에게 탭 없음 한 줄');
  // 요청한 대화를 다시 연 탭(같은 이름)이 생기면 그 탭으로
  const BACK = { ...WORKER, handle: 'term_back0000002' };
  setOrca({ terminals: [CONDUCTOR, NAMED, BACK] });
  await W.deliverOnce();
  await W.deliverOnce();
  assert.equal(lineTo(BACK.handle, q.id).length, 1);
  assert.notEqual((await hook(tabEnv(NAMED.handle, OTHER))).allow, true, '잘못 간 탭에서는 더 안 통함');
  assert.equal((await hook(tabEnv(BACK.handle))).allow, true);
  const ok = await sc(['verify', q.id], tabEnv(BACK.handle));
  assert.equal(ok.code, 0, ok.err);
  // 같은 이름 탭이 둘이면 어느 쪽에도 안 넣고 들고 있음
  const q2 = request();
  await W.processRequests();
  setOrca({ terminals: [CONDUCTOR, { ...WORKER, handle: 'term_twin0000001' }, { ...WORKER, handle: 'term_twin0000002' }] });
  await approveAndDeliver(q2);
  assert.ok(!sent().some((s) => s.handle.startsWith('term_twin') && s.text.includes(q2.id)));
  assert.ok(W.state().queue.some((x) => x.req === q2.id && x.parked));
});

test('못 찾으면 버리지 않고 들고 있으며 지휘자 탭에 「탭 없음」 한 줄(되풀이 없음), 같은 대화로 다시 열리면 이어서 넣음', async () => {
  const q = request();
  await W.processRequests();
  setOrca({ terminals: [CONDUCTOR] });
  await approveAndDeliver(q);
  assert.ok(W.state().queue.some((x) => x.req === q.id && x.parked), '승인 줄은 들고 있음');
  assert.equal(notes(/요청한 세션 탭이 지금 없어서 아직 전하지 못했어요/).length, 1);
  const lost = sent().filter((s) => s.handle === CONDUCTOR.handle && s.text.includes(`승인 요청 ${q.id} 를 사용자가 승인했는데`));
  assert.equal(lost.length, 1);
  assert.match(lost[0].text, /요청한 「일하는 세션」 탭이 Orca 목록에 없어 그 줄을 아직 못 넣었어요\(봇이 들고 있음\)\. 그 세션\(대화 aaaaaaaa…\)을 같은 대화로 다시 열면/);
  assert.match(lost[0].text, /승인을 대신 전하거나 대신 실행하지 마세요/);
  assert.ok(!/[\r\n]/.test(lost[0].text));
  const posts = calls('chat.postMessage').length;
  const lines = sent().length;
  await W.deliverOnce();
  await W.deliverOnce();
  assert.equal(calls('chat.postMessage').length, posts, '스레드 알림 되풀이 없음');
  assert.equal(sent().length, lines, '지휘자 줄 되풀이 없음');
  // 같은 대화로 다시 연 탭(같은 이름)
  const BACK = { ...WORKER, handle: 'term_back0000001' };
  setOrca({ terminals: [CONDUCTOR, BACK] });
  await W.deliverOnce();
  await W.deliverOnce();
  assert.equal(lineTo(BACK.handle, q.id).length, 1);
  assert.equal(notes(/요청한 세션 탭을 다시 찾아 승인을 전해요/).length, 1);
  assert.ok(!W.state().queue.some((x) => x.req === q.id || x.rid === q.id), '들고 있던 승인 · 탭 없음 줄 모두 비움');
});

test('카드 때 이미 있던 같은 이름 탭과 다른 대화가 마지막으로 sc 를 부른 탭은 고르지 않음(들고 있음)', async () => {
  // 카드를 올릴 때 같은 워크트리에 다른 대화 탭(BEFORE)이 이미 있었음
  const BEFORE = { ...WORKER, handle: 'term_before00001' };
  setOrca({ terminals: [CONDUCTOR, WORKER, BEFORE] });
  const q = request();
  await W.processRequests();
  // 카드 뒤에 생긴 같은 이름 탭(LATER)은 다른 대화가 sc 를 부름
  const LATER = { ...WORKER, handle: 'term_later000001' };
  setOrca({ terminals: [CONDUCTOR, BEFORE, LATER] });
  const p = await sc(['say', root.ts, '--progress', '다른 일을 하는 중이에요.'], tabEnv(LATER.handle, OTHER));
  assert.equal(p.code, 0, p.err);
  await approveAndDeliver(q);
  assert.ok(!sent().some((s) => [BEFORE.handle, LATER.handle].includes(s.handle) && s.text.includes(q.id)));
  assert.ok(W.state().queue.some((x) => x.req === q.id && x.parked));
});

test('넘기기 전에 두 번 옮겨도(앞서 옛 탭에 넣다 남은 기록이 있어도) 기록 · 결정 짝이 맞아 새 탭에서 verify · 훅 통과', async () => {
  const q = request();
  await W.processRequests();
  assert.equal(await click(q.id), 'approved');
  // 옛 탭에 넣다 Enter 뒤 화면을 못 읽어 남은 기록(옛 손잡이, 아직 시간 안)
  const key = readKey(KEY_FILE());
  const old = { id: q.id, thread: root.ts, tab: WORKER.handle, cmdHash: cmdHash(CMD), cwd: WORK_DIR, expires: clock + 3600000, status: 'approved', created: clock };
  old.sig = sign(key, old);
  writeJson(join(P.approvals(), `${q.id}.json`), old);
  const N1 = { ...WORKER, handle: 'term_first000001' };
  const N2 = { ...WORKER, handle: 'term_second00001' };
  setOrca({ terminals: [CONDUCTOR, N1] });
  await W.deliverOnce(); // N1 로 옮김(이 차례에는 아직 안 넣음)
  setOrca({ terminals: [CONDUCTOR, N2] });
  await W.deliverOnce(); // N1 도 닫혀 N2 로
  await W.deliverOnce();
  assert.equal(lineTo(N2.handle, q.id).length, 1);
  const rec = readJson(join(P.approvals(), `${q.id}.json`));
  assert.deepEqual([rec.tab, rec.alsoTab, rec.session], [N2.handle, WORKER.handle, S], '옛 손잡이 칸은 카드 탭');
  assert.equal(signed(key, rec), true);
  const d = readJson(join(P.requestsDone(), `${q.id}.json`)).decision;
  assert.deepEqual([d.tab, d.alsoTab], [WORKER.handle, N2.handle]);
  assert.equal((await hook(tabEnv(N2.handle))).allow, true);
  const ok = await sc(['verify', q.id], tabEnv(N2.handle));
  assert.equal(ok.code, 0, ok.err);
});

test('결정의 대화 ID · 찾을 단서는 카드를 올릴 때 값(그 뒤 요청 파일을 바꿔도 소용없음)', async () => {
  const q = request({ pane: PANE });
  await W.processRequests();
  const f = join(P.requests(), `${q.id}.json`);
  writeJson(f, { ...readJson(f), session: OTHER, pane: 'eeeeeeee-5555-4555-8555-000000000005:ffffffff-6666-4666-8666-000000000006' });
  assert.equal(await click(q.id), 'approved');
  assert.equal(readJson(join(P.requestsDone(), `${q.id}.json`)).decision.session, S);
  const it = W.state().queue.find((x) => x.req === q.id);
  assert.deepEqual([it.who.session, it.who.pane], [S, PANE]);
  assert.ok(Array.isArray(it.who.known) && it.who.known.includes(WORKER.handle), '카드 때 목록의 손잡이');
});

test('들고 있던 승인의 탭이 다시 나타나면 그 탭에 넣고 지휘자에게 갈 「탭 없음」 줄은 거둠', async () => {
  const q = request();
  await W.processRequests();
  assert.equal(await click(q.id), 'approved');
  setOrca({ terminals: [CONDUCTOR] });
  await W.deliverOnce(); // 들고 있기로 바꾸고 「탭 없음」 줄을 큐에(아직 안 넣음)
  assert.ok(W.state().queue.some((x) => x.kind === 'lost' && x.rid === q.id));
  setOrca();
  await W.deliverOnce();
  assert.equal(lineTo(WORKER.handle, q.id).length, 1);
  assert.ok(!sent().some((s) => s.handle === CONDUCTOR.handle && s.text.includes(q.id)), '지휘자 줄 안 넣음');
  assert.equal(notes(/요청한 세션 탭을 다시 찾아 승인을 전해요/).length, 1);
  assert.ok(!W.state().queue.some((x) => x.req === q.id || x.rid === q.id));
});

test('서명: 끝 칸(alsoTab · session)은 JSON 한 칸이라 cwd 의 「|」로 칸을 밀어 만료 · 탭을 바꿀 수 없음', () => {
  const key = 'ab'.repeat(32);
  const orig = { id: 'b0000000aa', thread: '1700000000.000100', tab: WORKER.handle, cmdHash: 'h', cwd: '/a|9999999999999|session', expires: 1765000000000, status: 'approved' };
  orig.sig = sign(key, orig);
  // 칸을 따로 이으면 같은 글자가 되던 위조(만료를 늘리고 끝 칸에 원래 만료를 넣음)
  assert.equal(signed(key, { ...orig, cwd: '/a', expires: 9999999999999, session: String(orig.expires) }), false);
  const o2 = { ...orig, cwd: '/a|9999999999999|also|term_evil0000001' };
  o2.sig = sign(key, o2);
  assert.equal(signed(key, { ...o2, cwd: '/a', expires: 9999999999999, alsoTab: 'term_evil0000001', session: String(o2.expires) }), false);
  const mv = { ...orig, cwd: '/a', alsoTab: 'term_old00000001', session: S };
  mv.sig = sign(key, mv);
  assert.equal(signed(key, mv), true);
  assert.equal(signed(key, { ...mv, session: OTHER }), false);
  assert.equal(signed(key, { ...mv, alsoTab: 'term_evil0000001' }), false);
  // 새 칸이 없으면 예전 서명 글자 그대로(깔린 기록 · 결정과 맞음)
  const { sig, ...plain } = orig;
  assert.equal(sign(key, plain), sign(key, { ...plain, alsoTab: '', session: '' }));
});

test('대화 ID 없이 낸 요청은 같은 칸으로만 옮김(이름이 같은 탭이 있어도 들고 있음)', async () => {
  const q = request({ session: '' });
  await W.processRequests();
  setOrca({ terminals: [CONDUCTOR, { ...WORKER, handle: 'term_noside00001' }] });
  await approveAndDeliver(q);
  assert.ok(!sent().some((s) => s.handle === 'term_noside00001' && s.text.includes(q.id)));
  assert.ok(W.state().queue.some((x) => x.req === q.id && x.parked));
});

// 봇 시계를 24시간 넘게 앞당기므로 맨 끝에(뒤 시험의 sc 글 · 요청이 낡은 것으로 버려지지 않게)
test('지휘자 탭도 없으면 알림판에 「탭 없음」 한 줄, 하루(giveUpHours)가 지나도 못 찾으면 그만두고 스레드에 알림', async () => {
  const q = request();
  await W.processRequests();
  setOrca({ terminals: [NOTIFIER] });
  await approveAndDeliver(q);
  const lost = sent().filter((s) => s.handle === NOTIFIER.handle && s.text.includes(`승인 요청 ${q.id} 를 사용자가 승인했는데`));
  assert.equal(lost.length, 1);
  clock += 25 * 3600000;
  await W.deliverOnce();
  assert.equal(notes(/요청한 세션 탭을 찾지 못해 승인을 전하지 못하고 그만뒀어요/).length, 1);
  assert.ok(!W.state().queue.some((x) => x.req === q.id || x.rid === q.id));
});
