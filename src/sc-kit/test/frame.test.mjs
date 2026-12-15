// 슬랙 글은 지휘자 탭 답과 같은 꼴(orca-roles 「슬랙 지휘 봇」):
//   굵은 한 줄 결론 → 해요체 불릿. 봇이 정한 굵은 칸 이름(「왜 하나요」 · 「되돌릴 수 있나요」 · 「답하는 법」 · 「*종류* · 이름」 머리)은 없음.
//   helpers.mjs 의 afterEach 가 모든 시험에서 보낸 글을 같은 검사(frameIssues)로 보고, 여기서는 검사기 자체와 봇이 그리는 꼴 전부를 한곳에서 봄
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync } from 'node:fs';
import { join } from 'node:path';
import { frameIssues, formIssues, kindHeadIssues, resetSlack, OWNER } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const { permBlocks } = await import('../bot/lib/permview.mjs');
const { tidyArgs } = await import('../bot/lib/tidy.mjs');

beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  W.init();
  resetSlack();
});
const reply = (blocks, text = '대체 글') => ({ method: 'chat.postMessage', args: { channel: 'C', thread_ts: '1.000100', text, blocks } });
const sec = (t) => ({ type: 'section', text: { type: 'mrkdwn', text: t } });
const md = (t) => ({ type: 'markdown', text: t });
const ctx = (t) => ({ type: 'context', elements: [{ type: 'mrkdwn', text: t }] });

test('검사기: 옛 굵은 칸 이름 틀은 잡고, 새 꼴 · 채널 뿌리 글(스레드 이름)은 안 잡음', () => {
  const old = [
    md('**왜 하나요**\n새 저장소를 만들어요.'),
    sec('*되돌릴 수 있나요*\n되돌리기 어려워요.'),
    sec('*답하는 법*\n「승인」을 누르면 이어서 해요.'),
    sec(`<@${OWNER}> *승인 요청* · 토스 결제 연동\n*만든 것을 올려요*`),
    sec(`<@${OWNER}> *결과* · 키트 13판`),
    sec(`<@${OWNER}> *질문*`),
    sec(`<@${OWNER}> *결정 · 키트 올릴지*`),
    sec(`<@${OWNER}> *허용 창* · 명령 실행`),
    sec('*지금 상태*\n하는 중 · 지휘자: 쉬는 중'),
    sec('*마지막으로 한 것*\n• 10:00 시작'),
    sec('*지금 하는 일 2개*\n• 키트'),
    ctx('*자세한 내용* · 실제로 할 내용 전부예요'),
    md('**(1) 결정 · 키트**\n**올릴까요?**'),
    md('**결과: 키트 11판을 냈어요.**'),
  ];
  for (const b of old) assert.equal(frameIssues([reply([b])]).length, 1, JSON.stringify(b));
  // 블록이 없을 때는 글자(text)를 봄
  assert.equal(frameIssues([{ method: 'chat.postMessage', args: { thread_ts: '1.1', text: `<@${OWNER}> *결정*\n키트 올릴지` } }]).length, 1);
  const fresh = [
    sec(`<@${OWNER}> *새 저장소를 만들까요?*`),
    md('개인 계정에 비공개로 만들어요.\n\n승인하면 새 저장소를 만들어요. 되돌리려면 저장소를 지워야 해요.'),
    ctx('11월 30일 09:00 까지 답이 없으면 이 요청은 닫혀요.'),
    sec('*지휘자가 하는 중이에요.*\n• 세션: 쉬는 중\n• 마지막으로 한 것: 기록에 없음\n• 막힌 것: 기록상 없음'),
    md('**결과물**\n- PR 하나'), // 세션 · 지휘자가 쓴 말(봇이 정한 칸 이름 아님)
    md('**(1) 키트 올릴지**\n- 추천: 올림'),
  ];
  assert.deepEqual(frameIssues([reply(fresh)]), []);
  // 채널 뿌리 글과 그 뿌리를 고친 글(굵은 스레드 이름 한 줄, DESIGN 27)은 목록용이라 뺌. 이 시험에 뿌리가 없는 고침도 뿌리 꼴이면 뺌
  const root = { method: 'chat.postMessage', args: { channel: 'C', text: '키트 올릴지', blocks: [sec('*키트 올릴지*')] }, ts: '5.000100' };
  const rootUp = { method: 'chat.update', args: { channel: 'C', ts: '5.000100', blocks: [sec('*키트 올릴지*  _처리됨(09:00)_'), ctx('요지 한 줄')] } };
  const oldUp = { method: 'chat.update', args: { channel: 'C', ts: '6.000100', blocks: [sec('*결과*  _처리됨(09:00)_')] } };
  assert.deepEqual(frameIssues([root, rootUp, oldUp]), []);
});

test('종류 말 머리 검사(DESIGN 27): 옛 제목 · 알림 대체 글 꼴은 잡고, 스레드 이름 꼴과 세션 본문은 지나감', () => {
  const post = (text, blocks, thread = '') => ({ method: 'chat.postMessage', args: { channel: 'C', text, ...(blocks ? { blocks } : {}), ...(thread ? { thread_ts: thread } : {}) } });
  const old = [
    post('결정 · 키트 올릴지', [sec('*결정* · 키트 올릴지')]),
    post('<@U1> 질문 · 키트 13판: 올릴까요?', [sec('<@U1> *올릴까요?*')], '1.1'),
    post('<@U1> 결과: 냈어요.', [sec('<@U1> *냈어요.*')], '1.1'),
    post('(결과 이어서)', [md('- 나머지')], '1.1'),
    post('허용함(09:00) · 허용 창 · 명령 실행: git push', null, '1.1'),
    post('승인함(09:00) · 올리기', [sec('승인함(09:00) · 올리기\n*아직 답하지 않은 승인 · 허용이 1개 있어요*\n• 승인 요청 · 키트: 올리기')], '1.1'),
    post('진행: 고치는 중', [ctx('진행 · 09:00 · 고치는 중')], '1.1'),
    post('<@U1> 알림 묶음 · 새 알림 3개', [sec('<@U1> *10분 사이에 알림이 많이 와서 한 글로 모았어요.*')], '1.1'),
  ];
  for (const c of old) assert.ok(kindHeadIssues([c]).length >= 1, JSON.stringify(c.args).slice(0, 80));
  const fresh = [
    post('키트 올릴지', [sec('*키트 올릴지*'), ctx('결과 2개 · 결정 1개')]),
    post('<@U1> 키트 13판: 올릴까요?', [sec('<@U1> *올릴까요?*')], '1.1'),
    post('(이어서)', [md('결과: 다 됐어요.\n- 결정 · 올림')], '1.1'),
    post('허용함(09:00) · 명령 실행: git push', [sec('허용함(09:00) · 명령 실행: git push\n*아직 답하지 않은 승인 · 허용이 1개 있어요*\n• 키트: 올리기')], '1.1'),
    post('고치는 중', [ctx('09:00 · 고치는 중')], '1.1'),
    post('승인 요청 「올리기」 카드를 올리지 못했어요.', null, '1.1'),
    post('지금 하는 일', [sec('*지금 하는 일이 1개예요.*\n• 키트  끝남 · 지휘자\n    결과: 다 됐어요')], '1.1'),
  ];
  assert.deepEqual(kindHeadIssues(fresh), [], '「지금 하는 일」 답의 들여쓴 「결과: 」 칸은 종류 말 머리가 아님');
});

test('모든 사용자에게 보이는 봇 글에 정해진 굵은 칸 이름이 없음(승인 카드 · 닫힌 카드 · 알림판 종류마다 · 묶음 · 허용 · 질문 카드 · 진행 답)', () => {
  const posts = [];
  const add = (blocks) => posts.push(reply(blocks));
  const until = Date.now() + 3600000;
  // 승인 카드: 열린 것 · 닫힌 것 · 설명 없음 · 여러 문장 --what · 멘션 없음
  const q = { id: 'a1b2c3d4e5', what: '키트 새 판을 main 에 올릴까요?', cmd: 'git push origin main', detail: '- 시험이 모두 통과했어요.\n- 키트 탭이 이어서 알려요.\n## 자세한 내용\n- 커밋 1234567', thread: '1.000100', expires: until, mention: true };
  add(W.cardBlocks(q, ''));
  add(W.cardBlocks(q, '', { closed: '승인됨(09:00). 요청한 쪽이 이어서 해요.' }));
  add(W.cardBlocks({ ...q, detail: '', what: '설치할까요? 아침에 보시면 눌러 주세요.' }, ''));
  add(W.cardBlocks({ ...q, cmd: 'rm -rf build', mention: false }, ''));
  // 알림판: 종류마다, 닫힌 것, 단추 있는 결정
  for (const kind of ['결정', '할 일', '끝', '위험', '답']) {
    const n = { kind, text: `**${kind === '결정' ? '키트를 올릴까요?' : '키트 일이 있어요.'}**\n- 시험이 통과했어요.\n## 자세한 내용\n- 커밋 1234567`, label: '키트 13판' };
    add(W.noticeBlocks(n));
    add(W.noticeBlocks(n, { closed: '처리됨(09:00)' }));
  }
  add(W.noticeBlocks({ kind: '결정', text: '키트를 올릴까요?', label: '키트' }, { yn: { id: 'y1', ts: '1.1' } }));
  // 묶음
  add(W.bundleBlocks({ label: '알림 여럿', items: [{ kind: '결정', text: '**키트를 올릴까요?**\n- 추천: 올림', label: '키트' }, { kind: '끝', text: '문안을 고쳤어요. 프리뷰에서 봤어요.', label: '문안' }] }));
  // 허용 창 카드(명령 · 파일 · 단추 뺀 것 · 닫힌 것)와 고르기 질문 카드
  const base = { tabTitle: '일하는 세션', label: '키트', until: '10:00', cwd: '/x/other' };
  add(permBlocks({ ...base, tool: 'Bash', aim: '올리기', input: { command: 'git push origin main' }, view: { chunks: ['[command]\ngit push origin main'], full: true } }, { owner: OWNER }));
  add(permBlocks({ ...base, tool: 'Write', aim: '「a.md」 파일', input: {}, view: { chunks: ['[content]\n안녕'], full: true } }, { owner: OWNER }));
  add(permBlocks({ ...base, tool: 'Bash', input: { command: 'x' }, view: { chunks: [], full: false, stripped: true } }, { owner: OWNER }));
  add(permBlocks({ ...base, tool: 'Bash', input: { command: 'ls' }, view: { chunks: ['[command]\nls'], full: true } }, { owner: OWNER, closed: '허용함(09:00)' }));
  add(permBlocks({ ...base, tool: 'AskUserQuestion', questions: [{ question: '어느 결제사로 할까요?', options: [{ label: '토스' }, { label: '나이스' }] }], view: { chunks: [], full: true } }, { owner: OWNER }));
  // 진행 답(기록으로 본 진행 · 하는 일 목록)
  const ps = { byHandle: () => ({ label: '작업', at: Date.now() - 60000 }), byWorktree: () => null };
  add([sec(W.threadReport({ ts: '1.000100', status: 'working', owner: 'term_worker00001', progress: [{ at: Date.now(), text: '시험 고치는 중', quiet: true }] }, ps))]);
  add([sec(W.threadReport({ ts: '2.000100', status: 'waiting' }, ps))]);
  add([sec(W.overviewReport(ps, '9.000100'))]);
  const fr = frameIssues(posts);
  assert.deepEqual(fr, [], fr.join('\n'));
  // 카드 머리는 굵은 한 문장, 봇이 읽은 일 · 되돌리기는 머리말 없이 문장으로, 마감은 버튼 바로 위 작은 글
  const card = W.cardBlocks(q, '');
  assert.equal(card[0].text.text, `<@${OWNER}> *키트 새 판을 main 에 올릴까요?*`);
  const body = card.find((b) => b.type === 'markdown').text;
  assert.match(body, /^- 시험이 모두 통과했어요\.\n- 키트 탭이 이어서 알려요\.\n\n승인하면 만든 것을 코드 저장소\(GitHub 등\)에 올려요\./);
  assert.ok(!body.includes('1234567'), '「## 자세한 내용」 아래는 안 펼침');
  assert.equal(card.at(-1).type, 'actions');
  assert.match(card.at(-2).elements[0].text, /까지 답이 없으면 이 요청은 닫혀요\.$/);
  assert.deepEqual(card.at(-1).elements.map((e) => e.action_id), ['sc_approve', 'sc_reject', 'sc_cmd'], '버튼은 그대로');
  // 여러 문장 --what 은 첫 문장만 굵게, 뒷문장은 설명 앞으로(한 줄 한 문장)
  const two = W.cardBlocks({ ...q, detail: '', what: '설치할까요? 아침에 보시면 눌러 주세요.' }, '');
  assert.equal(two[0].text.text, `<@${OWNER}> *설치할까요?*`);
  assert.match(two.find((b) => b.type === 'markdown').text, /^아침에 보시면 눌러 주세요\.\n\n승인하면 /);
  // 올릴 때처럼 공백 정리(tidyArgs)를 거치면 한 줄 한 문장
  assert.deepEqual(formIssues(posts.map((p) => ({ ...p, args: tidyArgs({ ...p.args, text: '' }) }))), [], '한 줄 한 문장');
});

test('굵은 머리 줄 도우미: 첫 문장만 굵게, 내용 없는 칸 이름 줄(「## 결과」)은 건너뜀, 뒷문장 · 나머지는 본문으로', () => {
  assert.deepEqual(W.splitHead('**끝났어요. https://example.com/pr/9**'), { head: '끝났어요.', more: 'https://example.com/pr/9' });
  assert.deepEqual(W.splitHead('## 키트를 냈어요'), { head: '키트를 냈어요', more: '' });
  const a = W.boldLead('## 결과\n\n키트 11판을 냈어요. 시험도 통과했어요.\n- PR 하나');
  assert.equal(a.lead[0].text.text, `<@${OWNER}> *키트 11판을 냈어요.*`);
  assert.equal(a.rest, '시험도 통과했어요.\n- PR 하나');
  const b = W.boldLead('결과');
  assert.equal(b.lead[0].text.text, `<@${OWNER}> *결과*`, '그 줄 하나뿐이면 건너뛰지 않음(빈 머리 줄 없음)');
  assert.equal(W.actLine({ does: '만든 것을 올려요', undo: '되돌리려면 새 커밋이 필요해요' }), '승인하면 만든 것을 올려요. 되돌리려면 새 커밋이 필요해요.');
});

test('칸 이름 없이 불릿으로 쓴 긴 결과도 첫 글에 결론 · 직접 하실 일 줄만, 나머지는 이어서', async () => {
  const { splitResult } = await import('../bot/lib/text.mjs');
  const body = ['**키트 11판을 냈어요.**', '- PR: https://github.com/o/r/pull/7', ...Array.from({ length: 30 }, (_, i) => `- ${i}번째 시험이 통과했어요.`), '- 직접 하실 일은 슬랙 앱 설치 화면에서 「예」를 누르는 거예요.', '    - 휴대폰에서도 돼요.', '- 남은 걱정은 없어요.'].join('\n');
  const sp = splitResult(body);
  assert.equal(sp.line, '키트 11판을 냈어요.');
  assert.equal(sp.head, '**키트 11판을 냈어요.**\n\n- 직접 하실 일은 슬랙 앱 설치 화면에서 「예」를 누르는 거예요.\n    - 휴대폰에서도 돼요.\n\n_자세한 보고는 아래 글에 이어서 있어요._');
  assert.ok(!sp.rest.includes('직접 하실 일') && sp.rest.includes('남은 걱정은 없어요'));
});

test('작업 끝 검토 고침: 「## 직접 하실 일」 칸 통째로 첫 글, 결론 줄 뒷문장은 한 번만, 묶음 항목 이름, 받음 · 물음 상태는 주어 없이', async () => {
  const { splitResult } = await import('../bot/lib/text.mjs');
  const old = ['**키트 11판을 냈어요.**', '## 바뀐 것', ...Array.from({ length: 25 }, (_, i) => `- ${i}번째를 고쳤어요.`), '## 직접 하실 일', '슬랙 앱에서 「예」를 눌러 주세요.', '휴대폰에서도 돼요.', '## 남은 걱정', '없어요.'].join('\n');
  const sp = splitResult(old);
  assert.match(sp.head, /## 직접 하실 일\n슬랙 앱에서 「예」를 눌러 주세요\.\n휴대폰에서도 돼요\./);
  assert.ok(!sp.rest.includes('「예」를 눌러'), '할 일 내용이 이어진 글로 새지 않음');
  // 결론 줄에 문장이 둘: 첫 문장은 머리, 뒷문장은 본문에 한 번만
  const two = splitResult('키트 11판을 냈어요. 시험도 모두 통과했어요.\n- PR 하나');
  assert.equal(two.line, '키트 11판을 냈어요.');
  assert.equal(two.head, '**키트 11판을 냈어요.**\n\n시험도 모두 통과했어요.\n- PR 하나');
  const lead = W.boldLead(two.head);
  assert.equal(lead.lead[0].text.text, `<@${OWNER}> *키트 11판을 냈어요.*`);
  assert.equal(lead.rest.match(/시험도 모두 통과했어요/g).length, 1);
  // 묶음: 항목마다 이름을 작은 글로(머리와 같으면 안 씀)
  const bb = JSON.stringify(W.bundleBlocks({ label: 'x', items: [{ kind: '결정', text: '올릴까요?', label: '키트 13판' }, { kind: '끝', text: '문안을 고쳤어요.', label: '문안을 고쳤어요.' }] }));
  assert.match(bb, /\*\*\(1\) 올릴까요\?\*\*\\n_키트 13판_/);
  assert.doesNotMatch(bb, /_문안을 고쳤어요\._/);
  // 진행 답: 받음 · 물음은 세션 · 지휘자가 한 일이 아니라 주어 없이
  const ps = { byHandle: () => null, byWorktree: () => null };
  assert.match(W.threadReport({ ts: '1.1', status: 'new', owner: 'term_worker00001' }, ps), /^\*받았고 아직 넘기지 않았어요\.\*/);
  assert.match(W.threadReport({ ts: '1.2', status: 'asked' }, ps), /^\*하는 일을 물어보신 스레드예요\.\*/);
  assert.match(W.threadReport({ ts: '1.3', status: 'done' }, ps), /^\*지휘자가 끝냈어요\.\*/);
});
