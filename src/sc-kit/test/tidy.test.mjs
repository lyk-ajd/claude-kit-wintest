// 읽기 좋게(공백만): .
//   바꾼 앞뒤의 공백 뺀 글자가 한 글자도 다르지 않아야 함 · 몇 번을 돌려도 같은 글 · 코드 · 링크 · 꾸밈 · 숫자 안은 안 나눔.
//   예 · 아니오 단추가 붙는 꼴(묻는 문장 하나), 사용자 몫 꼴(첫 줄 제목)도 여기서.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import './helpers.mjs';
const { tidy, tidyArgs, sentencesOf, longSentences, LONG_SENTENCE } = await import('../bot/lib/tidy.mjs');
const V = await import('../bot/lib/voice.mjs');
const strip = (s) => s.replace(/\s+/gu, '');

test('문장마다 줄을 나누고 덩어리 사이에 빈 줄: 다섯 줄을 몰아 쓴 글 꼴', () => {
  const src = '키트 12판을 냈어요. 시험 80개가 모두 통과했어요. 설치는 내일 해요.\n- 바꾼 것: 승인 단추. 읽기 좋게 끊음.\n- 남은 것: 없음\n이 스레드에 답글을 주세요.';
  const out = tidy(src);
  assert.equal(out, [
    '키트 12판을 냈어요.',
    '시험 80개가 모두 통과했어요.',
    '설치는 내일 해요.',
    '',
    '- 바꾼 것: 승인 단추.',
    '  읽기 좋게 끊음.',
    '- 남은 것: 없음',
    '',
    '이 스레드에 답글을 주세요.',
  ].join('\n'));
  assert.equal(strip(out), strip(src));
  assert.equal(tidy(out), out, '두 번 돌려도 같음');
});

test('안 나누는 자리: 코드 블록 · 백틱 · 링크 · 굵게 · 기울임 · 괄호 · 낫표 · 숫자 · 영문 점, 표 · 인용 · 제목 줄', () => {
  const keep = [
    '```\n고쳤어요. 끝났어요.\n```',
    '`a. 나. b`를 썼어요.',
    '결과예요. <https://x.test/a|보기>',
    '*굵게 썼어요. 이어서 써요.*',
    '_기울여 썼어요. 이어서 써요._',
    '(괄호 안이에요. 이어서요.) 밖이에요.',
    '「낫표 안이에요. 이어서요.」',
    '버전 1.5 와 e.g. 꼴은 그대로예요.',
    '| 칸이에요. | 둘째예요. |',
    '> 인용이에요. 둘째예요.',
    '## 제목이에요. 둘째예요.',
    '시험 80/80 통과.다음은 내일.',
  ];
  for (const s of keep) assert.equal(tidy(s), s, s);
  assert.deepEqual(sentencesOf('*굵은 말이에요. 둘째예요.*', { strict: true }).length, 2, '꼴 검사(strict)는 꾸밈 안도 셈');
});

test('이름표 줄 뒤 목록은 붙여 두고, 목록 끝 「외 N개」도 목록에 붙임, 봇 고정 글 꼴은 그대로', () => {
  assert.equal(tidy('*확인한 것*\n- 시험 통과\n- 설치 됨'), '*확인한 것*\n- 시험 통과\n- 설치 됨');
  assert.equal(tidy('바꾼 곳:\n- a\n- b\n외 3개'), '바꾼 곳:\n- a\n- b\n외 3개');
  const fixed = '키트 12판을 냈어요.\n시험이 모두 통과했어요.\n설치 카드는 따로 올려요.\n남은 일은 없어요.\n\n근거: 시험 80/80\n\n답글을 달면 지휘자에게 전해져요 · 16:07';
  assert.equal(tidy(fixed), fixed);
});

test('불변 · 멱등 흔들기: 마구 만든 글 300개에서 공백 뺀 글자가 늘 같고, 두 번 돌려도 같음', () => {
  const bits = ['했어요.', '끝났어요!', '할까요?', ' ', '\n', '- ', '1. ', '`코드. 안`', '*굵게.*', '(괄호. 안)', '<https://a.test|링크>', '```', '| 표 |', '> 인용', '## 제목', '외 2개', '1.5', '가나다', 'abc.', '  ', '\n\n', '「낫표. 안」'];
  let seed = 7;
  const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
  for (let i = 0; i < 3000; i++) {
    let s = '';
    const n = 3 + Math.floor(rnd() * 25);
    for (let k = 0; k < n; k++) s += bits[Math.floor(rnd() * bits.length)];
    const out = tidy(s);
    assert.equal(strip(out), strip(s), JSON.stringify(s));
    assert.equal(tidy(out), out, `멱등 ${JSON.stringify(s)}`);
  }
});

test('tidyArgs: 글 · markdown · 섹션 · 작은 글만 정리, 단추 · 머리 글은 그대로, 길이 한도를 넘게 되면 원래 글', () => {
  const a = tidyArgs({
    text: '했어요. 끝났어요.',
    blocks: [
      { type: 'markdown', text: '했어요. 끝났어요.' },
      { type: 'section', text: { type: 'mrkdwn', text: '했어요. 끝났어요.' } },
      { type: 'context', elements: [{ type: 'mrkdwn', text: '했어요. 끝났어요.' }, { type: 'plain_text', text: '했어요. 끝났어요.' }] },
      { type: 'header', text: { type: 'plain_text', text: '했어요. 끝났어요.' } },
      { type: 'actions', elements: [{ type: 'button', text: { type: 'plain_text', text: '예. 아니오.' }, value: 'x' }] },
    ],
  });
  const two = '했어요.\n끝났어요.';
  assert.equal(a.text, two);
  assert.equal(a.blocks[0].text, two);
  assert.equal(a.blocks[1].text.text, two);
  assert.equal(a.blocks[2].elements[0].text, two);
  assert.equal(a.blocks[2].elements[1].text, '했어요. 끝났어요.');
  assert.equal(a.blocks[3].text.text, '했어요. 끝났어요.');
  assert.equal(a.blocks[4].elements[0].text.text, '예. 아니오.');
  const big = '가.'.repeat(0) + '했어요. '.repeat(749) + '끝.';
  const b = tidyArgs({ blocks: [{ type: 'section', text: { type: 'mrkdwn', text: big } }] });
  assert.ok(b.blocks[0].text.text.length <= Math.max(3000, big.length));
});

test('긴 문장 검사: 160자 넘는 한 문장만 걸림(코드 · 표 · 인용 · 제목 · 주소 · 백틱은 안 셈)', () => {
  const long = `${'가나다라마 '.repeat(30)}했어요.`;
  assert.ok([...long].length > LONG_SENTENCE);
  assert.equal(longSentences(long).length, 1);
  assert.match(longSentences(long)[0], /…\(\d+자\)$/);
  assert.deepEqual(longSentences(`짧아요. ${'가나다 '.repeat(10)}끝이에요.`), []);
  assert.deepEqual(longSentences(`\`\`\`\n${long}\n\`\`\``), []);
  assert.deepEqual(longSentences(`| ${long} |`), []);
  assert.deepEqual(longSentences(`> ${long}`), []);
  assert.deepEqual(longSentences(`## ${long}`), []);
  assert.deepEqual(longSentences(`문서예요 https://x.test/${'a'.repeat(300)} 보세요.`), []);
  assert.deepEqual(longSentences(`- ${long}`).length, 1, '불릿 안도 셈');
});

test('예 · 아니오 단추: 본문에 묻는 문장이 하나이고 예 · 아니오로 답할 꼴일 때만(고르는 물음 · 여럿 묶음 · 무엇 · 언제는 없음)', () => {
  const yes = [
    '테스트 키로 먼저 붙일까요?',
    '**안내 문자 베타를 다음 주에 다시 열까요?**\n- 추천: 다시 엶',
    '어제 시험이 모두 통과했어요.\n키트 12판을 main 에 올려도 괜찮아요?',
    '배경을 먼저 말씀드려요.\n- 지금은 베타가 멈춤\n- 고객 문의 0건\n\n다음 주에 다시 열어도 돼요?',
  ];
  const no = [
    '테스트 키로 할까요, 운영 키로 할까요?',
    '파랑과 빨강 중에서 어느 색으로 할까요?',
    '언제 올릴까요?',
    '무엇부터 할까요?',
    '먼저 붙일까요?\n그리고 배포도 할까요?',
    '테스트 키로 할까요 아니면 다음 주에 할까요?',
    '정리했어요.',
    '자세한 건 아래예요.\n\n## 자세한 내용\n이걸 올릴까요?',
  ];
  for (const t of yes) assert.equal(V.yesNoOf(t), true, t);
  for (const t of no) assert.equal(V.yesNoOf(t), false, t);
});

test('사용자 몫 꼴: 첫 줄이 정할 것 자체(굵은 제목 · ~할지 · ~까요?)면 그 줄도 봄, 실무 결정은 아님', () => {
  for (const t of ['push 승인', '**키트 main 에 올리기**\n- 시험 통과', '**키트 12판 main 에 올릴지**\n- 추천: 올림', '**안내 문자 베타를 다음 주에 다시 열까요?**\n- 추천: 다시 엶', '**운영 서버 설정을 바꿀지**\n- 추천: 바꿈']) {
    assert.ok(V.userShareOf(t), t);
  }
  for (const t of ['**버튼 색을 파랑으로 할지**\n- 추천: 파랑', '**문서 순서를 바꿀지**\n- 추천: 표 먼저', '어제 배포한 판을 봤어요.\n**문서 순서를 바꿀지**']) {
    assert.equal(V.userShareOf(t), '', t);
  }
});

test('둘째 검토 사례: 한 줄에서 닫힌 코드 · 구분선 · 날짜 번호 · 취소선 · 겹 꾸밈 · 두 글자 번호 · &gt; 인용', () => {
  // 한 줄에서 닫힌 ``` 뒤의 진짜 코드 칸은 그대로(코드 안을 나누거나 빈 줄을 끼우지 않음), 바깥 글은 나눔
  const code = '돌릴 명령이에요.\n```npm test```\n설명이에요. 둘째예요.\n```\necho 시작해요. 끝나요.\n```';
  const out = tidy(code);
  assert.match(out, /```\necho 시작해요\. 끝나요\.\n```$/);
  assert.match(out, /설명이에요\.\n둘째예요\./);
  for (const s of ['끝났어요. ---', '했어요. 2025. 11. 29. 에 올렸어요.', '~취소했어요. 다시 해요.~', '__굵게 썼어요. 이어서 써요.__', '***굵게 기울여 썼어요. 이어서 써요.***', '&gt; 사용자가 쓴 말이에요. 둘째 문장이에요.', '했어요. &gt; 인용 꼴이에요.']) {
    assert.equal(tidy(s), s, s);
  }
  assert.equal(tidy('10~20개를 봤어요. 끝났어요.'), '10~20개를 봤어요.\n끝났어요.', '숫자 범위 물결은 꾸밈이 아님');
  assert.equal(tidy('「D:\\a\\_temp\\x」 탭을 봤어요. 끝났어요. 「/a/_b」 도요. 네네.'), '「D:\\a\\_temp\\x」 탭을 봤어요.\n끝났어요.\n「/a/_b」 도요.\n네네.', '폴더 이름 앞 밑줄은 꾸밈이 아님');
  assert.equal(tidy('가. 첫째예요. 나. 둘째예요.'), '가. 첫째예요.\n나. 둘째예요.');
});

test('긴 문장 검사는 이미 끊은 문장을 한 문장으로 세지 않음(굵게 · 괄호 · 짝 없는 * _ < · 영문 · 숫자 끝)', () => {
  const s40 = '가나다라마바사아자차카타파하가나다라마바사아자차카타파하가나다라마바사아자했어요.';
  assert.deepEqual(longSentences(`**${Array(8).fill(s40).join(' ')}**`), []);
  assert.deepEqual(longSentences(`(${Array(8).fill(s40).join(' ')})`), []);
  assert.deepEqual(longSentences(`3 * 4 를 봤어요. ${Array(6).fill(s40).join(' ')}`), []);
  assert.deepEqual(longSentences(`a < b 예요. ${Array(6).fill(s40).join(' ')}`), []);
  assert.deepEqual(longSentences(Array(8).fill('The tests passed on the first run today.').join(' ')), []);
  assert.deepEqual(longSentences(Array(8).fill('시험 80/80 통과는 100%.').join(' ')), []);
  assert.equal(longSentences(`${'가나다라마 '.repeat(30)}했어요.`).length, 1, '진짜 긴 문장은 걸림');
});

test('한도 막이: 3000자 안 섹션 글이 정리로 3000자를 넘게 되면 원래 글 그대로', () => {
  const line = '- 했어요. 끝났어요.';
  const src = Array(Math.floor(2990 / (line.length + 1))).fill(line).join('\n');
  assert.ok(src.length <= 3000 && tidy(src).length > 3000, `${src.length} → ${tidy(src).length}`);
  const a = tidyArgs({ blocks: [{ type: 'section', text: { type: 'mrkdwn', text: src } }] });
  assert.equal(a.blocks[0].text.text, src);
});

test('흔들기(늘린 조각): ~ · __ · *** · --- · 2025. · 가. · &gt; 를 섞어도 공백 뺀 글자가 같고 두 번 돌려도 같음', () => {
  const bits = ['했어요.', '끝났어요!', ' ', '\n', '- ', '~', '~취소. 안~', '__', '***', '---', '2025. ', '가. ', '&gt; ', '10~20', '```', '```npm test```', '`x`', '「a. b」', '\n\n', '네.'];
  let seed = 11;
  const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
  for (let i = 0; i < 5000; i++) {
    let s = '';
    const n = 3 + Math.floor(rnd() * 25);
    for (let k = 0; k < n; k++) s += bits[Math.floor(rnd() * bits.length)];
    const out = tidy(s);
    assert.equal(strip(out), strip(s), JSON.stringify(s));
    assert.equal(tidy(out), out, `멱등 ${JSON.stringify(s)}`);
  }
});
