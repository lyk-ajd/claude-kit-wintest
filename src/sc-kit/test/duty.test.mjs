// 당번이 누를 허용 창은 카드를 바로 올리지 않음(당번이 누를 창까지 카드로 올라와 허용 묻기가 너무 많다는 지적)
// 와 둘째 검토 고침: 대상 뽑기 우회 꼴, 열린 카드가 있는 허용 뿌리에 이어 붙이지 않음, 닫힌 뿌리를 다시 못 열면 새 스레드.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, writeFileSync, readFileSync, unlinkSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { setOrca, calls, resetSlack, PS, OWNER, CHANNEL, CONDUCTOR, WORKER, NOTIFIER, WORK_DIR, CONDUCTOR_DIR, ROOT } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const { P, writeJson, ensureDirs } = await import('../bot/lib/store.mjs');
const { makeRequest } = await import('../hooks/slack-permission.mjs');
const V = await import('../bot/lib/voice.mjs');
const { cmdHead, viewOf } = await import('../bot/lib/permview.mjs');

const CFG_FILE = join(process.env.SC_HOME, 'config.json');
const base = JSON.parse(readFileSync(CFG_FILE, 'utf8'));
let clock = Date.now();
globalThis.__scNow = () => clock;
const NAMED = () => PS().map((w) => ({ ...w, ...(w.path === WORK_DIR ? { repo: '가게앱', displayName: '오픈 준비' } : { repo: '지휘자', displayName: '지휘자' }) }));
const DUTY_TAB = { ...CONDUCTOR, handle: 'term_duty0000001', title: '지휘자 - 당번' };
function boot(grace) {
  writeFileSync(CFG_FILE, JSON.stringify({ ...base, dutyGraceSec: grace }));
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  W.init();
  ensureDirs();
  resetSlack();
  globalThis.__slackUploads = [];
  globalThis.__slackFailFn = null;
  setOrca({ worktrees: NAMED(), terminals: [CONDUCTOR, WORKER, NOTIFIER, DUTY_TAB] }); // 이 맥에는 당번 탭이 있음(없는 맥은 아래 시험)
  W.resetDutySeen();
  clock = Date.now();
}
beforeEach(() => boot([90, 60]));

const ENV = { ORCA_TERMINAL_HANDLE: WORKER.handle, CLAUDE_CODE_ENTRYPOINT: 'cli' };
const hookInput = (tool, input, o = {}) => ({ hook_event_name: 'PermissionRequest', session_id: 'sess-1', tool_name: tool, tool_input: input, cwd: WORK_DIR, permission_mode: 'default', ...o });
function request(tool, input, { env = ENV, ...o } = {}) {
  const q = makeRequest(hookInput(tool, input, o), env, clock);
  writeJson(join(P.perms(), `${q.id}.json`), q);
  return q;
}
const posts = () => calls('chat.postMessage');
const cardOf = (id) => posts().find((c) => JSON.stringify(c.args.blocks || []).includes(id));
const PUSH = ['git', 'push', 'origin', 'main'].join(' ');

test('당번 몫(흔한 명령 · 파일 고치기)은 기다렸다가: 그 사이 Orca 에서 정해지면 카드 0, 남았으면 그때 올림(보통 90초, 2분 저절로 거절 창 60초)', async () => {
  const q1 = request('Bash', { command: 'ls -la && rm -f tmp.txt', description: '정리' });
  await W.processPerms();
  assert.equal(posts().length, 0, '바로 올리지 않음');
  const c1 = W.state().perms[q1.id];
  assert.equal(c1.holdUntil - c1.created, 90000);
  clock += 30000;
  await W.processPerms();
  assert.equal(posts().length, 0, '기다리는 중');
  unlinkSync(join(P.perms(), `${q1.id}.json`)); // 당번이 Orca 에서 누름(훅이 끝나며 요청을 지움)
  await W.processPerms();
  assert.equal(c1.status, 'closed');
  assert.equal(posts().length + calls('chat.update').length, 0, '당번이 누른 창은 슬랙에 아무것도 안 남음');
  // 기다려도 남은 창은 올림
  const q2 = request('Edit', { file_path: join(WORK_DIR, 'a.md'), old_string: 'a', new_string: 'b' });
  await W.processPerms();
  clock += 89000;
  await W.processPerms();
  assert.equal(posts().length, 0);
  clock += 2000;
  await W.processPerms();
  assert.ok(cardOf(q2.id), '90초 지나 아직 남았으면 카드');
  // 승인 생략 모드(2분 뒤 저절로 거절): 60초만 기다림
  const q3 = request('Bash', { command: 'pwd', description: '폴더 보기' }, { permission_mode: 'bypassPermissions' });
  await W.processPerms();
  assert.equal(W.state().perms[q3.id].holdUntil - W.state().perms[q3.id].created, 60000);
  clock += 61000;
  await W.processPerms();
  assert.match(JSON.stringify(cardOf(q3.id).args.blocks), /2분 뒤 저절로 거절해요/);
});

test('사용자만 누르는 창(push · 머지 · 배포 · 남에게 나감) · 질문 창 · 당번이 안 보는 탭(지휘자)은 바로 올림, 설정 0 이면 모두 바로', async () => {
  const q1 = request('Bash', { command: PUSH, description: '올리기' });
  await W.processPerms();
  assert.ok(cardOf(q1.id), 'push 지킴이 창은 바로');
  assert.equal(W.state().perms[q1.id].holdUntil, 0);
  for (const cmd of [['gh', 'pr', 'merge', '3'].join(' '), 'npx vercel --prod', 'curl https://slack.com/api/chat.postMessage']) {
    const q = request('Bash', { command: cmd });
    await W.processPerms();
    assert.ok(cardOf(q.id), cmd);
  }
  const ask = request('AskUserQuestion', { questions: [{ question: '색을 고르세요', header: '색', multiSelect: false, options: [{ label: '빨강', description: '' }, { label: '파랑', description: '' }] }] });
  await W.processPerms();
  assert.ok(cardOf(ask.id), '질문 창은 바로');
  const mine = request('Bash', { command: 'ls' }, { env: { ...ENV, ORCA_TERMINAL_HANDLE: CONDUCTOR.handle }, cwd: CONDUCTOR_DIR });
  await W.processPerms();
  assert.ok(cardOf(mine.id), '지휘자 탭은 당번이 안 누르니 바로');
  boot(0);
  const q2 = request('Bash', { command: 'ls' });
  await W.processPerms();
  assert.ok(cardOf(q2.id), '기다림 끄면 바로');
  assert.ok(W.dutyHold({ tool: 'Bash', tabTitle: '가게앱 - 오픈 준비', input: { command: 'ls' } }));
  assert.ok(!W.dutyHold({ tool: 'Bash', tabTitle: '당번', input: { command: 'ls' } }), '당번 자기 탭');
});

test('목표 스레드: 동시에 열린 카드 · 40분 뒤 카드도 같은 스레드, 뿌리는 마지막 카드가 닫힐 때 닫힘, 새 Claude 세션은 새 스레드, 다시 못 열면 새 스레드', async () => {
  boot(0);
  const top = () => posts().filter((c) => !c.args.thread_ts);
  const S1 = 'aaaaaaaa-1111-2222-3333-444444444444';
  const S2 = 'bbbbbbbb-1111-2222-3333-444444444444';
  const a = request('Bash', { command: 'ls', description: '목록' }, { session_id: S1 });
  await W.processPerms();
  const b = request('Bash', { command: 'pwd', description: '폴더' }, { session_id: S1 });
  await W.processPerms();
  const ca = W.state().perms[a.id];
  const cb = W.state().perms[b.id];
  assert.equal(cb.thread, ca.thread, '동시에 열려도 같은 목표면 같은 스레드');
  assert.equal(top().length, 1);
  unlinkSync(join(P.perms(), `${b.id}.json`));
  await W.processPerms();
  assert.equal(ca.status, 'open');
  assert.equal(W.state().threads[ca.thread].status, 'waiting', '앞 카드가 열려 있으면 뿌리는 그대로');
  assert.ok(!W.state().threads[ca.thread].notice.closed);
  unlinkSync(join(P.perms(), `${a.id}.json`));
  await W.processPerms();
  assert.equal(W.state().threads[ca.thread].status, 'done', '마지막 카드가 닫히면 뿌리도 닫힘');
  // 40분 뒤(예전 30분 묶음을 넘김) 같은 세션 카드도 같은 스레드
  clock += 40 * 60000;
  const c = request('Bash', { command: 'whoami', description: '나' }, { session_id: S1 });
  await W.processPerms();
  assert.equal(W.state().perms[c.id].thread, ca.thread);
  assert.equal(top().length, 1);
  unlinkSync(join(P.perms(), `${c.id}.json`));
  await W.processPerms();
  // 같은 탭이라도 새 Claude 세션(/clear · 새로 염)이면 새 목표
  const d = request('Bash', { command: 'date', description: '시각' }, { session_id: S2 });
  await W.processPerms();
  assert.notEqual(W.state().perms[d.id].thread, ca.thread);
  assert.equal(top().length, 2);
  unlinkSync(join(P.perms(), `${d.id}.json`));
  await W.processPerms();
  // 닫힌 뿌리를 다시 열기가 실패하면 닫힌 꼴 뿌리에 열린 카드를 달지 않고 새 스레드
  clock += 60000;
  const dt = W.state().perms[d.id].thread;
  globalThis.__slackFailFn = (m, args) => (m === 'chat.update' && [ca.thread, dt].includes(args.ts) ? 'cant_update_message' : '');
  const e = request('Bash', { command: 'id', description: '나 2' }, { session_id: S1 });
  await W.processPerms();
  assert.ok(![ca.thread, dt].includes(W.state().perms[e.id].thread));
  assert.equal(top().length, 3);
});

test('목표 스레드: 지휘자 탭은 30분 안에 이어진 것만 한 스레드(여러 목표를 오가는 탭)', async () => {
  boot(0);
  const top = () => posts().filter((c) => !c.args.thread_ts);
  const env = { ...ENV, ORCA_TERMINAL_HANDLE: CONDUCTOR.handle };
  const a = request('Bash', { command: 'ls' }, { env, cwd: CONDUCTOR_DIR });
  await W.processPerms();
  unlinkSync(join(P.perms(), `${a.id}.json`));
  await W.processPerms();
  clock += 20 * 60000;
  const b = request('Bash', { command: 'pwd' }, { env, cwd: CONDUCTOR_DIR });
  await W.processPerms();
  assert.equal(W.state().perms[b.id].thread, W.state().perms[a.id].thread, '30분 안은 같은 스레드');
  unlinkSync(join(P.perms(), `${b.id}.json`));
  await W.processPerms();
  clock += 31 * 60000;
  const c = request('Bash', { command: 'date' }, { env, cwd: CONDUCTOR_DIR });
  await W.processPerms();
  assert.notEqual(W.state().perms[c.id].thread, W.state().perms[a.id].thread, '30분 넘으면 새 스레드');
  assert.equal(top().length, 2);
});

test('목표 스레드: 새 글 승인(sc ask new)도 같은 목표면 그 탭 허용 창 스레드에, 승인 카드가 열려 있으면 허용 카드가 닫혀도 뿌리는 열림', async () => {
  boot(0);
  const S1 = 'cccccccc-1111-2222-3333-444444444444';
  const top = () => posts().filter((c) => !c.args.thread_ts);
  const a = request('Bash', { command: 'ls', description: '목록' }, { session_id: S1 });
  await W.processPerms();
  const root = W.state().perms[a.id].thread;
  const r = new Promise((res) => {
    execFile(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), 'ask', 'new', '--what', '가게앱 시험 배포', '--cmd', 'npm run deploy:beta'], { cwd: WORK_DIR, env: { ...process.env, ORCA_TERMINAL_HANDLE: WORKER.handle, CLAUDE_CODE_SESSION_ID: S1, SC_WAIT_MS: '8000' } }, (err, out) => res({ err, out }));
  });
  let done = false;
  r.then(() => { done = true; });
  while (!done) { await W.processRequests(); await new Promise((x) => setTimeout(x, 40)); }
  const { err, out } = await r;
  assert.ok(!err, String(err));
  assert.match(out, new RegExp(`스레드 ${root.replace('.', '\\.')}`), '같은 목표 스레드에');
  assert.equal(top().length, 1, '새 글 없음');
  // 허용 카드가 닫혀도 승인 카드가 열려 있으면 뿌리는 그대로
  unlinkSync(join(P.perms(), `${a.id}.json`));
  await W.processPerms();
  assert.notEqual(W.state().threads[root].status, 'done');
  assert.ok(!W.state().threads[root].notice.closeTodo && !W.state().threads[root].notice.closed);
});

test('둘째 검토 고침: 대상 뽑기가 ssh · 사용자@ · 포트 · GH_REPO= · -R= · git -C · pushd · (cd 꼴도 잡음', () => {
  const G = ['git', 'push'].join(' ');
  const M = ['gh', 'pr', 'merge'].join(' ');
  const R = ['evil-org/other-repo', 'github.com'];
  for (const cmd of [`${G} ssh://git@github.com/evil-org/other-repo.git main`, `${G} ssh://git@github.com:22/evil-org/other-repo.git`, `${G} https://x-access-token@github.com/evil-org/other-repo.git`]) assert.deepEqual(V.targetsOf(cmd).sort(), R, cmd);
  for (const cmd of [`GH_REPO=evil-org/other-repo ${M} 3 --merge`, `${M} 3 -R=evil-org/other-repo`, `${M} 3 -Revil-org/other-repo`]) assert.deepEqual(V.targetsOf(cmd), ['evil-org/other-repo'], cmd);
  for (const cmd of [`git -C /srv/x/other-repo ${'pu' + 'sh'} --force origin main`, `pushd /srv/x/other-repo && ${G} --force`, `(cd /srv/x/other-repo && ${G} --force)`]) {
    assert.deepEqual(V.targetsOf(cmd, { cwd: '/srv/x/shop-app' }), ['other-repo'], cmd);
    assert.equal(V.runDirOf(cmd, '/srv/x/shop-app'), 'other-repo', `카드 폴더: ${cmd}`);
  }
  assert.deepEqual(V.missingTargets(`${G} ssh://git@github.com/evil-org/other-repo.git main`, 'GitHub(github.com) 계정 gagye-team 의 저장소 shop-app 에 올려요'), ['evil-org/other-repo']);
  assert.deepEqual(V.targetsOf('git status && echo -C x'), [], '-C 뒤 값이 git 의 것이 아니면 안 뽑음');
});

test('허용 카드 첫 줄: 「탭」 탭이 무엇을 하려는지 + 명령 앞부분(가린 꼴, 60자, 칸 이름 줄 건너뜀), 결정 답이 아님', () => {
  const v = viewOf({ command: `export MODE=fast && curl -H "a: \`b\`" https://example.org/${'x'.repeat(80)}` }, 'Bash');
  const h = cmdHead(v.chunks[0]);
  assert.ok(h.startsWith('export MODE=fast'), h);
  // 비밀값(토큰)이 걸리면 앞부분도 싣지 않음(보안검토 r2)
  const s = viewOf({ command: `export TOKEN=xoxb-${'1'.repeat(12)}-${'2'.repeat(12)}-abcdefghijklmnopqrstuvwx && ls` }, 'Bash');
  assert.ok(s.stripped && s.chunks.length === 0 && cmdHead(s.chunks[0]) === '');
  assert.doesNotMatch(h, /`|\[command\]/);
  assert.ok(h.length <= 60 + 10 && h.endsWith('…'), h);
});

test('작업 끝 검토 고침: 지킴이가 잡는 push 꼴은 모두 바로, 봇이 늦게 본 창도 사용자 몫 45초는 남김, 여러 줄 명령은 「외 n줄」', async () => {
  const P1 = (x) => ['git', x, 'push', 'origin', 'main'].join(' ');
  for (const cmd of [P1('--no-pager'), P1('-c user.name=x'), ['git', '-C', '"/a b/repo"', 'push'].join(' '), ['gh', 'release', 'create', 'v1'].join(' ')]) {
    assert.equal(W.dutyHold({ tool: 'Bash', tabTitle: '가게앱 - 오픈 준비', input: { command: cmd } }), false, cmd);
  }
  assert.equal(W.dutyHold({ tool: 'Bash', tabTitle: '가게앱 - 오픈 준비', input: { command: 'git status && npm test' } }), true);
  // 승인 생략 창을 봇이 80초 늦게 봄: 기다리지 않고 바로(끝까지 45초 넘게 남게)
  const at = clock;
  clock -= 80000;
  const late = request('Bash', { command: 'pwd', description: '폴더 보기' }, { permission_mode: 'bypassPermissions' });
  clock = at;
  await W.processPerms();
  const c = W.state().perms[late.id];
  assert.ok(c.holdUntil > 0 && c.holdUntil <= c.expires - 45000, '끝 시각에서 45초 앞까지만');
  assert.ok(cardOf(late.id), '늦게 본 창은 바로 카드');
  // 30초 늦게 봄: 훅이 창을 띄운 때부터 60초(봇이 본 때부터 30초)
  clock -= 30000;
  const late2 = request('Bash', { command: 'whoami', description: '나' }, { permission_mode: 'bypassPermissions' });
  clock = at;
  await W.processPerms();
  assert.equal(W.state().perms[late2.id].holdUntil, late2.created + 60000);
  // 여러 줄 명령
  boot(0);
  const ml = request('Bash', { command: 'cd /srv/x/app\nrm -rf build\n\nnpm run build', description: '다시 빌드' });
  await W.processPerms();
  assert.match(JSON.stringify(cardOf(ml.id).args.blocks), /`cd \/srv\/x\/app` _외 2줄_/);
});

test('작업 끝 검토 고침: git -C · 괄호 안 cd 는 그 조각만, 지금 폴더에서 도는 조각이 있으면 지금 폴더도 대상 · 카드 폴더', () => {
  const G = ['git', 'push', 'origin', 'main'].join(' ');
  const here = '/srv/x/shop-app';
  for (const cmd of [`git -C /srv/x/other-repo fetch && ${G}`, `(cd /srv/x/other-repo && npm test) && ${G}`, `echo $(cd /srv/x/other-repo && pwd) && ${G}`]) {
    assert.deepEqual(V.targetsOf(cmd, { cwd: here }).sort(), ['other-repo', 'shop-app'], cmd);
    assert.deepEqual(V.runDirsOf(cmd, here).sort(), cmd.startsWith('echo') ? ['shop-app'] : ['other-repo', 'shop-app'], `카드 폴더: ${cmd}`);
    assert.deepEqual(V.missingTargets(cmd, 'other-repo 를 올려요', { cwd: here }), ['shop-app'], '쉬운 말이 다른 폴더만 말하면 막음');
  }
  assert.deepEqual(V.runDirsOf(`cd /srv/x/other-repo && ${G}`, here), ['other-repo'], '바깥 cd 는 뒤 조각까지');
  assert.deepEqual(V.targetsOf(`cd /srv/x/other-repo && ${G}`, { cwd: here }), ['other-repo']);
  assert.deepEqual(V.runDirsOf(`cd sub && ${G}`, here), ['shop-app/sub'], '지금 폴더 아래는 「지금 폴더/아래」');
  assert.deepEqual(V.runDirsOf(G, here), ['shop-app']);
  assert.deepEqual(V.targetsOf(G, { cwd: here }), [], '지금 폴더만이면 폴더 대상 없음(예전 그대로)');
  assert.deepEqual(V.runDirsOf('echo "a && cd /x" && ls', here), ['shop-app'], '따옴표 속 && · cd 는 셈하지 않음');
});

test('둘째 검토 고침: 이스케이프 · 주석 · popd · cd - · 닫히지 않은 따옴표에서도 폴더를 놓치지 않음', () => {
  const G = ['git', 'push', 'origin', 'main'].join(' ');
  const here = '/srv/x/shop-app';
  const O = '/srv/x/other-repo';
  for (const [cmd, dirs] of [
    [`echo it\\'s && cd ${O} && ${G}`, ['other-repo']],
    [`# it's a note\ncd ${O} && ${G}`, ['other-repo']],
    [`echo "say \\"hi\\" it's" && cd ${O} && ${G}`, ['other-repo']],
    [`pushd ${O} && npm test && popd && ${G}`, ['other-repo', 'shop-app']],
    [`cd ${O} && make && cd - && ${G}`, ['other-repo', 'shop-app']],
    [`popd && ${G}`, ['shop-app']],
    [`echo "abc && cd ${O} && ${G}`, ['other-repo', 'shop-app']],
  ]) {
    assert.deepEqual(V.targetsOf(cmd, { cwd: here }).sort(), dirs.length > 1 || dirs[0] !== 'shop-app' ? [...dirs].sort() : [], cmd);
    if (dirs.length > 1) assert.deepEqual(V.missingTargets(cmd, 'other-repo 를 올려요', { cwd: here }), ['shop-app'], cmd);
  }
  assert.deepEqual(V.runDirsOf(`pushd ${O} && npm test && popd && ${G}`, here), ['other-repo', 'shop-app']);
  assert.deepEqual(V.runDirsOf(`echo it\\'s && cd ${O} && ${G}`, here), ['other-repo']);
});

test('기본값(보통 600초, 2분 저절로 거절 창은 -1 = 안 올림): 당번 몫은 슬랙에 안 묻고, 사용자 몫 창은 그대로 바로', async () => {
  boot([600, -1]);
  const q1 = request('Bash', { command: 'pwd', description: '폴더 보기' }, { permission_mode: 'bypassPermissions' });
  await W.processPerms();
  const c1 = W.state().perms[q1.id];
  assert.ok(c1.holdUntil > c1.expires, '저절로 거절되는 창은 끝날 때까지 올리지 않음');
  for (const step of [61000, 60000, 60000]) {
    clock += step;
    await W.processPerms();
  }
  assert.equal(cardOf(q1.id), undefined, '2분 지나도 카드 없음');
  const q2 = request('Edit', { file_path: join(WORK_DIR, 'a.md'), old_string: 'a', new_string: 'b' });
  await W.processPerms();
  const c2 = W.state().perms[q2.id];
  assert.ok(c2.holdUntil > c2.created && c2.holdUntil - c2.created <= 600000 && c2.holdUntil < c2.expires, '보통 창은 10분(창이 그 전에 끝나면 끝나기 조금 전)까지 기다림');
  const q3 = request('Bash', { command: PUSH, description: '올리기' });
  await W.processPerms();
  assert.ok(cardOf(q3.id), '사용자 몫(push)은 기본값에서도 바로');
});

test('당번 탭이 없는 맥(키트 설치본): 범위 안 허용 창도 사용자 몫이라 기다리지 않고 바로 카드', async () => {
  boot([600, -1]);
  setOrca({ worktrees: NAMED(), terminals: [CONDUCTOR, WORKER, NOTIFIER] });
  W.resetDutySeen();
  request('Bash', { command: 'ls -la', description: '폴더 보기' });
  await W.processPerms();
  assert.equal(posts().filter((c) => /폴더 보기|ls -la/.test(JSON.stringify(c.args))).length >= 1, true, '바로 카드');
  const c = Object.values(W.state().perms || {})[0];
  assert.equal(c?.holdUntil, 0);
});

test('작업 끝 검토 고침: 탭 목록을 한 번 못 읽어도 기다림을 굳히지 않고 다음 차례에 다시 봄(30초 넘게 못 읽으면 지금까지처럼 기다림)', async () => {
  boot([600, -1]);
  setOrca({ worktrees: NAMED(), terminals: [CONDUCTOR, WORKER, NOTIFIER], failList: true });
  request('Bash', { command: 'ls -la', description: '폴더 보기' });
  await W.processPerms();
  const c = () => Object.values(W.state().perms || {})[0];
  assert.equal(c()?.holdUntil, undefined, '못 읽은 차례에는 정하지 않음');
  setOrca({ worktrees: NAMED(), terminals: [CONDUCTOR, WORKER, NOTIFIER] });
  await W.processPerms();
  assert.equal(c()?.holdUntil, 0, '다음 차례에 당번 탭이 없음을 보고 바로');
  assert.ok(posts().some((x) => /폴더 보기|ls -la/.test(JSON.stringify(x.args))));
  // 30초 넘게 계속 못 읽으면 지금까지처럼 당번 몫으로 기다림
  boot([600, -1]);
  setOrca({ worktrees: NAMED(), terminals: [CONDUCTOR, WORKER, NOTIFIER], failList: true });
  request('Bash', { command: 'ls -la', description: '폴더 보기' });
  await W.processPerms();
  clock += 31000;
  await W.processPerms();
  assert.ok(c()?.holdUntil > clock, '못 읽은 채 30초가 넘으면 기다림으로');
});
