// 사용자가 읽는 슬랙 글의 말투 · 꼴.
//   세션이 정해진 칸을 채우고(틀) sc 가 올리기 전에 검사한다. 봇이 모델로 글을 고쳐 쓰지 않는다:
//   쉬운 말로 다시 쓰게 하면 뜻이 바뀌는 일이 잦고(DESIGN 13-1 근거), 허용 창 카드는 빨라야 하고, 글마다 토큰이 든다.
//   검사는 틀린 줄과 고칠 꼴을 알려 주고 막는다. 세션이 고쳐 다시 낸다.

// 「## 자세한 내용」 아래는 지휘자가 보는 기록(경로 · 번호 · 명령 · 표 그대로). 검사하지 않고 슬랙에는 싣지 않는다
export const DETAIL_HEAD = /^\s*#{1,3}\s*자세한\s*내용\s*$/;
export function splitDetail(text) {
  const lines = String(text || '').replace(/\r\n/g, '\n').split('\n');
  let inCode = false;
  for (const [i, l] of lines.entries()) {
    if (/^\s*```/.test(l) && !/^\s*```.*```\s*$/.test(l)) inCode = !inCode; // 한 줄 코드 칸은 안 뒤집음(둘째 검토)
    else if (!inCode && DETAIL_HEAD.test(l)) return { main: lines.slice(0, i).join('\n').trim(), detail: lines.slice(i + 1).join('\n').trim(), has: true };
  }
  return { main: lines.join('\n').trim(), detail: '', has: false };
}

// 줄 끝에서 꾸밈 · 괄호 덧말 · 문장부호를 떼고 본문 끝만 남김(「…해요(17:30).」 → 「…해요」)
export function tailOf(s) {
  let t = String(s || '').trim();
  for (let i = 0; i < 4; i++) {
    const before = t;
    t = t.replace(/\s*\([^()]*\)$/u, '').replace(/\s*（[^（）]*）$/u, '').replace(/[\s.!?~…·,:;」』"'\]*_]+$/u, '');
    if (t === before) break;
  }
  return t;
}

const HANGUL = /[가-힣]$/u;
// 개조식 · 명사형 끝(…함 · …됨 · …음 · …임). 같은 글자로 끝나는 흔한 이름씨는 뺌
const NOM_END = new Set([...'함됨음임짐줌둠씀뺌봄옴냄힘침킴뀜림김춤']);
const NOUN_OK = new Set(['알림', '그림', '처음', '다음', '마음', '아침', '지침', '모임', '얼음', '소음', '걸음', '다짐', '이음', '요즘', '무게감', '가름']);
const NOUN_END = /(?:완료|필요|가능|불가|예정|요망|권장|금지)$/u;
// 「…지우기 · …누르기」(명사형 -기)도 개조식. 같은 글자로 끝나는 흔한 이름씨는 뺌
const GI_OK = new Set(['여기', '거기', '저기', '얘기', '이야기', '시기', '크기', '일기', '공기', '기기', '전기', '무기', '경기', '분위기', '용기', '인기', '장기', '단기', '초기', '후기', '동기', '주기', '얼룩무늬기']);
// 말 끝이 해요체 · 합니다체가 아닌 줄이면 그 까닭, 맞으면 ''
export function endingProblem(line) {
  // 「설정」 → 「알림」, 3. 「공유하기」처럼 단추 · 칸 이름으로 끝나는 줄은 그 이름의 꼴이라 보지 않음(검토)
  if (/[」』"'”’]$/u.test(String(line || '').trim().replace(/[\s.!?~…]+$/u, ''))) return '';
  // 「할 것: 없음」 · 「남은 위험: 없음」 같은 칸 값(봇과 지휘자가 읽는 줄)은 그대로 둠
  if (/^(?:[-*•+]\s*|\d{1,3}[.)]\s*)?[*_]{0,2}할\s*것[*_]{0,2}\s*[:：]/u.test(String(line || '').trim()) || /[:：]\s*없음$/u.test(tailOf(line))) return '';
  const t = tailOf(line);
  if (!HANGUL.test(t)) return '';
  const last = t.split(/\s+/).pop().replace(/^[「『"'“‘(\[<*_]+/u, '');
  if (/다$/u.test(t) && !/니다$/u.test(t)) return '「~다」(평서체)';
  if (NOM_END.has(t.at(-1)) && !NOUN_OK.has(last)) return '「~함 · ~음 · ~됨」(개조식)';
  if (NOUN_END.test(t)) return '「~완료 · ~필요 · ~가능」(개조식)';
  if (/[가-힣]기$/u.test(last) && !GI_OK.has(last)) return '「~하기」(개조식)';
  return '';
}

// 개발 말 · 내부 번호: 본문에 두지 않고 「## 자세한 내용」 아래로(사용자는 비개발자, messages.md 「우리 내부 번호 · 이름」)
const NAME_OK = /^(?:GitHub|YouTube|PowerPoint|JavaScript|TypeScript|LinkedIn|WordPress|PayPal|MacBook|DevTools|iPhone|iPad|eBay|FaceTime|AirDrop|TestFlight|PlayStation|SharePoint|OneDrive|HubSpot|ClickUp|TikTok|WhatsApp|KakaoTalk|NAVER|McDonald)$/;
const JARGON = [
  [/`[^`\n]+`/u, '코드 글자(`…`)', '단추 · 칸 이름은 「 」로, 명령 · 파일 이름은 「## 자세한 내용」 아래로'],
  [/알림판\s*\d+\s*번/u, '알림판 번호', '번호 대신 무슨 일인지로'],
  [/(?<![\w-])(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}(?![\w-])/u, '커밋 · 해시 번호', '「## 자세한 내용」 아래로'],
  [/(?:^|[\s(「『'"])(?:~\/|\.{1,2}\/|\/(?:Users|private|tmp|opt|etc|var|usr|Library|Applications)\/)\S*/u, '파일 경로', '「## 자세한 내용」 아래로'],
  [/(?<![\w/.-])(?:[\w.-]+\/)*[\w-]+\.(?:mjs|cjs|js|ts|tsx|jsx|json|jsonl|md|sh|zsh|py|plist|ya?ml|env|log|toml|lock)(?![\w.-])/iu, '파일 이름', '무슨 파일인지 쉬운 말로, 이름은 「## 자세한 내용」 아래로'],
  [/[{[]\s*"[^"\n]{1,40}"\s*:/u, '설정 글자(JSON)', '무엇이 바뀌는지 문장으로, 글자는 「## 자세한 내용」 아래로'],
  [/(?<![\w-])--[a-z][\w-]+/u, '명령 옵션(--…)', '「## 자세한 내용」 아래로'],
  [/(?<![A-Za-z])[a-z]+_[a-z0-9_]+(?![A-Za-z])/u, '프로그램 안 이름(밑줄 이름)', '쉬운 말로'],
  // 슬랙은 사용자와 지휘자의 1:1 대화: 장부 말 · 번호 꼴 · 명령줄 · 세션 이름도 막음
  [/확인\s*안\s*함|사용자\s*몫|추천\s*·|원문\s*[:：]/u, '장부 말', '사용자에게 하는 말로(예: 「직접 하실 일」, 「이렇게 하면 좋겠어요」)'],
  [/[\u2460-\u2473\u2776-\u277f\u24f5-\u24fe\u3251-\u325f\u32b1-\u32bf]/u, '동그라미 번호', '「1.」 목록이나 문장으로'],
  [/(?<![\d/.:])\d+\s*\/\s*\d+(?![\d/])/u, '숫자 꼴(39/39)', '「39개 중 39개 통과」처럼 문장으로'],
  [/(?:^|\s)(?:&&|\|\|)(?:\s|$)|^\s*(?:\$\s+)?(?:git|npm|npx|node|zsh|bash|cd|gh|python3?|pip3?|curl|brew|sc|launchctl|vercel|supabase)\s+[\w./~'"-]+/u, '명령줄', '무엇을 하는지 문장으로, 명령은 「## 자세한 내용」 아래로'],
  [/(?<![\w가-힣])[\w가-힣]+(?: [\w가-힣]+)? - (?:main|master|pc-worker)(?![\w-])/u, '세션 이름', '세션 이름 대신 무슨 일인지로'],
];
const CODE_NAME = /(?<![A-Za-z])(?:[a-z]+(?:[A-Z][a-z0-9]+)+|(?:[A-Z][a-z0-9]+){2,})(?![A-Za-z])/gu;
const reEsc = (x) => String(x).replace(/[.*+?^${}()|[\]\\/]/g, '\\$&');
const word = (w) => new RegExp(`(?<![A-Za-z0-9_.-])${reEsc(w)}(?![A-Za-z0-9_.-])`, 'giu');
// 링크는 써도 됨: 주소 속 해시 · 경로 꼴이 걸리지 않게 검사 전에 「링크」로 바꿈
const LINK_RE = /<https?:\/\/[^>\s]+>|\[([^\]\n]*)\]\(https?:\/\/[^)\s]+\)|https?:\/\/[^\s)>」』"']+/gu;
export const unlink = (s) => String(s || '').replace(LINK_RE, (m, t) => (t !== undefined ? t || '링크' : '링크'));
export function jargonOf(line, allow = [], names = []) {
  line = unlink(line);
  for (const a of [...allow].sort((x, y) => y.length - x.length)) line = line.replace(word(a), '대상');
  const out = [];
  for (const [re, what, fix] of JARGON) {
    const m = line.match(re);
    if (m) out.push({ what, fix, hit: m[0].trim().slice(0, 30) });
  }
  const code = [...line.matchAll(CODE_NAME)].map((m) => m[0]).filter((x) => !NAME_OK.test(x));
  if (code.length) out.push({ what: '프로그램 안 이름', fix: '쉬운 말로(예: 허용 창, 설정 파일)', hit: code[0].slice(0, 30) });
  // Orca 탭 · 「프로젝트 - 워크트리」 이름(워커가 Orca 목록에서 넘김)
  const tab = names.find((n) => n && n.length >= 4 && line.includes(n));
  if (tab && !out.some((x) => x.what === '세션 이름')) out.push({ what: '세션 이름', fix: '세션 이름 대신 무슨 일인지로', hit: tab.slice(0, 30) });
  return out;
}

// 슬랙에 보일 부분(「## 자세한 내용」 위)에 개발 말 · 장부 말 · 세션 이름이 있는지(워커가 올리기 전에 다시 봄).
//   말투(해요체) 검사는 sc 몫이고, 이것은 꼴만 본다. 돌려주는 것: 걸린 줄 설명 목록(없으면 빈 목록)
//   fences: 할 일 글의 코드 칸(「할 일의 실행 명령」 칸, todo.mjs)은 빼고 봄. 칸 안 명령은 todo.mjs 가 비밀값 · 개인정보 · 길이만 봄
export function plainHits(text, { names = [], allow = [], fences = false } = {}) {
  const { main } = splitDetail(text);
  const out = [];
  if (!fences && /```/.test(unlink(main))) out.push('코드 칸(```)이 있어요: 명령 · 출력은 「## 자세한 내용」 아래로 옮겨 주세요(슬랙에는 안 올라가고 지휘자만 봐요)');
  let inCode = false;
  for (const [i, raw] of main.split('\n').entries()) {
    if (/^\s*```/.test(raw)) { if (fences && !/^\s*```.*```\s*$/.test(raw)) inCode = !inCode; continue; }
    if (!raw.trim() || inCode) continue;
    for (const j of jargonOf(raw, allow, names)) out.push(`${i + 1}째 줄에 ${j.what} 「${j.hit}」: ${j.fix}`);
  }
  return out;
}

const plainOf = (l) => l.replace(/^\s*(?:[-*•]|\d+[.)])\s+/u, '').replace(/\*\*|__/g, '').trim();
const cutShow = (s, n = 24) => (s.length > n ? `…${s.slice(-n)}` : s);

// 글 검사. kind: 결정 · 할 일 · 끝(결과) · 위험 · 답 · 질문 · 승인 · 결과(sc say --result) · 진행
//   막을 것(block)과 알릴 것(warn)을 나눠 돌려준다. sc 가 block 이 있으면 올리지 않는다
export const FIRST_MAX = 60;
export const MAIN_MAX = 1500;
export function checkVoice(text, { kind = '', first = true, allow = [], fences = kind === '할 일' } = {}) {
  const block = [];
  const warn = [];
  const { main } = splitDetail(text);
  // 글이 「## 자세한 내용」으로 시작하면 사용자에게 보일 첫 줄이 없음(검토: 카드는 그 아래를 본문에 실음)
  if (first && !main) block.push('「## 자세한 내용」 위에 무슨 일인지 한 문장과 설명이 있어야 해요');
  const lines = main.split('\n');
  let inCode = false;
  let firstSeen = !first;
  let prose = 0;
  const heads = [];
  for (const [i, raw] of lines.entries()) {
    const n = i + 1;
    if (/^\s*```/.test(raw)) {
      // 할 일 글의 코드 칸은 붙여 넣을 명령 칸이라 둠(한 칸만 따로 허용, 내용은 todo.mjs 가 봄)
      if (!inCode && !fences) block.push(`${i + 1}째 줄에 코드 칸(\`\`\`): 명령 · 출력은 「## 자세한 내용」 아래로(슬랙에는 안 올라가고 지휘자만 봐요)`);
      if (fences && /^\s*```.*```\s*$/.test(raw)) continue;
      inCode = !inCode;
      continue;
    }
    if (inCode || !raw.trim()) continue;
    if (/^\s*\|.*\|\s*$/.test(raw)) continue; // 표는 markdown 블록에서 그대로 보임(칸 안 말은 짧은 이름이라 끝맺음 검사 안 함)
    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(raw) || /^\s*>/.test(raw)) continue;
    const heading = /^\s*#{1,6}\s/.test(raw);
    const l = plainOf(heading ? raw.replace(/^\s*#{1,6}\s+/, '') : raw);
    if (!l || /^(?:<?https?:\/\/\S+>?|\[[^\]]*\]\([^)]*\))$/u.test(l)) continue;
    prose += l.length;
    for (const j of jargonOf(l, allow)) block.push(`${n}째 줄에 ${j.what} 「${j.hit}」: ${j.fix}`);
    if (!firstSeen) {
      firstSeen = true;
      if (l.length > FIRST_MAX) block.push(`첫 줄이 ${l.length}자예요. ${FIRST_MAX}자 안의 한 문장으로 무슨 일인지만 쓰고, 나머지는 아래 불릿으로 옮겨 주세요`);
      const t = tailOf(l);
      if (HANGUL.test(t) && !/(?:요|니다)$/u.test(t)) block.push(`첫 줄 「${cutShow(l)}」이 문장으로 끝나지 않아요. 「~해요 · ~할까요?」로 끝나는 한 문장으로 써 주세요`);
      if (kind === '결정' && !/\?\s*\**$/u.test(l)) block.push('결정의 첫 줄은 사용자에게 묻는 말(「~할까요?」)로 써 주세요');
      continue;
    }
    if (heading) { heads.push(l); continue; }
    const e = endingProblem(l);
    if (e) block.push(`${n}째 줄 「${cutShow(l)}」이 ${e}로 끝나요. 「~해요 · ~했어요 · ~할까요?」로 써 주세요`);
  }
  if (prose > MAIN_MAX) warn.push(`본문이 ${prose}자예요. 폰에서 읽기 길어요(${MAIN_MAX}자 안 권함). 근거 · 기록은 「## 자세한 내용」 아래로`);
  // 칸 이름 머리말은 막지 않고 알리기만: 지휘자 탭 답처럼 굵은 첫 줄 아래 불릿으로
  if (heads.length) warn.push(`칸 이름 머리말(「## ${cutShow(heads[0])}」 같은 줄)은 쓰지 말고 굵은 첫 줄 아래 해요체 불릿으로 써 주세요(지휘자 탭 답과 같은 꼴)`);
  if (kind === '결정' && !/추천/u.test(main)) warn.push('결정에 추천이 안 보여요(무엇을 고르면 좋은지와 그 까닭을 불릿 한두 줄로)');
  return { block, warn };
}

// 쓰는 법 안내(sc 가 막을 때 함께 보임). 지휘자 탭 답과 같은 꼴: 굵은 한 줄 결론 → 해요체 불릿
//   「## 지금은」 · 「## 추천」 같은 칸 이름 머리말은 쓰지 않음.
//   「## 자세한 내용」 줄은 칸 이름이 아니라 슬랙에 안 올릴 기록을 가르는 표시(그 아래는 지휘자 쪽 기록에만)
export const TEMPLATE = {
  결정: '**허용 창도 슬랙에서 받을까요?**\n- 지금은 자리에 없으면 허용 창 때문에 일이 멈춰요.\n- 바꾸면 폰에서 「허용」을 누르면 바로 이어서 해요.\n- 예를 추천해요.\n- 마음에 안 들면 설정 한 줄만 지우면 원래대로 돌아가요.\n## 자세한 내용\n(경로 · 번호 · 설정 글자는 여기 아래에 그대로)',
  // 할 일 꼴(todo.mjs TODO_SHAPE 와 같은 꼴: 어디서 · 「」 단추 이름이나 코드 칸 명령 · 대신 못 하는 까닭 한 줄)
  '할 일': '**폰에서 깃허브 로그인 승인을 눌러 주세요.**\n- 제가 대신 못 하는 이유: 폰 승인이라 사용자만 할 수 있어요.\n1. 폰의 「GitHub」 앱 알림에서 「Approve」를 눌러요.\n   - 왜: 안 누르면 15분 뒤 로그인이 끝나 처음부터 다시 해야 해요.\n2. 다 하시면 아래 「했어요」를 눌러 주세요.\n## 자세한 내용\n사용자만: 폰 승인\n(터미널에 넣을 것이 있으면 본문 그 순서 바로 아래 코드 칸으로. 기록은 여기 아래에)',
  끝: '**허용 창을 슬랙에서 받을 수 있게 됐어요.**\n- …했어요.\n- …를 직접 해 보니 …했어요.\n- 직접 하실 일은 없어요.\n- 남은 걱정은 …예요.\n## 자세한 내용\n(숫자 · 출력 · 커밋은 여기 아래에)',
  위험: '**…가 멈췄어요.**\n- …에 영향이 있어요.\n- 지금 …했어요.\n## 자세한 내용\n(기록은 여기 아래에)',
  답: '**…예요.**\n- …',
};
export const guideFor = (kind) => {
  const k = kind === '결과' ? '끝' : kind;
  return `쓰는 법: 첫 줄은 무슨 일인지 한 문장(${FIRST_MAX}자 안, 해요체, 굵게), 아래는 해요체 불릿(「## 지금은」 같은 칸 이름 머리말 없이, 지휘자 탭 답과 같은 꼴). 사용자가 Orca 를 안 열어도 판단할 만큼 쉬운 말로 다 써요. 개발 말 · 번호 · 경로 · 명령 · 세션 이름 · 「39/39」 꼴은 「## 자세한 내용」 아래로(슬랙에는 안 올라가고 지휘자만 봐요), 링크는 써도 돼요.${TEMPLATE[k] ? `\n예:\n${TEMPLATE[k]}` : ''}`;
};

// 봇이 덧붙이는 「답하는 법」(세션 글에 이미 있으면 붙이지 않음)
export const HOW_TO = {
  결정: '이 스레드에 답글로 「예」나 「아니오」, 아니면 원하시는 방향을 써 주세요. 지휘자가 받아서 이어서 해요.',
  '할 일': '다 하시면 이 스레드에 「했어요」라고 답글을 달아 주세요. 하다가 막히면 어디서 막혔는지 써 주시면 돼요.',
  끝: '궁금한 점이 있으면 이 스레드에 답글로 물어봐 주세요.',
  위험: '그대로 두셔도 되면 답하지 않으셔도 돼요. 멈추거나 바꾸고 싶으면 이 스레드에 답글을 달아 주세요.',
  답: '더 궁금한 점이 있으면 이 스레드에 답글로 물어봐 주세요.',
};
// 「예」 · 「아니오」 단추.
//   본문(「## 자세한 내용」 위)에 묻는 문장이 하나뿐이고 그것이 「~할까요?」 · 「~되나요?」 꼴일 때(지휘자: 슬랙 글은 첫 줄에 맥락을 써서
//   첫 줄만 보면 실제 결정 글에 단추가 거의 안 붙음). 묻는 문장이 둘 넘는 글(여럿 묶음) · 고르는 물음(어느 · 언제 · A 아니면 B)은 단추 없음
const WH_RE = /어떤|어떻게|어느|무엇|무슨|뭐|뭘|뭔가요|언제|어디|누구|누가|몇|얼마|왜/u;
const YN_END = /(?:까요|나요|돼요|되죠|될까|괜찮아요|맞아요|맞죠|좋아요)\?$/u;
export function questionsOf(text) {
  const qs = [];
  let inCode = false;
  for (const raw of String(splitDetail(text).main || '').split('\n')) {
    if (/^\s*```/.test(raw)) { inCode = !inCode; continue; }
    if (inCode || /^\s*(?:>|\|)/.test(raw)) continue;
    const l = raw.replace(/^\s*(?:#+|[-*•]|\d+[.)])\s*/u, '').replace(/[*_`]/g, '').trim();
    for (const sen of l.split(/(?<=[?？!.])\s+/u)) if (/[?？]\s*$/u.test(sen)) qs.push(sen.replace(/？/gu, '?').trim());
  }
  return qs;
}
export function yesNoOf(text) {
  const qs = questionsOf(text);
  if (qs.length !== 1) return false;
  const l = qs[0];
  if (!YN_END.test(l)) return false;
  if ((l.match(/까요|나요/gu) || []).length > 1 || /아니면|또는|중에서|중 하나|둘 중/u.test(l)) return false; // 고르는 물음
  return !WH_RE.test(l);
}
// 「결정」 알림이 사용자 몫인가.
//   사용자 몫(전역 규칙): push · 머지 · 운영 배포 · 돈 · 남에게 나가는 메시지(슬랙 메시지는 빼고, 아래 slackSendOf) · 되돌릴 수 없는 삭제 · 규칙 · 설정 변경 · 로그인 · 비밀값 · 사용자만 할 수 있는 기기 조작.
//   그 말을 찾는 곳은 묻는 자리만: 「~할까요」 · 「~할지」 · 「~인지」 · 「정해 주세요」 · 「예 · 아니오」가 든 절과 그 앞 절, 첫 줄에 「결정」이 있으면 첫 줄,
//   「사용자 (승인) 몫이라」처럼 까닭을 밝힌 문장. 글 전체를 보면 배경 설명(「토큰을 지운 뒤로」)에 걸려 실무 결정도 다 통과함(결정 21건으로 맞춤, DESIGN 15).
//   걸린 무리 이름을 돌려줌(없으면 '')
const SHARE = [
  ['push · 머지 · 배포', /push|푸시|올릴지|올릴까|올려도|머지|merge|배포|deploy|릴리스|베타에|베타(?:를|는)?[^.?!\n]{0,15}?(?:다시\s*열|재개|재시작|열까|열지|열어도)|운영에\s*(?:올|반영|넣)|\bmain\s*에\s*(?:올리|합치|넣)/iu],
  ['돈', /결제|구매|구독|요금|비용|기안|환불|송금|\d[\d,.]*\s*(?:원|달러|만원)|\$\s?\d/u],
  ['남에게 나감', /보낼지|보낼까|보내도|발송|안내 문자|문자를?\s*(?:보내|돌릴)|공지|메일을?\s*(?:보내|쓸)|회신할|요청서|타팀|공유할지|공유해도|게시|공개할지|공개로|공개해도|초대/u],
  ['지우기', /지울지|지울까|지워도|삭제|폐기|비우|해지|탈퇴|되돌릴 수 없/u],
  ['규칙 · 설정', /CLAUDE\.md|규칙|설정|훅|권한|켤지|끌지|켤까|끌까|켜도|꺼도|켜기|끄기|허용할지|허용 목록|허용 ?창/iu],
  ['로그인 · 비밀값', /로그인|인증 ?번호|본인 확인|비밀번호|비번|토큰|키(?:들)?[을를]?\s*(?:새\s*것으로\s*|새로\s*)?(?:만들|발급|재발급|교체|바꿀|바꾸)|재발급|시크릿|금고|계정을?\s*(?:만들|하나|더)|전용 계정|읽기 계정|인증서/u],
  ['운영 데이터', /운영\s*(?:DB|데이터|서버|맥|프로젝트|환경|계정|supabase|vercel|aws)/iu],
  ['태그 · 남이 연 PR', /태그를?\s*(?:달|붙|만들|찍|지우)|\btag\b|남이\s*(?:연|올린)\s*PR|다른\s*사람(?:이\s*(?:연|올린))?\s*PR/iu], // 운영 반영 규칙(둘째 검토)
  ['기기 · 사용자만 아는 것', /기기|휴대폰|폰에서|맥을?\s*(?:옮|켜|끄|다시)|재부팅|한 마디|뜻을|보안/u],
];
const NOT_SHARE = /공개(?:해 둔|된|돼 있는|되어 있는)?\s*(?:작은\s*)?인증서/gu; // 누구나 받는 공개 인증서는 비밀값이 아님
// QA 범위 확인(vibe-qa)은 지휘모드에서 지휘자가 검토해 답한다.
//   그 물음 자리는 사용자 몫으로 세지 않는다. 운영 주소 · 운영 데이터를 건드려 사용자 몫이라고 지휘자가 보면 --user-share 로 냄
export const QA_SCOPE = /(?:QA|큐에이|vibe-qa)[^.?!\n]{0,24}?(?:범위|대상|표면)|scope-(?:confirm|propose|set)/iu;
// 받침이 ㄹ 인 글자 + 「지」(할지 · 켤지 · 넣을지 · 만들지)
const rJi = (s) => [...s.matchAll(/([가-힣])지(?=[\s,.?!·)]|$)/gu)].some((m) => (m[1].charCodeAt(0) - 0xac00) % 28 === 8);
const ASK_MARK = /까요|는지|인지|되나|정해 주세요|골라 주세요|알려 주세요|예\s*[·/]\s*아니오|한 마디/u;
const isAsk = (c) => ASK_MARK.test(c) || rJi(c);
export function userShareOf(text) {
  return shareIn(askSpots(text));
}
// 묻는 자리: 첫 줄이 정할 것 자체면 그 줄, 묻는 절(~까요 · ~할지 · 정해 주세요)과 그 앞 절, 「사용자 몫」이라고 밝힌 문장(slackSendOf 도 씀)
export function askSpots(text) {
  const t = String(text || '').replace(/[*_`]/g, '').replace(NOT_SHARE, '');
  const lines = t.split('\n').map((l) => l.replace(/^\s*(?:#+(?=\s|$)|[-•]|\d+[.)])\s*/u, '').trim()).filter(Boolean);
  const spots = [];
  // 첫 줄이 정할 것 자체면 그 줄 전부를 봄: 「결정」을 말함 · 글이 한 줄뿐(「push 승인」) · 굵은 제목 줄 · 「~할지 / 여부 / ~까요?」로 끝남(「**키트 main 에 올릴지**」)
  const first = String(text || '').split('\n').find((l) => l.trim()) || '';
  const titled = /^\s*(?:#+\s*)?\*\*[^*\n]+\*\*\s*$/u.test(first) || /(?:지|여부|까요\?)$/u.test(lines[0] || '');
  if (lines[0] && (/결정/u.test(lines[0]) || lines.length === 1 || titled)) spots.push(lines[0]);
  for (const l of lines) {
    for (const sen of l.split(/(?<=[.?!])\s+/u)) {
      if (/사용자\s*(?:승인\s*)?몫(?!\s*[:：])/u.test(sen)) spots.push(sen);
      const cl = sen.split(/,\s*/u);
      cl.forEach((c, i) => { if (isAsk(c)) spots.push(c, i > 0 ? cl[i - 1] : ''); });
    }
  }
  return spots.filter(Boolean);
}
// QA 범위 말만 빼고 봄: 같은 문장에 머지 · 배포 같은 다른 사용자 몫 말이 있으면 그대로 사용자 몫
//   지우는 것은 QA · 범위 같은 열쇠말뿐이고 그 사이 말은 남긴다(작업 끝 검토: 「QA 하고 머지 대상 확인」 · 「vibe-qa 로 운영 결제 화면을 대상으로」의 머지 · 운영 결제까지 지웠음)
const QA_ALL = new RegExp(QA_SCOPE.source, 'giu');
const QA_WORDS = /vibe-qa|QA|큐에이|범위|대상|표면|scope-(?:confirm|propose|set)/giu;
const noQa = (x) => String(x || '').replace(QA_ALL, (m) => m.replace(QA_WORDS, ' '));
//   QA 범위 문장 안에서는 운영을 가리키는 말(운영 주소 · 화면 · 데이터 · 실서비스)과 하는 일 말(머지 · 배포 · 보내기 · 지우기)만 센다. 화면 이름(결제 · 로그인 · 설정)은
//   시험 범위의 이름이라 안 셈(둘째 검토: 「베타 결제 화면」은 돈으로, 「운영 화면」은 지휘자 몫으로 거꾸로 갔음. 지휘모드 줄 「운영 주소를 건드리지 않을 때만 맞아」)
const QA_LIVE = /운영[^.?!\n]{0,8}?(?:주소|화면|서버|DB|데이터|사이트|환경|도메인|URL|페이지|계정)|실\s*서비스|프로덕션|\bprod(?:uction)?\b/iu;
const QA_ACTS = new Set(['push · 머지 · 배포', '남에게 나감', '지우기']);
const shareIn = (spots) => {
  const all = spots.filter(Boolean);
  const plain = all.filter((x) => !QA_SCOPE.test(x));
  const qa = all.filter((x) => QA_SCOPE.test(x)).map(noQa);
  for (const [name, re] of SHARE) if (plain.some((x) => re.test(x))) return name;
  if (qa.some((x) => QA_LIVE.test(x))) return '운영 데이터';
  for (const [name, re] of SHARE) if (QA_ACTS.has(name) && qa.some((x) => re.test(x))) return name;
  return '';
};
const cleanLines = (text) => String(text || '').replace(/[*_`]/g, '').replace(NOT_SHARE, '').split('\n').map((l) => l.replace(/^\s*(?:#+|[-•]|\d+[.)])\s*/u, '').trim()).filter(Boolean);

// 알림판 「할 일」 · 「위험」도 사용자 몫일 때만 사용자에게.
//   할 일: 첫 줄과 시키는 문장(~해 주세요 · ~하세요 · ~하셔야 · 직접 하실)을 보고, 사용자 몫 말이나 사용자 손으로만 하는 일(글 보내기 · 붙여 넣기 · 전화 · 결재 ·
//   직접 들어가기)이 있으면 그 이름. 위험: 묻는 문장이 있을 때만 첫 줄과 함께 봄(알리기만 하는 위험 · 「기다려 주세요」만 있는 위험은 'info' 로 그대로 올림). 결정은 userShareOf 그대로
const DO_MARK = /주세요|하세요|하셔야|해야\s*해요|부탁(?:해요|드려요)|직접\s*하실|하시면\s*돼요/u;
const USER_HAND = /보내|붙여\s*넣|전화|결재|서명|직접\s*(?:로그인|들어가)|입금/u;
//   쓴 쪽이 글 안에 사용자 몫이라고 밝힌 꼬리표(「사용자 몫: 사용자: 크롬 확장 다시 연결」 · 「• 사용자: 뷰어 공유」, 「없음」 말고)도 사용자 몫으로 친다
//   (한꺼번에 올린 지휘자 알림판 글의 꼴, 손 분류와 맞춤). 알림 탭 글은 장부 말 검사로 이 꼬리표가 안 보이게 쓰니 주로 지휘자 탭 글
const SHARE_TAG = /사용자\s*(?:승인\s*)?몫\s*[:：]\s*(?!없|아님|아니)(?:사용자\s*[:：]\s*)?[^\s•]|(?:^|[•·]\s*)사용자\s*[:：]\s*(?!없|아님|아니)[^\s•]/mu;
export function noticeShareOf(kind, text) {
  if (kind === '결정') return userShareOf(text);
  if (kind !== '할 일' && kind !== '위험') return 'info';
  if (SHARE_TAG.test(String(splitDetail(String(text || '')).main || '').replace(/[*_`]/g, ''))) return '쓴 쪽이 밝힌 사용자 몫';
  const lines = cleanLines(splitDetail(String(text || '')).main);
  const sens = lines.flatMap((l) => l.split(/(?<=[.?!])\s+/u));
  // 위험은 묻는 문장이 있을 때만 거른다(시키는 말만 있는 「기다려 주세요」 꼴은 알리기라 그대로 올림, 작업 끝 검토: 결제 웹훅 실패 알림이
  //   「기다려 주세요」 한 마디로 지휘자에게 되돌아갔음). 거를 때도 첫 줄(위험 그 자체)을 함께 봄
  if (kind === '위험' && !sens.some(isAsk)) return 'info';
  const spots = [];
  if (lines[0]) spots.push(lines[0]);
  for (const sen of sens) if (DO_MARK.test(sen) || isAsk(sen) || /사용자\s*(?:승인\s*)?몫(?!\s*[:：])/u.test(sen)) spots.push(sen);
  const name = shareIn(spots);
  if (name) return name;
  return spots.some((x) => USER_HAND.test(noQa(x))) ? '사용자 손으로만 하는 일' : '';
}

// 답이 필요한 말(지휘자 탭 --note 에 「말씀 주시면」 · 「예 · 아니오로」 · 「정해 주세요」 같은 말이 있으면 --question 으로 돌려보냄, 말투는 안 봄).
//   보이는 부분(「## 자세한 내용」 위)만. 걸린 말을 돌려줌(없으면 '')
const NEEDS_ANSWER = /말씀\s*(?:주시면|해\s*주세요|주세요|해\s*주시면)|예\s*[·/,]?\s*아니오로|정해\s*주세요|정해\s*주시면|골라\s*주세요|골라\s*주시면|알려\s*주시면|알려\s*주세요|답(?:해|을|글로|글을)\s*(?:주세요|주시면|달아\s*주세요|남겨\s*주세요|써\s*주세요)|까요\s*[?？]/u;
export function needsAnswer(text) {
  const m = String(splitDetail(String(text || '')).main || '').replace(/[*_`]/g, '').match(NEEDS_ANSWER);
  return m ? m[0].trim() : '';
}

// 고르기 단추: 안마다 단추 하나, 지휘자 추천안이 맨 앞
export const MAX_CHOICES = 5;
export const CHOICE_MAX = 30;
export function checkChoices(list) {
  if (!Array.isArray(list)) return '고르기 안 꼴이 아님';
  if (list.length < 2 || list.length > MAX_CHOICES) return `고르기 안(--choice)은 2~${MAX_CHOICES}개`;
  for (const c of list) if (typeof c !== 'string' || !c.trim() || /[\n\r]/.test(c) || c.trim().length > CHOICE_MAX) return `고르기 안은 하나마다 ${CHOICE_MAX}자 안 한 줄`;
  if (new Set(list.map((x) => x.trim())).size !== list.length) return '같은 고르기 안이 둘 있어요';
  return '';
}
export const HOW_TO_YN = '아래 「예」나 「아니오」를 누르시거나, 다른 방향이면 이 스레드에 답글로 써 주세요. 지휘자가 받아서 이어서 해요.';
export const HOW_TO_CHOICE = '아래에서 하나를 누르시거나, 다른 생각이면 이 스레드에 답글로 써 주세요. 물어본 곳에 그대로 전해요.';
export const HOW_TO_STUCK = '하다가 막히면 어디서 막혔는지 이 스레드에 써 주시면 돼요.'; // 글에 이미 「했어요」를 누르라는 말이 있을 때
export const HOW_TO_DONE = `다 하시면 아래 「했어요」를 눌러 주세요. ${HOW_TO_STUCK}`;
export const NO_FOLLOW = '「아니오」를 받았어요. 까닭이나 다른 안이 있으면 이 스레드에 답글로 써 주세요.';
export const hasHowTo = (s) => /답하는\s*법|답글[을로]\s*(?:달|써|남겨)/u.test(String(s || ''));
export const DETAIL_NOTE = '확인용 기록이에요. 위 설명으로 충분하면 안 읽으셔도 돼요.';

// 승인 명령의 대상(저장소 · 주소 · 옮겨 가는 폴더)이 쉬운 말 부분에도 있는지(「쉬운 말 본문이 무엇을 하는지를 빠뜨리거나 넓히면 사용자가 다른 것에 예를 누름」)
//   저장소는 「주인/이름」을 뜻이 분명한 자리에서만 뽑음(코드 저장소 주소 · ssh 주소 · gh 의 repos/ · --repo · -R · gh repo <동작>).
//   아무 「a/b」나 뽑으면 scripts/release.sh · feature/login 같은 파일 · 가지 이름까지 적으라고 하게 됨(검토).
//   비교는 낱말 단위(「gagye」가 「gagye-team」 속에 있다고 맞다고 보지 않음, 검토)
const GIT_HOST = /git|bucket/; // 코드 저장소 호스트(github · gitlab 같은 이름)
//   명령 조각마다 도는 폴더를 셸처럼 셈(작업 끝 검토): 바깥 cd · pushd 는 뒤 조각까지 남고, 「( )」 · 「$( )」 안 cd 는 괄호 안에서만,
//   git -C <폴더> 는 그 조각만. 「git -C 딴곳 fetch && push」처럼 실제로 지금 폴더에서 도는 조각이 있으면 지금 폴더도 대상
const unq = (x) => String(x || '').replace(/^'(.*)'$|^"(.*)"$/s, (_, a, b) => a ?? b);
const DIR_ARG = `('[^']*'|"[^"]*"|[^\\s;&|()]+)`;
const CD_SEG = new RegExp(`^(?:cd|pushd)\\s+${DIR_ARG}`);
const GITC_SEG = new RegExp(`\\bgit\\s+(?:-c\\s+\\S+\\s+|--?[\\w-]+(?:=\\S+)?\\s+)*-C\\s*${DIR_ARG}`);
const QUIET_SEG = /^(?:echo|printf|pwd|true|false|:|sleep|date|whoami)(?:\s|$)/;
// 윈도우(Git Bash): C:\x · C:/x · /c/x 를 C:/x 꼴로 맞추고 대소문자 없이 비교(윈도우 시험: 카드에 폴더 이름 대신 경로 전체가 보였음). 맥은 그대로
const WINP = process.platform === 'win32';
const winSlash = (p) => (WINP ? String(p).replace(/\\/g, '/').replace(/^\/([a-z])(?=\/|$)/i, (m, l) => `${l.toUpperCase()}:`).replace(/^([a-z]):/, (m, l) => `${l.toUpperCase()}:`) : String(p));
const sameDir = (a, b) => (WINP ? String(a).toLowerCase() === String(b).toLowerCase() : a === b);
function walkDirs(cmd, cwd) {
  const s = String(cmd || '');
  const here = winSlash(cwd || '').replace(/\/+$/, '');
  const join2 = (base, d) => {
    d = winSlash(unq(d)).replace(/\/+$/, '');
    if (!d || d === '.') return base;
    if (d.startsWith('/') || d.startsWith('~') || (WINP && /^[A-Z]:\//.test(d))) return d;
    return base ? `${base}/${d}` : d;
  };
  const moved = [];
  const runs = [];
  const frames = [];
  // 셸 상태: 지금 폴더, cd - 로 돌아갈 폴더, pushd 더미(둘째 검토: popd · cd - 도 셈)
  let st = { cur: here, prev: here, dirs: [] };
  let unsure = false;
  const go = (to) => { st.prev = st.cur; st.cur = to; moved.push(to); };
  let seg = '';
  let q = '';
  const flush = () => {
    const t = seg.trim();
    seg = '';
    if (!t) return;
    if (/^popd\b/.test(t)) {
      if (st.dirs.length) { st.prev = st.cur; st.cur = st.dirs.pop(); } else unsure = true;
      return;
    }
    if (/^cd\s+-(?:\s|$)/.test(t)) { [st.cur, st.prev] = [st.prev, st.cur]; return; }
    if (/^cd$/.test(t)) { go('~'); return; }
    const m = t.match(CD_SEG);
    if (m) {
      if (unq(m[1]).startsWith('-')) { unsure = true; return; }
      if (t.startsWith('pushd')) st.dirs.push(st.cur);
      go(join2(st.cur, m[1]));
      return;
    }
    const g = t.match(GITC_SEG);
    const d = g && !unq(g[1]).startsWith('-') ? join2(st.cur, g[1]) : st.cur;
    if (g) moved.push(d);
    if (!QUIET_SEG.test(t)) runs.push(d); // echo · pwd 같은 조각은 폴더를 바꾸거나 무엇을 하지 않으니 「도는 곳」에서 뺌
  };
  for (let i = 0; i < s.length; i++) {
    const ch = s[i];
    // 따옴표 · 이스케이프 · 주석은 셸처럼(지킴이 훅 blankQuotes 꼴, 둘째 검토): 홑따옴표 안은 그대로, 밖 · 겹따옴표 안의 \ 는 다음 글자까지 한 덩이
    if (q === "'") { seg += ch; if (ch === "'") q = ''; continue; }
    if (ch === '\\') { seg += s.slice(i, i + 2); i++; continue; }
    if (q) { seg += ch; if (ch === q) q = ''; continue; }
    if (ch === "'" || ch === '"') { q = ch; seg += ch; continue; }
    if (ch === '#' && (i === 0 || /[\s;&|()]/.test(s[i - 1]))) { const j = s.indexOf('\n', i); if (j < 0) break; i = j - 1; continue; }
    if (ch === '(') { if (seg.endsWith('$')) seg = seg.slice(0, -1); flush(); frames.push(st); st = { cur: st.cur, prev: st.prev, dirs: [...st.dirs] }; continue; }
    if (ch === ')') { flush(); if (frames.length) st = frames.pop(); continue; }
    if (ch === ';' || ch === '&' || ch === '|' || ch === '\n') { flush(); continue; }
    seg += ch;
  }
  if (q) unsure = true;
  flush();
  // 셈할 수 없는 꼴(닫히지 않은 따옴표, 비어 있는 더미의 popd, cd -옵션)이면: 옛 식으로 cd 를 어디서든 한 번 더 뽑아 합치고, 지금 폴더도 도는 곳으로 침
  if (unsure) {
    for (const m of s.matchAll(new RegExp(`(?:^|&&|\\|\\||;|\\(|\\||\\n)\\s*(?:cd|pushd)\\s+${DIR_ARG}`, 'g'))) if (!unq(m[1]).startsWith('-')) moved.push(join2(here, m[1]));
    if (here) runs.push(here);
  }
  return { here, moved, runs };
}
export function cdDirsOf(cmd) {
  return walkDirs(cmd, '').moved;
}
export function targetsOf(cmd, { cwd = '' } = {}) {
  const s = String(cmd || '');
  const out = new Set();
  const add = (o, r) => {
    r = String(r || '').replace(/\.git$/, '');
    if (!o || !r || /^\d+$/.test(o) || /^\.+$/.test(r)) return;
    out.add(`${o}/${r}`);
  };
  // 주소: http(s) · ssh · git 꼴, 앞의 「사용자@」(토큰 이름 등)는 건너뜀, 「:포트」 · 숫자만 든 첫 칸(ssh 포트)도 건너뜀(둘째 검토)
  for (const m of s.matchAll(/(?:https?|ssh|git):\/\/(?:[^\s@\/'"`]+@)?([\w.-]+)(?::\d+)?((?:\/[^\s'"`\/?#]+)*)/g)) {
    const host = m[1].toLowerCase();
    out.add(host.replace(/^www\./, ''));
    const seg = m[2].split('/').filter(Boolean);
    if (/^\d+$/.test(seg[0] || '')) seg.shift();
    if (GIT_HOST.test(host) && seg.length >= 2) add(seg[0], seg[1]);
  }
  for (const m of s.matchAll(/(?<![:\/\w.-])[\w.-]+@([\w.-]+):(?!\/\/)(?:\d+\/)?([\w.-]+)\/([\w.-]+)/g)) { out.add(m[1].toLowerCase()); add(m[2], m[3]); }
  for (const m of s.matchAll(/(?<![\w-])repos\/([\w.-]+)\/([\w.-]+)/g)) add(m[1], m[2]);
  // --repo · -R(띄우기 · = · 붙여 쓰기) · GH_REPO= 환경 값(옛 판이 잡던 꼴, 둘째 검토)
  for (const m of s.matchAll(/(?:--repo[=\s]+|(?<![\w-])-R(?:[=\s]+)?|\bGH_REPO=)['"]?([\w.-]+)\/([\w.-]+)/g)) add(m[1], m[2]);
  for (const m of s.matchAll(/\bgh\s+repo\s+[a-z-]+\s+(?:--?[\w-]+\s+)*['"]?([\w.-]+)\/([\w.-]+)/g)) add(m[1], m[2]);
  const w = walkDirs(s, cwd);
  const others = [...new Set([...w.moved, ...w.runs])].filter((p) => p && !sameDir(p, w.here));
  // 딴 폴더가 하나라도 나오면, 지금 폴더에서 도는 조각이 있을 때 지금 폴더도 대상
  const dirs = others.length && w.here && w.runs.some((r) => sameDir(r, w.here)) ? [...others, w.here] : others;
  for (const p of dirs) {
    const b = p.split('/').filter(Boolean).pop();
    if (b && !/^\.+$/.test(b) && b !== '~') out.add(b);
  }
  return [...out];
}
const hasWord = (p, w) => new RegExp(`(?<![A-Za-z0-9_.-])${reEsc(w)}(?![A-Za-z0-9_.-])`, 'iu').test(p);
export function missingTargets(cmd, plain, o = {}) {
  const p = String(plain || '');
  return targetsOf(cmd, o).filter((t) => !t.split('/').every((x) => hasWord(p, x)));
}
// 대상 이름은 개발 말 검사에서 뺌(그 이름을 적으라고 하면서 막지 않게, 검토)
export const allowOf = (targets) => [...new Set(targets.flatMap((t) => [t, ...t.split('/')]))];
// 카드의 「어느 폴더에서」: 명령 조각들이 실제로 도는 폴더(여럿이면 모두, 작업 끝 검토). 지금 폴더 안이면 「지금 폴더/아래」 꼴
export function runDirsOf(cmd, cwd) {
  const w = walkDirs(cmd, cwd);
  const base = (x) => String(x || '').split('/').filter(Boolean).pop() || '';
  const show = (p) => (w.here && (WINP ? p.toLowerCase().startsWith(`${w.here.toLowerCase()}/`) : p.startsWith(`${w.here}/`)) ? `${base(w.here)}${p.slice(w.here.length)}` : base(p));
  const runs = w.runs.length ? w.runs : [w.here];
  return [...new Set(runs.map(show).filter(Boolean))];
}
export const runDirOf = (cmd, cwd) => runDirsOf(cmd, cwd).join(' · ');

// 허용 창 카드: 도구마다 「무엇을 해도 되는지」 쉬운 말(사용자에게 도구 이름 · 영어를 보이지 않게)
const DOING = { Bash: '명령 하나를 실행해도', Write: '파일을 새로 써도', Edit: '파일을 고쳐도', MultiEdit: '파일을 고쳐도', NotebookEdit: '노트북 파일을 고쳐도', WebFetch: '웹 페이지를 열어 읽어도', WebSearch: '웹에서 검색해도', Read: '파일을 읽어도', Glob: '파일을 찾아봐도', Grep: '파일 속을 찾아봐도', ExitPlanMode: '계획대로 시작해도' };
// 허용 카드 첫 줄 「「탭」 탭이 …하려고 해요」(허용 카드를 지휘자가 물은 결정의 답으로 알고 누른 일이 있었음)
const WANT = { Bash: '명령을 실행하려고 해요', Write: '파일을 새로 쓰려고 해요', Edit: '파일을 고치려고 해요', MultiEdit: '파일을 고치려고 해요', NotebookEdit: '노트북 파일을 고치려고 해요', WebFetch: '웹 페이지를 열어 읽으려고 해요', WebSearch: '웹에서 검색하려고 해요', Read: '파일을 읽으려고 해요', Glob: '파일을 찾아보려고 해요', Grep: '파일 속을 찾아보려고 해요', ExitPlanMode: '계획대로 시작하려고 해요' };
export const wantOf = (tool) => WANT[tool] || (String(tool).startsWith('mcp__') ? `외부 도구(${String(tool).split('__')[1] || ''})를 쓰려고 해요` : `「${tool}」 도구를 쓰려고 해요`);
export const doingOf = (tool) => DOING[tool] || (String(tool).startsWith('mcp__') ? `외부 도구(${String(tool).split('__')[1] || ''})를 써도` : `「${tool}」 도구를 써도`);
// 무엇을 하려는지 한 줄: 명령은 세션이 단 설명(description), 파일은 이름, 웹은 주소. 없으면 ''
export function aimOf(tool, input = {}) {
  const base = (p) => String(p || '').split('/').filter(Boolean).pop() || '';
  if (tool === 'Bash') return String(input.description || '').trim();
  if (['Write', 'Edit', 'MultiEdit', 'NotebookEdit', 'Read'].includes(tool)) return base(input.file_path || input.notebook_path) ? `「${base(input.file_path || input.notebook_path)}」 파일` : '';
  if (tool === 'WebFetch') { try { return `${new URL(input.url).host} 페이지`; } catch { return ''; } }
  if (tool === 'WebSearch') return input.query ? `「${String(input.query).slice(0, 60)}」 검색` : '';
  return '';
}
// 승인 생략 모드(bypassPermissions)의 허용 창은 Claude Code 가 창이 뜬 지 2분 뒤 저절로 거절한다(실측 I8: 화면 「Claude Code will automatically
//   block this request in 1:59, to avoid holding up an unattended session」, 2분 뒤 「denied by a built-in Claude Code safety check」, 그동안 훅은 그대로 기다림).
//   기본 모드 허용 창(7분 지켜봄) · 질문 창(승인 생략 모드, 2분 30초)은 막지 않았다. 그래서 그 꼴만 훅은 1분 55초, 카드는 그보다 8초 먼저 닫는다
// 승인 카드 머리: 무엇을 하는지 · 되돌릴 수 있는지를 봇이 명령에서 쉬운 말로.
//   왜는 세션이 쓴 --what · 설명(말투 검사를 거침). 모르는 명령은 「명령을 실행해요」와 설명을 보라는 말
// 명령 조각마다 따로 보고 모두 모은다(sc 가 늘 「cd … &&」를 붙이니 여러 조각이 보통, 작업 끝 검토: 「git push && supabase db push」가 「올려요 · 되돌릴 수 있어요」로만 보였음).
//   되돌리기 어려운 것을 앞에, 하나라도 어려우면 되돌리기 말은 그것으로. 조각 가르기는 따옴표를 보지 않아 더 잘게 갈라질 수 있음(모르는 조각이 늘 뿐, 위험을 숨기지 않음)
const PUSH_RE = /\bgit\b[^;&|]*?\spush\b/;
const ACTS = [
  // 짧은 옵션은 묶어 써도(-fu · -df) 잡음(둘째 검토)
  [(c) => PUSH_RE.test(c) && /\spush\b[^;&|]*?(?:\s--delete\b|\s-[A-Za-z]*d[A-Za-z]*\b|\s:\S)/.test(c), '코드 저장소에서 브랜치를 지워요', '지운 브랜치는 되찾기 어려울 수 있어요', true, '브랜치 지우기'],
  [(c) => PUSH_RE.test(c) && /\spush\b[^;&|]*?(?:\s--force(?:-with-lease|-if-includes)?\b|\s-[A-Za-z]*f[A-Za-z]*\b|\s\+\S)/.test(c), '만든 것을 코드 저장소에 올리면서 앞에 올린 것을 덮어써요', '덮어쓴 것은 되찾기 어려워요', true, '덮어쓰며 올리기'],
  [(c) => PUSH_RE.test(c), '만든 것을 코드 저장소(GitHub 등)에 올려요', '되돌릴 수 있어요. 되돌리는 변경을 다시 올리면 돼요', false],
  [(c) => /\bgh\s+pr\s+merge\b/.test(c), '검토가 끝난 변경을 머지해요', '되돌릴 수 있어요. 되돌리는 변경을 다시 머지하면 돼요', false],
  [(c) => /\bgh\s+pr\s+create\b/.test(c), '변경을 검토해 달라는 요청을 만들어요', '되돌릴 수 있어요. 요청을 닫으면 돼요', false],
  // 우리가 연 PR 의 설명 · 제목 고치기는 지휘자가 정함(orca-roles 「지휘모드」). 6째 칸 true: 사용자 몫이 아닌 일
  [(c) => /\bgh\s+pr\s+edit\b/.test(c), '검토 요청(PR)의 설명 · 제목을 고쳐요', '되돌릴 수 있어요. 다시 고치면 돼요', false, '', true],
  // GitHub 에 저장소 · gist 를 새로 만들거나 지우는 것도 밖에 닿는 일이라 사용자 몫(되돌림 문, 「사용자 몫 범주는 그대로 사용자 카드로만」)
  [(c) => /\bgh\s+repo\s+delete\b/.test(c), '코드 저장소를 통째로 지워요', '지운 저장소는 되찾기 어려워요', true, '저장소 지우기'],
  [(c) => /\bgh\s+repo\s+(?:create|fork)\b/.test(c), '코드 저장소를 새로 만들어요', '되돌릴 수 있어요. 만든 저장소를 지우면 돼요', false],
  [(c) => /\bgh\s+gist\s+delete\b/.test(c), '글 묶음(gist)을 지워요', '지운 것은 되찾기 어려워요', true, 'gist 지우기'],
  [(c) => /\bgh\s+gist\s+(?:create|edit)\b/.test(c), '글 묶음(gist)을 올려요. 주소를 아는 사람은 볼 수 있어요', '되돌릴 수 있어요. 지우면 되지만 그사이 본 사람이 있을 수 있어요', false],
  [(c) => /\bgh\s+release\s+create\b/.test(c), '새 판을 공개로 내요', '판은 지울 수 있지만 이미 받아 간 사람이 있을 수 있어요', true, '공개 판 내기'],
  [(c) => /supabase\s+db\s+(?:push|reset)/.test(c), '서비스 데이터베이스의 짜임을 바꿔요', '되돌리기 어려울 수 있어요. 데이터가 바뀌면 되찾기 어려워요', true, '데이터베이스 바꾸기'],
  [(c) => /\bvercel\b|supabase\s+functions\s+deploy|\bdeploy\b/.test(c), '서비스에 새 판을 내보내요(배포)', '되돌릴 수 있어요. 앞 판으로 다시 내보내면 돼요', false],
  [(c) => /\binstall\.(?:sh|ps1)\b|\blaunchctl\b|Register-ScheduledTask|\bschtasks\b/.test(c), process.platform === 'win32' ? '이 컴퓨터에 새 판을 깔아요' : '이 맥에 새 판을 깔아요', '되돌릴 수 있어요. 예전 판을 다시 깔면 돼요', false],
  [(c) => /chat\.postMessage|\bsendmail\b/.test(c), '남에게 글을 보내요', '보낸 글은 되돌리기 어려워요', true, '글 보내기'],
];
const OTHER = { does: '명령 하나를 실행해요', undo: '되돌릴 수 있는지는 위 설명을 보고 정해 주세요', hard: false, other: true };
// export · printf 는 조용한 조각에서 뺐다(둘째 검토: export 로 심은 GIT_SSH_COMMAND · GIT_CONFIG_* 가 뒤의 git 에서 다른 명령을 돌리고,
//   zsh 는 printf %d · export -i 의 셈에서 $'\044\050…' 로 숨긴 $( ) 를 돌림). 이제 그 조각은 「그 밖의 명령」으로 센다
const QUIET_PIECE = /^\s*(?:cd|pushd|popd|echo|true|:)(?:\s|$)/;
// 조용한 조각이라도 그 안에서 다른 명령이 돌 수 있는 꼴이면 건너뛰지 않는다: & · &! (뒤로 돌리기, 조각 가르기가 안 가름) ·
//   ( ) { } (zsh =( ) · 글롭 꼬리 *(e:…:) · ${(e)…}) · $ (펼치기 · $'…' · $path[…] 셈) · 역빗금 · [ ] · 백틱 · < > (작업 끝 검토)
const QUIET_UNSAFE = /[&(){}`<>$\\[\]]/;
// 확인만 하는 조각(판이 맞는지 · 고친 파일이 없는지): 일로 세지 않는다(설치 카드가 「2가지 일을 해요 · 그 밖의 명령도 실행해요」로 보임).
//   git diff 는 --quiet 꼴만(--exit-code 만으로는 외부 diff 프로그램이 돎, 작업 끝 검토).
//   글자를 쓰거나 다른 명령을 부를 수 있는 꼴(& · 괄호 · 중괄호 · ! · 글롭 · $ · 역빗금 · > < · 백틱 · --output · --ext-diff · --textconv · -c 설정)이 섞이면 그대로 셈(숨기지 않음).
//   명령 어디에든 환경 · 설정을 바꾸는 꼴(export · 이름= 대입 · source · eval · alias …)이 있으면 확인 조각도 건너뛰지 않는다
//   (둘째 검토: export GIT_CONFIG_KEY_0=core.fsmonitor … 뒤의 git diff --quiet 가 그 명령을 돌림).
//   남는 한계: 레포 설정에 미리 넣어 둔 core.fsmonitor · 외부 diff 는 명령 글자로는 안 보인다(git push 의 pre-push 훅과 같은 한계, 「명령 보기」로도 못 봄)
const CHECK_PIECE = /^\s*(?:git\s+rev-parse\s|git\s+diff\s+(?:--(?:cached|staged)\s+)*--quiet(?:\s|$)|grep\s+-[A-Za-z]*q[A-Za-z]*\s|test\s|\[\s)/;
const CHECK_UNSAFE = /[&(){}!*?$<>`\\]|--output|--ext-diff|--textconv|\s-c\s/;
const ENV_SET = /(?:^|[\s;&|(])(?:export|typeset|declare|local|readonly|integer|float|set|unset|source|alias|unalias|eval|exec|builtin|command|function|\.)(?=\s|$)|[A-Za-z_][A-Za-z0-9_]*\+?=/;
export function actOf(cmd = '') {
  const c = String(cmd || '');
  if (!c.trim()) return { does: '남에게 나가거나 되돌리기 어려운 일을 해요', undo: '보낸 글이나 한 일은 되돌리기 어려울 수 있어요' };
  const acts = [];
  const envSet = ENV_SET.test(c);
  for (const piece of c.split(/&&|\|\||[;|\n]/)) {
    // 조용한 조각(cd · echo · export …)도 $( ) · 백틱 안에 명령이 있으면 봄(둘째 검토: echo $(git push -f) 를 건너뛰었음)
    if (!piece.trim() || (QUIET_PIECE.test(piece) && !QUIET_UNSAFE.test(piece))) continue;
    if (!envSet && CHECK_PIECE.test(piece) && !CHECK_UNSAFE.test(piece)) continue;
    const m = ACTS.find(([t]) => t(piece));
    const a = m ? { does: m[1], undo: m[2], hard: m[3], name: m[4] || '' } : OTHER;
    if (!acts.some((x) => x.does === a.does)) acts.push(a);
  }
  if (!acts.length) return { does: OTHER.does, undo: OTHER.undo };
  if (acts.length === 1) return { does: acts[0].does, undo: acts[0].undo };
  // 여럿: 되돌리기 어려운 것 → 아는 것 → 모르는 명령 차례로 모두 보이고, 되돌리기 말은 가장 나쁜 쪽으로
  const order = [...acts.filter((a) => a.hard), ...acts.filter((a) => !a.hard && !a.other), ...acts.filter((a) => a.other)];
  const does = `${order.length}가지 일을 해요: ${order.map((a, i) => `${i + 1}. ${a.other ? '그 밖의 명령도 실행해요' : a.does}`).join(' ')}`;
  const hard = order.filter((a) => a.hard);
  const undo = hard.length ? hard.map((a) => `${hard.length > 1 ? '- ' : ''}${a.name}: ${a.undo}`).join('\n') : acts.some((a) => a.other) ? OTHER.undo : '되돌릴 수 있어요. 한 일마다 앞 상태로 되돌리면 돼요';
  return { does, undo };
}

// 승인 요청(sc ask)이 사용자 몫인가(사용자 몫이 아닌 승인은 먼저 지휘자에게).
//   명령이 있으면 조각마다 ACTS 로 보아 사용자 몫 일(올리기 · 합치기 · PR 만들기 · 공개 판 · 데이터베이스 · 배포 · 깔기 · 글 보내기)이 하나라도 있으면 그 일.
//   모르는 조각이 위험한 꼴(지우기 · 옮기기 · 설정 파일 · 쓰는 요청 · 원격 접속 · 키체인 · sudo)이면 사용자 몫. 확인 조각 · 조용한 조각은 건너뜀(actOf 와 같게).
//   기본은 카드: 실행할 조각이 모두 지휘자 몫 허용 꼴(COND_PIECE)일 때만 지휘자에게 간다(작업 끝 검토: 모르는 명령을 설명 낱말로 보면
//   git reset --hard · find -delete · npm publish · gh pr comment · 명령 없는 「협력사에 안내를 보내요」가 지휘자에게 갔음). 명령이 없으면 카드.
//   실행할 조각이 없으면(확인 · 조용한 조각뿐) 쉬운 말(--what 한 줄 전부 · 설명 위쪽의 묻는 자리)로 봄. 돌려주는 것: 걸린 일 · 무리 이름(없으면 '': 지휘자 몫)
// 지휘자 몫 허용 꼴: 우리가 연 PR 의 설명 · 제목 고치기(gh pr edit <번호> [-R 저장소] --title · --body · --body-file)뿐(orca-roles 「지휘모드」).
//   검토자 · 담당자 · 라벨 · 기준 갈래 같은 다른 칸은 남에게 닿아 카드. 값은 작은따옴표 · $ · 백틱 · 역빗금 없는 큰따옴표 · 맨 낱말만(그 안에서 다른 명령이 돌지 않게)
const ARG = String.raw`(?:'[^']*'|"[^"$\x60\\]*"|[^\s'"$\x60\\;&|<>(){}]+)`;
const COND_PIECE = new RegExp(String.raw`^\s*gh\s+pr\s+edit\s+${ARG}(?:\s+(?:-R|--repo|--title|-t|--body|-b|--body-file|-F)(?:\s+|=)${ARG})+\s*$`);
// 설명 파일(--body-file · -F)은 요청한 폴더 안의 보통 파일만(둘째 검토: ~/.ssh · .env 같은 파일을 PR 설명으로 올리는 일이 지휘자에게 갔음).
//   ~ · .. · 점으로 시작하는 이름 · 비밀값 꼴 이름 · 표준 입력(-) · 폴더 밖 절대 경로는 카드
const BODY_FILE = new RegExp(String.raw`\s(?:--body-file|-F)(?:\s+|=)(${ARG})`, 'g');
const SECRET_NAME = /\.(?:env|pem|key|p12|pfx|kdbx)(?:\.|$)|id_(?:rsa|dsa|ecdsa|ed25519)|secret|credential|token|password|passwd|netrc|keychain|비밀|토큰|열쇠/iu;
function bodyFileOk(piece, cwd = '') {
  for (const m of piece.matchAll(BODY_FILE)) {
    const v = m[1].replace(/^['"]|['"]$/g, '');
    let rel = v;
    if (v.startsWith('/')) {
      // 절대 경로는 요청한 폴더 아래만, 숨김 · 비밀값 꼴은 그 폴더 아래 부분에서만 봄(요청한 폴더 자체가 .migration 같은 숨김 폴더 아래일 수 있음)
      const base = String(cwd || '').replace(/\/+$/, '');
      if (!base || !v.startsWith(`${base}/`)) return false;
      rel = v.slice(base.length + 1);
    }
    const parts = rel.split('/');
    if (!rel || rel === '-' || rel.startsWith('~') || parts.includes('..') || parts.some((x) => x.startsWith('.')) || SECRET_NAME.test(rel)) return false;
  }
  return true;
}
const CMD_SHARE = /(?:^|\s)(?:rm|mv|sudo|ssh|scp|security|osascript|crontab|kill|killall)(?:\s|$)|settings(?:\.local)?\.json|CLAUDE\.md|\bcurl\b[^;&|]*(?:-X\s*(?:POST|PUT|PATCH|DELETE)|--data|\s-d\s|\s-F\s)|\bdefaults\s+write\b/;
// 남에게 가는 슬랙 메시지(DM · 스레드 답글 · 채널 글)는 보내지도 묻지도 않는다(사용자가 남에게 보낼 글을 묻는 카드에 답해 정함,
//   messages.md 2절). 승인 카드 · 질문 · 결과 · 알림으로 올리지 않고 걸린 말을 돌려줌(없으면 '').
//   좁게 잡음(③, 사용자에게 가는 지휘 봇 글이 잘못 막히면 안 됨). 걸리는 것은 둘:
//   1) 한 문장 안에서 남 쪽 슬랙 자리가 보내는 곳 꼴(「~에 · ~으로 · ~에서」, 「DM 보내기」)이고 그 뒤에 보내는 말이 이어짐(사이에 「~면 · ~는데」 · 쉼표 없음).
//      남 쪽 자리: #이름 · 이름 붙은 채널(「보안팀 채널」)은 그대로, DM · 슬랙 · 스레드 · 이름 없는 채널은 같은 문장에 남(「보안팀장님」 · 「공지」)이 있을 때.
//      「보안팀장님 DM 요청 건 main 에 올리기」 · 「DM 에 답이 오면 알려 드릴까요」는 자리가 보내는 곳이 아니라 안 걸림(작업 끝 검토 둘째 바퀴)
//   2) 보내는 말이 든 문장(카드 --what · 묻는 자리 · 고르기 안)과 다른 줄의 남 쪽 자리: 「받는 곳:」 줄, 첫 줄(제목), 보내는 곳 꼴로 쓴 문장
//      (「**보안팀장님 DM 문안 준비됐어요.**」 + 「보내도 될까요?」, 카드 설명 「받는 곳: 보안팀장님 슬랙 DM」). 받는 사람(「께 · 에게」)이 보내는 문장에 있거나
//      그 자리 문장에 남이 있어야 함. 「링크 보내 드릴까요」처럼 받는 사람 없이 「드리」면 사용자에게라 안 셈. 글에 「메일로」 같은 슬랙 밖 길이 있으면 안 이음
//   보내는 말은 하는 꼴만(보내기 · 보낼까요 · 올려요 · 공유할까요 · 말씀드릴까요 · DM 남길까요). 꾸미는 꼴(보낼 문안 · 보내는 기능 · 올린 글), 끝난 일(올림 ·
//   올려 뒀어요), 남이 보냄(보내신 · 보내 주신), 사용자에게 하라는 것(보내 주세요 · 보내시면 돼요), 부정(보내지 않아요 · 안 보내요), 「올리도록 고칠까요」(봇 동작)는 안 셈.
//   빼는 것: 지휘 봇 대화(지휘 봇 채널 · 이 스레드 · 여기 · 사용자에게, 단 「베타 사용자 · 고객 사용자」는 남), 봇 · 에이전트 설치 · 정기 게시 · 초대 · 채널 만들기 ·
//   권한 바꾸기 · 규칙 바꾸기, 봇이 올리는 카드 · 단추 · 알림판, 코드 · 배포 쪽 보내는 곳(main 에 · 베타에 · 운영에), 슬랙 밖으로 가는 길(메일로 · 드라이브로 · 슬랙 말고),
//   슬랙이라고 하지 않은 메일 · 문자 · GitHub · 링크드인 같은 곳.
//   맞춘 근거: 지난 승인 카드 77장 · 질문 · 결정 85건 · 올린 결과 · 메모 · 알림 376건, 작업 끝 검토 두 바퀴의 경계 꼴(DESIGN 19)
const NOT_USER = '(?<!(?:베타|고객|최종|외부|일반|앱|서비스|신규|기존|회원|가입|다른)\\s*)';
const SLACK_OWN = new RegExp([
  '(?:슬랙\\s*)?지휘\\s*봇(?:\\s*(?:채널|스레드|DM))?',
  '(?<![가-힣\\w])(?:이|우리|저희)\\s+(?:슬랙\\s*)?(?:스레드|채널)',
  `${NOT_USER}(?:사용자|주인)(?:님)?\\s*(?:와|과|의)?\\s*(?:슬랙\\s*)?(?:채널|DM|스레드)`,
  `${NOT_USER}(?:사용자|주인)(?:님)?(?:께서|에게|께|한테|이|가|은|는|도)?`,
  '(?<![가-힣])(?:나|저|제)(?:에게|한테)|(?<![가-힣])제게',
].join('|'), 'gu');
// 사용자에게 가는 문장 표시(둘째 규칙에서 그 문장은 안 봄): 여기 · 이 스레드 · 지휘 봇 · 사용자에게 · 제게
const TO_USER = new RegExp(`(?<![가-힣])(?:여기|이곳)(?:에|로|에다)?(?![가-힣])|(?<![가-힣\\w])(?:이|우리|저희)\\s+(?:슬랙\\s*)?(?:스레드|채널)|지휘\\s*봇|${NOT_USER}(?:사용자|주인)(?:님)?(?:께|에게|한테)|(?<![가-힣])(?:제게|저에게|나에게|저한테|나한테)`, 'u');
const SLACK_NAMED = /슬랙|slack/iu;
// 자리 말: DM · #이름(16진 색값 #fff 는 뺌) · 채널 · 슬랙 · 스레드
const PLACE_ANY = /(?<![A-Za-z])DM(?![A-Za-z])|디엠|(?<![\w&#])#(?![0-9a-f]{3}(?:[0-9a-f]{3}(?:[0-9a-f]{2})?)?(?![\w가-힣.-]))[a-z가-힣][\w가-힣.-]*|채널|슬랙|slack|스레드/giu;
const DEST_PART = /^\s*(?:으로|로|에다가?|에서|에게|에)(?:는|도|만|다)?(?![가-힣])/u;
const DIRECT = /^\s*(?:메시지|메세지|글|DM|디엠)?\s*(?:을|를|로|으로)?\s*(?:보내|보낼|드리|드릴|드려|남기|남길|날리|날릴|하기|할까|할지|해요|해도|합니다|발송|전송)/u;
// 채널 앞 말이 이름이 아닌 것(「이 채널」 · 「새 채널」). 공용 · 공개 채널은 남이 보는 곳이라 이름으로 침(둘째 검토)
const CH_STOP = new Set(['이', '그', '저', '우리', '저희', '이번', '다른', '같은', '새', '어느', '어떤', '해당', '대신', '별도', '따로', '개인', '내', '제', '전용', '그런', '무슨', '여러', '모든', '각', '슬랙', 'slack']);
const THIRD = /[가-힣A-Za-z]{1,12}(?:님|팀장|팀|리드|담당자?|동료|분들?)(?:께서?|에게|한테|에|이|의|들|과|와|도|은|는)?(?=[\s,.?!·)]|$)|에게|한테|(?<=[가-힣])께(?=[\s,.?!·)]|$)|공지|전체/u;
// 받는 꼴(「보안팀장님께」 · 「누구에게」 · 「보안팀에」). 「보안팀이 … 올릴지」 처럼 남이 하는 말은 받는 사람으로 안 셈(지난 질문 둘)
const THIRD_TO = /[가-힣A-Za-z]{1,12}(?:께|에게|한테)(?=[\s,.?!·)]|$)|[가-힣A-Za-z]{0,12}(?:님|팀장|팀|리드|담당자?|동료|분들?)에(?=\s)|공지|전체/u;
const PRED = '(?=까|지(?![가-힣])|게|께|래|\\s*수\\s*있|\\s*(?:예정|계획))';
// 남이 하거나 해 둔 것(보내 주세요 · 보내 줄래요 · 올려 둔 · 보내 온), 사용자가 하면 되는 것(보내면 돼요)
const NOT_THEIRS = '(?:준|줄래|줄\\s*수|주겠|주신|주셨|주세요|주시|주실|주셔|둔|뒀|두었|두신|놓|놨|온|왔)';
const SEND_HARD = new RegExp(`보내(?!는|온|신|셨|시|셔|왔|면\\s*(?:돼|되|됩)|\\s*${NOT_THEIRS})|보낼${PRED}|(?:발송|전송|게시)(?=하|할|해|합|\\s*$|[.?!)])|올리(?!는|신|셨|시|셔|면\\s*(?:돼|되|됩))|올려(?!\\s*${NOT_THEIRS})|올릴${PRED}|(?:답글|댓글|답장)을?\\s*(?:달|남기|남길|쓰|써)|(?:글|메시지|메세지)[을를]?\\s*(?:남기|남길|쓰|써)|멘션(?:하|할|해)`, 'gu');
const SEND_SOFT = /(?:공유|전달|회신|요청|보고|연락|답장)(?:하기|할까|할지|해요|해도|해\s*드|드릴|드려|드리|합니다|하겠)|알리기|알려\s*드|알려도|알릴까|알릴지|답(?:하기|할까|할지|해도)|(?:물어|여쭤)\s*(?:보기|볼까|볼지|봐도)|(?:말씀|부탁)\s*드(?:릴|려|리)|리마인드(?:하기|할까|할지|해도|해\s*드)|남기기|남길까|남길지|(?:DM|디엠|메시지|메세지)\s*(?:을|를)?\s*(?:하기|할까|할지|해요|해도|드리|드릴|드려|남기|남길|날리|날릴)/gu;
const PURPOSE = /^\s*(?:도록|게)\s*(?:고치|고칠|바꾸|바꿀|설정|만들|해\s*두|해\s*둘)/u;
const NEGATE = /^\s*(?:지도?|진)\s*(?:않|말|마|못)|^\s*지는\s*(?:않|말)/u;
// 때 · 설명 꼴: 「보내기 전에 봐 주세요」(사용자 할 일 안내), 「알릴지예요」(문안이 묻는 내용 설명)
const NOT_ACT = /^\s*(?:기?\s*(?:직전|전에?|전까지)(?![가-힣])|지\s*(?:예요|에요|이에요|입니다|였|를|도\s*(?:적|썼|담)))/u;
// 사용자에게 하라는 말로 끝나는 문장(「붙여 보내고, 끝나면 알려 주세요」): 그 안의 「보내고 · 보내면」은 사용자가 하는 일
const USER_DO = /(?:주세요|하세요|주시면|주실래요|줄래요|주시겠어요|돼요|됩니다)[.?!]?\s*$/u;
const UNLINK = /(?:면|면서|는데|지만|니까|어서|아서|라서|더니|다가)(?=\s)|[,;]/u;
const NOT_SEND = /(?:봇|앱|에이전트)[을를]?\s*(?:새로\s*|다시\s*)?(?:설치|등록|만들|추가|초대|넣)|설치(?:하기|할까|할지|해요|해도|함|하고)|(?:봇|에이전트)(?:이|가|은|는|의)\s|(?:정기|매일|매주|매달|매시간)\s*(?:게시|발송|자동)|launchd|채널을?\s*(?:새로\s*)?(?:만들|보관|나가|생성)|초대|(?:권한|범위|scope)[을를]?\s*(?:주|받|바꾸|바꿀|넣|더하|추가|넓히|좁히)|(?:규칙|CLAUDE\.md)[^.?!\n]{0,8}?(?:바꾸|바꿈|바꿀|고치|고침|고칠|더하|넣)|(?:승인\s*)?(?:카드|단추|버튼)(?:를|을|가|이|는|은|도|만)(?=\s)|알림판/iu;
const CODE_DEST = /(?:main|master|베타|운영|프로덕션|스테이징|브랜치|저장소|레포|repo|깃허브|github|서버|스토어|사이트|npm)\s*(?:에|으로|로)(?:는|도|만)?(?![가-힣])/iu;
const OFF_PATH = /(?:메일|이메일|문자|카톡|카카오톡?|노션|깃허브|github|지라|jira|컨플루언스|링크드인|linkedin|팀즈|teams|드라이브|시트|피그마|figma)\s*(?:로|으로|에|에서)(?=[\s,.?!·)]|$)|슬랙\s*(?:말고|대신|아닌|이\s*아니라)/iu;
const OFF_SLACK = /메일|문자|카톡|카카오|인스타|유튜브|텔레그램|디스코드|노션|깃허브|github|\bPR\b|이슈|지라|jira|컨플루언스|링크드인|linkedin|팀즈|teams|트위터|페이스북|왓츠앱|whatsapp|드라이브|구글|시트|피그마|figma/iu;
// 알림판 「보낼 것:」 할 일 줄은 규칙이 바라는 꼴이라 자리로 안 셈
const SEND_TODO_LINE = /^보낼\s*것\s*[:：]/u;
const RECV = /^(?:받는|보낼|올릴)\s*(?:곳|사람|분|대화|채널|스레드)\s*[:：]/u;
//   명령: 슬랙 글을 올리는 API · 웹훅 · 파이썬 slack_sdk. 채널에 들었는지 보는 「먼 미래 예약 뒤 곧바로 지우기」(slack.md)는 예약만 쓰는 명령일 때만 뺌
const SLACK_API = /chat[._](?:postMessage|post_message|postEphemeral|post_ephemeral|scheduleMessage|schedule_message|meMessage|me_message|update)\b|files[._](?:upload(?:V2|_v2)?|completeUploadExternal|complete_upload_external)\b|hooks\.slack\.com\//gi;
//   설치한 에이전트의 실행 파일(run.sh)을 손으로 돌리는 명령(빠진 주 보류 주간 보고를 팀 채널에 올림)은 정기 게시라 규칙 밖. DM 은 정기 게시가 아님
const AGENT_RUN = /(?:~|\$HOME|\/Users\/[^/\s'"]+)\/Agents\/[\w.-]+\/run\.(?:sh|mjs|js|py)(?![\w.])/;
const own = (x) => String(x || '').replace(SLACK_OWN, ' ').replace(/\s+/gu, ' ').trim();
// 줄 다듬기: 줄 앞 「#이름」은 채널이라 남김(마크다운 제목은 「# 」처럼 빈칸이 뒤따름)
const slackLines = (text) => String(text || '').replace(/[*_`]/g, '').split('\n').map((l) => l.replace(/^\s*(?:#+(?=\s|$)|[-•>]|\d+[.)])\s*/u, '').trim()).filter(Boolean);
const splitSen = (l) => l.split(/(?<=[.?!])\s+/u);
const sentences = (text) => slackLines(text).flatMap(splitSen).map(own).filter(Boolean);
const offSlack = (s) => NOT_SEND.test(s) || OFF_PATH.test(s) || CODE_DEST.test(s) || (!SLACK_NAMED.test(s) && OFF_SLACK.test(s));
function placesOf(s, loose = false) {
  const out = [];
  for (const m of s.matchAll(PLACE_ANY)) {
    const w = m[0];
    const end = m.index + w.length;
    const rest = s.slice(end);
    const dm = /^(?:DM|디엠)$/iu.test(w);
    if (!loose && !DEST_PART.test(rest) && !((dm || /^(?:슬랙|slack)$/iu.test(w)) && DIRECT.test(rest))) continue;
    if (w.startsWith('#')) { if (!/^\s*채널/u.test(rest)) out.push({ w, kind: 'named', start: m.index, end }); continue; }
    if (w === '채널') {
      const name = (s.slice(0, m.index).match(/(#?[가-힣A-Za-z0-9_.-]{1,20})\s*$/u) || [])[1] || '';
      const named = !!name && (name.startsWith('#') || (!CH_STOP.has(name) && (/팀$/u.test(name) || !/(?:에|의|를|을|로|도|는|은|가|과|와|만)$/u.test(name))));
      out.push({ w: named ? `${name} 채널` : w, kind: named ? 'named' : 'weak', start: m.index, end });
      continue;
    }
    out.push({ w, kind: dm ? 'dm' : 'weak', start: m.index, end });
  }
  return out;
}
function sendActs(s) {
  const out = [];
  for (const [re, hard] of [[SEND_HARD, true], [SEND_SOFT, false]]) {
    for (const m of s.matchAll(re)) {
      const rest = s.slice(m.index + m[0].length);
      if (PURPOSE.test(rest) || NEGATE.test(rest) || NOT_ACT.test(rest) || (/^(?:고|면|서)(?![가-힣])/u.test(rest) && (USER_DO.test(s) || /^(?:고|면|서)\s*,?\s*$/u.test(rest))) || /(?<![가-힣])(?:안|못)\s*$/u.test(s.slice(0, m.index))) continue;
      out.push({ w: m[0].trim(), start: m.index, hard, dr: /드/u.test(m[0]) || /^\s*드(?:릴|려|리)/u.test(rest) });
    }
  }
  return out.sort((a, b) => a.start - b.start);
}
// 1) 한 문장 안에 보내는 곳 꼴 자리 + 이어지는 보내는 말
function sameSentence(s) {
  if (!s || offSlack(s)) return '';
  const third = THIRD.test(s);
  const acts = sendActs(s);
  for (const p of placesOf(s)) {
    if (p.kind !== 'named' && !third) continue;
    const a = acts.find((x) => x.start >= p.start && !UNLINK.test(s.slice(p.end, Math.max(p.end, x.start)).replace(/^\s*(?:으로|로|에다가?|에서|에게|에)(?:는|도|만|다)?\s*,/u, ' ')));
    if (a) return `${p.w} · ${a.w}`;
  }
  return '';
}
// 2) 다른 줄의 남 쪽 자리: 「받는 곳:」 줄 · 첫 줄은 자리 말만 있어도, 다른 문장은 보내는 곳 꼴일 때
function nearOf(text) {
  const out = [];
  slackLines(text).forEach((l, i) => {
    if (SEND_TODO_LINE.test(l)) return;
    const loose = RECV.test(l) || i === 0;
    for (const s of splitSen(l).map(own)) {
      if (!s || offSlack(s) || USER_DO.test(s)) continue;
      const ps = placesOf(s, loose);
      if (ps.length) out.push({ s, w: ps[0].w, third: ps.some((p) => p.kind === 'named') || THIRD.test(s) });
    }
  });
  return out;
}
export function slackSendOf({ cmd = '', text = '', context = '', ask = false, choices = [] } = {}) {
  const c = String(cmd || '');
  const api = [...c.matchAll(SLACK_API)].map((m) => m[0]);
  if (api.length && !(/chat\.deleteScheduledMessage/.test(c) && api.every((x) => /^chat[._]schedule/i.test(x)))) return api[0];
  const ctx = splitDetail(String(context || '')).main;
  const raw = ask ? askSpots(text) : slackLines(text).flatMap(splitSen);
  if (c.trim() && AGENT_RUN.test(c) && !raw.some((s) => /(?<![A-Za-z])DM(?![A-Za-z])|디엠/iu.test(s))) return '';
  const chs = (choices || []).map(String);
  //   묻는 꼴이면 묻는 절이 든 문장 통째로도 봄(절로 쪼개면 「보내고,」 처럼 뒤가 잘려 누가 하는 일인지 모름)
  const askSen = ask ? slackLines(text).flatMap(splitSen).filter(isAsk) : [];
  for (const s of [...raw, ...askSen, ...(ask ? [] : sentences(ctx)), ...chs]) {
    const hit = sameSentence(own(s));
    if (hit) return hit;
  }
  if (OFF_PATH.test(`${text}\n${ctx}\n${chs.join('\n')}`)) return '';
  const near = [...nearOf(text), ...nearOf(ctx)];
  if (!near.length) return '';
  const spots = [...raw, ...askSen, ...chs];
  for (const r of spots) {
    if (TO_USER.test(r)) continue;
    const s = own(r);
    if (!s || offSlack(s)) continue;
    const to = THIRD_TO.test(s);
    const a = sendActs(s).find((x) => (x.hard || to) && !(x.dr && !to));
    if (!a) continue;
    const n = near.find((x) => !x.s.includes(s) && !s.includes(x.s) && (to || x.third));
    if (n) return `${n.w} · ${a.w}`;
  }
  return '';
}
// 거절 안내: 지휘자 · 알림 탭은 알림판 「보낼 것」, 일하는 탭은 결과 글로 지휘자에게(작업 끝 검토: 일하는 탭은 알림판 글을 못 냄)
export const SLACK_SEND_ERR = (hit, { hub = false } = {}) => `남에게 가는 슬랙 메시지(DM · 스레드 답글 · 채널 글)는 보내지도 묻지도 않아요(걸린 말 「${hit}」). 아무것도 올리지 않았어요. 문안 페이지와 받는 곳까지만 만들고, ${hub ? '알림판에 「보낼 것: 누구에게 · 무엇 · 링크」 할 일을 한 번 내 주세요(sc notify \'할 일\', 이유 줄은 「제가 대신 못 하는 이유: 남에게 가는 슬랙 메시지는 사용자가 직접 보내요」와 「## 자세한 내용」 아래 「사용자만: 남에게 가는 슬랙 메시지」)' : '문안 페이지 링크와 받는 곳을 결과 글(sc say --result)로 지휘자에게 넘겨 주세요. 지휘자가 알림판 「보낼 것」으로 한 번 알려요'}. 메일처럼 슬랙 밖으로 나가는 것은 지금처럼 승인 카드로 내요. 슬랙 메시지가 아니면 받는 곳(DM · 채널 · 스레드)과 보내기 말을 한 글에 함께 쓰지 말아 주세요`;
export function askShareOf({ cmd = '', what = '', detail = '', cwd = '' } = {}) {
  const c = String(cmd || '');
  if (!c.trim()) return '명령 없는 일';
  const envSet = ENV_SET.test(c);
  let cond = 0;
  for (const piece of c.split(/&&|\|\||[;|\n]/)) {
    if (!piece.trim() || (QUIET_PIECE.test(piece) && !QUIET_UNSAFE.test(piece))) continue;
    if (!envSet && CHECK_PIECE.test(piece) && !CHECK_UNSAFE.test(piece)) continue;
    const m = ACTS.find(([t]) => t(piece));
    if (m && !m[5]) return m[1];
    if (!m) return CMD_SHARE.test(piece) ? '위험한 명령' : '모르는 명령';
    if (!COND_PIECE.test(piece)) return '검토 요청(PR)의 설명 · 제목 밖 칸 고치기';
    if (!bodyFileOk(piece, cwd)) return '검토 요청(PR) 설명에 폴더 밖 · 숨김 · 비밀값 꼴 파일 올리기';
    cond++;
  }
  // 실행할 조각이 모두 지휘자 몫 허용 꼴이면 설명 글 낱말(「코드 · 머지 그대로」)로 뒤집지 않음(승인되는 것은 명령 글자 그대로라 명령이 기준)
  if (cond) return '';
  const w = String(what || '').replace(/[*_`]/g, '').trim();
  return (w ? shareIn([w]) : '') || userShareOf([w, splitDetail(String(detail || '')).main].filter(Boolean).join('\n'));
}

export const AUTO_BLOCK_MS = 120000;
export const AUTO_WAIT_MS = 115000;
export const AUTO_MARGIN = 8000;
export const autoBlocks = (tool, mode) => tool !== 'AskUserQuestion' && mode === 'bypassPermissions';
