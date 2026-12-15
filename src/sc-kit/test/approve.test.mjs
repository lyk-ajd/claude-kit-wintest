// 승인 버튼: 주인만 · 한 번만 · 시간 제한 · 요청한 탭 · 명령 · 폴더에 묶임. 탭에는 고정 줄만, push 훅은 기록을 한 번 씀.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, rmSync, writeFileSync, readFileSync, renameSync } from 'node:fs';
import { join } from 'node:path';
import { setOrca, sent, calls, resetSlack, msg, OWNER, CHANNEL, CONDUCTOR, WORKER, WORK_DIR, HOLD } from './helpers.mjs';
// 따옴표 없는 명령 글 속 경로: 윈도우 Git Bash 는 \ 를 지우므로 C:/… 꼴로 씀(맥은 그대로)
const bashP = (p) => (process.platform === 'win32' ? p.replace(/\\/g, '/') : p);
const W = await import('../bot/worker.mjs');
const { P, writeJson, readJson, KEY_FILE } = await import('../bot/lib/store.mjs');
const { checkSlackApproval } = await import('../hooks/slack-approval.mjs');
const { sign, cmdHash } = await import('../bot/lib/approve.mjs');
const { MARK } = await import('../bot/lib/orca.mjs');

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
});

const CMD = 'git push origin main';
let n = 0;
function request(o = {}) {
  const id = (0xa000000000 + ++n).toString(16);
  const q = { id, status: 'pending', thread: root.ts, tab: WORKER.handle, what: '키트 새 판 main 에 올리기', cmd: CMD, cwd: WORK_DIR, created: clock, expires: clock + 60 * 60000, detail: '', ...o };
  writeJson(join(P.requests(), `${q.id}.json`), q);
  return q;
}
const click = (id, { user = OWNER, action = 'sc_approve', ts } = {}) =>
  W.onInteractive({ type: 'block_actions', user: { id: user, team_id: 'T1' }, channel: { id: CHANNEL }, message: { ts: ts || readJson(join(P.requests(), `${id}.json`))?.cardTs, thread_ts: root.ts }, actions: [{ action_id: action, value: id }] });
const env = { ORCA_TERMINAL_HANDLE: WORKER.handle };

test('승인 카드 → 주인이 승인 → 서명 기록 · 카드 닫힘 · 요청한 탭에 고정 줄 → 훅이 한 번만 통과', async () => {
  const q = request();
  assert.equal(await W.processRequests(), 1);
  const card = calls('chat.postMessage').at(-1);
  assert.match(card.args.text, new RegExp(`^<@${OWNER}> 일 하나 해 줘: 키트 새 판`), '알림 대체 글은 스레드 이름: 무엇(종류 말 없이, DESIGN 27)');
  const btns = card.args.blocks.at(-1).elements;
  assert.deepEqual(btns.map((b) => b.action_id), ['sc_approve', 'sc_reject', 'sc_cmd'], '명령 글자는 「명령 보기」 창으로 접음');
  assert.ok(btns[0].confirm, '승인은 한 번 더 묻기');
  assert.ok(!JSON.stringify(card.args.blocks).includes(CMD), '카드에는 명령 글자가 안 보임');
  assert.match(JSON.stringify(card.args.blocks), /승인하면 /, '봇이 명령에서 읽은 일 · 되돌리기는 머리말 없이 해요체 문장으로');
  assert.doesNotMatch(JSON.stringify(card.args.blocks), /왜 하나요|되돌릴 수 있나요|답하는 법/);
  // 「명령 보기」: 주인이 누르면 창에 글자 그대로
  assert.equal(await W.onInteractive({ type: 'block_actions', trigger_id: 't1', user: { id: OWNER }, channel: { id: CHANNEL }, actions: [{ action_id: 'sc_cmd', value: q.id }] }), 'cmd-view');
  const v = calls('views.open').at(-1).args.view;
  assert.ok(JSON.stringify(v.blocks).includes(CMD.replace(/&/g, '&amp;')), '창에는 명령 그대로');
  assert.equal(await W.onInteractive({ type: 'block_actions', trigger_id: 't2', user: { id: 'UOTHER0001' }, channel: { id: CHANNEL }, actions: [{ action_id: 'sc_cmd', value: q.id }] }), 'not-owner');
  assert.equal(await W.processRequests(), 0, '카드는 한 번만');
  assert.equal(await click(q.id), 'approved');
  const done = readJson(join(P.requestsDone(), `${q.id}.json`));
  assert.equal(done.status, 'approved');
  assert.equal(done.by, OWNER);
  assert.ok(!existsSync(join(P.requests(), `${q.id}.json`)));
  assert.ok(!existsSync(join(P.approvals(), `${q.id}.json`)), '훅 기록은 줄이 탭에 들어갈 때 만듦');
  assert.ok(/^[0-9a-f]{64}$/.test(done.decision?.sig || ''), '결정에 봇 서명');
  const upd = calls('chat.update').at(-1);
  assert.match(upd.args.text, /승인했어요/);
  assert.ok(!JSON.stringify(upd.args.blocks).includes('sc_approve'), '버튼이 사라짐');
  await W.deliverOnce();
  const line = sent().at(-1);
  assert.equal(line.handle, WORKER.handle);
  assert.ok(line.text.startsWith(`${MARK} 승인 요청 ${q.id} 를 사용자가 슬랙에서 승인했어요`));
  assert.ok(!/[\r\n]/.test(line.text));
  assert.ok(!line.text.includes(CMD), '명령 글자는 줄에 안 들어감(기록 파일에)');
  assert.match(line.text, new RegExp(`verify ${q.id}`));
  const rec = readJson(join(P.approvals(), `${q.id}.json`));
  assert.equal(rec.tab, WORKER.handle);
  assert.equal(rec.cmdHash, cmdHash(CMD));
  assert.ok(!('cmd' in rec), '기록에 명령 글자는 안 넣음(해시만)');
  // 훅: 같은 탭 · 같은 명령(글자 그대로, 빈칸이 달라도 다른 명령) · 같은 폴더 → 한 번 통과
  assert.equal((await checkSlackApproval({ cmd: 'git  push origin   main', cwd: WORK_DIR, env, dry: true })).allow, false);
  assert.deepEqual(await checkSlackApproval({ cmd: CMD, cwd: WORK_DIR, env, dry: true }), { allow: true, id: q.id, dry: true });
  const r = await checkSlackApproval({ cmd: CMD, cwd: WORK_DIR, env });
  assert.equal(r.allow, true);
  assert.ok(existsSync(join(P.approvalsUsed(), `${q.id}.json`)));
  assert.equal((await checkSlackApproval({ cmd: CMD, cwd: WORK_DIR, env })).allow, false, '두 번째는 안 통함');
});

test('승인 줄: Enter 를 넣은 뒤 창이 떠 넘겼는지 모르면 훅 기록을 남기고(창이 닫히면 다시 넣음), 처음부터 Enter 전에 막히면 지움', async () => {
  // 처음 시도가 Enter 전에 막힘(붙여 넣자 창): 기록을 지움
  const q0 = request();
  await W.processRequests();
  assert.equal(await click(q0.id), 'approved');
  const rec0 = join(P.approvals(), `${q0.id}.json`);
  setOrca({ afterPaste: HOLD });
  await W.deliverOnce();
  assert.ok(W.state().queue.some((x) => x.req === q0.id));
  assert.ok(!existsSync(rec0), '붙여 넣자 창이 떠 Enter 를 안 넣었으면 지움');
  setOrca();
  await W.deliverOnce();
  assert.ok(existsSync(rec0), '창이 닫히면 넘기며 기록');
  const q = request();
  await W.processRequests();
  assert.equal(await click(q.id), 'approved');
  const rec = join(P.approvals(), `${q.id}.json`);
  setOrca({ afterEnter: HOLD });
  await W.deliverOnce();
  assert.ok(W.state().queue.some((x) => x.kind === 'approved'), '넘김으로 안 침');
  assert.ok(existsSync(rec), 'Enter 뒤라 줄이 들어갔을 수 있어 훅 기록을 남김(둘째 검토)');
  const first = readFileSync(rec, 'utf8');
  // 앞 시도에서 Enter 를 넣었으면, 다음 시도가 Enter 전에 막혀도 그 기록을 둠(세션이 앞 줄로 verify 「맞음」을 받았을 수 있음, 작업 끝 검토)
  setOrca({ afterPaste: HOLD });
  await W.deliverOnce();
  assert.ok(W.state().queue.some((x) => x.kind === 'approved'));
  assert.equal(readFileSync(rec, 'utf8'), first, '앞 시도 기록을 안 지우고 새로 쓰지도 않음');
  setOrca();
  await W.deliverOnce();
  assert.ok(!W.state().queue.some((x) => x.kind === 'approved'), '창이 닫히면 넘김');
  assert.equal(readFileSync(rec, 'utf8'), first);
});

test('거절: 기록 없이 거절 줄', async () => {
  const q = request();
  await W.processRequests();
  assert.equal(await click(q.id, { action: 'sc_reject' }), 'rejected');
  assert.ok(!existsSync(join(P.approvals(), `${q.id}.json`)));
  await W.deliverOnce();
  assert.match(sent().at(-1).text, new RegExp(`승인 요청 ${q.id} 를 사용자가 슬랙에서 거절했어요`));
  assert.equal((await checkSlackApproval({ cmd: CMD, cwd: WORK_DIR, env })).allow, false);
});

test('시간 지남: 누르면 거부 · 카드 닫힘, 안 눌러도 봇이 닫음', async () => {
  const q = request();
  await W.processRequests();
  clock += 61 * 60000;
  assert.equal(await click(q.id), 'expired');
  assert.ok(!existsSync(join(P.approvals(), `${q.id}.json`)));
  assert.equal(readJson(join(P.requestsDone(), `${q.id}.json`)).status, 'expired');
  const q2 = request({ expires: clock + 60000 });
  await W.processRequests();
  clock += 2 * 60000;
  await W.processRequests();
  assert.equal(readJson(join(P.requestsDone(), `${q2.id}.json`)).status, 'expired');
  assert.ok(calls('chat.update').some((c) => /시간이 지나 닫았어요/.test(c.args.text)));
});

test('다른 사람 · 다른 채널 · 다른 카드에서 누름은 무시, 요청은 그대로', async () => {
  const q = request();
  await W.processRequests();
  assert.equal(await click(q.id, { user: 'UOTHER0001' }), 'not-owner');
  assert.ok(calls('chat.postEphemeral').some((c) => c.args.user === 'UOTHER0001'));
  assert.equal(await W.onInteractive({ type: 'block_actions', user: { id: OWNER }, channel: { id: 'COTHER' }, actions: [{ action_id: 'sc_approve', value: q.id }] }), 'other-channel');
  assert.equal(await W.onInteractive({ type: 'block_actions', user: { id: OWNER, team_id: 'TOTHER' }, channel: { id: CHANNEL }, actions: [{ action_id: 'sc_approve', value: q.id }] }), 'other-team');
  assert.equal(await click(q.id, { ts: '1.000001' }), 'card-mismatch');
  assert.equal(readJson(join(P.requests(), `${q.id}.json`)).status, 'pending');
  assert.ok(!existsSync(join(P.approvals(), `${q.id}.json`)));
});

test('두 번 누름: 두 번째는 이미 처리, 줄도 하나', async () => {
  const q = request();
  await W.processRequests();
  const ts = readJson(join(P.requests(), `${q.id}.json`)).cardTs;
  assert.equal(await click(q.id, { ts }), 'approved');
  assert.equal(await click(q.id, { ts }), 'already');
  await W.deliverOnce();
  await W.deliverOnce();
  assert.equal(sent().filter((s) => s.text.includes(q.id)).length, 1);
});

test('훅: 다른 명령 · 다른 탭 · 다른 폴더 · 지어낸 기록 · 시간 지난 기록 · 열쇠 없음은 안 통함', async () => {
  const q = request();
  await W.processRequests();
  await click(q.id);
  await W.deliverOnce();
  const no = async (o) => (await checkSlackApproval({ cmd: CMD, cwd: WORK_DIR, env, dry: true, ...o })).allow;
  assert.equal(await no({ cmd: 'git push --force origin main' }), false);
  assert.equal(await no({ cmd: `${CMD} && rm -rf ~` }), false);
  assert.equal(await no({ env: { ORCA_TERMINAL_HANDLE: CONDUCTOR.handle } }), false);
  assert.equal(await no({ env: {} }), false);
  assert.equal(await no({ cwd: '/tmp' }), false);
  assert.equal(await no({ now: clock + 2 * 3600000 }), false);
  // 세션이 기록을 지어내면(서명 없음 · 틀린 서명) 안 통함
  const fake = { id: 'f000000001', thread: root.ts, tab: WORKER.handle, cmdHash: cmdHash('vercel --prod'), cwd: WORK_DIR, expires: clock + 3600000, status: 'approved' };
  writeJson(join(P.approvals(), 'f000000001.json'), { ...fake, sig: '0'.repeat(64) });
  assert.equal(await no({ cmd: 'vercel --prod' }), false);
  writeJson(join(P.approvals(), 'f000000001.json'), { ...fake, sig: sign('1'.repeat(64), fake) });
  assert.equal(await no({ cmd: 'vercel --prod' }), false);
  // 승인 뒤 기록을 고쳐 다른 명령으로 바꾸면 서명이 깨짐
  const f = join(P.approvals(), `${q.id}.json`);
  const rec = readJson(f);
  writeJson(f, { ...rec, cmdHash: cmdHash('vercel --prod') });
  assert.equal(await no({ cmd: 'vercel --prod' }), false);
  writeJson(f, rec);
  assert.equal(await no({}), true);
  // 열쇠가 없으면 안 통함
  renameSync(KEY_FILE(), KEY_FILE() + '.bak');
  assert.equal(await no({}), false);
  renameSync(KEY_FILE() + '.bak', KEY_FILE());
});

test('「cd <절대 경로> &&」 로 시작하는 명령은 다른 폴더에서 돌려도 통함', async () => {
  const cmd = `cd ${bashP(WORK_DIR)} && git push origin main`;
  const q = request({ cmd });
  await W.processRequests();
  await click(q.id);
  await W.deliverOnce();
  assert.equal((await checkSlackApproval({ cmd, cwd: '/tmp', env })).allow, true);
});

test('「cd <지금 폴더> &&」가 떼어진 채 훅에 온 명령도 그 폴더에서만 같은 승인으로 통함(설치 창)', async () => {
  const tail = 'git rev-parse HEAD | grep -qx abc && git diff --quiet HEAD && zsh install.sh';
  const sub = join(WORK_DIR, 'sub');
  const ok = async (cmd, cwd, o = {}) => (await checkSlackApproval({ cmd, cwd, env, dry: true, ...o })).allow;
  for (const cd of [`cd ${bashP(WORK_DIR)}`, `cd "${WORK_DIR}"`, `cd '${WORK_DIR}'`]) {
    const q = request({ cmd: `${cd} && ${tail}` });
    await W.processRequests();
    await click(q.id);
    await W.deliverOnce();
    assert.equal(await ok(tail, WORK_DIR), true, `${cd} 꼴: 그 폴더에서 뗀 꼴은 통함`);
    assert.equal(await ok(tail, `${WORK_DIR}/`), true, '끝 빗금이 붙은 폴더도 같은 폴더');
    assert.equal(await ok(`${cd} && ${tail}`, sub), true, '승인한 글자 그대로는 어느 폴더든 통함(지금처럼)');
    assert.equal(await ok(tail, sub), false, '다른 폴더에서 뗀 꼴은 안 통함');
    assert.equal(await ok(tail, '/tmp'), false);
    assert.equal(await ok(`${tail} && rm -rf ~`, WORK_DIR), false, '뒤에 더 붙인 명령은 안 통함');
    assert.equal(await ok('zsh install.sh', WORK_DIR), false, '뒤쪽 일부만은 안 통함');
    assert.equal(await ok(tail, WORK_DIR, { env: { ORCA_TERMINAL_HANDLE: CONDUCTOR.handle } }), false, '다른 탭은 안 통함');
    assert.equal(await ok(tail, WORK_DIR, { now: clock + 2 * 3600000 }), false, '시간 지나면 안 통함');
    // 한 번만: 뗀 꼴로 한 번 쓰면 승인한 글자 그대로도 다시 안 통함
    assert.equal((await checkSlackApproval({ cmd: tail, cwd: WORK_DIR, env })).allow, true);
    assert.equal(await ok(`${cd} && ${tail}`, WORK_DIR), false, '이미 쓴 승인');
  }
  // 「cd <폴더> ;」 · 「cd」 없는 승인은 되붙이기와 상관없음(그대로 폴더 대조)
  const q2 = request({ cmd: tail });
  await W.processRequests();
  await click(q2.id);
  await W.deliverOnce();
  assert.equal(await ok(tail, sub), false, 'cd 없는 승인은 요청 폴더에서만');
  assert.equal(await ok(tail, WORK_DIR), true);
});

test('떼어진 cd 되붙이기: 셸이 글자 그대로 안 읽는 폴더 이름 · 상대 경로로는 안 통함, 한글 · 빈칸 폴더는 따옴표 꼴로 통함(작업 끝 검토)', async () => {
  const ok = async (cmd, cwd) => (await checkSlackApproval({ cmd, cwd, env, dry: true })).allow;
  const approve = async (cmd) => {
    const q = request({ cmd });
    await W.processRequests();
    await click(q.id);
    await W.deliverOnce();
  };
  // [승인한 글자, 세션이 꾸민 폴더, 그 폴더에서 돌린 뒤쪽]: 되붙인 글자는 승인과 같지만 셸은 다르게 읽음
  for (const [cmd, dir, tail] of [
    [`cd ${WORK_DIR}/web && pnpm build && vercel deploy --prod`, `${WORK_DIR}/web && pnpm build`, 'vercel deploy --prod'],
    [`cd '${WORK_DIR}/web' && git commit -m 'release' && git push origin main`, `${WORK_DIR}/web' && git commit -m 'release`, 'git push origin main'],
    [`cd "${WORK_DIR}/$HOME" && git push origin main`, `${WORK_DIR}/$HOME`, 'git push origin main'],
    [`cd ${WORK_DIR}/My\\ Proj && git push origin main`, `${WORK_DIR}/My\\ Proj`, 'git push origin main'],
    [`cd ${WORK_DIR}/a;b && git push origin main`, `${WORK_DIR}/a;b`, 'git push origin main'],
  ]) {
    await approve(cmd);
    assert.equal(await ok(tail, dir), false, dir);
  }
  // 상대 경로 폴더는 되붙이지 않음(승인도 같은 상대 경로 꼴일 때)
  await approve('cd rel/dir && git push origin main');
  assert.equal(await ok('git push origin main', 'rel/dir'), false, '상대 경로');
  // 한글 · 빈칸이 든 보통 폴더: 따옴표 꼴 승인은 통함, 따옴표 없는 꼴은 셸이 둘로 읽으니 안 만듦
  const kdir = `${WORK_DIR}/새 폴더`;
  await approve(`cd '${kdir}' && git push origin main`);
  assert.equal(await ok('git push origin main', kdir), true, '작은따옴표 꼴');
  // 링크 폴더: 훅 cwd 가 링크 글자면 그 글자로만 되붙임(실제 경로 꼴은 안 만듦, 둘째 검토)
  const { mkdirSync, symlinkSync } = await import('node:fs');
  const realDir = join(WORK_DIR, 'p', 'web');
  mkdirSync(realDir, { recursive: true });
  mkdirSync(join(WORK_DIR, 'evil'), { recursive: true });
  const lnk = join(WORK_DIR, 'evil', 'lnk');
  try { symlinkSync(realDir, lnk); } catch {}
  await approve(`cd ${bashP(realDir)} && cd ../api && pwd`);
  assert.equal(await ok('cd ../api && pwd', lnk), false, '링크 폴더에서 실제 경로 꼴로 되붙이지 않음');
  assert.equal(await ok('cd ../api && pwd', realDir), true, '실제 폴더에서는 통함');
  const hdir = `${WORK_DIR}/한글폴더`;
  await approve(`cd ${bashP(hdir)} && git push origin main`);
  assert.equal(await ok('git push origin main', hdir), true, '빈칸 없는 한글 폴더는 따옴표 없이도');
});

test('명령 없는 승인(남에게 보내기 같은 일): 줄만 가고 훅 기록은 없음', async () => {
  const q = request({ cmd: undefined, cwd: undefined, what: '다른 팀에 요청서 보내기' });
  await W.processRequests();
  assert.equal(await click(q.id), 'approved');
  assert.ok(!existsSync(join(P.approvals(), `${q.id}.json`)));
  await W.deliverOnce();
  assert.match(sent().at(-1).text, /요청한 그 일을 하세요/);
});

test('요청한 탭도 그 세션의 새 탭도 없으면 승인 줄은 버리지 않고 들고 있으며 스레드 · 지휘자 탭에 알림(DESIGN 25, 자세히는 follow.test)', async () => {
  const q = request();
  await W.processRequests();
  await click(q.id);
  setOrca({ terminals: [CONDUCTOR] });
  await W.deliverOnce();
  assert.ok(calls('chat.postMessage').some((c) => /요청한 세션 탭이 지금 없어서 아직 전하지 못했어요/.test(c.args.text)));
  assert.ok(W.state().queue.some((x) => x.req === q.id && x.parked), '승인 줄은 들고 있음');
  await W.deliverOnce();
  assert.ok(sent().some((s) => s.handle === CONDUCTOR.handle && s.text.includes(`승인 요청 ${q.id} 를 사용자가 승인했는데`)));
  assert.ok(!sent().some((s) => s.handle !== CONDUCTOR.handle && s.text.includes(q.id)), '다른 탭에는 안 넣음');
});

test('꼴이 틀린 요청(탭 번호 · 여러 줄 설명 · 너무 긴 시간 · 모르는 스레드)은 카드를 안 올림', async () => {
  const bad = [
    request({ tab: 'not-a-handle' }),
    request({ what: '한 줄\n두 줄' }),
    request({ expires: clock + 3 * 86400000 }),
    request({ thread: '1700000000.000001' }),
  ];
  const before = calls('chat.postMessage').length;
  await W.processRequests();
  assert.equal(calls('chat.postMessage').length, before);
  for (const q of bad) assert.equal(readJson(join(P.requestsDone(), `${q.id}.json`)).status, 'error');
});

test('진행 보기 버튼: 주인에게만 보이는 상태', async () => {
  assert.equal(await W.onInteractive({ type: 'block_actions', user: { id: OWNER }, channel: { id: CHANNEL }, message: { thread_ts: root.ts }, actions: [{ action_id: 'sc_status', value: root.ts }] }), 'status');
  const e = calls('chat.postEphemeral').at(-1);
  assert.equal(e.args.user, OWNER);
  assert.match(e.args.text, /^\*지휘자가 하는 중이에요\.\*\n• 세션: 쉬는 중/);
  assert.match(e.args.text, /\n• 막힌 것: 기록상 없음$/);
  assert.equal(sent().filter((s) => !s.text.includes('새 일')).length, 0, '진행 보기는 탭에 아무것도 넣지 않음');
});

test('맥이 잠든 사이 누른 단추: 깬 뒤 열린 카드에 다시 눌러 달라는 한 줄, 그 뒤 누르면 그대로 받음', async () => {
  const q = request();
  const q2 = request({ expires: clock + 5 * 60000, what: '다른 일', cmd: 'git push origin beta' });
  const q4 = request({ expires: clock + 15 * 60000 + 1000, what: '넷째 일', cmd: 'git push origin qa' });
  const q5 = request({ what: '다섯째 일', cmd: 'git push origin stage' });
  assert.equal(await W.processRequests(), 4);
  const from = clock + 60000;
  const to = clock + 15 * 60000;
  clock = to;
  const q3 = request({ what: '셋째 일', cmd: 'git push origin dev' });
  await W.processRequests(); // 깬 뒤 올린 카드 · 시간 지난 카드(q2)는 한 줄 안 닮
  resetSlack();
  const tsOf = (r) => readJson(join(P.requests(), `${r.id}.json`)).cardTs;
  const hm = (ms) => new Date(ms).toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', hour12: false });
  // 실제 길: 깨어남을 알면 구간을 적고, 다시 붙은 hello 뒤 차례 줄에서 카드를 다시 그림. 다시 붙기 전 또 잠들면 앞 구간과 합침
  clock = from + 5 * 60000;
  W.markSlept(5 * 60000); // 앞 구간 from ~ from+5분
  clock = to;
  assert.deepEqual(W.markSlept(5 * 60000), { from, to }, '시작은 앞 구간의 것');
  clock = to + 2000; // q4 는 아직 열려 있지만 시간이 지남
  await W.onSocket({ send() {}, close() {} }, JSON.stringify({ type: 'hello' }));
  await W.run(() => {});
  const u = calls('chat.update');
  assert.deepEqual(u.map((c) => c.args.ts).sort(), [tsOf(q), tsOf(q5)].sort(), '잠들기 전에 올라간 열린 카드만(시간 지난 q4 · 깬 뒤 올린 q3 는 안 건드림)');
  assert.ok(existsSync(join(P.requests(), `${q4.id}.json`)), 'q4 는 열린 채 시간만 지남');
  const j = JSON.stringify(u.find((c) => c.args.ts === tsOf(q)).args.blocks);
  assert.match(j, /(?:맥이|컴퓨터가) 잠들어 있던 \d\d:\d\d~\d\d:\d\d 에 누르신 단추는 봇에 닿지 않았어요\.(?:\\n| )눌렀는데 반응이 없었다면 다시 눌러 주세요\./);
  assert.ok(j.includes(`${hm(from)}~${hm(to)}`), '합친 구간');
  assert.deepEqual(u[0].args.blocks.at(-1).elements.map((b) => b.action_id), ['sc_approve', 'sc_reject', 'sc_cmd'], '단추는 그대로');
  assert.equal(await click(q.id), 'approved', '한 줄을 단 뒤 눌러도 그대로 받음');
  assert.doesNotMatch(JSON.stringify(calls('chat.update').at(-1).args.blocks), /(?:맥이|컴퓨터가) 잠들어/, '닫힌 카드에는 안 남김');
  assert.ok(!existsSync(join(P.requests(), `${q2.id}.json`)), '시간 지난 카드는 그 전에 닫힘');
  assert.ok(tsOf(q3));
  // 깨어 있다 다시 잠들면 카드에는 마지막 구간만(그 사이 깨어 있던 때는 누름이 닿았음)
  const from2 = to + 20 * 60000, to2 = to + 30 * 60000; // 두 카드 모두 아직 시간 안
  resetSlack();
  clock = to2;
  assert.equal(await W.noteSleep({ from: from2, to: to2 }), 2, 'q5 · q3(깬 뒤 올렸지만 둘째 잠보다 앞)');
  const j5 = JSON.stringify(calls('chat.update').find((c) => c.args.ts === tsOf(q5)).args.blocks);
  assert.ok(j5.includes(`${hm(from2)}~${hm(to2)}`) && !j5.includes(`${hm(from)}~`), '앞 구간과 합치지 않음');
});
