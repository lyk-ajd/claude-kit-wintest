// 받아 둔 질문 · 결과 쌓기(DESIGN 31).
//   다른 글은 같은 대화에 쌓아 두고 글마다 지휘자에게 한 줄, 같은 탭이 같은 글을 고쳐 다시 낸 것만 앞 글을 닫음.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, sent, calls, resetSlack, msg, CONDUCTOR, WORKER, NOTIFIER, CONDUCTOR_DIR, WORK_DIR, ROOT, T } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const { P, writeJson, readJson, jsonFiles } = await import('../bot/lib/store.mjs');
const { sameDraft, draftLike, draftTitle, senderOf, DRAFT_LIKE } = await import('../bot/lib/held.mjs');
const run = promisify(execFile);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let clock = Date.now();
globalThis.__scNow = () => clock;
const OTHER = { ...WORKER, handle: 'term_worker00002', title: '다른 세션' };
beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  W.init();
  resetSlack();
  globalThis.__slackFailFn = null;
  setOrca({ terminals: [CONDUCTOR, WORKER, NOTIFIER, OTHER] });
  clock = Date.now();
});

let n = 0;
function outbox(o) {
  const id = (0xd000000000 + ++n).toString(16);
  writeJson(join(P.outbox(), `${Date.now() + n}-${id}.json`), { id, cwd: WORK_DIR, created: clock, ...o });
  return id;
}
const say = (ts, sort, body, tab = WORKER.handle) => outbox({ kind: 'say', sort, thread: ts, body, tab });
const asFor = (ts, rid, body, sort = 'result') => outbox({ kind: 'say', sort, thread: ts, body, tab: CONDUCTOR.handle, as: rid });
const closePick = (ts, o, tab = CONDUCTOR.handle) => outbox({ kind: 'close-pick', thread: ts, tab, ...o });
const failed = (id) => readJson(join(P.outboxFailed(), `${id}.json`));
const done = (id) => readJson(join(P.outboxDone(), `${id}.json`));
const waiting = (id) => jsonFiles(P.outbox()).map((f) => readJson(f)).find((o) => o?.id === id) || null;
const heldLines = () => sent().filter((l) => l.handle === CONDUCTOR.handle && /사용자에게 보낼 (결과|질문) 글을 냈어요/.test(l.text));
const resultPosts = (ts) => calls('chat.postMessage').filter((c) => c.args.thread_ts === ts && c.args.blocks?.length && /^<@\w+> /.test(c.args.text || ''));
async function take(ts, tab = WORKER.handle) {
  outbox({ kind: 'take', thread: ts, tab });
  await W.processOutbox();
}
async function thread(text = '접지정 화면 고쳐 줘') {
  const m = msg({ text });
  await W.onMessage(m);
  await W.deliverOnce();
  return m;
}
async function drain() {
  for (let i = 0; i < 8 && W.state().queue.length; i++) await W.deliverOnce();
}
async function sc(args, tab, cwd = WORK_DIR) {
  let fin = false;
  const p = run(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), ...args], { cwd, env: { ...process.env, ORCA_TERMINAL_HANDLE: tab, SC_WAIT_MS: '8000' } }).then(
    (r) => ({ code: 0, out: r.stdout, err: r.stderr }),
    (x) => ({ code: x.code, out: x.stdout, err: x.stderr }),
  );
  p.finally(() => { fin = true; });
  while (!fin) {
    await W.processOutbox();
    await sleep(60);
  }
  return p;
}

// 한 세션이 한 대화에 연달아 낸 두 결과(다른 일)와 비슷한 예문
const EASY = '**화면 쉬운 고침과 속도 개선이 베타에 올라갔어요**\n\n- 첫 화면 글을 줄였어요\n- 목록이 두 배 빨라졌어요\n\n직접 하실 일은 없어요.';
const STEPS = '**업무를 4단계로 줄인 화면이 베타에 올라갔어요**\n\n- 단계를 넷으로 묶었어요\n- 단계마다 다음 할 일이 보여요\n\n직접 하실 일은 없어요.';

test('고쳐 낸 글 가르기: 결론 줄이 같거나 본문이 거의 같으면 고쳐 낸 글, 다른 일의 결과 · 다른 탭 · 누군지 모르는 글은 아님', () => {
  const a = { tab: WORKER.handle, body: EASY };
  assert.equal(sameDraft(a, { tab: WORKER.handle, body: STEPS }), false, '다른 일의 결과');
  assert.ok(draftLike(EASY, STEPS) < DRAFT_LIKE);
  const a2 = { tab: WORKER.handle, body: '화면 쉬운 고침과 속도 개선이 베타에 올라갔어요.\n\n- 첫 화면 글을 줄였어요\n\n## 자세한 내용\n- 커밋 셋' };
  assert.equal(draftTitle(EASY), draftTitle(a2.body), '굵게 · 마침표 · 띄어쓰기는 빼고 견줌');
  assert.equal(sameDraft(a, a2), true, '결론 줄이 같음');
  const a3 = { tab: WORKER.handle, body: EASY.replace('속도 개선이', '속도 개선 둘 다') };
  assert.notEqual(draftTitle(EASY), draftTitle(a3.body));
  assert.ok(draftLike(EASY, a3.body) >= DRAFT_LIKE, '결론 줄만 조금 바뀌고 본문은 거의 같음');
  assert.equal(sameDraft(a, a3), true);
  assert.equal(sameDraft(a, { ...a2, tab: OTHER.handle }), false, '다른 탭');
  assert.equal(sameDraft({ body: EASY }, { body: a2.body }), false, '탭 · 대화 번호가 없으면 누가 냈는지 몰라 고쳐 낸 글로 안 봄');
  assert.equal(sameDraft({ session: 'sess-0001-aaaa', body: EASY }, { session: 'sess-0001-aaaa', body: a2.body }), true, '탭이 없으면 같은 대화 번호');
  assert.equal(sameDraft({ session: 'sess-0001-aaaa', body: EASY }, { session: 'sess-0002-bbbb', body: a2.body }), false);
  assert.equal(senderOf({ tab: 'term bad' }), '');
  // 「## 자세한 내용」 아래만 같고 보이는 본문이 다르면 아님
  const tail = `\n\n## 자세한 내용\n${'- 같은 기록 줄\n'.repeat(40)}`;
  assert.equal(sameDraft({ tab: WORKER.handle, body: `조직도 탭 완료했어요.${tail}` }, { tab: WORKER.handle, body: `팀별 현황 탭 완료했어요.${tail}` }), false);
  // 결론 줄이 같아도 본문이 다르면 다른 글(작업 끝 검토: 틀이 같은 첫 줄)
  const pickA = '**어느 쪽으로 할까요?**\n\n- 가 안: 첫 화면 위에 큰 버튼을 두고 글을 줄여요\n- 나 안: 지금 화면에 안내 띠만 더해요';
  const pickB = '**어느 쪽으로 할까요?**\n\n- 가 안: 월요일 아침에 운영 배포해요\n- 나 안: 담당자 확인을 받고 수요일에 배포해요';
  assert.equal(draftTitle(pickA), draftTitle(pickB));
  assert.ok(draftLike(pickA, pickB) < 0.5, String(draftLike(pickA, pickB)));
  assert.equal(sameDraft({ tab: WORKER.handle, body: pickA }, { tab: WORKER.handle, body: pickB }), false);
});

test('같은 대화에 다른 결과를 연달아 내면 둘 다 받아 두고 지휘자에게 글마다 한 줄, 뒤 글을 먼저 올려도 앞 글은 남음', async () => {
  const root = await thread();
  await take(root.ts);
  const a = say(root.ts, 'result', EASY);
  await W.processOutbox();
  await drain(); // 앞 글 줄은 뒤 글이 오기 전에 지휘자 탭에 들어감
  const b = say(root.ts, 'result', STEPS);
  await W.processOutbox();
  assert.equal(failed(a), null, '앞 결과가 빠지지 않음');
  assert.ok(waiting(a) && waiting(b));
  assert.deepEqual(waiting(b).others, [a], '보낸 sc 가 보여 줄 「함께 기다림」');
  assert.equal(waiting(b).replaced, undefined);
  let th = W.state().threads[root.ts];
  assert.equal(th.heldResult.id, b, '자리는 가장 늦게 받아 둔 글');
  assert.equal(th.heldResult.n, 2);
  assert.equal(th.heldResult.first, waiting(a).held);
  await drain();
  const lines = heldLines();
  assert.equal(lines.length, 2, '글마다 지휘자 탭에 한 줄');
  assert.ok(lines[0].text.includes(`글 ${a})`));
  assert.ok(!lines[0].text.includes('이것 말고'));
  assert.ok(lines[1].text.includes(`글 ${b})`));
  assert.ok(lines[1].text.includes(`이 대화에는 지휘자를 기다리는 결과 글이 이것 말고 1개 더 있어요(글 ${a})`));
  assert.ok(lines[1].text.includes(`sc close ${root.ts} --item ${b}`), '올릴 것이 없으면 닫는 길');
  assert.ok(lines[1].text.includes(`결론 줄을 바꿔 고쳐 낸 옛 글이면 그 글은`), '고쳐 낸 글로 못 알아본 옛 글을 닫는 길');
  assert.ok(lines[1].text.includes('그대로 두면 24시간 뒤 닫혀요'));
  // 「어디까지 했어?」: 결과 둘이 지휘자 검토를 기다림
  await W.onMessage(msg({ thread_ts: root.ts, text: '어디까지 했어?' }));
  assert.match(JSON.stringify(calls('chat.postMessage').at(-1).args), /결과 2개가 나와 지휘자가 보고 있어요/);
  // 뒤 글을 먼저 올림: 앞 글은 그대로 기다림
  asFor(root.ts, b, '업무를 4단계로 줄인 화면이 베타에 올라갔어요.');
  await W.processOutbox();
  assert.equal(resultPosts(root.ts).length, 1);
  assert.match(failed(b).error, /지휘자가 자기 말로 다시 써서 올려/);
  assert.equal(failed(a), null, '다른 결과가 올라가도 앞 결과는 남음');
  th = W.state().threads[root.ts];
  assert.equal(th.heldResult.id, a);
  assert.equal(th.heldResult.n, undefined);
  asFor(root.ts, a, '화면 쉬운 고침과 속도 개선이 베타에 올라갔어요.');
  await W.processOutbox();
  assert.equal(resultPosts(root.ts).length, 2, '두 결과 모두 올라감');
  assert.equal(W.state().threads[root.ts].heldResult, null);
  assert.equal(jsonFiles(P.outbox()).length, 0);
});

test('같은 글을 고쳐 다시 내면 앞 글만 닫고 아직 안 넣은 앞 글 알림 줄도 버림, 다른 탭이 낸 같은 결론의 글은 남음, 질문도 같음', async () => {
  const root = await thread();
  await take(root.ts);
  const v1 = say(root.ts, 'result', '키트 12판을 냈어요.\n\n- 시험 통과');
  const v2 = say(root.ts, 'result', '**키트 12판을 냈어요**\n\n- 시험 통과\n- 링크 고침');
  await W.processOutbox();
  assert.match(failed(v1).error, new RegExp(`같은 글을 고쳐 다시 낸 결과 ${v2} 로 바뀜`));
  assert.deepEqual(waiting(v2).replaced, [v1]);
  assert.equal(waiting(v2).others, undefined);
  // 다른 탭(같은 대화를 함께 보는 세션)이 같은 결론으로 낸 글은 고쳐 낸 글이 아님(예전에는 목표가 아닌 대화면 탭을 가리지 않고 닫았음)
  const o1 = say(root.ts, 'result', '키트 12판을 냈어요.', OTHER.handle);
  await W.processOutbox();
  assert.equal(failed(v2), null);
  assert.ok(waiting(o1) && waiting(v2));
  assert.equal(W.state().threads[root.ts].heldResult.n, 2);
  await drain();
  const lines = heldLines();
  assert.equal(lines.length, 2, 'v1 줄은 넣기 전에 버림');
  assert.ok(lines[0].text.includes(`글 ${v2})`) && lines[0].text.includes(`같은 탭이 앞서 낸 결과 글 ${v1} 는 같은 글을 고쳐 낸 것이라 닫았어요`));
  assert.ok(lines[1].text.includes(`「다른 세션」 탭이`) && lines[1].text.includes(`이것 말고 1개 더 있어요(글 ${v2})`));
  // 질문: 다른 질문은 쌓고, 같은 질문을 고쳐 내면 앞 것만 닫음
  const q1 = say(root.ts, 'question', '사진을 밝게 고칠까요?');
  await W.processOutbox();
  const q2 = say(root.ts, 'question', '배경을 흰색으로 바꿀까요?');
  await W.processOutbox();
  const q3 = say(root.ts, 'question', '**배경을 흰색으로 바꿀까요?**\n\n- 지금은 회색이에요');
  await W.processOutbox();
  assert.equal(failed(q1), null);
  assert.match(failed(q2).error, new RegExp(`같은 글을 고쳐 다시 낸 질문 ${q3} 로 바뀜`));
  const th = W.state().threads[root.ts];
  assert.equal(th.heldQuestion.id, q3);
  assert.equal(th.heldQuestion.n, 2);
  assert.equal(th.heldResult.n, 2, '질문과 결과는 따로 셈');
});

test('sc close --item: 지휘자 · 알림 탭 · 그 글을 낸 탭이 받아 둔 글을 골라 닫음, 번호 없는 sc close 는 받아 둔 글을 안 닫음, 다른 탭은 못 닫음', async () => {
  const root = await thread();
  await take(root.ts);
  const q1 = say(root.ts, 'question', '사진을 밝게 고칠까요?');
  await W.processOutbox();
  const q2 = say(root.ts, 'question', '배경을 흰색으로 바꿀까요?');
  await W.processOutbox();
  await drain();
  // 번호 없이(Orca 에서 답한 질문 · 카드 닫기): 받아 둔 글은 그대로, --item 으로 닫으라고 알려 줌
  const c0 = outbox({ kind: 'close', thread: root.ts, tab: CONDUCTOR.handle });
  await W.processOutbox();
  assert.ok(done(c0).skipped.includes(`받아 둔 글 ${q1} · ${q2} 는 sc close ${root.ts} --item <글 번호> 로 고를 때만 닫혀요`), done(c0).skipped);
  assert.ok(waiting(q1) && waiting(q2));
  // 미리 보기에는 보이되 --item 으로만
  const c1 = closePick(root.ts, { check: true });
  await W.processOutbox();
  assert.ok(done(c1).list.some((x) => x.startsWith(`받아 둔 질문 ${q1} 「사진을 밝게 고칠까요?」`) && x.endsWith('(--item 으로 고를 때만 닫혀요)')));
  assert.ok(waiting(q1));
  // 다른 일하는 탭은 남의 받아 둔 글을 못 닫음
  const c2 = closePick(root.ts, { items: [q1] }, OTHER.handle);
  await W.processOutbox();
  assert.match(failed(c2).error, new RegExp(`이 탭이 닫을 수 없는 항목이에요\\(${q1}`));
  assert.ok(waiting(q1));
  // 지휘자 탭이 하나를 골라 닫음
  const c3 = closePick(root.ts, { items: [q1] });
  await W.processOutbox();
  assert.equal(done(c3).closed, 1);
  assert.match(failed(q1).error, /지휘자가 올리지 않기로 하고 닫음/);
  assert.ok(waiting(q2));
  assert.equal(W.state().threads[root.ts].heldQuestion.id, q2);
  assert.equal(W.state().threads[root.ts].heldQuestion.n, undefined);
  assert.equal(calls('chat.postMessage').filter((c) => c.args.thread_ts === root.ts && /사진을 밝게/.test(JSON.stringify(c.args))).length, 0, '슬랙에는 아무것도 안 씀');
  const c4 = closePick(root.ts, { items: [q1] });
  await W.processOutbox();
  assert.match(done(c4).skipped, /이미 닫혀 있어요/);
  // 알림 탭도 닫을 수 있음
  const c5 = closePick(root.ts, { items: [q2] }, NOTIFIER.handle);
  await W.processOutbox();
  assert.equal(done(c5).closed, 1);
  assert.equal(W.state().threads[root.ts].heldQuestion, null);
  // 그 글을 낸 탭도 자기 글은 닫을 수 있음(결론 줄을 바꿔 고쳐 낸 옛 글), 번호 없이는 안 닫힘
  const q4 = say(root.ts, 'question', '글자를 키울까요?');
  await W.processOutbox();
  const c6 = closePick(root.ts, {}, WORKER.handle);
  await W.processOutbox();
  assert.ok(waiting(q4), '번호 없는 close 로는 안 닫힘');
  assert.ok(!done(c6).closed);
  const c7 = closePick(root.ts, { items: [q4] }, WORKER.handle);
  await W.processOutbox();
  assert.equal(done(c7).closed, 1);
  assert.match(failed(q4).error, /낸 탭이 올리지 않기로 하고 닫음/);
  // 올라갔거나 다른 길로 닫힌 받아 둔 글을 다시 고르면 「이미 닫힘」
  const q5 = say(root.ts, 'result', '여백을 줄였어요.');
  await W.processOutbox();
  asFor(root.ts, q5, '여백을 조금 줄였어요.');
  await W.processOutbox();
  assert.match(failed(q5).error, /지휘자가 자기 말로 다시 써서 올려/);
  const c8 = closePick(root.ts, { items: [q5] });
  await W.processOutbox();
  assert.match(done(c8).skipped, /이미 닫혀 있어요/);
});

test('sc 도구: 받아 둠 안내에 함께 기다리는 글 · 고쳐 내서 닫은 글, 번호는 항상 맨 끝, pass · 직접 올림 뒤 남은 글, close --item', async () => {
  const root = await thread();
  await take(root.ts);
  const f = join(T, 'held-a.md');
  writeFileSync(f, EASY);
  let r = await sc(['say', root.ts, '--result', f], WORKER.handle);
  assert.equal(r.code, 0, r.err);
  const idA = r.out.trim().split(': ').at(-1);
  assert.match(idA, /^[0-9a-f]{10}$/);
  assert.ok(!r.out.includes('그대로 남아'));
  writeFileSync(f, STEPS);
  r = await sc(['say', root.ts, '--result', f], WORKER.handle);
  assert.equal(r.code, 0, r.err);
  const idB = r.out.trim().split(': ').at(-1);
  assert.match(idB, /^[0-9a-f]{10}$/, '번호는 항상 맨 끝');
  assert.ok(r.out.includes(`이 대화에 지휘자를 기다리는 결과 글 ${idA} 도 그대로 남아 있고`));
  assert.ok(r.out.includes(`이 글로 고쳐 낸 것이면 옛 글은 sc close ${root.ts} --item <옛 글 번호> 로 닫으세요`));
  assert.ok(r.out.includes('같은 대화에 다른 결과를 또 내도 앞 글은 남고, 같은 글을 고쳐 다시 내면 앞 글은 닫혀요'));
  writeFileSync(f, `${STEPS}\n- 고친 곳 하나`);
  r = await sc(['say', root.ts, '--result', f], WORKER.handle);
  assert.equal(r.code, 0, r.err);
  const idB2 = r.out.trim().split(': ').at(-1);
  assert.match(idB2, /^[0-9a-f]{10}$/);
  assert.ok(r.out.includes(`앞서 낸 결과 글 ${idB} 는 같은 글을 고쳐 낸 것으로 보고 닫았어요`));
  assert.ok(r.out.includes(`결과 글 ${idA} 도 그대로 남아`));
  r = await sc(['show', root.ts], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.match(r.out, /지휘자를 기다리는 글 2개\(세션이 쓴 그대로\. 글마다 지휘자 말로 다시 써서/);
  const asf = join(T, 'held-as.md');
  writeFileSync(asf, '화면 쉬운 고침과 속도 개선이 베타에 올라갔어요.');
  r = await sc(['pass', root.ts, idA, '--as', asf], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.equal(r.code, 0, r.err);
  assert.ok(r.out.includes(`이 대화에 지휘자를 기다리는 글이 더 있어요(결과 ${idB2})`));
  // 옛 번호로 pass 하면 고쳐 낸 새 번호와 기다리는 글을 짚어 줌
  r = await sc(['pass', root.ts, idB, '--as', asf], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.equal(r.code, 1);
  assert.ok(r.err.includes(`글 ${idB} 는 같은 탭이 같은 글을 고쳐 낸 결과 ${idB2} 로 바뀌었어요(옛 글은 안 올림). 고쳐 낸 글이라 내용이 달라졌을 수 있어요: sc show ${root.ts} 로 새 글을 보고 --as 글을 맞춘 뒤 sc pass ${root.ts} ${idB2} --as <글.md>.`), r.err);
  assert.ok(r.err.includes(`지금 이 대화에서 기다리는 글: 결과 ${idB2} 「`), r.err);
  const upA = jsonFiles(P.outboxDone()).map((x) => readJson(x)).find((x) => x?.origin?.id === idA);
  assert.ok(upA?.id);
  r = await sc(['pass', root.ts, idA, '--as', asf], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.equal(r.code, 1);
  assert.ok(r.err.includes(`글 ${idA} 는 이미 지휘자 글 ${upA.id}로 올라갔어요.`), r.err);
  // 지휘자 탭이 직접 올려도 받아 둔 글은 남고, 남았다고 알려 줌
  writeFileSync(asf, '두 화면 모두 베타에 올라갔어요.');
  r = await sc(['say', root.ts, '--result', asf], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.equal(r.code, 0, r.err);
  assert.ok(r.out.includes(`이 대화에 지휘자를 기다리는 결과 글 ${idB2} 가 남아 있어요(직접 올린 글로는 닫히지 않음)`));
  r = await sc(['close', root.ts, '--check'], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.equal(r.code, 0, r.err);
  assert.match(r.out, /^번호 없이 닫을 열린 질문 · 승인 카드 · 알림판 항목이 없어요, 지휘자를 기다리는 받아 둔 글 1개는 --item <글 번호> 로 고를 때만 닫힘:/);
  r = await sc(['close', root.ts, '--item', idB2], WORKER.handle); // 낸 탭이 스스로 닫음(지휘자 · 알림 탭도 됨)
  assert.equal(r.code, 0, r.err);
  assert.match(r.out, /^지휘자를 기다리던 글 1개를 올리지 않고 닫았어요\(슬랙에는 아무것도 안 씀\)/);
  assert.equal(jsonFiles(P.outbox()).length, 0);
  assert.equal(W.state().threads[root.ts].heldResult, null);
  // 기다리는 글이 없어도 옛 번호면 고쳐 낸 글을 따라가 어떻게 끝났는지 알려 줌
  r = await sc(['pass', root.ts, idB, '--as', asf], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.equal(r.code, 1);
  assert.ok(r.err.includes(`글 ${idB} 는 같은 탭이 같은 글을 고쳐 낸 ${idB2} 로 바뀌었고, 그 글은 닫혔어요(낸 탭이 올리지 않기로 하고 닫음`), r.err);
  assert.ok(r.err.includes('지금 이 대화에 지휘자를 기다리는 글은 없어요.'), r.err);
  r = await sc(['pass', root.ts, 'ffffffffff', '--as', asf], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.match(r.err, /받아 둔 질문 · 결과 글이 없음/, '모르는 번호는 지금처럼');
});

test('작업 끝 검토: 옛 번호 pass 는 두 번 고쳐 낸 글도 끝까지 따라가고, 지휘자 글이 올리는 중이면 다시 올리라고 하지 않음, 모르는 번호도 기다리는 글을 알려 줌', async () => {
  const root = await thread();
  await take(root.ts);
  const x1 = say(root.ts, 'result', EASY);
  await W.processOutbox();
  const x2 = say(root.ts, 'result', `${EASY}\n- 고친 곳 하나`);
  await W.processOutbox();
  const x3 = say(root.ts, 'result', `${EASY}\n- 고친 곳 하나\n- 고친 곳 둘`);
  await W.processOutbox();
  assert.ok(failed(x1) && failed(x2) && waiting(x3)?.held);
  // 봇을 돌리지 않고 sc 만(실패 안내는 봇을 기다리지 않음): 그 사이 지휘자 글이 올라가 버리지 않게
  const pass = (rid) => run(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), 'pass', root.ts, rid, '--as', join(T, 'held-x.md')], { cwd: CONDUCTOR_DIR, env: { ...process.env, ORCA_TERMINAL_HANDLE: CONDUCTOR.handle } }).then((r) => ({ code: 0, err: r.stderr }), (e) => ({ code: e.code, err: e.stderr }));
  let r = await pass(x1);
  assert.equal(r.code, 1);
  assert.ok(r.err.includes(`글 ${x1} 는 같은 탭이 같은 글을 고쳐 낸 결과 ${x2} → ${x3} 로 바뀌었어요(옛 글은 안 올림).`), r.err);
  assert.ok(r.err.includes(`sc pass ${root.ts} ${x3} --as <글.md>.`), r.err);
  r = await pass('ffffffffff');
  assert.equal(r.code, 1);
  assert.ok(r.err.includes('글 ffffffffff 가 없음(이 대화에서 받아 둔 적이 없는 번호예요'), r.err);
  assert.ok(r.err.includes(`지금 이 대화에서 기다리는 글: 결과 ${x3} 「화면 쉬운 고침과 속도 개선이 베타에 올라갔어요」.`), r.err);
  // 지휘자가 x3 를 이미 pass 해 올리는 중이면: 다시 올리라고 하지 않고, 지휘자 글은 기다리는 글 목록에 안 넣음
  const up = asFor(root.ts, x3, '화면 쉬운 고침이 베타에 올라갔어요.');
  r = await pass(x2);
  assert.equal(r.code, 1);
  assert.ok(r.err.includes(`글 ${x2} 는 같은 탭이 같은 글을 고쳐 낸 결과 ${x3} 로 바뀌었고, 그 글은 이미 지휘자 글 ${up}로 올리는 중이에요(다시 pass 하지 마세요).`), r.err);
  assert.ok(r.err.includes(`결과 ${x3} 「화면 쉬운 고침과 속도 개선이 베타에 올라갔어요」(지휘자 글 ${up}로 올리는 중).`), r.err);
  assert.ok(!r.err.includes(`결과 ${up} `), '지휘자 자신의 글은 기다리는 글이 아님');
});

test('작업 끝 검토: 꺼졌다 켜져도 알림 줄 하나, 같은 질문으로 닫힌 받아 둔 글은 자리에서 빠짐, 질문 줄은 합쳐 올리라는 안내, 받아 둔 글만 닫으면 알림판 대화는 그대로', async () => {
  const root = await thread();
  await take(root.ts);
  // 알림 줄은 저장했는데 글 파일에 held 를 쓰기 전에 꺼진 것 흉내: 다시 돌아도 알림 줄은 하나
  const a = say(root.ts, 'result', EASY);
  await W.processOutbox();
  const fa = jsonFiles(P.outbox()).find((x) => readJson(x)?.id === a);
  const oa = readJson(fa);
  delete oa.held;
  writeJson(fa, oa);
  await W.processOutbox();
  assert.equal(W.state().queue.filter((x) => x.kind === 'held' && x.rid === a).length, 1);
  assert.ok(waiting(a).held);
  // 질문 둘이 쌓이면 둘째 줄에 「질문은 대화에 하나씩 열려요」
  const q1 = say(root.ts, 'question', '여백을 줄일까요?');
  await W.processOutbox();
  const q2 = say(root.ts, 'question', '글꼴을 키울까요?');
  await W.processOutbox();
  await drain();
  const ql = heldLines().filter((l) => l.text.includes(`(스레드 ${root.ts}, 글 ${q2})`));
  assert.equal(ql.length, 1);
  assert.ok(ql[0].text.includes('질문은 대화에 하나씩 열려요'));
  assert.ok(!heldLines().find((l) => l.text.includes(`(스레드 ${root.ts}, 글 ${a})`)).text.includes('질문은 대화에 하나씩'), '결과 줄에는 없음');
  // 지휘자가 같은 글자의 질문을 직접 올리면 받아 둔 q2 는 「같은 질문」으로 닫히고 자리에서도 빠짐
  outbox({ kind: 'say', sort: 'question', thread: root.ts, body: '글꼴을 키울까요?', tab: CONDUCTOR.handle, userShare: true });
  await W.processOutbox();
  await W.processOutbox();
  assert.match(failed(q2).error, /같은 질문이 이 스레드에 아직 답 없이 열려 있어/);
  const th = W.state().threads[root.ts];
  assert.equal(th.heldQuestion.id, q1);
  assert.equal(th.heldQuestion.n, undefined);
  // 번호 없는 close 는 받아 둔 글을 안 닫고 --item 으로 닫으라고 알려 줌
  const c0 = closePick(root.ts, {}, WORKER.handle);
  await W.processOutbox();
  assert.ok(!done(c0).closed);
});

test('작업 끝 검토: 알림판 대화에서 받아 둔 글만 --item 으로 닫으면 대화 상태 · 뿌리 글은 그대로', async () => {
  outbox({ kind: 'notice', tab: NOTIFIER.handle, notice: '끝', from: '지휘자', text: '키트 배포가 끝났어요', created: clock });
  await W.processOutbox();
  const ts = Object.keys(W.state().threads).find((k) => W.state().threads[k].notice?.text?.includes('키트 배포'));
  assert.ok(ts);
  const before = { status: W.state().threads[ts].status, closeTodo: W.state().threads[ts].notice.closeTodo };
  const r = say(ts, 'result', EASY);
  await W.processOutbox();
  assert.ok(waiting(r)?.held);
  const n0 = calls('chat.update').length;
  const c = closePick(ts, { items: [r] });
  await W.processOutbox();
  assert.equal(done(c).closed, 1);
  const th = W.state().threads[ts];
  assert.equal(th.status, before.status);
  assert.deepEqual(th.notice.closeTodo, before.closeTodo);
  assert.equal(calls('chat.update').length, n0, '슬랙 글은 안 고침');
});
