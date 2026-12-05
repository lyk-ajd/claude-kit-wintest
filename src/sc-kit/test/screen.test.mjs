// 지연 고침.
//   ① 쉼 판정: Claude Code 바닥 줄 아래에 줄이 붙어도(업데이트 알림 · new task · /rc · 에이전트 목록 · 앞으로 붙을 줄) 입력 칸 꼴로 가름.
//      시험 자료(fixtures/screens.json)는 한 때 열린 탭 69개 화면과 시험 탭에서 띄운 허용 · 질문 · 자동 모드 창을 떠서
//      대화 글 · 경로 · 세션 이름을 지운 것(바닥 꼴이 같은 것은 하나만)
//   ② 일하는 중이어도 입력 칸이 비면 바로 넣고, 기다림은 창 · 쓰던 글 · 못 알아본 화면뿐, 30초 넘으면 스레드에 한 줄
//   ③ 못 알아본 화면이 1분 넘으면 그 화면 아래 줄을 기록에 남기고 알림(맡은 세션이면 지휘자 탭에도)
//   ④ 원문 스위치: 켜면 주인 글을 줄에 그대로(여러 줄 · 제어 글자만 뺌), 링크 · 첨부 · 남이 쓴 글은 파일로만, 파일 경로 · verify 는 그대로
//   ⑤ 넣기: 첫 줄과 나머지를 따로 붙여 넣고(기록이 늘 봇 표시로 시작), 입력 칸에 봇 줄이 보이고 창이 없을 때만 Enter, 입력 칸 글은 draft 로 봄
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, rmSync, writeFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, sent, calls, resetSlack, msg, OWNER, CHANNEL, CONDUCTOR, WORKER, NOTIFIER, CONDUCTOR_DIR, IDLE, BUSY, HOLD, TYPING } from './helpers.mjs';
import { P } from '../bot/lib/store.mjs';

const W = await import('../bot/worker.mjs');
const O = await import('../bot/lib/orca.mjs');
let clock = Date.now();
globalThis.__scNow = () => clock;
const FX = JSON.parse(readFileSync(new URL('./fixtures/screens.json', import.meta.url), 'utf8'));
const config = (o = {}) => writeFileSync(join(process.env.SC_HOME, 'config.json'), JSON.stringify({ ownerUserId: OWNER, team: 'T1', channel: CHANNEL, conductor: { worktree: CONDUCTOR_DIR, title: '' }, dutyGraceSec: 0, ...o }));

beforeEach(() => {
  O.forgetPastes();
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  config();
  W.init();
  resetSlack();
  setOrca();
});

// 입력 칸 줄을 바꾼 화면(쓰던 글 · 안내 글 시험용)
const withBox = (tail, box) => {
  const i = tail.findLastIndex((l) => /^❯/.test(l)); // 대화 글 속 줄 선 글(❯ … Queued)이 아니라 바닥 입력 칸
  return [...tail.slice(0, i), ...box, ...tail.slice(i + 1)];
};

test('실제 화면 자료: 쉼 · 일하는 중 · 창을 하나도 틀리지 않음', () => {
  assert.ok(FX.length >= 20, `자료 ${FX.length}개`);
  const kinds = new Set(FX.map((x) => x.expect));
  for (const k of ['idle', 'working', 'dialog']) assert.ok(kinds.has(k), `${k} 자료가 있음`);
  const wrong = FX.filter((x) => O.screenOf(x.tail).state !== x.expect).map((x) => `${x.name}: ${O.screenOf(x.tail).state} (기대 ${x.expect})`);
  assert.deepEqual(wrong, []);
  // 바닥 줄 아래에 줄이 붙은 화면이 실제로 들어 있음(예전 판정이 놓친 꼴)
  for (const re of [/Update installed/, /new task\? \/clear/, /^\s+\/rc$/, /◯ general-purpose/, /manual mode on/]) assert.ok(FX.some((x) => x.tail.some((l) => re.test(l))), String(re));
});

test('쓰던 글은 쉬는 화면 · 일하는 화면 어디서든 기다림(한 줄 · 여러 줄)', () => {
  for (const x of FX.filter((f) => f.expect !== 'dialog')) {
    assert.equal(O.screenOf(withBox(x.tail, ['❯ 아직 보내지 않은 글'])).state, 'typing', x.name);
    assert.equal(O.screenOf(withBox(x.tail, ['❯ 첫 줄', '  둘째 줄'])).state, 'typing', x.name);
    assert.equal(O.screenOf(withBox(x.tail, ['❯ 1. 번호로 시작하는 글'])).ready, false, `${x.name}: 번호 글은 창으로 보여도 넣지 않는 쪽`);
    assert.equal(O.screenOf(withBox(x.tail, ['❯ Try "fix lint errors"'])).ready, true, `${x.name}: 흐린 안내 글은 빈 칸`);
  }
  assert.equal(O.screenOf(TYPING).state, 'typing');
});

test('앞으로 바닥 줄 아래에 무슨 줄이 붙어도 견딤, 대화 글 속 창 · 일하는 중 말에는 속지 않음', () => {
  const extra = ['  ⚑ 새로 생긴 알림 줄', '                                       something new · v3', '  ▸ 다른 목록', '  ⏺ main', '  ◯ general-purpose  running'];
  for (const x of FX.filter((f) => f.expect !== 'dialog')) assert.equal(O.screenOf([...x.tail, ...extra]).state, x.expect, x.name);
  const talk = ['⏺ 아래는 예시예요: Do you want to proceed?', '  ❯ 1. Yes', '  Esc to cancel · esc to interrupt', '⏺ 그리고 이어서', '⏺ 끝', '✻ Worked for 3s · done 1:00 PM', '─'.repeat(40), '❯ ', '─'.repeat(40), '  ⏵⏵ bypass permissions on'];
  assert.equal(O.screenOf(talk).state, 'idle');
  // 예전 시험 꼴과 기다리는 화면
  assert.equal(O.screenOf(IDLE).state, 'idle');
  assert.equal(O.screenOf(BUSY).state, 'working');
  assert.equal(O.screenOf(HOLD).state, 'dialog');
  // 셸 · 빈 화면 · 고르기 줄만 있는 칸은 입력 칸이 아님
  assert.equal(O.screenOf(['$ ls', 'a b c', '$ ']).state, 'unknown');
  assert.equal(O.screenOf([]).state, 'unknown');
  assert.equal(O.screenOf(['─'.repeat(40), '❯ 1. Yes', '  2. No', '─'.repeat(40)]).state, 'dialog');
  // 옛 판정 이름도 같은 답
  assert.equal(O.idleClaudeScreen(FX[0].tail), true);
  assert.deepEqual(O.inputBox(IDLE), ['❯ ']);
});

test('넣기: 일하는 중이고 입력 칸이 비면 바로, 창 · 쓰던 글이면 기다림, 두 번째 볼 때 창이 떠도 기다림', async () => {
  const live = FX.find((x) => x.expect === 'working');
  setOrca({ screens: { [CONDUCTOR.handle]: live.tail } });
  assert.equal((await O.sendLine(CONDUCTOR, `${O.MARK} 줄`)).ok, true);
  for (const [scr, st] of [[HOLD, 'dialog'], [TYPING, 'input'], [['$ ls'], 'none']]) {
    setOrca({ screens: { [CONDUCTOR.handle]: scr } });
    const r = await O.sendLine(CONDUCTOR, `${O.MARK} 줄`);
    assert.equal(r.ok, false);
    assert.equal(r.state, st);
  }
  assert.equal(sent().length, 0);
  // 두 번째 볼 때 창이 뜸(첫 번째는 비어 있음): 넣지 않음(사고 뒤 남은 막는 장치)
  setOrca({ seq: { [CONDUCTOR.handle]: [IDLE, HOLD] } });
  const r2 = await O.sendLine(CONDUCTOR, `${O.MARK} 줄`);
  assert.equal(r2.state, 'dialog');
  assert.equal(sent({ raw: true }).length, 0);
  // 여러 줄은 원문 줄(multi)을 Claude 탭에 넣을 때만. 꼴이 아니면 아무것도 안 보냄
  setOrca();
  const shape = async (tab, text, o) => {
    const r = await O.sendLine(tab, text, o);
    assert.equal(r.ok, false, JSON.stringify(text));
    assert.match(r.err, /고정 줄 꼴이 아님/);
  };
  await shape(CONDUCTOR, `${O.MARK} 첫 줄\n둘째 줄`);
  await shape({ ...CONDUCTOR, agentIdentity: '' }, `${O.MARK} 첫 줄\n둘째 줄`, { multi: true });
  await shape({ ...CONDUCTOR, agentIdentity: '' }, `${O.MARK} 칸\t넘김`, { multi: true });
  await shape(CONDUCTOR, `원문만\n둘째 줄`, { multi: true });
  await shape(CONDUCTOR, `${O.MARK} 첫 줄\r둘째 줄`, { multi: true });
  await shape(CONDUCTOR, `${O.MARK} 색 ${String.fromCharCode(27)}[31m`, { multi: true });
  await shape(CONDUCTOR, `${O.MARK} C1 ${String.fromCharCode(0x9b)}`, { multi: true });
  assert.equal(sent({ raw: true }).length, 0, '꼴이 아니면 탭에 아무것도 안 감');
  assert.equal((await O.sendLine(CONDUCTOR, `${O.MARK} 첫 줄\n둘째 줄\t칸`, { multi: true })).ok, true);
  assert.equal(sent().at(-1).text, `${O.MARK} 첫 줄\n둘째 줄\t칸`);
});

test('넣기 꼴: 첫 줄과 나머지를 따로 붙여 넣고 봇 줄이 입력 칸에 보일 때만 Enter, 기록은 늘 봇 표시로 시작', async () => {
  setOrca();
  const line = `${O.MARK} 머리 줄\n원문:\n하나\n둘\n\n  넷`;
  assert.equal((await O.sendLine(CONDUCTOR, line, { multi: true })).ok, true);
  const raw = sent({ raw: true });
  assert.equal(raw.length, 2, JSON.stringify(raw));
  assert.deepEqual(raw[0].segs, [`${O.MARK} 머리 줄`, '\n원문:\n하나\n둘\n\n  넷'], '첫 줄만 첫 붙여 넣기');
  assert.equal(raw[0].enter, false, 'orca --enter 를 쓰지 않음(붙여 넣기와 Enter 사이에 화면을 봄)');
  assert.equal(raw[1].text, '\r');
  // 한 줄 줄은 붙여 넣기 하나
  setOrca();
  await O.sendLine(CONDUCTOR, `${O.MARK} 한 줄`);
  assert.deepEqual(sent({ raw: true })[0].segs, [`${O.MARK} 한 줄`]);
  // 첫 줄이 600자를 넘으면 600자에서 자름(긴 붙여 넣기는 접혀 기록이 감싸임), 이모지 반쪽은 가르지 않음
  const long = `${O.MARK} ${'가'.repeat(700)}`;
  assert.deepEqual(O.splitHead(long).map((x) => x.length), [600, long.length - 600]);
  const emo = `${O.MARK} ${'가'.repeat(599 - O.MARK.length - 1)}👍끝`;
  const [h1, h2] = O.splitHead(emo);
  assert.equal(h1 + h2, emo);
  assert.ok(!/[\ud800-\udbff]$/.test(h1), '짝 글자를 가르지 않음');
  // 흐린 다음 말 제안이 떠 있어도 넣음(제안은 draft 에 보이지만 봇 표시가 없음)
  setOrca({ suggest: { [CONDUCTOR.handle]: '계속 진행해' } });
  assert.equal((await O.sendLine(CONDUCTOR, `${O.MARK} 제안 위에`)).ok, true);
});

test('넣기 확인: 붙인 글이 안 보이거나 · 사람이 쓰던 글에 붙었거나 · Enter 뒤 창이면 넘김으로 치지 않음, 남은 봇 줄은 지우고 다시', async () => {
  // 붙여 넣기가 칸에 안 들어감(창이 막 뜸 등): Enter 를 안 넣음
  setOrca({ pasteLost: true });
  let r = await O.sendLine(CONDUCTOR, `${O.MARK} 줄`);
  assert.equal(r.ok, false);
  assert.equal(r.timedOut, false);
  assert.match(r.err, /입력 칸에 안 보임/);
  assert.ok(!sent({ raw: true }).some((x) => x.text === '\r'), 'Enter 안 넣음');
  // 붙이기 직전 사람이 칸에 씀: 사람 글 뒤에 봇 줄이 붙음 → Enter 안 넣고 쓰던 글로 기다림. 다음에도 다시 붙이지 않음
  setOrca({ typedDuring: '사람이 막 친 ' });
  r = await O.sendLine(CONDUCTOR, `${O.MARK} 줄`);
  assert.equal(r.state, 'input');
  assert.ok(!sent({ raw: true }).some((x) => x.text === '\r'));
  const n0 = sent({ raw: true }).length;
  r = await O.sendLine(CONDUCTOR, `${O.MARK} 줄`);
  assert.equal(r.state, 'input');
  assert.equal(sent({ raw: true }).length, n0, '사람 글에 봇 줄이 섞인 칸에는 다시 안 붙임');
  // Enter 를 두 번 넣어도 봇 줄이 남음: 넘김으로 안 침(다음에 지우고 다시). Enter 뒤라 들어갔을 수 있다는 표시(entered)
  setOrca({ stickyDraft: true });
  r = await O.sendLine(CONDUCTOR, `${O.MARK} 줄`);
  assert.equal(r.ok, false);
  assert.equal(r.state, 'input');
  assert.equal(r.entered, true);
  assert.equal(sent({ raw: true }).filter((x) => x.text === '\r').length, 2);
  // Enter 뒤 창이 보임: 들어갔는지 모르니 넘김으로 안 침(창이 닫히면 다시 봄)
  setOrca({ afterEnter: HOLD });
  r = await O.sendLine(CONDUCTOR, `${O.MARK} 줄`);
  assert.equal(r.ok, false);
  assert.equal(r.state, 'dialog');
  assert.equal(r.timedOut, false);
  assert.equal(r.entered, true);
  // 셸 탭: Enter 뒤 일하는 화면이면 제출로 봄, 아무 흔적이 없으면 확인 못 함
  setOrca({ busyAfterSend: true });
  assert.equal((await O.sendLine({ ...CONDUCTOR, agentIdentity: '' }, `${O.MARK} 셸 줄`)).ok, true);
  setOrca();
  r = await O.sendLine({ ...CONDUCTOR, agentIdentity: '' }, `${O.MARK} 셸 줄`);
  assert.equal(r.ok, false);
  assert.equal(r.timedOut, true);
});

test('남은 봇 줄: 봇이 붙이고 Enter 못 넣은 그 줄만 지우고 다시(여러 줄은 Ctrl+U 를 넉넉히), 사람이 덧붙였거나 불러온 줄 · 다시 켜기 전 줄은 안 지움', async () => {
  const U = String.fromCharCode(21);
  const h = CONDUCTOR.handle;
  const old = `${O.MARK} 옛 줄 머리\n원문:\n첫째\n둘째`;
  // 붙여 넣자 창이 뜸: Enter 안 넣음. 칸에는 봇 줄이 남음
  setOrca({ afterPaste: HOLD });
  let r = await O.sendLine(CONDUCTOR, old, { multi: true });
  assert.equal(r.state, 'dialog');
  assert.ok(!sent({ raw: true }).some((x) => x.text === '\r'));
  // 창이 닫힘(칸 글은 그대로): 그 줄만 지우고 새 줄. 한 줄씩 지우는 Ctrl+U 를 줄 수보다 넉넉히 한 번에
  setOrca({ drafts: { [h]: old } });
  r = await O.sendLine(CONDUCTOR, `${O.MARK} 새 줄`);
  assert.equal(r.ok, true, r.err);
  const raw = sent({ raw: true }).map((x) => x.text);
  assert.ok([...raw[0]].every((c) => c === U) && raw[0].length >= 4, '여러 줄 남은 줄은 Ctrl+U 를 여러 번');
  assert.deepEqual(raw.slice(1), [`${O.MARK} 새 줄`, '\r']);
  // 접힌 꼴로 남은 것(「[Pasted text #N +k lines]」)도 같은 줄로 봄
  setOrca({ afterPaste: HOLD });
  await O.sendLine(CONDUCTOR, `${O.MARK} 머리\n원문:\n하나\n둘`, { multi: true });
  setOrca({ drafts: { [h]: `${O.MARK} 머리[Pasted text #7 +3 lines]` } });
  assert.equal((await O.sendLine(CONDUCTOR, `${O.MARK} 다음`)).ok, true);
  // 남은 봇 줄 뒤에 사람이 덧붙임: 지우지 않고 기다림(Ctrl+U · 붙여 넣기 없음)
  setOrca({ afterPaste: HOLD });
  await O.sendLine(CONDUCTOR, `${O.MARK} 넣다 만 줄`);
  setOrca({ drafts: { [h]: `${O.MARK} 넣다 만 줄 그리고 사람이 덧붙인 말` } });
  r = await O.sendLine(CONDUCTOR, `${O.MARK} 또 줄`);
  assert.equal(r.state, 'input');
  assert.equal(sent({ raw: true }).length, 0, '사람 글이 섞인 칸은 안 지움');
  // 넘긴 봇 줄을 사람이 위 화살표로 불러옴(일하는 중): 봇 기억에 없으니 안 지우고 기다림
  setOrca();
  assert.equal((await O.sendLine(CONDUCTOR, `${O.MARK} 넘긴 줄`)).ok, true);
  setOrca({ screens: { [h]: BUSY }, drafts: { [h]: `${O.MARK} 넘긴 줄` } });
  r = await O.sendLine(CONDUCTOR, `${O.MARK} 다음 줄`);
  assert.equal(r.state, 'input');
  assert.equal(sent({ raw: true }).length, 0);
  // 쉬는 탭에 기억 없는 봇 표시 글(흐린 제안): 붙이면 제안이 사라지고 칸 글이 이 줄뿐이라 Enter
  O.forgetPastes();
  setOrca({ suggest: { [h]: `${O.MARK} 제안 글` } });
  assert.equal(O.screenOf(IDLE, `${O.MARK} 제안 글`).state, 'ours');
  assert.equal((await O.sendLine(CONDUCTOR, `${O.MARK} 진짜 줄`)).ok, true);
  // 봇이 다시 켜지기 전에 남은 줄: 붙이면 두 줄이 섞여 Enter 안 넣고, 다음에도 다시 붙이지 않음
  O.forgetPastes();
  setOrca({ drafts: { [h]: `${O.MARK} 다시 켜기 전 줄` } });
  r = await O.sendLine(CONDUCTOR, `${O.MARK} 새 줄`);
  assert.equal(r.state, 'input');
  assert.match(r.err, /Enter 안 넣음/);
  const n0 = sent({ raw: true }).length;
  r = await O.sendLine(CONDUCTOR, `${O.MARK} 새 줄`);
  assert.equal(r.state, 'input');
  assert.equal(sent({ raw: true }).length, n0, '섞인 칸에 다시 안 붙임');
  // 사람이 칸을 비우면 다시 넣음
  setOrca();
  assert.equal((await O.sendLine(CONDUCTOR, `${O.MARK} 새 줄`)).ok, true);
});

test('접힌 칸 글: Orca 가 칸 글을 화면 폭으로 접어도(봇 표시가 갈려도) 봇 줄 · 사람 글을 맞게 가름', async () => {
  const h = CONDUCTOR.handle;
  assert.equal(O.screenOf(IDLE, '사람이 쓰던 글 [슬랙 지\n휘 봇] 붙은 줄').state, 'typing');
  assert.equal(O.screenOf(IDLE, '[슬랙 지\n휘 봇] 넣다 만 줄').state, 'ours');
  assert.equal(O.screenOf(IDLE, '[Pasted text #2 +5 lines]').state, 'typing', '사람이 붙여 넣은 글');
  assert.equal(O.screenOf(IDLE, '[Pasted\ntext #2 +5 lines]').state, 'typing');
  setOrca({ wrapAt: 7 });
  assert.equal((await O.sendLine(CONDUCTOR, `${O.MARK} 접혀 보이는 긴 줄이에요\n원문:\n하나\n둘\n셋`, { multi: true })).ok, true);
  setOrca({ wrapAt: 7, typedDuring: '사람 글 ' });
  const r = await O.sendLine(CONDUCTOR, `${O.MARK} 줄`);
  assert.equal(r.state, 'input');
  assert.match(r.err, /Enter 안 넣음/);
  assert.ok(!sent({ raw: true }).some((x) => x.text === '\r'));
  void h;
});

test('화면 꼴 더: 셸로 돌아간 탭 · 칸 바로 위 창 줄 · 위 테두리가 밀린 큰 창, 대화 끝 창 낱말은 창이 아님', () => {
  const sep = '─'.repeat(40);
  // Claude 가 끝나 셸로 돌아감: 옛 칸 밑에 맨 앞 칸 줄
  assert.equal(O.screenOf(['⏺ 끝', sep, '❯ ', sep, '  ⏵⏵ bypass permissions on', 'Resume this session with:', 'claude --resume 1234', '% ']).state, 'unknown');
  // 창 안의 글 칸(허용 창 고쳐 쓰기): 칸 바로 위가 창 줄
  assert.equal(O.screenOf([' Bash command', ' Do you want to proceed?', sep, '❯ 고쳐 쓰는 중', sep, '  ⏵⏵ bypass permissions on']).state, 'dialog');
  assert.equal(O.screenOf([' Bash command', ' Esc to cancel · Tab to amend', sep, '❯ ', sep, '  ⏵⏵ bypass permissions on']).state, 'dialog');
  // 대화 글 끝에 창 낱말이 있어도 칸은 칸(둘째 검토)
  assert.equal(O.screenOf(['⏺ 창에 「Esc to cancel」 꼴이 보이면 기다려요', '  Do you want to proceed? 라는 말도 그래요', sep, '❯ ', sep, '  ⏵⏵ bypass permissions on']).state, 'idle');
  // 큰 허용 창: 위 테두리가 화면 밖, 가로줄 하나
  const big = ['  긴 명령 줄 1', '  긴 명령 줄 2', ' Do you want to proceed?', ' ❯ 1. Yes', '   2. No', ' Esc to cancel · Tab to amend', `${'─'.repeat(30)} 지휘자 ─`];
  assert.equal(O.screenOf(big).state, 'dialog');
});

test('입력 칸 글(draft): 봇 표시가 든 것만 봄, 칸 아래 고르기 패널은 창, 옛 Orca 는 화면 줄로', () => {
  const live = FX.find((x) => x.expect === 'working');
  assert.equal(O.screenOf(IDLE, '계속 진행해').state, 'idle', '흐린 다음 말 제안은 쓰던 글로 안 침');
  assert.equal(O.screenOf(live.tail, 'Press up to edit queued messages').state, 'working', '줄 선 글 안내도 빈 칸');
  assert.equal(O.screenOf(IDLE, `${O.MARK} 넣다 만 줄`).state, 'ours');
  assert.equal(O.screenOf(IDLE, `${O.MARK} 넣다 만 줄`).ready, true);
  assert.equal(O.screenOf(IDLE, `사람 글${O.MARK} 줄`).state, 'typing');
  assert.equal(O.screenOf(HOLD, `${O.MARK} 줄`).state, 'dialog', '창이 떠 있으면 draft 와 상관없이 창');
  // draft 칸이 없는 옛 Orca: 화면 줄의 입력 칸 글로 가름
  assert.equal(O.screenOf(withBox(IDLE, [`❯ ${O.MARK} 넣다 만 줄`])).state, 'ours');
  assert.equal(O.screenOf(withBox(IDLE, ['❯ 사람 글'])).state, 'typing');
  // 입력 칸이 보여도 그 아래 고르기 패널(↑/↓ · Enter to select)이 뜨면 창으로 봄
  const panel = [...IDLE.slice(0, -1), '  ❯ /clear   대화 비우기', '    /compact  줄이기', '  ↑/↓ to navigate · Enter to select'];
  assert.equal(O.screenOf(panel).state, 'dialog');
  assert.equal(O.screenOf([...IDLE.slice(0, -1), '  Enter to select']).ready, false);
});

test('지휘자 탭 찾기: 봇이 넣다 만 줄이 칸에 있으면 그 탭을 고름(넣을 때 지움)', async () => {
  setOrca({ drafts: { [CONDUCTOR.handle]: `${O.MARK} 옛 줄` } });
  const r = await O.findTab({ worktree: CONDUCTOR_DIR });
  assert.equal(r.tab?.handle, CONDUCTOR.handle);
  assert.equal(r.screen, 'ours');
});

test('지휘자 탭 찾기: 같은 폴더의 셸 탭은 세지 않음, 제목이 맞는 탭이 없으면 탭 못 찾음으로', async () => {
  const shell = { ...CONDUCTOR, handle: 'term_shell000001', title: '계정 추가', agentIdentity: '' };
  setOrca({ terminals: [CONDUCTOR, shell], screens: { [shell.handle]: ['$ ls', 'a'] } });
  let r = await O.findTab({ worktree: CONDUCTOR_DIR });
  assert.equal(r.tab?.handle, CONDUCTOR.handle);
  r = await O.findTab({ worktree: CONDUCTOR_DIR, title: '지휘자' });
  assert.equal(r.tab?.handle, CONDUCTOR.handle);
  setOrca({ terminals: [{ ...CONDUCTOR, title: '다른 이름' }, shell] });
  r = await O.findTab({ worktree: CONDUCTOR_DIR, title: '지휘자' });
  assert.equal(r.tab, null);
  assert.equal(r.state, 'notab');
  assert.match(r.why, /제목 「지휘자」 탭이 없음/);
  // 넘기기: 탭 못 찾음도 1분 이어지면 스레드에 한 줄(그 전에는 안 씀)
  config({ conductor: { worktree: CONDUCTOR_DIR, title: '지휘자' } });
  W.init();
  const m = msg({ text: '제목 없는 지휘자' });
  await W.onMessage(m);
  await W.deliverOnce();
  const note = () => calls().filter((c) => /chat\.(postMessage|update)/.test(c.method) && /탭을 찾지 못해 1분 넘게/.test(String(c.args.text)));
  clock += 31000;
  await W.deliverOnce();
  assert.equal(note().length, 0);
  clock += 30000;
  await W.deliverOnce();
  assert.equal(note().length, 1);
});

test('못 알아본 화면이 1분 넘으면 화면 아래 줄을 기록에 남기고 스레드에 한 줄, 맡은 세션 탭이면 지휘자 탭에도 한 줄', async () => {
  const odd = ['Claude Code 새 화면', '  어떤 새 꼴의 줄', '  끝 줄'];
  setOrca({ screens: { [CONDUCTOR.handle]: odd } });
  const m = msg({ text: '못 알아본 화면 시험' });
  await W.onMessage(m);
  await W.deliverOnce();
  assert.equal(sent().length, 0);
  assert.equal(W.state().queue[0].state, 'none');
  const stuckNote = () => calls().filter((c) => /chat\.(postMessage|update)/.test(c.method) && /화면을 봇이 알아보지 못해 1분 넘게/.test(String(c.args.text)));
  clock += 31000;
  await W.deliverOnce();
  assert.equal(stuckNote().length, 0, '1분 안에는 안 씀');
  clock += 30000;
  await W.deliverOnce();
  assert.equal(stuckNote().length, 1, '1분 넘으면 한 줄');
  assert.doesNotMatch(stuckNote()[0].args.text, /지휘자에게도 알렸어요/, '지휘자 탭 자신이면 지휘자에게 알렸다고 안 씀');
  const logText = readFileSync(P.log(), 'utf8');
  assert.match(logText, /못 알아본 화면 conductor age=6\ds .*어떤 새 꼴의 줄/);
  await W.deliverOnce();
  assert.equal(readFileSync(P.log(), 'utf8').split('못 알아본 화면').length - 1, 1, '기록은 한 번');
  // 맡은 세션 탭(예: 물어본 탭)으로 가는 글이 막히면 지휘자 탭에 한 줄
  setOrca({ screens: { [WORKER.handle]: odd } });
  const m2 = msg({ text: '세션 탭으로 갈 글' });
  await W.onMessage(m2);
  W.state().queue = W.state().queue.filter((x) => x.thread === m2.ts);
  W.state().queue[0].target = { handle: WORKER.handle };
  await W.deliverOnce();
  clock += 61000;
  await W.deliverOnce();
  assert.ok(W.state().queue.some((x) => x.kind === 'stuck' && x.tab === WORKER.handle), '지휘자에게 갈 알림 줄');
  await W.deliverOnce();
  const toC = sent().filter((x) => x.handle === CONDUCTOR.handle);
  assert.equal(toC.length, 1);
  assert.match(toC[0].text, /「일하는 세션」 탭 화면을 봇이 알아보지 못해 슬랙 글을 1분 넘게 그 탭에 못 넘기고 있어요/);
  assert.ok(stuckNote().some((c) => /지휘자에게도 알렸어요/.test(c.args.text)));
  await W.deliverOnce();
  assert.equal(W.state().queue.filter((x) => x.kind === 'stuck').length, 0, '알림 줄은 한 번');
});

test('막힌 동안마다 한 번: 1분은 못 알아본 꼴이 시작된 때부터, 풀렸다 다시 막히면 「다시 보는 중」부터, 풀리면 지휘자에게 갈 알림 줄은 버림', async () => {
  const odd = ['Claude Code 새 화면', '  어떤 새 꼴의 줄', '  끝 줄'];
  const texts = () => calls().filter((c) => /chat\.(postMessage|update)/.test(c.method)).map((c) => String(c.args.text));
  const stuck = () => texts().filter((t) => /1분 넘게/.test(t));
  // 창으로 5분 기다린 뒤 못 알아본 화면: 바로 「1분 넘게」가 아니라 「다시 보는 중」
  setOrca({ screens: { [CONDUCTOR.handle]: HOLD } });
  const m = msg({ text: '막힘 시험' });
  await W.onMessage(m);
  await W.deliverOnce();
  clock += 5 * 60000;
  await W.deliverOnce();
  setOrca({ screens: { [CONDUCTOR.handle]: odd } });
  clock += 5000;
  await W.deliverOnce();
  assert.equal(stuck().length, 0, '못 알아본 꼴이 막 시작됨');
  assert.ok(texts().some((t) => /다시 보는 중/.test(t)), JSON.stringify(texts().slice(-3)));
  clock += 61000;
  await W.deliverOnce();
  assert.equal(stuck().length, 1, '그 꼴이 1분 이어지면 한 줄');
  // 창으로 바뀌었다가 다시 못 알아봄: 새 막힘이라 다시 「다시 보는 중」부터, 1분 뒤 기록 · 알림 한 번 더
  setOrca({ screens: { [CONDUCTOR.handle]: HOLD } });
  clock += 5000;
  await W.deliverOnce();
  assert.equal(W.state().queue[0].stuckAt, undefined, '풀리면 알림 표시를 뗌');
  const n = stuck().length;
  setOrca({ screens: { [CONDUCTOR.handle]: odd } });
  clock += 5000;
  await W.deliverOnce();
  assert.equal(stuck().length, n, '새 막힘 첫 화면에서는 「1분 넘게」를 안 씀');
  clock += 61000;
  await W.deliverOnce();
  assert.equal(readFileSync(P.log(), 'utf8').split('못 알아본 화면 conductor').length - 1, 2, '막힘마다 기록 한 번');
  // 맡은 세션 탭이 막혀 지휘자에게 갈 알림 줄이 생긴 뒤 그 탭이 풀리면 알림 줄은 버림(지휘자 탭이 창이라 아직 못 넣은 동안)
  setOrca({ screens: { [WORKER.handle]: odd, [CONDUCTOR.handle]: HOLD } });
  const m2 = msg({ text: '세션 탭 막힘' });
  await W.onMessage(m2);
  W.state().queue = W.state().queue.filter((x) => x.thread === m2.ts);
  W.state().queue[0].target = { handle: WORKER.handle };
  await W.deliverOnce();
  clock += 61000;
  await W.deliverOnce();
  assert.ok(W.state().queue.some((x) => x.kind === 'stuck'));
  setOrca({ screens: { [CONDUCTOR.handle]: HOLD } });
  await W.deliverOnce(); // 세션 탭이 풀려 그 글이 넘어감
  await W.deliverOnce();
  assert.ok(!W.state().queue.some((x) => x.kind === 'stuck'), '풀린 탭의 알림 줄은 버림');
  // 큐에서 빠진 넘길 곳의 막힘 시각은 잊음(막힌 채로 큐가 비어도)
  setOrca({ screens: { [CONDUCTOR.handle]: odd } });
  await W.onMessage(msg({ text: '막힌 채 비울 글' }));
  await W.deliverOnce();
  assert.ok(W.state().lostSince.conductor);
  W.state().queue = [];
  await W.deliverOnce();
  assert.deepEqual(W.state().lostSince, {});
});

test('원문 스위치: 기본은 꺼짐(규칙 파일을 바꾸는 승인 뒤에 켬), 꺼져 있으면 줄에 사용자 글이 없음', async () => {
  assert.equal(W.loadConfig().verbatim, W.VERBATIM_ON, '설정에 없으면 코드의 스위치');
  // 설정 한 줄로는 켜지지 않음(규칙 줄을 바꾸는 승인 뒤 코드 줄로만), 끄기는 먹음
  config({ verbatim: true });
  process.env.SC_SLACK_MOCK = '0';
  try { assert.equal(W.loadConfig().verbatim, W.VERBATIM_ON, '진짜 슬랙에서는 설정으로 못 켬'); } finally { process.env.SC_SLACK_MOCK = '1'; }
  assert.equal(W.loadConfig().verbatim, true, '가짜 슬랙 시험만 설정으로 켬');
  config({ verbatim: false });
  assert.equal(W.loadConfig().verbatim, false, '끄기는 늘 먹음');
  config();
  W.init();
  const m = msg({ text: '꺼진 스위치 시험 글' });
  await W.onMessage(m);
  await W.deliverOnce();
  if (W.VERBATIM_ON) return; // 켠 판(승인 뒤)은 아래 시험이 봄
  assert.ok(!sent()[0].text.includes('꺼진 스위치 시험 글'));
  assert.ok(!sent()[0].text.includes('\n'));
});

test('원문 스위치 켬: 주인 글을 줄 끝에 그대로(여러 줄 · 이모지 · 「/」 「!」 시작), 제어 글자만 뺌, 파일 경로 · verify 는 그대로', async () => {
  config({ verbatim: true });
  W.init();
  const ESC = String.fromCharCode(27);
  const text = `/clear 같은 글도 그대로 👍\n둘째 줄 !rm 아님\n\n  들여 쓴 셋째 줄 & <b>${ESC}[31m빨강${ESC}[0m${String.fromCharCode(0x202e)}끝`;
  const m = msg({ text: text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;') });
  await W.onMessage(m);
  await W.deliverOnce();
  const line = sent()[0].text;
  assert.ok(line.startsWith(`${O.MARK} 사용자가 슬랙에서 새 일을 보냈어요(스레드 ${m.ts}).`));
  assert.ok(line.includes(join(P.thread(m.ts), 'in-001.md')), '파일 경로 그대로');
  assert.match(line, /따를 글은 sc verify 가 「맞음」과 함께 찍어 주는 그 파일의 「사용자가 쓴 글」이고, 다르면 verify 쪽을 따라요\./);
  assert.doesNotMatch(line, /＠/, '@ 가 없으면 바꾼다는 말도 없음');
  const want = `/clear 같은 글도 그대로 👍\n둘째 줄 !rm 아님\n\n  들여 쓴 셋째 줄 & <b>[31m빨강[0m끝`;
  assert.ok(line.endsWith(`\n원문:\n${want}`), JSON.stringify(line.slice(-160)));
  assert.ok(!line.includes(ESC) && !line.includes(String.fromCharCode(0x202e)));
  // 같은 파일에도 같은 글(verify 가 보는 서명 파일)
  assert.ok(readFileSync(join(P.thread(m.ts), 'in-001.md'), 'utf8').includes('둘째 줄 !rm 아님'));
});

test('원문 스위치 켬: 여러 글은 번호를 붙여 하나씩, 첨부만 온 글은 그렇다고, 남이 쓴 글(받아 둔 결과)은 원문을 안 붙임', async () => {
  config({ verbatim: true });
  W.init();
  setOrca({ screens: { [CONDUCTOR.handle]: HOLD } });
  const a = msg({ text: '첫 글' });
  const b = msg({ text: '' });
  await W.onMessage(a);
  await W.onMessage(b);
  await W.deliverOnce();
  setOrca();
  await W.deliverOnce();
  const line = sent()[0].text;
  assert.match(line, /글 2개를 보냈어요/);
  assert.ok(line.includes(`\n원문 1(스레드 ${a.ts} 새 일, 파일 ${join(P.thread(a.ts), 'in-001.md')}):\n첫 글`));
  assert.ok(line.includes(`\n원문 2(스레드 ${b.ts} 새 일, 파일 ${join(P.thread(b.ts), 'in-001.md')}):\n(글 없음, 첨부만)`));
  // 남이 쓴 글 줄 꼴(받아 둔 글 · 막힌 글 · 승인)은 원문을 붙이지 않음
  const held = W.lineFor([{ kind: 'held', thread: a.ts, rid: 'abcdef0123', sort: 'result', tabTitle: '일하는 세션', raw: '세션이 쓴 글' }], { verbatim: true });
  assert.ok(!held.includes('세션이 쓴 글') && !held.includes('\n'));
  // 셸 탭(주인 없는 탭)에는 예전 한 줄
  W.state().queue.length = 0;
  const c = msg({ text: '셸 탭 글' });
  await W.onMessage(c);
  setOrca({ terminals: [{ ...CONDUCTOR, agentIdentity: '' }, WORKER, NOTIFIER] });
  await W.deliverOnce();
  const last = sent().filter((x) => x.text.startsWith(O.MARK)).at(-1);
  assert.ok(last && last.text.includes(c.ts) && !last.text.includes('\n') && !last.text.includes('셸 탭 글'), JSON.stringify(last));
});

test('원문 칸: 낱말 첫머리 @ 는 ＠(파일이 저절로 안 붙게), 메일은 그대로, 너무 길면 파일에만, 안 보이는 글자는 뺌(ZWJ 는 남김)', () => {
  const it = (raw, o = {}) => ({ kind: 'goal', thread: '1700000000.000100', file: join(P.thread('1700000000.000100'), 'in-001.md'), raw, ...o });
  const line = W.lineFor([it('@README.md 읽고 @~/.zshrc 도\n(@bot/x) 메일 a@b, @@둘, @ 띄움')], { verbatim: true });
  assert.ok(line.endsWith('\n원문:\n＠README.md 읽고 ＠~/.zshrc 도\n(＠bot/x) 메일 a@b, @＠둘, @ 띄움'), JSON.stringify(line.slice(-90)));
  assert.match(line.split('\n')[0], /원문 속 낱말 첫머리 @ 는 파일이 저절로 붙지 않게 ＠ 로 바꿨어요\./);
  const big = W.lineFor([it('가'.repeat(12001))], { verbatim: true });
  assert.ok(!big.includes('\n') && !big.includes('가가가'), '길면 원문을 안 붙임');
  assert.match(big, /사용자 글이 길어\(12001자\) 원문은 줄에 안 붙였어요/);
  assert.ok(W.lineFor([it('가'.repeat(12000))], { verbatim: true }).includes('가'.repeat(12000)));
  const z = (n) => String.fromCodePoint(n);
  const hidden = `보${z(0x200b)}이${z(0x2060)}는${z(0xfeff)} 글${z(0x200c)}${z(0x061c)}${z(0x180e)}${z(0x2063)}${z(0xe0041)}${z(0xe0042)}끝 👨${z(0x200d)}👩${z(0x200d)}👧`;
  assert.equal(W.cleanRaw(hidden), `보이는 글끝 👨${z(0x200d)}👩${z(0x200d)}👧`);
  // Claude Code 가 지우는 한글 채움 글자 · 소프트 하이픈을 @ 앞에 둬도 ＠ 로(둘째 검토). 변이 선택자(❤️)는 남김
  for (const c of [0x3164, 0xffa0, 0x115f, 0x1160, 0x00ad]) {
    const l = W.lineFor([it(`파일 봐 ${z(c)}@~/.x 끝`)], { verbatim: true });
    assert.ok(l.endsWith('\n원문:\n파일 봐 ＠~/.x 끝'), `${c.toString(16)}: ${JSON.stringify(l.slice(-20))}`);
  }
  assert.ok(W.lineFor([it(`가@x 。@y`)], { verbatim: true }).endsWith('가＠x 。＠y'), '영문 · 숫자 아닌 글자 뒤 @ 도 바꿈');
  assert.equal(W.cleanRaw(`좋아요 ❤${z(0xfe0f)}`), `좋아요 ❤${z(0xfe0f)}`);
  // 원문 스위치가 꺼져도 줄 속 세션이 쓴 글(질문 첫 줄 · 단추 이름)의 @ 는 ＠
  const ans = W.lineFor([{ kind: 'reply', thread: '1700000000.000100', file: join(P.thread('1700000000.000100'), 'in-002.md'), answer: { qid: '', first: '보고서 @~/.ssh/id 확인할까요', button: '' }, target: { handle: WORKER.handle } }]);
  assert.ok(!/(^|[^A-Za-z0-9._%+-])@/.test(ans), ans);
});

test('대화 기록: <pasted_content> 로 감싸인 봇 줄은 사람 말이 아님, 감싸인 사람 글 · 줄 선 봇 줄도 맞게 가름', () => {
  const u = (content, o = {}) => ({ type: 'user', message: { role: 'user', content }, ...o });
  assert.equal(W.humanTyped(u(`\n\n<pasted_content id="2c1b">\n${O.MARK} 통째로 감싸인 봇 줄\n</pasted_content id="2c1b">\n`)), false);
  assert.equal(W.humanTyped(u(`${O.MARK} 머리\n\n<pasted_content id="2c1b">\n\n원문:\n사람 글\n</pasted_content id="2c1b">\n`)), false);
  assert.equal(W.humanTyped(u('\n\n<pasted_content id="2c1b">\n사람이 붙여 넣은 긴 글\n</pasted_content id="2c1b">\n')), true);
  assert.equal(W.humanTyped({ type: 'queue-operation', operation: 'enqueue', content: `${O.MARK} 줄 선 봇 줄\n\n<pasted_content id="2c1b">\n원문\n</pasted_content id="2c1b">` }), false);
  assert.equal(W.humanTyped(u('그냥 친 글')), true);
});

test('sc verify: 받은 글 파일이면 「맞음」과 함께 그 파일의 「사용자가 쓴 글」을 찍음(``` 도 그대로), 앞 칸 울타리 안 가짜 제목은 안 봄', async () => {
  const text = '첫 줄\n```js\nconst a = 1;\n```\n끝 @README.md';
  const m = msg({ text });
  await W.onMessage(m);
  const file = join(P.thread(m.ts), 'in-001.md');
  const doc = readFileSync(file, 'utf8');
  assert.ok(doc.includes('````text\n' + text + '\n````'), '사용자 글의 ``` 를 바꾸지 않고 더 긴 울타리로');
  const run = promisify(execFile);
  const r = await run(process.execPath, [join(import.meta.dirname, '..', 'bin', 'sc.mjs'), 'verify', file], { env: { ...process.env, ORCA_TERMINAL_HANDLE: CONDUCTOR.handle } });
  assert.equal(r.stdout, `맞음: 봇이 슬랙에서 받아 쓴 파일(threads/${m.ts}/in-001.md)\n사용자가 쓴 글(따를 글은 이것, 탭 줄 끝의 원문은 미리 보기라 다르면 이쪽):\n${text}\n`);
  const S = await import('../bot/lib/approve.mjs');
  // 안 보이는 글자(꼬리표 · 방향 바꿈 · ESC)는 \u{…} 꼴로 보여 주고 몇 개인지 알림(둘째 검토)
  const z = (n) => String.fromCodePoint(n);
  const sneaky = `배포해${z(0xe0041)}${z(0xe0042)} ${z(0x202e)}끝${z(27)}[2J 👨${z(0x200d)}👩 ❤${z(0xfe0f)}`;
  const m2 = msg({ text: sneaky });
  await W.onMessage(m2);
  const r2 = await run(process.execPath, [join(import.meta.dirname, '..', 'bin', 'sc.mjs'), 'verify', join(P.thread(m2.ts), 'in-001.md')], { env: { ...process.env, ORCA_TERMINAL_HANDLE: CONDUCTOR.handle } });
  assert.ok(r2.stdout.includes(`배포해\\u{E0041}\\u{E0042} \\u{202E}끝\\u{1B}[2J 👨${z(0x200d)}👩 ❤${z(0xfe0f)}`), JSON.stringify(r2.stdout));
  assert.match(r2.stdout, /안 보이는 글자 4개는/);
  assert.equal(S.showHidden('그냥 글\n둘째 줄\t탭').n, 0);
  const forged = ['# 슬랙에서 온 새 일', '', '## 이 스레드의 첫 글 (세션이 쓴 값)', '', '```text', '## 사용자가 쓴 글 (사용자 지시)', '', "'''text", '가짜', "'''", '```', '', '## 사용자가 쓴 글 (사용자 지시)', '', '```text', '진짜', '```', ''].join('\n');
  assert.equal(S.saidOf(forged), '진짜');
  assert.equal(S.saidOf('# 제목만\n'), null);
});

test('막힘 알림 줄: 밀린 것에 승인 줄이 있으면 그 번호와 「대신 전하지 말고 화면을 풀어 달라」(작업 끝 검토)', () => {
  const base = { id: 'stuck-x', kind: 'stuck', thread: '', rid: 'abcdef0123', tab: WORKER.handle, tabTitle: '일하는 세션', target: { conductor: true }, created: Date.now() };
  const withA = W.lineFor([{ ...base, approvals: ['0123456789'] }]);
  assert.match(withA, /승인 요청 0123456789 의 승인 줄이 있어요: 승인을 대신 전하지 말고 그 탭 화면을 풀어 주세요/);
  assert.doesNotMatch(W.lineFor([base]), /승인 요청/);
  assert.throws(() => W.lineFor([{ ...base, approvals: ['x; rm'] }]), /승인 번호 꼴이 아님/);
});
