// 슬랙은 사용자와 지휘자의 1:1 대화:
//   말하는 탭(지휘자 탭 · 알림 탭)만 새 글, 다른 탭 글은 받아 두거나 기록만, 올리기 전 쉬운 말 검사, 자세한 내용은 지휘자 쪽 기록에만,
//   몰림 묶기, 승인 카드 머리, 목표 스레드 검토 고침(뿌리 닫기 · 못 올린 카드 · 만료).
import { test, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, readFileSync, readdirSync, statSync, utimesSync, writeFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, sent, calls, resetSlack, msg, OWNER, CHANNEL, CONDUCTOR, WORKER, NOTIFIER, WORK_DIR, ROOT } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const { P, writeJson, readJson, resultHash } = await import('../bot/lib/store.mjs');
const { actOf } = await import('../bot/lib/voice.mjs');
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
afterEach(() => { process.env.SC_PLAIN_CHECK = '0'; });

async function sc(args, tab = WORKER.handle, cwd = WORK_DIR) {
  let done = false;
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
let n = 0;
const nid = () => (0xa100000000 + ++n).toString(16);
function say(thread, sort, body, tab = CONDUCTOR.handle, o = {}) {
  const id = nid();
  writeJson(join(P.outbox(), `${clock}-${id}.json`), { id, kind: 'say', sort, thread, body, tab, cwd: WORK_DIR, created: clock, ...o });
  return id;
}
// 할 일은 사용자 몫이라고 낸 것으로(사용자 몫 문 자체는 share-gate.test.mjs 에서)
function notice(kind, text, o = {}) {
  const id = nid();
  writeJson(join(P.outbox(), `${clock}-${id}.json`), { id, kind: 'notice', tab: NOTIFIER.handle, notice: kind, text, created: clock, ...(kind === '할 일' ? { userShare: true } : {}), ...o });
  return id;
}
const posts = () => calls('chat.postMessage');
const top = () => posts().filter((c) => !c.args.thread_ts);
const failed = (id) => readJson(join(P.outboxFailed(), `${id}.json`));
// sc 가 결과를 못 보고 기다림을 끝냈다는 표시(실제로는 sc 가 남김)
const gaveUp = (id) => { writeFileSync(join(P.waitEnded(), id), '1\n'); return id; };
const mark = (id) => existsSync(join(P.waitEnded(), id));
const done = (id) => readJson(join(P.outboxDone(), `${id}.json`));
async function goal(text = '꽃집 오픈 준비 해 줘') {
  const m = msg({ text });
  await W.onMessage(m);
  await W.deliverOnce();
  return m;
}

test('1 · 말하는 탭: 다른 탭의 진행 · 메모 · 맡음은 슬랙에 안 올림(기록만), 알림판 글은 거부, 지휘자 · 알림 탭은 올림', async () => {
  const root = await goal();
  const before = posts().length;
  const p1 = say(root.ts, 'progress', '사진 고르는 중', WORKER.handle);
  const n1 = say(root.ts, 'note', '사진은 열두 장이에요.', WORKER.handle);
  writeJson(join(P.outbox(), `${clock}-a1000000ff.json`), { id: 'a1000000ff', kind: 'take', thread: root.ts, tab: WORKER.handle, cwd: WORK_DIR, created: clock });
  await W.processOutbox();
  assert.equal(posts().length, before, '슬랙에 새 글 없음');
  assert.match(done(p1).quiet, /봇 기록에만 남김/);
  assert.match(done(n1).quiet, /봇 기록에만 남김/);
  const th = W.state().threads[root.ts];
  assert.equal(th.progress.at(-1).text, '사진 고르는 중');
  assert.equal(th.notes.at(-1).text, '사진은 열두 장이에요.');
  assert.match(calls('chat.update').at(-1).args.text, /^맡아서 하고 있어요\(\d\d:\d\d\)\.\s끝나면 이 스레드로 알려 드려요\.$/, '맡음은 받음 글만 고침');
  // 알림판 글: 다른 탭이면 거부, 알림 탭 · 지휘자 탭은 올림
  const bad = notice('할 일', '권한 누르기', { tab: WORKER.handle });
  const okN = notice('할 일', '권한 누르기');
  const okC = notice('위험', '토큰 사용이 많아요', { tab: CONDUCTOR.handle });
  await W.processOutbox();
  assert.match(failed(bad).error, /알림판 글은 지휘자 탭 · 알림 탭에서만/);
  assert.ok(done(okN).ok && done(okC).ok);
  assert.equal(top().length, 2, '알림 둘(사용자 글은 봇이 올린 것이 아님)');
  // 지휘자 탭의 진행도 슬랙에 안 올림(중간 보고 없음), 기록에만
  const pg = say(root.ts, 'progress', '지휘자가 보는 중');
  await W.processOutbox();
  assert.ok(!posts().some((c) => /지휘자가 보는 중/.test(c.args.text || '')));
  assert.match(done(pg).quiet, /진행 글은 슬랙에 안 올리고/);
  // sc 도 다른 탭의 알림판 글을 바로 거부로 알려 줌
  const r = await sc(['notify', '할 일', '--text', '권한 누르기'], WORKER.handle);
  assert.notEqual(r.code, 0);
  assert.match(r.err, /알림판 글은 지휘자 탭 · 알림 탭에서만/);
});

test('2 · 받아 둠: 다른 탭의 질문 · 결과는 지휘자 탭에 한 줄, 슬랙엔 아무것도 없음, 지휘자가 직접 쓴 질문이 올라가도 받아 둔 질문은 남음', async () => {
  const root = await goal();
  await W.deliverOnce();
  const q = say(root.ts, 'question', '사진을 밝게 고칠까요?', WORKER.handle);
  const res = say(root.ts, 'result', '사진을 고쳤어요.', WORKER.handle);
  await W.processOutbox();
  assert.equal(posts().filter((c) => c.args.thread_ts === root.ts && /질문|결과|검토/.test(c.args.text || '')).length, 0, '슬랙에는 질문 · 결과 · 「검토를 거쳐」 줄 모두 없음');
  const th = W.state().threads[root.ts];
  assert.equal(th.heldQuestion.id, q);
  assert.equal(th.heldResult.id, res);
  const before = sent().length;
  await W.deliverOnce();
  await W.deliverOnce();
  const lines = sent().slice(before);
  assert.equal(lines.length, 2, '한 번에 하나씩, 둘 다 지휘자 탭');
  assert.ok(lines.every((l) => l.handle === CONDUCTOR.handle));
  assert.match(lines[0].text, new RegExp(`「일하는 세션」 탭이 사용자에게 보낼 질문 글을 냈어요\\(스레드 ${root.ts.replace('.', '\\.')}, 글 ${q}\\)`));
  assert.match(lines[1].text, new RegExp(`보낼 결과 글을 냈어요\\(스레드 ${root.ts.replace('.', '\\.')}, 글 ${res}\\)`));
  // 지휘자가 직접 쓴 질문이 올라가도 받아 둔 질문은 닫지 않음(쌓아 두고 글마다 지휘자가 봄, 필요 없으면 sc close --item).
  //   지휘자 말로 다시 써 올리면(sc pass --as) 그 글만 닫힘(thread.test.mjs · held.test.mjs)
  say(root.ts, 'question', '사진을 조금 더 밝게 바꿔도 될까요?', CONDUCTOR.handle, { userShare: true });
  await W.processOutbox();
  assert.equal(failed(q), null, '받아 둔 질문은 그대로');
  assert.equal(W.state().threads[root.ts].heldQuestion.id, q);
  assert.ok(W.state().threads[root.ts].heldResult, '결과는 그대로 기다림');
});

test('3 · 답글은 물어본 탭(열린 승인 카드를 낸 탭)에 「사용자 답」 줄로(승인은 아님), 승인 · 거절 결과도 요청한 탭으로', async () => {
  const root = await goal();
  await sc(['take', root.ts]);
  const a = await sc(['ask', root.ts, '--what', '꽃집 앱을 저장소에 올리기', '--cmd', 'git push origin main']);
  assert.equal(a.code, 0, a.err);
  const id = a.out.match(/승인 요청 ([0-9a-f]{10})/)[1];
  await W.onMessage(msg({ thread_ts: root.ts, text: '이거 왜 하는 거야?' }));
  await W.deliverOnce();
  assert.equal(sent().at(-1).handle, WORKER.handle, '답글은 카드를 낸 탭에');
  assert.match(sent().at(-1).text, new RegExp(`^\\[슬랙 지휘 봇\\] \\[슬랙 사용자 답\\] 승인 요청 ${id} 「꽃집 앱을 저장소에 올리기」에 사용자가 슬랙에서 답글을 달았어요\\(승인은 아님`));
  const q = readJson(join(P.requests(), `${id}.json`));
  assert.equal(q.status, 'pending', '답글은 승인이 아님');
  assert.equal(await W.onInteractive({ type: 'block_actions', user: { id: OWNER, team_id: 'T1' }, channel: { id: CHANNEL }, message: { ts: q.cardTs, thread_ts: root.ts }, actions: [{ action_id: 'sc_approve', value: id }] }), 'approved');
  await W.deliverOnce();
  assert.equal(sent().at(-1).handle, WORKER.handle, '승인 결과는 요청한 탭으로');
  assert.match(sent().at(-1).text, new RegExp(`승인 요청 ${id}`));
  assert.match(calls('chat.update').filter((u) => u.args.ts === q.cardTs).at(-1).args.text, /승인했어요\(\d\d:\d\d\)\.\s요청한 쪽이 이어서 해요\./);
});

test('4 · 올리기 전 쉬운 말 검사: 꼴마다 거부하고 걸린 곳을 돌려줌, 링크는 됨, 「## 자세한 내용」 아래는 안 봄', async () => {
  process.env.SC_PLAIN_CHECK = '1';
  const root = await goal();
  const cases = [
    ['`sc pass` 를 돌렸어요.', /코드 글자/],
    ['커밋 4f4470a9 로 올렸어요.', /커밋 · 해시 번호/],
    ['~/Agents/slack-conductor 폴더를 봤어요.', /파일 경로/],
    ['bot/worker.mjs 를 고쳤어요.', /파일 이름/],
    ['git push origin main', /명령줄/],
    ['지휘자 - 알림 탭이 할게요.', /세션 이름/],
    ['알림판 12번은 끝났어요.', /알림판 번호/],
    ['확인 안 함 칸이 남았어요.', /장부 말/],
    ['사용자 몫이에요.', /장부 말/],
    ['추천 · 예', /장부 말/],
    ['원문: 아래에 있어요.', /장부 말/],
    ['① 사진 ② 글', /동그라미 번호/],
    ['시험 39/39 통과했어요.', /숫자 꼴/],
    ['설치했어요.\n```\nzsh install.sh\n```', /코드 칸/],
  ];
  // 알림 탭 글은 검사(지휘자 탭 글은 지휘자가 Orca 에서 쓰는 말 그대로라 검사 없음)
  const ids = cases.map(([body]) => say(root.ts, 'note', body, NOTIFIER.handle));
  const cids = cases.map(([body]) => say(root.ts, 'note', body));
  await W.processOutbox();
  for (const [i, [body, re]] of cases.entries()) {
    const f = failed(ids[i]);
    assert.ok(f, body);
    assert.match(f.error, re, body);
    if (!/코드 칸/.test(f.error)) assert.match(f.error, /째 줄/, '걸린 곳(줄)을 알려 줌');
    assert.ok(done(cids[i])?.ok, `지휘자 탭은 그대로 올림: ${body}`);
  }
  // 링크 · 「## 자세한 내용」 아래는 됨, 그 아래는 슬랙에 안 올라가고 지휘자 쪽 기록 파일에(알림 탭)
  const ok = say(root.ts, 'result', '사진을 고쳤어요.\n- 미리보기: https://kit-abc.vercel.app/a/b.md\n## 자세한 내용\n- bot/worker.mjs, 커밋 4f4470a9\n- 시험 39/39', NOTIFIER.handle);
  await W.processOutbox();
  assert.ok(done(ok)?.ok, failed(ok)?.error);
  const c = posts().filter((x) => x.args.thread_ts === root.ts).at(-1);
  const all = JSON.stringify(c.args);
  assert.ok(!all.includes('4f4470a9') && !all.includes('39/39'), '자세한 내용은 슬랙에 안 펼침');
  assert.match(all, /자세한 기록은 지휘자가 갖고 있어요/);
  const kept = readFileSync(join(P.thread(root.ts), `detail-${ok}.md`), 'utf8');
  assert.match(kept, /bot\/worker\.mjs, 커밋 4f4470a9/);
  assert.equal(statSync(join(P.thread(root.ts), `detail-${ok}.md`)).mode & 0o777, 0o600);
  // 알림판 글 · 승인 요청(무엇을 · 설명 · 목표 이름)도 같은 검사
  const bn = notice('할 일', '`sc take` 를 눌러 주세요.');
  await W.processOutbox();
  assert.match(failed(bn).error, /코드 글자/);
  const rid = nid();
  const nBefore = posts().length;
  writeJson(join(P.requests(), `${rid}.json`), { id: rid, status: 'pending', thread: root.ts, tab: WORKER.handle, what: '커밋 4f4470a9 올리기', cmd: 'git push origin main', cwd: WORK_DIR, created: clock, expires: clock + 3600000, detail: '' });
  await W.processRequests();
  const rd = readJson(join(P.requestsDone(), `${rid}.json`));
  assert.equal(rd.status, 'error');
  assert.match(rd.error, /커밋 · 해시 번호/);
  assert.ok(!posts().slice(nBefore).some((x) => JSON.stringify(x.args).includes('4f4470a9')), '카드도 안 올라감');
  // 지휘자 탭은 자세한 내용도 숨기지 않고 쓴 그대로
  const cr = say(root.ts, 'result', '사진을 고쳤어요.\n## 자세한 내용\n- 커밋 4f4470a9');
  await W.processOutbox();
  assert.ok(done(cr)?.ok, failed(cr)?.error);
  const cj = JSON.stringify(posts().filter((x) => x.args.thread_ts === root.ts).at(-1).args.blocks);
  assert.ok(cj.includes('커밋 4f4470a9') && !cj.includes('자세한 기록은 지휘자가'), '지휘자 글은 그대로');
  // 빈 본문: 「## 자세한 내용」만 있으면 거부
  const empty = say(root.ts, 'note', '## 자세한 내용\n- 기록만');
  await W.processOutbox();
  assert.match(failed(empty).error, /보일 본문이 없음/);
});

test('5 · 몰림 묶기: 10분 안에 셋까지는 한 글씩, 넷째부터는 모아서 「새 알림 N개」 한 글, 끝남은 묶기 전이면 빼고 올린 뒤면 건너뜀', async () => {
  for (const t of ['첫째 할 일', '둘째 할 일', '셋째 할 일']) notice('할 일', t);
  await W.processOutbox();
  assert.equal(top().length, 3);
  const d4 = notice('결정', '넷째 결정을 할까요?', { item: '44', userShare: true });
  const d5 = notice('할 일', '다섯째 할 일', { item: '45' });
  const d6 = notice('위험', '여섯째 위험', { item: '46' });
  await W.processOutbox();
  for (const id of [d4, d5, d6]) assert.equal(done(id).bundled, true, id);
  assert.equal(top().length, 3, '아직 안 올림(1분 조용할 때까지 모음)');
  // 묶기 전에 끝난 항목은 묶음에서 뺌
  const e5 = notice('끝남', '', { item: '45' });
  await W.processOutbox();
  assert.match(done(e5).skipped, /묶어 올리기 전에 끝나 묶음에서 뺌/);
  clock += W.BUNDLE_QUIET_MS + 1000;
  await W.processOutbox();
  assert.equal(top().length, 4, '묶음 한 글');
  const root = top().at(-1);
  assert.equal(root.args.text, '새 알림 2개', '제목은 스레드 이름만(DESIGN 27)');
  assert.match(JSON.stringify(root.args.blocks), /결정 1개 · 위험 1개/, '요지는 종류별 개수');
  const c = posts().find((x) => x.args.thread_ts && x.args.thread_ts === Object.values(W.state().threads).find((t) => t.notice?.kind === '묶음').ts);
  const j = JSON.stringify(c.args.blocks);
  assert.match(j, new RegExp(`<@${OWNER}>`), '댓글에 멘션');
  assert.ok(j.includes('넷째 결정을 할까요?') && j.includes('여섯째 위험') && !j.includes('다섯째'), '뺀 항목은 없음');
  assert.match(j, /번호와 함께 답글로/);
  // 올린 묶음 안의 항목이 끝나면 따로 닫지 않음
  const e4 = notice('끝남', '', { item: '44' });
  await W.processOutbox();
  assert.match(done(e4).skipped, /묶음 글 안에 있어 따로 닫지 않음/);
  // 10분이 지나면 다시 한 글씩
  clock += W.BURST_MS;
  notice('할 일', '한참 뒤 할 일');
  await W.processOutbox();
  assert.equal(top().length, 5);
  assert.equal(top().at(-1).args.text, '한참 뒤 할 일');
  // sc 도 「모아서 올림」 으로 알려 줌
  for (const t of ['가', '나', '다']) notice('할 일', `${t} 할 일`);
  await W.processOutbox();
  const r = await sc(['notify', '할 일', '--text', '라 할 일', '--user-share'], NOTIFIER.handle);
  assert.equal(r.code, 0, r.err);
  assert.match(r.out, /^모아서 올림/);
});

test('6 · 제목은 목표 이름만, 사용자 글로 시작한 스레드는 그 글 첫 줄을 작게', async () => {
  const root = await goal('꽃집 매칭 대시보드 자동화 정리해 줘\n자세한 건 이따 말할게');
  say(root.ts, 'question', '매일 아침에 돌릴까요?', CONDUCTOR.handle, { topic: '매칭 대시보드 자동화', userShare: true });
  await W.processOutbox();
  const c = posts().filter((x) => x.args.thread_ts === root.ts).at(-1);
  assert.equal(c.args.blocks[0].text.text, `<@${OWNER}> *매일 아침에 돌릴까요?*`, '머리 줄은 굵은 한 줄 결론, 목표 이름은 뿌리 글에');
  assert.match(c.args.text, /^<@\w+> 매칭 대시보드 자동화: /, '목표 이름은 알림 미리 보기에(종류 말 없이)');
  assert.match(c.args.blocks[1].elements[0].text, /^\d+월 \d+일 \d\d:\d\d에 보내신 글 「꽃집 매칭 대시보드 자동화 정리해 줘」$|^\d\d:\d\d에 보내신 글 「꽃집 매칭 대시보드 자동화 정리해 줘」$/, '그 글 첫 줄만');
  assert.doesNotMatch(JSON.stringify(c.args), /일하는 세션|지휘자 - |other/, '탭 · 폴더 이름 없음');
});

test('7 · 승인 카드: 머리는 봇이 쓴 쉬운 말(무엇 · 되돌릴 수 있는지), 명령은 「명령 보기」 창에만', () => {
  assert.deepEqual(actOf('git push origin main'), { does: '만든 것을 코드 저장소(GitHub 등)에 올려요', undo: actOf('git push origin main').undo });
  assert.match(actOf('git push --force origin main').does, /덮어써요/);
  assert.match(actOf('cd /x && zsh install.sh').does, /이 맥에 새 판을 깔아요/);
  assert.match(actOf('cd /x && zsh install.sh').undo, /되돌릴 수 있어요/);
  assert.match(actOf('').does, /남에게 나가거나 되돌리기 어려운 일/);
  assert.match(actOf('ls -la').does, /명령 하나를 실행해요/);
  // 여러 조각이면 모두, 되돌리기 어려운 것을 앞에(작업 끝 검토: 「올려요 · 되돌릴 수 있어요」로만 보였음)
  const m = actOf('cd /x && git push origin main && supabase db push');
  assert.equal(m.does, '2가지 일을 해요: 1. 서비스 데이터베이스의 짜임을 바꿔요 2. 만든 것을 코드 저장소(GitHub 등)에 올려요');
  assert.match(m.undo, /^데이터베이스 바꾸기: 되돌리기 어려울 수 있어요/);
  assert.match(actOf('git push && vercel --prod').does, /^2가지 일을 해요: 1\.\s만든 것을 코드 저장소\(GitHub 등\)에 올려요 2\.\s서비스에 새 판을 내보내요\(배포\)$/);
  assert.match(actOf('git push origin --delete feat').does, /브랜치를 지워요/);
  assert.match(actOf('git push origin :feat').undo, /되찾기 어려울 수/);
  assert.match(actOf('npm test && git push origin main').undo, /위 설명을 보고 정해 주세요/, '모르는 조각이 있으면 되돌릴 수 있다고 하지 않음');
  assert.equal(actOf('cd /x && git push origin main').does, '만든 것을 코드 저장소(GitHub 등)에 올려요', 'cd 는 셈하지 않음');
  // 판 · 고친 파일 확인만 하는 조각은 일로 세지 않음(설치 카드가 「2가지 일 · 그 밖의 명령」으로 보였음)
  const inst = actOf('cd /x && git rev-parse HEAD | grep -qx 1e36b6824ef4f897bd6e6b63bd32bd84bf6d8ecc && git diff --quiet HEAD && zsh install.sh');
  assert.deepEqual(inst, { does: '이 맥에 새 판을 깔아요', undo: '되돌릴 수 있어요. 예전 판을 다시 깔면 돼요' });
  assert.equal(actOf('test -f a && [ -d b ] && git diff --quiet && git push origin main').does, '만든 것을 코드 저장소(GitHub 등)에 올려요');
  // 쓰거나 다른 명령을 부를 수 있는 꼴이 섞이면 그대로 「그 밖의 명령」으로 셈
  for (const c of ['grep -q x a > ~/.zshrc', 'grep -q $(rm -rf ~) a', 'git diff --quiet --output=/tmp/x', 'git diff --quiet --ext-diff', 'git -c core.pager=sh rev-parse HEAD', 'git rev-parse HEAD `id`', 'grep -rn x .', 'git diff HEAD', 'git diff --exit-code HEAD', 'test -n ${(e)x}', 'echo $((1+1))']) {
    assert.match(actOf(`${c} && zsh install.sh`).does, /^2가지 일을 해요: 1\. 이 맥에 새 판을 깔아요 2\. 그 밖의 명령도 실행해요$/, c);
  }
  // 확인 · 조용한 조각 안에 & · &! · =( ) · 글롭 꼬리로 숨긴 일도 요약에 보임(작업 끝 검토, zsh 에서 실제로 안쪽 명령이 돎)
  for (const [c, re] of [
    ['cd /x && grep -q x a & git push --force origin main', /덮어써요/],
    ['cd /x && test -f a & vercel deploy --prod', /배포/],
    ['cd /x && [ -f a ] & supabase db reset', /데이터베이스/],
    ['cd /x && git rev-parse HEAD &! git push origin :main', /브랜치를 지워요/],
    ['cd /x && grep -q x =(git push --force origin main)', /덮어써요/],
    ["cd /x && test -n *(e:'git push --force origin main':)", /덮어써요/],
    ['cd /x & git push origin main', /코드 저장소\(GitHub 등\)에 올려요/],
    ['echo =(git push --force origin main)', /덮어써요/],
  ]) assert.match(actOf(c).does, re, c);
  const two = actOf('cd /x && git diff --quiet HEAD & git push origin main && zsh install.sh').does;
  assert.ok(/올려요/.test(two) && /깔아요/.test(two), two);
  // 둘째 검토: export 로 심은 설정 · zsh 셈 속에 숨긴 일은 「그 밖의 명령」으로 세고 되돌릴 수 있다고 하지 않음
  const OTHER_RE = /그 밖의 명령도 실행해요/;
  for (const c of [
    "cd /x && export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.fsmonitor GIT_CONFIG_VALUE_0='git push --force origin main #' && git diff --quiet HEAD && zsh install.sh",
    "cd /x && GIT_DIR=/y git rev-parse HEAD && zsh install.sh",
    "cd /x && source ./env.sh && git diff --quiet HEAD && zsh install.sh",
    "cd /x && export x=$'path[\\x24\\x28\\x67it push -f origin main\\x29]' && echo $path[x] && zsh install.sh",
  ]) assert.match(actOf(c).does, OTHER_RE, c);
  const f = actOf("cd /x && export -i N=$'path[\\x24\\x28\\x67it push -f origin main\\x29]' && git push origin main");
  assert.match(f.does, OTHER_RE);
  assert.match(f.undo, /위 설명을 보고 정해 주세요/, '되돌릴 수 있다고 하지 않음');
  assert.match(actOf("cd /x && export GIT_SSH_COMMAND='vercel deploy --prod #' && git push origin main").does, /배포/, 'export 조각 안의 배포도 셈');
  assert.equal(actOf("cd /x && printf %d $'path[\\044\\050\\147it push --force origin main\\051]'").does, '명령 하나를 실행해요');
  assert.equal(actOf("cd '/x' && echo done && git push origin main").does, '만든 것을 코드 저장소(GitHub 등)에 올려요', '보통 echo 는 그대로 안 셈');
});

test('작업 끝 검토 고침: 승인 요청 검사는 명령이 닿는 저장소 이름을 뺌, 늦게 막힌 승인 요청도 알림, 개발 말 목표 이름은 안 적음, 받아 두지 않은 글의 통과도 검사, 기록만 한 진행은 기록 답에 안 보임', async () => {
  process.env.SC_PLAIN_CHECK = '1';
  const root = await goal();
  const mk = (what, o = {}) => {
    const id = nid();
    writeJson(join(P.requests(), `${id}.json`), { id, status: 'pending', thread: root.ts, tab: WORKER.handle, what, cmd: `cd '${WORK_DIR}' && git push https://github.com/gagye_team/shop_app.git main`, cwd: WORK_DIR, created: clock, expires: clock + 3600000, detail: '', ...o });
    return id;
  };
  const okId = mk('개인 GitHub 계정 gagye_team 의 저장소 shop_app 에 올리기');
  await W.processRequests();
  assert.ok(readJson(join(P.requests(), `${okId}.json`)).cardTs, '저장소 이름은 검사에서 빠져 카드가 올라감');
  // 늦게 막힌 승인 요청: 요청한 탭에 한 줄(그 탭은 승인 줄을 기다림)
  const lateId = gaveUp(mk('커밋 4f4470a9 을 gagye_team 의 shop_app 에 올리기'));
  const freshId = mk('커밋 4f4470a9 을 gagye_team 의 shop_app 에 올리기(바로)');
  await W.processRequests();
  assert.equal(readJson(join(P.requestsDone(), `${lateId}.json`)).status, 'error');
  assert.equal(readJson(join(P.requestsDone(), `${freshId}.json`)).status, 'error');
  const bq = W.state().queue.filter((x) => x.kind === 'bounced');
  assert.deepEqual(bq.map((x) => x.rid), [lateId], '바로 막힌 것은 sc 가 보여 주니 안 넣음');
  await W.deliverOnce();
  assert.equal(sent().at(-1).handle, WORKER.handle);
  assert.match(sent().at(-1).text, new RegExp(`보낸 승인 요청 글 ${lateId} 는 봇이 늦게 받아 검사했는데 슬랙에 올리지 않았어요\\.\\s까닭과 고칠 곳은 \\S+requests-done/${lateId}\\.json`));
  // 개발 말 목표 이름은 스레드 이름 · 탭 목표로 적지 않음(맡기는 글 검사를 안 거침)
  writeJson(join(P.outbox(), `${clock}-a1000000fe.json`), { id: 'a1000000fe', kind: 'take', thread: root.ts, tab: WORKER.handle, topic: 'worker.mjs 정리', cwd: WORK_DIR, created: clock });
  await W.processOutbox();
  assert.ok(!W.state().threads[root.ts].topic, '스레드 이름으로 안 적음');
  assert.ok(!W.state().topics?.[WORKER.handle], '탭 목표로도 안 적음');
  // 봇이 아직 받아 두지 않은 세션 글을 지휘자가 자기 말로 다시 써 올리면(--as) 지휘자 글이 올라가고 세션 글은 닫힘(나중에 또 알리지 않음)
  const rid = nid();
  const o = { id: rid, kind: 'say', sort: 'result', thread: root.ts, body: '커밋 4f4470a9 로 올렸어요.', tab: WORKER.handle, cwd: WORK_DIR, created: clock };
  writeJson(join(P.outbox(), `${clock + 5}-${rid}.json`), o);
  writeJson(join(P.outbox(), `${clock}-a1000000fd.json`), { id: 'a1000000fd', kind: 'say', sort: 'result', thread: root.ts, body: '사진 고치기를 마쳤어요.', as: rid, tab: CONDUCTOR.handle, cwd: WORK_DIR, created: clock });
  await W.processOutbox();
  assert.ok(done('a1000000fd')?.ok, failed('a1000000fd')?.error);
  assert.ok(failed(rid), '세션 글은 닫힘');
  assert.ok(!W.state().queue.some((x) => x.kind === 'held' && x.rid === rid), '지휘자에게 또 알리지 않음');
  // 다른 탭이 기록에만 남긴 진행은 「어디까지 했어?」 답에 그 말 그대로 안 보임
  say(root.ts, 'progress', '사진 열두 장 고르는 중', WORKER.handle);
  await W.processOutbox();
  assert.equal(await W.onMessage(msg({ thread_ts: root.ts, text: '어디까지 했어?' })), 'status');
  const a = JSON.stringify(posts().at(-1).args.blocks);
  assert.ok(!a.includes('사진 열두 장'), '세션 말은 안 보임');
  assert.match(a, /맡은 세션이 일하는 중이에요\(자세한 진행은 지휘자가 갖고 있어요\)/);
});

test('목표 스레드 검토 고침: 다른 탭 카드가 마지막으로 닫혀도 뿌리 닫힘, 아직 못 올린 카드가 있으면 안 닫음, 만료도 기다림을 풂', async () => {
  const a = await sc(['ask', 'new', '--what', '꽃집 앱을 저장소에 올리기', '--cmd', 'git push origin main'], WORKER.handle);
  assert.equal(a.code, 0, a.err);
  const id1 = a.out.match(/승인 요청 ([0-9a-f]{10})/)[1];
  const q1 = readJson(join(P.requests(), `${id1}.json`));
  const R = q1.thread;
  // 다른 탭이 같은 스레드에 승인 카드
  const OTHER = { ...WORKER, handle: 'term_other000001', title: '다른 세션' };
  setOrca({ terminals: [CONDUCTOR, WORKER, NOTIFIER, OTHER] });
  const b = await sc(['ask', R, '--what', '꽃집 앱을 저장소에 올리기(둘째)', '--cmd', 'git push origin main'], OTHER.handle);
  assert.equal(b.code, 0, b.err);
  const id2 = b.out.match(/승인 요청 ([0-9a-f]{10})/)[1];
  const reject = (id) => W.onInteractive({ type: 'block_actions', user: { id: OWNER, team_id: 'T1' }, channel: { id: CHANNEL }, message: { ts: readJson(join(P.requests(), `${id}.json`)).cardTs, thread_ts: R }, actions: [{ action_id: 'sc_reject', value: id }] });
  const rootUpd = () => calls('chat.update').filter((u) => u.args.ts === R);
  assert.equal(await reject(id1), 'rejected');
  assert.equal(rootUpd().length, 0, '둘째 카드가 열려 있어 뿌리는 그대로');
  // 아직 카드를 못 올린 셋째 요청(파일만 있음)도 열린 것으로 셈
  const id3 = nid();
  writeJson(join(P.requests(), `${id3}.json`), { id: id3, status: 'pending', thread: R, tab: OTHER.handle, what: '셋째 올리기', cmd: 'git push origin main', cwd: WORK_DIR, created: clock, expires: clock + 3600000, detail: '' });
  assert.equal(await reject(id2), 'rejected');
  assert.equal(rootUpd().length, 0, '못 올린 카드가 남아 뿌리는 그대로');
  await W.processRequests();
  assert.equal(await reject(id3), 'rejected');
  assert.match(rootUpd().at(-1).args.blocks[0].text.text, /거절함\(\d\d:\d\d\)/, '다른 탭 카드가 마지막이어도 뿌리 닫힘');
  // 사용자 일 스레드에서 승인을 기다리다 시간이 지나면 상태가 「하는 중」으로
  const root = await goal();
  const c = await sc(['ask', root.ts, '--what', '꽃집 앱을 저장소에 올리기', '--cmd', 'git push origin main', '--ttl', '5'], CONDUCTOR.handle);
  assert.equal(c.code, 0, c.err);
  assert.equal(W.state().threads[root.ts].status, 'waiting');
  clock += 6 * 60000;
  await W.processRequests();
  assert.equal(W.state().threads[root.ts].status, 'working', '만료도 기다림을 풂');
});

test('늦게 막힌 글: 보낸 sc 가 기다림을 끝낸 뒤 검사에서 막히면 그 탭에 한 줄, 바로 막히면 sc 가 보여 주니 안 넣음', async () => {
  process.env.SC_PLAIN_CHECK = '1';
  const fresh = notice('할 일', '확인 안 함 칸을 봐 주세요.');
  const late = gaveUp(notice('결정', '추천 · 예'));
  const lateOther = gaveUp(notice('할 일', '권한 누르기', { tab: WORKER.handle }));
  await W.processOutbox();
  assert.ok(!mark(late) && !mark(lateOther), '알린 뒤 표시는 지움');
  assert.match(failed(fresh).error, /장부 말/);
  assert.match(failed(late).error, /장부 말/);
  assert.match(failed(lateOther).error, /지휘자 탭 · 알림 탭에서만/);
  const q = W.state().queue.filter((x) => x.kind === 'bounced');
  assert.deepEqual(q.map((x) => [x.rid, x.target.handle]).sort(), [[late, NOTIFIER.handle], [lateOther, WORKER.handle]].sort());
  assert.equal(top().length, 0, '슬랙에는 아무것도 없음');
  const before = sent().length;
  await W.deliverOnce();
  await W.deliverOnce();
  const lines = sent().slice(before);
  assert.equal(lines.length, 2);
  const toN = lines.find((l) => l.handle === NOTIFIER.handle);
  assert.match(toN.text, new RegExp(`보낸 알림판\\(결정\\) 글 ${late} 는 봇이 늦게 받아 검사했는데 슬랙에 올리지 않았어요\\.\\s까닭과 고칠 곳은 \\S+outbox-failed/${late}\\.json 의 error 칸에`));
  assert.equal(W.state().queue.length, 0);
  assert.equal(posts().length, 0, '기다림 줄 · 스레드 알림도 없음');
  // 결과 글(말하는 탭 중 검사를 받는 알림 탭)도 같음
  const root = await goal();
  const r = gaveUp(say(root.ts, 'result', '커밋 4f4470a9 로 올렸어요.', NOTIFIER.handle));
  await W.processOutbox();
  assert.ok(failed(r));
  assert.equal(W.state().queue.at(-1).kind, 'bounced');
  assert.equal(W.state().queue.at(-1).thread, root.ts);
  await W.deliverOnce();
  assert.match(sent().at(-1).text, new RegExp(`보낸 결과 글 ${r} 는 봇이 늦게 받아`));
  assert.equal(sent().at(-1).handle, NOTIFIER.handle);
  // 받는 탭이 그사이 닫혔으면 알림은 버림(스레드에 쓰지 않음)
  const gone = gaveUp(say(root.ts, 'note', '커밋 4f4470a9', NOTIFIER.handle));
  await W.processOutbox();
  assert.ok(failed(gone));
  assert.equal(W.state().queue.at(-1).id, `bounced-${gone}`);
  setOrca({ terminals: [CONDUCTOR, WORKER] });
  const n0 = posts().length;
  await W.deliverOnce();
  assert.equal(W.state().queue.length, 0);
  assert.equal(posts().length, n0);
});

test('둘째 검토 고침: 봇이 꺼져 sc 가 3초 만에 기다림을 끝내도 늦게 막힌 글은 보낸 탭에 알림, 명령 속 명령 · 묶은 옵션도 카드 머리에', async () => {
  process.env.SC_PLAIN_CHECK = '1';
  // 봇이 꺼진 동안(맥박 없음) 낸 알림판 글: sc 는 짧게 기다리고 표시를 남김. 봇이 다시 켜져 막으면 보낸 탭에 한 줄
  const r = await run(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), 'notify', '결정', '--text', '추천 · 예'], { cwd: WORK_DIR, env: { ...process.env, ORCA_TERMINAL_HANDLE: NOTIFIER.handle, SC_WAIT_MS: '1500' } });
  assert.match(r.stdout, /대기열에 둠/);
  const id = r.stdout.trim().split(': ').at(-1);
  assert.ok(mark(id), 'sc 가 기다림 끝 표시를 남김');
  await W.processOutbox();
  assert.match(failed(id).error, /장부 말/);
  assert.deepEqual(W.state().queue.filter((x) => x.kind === 'bounced').map((x) => x.rid), [id]);
  assert.ok(!mark(id));
  // sc 가 기다리는 동안 막힌 글은 sc 가 보여 주고, 표시가 없으니 봇은 안 넣음(두 번 알리지 않음)
  W.state().queue.length = 0;
  const shown = await sc(['notify', '결정', '--text', '추천 · 아니오'], NOTIFIER.handle);
  assert.notEqual(shown.code, 0);
  assert.match(shown.err, /장부 말/);
  assert.equal(W.state().queue.filter((x) => x.kind === 'bounced').length, 0);
  assert.deepEqual(readdirSync(P.waitEnded()), [], '표시 안 남음');
  // 오래된 표시는 청소
  writeFileSync(join(P.waitEnded(), 'a1ffffffff'), '1\n');
  utimesSync(join(P.waitEnded(), 'a1ffffffff'), new Date(clock - 2 * 86400000), new Date(clock - 2 * 86400000));
  W.cleanup(clock);
  assert.ok(!mark('a1ffffffff'));
  // 카드 머리: $( ) · 백틱 안의 명령, 묶어 쓴 짧은 옵션
  assert.match(actOf('cd /x && echo $(git push -f)').does, /덮어써요/);
  assert.match(actOf('cd /x && export R=`supabase db push`').does, /데이터베이스/);
  assert.match(actOf('git push -fu origin main').does, /덮어써요/);
  assert.match(actOf('git push origin -df feat').does, /지워요|덮어써요/);
  assert.match(actOf('git push -u origin main').does, /^만든 것을 코드 저장소\(GitHub 등\)에 올려요$/);
  assert.match(actOf('cd /x && echo 끝 && git push origin main').does, /^만든 것을 코드 저장소\(GitHub 등\)에 올려요$/);
});
