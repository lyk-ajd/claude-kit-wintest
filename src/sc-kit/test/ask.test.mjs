// 묻기만 한 사용자 글에 안내 한 줄(DESIGN 29).
//   잡을 말 · 붙이지 않을 말은 사용자가 슬랙에 쓴 글의 문장 꼴을 따르고, 업무 내용은 같은 꼴의 일반 예시로 바꿨다.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync } from 'node:fs';
import { join } from 'node:path';
import { setOrca, sent, resetSlack, msg, WORKER } from './helpers.mjs';
const W = await import('../bot/worker.mjs');
const { P } = await import('../bot/lib/store.mjs');
const { askOnly, askTags, ASK_HINT, ASK_HINT_TAB, ASK_MAX } = await import('../bot/lib/ask.mjs');

beforeEach(() => {
  rmSync(join(process.env.SC_HOME, 'state'), { recursive: true, force: true });
  W.init();
  resetSlack();
  setOrca();
});

// 잡을 말: 묻기만 한 글(묻는 꼴 제안 포함)
const CATCH = [
  // 묻기만 했는데 지우기 · 정리가 맡겨지기 쉬운 글
  '근데 설정 펼치면 나오는 것들은 옛것 그냥 남겨둔거야?',
  // 「~게 좋을 것 같은데 맞아?」: 지시로 받아 바로 바꾸기 쉬운 묻는 꼴 제안
  '근데 보니까 계정 갈아탈때 브라우저랑 확장 프로그램뿐만 아니라 각 세션에서 대화 이어받기 등 각종 허용이 항상 뜨던데 내가 자리를 비우면 정상적으로 안돌아가겠네?\n\n그럼 차라리 내가 퇴근하기 전에 두번째 계정으로 미리 갈아타고 지금 96% 이니 작업은 하지 말고 각종 허용 승인 등만 미리 싹 해놓고 대기하고 있다고 23시에 리셋되면 다시 작업 시작하는게 좋을 것 같은데 맞아?',
  '왜대답이 없어',
  '순서 준게 위에 사용자할일이야?',
  '뭘어떻게실행하면돼',
  '저거 승인하면 운영배포는 아니지?',
  '그리고 문서봇 데이터창고랑 개발팀 깃헙 연동 키는 다살아있나 얘네들안바꺼도되나',
  '이거 작업기록인가',
  '음 깃허브 권한은 그럼 뭔가 축소된 것 같은데 빋버킷 , 회사 깃허브, 팀 깃허브, 개인 깃허브 정도인 것 같은데 현황 파악해줄 수 있어? 어떤 권한들이 사라졌는지',
  '작업중 이동해서 인터넷 끊겼다가 다시살아나면 자동으로작업이어지나',
  '머지해야 되는거 2개지? 순차적으로 하나씩 하면돼? 동시에 머지해도 돼?',
  '음 음성까지 녹화하는 건 좀 어려울 것 같은데. 그리고 모니터 2개 쓰고 있으면 전체 녹화뜨면 되나? 그게 가능한가?',
  '음 헷갈리네 그럼 어떻게 되는거지? 예를 들어 a 가 모든 매장에 다 켜져 있으면 설정입력에 a 가 나올거고 근데 모든 지역에서 팔 수 있음 모든 지역 되어 잇을텐데 지역별로 설정이 다른게 문제인거네? 같은 본점인데',
  '그리고 지금 버전명이 그냥 번호인데\n\n20260105001 이런식으로 연도월날짜 001~999 로 가는게 직관적이지 않을까?',
  '왜 답장이 안오지?',
  '모니터 안나오는거 여기서 답변해줘. 왜 안되는거야? 재부팅했는데도',
  '그럼 이제 문안 메세지 링크 줘. 거기에 클로드 아티팩트 링크도 있지?',
  '그리고 추가 할인 규칙은 지금은 전체 퉁인데 매장별은 당연히 다르고 지점별로도 규칙서 보면 다르지 않아? 아니야? 확인해봐',
  '음 근데 홈은 따로 나뉜 화면이니까 내가 하면 되는데 전역 적용을 하려면 상품 목록 그리고 너가 말한 홈 머리 영역도 모두 실험 적용되어야 하는건데 이건 어드민이 없고 개발팀에서 코드쳐야 하는거야?',
  '혹시 출입카드에 그냥 인원 추가하는게 아니라 기본으로 전인원 출입 가능한 카드로 세팅하는것처럼 바꿀 수는 없어?',
  '그리고 고객화면에는 당연히 공용 번호로 나오는거고 13시에 정할 것은 없어도될 것 같아.\n\n근데 사람 유니크는 내선번호 기준으로 보내더라도 합계는 합으로 보니 이슈없고 문서 생성도 문서=1명의 사람이니까 이것도 상관없는거 아닌가',
  '근데 계속 모니터가 그냥 검은 화면인데 어케 해야됮? 이미 선도 ㄱ뺏다 꽂아도 보고 재부팅도 해보고 다 해본거 같아',
  '실제필드값 원본이랑 다 일치해?',
  // 남의 글을 옮기고 묻는 꼴: 옮긴 글의 「부탁드립니다 · 추가해주세요」는 시킴이 아님
  'A팀 - 위 키 삭제되면 문의들어올것 같은데, 서버 쪽 확인이 필요해서 꼭 공유 부탁드립니다. 라는데 이거 뭔말인지 모르겠어',
  '금지규칙이나 하지말것(키워드 추가) 훅도 추가해주세요! 훅 넣으면 머지하겠습니다 :pray: 라는데 이게 무슨말이지',
  // 주소 속 ? · 「~별로」(지역별로)는 물음 · 고칠 점이 아님, 주소 꼴 이름표는 지움
  'https://example.slack.com/archives/C0/p1?thread_ts=1.2&cid=C0 이거 확인해봐. 프레임워크별로 넣었다는게 무슨말이지?',
  'example.works/setting/…/new(https://example.works/setting/members/roles/new) 여기 지금 들어가서 조회용 역할을 어떻게 설정하면 눌러봐도 영향이 없을지. 알려줄 수 있어? 절대로 아무것도 만지지는 말고 보기만해',
  // 정보만 달라는 부탁 · 지난 일을 묻는 말 · 괄호 안이 시킴이 아닌 것
  '이거 왜 남아있어? 확인하고 알려줘',
  '저거 왜 수정했어?',
  '이거 왜 이래? (어제부터)',
  // 둘째 바퀴: 괄호 안 이름표 · 메모, 의문사 있는 이름씨 맺음, 제목 줄, 「확인 바람」, 「빼고 · 하고 나서 · ~지 + 알려줘」, 맞장구만 쓴 뒤 물음
  '항목(추가) 화면은 왜 비어 있어?',
  '이건 왜 남았어? (참고로 어제 수정)',
  '옛 메뉴는 왜 그대로 두고 새 메뉴만 추가',
  '설정 반영\n이거 운영에도 들어간 거야?',
  '왜 이렇게 됐어? 확인 바람',
  '로그 빼고 다 보여줄래?',
  '어제 배포하고 나서 왜 느려졌는지 알려줄래?',
  '이거 왜 느려? 수정해서 그런 건지 알려줘',
  '그래. 근데 설정 메뉴 옛것은 왜 남겨둔거야?',
  '응. 근데 롤백 가능해?',
  '이거 왜 느려? 어제 배포하고 쌓인 로그 좀 보여줘',
  '이거 왜 이래? 배포하고 느려졌는지 알려줘',
  '「이거 고쳐 주세요(급해요, 바로 고쳐줘)」라고 왔는데 이게 무슨 뜻이야?',
  // 붙여 넣은 영문 화면 글은 설명으로 세지 않음
  'This session belongs to another account\n\n  Started as    another account\n  Logged in as  someone\n\n  ❯ Exit Claude Code\n    Change login\n\n이거 근데 뭐야?',
];

// 붙이지 않을 말: 시키는 말이 있거나, 우리가 하자는 제안 · 진행 물음 · 설명 · 다짐 물음
const KEEP = [
  '일 하나 해 줘',
  '이거 고쳐줘',
  '이거 너가 하면 되는데 왜 나한테 하래?',
  '완료했어. 근데 이거 너가 하면 되는데 왜 나한테 부탁하는거야?',
  '다 눌렀어. 근데 이런거 원래 안떴는데 갑자기 왜 떠? 앞으로 그냥 이런거 너가 직접 동의해',
  '지금 10%지? 30분이면 회사갈것같아 계속해',
  '재기만 함. 이런 재기 이런 용어가 좀 별로야 날것의 용어? 무슨 말이니지 알겠어?',
  '근데지금 너무 자가피드백루프 슬랙지휘봇만어필된거아닌가 어찌보면 그게핵심이아닌데',
  '*주문 관리 시스템 도 설명이*\n\n*다시 짓고 있다? 너무 심한 레거시여서 다시 짓고 >> 빌드하고 있고 새 환경으로 전환도 시도중 머 이렇게*',
  '왜바로안넘겨? 이거 고쳐야될듯',
  '아니 고객 앱 사진이 주문 접수 확인인가 그거 말하는거지? 그건 내가 오너가 아니야 절대 건드리면 안돼',
  '운영 머지 하기 전에 api 스웨거? 정리해줄 수 있어? 명세 보고 결정하게',
  '근데 피드백루프랑 슬랙지휘자 맥전용이야? 모든건 윈도우에서도 다가능해야하는데',
  '그래. 해.근데 맥 재시작은 어쩔 수 없이 가끔 해야 하는거야?',
  '16시 너무 느려. 왜 16시야',
  '말이 너무 길어. 결론과 대안제시만 간단히. 그리고 이거 너의 뇌피셜인거야? 아니면 무슨기준인거야?',
  '다른 팀 코드 관련된것도 봣어? 이거는 따로 문서로 정리해줘',
  '슬랙은? 다 이어줘',
  '보류는 이쪽이 아니야 넣을만한 도구 더없어? 문서봇은 운영중으로하면돼',
  '근데 다른 사람이 들어가면 나처럼 샘플 메세지 그런거 안보이나? 다 동일하게 보이면 좋겠는데',
  '이것도 이해안가는데 빼면 안되나?',
  '좀 짧게 못해?',
  '테두리 좀 두껍게 가능한가?',
  '예시 앱은 원격 구성이 아니긴한데 한번 해볼래?',
  '그냥 모든거 다필수로해버릴까',
  '이거 밤새 한번 더할까?',
  '통합링크 수정 아직이야?',
  '다 됐어?',
  // 작업 끝 검토: 정보 부탁 앞에 이어 붙인 일, 「그래서」 앞 사용자 말, 「~라는데」 앞 사용자 말, 일 이름씨 맺음 · 맞장구, 괄호 안 시킴
  '이거 왜 남아있어? 옛것 지우고 알려줘',
  '왜 안 올라갔어? 베타에 올리고 확인해줘',
  '이거 왜 깨져? 수정해서 보여줘',
  '왜 이래? 고쳐서 확인해봐',
  '이거 왜 느려? 배포하고 나서 알려줘',
  '옛 메뉴는 이번에 다 지워 줘. 쓸데없이 많아. 그래서 왜 남겨둔 거야?',
  '이거 지워 줘. 팀장이 그러라는데 맞아?',
  '옛날 메뉴들 이번에 전부 다 지워 줘. 팀장님이 그러라는데 맞아?',
  '옛 메뉴는 이번에 다 지워 주세요. 쓸데없이 많아요. 그래서 왜 남겨둔 거예요?',
  '이거 남겨둔거야? 삭제',
  '배포 진행',
  '맞으면 수정',
  '수정 바람',
  '그래 진행. 근데 롤백 가능해?',
  '왜 이렇게 됐어? (고쳐줘)',
  // 진행 물음 · 제안 뒤 짧은 조각 물음은 앞 말을 이음
  '그럼 다 된거고 점검하면 되는거야? 베타에서?',
  '그리고 다 내용 모이면 그때 올릴까? 현황판에?',
  // 설명 뒤 다짐 물음
  '큰 묶음이면 5만원인거고 작은 묶음보다 5천원 더 붙는거야. 이해되지?',
  // 물음 하나에 설명 · 명세 줄이 셋 넘게
  '주 지표는 해당배너 버튼클릭\n보조 지표는 제출완료랑\n 문의하기(실제 전송수)\n다른 지표도 있어? 있으면\n\n처리완료기준 합계와 정산완료 합계',
  '실제 담당팀에서 저 규칙 요약이랑 상세 규칙서를 보고 각 문서별로 어디로 접수넣을지 알수 있는거야.',
  '그리고 내가 잘못 말했는데\n\n추가옵션이랑 보안옵션 있ㅇ잖아.\n\n기본형 / 일반형\n고급형\n옵션3\n음성 비서\n안심 옵션\n\n얘네들 큰 묶음에서 얘네가 붙으면 그냥 1 1 1 5 5 인거고\n\n화면 없이 작은 상품이랑 옵션만 붙은 묶음이면 추가할인이 더 붙는거고 그런식이네\n\n예를 들면\n\n옵션3은 a사 에서 큰 묶음인데 옵션 3 붙으면 추가할인이 1만원인거고\n\n작은 상품 + 화면 없이 옵션만 붙은 묶음이면 3만5천원, 그리고 중간 상품 + 옵션 묶음이면 4만5천원 큰 상품 묶음이면 5만원 (내가 큰 상품 기준은 엑셀스프레드 시트 숫자 바꿔놓았어. 중간 상품 보다 5천원 더 붙게) 이해되지?',
];

test('잡을 말: 사용자 글 꼴로 고른 묻기만 한 글 모두 걸림(묻기만 한 글 · 묻는 꼴 제안)', () => {
  const miss = CATCH.filter((t) => !askOnly(t)).map((t) => `${t.slice(0, 60)} ${JSON.stringify(askTags(t))}`);
  assert.deepEqual(miss, []);
});

test('붙이지 않을 말: 시키는 말 · 물음 꼴 시킴 · 우리가 하자는 제안 · 진행 물음 · 마침표로 맺은 설명 · 명세 뒤 다짐 물음', () => {
  const hit = KEEP.filter((t) => askOnly(t)).map((t) => `${t.slice(0, 60)} ${JSON.stringify(askTags(t))}`);
  assert.deepEqual(hit, []);
});

test('코드 · > 인용 줄 · 「」 안 · 괄호 안의 물음은 안 봄, 빈 글 · 너무 긴 글은 안 붙임', () => {
  assert.equal(askOnly('```\nls -la?\n```\n이거 돌렸어'), false);
  assert.equal(askOnly('`정말 지울까?` 라고 떴어'), false);
  assert.equal(askOnly('> 왜 안 돼?\n위는 남이 쓴 글'), false);
  assert.equal(askOnly('「왜 이렇게 했어?」라고 물으면 이렇게 답하면 돼'), false);
  assert.equal(askOnly('이건 그대로 둬(왜 그래?)'), false);
  assert.equal(askOnly('https://example.com?a=1 링크 남겨둠'), false, '주소 속 ? 는 물음이 아님');
  assert.equal(askOnly('example.works/a?b=1 이건 남겨둔 링크야.'), false, 'http 없는 주소 꼴도');
  assert.equal(askOnly(''), false);
  assert.equal(askOnly(undefined), false);
  assert.equal(askOnly('왜 그래?'), true);
  assert.equal(askOnly(`왜 그래? ${'가'.repeat(ASK_MAX)}`), false, '1,000자 넘는 글은 명세 · 설명으로 봄');
  // 띄어쓰기 없는 긴 글도 바로 끝남(정규식이 글 길이에 비해 오래 걸리지 않게)
  const t0 = Date.now();
  askOnly(`${'가'.repeat(ASK_MAX - 1)}고`);
  assert.ok(Date.now() - t0 < 200);
});

const it = (raw, o = {}) => ({ kind: 'goal', thread: '1700000000.000100', file: join(P.thread('1700000000.000100'), 'in-001.md'), raw, ...o });
const Q = '근데 설정 펼치면 나오는 것들은 옛것 그냥 남겨둔거야?';

test('봇 줄: 묻기만 한 글이면 첫 줄 끝에 안내 한 줄(원문 스위치 꺼짐 · 켜짐), 원문은 그 아래 그대로', () => {
  const off = W.lineFor([it(Q)]);
  assert.ok(off.endsWith(` ${ASK_HINT}`) && !off.includes('\n'), off);
  assert.ok(off.includes(`이 파일에: ${it(Q).file} `), '파일 경로는 그대로');
  const on = W.lineFor([it(Q)], { verbatim: true });
  assert.ok(on.split('\n')[0].endsWith(` ${ASK_HINT}`), on);
  assert.ok(on.endsWith(`\n원문:\n${Q}`), '사용자 글 뒤에는 아무것도 안 붙임');
  // 시키는 글 · 덧붙인 글
  assert.ok(!W.lineFor([it('이거 고쳐줘')]).includes(ASK_HINT));
  assert.ok(!W.lineFor([it('이거 고쳐줘')], { verbatim: true }).includes(ASK_HINT));
  assert.ok(W.lineFor([it(Q, { kind: 'reply' })]).endsWith(` ${ASK_HINT}`));
  // 원문이 너무 길어 파일에만 둘 때도(묻는 글이 짧고 다른 글이 길면) 첫 줄 끝
  const long = W.lineFor([it(Q), it('가'.repeat(12001))], { verbatim: true });
  assert.ok(long.endsWith(` 1번째 글: ${ASK_HINT}`) && !long.includes('\n'), long.slice(-120));
});

test('봇 줄: 여러 글이면 몇 번째 글인지, 남이 쓴 글(받아 둔 결과) · 승인 줄 · 원문 없는 글은 안 봄', () => {
  const three = [it(Q), it('이거 고쳐줘', { thread: '1700000000.000200', file: join(P.thread('1700000000.000200'), 'in-001.md') }), it('왜대답이 없어', { kind: 'reply', thread: '1700000000.000300', file: join(P.thread('1700000000.000300'), 'in-002.md') })];
  const on = W.lineFor(three, { verbatim: true });
  assert.ok(on.split('\n')[0].endsWith(` 원문 1 · 3: ${ASK_HINT}`), on.split('\n')[0]);
  assert.ok(on.endsWith('\n왜대답이 없어'));
  assert.ok(W.lineFor(three).endsWith(` 1 · 3번째 글: ${ASK_HINT}`));
  // 원문 없는 글(단추로 넘긴 물음)이 끼면 원문 차례(「원문 N」)로 셈, 줄에 원문이 없으면 파일 차례
  const mixed = [it(undefined), it(Q, { thread: '1700000000.000200', file: join(P.thread('1700000000.000200'), 'in-001.md') }), it('이거 지워 줘', { thread: '1700000000.000300', file: join(P.thread('1700000000.000300'), 'in-001.md') })];
  const mon = W.lineFor(mixed, { verbatim: true });
  assert.ok(mon.split('\n')[0].endsWith(` 원문 1: ${ASK_HINT}`), mon.split('\n')[0]);
  assert.ok(mon.includes(`원문 1(스레드 1700000000.000200 새 일, 파일 ${mixed[1].file}):\n${Q}`));
  assert.ok(W.lineFor(mixed).endsWith(` 2번째 글: ${ASK_HINT}`));
  const held = W.lineFor([{ kind: 'held', thread: '1700000000.000100', rid: 'abcdef0123', sort: 'result', tabTitle: '일하는 세션', raw: Q }], { verbatim: true });
  assert.ok(!held.includes(ASK_HINT));
  assert.ok(!W.lineFor([it(undefined)]).includes(ASK_HINT));
  assert.ok(!W.lineFor([it('')], { verbatim: true }).includes(ASK_HINT));
});

test('봇 줄: 물어본 탭으로 가는 답글(사용자 답)도 묻기만 했으면 끝에 안내', () => {
  // 물어본 탭(일하는 세션일 수도)은 직접 할 수 있어 「하거나 맡기지 말고」
  const ans = W.lineFor([it('왜 지금 배포해?', { kind: 'reply', file: join(P.thread('1700000000.000100'), 'in-002.md'), answer: { qid: '', first: '운영에 올릴까요', button: '' }, target: { handle: WORKER.handle } })]);
  assert.ok(ans.endsWith(` ${ASK_HINT_TAB}`), ans);
  assert.ok(ASK_HINT_TAB.includes('하거나 맡기지 말고'));
  // 「할까요」에 단 답이 맞장구로 시작하면 승낙이라 안내 없음(새 글로 온 「응. 근데 …?」는 「알겠다」라 안내)
  const yes = W.lineFor([it('응. 근데 롤백 가능해?', { kind: 'reply', file: join(P.thread('1700000000.000100'), 'in-002.md'), answer: { qid: '', first: '운영에 올릴까요', button: '' }, target: { handle: WORKER.handle } })]);
  assert.ok(!yes.includes(ASK_HINT_TAB), yes);
  assert.ok(W.lineFor([it('응. 근데 롤백 가능해?', { kind: 'reply' })]).endsWith(` ${ASK_HINT}`));
  assert.equal(askOnly('응. 근데 롤백 가능해?', { answer: true }), false);
  const btn = W.lineFor([it('', { kind: 'reply', file: join(P.thread('1700000000.000100'), 'in-002.md'), answer: { qid: '', first: '운영에 올릴까요', button: '예' }, target: { handle: WORKER.handle } })]);
  assert.ok(!btn.includes(ASK_HINT));
});

test('슬랙에서 받은 글: 묻기만 한 글은 지휘자 탭 줄 끝에 안내, 시키는 글은 없음', async () => {
  const a = msg({ text: Q });
  await W.onMessage(a);
  await W.deliverOnce();
  const b = msg({ text: '옛것은 지워 줘' });
  await W.onMessage(b);
  await W.deliverOnce();
  const lines = sent().map((x) => x.text);
  const la = lines.find((l) => l.includes(a.ts));
  const lb = lines.find((l) => l.includes(b.ts));
  assert.ok(la && la.endsWith(` ${ASK_HINT}`), la);
  assert.ok(lb && !lb.includes(ASK_HINT), lb);
});

test('다시 세는 도구(tools/ask-count.mjs): 이어 붙인 받은 글 파일에서 사용자가 쓴 글을 뽑아 때 뒤 것만 셈', async () => {
  const { msgsOf, countOf } = await import('../tools/ask-count.mjs');
  const one = (n, at, body) => `==> /x/state/threads/1700000000.000100/in-00${n}.md <==\n# 슬랙에서 온 덧붙인 말\n\n- 받은 때: ${at}\n\n## 사용자가 쓴 글 (원문 그대로)\n\n\`\`\`text\n${body}\n\`\`\`\n\n`;
  const all = one(1, '2026/01/15 10:00:00', '왜 안 돼?') + one(2, '2026/01/16 09:00:00', Q) + one(3, '2026/01/16 10:00:00', '이거 고쳐줘')
    + one(4, '2026/01/16 11:00:00', '왜 안 돼? 고쳐줘') + one(6, '2026/1/9 9:00:00', '왜 안 돼?') + '==> /x/state/threads/1700000000.000100/in-005.md <==\n# 첨부만\n\n- 받은 때: 2026/01/16 12:00:00\n\n';
  const ms = msgsOf(all);
  // 「2026/1/9 9:00:00」(0 안 채움)은 01-15 보다 앞으로 셈
  assert.equal(ms.length, 6);
  assert.equal(ms[0].at, '2026/01/09 09:00:00');
  assert.equal(ms.at(-1).text, null);
  const c = countOf(ms, '2026/01/15 23:41:40');
  assert.deepEqual([c.all, c.hit.length, c.qNo.length, c.none], [3, 1, 1, 1]);
  assert.equal(c.hit[0].text, Q);
});
