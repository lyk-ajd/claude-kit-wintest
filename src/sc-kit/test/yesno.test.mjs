// 「예」 · 「아니오」 단추.
// 이 더한 셋: 첫 줄이 「~할까요?」 한 문장일 때만(묶은 결정 · 고르는 물음은 없음, --no-buttons 로 끔), 아니오는 까닭을 묻는 한 줄, 예는 실행 승인이 아님.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, sent, calls, resetSlack, msg, OWNER, CHANNEL, CONDUCTOR, WORKER, WORK_DIR, ROOT, T, NOTIFIER } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const { P, readJson, jsonFiles } = await import('../bot/lib/store.mjs');
const V = await import('../bot/lib/voice.mjs');
const { MARK } = await import('../bot/lib/orca.mjs');
const { checkSlackApproval } = await import('../hooks/slack-approval.mjs');
const run = promisify(execFile);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let clock = Date.now();
globalThis.__scNow = () => clock;
beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  W.init();
  resetSlack();
  setOrca();
  clock = Date.now();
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
const INBOX = NOTIFIER.handle;
const posts = () => calls('chat.postMessage');
const actionsOf = (c) => (c?.args.blocks || []).filter((b) => b.type === 'actions');
const press = (th, action, { user = OWNER, ts, value } = {}) => W.onInteractive({ type: 'block_actions', user: { id: user, team_id: 'T1' }, channel: { id: CHANNEL }, message: { ts: ts ?? th.yn?.ts, thread_ts: th.ts }, actions: [{ action_id: action, value: value ?? th.yn?.id }] });
let item = 40;
async function decision(text, extra = []) {
  clock += W.BURST_MS; // 몰림 묶기(10분 안 넷째부터 한 글)에 안 걸리게, 묶기는 notice.test.mjs 에서
  // 단추 시험이라 사용자 몫 결정을 글마다 새 스레드로 냄(사용자 몫 가르기 · 같은 일 이어 달기는 notice.test.mjs)
  const r = await sc(['notify', '결정', '--item', String(++item), '--from', '일하는 세션', '--text', text, '--user-share', '--new', ...extra], INBOX);
  assert.equal(r.code, 0, r.err);
  const ts = r.out.match(/스레드 (\d+\.\d+)/)[1];
  return { ts, th: W.state().threads[ts], detail: posts().find((c) => c.args.thread_ts === ts) };
}

test('단추를 붙일 글 가르기(yesNoOf): 첫 줄이 「~할까요?」 · 「~되나요?」 한 문장만', () => {
  for (const s of ['허용 창도 슬랙에서 받을까요?', '**키트를 main 에 올릴까요?**\n## 추천\n예.', '지금 다시 깔아도 되나요?', '# 새 판을 깔까요?']) assert.equal(V.yesNoOf(s), true, s);
  for (const s of [
    '보안 결정 2건 · 확인 1건이 있어요',
    '어느 이름으로 할까요?',
    '언제 깔까요?',
    'A 로 할까요, B 로 할까요?',
    '키트를 올릴까요? 시험도 다시 할까요?',
    '올릴까요 아니면 미룰까요?',
    '키트를 main 에 올릴지',
    '키트를 올렸어요.',
    '## 자세한 내용\n깔까요?',
  ]) assert.equal(V.yesNoOf(s), false, s);
});

test('결정 글: 「예」 · 「아니오」 단추, 누르면 답글 「예」와 같은 길(같은 줄 · 서명한 받은 글 파일), 단추 자리는 누른 답 한 줄로, 남 · 지난 단추 · 두 번은 안 됨', async () => {
  const { ts, th, detail } = await decision('허용 창도 슬랙에서 받을까요?\n## 지금은\n자리에 없으면 일이 멈춰요.\n## 추천\n예.');
  const acts = actionsOf(detail);
  assert.equal(acts.length, 1);
  assert.deepEqual(acts[0].elements.map((e) => [e.action_id, e.text.text]), [['sc_yn_yes', '예'], ['sc_yn_no', '아니오']]);
  const kinds = detail.args.blocks.map((b) => b.type);
  assert.ok(kinds.indexOf('actions') < kinds.length - 1 && kinds.indexOf('actions') > 1, '단추는 본문 · 답하는 법 아래, 끝 줄 위');
  assert.match(JSON.stringify(detail.args.blocks), /"context","elements":\[\{"type":"mrkdwn","text":"아래 「예」나 「아니오」를 누르시거나, 다른 방향이면 이 스레드에 답글로/, '답하는 법은 머리말 없이 작은 글');
  assert.equal(th.yn.ts, th.notice.detailTs, '단추가 든 글을 기억');
  assert.equal(await press(th, 'sc_yn_yes', { user: 'USTRANGER' }), 'not-owner');
  assert.equal(await press(th, 'sc_yn_yes', { ts: '1.000001' }), 'stale', '다른 글의 단추');
  assert.equal(await press(th, 'sc_yn_yes', { value: 'ffffffffff' }), 'stale', '지어낸 값');
  assert.equal(await press(th, 'sc_yn_yes'), 'yes');
  assert.equal(await press(th, 'sc_yn_no'), 'already', '한 번만');
  const up = calls('chat.update').filter((u) => u.args.ts === th.yn.ts).at(-1);
  assert.equal(actionsOf(up).length, 0, '단추가 사라짐');
  assert.match(JSON.stringify(up.args.blocks), /「예」를 누르셨어요\(\d\d:\d\d\)\.(?:\s|\\n)지휘자에게 전해요\./);
  assert.doesNotMatch(JSON.stringify(up.args.blocks), /답하는 법/);
  assert.ok(!posts().some((c) => c.args.thread_ts === ts && /아니오/.test(c.args.text || '')), '예는 덧붙이는 줄 없음');
  await W.deliverOnce();
  const line = sent().at(-1);
  assert.equal(line.handle, CONDUCTOR.handle);
  assert.ok(line.text.startsWith(`${MARK} 사용자가 슬랙에서 알림판 · 승인 글(스레드 ${ts})에 답했어요.`), '답글과 같은 줄');
  const file = line.text.split(': ').at(-1);
  const doc = readFileSync(file, 'utf8');
  assert.match(doc, /## 사용자가 쓴 글 \(사용자 지시\)\n\n```text\n예\n```/);
  assert.match(doc, /- 보낸 길: 슬랙 글의 「예」 단추\(주인만 누를 수 있음\)\.\s답글 「예」과 같은 뜻일 뿐, 운영 반영\(main · 운영 브랜치 머지, 운영 배포, 운영 DB\) · 강제 push · 브랜치 지우기 · 태그 · 남이 연 PR · 남에게 나감\(슬랙 메시지 빼고\)의 실행 승인이 아님/);
  assert.match((await sc(['verify', file], CONDUCTOR.handle)).out, /^맞음/);
  // 끝남으로 닫힌 글은 단추 꼴이 없고, 지난 단추는 안 먹음
  const r2 = await decision('새 판을 깔까요?\n## 추천\n예.');
  await sc(['notify', '끝남', '--item', String(item)], INBOX);
  const closed = calls('chat.update').filter((u) => u.args.ts === r2.th.notice.detailTs).at(-1);
  assert.equal(actionsOf(closed).length, 0, '닫힌 꼴에는 단추 없음');
  assert.equal(await press(W.state().threads[r2.ts], 'sc_yn_yes'), 'closed');
});

test('아니오는 까닭을 묻는 한 줄, 묶은 결정 · 고르는 물음 · --no-buttons · 결정 아닌 글은 단추 없이 예전 답하는 법', async () => {
  const { ts, th } = await decision('키트를 main 에 올릴까요?\n## 추천\n예.');
  assert.equal(await press(th, 'sc_yn_no'), 'no');
  assert.ok(posts().some((c) => c.args.thread_ts === ts && c.args.text === '「아니오」를 받았어요.\n까닭이나 다른 안이 있으면 이 스레드에 답글로 써 주세요.'));
  assert.match(JSON.stringify(calls('chat.update').filter((u) => u.args.ts === th.yn.ts).at(-1).args.blocks), /「아니오」를 누르셨어요/);
  for (const [text, extra] of [
    ['보안 결정 2건 · 확인 1건이 있어요\n## 하나\n로그를 지울지 정해 주세요.', []],
    ['어느 이름으로 할까요?\n## 안\n가게앱 아니면 꽃집앱이에요.', []],
    ['A 로 할까요, B 로 할까요?\n## 추천\nA 예요.', []],
    ['키트를 main 에 올릴까요?\n## 추천\n예.', ['--no-buttons']],
  ]) {
    const x = await decision(text, extra);
    assert.equal(actionsOf(x.detail).length, 0, text);
    assert.ok(!x.th.yn, text);
    assert.match(JSON.stringify(x.detail.args.blocks), /이 스레드에 답글로 「예」나 「아니오」, 아니면 원하시는 방향을/, '단추 없으면 예전 답하는 법');
  }
  const t = await sc(['notify', '할 일', '--item', '99', '--text', '앱 권한을 켜 주실 수 있을까요?\n## 하는 법\n설정에서 켜 주세요.'], INBOX);
  const tts = t.out.match(/스레드 (\d+\.\d+)/)[1];
  const ta = actionsOf(posts().find((c) => c.args.thread_ts === tts));
  assert.deepEqual(ta.map((b) => b.elements.map((e) => e.action_id)), [['sc_yn_done']], '할 일에는 「했어요」 단추 하나(예 · 아니오 아님)');
});

test('질문(sc say --question, 지휘자가 올림): 「~할까요?」 한 문장이면 단추, 누르면 지휘자에게, 새 질문이 오면 앞 단추는 지난 것, --no-buttons 로 끔', async () => {
  const root = msg({ text: '꽃집 오픈 준비 해 줘' });
  await W.onMessage(root);
  await W.deliverOnce();
  assert.equal((await sc(['take', root.ts])).code, 0);
  const ask = (args) => sc(['say', root.ts, '--question', ...args, '--user-share'], CONDUCTOR.handle); // 맡은 탭의 질문은 지휘자가 보고 올림
  const q1 = await ask(['배포 전에 시험을 한 번 더 돌릴까요?\n## 왜 물어요\n어제 한 번 실패했어요.']);
  assert.equal(q1.code, 0, q1.err);
  const c1 = posts().filter((c) => c.args.thread_ts === root.ts).at(-1);
  assert.equal(actionsOf(c1).length, 1);
  // 지휘자 탭 질문은 지휘자가 쓴 그대로: 봇이 답하는 법 줄을 덧붙이지 않음
  assert.doesNotMatch(JSON.stringify(c1.args.blocks), /답하는 법|지휘자에게 전해져요/);
  assert.match(JSON.stringify(c1.args.blocks), /배포 전에 시험을 한 번 더 돌릴까요\?/);
  const th = W.state().threads[root.ts];
  const old = { ...th.yn };
  // 새 질문(단추 없는 꼴)이 오면 앞 단추는 지난 것
  const q2 = await ask(['어느 시간에 배포할까요?\n## 안\n저녁이 한가해요.']);
  assert.equal(q2.code, 0, q2.err);
  assert.equal(actionsOf(posts().filter((c) => c.args.thread_ts === root.ts).at(-1)).length, 0, '고르는 물음은 단추 없음');
  assert.equal(await press(th, 'sc_yn_yes', { ts: old.ts, value: old.id }), 'stale');
  const q3 = await ask(['지금 배포할까요?\n## 추천\n예.', '--no-buttons']);
  assert.equal(q3.code, 0, q3.err);
  assert.equal(actionsOf(posts().filter((c) => c.args.thread_ts === root.ts).at(-1)).length, 0, '--no-buttons');
  // 답 없이 열린 같은 질문은 다시 안 올림(조르지 않음)
  const again = await ask(['지금 배포할까요?\n## 추천\n예.']);
  assert.equal(again.code, 1);
  assert.match(again.err, /같은 질문이 이 스레드에 아직 답 없이 열려 있어 다시 올리지 않았어요/);
  const q4 = await ask(['오늘 저녁에 배포할까요?\n## 추천\n예.']);
  assert.equal(q4.code, 0, q4.err);
  const c4 = posts().filter((c) => c.args.thread_ts === root.ts).at(-1);
  assert.equal(await W.state().threads[root.ts].yn.ts, W.state().threads[root.ts].yn.ts);
  assert.equal(await press(W.state().threads[root.ts], 'sc_yn_yes'), 'yes');
  const up = calls('chat.update').filter((u) => u.args.ts === W.state().threads[root.ts].yn.ts).at(-1);
  assert.equal(actionsOf(up).length, 0);
  assert.deepEqual(up.args.blocks.slice(0, -1), c4.args.blocks.filter((b) => b.type !== 'actions'), '질문 글은 그대로, 단추 자리만 바뀜');
  assert.match(JSON.stringify(up.args.blocks.at(-1)), /「예」를 누르셨어요\(\d\d:\d\d\)\.(?:\s|\\n)/);
  assert.ok(!W.state().threads[root.ts].yn.blocks, '고친 뒤 글은 상태에서 지움');
  await W.deliverOnce();
  const line = sent().at(-1);
  assert.equal(line.handle, CONDUCTOR.handle, '맡긴 뒤에도 지휘자에게(지휘자가 맡은 탭에 전함)');
  const doc = readFileSync(line.text.split(': ').at(-1), 'utf8');
  assert.match(doc, /```text\n예\n```/);
  assert.equal(W.state().threads[root.ts].question, null, '질문에 답이 들어감');
});

test('결정 「예」 단추는 실행 승인이 아님: 같은 스레드에 기다리는 sc ask 는 그대로, 승인 기록 · 승인 줄 없음', async () => {
  const { ts, th } = await decision('키트를 main 에 올릴까요?\n## 추천\n예.');
  const a = await sc(['ask', ts, '--what', '키트 main 에 올리기', '--cmd', 'git push origin main'], WORKER.handle);
  assert.equal(a.code, 0, a.err);
  const id = a.out.match(/승인 요청 ([0-9a-f]{10})/)[1];
  const cmd = a.out.trim().split('\n').at(-1);
  assert.equal(await press(th, 'sc_yn_yes'), 'yes');
  await W.deliverOnce();
  assert.equal(readJson(join(P.requests(), `${id}.json`)).status, 'pending', '승인 요청은 그대로 기다림');
  assert.equal(jsonFiles(P.approvals()).length, 0, '승인 기록 없음');
  assert.ok(!sent().some((l) => l.text.includes(`승인 요청 ${id}`) && l.text.includes('승인했어요')), '승인 줄 없음');
  assert.equal((await checkSlackApproval({ cmd, cwd: WORK_DIR, env: { ORCA_TERMINAL_HANDLE: WORKER.handle }, dry: true })).allow, false, '지킴이 훅도 막음');
  // 승인 카드 단추는 여전히 살아 있음(사용자가 따로 누름)
  const q = readJson(join(P.requests(), `${id}.json`));
  assert.equal(await W.onInteractive({ type: 'block_actions', user: { id: OWNER, team_id: 'T1' }, channel: { id: CHANNEL }, message: { ts: q.cardTs, thread_ts: ts }, actions: [{ action_id: 'sc_approve', value: id }] }), 'approved');
});

test('답글로 답하면 단추도 닫힘(답글 「아니오」 뒤 옛 「예」가 한 번 더 가지 않게), 결과가 올라온 질문 단추는 지난 것(작업 끝 검토)', async () => {
  const { ts, th } = await decision('키트를 main 에 올릴까요?\n## 추천\n예.');
  const r = await W.onMessage(msg({ thread_ts: ts, text: '아니오, 내일 해 줘' }));
  assert.equal(r, 'reply');
  assert.equal(th.yn.done.via, 'reply');
  const up = calls('chat.update').filter((u) => u.args.ts === th.yn.ts).at(-1);
  assert.equal(actionsOf(up).length, 0, '답글을 받으면 단추가 사라짐');
  assert.match(JSON.stringify(up.args.blocks), /답글로 답하셨어요\(\d\d:\d\d\)\.(?:\s|\\n)이 단추는 닫았어요\./);
  const before = W.state().queue.length;
  assert.equal(await press(th, 'sc_yn_yes'), 'already');
  assert.equal(W.state().queue.length, before, '옛 「예」는 안 감');
  // 세션 질문: 결과가 먼저 올라오면 질문 단추는 지난 것
  const root = msg({ text: '꽃집 메뉴 정리해 줘' });
  await W.onMessage(root);
  await W.deliverOnce();
  assert.equal((await sc(['take', root.ts])).code, 0);
  assert.equal((await sc(['say', root.ts, '--question', '사진도 같이 바꿀까요?\n## 왜 물어요\n오래된 사진이 있어요.', '--user-share'], CONDUCTOR.handle)).code, 0);
  const qth = W.state().threads[root.ts];
  qth.question = null; // 질문보다 먼저 단 답글이 늦게 넘어가도(넘김 줄이 question 을 지움) 아직 답하지 않은 질문 단추는 살아 있음(둘째 검토)
  assert.equal(await press(qth, 'sc_yn_yes'), 'yes');
  assert.equal((await sc(['say', root.ts, '--question', '메뉴판도 새로 찍을까요?\n## 왜 물어요\n글씨가 작아요.', '--user-share'], CONDUCTOR.handle)).code, 0);
  const f = join(T, 'yn-result.md');
  writeFileSync(f, '메뉴 정리를 끝냈어요.');
  assert.equal((await sc(['say', root.ts, '--result', f], CONDUCTOR.handle)).code, 0);
  const th2 = W.state().threads[root.ts];
  // 결과가 올라가도 답 안 된 질문 · 단추는 열어 둠(「끝남」으로 닫혀 사용자가 답할 길이 없어짐)
  assert.ok(th2.yn && !th2.yn.done, '결과가 올라가도 남은 질문 단추는 열림');
  assert.ok(th2.question, '질문 기록도 남음(어디까지 했어 답 · 스레드 닫기에서 봄)');
  assert.ok(!calls('chat.update').some((u) => u.args.ts === th2.yn.ts && /일이 끝나 이 단추는 닫았어요/.test(JSON.stringify(u.args.blocks || ''))));
  assert.ok(th2.ackTs, "받음 안내 글이 있음"); assert.match(th2.ackText, /위 질문은 아직 열려 있어/, '끝남 안내에 질문이 열려 있다고 적음');
  assert.equal(await press(th2, 'sc_yn_yes'), 'yes', '결과 뒤에도 답할 수 있음');
});

test('「끝남」으로 닫힌 결정 글에 답글이 와도 열린 꼴로 돌아가지 않음(둘째 검토)', async () => {
  const { ts, th } = await decision('키트를 올릴까요?\n## 추천\n예.');
  assert.equal((await sc(['notify', '끝남', '--item', String(item)], INBOX)).code, 0);
  const n0 = calls('chat.update').filter((u) => u.args.ts === th.yn.ts).length;
  assert.equal(await W.onMessage(msg({ thread_ts: ts, text: '고마워' })), 'reply');
  const ups = calls('chat.update').filter((u) => u.args.ts === th.yn.ts);
  assert.equal(ups.length, n0, '닫힌 글은 다시 그리지 않음');
  assert.match(JSON.stringify(ups.at(-1).args.blocks), /처리됐어요/);
});
