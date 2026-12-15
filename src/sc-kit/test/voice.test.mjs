// 사용자가 읽는 글의 말투 · 꼴 검사(DESIGN 13)
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, calls, resetSlack, msg, WORKER, WORK_DIR, ROOT, T, NOTIFIER } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const V = await import('../bot/lib/voice.mjs');
const { makeRequest } = await import('../hooks/slack-permission.mjs');
const { P, writeJson } = await import('../bot/lib/store.mjs');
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
// 검사를 켠 sc(다른 시험 파일은 옛 꼴 글로 다른 기능을 보느라 꺼 둠)
async function sc(args, tab = WORKER.handle) {
  let done = false;
  const p = run(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), ...args], { cwd: WORK_DIR, env: { ...process.env, ORCA_TERMINAL_HANDLE: tab, SC_WAIT_MS: '8000', SC_VOICE_CHECK: '1' } }).then(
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

// 기계가 뽑아낸 듯 딱딱하다고 지적받은 슬랙 글과 같은 꼴
const OLD = [
  '**허용 창 슬랙 연결 완료, 설치할지**',
  '- 훅 hooks/slack-permission.mjs 추가함',
  '- settings.json 에 PermissionRequest 등록 필요',
  '- 커밋 4f4470a, 시험 114/114 통과',
  '- 입력 예: {"command": "git push"}',
  '- 추천: 설치',
].join('\n');

test('옛 꼴 글은 막힘: 첫 줄 끝맺음 · 개조식 끝 · 파일 이름 · 해시 · JSON · 영어 이름', () => {
  const { block } = V.checkVoice(OLD, { kind: '결정' });
  const all = block.join('\n');
  for (const w of [/첫 줄/, /함|됨|필요/, /파일 이름|\.mjs/, /4f4470a/, /JSON/, /PermissionRequest/]) assert.match(all, w, String(w));
});

test('틀 예시는 모두 통과하고, 개발 말은 「## 자세한 내용」 아래면 괜찮음', () => {
  for (const [k, t] of Object.entries(V.TEMPLATE)) assert.deepEqual(V.checkVoice(t, { kind: k }).block, [], k);
  const ok = '허용 창도 슬랙에서 받을까요?\n## 바꾸면\n폰에서 바로 눌러요.\n## 추천\n예.\n## 자세한 내용\n- hooks/slack-permission.mjs, 커밋 4f4470a\n- `{"command": "git push"}`';
  assert.deepEqual(V.checkVoice(ok, { kind: '결정' }).block, []);
  assert.deepEqual(V.splitDetail(ok).detail.split('\n')[0], '- hooks/slack-permission.mjs, 커밋 4f4470a');
  // 보이는 부분의 코드 칸은 막음, 「## 자세한 내용」 아래 · 링크만 든 줄은 괜찮음
  assert.match(V.checkVoice('설치를 마쳤어요.\n```\nnode bin/sc.mjs\n```\nhttps://example.com/a', { kind: '끝' }).block.join(), /코드 칸/);
  assert.deepEqual(V.checkVoice('설치를 마쳤어요.\nhttps://example.com/a/b.md\n## 자세한 내용\n```\nnode bin/sc.mjs\n```', { kind: '끝' }).block, []);
});

test('끝맺음: 평서체 · 명사형 · 「~하기」는 막고, 낱말이 원래 그런 꼴이면 통과', () => {
  const bad = ['설치를 마쳤다.', '시험 통과함', '확인 필요', '되돌리기는 그 한 줄 지우기', '저장소 만들기(비공개)', '설정 있음'];
  for (const l of bad) assert.ok(V.endingProblem(l), l);
  const good = ['설치를 마쳤어요.', '올리겠습니다.', '봇이 보내는 알림', '이게 처음', '여기 있는 이야기', 'H1 태그를 고쳤어요', 'GitHub 에 올려요', '결정할 일 하나'];
  for (const l of good) assert.equal(V.endingProblem(l), '', l);
  assert.equal(V.jargonOf('GitHub 에 올려요').length, 0, '널리 쓰는 이름은 통과');
  assert.ok(V.jargonOf('autoBlocks 를 고쳐요').length, 'camelCase 는 개발 말');
  assert.ok(V.jargonOf('~/Agents/slack-conductor 폴더').length, '경로');
  assert.ok(V.jargonOf('--detail-file 로 보내요').length, '옵션');
});

test('결정은 물음표로 끝나는 첫 줄, 첫 줄은 60자 안', () => {
  assert.match(V.checkVoice('허용 창을 슬랙에서 받도록 바꿨어요.\n## 추천\n예.', { kind: '결정' }).block.join(), /\?/);
  assert.match(V.checkVoice(`${'가'.repeat(70)}요.`, { kind: '끝' }).block.join(), /60/);
  assert.match(V.checkVoice('허용 창을 받을까요?\n## 바꾸면\n좋아요.', { kind: '결정' }).warn.join(), /추천/, '추천이 없으면 알리기만');
});

test('승인 명령의 대상(저장소 · 주소)은 쉬운 말 부분에도 있어야 함', () => {
  const cmd = 'gh repo create gagye-team/shop-app --private && git push https://github.com/gagye-team/shop-app.git main';
  assert.deepEqual(V.targetsOf(cmd).sort(), ['github.com', 'gagye-team/shop-app'].sort());
  assert.deepEqual(V.missingTargets(cmd, '개인 GitHub 계정 gagye-team 에 shop-app 저장소를 만들고 올려요(github.com)'), []);
  assert.deepEqual(V.missingTargets(cmd, '개인 GitHub 에 shop-app 저장소를 만들고 올려요(github.com)'), ['gagye-team/shop-app'], '계정 이름이 빠지면 다른 계정에 예를 누를 수 있음');
  assert.deepEqual(V.missingTargets('git push origin main', 'main 에 올리기'), [], '대상 꼴이 없으면 그대로');
});

test('sc 가 어긋난 글은 올리지 않고 고칠 줄 · 쓰는 법을 보임, 진행 글은 알리기만', async () => {
  const r = await sc(['notify', '결정', '--item', '7', '--text', OLD], NOTIFIER.handle);
  assert.notEqual(r.code, 0);
  assert.match(r.err, /읽기 어려운 꼴이라 올리지 않았어요/);
  assert.match(r.err, /쓰는 법: 첫 줄은 무슨 일인지 한 문장/);
  assert.equal(calls('chat.postMessage').length, 0, '아무것도 안 올라감');
  const ok = await sc(['notify', '결정', '--item', '8', '--text', V.TEMPLATE.결정], NOTIFIER.handle);
  assert.equal(ok.code, 0, ok.err);
  const d = calls('chat.postMessage').filter((c) => c.args.thread_ts).at(-1);
  const j = JSON.stringify(d.args.blocks);
  assert.match(j, /자세한 기록은 지휘자가 갖고 있어요/, '자세한 내용은 슬랙에 안 펼침(지휘자 쪽 기록 파일에만)');
  assert.doesNotMatch(j, /경로 · 번호 · 설정 글자는 여기 아래에/);
  assert.doesNotMatch(j, /알림판 8번/);
  // 일 스레드의 결과 · 질문은 막고, 진행은 알리기만
  const m = msg({ text: '꽃집 결제 붙여 줘' });
  await W.onMessage(m);
  await W.deliverOnce();
  await sc(['take', m.ts]);
  const q = await sc(['say', m.ts, '--question', '테스트 키 먼저 씀']);
  assert.notEqual(q.code, 0, '질문은 막힘');
  const pg = await sc(['say', m.ts, '--progress', 'config.json 고치는 중']);
  assert.equal(pg.code, 0, pg.err);
  assert.match(pg.err, /^알림: 진행 글이 사용자\(비개발자\)가 읽기 어려운 꼴이에요/m);
  // 승인: --what 에 명령 글자, 명령 대상이 설명에 없음
  const a1 = await sc(['ask', m.ts, '--what', '`git push` 하기', '--cmd', 'git push origin main']);
  assert.match(a1.err, /--what 에 코드 글자.*git push/);
  const a2 = await sc(['ask', m.ts, '--what', '새 저장소에 올리기', '--cmd', 'gh repo create gagye-team/shop-app --private']);
  assert.match(a2.err, /명령이 닿는 곳 「gagye-team\/shop-app」/);
  const det = join(T, 'ask-detail.md');
  writeFileSync(det, '개인 계정 gagye-team 에 shop-app 저장소를 비공개로 만들어요.\n## 자세한 내용\n- 커밋 4f4470a');
  const a3 = await sc(['ask', m.ts, '--what', '새 저장소 만들기', '--cmd', 'gh repo create gagye-team/shop-app --private', '--detail', det]);
  assert.equal(a3.code, 0, a3.err);
  const card = calls('chat.postMessage').filter((c) => c.args.thread_ts === m.ts).at(-1);
  const cj = JSON.stringify(card.args.blocks);
  assert.match(card.args.blocks[0].text.text, /^<@\w+> \*새 저장소 만들기\*$/, '첫 줄은 --what 굵은 한 문장');
  assert.match(cj, /"markdown","text":"개인 계정 gagye-team 에 shop-app 저장소를 비공개로 만들어요\.\\n\\n승인하면 /, '설명 그대로, 그 끝에 봇이 읽은 일 · 되돌리기 문장(머리말 없이)');
  assert.ok(!cj.includes('4f4470a') && !cj.includes('자세한 내용'), '「## 자세한 내용」 아래는 카드에 안 펼침');
  assert.doesNotMatch(cj, /왜 하나요|되돌릴 수 있나요|답하는 법/);
});

test('승인 생략 모드 허용 창: 훅은 115초만 기다리고, 카드는 2분 막힘을 알리고 8초 일찍 닫힘(실측 I8)', async () => {
  const ENV = { ORCA_TERMINAL_HANDLE: WORKER.handle, CLAUDE_CODE_ENTRYPOINT: 'cli' };
  const inp = (tool, input, mode) => ({ hook_event_name: 'PermissionRequest', session_id: 'sess-1', tool_name: tool, tool_input: input, cwd: WORK_DIR, permission_mode: mode });
  const by = makeRequest(inp('Bash', { command: 'ls', description: '목록 보기' }, 'bypassPermissions'), ENV, clock);
  assert.equal(by.expires - by.created, V.AUTO_WAIT_MS);
  const df = makeRequest(inp('Bash', { command: 'ls' }, 'default'), ENV, clock);
  assert.equal(df.expires - df.created, 29 * 60000, '기본 모드는 7분 넘게 안 막혀서 예전 그대로');
  const ask = makeRequest(inp('AskUserQuestion', { questions: [{ question: '어느 쪽?', header: '고르기', multiSelect: false, options: [{ label: 'A' }, { label: 'B' }] }] }, 'bypassPermissions'), ENV, clock);
  assert.equal(ask.expires - ask.created, 29 * 60000, '질문 창은 150초에도 안 막힘');
  writeJson(join(P.perms(), `${by.id}.json`), by);
  assert.equal(await W.processPerms(), 1);
  const c = W.state().perms[by.id];
  assert.equal(c.auto, true);
  assert.equal(c.expires, by.expires - V.AUTO_MARGIN);
  assert.equal(c.aim, '목록 보기');
  const card = calls('chat.postMessage').filter((x) => x.args.thread_ts).at(-1);
  assert.match(JSON.stringify(card.args.blocks), /Claude Code 가 2분 뒤 저절로 거절해요/);
  // 2분이 지나면 막혔다고 문장으로 닫음
  clock = c.expires + 1000;
  await W.processPerms();
  assert.equal(W.state().perms[by.id].status, 'closed');
  const up = calls('chat.update').filter((x) => x.args.ts === W.state().perms[by.id].cardTs).at(-1);
  assert.match(JSON.stringify(up.args), /2분 안에 답이 없어 닫았어요/);
  assert.match(JSON.stringify(up.args), /Claude Code 가 곧 이 요청을 저절로 거절/);
});

test('검토 고침: 대상은 주소 · repos/ · --repo 안에서도 뽑고 낱말로 비교, 파일 · 가지 이름은 대상 아님, 옮겨 가는 폴더도 대상', () => {
  assert.deepEqual(V.targetsOf('git push https://github.com/evil-org/other-repo.git main').sort(), ['evil-org/other-repo', 'github.com']);
  assert.deepEqual(V.missingTargets('git push https://github.com/evil-org/other-repo.git main', 'github.com 의 내 저장소 shop-app 에 올려요'), ['evil-org/other-repo'], '주소 안 저장소');
  assert.deepEqual(V.targetsOf('gh pr merge https://github.com/evil-org/other-repo/pull/3'), ['github.com', 'evil-org/other-repo']);
  assert.deepEqual(V.targetsOf('gh api -X PUT repos/evil-org/other-repo/pulls/3/merge'), ['evil-org/other-repo'], '세 칸 넘는 repos/ 경로');
  assert.deepEqual(V.targetsOf('gh pr merge 3 --repo evil-org/other-repo --squash'), ['evil-org/other-repo']);
  assert.deepEqual(V.targetsOf('git@github.com:evil-org/other-repo.git').sort(), ['evil-org/other-repo', 'github.com']);
  assert.deepEqual(V.missingTargets('gh repo delete gagye/shop --yes', 'gagye-team 의 저장소 shop-app 을 지워요'), ['gagye/shop'], '다른 낱말 속 글자는 맞다고 보지 않음');
  assert.deepEqual(V.targetsOf('bash scripts/release.sh --prod'), [], '파일 경로는 대상 아님');
  assert.deepEqual(V.targetsOf('git push origin feature/login'), [], '가지 이름은 대상 아님');
  assert.deepEqual(V.targetsOf('curl -X POST https://api.vercel.com/v1/deployments'), ['api.vercel.com'], '코드 저장소가 아닌 주소는 도메인만');
  assert.deepEqual(V.targetsOf('cd /srv/x/other-repo && git push --force', { cwd: '/srv/x/slack' }), ['other-repo'], '명령 안에서 옮겨 가는 폴더');
  assert.deepEqual(V.targetsOf(`cd '/srv/x/slack' && git push`, { cwd: '/srv/x/slack' }), [], '지금 폴더는 대상 아님');
  assert.equal(V.runDirOf(`cd '/srv/x/slack' && cd /srv/x/other-repo && git push`, '/srv/x/slack'), 'other-repo', '카드의 「어느 폴더에서」도 옮겨 간 곳');
  assert.equal(V.runDirOf(`cd '/srv/x/slack' && git push`, '/srv/x/slack'), 'slack');
  // 대상 이름은 개발 말 검사에서 뺌(적으라고 하면서 막지 않게)
  const allow = V.allowOf(V.targetsOf('gh repo create gagye-team/shop_app --private'));
  assert.deepEqual(V.jargonOf('gagye-team 의 shop_app 저장소를 만들어요', allow), []);
  assert.ok(V.jargonOf('gagye-team 의 shop_app 저장소를 만들어요').length, '대상이 아니면 그대로 막음');
});

test('검토 고침: 「 」로 끝나는 단추 이름 · 「할 것: 없음」 칸은 통과, 「## 자세한 내용」으로 시작하면 막음', () => {
  for (const l of ['2. 「설정」 → 「알림」', '3. 「공유하기」', '「다음」', '할 것: 없음', '- 할 것: 앱 권한 누르기', '남은 위험: 없음']) assert.equal(V.endingProblem(l), '', l);
  assert.ok(V.endingProblem('설정을 「다음」으로 바꾸기'), '이름 뒤에 말이 이어지면 그대로 봄');
  assert.match(V.checkVoice('## 자세한 내용\n`run.sh` 를 고쳤음', { kind: '끝' }).block.join(), /위에 무슨 일인지 한 문장/);
  assert.deepEqual(V.checkVoice('## 자세한 내용\n- 기록', { kind: '승인', first: false }).block, [], '승인 설명은 위쪽이 비어도 됨(--what 이 쉬운 말)');
});

test('검토 고침: 할 것 줄은 「## 자세한 내용」 위에(아래가 비어도), 아래에만 있으면 위에 다시 붙임, 대상 검사는 말투 스위치와 상관없이', async () => {
  const r = await sc(['notify', '끝', '--item', '31', '--todo', '슬랙 앱 다시 설치', '--text', '봇을 고쳤어요.\n## 바뀐 것\n글이 읽기 쉬워졌어요.\n## 자세한 내용'], NOTIFIER.handle);
  assert.equal(r.code, 0, r.err);
  const d = calls('chat.postMessage').filter((c) => c.args.thread_ts).at(-1);
  const main = d.args.blocks.find((b) => b.type === 'markdown');
  assert.match(main.text, /할 것: 슬랙 앱 다시 설치/, '보이는 본문에');
  const r2 = await sc(['notify', '끝', '--item', '32', '--todo', '슬랙 앱 다시 설치', '--text', '봇을 고쳤어요.\n## 바뀐 것\n글이 읽기 쉬워졌어요.\n## 자세한 내용\n- 할 것: 슬랙 앱 다시 설치'], NOTIFIER.handle);
  assert.equal(r2.code, 0, r2.err);
  const d2 = calls('chat.postMessage').filter((c) => c.args.thread_ts).at(-1);
  assert.match(d2.args.blocks.find((b) => b.type === 'markdown').text, /할 것: 슬랙 앱 다시 설치/);
  // 말투 검사를 꺼도(시험 스위치) 대상 검사는 함
  let done = false;
  const p = run(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), 'ask', 'new', '--what', '새 저장소 만들기', '--cmd', 'gh repo create gagye-team/shop-app --private'], { cwd: WORK_DIR, env: { ...process.env, ORCA_TERMINAL_HANDLE: WORKER.handle, SC_WAIT_MS: '3000', SC_VOICE_CHECK: '0' } }).then((x) => ({ code: 0, err: x.stderr }), (x) => ({ code: x.code, err: x.stderr }));
  p.finally(() => { done = true; });
  while (!done) { await W.processRequests(); await sleep(40); }
  const a = await p;
  assert.notEqual(a.code, 0);
  assert.match(a.err, /명령이 닿는 곳 「gagye-team\/shop-app」/);
});
