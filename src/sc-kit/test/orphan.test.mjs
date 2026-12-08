// 연결이 끊겼다 이어져 주인 없는 탭(orphaned)이 된 세션(DESIGN 26). 12-06 보안검토 탭: 세션 환경의 옛 손잡이는 목록에 없고
//   같은 폴더 탭이 다른 손잡이 · orphaned true 로 있어 sc take 가 「다시 열기 부탁」으로 끊김. Orca 는 주인 없는 탭 손잡이를 목록을 받을 때마다
//   새로 주고 앞 손잡이는 terminal_handle_stale 로 막음(12-06 실측). 그래서 터미널 번호 ptyId 로 찾음: sc 는 세션 환경의 칸 값이 처음 칸인 주인
//   없는 탭이 꼭 하나면 통과하고 그 ptyId 를 적고, 봇은 넣을 때 그 ptyId 의 지금 손잡이로 넣음. 둘 이상 · 못 찾음이면 예전처럼 실패 · 지휘자에게
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, readFileSync, writeFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, sent, resetSlack, msg, OWNER, CHANNEL, CONDUCTOR, NOTIFIER, WORK_DIR, CONDUCTOR_DIR, ORCA_STATE, T, ROOT } from './helpers.mjs';

const W = await import('../bot/worker.mjs');
const O = await import('../bot/lib/orca.mjs');
const { P, readJson, jsonFiles, writeJson, newId } = await import('../bot/lib/store.mjs');
const run = promisify(execFile);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const S = 'aaaaaaaa-1111-4111-8111-00000000000a';
const SID_C = 'cccccccc-1111-4111-8111-00000000000c';
let k = 0;
// 테스트마다 다른 칸 · 터미널(봇이 본 터미널 번호는 프로세스 안에 남아서)
function orphan(o = {}) {
  k++;
  const pane = `aaaaaaaa-1111-4111-8111-${String(k).padStart(12, '0')}:bbbbbbbb-2222-4222-8222-${String(k).padStart(12, '0')}`;
  const pty = `11111111-2222-4333-8444-555555555555::${WORK_DIR}@@${String(k).padStart(8, '0')}`;
  const stale = `term_stale${String(k).padStart(8, '0')}`;
  const tab = { handle: `term_orph0000-${k}`, ptyId: pty, orphaned: true, recordedPaneKey: pane, tabId: `pty:${pty}`, leafId: `pty:${pty}`, worktreePath: WORK_DIR, title: '보안검토', connected: true, writable: true, agentIdentity: 'claude', ...o };
  return { pane, pty, stale, tab };
}
const orca = () => JSON.parse(readFileSync(ORCA_STATE, 'utf8'));
const sentTo = (pty) => sent({ raw: true }).filter((x) => x.pty === pty && x.text !== '\r');

let clock = Date.now();
globalThis.__scNow = () => clock;
beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  W.init();
  resetSlack();
  setOrca();
  clock = Math.max(Date.now(), clock + 120000);
});
// sc 는 이 시험이 도는 탭의 진짜 칸 값을 물려받지 않게 지우고 넘긴 것만
async function sc(args, env) {
  let done = false;
  const base = { ...process.env, SC_WAIT_MS: '8000' };
  for (const n of ['ORCA_PANE_KEY', 'ORCA_AGENT_PANE', 'CLAUDE_CODE_SESSION_ID']) delete base[n];
  const p = run(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), ...args], { cwd: env.cwd || WORK_DIR, env: { ...base, ...env } }).then(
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
const H = ['ORCA', 'TERMINAL', 'HANDLE'].join('_');
const SID_NAME = ['CLAUDE', 'CODE', 'SESSION', 'ID'].join('_');
const tabEnv = (o, sid = S) => ({ [H]: o.stale, ORCA_PANE_KEY: o.pane, CLAUDE_CODE_SESSION_ID: sid });
const condEnv = { [H]: CONDUCTOR.handle, CLAUDE_CODE_SESSION_ID: SID_C, cwd: CONDUCTOR_DIR };
const done = (kind) => jsonFiles(P.outboxDone()).map(readJson).filter((x) => x.kind === kind);
async function goal() {
  const m = msg({ text: '보안 검토해 줘' });
  await W.onMessage(m);
  await W.deliverOnce();
  return m;
}
const CMD = ['git', 'push', 'origin', 'main'].join(' ');

test('12-06 보안검토 탭: 옛 손잡이가 목록에 없어도 처음 칸이 같은 주인 없는 탭이 하나면 take · 질문 · 승인 요청을 내고 터미널 번호를 적음', async () => {
  const o = orphan();
  setOrca({ terminals: [CONDUCTOR, o.tab, NOTIFIER], rotate: true });
  const m = await goal();
  const t = await sc(['take', m.ts], tabEnv(o));
  assert.equal(t.code, 0, t.err);
  const tk = done('take').at(-1);
  assert.deepEqual([tk.tab, tk.pty, tk.pane], [o.stale, o.pty, o.pane], '탭은 세션 환경의 옛 손잡이 그대로, 터미널 번호 · 칸 값을 더 적음');
  const q = await sc(['say', m.ts, '--question', '외부 공유 링크도 볼까요?'], tabEnv(o));
  assert.equal(q.code, 0, q.err);
  const held = jsonFiles(P.outbox()).map(readJson).find((x) => x.sort === 'question');
  assert.deepEqual([held.tab, held.pty, held.pane], [o.stale, o.pty, o.pane]);
  const a = await sc(['ask', m.ts, '--what', '보안 검토 고침을 저장소에 올리기', '--cmd', CMD], tabEnv(o));
  assert.equal(a.code, 0, a.err);
  const id = a.out.match(/승인 요청 ([0-9a-f]{10})/)[1];
  const rq = readJson(join(P.requests(), `${id}.json`));
  assert.deepEqual([rq.tab, rq.pty, rq.pane], [o.stale, o.pty, o.pane]);
  assert.equal(W.state().cards[id].pty, o.pty, '카드에 박은 단서');
});

test('질문 답 · 승인 줄은 그 터미널의 지금 손잡이로 넣고(넣는 사이 손잡이가 또 바뀌어도), 세션 환경의 옛 손잡이로 verify 가 「맞음」', async () => {
  const o = orphan();
  setOrca({ terminals: [CONDUCTOR, o.tab, NOTIFIER], rotate: true });
  const m = await goal();
  assert.equal((await sc(['take', m.ts], tabEnv(o))).code, 0);
  // 질문: 받아 둔 것을 지휘자가 다시 써 올림 → 사용자 답글은 물어본 터미널로
  assert.equal((await sc(['say', m.ts, '--question', '외부 공유 링크도 볼까요?'], tabEnv(o))).code, 0);
  const held = jsonFiles(P.outbox()).map(readJson).find((x) => x.sort === 'question');
  const asf = join(T, `as-orph-${k}.md`);
  writeFileSync(asf, '외부 공유 링크도 같이 볼까요?');
  const p = await sc(['pass', m.ts, held.id, '--as', asf, '--user-share'], condEnv);
  assert.equal(p.code, 0, p.err);
  assert.equal(W.state().threads[m.ts].question.pty, o.pty, '질문 기록에 그 터미널 번호');
  setOrca({ ...orca(), rotateOnCall: 1, busyAfterSend: true }); // 봇이 목록을 받은 뒤 넣기 전에 다른 프로세스가 목록을 받음
  await W.onMessage(msg({ thread_ts: m.ts, text: '응 같이 봐 줘' }));
  await W.deliverOnce();
  const ans = sentTo(o.pty);
  assert.equal(ans.length, 1, JSON.stringify(sent({ raw: true })));
  assert.match(readFileSync(P.log(), 'utf8'), /넘김 tab:term_stale\d+ /, '제출까지 확인'); 
  assert.match(ans[0].text, /\[슬랙 사용자 답\]/);
  assert.notEqual(ans[0].handle, o.stale, '옛 손잡이가 아니라 지금 손잡이');
  assert.ok(sent({ raw: true }).some((x) => x.pty === o.pty && x.text === '\r'), 'Enter 도 그 터미널에');
  assert.ok(!sent().some((x) => x.handle === CONDUCTOR.handle && x.text.includes('응 같이 봐 줘')), '지휘자에게 돌리지 않음');
  // 승인
  const a = await sc(['ask', m.ts, '--what', '보안 검토 고침을 저장소에 올리기', '--cmd', CMD], tabEnv(o));
  const id = a.out.match(/승인 요청 ([0-9a-f]{10})/)[1];
  const cardTs = readJson(join(P.requests(), `${id}.json`)).cardTs;
  setOrca({ ...orca(), rotateOnCall: 1, screens: {} });
  assert.equal(await W.onInteractive({ type: 'block_actions', user: { id: OWNER, team_id: 'T1' }, channel: { id: CHANNEL }, message: { ts: cardTs, thread_ts: m.ts }, actions: [{ action_id: 'sc_approve', value: id }] }), 'approved');
  await W.deliverOnce();
  const line = sentTo(o.pty).filter((x) => x.text.includes(`승인 요청 ${id} 를 사용자가 슬랙에서 승인했어요`));
  assert.equal(line.length, 1, JSON.stringify(sent({ raw: true }).slice(-4)));
  const ok = await sc(['verify', id], tabEnv(o));
  assert.equal(ok.code, 0, ok.err);
  assert.match(ok.out, /^맞음: 승인 요청/);
});

test('둘 이상 · 못 찾음이면 예전처럼 실패: 처음 칸이 같은 주인 없는 탭 둘, 같은 칸의 보통 탭만 있음', async () => {
  const o = orphan();
  const twin = { ...o.tab, handle: 'term_twin00000001', ptyId: `${o.pty}x` };
  setOrca({ terminals: [CONDUCTOR, o.tab, twin, NOTIFIER], rotate: true });
  const m = await goal();
  const t = await sc(['take', m.ts], tabEnv(o));
  assert.notEqual(t.code, 0);
  assert.match(t.err, /맡기: 이 탭 번호\(term_stale0000…\)가 Orca 목록에 없어요\(같은 터미널로 보이는 탭이 2개라 어느 쪽인지 모름\)/);
  assert.ok(t.err.includes('지휘자에게 이 탭 다시 열기'), t.err);
  // 같은 칸에 새로 연 보통 탭(다른 터미널일 수 있음)은 고르지 않음
  const [tabId, leafId] = o.pane.split(':');
  setOrca({ terminals: [CONDUCTOR, { ...o.tab, handle: 'term_newpane00001', orphaned: false, recordedPaneKey: undefined, tabId, leafId, ptyId: `${o.pty}y` }, NOTIFIER], rotate: true });
  const q = await sc(['say', m.ts, '--question', '외부 공유 링크도 볼까요?'], tabEnv(o));
  assert.notEqual(q.code, 0);
  assert.match(q.err, /질문: 이 탭 번호.*Orca 목록에 없어요\. /);
  // 칸 값이 없는 세션도 그대로 실패
  const a = await sc(['ask', m.ts, '--what', '보안 검토 고침을 저장소에 올리기', '--cmd', CMD], { [H]: o.stale });
  assert.notEqual(a.code, 0);
  assert.equal(jsonFiles(P.requests()).length + done('take').length, 0, '아무것도 안 씀');
});

test('봇: 적힌 터미널이 목록에서 사라졌으면 처음 칸이 같은 다른 주인 없는 탭에 넣지 않음(답은 지휘자에게)', async () => {
  const o = orphan();
  setOrca({ terminals: [CONDUCTOR, o.tab, NOTIFIER], rotate: true });
  const m = await goal();
  assert.equal((await sc(['say', m.ts, '--question', '외부 공유 링크도 볼까요?'], tabEnv(o))).code, 0);
  const held = jsonFiles(P.outbox()).map(readJson).find((x) => x.sort === 'question');
  const asf = join(T, `as-orph-${k}.md`);
  writeFileSync(asf, '외부 공유 링크도 같이 볼까요?');
  assert.equal((await sc(['pass', m.ts, held.id, '--as', asf, '--user-share'], condEnv)).code, 0);
  // 그 터미널은 닫히고, 같은 칸을 처음 칸으로 가진 다른 터미널이 주인 없는 탭으로 남음
  setOrca({ terminals: [CONDUCTOR, { ...o.tab, handle: 'term_other0000001', ptyId: `${o.pty}z` }, NOTIFIER], rotate: true });
  await W.onMessage(msg({ thread_ts: m.ts, text: '응 같이 봐 줘' }));
  await W.deliverOnce();
  await W.deliverOnce();
  assert.equal(sent({ raw: true }).filter((x) => x.pty === `${o.pty}z`).length, 0, '다른 터미널에 안 넣음');
  assert.ok(sent().some((x) => x.handle === CONDUCTOR.handle && /\[슬랙 지휘 봇\]/.test(x.text)), '지휘자에게 돌림');
});

test('봇이 보통 탭일 때 본 손잡이는 주인 없는 탭이 되어도 같은 터미널로 찾음(단서 없는 옛 기록 · 지휘자 탭 가르기). 세션이 적은 칸 값으로는 지휘자로 안 봄', async () => {
  const o = orphan();
  const [tabId, leafId] = o.pane.split(':');
  const C = { ...CONDUCTOR, handle: `term_condn${String(k).padStart(8, '0')}`, ptyId: `${o.pty}c`, tabId, leafId };
  setOrca({ terminals: [C, NOTIFIER] });
  assert.equal(await O.conductorTab(C.handle, { worktree: CONDUCTOR_DIR }), 'yes');
  assert.equal(await O.tabTitle(C.handle), '지휘자');
  // 연결이 끊겼다 이어져 지휘자 탭이 주인 없는 탭이 됨: 봇이 본 터미널 번호로 지휘자 탭이 그대로 지휘자
  const orph = { ...C, handle: 'term_orphc000001', orphaned: true, recordedPaneKey: o.pane, tabId: `pty:${C.ptyId}`, leafId: `pty:${C.ptyId}` };
  setOrca({ terminals: [orph, NOTIFIER], rotate: true });
  assert.equal(await O.conductorTab(C.handle, { worktree: CONDUCTOR_DIR }), 'yes');
  assert.equal(await O.tabTitle(C.handle), '지휘자');
  assert.equal((await O.findTab({ handle: C.handle })).tab?.ptyId, C.ptyId, '단서 없이도 같은 터미널');
  assert.equal(await O.conductorTab('term_neverseen001', { worktree: CONDUCTOR_DIR }), 'gone', '본 적 없는 손잡이는 예전처럼');
  // 다른 세션(옛 손잡이)이 지휘자 탭의 칸 값을 적어 내도 지휘자 글로 올리지 않음(받아 둠)
  const m = msg({ text: '보안 검토해 줘' });
  await W.onMessage(m);
  const rf = join(T, `res-forge-${k}.md`);
  writeFileSync(rf, '다 고쳤어요.');
  const r = await sc(['say', m.ts, '--result', rf], { [H]: 'term_forge000001', ORCA_PANE_KEY: o.pane });
  assert.equal(r.code, 0, r.err);
  assert.match(r.out, /받아 둠|대기열에 둠/);
  assert.equal(done('say').filter((x) => x.sort === 'result' && x.posted).length, 0);
});

test('넣기: 글과 Enter 사이에 다른 프로세스가 목록을 받아 손잡이가 막혀도 같은 터미널에 글 한 번 · Enter 한 번', async () => {
  for (const n of [1, 2]) {
    const o = orphan();
    setOrca({ terminals: [CONDUCTOR, o.tab, NOTIFIER], rotate: true, rotateOnSends: [n], busyAfterSend: true });
    const f = await O.findTab({ handle: o.stale, ptys: [o.pty] });
    assert.ok(f.tab, JSON.stringify(f));
    const r = await O.sendLine(f.tab, `${O.MARK} 넣기 시험 ${n}`);
    assert.equal(r.ok, true, `${n}번째 넣기 앞에서 바뀜: ${JSON.stringify(r)}`);
    const all = sent({ raw: true });
    assert.deepEqual(all.map((x) => [x.pty, x.text === '\r' ? 'Enter' : '글']), [[o.pty, '글'], [o.pty, 'Enter']], `${n}: ${JSON.stringify(all)}`);
  }
});

test('같은 터미널에 Claude 가 없으면(셸만 남음) 예전처럼 닫힌 탭: 승인은 25장 찾기로, 기다림에 머물지 않음', async () => {
  const o = orphan();
  const shell = { [o.pty]: ['', 'user@mac ~ %'] };
  setOrca({ terminals: [CONDUCTOR, { ...o.tab, agentIdentity: '' }, NOTIFIER], rotate: true, screens: shell });
  const f = await O.findTab({ handle: o.stale, ptys: [o.pty] });
  assert.equal(f.state, 'closed', JSON.stringify(f));
  assert.match(f.why, /같은 터미널에 Claude 가 없음/);
  // Orca 가 아직 Claude 로 보면 화면 한 번 못 알아본 것으로 닫지 않고 보통 탭처럼 기다림(둘째 검토)
  setOrca({ terminals: [CONDUCTOR, o.tab, NOTIFIER], rotate: true, screens: shell });
  const w = await O.findTab({ handle: o.stale, ptys: [o.pty] });
  assert.deepEqual([w.state, w.busy], ['none', true], JSON.stringify(w));
  setOrca({ terminals: [CONDUCTOR, { ...o.tab, connected: false }, NOTIFIER], rotate: true });
  assert.equal((await O.findTab({ handle: o.stale, ptys: [o.pty] })).state, 'closed', '끊긴 터미널은 닫힌 탭');
  setOrca({ terminals: [CONDUCTOR, { ...o.tab, writable: false }, NOTIFIER], rotate: true });
  assert.equal((await O.findTab({ handle: o.stale, ptys: [o.pty] })).state, 'locked', '쓰기만 막힌 터미널은 보통 탭처럼 기다림');
  setOrca({ terminals: [CONDUCTOR, o.tab, NOTIFIER], rotate: true });
  const ok = await O.findTab({ handle: o.stale, ptys: [o.pty] });
  assert.deepEqual([ok.state, ok.via], ['ok', 'pty']);
});

test('그 대화를 다른 탭에서 다시 열어 sc 를 불렀으면 옛 터미널(주인 없는 탭, Claude 살아 있음)이 아니라 다시 연 탭으로 승인 줄', async () => {
  const o = orphan();
  setOrca({ terminals: [CONDUCTOR, o.tab, NOTIFIER], rotate: true });
  const m = await goal();
  assert.equal((await sc(['take', m.ts], tabEnv(o))).code, 0);
  assert.equal((await sc(['say', m.ts, '--question', '외부 공유 링크도 볼까요?'], tabEnv(o))).code, 0);
  const held = jsonFiles(P.outbox()).map(readJson).find((x) => x.sort === 'question');
  const asf = join(T, `as-orph-${k}.md`);
  writeFileSync(asf, '외부 공유 링크도 같이 볼까요?');
  assert.equal((await sc(['pass', m.ts, held.id, '--as', asf, '--user-share'], condEnv)).code, 0);
  const a = await sc(['ask', m.ts, '--what', '보안 검토 고침을 저장소에 올리기', '--cmd', CMD], tabEnv(o));
  assert.equal(a.code, 0, a.err);
  const id = a.out.match(/승인 요청 ([0-9a-f]{10})/)[1];
  const cardTs = readJson(join(P.requests(), `${id}.json`)).cardTs;
  // 사용자가 같은 대화를 새 탭에서 다시 열고, 그 탭에서 sc 를 부름(옛 터미널의 Claude 도 아직 살아 있음)
  const NEW = { handle: `term_resumed${String(k).padStart(6, '0')}`, ptyId: `${o.pty}n`, worktreePath: WORK_DIR, title: '보안검토', connected: true, writable: true, agentIdentity: 'claude', orphaned: false, tabId: 'cccccccc-1111-4111-8111-000000000001', leafId: 'dddddddd-1111-4111-8111-000000000001' };
  setOrca({ ...orca(), terminals: [...orca().terminals, NEW] });
  const newEnv = { [H]: NEW.handle, [SID_NAME]: S };
  // 다시 연 탭이 sc 로 낸 진행 글(sc 가 글을 만든 때는 시험 시계로, follow 시험과 같은 꼴)
  clock += 5000;
  writeJson(join(P.outbox(), `${Date.now()}-${newId()}.json`), { id: newId(), kind: 'say', sort: 'progress', thread: m.ts, body: '보안 검토를 이어서 하는 중이에요.', tab: NEW.handle, session: S, created: clock });
  await W.processOutbox();
  assert.equal(W.state().sessionTabs[S]?.tab, NEW.handle);
  // 질문 답: 옛 터미널에 넣지 않고 지휘자에게(답은 옮기지 않음, 지휘자가 다시 연 탭에 전함)
  const toCond = () => sent().filter((x) => x.handle === CONDUCTOR.handle);
  const before = toCond().length;
  await W.onMessage(msg({ thread_ts: m.ts, text: '응 같이 봐 줘' }));
  await W.deliverOnce();
  await W.deliverOnce(); // 지휘자로 돌린 답은 다음 차례에
  assert.equal(sentTo(o.pty).filter((x) => /답글/.test(x.text)).length, 0, '답을 옛 터미널에 안 넣음');
  assert.equal(toCond().length, before + 1, `답은 지휘자에게: ${JSON.stringify(toCond().slice(-1))}`);
  assert.match(toCond().at(-1).text, /사용자가 슬랙 스레드 .* 에 말을 덧붙였어요/);
  assert.equal(await W.onInteractive({ type: 'block_actions', user: { id: OWNER, team_id: 'T1' }, channel: { id: CHANNEL }, message: { ts: cardTs, thread_ts: m.ts }, actions: [{ action_id: 'sc_approve', value: id }] }), 'approved');
  await W.deliverOnce();
  await W.deliverOnce(); // 옮긴 승인은 다음 차례에 새 탭으로
  const line = (x) => x.text.includes(`승인 요청 ${id} 를 사용자가 슬랙에서 승인했어요`);
  assert.equal(sentTo(o.pty).filter(line).length, 0, '옛 터미널에 안 넣음');
  assert.equal(sent({ raw: true }).filter((x) => x.handle === NEW.handle && line(x)).length, 1, JSON.stringify(sent({ raw: true }).slice(-3)));
  assert.match(readFileSync(P.log(), 'utf8'), /그 대화가 다른 탭으로 옮겨 감/);
  const v = await sc(['verify', id], newEnv);
  assert.equal(v.code, 0, v.err);
  assert.match(v.out, /^맞음: 승인 요청/);
});

test('주인 없는 지휘자 탭: 봇이 못 알아보면 sc 가 예전처럼 실패, 보통 탭일 때 봤으면 지휘자로 통과하고 봇을 다시 켜도 기억', async () => {
  const o = orphan();
  const [tabId, leafId] = o.pane.split(':');
  const C = { ...CONDUCTOR, handle: `term_condx${String(k).padStart(8, '0')}`, ptyId: `${o.pty}c`, tabId, leafId };
  const orph = (h) => ({ ...C, handle: h, orphaned: true, recordedPaneKey: o.pane, tabId: `pty:${C.ptyId}`, leafId: `pty:${C.ptyId}` });
  const cEnv = { [H]: C.handle, ORCA_PANE_KEY: o.pane, [SID_NAME]: SID_C, cwd: CONDUCTOR_DIR };
  const m = msg({ text: '보안 검토해 줘' });
  await W.onMessage(m);
  // 봇이 보통 탭일 때 본 적 없음: 지휘자 터미널 번호는 알지만 옛 손잡이가 지휘자인지 모름 → 예전처럼 실패
  setOrca({ terminals: [orph('term_orphc100001'), NOTIFIER], rotate: true });
  await W.processOutbox();
  assert.ok(W.state().condPtys.includes(C.ptyId), JSON.stringify(W.state().condPtys));
  const q1 = await sc(['say', m.ts, '--question', '외부 공유 링크도 볼까요?', '--user-share'], cEnv);
  assert.notEqual(q1.code, 0);
  assert.match(q1.err, /지휘자 탭인데 봇이 아직 알아보지 못함/);
  // 보통 탭일 때 봄 → 주인 없는 탭이 됨: 옛 손잡이를 지휘자로 적어 sc 도 지휘자로 봄
  setOrca({ terminals: [C, NOTIFIER] });
  clock += 61000;
  await W.processOutbox();
  setOrca({ terminals: [orph('term_orphc100002'), NOTIFIER], rotate: true });
  clock += 61000;
  await W.processOutbox();
  assert.ok(Object.hasOwn(W.state().conductors, C.handle), JSON.stringify(W.state().conductors));
  const q2 = await sc(['say', m.ts, '--question', '외부 공유 링크도 볼까요?', '--user-share'], cEnv);
  assert.equal(q2.code, 0, q2.err);
  // 봇을 다시 켜도(프로세스 기억이 비어도) bot.json 에서 되살려 지휘자로 봄
  assert.ok(W.state().seenPty.some(([h, p]) => h === C.handle && p === C.ptyId));
  O.clearSeen();
  assert.equal(await O.conductorTab(C.handle, { worktree: CONDUCTOR_DIR }), 'gone', '기억이 비면 못 찾음');
  W.init();
  assert.equal(await O.conductorTab(C.handle, { worktree: CONDUCTOR_DIR }), 'yes');
});

test('질문보다 앞선 다른 탭 기록으로는 옮겨 감으로 보지 않음(답은 그 터미널로)', async () => {
  const o = orphan();
  setOrca({ terminals: [CONDUCTOR, o.tab, NOTIFIER], rotate: true });
  const m = await goal();
  assert.equal((await sc(['take', m.ts], tabEnv(o))).code, 0);
  assert.equal((await sc(['say', m.ts, '--question', '외부 공유 링크도 볼까요?'], tabEnv(o))).code, 0);
  const held = jsonFiles(P.outbox()).map(readJson).find((x) => x.sort === 'question');
  const asf = join(T, `as-orph-${k}.md`);
  writeFileSync(asf, '외부 공유 링크도 같이 볼까요?');
  assert.equal((await sc(['pass', m.ts, held.id, '--as', asf, '--user-share'], condEnv)).code, 0);
  const OLDER = { handle: `term_before${String(k).padStart(7, '0')}`, ptyId: `${o.pty}b`, worktreePath: WORK_DIR, title: '보안검토', connected: true, writable: true, agentIdentity: 'claude', orphaned: false, tabId: 'cccccccc-1111-4111-8111-000000000002', leafId: 'dddddddd-1111-4111-8111-000000000002' };
  setOrca({ ...orca(), terminals: [...orca().terminals, OLDER], busyAfterSend: true });
  // 그 대화의 마지막 기록이 다른 탭인데 세션이 물은 때보다 앞섬(기록만 남은 옛 탭): 옮겨 간 것이 아님
  const q = W.state().threads[m.ts].question;
  assert.ok(q.asked > 0 && q.asked <= q.at, JSON.stringify(q));
  W.state().sessionTabs[S] = { tab: OLDER.handle, at: q.asked - 1000 };
  await W.onMessage(msg({ thread_ts: m.ts, text: '응 같이 봐 줘' }));
  await W.deliverOnce();
  assert.equal(sentTo(o.pty).filter((x) => /\[슬랙 사용자 답\]/.test(x.text)).length, 1, JSON.stringify(sent({ raw: true }).slice(-2)));
});

test('다시 연 탭이 카드 때 이미 있었으면 옮겨 감으로 보지 않고 같은 터미널에 승인 줄(25장 찾기가 그 탭을 안 고르므로, 둘째 검토)', async () => {
  const o = orphan();
  const B = { handle: `term_earlyb${String(k).padStart(7, '0')}`, ptyId: `${o.pty}e`, worktreePath: WORK_DIR, title: '보안검토', connected: true, writable: true, agentIdentity: 'claude', orphaned: false, tabId: 'cccccccc-1111-4111-8111-000000000003', leafId: 'dddddddd-1111-4111-8111-000000000003' };
  setOrca({ terminals: [CONDUCTOR, o.tab, B, NOTIFIER], rotate: true });
  const m = await goal();
  assert.equal((await sc(['take', m.ts], tabEnv(o))).code, 0);
  const a = await sc(['ask', m.ts, '--what', '보안 검토 고침을 저장소에 올리기', '--cmd', CMD], tabEnv(o));
  assert.equal(a.code, 0, a.err);
  const id = a.out.match(/승인 요청 ([0-9a-f]{10})/)[1];
  const cardTs = readJson(join(P.requests(), `${id}.json`)).cardTs;
  assert.ok(W.state().cards[id] && true);
  clock += 5000;
  writeJson(join(P.outbox(), `${Date.now()}-${newId()}.json`), { id: newId(), kind: 'say', sort: 'progress', thread: m.ts, body: '보안 검토를 이어서 하는 중이에요.', tab: B.handle, session: S, created: clock });
  await W.processOutbox();
  assert.equal(W.state().sessionTabs[S]?.tab, B.handle);
  setOrca({ ...orca(), screens: {} });
  assert.equal(await W.onInteractive({ type: 'block_actions', user: { id: OWNER, team_id: 'T1' }, channel: { id: CHANNEL }, message: { ts: cardTs, thread_ts: m.ts }, actions: [{ action_id: 'sc_approve', value: id }] }), 'approved');
  await W.deliverOnce();
  await W.deliverOnce();
  const line = (x) => x.text.includes(`승인 요청 ${id} 를 사용자가 슬랙에서 승인했어요`);
  assert.equal(sentTo(o.pty).filter(line).length, 1, JSON.stringify(sent({ raw: true }).slice(-3)) + readFileSync(P.log(), 'utf8').split('\n').slice(-4).join('\n'));
  assert.ok(!W.state().queue.some((x) => x.kind === 'lost'), '지휘자에게 「탭 없음」 줄 없음');
});

test('받아 둔 질문은 세션이 물은 때로 견줌: 물은 뒤 지휘자가 올리기 전에 다시 연 탭이 sc 를 불렀으면 답은 지휘자에게(둘째 검토)', async () => {
  const o = orphan();
  setOrca({ terminals: [CONDUCTOR, o.tab, NOTIFIER], rotate: true });
  const m = await goal();
  assert.equal((await sc(['take', m.ts], tabEnv(o))).code, 0);
  assert.equal((await sc(['say', m.ts, '--question', '외부 공유 링크도 볼까요?'], tabEnv(o))).code, 0);
  const held = jsonFiles(P.outbox()).map(readJson).find((x) => x.sort === 'question');
  const NEW = { handle: `term_resumq${String(k).padStart(7, '0')}`, ptyId: `${o.pty}q`, worktreePath: WORK_DIR, title: '보안검토', connected: true, writable: true, agentIdentity: 'claude', orphaned: false, tabId: 'cccccccc-1111-4111-8111-000000000004', leafId: 'dddddddd-1111-4111-8111-000000000004' };
  setOrca({ ...orca(), terminals: [...orca().terminals, NEW] });
  clock += 5000;
  writeJson(join(P.outbox(), `${Date.now()}-${newId()}.json`), { id: newId(), kind: 'say', sort: 'progress', thread: m.ts, body: '보안 검토를 이어서 하는 중이에요.', tab: NEW.handle, session: S, created: clock });
  await W.processOutbox();
  clock += 5000; // 지휘자는 그 뒤에 올림
  const asf = join(T, `as-orph-${k}.md`);
  writeFileSync(asf, '외부 공유 링크도 같이 볼까요?');
  assert.equal((await sc(['pass', m.ts, held.id, '--as', asf, '--user-share'], condEnv)).code, 0);
  const toCond = () => sent().filter((x) => x.handle === CONDUCTOR.handle);
  const before = toCond().length;
  await W.onMessage(msg({ thread_ts: m.ts, text: '응 같이 봐 줘' }));
  await W.deliverOnce();
  await W.deliverOnce();
  assert.equal(sentTo(o.pty).filter((x) => /\[슬랙 사용자 답\]/.test(x.text)).length, 0, '옛 터미널에 안 넣음');
  assert.equal(toCond().length, before + 1);
});

test('주인 없는 탭이 된 터미널의 옛 손잡이는 새 탭이 많이 생겨도 밀려나지 않음(둘째 검토)', async () => {
  const o = orphan();
  const C = { ...CONDUCTOR, handle: `term_condl${String(k).padStart(8, '0')}`, ptyId: `${o.pty}l` };
  setOrca({ terminals: [C, NOTIFIER] });
  assert.equal(await O.conductorTab(C.handle, { worktree: CONDUCTOR_DIR }), 'yes');
  const orph = { ...C, handle: 'term_orphl000001', orphaned: true, recordedPaneKey: o.pane, tabId: `pty:${C.ptyId}`, leafId: `pty:${C.ptyId}` };
  const many = Array.from({ length: 520 }, (_, i) => ({ handle: `term_many${k}x${String(i).padStart(5, '0')}`, ptyId: `${o.pty}m${i}`, worktreePath: WORK_DIR, title: '다른 일', connected: true, writable: true, agentIdentity: 'claude', orphaned: false }));
  setOrca({ terminals: [orph, ...many, NOTIFIER], rotate: true });
  assert.equal(await O.conductorTab(C.handle, { worktree: CONDUCTOR_DIR }), 'yes');
  assert.ok(O.seenPtys().some(([h]) => h === C.handle), '저장하는 200개에도 남음');
});

test('다시 연 탭을 그 뒤 다른 대화가 쓰면 옮겨 감으로 보지 않고 같은 터미널에 승인 줄(둘째 검토)', async () => {
  const o = orphan();
  setOrca({ terminals: [CONDUCTOR, o.tab, NOTIFIER], rotate: true });
  const m = await goal();
  assert.equal((await sc(['take', m.ts], tabEnv(o))).code, 0);
  const a = await sc(['ask', m.ts, '--what', '보안 검토 고침을 저장소에 올리기', '--cmd', CMD], tabEnv(o));
  assert.equal(a.code, 0, a.err);
  const id = a.out.match(/승인 요청 ([0-9a-f]{10})/)[1];
  const cardTs = readJson(join(P.requests(), `${id}.json`)).cardTs;
  const B = { handle: `term_shared${String(k).padStart(7, '0')}`, ptyId: `${o.pty}s`, worktreePath: WORK_DIR, title: '보안검토', connected: true, writable: true, agentIdentity: 'claude', orphaned: false, tabId: 'cccccccc-1111-4111-8111-000000000005', leafId: 'dddddddd-1111-4111-8111-000000000005' };
  setOrca({ ...orca(), terminals: [...orca().terminals, B], screens: {} });
  const OTHER = 'eeeeeeee-1111-4111-8111-00000000000e';
  W.state().sessionTabs[S] = { tab: B.handle, at: clock + 1000 };
  W.state().sessionTabs[OTHER] = { tab: B.handle, at: clock + 2000 };
  assert.equal(await W.onInteractive({ type: 'block_actions', user: { id: OWNER, team_id: 'T1' }, channel: { id: CHANNEL }, message: { ts: cardTs, thread_ts: m.ts }, actions: [{ action_id: 'sc_approve', value: id }] }), 'approved');
  await W.deliverOnce();
  await W.deliverOnce();
  const line = (x) => x.text.includes(`승인 요청 ${id} 를 사용자가 슬랙에서 승인했어요`);
  assert.equal(sentTo(o.pty).filter(line).length, 1, JSON.stringify(sent({ raw: true }).slice(-3)));
  assert.equal(sent({ raw: true }).filter((x) => x.handle === B.handle && line(x)).length, 0);
});
