// 스레드 제목에서 종류 말 빼기(DESIGN 27).
//   뿌리 글 = 굵은 스레드 이름(없으면 첫 줄)만, 알림 대체 글 = 「스레드 이름: 한 줄」. 이미 올라간 열린 뿌리는 새 판을 처음 켤 때 고치고 닫힌 뿌리는 둠
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { calls, resetSlack, setOrca, kindHeadIssues } from './helpers.mjs';

const W = await import('../bot/worker.mjs');
const { P, writeJson, readJson } = await import('../bot/lib/store.mjs');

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

test('뿌리 글은 굵은 스레드 이름만: 종류 말 없음, 닫힘 표시 · 요지 줄은 그대로, 이름이 비면 「알림」, 이름 속 * 는 뺌', () => {
  assert.deepEqual(W.rootPost('슬랙 지휘 봇 - 스레드 제목', '종류 말을 뺄지'), {
    text: '슬랙 지휘 봇 - 스레드 제목',
    blocks: [{ type: 'section', text: { type: 'mrkdwn', text: '*슬랙 지휘 봇 - 스레드 제목*' } }, { type: 'context', elements: [{ type: 'mrkdwn', text: '종류 말을 뺄지' }] }],
  });
  const shut = W.rootPost('키트 13판', '', '처리됨(09:00)');
  assert.equal(shut.text, '키트 13판 (처리됨(09:00))');
  assert.deepEqual(shut.blocks, [{ type: 'section', text: { type: 'mrkdwn', text: '*키트 13판*  _처리됨(09:00)_' } }]);
  assert.equal(W.rootPost('키트 13판', '키트 13판').blocks.length, 1, '요지가 이름과 같으면 뺌');
  assert.equal(W.rootPost('').blocks[0].text.text, '*알림*');
  assert.equal(W.rootPost('*굵게* <!channel>').blocks[0].text.text, '*굵게 &lt;!channel&gt;*', '멘션 꼴은 살아나지 않고 굵게가 깨지지 않음');
});

// 상태 파일에 옛 판 스레드를 넣고 켬(rootFmt 없음 = 종류 말을 붙이던 판)
function oldState(threads) {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  mkdirSync(join(process.env.SC_HOME, 'state'), { recursive: true });
  writeJson(P.bot(), { lastTs: '0', seen: [], threads, queue: [], cards: {}, held: {}, passed: {} });
  W.init();
  resetSlack();
}
const at = Date.now() - 3600000;
const notice = (kind, label, more = {}) => ({ kind, item: '', from: '', to: '', text: `${label} 본문`, label, gist: '', at, id: 'a000000001', split: true, ...more });
const TH = {
  '1765000000.000001': { ts: '1765000000.000001', goal: { topic: '열린 목표', at, by: '' }, topic: '열린 목표', status: 'working' },
  '1765000000.000002': { ts: '1765000000.000002', goal: { topic: '끝난 목표', at, by: '', done: at }, status: 'done' },
  '1765000000.000003': { ts: '1765000000.000003', notice: notice('답', '열린 답', { gist: '요지 한 줄' }), status: 'done' },
  '1765000000.000004': { ts: '1765000000.000004', notice: notice('할 일', '닫힌 할 일', { closed: '처리됨(09:00)' }), status: 'done' },
  '1765000000.000005': { ts: '1765000000.000005', notice: notice('결정', '다시 연 결정', { closed: '처리됨(09:00)', rootOpen: true }), status: 'waiting' },
  '1765000000.000006': { ts: '1765000000.000006', notice: notice('승인', '닫는 중인 승인', { closeTodo: { text: '승인됨(09:00)', at, tries: 0, nextAt: 0 } }), status: 'working' },
  '1765000000.000007': { ts: '1765000000.000007', notice: { ...notice('끝', '옛 첫 판 글'), split: false }, status: 'done' },
  '1765000000.000008': { ts: '1765000000.000008', status: 'working', progress: [] },
  '1765000000.000009': { ts: '1765000000.000009', notice: notice('허용 창', '명령 실행', { perm: true, gist: 'git push' }), status: 'waiting' },
  '1765000000.000010': { ts: '1765000000.000010', notice: notice('묶음', '새 알림 3개', { gist: '결과 2개 · 결정 1개' }), status: 'working' },
};
const ups = () => calls('chat.update');

test('새 판을 처음 켜면 열린 뿌리(열린 목표 · 닫힘 표시 없는 알림판 · 다시 연 뿌리 · 허용 · 묶음)만 새 꼴로, 새 것부터 한 차례에 둘씩. 닫힌 · 닫는 중 · 옛 첫 판 · 사용자 글 뿌리는 둠', async () => {
  oldState(structuredClone(TH));
  assert.equal(W.state().rootFmt, 2);
  assert.deepEqual(W.state().rootRedo.ts, ['1765000000.000010', '1765000000.000009', '1765000000.000005', '1765000000.000003', '1765000000.000001']);
  await W.processOutbox();
  assert.deepEqual(ups().map((c) => c.args.ts), ['1765000000.000010', '1765000000.000009'], '한 차례에 둘');
  await W.processOutbox();
  await W.processOutbox();
  assert.deepEqual(ups().map((c) => c.args.ts), ['1765000000.000010', '1765000000.000009', '1765000000.000005', '1765000000.000003', '1765000000.000001']);
  const byTs = Object.fromEntries(ups().map((c) => [c.args.ts, c.args]));
  assert.equal(byTs['1765000000.000001'].text, '열린 목표');
  assert.deepEqual(byTs['1765000000.000003'].blocks, [{ type: 'section', text: { type: 'mrkdwn', text: '*열린 답*' } }, { type: 'context', elements: [{ type: 'mrkdwn', text: '요지 한 줄' }] }]);
  assert.equal(byTs['1765000000.000005'].blocks[0].text.text, '*다시 연 결정*', '다시 연 뿌리는 열린 꼴(닫힘 표시 없이)');
  assert.equal(byTs['1765000000.000009'].text, '명령 실행');
  assert.deepEqual(byTs['1765000000.000010'].blocks, [{ type: 'section', text: { type: 'mrkdwn', text: '*새 알림 3개*' } }, { type: 'context', elements: [{ type: 'mrkdwn', text: '결과 2개 · 결정 1개' }] }], '묶음 요지의 종류별 개수는 제목이 아니라 그대로');
  assert.deepEqual(kindHeadIssues(), []);
  assert.equal(W.state().rootRedo, null, '다 고치면 차례를 지움');
  assert.equal(readJson(P.bot()).rootFmt, 2, '판을 상태 파일에 적어 다시 켜도 또 고치지 않음');
  W.init();
  resetSlack();
  await W.processOutbox();
  assert.equal(ups().length, 0, '다시 켜도 또 고치지 않음');
});

test('고치는 사이 닫힌 뿌리는 건너뜀, 속도 제한이면 30초 쉬고 그 뿌리부터, 다시 안 되는 오류는 기록만 하고 다음으로, giveUpHours 가 지나면 그만둠', async () => {
  oldState(structuredClone(TH));
  W.state().threads['1765000000.000009'].notice.closed = '허용함(10:00)'; // 켠 뒤 닫힘(닫을 때 새 꼴로 고쳐졌음)
  let fail = 'ratelimited';
  globalThis.__slackFailFn = (m, a) => (m === 'chat.update' && a.ts === '1765000000.000005' && fail ? fail : '');
  await W.processOutbox();
  assert.deepEqual(ups().map((c) => c.args.ts), ['1765000000.000010', '1765000000.000005'], '닫힌 허용 뿌리는 건너뜀');
  await W.processOutbox();
  assert.equal(ups().length, 2, '30초 안에는 쉼');
  clock += 31000;
  fail = 'message_not_found';
  await W.processOutbox();
  assert.deepEqual(ups().map((c) => c.args.ts).slice(2), ['1765000000.000005', '1765000000.000003'], '같은 뿌리부터 다시, 다시 안 되는 오류면 다음으로');
  assert.deepEqual(W.state().rootRedo.ts, ['1765000000.000001']);
  clock += 25 * 3600000;
  await W.processOutbox();
  assert.equal(ups().length, 4, 'giveUpHours 가 지나면 더 고치지 않음');
  assert.equal(W.state().rootRedo, null);
});

test('새로 깐 봇(스레드 없음)은 고칠 것 없이 새 판으로 적음', async () => {
  assert.equal(W.state().rootFmt, 2);
  assert.equal(W.state().rootRedo, null);
  await W.processOutbox();
  assert.equal(ups().length, 0);
});
