// 지난 날짜 대화를 오늘 대화로 이어 가기(DESIGN 30).
//   규칙 2: 지난 날짜 대화에 글을 쓰면 그 대화의 오늘 대화로 옮김(없으면 「같은 이름 + 다음 번호」로 엶). 규칙 1: 09:00 에 어제 뒤 움직임이 있는 열린 대화를 먼저 엶.
//   날짜는 한국 시각. 시험 시계(__scNow)와 가짜 슬랙 글 번호(__slackTsFromClock)를 맞춰 지난 날짜 대화를 만든다
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, readFileSync, writeFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { sent, calls, resetSlack, setOrca, msg, OWNER, CHANNEL, CONDUCTOR, CONDUCTOR_DIR, WORKER, WORK_DIR, ROOT } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const { P, writeJson } = await import('../bot/lib/store.mjs');
const { dayKey, dayWord, streamOf, nextName, kstHour, lastLine } = await import('../bot/lib/carry.mjs');
const run = promisify(execFile);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const DAY = 86400000;
const day0 = Date.parse(`${dayKey(Date.now())}T00:00:00+09:00`); // 오늘 0시(한국)
const D = (d, h, m = 0) => day0 + d * DAY + h * 3600000 + m * 60000; // d=-2 는 그저께
let clock = D(0, 10);
globalThis.__scNow = () => clock;
globalThis.__slackTsFromClock = true;
let un = 600000;
const uts = () => `${Math.floor(clock / 1000)}.${String(++un).padStart(6, '0')}`; // 사용자 글 번호(그 시각)
const config = (o = {}) => writeFileSync(join(process.env.SC_HOME, 'config.json'), JSON.stringify({ ownerUserId: OWNER, team: 'T1', channel: CHANNEL, conductor: { worktree: CONDUCTOR_DIR, title: '' }, dutyGraceSec: 0, verbatim: false, carry: true, ...o }));
beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  config();
  W.init();
  resetSlack();
  globalThis.__slackFailFn = null;
  setOrca();
  clock = D(0, 10);
});

const SID_W = 'aaaaaaaa-1111-4111-8111-000000000001';
const SID_C = 'cccccccc-1111-4111-8111-000000000003';
async function sc(args, tab = WORKER.handle, sid = SID_W, cwd = WORK_DIR) {
  let done = false;
  const p = run(process.execPath, [join(ROOT, 'bin', 'sc.mjs'), ...args], { cwd, env: { ...process.env, ORCA_TERMINAL_HANDLE: tab, CLAUDE_CODE_SESSION_ID: sid, SC_WAIT_MS: '8000' } }).then(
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
const top = () => posts().filter((c) => !c.args.thread_ts);
const inThread = (ts) => posts().filter((c) => c.args.thread_ts === ts);
const tsOf = (out) => (String(out).match(/스레드 (\d+\.\d+)/) || [])[1];
const link = (ts) => `https://example.slack.com/archives/${CHANNEL}/p${ts.replace('.', '')}`;
const reply = (thread, text, o = {}) => msg({ ts: uts(), thread_ts: thread, text, ...o });
const st = () => W.state();
const outboxNote = (ts, body) => writeJson(join(P.outbox(), `${Date.now()}-c0ffee0001.json`), { id: 'c0ffee0001', kind: 'say', sort: 'note', thread: ts, body, tab: CONDUCTOR.handle, cwd: WORK_DIR, created: clock });
async function goalAt(when, topic) {
  clock = when;
  const g = await sc(['goal', 'new', '--topic', topic], CONDUCTOR.handle, SID_C);
  assert.equal(g.code, 0, g.err);
  return tsOf(g.out);
}

test('이름 줄기 · 다음 번호 · 날짜: 끝 번호를 떼어 줄기로, 번호 없으면 1번, 네 자리 수는 이름, 한국 시각으로 날을 가름', () => {
  assert.deepEqual(streamOf('홈 실험 2'), { base: '홈 실험', num: 2 });
  assert.deepEqual(streamOf('모니터'), { base: '모니터', num: 1 });
  assert.deepEqual(streamOf('정산 2026'), { base: '정산 2026', num: 1 });
  assert.deepEqual(streamOf('  공방   보류  3 '), { base: '공방 보류', num: 3 });
  assert.equal(streamOf('울트라 기준 한달이면 오퍼스 에포트 엥ㄱ스트라면 몇 토큰…').base.length <= 26, true, '줄기는 번호 칸을 남기고 자름');
  assert.equal(nextName('홈 실험', [2, 1]), '홈 실험 3');
  assert.equal(nextName('모니터', [1]), '모니터 2');
  assert.equal(nextName('모니터', []), '모니터 2');
  assert.ok(nextName(streamOf('가'.repeat(40)).base, [1]).length <= 30, '목표 이름 한도 안');
  // 한국 시각 12-16 23:59 와 12-17 00:01 은 다른 날(UTC 로는 같은 날)
  assert.notEqual(dayKey(Date.parse('2026-12-16T23:59:00+09:00')), dayKey(Date.parse('2026-12-17T00:01:00+09:00')));
  assert.equal(dayKey(Date.parse('2026-12-17T08:59:00+09:00')), '2026-12-17');
  assert.equal(dayWord(Date.parse('2026-12-05T10:00:00+09:00')), '12월 5일');
  assert.equal(kstHour(Date.parse('2026-12-17T00:30:00Z')), 9);
  assert.equal(lastLine('\n  `코드` 첫 줄  \n둘째'), '코드 첫 줄');
  assert.equal(lastLine('', [{}, {}]), '첨부 2개');
  assert.equal(lastLine('가'.repeat(80)).length, 60);
});

test('규칙 2 목표: 그저께 연 목표 대화에 오늘 글을 쓰면 「같은 이름 + 다음 번호」 오늘 대화를 열어 옮기고, 탭 · 파일 · verify 가 오늘 번호, 다시 써도 같은 대화', async () => {
  const OLD = await goalAt(D(-2, 10), '홈 실험 2');
  assert.equal((await sc(['take', OLD])).code, 0);
  clock = D(0, 10, 5);
  const roots0 = top().length;
  const m = reply(OLD, '이거 오늘 이어서 해 줘\n둘째 줄 <https://example.com/a|링크>');
  assert.equal(await W.onMessage(m), 'reply');
  assert.equal(top().length, roots0 + 1, '오늘 대화 뿌리 하나');
  const root = top().at(-1);
  const NEW = root.ts;
  assert.equal(root.args.text, '홈 실험 3');
  assert.equal(dayKey(Number(NEW) * 1000), dayKey(clock), '오늘 날짜 대화');
  const s = st();
  assert.deepEqual(s.threads[OLD].carry, { ts: NEW, day: dayKey(clock) });
  assert.equal(s.threads[NEW].goal.topic, '홈 실험 3');
  assert.equal(s.threads[NEW].goal.carried, OLD);
  assert.equal(s.threads[NEW].carriedFrom, OLD);
  assert.ok(s.threads[NEW].workers.some((w) => w.tab === WORKER.handle), '맡은 탭은 지난 대화와 같게');
  assert.equal(s.tabGoal[WORKER.handle].ts, NEW, '탭이 붙은 목표도 오늘 대화로');
  // 오늘 대화: 첫 글(지난 대화 링크) → 옮긴 글(원래 글 링크 + 인용)
  const here = inThread(NEW);
  assert.match(here[0].args.text, new RegExp(`^${dayWord(D(-2, 10))} <${link(OLD)}\\|홈 실험 2> 대화에서 이어 가요\\.$`));
  const q = here.find((c) => c.raw && c.args.text.includes('쓰신 글이에요'));
  assert.ok(q, JSON.stringify(here.map((c) => c.args.text)));
  assert.ok(q.args.text.includes(`<${link(m.ts)}|홈 실험 2>`), '원래 글 링크');
  assert.match(q.args.text, /^> 이거 오늘 이어서 해 줘$/m);
  assert.match(q.args.text, /^> 둘째 줄 링크\(https:\/\/example\.com\/a\)$/m);
  // 지난 대화에는 이어 감 한 줄만, 원래 글에는 눈 반응
  const back = inThread(OLD);
  assert.equal(back.length, 1);
  assert.match(back[0].args.text, /^오늘 대화로 이어 가요: <https:\/\/example\.slack\.com\/archives\/\w+\/p\d+\|홈 실험 3>$/);
  assert.ok(calls('reactions.add').some((c) => c.args.timestamp === m.ts && c.args.name === 'eyes'));
  // 받은 글 파일은 오늘 대화 폴더에, 원래 슬랙 글 번호 · 주소와 함께. verify 는 「맞음」과 사용자 글
  const file = join(P.thread(NEW), 'in-001.md');
  assert.ok(existsSync(file));
  assert.ok(!existsSync(join(P.thread(OLD), 'in-001.md')), '지난 대화 폴더에는 안 씀');
  const doc = readFileSync(file, 'utf8');
  assert.ok(doc.includes(`(스레드 ${NEW}, 1번째 글)`));
  assert.ok(doc.includes(`원래 슬랙 글 번호 ${m.ts}, 원래 글: ${link(m.ts)}`), doc);
  assert.ok(doc.includes(`- 슬랙 스레드: ${link(NEW)}`));
  assert.ok(doc.includes(`sc say ${NEW}`), '하는 법도 오늘 번호');
  const v = await sc(['verify', file], CONDUCTOR.handle, SID_C);
  assert.equal(v.code, 0, v.err);
  assert.match(v.out, /^맞음: 봇이 슬랙에서 받아 쓴 파일/);
  assert.ok(v.out.includes('이거 오늘 이어서 해 줘'));
  // 지휘자 탭 줄: 지난 번호 · 오늘 번호 · 오늘 폴더 파일
  await W.deliverOnce();
  const line = sent().find((x) => x.handle === CONDUCTOR.handle && x.text.includes('오늘 대화'));
  assert.ok(line, JSON.stringify(sent()));
  assert.ok(line.text.includes(`지난 날짜 대화(스레드 ${OLD})`) && line.text.includes(`오늘 대화(스레드 ${NEW})`) && line.text.includes(file));
  // 같은 지난 대화에 또 쓰면 같은 오늘 대화(새 뿌리 없음, 2번째 글)
  clock = D(0, 14);
  const m2 = reply(OLD, '하나 더');
  await W.onMessage(m2);
  assert.equal(top().length, roots0 + 1);
  assert.ok(existsSync(join(P.thread(NEW), 'in-002.md')));
  assert.equal(inThread(OLD).length, 2, '지난 대화에는 글마다 링크 한 줄');
  // 세션이 옛 번호로 내도 오늘 대화로(sc 가 알림과 함께 바꿔 냄)
  const p = await sc(['say', OLD, '--progress', '오늘 대화 일 하는 중']);
  assert.equal(p.code, 0, p.err);
  assert.ok(p.err.includes(`오늘 대화(스레드 ${NEW})`), p.err);
  assert.ok(st().threads[NEW].progress.some((x) => x.text.includes('오늘 대화 일 하는 중')));
  assert.ok(!(st().threads[OLD].progress || []).some((x) => x.text.includes('오늘 대화 일 하는 중')));
  // sc show: 지난 대화는 「이어짐 → 오늘 번호」, 오늘 대화는 이어 온 번호
  const sh = await sc(['show', OLD], CONDUCTOR.handle, SID_C);
  assert.match(sh.out, new RegExp(`상태: 이어짐 → ${NEW}\\(`));
  assert.ok((await sc(['show', NEW], CONDUCTOR.handle, SID_C)).out.includes(`이어 온 대화: ${OLD}`));
});

test('규칙 2 이어 쓸 곳: 오늘 같은 줄기 목표가 있으면 거기로(새 뿌리 없음), 이름을 바꿔 연 목표는 --from 으로 이음, 오늘 연 대화 · 허용 카드 뿌리는 그 자리', async () => {
  const OLD = await goalAt(D(-1, 9), '공방 보류 2');
  const TODAY = await goalAt(D(0, 9), '공방 보류 3');
  clock = D(0, 11);
  const n0 = top().length;
  await W.onMessage(reply(OLD, '어제 거 이어서'));
  assert.equal(top().length, n0, '새 뿌리 없음');
  assert.equal(st().threads[OLD].carry.ts, TODAY);
  assert.ok(existsSync(join(P.thread(TODAY), 'in-001.md')));
  // 이름을 바꿔 연 오늘 목표: --from 이 없으면 모름 → 있으면 이음
  const OLD2 = await goalAt(D(-1, 9), '홈 실험 2');
  const RENAMED = await goalAt(D(0, 9, 30), '홈 화면 실험');
  const g = await sc(['goal', 'new', '--topic', '홈 화면 실험', '--from', OLD2], CONDUCTOR.handle, SID_C);
  assert.equal(g.code, 0, g.err);
  assert.equal(tsOf(g.out), RENAMED);
  assert.ok(inThread(RENAMED).some((c) => c.args.text === `${dayWord(D(-1, 9))} <${link(OLD2)}|홈 실험 2> 대화에서 이어 가요.`), '이은 목표에 지난 대화 링크 한 줄');
  assert.ok(inThread(OLD2).some((c) => c.args.text === `오늘 대화로 이어 가요: <${link(RENAMED)}|홈 화면 실험>`), '지난 대화에 오늘 대화 링크 한 줄');
  const k = posts().length;
  assert.equal((await sc(['goal', 'new', '--topic', '홈 화면 실험', '--from', OLD2], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal(posts().length, k, '다시 이어도 두 번 안 씀');
  clock = D(0, 11, 30);
  const n1 = top().length;
  await W.onMessage(reply(OLD2, '홈 화면 이어서'));
  assert.equal(top().length, n1, '이름이 달라도 --from 으로 이은 목표로');
  assert.ok(existsSync(join(P.thread(RENAMED), 'in-001.md')));
  assert.equal((await sc(['goal', 'new', '--topic', '다른 일', '--from', '1732400000.999999'], CONDUCTOR.handle, SID_C)).code !== 0, true, '모르는 번호는 거절');
  // 오늘 연 대화에 쓴 글은 그 자리
  await W.onMessage(reply(TODAY, '오늘 대화에 바로'));
  assert.ok(existsSync(join(P.thread(TODAY), 'in-002.md')));
  // 허용 카드 뿌리는 옮기지 않음
  clock = D(-1, 15);
  const PERM = uts();
  Object.assign(W.state().threads, { [PERM]: { ts: PERM, created: clock, status: 'waiting', owner: '', ownerTitle: '', n: 0, ackTs: '', lastReply: PERM, progress: [], title: '명령 실행', link: '', notice: { kind: '승인', perm: true, label: '명령 실행' } } });
  clock = D(0, 12);
  const n2 = top().length;
  await W.onMessage(reply(PERM, '이거 뭐야'));
  assert.equal(top().length, n2);
  assert.ok(existsSync(join(P.thread(PERM), 'in-001.md')));
});

test('규칙 2 일회성 대화: 사용자가 어제 연 「토큰 질문」에 오늘 쓰면 「토큰 질문 2」를 열고 맡은 탭도 같게, 「어디까지 했어?」는 그 자리 기록 답', async () => {
  clock = D(-1, 15);
  const first = msg({ ts: uts(), text: '토큰 질문\n한 달이면 얼마나 써?' });
  assert.equal(await W.onMessage(first), 'goal');
  const OLD = first.ts;
  await W.deliverOnce();
  assert.equal((await sc(['take', OLD])).code, 0);
  const name = st().threads[OLD].title;
  assert.equal(name, '토큰 질문');
  clock = D(0, 10);
  // 기록으로 답하는 물음은 옮기지 않음
  const n0 = top().length;
  assert.equal(await W.onMessage(reply(OLD, '어디까지 했어?')), 'status');
  assert.equal(top().length, n0);
  assert.equal(st().threads[OLD].carry, undefined);
  await W.onMessage(reply(OLD, '그럼 하루 기준으로도 알려 줘'));
  const NEW = top().at(-1).ts;
  assert.equal(top().at(-1).args.text, '토큰 질문 2');
  const t = st().threads[NEW];
  assert.equal(t.goal, undefined, '목표가 아니던 대화는 보통 대화로');
  assert.equal(t.owner, WORKER.handle);
  assert.equal(t.title, '토큰 질문 2');
  assert.ok(existsSync(join(P.thread(NEW), 'in-001.md')));
  // 세션이 옛 번호로 맡아도 오늘 대화를 맡음
  const tk = await sc(['take', OLD]);
  assert.equal(tk.code, 0, tk.err);
  assert.ok(tk.err.includes(`오늘 대화(스레드 ${NEW})`), tk.err);
  assert.ok(tk.out.includes(NEW) && !tk.out.includes(OLD), tk.out);
});

test('규칙 2 답: 지난 대화의 승인 카드에 단 답은 오늘 대화로 옮겨도 물어본 탭에 「[슬랙 사용자 답]」으로, 카드는 지난 대화에 그대로', async () => {
  // 승인 카드 기한은 sc 가 진짜 시각으로 셈: 시험 시계를 진짜 시각에 맞춤(오늘 = 지금, 지난 대화 = 하루 전)
  const real = Date.now();
  const OLD = await goalAt(real - DAY, '꽃집 오픈 2');
  assert.equal((await sc(['take', OLD])).code, 0);
  const a = await sc(['ask', OLD, '--what', '꽃집 앱을 저장소에 올리기', '--cmd', ['git', 'push', 'origin', 'main'].join(' '), '--ttl', '1440']);
  assert.equal(a.code, 0, a.err);
  const card = Object.values(st().cards)[0];
  assert.equal(card.thread, OLD);
  clock = real + 60000;
  if (dayKey(clock) === dayKey(real - DAY)) clock += DAY; // 시험이 막 자정에 돌아도 다른 날
  await W.onMessage(reply(OLD, '그거 왜 올려야 해?'));
  const NEW = st().threads[OLD].carry?.ts;
  assert.ok(NEW && NEW !== OLD);
  assert.equal(st().cards[card.id].thread, OLD, '카드는 옮기지 않음');
  await W.deliverOnce();
  const line = sent().find((x) => x.handle === WORKER.handle && x.text.includes('[슬랙 사용자 답]'));
  assert.ok(line, JSON.stringify(sent()));
  assert.ok(line.text.includes('꽃집 앱을 저장소에 올리기') && line.text.includes(`오늘 대화(스레드 ${NEW})`) && line.text.includes(join(P.thread(NEW), 'in-001.md')));
});

test('규칙 2 슬랙 오류 · 자정: 오늘 대화를 못 열면 그 자리에서 받음, 09:00 전에 한 시간 안에 이어지는 대화는 그 자리', async () => {
  const OLD = await goalAt(D(-1, 10), '배포 점검');
  clock = D(0, 10);
  globalThis.__slackFailFn = (m, a) => (m === 'chat.postMessage' && !a.thread_ts ? 'internal_error' : '');
  await W.onMessage(reply(OLD, '오늘 거'));
  globalThis.__slackFailFn = null;
  assert.ok(existsSync(join(P.thread(OLD), 'in-001.md')), '그 자리에서 받음(글을 잃지 않음)');
  assert.equal(st().threads[OLD].carry, undefined);
  await W.deliverOnce();
  assert.ok(sent().some((x) => x.text.includes(`슬랙 스레드 ${OLD} 에 말을 덧붙였어요`)));
  // 자정 넘어 이어지는 대화
  clock = D(-1, 23, 40);
  const first = msg({ ts: uts(), text: '밤 대화' });
  await W.onMessage(first);
  clock = D(0, 0, 20);
  const n0 = top().length;
  await W.onMessage(reply(first.ts, '계속'));
  assert.equal(top().length, n0, '한 시간 안에 이어진 대화는 그 자리');
  clock = D(0, 2, 0);
  await W.onMessage(reply(first.ts, '두 시간 뒤'));
  assert.equal(top().length, n0 + 1, '한 시간 넘게 쉬면 오늘 대화로');
  assert.equal(top().at(-1).args.text, '밤 대화 2');
});

test('규칙 1: 09:00 에 어제 뒤 움직임이 있는 열린 대화마다 오늘 대화를 한 번만 열고, 조용한 · 닫힌 · 답 없는 알림 · 오늘 이미 있는 줄기는 뺌, 지휘자 아침 글은 그 대화를 씀', async () => {
  const LIVE = await goalAt(D(-1, 10), '홈 실험 2');
  assert.equal((await sc(['take', LIVE])).code, 0);
  const QUIET = await goalAt(D(-3, 10), '오래된 일');
  const DONE = await goalAt(D(-1, 11), '끝난 일');
  clock = D(-1, 12);
  assert.equal((await sc(['goal', 'done', DONE], CONDUCTOR.handle, SID_C)).code, 0);
  const HAS = await goalAt(D(-1, 13), '이미 연 일');
  const HAS_TODAY = await goalAt(D(0, 8, 50), '이미 연 일 2');
  clock = D(-1, 16);
  const chat = msg({ ts: uts(), text: '토큰 질문' });
  await W.onMessage(chat);
  clock = D(-1, 16, 30);
  await W.onMessage(msg({ ts: uts(), thread_ts: chat.ts, text: '하루 기준으로는?' }));
  // 사용자 답글 없는 알림판 글(단추가 그 자리에서 돎)
  clock = D(-1, 17);
  const NOTE = uts();
  Object.assign(W.state().threads, { [NOTE]: { ts: NOTE, created: clock, status: 'waiting', owner: '', ownerTitle: '', n: 0, ackTs: '', lastReply: NOTE, progress: [], title: '보낼 문안', link: '', touched: clock, notice: { kind: '할 일', label: '보낼 문안' } } });
  // 허용 카드 뿌리는 사용자가 답했어도 안 엶
  clock = D(-1, 17, 10);
  const PERM = uts();
  Object.assign(W.state().threads, { [PERM]: { ts: PERM, created: clock, status: 'waiting', owner: '', ownerTitle: '', n: 0, ackTs: '', lastReply: PERM, progress: [], title: '명령 실행', link: '', notice: { kind: '승인', perm: true, label: '명령 실행' } } });
  clock = D(-1, 17, 20);
  await W.onMessage(msg({ ts: uts(), thread_ts: PERM, text: '이건 뭐야' }));
  // 09:00 전에는 안 엶
  clock = D(0, 8, 59);
  const n0 = top().length;
  assert.equal(await W.carryMorning(), 0);
  assert.equal(top().length, n0);
  clock = D(0, 9, 1);
  assert.equal(await W.carryMorning(), 2);
  const made = top().slice(n0);
  assert.deepEqual(made.map((c) => c.args.text).sort(), ['토큰 질문 2', '홈 실험 3']);
  const HOME_EXP = made.find((c) => c.args.text === '홈 실험 3').ts;
  const first = inThread(HOME_EXP)[0].args.text.split('\n');
  assert.match(first[0], /대화에서 이어 가요\.$/);
  const TQ = made.find((c) => c.args.text === '토큰 질문 2').ts;
  assert.ok(inThread(TQ)[0].args.text.includes('마지막으로 쓰신 글: 「하루 기준으로는?」'), inThread(TQ)[0].args.text);
  assert.equal(st().threads[HAS].carry.ts, HAS_TODAY, '오늘 이미 연 줄기는 잇기만');
  for (const x of [QUIET, DONE, NOTE, PERM]) assert.equal(st().threads[x].carry, undefined);
  assert.equal(st().tabGoal[WORKER.handle].ts, HOME_EXP);
  assert.ok(inThread(LIVE).some((c) => c.args.text === `오늘 대화로 이어 가요: <${link(HOME_EXP)}|홈 실험 3>`), '지난 대화에 이어 감 한 줄');
  // 같은 날 다시 돌아도(봇을 다시 켜도) 한 번만
  clock = D(0, 9, 30);
  assert.equal(await W.carryMorning(), 0);
  W.init();
  assert.equal(await W.carryMorning(), 0);
  assert.equal(top().length, n0 + 2);
  // 지휘자 아침 글이 같은 이름으로 오면 그 대화를 씀(새 뿌리 없음), 번호가 달라도 줄기가 같으면 같은 대화
  const g = await sc(['goal', 'new', '--topic', '홈 실험 3'], CONDUCTOR.handle, SID_C);
  assert.match(g.out, /같은 이름의 열린 목표 스레드가 있어 그 스레드를 써요/);
  assert.equal(tsOf(g.out), HOME_EXP);
  const g2 = await sc(['goal', 'new', '--topic', '토큰 질문 3'], CONDUCTOR.handle, SID_C);
  assert.equal(tsOf(g2.out), TQ, '봇이 연 대화를 목표로');
  assert.equal(st().threads[TQ].goal.topic, '토큰 질문 2');
  assert.equal(top().length, n0 + 2, '중복 대화 없음');
  // 지휘자가 지난 목표를 닫아도 지휘자가 쓰는 오늘 목표는 그대로
  assert.equal((await sc(['goal', 'done', LIVE], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal(st().threads[HOME_EXP].goal.done, undefined);
});

test('규칙 1 승인 카드 · 끝내기: 기다리는 카드는 첫 글에 수만 알리고 지난 대화에 둠, 지휘자가 쓰지 않은 이어 연 목표는 지난 목표를 닫을 때 함께 닫힘', async () => {
  const real = Date.now();
  clock = real - DAY;
  const OLD = await goalAt(real - DAY, '카드 기다림');
  assert.equal((await sc(['take', OLD])).code, 0);
  assert.equal((await sc(['ask', OLD, '--what', '저장소에 올리기', '--cmd', ['git', 'push', 'origin', 'main'].join(' '), '--ttl', '1440'])).code, 0);
  clock = Math.max(real, Date.parse(`${dayKey(real)}T09:00:10+09:00`));
  if (dayKey(clock) === dayKey(real - DAY)) clock += DAY;
  W.state().carryDay = '';
  assert.equal(await W.carryMorning(), 1);
  const NEW = st().threads[OLD].carry.ts;
  const text = inThread(NEW)[0].args.text;
  assert.ok(text.includes('기다리는 승인 카드 1개는 지난 대화에 그대로 있고, 누르면 그 자리에서 처리돼요.'), text);
  assert.equal(Object.values(st().cards)[0].thread, OLD);
  assert.equal((await sc(['goal', 'done', OLD], CONDUCTOR.handle, SID_C)).code, 0);
  assert.ok(st().threads[NEW].goal.done, '이어 연 목표도 닫힘');
  assert.ok(calls('chat.update').some((c) => c.args.ts === NEW && String(c.args.text).includes('끝남')));
});

test('시간이 지난 승인 카드와 답 없는 글도 오늘 대화로 이어짐(DESIGN 35 · 36): 첫 글에 수와 누를 버튼, 지난 대화의 버튼을 누르고 옛 번호로 낸 새 카드는 오늘 대화에, 오늘 대화의 답이 지난 대화 글의 답', async () => {
  const OLD = await goalAt(D(-1, 20), '꽃집 앱');
  assert.equal((await sc(['take', OLD])).code, 0);
  const A = 'a0000000aa';
  writeJson(join(P.requests(), `${A}.json`), { id: A, status: 'pending', thread: OLD, tab: WORKER.handle, session: SID_W, what: '저장소에 올리기', cmd: `cd '${WORK_DIR}' && ls`, cwd: WORK_DIR, home: WORK_DIR, created: clock, expires: D(0, 8), detail: '' });
  await W.processRequests();
  assert.ok(st().cards[A], '어제 저녁 카드');
  clock = D(-1, 20, 5);
  await W.onMessage(reply(OLD, '버튼 색도 바꿔 줘'));
  for (let i = 0; i < 4; i++) await W.deliverOnce();
  assert.equal(Object.values(st().unanswered).filter((u) => u.thread === OLD).length, 1);
  clock = D(0, 9, 1);
  await W.processRequests();
  assert.ok(st().expired[A]);
  W.state().carryDay = '';
  assert.equal(await W.carryMorning(), 1);
  const NEW = st().threads[OLD].carry.ts;
  const text = inThread(NEW)[0].args.text;
  assert.ok(text.includes('시간이 지나 닫힌 승인 요청 1개는 지난 대화에서 「승인 요청 다시 받기」를 누르면 새로 올라와요.'), text);
  assert.ok(!text.includes('기다리는 승인 카드'), text);
  assert.equal(Object.keys(st().unanswered).length, 1, '09:00 첫 글은 답이 아님');
  const press = { type: 'block_actions', user: { id: OWNER, team_id: 'T1' }, channel: { id: CHANNEL }, message: { ts: st().expired[A].cardTs }, actions: [{ action_id: 'sc_again', value: A }] };
  assert.equal(await W.onInteractive(press), 'again');
  for (let i = 0; i < 4; i++) await W.deliverOnce();
  assert.ok(sent().some((l) => l.handle === WORKER.handle && l.text.includes(`--replaces ${A}`)));
  clock += 60000;
  outboxNote(NEW, '지금 하고 있어요.');
  await W.processOutbox();
  assert.deepEqual(st().unanswered, {}, '오늘 대화의 답');
  // sc 는 제 시계로 시간을 적으니 시험 시계를 되돌리고 냄
  clock = Date.now();
  const r = await sc(['ask', OLD, '--what', '저장소에 다시 올리기', '--cmd', ['git', 'push', 'origin', 'v2'].join(' '), '--replaces', A]);
  assert.equal(r.code, 0, r.err);
  const [B] = Object.keys(st().cards);
  assert.equal(st().cards[B].thread, NEW);
  assert.equal(st().expired[A].renewed.id, B);
});

test('설정 carry: false 면 지난 대화 글도 그 자리, 09:00 에도 안 엶', async () => {
  config({ carry: false });
  W.init();
  const OLD = await goalAt(D(-1, 10), '꺼 둔 일');
  clock = D(0, 10);
  const n0 = top().length;
  await W.onMessage(reply(OLD, '오늘 거'));
  assert.equal(top().length, n0);
  assert.ok(existsSync(join(P.thread(OLD), 'in-001.md')));
  assert.equal(await W.carryMorning(), 0);
});

test('규칙 1 이어 연 줄기: 사흘 동안 아무 글이 없어도 닫힐 때까지 매일 09:00 에 「이름 + 다음 번호」로 열림, --from 으로 이은 줄기도', async () => {
  const A1 = await goalAt(D(-5, 10), '정산 점검');
  clock = D(-4, 9, 30);
  const g = await sc(['goal', 'new', '--topic', '정산 점검 2', '--from', A1], CONDUCTOR.handle, SID_C);
  const A2 = tsOf(g.out);
  const QUIET = await goalAt(D(-4, 10), '안 이은 일');
  // 넷째 날 09:00: 사흘 조용해도 이은 줄기는 열림, 한 번도 이은 적 없는 조용한 대화는 안 엶
  clock = D(0, 9, 1);
  assert.equal(await W.carryMorning(), 1);
  const A3 = st().threads[A2].carry.ts;
  assert.equal(st().threads[A3].goal.topic, '정산 점검 3');
  assert.equal(st().threads[QUIET].carry, undefined);
  // 다음 날도(봇이 도는 차례 tick 에서)
  clock = D(1, 9, 1);
  const k = top().length;
  await W.tick();
  assert.equal(top().length, k + 1);
  assert.equal(st().threads[st().threads[A3].carry.ts].goal.topic, '정산 점검 4');
  // 닫으면 그만(지난 목표를 닫으면 봇이 이어 연 것도 함께 닫힘)
  assert.equal((await sc(['goal', 'done', A2], CONDUCTOR.handle, SID_C)).code, 0);
  clock = D(2, 9, 1);
  assert.equal(await W.carryMorning(), 0);
});

test('sc goal done 은 사용자가 연 대화(목표 아님)도 닫음: 슬랙에는 아무것도 안 올리고, 봇이 이어 연 대화도 함께, 다시 쓰면 다음 번호로 이어 감', async () => {
  clock = D(-1, 15);
  const first = msg({ ts: uts(), text: '토큰 질문' });
  await W.onMessage(first);
  clock = D(0, 9, 1);
  assert.equal(await W.carryMorning(), 1);
  const NEW = st().threads[first.ts].carry.ts;
  clock = D(0, 10);
  const k = posts().length;
  const u = calls('chat.update').length;
  const d = await sc(['goal', 'done', first.ts], CONDUCTOR.handle, SID_C);
  assert.equal(d.code, 0, d.err);
  assert.match(d.out, /^대화 \d+\.\d+ 를 닫았어요\(봇 기록만, 슬랙에는 아무것도 안 씀\)/);
  assert.equal(posts().length, k);
  assert.equal(calls('chat.update').length, u);
  assert.equal(st().threads[first.ts].status, 'done');
  assert.equal(st().threads[NEW].status, 'done', '이어 연 대화도');
  clock = D(0, 11);
  const n0 = top().length;
  await W.onMessage(reply(first.ts, '하나만 더'));
  // 닫힌 뒤 다시 쓰면 끝난 대화가 아니라 「같은 이름 + 다음 번호」로 새로(맡을 탭이 끝난 대화를 못 맡던 일)
  const N3 = st().threads[first.ts].carry.ts;
  assert.notEqual(N3, NEW);
  assert.equal(top().length, n0 + 1);
  assert.equal(top().at(-1).args.text, '토큰 질문 3');
  assert.ok(existsSync(join(P.thread(N3), 'in-001.md')));
  // 결과만 올라간 대화는 닫힌 것이 아니라 다음 날 이어 엶, sc goal done 으로 닫은 줄기는 안 엶
  st().threads[N3].status = 'done';
  writeFileSync(P.bot(), JSON.stringify(st()));  // sc 는 다른 프로세스라 파일을 읽음. 안 쓰면 봇이 우연히 저장한 때만 통과해 설치가 멈출 수 있음
  assert.equal(await sc(['show', N3], CONDUCTOR.handle, SID_C).then((r) => /결과만 올라감, 안 닫힘/.test(r.out)), true);
  assert.equal((await sc(['goal', 'done', N3], CONDUCTOR.handle, SID_C)).code, 0);
  assert.ok(st().threads[N3].closedAt);
  clock = D(1, 9, 1);
  assert.equal(await W.carryMorning(), 0, '닫힌 줄기는 안 엶');
  assert.equal((await sc(['goal', 'done', '1732400000.999999'], CONDUCTOR.handle, SID_C)).code !== 0, true, '모르는 번호는 거절');
});

test('규칙 2 질문 · 현황: 지난 대화에 열린 질문에 단 답은 옮겨도 그 질문을 닫음, 「지금 뭐 해?」 현황에서 이어진 지난 대화는 빠짐', async () => {
  const OLD = await goalAt(D(-1, 10), '키 교체');
  assert.equal((await sc(['take', OLD])).code, 0);
  clock = D(-1, 11);
  const q = await sc(['say', OLD, '--question', '테스트 키로 먼저 붙일까요?', '--user-share'], CONDUCTOR.handle, SID_C);
  assert.equal(q.code, 0, q.err);
  assert.ok(st().threads[OLD].question);
  clock = D(0, 10);
  await W.onMessage(reply(OLD, '응 테스트 키로 먼저'));
  const NEW = st().threads[OLD].carry.ts;
  await W.deliverOnce();
  assert.ok(sent().some((x) => x.handle === CONDUCTOR.handle && x.text.includes(`오늘 대화(스레드 ${NEW})`)), JSON.stringify(sent()));
  assert.equal(st().threads[OLD].question, null, '지난 대화의 질문이 닫힘');
  const rep = W.overviewReport(null, '');
  assert.ok(rep.includes('키 교체 2') && !/키 교체(?! 2)/.test(rep.replace(/키 교체 2/g, '')), rep);
});

test('sc goal link: 지휘자가 이미 연 대화에 지난 대화 여럿을 번호로 이음(새 뿌리 없음), 다시 이어도 글 안 씀, 고리 · 닫힌 대화 · 지휘자 아닌 탭은 거절', async () => {
  const A = await goalAt(D(-6, 10), '다른 팀에 보낼 문안');
  clock = D(-5, 11);
  const B = msg({ ts: uts(), text: '보낼 문안 하나 더' });
  await W.onMessage(B);
  clock = D(-4, 12);
  const NB = uts();
  Object.assign(W.state().threads, { [NB]: { ts: NB, created: clock, status: 'waiting', owner: '', ownerTitle: '', n: 0, ackTs: '', lastReply: NB, progress: [], title: '문안 결정', link: '', notice: { kind: '결정', label: '문안 결정' } } });
  const TODAY = await goalAt(D(0, 9, 30), '다른 팀에 보낼 문안 2');
  const roots = top().length;
  const k = posts().length;
  const l = await sc(['goal', 'link', TODAY, '--from', A, '--from', B.ts, '--from', NB], CONDUCTOR.handle, SID_C);
  assert.equal(l.code, 0, l.err);
  assert.match(l.out, /지난 대화 3개를 새로 이었어요/);
  assert.equal(top().length, roots, '새 뿌리 없음');
  for (const x of [A, B.ts, NB]) {
    assert.equal(st().threads[x].carry.ts, TODAY);
    assert.ok(inThread(x).some((c) => c.args.text === `오늘 대화로 이어 가요: <${link(TODAY)}|다른 팀에 보낼 문안 2>`), x);
  }
  const here = inThread(TODAY).filter((c) => c.args.text.startsWith('지난 대화'));
  assert.equal(here.length, 1, '이 대화에는 한 줄');
  assert.ok(here[0].args.text.startsWith('지난 대화 3개에서 이어 가요: ') && here[0].args.text.includes(`<${link(NB)}|문안 결정>`), here[0].args.text);
  assert.equal(posts().length, k + 4);
  // 다시 이어도 글 안 씀
  const l2 = await sc(['goal', 'link', TODAY, '--from', A], CONDUCTOR.handle, SID_C);
  assert.match(l2.out, /지난 대화 0개를 새로 이었어요/);
  assert.equal(posts().length, k + 4);
  // 이은 지난 대화에 사용자가 쓰면 그 대화로
  clock = D(0, 11);
  await W.onMessage(reply(B.ts, '이거 오늘 거로'));
  assert.equal(top().length, roots);
  assert.ok(existsSync(join(P.thread(TODAY), 'in-001.md')));
  // 고리(이 대화 뒤로 이어진 대화를 앞으로 잇기)는 건너뜀
  assert.match((await sc(['goal', 'link', A, '--from', TODAY], CONDUCTOR.handle, SID_C)).out, /지난 대화 0개/);
  assert.equal(st().threads[TODAY].carry, undefined);
  // 지휘자 아닌 탭 · 모르는 번호 · --from 없음 · 닫힌 대화는 거절
  assert.notEqual((await sc(['goal', 'link', TODAY, '--from', A])).code, 0);
  assert.notEqual((await sc(['goal', 'link', TODAY, '--from', '1732400000.999999'], CONDUCTOR.handle, SID_C)).code, 0);
  assert.notEqual((await sc(['goal', 'link', TODAY], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal((await sc(['goal', 'done', TODAY], CONDUCTOR.handle, SID_C)).code, 0);
  const c = await sc(['goal', 'link', TODAY, '--from', A], CONDUCTOR.handle, SID_C);
  assert.notEqual(c.code, 0);
  assert.match(c.err, /닫힌 대화에는 잇지 않음/);
});

test('작업 끝 검토: 일반 대화를 닫아도 지휘자 목표는 그대로, 기록 답 물음 글은 09:00 에 안 엶, 같은 줄기 오늘 목표끼리 안 이음, 받아 쓴 대화에서 닫기 멈춤', async () => {
  // 사용자가 연 대화 B 를 지휘자 오늘 목표로 이은 뒤 B 를 닫아도 오늘 목표는 열린 채
  clock = D(-1, 15);
  const B = msg({ ts: uts(), text: '메신저 조직도' });
  await W.onMessage(B);
  const TODAY = await goalAt(D(0, 9, 10), '요약 한 장 정리 2');
  assert.equal((await sc(['goal', 'link', TODAY, '--from', B.ts], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal((await sc(['goal', 'done', B.ts], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal(st().threads[B.ts].status, 'done');
  assert.equal(st().threads[TODAY].goal.done, undefined, '지휘자 목표는 안 닫힘');
  assert.notEqual(st().threads[TODAY].status, 'done');
  // 어제 새 글로 「어디까지 했어?」(기록 답) → 09:00 에 「어디까지 했어? 2」를 열지 않음
  clock = D(-1, 16);
  const ASK = msg({ ts: uts(), text: '어디까지 했어?' });
  assert.equal(await W.onMessage(ASK), 'status');
  assert.equal(st().threads[ASK.ts].status, 'asked');
  // 같은 줄기 오늘 목표 둘은 서로 잇지 않음(옮김 · sc 바꿔 내기가 다른 목표로 가지 않게)
  const G3 = await goalAt(D(0, 8, 0), '홈 실험 3');
  const G4 = await goalAt(D(0, 8, 30), '홈 실험 4');
  clock = D(0, 9, 1);
  W.state().carryDay = '';
  await W.carryMorning();
  assert.equal(st().threads[ASK.ts].carry, undefined);
  assert.equal(st().threads[G3].carry, undefined);
  assert.equal(st().threads[G4].carry, undefined);
  assert.ok(!top().some((c) => c.args.text === '어디까지 했어? 2'));
  // 받아 쓴 대화 뒤 봇 대화는 지난 목표를 닫아도 남음: A → X(받아 씀) → Y(봇)
  const A = await goalAt(D(-3, 10), '정산 대조');
  clock = D(-2, 9, 1);
  W.state().carryDay = '';
  await W.carryMorning();
  const X = st().threads[A].carry.ts;
  clock = D(-2, 9, 30);
  assert.equal(tsOf((await sc(['goal', 'new', '--topic', '정산 대조 2'], CONDUCTOR.handle, SID_C)).out), X);
  assert.ok(st().threads[X].goal.adopted);
  clock = D(-1, 9, 1);
  W.state().carryDay = '';
  await W.carryMorning();
  const Y = st().threads[X].carry.ts;
  assert.equal(st().threads[Y].goal.topic, '정산 대조 3');
  clock = D(-1, 12);
  assert.equal((await sc(['goal', 'done', A], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal(st().threads[X].goal.done, undefined, '받아 쓴 대화는 그대로');
  assert.equal(st().threads[Y].goal.done, undefined, '그 뒤 봇 대화도 그대로');
});

test('작업 끝 검토: 봇이 09:00 에 연 대화가 있는데 지휘자가 이름을 바꿔 --from 으로 이으면 봇 대화는 그리로 이어 닫히고 다음 날 줄기가 하나', async () => {
  const OLD = await goalAt(D(-1, 10), '홈 실험 2');
  assert.equal((await sc(['take', OLD])).code, 0);
  const OLD2 = await goalAt(D(-1, 11), '정산 대조');
  clock = D(0, 9, 1);
  await W.carryMorning();
  const BOT = st().threads[OLD].carry.ts;
  const BOT2 = st().threads[OLD2].carry.ts;
  assert.equal(st().tabGoal[WORKER.handle].ts, BOT);
  clock = D(0, 9, 20);
  const g = await sc(['goal', 'new', '--topic', '홈 화면 실험', '--from', OLD], CONDUCTOR.handle, SID_C);
  assert.equal(g.code, 0, g.err);
  const NEW = tsOf(g.out);
  assert.notEqual(NEW, BOT);
  assert.ok(st().threads[BOT].goal.done && st().threads[BOT].status === 'done', '봇 대화는 닫힘');
  assert.equal(st().threads[BOT].carry.ts, NEW);
  assert.equal(st().tabGoal[WORKER.handle].ts, NEW, '붙은 탭은 새 목표로');
  assert.ok(st().threads[NEW].workers.some((w) => w.tab === WORKER.handle));
  assert.ok(inThread(BOT).some((c) => c.args.text === `오늘 대화로 이어 가요: <${link(NEW)}|홈 화면 실험>`));
  // 같은 것을 다시 이어도(지난 대화 → 봇 대화 → 지휘자 목표) 아무것도 더 올리지 않음
  const k0 = posts().length;
  const again = await sc(['goal', 'link', NEW, '--from', OLD, '--from', BOT], CONDUCTOR.handle, SID_C);
  assert.equal(again.code, 0, again.err);
  assert.equal(posts().length, k0, JSON.stringify(posts().slice(k0).map((c) => c.args.text)));
  // 봇 대화를 먼저 이은 뒤 그 앞 지난 대화를 이어도 이미 이어진 고리라 건너뜀
  assert.equal((await sc(['goal', 'link', NEW, '--from', BOT2], CONDUCTOR.handle, SID_C)).code, 0);
  const k1 = posts().length;
  assert.equal((await sc(['goal', 'link', NEW, '--from', OLD2], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal(posts().length, k1, JSON.stringify(posts().slice(k1).map((c) => c.args.text)));
  assert.equal(st().threads[OLD2].carry.ts, BOT2);
  // 다음 날 09:00: 이 일은 「홈 화면 실험 2」 하나만
  clock = D(1, 9, 1);
  const k = top().length;
  assert.equal(await W.carryMorning(), 1);
  assert.equal(top().at(-1).args.text, '홈 화면 실험 2');
  assert.equal(top().length, k + 1);
});

test('작업 끝 검토: 지난 알림판 글 · 열린 결정 항목에 단 답은 옮겨도 그 항목 · 「답 전할 곳」 안내가 파일에, 물음표 없는 답도 질문 답으로', async () => {
  const OLD = await goalAt(D(-1, 10), '메뉴 정리');
  W.state().threads[OLD].subs = [{ kind: '결정', item: 12, from: '홈 - 메뉴', to: '홈 - 메뉴', text: '메뉴 순서를 1안 · 2안 중 고를까요?', id: 'n1' }];
  clock = D(-1, 11);
  assert.equal((await sc(['say', OLD, '--question', '테스트 키로 먼저 붙일까요?', '--user-share'], CONDUCTOR.handle, SID_C)).code, 0);
  clock = D(0, 10);
  assert.equal(await W.onMessage(reply(OLD, '진행 상황 알려줘')), 'reply', '열린 질문에 단 답이라 기록 답이 아님');
  const NEW = st().threads[OLD].carry.ts;
  const doc = readFileSync(join(P.thread(NEW), 'in-001.md'), 'utf8');
  assert.ok(doc.includes('## 옮기기 전 대화에 이어 단 열린 항목') && doc.includes('메뉴 순서를 1안'), doc.slice(0, 600));
  await W.deliverOnce();
  // 알림판 글(사용자 답글 있음)에 단 답: 큐 표시 · 탭 줄 · 안내 줄
  clock = D(-1, 17);
  const NB = uts();
  Object.assign(W.state().threads, { [NB]: { ts: NB, created: clock, status: 'waiting', owner: '', ownerTitle: '', n: 0, ackTs: '', lastReply: NB, progress: [], title: '보낼 문안', link: '', notice: { kind: '결정', label: '보낼 문안', to: '홈 - 문안', text: '보낼 문안을 이대로 둘까요?' } } });
  clock = D(0, 11);
  await W.onMessage(reply(NB, '2번으로 해'));
  const N2 = st().threads[NB].carry.ts;
  const d2 = readFileSync(join(P.thread(N2), 'in-001.md'), 'utf8');
  assert.ok(d2.includes('알림판 글에 단 답이에요') && d2.includes('## 옮기기 전 대화의 첫 글'), d2.slice(0, 800));
  const it = st().queue.find((x) => x.thread === N2);
  assert.ok(it && it.notice === true && it.carried === NB);
  await W.deliverOnce();
  assert.ok(sent().some((x) => x.text.includes(`지난 날짜 알림판 · 승인 글(스레드 ${NB})`)), JSON.stringify(sent().map((x) => x.text)));
});

test('작업 끝 검토: 오늘 대화를 열며 저장할 때 처리 중인 글은 받은 글 목록에서 빠짐(그 사이 꺼지면 다시 받게), 마지막 글 줄은 받은 글 파일에서도 읽음, 처음 켤 때 09:00 이 지났으면 그날은 건너뜀', async () => {
  const OLD = await goalAt(D(-1, 10), '배포 점검');
  clock = D(-1, 11);
  await W.onMessage(reply(OLD, '어제 쓴 말 한 줄'));
  delete W.state().threads[OLD].lastText; // 이 판 전에 받은 대화처럼
  clock = D(0, 10);
  const m = reply(OLD, '오늘 거');
  let seenOnDisk = null;
  globalThis.__slackFailFn = (method, a) => {
    if (seenOnDisk === null && method === 'chat.postMessage' && a.thread_ts && String(a.text).includes('대화에서 이어 가요')) seenOnDisk = JSON.parse(readFileSync(P.bot(), 'utf8')).seen.includes(m.ts);
    return '';
  };
  await W.onMessage(m);
  globalThis.__slackFailFn = null;
  assert.equal(seenOnDisk, false, '넘길 줄을 남기기 전 저장에는 그 글이 없음');
  assert.ok(JSON.parse(readFileSync(P.bot(), 'utf8')).seen.includes(m.ts), '줄을 남긴 뒤에는 있음');
  // 마지막 글 줄: lastText 가 없으면 받은 글 파일(빈 줄 뒤 울타리)에서
  const OLD2 = await goalAt(D(0, 12), '키 교체');
  clock = D(0, 13);
  await W.onMessage(reply(OLD2, '테스트 키부터\n둘째 줄'));
  delete W.state().threads[OLD2].lastText;
  clock = D(1, 9, 1);
  W.state().carryDay = '';
  await W.carryMorning();
  const N2 = carryEndOf(OLD2);
  assert.ok(inThread(N2)[0].args.text.includes('마지막으로 쓰신 글: 「테스트 키부터」'), inThread(N2)[0].args.text);
  // 처음 켤 때(이 판 전 기록, carryDay 없음) 09:00 뒤면 그날은 건너뜀
  clock = D(2, 15);
  const raw = JSON.parse(readFileSync(P.bot(), 'utf8'));
  delete raw.carryDay;
  writeFileSync(P.bot(), JSON.stringify(raw));
  W.init();
  assert.equal(W.state().carryDay, dayKey(clock));
  assert.equal(await W.carryMorning(), 0);
});
const carryEndOf = (ts) => { let t = st().threads[ts]; while (t.carry?.ts && st().threads[t.carry.ts] && t.carry.ts !== t.ts) t = st().threads[t.carry.ts]; return t.ts; };

test('둘째 검토: 봇이 연 대화를 --from 으로 바로 이어도 넘기고 닫음(맡은 탭 · 알림 한 번), 봇 대화에 모으면 받아 쓴 것, 단추 답은 마지막 글 줄에서 뺌', async () => {
  // 사용자가 연 대화(맡은 탭 있음) → 09:00 「… 2」(봇, 목표 아님) → 지휘자가 그 봇 대화를 바로 --from
  clock = D(-1, 15);
  const Um = msg({ ts: uts(), text: '메신저 권한 정리' });
  await W.onMessage(Um);
  const U = Um.ts;
  await W.deliverOnce();
  const tu = await sc(['take', U]);
  assert.equal(tu.code, 0, tu.err);
  assert.equal(st().threads[U].owner, WORKER.handle);
  // 지휘자 목표 둘(하나는 지난 대화 → 봇 대화 차례로 이을 것, 하나는 봇 대화에 모을 것)
  const G = await goalAt(D(-1, 10), '정산 대조');
  const H = await goalAt(D(-1, 11), '배포 점검');
  clock = D(-1, 12);
  const Km = msg({ ts: uts(), text: '키 교체 질문' });
  await W.onMessage(Km);
  const K = Km.ts;
  const Zm = msg({ ts: uts(), text: '배포 기록 질문' });
  await W.onMessage(Zm);
  const Z = Zm.ts;
  clock = D(-1, 12, 30);
  const Vm = msg({ ts: uts(), text: '광고 문구 검토' });
  await W.onMessage(Vm);
  const V = Vm.ts;
  await W.deliverOnce();
  assert.equal((await sc(['take', V])).code, 0);
  const Y = (await (async () => { clock = D(-3, 10); const m = msg({ ts: uts(), text: '옛 메모' }); await W.onMessage(m); return m.ts; })());
  // 마지막 글 줄: 단추 답 파일이 가장 새 것이어도 그 앞 사용자 글
  clock = D(-1, 13);
  await W.onMessage(reply(H, '테스트 키부터 붙여'));
  delete W.state().threads[H].lastText;
  const t = st().threads[H];
  writeFileSync(join(P.thread(H), 'in-099.md'), W.inDoc({ t, n: 99, isReply: true, text: '예', urls: [], files: [], link: '', gotAt: clock, postedAt: clock, late: false, button: '예' }));
  clock = D(0, 9, 1);
  await W.carryMorning();
  const U2 = st().threads[U].carry.ts;
  const BG = st().threads[G].carry.ts;
  const BH = st().threads[H].carry.ts;
  assert.equal(st().threads[U2].owner, WORKER.handle);
  assert.ok(inThread(BH)[0].args.text.includes('마지막으로 쓰신 글: 「테스트 키부터 붙여」'), inThread(BH)[0].args.text);
  clock = D(0, 9, 20);
  // 봇 대화를 바로 --from: 닫히고 맡은 탭은 새 목표에 붙음
  const a = await sc(['goal', 'new', '--topic', '메신저 권한', '--from', U2], CONDUCTOR.handle, SID_C);
  assert.equal(a.code, 0, a.err);
  const NA = tsOf(a.out);
  assert.equal(st().threads[U2].status, 'done');
  assert.equal(st().threads[U2].carry.ts, NA);
  assert.ok(st().threads[NA].workers.some((w) => w.tab === WORKER.handle));
  assert.equal(st().tabGoal[WORKER.handle].ts, NA);
  assert.equal(inThread(U2).filter((c) => c.args.text.startsWith('오늘 대화로 이어 가요')).length, 1);
  // 지난 대화 → 그 봇 대화 차례로 이어도 첫 줄은 지난 대화 하나, 봇 대화 알림은 한 번
  const b = await sc(['goal', 'new', '--topic', '정산 확인', '--from', G, '--from', BG], CONDUCTOR.handle, SID_C);
  assert.equal(b.code, 0, b.err);
  const NB = tsOf(b.out);
  assert.ok(st().threads[BG].goal.done && st().threads[BG].status === 'done');
  assert.ok(inThread(NB).some((c) => /^(어제|\d+월 \d+일) <[^>]+\|정산 대조> 대화에서 이어 가요\.$/.test(c.args.text)), JSON.stringify(inThread(NB).map((c) => c.args.text)));
  assert.equal(inThread(BG).filter((c) => c.args.text.startsWith('오늘 대화로 이어 가요')).length, 1);
  // 같은 날 같은 줄기로 다시 열어도 이미 넘긴 봇 대화는 받아 쓰지 않음
  const c = await sc(['goal', 'new', '--topic', '정산 대조 2'], CONDUCTOR.handle, SID_C);
  assert.notEqual(tsOf(c.out), BG);
  // 봇 대화에 다른 지난 대화를 모으면 받아 쓴 것: 그 앞 목표를 닫아도 남음
  assert.equal((await sc(['goal', 'link', BH, '--from', Z], CONDUCTOR.handle, SID_C)).code, 0);
  assert.ok(st().threads[BH].goal.adopted);
  assert.equal((await sc(['goal', 'done', H], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal(st().threads[BH].goal.done, undefined);
  // 이미 닫은 봇 대화는 다시 넘기지 않음(알림 한 번, 고리 그대로)
  assert.equal((await sc(['goal', 'link', NB, '--from', U], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal(st().threads[U2].carry.ts, NA);
  assert.equal(inThread(U2).filter((c) => c.args.text.startsWith('오늘 대화로 이어 가요')).length, 1);
  // 받아 쓴 봇 대화를 다른 대화로 이으면, 같은 줄기로 새로 열어도 그 대화를 받아 쓰지 않음
  assert.equal((await sc(['goal', 'link', NB, '--from', BH], CONDUCTOR.handle, SID_C)).code, 0);
  assert.notEqual(st().threads[BH].status, 'done');
  const d = await sc(['goal', 'new', '--topic', '배포 점검 3'], CONDUCTOR.handle, SID_C);
  assert.equal(d.code, 0, d.err);
  assert.notEqual(tsOf(d.out), BH);
  // 목표 아닌 봇 대화도 같음
  const K2 = st().threads[K].carry.ts;
  assert.equal((await sc(['goal', 'link', K2, '--from', Y], CONDUCTOR.handle, SID_C)).code, 0);
  assert.ok(st().threads[K2].adopted);
  assert.equal((await sc(['goal', 'done', K], CONDUCTOR.handle, SID_C)).code, 0);
  assert.notEqual(st().threads[K2].status, 'done');
  // 목표 아닌 대화로 이으면 봇 대화의 맡은 탭이 그 대화로
  const V2 = st().threads[V].carry.ts;
  clock = D(0, 9, 40);
  const Tm = msg({ ts: uts(), text: '오늘 새 얘기' });
  await W.onMessage(Tm);
  assert.equal((await sc(['goal', 'link', Tm.ts, '--from', V2], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal(st().threads[V2].status, 'done');
  assert.equal(st().threads[Tm.ts].owner, WORKER.handle);
});

test('같은 줄기 오늘 목표가 끝났으면 지난 대화에 쓴 글은 「같은 이름 + 다음 번호」로 새로 열어 맡을 수 있게, 09:00 규칙은 끝난 목표에 잇기만', async () => {
  clock = D(-1, 15);
  const m = msg({ ts: uts(), text: '모니터' });
  await W.onMessage(m);
  const OLD = m.ts;
  await W.deliverOnce();
  assert.equal((await sc(['take', OLD])).code, 0);
  W.state().carryDay = dayKey(D(0, 9));
  const G2 = await goalAt(D(0, 9, 30), '모니터 2');
  clock = D(0, 10);
  assert.equal((await sc(['goal', 'done', G2], CONDUCTOR.handle, SID_C)).code, 0);
  clock = D(0, 13, 5);
  await W.onMessage(reply(OLD, '모니터 하나 더 연결했어'));
  const NEW = st().threads[OLD].carry.ts;
  assert.notEqual(NEW, G2, '끝난 목표로 옮기지 않음');
  assert.equal(st().threads[NEW].title, '모니터 3');
  assert.notEqual(st().threads[NEW].status, 'done');
  assert.ok(st().threads[G2].goal.done, '지휘자가 끝낸 목표는 그대로');
  assert.ok(existsSync(join(P.thread(NEW), 'in-001.md')));
  const tk = await sc(['take', NEW]);
  assert.equal(tk.code, 0, tk.err);
  // 같은 날 또 쓰면 같은 대화
  clock = D(0, 13, 20);
  await W.onMessage(reply(OLD, '해상도도 봐 줘'));
  assert.equal(st().threads[OLD].carry.ts, NEW);
  assert.ok(existsSync(join(P.thread(NEW), 'in-002.md')));
  // 오늘 이어 연 대화도 닫힌 뒤 다시 쓰면 다음 번호
  assert.equal((await sc(['goal', 'done', NEW], CONDUCTOR.handle, SID_C)).code, 0);
  clock = D(0, 15);
  await W.onMessage(reply(OLD, '하나만 더'));
  const N4 = st().threads[OLD].carry.ts;
  assert.notEqual(N4, NEW);
  assert.equal(st().threads[N4].title, '모니터 4');
  // 09:00 규칙: 오늘 같은 줄기 목표가 끝났으면 잇기만(새로 안 엶)
  clock = D(0, 16);
  const H = await goalAt(D(-1, 11), '배포 점검');
  const H2 = await goalAt(D(1, 8, 30), '배포 점검 2');
  clock = D(1, 8, 40);
  assert.equal((await sc(['goal', 'done', H2], CONDUCTOR.handle, SID_C)).code, 0);
  clock = D(1, 9, 1);
  const k = top().length;
  await W.carryMorning();
  assert.equal(st().threads[H].carry?.ts, H2);
  assert.ok(!top().slice(k).some((c) => c.args.text === '배포 점검 3'));
});

test('규칙 3: 오늘 끝낸 목표 · 목표 아닌 대화 · 알림판 글에 사용자가 바로 쓰면 그 자리에서 다시 엶(끝남 걷기 · 붙은 탭 되살리기 · 맡기), 세션 · 지휘자 글 · 기록 답 물음으로는 안 엶', async () => {
  // 탭이 닫기 전부터 맡아 둔 사용자 일(안 끝남)은 되살리기를 막지 않음
  clock = D(0, 9);
  const q = msg({ ts: uts(), text: '닫기 전부터 맡은 일' });
  await W.onMessage(q);
  await W.deliverOnce();
  assert.equal((await sc(['take', q.ts])).code, 0);
  // 목표: 지휘자가 연 오늘 목표를 탭이 맡고, 지휘자가 닫음
  const G = await goalAt(D(0, 9, 30), '화면 정리');
  assert.equal((await sc(['take', G])).code, 0);
  clock = D(0, 10);
  assert.equal((await sc(['goal', 'done', G], CONDUCTOR.handle, SID_C)).code, 0);
  assert.ok(st().threads[G].goal.done);
  assert.equal(st().tabGoal[WORKER.handle], undefined, '닫으면 붙은 탭이 풀림');
  assert.deepEqual(st().threads[G].goal.doneTabs.map((w) => w.tab), [WORKER.handle], '풀린 탭을 적어 둠');
  assert.notEqual((await sc(['take', G])).code, 0, '끝난 목표는 못 맡음');
  // 세션 · 지휘자 글로는 다시 열지 않음
  clock = D(0, 10, 10);
  assert.equal((await sc(['say', G, '--progress', '정리 마무리 중'], CONDUCTOR.handle, SID_C)).code, 0);
  assert.ok(st().threads[G].goal.done, '지휘자 글로는 안 엶');
  // 사용자가 바로 쓰면 그 자리에서 다시 엶
  clock = D(0, 10, 30);
  const n0 = top().length;
  assert.equal(await W.onMessage(reply(G, '하나만 더 고쳐 줘')), 'reply');
  const g = st().threads[G];
  assert.equal(g.goal.done, undefined);
  assert.equal(g.status, 'working');
  assert.equal(g.reopened, clock);
  assert.equal(g.touched, clock, '머리 반응이 바로 멈춤으로 가지 않게');
  assert.equal(g.carry, undefined, '다음 번호로 옮기지 않음');
  assert.equal(top().length, n0, '새 대화 안 엶');
  assert.equal(st().tabGoal[WORKER.handle]?.ts, G, '닫기 전 붙은 탭을 되살림');
  assert.equal(st().tabGoal[WORKER.handle].session, SID_W, '적어 둔 세션도 그대로');
  assert.ok(!st().rootRedo?.ts?.includes(G), '걷었으면 다시 할 줄에 안 넣음');
  const up = calls('chat.update').filter((c) => c.args.ts === G).at(-1);
  assert.equal(up.args.text, '화면 정리', '뿌리 글 「끝남」을 걷음');
  assert.ok(existsSync(join(P.thread(G), 'in-001.md')), '받은 글 파일은 그 대화 번호로');
  await W.deliverOnce();
  assert.ok(sent().some((x) => x.handle === CONDUCTOR.handle && x.text.includes(`끝났던 대화(스레드 ${G})라 봇이 다시 열었어요`)), '지휘자 줄에 다시 엶');
  const tk = await sc(['take', G]);
  assert.equal(tk.code, 0, tk.err);
  const sh = await sc(['show', G], CONDUCTOR.handle, SID_C);
  assert.match(sh.out, /다시 엶: \d\d:\d\d 끝난 대화에 사용자가 글을 써서/);
  // 뿌리 고치기가 실패하면 나중에 다시(뿌리 다시 고치기 줄에)
  assert.equal((await sc(['goal', 'done', G], CONDUCTOR.handle, SID_C)).code, 0);
  globalThis.__slackFailFn = (m, a) => (m === 'chat.update' && a.ts === G ? 'ratelimited' : null);
  clock = D(0, 10, 40);
  await W.onMessage(reply(G, '하나 더'));
  assert.equal(st().threads[G].goal.done, undefined);
  assert.ok(st().rootRedo?.ts.includes(G), '못 걷은 「끝남」은 다시 할 줄에');
  globalThis.__slackFailFn = null;
  // 닫은 뒤 다른 일을 맡은 탭은 되살리지 않음, 이 판 전에 닫혀 적은 것이 없으면 하루 안에 붙은 탭에서
  const G2 = await goalAt(D(0, 11), '현황판 수정');
  assert.equal((await sc(['take', G2])).code, 0);
  clock = D(0, 11, 10);
  assert.equal((await sc(['goal', 'done', G2], CONDUCTOR.handle, SID_C)).code, 0);
  delete st().threads[G2].goal.doneTabs;
  const p = msg({ ts: uts(), text: '다른 일' });
  await W.onMessage(p);
  await W.deliverOnce();
  assert.equal((await sc(['take', p.ts])).code, 0);
  clock = D(0, 11, 30);
  await W.onMessage(reply(G2, '이것도 봐 줘'));
  assert.equal(st().threads[G2].goal.done, undefined);
  assert.notEqual(st().tabGoal[WORKER.handle]?.ts, G2, '다른 일을 맡은 탭은 그대로');
  st().threads[p.ts].status = 'done';
  assert.equal((await sc(['goal', 'done', G2], CONDUCTOR.handle, SID_C)).code, 0);
  delete st().threads[G2].goal.doneTabs;
  clock = D(0, 11, 40);
  await W.onMessage(reply(G2, '마지막'));
  assert.equal(st().tabGoal[WORKER.handle]?.ts, G2, '적은 것이 없으면 붙은 탭 목록에서');
  assert.equal(st().tabGoal[WORKER.handle].session, '', '세션은 모름');

  // 목표 아닌 대화: 오늘 사용자가 연 대화를 지휘자가 닫음 → 다시 쓰면 그 자리, 받음 글을 고침
  clock = D(0, 12);
  const u = msg({ ts: uts(), text: '토큰 질문' });
  await W.onMessage(u);
  await W.deliverOnce();
  const ack = st().threads[u.ts].ackTs;
  assert.ok(ack);
  clock = D(0, 12, 10);
  assert.equal((await sc(['goal', 'done', u.ts], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal(st().threads[u.ts].status, 'done');
  // 「어디까지 했어?」 기록 답 물음은 다시 열지 않음
  clock = D(0, 12, 20);
  assert.equal(await W.onMessage(reply(u.ts, '어디까지 했어?')), 'status');
  assert.equal(st().threads[u.ts].status, 'done');
  clock = D(0, 12, 30);
  const n1 = top().length;
  assert.equal(await W.onMessage(reply(u.ts, '토큰 하나 더 받아 줘')), 'reply');
  const t = st().threads[u.ts];
  assert.equal(t.status, 'working');
  assert.equal(t.closedAt, undefined);
  assert.equal(t.carry, undefined);
  assert.equal(top().length, n1);
  assert.match(calls('chat.update').filter((c) => c.args.ts === ack).at(-1).args.text, /^이어서 쓰신 글을 받았어요\(\d\d:\d\d\)\./);
  // 다시 연 대화는 열린 대화: 다음 날 09:00 에 오늘 대화를 엶(그날 닫고 다시 안 연 대화는 그대로 빠짐)
  clock = D(1, 9, 1);
  await W.carryMorning();
  assert.equal(st().threads[st().threads[u.ts].carry?.ts]?.title, '토큰 질문 2');
  // 탭이 끝낸 다른 일(결과만, 안 닫음)은 닫힌 것이 아니라 오늘 대화로 이어 엶
  assert.equal(st().threads[st().threads[p.ts].carry?.ts]?.title, '다른 일 2', '결과만 올라간 대화는 이어 엶');

  // 알림판 글(결과): 끝난 글에 단 답은 다시 열고 뿌리 글은 그대로
  clock = D(1, 10);
  const nt = await sc(['notify', '결과', '--text', '정리 끝났어요'], CONDUCTOR.handle, SID_C);
  assert.equal(nt.code, 0, nt.err + nt.out);
  const N = top().at(-1).ts;
  assert.equal(st().threads[N].status, 'done');
  const nu = calls('chat.update').filter((c) => c.args.ts === N).length;
  clock = D(1, 10, 5);
  await W.onMessage(reply(N, '2번은 왜 그래?'));
  assert.equal(st().threads[N].status, 'working');
  assert.equal(calls('chat.update').filter((c) => c.args.ts === N).length, nu, '알림판 뿌리는 안 고침');
  // 허용 카드 뿌리 · 다른 대화로 이어진 대화는 다시 열지 않음
  clock = D(1, 11);
  const PERM = uts();
  Object.assign(W.state().threads, { [PERM]: { ts: PERM, created: clock, status: 'done', owner: '', ownerTitle: '', n: 0, ackTs: '', lastReply: PERM, progress: [], title: '명령 실행', link: '', notice: { kind: '승인', perm: true, label: '명령 실행' } } });
  await W.onMessage(reply(PERM, '이거 뭐야'));
  assert.equal(st().threads[PERM].status, 'done');
  const v = msg({ ts: uts(), text: '이어진 대화' });
  await W.onMessage(v);
  Object.assign(st().threads[v.ts], { status: 'done', carry: { ts: N, day: dayKey(clock) } });
  clock = D(1, 11, 10);
  await W.onMessage(reply(v.ts, '여기도'));
  assert.equal(st().threads[v.ts].status, 'done');
  // 열린 질문이 남은 채 닫힌 목표는 다시 열면 답을 기다리는 중
  const G4 = await goalAt(D(1, 11, 20), '키 확인');
  assert.equal((await sc(['say', G4, '--question', '테스트 키로 먼저 붙일까요?', '--user-share'], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal((await sc(['goal', 'done', G4], CONDUCTOR.handle, SID_C)).code, 0);
  clock = D(1, 11, 30);
  await W.onMessage(reply(G4, '응'));
  assert.equal(st().threads[G4].status, 'waiting');
  // 지휘자가 닫다가 뿌리 고치기를 다시 하는 사이 사용자가 다시 열면, 다시 하기 차례에 다시 닫지 않음
  // sc 가 적는 낸 때는 진짜 시각이고 봇은 그때부터 24시간이 지나면 다시 하기를 그만둠: 시험 시계를 진짜 시각에 맞춤(시험을 도는 시각에 따라 갈리지 않게)
  const G3 = await goalAt(Date.now(), '배포 확인');
  let hit = false; // 실패가 실제로 한 번 난 뒤에 흉내를 풂(닫힌 것만 보고 풀면 슬랙 요청 전에 풀릴 수 있음)
  globalThis.__slackFailFn = (m, a) => (m === 'chat.update' && a.ts === G3 ? ((hit = true), 'ratelimited') : null);
  const pr = sc(['goal', 'done', G3], CONDUCTOR.handle, SID_C);
  for (let i = 0; i < 200 && !hit; i++) await sleep(20);
  assert.ok(hit && st().threads[G3].goal.done);
  globalThis.__slackFailFn = null;
  await W.onMessage(reply(G3, '아직 안 끝났어'));
  assert.equal(st().threads[G3].goal.done, undefined);
  clock += 70000;
  const dr = await pr;
  assert.equal(dr.code, 0, dr.err);
  assert.match(dr.out, /닫는 사이 사용자가 글을 써서 다시 열렸어요/);
  assert.equal(st().threads[G3].goal.done, undefined, '다시 하기 차례에 다시 닫지 않음');
  assert.equal(calls('chat.update').filter((c) => c.args.ts === G3).at(-1).args.text, '배포 확인');
});

test('규칙 3 둘째 검토: 세션 탭이 낸 승인 카드에 답해 끝난 목표가 다시 열리면 답은 그 탭에, 지휘자에게는 다시 엶 알림 한 줄(사용자 글 없이) · 닫는 슬랙 요청을 기다리는 사이 다시 열리면 닫지 않고 뿌리를 다시 고침', async () => {
  // 승인 카드 기한은 sc 가 진짜 시각으로 셈: 시험 시계를 진짜 시각에 맞춤
  const real = Date.now();
  const G = await goalAt(Math.max(real - 3600000, new Date(real).setHours(0, 0, 0, 0)), '키 올리기'); // 자정 뒤 한 시간 안에 돌려도 오늘 연 목표
  assert.equal((await sc(['take', G])).code, 0);
  const a = await sc(['ask', G, '--what', '키 파일을 저장소에 올리기', '--cmd', ['git', 'push', 'origin', 'main'].join(' '), '--ttl', '1440']);
  assert.equal(a.code, 0, a.err);
  clock = real;
  assert.equal((await sc(['goal', 'done', G], CONDUCTOR.handle, SID_C)).code, 0);
  assert.ok(st().threads[G].goal.done);
  clock = real + 60000;
  await W.onMessage(reply(G, '그거 왜 올려야 해?'));
  assert.equal(st().threads[G].goal.done, undefined);
  assert.equal(st().threads[G].status, 'waiting', '승인 카드가 열려 있으면 답을 기다리는 중');
  // 같은 때 지휘자에게 가는 사용자 새 글은 다시 엶 알림과 한 줄로 묶이지 않음(알림은 탭에만 가는 줄)
  const N = msg({ ts: uts(), text: '새로 맡길 일' });
  await W.onMessage(N);
  await W.deliverOnce();
  await W.deliverOnce();
  await W.deliverOnce();
  assert.ok(sent().some((x) => x.handle === CONDUCTOR.handle && x.text.includes(`새 일을 보냈어요(스레드 ${N.ts})`)), JSON.stringify(sent()));
  const ans = sent().find((x) => x.handle === WORKER.handle && x.text.includes('[슬랙 사용자 답]'));
  assert.ok(ans, JSON.stringify(sent()));
  const note = sent().find((x) => x.handle === CONDUCTOR.handle && x.text.includes(`끝났던 대화(스레드 ${G})에 세션 탭이 물은 질문 · 승인 요청의 답을 달아`));
  assert.ok(note, JSON.stringify(sent()));
  assert.ok(!note.text.includes('그거 왜 올려야 해'), '사용자 글은 지휘자 알림에 안 넣음');
  // 지휘자가 닫는 슬랙 요청을 기다리는 사이 다시 열림(사용자 글이 그 사이 들어와 reopenDone 이 돈 것을 상태로 흉내)
  const G2 = await goalAt(real + 120000, '배포 확인 2');
  globalThis.__slackFailFn = (m, x) => {
    if (m === 'chat.update' && x.ts === G2 && String(x.text || '').includes('끝남')) delete st().threads[G2].goal.done;
    return null;
  };
  const dr = await sc(['goal', 'done', G2], CONDUCTOR.handle, SID_C);
  globalThis.__slackFailFn = null;
  assert.equal(dr.code, 0, dr.err);
  assert.match(dr.out, /닫는 사이 사용자가 글을 써서 다시 열렸어요/);
  assert.equal(st().threads[G2].goal.done, undefined);
  assert.ok(st().rootRedo === null || !st().rootRedo.ts.includes(G2), '다시 고치기 줄이 뿌리를 다시 걷음');
  assert.equal(calls('chat.update').filter((c) => c.args.ts === G2).at(-1).args.text, '배포 확인 2');
});

test('결과만 올라간 사용자 대화는 닫힌 것이 아님(다음 날 09:00 에 이어 엶, 지난 대화 글은 같은 오늘 대화로, 잇기 됨, 다시 엶 아님), sc goal done · 넘기며 닫은 것만 닫힘', async () => {
  const rf = (name, text) => { const f = join(WORK_DIR, `${name}-1218.md`); writeFileSync(f, text); return f; };
  // 어제 사용자가 연 대화를 탭이 맡아 결과를 내고, 지휘자가 다시 써서 올림(정하실 것이 남은 결과)
  clock = D(-1, 21, 54);
  const U = msg({ ts: uts(), text: '앱 보강' });
  await W.onMessage(U);
  await W.deliverOnce();
  assert.equal((await sc(['take', U.ts])).code, 0);
  const held = await sc(['say', U.ts, '--result', rf('r1', '**판매 화면 보강안을 만들었어요.**\n- 정해 주실 것 하나: 보강안 13개를 점검 스킬에 넣을까요?')]);
  assert.equal(held.code, 0, held.err);
  const rid = (held.out.match(/: ([0-9a-f]{10})\s*$/m) || [])[1];
  assert.ok(rid, held.out);
  const ps = await sc(['pass', U.ts, rid, '--as', rf('a1', '**판매 화면 보강안을 만들었어요.**\n- 정해 주실 것 하나: 보강안 13개를 점검 스킬에 넣을까요?')], CONDUCTOR.handle, SID_C);
  assert.equal(ps.code, 0, ps.err);
  assert.match(ps.out, new RegExp(`이 대화는 결과로 닫지 않아요.*sc goal done ${U.ts}`));
  assert.equal(st().threads[U.ts].status, 'done');
  assert.equal(st().threads[U.ts].closedAt, undefined);
  // 같은 날 결과 뒤에 쓴 글은 그냥 이어 씀(끝났던 대화를 다시 열었다는 알림 아님)
  clock = D(-1, 22, 30);
  await W.onMessage(reply(U.ts, '13개 중에 몇 개만 먼저 넣자'));
  assert.equal(st().threads[U.ts].reopened, undefined);
  assert.equal(st().threads[U.ts].status, 'working', '결과만 올라간 대화에 쓰면 일하는 중으로(맡은 탭 허용 카드가 이 대화로)');
  assert.match(st().threads[U.ts].ackText, /이어서 쓰신 글을 받았어요/);
  await W.deliverOnce();
  assert.ok(!sent().some((x) => x.text.includes(`끝났던 대화(스레드 ${U.ts})`)));
  const r2 = await sc(['say', U.ts, '--result', rf('r2', '**다섯 개만 먼저 넣었어요.**\n- 나머지 여덟 개는 넣을지 정해 주세요.')], CONDUCTOR.handle, SID_C);
  assert.equal(r2.code, 0, r2.err);
  assert.match(r2.out, /이 대화는 결과로 닫지 않아요/);
  assert.equal(st().threads[U.ts].status, 'done');
  clock = D(-1, 23);
  const V = msg({ ts: uts(), text: '시세 조사' });
  await W.onMessage(V);
  // 다음 날 09:00: 결과만 올라간 대화는 열린 대화라 오늘 대화를 엶(맡은 탭 그대로)
  clock = D(0, 9, 1);
  assert.equal(await W.carryMorning(), 2);
  const P2 = st().threads[U.ts].carry?.ts;
  assert.ok(P2);
  assert.equal(st().threads[P2].title, '앱 보강 2');
  assert.equal(st().threads[P2].owner, WORKER.handle);
  assert.equal(st().threads[P2].status, 'working', '이어 연 오늘 대화는 일하는 중(끝남으로 열면 따라잡기 · 허용 카드 길에서 빠짐)');
  // 오늘 대화에도 결과가 올라간 뒤 사용자가 어제 대화에 쓰면, 새 번호가 아니라 그 오늘 대화로
  clock = D(0, 10);
  assert.equal((await sc(['say', P2, '--result', rf('r3', '**여덟 개 가운데 셋을 더 넣었어요.**\n- 남은 다섯 개는 넣을지 정해 주세요.')], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal(st().threads[P2].status, 'done');
  const n0 = top().length;
  await W.onMessage(reply(U.ts, '남은 건 다음 주에'));
  assert.equal(st().threads[U.ts].carry.ts, P2, '결과만 올라간 오늘 대화로');
  assert.equal(top().length, n0, '새 번호로 열지 않음');
  assert.ok(existsSync(join(P.thread(P2), 'in-001.md')));
  assert.equal(st().threads[P2].status, 'working', '옮겨 온 글도 일하는 중으로');
  // 결과만 올라간 대화에도 지난 대화를 이을 수 있음
  clock = D(-1, 20);
  const Ym = msg({ ts: uts(), text: '앱 시세' });
  await W.onMessage(Ym);
  clock = D(0, 10, 30);
  const Q = msg({ ts: uts(), text: '시세 표 정리' });
  await W.onMessage(Q);
  assert.equal((await sc(['say', Q.ts, '--result', rf('r4', '**시세 표를 정리했어요.**\n- 직접 하실 일은 없어요.')], CONDUCTOR.handle, SID_C)).code, 0);
  const lk = await sc(['goal', 'link', Q.ts, '--from', Ym.ts], CONDUCTOR.handle, SID_C);
  assert.equal(lk.code, 0, lk.err);
  assert.equal(st().threads[Ym.ts].carry?.ts, Q.ts);
  assert.equal(st().threads[Q.ts].status, 'working', '이으면 거기서 이어 함');
  // 봇이 연 오늘 대화에 결과만 올라간 뒤 지휘자가 --from 으로 이으면 그 대화도 넘기고 닫음(따로 남아 다음 날 또 열리지 않게)
  const V2 = st().threads[V.ts].carry?.ts;
  assert.ok(V2);
  assert.equal((await sc(['say', V2, '--result', rf('r6', '**시세를 모았어요.**\n- 직접 하실 일은 없어요.')], CONDUCTOR.handle, SID_C)).code, 0);
  const NG = tsOf((await sc(['goal', 'new', '--topic', '시세 조사 정리', '--from', V.ts], CONDUCTOR.handle, SID_C)).out);
  assert.ok(NG);
  assert.equal(st().threads[V2].carry?.ts, NG, '결과만 올라간 봇 대화도 넘김');
  assert.ok(st().threads[V2].closedAt);
  // 지휘자가 어제 대화를 닫으면 봇이 이어 연 오늘 대화(결과만 올라감)도 닫힘 → 다음 날 안 엶
  clock = D(0, 11);
  assert.equal((await sc(['say', P2, '--result', rf('r5', '**남은 다섯 개는 다음 주에 보기로 했어요.**\n- 직접 하실 일은 없어요.')], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal((await sc(['goal', 'done', U.ts], CONDUCTOR.handle, SID_C)).code, 0);
  assert.ok(st().threads[P2].closedAt, '결과만 올라간 봇 대화도 닫음');
  const show = await sc(['show', P2], CONDUCTOR.handle, SID_C);
  assert.doesNotMatch(show.out, /결과만 올라감/);
  assert.equal((await sc(['goal', 'done', Q.ts], CONDUCTOR.handle, SID_C)).code, 0);
  clock = D(1, 9, 1);
  await W.carryMorning();
  assert.equal(st().threads[P2].carry, undefined, '닫은 대화는 안 엶');
  assert.equal(st().threads[Q.ts].carry, undefined);
});

test('작업 끝 검토: 결과만 올라간 봇 대화도 같은 줄기 sc goal new 가 받아 씀, 같은 이름 줄기의 사용자 대화와 목표는 09:00 에 오늘 대화 하나로, 이 판 전에 넘긴 봇 대화는 닫힘(켤 때 한 번)', async () => {
  const rf = (name, text) => { const f = join(WORK_DIR, `${name}-1218b.md`); writeFileSync(f, text); return f; };
  // 봇이 연 오늘 대화에 결과만 올라간 뒤 지휘자가 같은 줄기 이름으로 목표를 열면 그 대화를 받아 씀(목표가 하나 더 생기지 않음)
  clock = D(-1, 15);
  const A = msg({ ts: uts(), text: '광고 소재' });
  await W.onMessage(A);
  clock = D(0, 9, 1);
  assert.equal(await W.carryMorning(), 1);
  const B = st().threads[A.ts].carry.ts;
  assert.equal(st().threads[B].title, '광고 소재 2');
  clock = D(0, 10);
  assert.equal((await sc(['say', B, '--result', rf('r1', '**소재 셋을 만들었어요.**\n- 고르실 것 하나가 남았어요.')], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal(st().threads[B].status, 'done');
  const n0 = top().length;
  const g = await sc(['goal', 'new', '--topic', '광고 소재 3'], CONDUCTOR.handle, SID_C);
  assert.equal(g.code, 0, g.err);
  assert.equal(tsOf(g.out), B, '봇이 연 오늘 대화를 받아 씀');
  assert.equal(top().length, n0, '새 목표 뿌리 없음');
  assert.ok(st().threads[B].goal);
  assert.equal(st().threads[B].status, 'working');
  // 같은 이름 줄기의 사용자 대화(결과만 올라감)와 지휘자 목표(--from 없이)는 다음 날 오늘 대화 하나로(목표 무리를 먼저 엶)
  clock = D(0, 11);
  const X = msg({ ts: uts(), text: '시장 조사' });
  await W.onMessage(X);
  assert.equal((await sc(['say', X.ts, '--result', rf('r2', '**시장 조사를 했어요.**\n- 정하실 것이 남았어요.')], CONDUCTOR.handle, SID_C)).code, 0);
  const G = await goalAt(D(0, 11, 30), '시장 조사');
  assert.ok(G && G !== X.ts);
  clock = D(0, 12);
  const Y = msg({ ts: uts(), text: '배너 문구' });
  await W.onMessage(Y);
  clock = D(1, 9, 1);
  await W.carryMorning();
  const gs = st().threads[G].carry?.ts;
  assert.ok(gs);
  assert.equal(st().threads[X.ts].carry?.ts, gs, '같은 이름 줄기는 오늘 대화 하나로');
  assert.ok(st().threads[gs].goal);
  // 이 판 전에 다른 대화로 넘긴 봇 대화(닫은 때 없음)는 켤 때 닫힌 것으로 채움 → 지휘자가 다시 이어도 또 넘기지 않음
  const Y2 = st().threads[Y.ts].carry?.ts;
  assert.ok(Y2);
  assert.equal(st().threads[Y2].status, 'working');
  clock = D(1, 10);
  const NG = tsOf((await sc(['goal', 'new', '--topic', '배너 정리', '--from', Y.ts], CONDUCTOR.handle, SID_C)).out);
  assert.ok(NG);
  assert.equal(st().threads[Y2].carry?.ts, NG);
  const raw = JSON.parse(readFileSync(P.bot(), 'utf8'));
  delete raw.threads[Y2].closedAt;
  delete raw.shutFix;
  writeFileSync(P.bot(), JSON.stringify(raw));
  W.init();
  assert.ok(st().threads[Y2].closedAt, '이 판 전 넘긴 봇 대화는 닫힘');
  const H = await goalAt(D(1, 11), '배너 2차');
  assert.equal((await sc(['goal', 'link', H, '--from', Y.ts], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal(st().threads[Y.ts].carry?.ts, H);
  assert.equal(st().threads[Y2].carry?.ts, NG, '닫힌 봇 대화는 또 넘기지 않음');
  // 채우기는 처음 켤 때 한 번만(이 판이 이어 연 결과만 올라간 봇 대화는 이어져도 열린 대화)
  const raw2 = JSON.parse(readFileSync(P.bot(), 'utf8'));
  delete raw2.threads[Y2].closedAt;
  writeFileSync(P.bot(), JSON.stringify(raw2));
  W.init();
  assert.equal(st().threads[Y2].closedAt, undefined);
});

test('둘째 검토: 결과만 올라간 대화를 sc take 로 다시 맡으면 일하는 중, 맥이 잠든 사이 단 글은 결과 뒤 사흘이 지나도 따라잡음(닫은 대화는 사흘까지)', async () => {
  const rf = (name, text) => { const f = join(WORK_DIR, `${name}-1218c.md`); writeFileSync(f, text); return f; };
  clock = D(0, 10);
  const Z = msg({ ts: uts(), text: '정산 표 점검' });
  await W.onMessage(Z);
  await W.deliverOnce();
  assert.equal((await sc(['say', Z.ts, '--result', rf('r1', '**점검했어요.**\n- 고칠 칸 하나를 정해 주세요.')], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal(st().threads[Z.ts].status, 'done');
  assert.equal((await sc(['take', Z.ts])).code, 0);
  assert.equal(st().threads[Z.ts].status, 'working', '다시 맡으면 일하는 중');
  assert.match(st().threads[Z.ts].ackText, /맡아서 하고 있어요/);
  assert.equal((await sc(['say', Z.ts, '--result', rf('r2', '**고칠 칸을 정리했어요.**\n- 어느 칸을 고칠지 정해 주세요.')], CONDUCTOR.handle, SID_C)).code, 0);
  const K = msg({ ts: uts(), text: '정산 기준 정리' });
  await W.onMessage(K);
  assert.equal((await sc(['say', K.ts, '--result', rf('r3', '**기준을 정리했어요.**\n- 직접 하실 일은 없어요.')], CONDUCTOR.handle, SID_C)).code, 0);
  assert.equal((await sc(['goal', 'done', K.ts], CONDUCTOR.handle, SID_C)).code, 0);
  // 나흘 뒤 오후(그날 09:00 몫은 이미 돈 것으로) 맥이 잠든 사이 두 대화에 답글 → 닫히지 않은 Z 만 따라잡음
  W.state().carryDay = dayKey(D(4, 0));
  clock = D(4, 14);
  const zr = reply(Z.ts, '둘째 칸으로');
  const kr = reply(K.ts, '이것도 봐 줘');
  globalThis.__slackHistory = [];
  globalThis.__slackReplies = { [Z.ts]: [{ user: OWNER, ts: Z.ts, text: '정산 표 점검' }, zr], [K.ts]: [{ user: OWNER, ts: K.ts, text: '정산 기준 정리' }, kr] };
  await W.catchup();
  globalThis.__slackHistory = undefined;
  globalThis.__slackReplies = undefined;
  const Z2 = st().threads[Z.ts].carry?.ts;
  assert.ok(Z2, '닫히지 않은 대화는 따라잡음(지난 날짜라 오늘 대화로 옮김)');
  assert.ok(existsSync(join(P.thread(Z2), 'in-001.md')));
  assert.equal(st().threads[K.ts].carry, undefined, '닫은 대화는 사흘 뒤 안 훑음');
});

test('목표에 붙지 않은 위험 경고 대화는 사용자 답이 와도 다시 열거나 오늘 대화로 옮기지 않고 09:00 에도 안 엶, 지휘자에게는 한 줄, 끝 · 할 일 알림 · 목표 안 위험 글 · 할 일이 붙은 위험 대화는 그대로', async () => {
  const risk = async (text, extra = []) => {
    const r = await sc(['notify', '위험', '--user-share', '--text', text, ...extra], CONDUCTOR.handle, SID_C);
    assert.equal(r.code, 0, r.err + r.out);
    return top().at(-1).ts;
  };
  // 어제 07:00 배터리 경고에 사용자가 바로 답함: 다시 열지 않고 끝난 그대로, 지휘자 줄에 다시 엶 문구 없음
  clock = D(-1, 7);
  const RISK = await risk('맥 배터리가 4% 라 곧 꺼져요. 충전기를 꽂아 주세요');
  assert.equal(st().threads[RISK].notice.kind, '위험');
  assert.equal(st().threads[RISK].status, 'done');
  clock = D(-1, 7, 10);
  await W.onMessage(reply(RISK, '완료. 이런 건 새 스레드를 안 파도 될 것 같아요'));
  assert.equal(st().threads[RISK].status, 'done', '다시 열지 않음');
  assert.equal(st().threads[RISK].reopened, undefined);
  assert.ok(existsSync(join(P.thread(RISK), 'in-001.md')), '답은 받은 글 파일로');
  await W.deliverOnce();
  const line = sent().find((x) => x.handle === CONDUCTOR.handle && x.text.includes(`알림판 · 승인 글(스레드 ${RISK})에 답했어요`));
  assert.ok(line, JSON.stringify(sent().map((x) => x.text)));
  assert.ok(line.text.includes('위험 경고 대화라 다시 열지 않았고, 다음 날 오늘 대화로 이어 열지도 않아요.') && !line.text.includes('봇이 다시 열었어요'), line.text);
  // 지휘자가 닫지 않은 채 다시 열려 있던 위험 경고(이 판 전에 다시 연 것)도 09:00 에 안 엶
  clock = D(-1, 8);
  const OPEN = await risk('VPN 이 끊겼어요. 다시 연결해 주세요', ['--topic', 'VPN 끊김']);
  clock = D(-1, 8, 5);
  await W.onMessage(reply(OPEN, '다시 붙였어'));
  st().threads[OPEN].status = 'working';
  // 봇이 이 판 전에 위험 경고에서 이어 연 대화(고리 끝)도 위험 경고 대화로 봄
  clock = D(-1, 8, 10);
  const LIMIT = await risk('오늘 쓰는 한도가 90% 예요', ['--topic', '쓰는 한도']);
  clock = D(-1, 8, 20);
  const CAR = uts();
  Object.assign(st().threads, { [CAR]: { ts: CAR, created: clock, status: 'working', owner: '', ownerTitle: '', n: 0, ackTs: '', lastReply: CAR, progress: [], title: '쓰는 한도 2', topic: '쓰는 한도 2', link: '', carriedFrom: LIMIT, botCarry: true } });
  st().threads[LIMIT].carry = { ts: CAR, day: dayKey(clock) };
  st().threads[LIMIT].userAt = clock;
  // 이 판 전에 위험 경고에서 이어 연 봇 대화에 결과만 올라간 것(닫은 때 없음)에 답해도 일하는 중으로 돌리지 않음
  clock = D(-1, 8, 30);
  const LIM2 = await risk('API 한도가 95% 예요', ['--topic', 'API 한도']);
  const CAR2 = uts();
  Object.assign(st().threads, { [CAR2]: { ts: CAR2, created: clock, status: 'done', owner: '', ownerTitle: '', n: 0, ackTs: '', lastReply: CAR2, progress: [], title: 'API 한도 2', topic: 'API 한도 2', link: '', carriedFrom: LIM2, botCarry: true, result: { at: clock, line: '한도를 올렸어요' }, resultAt: clock } });
  st().threads[LIM2].carry = { ts: CAR2, day: dayKey(clock) };
  clock = D(-1, 8, 35);
  const ups = calls('chat.update').length;
  await W.onMessage(reply(CAR2, '확인했어'));
  assert.equal(st().threads[CAR2].status, 'done', '결과만 올라간 위험 경고 봇 대화도 끝난 그대로');
  assert.equal(calls('chat.update').length, ups, '받음 글을 「이어서 쓰신 글」로 고치지 않음');
  // 지휘자가 위험 경고를 목표에 이음(sc goal new --from): 위험 경고 대화가 아님, 다음 날 그 경고에 쓴 답은 오늘 목표로 옮김
  clock = D(-1, 8, 40);
  const VPN = await risk('사내 VPN 인증서가 내일 끝나요', ['--topic', '인증서 끝남']);
  const gv = await sc(['goal', 'new', '--topic', 'VPN 인증서 바꾸기', '--from', VPN], CONDUCTOR.handle, SID_C);
  assert.equal(gv.code, 0, gv.err + gv.out);
  const GV = tsOf(gv.out);
  assert.equal(st().threads[VPN].carry.ts, GV);
  // 견줌: 「끝」 알림에 단 답은 지금처럼 다시 엶, 「할 일」 알림에 단 답은 다음 날 이어 엶
  clock = D(-1, 9);
  const nt = await sc(['notify', '결과', '--text', '정리 끝났어요'], CONDUCTOR.handle, SID_C);
  assert.equal(nt.code, 0, nt.err + nt.out);
  const END = top().at(-1).ts;
  clock = D(-1, 9, 5);
  await W.onMessage(reply(END, '2번은 왜 그래?'));
  assert.equal(st().threads[END].status, 'working', '끝 알림은 다시 엶');
  clock = D(-1, 10);
  const td = await sc(['notify', '할 일', '--user-share', '--text', '문안을 보내 주세요'], CONDUCTOR.handle, SID_C);
  assert.equal(td.code, 0, td.err + td.out);
  const TODO = top().at(-1).ts;
  clock = D(-1, 10, 5);
  await W.onMessage(reply(TODO, '내일 보낼게'));
  // 위험 글로 시작했어도 「할 일」이 이어 달리면 할 일이 생긴 대화라 그대로
  clock = D(-1, 11);
  const MIX = await risk('디스크가 거의 찼어요', ['--topic', '디스크']);
  clock = D(-1, 11, 5);
  const jd = await sc(['notify', '할 일', '--user-share', '--thread', MIX, '--text', '안 쓰는 파일을 지워 주세요'], CONDUCTOR.handle, SID_C);
  assert.equal(jd.code, 0, jd.err + jd.out);
  assert.equal(st().threads[MIX].subs.at(-1).kind, '할 일');
  clock = D(-1, 11, 10);
  await W.onMessage(reply(MIX, '지웠어'));
  // 목표 안에 달린 위험 글: 그 대화는 목표라 그대로 이어 엶
  const GOAL = await goalAt(D(-1, 12), '배포 점검');
  clock = D(-1, 12, 5);
  const jg = await sc(['notify', '위험', '--user-share', '--thread', GOAL, '--text', '배포 서버 응답이 느려요'], CONDUCTOR.handle, SID_C);
  assert.equal(jg.code, 0, jg.err + jg.out);
  assert.equal(st().threads[GOAL].subs.at(-1).kind, '위험');
  // 지휘자가 위험 경고를 사용자 대화에 이음(sc goal link): 그 사용자 대화는 위험 경고 대화가 아님(봇이 이어 연 대화만 앞 대화를 따라감)
  clock = D(-1, 13);
  const chat = msg({ ts: uts(), text: '배터리 오래 가게 하는 법' });
  await W.onMessage(chat);
  clock = D(-1, 13, 5);
  const LOW = await risk('맥 배터리가 10% 예요', ['--topic', '배터리 10%']);
  const lk = await sc(['goal', 'link', chat.ts, '--from', LOW], CONDUCTOR.handle, SID_C);
  assert.equal(lk.code, 0, lk.err + lk.out);
  assert.equal(st().threads[chat.ts].carriedFrom, LOW);
  // 다음 날 09:00: 위험 경고 셋(답한 것 · 다시 열려 있던 것 · 봇이 이어 연 것)은 안 엶, 나머지 다섯은 엶
  clock = D(0, 9, 1);
  const n0 = top().length;
  assert.equal(await W.carryMorning(), 6);
  assert.deepEqual(top().slice(n0).map((c) => c.args.text).sort(), ['디스크 2', '배포 점검 2', '정리 끝났어요 2', '문안을 보내 주세요 2', '배터리 오래 가게 하는 법 2', 'VPN 인증서 바꾸기 2'].sort());
  for (const x of [RISK, OPEN, CAR, CAR2]) assert.equal(st().threads[x].carry, undefined, `위험 경고 ${x} 는 안 엶`);
  const GV2 = st().threads[GV].carry.ts;
  assert.ok(st().threads[GV2].goal, '위험 경고를 이은 목표는 이어 엶');
  for (const x of [END, TODO, MIX, GOAL, chat.ts]) assert.ok(st().threads[x].carry?.ts, `${x} 는 이어 엶`);
  // 다음 날 지난 위험 경고에 쓴 글: 오늘 대화로 옮기지 않고 그 자리, 새 뿌리 없음, 지휘자에게 한 줄(옮김 문구 없음)
  for (let i = 0; i < 5 && st().queue.length; i++) await W.deliverOnce(); // 어제 답들을 먼저 넘김(한 줄로 묶이지 않게)
  assert.equal(st().queue.length, 0);
  clock = D(0, 10);
  const n1 = top().length;
  await W.onMessage(reply(RISK, '내말은 완료 처리 없어도 새로 파지 말록고'));
  assert.equal(top().length, n1, '새 대화 없음');
  assert.equal(st().threads[RISK].carry, undefined);
  assert.equal(st().threads[RISK].status, 'done');
  assert.ok(existsSync(join(P.thread(RISK), 'in-002.md')));
  const q = st().queue.find((x) => x.thread === RISK && x.file.endsWith('in-002.md'));
  assert.ok(q && q.notice === true && q.carried === undefined && !q.reopened, JSON.stringify(q));
  await W.deliverOnce();
  const l2 = sent().filter((x) => x.handle === CONDUCTOR.handle && x.text.includes(`알림판 · 승인 글(스레드 ${RISK})에 답했어요`));
  assert.equal(l2.length, 2, JSON.stringify(sent().map((x) => x.text)));
  assert.ok(!l2[1].text.includes('옮겼어요') && l2[1].text.includes('위험 경고 대화라 다시 열지 않았고'), l2[1].text);
  // 봇이 이어 연 위험 경고 대화(어제)에 쓴 글도 그 자리
  await W.onMessage(reply(CAR, '이제 괜찮아'));
  assert.equal(top().length, n1, '새 대화 없음');
  assert.equal(st().threads[CAR].carry, undefined);
  // 목표에 이은 지난 위험 경고에 쓴 답은 그 목표의 오늘 대화로 옮김(작업 끝 검토)
  await W.onMessage(reply(VPN, '인증서 새로 받았어'));
  assert.equal(st().queue.at(-1).thread, GV2);
  assert.equal(st().queue.at(-1).carried, VPN);
  assert.equal(top().length, n1, '새 대화 없음(오늘 목표로)');
  // 견줌: 지난 「끝」 알림 · 목표에 쓴 글은 이어 연 오늘 대화로 옮김
  await W.onMessage(reply(END, '그건 됐어'));
  assert.equal(st().queue.at(-1).thread, st().threads[END].carry.ts);
});

test('봇이 이어 연 오늘 대화에 지휘자 탭이 처음 다는 답 글 하나는 길게(8000자, 링크를 바꾼 뒤 11000자 안), 그 대화의 둘째 답 · 이어 열지 않은 대화 · --new · 일하는 탭 · 나가는 칸 표시는 1500자 그대로', async () => {
  const OLD = await goalAt(D(-1, 17), '아침 상황');
  const OLD2 = await goalAt(D(-1, 17, 10), '저녁 상황');
  const OLD3 = await goalAt(D(-1, 17, 20), '점심 상황');
  clock = D(0, 9, 1);
  assert.equal(await W.carryMorning(), 3);
  const NEW3 = st().threads[OLD3].carry.ts;
  const NEW = st().threads[OLD].carry.ts;
  const NEW2 = st().threads[OLD2].carry.ts;
  // 지휘자가 쓰는 대화 링크 꼴([이름](app.slack.com …/thread/<채널>-<글 번호>)). 맨 주소는 [이름](주소) 로 바뀌어 길어짐
  const links = (n) => Array.from({ length: n }, (_, i) => `- [${i + 1}번](https://app.slack.com/client/T03TEST/${CHANNEL}/thread/${CHANNEL}-17977${String(i).padStart(5, '0')}.800009)`).join('\n');
  const bare = (n) => Array.from({ length: n }, (_, i) => `- 문서 ${i + 1}: https://claude.ai/artifact/EXAMPLEexampleEXAM${i}`).join('\n');
  const long = `**아침 상황 2, 오늘 현재 상황과 정하실 것이에요.**\n${links(40)}`;
  assert.ok(long.length > 1500 && long.length < 8000, String(long.length));
  const say = (args, tab = CONDUCTOR.handle) => sc(['notify', '답', ...args], tab, tab === CONDUCTOR.handle ? SID_C : SID_W, tab === CONDUCTOR.handle ? CONDUCTOR_DIR : WORK_DIR);
  clock = D(0, 9, 5);
  const r = await say(['--thread', NEW, '--text', long]);
  assert.equal(r.code, 0, r.err + r.out);
  const md = inThread(NEW).at(-1).args.blocks.find((b) => b.type === 'markdown').text;
  assert.ok(md.length > 3000 && md.includes(`${CHANNEL}-17977${String(39).padStart(5, '0')}.800009`), '40번째 링크까지 한 글에(3000자에서 자르지 않음)');
  assert.equal(st().threads[NEW].subs.at(-1).long, true);
  // 같은 대화의 둘째 답 글은 1500자
  const r2 = await say(['--thread', NEW, '--text', long]);
  assert.equal(r2.code, 2);
  assert.ok(r2.err.includes('알림판 글은 1500자 안') && r2.err.includes('이 대화에는 이미 지휘자 답 글이 있거나 오늘 대화로 다시 이어졌거나 닫혀서 1500자예요.'), r2.err);
  // 어제 대화(오늘 대화로 이어짐) · 봇이 이어 열지 않은 대화 · --new 는 1500자
  const r3 = await say(['--thread', OLD, '--text', long]);
  assert.ok(r3.code === 2 && r3.err.includes('이 대화는 봇이 이어 연 대화가 아니라 1500자예요.'), r3.err);
  const TG = await goalAt(D(0, 9, 10), '오늘 새 목표');
  const r3b = await say(['--thread', TG, '--text', long]);
  assert.ok(r3b.code === 2 && r3b.err.includes('이 대화는 봇이 이어 연 대화가 아니라 1500자예요.'), r3b.err);
  const r4 = await say(['--thread', NEW2, '--new', '--text', long]);
  assert.ok(r4.code === 2 && r4.err.includes('알림판 글은 1500자 안') && r4.err.includes('--new 로 낸 글은 새 글이라 1500자예요.'), r4.err);
  // 일하는 탭은 알림판 글을 낼 수 없고, 길이 안내에 「8000자까지」를 붙이지 않음
  const r5 = await say(['--thread', NEW2, '--text', long], WORKER.handle);
  assert.ok(r5.code === 2 && r5.err.includes('알림판 글은 1500자 안') && !r5.err.includes('8000자까지'), r5.err);
  // 너무 긴 첫 글: 8000자 넘음, 링크를 바꾼 뒤 11000자 넘음
  const r6 = await say(['--thread', NEW2, '--text', `**저녁 상황 2**\n${'- 오늘 고친 화면을 확인했어요.\n'.repeat(500)}`]);
  assert.ok(r6.code === 2 && r6.err.includes('이어 연 대화의 첫 답 글은 8000자 안'), r6.err);
  const r7 = await say(['--thread', NEW2, '--text', `**저녁 상황 2**\n${bare(120)}`]);
  assert.ok(r7.code === 2 && /슬랙 한 글에 다 들어가지 않아요\(링크를 \[이름\]\(주소\) 로 바꾼 뒤 \d+자, 11000자 안\)/.test(r7.err), r7.err);
  // 첫 줄은 굵은 머리 칸(슬랙 section 3,000자): 긴 첫 줄은 막음(작업 끝 검토)
  const r7b = await say(['--thread', NEW2, '--text', `**${'오늘 아침 상황을 알려 드려요 '.repeat(190)}**\n- 정하실 것은 없어요.`]);
  assert.ok(r7b.code === 2 && r7b.err.includes('첫 줄이 너무 길어요'), r7b.err);
  assert.equal(st().threads[NEW2].subs, undefined, '못 올린 글은 첫 글로 치지 않음');
  // 봇도 다시 봄: sc 를 거치지 않은 글 · 나가는 칸의 long 표시는 믿지 않음(이미 첫 답이 있는 대화)
  const id = 'abcdef0123';
  writeFileSync(join(P.outbox(), `${Date.now()}-${id}.json`), JSON.stringify({ id, kind: 'notice', notice: '답', thread: NEW, text: long, long: true, tab: CONDUCTOR.handle, cwd: CONDUCTOR_DIR, created: clock }));
  await W.processOutbox();
  const bad = JSON.parse(readFileSync(join(P.outboxFailed(), `${id}.json`), 'utf8'));
  assert.match(bad.error, /^알림판 글은 1500자 안/);
  // 이어 연 다른 대화의 첫 답 글은 짧아도 그 대화의 첫 글(뒤 긴 글은 1500자)
  const r8 = await say(['--thread', NEW2, '--text', '**저녁 상황 2, 오늘은 정하실 것이 없어요.**']);
  assert.equal(r8.code, 0, r8.err + r8.out);
  const r9 = await say(['--thread', NEW2, '--text', long]);
  assert.ok(r9.code === 2 && r9.err.includes('알림판 글은 1500자 안'), r9.err);
  // 잠깐 오류로 다시 하는 사이 다른 지휘자 답 글이 먼저 올라가도, 봇이 처음 길게 받기로 정한 글은 그대로 올라감(작업 끝 검토)
  clock = D(0, 9, 20);
  globalThis.__slackFailFn = (m, a) => (m === 'chat.postMessage' && a.thread_ts === NEW3 ? 'ratelimited' : '');
  const rid = '0123abcdef';
  writeFileSync(join(P.outbox(), `${Date.now()}-${rid}.json`), JSON.stringify({ id: rid, kind: 'notice', notice: '답', thread: NEW3, text: long.replace('아침 상황 2', '점심 상황 2'), tab: CONDUCTOR.handle, cwd: CONDUCTOR_DIR, created: clock }));
  await W.processOutbox();
  assert.ok(!existsSync(join(P.outboxDone(), `${rid}.json`)) && !existsSync(join(P.outboxFailed(), `${rid}.json`)), '다시 하기를 기다림');
  st().threads[NEW3].subs = [{ kind: '답', cond: true, text: '짧은 답', at: clock }];
  globalThis.__slackFailFn = null;
  clock = D(0, 9, 25);
  await W.processOutbox();
  assert.ok(existsSync(join(P.outboxDone(), `${rid}.json`)), '처음 정한 대로 길게 올림');
  assert.ok(inThread(NEW3).at(-1).args.blocks.find((b) => b.type === 'markdown').text.includes(`${CHANNEL}-17977${String(39).padStart(5, '0')}.800009`));
  // 다음 날: 봇이 연 대화가 다시 오늘 대화로 이어졌으면 첫 답이 없어도 1500자(길게 받는 것은 오늘 대화)
  clock = D(1, 9, 1);
  await W.carryMorning();
  const NEXT = st().threads[NEW3].carry?.ts;
  assert.ok(NEXT && st().threads[NEXT].botCarry);
  const r10 = await say(['--thread', NEW3, '--text', long]);
  assert.ok(r10.code === 2 && r10.err.includes('오늘 대화로 다시 이어졌거나'), r10.err);
  const r11 = await say(['--thread', NEXT, '--text', long]);
  assert.equal(r11.code, 0, r11.err + r11.out);
});
