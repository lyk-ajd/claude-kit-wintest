// 지은 말 · AI 말투 이름 검사(DESIGN 31).
//   막지 말 말은 지난 두 주 슬랙에 나간 글(보낸 글 · 알림판 · 목표 첫 글 1,433개, 승인 카드 90개)에서 잘못 걸렸던 것을 골랐다.
//   낱말표는 adm 스킬 것을 읽기만 하고 사본을 두지 않으므로, 여기 규칙 파일은 꼴만 같은 시험용 몇 줄이다.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, writeFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { userInfo } from 'node:os';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, calls, resetSlack, msg, CONDUCTOR, WORKER, NOTIFIER, WORK_DIR, ROOT, T } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const { P, jsonFiles } = await import('../bot/lib/store.mjs');
const { loadWords, scanWords, wordsVerdict, maskText } = await import('../bot/lib/words.mjs');
const run = promisify(execFile);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const RULES = join(T, 'words-rules.json');
writeFileSync(RULES, JSON.stringify({
  words: [
    { word: '꼴', to: '형식 · 값 유형', level: '오류' },
    { word: '늘', to: '상시 · 항상', level: '오류', skip_prev: 'degree', skip_next: '^(수|것|거|때|듯|만큼|뿐|줄)$' },
    { word: '열', to: '컬럼', level: '알림', skip_prev: 'num', skip_ctx: '시트|CSV|[0-9]+~[0-9]+번' },
    { word: '셈', to: '계산 · 집계', level: '오류', skip_prev: 'adnominal' },
    { word: '가지', to: '브랜치', level: '오류', skip_prev: 'num', particles: '가|를|의|에|에서|로|마다|별|도|만', skip_next: '^않' },
    { word: '판', to: '버전', level: '오류', skip_prev: 'count', particles: '이|가|을|를|은|는|의|에|에서|으로|로|과|와|도|만|까지|부터|마다|이에요|예요|입니다' },
    { word: '까닭', to: '이유', level: '알림' },
    { phrase: '산 도구', to: '사용 중인 도구', level: '오류' },
    { phrase: '정한 타깃', to: '목표 키워드', level: '오류' },
    { re: '(?<![가-힣])(정한|고른)\\s?(키워드|검색어)(?![가-힣])', to: '목표 키워드', level: '알림' },
    { re: '([', to: '깨진 규칙은 건너뜀', level: '오류' },
  ],
  translationese: [{ word: '해요', to: '번역투는 안 봄', level: '오류' }],
}));
const items = loadWords(RULES);
const blocked = (t, its = items) => wordsVerdict(t, its).block.map((h) => h.name);
const warned = (t, its = items) => wordsVerdict(t, its).warn.map((h) => h.name);

test('낱말 맞추기: 한 글자 낱말은 낱말 경계로만, 앞뒤 낱말 예외, 받침 뒤에 못 오는 조사는 움직씨로 봄', () => {
  assert.ok(items.length >= 9, '깨진 정규식 한 줄만 건너뜀');
  // 잡을 말(지난 슬랙 글의 실제 꼴)
  for (const [t, w] of [
    ['- 메뉴 수는 코드로 셈.', '셈'], ['- 셈을 다시 맞춰 봤어요.', '셈'], ['쿼리는 가짜 데이터로 셈만 확인했고', '셈'],
    ['- 버튼은 내려도 늘 보이고, 일반 직원', '늘'], ['단추는 내려도 늘 그 자리에 있어요.', '늘'],
    ['전화번호 꼴 가리기', '꼴'], ['나머지 다섯도 같은 꼴로 써 두었어요.', '꼴'], ['답하는 꼴이에요', '꼴'], ['기록의 이름 칸 꼴은', '꼴'],
    ['다음 판에 넣을게요.', '판'], ['고친 판이에요.', '판'], ['12월 10일 판에서 상부점 30곳', '판'],
    ['- 늘 줄이 길어요.', '늘'], ['늘 수요가 많아요.', '늘'], // 뒤 낱말 예외는 「거 · 것 · 수 · 줄」 그 자체 · 이음말이 붙은 것만
    ['<https://example.com/a|다음 판 보기>', '판'], // 슬랙 링크 글자는 보임
    ['다음 **판**에 넣어요.', '판'], ['메뉴 수는 코드로 *셈*.', '셈'], ['다음 ~~판~~ 버전', '판'],
    ['첫 판을 냈어요.', '판'], ['새 판으로 올렸어요.', '판'], ['이 판에서 고쳤어요.', '판'], ['그 판은 지웠어요.', '판'], ['마지막 판이에요.', '판'], ['PC판으로 올렸어요.', '판'], // skip_prev count: 버전 뜻에 붙는 말 · 영문 바로 뒤는 안 건너뜀
    ['10판 고쳤어요.', '판'], ['9 판에서 봐요.', '판'], ['문서 2판 숫자', '판'], ['2 **판**', '판'], ['30여 판', '판'], // count: 숫자 뒤도 버전 뜻
    ['산 도구 값이라 프로젝트 규칙', '산 도구'], ['이번 주 정한 타깃 3개', '정한 타깃'], ['이번 주 정한 타깃이에요.', '정한 타깃'],
  ]) assert.ok(blocked(t).includes(w), `${t} → ${w}`);
  // 막지 말 말: 다른 낱말 · 움직씨 활용 · 앞뒤 예외
  for (const t of [
    '셈법을 바꿨어요.', '할 셈이에요.', '그럴 셈인가요?', // 매김말 뒤 「셈」은 업계에서도 씀
    '창을 열어 보세요.', '숫자가 늘어요.', '2대, 몰리면 3대로 늘고 다른 앱과 섞이지 않아요.', '12건에서 31건으로 늘며 따라잡았고',
    '거는 사람은 합은 안 늘고 어느 쪽에 붙을지만', '상담 신청(DB)이 늘 거라는 가설이에요.', '늘 수도 있어요.', '늘 것 같아요.', '늘 거예요.', '조금 늘', // 늘다
    '두 **판**을 드려요.', '할 *셈*이에요.', // 꾸밈 글자 사이에도 앞 낱말 예외
    '한~두 판 더 돌려요.', '세~네 판', // 물결 하나는 범위라 그대로(앞 낱말 「두 · 네」)
    '두 ~~판~~을 드려요.', // 지우기 표시 ~~ 는 뺌
    '트래픽이 늘 때는 서버를 늘려요.', '방문이 늘 수는 있지만', '신청이 늘 것이 분명해요.', '사용자가 늘 수가 있어요.', // 매인 이름씨 뒤 조사
    '<@U0123> <#C0123|판> <https://example.com/판|링크> [링크](https://example.com/꼴)', // 사람 · 채널 · 주소
    '꼴찌', '판매 화면', '현황판 고친 버전', '세 가지 고침', '두 가지가 남았어요.', '가지 않아요.', '한 판 더', '여러 판 돌려요.', '몇 판 남았어요?', '한두 판 더', '열네 판', '몇십 판', '「3판」 이겼어요.',
    '이 셈법', '셈하다', // 낱말 덩어리 전체가 아니면 안 잡음
  ]) assert.deepEqual(blocked(t), [], t);
  // 「알림」 낱말 · 슬랙에서 잘못 걸림이 있던 낱말(가지)은 알림만
  assert.deepEqual(blocked('까닭은 이거예요.'), []);
  assert.deepEqual(warned('까닭은 이거예요.'), ['까닭']);
  assert.deepEqual(blocked('구분마다 화면 · 서버 · 관리 가지로 나누고'), []);
  assert.deepEqual(warned('구분마다 화면 · 서버 · 관리 가지로 나누고'), ['가지']);
  assert.deepEqual(warned('이 가지에서 고쳤어요.'), [], 'num 은 「이 · 첫 · 새」 같은 말도 건너뜀(낱말표가 아직 num 인 낱말은 그대로)');
  for (const t of ['3 가지 고침', '3가지 고침', '30여 가지', '백여 가지', '열네 가지', '한두 가지']) assert.deepEqual(warned(t), [], `num 은 숫자 · 겹친 수 낱말 뒤 건너뜀: ${t}`);
  assert.deepEqual(blocked('이 판에서 고쳤어요.'), ['판'], 'count 는 수를 세는 말만 건너뜀');
  assert.deepEqual(warned('A열에 넣어요'), [], '영문 바로 뒤 「열」은 스프레드시트 열');
  assert.deepEqual(warned('시트의 열 이름'), [], '둘레 글 예외(skip_ctx)');
  assert.deepEqual(warned('1~3번 열 이름'), [], '둘레 글 예외는 물결 하나를 그대로 봄');
  assert.deepEqual(warned('**시트**의 열 이름'), [], '둘레 글 예외는 꾸밈 글자가 있어도');
  assert.deepEqual(warned('화면의 열 이름'), ['열']);
  assert.deepEqual(warned('고른 키워드 셋'), ['(?<![가-힣])(정한|고른)\\s?(키워드|검색어)(?![가-힣])']);
  assert.deepEqual(blocked('정한 타깃층'), [], '이름 뒤에 다른 낱말이 붙으면 안 잡음');
  assert.deepEqual(scanWords('다음 **판**에 넣어요.', items).map((h) => [h.at, h.ctx]), [[5, '다음 **판**에 넣어요.']], '걸린 자리는 원문 자리');
  const long = '**앞에 있는** 아주 _긴_ 글 열두 자를 넘게 둔 **다음 판**에 넣어요 그리고 뒤에도 긴 글이 있어요';
  const i = long.indexOf('판');
  const e = long.indexOf('에 넣어요'); // 꾸밈 글자를 빼면 덩어리는 「판에」
  assert.deepEqual([scanWords(long, items)[0].hit, scanWords(long, items)[0].ctx], ['판에', long.slice(i - 12, e + 13).trim()], '앞뒤 열두 글자도 원문에서');
  // 번역투 목록은 안 봄
  assert.deepEqual(scanWords('해요', items), []);
});

test('낱말 자체를 말할 때 · 사용자 글 인용 · 코드 · 주소는 안 봄', () => {
  for (const t of [
    '「셈」 대신 「계산」으로 바꿨어요.', '"꼴" 은 형식으로', '『판』 → 버전',
    '> 음 검토 사용자 관점에서 잘해줘 … 늘, 세기. 이런 이상한', '&gt; 셈 이런거 쓰지 말라했잖아',
    '명령은 `git checkout 판` 이에요.', '```\n셈 = a + b\n```', 'https://example.com/꼴/셈', '<https://example.com/판|링크>',
  ]) assert.deepEqual(blocked(t), [], t);
  assert.equal(maskText('「셈」 셈').length, '「셈」 셈'.length, '가린 뒤에도 글자 자리는 같음(앞뒤 글 보이기)');
  // 인용 줄 다음 줄은 봄
  assert.deepEqual(blocked('> 사용자 글\n코드로 셈.'), ['셈']);
  // 걸린 자리 앞뒤 글은 원문으로
  const h = scanWords('- 메뉴 수는 코드로 셈. 낮 진행 글', items)[0];
  assert.match(h.ctx, /코드로 셈/);
  assert.equal(h.to, '계산 · 집계');
});

test('낱말표가 없거나 깨졌으면 검사를 건너뜀(슬랙 글을 막지 않음)', () => {
  assert.equal(loadWords(join(T, 'no-such-rules.json')), null);
  const bad = join(T, 'bad-rules.json');
  writeFileSync(bad, '{ words: ');
  assert.equal(loadWords(bad), null);
  assert.deepEqual(wordsVerdict('코드로 셈.', null), { block: [], warn: [] });
  // 글자가 아닌 값 · u 깃발이 거부하는 escape: 그 줄만 건너뛰거나 u 없이 읽음(sc 가 죽지 않음)
  const odd = join(T, 'odd-rules.json');
  writeFileSync(odd, JSON.stringify({ words: [{ word: 5, level: '오류' }, { phrase: null, word: '꼴', to: '형식', level: '오류', particles: 3, skip_next: 7 }, { re: '셈\\-값', to: '계산 값', level: '오류' }, null, 'x'] }));
  const oi = loadWords(odd);
  assert.deepEqual(oi.map((x) => x.name), ['꼴', '셈\\-값']);
  assert.deepEqual(blocked('예시 꼴로 셈-값을 봐요', oi), ['꼴', '셈\\-값']);
  // 파일이 바뀌면 다시 읽음(사본을 두지 않음: 낱말표에 더한 낱말을 바로 잡음)
  const f = join(T, 'grow-rules.json');
  writeFileSync(f, JSON.stringify({ words: [{ word: '꼴', to: '형식', level: '오류' }] }));
  assert.deepEqual(blocked('코드로 셈.', loadWords(f)), []);
  writeFileSync(f, JSON.stringify({ words: [{ word: '꼴', to: '형식', level: '오류' }, { word: '셈', to: '계산', level: '오류' }] }));
  assert.deepEqual(blocked('코드로 셈.', loadWords(f)), ['셈']);
});

// 맥의 실제 adm 낱말표로도(있을 때만): 지난 슬랙 글에서 잘못 걸렸던 말은 통과, 금지한 말은 막힘
const REAL = join(userInfo().homedir, '.claude', 'skills', 'adm', 'scripts', 'rules.json');
test('실제 낱말표: 지난 슬랙 글 기준', { skip: !existsSync(REAL) && '이 맥에 adm 낱말표 없음' }, () => {
  const real = loadWords(REAL);
  assert.ok(real && real.length > 10);
  for (const t of ['- 셈: 100 ÷ 1.5', '상세가 늘 아래에 붙어 있는 것', '예시 꼴을 보시고', '다음 판에 함께 올림', '성과를 이 날부터 재기 때문이에요.', '사진에서 잰 값이라'])
    assert.ok(blocked(t, real).length, t);
  for (const t of ['2대, 몰리면 3대로 늘고', '12건에서 31건으로 늘며', '상담 신청(DB)이 늘 거라는 가설이에요.', '구분마다 화면 · 서버 · 관리 가지로 나누고', '> 늘, 세기. 이런 이상한', '「셈」 대신 계산'])
    assert.deepEqual(blocked(t, real), [], t);
});

let clock = Date.now();
globalThis.__scNow = () => clock;
beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  W.init();
  resetSlack();
  setOrca();
  clock = Math.max(Date.now(), clock + 120000);
});
async function sc(args, tab = WORKER.handle, env = {}) {
  let done = false;
  const cwd = { [CONDUCTOR.handle]: CONDUCTOR.worktreePath, [NOTIFIER.handle]: NOTIFIER.worktreePath }[tab] || WORK_DIR;
  const p = run(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), ...args], { cwd, env: { ...process.env, ORCA_TERMINAL_HANDLE: tab, SC_WAIT_MS: '8000', SC_WORDS_CHECK: '1', SC_WORDS_FILE: RULES, ...env } }).then(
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
const file = (name, text) => {
  const p = join(process.env.SC_HOME, `${name}.md`);
  writeFileSync(p, text);
  return p;
};
async function work(text = '상부점 화면 고쳐 줘') {
  const m = msg({ text });
  await W.onMessage(m);
  await W.deliverOnce();
  assert.equal((await sc(['take', m.ts])).code, 0);
  return m;
}
const REFUSE = /지어 쓴 말 · AI 말투 이름이 있어 올리지 않았어요\. 업계에서 쓰는 말로 바꿔 주세요\./;
const said = (re) => calls('chat.postMessage').filter((c) => re.test(JSON.stringify(c.args.blocks || []) + (c.args.text || '')));

test('sc say(질문 · 결과 · 지휘자 메모) · notify · ask · pass · goal new: 금지 낱말이면 아무것도 안 올리고 낱말과 바꿀 말을 돌려줌', async () => {
  const m = await work();
  for (const [args, tab, w] of [
    [['--note', '**메뉴 수는 코드로 셈.**'], CONDUCTOR.handle, '셈'],
    [['--question', '**다음 판에 넣을까요?**', '--user-share'], CONDUCTOR.handle, '판'],
    [['--question', '**화면 순서는 이대로 갈까요?**', '--choice', '예, 이 꼴로', '--choice', '아니오', '--user-share'], CONDUCTOR.handle, '꼴'],
    [['--result', file('r1', '**1~9번을 베타에 올렸어요.**\n- 버튼은 내려도 늘 보여요.')], WORKER.handle, '늘'],
    // 지휘자 탭 글은 「## 자세한 내용」 아래도 슬랙에 보임
    [['--result', file('r2', '**1~9번을 베타에 올렸어요.**\n\n## 자세한 내용\n- 시트에서 칸마다 직접 셈')], CONDUCTOR.handle, '셈'],
  ]) {
    const r = await sc(['say', m.ts, ...args], tab);
    assert.notEqual(r.code, 0, args.join(' '));
    assert.match(r.err, REFUSE, args.join(' '));
    assert.match(r.err, new RegExp(`「${w}[^」]*」 → `), args.join(' '));
    assert.match(r.err, /「」로 감싸면 돼요/);
  }
  const n = await sc(['notify', '답', '--text', '**네, 말씀하신 꼴로 다시 정리할게요.**'], NOTIFIER.handle);
  assert.notEqual(n.code, 0);
  assert.match(n.err, REFUSE);
  assert.match(n.err, /「꼴로」 → 형식 · 값 유형 \(글: /);
  const a1 = await sc(['ask', m.ts, '--what', '공지 전 점검을 마친 판을 올려요']);
  assert.notEqual(a1.code, 0);
  assert.match(a1.err, REFUSE);
  const a2 = await sc(['ask', m.ts, '--what', '상부점 화면 베타 승인', '--detail', file('d1', '**상부점 화면 베타 승인**\n- 산 도구 값이라 그대로 둬요.')]);
  assert.notEqual(a2.code, 0);
  assert.match(a2.err, REFUSE);
  const g = await sc(['goal', 'new', '--topic', '상부점 화면', '--text', '**상부점 화면, 이번 주 정한 타깃이에요.**'], CONDUCTOR.handle);
  assert.notEqual(g.code, 0);
  assert.match(g.err, REFUSE);
  // 목표 이름(스레드 첫 글 제목 · 폰 알림 첫머리)
  for (const [args, tab] of [
    [['goal', 'new', '--topic', '셈 정리', '--text', '**이번 주 일을 모았어요.**'], CONDUCTOR.handle],
    [['say', m.ts, '--result', file('r3', '**1~9번을 베타에 올렸어요.**'), '--topic', '상부점 화면 꼴 정리'], WORKER.handle],
    [['notify', '답', '--text', '**네, 화면 순서를 다시 정리할게요.**', '--topic', '다음 판 준비'], NOTIFIER.handle],
  ]) {
    const r = await sc(args, tab);
    assert.notEqual(r.code, 0, args.join(' '));
    assert.match(r.err, /--topic\(목표 이름\)에 지어 쓴 말/, args.join(' '));
  }
  // 메모는 탭을 가리지 않음(알림 탭 메모도 슬랙에 올라감, sc 는 알림 탭을 모름)
  for (const tab of [NOTIFIER.handle, WORKER.handle]) {
    const r = await sc(['say', m.ts, '--note', '**다음 판에 넣었어요.**'], tab);
    assert.notEqual(r.code, 0, tab);
    assert.match(r.err, REFUSE, tab);
  }
  // 목표 첫 글은 봇이 「## 자세한 내용」까지 다 올림: 지휘자 탭 목록에 없는 탭이 내도 글 전체를 봄
  const g2 = await sc(['goal', 'new', '--topic', '상부점 화면', '--text', '**이번 주 목표예요.**\n\n## 자세한 내용\n- 다음 판 후보'], NOTIFIER.handle);
  assert.notEqual(g2.code, 0);
  assert.match(g2.err, REFUSE);
  // 일하는 탭의 바른 결과 글은 받아 두고, 지휘자가 다시 쓸 때 금지 낱말이면 거절
  const good = await sc(['say', m.ts, '--result', file('good', '**1~9번을 베타에 올렸어요.**\n- 화면 확인까지 했어요.\n\n## 자세한 내용\n- 시트에서 칸마다 직접 셈(슬랙에 안 올라감)')]);
  assert.equal(good.code, 0, good.err);
  const rid = (good.out.match(/: ([0-9a-f]{10})\s*$/m) || [])[1];
  assert.ok(rid, good.out);
  const bad = await sc(['pass', m.ts, rid, '--as', file('as', '**1~9번을 베타에 올렸어요.**\n- 버튼은 늘 보여요.')], CONDUCTOR.handle);
  assert.notEqual(bad.code, 0);
  assert.match(bad.err, REFUSE);
  // 지휘자 글은 「## 자세한 내용」 아래도 슬랙에 보임
  const bad2 = await sc(['pass', m.ts, rid, '--as', file('as3', '**1~9번을 베타에 올렸어요.**\n\n## 자세한 내용\n- 다음 판 후보는 따로 적어 둠')], CONDUCTOR.handle);
  assert.notEqual(bad2.code, 0);
  assert.match(bad2.err, REFUSE);
  assert.equal(said(/코드로 셈|다음 판|이 꼴로|늘 보여|말씀하신 꼴|마친 판|산 도구|정한 타깃/).length, 0, '슬랙에 안 올라감');
  assert.deepEqual([...jsonFiles(P.outboxFailed()), ...jsonFiles(P.requests()), ...jsonFiles(P.requestsDone())], [], 'sc 가 파일을 쓰기 전에 막음');
  // 바꾼 글 · 낱말 자체를 「」로 말한 글 · 알림 낱말은 올라감(알림 낱말은 알림 한 줄)
  const ok = await sc(['pass', m.ts, rid, '--as', file('as2', '**1~9번을 베타에 올렸어요.**\n- 버튼은 항상 보여요.\n- 「셈」은 「계산」으로 바꿨어요.\n- 까닭은 화면이 좁아서예요.')], CONDUCTOR.handle);
  assert.equal(ok.code, 0, ok.err);
  assert.match(ok.err, /알림: 지휘자 글에 업계에서 잘 안 쓰는 말일 수 있는 낱말이 있어요[^\n]*\n- 「까닭은」 → 이유/);
  assert.equal(said(/버튼은 항상 보여요/).length, 1);
});

test('슬랙에 안 올라가는 글은 안 봄: 진행 글, 일하는 탭 결과의 「## 자세한 내용」 아래, 승인 설명의 「## 자세한 내용」 아래', async () => {
  const m = await work();
  for (const [args, tab] of [
    [['--progress', '메뉴 수는 코드로 셈, 진행 중'], WORKER.handle],
    [['--progress', '메뉴 수는 코드로 셈, 진행 중'], CONDUCTOR.handle],
  ]) {
    const r = await sc(['say', m.ts, ...args], tab);
    assert.equal(r.code, 0, `${args.join(' ')}: ${r.err}`);
    assert.doesNotMatch(r.err, REFUSE);
  }
  const a = await sc(['ask', m.ts, '--what', '상부점 화면 베타 승인', '--detail', file('d2', '**상부점 화면 베타 승인**\n- 베타에만 올려요.\n\n## 자세한 내용\n- 다음 판 후보는 따로 적어 둠')]);
  assert.equal(a.code, 0, a.err);
  // 알림판 글: 일하는 탭(알림 탭)은 「## 자세한 내용」 아래가 슬랙에 안 보임
  const n = await sc(['notify', '답', '--text', '**네, 화면 순서를 다시 정리할게요.**\n\n## 자세한 내용\n- 지난 판과 같은 꼴'], NOTIFIER.handle);
  assert.equal(n.code, 0, n.err);
});

test('낱말표가 없으면 그대로 올림 · SC_WORDS_CHECK=0 은 끔', async () => {
  const m = await work();
  const r1 = await sc(['say', m.ts, '--note', '**메뉴 수는 코드로 셈.**'], CONDUCTOR.handle, { SC_WORDS_FILE: join(T, 'no-such-rules.json') });
  assert.equal(r1.code, 0, r1.err);
  const r2 = await sc(['say', m.ts, '--note', '**다음 판에 넣었어요.**'], CONDUCTOR.handle, { SC_WORDS_CHECK: '0' });
  assert.equal(r2.code, 0, r2.err);
});
