// 일 하나 = 스레드 하나 · 양쪽 연동 · 사용자 몫만 슬랙에(큰 작업 하나는 스레드 하나, 기존 규칙대로).
//   대화 기록은 시험 폴더의 가짜만(SC_PROJECTS_DIR). 진짜 기록은 읽지 않음.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, readFileSync, writeFileSync, mkdirSync, appendFileSync, readdirSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { T, setOrca, sent, calls, resetSlack, msg, OWNER, CHANNEL, CONDUCTOR, WORKER, NOTIFIER, WORK_DIR, ROOT, BUSY, HOLD, TYPING } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const { P, readJson, writeJson, jsonFiles } = await import('../bot/lib/store.mjs');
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
  clock = Date.now();
});

const SID_W = 'aaaaaaaa-1111-4111-8111-000000000001'; // 일하는 세션의 Claude 세션(가짜)
const SID_C = 'cccccccc-1111-4111-8111-000000000003'; // 지휘자 세션(가짜)
async function sc(args, tab = WORKER.handle, sid = SID_W, cwd = WORK_DIR) {
  let done = false;
  const p = run(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), ...args], { cwd, env: { ...process.env, ORCA_TERMINAL_HANDLE: tab, CLAUDE_CODE_SESSION_ID: sid, SC_WAIT_MS: '8000' } }).then(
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
const posts = () => calls('chat.postMessage');
const top = () => posts().filter((c) => !c.args.thread_ts);
const inThread = (ts) => posts().filter((c) => c.args.thread_ts === ts);
const tsOf = (out) => (String(out).match(/스레드 (\d+\.\d+)/) || [])[1];

// 가짜 대화 기록: 그 세션 파일에 한 줄 더함
const TDIR = join(process.env.SC_PROJECTS_DIR, '-tmp-fake-project');
function typed(sid, text, at, o = {}) {
  mkdirSync(TDIR, { recursive: true });
  appendFileSync(join(TDIR, `${sid}.jsonl`), `${JSON.stringify({ type: 'user', timestamp: new Date(at).toISOString(), sessionId: sid, message: { role: 'user', content: text }, ...o })}\n`);
}
const orcaTick = async () => { clock += 6000; return W.processOrcaAnswers(); }; // 5초에 한 번만 보므로 시계를 밂

test('목표 스레드: 지휘자가 열고(goal new) 세션이 붙으면(take) 그 세션의 승인 새 글 · 알림판 글이 그 스레드로, 끝내면(goal done) 풀림', async () => {
  const g = await sc(['goal', 'new', '--topic', '꽃집 오픈 준비', '--text', '꽃집 오픈 준비를 시작했어요.'], CONDUCTOR.handle, SID_C);
  assert.equal(g.code, 0, g.err);
  const G = tsOf(g.out);
  assert.ok(G, g.out);
  assert.equal(top().length, 1, '목표 뿌리 하나');
  // 같은 이름으로 또 열면 그 스레드를 씀(새 글 0)
  const g2 = await sc(['goal', 'new', '--topic', '꽃집 오픈 준비'], CONDUCTOR.handle, SID_C);
  assert.match(g2.out, /같은 이름의 열린 목표 스레드가 있어 그 스레드를 써요/);
  assert.equal(tsOf(g2.out), G);
  assert.equal(top().length, 1);
  const t = await sc(['take', G]);
  assert.equal(t.code, 0, t.err);
  assert.equal(W.state().tabGoal[WORKER.handle].ts, G);
  // 맡은 세션이 「새 글」로 승인을 물어도 목표 스레드로(새 뿌리 0)
  const a = await sc(['ask', 'new', '--what', '꽃집 앱을 저장소에 올리기', '--cmd', ['git', 'push', 'origin', 'main'].join(' ')]);
  assert.equal(top().length, 1, a.out + a.err);
  assert.ok(inThread(G).some((c) => JSON.stringify(c.args.blocks || []).includes('꽃집 앱을 저장소에 올리기')), '승인 카드가 목표 스레드에');
  // 알림 탭이 그 세션 이름(--from)으로 낸 사용자 몫 결정도 같은 스레드에
  const n = await sc(['notify', '결정', '--from', '일하는 세션', '--user-share', '--text', '**꽃집 앱 main 에 올릴지**\n- 시험 통과\n- 추천: 올림'], NOTIFIER.handle, SID_C);
  assert.equal(n.code, 0, n.err);
  assert.match(n.out, /같은 일 스레드에 이어 달았어요/);
  assert.equal(top().length, 1);
  // 끝내면 탭이 풀리고, 그 뒤 새 글은 새 스레드
  const d = await sc(['goal', 'done', G], CONDUCTOR.handle, SID_C);
  assert.equal(d.code, 0, d.err);
  assert.equal(W.state().tabGoal[WORKER.handle], undefined);
  assert.ok(calls('chat.update').some((c) => c.args.ts === G && /끝남/.test(JSON.stringify(c.args))), '뿌리에 끝남');
  const n2 = await sc(['notify', '결정', '--from', '일하는 세션', '--user-share', '--text', '**다음 판 배포할지**\n- 추천: 배포'], NOTIFIER.handle, SID_C);
  assert.equal(n2.code, 0, n2.err);
  assert.equal(top().length, 2, '끝난 목표에는 이어 달지 않음');
  // 다른 Claude 세션이 된 탭은 목표에서 풀림(같은 탭이라도)
  const g3 = await sc(['goal', 'new', '--topic', '꽃집 둘째 판'], CONDUCTOR.handle, SID_C);
  const G3 = tsOf(g3.out);
  await sc(['take', G3]);
  const before = top().length;
  await sc(['ask', 'new', '--what', '둘째 판 올리기', '--cmd', ['git', 'push', 'origin', 'main'].join(' ')], WORKER.handle, 'bbbbbbbb-1111-4111-8111-000000000002');
  assert.equal(top().length, before + 1, '다른 세션은 새 스레드');
});

test('결정 알림은 사용자 몫 꼴만: 실무 결정은 올리지 않고 지휘자 탭으로 되돌림, --user-share 면 올림', async () => {
  const r = await sc(['notify', '결정', '--text', '**버튼 색을 파랑으로 할지**\n- 추천: 파랑'], NOTIFIER.handle, SID_C);
  assert.notEqual(r.code, 0);
  assert.match(r.err, /사용자 몫\(.*\) 꼴이 아니라 슬랙에 올리지 않았어요/);
  assert.equal(posts().length, 0, '슬랙에 아무것도 안 나감');
  await W.deliverOnce();
  const back = sent().filter((s) => s.handle === CONDUCTOR.handle);
  assert.ok(back.some((s) => /되돌|사용자 몫/.test(s.text)), JSON.stringify(sent()));
  const ok = await sc(['notify', '결정', '--user-share', '--text', '**버튼 색을 파랑으로 할지**\n- 추천: 파랑'], NOTIFIER.handle, SID_C);
  assert.equal(ok.code, 0, ok.err);
  assert.equal(top().length, 1);
  // 사용자 몫 꼴(push · 배포 · 남에게 나감 …)은 표시 없이도 올림
  const p = await sc(['notify', '결정', '--text', '**키트 main 에 올리기**\n- 시험 통과'], NOTIFIER.handle, SID_C);
  assert.equal(p.code, 0, p.err);
});

test('Orca 쪽 답 → 슬랙 닫기: 사람이 그 세션에 친 줄이면 승인 카드는 「처리됨(Orca 에서 답하심)」(승인 아님), 봇 · 지휘자 줄은 답이 아님, 지휘자 탭 카드는 안 봄, 기록 글자는 로그에 없음', async () => {
  const root = msg({ text: '꽃집 오픈 준비 해 줘' });
  await W.onMessage(root);
  await W.deliverOnce();
  await sc(['take', root.ts]);
  const a = await sc(['ask', root.ts, '--what', '꽃집 앱을 저장소에 올리기', '--cmd', ['git', 'push', 'origin', 'main'].join(' '), '--ttl', '30']);
  const card = Object.values(W.state().cards)[0];
  assert.ok(card, a.out + a.err);
  assert.equal(card.session, SID_W);
  // 지휘자 탭이 낸 카드(여러 일을 오가 아무 입력이나 답으로 보지 않음)
  const root2 = msg({ text: '둘째 일' });
  await W.onMessage(root2);
  await W.deliverOnce();
  await sc(['ask', root2.ts, '--what', '둘째 일 올리기', '--cmd', ['git', 'push', 'origin', 'dev'].join(' '), '--ttl', '30'], CONDUCTOR.handle, SID_C);
  assert.equal(Object.keys(W.state().cards).length, 2);
  // 봇이 넣은 줄 · 다른 세션 메시지 · 카드보다 앞선 줄은 답이 아님
  typed(SID_W, '[슬랙 지휘 봇] 사용자가 슬랙에서 글 1개를 보냈어요.', clock + 1000);
  typed(SID_W, '<cross-session-message from="지휘자">해 주세요</cross-session-message>', clock + 1100);
  typed(SID_W, '앞서 친 줄', card.cardAt - 5000);
  typed(SID_W, '도구 결과', clock + 1200, { toolUseResult: { ok: 1 } });
  assert.equal(await orcaTick(), 0);
  assert.ok(existsSync(join(P.requests(), `${card.id}.json`)), '아직 열림');
  // 사람이 그 탭에 직접 침
  const SECRET_WORDS = '올려도 돼 비밀말묶음77';
  typed(SID_W, SECRET_WORDS, clock + 2000);
  typed(SID_C, SECRET_WORDS, clock + 2000);
  assert.equal(await orcaTick(), 1, '일하는 세션 카드만 닫힘');
  const done = readJson(join(P.requestsDone(), `${card.id}.json`));
  assert.equal(done.status, 'answered-orca');
  assert.ok(calls('chat.update').some((c) => c.args.ts === card.cardTs && /처리됨\(Orca 에서 답하심, \d\d:\d\d\)\.\s*이 카드로는 승인되지 않아요/.test(c.args.text)));
  assert.deepEqual(readdirSync(P.approvals()).filter((x) => x.endsWith('.json')), [], '승인 기록 0(닫기 · 표시만)');
  assert.ok(existsSync(join(P.requests(), `${Object.keys(W.state().cards)[0]}.json`)), '지휘자 탭 카드는 그대로');
  assert.doesNotMatch(readFileSync(P.log(), 'utf8'), /비밀말묶음77/, '대화 글자는 로그에 안 남김');
  // 닫힌 카드의 단추를 눌러도 승인되지 않음
  const press = await W.onInteractive({ type: 'block_actions', user: { id: OWNER }, channel: { id: CHANNEL }, message: { ts: card.cardTs, thread_ts: root.ts }, actions: [{ action_id: 'sc_approve', value: card.id }] });
  assert.notEqual(press, 'approved', '닫힌 카드는 승인 안 됨');
  assert.deepEqual(readdirSync(P.approvals()).filter((x) => x.endsWith('.json')), [], String(press));
});

test('Orca 쪽 답 → 받아 둔 질문은 올리지 않음, 올린 질문은 단추를 「Orca 에서 답하심」으로 닫음', async () => {
  const root = msg({ text: '결제 붙여 줘' });
  await W.onMessage(root);
  await W.deliverOnce();
  await sc(['take', root.ts]);
  // 맡은 세션의 질문은 받아 둠(지휘자가 보고 올림)
  const q = await sc(['say', root.ts, '--question', '테스트 키로 먼저 붙일까요?']);
  assert.match(q.out, /받아 둠/);
  const held = jsonFiles(P.outbox()).map(readJson).find((o) => o.sort === 'question');
  assert.ok(held?.held);
  typed(SID_W, '테스트 키로 해', clock + 1000);
  assert.equal(await orcaTick(), 1);
  const f = readJson(join(P.outboxFailed(), `${held.id}.json`));
  assert.match(f.error, /사용자가 Orca 에서 그 세션에 직접 답해 올리지 않음/);
  // 둘째 질문은 지휘자가 고쳐 써서 올림(그 세션의 질문으로 남음) → 사람이 그 세션에 답하면 단추가 닫힘
  clock += 60000;
  const q2 = await sc(['say', root.ts, '--question', '운영 키는 다음 주에 바꿀까요?']);
  assert.match(q2.out, /받아 둠/);
  const held2 = jsonFiles(P.outbox()).map(readJson).find((o) => o.sort === 'question' && o.id !== held.id);
  const asf = join(T, 'as-q2.md');
  writeFileSync(asf, '운영 키는 다음 주에 바꿀까요?');
  const p = await sc(['pass', root.ts, held2.id, '--as', asf, '--user-share'], CONDUCTOR.handle, SID_C);
  assert.equal(p.code, 0, p.err);
  const th = W.state().threads[root.ts];
  assert.ok(th.question, '질문이 열림');
  assert.ok(th.yn && !th.yn.done, '예 · 아니오 단추');
  typed(SID_W, '응 다음 주에', clock + 1000);
  assert.equal(await orcaTick(), 1);
  assert.equal(th.question, null);
  assert.equal(th.yn.done.via, 'orca');
  // 그 뒤 단추를 누르면 「Orca 에서 이미 답하셨어요」
  const eph = () => calls('chat.postEphemeral').map((c) => c.args.text).join('\n');
  const r = await W.onInteractive({ type: 'block_actions', user: { id: OWNER }, channel: { id: CHANNEL }, message: { ts: th.yn.ts, thread_ts: root.ts }, actions: [{ action_id: 'sc_yn_yes', value: th.yn.id }] });
  assert.equal(r, 'already');
  assert.match(eph(), /Orca 에서 이미 답하셨어요/);
  assert.equal(sent().filter((x) => x.handle === WORKER.handle && /단추/.test(x.text)).length, 0, '답이 탭에 다시 가지 않음');
});

test('sc close: 지휘자가 Orca 에서 받은 답으로 그 스레드의 열린 결정 · 단추를 닫음(닫기 · 표시만), 다른 탭은 자기 것만', async () => {
  const n = await sc(['notify', '결정', '--text', '**안내 문자 베타를 다음 주에 다시 열까요?**\n- 추천: 다시 엶'], NOTIFIER.handle, SID_C);
  assert.equal(n.code, 0, n.err);
  const th = Object.values(W.state().threads).find((t) => t.notice?.kind === '결정');
  assert.ok(th.yn && !th.yn.done, '결정에 예 · 아니오 단추');
  const other = await sc(['close', th.ts], WORKER.handle);
  assert.equal(other.code, 0, other.err);
  assert.match(other.out, /닫을 열린 질문 · 승인 카드 · 알림판 항목이 없어요|없어요/);
  assert.ok(!th.yn.done, '다른 탭은 남의 결정을 못 닫음');
  const c = await sc(['close', th.ts], CONDUCTOR.handle, SID_C);
  assert.equal(c.code, 0, c.err);
  assert.equal(th.yn.done.via, 'orca');
  const ups = calls('chat.update').map((u) => JSON.stringify(u.args));
  assert.ok(ups.some((u) => u.includes('이 일은 처리됐어요(Orca 에서 답하심')), '자세한 글에 「처리됐어요(Orca 에서 답하심)」');
  assert.ok(calls('chat.update').some((u) => u.args.ts === th.ts && /처리됨\(Orca 에서 답하심/.test(JSON.stringify(u.args))), '뿌리 줄에도');
  // 닫힌 단추를 누르면 실행 · 전달 없이 「Orca 에서 이미 답하셨어요」
  const before = sent().length;
  const r = await W.onInteractive({ type: 'block_actions', user: { id: OWNER }, channel: { id: CHANNEL }, message: { ts: th.yn.ts, thread_ts: th.ts }, actions: [{ action_id: 'sc_yn_yes', value: th.yn.id }] });
  assert.equal(r, 'already');
  assert.match(calls('chat.postEphemeral').map((c) => c.args.text).join('\n'), /Orca 에서 이미 답하셨어요/);
  assert.equal(sent().length, before, '탭에 아무것도 안 감');
});

test('긴 문장 검사: 한 문장이 160자를 넘으면 sc 가 돌려줌(내용은 그대로 나눠 다시), 「## 자세한 내용」 아래 · 코드는 안 봄', async () => {
  const root = msg({ text: '정리해 줘' });
  await W.onMessage(root);
  await W.deliverOnce();
  const long = `${'가나다라마바사 '.repeat(22)}했어요.`;
  const f = join(T, 'long.md');
  writeFileSync(f, `정리했어요.\n${long}`);
  const r = await sc(['say', root.ts, '--result', f], CONDUCTOR.handle, SID_C);
  assert.notEqual(r.code, 0);
  assert.match(r.err, /한 문장이 160자를 넘어 슬랙에서 읽기 어려워 올리지 않았어요/);
  writeFileSync(f, `정리했어요.\n\n## 자세한 내용\n${long}\n\`\`\`\n${long}\n\`\`\``);
  const ok = await sc(['say', root.ts, '--result', f], CONDUCTOR.handle, SID_C);
  assert.equal(ok.code, 0, ok.err);
});

// ---------- 둘째 검토 고침 ----------
const WORKER2 = { ...WORKER, handle: 'term_worker00002', title: '둘째 세션' };
const DUTY = { ...WORKER, handle: 'term_duty000001', title: '당번' };
const SID_2 = 'bbbbbbbb-1111-4111-8111-000000000002';
const SID_D = 'dddddddd-1111-4111-8111-000000000004';
const failedErr = (id) => readJson(join(P.outboxFailed(), `${id}.json`))?.error || '';
const resFile = (name, body) => { const f = join(T, `${name}.md`); writeFileSync(f, body); return f; };
const SID_X = 'eeeeeeee-1111-4111-8111-000000000005'; // 이 아래 시험만 쓰는 세션(앞 시험의 가짜 기록 · 읽은 자리와 섞이지 않게)
const heldOf = (tab) => jsonFiles(P.outbox()).map(readJson).filter((o) => o?.held && o.tab === tab);

test('목표 스레드를 여러 세션이 함께: 다른 세션의 받아 둔 질문 · 결과를 닫지 않고, 지휘자 close 도 다른 세션 승인 카드는 그대로, --thread 결정은 다른 세션 카드로 건너뛰지 않음', async () => {
  setOrca({ terminals: [CONDUCTOR, WORKER, NOTIFIER, WORKER2] });
  const G = tsOf((await sc(['goal', 'new', '--topic', '꽃집 오픈 준비'], CONDUCTOR.handle, SID_C)).out);
  await sc(['take', G]);
  await sc(['take', G], WORKER2.handle, SID_2);
  { const x = await sc(['say', G, '--question', '꽃 사진을 먼저 고를까요?']); assert.match(x.out, /받아 둠/, x.err); }
  { const x = await sc(['say', G, '--question', '가격표를 먼저 고칠까요?'], WORKER2.handle, SID_2); assert.match(x.out, /받아 둠/, x.err); }
  assert.equal(heldOf(WORKER.handle).length, 1, '첫 세션 질문이 둘째 세션 질문으로 닫히지 않음');
  // 지휘자가 둘째 세션 질문을 고쳐 올려도 첫 세션 질문은 그대로 받아 둠
  const q2 = heldOf(WORKER2.handle)[0];
  const asf = join(T, 'as-goal-q2.md');
  writeFileSync(asf, '가격표를 먼저 고칠까요?');
  assert.equal((await sc(['pass', G, q2.id, '--as', asf, '--user-share'], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal(heldOf(WORKER.handle).length, 1);
  // 첫 세션 결과를 지휘자가 올리면 그 결과 기록은 첫 세션 탭(알림판 끝과 짝지음), 둘째 세션 질문 단추는 그대로
  { const x = await sc(['say', G, '--result', resFile('r-goal', '꽃 사진 열두 장을 골랐어요.')]); assert.match(x.out, /받아 둠/, x.err); }
  const r1 = heldOf(WORKER.handle).find((o) => o.sort === 'result');
  writeFileSync(asf, '꽃 사진 열두 장을 골랐어요.');
  assert.equal((await sc(['pass', G, r1.id, '--as', asf], CONDUCTOR.handle, SID_C)).code, 0);
  const th = W.state().threads[G];
  assert.equal(th.result.tab, WORKER.handle);
  assert.ok(th.question && th.question.tab === WORKER2.handle, '둘째 세션 질문이 열려 있음');
  assert.ok(th.yn && !th.yn.done, '둘째 세션 질문 단추가 닫히지 않음');
  assert.ok(!failedErr(heldOf(WORKER.handle)[0]?.id || 'x').includes('다른 결과'), '첫 세션 질문은 버려지지 않음');
  // 첫 세션 승인 카드 → 지휘자 close 로는 안 닫힘(그 세션 탭의 답 · 그 세션 close 로 닫힘)
  await sc(['ask', G, '--what', '꽃집 앱을 저장소에 올리기', '--cmd', ['git', 'push', 'origin', 'main'].join(' ')]);
  const card = Object.values(W.state().cards).find((c) => c.thread === G);
  assert.ok(card);
  await sc(['close', G], CONDUCTOR.handle, SID_C);
  assert.equal(readJson(join(P.requests(), `${card.id}.json`)).status, 'pending', '다른 세션 승인 카드는 지휘자 close 로 안 닫힘');
  // 그 카드가 열려 있어도 알림 탭의 사용자 몫 결정(--thread G)은 건너뛰지 않고 이어 담
  const n = await sc(['notify', '결정', '--thread', G, '--from', '둘째 세션', '--user-share', '--text', '**가격표 판을 main 에 올릴지**\n- 추천: 올림'], NOTIFIER.handle, SID_C);
  assert.equal(n.code, 0, n.err);
  assert.doesNotMatch(n.out, /안 올림/);
  assert.ok(inThread(G).some((c) => /가격표 판을 main 에 올릴지/.test(JSON.stringify(c.args))));
  // 지휘자 · 알림 탭은 목표를 맡지 않음
  const t = await sc(['take', G], CONDUCTOR.handle, SID_C);
  assert.notEqual(t.code, 0);
  assert.match(t.err + t.out, /목표 스레드를 맡지 않아요/);
});

test('사람 말이 아닌 줄([꼬리표] · 끊김 표시) · 일하는 중 쳐 둔 말은 카드를 닫지 않음, 당번 탭 질문은 저절로 닫지 않음', async () => {
  const root = msg({ text: '꽃집 앱 올려 줘' });
  await W.onMessage(root);
  await W.deliverOnce();
  await sc(['take', root.ts], WORKER.handle, SID_X);
  clock += 1000;
  mkdirSync(TDIR, { recursive: true });
  const typedAt = clock; // 카드보다 먼저 쳐 둔 말
  appendFileSync(join(TDIR, `${SID_X}.jsonl`), `${JSON.stringify({ type: 'queue-operation', operation: 'enqueue', timestamp: new Date(typedAt).toISOString(), sessionId: SID_X, content: '그리고 사진도 봐 줘' })}\n`);
  clock += 1000;
  await sc(['ask', root.ts, '--what', '꽃집 앱을 저장소에 올리기', '--cmd', ['git', 'push', 'origin', 'main'].join(' ')], WORKER.handle, SID_X);
  const card = Object.values(W.state().cards).find((c) => c.thread === root.ts);
  assert.ok(card);
  for (const line of ['[자동 이어하기] 이어서 해 주세요', '[계정 전환 자동 이어하기] 계속', '[Request interrupted by user]', '[보류전문가 봇] 새 보류 3건']) {
    typed(SID_X, line, clock + 1000);
    assert.equal(await orcaTick(), 0, line);
  }
  typed(SID_X, '그리고 사진도 봐 줘', clock + 1000); // 쳐 둔 말이 이제 제출됨(친 때는 카드 전)
  assert.equal(await orcaTick(), 0, '쳐 둔 말은 친 때로 셈');
  assert.equal(readJson(join(P.requests(), `${card.id}.json`)).status, 'pending');
  typed(SID_X, '[Image #1] 이거 보고 올려', clock + 1000);
  assert.equal(await orcaTick(), 1, '그림 붙인 사람 말은 답');
  // 당번 탭의 받아 둔 질문: 사용자가 당번 탭에 다른 말을 쳐도 버리지 않음
  setOrca({ terminals: [CONDUCTOR, WORKER, NOTIFIER, DUTY] });
  const q = await sc(['say', root.ts, '--question', '이 허용 창을 눌러도 될까요?'], DUTY.handle, SID_D);
  assert.match(q.out, /받아 둠/);
  typed(SID_D, '다른 일 하나 해 줘', clock + 1000);
  await orcaTick();
  assert.equal(heldOf(DUTY.handle).length, 1, '당번 질문은 sc close · 통과로만');
});

test('--thread 알림은 그 스레드에: 사용자 글 스레드의 지휘자 답 · 끝난 목표 · 몰림 중에도 묶지 않음, 모르는 스레드는 채널에 안 내고 돌려줌', async () => {
  const root = msg({ text: '할 일 정리해 줘' });
  await W.onMessage(root);
  const before = top().length;
  const a = await sc(['notify', '답', '--thread', root.ts, '--from', '지휘자', '--text', '할 일을 정리했어요.'], CONDUCTOR.handle, SID_C);
  assert.equal(a.code, 0, a.err);
  assert.equal(top().length, before, '채널 새 글 없음');
  assert.ok(inThread(root.ts).some((c) => /할 일을 정리했어요/.test(JSON.stringify(c.args))));
  // 몰림 중(10분 안 알림 셋)에도 --thread 알림은 묶지 않고 그 스레드에
  const G = tsOf((await sc(['goal', 'new', '--topic', '베타 점검'], CONDUCTOR.handle, SID_C)).out);
  W.state().noticeLog = [clock, clock, clock];
  const b = await sc(['notify', '할 일', '--thread', G, '--from', '일하는 세션', '--text', '**베타 점검표를 봐 주세요**\n- 열두 줄', '--user-share'], NOTIFIER.handle, SID_C);
  assert.equal(b.code, 0, b.err);
  assert.doesNotMatch(b.out, /묶/);
  assert.ok(!W.state().noticeBundle?.items?.length, '묶음에 안 들어감');
  assert.ok(inThread(G).some((c) => /베타 점검표를 봐 주세요/.test(JSON.stringify(c.args))));
  // 끝난 목표 스레드도 짚으면 거기에
  await sc(['goal', 'done', G], CONDUCTOR.handle, SID_C);
  await sc(['notify', '답', '--thread', G, '--from', '지휘자', '--text', '베타 점검을 마쳤어요.'], CONDUCTOR.handle, SID_C);
  assert.ok(inThread(G).some((c) => /베타 점검을 마쳤어요/.test(JSON.stringify(c.args))));
  // 봇이 모르는 스레드
  const c = await sc(['notify', '답', '--thread', '1732499999.000001', '--from', '지휘자', '--text', '없는 스레드예요.'], CONDUCTOR.handle, SID_C);
  assert.notEqual(c.code, 0);
  assert.match(c.err + c.out, /봇이 모르는 스레드/);
  assert.ok(!posts().some((x) => /없는 스레드예요/.test(JSON.stringify(x.args))));
});

test('머리 반응: --new --from 답 스레드는 결과까지 일하는 중(⏳), 맡은 탭이 1시간 넘게 조용하면 멈춤(⏸), 결과가 오르면 끝(✅), 목표 스레드는 goal done 에 끝', async () => {
  const faces = () => calls().filter((c) => /^reactions\./.test(c.method)).map((c) => `${c.method === 'reactions.add' ? '+' : '-'}${c.args.name}@${c.args.timestamp}`);
  const a = await sc(['notify', '답', '--new', '--from', '일하는 세션', '--text', '꽃집 문안 고치기를 맡겼어요.'], CONDUCTOR.handle, SID_C);
  assert.equal(a.code, 0, a.err);
  const R = top().at(-1).ts || Object.values(W.state().threads).find((t) => t.watch)?.ts;
  const th = W.state().threads[R];
  assert.equal(th.status, 'working', '만들자마자 끝남으로 찍지 않음');
  assert.ok(th.watch && th.marks);
  clock += 61000;
  await W.processMarks();
  assert.deepEqual(faces(), [`+hourglass_flowing_sand@${R}`]);
  // 1시간 넘게 그 탭 화면에 출력이 없음 → 멈춤
  setOrca({ terminals: [CONDUCTOR, { ...WORKER, lastOutputAt: clock }, NOTIFIER] });
  clock += 3600000 + 61000;
  await W.processMarks();
  assert.deepEqual(faces().slice(1), [`+double_vertical_bar@${R}`, `-hourglass_flowing_sand@${R}`]);
  // 다시 움직이면 작업 중
  setOrca({ terminals: [CONDUCTOR, { ...WORKER, lastOutputAt: clock }, NOTIFIER] });
  clock += 61000;
  await W.processMarks();
  assert.deepEqual(faces().slice(3), [`+hourglass_flowing_sand@${R}`, `-double_vertical_bar@${R}`]);
  // 결과(받아 둠 → 지휘자 pass --as) → 끝
  { const x = await sc(['say', R, '--result', resFile('r-watch', '문안 세 곳을 고쳤어요.')]); assert.match(x.out, /받아 둠/, x.err); }
  const r = jsonFiles(P.outbox()).map(readJson).find((o) => o?.held && o.sort === 'result');
  const asf = join(T, 'as-watch.md');
  writeFileSync(asf, '문안 세 곳을 고쳤어요.');
  assert.equal((await sc(['pass', R, r.id, '--as', asf], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal(W.state().threads[R].status, 'done');
  clock += 61000;
  await W.processMarks();
  assert.deepEqual(faces().slice(5), [`+white_check_mark@${R}`, `-hourglass_flowing_sand@${R}`]);
  // 목표 스레드: 열면 ⏳, goal done 이면 ✅
  const G = tsOf((await sc(['goal', 'new', '--topic', '가게 정리'], CONDUCTOR.handle, SID_C)).out);
  clock += 61000;
  await W.processMarks();
  assert.ok(faces().includes(`+hourglass_flowing_sand@${G}`));
  await sc(['goal', 'done', G], CONDUCTOR.handle, SID_C);
  clock += 61000;
  await W.processMarks();
  assert.ok(faces().includes(`+white_check_mark@${G}`));
  // 그냥 답(--new 없이 · 지휘자 자신 --from) 스레드는 반응 없음
  const n = faces().length;
  await sc(['notify', '답', '--new', '--from', '지휘자', '--text', '오늘 일정을 정리했어요.'], CONDUCTOR.handle, SID_C);
  clock += 61000;
  await W.processMarks();
  assert.equal(faces().length, n);
});

test('넣기 바로 전 화면 다시 보기: 입력 칸에 쓰는 글이 있으면 넣지 않고 기다림(실패로 세지 않음)', async () => {
  const O = await import('../bot/lib/orca.mjs');
  const typing = ['● 앞 대화', '', '─'.repeat(40), '❯ 자 그럼 다', '─'.repeat(40), '  ⏵⏵ bypass permissions on (shift+tab to cycle)'];
  setOrca({ screens: { [CONDUCTOR.handle]: typing } });
  const r = await O.sendLine(CONDUCTOR, `${O.MARK} 시험 줄`);
  assert.equal(r.ok, false);
  assert.equal(r.busy, true);
  assert.equal(sent().length, 0, '치는 중인 글 사이에 넣지 않음');
  setOrca();
  assert.equal((await O.sendLine(CONDUCTOR, `${O.MARK} 시험 줄`)).ok, true);
  assert.equal(sent().length, 1);
});

test('당번 몫 기다림: 탭 제목을 못 읽은 차례에도 기억한 지휘자 · 알림 탭 창은 바로 올림', () => {
  W.state().conductors = { [CONDUCTOR.handle]: { at: clock } };
  W.state().speakers = { [NOTIFIER.handle]: { at: clock } };
  assert.equal(W.dutyHold({ tool: 'Bash', tab: CONDUCTOR.handle, tabTitle: '', input: { command: 'ls' } }), false);
  assert.equal(W.dutyHold({ tool: 'Bash', tab: NOTIFIER.handle, tabTitle: '', input: { command: 'ls' } }), false);
  assert.equal(W.dutyHold({ tool: 'Bash', tab: WORKER.handle, tabTitle: '', input: { command: 'ls' } }), true, '다른 탭은 당번 몫');
});

test('둘째 검토 다음: 목표 스레드 글에 「보내신 글」 줄 없음, 머리 반응은 한 차례에 Orca 목록 한 번, 맡은 탭 번호로도 찾고, 끝난 뒤 다시 일하면 ⏳, 넣기 전 일하는 중이면 그렇게 적음', async () => {
  const { ORCA_STATE } = await import('./helpers.mjs');
  const listN = () => { const f = ORCA_STATE.replace(/\.json$/, '.list.jsonl'); return existsSync(f) ? readFileSync(f, 'utf8').split('\n').filter(Boolean).length : 0; };
  // 목표 스레드 결과 · 질문에 사용자가 보낸 글처럼 목표 이름이 붙지 않음
  const G = tsOf((await sc(['goal', 'new', '--topic', '꽃집 오픈 준비'], CONDUCTOR.handle, SID_C)).out);
  await sc(['say', G, '--result', resFile('r-goal-asked', '꽃 사진 열두 장을 골랐어요.')], CONDUCTOR.handle, SID_C);
  assert.ok(!inThread(G).some((c) => /보내신 글/.test(JSON.stringify(c.args))), '목표 이름은 사용자가 보낸 글이 아님');
  // 목표 스레드 넷이 모두 1시간 넘게 조용해도 Orca 목록은 한 차례에 한 번
  const gs = [];
  for (const t of ['가', '나', '다', '라']) gs.push(tsOf((await sc(['goal', 'new', '--topic', `정리 ${t}`], CONDUCTOR.handle, SID_C)).out));
  for (const g of gs) await sc(['take', g]);
  setOrca({ terminals: [CONDUCTOR, { ...WORKER, lastOutputAt: clock }, NOTIFIER], countList: true });
  const ln = () => { const f = ORCA_STATE.replace(/\.json$/, '.list.jsonl'); return f; };
  rmSync(ln(), { force: true });
  clock += 2 * 3600000;
  await W.processMarks();
  assert.equal(listN(), 1, '스레드마다 따로 부르지 않음');
  clock += 61000;
  await W.processMarks();
  assert.equal(listN(), 2);
  // 맡은 답 스레드: --from 이 탭 제목과 달라도 sc take 한 탭(맡은 탭 번호)이 움직이면 ⏸ 아님
  const a = await sc(['notify', '답', '--new', '--from', '꽃집 앱 세션', '--text', '꽃집 문안 고치기를 맡겼어요.'], CONDUCTOR.handle, SID_C);
  assert.equal(a.code, 0, a.err);
  const R = Object.values(W.state().threads).find((t) => t.watch && t.watch.from === '꽃집 앱 세션').ts;
  await sc(['take', R], WORKER.handle, SID_X);
  setOrca({ terminals: [CONDUCTOR, { ...WORKER, lastOutputAt: clock }, NOTIFIER] });
  clock += 3600000 + 1000;
  setOrca({ terminals: [CONDUCTOR, { ...WORKER, lastOutputAt: clock - 1000 }, NOTIFIER] });
  clock += 61000;
  await W.processMarks();
  assert.equal(W.state().threads[R].mark, 'work', '맡은 탭이 일하는 중');
  // 결과 → ✅, 사용자가 이어 답글을 달아 다시 일하면 ⏳
  const x = await sc(['say', R, '--result', resFile('r-watch2', '문안 세 곳을 고쳤어요.')], WORKER.handle, SID_X);
  const held = jsonFiles(P.outbox()).map(readJson).find((o) => o?.held && o.sort === 'result' && o.thread === R);
  assert.ok(held, x.out + x.err);
  assert.equal((await sc(['pass', R, held.id, '--as', resFile('as-watch2', '문안 세 곳을 고쳤어요.')], CONDUCTOR.handle, SID_C)).code, 0);
  clock += 61000;
  await W.processMarks();
  assert.equal(W.state().threads[R].mark, 'done');
  await W.onMessage(msg({ thread_ts: R, text: '하나만 더 고쳐 줘' }));
  await W.deliverOnce(); // 받아 둔 결과 알림 줄이 먼저(탭에만 가는 줄은 따로 넘어감)
  await W.deliverOnce();
  assert.notEqual(W.state().threads[R].status, 'done');
  clock += 61000;
  await W.processMarks();
  assert.equal(W.state().threads[R].mark, 'work', '끝난 뒤 다시 일하면 ⏳');
  // 넣기 바로 전에 본 화면에 창이 떠 있으면 그렇게 돌려줌(일하는 중이고 입력 칸이 비면 넣음)
  const O = await import('../bot/lib/orca.mjs');
  setOrca({ screens: { [CONDUCTOR.handle]: HOLD } });
  const r = await O.sendLine(CONDUCTOR, `${O.MARK} 시험 줄`);
  assert.equal(r.busy, true);
  assert.equal(r.state, 'dialog');
  setOrca({ screens: { [CONDUCTOR.handle]: BUSY } });
  assert.equal((await O.sendLine(CONDUCTOR, `${O.MARK} 시험 줄`)).ok, true);
});

test('sc 는 모르는 옵션 · 옵션 없는 남는 값을 조용히 넘기지 않음(옛 sc 는 pass --as 를 모른 채 넘김)', async () => {
  const G = tsOf((await sc(['goal', 'new', '--topic', '가게 문안'], CONDUCTOR.handle, SID_C)).out);
  const before = posts().length;
  const a = await sc(['pass', G, 'abcdef0123', '--sa', 'x.md'], CONDUCTOR.handle, SID_C);
  assert.notEqual(a.code, 0);
  assert.match(a.err, /sc pass 는 --sa 를 몰라요/);
  const b = await sc(['say', G, '--question', '첫', '둘째 낱말'], CONDUCTOR.handle, SID_C);
  assert.notEqual(b.code, 0);
  assert.match(b.err, /옵션 없는 값 「둘째 낱말」/);
  const c = await sc(['notify', '답', '--thread', G, '--froom', '지휘자', '--text', '가게 문안을 고쳤어요.'], CONDUCTOR.handle, SID_C);
  assert.notEqual(c.code, 0);
  assert.match(c.err, /--froom 를 몰라요/);
  assert.equal(posts().length, before, '하나도 안 올라감');
  // 되는 꼴은 그대로
  assert.equal((await sc(['goal', 'done', G], CONDUCTOR.handle, SID_C)).code, 0);
});

test('결과 칸 알림 헛알림 고침: 「## 직접 하실 일」 · 「확인했어요」도 칸으로 보고, 지휘자 탭 결과 글은 칸 검사 없음', async () => {
  const good = '**매장 문안을 고쳤어요.**\n## 바뀐 것\n- 문안을 바꿨어요.\n## 확인한 것\n- 프리뷰에서 봤어요.\n## 직접 하실 일\n- 배포 여부를 정해 주세요.\n## 남은 걱정\n- 없어요.';
  const G0 = tsOf((await sc(['goal', 'new', '--topic', '매장 문안 앞'], CONDUCTOR.handle, SID_C)).out);
  const gaps = async (name, body) => (await sc(['say', G0, '--result', resFile(name, body)], WORKER.handle, SID_W)).err.split('\n').filter((l) => /결과 글에 .+이 안 보여요/.test(l));
  assert.deepEqual(await gaps('r-g1', good), []);
  assert.deepEqual(await gaps('r-g2', good.replace('## 확인한 것\n- 프리뷰에서 봤어요.', '- 프리뷰에서 직접 확인했어요.')), []);
  assert.equal((await gaps('r-g3', good.replace('## 직접 하실 일\n- 배포 여부를 정해 주세요.\n', ''))).length, 1, '정말 없으면 알림');
  // 지휘자 탭(봇이 적어 둔 지휘자 탭 번호): 덧붙임 글에 칸이 없어도 알림 없음, 지휘자 아닌 탭은 그대로 알림
  const G = tsOf((await sc(['goal', 'new', '--topic', '매장 문안'], CONDUCTOR.handle, SID_C)).out);
  W.state().conductors = { [CONDUCTOR.handle]: Date.now() };
  writeJson(P.bot(), W.state());
  const add = resFile('r-cond-add', '**위 글에 두 가지를 더해요.**\n## 알아 두실 것\n- 키 지킴 장치는 따로 여쭤요.');
  const c = await sc(['say', G, '--result', add], CONDUCTOR.handle, SID_C);
  assert.equal(c.code, 0, c.err);
  assert.doesNotMatch(c.err, /이 안 보여요/);
  const w = await sc(['say', G, '--result', add], WORKER.handle, SID_W);
  assert.match(w.err, /확인한 것이 안 보여요/);
  // 칸 이름 머리말 없이 불릿으로 써도 알아봄
  assert.deepEqual(await gaps('r-g4', '**매장 문안을 고쳤어요.**\n- 문안을 바꿨어요.\n- 프리뷰에서 직접 확인했어요.\n- 직접 하실 일은 없어요.\n- 남은 걱정은 없어요.'), []);
});

test('고침: 같은 글을 고쳐 낸 옛 결과 알림은 버리고 마지막 하나만(다른 결과는 쌓음), 지휘자가 이미 올린 글 알림도 버림, 탭 출력이 막 있어도 입력 칸이 비면 넣음', async () => {
  setOrca({ screens: { [CONDUCTOR.handle]: HOLD } });
  const G = tsOf((await sc(['goal', 'new', '--topic', '빌더 결과 정리'], CONDUCTOR.handle, SID_C)).out);
  await sc(['take', G], WORKER.handle, SID_X);
  const idOf = (x) => (String(x.out).match(/([0-9a-f]{10})\s*$/) || [])[1];
  const a = idOf(await sc(['say', G, '--result', resFile('r-sup1', '빌더 첫 결과예요.')], WORKER.handle, SID_X));
  const b = idOf(await sc(['say', G, '--result', resFile('r-sup2', '빌더 첫 결과예요.\n\n- 고친 곳 하나')], WORKER.handle, SID_X));
  assert.ok(a && b && a !== b);
  const heldLines = () => W.state().queue.filter((x) => x.kind === 'held' && x.thread === G).map((x) => x.rid);
  assert.deepEqual(heldLines(), [b], '옛 결과 알림 줄은 대기열에서 빠짐');
  // 지휘자가 넣기 전에 --as 로 대신 올리면 그 알림 줄도 넣지 않음
  const asf = resFile('as-sup', '빌더 결과를 정리했어요.');
  assert.equal((await sc(['pass', G, b, '--as', asf], CONDUCTOR.handle, SID_C)).code, 0);
  setOrca();
  await W.deliverOnce();
  assert.ok(!sent().some((x) => x.text.includes(a) || x.text.includes(b)), '닫힌 글 · 올라간 글 알림은 안 넣음');
  assert.deepEqual(heldLines(), []);
  // 예전에는 탭 출력이 20초 조용할 때만 넣어 일하는 내내 묵었다. 이제 입력 칸에 쓰던 글이 있을 때만 기다리고,
  //   일하는 중(출력이 막 있음)이어도 입력 칸이 비면 바로 넣음
  const c = idOf(await sc(['say', G, '--result', resFile('r-sup3', '빌더 셋째 결과예요.')], WORKER.handle, SID_X));
  setOrca({ terminals: [{ ...CONDUCTOR, lastOutputAt: clock - 1000 }, WORKER, NOTIFIER], screens: { [CONDUCTOR.handle]: TYPING } });
  await W.deliverOnce();
  assert.ok(!sent().some((x) => x.text.includes(c)), '쓰던 글이 있으면 기다림');
  assert.equal(W.state().queue.find((x) => x.rid === c)?.state, 'input');
  setOrca({ terminals: [{ ...CONDUCTOR, lastOutputAt: clock - 1000 }, WORKER, NOTIFIER], screens: { [CONDUCTOR.handle]: BUSY } });
  await W.deliverOnce();
  assert.ok(sent().some((x) => x.text.includes(c)), '일하는 중이어도 입력 칸이 비면 넣음');
});

test('작업 끝 검토 고침: sc 옵션은 갈래마다(goal done · notify 끝남은 글을 안 받음), pass 는 --topic 을 받고, 첫 값을 빠뜨리면 그것부터 알려 줌', async () => {
  const G = tsOf((await sc(['goal', 'new', '--topic', '옵션 갈래'], CONDUCTOR.handle, SID_C)).out);
  const p = await sc(['pass', G, 'abcdef0123', '--as', 'x.md', '--topic', '가게'], CONDUCTOR.handle, SID_C);
  assert.doesNotMatch(p.err, /몰라요/);
  for (const [args, re] of [
    [['close', G, '--topic', '가게'], /sc close 는 --topic 를 몰라요/],
    [['goal', 'done', G, '--text', '마무리 인사'], /sc goal done 는 --text 를 몰라요/],
    [['notify', '끝남', '--item', '3', '--text', '처리했어요'], /sc notify 끝남 는 --text 를 몰라요/],
    [['say', '--progress', '진행'], /sc say 다음에는 스레드 번호부터/],
  ]) {
    const r = await sc(args, CONDUCTOR.handle, SID_C);
    assert.notEqual(r.code, 0, args.join(' '));
    assert.match(r.err, re, args.join(' '));
  }
});

test('sc say --result 에 파일 대신 글을 넣으면 글을 되풀이하지 않고 한 줄로 실패, 마지막 줄도 실패, 대기열에 아무것도 없음', async () => {
  const G1 = tsOf((await sc(['goal', 'new', '--topic', '도어락 고르기 앞'], CONDUCTOR.handle, SID_C)).out);
  const before = jsonFiles(P.outbox()).length;
  const body = '**도어락 셋을 견줬어요.**\n## 바뀐 것\n- 표를 만들었어요.\n## 남은 걱정\n- 설치비가 달라요.';
  const r = await sc(['say', G1, '--result', body]);
  assert.equal(r.code, 2);
  const lines = r.err.trim().split('\n');
  assert.equal(lines.length, 1, r.err);
  assert.match(lines.at(-1), /^실패: --result 에는 결과 파일 경로를 줘야 해요\. 글\(5줄 · \d+자\)이 와서 아무것도 올리지 않았어요/);
  assert.ok(!r.err.includes('설치비'), '글을 되풀이해 찍지 않음');
  const one = await sc(['say', G1, '--result', '없는-결과.md']);
  assert.match(one.err, /^실패: 결과 파일이 없음: 없는-결과\.md\. 아무것도 올리지 않았어요/);
  assert.equal(jsonFiles(P.outbox()).length, before, '대기열에 안 남음');
});

test('sc say --note · --question · --progress 에 글 대신 파일 경로만 넣으면 거절(지휘자 탭 포함)', async () => {
  const G2 = tsOf((await sc(['goal', 'new', '--topic', '경로 글 막기 앞'], CONDUCTOR.handle, SID_C)).out);
  const before = jsonFiles(P.outbox()).length;
  for (const [sort, body] of [['--note', '/private/tmp/x/scratchpad/x.md'], ['--question', '~/notes/q.txt'], ['--progress', '/tmp/a.markdown']]) {
    for (const [tab, sid] of [[CONDUCTOR.handle, SID_C], [WORKER.handle, SID_W]]) {
      const r = await sc(['say', G2, sort, body], tab, sid);
      assert.equal(r.code, 2, `${sort} ${body}`);
      assert.match(r.err, /^실패: 글 대신 파일 경로예요, 내용을 넣으세요/, r.err);
    }
  }
  assert.equal(jsonFiles(P.outbox()).length, before, '대기열에 안 남음');
  // 글 속에 경로가 든 것 · 확장자 없는 경로 꼴 글은 그대로 받음
  assert.equal((await sc(['say', G2, '--note', '정리는 /tmp/x.md 에 있어요'], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal((await sc(['say', G2, '--progress', '/healthz 확인 중'], CONDUCTOR.handle, SID_C)).code, 0);
});
