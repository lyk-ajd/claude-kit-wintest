// 앞으로의 끝 시각 약속 막기(DESIGN 28).
//   잡을 말 · 막지 말 말은 슬랙에 나간 글(보낸 글 · 못 보낸 글 · 승인 카드)의 문장 꼴을 따르고, 업무 내용은 같은 꼴의 일반 예시로 바꿨다.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync, writeFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setOrca, calls, resetSlack, msg, CONDUCTOR, WORKER, NOTIFIER, WORK_DIR, ROOT } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const { P, readJson, jsonFiles } = await import('../bot/lib/store.mjs');
const { etaOf, isLater, ETA_ERR } = await import('../bot/lib/eta.mjs');
const run = promisify(execFile);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// 잡을 말: 우리 일이 끝나거나 나갈 앞으로의 시각을 스스로 정한 것
const CATCH = [
  '네, 16:41 부터 하고 있어요. 끝 예상은 20:00 이에요.',
  '결과는 다 끝났을 때 한 번, 늦어도 오늘 09:10 에 이 스레드로 올립니다(08:45 검색량 수집 실행 확인까지 넣어서).',
  '바꾼 차례는 늦어도 12-14 08:15 전에 베타에 올려요.',
  '- 1~9번은 지금 고치는 중이고, 17:15 쯤 베타에 올려 여기에 한 줄로 알려 드릴게요.',
  '이것부터 17:40 쯤 베타에 먼저 올리게 바꿨어요.',
  '- 10번은 바로 이어서 하고, 끝 시각은 17:40 베타 알림에 같이 적어 드릴게요.',
  '- 주문 관리 기획서 피드백 문서는 밤새 만들어 아침 08:30 전에 이 스레드에 따로 올릴게요.',
  '내일 09시 전에 드릴게요.',
  '내일 아침 8시 전에 고친 전후 화면을 나란히 놓은 페이지와 베타 주소를 이 스레드로 드릴게요.',
  '운영 반영과 남에게 나가는 일만은 모아 둬요. 8시 20분쯤 아침 정리 때 한 번에 드릴게요.',
  '네, 오후 1시 30분쯤 점검 결과를 확인해서 드릴게요.',
  '지금 바로 시작해서 오늘 저녁 6시 전에 첫 판을 드릴게요.',
  '업체 3곳 비교는 있지만 계약 기간을 감안한 정리는 오늘 저녁까지 한 장으로 드려요.',
  '아침 8시 반까지 PO 의 Claude 에 그대로 붙여 넣을 피드백 문서를 만들어 드릴게요.',
  '- 아침 8시 반에 밤사이 결과와 하실 일을 한 번에 모아 드릴게요.',
  '월요일 아침 전에 이 스레드로 드릴게요.',
  '**결과는 내일(12-13) 새벽 1시 안팎에 드릴게요.**',
  '**맡겼어요. 내일(12-08) 아침 9시 전까지 정리 문서와 바로 고쳐 쓰실 초안을 드릴게요.**',
  '**네, 리뉴얼 1판은 내일 08:00까지 끝내고, 제가 검토한 뒤 이 스레드에 보고할게요.**',
  '- 12:50 까지 같은 링크에 새 판으로 올리고, 결론이 바뀌는 줄이 있으면 그것부터 알려 드릴게요.',
  '지금부터 화면을 고치고 아침 7시 45분에 전후 비교로 보고할게요.',
  '- 이미 모은 질문으로 바꾸는 일이라, 문안과 상세 문서 새 판을 22시 50분 안쪽에 먼저 드려요.',
  '- 밤 묶음은 검토자 셋을 거쳐 내일 아침 베타 승인으로 올려요.',
  '아침에 베타 주소와 함께 한 번 정리해 드릴게요.',
  '- 카드 숫자: 12-03 까지 옛 질문 줄이 섞이는 문제는 이어서 고치고 있고, 12-17 까지 베타에 올려요.',
  '네, 다른 일보다 먼저 하게 했고 12시까지 받아 드릴게요.',
  '- 12:55 까지 답 드릴게요.',
  '1판은 12-14 오후로 미뤄요.',
  '정산 대조 본 작업 결과는 그대로 내일 08:00 에 지점 결과와 한 글로 드려요.',
  '늦어도 오늘 밤 11시, 검토와 숫자 대조를 마친 결과를 같이 올릴게요.',
];
// 막지 말 말: 이미 한 일 · 카드 · 사용자 몫 시각 · 정해진 자동 작업 · 자료가 차는 예상 · 남의 마감 · 회의 · 되풀이 일정 · 인용
const PASS = [
  '- 베타 반영 네 번(21:11 · 21:20 · 21:31 · 21:40) 모두 통과했어요.',
  '오늘 22:19 베타 반영했어요.',
  '- 19:07 부터 멈춰 있어요.',
  '- 16:15~16:40 사이에는 작업 탭이 안내 창에 막혀 25분이 비었어요.',
  '카드는 오늘 밤 9시 50분쯤까지 열려 있어요.',
  '이 스레드 위에 있고, 오후 1시 13분까지 누르시면 돼요.',
  '- 오늘 밤 0시 10분 목록 자동 최신화가 성공하는지는 그때 확인해서 알려 드릴게요.',
  '- 미팅 알림이 실제로 나가는지는 내일 오후 1시 58분에 확인할게요.',
  '**분석 도구 체험이 내일(12-02) 끝나요.**',
  '- 맥 기본 Claude 로그인이 12-13 22:49 에 끝나요.',
  '**이 맥의 클로드 로그인이 곧 끝나요. 빠르면 12월 5일, 늦어도 12월 9일 아침 8시 18분이에요.**',
  '지난주 월요일은 많을 때 시간당 11,584건까지 받아서, 늦어도 5분(저녁 6시대만 14분) 안에 들어왔어요.',
  '- 한 번 돌 때 10분(190개 안팎)까지라 네 번 이어 돌리면 16:20 쯤 남은 574개를 다 받아요.',
  '12-14 오후에 612줄 안팎까지 차요.',
  '12-14 오후에 다 채우면 여기에 한 줄로 알려 드릴게요.',
  '- 다시 받기는 내일(12-12) 아침 7시쯤 끝나요.',
  '아침 보고에 적어 드릴게요.',
  '검토자 둘은 오늘 밤 0시 뒤에 돌리고, 다 고친 뒤 새 베타 승인을 올려요.',
  '한도가 풀리는 내일 아침에 둘을 더 거친 뒤 베타 승인을 올려요.',
  '- 13시 회의 전에 첫 화면부터 같은 링크에 새 판으로 올리고, 못 맞추면 그때까지 된 것을 이 스레드에 바로 올릴게요.',
  '새 문서와 답글은 내일 오전 회의 전까지 이 스레드에 올릴게요.',
  '- 이번 시험에서 찾은 지난 한 달 충돌도 내일 아침 리포트에 한 번 보여 드려요.',
  '- 수요일 공지: 매주 수요일 저녁 8시에 지난 수요일 8시부터 일주일 치를 모아, 바로 붙여 넣을 수 있는 공지 문안을 새 스레드로 보내 드려요.',
  '- 위 내용을 12월 10일(목) 16시까지 저에게 DM 으로 부탁드립니다.',
  '- 정답은 다른 팀이 고른 것과, 다른 팀이 다시 확인한 결과(12월 8일쯤)를 드려요.',
  '낮에 놓치셔서 다시 올려요.',
  '- 베타: 아침 승인 단추는 새벽까지 만든 것만 올려요.',
  '오늘 낮에 더한 13줄은 검토 뒤 베타 승인으로 올려요.',
  '   1. 상세 조건 관리 메뉴(목록 화면): 18:49 에 올려 지금 베타 배포 중이에요.',
  '- 기준은 지점을 넣은 시각이 아니라 본사 시스템의 처리완료 시각이라고 화면 「?」에 적어요.',
  '- 끝 시각: 22:19 베타 반영',
  '- 그만큼 시간이 더 들어서 끝 시각은 다시 알려 드릴게요.',
  '받는 횟수를 늘리기로 정해서(돈 안 듦), 12-14 오후면 채울 수 있는 612줄이 다 차요.',
  '- 이 맥의 세션이 다 개인 계정으로 돌아요. 이 계정이 빠르면 12-10(목)부터 끊길 수 있어서 이걸 다시 로그인해요.',
  '- 만드는 사람은 개발팀 1~1.5명, 빠르면 한 달 안 베타',
  '사이트에는 아침에 봇을 깐 뒤 올려요.',
  '**예시 앱을 밤새 알파로 만들어, 아침에 눌러 볼 수 있는 베타 주소로 드릴게요.**',
  '- 큰 일은 계속: 내일 8시 첫 받기 뒤 매장 지도 순위가 실제로 붙는지 검색 담당 쪽이 확인하고, 안 붙으면 그때 알려 드릴게요.',
  '추천: 00:30 전에 충전할 수 있으면 계속하고, 5% 가 되면 그때 한 번 더 알려 드릴게요.',
  '- 12-09 10:47 키 없이: 운영 · 베타 · 개발 모두 400',
  '- 11-10 새벽: 사용량 한도로 실패했는데 확인한 것으로 넘어갔어요.',
  '- 내일 08:30 칸 미리 보기(파일은 안 씀): 머리 「지난 한 달에 찾은 것 (12)」',
  '- 오늘 오전 확인 결과: 베타 · 개발은 정상',
  '13:30쯤 답을 받으면 다시 알려 드릴게요.',
  '- 21:11 에 베타에 반영했고, 결과 화면은 여기 모아 드려요.',
  '- 매일 아침 8시에 밤사이 결과를 모아 드릴게요.',
  '- 17:10 에 확인 창이 다시 떠서 작업 탭이 25분 넘게 멈춰 쌓인 글 넷과 그 사이 들어온 사용자 글 둘을 하나로 모아 드려요.',
];
const NOW = new Date(2026, 11, 13, 10, 0); // 12-13 10:00
const CATCH_NOW = new Date(2026, 11, 12, 5, 0); // 잡을 말은 모두 그 시각 전에 쓴 글(12-12 05:00 으로 봄)
const LATE = new Date(2026, 11, 13, 23, 0);

test('잡을 말: 나간 글 꼴로 고른 앞으로의 끝 · 낼 시각 약속 30개 모두 걸림', () => {
  for (const t of CATCH) assert.ok(etaOf(t, CATCH_NOW), `안 걸림: ${t}`);
});

test('막지 말 말: 이미 한 일 · 카드 · 사용자 몫 · 자동 작업 · 자료 예상 · 남의 마감 · 회의 · 되풀이 · 지난 목록 47개 모두 통과', () => {
  for (const t of PASS) assert.equal(etaOf(t, NOW), '', `걸림: ${t}`);
});

test('인용 · 코드 · 사용자가 정한 시각은 안 봄', () => {
  // 사용자 말을 옮긴 > 줄과 「」 안
  assert.equal(etaOf('> 왜 끝나는 시각이 20시라고 했어?\n\n맞아요, 제가 잘못 정했어요.', NOW), '');
  assert.equal(etaOf('> 우선순위대로 같이 하고 끝나는 시각을 20시처럼 정하지 말고. 이해되지?\n\n네, 이해했어요. 시간은 정하지도 알리지도 않아요.', NOW), '');
  assert.equal(etaOf('앞으로는 「끝 예상 20:00」 같은 말이 보이면 고쳐요.', NOW), '');
  assert.equal(etaOf('> 그건 내일 오후로 미뤄요\n\n네, 그렇게 할게요.', NOW), '', '시가 없는 > 줄도 뺌');
  assert.equal(etaOf('막힌 글 예: `늦어도 내일 08:00 에 올릴게요`', NOW), '');
  assert.equal(etaOf('```\n늦어도 08:00 에 올립니다\n```\n위 글은 막혀요.', NOW), '');
  // 사용자가 > 줄로 정한 시각을 되받는 말은 통과, 다른 시각을 새로 정하면 걸림
  const said = '> 너가 다 판단하면서 밤새 해. 내일 08시까지 반복해\n\n**네, 8시까지 되풀이할게요. 결과는 8시 전에 여기 올릴게요.**';
  assert.equal(etaOf(said, NOW), '');
  assert.ok(etaOf(said.replace('8시 전에', '7시 전에'), NOW));
  // 기한 말 없는 인용(사용자 불만)은 시각을 열어 주지 않고, 날이 다르면 안 열림
  assert.ok(etaOf('> 왜 20시에 끝난다고 해?\n\n네, 20시까지 끝낼게요.', NOW));
  assert.ok(etaOf('> 내일 08시까지 반복해\n\n12-20 08:00 까지 올려요.', NOW));
  // 같은 말이 인용 밖에 있으면 걸림
  assert.ok(etaOf('끝 예상은 20:00 이에요.', NOW));
});

test('작업 끝 검토: 글 쓴 때보다 지난 시각 · 남의 일정 줄 · 거두는 말 · 해 넘김 · 승인에 걸린 실행 시각은 통과', () => {
  for (const [t, n] of [
    ['22:19 에 베타 반영 끝, 결과는 이 스레드에 바로 올려요.', LATE],
    ['21:11 에 베타 반영 완료, 결과 화면은 여기 모아 드려요.', LATE],
    ['12-12 14:05 에 머지, 지금 베타 확인 결과 올려요.', LATE],
    ['18:49 에 올린 판에서 찾은 문제를 지금 고쳐 올려요.', LATE],
    ['오늘 22:19 에 반영한 판 확인 결과를 드려요.', LATE],
    ['새벽 2시까지 돌린 결과를 지금 올려요.', LATE],
    ['오전에 말씀하신 화면은 지금 베타에 올려요.', LATE],
    ['오늘 아침에 받은 피드백 반영본을 지금 올려요.', LATE],
    ['17:10 에 확인 창이 다시 떠서 작업 탭이 멈춰 쌓인 글을 모아 드려요.', LATE],
    ['어제 22시에 올려 드렸고, 결과는 다시 볼게요.', LATE],
    ['- 12-30 14:05: 머지\n- 12-30 14:30: 베타 반영', new Date(2027, 0, 5, 9)],
    ['- 1-2: 베타 반영 끝\n- 3-4: 고치는 중', NOW],
    ['- 내일 14:00: 다른 팀 회의', NOW],
    ['- 12-15 10:00: 거래처 정산 마감', NOW],
    ['- 12-20: 분석 도구 체험 끝', NOW],
    ['- 내일: 사용자 확인 필요', NOW],
    ['앞서 말한 끝 예상 20:00 은 거둘게요. 되는 대로 바로 올려요.', NOW],
    ['끝 예상 20:00 은 이제 필요 없어졌어요.', NOW],
    ['- 예상 끝 시각 20:00 → 실제 19:42', NOW],
    ['- 다시 받기 완료 예상: 내일 아침 7시', NOW],
    ['- 분석 도구 체험 끝 예정일: 12-20', NOW],
    ['배송 ETA 칸은 오늘 베타에 넣었고, 확인 부탁드려요.', NOW],
    ['로그인이 늦어도 12월 9일 아침 8시 18분에 끝나는데, 그 전에 다시 로그인해 드릴게요.', new Date(2026, 11, 5, 9)],
    ['승인되면 트래픽이 적은 오늘 밤 10시에 배포할게요.', NOW],
  ]) assert.equal(etaOf(t, n), '', `걸림: ${t}`);
  // 날 없이 지금보다 이른 시각이라도 앞으로를 못 박은 말이면 다음 날 그 시각 약속
  assert.ok(etaOf('8시 반까지 드릴게요.', LATE));
  assert.ok(etaOf('아침에 베타 주소와 함께 한 번 정리해 드릴게요.', LATE));
  assert.ok(etaOf('20시 끝 예상이에요.', NOW), '시각이 끝 예상 바로 앞');
  assert.equal(isLater('12-30 14:00', new Date(2027, 0, 5)), false, '1월에 쓴 12월 날은 작년');
});

test('예외 하나만으로 지켜지는 말(지난 시각 규칙과 겹치지 않게 앞으로의 시각 · 앞으로를 못 박은 말로)', () => {
  for (const [t, n] of [
    ['- 정답은 다른 팀이 다시 확인한 결과(12월 8일쯤)를 드려요.', new Date(2026, 11, 3, 10)], // 괄호 안
    ['22:19 에 반영한 판을 지금 다시 올릴게요.', LATE], // 지금
    ['22:19 에 베타 반영 끝, 결과는 여기 모아 드릴게요.', LATE], // 끝,
    ['- 위 내용을 12월 10일(목) 16시까지 저에게 DM 으로 부탁드립니다.', new Date(2026, 11, 8, 10)], // 남에게 부탁
    ['22시에 올려 드렸고, 결과는 다시 볼게요.', LATE], // 올려 드렸
    ['어제 22시에 정리한 표를 다시 올릴게요.', LATE], // 어제
    ['어제 22시에 베타 결과를 다시 드릴게요.', LATE], // 어제(마디가 깨끗해도)
    ['내일 08:00 에 자동으로 돌게 맞췄고 결과는 그때 올릴게요.', NOW], // 이미 한 일(했고)
    ['내일 아침까지 쓰도록 지금 올릴게요.', NOW], // 지금(앞날이어도)
    ['내일 아침까지 화면 정리 끝, 결과는 바로 올릴게요.', NOW], // 끝,(앞날이어도)
    ['내일 오전까지 고르시고 결과는 바로 올릴게요.', NOW], // 사용자가 하는 움직임
    ['내일 아침까지 쓰게 올려 드렸고 결과는 다시 볼게요.', NOW], // 올려 드렸(앞날이어도)
    ['- 내일 오전: 화면 첫 판 미리 만들어 뒀어요', NOW], // 지난 말인 목록 줄
    ['체험 기간은 끝 예정이 내일 오후예요.', NOW], // 남의 끝 예정
    ['ETA 칸은 오늘 베타에서 볼 수 있어요.', NOW], // 끝 예상 옆에 시 · 때 없는 「오늘」
    ['내일 08:00 에 열리는 회의 자료와 지난주 숫자, 고객 문의 목록, 화면 시안 세 장을 한 번에 묶어 올릴게요.', NOW], // 45자 창
    ['늦어도 내일 08:00 에 열리는 회의 전이라 지금 바로 올릴게요.', NOW], // 늦어도 갈래 마디 끊김
  ]) assert.equal(etaOf(t, n), '', `걸림: ${t}`);
});

test('작업 끝 검토 둘째 바퀴: 이음 말 · 어젯밤 · 번호 범위 · 정리 줄 · 남의 끝 예정 · 승인 뒤 실행은 안 막음', () => {
  const at = (h, mi = 0, d = 13) => new Date(2026, 11, d, h, mi);
  for (const [t, n] of [
    ['22:19 에 베타 반영하고 확인 결과를 드릴게요.', at(23)],
    ['22:19 에 반영, 확인 결과를 드릴게요.', at(23)],
    ['18:49 에 베타에 올려 두고, 화면 확인 결과를 드릴게요.', at(23)],
    ['18:49 에 올려 보니 깨져서 고쳐 다시 올릴게요.', at(23)],
    ['13시에 고친 화면을 베타에 올릴게요.', at(15)],
    ['오전에 만든 표를 정리해 드릴게요.', at(15)],
    ['이것부터 17:40 쯤 베타에 먼저 올리게 바꿨어요.', at(18)],
    ['어젯밤 22:19 에 반영한 판 확인 결과를 드려요.', at(9)],
    ['어젯밤 11시에 고친 화면을 베타에 올려요.', at(9)],
    ['지난밤 23시에 고친 화면을 베타에 올려요.', at(9)],
    ['22:19 에 반영한 판 확인 결과를 드려요.', at(9)],
    ['어젯밤 23시에 베타 반영 결과를 드릴게요.', at(9)],
    ['- 1-3: 베타 반영 끝\n- 4-10: 고치는 중', at(10)],
    ['- 2-10: 베타 반영 끝', at(10)],
    ['- 5-12: 화면 고침', at(10, 0, 10)],
    ['- 오늘 밤: 1~9번 베타 반영했어요', at(21)],
    ['- 오늘 오후: 첫 판 베타에 올렸어요', at(14, 30)],
    ['- 오늘 저녁: 베타 반영 끝', at(18, 30)],
    ['끝 예상 20:00 보다 일찍 끝나서 지금 결과 올려요.', at(23)],
    ['어제 말한 끝 예상 20:00 은 지났고, 지금 결과 올려요.', at(23)],
    ['끝 예상 시각은 어제 20:00 였고 지금 결과 올려요.', at(23)],
    ['- 고객 계약 끝 예정일: 12-20', at(10)],
    ['- 설치 완료 예상: 내일 오후', at(10)],
    ['화면에 설치 완료 예상 시각(내일 오후 3시)을 보여 주게 바꿔 올릴게요.', at(10)],
    ['배송 ETA 는 오후 6시 기준으로 계산하게 바꿔 올릴게요.', at(10)],
    ['- 내일 08:30: 아침 리포트', at(10)],
    ['승인되면 늦어도 오늘 밤 10시에 배포할게요.', at(10)],
    ['오늘 밤 10시에 배포할게요(승인되면).', at(10)],
  ]) assert.equal(etaOf(t, n), '', `걸림: ${t}`);
  for (const [t, n] of [
    ['오늘 밤까지 올릴게요.', at(21)], // 그 때 안에 써도 「까지」 약속은 잡음
    ['10번은 17:40 쯤 베타에 올려 여기에 알려 드릴게요.', at(23)], // 「올려 … 드릴게요」는 다음 날 약속
    ['20시까지 남은 화면을 끝낼게요.', at(10)], // 모양 말(남은)은 시각을 안 가져감
    ['작업 끝 예상 20:00 이에요.', at(10)],
    ['이번 일 마무리 예상은 내일 오후예요.', at(10)],
    ['- 12-14 08:00: 베타 반영', at(10)],
    ['18:49 에 베타에 올려 두고, 결과를 드릴게요.', at(10)], // 앞으로의 시각이면 잡음
  ]) assert.ok(etaOf(t, n), `안 걸림: ${t}`);
});

test('일정 목록 줄: 앞으로의 시각으로 시작하는 줄만, 지난 시각 · 자동 작업 줄은 통과', () => {
  const plan = '만드는 순서와 끝 시각(모두 베타):\n- 오늘 20시쯤: 예시 앱 · 병원 목록 첫 판\n- 내일 오전: 못 잡는 검색어 첫 수집\n- 내일 저녁: 검토 · 베타 숫자 대조 끝';
  assert.match(etaOf(plan, new Date(2026, 11, 12, 14, 23)), /오늘 20시쯤: 예시 앱/);
  assert.match(etaOf('가능한 것 채우는 순서\n1. 오늘 밤: 목록 배지\n2. 12-15: 인계 메모 칸', new Date(2026, 11, 13, 15, 31)), /오늘 밤: 목록 배지/);
  assert.match(etaOf('- 17:40 쯤: 1~9번 베타', new Date(2026, 11, 13, 16, 48)), /17:40 쯤/);
  // 그 시각이 이미 지났으면 지난 일 목록
  assert.equal(etaOf(plan.replace(/\n- 내일[^\n]*/g, ''), new Date(2026, 11, 12, 21, 0)), '');
  assert.equal(etaOf('- 12-12 14:05: 머지\n- 12-12 14:30: 베타 반영', new Date(2026, 11, 13, 9, 0)), '');
  assert.equal(etaOf('- 17:40 쯤: 1~9번 베타', new Date(2026, 11, 13, 18, 0)), '');
  // 정해진 자동 작업 줄 · 날 없는 시각 줄은 목록으로 안 봄
  assert.equal(etaOf('- 내일 07:10: 구글 읽기 자동 실행', NOW), '');
  assert.equal(etaOf('- 20:00: 팀 회의', NOW), '');
});

test('isLater: 날 · 때 · 시각을 지금과 견줌, 모호하면 false', () => {
  const now = new Date(2026, 11, 13, 15, 31);
  assert.equal(isLater('내일', now), true);
  assert.equal(isLater('다음 주', now), true);
  assert.equal(isLater('12-15', now), true);
  assert.equal(isLater('12월 14일', now), true);
  assert.equal(isLater('12-12 23:00', now), false);
  assert.equal(isLater('오늘 밤', now), true);
  assert.equal(isLater('오늘 아침', now), false);
  assert.equal(isLater('오늘 16:00', now), true);
  assert.equal(isLater('오늘 오후 3시', now), false);
  assert.equal(isLater('오늘', now), false);
  assert.equal(isLater('12-13', now), false);
  assert.equal(isLater('월요일', now), false);
  assert.equal(isLater('01-02', now), true, '해를 넘긴 날');
});

test('안내 글: 걸린 말 · 바꾸는 법 · 지난 시각은 둬도 됨', () => {
  const e = ETA_ERR('끝 예상 20:00');
  assert.match(e, /「끝 예상 20:00」/);
  assert.match(e, /그 줄을 빼거나 「다 되는 대로 바로 올려요」로 바꿔/);
  assert.match(e, /병행 · 우선순위로 되는 대로 베타에 올리고 결과를 바로 올려요/);
  assert.match(e, /22:19 베타 반영/);
  assert.match(e, /> 줄로/);
  assert.equal(etaOf(e, NOW), '', '안내 글을 그대로 옮겨 적어도 안 걸림');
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
const file = (name, text) => {
  const p = join(process.env.SC_HOME, `${name}.md`);
  writeFileSync(p, text);
  return p;
};
async function work(text = '지점 화면 고쳐 줘') {
  const m = msg({ text });
  await W.onMessage(m);
  await W.deliverOnce();
  assert.equal((await sc(['take', m.ts])).code, 0);
  return m;
}
const REFUSE = /앞으로 끝낼 · 낼 시각을 정해 알리는 말 「[^」]+」이 있어 올리지 않았어요/;
const said = (re) => calls('chat.postMessage').filter((c) => re.test(JSON.stringify(c.args.blocks || []) + (c.args.text || '')));

test('sc say(진행 · 메모 · 질문 · 결과) · notify · ask · pass · goal new: 시각 약속이면 아무것도 안 올리고 되돌림', async () => {
  const m = await work();
  for (const [args, tab] of [
    [['--progress', '1~9번 고치는 중, 17:15 쯤 베타에 올릴게요'], CONDUCTOR.handle],
    [['--note', '**네, 16:41 부터 하고 있어요. 끝 예상은 내일 20:00 이에요.**'], CONDUCTOR.handle],
    [['--question', '**내일 09시 전에 드릴게요. 화면 순서는 이대로 갈까요?**', '--user-share'], CONDUCTOR.handle],
    [['--result', file('r1', '**1~9번을 베타에 올렸어요.**\n- 10번은 늦어도 내일 20:00 에 베타에 올립니다.')], WORKER.handle],
    [['--note', '바꾼 차례는 늦어도 내일 08:15 전에 베타에 올려요.'], WORKER.handle],
  ]) {
    const r = await sc(['say', m.ts, ...args], tab);
    assert.notEqual(r.code, 0, args.join(' '));
    assert.match(r.err, REFUSE, args.join(' '));
  }
  const n = await sc(['notify', '답', '--text', '**네, 내일 저녁 6시 전에 첫 판을 드릴게요.**'], NOTIFIER.handle);
  assert.notEqual(n.code, 0);
  assert.match(n.err, REFUSE);
  const nt = await sc(['notify', '끝', '--text', '**지점 화면 1판을 베타에 올렸어요.**\n- 베타: https://beta.example.com', '--todo', '내일 09시 전에 화면 순서를 정해 드릴게요'], NOTIFIER.handle);
  assert.notEqual(nt.code, 0, '할 것 줄(--todo)도 봄');
  assert.match(nt.err, REFUSE);
  const a1 = await sc(['ask', m.ts, '--what', '지점 화면을 내일 아침 8시에 베타에 올려 드릴게요']);
  assert.notEqual(a1.code, 0);
  assert.match(a1.err, REFUSE);
  const a2 = await sc(['ask', m.ts, '--what', '지점 화면 베타 승인', '--detail', file('d1', '**지점 화면 베타 승인**\n- 끝 예상은 내일 20:00 이에요.')]);
  assert.notEqual(a2.code, 0);
  assert.match(a2.err, REFUSE);
  const g = await sc(['goal', 'new', '--topic', '지점 화면', '--text', '1판은 내일 08:00까지 끝내고 이 스레드에 보고할게요.'], CONDUCTOR.handle);
  assert.notEqual(g.code, 0);
  assert.match(g.err, REFUSE);
  // 일하는 탭의 바른 결과 글은 받아 두고, 지휘자가 다시 쓸 때 시각을 정하면 거절
  const good = await sc(['say', m.ts, '--result', file('good', '**1~9번을 베타에 올렸어요.**\n- 22:19 베타 반영, 화면 확인까지 했어요.\n- 10번은 되는 대로 바로 올려요.')]);
  assert.equal(good.code, 0, good.err);
  const rid = (good.out.match(/: ([0-9a-f]{10})\s*$/m) || [])[1];
  assert.ok(rid, good.out);
  const bad = await sc(['pass', m.ts, rid, '--as', file('as', '**1~9번을 베타에 올렸어요.**\n- 10번은 17:40 쯤 베타에 올려 여기에 알려 드릴게요.')], CONDUCTOR.handle);
  assert.notEqual(bad.code, 0);
  assert.match(bad.err, REFUSE);
  assert.equal(said(/20:00|09시 전에|08:15|17:15|17:40|6시 전에|아침 8시에|08:00까지/).length, 0, '슬랙에 안 올라감');
  // sc 가 먼저 막아 봇에 넘긴 파일이 없음(봇이 다시 보는 것은 아래 시험)
  assert.deepEqual([...jsonFiles(P.outboxFailed()), ...jsonFiles(P.requests()), ...jsonFiles(P.requestsDone())], [], 'sc 가 파일을 쓰기 전에 막음');
  // 이미 한 일의 시각 · 시각 없는 약속은 그대로 올라감
  const ok = await sc(['pass', m.ts, rid, '--as', file('as2', '**1~9번을 베타에 올렸어요.**\n- 22:19 베타 반영, 화면 확인까지 했어요.\n- 10번은 되는 대로 바로 올려요.')], CONDUCTOR.handle);
  assert.equal(ok.code, 0, ok.err);
  const note = await sc(['say', m.ts, '--note', '오늘 22:19 베타 반영했어요. 10번은 다 되는 대로 바로 올려요.'], CONDUCTOR.handle);
  assert.equal(note.code, 0, note.err);
});

test('봇도 다시 봄: sc 를 거치지 않은 글 · 알림 · 목표 첫 글 · 승인 요청 파일은 올리지 않고 닫음', async () => {
  const m = await work();
  mkdirSync(P.outbox(), { recursive: true });
  mkdirSync(P.requests(), { recursive: true });
  const t0 = Date.now();
  writeFileSync(join(P.outbox(), `${t0}-bbbbbbbb01.json`), JSON.stringify({ id: 'bbbbbbbb01', kind: 'say', sort: 'note', thread: m.ts, body: '끝 예상은 내일 20:00 이에요.', tab: CONDUCTOR.handle, cwd: CONDUCTOR.worktreePath, created: t0 }));
  writeFileSync(join(P.outbox(), `${t0 + 1}-bbbbbbbb02.json`), JSON.stringify({ id: 'bbbbbbbb02', kind: 'notice', notice: '답', text: '**네, 내일 09시 전에 드릴게요.**', tab: NOTIFIER.handle, cwd: NOTIFIER.worktreePath, created: t0 }));
  writeFileSync(join(P.outbox(), `${t0 + 2}-bbbbbbbb04.json`), JSON.stringify({ id: 'bbbbbbbb04', kind: 'say', sort: 'progress', thread: m.ts, body: '내일 17:15 쯤 베타에 올려요', tab: WORKER.handle, cwd: WORK_DIR, created: t0 }));
  writeFileSync(join(P.outbox(), `${t0 + 3}-bbbbbbbb05.json`), JSON.stringify({ id: 'bbbbbbbb05', kind: 'goal', op: 'new', topic: '지점 화면', text: '1판은 내일 08:00까지 끝내고 이 스레드에 보고할게요.', tab: CONDUCTOR.handle, cwd: CONDUCTOR.worktreePath, created: t0 }));
  writeFileSync(join(P.requests(), 'bbbbbbbb03.json'), JSON.stringify({ id: 'bbbbbbbb03', status: 'pending', thread: m.ts, tab: WORKER.handle, what: '지점 화면 베타 승인', cmd: '', created: t0, expires: t0 + 3600000, detail: '- 늦어도 내일 20:00 에 베타에 올립니다.' }));
  for (let i = 0; i < 3; i++) {
    await W.processOutbox();
    await W.processRequests();
  }
  for (const id of ['bbbbbbbb01', 'bbbbbbbb02', 'bbbbbbbb04', 'bbbbbbbb05']) assert.match(String(readJson(join(P.outboxFailed(), `${id}.json`))?.error || ''), REFUSE, id);
  const q = readJson(join(P.requestsDone(), 'bbbbbbbb03.json'));
  assert.equal(q?.status, 'error');
  assert.match(q.error, REFUSE);
  assert.equal(said(/20:00|09시 전에|베타 승인|08:00까지/).length, 0, '슬랙에 글 · 알림 · 목표 첫 글 · 카드 없음');
});
