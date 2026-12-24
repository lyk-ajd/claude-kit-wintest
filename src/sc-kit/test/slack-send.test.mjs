// 남에게 가는 슬랙 메시지는 보내지도 묻지도 않는다(사용자 결정, messages.md 2절).
//   sc ask 카드 · 질문 · 결과 · 알림으로 올리지 않고 거절, 메일처럼 슬랙 밖은 지금처럼 카드, 사용자에게 가는 지휘 봇 글 · 「보낼 것」 할 일은 그대로.
//   판정은 좁게(지휘자 ③ 「사용자에게 가는 지휘 봇 글이 잘못 막히면 안 돼요」): 경계 꼴은 작업 끝 검토 셋이 낸 것과 지난 카드 · 질문(DESIGN 19)
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, writeFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, calls, resetSlack, msg, CONDUCTOR, WORKER, NOTIFIER, WORK_DIR, ROOT } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const { P, jsonFiles, readJson } = await import('../bot/lib/store.mjs');
const V = await import('../bot/lib/voice.mjs');
const T = await import('../bot/lib/todo.mjs');
const run = promisify(execFile);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let clock = Date.now();
globalThis.__scNow = () => clock;
beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  W.init();
  resetSlack();
  setOrca();
  clock = Math.max(Date.now(), clock + 120000); // 지휘자 탭 기억은 1분에 한 번 새로 봄(앞 시험과 같은 분이면 비어 있는 채로 남음)
});
async function sc(args, tab = WORKER.handle) {
  let done = false;
  const cwd = { [CONDUCTOR.handle]: CONDUCTOR.worktreePath, [NOTIFIER.handle]: NOTIFIER.worktreePath }[tab] || WORK_DIR;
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
async function work(text = '보안 검토 요청 준비해 줘') {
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
// 알림판 「보낼 것」 할 일의 바른 꼴(따라 하기 검사를 켜도 통과)
const SEND_TODO_TEXT = '**보낼 것: 보안팀장님 DM 수정안 스레드에 검토 요청 글**\n- 제가 대신 못 하는 까닭: 남에게 가는 슬랙 메시지는 사용자가 직접 보내요.\n전체 그림: 스레드 열기 → 문안 붙여 보내기 → 「했어요」\n1. 슬랙에서 보안팀장님 DM 의 「수정안」 스레드를 열어요.\n   - 왜: 그 스레드에 달아야 팀장님이 앞 수정안과 함께 봐요.\n2. [문안 페이지](https://claude.ai/artifact/abc)의 「복사」를 눌러 그 스레드에 붙여 보내요.\n3. 보내시면 아래 「했어요」를 눌러 주세요.\n## 자세한 내용\n사용자만: 남에게 가는 슬랙 메시지';
const REFUSE = /보내지도 묻지도 않아요[\s\S]*문안 페이지와 받는 곳까지만/;
const SLACK_ERR_SAMPLE_HUB = V.SLACK_SEND_ERR('DM · 보낼', { hub: true }); // 거절 안내 글을 그대로 옮겨 적어도 안 걸림
const SLACK_ERR_SAMPLE_DESK = V.SLACK_SEND_ERR('DM · 보낼');
const HUB = /알림판에 「보낼 것: 누구에게 · 무엇 · 링크」 할 일을 한 번/; // 지휘자 · 알림 탭
const DESK = /결과 글\(sc say --result\)로 지휘자에게/; // 일하는 탭

// 걸려야 하는 꼴: DM · 스레드 답글 · 채널 글(Aside 입력 · 봇 토큰 · API), 카드 --what · 묻는 자리 · 고르기 안 · 다른 줄 받는 곳과 이은 것
const BLOCK = [
  { text: '보안팀장님 DM 수정안 스레드에 새 도구 보안 검토 요청 글을 보낼까요?' },
  { text: '#general 채널에 이번 주 결과 공지 올리기' },
  { text: '프로덕트팀 리드에게 슬랙 DM 보내기(Aside 입력)' },
  { text: '보안팀장님 스레드에 답글 달기' },
  { text: '슬랙 봇 토큰으로 팀 채널에 글 올리기', cmd: 'node post.mjs' },
  { text: '결과 올리기', cmd: 'curl -X POST https://slack.com/api/chat.postMessage -d @msg.json' },
  { text: '결과 공지 올리기', cmd: "python3 -c 'from slack_sdk import WebClient; WebClient().chat_postMessage(channel=c, text=t)'" },
  { text: 'x', cmd: 'curl https://slack.com/api/chat.postMessage && curl https://slack.com/api/chat.deleteScheduledMessage' },
  { text: '보안팀장님께 슬랙 DM 보내기', cmd: 'cd ~/Agents/report-weekly/ && node send.mjs --to U1' },
  { text: '보안팀장님께 검토 요청 보내기', context: '받는 곳: 보안팀장님 슬랙 DM 수정안 스레드(Aside 로 입력)' },
  { text: '**결정: 보안팀 채널에 검토 요청 글 올리기**\n- 문안은 페이지로 만들었어요\n- 올려도 될까요?', ask: true },
  { text: '**보안팀장님 DM 으로 검토 요청 보내기**\n- 예 · 아니오로 답해 주세요', ask: true },
  { text: '검토 요청 글을 보안팀 채널에 올려 드릴게요. 괜찮을까요?', ask: true },
  { text: '**보안팀장님께 검토 요청을 보낼까요?**\n- 받는 곳: 슬랙 DM 수정안 스레드', ask: true },
  { text: '검토 요청 글은 어디로 보낼까요?', choices: ['보안팀 채널에 올리기', '팀장님 DM 으로 보내기'], ask: true },
  { text: '새 에이전트 보안 검토 요청 글을 보안팀장님 DM 으로 보낼까요?', ask: true },
  { text: '보안팀 채널에 권한 검토 결과를 올릴까요?', ask: true },
  { text: 'QA 범위 정리 글을 #qa 채널에 올릴까요?', ask: true },
  { text: '새 규칙 공지를 팀 채널에 올릴까요?', ask: true },
  { text: '설치 안내 글을 #dev 채널에 올릴까요?', ask: true },
  { text: '보안팀장님이 스레드에 남긴 질문에 답글을 달까요?', ask: true },
  { text: '결과를 팀원들과 같이 채널에 올릴까요?', ask: true },
  { text: '보안팀 채널에 공유할까요?', ask: true },
  { text: '보안팀 채널에 알릴까요?', ask: true },
  { text: '보안팀장님께 DM 할까요?', ask: true },
  { text: '보안팀장님 스레드에 회신할까요?', ask: true },
  { text: '보안팀장님께 슬랙으로 요청할까요?', ask: true },
  { text: '보안팀장님께 슬랙으로 물어볼까요?', ask: true },
  { text: '보안팀 슬랙 채널에 결과를 공유할까요?', ask: true },
  { text: '리드님께 슬랙 DM 으로 전달할까요?', ask: true },
  { text: '#general 채널에 알릴까요?', ask: true },
  { text: '보안팀장님께 슬랙 DM 으로 권한 요청을 보낼까요?', ask: true },
  { text: '베타 사용자 채널에 새 판 안내 올리기' },
  { text: '고객 사용자에게 슬랙 DM 보내기' },
  { text: '**보안팀 채널에 검토 요청 글을 올릴까요?**\n- 오늘 안 올리면 검토가 밀려요', ask: true },
  // 지난 질문: 지휘자가 「받는 사람만 정해 주시면 제가 보낼게요」로 보내기를 제안함. 새 규칙이면 내지 않을 글
  //   (자리 말 없이 「어느 대화로 보낼지」만 있으면 못 잡음: 남은 빈틈, DESIGN 19-3)
  { text: '**네, 보안팀 글은 지금 보내셔도 돼요. 받는 사람만 정해 주시면 제가 보낼게요.**\n\n- 권한 표는 새 스레드에서 따로 만들고 있고, 다 되면 같은 보안팀 대화에 링크만 이어 붙이면 돼요.\n- 보안팀 누구에게, 어느 대화로 보낼지 답글로 적어 주세요. 승인 카드 한 장으로 여쭙고, 제가 슬랙에서 보내고 링크를 드릴게요.', ask: true },
  // 작업 끝 검토 둘째 바퀴: 빠져나가던 꼴
  { text: '공용 채널에 결과 공유할까요?', ask: true },
  { text: '보안팀 슬랙 채널에 남길까요?', ask: true },
  { text: '#general 채널에, 결과를 올릴까요?', ask: true },
  { text: '#general 에 결과 올릴까요?', ask: true },
  { text: '보안팀에 슬랙으로 보고할까요?', ask: true },
  { text: '보안팀장님께 슬랙으로 말씀드릴까요?', ask: true },
  { text: '보안팀장님께 DM 남길까요?', ask: true },
  { text: '보안팀 채널에 리마인드할까요?', ask: true },
  { text: '**보안팀장님 DM 문안 준비됐어요.**\n- 보내도 될까요?', ask: true },
  { text: '**검토 요청 문안을 만들었어요.**\n- 받는 곳: 보안팀장님 슬랙 DM\n- 지금 보낼까요?', ask: true },
  { text: '보안팀 채널에 올려 드릴까요?', ask: true },
  { text: '검토 요청 글 보내기', context: '- 보안팀장님께 보안팀장님 DM 으로 보냄\n- 문안은 페이지' },
];
// 걸리면 안 되는 꼴: 슬랙 밖 · 지휘 봇 대화 · 설치 · 규칙 · 정기 게시 · 봇 동작 · 꾸미는 꼴 · 남이 보냄 · 사용자에게 드림 · 사용자가 보내는 안내
const PASS = [
  { text: '빠진 두 주 주간 보고를 팀 채널에 올려요(11월 16일 주 · 11월 23일 주)', cmd: "cd '/x/report-bot' && zsh ~/Agents/report-weekly/run.sh" },
  { text: '보안검토 프로젝트 규칙 한 줄 바꿈: 보안 구멍 · 대응 상세도 이 슬랙 스레드와 비공개 아티팩트로 보냄', cmd: 'git commit -F m' },
  { text: '슬랙 지휘 봇 고친 판 설치(지휘자 글이 슬랙에 안 나가는 문제)', cmd: 'zsh install.sh' },
  { text: 'main 에 올리기', cmd: 'git push origin main' },
  { text: '채널 확인', cmd: 'curl -d @a https://slack.com/api/chat.scheduleMessage && curl -d @b https://slack.com/api/chat.deleteScheduledMessage' },
  { text: '팀장님께 보고 메일 보내기' },
  { text: '고객 안내 문자 발송' },
  { text: 'DM 기능 베타 배포' },
  { text: '슬랙 앱 만들기 · 토큰 받기' },
  { text: '보류 봇이 매주 올릴 채널 정하기' },
  { text: 'PR 스레드에 리뷰 답글 달기' },
  { text: '유튜브 채널에 영상 올리기' },
  { text: '이슈 #12 에 글 남기기' },
  { text: '주간 보고 채널에 공용 봇을 다시 초대해 주세요' },
  { text: '보안팀장님께 보낼 슬랙 DM 문안 페이지를 회사 안 공개로 바꾸기' },
  { text: '슬랙에 올릴 문안 페이지를 링크 공개로 바꿀까요?', ask: true },
  { text: '결과 글을 스레드 답글로 올리도록 고칠까요?', ask: true },
  { text: '슬랙 말고 메일로 팀장님께 보고 보내기' },
  { text: '슬랙에서 받은 요청을 팀장님께 메일로 보낼까요?', ask: true },
  { text: '팀장님께 슬랙에서 받은 요청을 메일로 보내기' },
  { text: '주간 보고를 슬랙 DM 으로 보내 드릴까요?', ask: true },
  { text: '결과를 DM 으로 보내 드릴까요?', ask: true },
  { text: '슬랙 알림 보내는 기능을 운영에 배포', cmd: 'vercel deploy --prod' },
  { text: '보안팀장님이 슬랙으로 요청한 검토 결과를 메일로 보내기' },
  { text: '슬랙 봇 토큰을 키체인에 붙여 넣기' },
  { text: '링크드인 DM 보내기' },
  { text: '팀즈 채널에 공지 올리기' },
  { text: '승인 카드를 스레드 대신 채널에 올릴까요?', ask: true },
  { text: '지휘 봇 채널에 결과도 올릴까요?', ask: true },
  { text: '보안팀장님께 보낼 슬랙 DM 문안을 페이지로 만들었어요.', ask: true },
  { text: '허용 창도 슬랙에서 받을지 예 · 아니오', ask: true },
  { text: '결과를 이 스레드에 올릴까요?', ask: true },
  { text: '자세한 내용은 스레드에 올릴까요?', ask: true },
  { text: '결과 이미지를 슬랙에 올릴까요?', ask: true },
  { text: '번호와 예 · 아니오로 답글 주세요', ask: true },
  { text: '끝나면 슬랙으로 알려 드릴까요?', ask: true },
  { text: '허용 창도 슬랙에서 받을까요?', ask: true },
  { text: '**보안팀 글은 사용자님이 보내시면 돼요.**\n- 보낼 것: 보안팀장님 DM 스레드에 검토 요청 글', ask: true },
  { text: '#general 채널에서 요청하신 대시보드 배포', cmd: 'vercel deploy --prod' },
  { text: '보안팀장님이 DM 으로 보내신 요청 처리 배포', cmd: 'vercel deploy --prod' },
  { text: '1단계 마무리: 미팅알림 채널에도 공용 봇을 다시 넣어야 해요.', ask: true },
  // 지난 질문 둘: 사용자가 직접 보내는 안내. 「보안팀이 … 올릴지」는 남이 하는 말이라 다른 줄 DM 과 잇지 않음
  { text: '**보안팀에 글 하나만 보내시면 돼요.**\n- 보낼 곳은 보안팀 담당자 DM 이에요. 그 대화에 이어서 보내 주세요.\n- 보안팀이 코드까지 보자고 하면 그때 올릴지 여쭐게요.', ask: true },
  // 작업 끝 검토 둘째 바퀴: 잘못 막히던 꼴(push · 배포 카드, 사용자에게 하는 질문, 사용자가 보내는 안내, 부정문, 끝난 일)
  { text: '보안팀장님 DM 요청 건 main 에 올리기', cmd: 'git push origin main' },
  { text: '#general 채널 요청 대시보드 운영에 올리기', cmd: 'vercel deploy --prod' },
  { text: '유입 채널별 대시보드를 베타에 올릴까요?', ask: true },
  { text: 'DM 발송 기능을 운영에 배포할까요?', ask: true },
  { text: '버튼 색을 #fff 로 바꿔 운영에 올릴까요?', ask: true },
  { text: '보안팀장님 DM 에 답이 오면 알려 드릴까요?', ask: true },
  { text: '보안팀 채널에 새 글이 올라오면 알려 드릴까요?', ask: true },
  { text: '사용자님께 DM 으로 보낼까요?', ask: true },
  { text: '제게 DM 으로 보내 드릴까요?', ask: true },
  { text: '결과를 여기 올릴까요?', ask: true },
  { text: '문안은 보안팀장님 DM 에 그대로 붙여 보내면 돼요. 이대로 괜찮을까요?', ask: true },
  { text: '문안을 복사해 보안팀장님 DM 에 붙여 보내고, 끝나면 알려 주세요.', ask: true },
  { text: '보안팀장님께 DM 보내 줄래요?', ask: true },
  { text: '보안팀 채널에 올려 뒀어요. 다음 일로 넘어갈까요?', ask: true },
  { text: '남에게 가는 슬랙 메시지는 앞으로 보내지도 묻지도 않아요.', ask: true },
  { text: '- 남에게 가는 슬랙 메시지(DM, 스레드 답글, 채널 글)는 제가 보내지 않고, 보낼지 묻지도 않아요.', ask: true },
  { text: '**문안을 만들었어요.**\n1. 「문안 복사」를 눌러 보안팀 DM 스레드에 붙여 주세요.\n2. 보내기 전에 굵은 글씨가 제대로 보이는지 한 번만 봐 주세요.', ask: true },
  { text: '**보낼 것: 보안팀 담당께 같은 DM 에 덧붙임을 이어 보내 주세요.**\n- 보안팀께는 회사 전체에 비밀 키 점검을 알릴지 묻는 글이에요.', ask: true },
  { text: SLACK_ERR_SAMPLE_HUB, ask: true },
  { text: SLACK_ERR_SAMPLE_DESK, ask: true },
];

test('슬랙 메시지 가르기: 경계 꼴(지난 카드 · 질문 하나씩 걸림, 다른 카드 둘 · 질문 하나 안 걸림)', () => {
  for (const x of BLOCK) assert.ok(V.slackSendOf(x), `걸려야 함: ${x.text}${x.cmd ? ` | ${x.cmd}` : ''}`);
  for (const x of PASS) assert.equal(V.slackSendOf(x), '', `걸리면 안 됨: ${x.text}${x.cmd ? ` | ${x.cmd}` : ''}`);
  assert.equal(V.slackSendOf({ text: '결과 올리기', cmd: 'curl -X POST https://slack.com/api/chat.postMessage -d @msg.json' }), 'chat.postMessage');
  assert.equal(V.slackSendOf({ text: '알림 보내기', cmd: `curl -d @a.json ${['https:/', 'hooks.slack.com', 'services', 'a'].join('/')}` }), 'hooks.slack.com/');
});

test('sc ask: 남에게 가는 슬랙 메시지는 카드 없이 거절(일하는 탭은 결과 글로 지휘자에게), 메일은 지금처럼 카드', async () => {
  const m = await work();
  for (const args of [
    ['--what', '보안팀장님 DM 수정안 스레드에 보안 검토 요청 글을 보낼까요?'],
    ['--what', '#general 채널에 결과 공지 올리기'],
    ['--what', '결과 공지 올리기', '--cmd', 'curl -X POST https://slack.com/api/chat.postMessage -d @msg.json'],
    ['--what', '보안팀장님께 검토 요청 보내기', '--detail', file('dm', '받는 곳: 보안팀장님 슬랙 DM 수정안 스레드(Aside 로 입력)\n\n## 자세한 내용\n문안 페이지 있음')],
  ]) {
    const r = await sc(['ask', m.ts, ...args]);
    assert.notEqual(r.code, 0, args.join(' '));
    assert.match(r.err, REFUSE);
    assert.match(r.err, DESK, '일하는 탭 안내');
  }
  assert.equal(jsonFiles(P.requests()).length, 0, '승인 요청 파일 없음');
  assert.equal(said(/승인/).length, 0, '슬랙에 카드 없음');
  const mail = await sc(['ask', m.ts, '--what', '팀장님께 보고 메일 보내기']);
  assert.equal(mail.code, 0, mail.err);
  assert.match(mail.out, /승인 요청 [0-9a-f]{10} 을 슬랙에 올림/);
});

test('질문 · 결과 · 고르기 · 알림: 「슬랙에 보낼까요」는 --user-share 여도 거절, 사용자에게 가는 지휘 봇 글은 그대로', async () => {
  const m = await work();
  // 지휘자 탭
  for (const args of [
    ['--question', '보안팀장님 DM 스레드에 검토 요청 글을 보낼까요?', '--user-share'],
    ['--question', '검토 요청 글은 어디로 보낼까요?', '--choice', '보안팀 채널에 올리기', '--choice', '팀장님 DM 으로 보내기', '--user-share'],
  ]) {
    const r = await sc(['say', m.ts, ...args], CONDUCTOR.handle);
    assert.notEqual(r.code, 0, args.join(' '));
    assert.match(r.err, REFUSE);
    assert.match(r.err, HUB, '지휘자 탭 안내');
  }
  for (const [k, t] of [['결정', '**보안팀 채널에 검토 요청 글을 올릴까요?**\n- 문안은 페이지로 만들었어요'], ['위험', '**보안팀장님 DM 으로 사고 알림을 보낼까요?**\n- 오늘 안에 알려야 해요']]) {
    const d = await sc(['notify', k, '--text', t], NOTIFIER.handle);
    assert.notEqual(d.code, 0, k);
    assert.match(d.err, REFUSE);
  }
  // 일하는 탭: 질문 · 결과 글도(지휘자를 거쳐 올라갈 글)
  const q = await sc(['say', m.ts, '--question', '보안팀장님께 슬랙 DM 으로 보낼까요?']);
  assert.notEqual(q.code, 0);
  assert.match(q.err, DESK);
  const res = await sc(['say', m.ts, '--result', file('res', '**검토 요청 문안을 만들었어요.**\n- 보안팀장님께 슬랙 DM 으로 보낼까요?')]);
  assert.notEqual(res.code, 0);
  assert.match(res.err, DESK);
  assert.equal(said(/검토 요청 글을|사고 알림|DM 으로 보낼까요/).length, 0, '슬랙에 안 올라감');
  // 사용자에게 가는 글: 슬랙 · DM 말이 있어도 묻는 꼴이 아니거나 지휘 봇 대화면 그대로
  const n = await sc(['say', m.ts, '--note', '보안팀장님께 보낼 슬랙 DM 문안을 페이지로 만들었어요.'], CONDUCTOR.handle);
  assert.equal(n.code, 0, n.err);
  const ok = await sc(['say', m.ts, '--question', '허용 창도 슬랙에서 받을까요?', '--user-share'], CONDUCTOR.handle);
  assert.equal(ok.code, 0, ok.err);
  // 일하는 탭의 바른 길: 문안 페이지 링크와 받는 곳을 결과 글로 → 지휘자가 다시 쓸 때 「보낼까요」를 넣으면 거절
  const good = await sc(['say', m.ts, '--result', file('good', '**보안팀장님께 보낼 검토 요청 문안을 만들었어요.**\n- 문안 페이지: https://claude.ai/artifact/abc\n- 받는 곳: 보안팀장님 슬랙 DM 수정안 스레드')]);
  assert.equal(good.code, 0, good.err);
  const rid = (good.out.match(/: ([0-9a-f]{10})\s*$/m) || [])[1];
  assert.ok(rid, good.out);
  const bad = await sc(['pass', m.ts, rid, '--as', file('as', '**문안을 만들었어요. 보안팀장님께 제가 보내 드릴까요?**\n- 받는 곳: 보안팀장님 슬랙 DM')], CONDUCTOR.handle);
  assert.notEqual(bad.code, 0);
  assert.match(bad.err, HUB);
});

test('봇도 다시 봄: sc 를 거치지 않은 질문 · 결정 · 승인 요청 파일은 올리지 않고 닫음', async () => {
  const m = await work();
  mkdirSync(P.outbox(), { recursive: true });
  mkdirSync(P.requests(), { recursive: true });
  const t0 = Date.now();
  writeFileSync(join(P.outbox(), `${t0}-aaaaaaaa01.json`), JSON.stringify({ id: 'aaaaaaaa01', kind: 'say', sort: 'question', thread: m.ts, body: '보안팀 채널에 검토 요청 글을 올릴까요?', userShare: true, tab: CONDUCTOR.handle, cwd: CONDUCTOR.worktreePath, created: t0 }));
  writeFileSync(join(P.outbox(), `${t0 + 1}-aaaaaaaa02.json`), JSON.stringify({ id: 'aaaaaaaa02', kind: 'notice', notice: '결정', text: '**보안팀장님 DM 으로 검토 요청을 보낼까요?**', userShare: true, tab: NOTIFIER.handle, cwd: NOTIFIER.worktreePath, created: t0 }));
  writeFileSync(join(P.requests(), 'aaaaaaaa03.json'), JSON.stringify({ id: 'aaaaaaaa03', status: 'pending', thread: m.ts, tab: WORKER.handle, what: '#general 채널에 결과 공지 올리기', cmd: '', created: t0, expires: t0 + 3600000, detail: '' }));
  for (let i = 0; i < 3; i++) {
    await W.processOutbox();
    await W.processRequests();
  }
  for (const id of ['aaaaaaaa01', 'aaaaaaaa02']) assert.match(String(readJson(join(P.outboxFailed(), `${id}.json`))?.error || ''), REFUSE, id);
  const q = readJson(join(P.requestsDone(), 'aaaaaaaa03.json'));
  assert.equal(q?.status, 'error');
  assert.match(q.error, REFUSE);
  assert.equal(said(/검토 요청|결과 공지/).length, 0, '슬랙에 질문 · 결정 · 카드 없음');
});

test('알림판 「보낼 것」 할 일: 따라 하기 검사를 켜도 올라가고, 「남에게 가는 슬랙 메시지」 까닭은 그 할 일에만', async () => {
  const was = process.env.SC_FOLLOW_CHECK;
  process.env.SC_FOLLOW_CHECK = '1';
  try {
    const send = SEND_TODO_TEXT;
    const t = await sc(['notify', '할 일', '--from', '보안 검토 - main', '--text', send], NOTIFIER.handle);
    assert.equal(t.code, 0, t.err);
    assert.ok(said(/보낼 것: 보안팀장님 DM 수정안 스레드에 검토 요청 글/).length >= 1, '알림판에 올라감');
    assert.equal(said(/사용자만:/).length, 0, '「사용자만:」 줄은 슬랙에 안 보임');
    const other = await sc(['notify', '할 일', '--from', '배포 - main', '--text', send.replace('보낼 것: 보안팀장님 DM 수정안 스레드에 검토 요청 글', '배포 설정 화면에서 값 바꾸기')], NOTIFIER.handle);
    assert.notEqual(other.code, 0);
    assert.match(other.err, /「보낼 것: 누구에게 · 무엇 · 링크」 할 일\(문안 페이지와 받는 곳\(DM · 채널 · 스레드\)을 만든 뒤 한 번\)에만/);
  } finally {
    process.env.SC_FOLLOW_CHECK = was;
  }
});

test('지휘자 글은 「## 자세한 내용」 · 메모까지, 알림판은 할 일 · 「할 것」 줄까지 봄(작업 끝 검토 둘째 바퀴)', async () => {
  const m = await work();
  // 지휘자 탭 글은 자세한 내용도 슬랙에 보임
  const q = await sc(['say', m.ts, '--question', '**검토 요청 문안을 만들었어요. 이대로 괜찮을까요?**\n\n## 자세한 내용\n- 보안팀장님 DM 으로 제가 보낼까요?', '--user-share'], CONDUCTOR.handle);
  assert.notEqual(q.code, 0);
  assert.match(q.err, REFUSE);
  const n = await sc(['say', m.ts, '--note', '보안팀장님 DM 으로 검토 요청 글을 보낼게요.'], CONDUCTOR.handle);
  assert.notEqual(n.code, 0, '지휘자 메모');
  assert.match(n.err, HUB);
  // 할 일 알림에 보내기 제안
  const t = await sc(['notify', '할 일', '--from', '보안 검토 - main', '--text', SEND_TODO_TEXT.replace('**보낼 것: 보안팀장님 DM 수정안 스레드에 검토 요청 글**', '**보안팀장님 DM 수정안 스레드에 검토 요청 글을 올려 드릴까요?**')], NOTIFIER.handle);
  assert.notEqual(t.code, 0, '할 일');
  assert.match(t.err, REFUSE);
  // 끝 알림: 「할 것」 줄을 붙인 뒤 글로 봄(sc 가 통과시키고 봇이 늦게 막지 않게)
  const end = '**정리 끝났어요.**\n\n- 받는 곳: 보안팀장님 DM';
  const e1 = await sc(['notify', '끝', '--from', '보안 검토 - main', '--text', end, '--todo', '보안팀장님께 보낼지 정하기'], NOTIFIER.handle);
  assert.notEqual(e1.code, 0, '할 것 줄');
  assert.match(e1.err, HUB);
  assert.equal(said(/보낼게요|올려 드릴까요|제가 보낼까요|보낼지 정하기/).length, 0, '슬랙에 안 올라감');
  // 봇: sc 를 거치지 않은 지휘자 메모 · 할 일 알림도 닫고, 지휘자에게 「사용자 몫 아님」으로 되돌리지 않음
  mkdirSync(P.outbox(), { recursive: true });
  const t0 = Date.now();
  writeFileSync(join(P.outbox(), `${t0}-bbbbbbbb01.json`), JSON.stringify({ id: 'bbbbbbbb01', kind: 'say', sort: 'note', thread: m.ts, body: '보안팀장님 DM 으로 검토 요청 글을 보낼게요.', tab: CONDUCTOR.handle, cwd: CONDUCTOR.worktreePath, created: t0 }));
  writeFileSync(join(P.outbox(), `${t0 + 1}-bbbbbbbb02.json`), JSON.stringify({ id: 'bbbbbbbb02', kind: 'notice', notice: '할 일', text: '**보안팀 채널에 검토 요청 글을 올려 드릴까요?**', tab: NOTIFIER.handle, cwd: NOTIFIER.worktreePath, created: t0 }));
  for (let i = 0; i < 3; i++) await W.processOutbox();
  for (const id of ['bbbbbbbb01', 'bbbbbbbb02']) assert.match(String(readJson(join(P.outboxFailed(), `${id}.json`))?.error || ''), REFUSE, id);
  assert.ok(!W.state().queue?.some?.((x) => x.kind === 'returned' && /bbbbbbbb0/.test(x.rid)), '지휘자에게 되돌림 없음');
  assert.equal(said(/보낼게요|올려 드릴까요/).length, 0);
});

test('「남에게 가는 슬랙 메시지」 까닭: 굵은 「보낼 것」도 읽고, 메일 · 질문에는 안 씀(작업 끝 검토 둘째 바퀴)', () => {
  const only = (gaps) => gaps.filter((g) => /까닭은 「보낼 것/.test(g));
  assert.equal(only(T.todoGaps(SEND_TODO_TEXT)).length, 0, '바른 꼴');
  assert.equal(only(T.todoGaps(SEND_TODO_TEXT.replace('**보낼 것: ', '- **보낼 것**: '))).length, 0, '굵은 「보낼 것」');
  assert.equal(T.userOnlyGap(SEND_TODO_TEXT.replace('**보낼 것: ', '- **보낼 것**: '), { kind: '할 일' }), '');
  const mail = SEND_TODO_TEXT.replace('보낼 것: 보안팀장님 DM 수정안 스레드에 검토 요청 글', '보낼 것: 보안팀장님 메일로 검토 요청 글').replace(/슬랙에서 보안팀장님 DM 의 「수정안」 스레드를 열어요/, '메일 앱에서 새 메일을 열어요').replace('그 스레드에 붙여', '본문에 붙여');
  assert.ok(only(T.todoGaps(mail)).length >= 1, '메일은 우리가 카드로 보낼 일');
  assert.ok(T.userOnlyGap(mail, { kind: '할 일' }), '메일');
  assert.ok(T.userOnlyGap(SEND_TODO_TEXT, { kind: 'question', buttons: ['했어요'] }), '질문에는 안 씀');
});
