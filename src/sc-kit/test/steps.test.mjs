// 사용자가 직접 할 일 안내 꼴: 전체 그림 → 한 단계씩(쓰는 쪽 기억에만 맡겨져 자꾸 빠져서, 따로 말하지 않아도 봇이 잡게 함).
//   규칙은 전역 asking.md 「사용자에게 할 일을 안내할 때」, 검사는 bot/lib/steps.mjs.
//   작성자 맥에서 실제로 나간 지휘자 글 넷으로 본다(문안 페이지 · 금고 주소만 예시 주소로 바꿈)
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, writeFileSync, mkdirSync, readFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, calls, resetSlack, msg, CONDUCTOR, WORKER, WORK_DIR, ROOT } from './helpers.mjs';
process.env.SC_FOLLOW_CHECK = '1'; // 이 파일은 꼴 검사를 켬(다른 시험은 옛 꼴 글로 다른 기능을 봄)
const W = await import('../bot/worker.mjs');
const S = await import('../bot/lib/steps.mjs');
const TD = await import('../bot/lib/todo.mjs');
const { P, readJson } = await import('../bot/lib/store.mjs');
const run = promisify(execFile);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const BT = '`'.repeat(3);

let clock = Date.now();
globalThis.__scNow = () => clock;
beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  W.init();
  resetSlack();
  setOrca();
  clock = Math.max(Date.now(), clock + 120000); // 지휘자 탭 기억은 1분에 한 번 새로 봄
});
async function sc(args, tab = WORKER.handle) {
  let done = false;
  const cwd = { [CONDUCTOR.handle]: CONDUCTOR.worktreePath }[tab] || WORK_DIR;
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
const posts = () => calls('chat.postMessage');
const said = (re) => posts().filter((c) => re.test(JSON.stringify(c.args.blocks || []) + (c.args.text || '')));
async function work(text = 'Statbox 키 연결 준비해 줘') {
  const m = msg({ text });
  await W.onMessage(m);
  await W.deliverOnce();
  assert.equal((await sc(['take', m.ts])).code, 0);
  return m;
}
const file = (name, text) => {
  const p = join(process.env.SC_HOME, `${name}.md`);
  writeFileSync(p, text);
  return p;
};
const logText = () => (existsSync(P.log()) ? readFileSync(P.log(), 'utf8') : '');

// 블로그 마크업 스레드의 마지막 지휘자 답: 통과해야 함
const BLOG_LAST = [
  '**바로 위 글의 처리 순서를 그대로 따라 하실 수 있게 다시 적어요(5분).**',
  '',
  '전체 그림: 승인 카드 누르기 → 예시 앱 쪽에 문안과 파일 보내기 → 개발팀에 리뷰 부탁 보내기. 다 하면 두 레포에 스킬을 넣는 PR 이 리뷰로 넘어가요.',
  '',
  '1. 승인 카드 누르기',
  '   - 위치: 이 스레드 위쪽의 승인 카드(블로그 스킬 PR 에 다듬은 점검 기준 올리기)에서 「승인」 단추를 눌러 주세요.',
  '   - 왜: 누르면 오늘 고친 판이 플랫폼 리모트 PR 에 올라가요. 안 누르면 개발팀이 고치기 전 판을 리뷰하게 돼요.',
  '2. 예시 앱 쪽에 보내기',
  '   - 아래 문안 페이지를 열고 첫째 칸의 「문안 복사」를 눌러 주세요.',
  'https://claude.ai/artifact/seo-markup-copy',
  '   - 페이지 맨 위에 적힌 받는 분(예시 앱 프론트 레포에 가장 많이 커밋한 분)의 슬랙 DM 에 붙여 넣고, 아래 파일을 같은 DM 에 첨부해서 보내 주세요.',
  BT,
  '~/Downloads/seo-markup-skill-demo-app.patch',
  BT,
  '   - 왜: 우리 계정은 그 레포에 쓸 권한이 없어서, 그쪽 Claude Code 가 이 파일로 PR 을 만들어요.',
  '3. 개발팀에 리뷰 부탁 보내기',
  '   - 같은 페이지 둘째 칸의 「문안 복사」를 눌러, 페이지에 적힌 받는 곳(플랫폼 리모트 클로드 설정 폴더 주인 DM 이나 플랫폼 개발 채널)에 보내 주세요.',
  '   - 왜: 클로드 설정 폴더를 건드리는 PR 이라 그 폴더 주인 리뷰가 있어야 머지돼요.',
  '',
  '끝나면 여기에 「보냈어」라고만 남겨 주세요. PR 에 올라갔는지와 검사 통과는 제가 확인하고, 두 PR 의 리뷰 · 머지도 지켜보다 알려 드릴게요.',
].join('\n');

// Statbox 스레드의 첫 지휘자 답: 열 주소 · 누를 단추 없이 흐려 사용자가 더 자세히 다시 물음. 걸려야 함
const TOOLKEY_FIRST = [
  '> 아레프스 우리 결제하지 않았어? 연결키 발급해줘? 설명해줘',
  '',
  '**결제는 돼 있어요(Lite 월결제). 연결 키는 만들어 주시면 좋아요. 추가 돈은 들지 않아요.**',
  '',
  '- 지금 상태: Statbox 는 월결제로 쓰고 있어요. 그런데 우리 시스템과는 아직 연결 키 없이 「Statbox 화면에서 표를 내려받아 올리는」 길만 있어요. 그 파일도 아직 안 올라가서 서비스 페이지의 Statbox 칸이 비어 있었어요.',
  '- 키를 만들면 달라지는 것: 매주 저절로 사이트 전체와 사업군별 검색어 100줄씩을 받아요. 서비스 페이지의 Statbox 검색어 · 검색 의도 칸이 손 안 대고 채워지고, 접히는 정보형 검색어도 더 정확해져요.',
  '- 추천은 예예요. 키 값은 제가 보거나 옮기지 않는 규칙이라 두 단계는 직접 해 주셔야 해요.',
  '',
  '직접 하실 것(5분)',
  '1. Statbox 에 로그인해서 계정 설정의 API keys 화면에서 새 키를 만들어 주세요. 이름은 site-ops 로 해 두면 나중에 알아보기 쉬워요.',
  '2. 지난번 크론 시크릿을 넣으셨던 베타 금고에, 아래 이름으로 그 키를 넣어 주세요.',
  BT,
  'TOOLKEY_API_KEY',
  BT,
  '3. 「넣었어」라고만 남겨 주세요. 그다음 연결 켜기와 첫 받기, 서비스 페이지 칸 확인은 제가 해요.',
  '',
  '- 키를 만들기 전에 지금 바로 채우고 싶으시면, Statbox 에서 내려받은 검색어 표를 측정 입력 › 도구 검색어 신호에 올려도 돼요.',
].join('\n');

// 같은 스레드 둘째 답(「더 자세히 하나씩 링크도 주고 그대로 따라하면 되게」 뒤): 8단계를 다 자세히 씀. 첫 단계에 왜만 빠짐
const TOOLKEY_SECOND = [
  '> 더 자세히 하나씩 링크도 주고 그대로 따라하면 되게 알려줘',
  '',
  '**Statbox 키 만들기부터 넣기까지, 순서대로 따라 하시면 돼요(10분).**',
  '',
  '전체 그림: Statbox 에서 키 만들기 → 키 복사 → 블로그 시스템 금고(베타)에 넣기 → 베타에 적용 → 저한테 「넣었어」',
  '',
  '1. Statbox 에 로그인된 브라우저에서 아래 주소를 열어 주세요. 계정 설정의 API keys 화면이에요.',
  BT,
  'https://app.ahrefs.com/account/api-keys',
  BT,
  '   - 이 화면은 워크스페이스 주인이나 관리자만 보여요. 결제하신 계정으로 들어가시면 돼요.',
  '2. 새 API 키 만들기 단추를 누르고, 이름은 아래처럼 적어 주세요. 나중에 무엇에 쓰는 키인지 알아보기 쉬워요.',
  BT,
  'site-ops',
  BT,
  '3. 같은 화면에 키마다 한 달 쓸 양을 막는 칸이 보이면 아래 숫자를 넣어 주세요. 칸이 안 보이면 넘어가셔도 돼요.',
  BT,
  '50000',
  BT,
  '4. 만들어진 키 값을 복사해 주세요. 슬랙 · 메모 · 채팅에는 붙이지 말고 바로 다음 단계 금고에만 넣어 주세요.',
  '5. 크론 시크릿을 넣으셨던 그 금고에서 블로그 앱을 열어 주세요.',
  BT,
  'https://vault.example.com/apps/site-ops',
  BT,
  '6. 베타 쪽에 새 값을 하나 더하고, 이름 칸에는 아래를 그대로, 값 칸에는 4번에서 복사한 키를 넣고 저장해 주세요.',
  BT,
  'TOOLKEY_API_KEY',
  BT,
  '7. 「베타 서버에 적용」을 눌러 주세요(1~2분). 「운영 서버에 적용」은 운영을 다시 배포하는 단추라 누르지 마세요.',
  '8. 여기에 「넣었어」라고만 남겨 주세요.',
  '',
  '그다음은 제가 해요',
  '- 연결을 켜고 첫 받기를 돌려요. 서비스 페이지의 Statbox 칸이 채워지는지 확인해서 알려 드릴게요.',
].join('\n');

// 블로그 스레드에서 사용자가 한꺼번에 달라고 한 뒤의 처리 순서 글: 전체 그림 · 끝나면 남길 말이 없어 바로 다음에 BLOG_LAST 로 다시 올림. 걸려야 함
const BLOG_ORDER = [
  '> 완료되면 1. 예시 앱 설치 파일 2. 예시 앱 문안 3. 개발팀 문안 최종 알려 줘. 한 번에 처리할게',
  '',
  '**다 됐어요. 아래 세 가지가 최종이고, 순서대로 한 번에 처리하시면 돼요.**',
  '',
  '처리 순서',
  '1. 이 스레드 위쪽의 승인 카드(블로그 스킬 PR 에 다듬은 판 올리기)를 눌러 주세요. 누르면 오늘 더한 고침까지 PR 에 같이 올라가요.',
  '2. 예시 앱 문안을 보내면서 설치 파일을 같은 DM 에 첨부해 주세요.',
  '3. 개발팀 문안을 보내 주세요.',
  '',
  '세 가지',
  '- 1. 예시 앱 설치 파일: 다운로드 폴더의 아래 파일이에요.',
  BT,
  '~/Downloads/seo-markup-skill-demo-app.patch',
  BT,
  '- 2. 예시 앱 문안: 아래 페이지의 첫째 문안이에요.',
  '- 3. 개발팀 문안: 같은 페이지의 둘째 문안이에요.',
  'https://claude.ai/artifact/seo-markup-copy',
].join('\n');

const miss = (text, opts = { cond: true, kind: '답' }) => S.stepsCheck(text, opts).map((x) => x.miss);

test('오늘 나간 글 넷: 블로그 마지막 답은 통과, Statbox 첫 답 · 블로그 처리 순서 글은 빠진 것 한 줄 · 고친 예 한 줄로 돌려줌, Statbox 둘째 답은 왜만 더하면 통과', () => {
  assert.deepEqual(miss(BLOG_LAST), [[]], '블로그 마지막 답');
  assert.equal(S.stepsGap(BLOG_LAST, { cond: true, kind: '답' }), '');
  assert.deepEqual(miss(TOOLKEY_FIRST), [['전체 그림', '위치']], 'Statbox 첫 답: 「계정 설정의 API keys 화면」은 열 주소 · 단추가 아님');
  const g = S.stepsGap(TOOLKEY_FIRST, { cond: true, kind: '답' });
  assert.match(g, /「Statbox 에 로그인해서 계정 설정의[^」]*…」부터 3단계/);
  // 돌려주는 글은 빠진 것 한 줄 + 고친 예 한 줄
  assert.match(g, /^사용자 할 일 안내\(.*\)에 전체 그림 줄 · 1단계 위치가 빠져 안 올렸어요\. 헛걸림이면 --steps-ok "<까닭>"\n고친 예: 단계 앞에 「전체 그림: <1단계 이름> → <2단계 이름> → <3단계 이름>」, 1단계 아래 「- 위치: <https 주소 · 앱 화면>에서 「<단추 이름>」」$/);
  assert.equal(g.split('\n').length, 2);
  assert.match(g, /--steps-ok "<까닭>"/);
  assert.deepEqual(miss(BLOG_ORDER), [['전체 그림', '끝나면 남길 말']], '블로그 처리 순서: 「세 가지가 최종이고,」는 전체 그림이 아님');
  // 둘째 단계 뒤를 다 자세히 써도 막지 않음(다 한꺼번에 달라는 때), 첫 단계 왜만 봄
  assert.deepEqual(miss(TOOLKEY_SECOND), [['왜']]);
  const fixed = TOOLKEY_SECOND.replace('   - 이 화면은', '   - 왜: 키가 있어야 매주 저절로 검색어를 받아요. 안 만들면 Statbox 칸이 계속 비어요.\n   - 이 화면은');
  assert.equal(S.stepsGap(fixed, { cond: true, kind: '답' }), '');
  // 그대로 따라 쓰면 되는 꼴 두 가지는 스스로 통과
  assert.equal(S.stepsGap(S.STEPS_SHAPE, { cond: true }), '');
  assert.deepEqual(TD.todoGaps(TD.TODO_SHAPE), []);
});

test('안 잡는 것: 고르는 목록 · 답 목록 · 우리 순서 · 인용 · 번호 없는 불릿 · 일하는 탭의 자세한 내용, 한 단계는 전체 그림 없이, 끝 말만 든 마지막 단계는 단계로 안 셈', () => {
  const none = (t, why, opts) => assert.deepEqual(S.stepsCheck(t, opts || { cond: true, kind: '답' }), [], why);
  none('**정해 주실 것이 둘이에요.**\n\n정해 주실 것\n1. 오래 쉬는 작업 칸 넷을 닫고 정리할까요? 추천은 「예」예요.\n2. 녹음 변환본을 지우게 할까요? 추천은 「예」예요.', '고르는 목록(주간 검토)');
  none('**셋 다 답할게요.**\n\n1. 시맨틱 HTML: 맞아요, 다 봐요.\n2. 기존 페이지: 네, 「이 페이지 블로그 점검해 줘」 하면 켜져요.\n3. 타깃 검색어: 지금은 안 이어져 있어요.', '답 목록');
  none('**제가 할 순서예요.**\n\n1. 연결을 켜요.\n2. 첫 받기를 돌려요.', '우리 쪽 순서(부탁 말 없음)');
  none('> 1. 키 만들어 주세요\n> 2. 금고에 넣어 주세요\n\n**그대로 할게요.**', '사용자 글 인용');
  none('**하실 일**\n- 금고에 키를 넣어 주세요.\n- 「했어」라고 남겨 주세요.', '번호 없는 불릿은 안 봄');
  none('**고쳤어요.**\n\n## 자세한 내용\n1. 터미널을 열어 주세요.\n2. 아래를 붙여 넣어 주세요.', '일하는 탭 글의 자세한 내용(슬랙에 안 보임)', { cond: false, kind: 'result' });
  assert.deepEqual(miss('**고쳤어요.**\n\n## 자세한 내용\n1. 터미널을 열어 주세요.\n2. 아래를 붙여 넣어 주세요.'), [['전체 그림', '위치', '왜', '끝나면 남길 말']], '지휘자 글은 자세한 내용도 슬랙에 보여서 봄');
  // 한 단계 + 끝 말 단계: 전체 그림은 안 봄
  assert.deepEqual(miss('**키를 넣어 주세요.**\n\n1. 금고 「베타」 탭에서 「서버에 적용」을 눌러 주세요. 왜: 저장만 하면 서버에 안 들어가요.\n2. 끝나면 이 스레드에 「했어」라고 써 주세요.'), [[]]);
  // 「가능하면 23시 전에요」는 왜가 아님(메일건 글)
  assert.deepEqual(miss('**로그인해 주세요.**\n\n1. Aside 에서 메일건에 로그인하고 「운영 서버에 적용」을 눌러 주세요. 가능하면 23시 전에요.\n2. 끝나면 이 스레드에 「했어」라고 써 주세요.'), [['왜']]);
  // 할 일 알림은 「했어요」 단추가 끝나면 남길 말을 대신(단추를 끄면 글에 있어야)
  const todo = '**키를 넣어 주세요.**\n\n1. 금고 「베타」 탭에서 「서버에 적용」을 눌러요. 왜: 저장만 하면 서버에 안 들어가요.';
  assert.deepEqual(S.stepsCheck(todo, { kind: '할 일', doneButton: true }).map((x) => x.miss), [[]]);
  assert.deepEqual(S.stepsCheck(todo, { kind: '할 일', doneButton: false }).map((x) => x.miss), [['끝나면 남길 말']]);
  // 우회 까닭 꼴
  assert.match(S.stepsOkProblem(''), /까닭을 한 줄로/);
  assert.match(S.stepsOkProblem('가'.repeat(101)), /100자 안 한 줄/);
  assert.equal(S.stepsOkProblem('사용자가 단계 이름만 달라고 함'), '');
});

test('sc: 지휘자 답 · 결과 · 메모 · pass --as · 승인 설명은 꼴이 아니면 올리지 않고 빠진 것을 돌려줌, --steps-ok 는 넘기고 봇 기록에 남김', async () => {
  const m = await work();
  // 지휘자 답(알림판)
  const bad = await sc(['notify', '답', '--thread', m.ts, '--text', TOOLKEY_FIRST], CONDUCTOR.handle);
  assert.notEqual(bad.code, 0);
  assert.match(bad.err, /전체 그림 줄 · 1단계 위치가 빠져/);
  assert.match(bad.err, /빠져 안 올렸어요[^\n]*\n고친 예: /);
  assert.ok(bad.err.trim().split('\n').length <= 3, bad.err);
  assert.equal(said(/Statbox 에 로그인해서/).length, 0, '슬랙에 안 올라감');
  const good = await sc(['notify', '답', '--thread', m.ts, '--text', BLOG_LAST], CONDUCTOR.handle);
  assert.equal(good.code, 0, good.err);
  assert.equal(said(/승인 카드 누르기/).length, 1);
  // 결과 · 메모(지휘자 탭 글은 슬랙에 올라감)
  const r = await sc(['say', m.ts, '--result', file('r1', BLOG_ORDER)], CONDUCTOR.handle);
  assert.notEqual(r.code, 0);
  assert.match(r.err, /전체 그림 줄.*다 하면 누를 단추 안내/);
  const n = await sc(['say', m.ts, '--note', TOOLKEY_FIRST], CONDUCTOR.handle);
  assert.notEqual(n.code, 0);
  assert.match(n.err, /1단계 위치가 빠져/);
  // 우회: 까닭 없음 · 긴 까닭은 실패, 까닭이 있으면 올리고 봇 기록 · 올린 글 파일에 남김
  assert.match((await sc(['notify', '답', '--thread', m.ts, '--text', TOOLKEY_FIRST, '--steps-ok', ' '], CONDUCTOR.handle)).err, /까닭을 한 줄로/);
  assert.match((await sc(['notify', '답', '--thread', m.ts, '--text', TOOLKEY_FIRST, '--steps-ok', '가'.repeat(120)], CONDUCTOR.handle)).err, /100자 안 한 줄/);
  const ok = await sc(['notify', '답', '--thread', m.ts, '--text', TOOLKEY_FIRST, '--steps-ok', '사용자가 단계 이름만 먼저 달라고 함'], CONDUCTOR.handle);
  assert.equal(ok.code, 0, ok.err);
  assert.match(ok.err, /할 일 안내 꼴 검사\(전체 그림 → 한 단계씩\)를 넘겼어요\(--steps-ok 「사용자가 단계 이름만 먼저 달라고 함」\)/);
  assert.equal(said(/Statbox 에 로그인해서/).length, 1, '넘긴 글은 올라감');
  assert.match(logText(), /할 일 안내 꼴 검사 넘김\(--steps-ok\) [0-9a-f]{10} 답: 사용자가 단계 이름만 먼저 달라고 함/);
  assert.equal(logText().match(/할 일 안내 꼴 검사 넘김/g).length, 1, '기록은 한 번');
  // 일하는 탭 결과를 지휘자가 다시 쓴 글(pass --as)
  const held = await sc(['say', m.ts, '--result', file('w1', '**Statbox 연결 준비를 마쳤어요.**\n- 키만 넣으면 돼요.')]);
  assert.equal(held.code, 0, held.err);
  const rid = (held.out.match(/: ([0-9a-f]{10})\s*$/m) || [])[1];
  assert.ok(rid, held.out);
  const pb = await sc(['pass', m.ts, rid, '--as', file('as1', TOOLKEY_FIRST)], CONDUCTOR.handle);
  assert.notEqual(pb.code, 0);
  assert.match(pb.err, /지휘자 글: 사용자 할 일 안내/);
  const pg = await sc(['pass', m.ts, rid, '--as', file('as2', BLOG_LAST)], CONDUCTOR.handle);
  assert.equal(pg.code, 0, pg.err);
  // 승인 설명(카드 단추가 끝나면 남길 말을 대신)
  const steps = '**승인 전에 해 주실 것**\n\n1. 금고에 키를 넣어 주세요.\n2. 베타 서버에 적용해 주세요.\n';
  const ab = await sc(['ask', m.ts, '--what', '베타에 Statbox 연결 켜기', '--detail', file('d1', steps)]);
  assert.notEqual(ab.code, 0);
  assert.match(ab.err, /승인 설명: 사용자 할 일 안내/);
  assert.doesNotMatch(ab.err, /다 하면 누를 단추 안내\(/, '카드 단추가 대신');
  const ao = await sc(['ask', m.ts, '--what', '베타에 Statbox 연결 켜기', '--detail', file('d2', steps), '--steps-ok', '단계는 참고로만 적음']);
  assert.equal(ao.code, 0, ao.err);
  const id = ao.out.match(/승인 요청 ([0-9a-f]{10})/)[1];
  assert.equal((readJson(join(P.requests(), `${id}.json`)) || readJson(join(P.requestsDone(), `${id}.json`))).stepsOk, '단계는 참고로만 적음', '승인 요청 기록에 남음');
});

test('봇도 다시 봄: sc 를 거치지 않은 지휘자 답 · 결과 파일도 꼴이 아니면 올리지 않고 닫음, --steps-ok 가 적힌 것은 기록하고 올림', async () => {
  const m = await work();
  mkdirSync(P.outbox(), { recursive: true });
  const t0 = Date.now();
  writeFileSync(join(P.outbox(), `${t0}-bbbbbbbb01.json`), JSON.stringify({ id: 'bbbbbbbb01', kind: 'notice', notice: '답', thread: m.ts, text: TOOLKEY_FIRST, tab: CONDUCTOR.handle, cwd: CONDUCTOR.worktreePath, created: t0 }));
  writeFileSync(join(P.outbox(), `${t0 + 1}-bbbbbbbb02.json`), JSON.stringify({ id: 'bbbbbbbb02', kind: 'say', sort: 'result', thread: m.ts, body: BLOG_ORDER, tab: CONDUCTOR.handle, cwd: CONDUCTOR.worktreePath, created: t0 }));
  writeFileSync(join(P.outbox(), `${t0 + 2}-bbbbbbbb03.json`), JSON.stringify({ id: 'bbbbbbbb03', kind: 'notice', notice: '답', thread: m.ts, text: TOOLKEY_FIRST.replace('결제는 돼 있어요', '결제는 이미 돼 있어요'), stepsOk: '시험: 넘김 기록', tab: CONDUCTOR.handle, cwd: CONDUCTOR.worktreePath, created: t0 }));
  for (let i = 0; i < 4; i++) {
    await W.processOutbox();
    await W.deliverOnce();
    clock += 61000;
  }
  assert.match(readJson(join(P.outboxFailed(), 'bbbbbbbb01.json')).error, /전체 그림 줄 · 1단계 위치가 빠져[^\n]*\n\s*고친 예: 단계 앞에 「전체 그림:/);
  assert.match(readJson(join(P.outboxFailed(), 'bbbbbbbb02.json')).error, /다 하면 누를 단추 안내/);
  const done = readJson(join(P.outboxDone(), 'bbbbbbbb03.json'));
  assert.ok(done && !done.error, JSON.stringify(done));
  assert.equal(done.stepsOk, '시험: 넘김 기록', '올린 글 파일에도 까닭이 남음');
  assert.match(logText(), /할 일 안내 꼴 검사 넘김\(--steps-ok\) bbbbbbbb03 답: 시험: 넘김 기록/);
  assert.equal(said(/결제는 이미 돼 있어요/).length, 1);
  assert.equal(said(/결제는 돼 있어요|처리 순서/).length, 0);
});

test('작업 끝 검토: 「없어요」 머리 · 우리가 한 일 · 슬랙 단추 설명은 할 일이 아님, 주소 속 「?」는 고르는 목록이 아님, 하위 번호 목록 · 「2단계 인증」 줄, 긴 줄', () => {
  const none = (t, why, opts) => assert.deepEqual(S.stepsCheck(t, opts || { cond: true, kind: '답' }), [], why);
  none('**배포를 마쳤어요.**\n- 직접 하실 일은 없어요.\n1. 알림 꼴을 고쳤어요.\n2. 기록을 남겨요.', '결과 글이 권하는 「직접 하실 일은 없어요」', { cond: false, kind: 'result' });
  none('**고쳤어요.**\n아래 순서대로 고쳤어요.\n1. 알림 꼴을 고쳤어요.\n2. 기록을 남겨요.', '우리가 한 순서');
  none('**정리했어요.**\n처리 순서\n1. 받은 글을 모아요.\n2. 기록을 남겨요.', '부탁 말 없는 처리 순서');
  none('**오늘 할까요?**\n1. 오늘 하기: 「예」를 눌러 주세요.\n2. 내일 하기: 「아니오」를 눌러 주세요.', '예 · 아니오 단추 설명', { cond: true, kind: 'question' });
  none('**어느 쪽으로 갈까요?**\n1. 빠른 길: 「빠른 길」을 골라 주세요.\n2. 안전한 길: 「안전한 길」을 골라 주세요.', '고르기 단추 설명', { cond: true, kind: 'question', buttons: ['빠른 길', '안전한 길'] });
  assert.deepEqual(miss('**키를 만들어 주세요.**\n\n직접 하실 것\n1. https://app.ahrefs.com/account/api-keys?tab=new 에서 키를 만들어 주세요.\n2. 금고에 넣어 주세요.'), [['전체 그림', '왜', '끝나면 남길 말']], '주소 속 「?」');
  assert.deepEqual(S.stepsCheck('**키를 넣어 주세요.**\n\n전체 그림: 키 만들기 → 금고에 넣기\n1. 키를 만들어 주세요.\n   1. https://app.ahrefs.com/account/api-keys 를 열어요.\n   2. 「Create key」를 눌러요. 왜: 키가 있어야 받기가 돌아요.\n2. 금고에 넣어 주세요.\n\n끝나면 「했어」라고 남겨 주세요.', { cond: true }).map((x) => [x.n, x.miss]), [[2, []]], '하위 번호 목록은 첫 단계 몸');
  assert.deepEqual(S.stepsCheck('**로그인해 주세요.**\n\n1. 「GitHub」 앱에서 「Approve」를 눌러 주세요. 안 누르면 15분 뒤 끝나요.\n2단계 인증 코드는 폰 앱에 떠요.\n\n끝나면 「했어」라고 남겨 주세요.', { cond: true }).map((x) => [x.n, x.miss]), [[1, []]], '「2단계 인증」은 단계가 아님');
  // 해요체 단계라도 끝 말 단계(「이 스레드에서 「했어요」를 눌러요」)가 있으면 사용자 할 일(봇 초대 질문)
  assert.deepEqual(S.stepsCheck('**채널에 봇을 다시 초대해 주세요.**\n\n- 키가 바뀌며 봇이 채널에서 빠졌어요.\n- 비공개 채널이라 채널에 있는 분만 초대할 수 있어요.\n\n1. 슬랙에서 「주간 보고」 채널을 열어요.\n2. 입력창에 아래 한 줄을 쓰고 보내요.\n3. 이 스레드에서 「했어요」를 눌러요.', { cond: true, kind: 'question' }).map((x) => x.miss), [['전체 그림', '왜']]);
  // 바깥 불릿 아래 들여 쓴 번호 목록은 바깥 다음 불릿에서 끝남(「다른 팀이 줄 것 두 가지」 글)
  none('**인증값 정리예요.**\n- 다른 팀이 우리에게 줄 것은 두 가지예요.\n  1. 그 키의 sha256 해시\n  2. API 를 부를 서버의 고정 IP\n- 배포가 끝나면 고친 문안을 드릴 테니 그 판으로 보내 주세요.', '받을 것 목록');
  const t0 = Date.now();
  S.stepsCheck(`1단계:${'가'.repeat(29000)}\n1. 키를 넣어 주세요.\n2. 금고에 넣어 주세요.`, { cond: true });
  assert.ok(Date.now() - t0 < 100, '쉼표 없는 긴 「단계:」 줄도 빨리');
});

test('작업 끝 검토: 워커는 승인 요청 · 목표 첫 글 파일도 다시 보고, 파일에 「기록했음」을 적어도 기록은 봇 상태로, 비밀값 꼴 까닭은 넘기지 않음', async () => {
  const m = await work();
  mkdirSync(P.requests(), { recursive: true });
  mkdirSync(P.outbox(), { recursive: true });
  const t0 = Date.now();
  const steps = '**승인 전에 해 주실 것**\n\n1. 금고에 키를 넣어 주세요.\n2. 베타 서버에 적용해 주세요.';
  writeFileSync(join(P.requests(), 'cccccccc01.json'), JSON.stringify({ id: 'cccccccc01', status: 'pending', thread: m.ts, tab: WORKER.handle, what: '베타에 Statbox 연결 켜기', cmd: '', created: t0, expires: t0 + 3600000, detail: steps }));
  writeFileSync(join(P.outbox(), `${t0}-cccccccc02.json`), JSON.stringify({ id: 'cccccccc02', kind: 'notice', notice: '답', thread: m.ts, text: TOOLKEY_FIRST.replace('결제는 돼 있어요', '결제는 늘 돼 있어요'), stepsOk: '기록 없이 넘기기', stepsOkLogged: true, tab: CONDUCTOR.handle, cwd: CONDUCTOR.worktreePath, created: t0 }));
  writeFileSync(join(P.outbox(), `${t0 + 1}-cccccccc03.json`), JSON.stringify({ id: 'cccccccc03', kind: 'notice', notice: '답', thread: m.ts, text: TOOLKEY_FIRST, stepsOk: ['xox', 'b-111111111111-222222222222-abcdefghijklmnopqrstuvwx'].join(''), tab: CONDUCTOR.handle, cwd: CONDUCTOR.worktreePath, created: t0 }));
  writeFileSync(join(P.outbox(), `${t0 + 2}-cccccccc04.json`), JSON.stringify({ id: 'cccccccc04', kind: 'goal', op: 'new', topic: 'Statbox 연결', text: TOOLKEY_FIRST, tab: CONDUCTOR.handle, cwd: CONDUCTOR.worktreePath, created: t0 }));
  for (let i = 0; i < 4; i++) {
    await W.processRequests();
    await W.processOutbox();
    await W.deliverOnce();
    clock += 61000;
  }
  assert.match(readJson(join(P.requestsDone(), 'cccccccc01.json')).error, /전체 그림 줄/);
  assert.match(logText(), /할 일 안내 꼴 검사 넘김\(--steps-ok\) cccccccc02 답: 기록 없이 넘기기/, '파일의 stepsOkLogged 는 믿지 않음');
  assert.match(readJson(join(P.outboxFailed(), 'cccccccc03.json')).error, /1단계 위치가 빠져/, '비밀값 꼴 까닭은 넘김이 아님');
  assert.doesNotMatch(logText(), /xoxb-/, '까닭의 토큰이 기록에 안 남음');
  assert.match(readJson(join(P.outboxFailed(), 'cccccccc04.json')).error, /전체 그림 줄/, '목표 첫 글');
  assert.equal(said(/Statbox 연결/).length, 0, '목표 스레드도 안 열림');
});

test('둘째 검토: 기능 설명 속 끝 말 · 자세한 내용 속 한 일은 할 일 아님, 「바꿨으니 직접 하실 일」은 할 일, 「누르세요 · 로 답해」 단추 설명, 「1단계:」 아래 하위 목록 · 탭 들여 쓰기, 「정하실 것」 목록', () => {
  const none = (t, why, opts) => assert.deepEqual(S.stepsCheck(t, opts || { cond: true, kind: '답' }), [], why);
  none('**배포 알림을 붙였어요.**\n\n제가 한 것\n1. 배포가 끝나면 슬랙으로 알려 주는 알림을 붙였어요.\n2. 시험 318개를 돌렸어요.', '「알려 주는 알림」은 기능 설명', { cond: true, kind: 'result' });
  none('**바꿨어요.**\n\n1. 승인 카드를 누르면 봇이 이 스레드에 「했어요」라고 남겨 주게 바꿨어요.\n2. 시험을 돌렸어요.', '「남겨 주게 바꿨어요」');
  const q = ['**폰에서 「Approve」를 눌러 주세요.**', '', '1. 폰 「GitHub」 앱 알림에서 「Approve」를 눌러요. 안 누르면 15분 뒤 끝나요.', '', '## 자세한 내용', '지금까지 한 것', '1. 브랜치 feat/x 를 올렸어요.', '2. 시험 318개를 돌렸어요.'].join('\n');
  assert.deepEqual(S.stepsCheck(q, { cond: true, kind: 'question', doneButton: true, buttons: ['했어요', '막혔어요'] }).map((x) => [x.n, x.miss]), [[1, []]], '자세한 내용 속 한 일 목록은 안 봄');
  for (const h of ['키를 바꿨으니 이제 직접 하실 일이에요', '어려운 건 없는데 직접 하실 일이에요', '로그인은 필요 없고 직접 하실 일만 있어요']) {
    assert.deepEqual(miss(`**키를 넣어 주세요.**\n\n${h}\n1. 「터미널」 앱을 열어요.\n2. 한 줄을 붙여 넣어요.`), [['전체 그림', '왜', '끝나면 남길 말']], h);
  }
  none('**오늘 할까요?**\n1. 오늘 하기: 「예」를 누르세요.\n2. 내일 하기: 「아니오」를 누르세요.', '누르세요', { cond: true, kind: 'question', buttons: ['예', '아니오'] });
  none('**오늘 할까요?**\n1. 오늘 하기: 「예」로 답해 주세요.\n2. 내일 하기: 「아니오」로 답해 주세요.', '로 답해 주세요', { cond: true, kind: 'question' });
  const sub = (outer, ind) => `**키를 넣어 주세요.**\n\n전체 그림: 키 만들기 → 금고에 넣기\n${outer(1)} 키를 만들어 주세요.\n${ind}1. https://app.ahrefs.com/account/api-keys 를 열어요.\n${ind}2. 「Create key」를 눌러요. 왜: 키가 있어야 받기가 돌아요.\n${outer(2)} 금고에 넣어 주세요.\n\n끝나면 「했어」라고 남겨 주세요.`;
  assert.deepEqual(S.stepsCheck(sub((n) => `${n}단계:`, '   '), { cond: true }).map((x) => [x.n, x.miss]), [[2, []]], '「1단계:」 아래 빈칸 셋');
  assert.deepEqual(S.stepsCheck(sub((n) => `${n}.`, '  '), { cond: true }).map((x) => [x.n, x.miss]), [[2, []]], '「1.」 아래 빈칸 둘');
  assert.deepEqual(S.stepsCheck('**키를 넣어 주세요.**\n- 직접 하실 것\n  1. 키를 만들어 주세요.\n\t위치: https://app.ahrefs.com/account/api-keys 왜: 키가 있어야 받기가 돌아요.\n\n끝나면 「했어」라고 남겨 주세요.', { cond: true }).map((x) => [x.n, x.miss]), [[1, []]], '탭으로 들여 쓴 몸');
  none('**정하실 것이 셋 있어요. 셋 다 추천대로면 「추천대로」만 눌러 주세요.**\n\n1. 광고 캠페인 8개를 누가 이어 맡을지 정해요.\n- 추천: 한 명에게 묶어 넘겨요.\n\n2. 권한자가 없던 캠페인 4개의 주인을 정해요.', '정하실 것(질문)', { cond: true, kind: 'question' });
  // 「「했어」라고 하시면」도 끝 말 부탁(베타 써 보기 글)
  assert.deepEqual(miss('**베타 써 보실 때(급하지 않음):** 타깃 고르기 → 초안 보기, 두 단계예요.\n1단계: 아래 주소에 들어가 「역할 바꾸기」에서 「관리자」를 골라요.\nhttps://seo.example.com/c/demo\n- 하시고 「했어」라고 하시면 다음 단계를 알려 드려요.', { cond: false, kind: 'result' }), [['왜']]);
});

// 키트판: 윈도우에서 쓴 글(줄바꿈 CRLF)과 한글 · 빈칸이 든 폴더의 글 파일도 맥과 같은 판정(받는 PC 가 윈도우여도 같은 검사)
test('윈도우: CRLF 글 · 한글 경로 글 파일도 LF 글과 같은 판정', async () => {
  const crlf = (t) => String(t).replace(/\r?\n/g, '\r\n');
  for (const [name, t] of [['블로그 마지막 답', BLOG_LAST], ['Statbox 첫 답', TOOLKEY_FIRST], ['Statbox 둘째 답', TOOLKEY_SECOND], ['블로그 처리 순서', BLOG_ORDER], ['꼴', S.STEPS_SHAPE]]) {
    for (const opts of [{ cond: true, kind: '답' }, { cond: false, kind: 'result' }, { kind: '할 일', doneButton: true }]) {
      assert.ok(crlf(t).includes('\r\n'), name);
      assert.deepEqual(S.stepsCheck(crlf(t), opts), S.stepsCheck(t, opts), `${name} ${JSON.stringify(opts)}`);
      assert.equal(S.stepsGap(crlf(t), opts), S.stepsGap(t, opts), `${name} ${JSON.stringify(opts)}`);
    }
  }
  assert.deepEqual(TD.todoGaps(crlf(TD.TODO_SHAPE)), []);
  // PowerShell 5.1 의 Set-Content -Encoding UTF8 은 맨 앞에 BOM 을 붙임: 단계로 바로 시작하는 지휘자 글도 같은 판정
  const bom = (x) => '\uFEFF' + crlf(x);
  const bare = '1. 금고에 키를 넣어 주세요.\n2. 베타 서버에 적용해 주세요.\n';
  assert.ok(S.stepsCheck(bare, { cond: true, kind: '답' }).length > 0);
  assert.deepEqual(S.stepsCheck(bom(bare), { cond: true, kind: '답' }), S.stepsCheck(bare, { cond: true, kind: '답' }));
  assert.equal(S.stepsGap(bom(BLOG_ORDER), { cond: true, kind: '답' }), S.stepsGap(BLOG_ORDER, { cond: true, kind: '답' }));
  const m = await work();
  const dir = join(process.env.SC_HOME, '할 일 글 모음', '지휘자 답');
  mkdirSync(dir, { recursive: true });
  const kfile = (name, text) => {
    const p = join(dir, `${name}.md`);
    writeFileSync(p, crlf(text));
    return p;
  };
  const bad = await sc(['say', m.ts, '--result', kfile('처리 순서', BLOG_ORDER)], CONDUCTOR.handle);
  assert.notEqual(bad.code, 0);
  assert.match(bad.err, /전체 그림 줄.*다 하면 누를 단추 안내/);
  const good = await sc(['say', m.ts, '--result', kfile('마지막 답', BLOG_LAST)], CONDUCTOR.handle);
  assert.equal(good.code, 0, good.err);
  const steps = '**승인 전에 해 주실 것**\n\n1. 금고에 키를 넣어 주세요.\n2. 베타 서버에 적용해 주세요.\n';
  const ab = await sc(['ask', m.ts, '--what', '베타에 Statbox 연결 켜기', '--detail', kfile('승인 설명', steps)]);
  assert.notEqual(ab.code, 0);
  assert.match(ab.err, /승인 설명: 사용자 할 일 안내/);
});
