#!/usr/bin/env node
// 세션이 슬랙 스레드에 말하는 도구(봇이 올림). 세션은 이것만 쓰고 슬랙 토큰은 만지지 않는다.
//   sc say <스레드> --progress "<한 줄>"      진행(단계가 바뀔 때만, 짧게)
//   sc say <스레드> --result <결과.md> [--image <그림> …]  끝 보고(스레드 안에만, 결과물 링크는 버튼으로, 그림은 그 아래에).
//                                             맡은 세션의 결과는 봇이 받아 두고 지휘자가 pass 하면 올림(지휘자 탭 결과는 바로)
//   sc say <스레드> --question "<글>" [--choice "<안>" …] [--user-share]  사용자에게만 물을 것(알림이 감). 「~할까요?」 한 문장이면 예 · 아니오 단추,
//                                             --choice 를 안마다 주면 고르기 단추(2~5개, 맨 앞이 추천안). 지휘자 탭 질문은 사용자 몫일 때만(아니면 --user-share)
//   sc say <스레드> --note "<글>"              그 밖의 글(「말씀 주시면」 · 「정해 주세요」처럼 답이 필요한 말이 있으면 --question 으로 돌려보냄)
//   sc ask <스레드 | new> --what "<한 줄>" [--cmd "<그대로 실행할 명령>"] [--detail <설명.md>] [--ttl <분>] [--replaces <옛 번호>]
//                                             승인 버튼. 누르면 이 탭에 「[슬랙 지휘 봇] 승인 요청 … 승인」 줄이 옴.
//                                             new: 슬랙 스레드가 없는 탭이 채널에 새 글로 버튼을 띄움(그 글이 이 요청의 스레드)
//                                             지휘자 몫으로 알려진 일(우리가 연 PR 의 설명 · 제목 고치기)이면 카드 대신 지휘자 탭에 감(모르는 명령은 카드)
//   sc ask up <승인 번호>                      지휘자 탭에서만: 지휘자에게 되돌아온 승인 요청을 사용자 카드로 올림
//   sc notify <끝|결정|할 일|위험|답> --text "<첫 줄 한 문장>\n- <해요체 불릿>\n## 자세한 내용\n<기록>" [--item <알림판 번호>] [--from "<세션 탭 이름>"] [--to "<답 전할 곳>"] [--todo "<사용자 할 일, 없으면 없음>"(끝만)] [--detail-file <원문.md>] [--thread <스레드>] [--new]
//     --detail-file: 세션이 Orca 에서 보낸 원문 그대로(8000자 안). 슬랙에는 올리지 않고 지휘자 쪽 스레드 기록 파일에만 둔다(사용자가 슬랙에서 답하면 지휘자가 무엇을 가리키는지 보게)
//   sc notify 끝남 --item <알림판 번호>          알림판 세션: 사용자 몫 항목을 채널에 한 항목 한 글로(답글은 지휘자에게) · 끝난 항목 표시
//   sc take <스레드>                          이 스레드의 답글 · 승인 줄을 이 탭으로 받기(일을 맡은 세션이 먼저 돌림)
//   sc pass <스레드> <글 번호> --as <글.md>   지휘자가 sc show 로 본 질문 · 결과를 지휘자 말로 다시 써서 올림(지휘자 탭에서만)
//   sc goal new --topic "<목표 이름>" [--text "<첫 글>" | --file <글.md>]  지휘자가 목표 하나에 슬랙 스레드 하나를 엶(맡길 세션에 그 번호를 줌)
//   sc goal done <스레드>                     목표가 끝나면 닫음(붙은 탭이 풀림)
//   sc close <스레드> [--check] [--item <번호> …]  Orca 에서 받은 답으로 슬랙의 열린 질문 · 승인 카드 · 알림판 항목을 「처리됨(Orca 에서 답하심)」으로 닫음(승인으로 치지 않음).
//                                              --check 는 닫힐 것만 보여 줌, --item 은 그 항목만 닫음
//   sc show <스레드>                          스레드 상태 보기(받아 둔 결과 글은 올라갈 글 그대로)
//   sc verify <승인 번호 | 받은 글 파일>       봇이 만든 결정 · 파일인지 확인(「맞음」일 때만 따른다). 승인 번호는 승인 줄이 온 뒤 한 번만 「맞음」
//   say · ask · notify · take · pass · goal new 에 --topic "<목표 이름>" 스레드 이름 「프로젝트 - 워크트리 - 목표」의 목표(30자 안). 한 목표 동안 같은 말로, 세부 단계마다 바꾸지 않음(바꾸면 새 스레드)
// 올리기는 봇이 하고, 이 도구는 봇이 받았는지 20초까지 기다려 결과를 찍는다(봇이 1분 넘게 안 돌았으면 3초만).
import { readFileSync, existsSync, lstatSync, realpathSync, statSync, unlinkSync, writeFileSync } from 'node:fs';
import { basename, join, resolve } from 'node:path';
import { P, KEY_FILE, STATE, ensureDirs, writeJson, writeBytes, readJson, jsonFiles, newId, stateRel, ID_RE, TS_RE } from '../bot/lib/store.mjs';
import { checkRequest, cmdHash, decisionOk, readKey, saidOf, showHidden, signed, startsWithAbsCd, textOk } from '../bot/lib/approve.mjs';
import { addSecret, findSecret, findPii, MAX_NOTICE, MAX_DETAIL } from '../bot/lib/text.mjs';
import { todoGaps, sendAwayOf, TODO_SHAPE, userOnlyGap, pastBtn } from '../bot/lib/todo.mjs';
import { stepsGap, stepsOkProblem } from '../bot/lib/steps.mjs';
import { tabListed, ORCA_BIN } from '../bot/lib/orca.mjs';
import { checkImage, imageType, sha256, MAX_IMAGE, MAX_IMAGES } from '../bot/lib/image.mjs';
import { allowOf, checkChoices, checkVoice, guideFor, jargonOf, missingTargets, needsAnswer, slackSendOf, SLACK_SEND_ERR, splitDetail, targetsOf, userShareOf } from '../bot/lib/voice.mjs';
import { LONG_SENTENCE, longSentences } from '../bot/lib/tidy.mjs';
import { etaOf, ETA_ERR } from '../bot/lib/eta.mjs';

export const MAX_BODY = 30000;
const USAGE = `쓰는 법:
  sc say <스레드> --progress "<한 줄>" | --result <결과.md> [--image <그림> …] | --question "<글>" [--choice "<안>" …] [--user-share] [--no-buttons] | --note "<글>"
  sc ask <스레드 | new> --what "<한 줄>" [--cmd "<명령>"] [--detail <설명.md>] [--ttl <분>] [--replaces <옛 번호>]
  sc ask up <승인 번호>            (지휘자 탭에서만: 지휘자에게 되돌아온 승인 요청을 사용자 카드로)
  sc notify <끝|결정|할 일|위험|답> --text "<글>" | --file <글.md> [--item <번호>] [--from "<세션>"] [--to "<답 전할 곳>"] [--todo "<사용자 할 일, 없으면 없음>"(끝만)] [--detail-file <원문.md>] [--thread <스레드>] [--new] [--no-buttons] [--user-share]
  sc notify 끝남 --item <번호>
  sc goal new --topic "<목표 이름>" [--text "<첫 글>" | --file <글.md>]   (지휘자 탭에서만: 목표 하나 = 슬랙 스레드 하나)
  sc goal done <스레드>
  sc take <스레드>                 (봇 기록용: 이 탭이 맡았다고 적음, 슬랙에는 안 올라감. 목표 스레드면 이 탭의 허용 창 · 승인 · 알림판 글이 그 스레드로)
  sc pass <스레드> <글 번호> --as <글.md> [--choice "<안>" …] [--user-share]   (지휘자 탭에서만: sc show 로 본 질문 · 결과를 지휘자 말로 다시 써서 올림)
  sc close <스레드> [--check] [--item <번호> …]   (Orca 에서 받은 답으로 슬랙 쪽 질문 · 카드 · 항목을 닫음, 승인으로 치지 않음. 지휘자 · 알림 탭은 그 스레드에 열린 것 모두라
                                    먼저 --check 로 닫힐 것을 보고, 하나만 닫을 때는 --item <번호>)
  sc show <스레드>
  sc verify <승인 번호 | 받은 글 파일>          (「맞음」일 때만 따름. 승인 번호는 승인 줄이 이 탭에 온 뒤 한 번만 「맞음」, 출력은 자르지 말고 그대로 보기)
  (say · ask · notify · take · pass · goal new) --topic "<목표 이름, 30자 안>"   그 목표 이름이 스레드 제목(종류 말 없이). 한 목표 동안 같은 말(세부 단계마다 바꾸지 않음)
  (say · ask · notify · pass · goal new) --steps-ok "<까닭>"   사용자 할 일 안내 꼴 검사가 헛걸렸을 때만 넘김(까닭은 봇 기록에 남음)
앞으로 끝낼 · 낼 시각을 정해 알리는 말(「끝 예상 20:00」 · 「늦어도 08:00 에 올립니다」 · 「12-14 오후로 미뤄요」 · 「- 내일 오전: 첫 판」)은 say · ask · notify · pass · goal new 모두
  sc · 봇이 올리지 않고 돌려줘요. 시각을 정하지 말고 병행 · 우선순위로 되는 대로 베타에 올리고 결과를 바로 올려요.
  이미 한 일의 시각(「22:19 베타 반영」)은 괜찮고, 사용자가 정한 시각을 되받을 때는 그 사용자 말을 > 줄로 같이 옮겨요
사용자가 직접 할 일을 번호 단계로 쓰면: 단계가 둘 이상이면 단계보다 앞에 전체 그림 줄(「전체 그림: A → B → C」), 첫 단계에 위치(https 주소 · 코드 칸 ·
  「단추 · 메뉴 이름」 · 「위치: …」) · 왜(「왜: 안 하면 어떻게 되는지」), 글 어딘가에 끝나면 남길 말(「끝나면 여기에 「했어」라고만 남겨 주세요」).
  빠지면 sc · 봇이 올리지 않고 빠진 것을 돌려줘요. 둘째 단계 뒤는 이름만 써도, 자세히 써도 돼요
슬랙은 사용자와 지휘자의 1:1 대화: 사용자에게 새 글을 낼 수 있는 탭은 지휘자 탭 · 지휘자 - 알림 탭뿐이에요.
  일 하나 = 스레드 하나: 같은 목표의 글은 처음 연 스레드에 이어 달려요(--thread · --topic · --from 이 같으면). 새 글은 --new 로 새 목표일 때만.
  슬랙에 묻는 것은 사용자 몫만(운영 반영(main · 운영 브랜치 머지, 운영 배포, 운영 DB) · 강제 push · 브랜치 지우기 · 태그 · 남이 연 PR · 돈 · 남에게 나감(슬랙 메시지는 빼고, 그건 묻지도 않음) · 되돌릴 수 없는 삭제 · 규칙 · 설정 · 로그인 · 비밀값 · 기기 조작).
  남에게 가는 슬랙 메시지(DM · 스레드 답글 · 채널 글)는 보내지도 묻지도 않아요: 문안 페이지와 받는 곳까지만 만들고 알림판 「보낼 것: 누구에게 · 무엇 · 링크」 한 번(일하는 탭은 문안 링크와 받는 곳을 결과 글로 지휘자에게). sc ask 카드 · 질문 · 결과 · 알림으로 물으면 봇이 거절해요. 메일처럼 슬랙 밖은 지금처럼 카드.
  기능 브랜치 push · 베타 PR · 베타 브랜치 머지 · 베타 DB 적용은 sc ask 없이 하고 결과의 「대신 정한 것」에 적어요.
  지휘모드에서는 그 밖의 결정 · 허용 · 승인을 지휘자가 정해요. QA 범위 확인(vibe-qa)도 지휘자가 검토해 답해요.
  「결정」 · 「할 일」 알림 · 지휘자 탭 질문이 그 꼴이 아니면 봇이 올리지 않고 지휘자에게 되돌려요(사용자 몫이 맞으면 --user-share).
  다른 탭의 승인 요청도 지휘자 몫으로 알려진 일(우리가 연 PR 의 설명 · 제목 고치기)이면 카드 대신 지휘자 탭에 가요(모르는 명령은 카드, 지휘자가 정해 그 탭에 전하거나 sc ask up <번호>, 30분 안에 못 전하면 카드로).
  답이 필요한 것은 단추로: 「~할까요?」 한 문장은 예 · 아니오, 고를 것은 --choice 를 안마다(맨 앞이 추천안), 알림판 할 일은 「했어요」.
  답 없이 열린 같은 질문 · 같은 승인 카드는 다시 올리지 않아요(조르지 않음, 남은 것은 sc show 로).
  지휘자 탭의 글은 지휘자가 Orca 에서 쓰는 말 그대로 올라가요(말투 · 칸 검사 없음, 비밀값 · 개인정보만 거름).
  다른 탭의 --progress · --note 는 봇 기록에만(지휘자가 sc show 로 봄), --question · --result 는 봇이 받아 두고 지휘자 탭에 한 줄,
  sc notify 는 거부. 사용자 답글 · 단추는 물어본 탭(열린 질문을 낸 탭, 지휘자가 다시 쓴 질문이면 원래 세션 탭, 아니면 열린 승인 카드를 낸 탭,
  「했어요」는 그 할 일을 올린 탭)에 「[슬랙 지휘 봇] [슬랙 사용자 답]」 줄로 가고, 지휘자 · 당번 탭이 물었거나 그 탭이 닫혔으면 지휘자 탭으로. 승인 · 거절 결과는 요청한 탭으로.
  「[슬랙 지휘 봇] [슬랙 사용자 답]」 줄은 sc verify <파일> 이 「맞음」일 때만 사용자 답으로 쳐요. 실행 승인은 아니에요(운영 반영 · 강제 push · 브랜치 지우기 · 태그 · 남이 연 PR · 남에게 나감(슬랙 메시지 빼고)은 승인 단추와 verify 로만).
다른 탭(알림 탭 · 승인 설명)의 사용자가 읽는 글은 비개발자용으로: 첫 줄 굵은 한 문장(해요체), 그 아래 해요체 불릿(칸 이름 머리말 없이, 지휘자 탭 답과 같은 꼴).
  백틱 · 코드 칸 · 7자 넘는 16진수 · 파일 경로 · 확장자 · 명령줄 · 「프로젝트 - 워크트리」 탭 이름 · 알림판 번호 · 「39/39」 꼴 · 동그라미 번호 ·
  장부 말이 보이는 부분에 있으면 봇이 올리지 않고 걸린 줄을 돌려줘요(링크는 됨). 그런 기록은 「## 자세한 내용」 아래로(슬랙엔 안 보이고 지휘자 쪽 기록에만)`;

// 여러 줄 까닭이면 마지막 줄에도 「실패」를 둠(출력을 tail 로 잘라 봐도 실패가 보이게)
function fail(msg, code = 2) {
  console.error(`실패: ${msg}`);
  if (String(msg).includes('\n')) console.error('실패: 위 까닭으로 멈췄어요.');
  process.exit(code);
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function opt(args, k) {
  const i = args.indexOf(k);
  if (i < 0) return undefined;
  if (i + 1 >= args.length) fail(`${k} 뒤에 값이 없음`);
  return args[i + 1];
}
// 여러 번 쓸 수 있는 옵션(--image)
function opts(args, k) {
  const out = [];
  args.forEach((a, i) => {
    if (a !== k) return;
    if (i + 1 >= args.length) fail(`${k} 뒤에 값이 없음`);
    out.push(args[i + 1]);
  });
  return out;
}

// 이 Claude 세션 번호(봇이 같은 세션의 글 · 허용 창 · 승인을 한 목표 스레드로 모음)
const sidOf = () => (/^[\w-]{8,100}$/.test(process.env.CLAUDE_CODE_SESSION_ID || '') ? { session: process.env.CLAUDE_CODE_SESSION_ID } : {});
// 이 세션이 있는 Orca 칸(탭 번호 · 칸 번호). 승인 뒤 손잡이가 바뀌면 봇이 같은 칸을 찾아 승인 줄을 넣음(DESIGN 25)
const paneOf = () => { const v = process.env.ORCA_PANE_KEY || process.env.ORCA_AGENT_PANE || ''; return /^[\w:.-]{16,200}$/.test(v) ? { pane: v } : {}; };
// 스레드 이름의 목표 이름(목표 하나 단위). 한 줄 30자 안, 비밀값 · 개인정보 없이
export const MAX_TOPIC = 30;
function topicOf(args) {
  const t = opt(args, '--topic');
  if (t === undefined) return {};
  const v = String(t).trim();
  if (!v || v.length > MAX_TOPIC || /[\x00-\x1f\x7f\u2028\u2029]/.test(v)) fail(`--topic 은 ${MAX_TOPIC}자 안 한 줄(목표 이름, 예: 「매칭 대시보드 자동화 정리」)`);
  if (findSecret(v)) fail('--topic 에 비밀값 꼴이 있음');
  // 목표 이름은 스레드 · 카드 이름으로 사용자에게 보임: 개발 말이면 봇이 적지 않으니 여기서 알려 줌(작업 끝 검토)
  const j = VOICE && !COND ? jargonOf(v) : [];
  if (j.length) fail(`--topic 에 ${j[0].what} 「${j[0].hit}」이 있어요. 목표 이름은 사용자에게 보이니 쉬운 말로(예: 「매칭 대시보드 자동화 정리」)`);
  const pii = findPii(v);
  if (pii) fail(`--topic 에 개인정보 꼴(${pii})이 있음`);
  return { topic: v };
}

// 결과 글이 전역 결과 보고 꼴(orca-roles.md 지휘모드: 한 줄 결론 → 결과물 → 확인한 것 → 되돌릴 것 → 사용자 할 일 → 남은 위험)에서 빠진 것.
//   막지 않고 알리기만 한다(지휘자가 sc show · sc pass 로 검토)
export function resultGaps(body) {
  const b = String(body || '');
  const first = b.split('\n').map((x) => x.trim()).find(Boolean) || '';
  const out = [];
  if (first.replace(/[#*_`>\s]/g, '').length > 120) out.push(`첫 줄이 한 줄 결론보다 김(${first.length}자, 첫 줄은 결론 한 줄)`);
  // 칸 이름 머리말이 아니라 말로 있으면 됨. 「직접 하실 일」 같은 높임 꼴도 봄
  if (!/확인(?:한|했|함|\s*결과)|시험/.test(b)) out.push('확인한 것이 안 보여요(숫자 · 실제 출력을 불릿으로)');
  if (!/(?:할|하실)\s*(?:일|것)/.test(b)) out.push('직접 하실 일이 안 보여요(없으면 「직접 하실 일은 없어요」 한 줄)');
  if (!/위험|걱정/.test(b)) out.push('남은 걱정이 안 보여요(없으면 「남은 걱정은 없어요」 한 줄)');
  return out;
}

function knownThread(ts) {
  if (!TS_RE.test(ts || '')) fail(`스레드 번호 꼴이 아님(예: 1732412345.123456): ${String(ts).slice(0, 30)}`);
  const bot = readJson(P.bot(), {});
  const t = bot?.threads?.[ts];
  if (!t) fail(`봇이 모르는 스레드(${ts}). 슬랙에서 받은 파일의 스레드 번호를 쓰세요.`);
  return t;
}

addSecret(readKey(KEY_FILE()) || '');
function checkBody(body, what) {
  if (!body || !body.trim()) fail(`${what}이 비었음`);
  if (body.length > MAX_BODY) fail(`${what}이 ${MAX_BODY}자를 넘음(${body.length}자). 줄이고 긴 내용은 아티팩트 링크로.`);
  const sec = findSecret(body);
  if (sec) fail(`${what}에 비밀값(토큰 · 키) 꼴 「${sec}」이 있어 올리지 않음. 지우고 다시.`);
}

// 사용자가 읽는 글의 말투 · 꼴 검사(DESIGN 13).
//   어긋나면 올리지 않고 고칠 줄과 쓰는 법을 보인다(세션이 고쳐 다시 냄). 진행 · 그 밖의 글은 알리기만.
//   SC_VOICE_CHECK=0 은 시험 전용(옛 꼴 글로 다른 기능을 보는 시험)
const VOICE = process.env.SC_VOICE_CHECK !== '0';
// 지휘자 탭의 글은 지휘자가 Orca 에서 사용자에게 쓰는 말 그대로:
//   말투 · 꼴 · 결과 칸 검사를 하지 않음. 비밀값 · 손님 개인정보(그림 글자 포함) 거르기는 그대로. 봇이 1분마다 적는 지휘자 탭 목록(bot.json conductors)으로 보고, 봇도 글마다 다시 봄
const COND = (() => {
  const tab = process.env.ORCA_TERMINAL_HANDLE || '';
  const c = readJson(P.bot(), {})?.conductors;
  return !!tab && !!c && typeof c === 'object' && Object.hasOwn(c, tab);
})();
function voice(text, kind, what, { warnOnly = false, first = true, allow = [] } = {}) {
  if (!VOICE || COND) return;
  const { block, warn } = checkVoice(text, { kind, first, allow });
  for (const w of warn) console.error(`알림: ${what}: ${w}`);
  if (!block.length) return;
  const list = block.map((x) => `- ${x}`).join('\n');
  if (warnOnly) return console.error(`알림: ${what}이 사용자(비개발자)가 읽기 어려운 꼴이에요. 다음부터 고쳐 주세요.\n${list}`);
  fail(`${what}이 사용자(비개발자)가 읽기 어려운 꼴이라 올리지 않았어요. 고쳐서 다시 내 주세요.\n${list}\n\n${guideFor(kind)}`);
}

// 읽기 좋게 끊어 쓰기: 봇이 올릴 때 공백만 고쳐(한 줄 한 문장 · 덩어리 사이 빈 줄)
//   올리므로, 그것으로도 안 풀리는 너무 긴 한 문장만 돌려준다(글을 대신 고치지 않음). 지휘자 탭 글도 봄. 「## 자세한 내용」 아래 · 코드 · 표 · 주소는 안 봄
const FORM = process.env.SC_FORM_CHECK !== '0';
function form(text, what) {
  if (!FORM || !text) return;
  const hits = longSentences(splitDetail(text).main);
  if (hits.length) fail(`${what}에 한 문장이 ${LONG_SENTENCE}자를 넘어 슬랙에서 읽기 어려워 올리지 않았어요. 내용은 그대로 두고 문장을 나눠 다시 내 주세요.\n${hits.map((h) => `- ${h}`).join('\n')}`);
}

// 받는 그대로 따라 할 수 있는 꼴(todo.mjs).
//   할 일은 어디서 · 무엇을 · 「제가 대신 못 하는 까닭」 · 명령 칸까지, 다른 글은 「지휘자 탭에서 찾아」 꼴만 막음. 지휘자 탭 글도 봄. 봇도 알림판 글을 다시 봄
//   SC_FOLLOW_CHECK=0 은 시험 전용(옛 꼴 할 일로 다른 기능을 보는 시험)
function followGate(text, kind, what, { buttons = true, choices = [], stepsOk = '' } = {}) {
  if (process.env.SC_FOLLOW_CHECK === '0') return;
  // 지휘자가 사용자에게 무엇을 해 달라는 질문(다시 쓴 질문 포함)은 「사용자만: <까닭>」 줄이 있어야. 다른 탭 질문은 지휘자가 다시 쓸 때 봄
  if (kind === 'question' && COND) {
    const g = userOnlyGap(text, { kind: 'question', buttons: choices || [] });
    if (g) fail(`${what}: ${g}. 아무것도 올리지 않았어요`);
  }
  if (kind === '할 일') {
    const gaps = todoGaps(text, { cond: COND, buttons, stepsOk: !!stepsOk });
    if (gaps.length) fail(`${what}이 받는 그대로 따라 할 수 있는 꼴이 아니라 올리지 않았어요. 고쳐서 다시 내 주세요.\n${gaps.map((g) => `- ${g.replace(/\n/gu, '\n  ')}`).join('\n')}\n\n할 일 꼴(코드 칸은 할 일에서만 「붙여 넣을 명령」 칸, 봇이 바로 아래에 명령만 든 글로 한 번 더 올려요):\n${TODO_SHAPE}`);
    return;
  }
  const away = sendAwayOf(text, { cond: COND });
  if (away) fail(`${what}에 「${away}」: 다른 곳에서 찾게 하는 말이에요. 사용자는 슬랙만 보고 해요. 할 일과 붙여 넣을 명령은 글 안에 다 넣어 주세요(명령이 필요한 사용자 일은 「할 일」 알림으로, 코드 칸에 명령)`);
  if (!stepsOk) stepsGate(text, what, { kind, cond: COND, doneButton: (choices || []).some(pastBtn), buttons: choices || [] });
}
const stepsOkSaid = (what, stepsOk, where = '봇 기록') => {
  if (stepsOk && process.env.SC_FOLLOW_CHECK !== '0') console.error(`알림: ${what}의 할 일 안내 꼴 검사(전체 그림 → 한 단계씩)를 넘겼어요(--steps-ok 「${stepsOk}」). ${where}에 남아요`);
};
// 사용자가 직접 할 일 안내 꼴(쓰는 쪽 기억에만 맡기지 않고 봇이 잡음,
//   steps.mjs): 글 속 사용자 할 일 번호 단계에 전체 그림 · 첫 단계 위치 · 왜 · 끝나면 남길 말이 있어야 올림. 헛걸림이면 --steps-ok "<까닭>"(봇 기록에 남음)
function stepsGate(text, what, opts) {
  if (process.env.SC_FOLLOW_CHECK === '0') return;
  const g = stepsGap(text, opts);
  if (g) fail(`${what}: ${g}`);
}
// --steps-ok "<까닭>": 100자 안 한 줄, 비밀값 · 개인정보 꼴 없이
// 답 · 승인을 이 탭으로 받는 명령(ask · take · say --question)은 이 탭 번호가 지금 Orca 목록에 있어야 냄(지휘자 12-06).
//   연결이 끊겼다 이어지면 Orca 는 탭에 새 번호를 주는데 세션은 옛 번호를 들고 있어, 봇이 그 탭을 닫힌 탭으로 보고 승인 · 답을 못 전함
//   (실제로 승인 줄 하나가 그렇게 사라짐). 목록을 못 읽을 때도 줄을 못 전하니 실패.
//   탭 번호가 없으면 안 봄(그 질문의 답은 처음부터 지휘자에게 감). ask up 은 지휘자 탭이 요청한 탭(other)을 봄.
//   Orca 명령은 봇과 같은 것: SC_ORCA_BIN, 없으면 설치 때 적은 state/orca-path(Orca 를 다른 곳에 깐 맥 · 윈도우, 작업 끝 검토 12-06)
function orcaBin() {
  if (process.env.SC_ORCA_BIN) return ORCA_BIN;
  try {
    const o = readFileSync(join(STATE(), 'orca-path'), 'utf8').trim();
    if (o && existsSync(o)) return o;
  } catch {}
  return ORCA_BIN;
}
// 손잡이가 목록에 없어도 같은 터미널이 꼭 하나면 통과(연결이 끊겼다 이어져 주인 없는 탭이 된 것 DESIGN 26): 이 탭이면 세션 환경의
//   칸 값, other 면 그 요청에 적힌 터미널 번호 · 칸 값으로 찾음. 돌려주는 것은 찾은 탭의 터미널 번호({ pty }): 기록에 적어 두면 봇이
//   손잡이가 또 바뀌어도 그 터미널의 지금 손잡이로 답 · 승인을 넣음. 둘 이상 · 못 찾음이면 예전처럼 실패
async function liveTab(what, other = '', { ptys = [], panes = [] } = {}) {
  const tab = other || process.env.ORCA_TERMINAL_HANDLE || '';
  if (!tab) return {};
  let r = await tabListed(tab, { bin: orcaBin(), ptys, panes: other ? panes : [paneOf().pane] });
  // 주인 없는 지휘자 탭인데 봇이 지휘자로 알아보지 못하면(봇이 보통 탭일 때 그 터미널을 못 봄) 예전처럼 실패: 내면 봇이 다른 탭 글로 받아
  //   지휘자의 넘기기가 막혀 질문이 조용히 멈춤(작업 끝 검토). 봇이 적는 지금 지휘자 탭의 터미널 번호(bot.json condPtys)와 견줌
  const condPtys = readJson(P.bot(), {})?.condPtys;
  if (r.ok && r.via === 'pty' && !other && !COND && Array.isArray(condPtys) && condPtys.includes(r.pty)) r = { ok: false, state: 'closed', why: '지휘자 탭인데 봇이 아직 알아보지 못함' };
  if (r.ok) return r.pty ? { pty: r.pty } : {};
  const why = r.why && r.state !== 'error' ? `(${r.why})` : '';
  if (other && r.state !== 'error') fail(`${what}: 요청한 탭(${tab.slice(0, 14)}…)이 지금 Orca 목록에 없어요${why}(연결이 끊겼다 이어지며 탭 번호가 바뀌었을 수 있음). 카드로 올려도 승인 줄이 그 탭에 가지 않아 올리지 않았어요. 그 세션에 탭 다시 열기(같은 대화로 claude --resume)를 하고 승인 요청을 다시 내게 해 주세요`);
  // Orca 를 못 찾음(Orca 없는 컴퓨터 · 꺼 둠 · 목록을 못 읽음)과 탭만 목록에 없음은 할 일이 달라 안내를 가름(세팅 키트 검토)
  if (r.state === 'error') fail(`${what}: Orca 를 찾지 못해 이 탭에 답을 전할 수 있는지 몰라요(${String(r.why || 'Orca 탭 목록을 읽지 못함').trim().slice(0, 120)}). 아무것도 올리지 않았어요. Orca 가 켜져 있는지 보고, 켰으면 이 탭에서 다시 해 주세요. Orca 없이 쓰는 컴퓨터면 슬랙 지휘 봇은 쓰지 않아요`);
  fail(`${what}: 이 탭 번호(${tab.slice(0, 14)}…)가 Orca 목록에 없어요${why}. 연결이 끊겼다 이어지며 탭 번호가 바뀌었을 수 있고, 이대로 내면 승인 · 답이 이 탭에 오지 못해요. 아무것도 올리지 않았어요. 지휘자에게 이 탭 다시 열기(같은 대화로 claude --resume)를 부탁하세요(지휘자 탭이면 사용자에게)`);
}
function stepsOkOf(args) {
  const v = opt(args, '--steps-ok');
  if (v === undefined) return '';
  const p = stepsOkProblem(v);
  if (p) fail(p);
  if (findSecret(v) || findPii(v)) fail('--steps-ok 까닭에 비밀값 · 개인정보 꼴이 있어 올리지 않음');
  return v.trim();
}

// 봇이 도는지: 워커가 나가는 칸을 볼 때마다(3초) state/beat 를 고쳐 쓴다. 1분 넘게 그대로면 꺼졌거나 켜졌다 죽기를 되풀이하는 것으로 보고
//   3초만 기다린다(알림판 항목마다 20초씩 막히던 것, 키트 시험). 글은 나가는 칸에 남아 봇이 다시 돌면 올라감
const BEAT_MS = 60000;
const workerAlive = () => {
  try { return Date.now() - statSync(P.beat()).mtimeMs < BEAT_MS; } catch { return false; }
};
let waitWhy = '';
async function waitFor(check, ms = Number(process.env.SC_WAIT_MS || 20000)) {
  const start = Date.now();
  waitWhy = `봇이 ${ms / 1000}초 안에 안 받음`;
  while (Date.now() - start < ms) {
    const r = check();
    if (r) return r;
    if (Date.now() - start >= Math.min(3000, ms) && !workerAlive()) {
      waitWhy = '봇이 1분 넘게 응답이 없음, 꺼졌거나 켜졌다 꺼지기를 되풀이함, 점검은 run.sh --check';
      return null;
    }
    await sleep(500);
  }
  return null;
}

// 봇이 늦게 받을 수 있는 글(말 · 알림판 · 승인 요청): 기다림을 끝낼 때(20초, 봇이 꺼졌으면 3초) 표시를 남기고 한 번 더 본다.
//   봇은 결과 파일을 쓴 뒤 이 표시가 있을 때만 보낸 탭에 「늦게 막힘」 줄을 넣는다(시간으로 짐작하면 봇이 꺼졌을 때 3~15초 사이에 막힌 글이
//   어디에도 안 알려지고, 15~20초 사이면 두 번 알려 승인 요청이 둘 갈 수 있었음, 둘째 검토). 표시를 쓴 뒤 보고 봇은 쓴 뒤 보니 둘 중 하나는 꼭 앎
async function waitItem(id, check) {
  const r = await waitFor(check);
  if (r) return r;
  const mark = join(P.waitEnded(), id);
  try { writeFileSync(mark, `${Date.now()}\n`, { mode: 0o600 }); } catch {}
  const late = check();
  if (late) try { unlinkSync(mark); } catch {}
  return late;
}

// 고르기 안(--choice, 안마다 한 번, 맨 앞이 지휘자 추천안). 질문에만
function choicesOf(args, ok) {
  const list = opts(args, '--choice');
  if (!list.length) return null;
  if (!ok) fail('--choice 는 질문(--question · 질문 글의 pass)에만');
  const e = checkChoices(list);
  if (e) fail(e);
  for (const c of list) if (findSecret(c)) fail('고르기 안에 비밀값 꼴이 있음');
  return list.map((c) => c.trim());
}
// 남에게 가는 슬랙 메시지는 승인 카드 · 질문 · 결과 · 메모 · 알림으로 묻지 않음(--user-share 여도). 봇도 올리기 전에 다시 봄.
//   안내는 지휘자 · 알림 탭이면 알림판 「보낼 것」, 일하는 탭이면 결과 글로 지휘자에게(알림판 글은 지휘자 · 알림 탭만 내니 notify 는 늘 hub)
function slackGate(o, hub = COND) {
  const hit = slackSendOf(o);
  if (hit) fail(SLACK_SEND_ERR(hit, { hub }));
}
// 앞으로 끝낼 · 낼 시각을 스스로 정해 알리는 글은 올리지 않음(DESIGN 28).
//   say 모든 종류 · notify · pass · ask(무엇을 · 설명) · goal 첫 글. 봇도 올리기 전에 다시 봄. 사용자가 정한 시각은 그 말을 > 줄로 옮기면 통과
function etaGate(text) {
  const hit = etaOf(text);
  if (hit) fail(ETA_ERR(hit));
}
// 지휘자 탭 질문은 사용자 몫일 때만. 봇도 같은 문을 다시 봄
function shareGate(body, args) {
  if (args.includes('--user-share') || userShareOf(body)) return;
  fail('사용자 몫(운영 반영 · 강제 push · 브랜치 지우기 · 태그 · 남이 연 PR · 돈 · 남에게 나감(슬랙 메시지 빼고) · 되돌릴 수 없는 삭제 · 규칙 · 설정 · 로그인 · 비밀값 · 기기 조작) 질문 꼴이 아니라 올리지 않았어요. 지휘모드에서는 지휘자가 정해서 진행해요(QA 범위 확인도 지휘자가 검토해 답해요). 사용자만 정할 수 있는 것이 맞으면 --user-share 를 붙여 다시 내세요');
}

async function say(ts, args) {
  knownThread(ts);
  const sorts = ['--progress', '--result', '--question', '--note'].filter((k) => args.includes(k));
  if (sorts.length !== 1) fail('--progress · --result · --question · --note 중 하나만');
  const sort = sorts[0].slice(2);
  let body = opt(args, sorts[0]);
  if (sort === 'result') {
    // 파일 대신 글을 넣으면 글을 되풀이해 찍지 않고 한 줄로 실패(글 끝만 보고 올라간 줄 알지 않게, 지휘자: 두 번 쳐도 어디에도 안 남음)
    if (!existsSync(body)) {
      const text = /\n/.test(body) || body.length > 200 || (/\s/.test(body) && !/\.(?:md|txt|markdown)$/i.test(body));
      fail(text
        ? `--result 에는 결과 파일 경로를 줘야 해요. 글(${body.split('\n').length}줄 · ${body.length}자)이 와서 아무것도 올리지 않았어요. 글을 파일로 저장한 뒤 sc say ${ts} --result <그 파일> 로 다시 내 주세요`
        : `결과 파일이 없음: ${body}. 아무것도 올리지 않았어요`);
    }
    body = readFileSync(body, 'utf8');
  }
  // 글 칸에 파일 경로만 넣으면 슬랙에 경로 글자가 올라감. 결과 글만 파일을 받음
  if (sort !== 'result' && /^[/~][^\s]*\.(?:md|txt|markdown)$/i.test(body.trim())) fail(`글 대신 파일 경로예요, 내용을 넣으세요(--${sort} 는 글을 받아요. 파일로 내는 것은 결과 글 --result <파일> 뿐이에요). 아무것도 올리지 않았어요`);
  if (sort === 'progress' && (body.length > 300 || /\n/.test(body))) fail('진행은 300자 안 한 줄');
  const choices = choicesOf(args, sort === 'question');
  // 답이 필요한 말은 메모가 아니라 질문으로(「말씀 주시면」 · 「예 · 아니오로」 · 「정해 주세요」 같은 말이 있으면 --question 으로, 말투는 안 봄)
  if (sort === 'note') {
    const hit = needsAnswer(body);
    if (hit) fail(`글에 답이 필요한 말 「${hit}」이 있어요. 메모가 아니라 질문(--question, 고를 것이면 --choice 를 안마다)으로 내 주세요. 답을 놓치지 않게 단추가 붙어요. 지휘자가 정할 수 있는 것이면 정해서 진행하고 메모로는 알리기만 해요. 아무것도 올리지 않았어요`);
  }
  // 지휘자 탭 글은 「## 자세한 내용」까지 슬랙에 보여 글 전체를 봄. 일하는 탭 메모 · 진행은 슬랙에 안 올라감
  if (sort === 'question' || sort === 'result' || (sort === 'note' && COND)) slackGate({ text: COND ? body : splitDetail(body).main, ask: true, choices: choices || [] });
  if (sort === 'question' && COND) shareGate(body, args);
  etaGate(body);
  checkBody(body, sort === 'result' ? '결과 글' : '글');
  form(body, sort === 'result' ? '결과 글' : sort === 'question' ? '질문' : '글');
  const topic = topicOf(args);
  if (sort === 'result' && !COND) for (const w of resultGaps(body)) console.error(`알림: 결과 글에 ${w}`);
  const stepsOk = stepsOkOf(args);
  if (sort === 'result' || sort === 'question') followGate(body, sort, sort === 'result' ? '결과 글' : '질문', { choices: choicesOf(args, sort === 'question') || [], stepsOk });
  // 지휘자 탭 메모는 슬랙에 올라감: 할 일 안내 꼴도 봄
  if (sort === 'note' && COND && !stepsOk) stepsGate(body, '글', { kind: 'note', cond: COND });
  if (sort === 'result') voice(body, '끝', '결과 글');
  else if (sort === 'question') voice(body, '질문', '질문');
  else voice(body, '진행', sort === 'progress' ? '진행 글' : '글', { warnOnly: true });
  const id = newId();
  const images = await takeImages(id, opts(args, '--image'), sort);
  ensureDirs();
  const file = join(P.outbox(), `${Date.now()}-${id}.json`);
  const live = sort === 'question' ? { ...paneOf(), ...(await liveTab('질문')) } : {};
  if (sort !== 'progress' && sort !== 'note' || COND) stepsOkSaid(sort === 'result' ? '결과 글' : sort === 'question' ? '질문' : '글', stepsOk);
  writeJson(file, { id, kind: 'say', sort, thread: ts, body, ...live, ...(images ? { images } : {}), ...(args.includes('--no-buttons') ? { buttons: false } : {}), ...(choices ? { choices } : {}), ...(sort === 'question' && args.includes('--user-share') ? { userShare: true } : {}), ...(stepsOk ? { stepsOk } : {}), ...topic, ...sidOf(), tab: process.env.ORCA_TERMINAL_HANDLE || '', cwd: process.cwd(), created: Date.now() });
  const r = await waitItem(id, () => readJson(join(P.outboxDone(), `${id}.json`)) || readJson(join(P.outboxFailed(), `${id}.json`)) || (readJson(file)?.held ? { held: true } : null));
  const word = sort === 'result' ? '결과' : '질문';
  if (!r && (sort === 'result' || sort === 'question')) return console.log(`대기열에 둠(${waitWhy}): ${id}. 지휘자 탭이 아닌 곳의 ${word} 글은 봇이 받아 두고 지휘자 탭에 알려요(지휘자는 sc show ${ts} 로 보고 지휘자 말로 다시 써서 sc pass ${ts} ${id} --as <글> 로 올림)`);
  if (!r) return console.log(`대기열에 둠(${waitWhy}, 봇이 다시 돌면 반영): ${id}`);
  if (r.held) return console.log(`받아 둠: ${word} 글은 지휘자를 거쳐 사용자에게 가요. 봇이 지휘자 탭에 알렸어요(지휘자는 sc show ${ts} 로 보고 지휘자 말로 다시 써서 sc pass ${ts} ${id} --as <글> 로 올림. 고쳐서 다시 내면 마지막 것만 남음): ${id}`);
  if (r.error) fail(`봇이 올리지 못함: ${r.error}`, 1);
  if (r.quiet) return console.log(`봇 기록에만 남김(슬랙에는 안 올림, 지휘자가 sc show ${ts} 로 봄): ${id}`);
  console.log(`슬랙에 올림(${sort}${images ? `, 이미지 ${images.length}장` : ''}): ${r.link || id}`);
}

// 결과 이미지: 그림 파일인지 · 크기 · 그림 속 손님 개인정보(맥 내장 글자 읽기)를 보고, 통과한 것만 봇 상태 폴더 files/ 에 복사한다.
//   워커가 올리기 전에 같은 확인을 다시 한다(이 도구를 거치지 않은 파일도 막게).
async function takeImages(id, paths, sort) {
  if (!paths.length) return null;
  if (sort !== 'result') fail('이미지는 결과 글(--result)에만 붙일 수 있음');
  if (paths.length > MAX_IMAGES) fail(`이미지는 한 번에 ${MAX_IMAGES}장까지`);
  const got = [];
  for (const p of paths) {
    let st;
    try { st = statSync(p); } catch { fail(`이미지 파일이 없음: ${p}`); }
    if (!st.isFile()) fail(`파일이 아님: ${p}`);
    if (st.size > MAX_IMAGE) fail(`「${basename(p)}」: ${MAX_IMAGE / 1048576}MB 를 넘음`);
    const bytes = readFileSync(p);
    const type = imageType(bytes);
    if (!type) fail(`「${basename(p)}」: 받지 않는 파일(png · jpg 그림만, 움직이는 그림 · gif · webp 는 안 됨)`);
    const bad = await checkImage(p, bytes, { name: basename(p) });
    if (bad) fail(bad);
    got.push({ p, bytes, type });
  }
  ensureDirs();
  return got.map(({ p, bytes, type }, i) => {
    const dest = join(P.files(), `${id}-${i + 1}.${type}`);
    writeBytes(dest, bytes);
    return { name: basename(p).normalize('NFC').slice(-80), path: dest, sha: sha256(bytes), size: bytes.length, type };
  });
}

// 알림판 세션이 사용자 몫 항목을 슬랙 채널에도 올린다(한 항목 한 글, 멘션으로 폰 알림). 그 글 답글은 지휘자에게 간다.
const NOTICE = { 끝: '끝', 결과: '끝', 결정: '결정', '할 일': '할 일', 할일: '할 일', 위험: '위험', 경고: '위험', 답: '답', 끝남: '끝남', 처리됨: '끝남' };
const NO_TODO = /^(없음|없어요|없습니다|없다)[.。]?$/;
// 글의 「할 것: …」 줄(워커 bot/worker.mjs 의 TODO_LINE 과 같은 꼴: 줄 앞에서 시작, 불릿 · 굵게 · 전각 콜론)
const TODO_LINE = /^[ \t\u00a0]*(?:(?:>|&gt;)[ \t\u00a0]*)*(?:#{1,6}[ \t\u00a0]+)?(?:(?:[-*•+]|\d{1,3}[.)])[ \t\u00a0]*)?(?:\[[ xX]?\][ \t\u00a0]*)?[*_]{0,2}할[ \t\u00a0]*것[*_]{0,2}[ \t\u00a0]*[:：][*_]{0,2}[ \t\u00a0]*(.*)$/gm;
async function notify(kindArg, args) {
  const kind = NOTICE[String(kindArg || '').trim()];
  if (!kind) fail('종류는 결과(=끝) · 결정 · 할 일 · 위험 · 답 · 처리됨(=끝남) 중 하나');
  const item = opt(args, '--item');
  if (item !== undefined && !/^\d{1,6}$/.test(item)) fail('--item 은 알림판 번호(숫자)');
  const o = { id: newId(), kind: 'notice', notice: kind, ...(item ? { item } : {}), ...topicOf(args), tab: process.env.ORCA_TERMINAL_HANDLE || '', cwd: process.cwd(), created: Date.now() };
  if (kind === '끝남') {
    if (!item) fail('끝남은 --item <알림판 번호> 로');
  } else {
    const file = opt(args, '--file');
    let text = opt(args, '--text');
    if (file !== undefined) {
      if (!existsSync(file)) fail(`글 파일이 없음: ${file}`);
      text = readFileSync(file, 'utf8');
    }
    text = String(text ?? '').trim();
    if (!text) fail(`--text 나 --file 로 글을 넣으세요.\n${guideFor(kind)}`);
    if (text.length > MAX_NOTICE) fail(`알림판 글은 ${MAX_NOTICE}자 안(${text.length}자). 짧게, 자세한 것은 그 탭에`);
    const sec = findSecret(text);
    if (sec) fail(`글에 비밀값 꼴 「${sec}」이 있어 올리지 않음`);
    const pii = findPii(text);
    if (pii) fail(`글에 개인정보 꼴(${pii})이 있어 올리지 않음`);
    slackGate({ text, ask: true }, true); // 말투 안내보다 먼저(할 것 줄을 붙인 뒤에도 한 번 더 봄)
    etaGate(text);
    voice(text, kind, '알림판 글');
    form(text, '알림판 글');
    const stepsOk = stepsOkOf(args);
    if (stepsOk) o.stepsOk = stepsOk;
    followGate(text, kind, '알림판 글', { buttons: !args.includes('--no-buttons'), stepsOk });
    for (const k of ['--from', '--to']) {
      const v = opt(args, k);
      if (v === undefined) continue;
      if (v.length > 60 || /[\r\n]/.test(v)) fail(`${k} 는 60자 안 한 줄`);
      o[k.slice(2)] = v.trim();
    }
    const th = opt(args, '--thread');
    if (th !== undefined) {
      if (!TS_RE.test(th)) fail(`--thread 꼴이 아님(예: 1732412345.123456): ${th.slice(0, 30)}`);
      o.thread = th;
    }
    if (args.includes('--new')) o.force = true;
    // 결정 글의 「예」 · 「아니오」 단추는 첫 줄이 「~할까요?」 한 문장일 때 봇이 붙임. 묶은 결정처럼 예 하나로 안 정해지면 끔
    if (args.includes('--no-buttons')) o.buttons = false;
    // 사용자 몫(push · 머지 · 배포 · 돈 · 남에게 나감(슬랙 메시지 빼고) · 되돌릴 수 없는 삭제 · 규칙 · 설정 · 로그인 · 비밀값 · 기기 조작) 결정 · 할 일 · 위험이라고 낸 쪽이 밝힘.
    //   없으면 봇이 글 꼴로 가르고, 그 꼴이 아니면 올리지 않고 지휘자에게 되돌림(할 일 · 위험은 지휘자)
    if (args.includes('--user-share')) {
      if (!['결정', '할 일', '위험'].includes(kind)) fail('--user-share 는 결정 · 할 일 · 위험에만');
      o.userShare = true;
    }
    // 끝의 사용자 할 일(알림판 「할 것: <이름만, 없으면 없음>」 칸): 봇이 하루 넘게 못 올렸을 때 할 일 없는 끝만 버리는 데 씀(지휘자 검토).
    //   할 일이 있는데 글에 「할 것」 줄이 없으면 글 끝에 붙임
    //   빈 값(--todo "$TODO" 의 빈 변수)은 모름으로 둠. 글의 「할 것」 줄과 어긋나면 막음(한쪽만 「없음」이면 하루 뒤 버릴지 판단이 갈림, 검토)
    const todo = opt(args, '--todo');
    if (todo !== undefined) {
      if (kind !== '끝') fail('--todo 는 끝에만(결정 · 할 일은 그 자체가 사용자 몫)');
      if (todo.length > 100 || /[\r\n]/.test(todo)) fail('--todo 는 100자 안 한 줄');
      if (findSecret(todo) || findPii(todo)) fail('--todo 에 비밀값 · 개인정보 꼴이 있어 올리지 않음');
      const t = todo.trim();
      if (t) {
        const none = (x) => NO_TODO.test(String(x).replace(/[*_`]/g, '').trim());
        // 「할 것」 줄은 사용자에게 보이는 위쪽에서만 셈(「## 자세한 내용」 아래는 작은 칸이라 놓침, 검토)
        const { main: m0, detail: d0, has } = splitDetail(text);
        const lines = [...m0.matchAll(TODO_LINE)].map((m) => m[1]);
        //   막는 것은 「--todo 는 할 일인데 글은 할 것: 없음」 하나(사용자가 슬랙에서 「없음」만 보고 놓침).
        //   반대(--todo 없음 + 글에 할 일 · 부연)는 워커가 안 버리는 쪽이라 그대로 올림(둘째 검토)
        if (!none(t) && lines.length && lines.every((x) => none(x))) fail(`--todo 「${t}」인데 글의 「할 것:」 줄은 없음. 둘을 맞춰 다시`);
        o.todo = t;
        // 「## 자세한 내용」이 있으면 그 위에(작은 글씨 칸에 숨지 않게)
        if (!none(t) && !lines.length) text = has ? `${m0}\n- 할 것: ${t}\n\n## 자세한 내용\n${d0}` : `${text}\n- 할 것: ${t}`;
        if (text.length > MAX_NOTICE) fail(`알림판 글은 ${MAX_NOTICE}자 안(할 것 줄을 붙여 ${text.length}자). 짧게, 자세한 것은 원문 칸 --detail-file 로`);
      }
    }
    // 「슬랙에 보낼까요」는 알림판 글로도 내지 않음. 「할 것」 줄을 붙인 뒤, 「## 자세한 내용」 아래까지(슬랙에 보임) 봄.
    //   할 일 「보낼 것: 누구에게 · 무엇 · 링크」 줄은 판정이 자리로 안 셈
    slackGate({ text, ask: true }, true);
    etaGate(text); // 「할 것」 줄(--todo)에 시각을 정한 말도
    o.text = text;
    const df = opt(args, '--detail-file');
    if (df !== undefined) {
      if (!existsSync(df)) fail(`원문 파일이 없음: ${df}`);
      const detail = readFileSync(df, 'utf8').trim();
      if (!detail) fail('원문 파일이 비었음');
      if (detail.length > MAX_DETAIL) fail(`원문은 ${MAX_DETAIL}자 안(${detail.length}자). 더 길면 앞의 요점만 두고 나머지는 아티팩트 링크로`);
      const ds = findSecret(detail);
      if (ds) fail(`원문에 비밀값 꼴 「${ds}」이 있어 올리지 않음`);
      const dp = findPii(detail);
      if (dp) fail(`원문에 개인정보 꼴(${dp})이 있어 올리지 않음`);
      o.detail = detail;
    }
  }
  ensureDirs();
  stepsOkSaid('알림판 글', o.stepsOk || '');
  writeJson(join(P.outbox(), `${Date.now()}-${o.id}.json`), o);
  const r = await waitItem(o.id, () => readJson(join(P.outboxDone(), `${o.id}.json`)) || readJson(join(P.outboxFailed(), `${o.id}.json`)));
  if (!r) return console.log(`대기열에 둠(${waitWhy}, 봇이 다시 돌면 올림): ${o.id}`);
  if (r.error) fail(`봇이 올리지 못함: ${r.error}`, 1);
  if (r.skipped) return console.log(`안 올림(두 번 올리지 않음): ${r.skipped}`);
  if (r.bundled) return console.log(`모아서 올림: 10분 안에 알림이 셋을 넘어 이 글은 곧 한 글(「새 알림 N개」)로 묶여 올라가요: ${o.id}`);
  if (kind === '끝남') return console.log(`알림판 ${item}번 슬랙 글에 「처리됨」을 붙임: ${r.link || r.thread}`);
  if (r.joined) return console.log(`같은 일 스레드에 이어 달았어요(${kind}${item ? `, 알림판 ${item}번` : ''}): ${r.link || ''} 스레드 ${r.thread}. 새 목표면 --new 로 새 글`);
  console.log(`슬랙에 올림(${kind}${item ? `, 알림판 ${item}번` : ''}): ${r.link || ''} 스레드 ${r.thread}\n이 글 답글은 지휘자에게 가요. 이 항목이 push · 머지 · 배포 승인이면 그 탭이 이 스레드에 승인 버튼을 띄울 수 있어요: sc ask ${r.thread} --what "<한 줄>" --cmd "<명령>"`);
}

// 지휘자에게 되돌아온 승인 요청을 사용자 카드로(지휘자 탭에서만, 봇이 지휘자 탭인지 다시 봄)
async function askUp(rid) {
  if (!ID_RE.test(rid || '')) fail('sc ask up 다음에는 승인 요청 번호(10자리)를 써 주세요');
  const tab = process.env.ORCA_TERMINAL_HANDLE || '';
  if (!tab || !COND) fail('지휘자 탭에서만 올릴 수 있어요');
  const q = readJson(join(P.requests(), `${rid}.json`));
  if (!q || q.status !== 'pending') fail(`승인 요청 ${rid} 은 열려 있지 않음(이미 끝났거나 없는 번호)`);
  if (q.cardTs) fail(`승인 요청 ${rid} 은 이미 카드로 올라가 있어요`);
  await liveTab('카드로 올리기', q.tab || '', { ptys: [q.pty], panes: [q.pane] });
  ensureDirs();
  const id = newId();
  writeJson(join(P.outbox(), `${Date.now()}-${id}.json`), { id, kind: 'askup', rid, tab, created: Date.now(), ...sidOf() });
  const d = await waitItem(id, () => readJson(join(P.outboxDone(), `${id}.json`)) || readJson(join(P.outboxFailed(), `${id}.json`)));
  if (!d) return console.log(`대기열에 둠(${waitWhy}, 봇이 다시 돌면 카드로): 승인 요청 ${rid}`);
  if (d.error) fail(`봇이 올리지 않음: ${d.error}`, 1);
  const c = await waitFor(() => { const cur = readJson(join(P.requests(), `${rid}.json`)) || readJson(join(P.requestsDone(), `${rid}.json`)); return cur && (cur.cardTs || cur.error || cur.status !== 'pending') ? cur : null; });
  if (c?.cardTs) return console.log(`승인 요청 ${rid} 을 사용자 카드로 올렸어요. 누르면 요청한 탭에 승인 줄이 가요.`);
  console.log(`승인 요청 ${rid} 을 카드로 올리라고 봇에 넘겼어요(${c?.error ? `봇 오류: ${c.error}` : '카드가 아직 안 보임'}).`);
}

export const ASK_TTL_MIN = 12 * 60;
// 명령 없는 승인 카드가 git 으로만 하는 올리기 지킴이 몫 일(push · 저장소에 올리기 · 브랜치 지우기)인가: 걸린 말, 아니면 ''.
//   --what 만 봄(설명은 배경 말이 많아 지난 카드 14장 중 셋이 잘못 걸림). 배포 · 머지는 화면 단추로도 해서 안 봄.
//   「푸시 알림」 · 「두 가지를 삭제」 · 「원격 서버에 올려」 처럼 git 이 아닌 일은 안 걸리게 좁힘(작업 끝 검토). 막는 장치가 아니라 다시 묻기를 줄이는 안내
//   둘째 검토: 「푸시 알람 · 메시지」 · 「푸쉬」 · 「레포트」 · 「가지고」 · 「원격에 올려」 맞춤. 깃허브 화면에서 브랜치를 지우는 일은 명령이 없어 뺌(push 훅을 안 거쳐 다시 묻지 않음)
const GUARDED = /\bgit\s+push\b|\bpush\b(?!\s*(?:알림|알람|메시지|notification))|푸[시쉬](?!\s*(?:알림|알람|메시지))|(?:저장소|레포(?!트))(?:를|에)?[^.\n]{0,20}?올려|원격(?:에|으로)\s*올려|(?:브랜치|(?:원격|시험|기능|작업)\s*가지(?!고))[^.\n]{0,20}?(?:지우|지워|삭제)/iu;
const ON_WEB = /(?:화면|웹|브라우저|사이트)\s*(?:에서|으로)/u;
export function guardedWork(what) {
  const s = String(what || '');
  const m = s.match(GUARDED);
  if (!m) return '';
  if (/(?:지우|지워|삭제)$/u.test(m[0]) && ON_WEB.test(s) && !/\bgit\b|\bpush\b|푸[시쉬]/iu.test(s)) return '';
  return m[0];
}
async function ask(ts, args) {
  const fresh = ts === 'new';
  if (!fresh) knownThread(ts);
  const tab = process.env.ORCA_TERMINAL_HANDLE || '';
  if (!tab) fail('Orca 탭 안의 세션에서만 승인 요청을 낼 수 있음(ORCA_TERMINAL_HANDLE 없음)');
  const what = opt(args, '--what');
  const cmd = opt(args, '--cmd');
  const detailFile = opt(args, '--detail');
  // 카드 기본 시간 12시간(카드 16장 중 넷이 60분 기본값에 시간이 지나 같은 일을 다시 물었음).
  //   훅이 쓰는 승인 기록 시간(승인 줄이 탭에 들어간 때부터 60분)은 그대로
  const ttl = Math.round(Number(opt(args, '--ttl') || ASK_TTL_MIN));
  if (!(ttl >= 5)) fail('--ttl 은 5분 이상');
  // 같은 스레드에 새 카드를 내며 옛 카드 하나를 끝냄: 이 탭이 그 스레드에 낸, 아직 열린 요청만. 봇은 새 카드가 오른 뒤 그 카드를 닫음
  const replaces = opt(args, '--replaces');
  if (replaces !== undefined) {
    if (!ID_RE.test(replaces)) fail('--replaces 는 옛 승인 요청 번호(10자리)');
    if (fresh) fail('--replaces 는 옛 카드가 있는 스레드 번호로 내 주세요(new 로는 같은 스레드인지 알 수 없음)');
    const old = readJson(join(P.requests(), `${replaces}.json`));
    if (!old) fail(`옛 승인 요청 ${replaces} 은 열려 있지 않음(이미 승인 · 거절 · 닫힘이거나 없는 번호). --replaces 없이 내세요`);
    if (old.tab !== tab) fail(`옛 승인 요청 ${replaces} 은 다른 탭이 낸 것이라 바꿀 수 없음`);
    if (old.thread !== ts) fail(`옛 승인 요청 ${replaces} 은 다른 스레드(${old.thread})의 것`);
  }
  let detail = '';
  if (detailFile) {
    if (!existsSync(detailFile)) fail(`설명 파일이 없음: ${detailFile}`);
    detail = readFileSync(detailFile, 'utf8');
    if (detail.length > 6000) fail('설명은 6000자 안');
  }
  for (const [s, w] of [[what, '무엇을'], [cmd, '명령'], [detail, '설명']]) if (s && findSecret(s)) fail(`${w}에 비밀값 꼴이 있음`);
  // 남에게 가는 슬랙 메시지는 카드로 묻지 않음. 명령과 --what 을 보고, 설명 위쪽은 받는 곳(「받는 곳: 보안팀장님 DM」)만 이어 봄
  //   (설명은 배경 말이 많아 보내는 말까지 보면 넓어짐, guardedWork 와 같은 까닭)
  slackGate({ cmd: cmd || '', text: what || '', context: detail });
  etaGate(`${what || ''}\n${detail}`);
  // 올리기 지킴이(push · 머지 · 배포 훅)는 명령과 함께 받은 승인만 쓴다: 명령 없는 카드로 그런 일을 승인받으면 같은 일을 명령을 붙여 다시 물어야 함
  //   (카드 16장 중 둘이 명령 없는 승인 뒤 명령을 붙여 다시 물었음)
  if (cmd === undefined) {
    const hit = guardedWork(what);
    if (hit) fail(`「${hit}」: push · 머지 · 배포 · 원격 브랜치 지우기는 올리기 지킴이가 명령과 함께 받은 승인만 써요. 명령 없이 승인받으면 같은 일을 다시 물어야 해요. 실행할 명령을 --cmd 로 붙여 한 장으로 내 주세요(명령 없이 정할 일이 따로 있으면 그 일만 --what 에)`);
  }
  // 쉬운 말 부분(--what · 설명 위쪽)은 사용자가 읽고 「승인」을 누르는 곳: 명령의 대상(저장소 · 주소 · 옮겨 가는 폴더)은 꼭 적게.
  //   대상 검사는 안전 검사라 말투 검사 스위치(시험용)와 상관없이 늘 함(검토)
  const targets = cmd !== undefined ? targetsOf(cmd, { cwd: process.cwd() }) : [];
  const miss = cmd !== undefined ? missingTargets(cmd, `${what || ''}\n${splitDetail(detail).main}`, { cwd: process.cwd() }) : [];
  form(what, '--what');
  form(detail, '설명');
  // 카드 설명 속 사용자 할 일 단계도 전체 그림 → 한 단계씩. 끝나면 남길 말은 카드 단추가 대신
  const stepsOk = stepsOkOf(args);
  if (!stepsOk) stepsGate(`${what || ''}\n${detail}`, '승인 설명', { kind: 'ask', doneButton: true });
  if (miss.length) fail(`명령이 닿는 곳 「${miss.join(' · ')}」이 --what · 설명에 없어요. 사용자가 어디에 하는 일인지 알고 누를 수 있게 쉬운 말 부분에 그 이름을 적어 주세요(예: 「개인 GitHub 계정 gagye-team 의 저장소 shop-app」)`);
  if (VOICE) {
    const allow = allowOf(targets);
    const j = jargonOf(String(what || ''), allow);
    if (j.length) fail(`--what 에 ${j[0].what} 「${j[0].hit}」이 있어요. 무엇을 승인하는지 쉬운 말 한 줄로 쓰고, 명령 · 경로는 --cmd · 설명의 「## 자세한 내용」 아래로 옮겨 주세요`);
    if (detail) voice(detail, '승인', '설명', { first: false, allow });
  }
  const live = await liveTab('승인 요청');
  stepsOkSaid('승인 설명', stepsOk, '승인 요청 기록 · 봇 기록');
  const now = Date.now();
  const q = { id: newId(), status: 'pending', thread: fresh ? '' : ts, ...(fresh ? { newThread: true } : {}), tab, what: what || '', created: now, expires: now + ttl * 60000, detail, ...topicOf(args), ...sidOf(), ...paneOf(), ...live, ...(replaces ? { replaces } : {}), ...(stepsOk ? { stepsOk } : {}) };
  // 명령 앞에 지금 폴더로 가는 cd 를 붙여 승인한다(세션이 다른 폴더에서 실행해도 같은 글자면 맞음, 운영 검토)
  let run = cmd;
  if (cmd !== undefined && !startsWithAbsCd(cmd)) {
    if (process.cwd().includes("'")) fail('폴더 경로에 작은따옴표가 있어 cd 를 붙일 수 없음. --cmd 를 「cd "<절대 경로>" && <명령>」 꼴로 내세요.');
    // 윈도우는 C:/x 꼴로(Git Bash 가 그대로 읽고, 카드 설명이 \ 든 조각을 모르는 명령으로 세지 않게). 맥은 그대로
    const here = process.platform === 'win32' ? process.cwd().replace(/\\/g, '/') : process.cwd();
    run = `cd '${here}' && ${String(cmd).trim()}`;
  }
  if (cmd !== undefined) Object.assign(q, { cmd: run, cwd: process.cwd() });
  q.home = process.cwd(); // 사용자 답을 이 탭에 넣기 전에 봇이 이 폴더가 그 탭의 Orca 워크트리 안인지 맞춰 봄(명령이 없어도)
  const bad = checkRequest(fresh ? { ...q, thread: '1000000000.000000' } : q);
  if (bad) fail(bad);
  ensureDirs();
  const f = join(P.requests(), `${q.id}.json`);
  writeJson(f, q);
  const r = await waitItem(q.id, () => {
    const cur = readJson(f) || readJson(join(P.requestsDone(), `${q.id}.json`));
    return cur && (cur.cardTs || cur.error || cur.held || cur.status !== 'pending') ? cur : null;
  });
  const exact = run !== undefined ? `\n승인 뒤 실행할 글자(이대로, 한 글자도 바꾸지 말 것):\n${run}` : '';
  if (!r) return console.log(`승인 요청 ${q.id} 을 대기열에 둠(${waitWhy}). 사용자가 누르면 이 탭에 줄이 옵니다. 지금은 턴을 마치고 기다리세요.${exact}`);
  if (r.error) fail(`봇이 승인 카드를 못 올림: ${r.error}`, 1);
  if (r.held && !r.cardTs) return console.log(`승인 요청 ${q.id} 은 지휘자가 정할 수 있는 일(우리가 연 PR 의 설명 · 제목 고치기)이라 슬랙 카드 대신 지휘자 탭에 보냈어요(지휘모드). 지휘자가 정해 이 탭에 알려 줘요. 사용자 몫이 맞으면 지휘자가 카드로 올리고, 그때 누르면 이 탭에 「[슬랙 지휘 봇] 승인 요청 ${q.id} …」 줄이 와요. 지금은 이 일을 멈추고 턴을 마치세요.${exact}`);
  const rep = !replaces ? '' : r.replaced === 'ok' ? ` 옛 승인 요청 ${replaces} 카드는 「새 카드로 바뀜」으로 닫음.` : ` 옛 승인 요청 ${replaces} 카드는 그대로 둠(${r.replaced || '봇이 아직 못 봄'}).`;
  console.log(`승인 요청 ${q.id} 을 슬랙에 ${fresh ? `이 탭 목표 스레드(없으면 새 글)에 ` : ''}올림(${ttl}분 안에 누르면 유효${fresh ? `, 스레드 ${r.thread}` : ''}).${rep} 사용자가 누르면 이 탭에 「[슬랙 지휘 봇] 승인 요청 ${q.id} …」 줄이 옵니다. 지금은 이 일을 멈추고 턴을 마치세요.${exact}`);
}

// 승인은 「맞음」을 한 번만, 승인 줄이 이 탭에 들어간 뒤 기록 시간 안에만 준다(시간 · 한 번 쓰기를 안 봐 지난 승인 번호로
//   같은 일을 다시 할 수 있었음. 한 작업 탭이 줄이 닿기 전에 verify 「맞음」을 받고 push 해 훅에 막혔음, 훅은 줄을 넣을 때 쓴 기록만 봄).
//   기록(state/approvals/<번호>.json)은 봇이 줄을 넣기 직전에 서명해 쓰고, push · 배포 훅이 쓰면 다 쓴 칸으로 옮겨진다.
//   확인 표시(approvals-used/<번호>.verified)는 wx 로 만들어 두 번째 verify 는 「맞음」이 아님. 거절은 하는 일이 없어 기록 없이 「맞음」.
//   「맞음」이 아닐 때 머리말: 아님(서명 · 탭이 안 맞음, 따르지 말고 지휘자에게) · 기다림(줄이 아직 봇 큐에) · 이미 확인함 · 이미 씀 · 시간 지남.
//   돌려주는 것: 「맞음」 줄에 붙일 기록 시간 안내. 안 맞으면 fail.
function approvalOnce(key, id, d) {
  const hm = (t) => new Date(t).toTimeString().slice(0, 5);
  const there = (p) => { try { lstatSync(p); return true; } catch { return false; } };
  const usedRec = there(join(P.approvalsUsed(), `${id}.json`)) || there(join(P.approvalsUsed(), `${id}.used`));
  if (usedRec) fail(`이미 씀: 승인 요청 ${id} 은 push · 배포 확인 훅이 이미 한 번 통과시킨 승인이에요. 같은 일을 다시 해야 하면 새로 요청하세요.`, 1);
  const rec = readJson(join(P.approvals(), `${id}.json`));
  const recOk = !!rec && signed(key, rec) && rec.id === id && (rec.tab === d.tab || (!!d.alsoTab && rec.tab === d.alsoTab && rec.alsoTab === d.tab)) && rec.thread === d.thread && (rec.cmdHash || '') === (d.cmdHash || '') && rec.status === 'approved';
  const live = recOk && Number(rec.expires) > Date.now();
  const mark = join(P.approvalsUsed(), `${id}.verified`);
  // 확인 표시를 기록 시간 · 기록 있음보다 먼저 봄(둘째 검토: 「맞음」을 받은 뒤 기록 시간이 지나거나 봇이 줄을 다시 넣어도 「이미 확인함」, 「시간 지남, 새로 요청」으로 같은 일을 또 올리지 않게)
  const already = () => {
    let seen = '';
    try { seen = hm(statSync(mark).mtimeMs); } catch {}
    // 훅을 지나는 명령(push · 머지 · 배포)만 훅이 승인을 씀. 그 밖의 명령은 훅이 안 쓰니 「안 썼음」을 안 돌린 근거로 읽지 않게 갈라 씀(둘째 검토)
    const hookLeft = rec?.cmdHash && live
      ? ` push · 머지 · 배포 명령이고 확인 훅에 막혀 못 돌았으면 처음 verify 가 찍은 「실행할 글자」를 그대로 다시 돌리세요(훅은 아직 이 승인을 안 썼고 ${hm(rec.expires)}까지 한 번 받아 줘요). 그 밖의 명령은 훅이 승인을 쓰지 않으니, 그때 실행했는지 세션 기록으로 보고 다시 해야 하면 새로 요청하세요.`
      : ' 그때 실행했는지 세션 기록으로 보고, 다시 해야 하면 새로 요청하세요.';
    fail(`이미 확인함: 승인 요청 ${id} 은 이 탭이 이미 확인한 승인이에요${seen ? `(${seen})` : ''}. 같은 승인을 두 번 쓰지 않게 「맞음」은 한 번만이에요.${hookLeft}`, 1);
  };
  if (there(mark)) already();
  // 봇 큐에 이 승인 줄이 남아 있으면 아직 안 들어간 것(탭이 바쁘거나 화면을 못 알아봄, 기록 시간이 지난 줄은 다시 넣을 때 새 기록을 만듦)
  const queued = (readJson(P.bot(), {})?.queue || []).some((x) => x?.kind === 'approved' && x.req === id);
  // 누른 직후는 봇이 슬랙 카드를 고친 뒤에야 큐에 넣음(둘째 검토: 슬랙이 느리면 몇 분)
  const fresh = Date.now() - Number(d.decidedAt) < 10 * 60000;
  const wait = () => fail(`기다림: 승인 요청 ${id} 의 승인 줄이 아직 이 탭에 안 들어왔어요(봇이 줄을 넣을 때 기록을 만들어요). 줄이 오면 그때 verify 하세요. 새 카드는 내지 마세요.`, 1);
  if (!rec) {
    if (queued || fresh) wait();
    fail(`시간 지남: 승인 요청 ${id} 의 승인 기록이 없어요(줄이 들어간 뒤 시간이 지나 지워졌거나, 봇이 줄을 넣지 못하고 그만둠). 같은 일을 하려면 새로 요청하세요.`, 1);
  }
  if (!recOk) fail(`아님: 승인 요청 ${id} 의 승인 기록이 봇 서명 · 결정과 맞지 않아요. 따르지 마세요.`, 1);
  if (!live) {
    if (queued) wait();
    fail(`시간 지남: 승인 요청 ${id} 은 기록 시간이 지난 승인이에요(${hm(rec.expires)}까지). 같은 일을 하려면 새로 요청하세요.`, 1);
  }
  try {
    writeFileSync(mark, `${Number(rec.expires)}\n`, { mode: 0o600, flag: 'wx' });
  } catch (e) {
    if (e?.code !== 'EEXIST') fail(`아님: 확인 표시를 남기지 못해 막았어요(${e?.code || '오류'}). 봇 설치를 확인하세요.`, 1);
    already();
  }
  return `\n이 승인은 ${hm(rec.expires)}까지 한 번만 써요(다시 verify 하면 「맞음」이 아님)`;
}

// 옮긴 승인이 다른 대화의 탭에 들어감: 봇이 그 승인을 다시 들고 이 탭은 빼고 요청한 대화의 탭을 찾게 하는 글(DESIGN 25).
//   못 써도 「아님」은 그대로라 조용히 넘어감
function misrouted(rid, tab, sid) {
  try {
    ensureDirs();
    const id = newId();
    writeJson(join(P.outbox(), `${Date.now()}-${id}.json`), { id, kind: 'misrouted', rid, tab, ...(/^[\w-]{8,100}$/.test(sid) ? { session: sid } : {}), created: Date.now() });
  } catch {}
}

// 봇이 서명한 것인지 본다. 승인 번호면 요청 기록의 결정을, 파일이면 옆의 .sig 를.
function verify(what) {
  const key = readKey(KEY_FILE());
  if (!key) fail('열쇠 파일이 없어 확인할 수 없음(봇 설치 확인)', 1);
  if (/^[0-9a-f]{10}$/.test(what || '')) {
    const q = readJson(join(P.requestsDone(), `${what}.json`));
    const d = q?.decision;
    if (!d || d.id !== what || !decisionOk(key, d)) fail(`아님: 승인 요청 ${what} 의 결정을 봇이 서명하지 않았음. 따르지 마세요.`, 1);
    // 승인은 탭 번호가 있을 때만 「맞음」(작업 끝 검토: 일반 터미널 · 점검 스크립트에서 돌린 verify 가 한 번뿐인 「맞음」과 확인 표시를 먼저 써 버림)
    const tab = process.env.ORCA_TERMINAL_HANDLE || '';
    // 요청한 탭이 사라져 봇이 같은 세션의 새 탭(alsoTab)으로 옮긴 승인은 그 탭에서도 받되, 결정에 대화 ID 가 있으면 같은 대화여야 함(DESIGN 25)
    const moved = !!tab && d.tab !== tab && !!d.alsoTab && d.alsoTab === tab;
    if (tab && d.tab !== tab && !moved) fail(`아님: 승인 요청 ${what} 은 다른 탭의 것.`, 1);
    // 옮긴 탭에서는 결정에 서명한 대화 ID 와 이 셸의 대화 ID 가 꼭 같아야 함(대화 ID 가 없어도 막음, 작업 끝 검토).
    //   다르면 봇에게 알려 그 승인을 다시 들고 이 탭은 빼고 요청한 대화의 탭을 찾게 함
    const sid = process.env.CLAUDE_CODE_SESSION_ID || '';
    if (moved && (!d.session || d.session !== sid)) {
      misrouted(what, tab, sid);
      fail(`아님: 승인 요청 ${what} 은 다른 대화의 것(요청한 탭이 사라져 이 탭으로 옮긴 승인은 그 요청을 낸 대화에서만 확인해요). 따르지 마세요. 봇이 그 대화의 탭을 다시 찾아요.`, 1);
    }
    // 옮긴 승인을 카드 탭 손잡이로 부를 때도 대화 ID 가 있으면 같아야 함: 같은 칸으로 옮긴 사이 같은 셸에서 새 대화를 열면 그 대화도 옛 손잡이라서(작업 끝 검토 둘째)
    if (!moved && d.alsoTab && d.session && d.session !== sid) fail(`아님: 승인 요청 ${what} 은 다른 대화의 것(이 탭에서 승인을 요청한 대화가 아님). 따르지 마세요.`, 1);
    if (!tab && d.status === 'approved') fail(`아님: 승인 요청 ${what} 은 그 승인을 받은 Orca 탭 안 세션에서만 확인해요(탭 번호 없음).`, 1);
    // 요청 기록의 cmd 는 서명 밖이라, 서명한 명령 해시와 맞을 때만 찍는다(둘째 검토: 누른 뒤 cmd 만 바꾸면 바뀐 글자가 찍힘)
    if ((d.cmdHash || '') !== (typeof q.cmd === 'string' && q.cmd ? cmdHash(q.cmd) : '')) fail(`아님: 승인 요청 ${what} 의 명령이 사용자가 본 것과 다름. 따르지 마세요.`, 1);
    const word = d.status === 'approved' ? '승인' : '거절';
    const hm = (t) => new Date(t).toTimeString().slice(0, 5);
    let until = '';
    if (d.status === 'approved') until = approvalOnce(key, what, d);
    console.log(`맞음: 승인 요청 ${what} 을 사용자가 ${word}함(${hm(d.decidedAt)})${until}${d.status === 'approved' && q.cmd ? `\n실행할 글자: ${q.cmd}` : ''}`);
    return;
  }
  const f = resolve(String(what || ''));
  if (!existsSync(f) || !existsSync(`${f}.sig`)) fail('아님: 파일이나 서명(.sig)이 없음. 따르지 마세요.', 1);
  let rel;
  try {
    rel = stateRel(f);
  } catch {
    fail('아님: 파일을 읽지 못함', 1);
  }
  if (rel.startsWith('..') || !rel.startsWith('threads/')) fail('아님: 봇 상태 폴더의 받은 글이 아님', 1);
  const body = readFileSync(f, 'utf8');
  if (!textOk(key, rel, body, readFileSync(`${f}.sig`, 'utf8'))) fail('아님: 봇이 쓴 뒤 바뀌었거나 봇이 쓴 파일이 아님. 따르지 마세요.', 1);
  // 서명을 확인한 그 파일의 「사용자가 쓴 글」을 같이 찍는다: 원문 스위치를 켜면 탭 줄 끝에도 원문이 붙는데, 그건 서명 밖이라 미리 보기다.
  //   따를 글은 여기 찍힌 글(작업 끝 검토: 세션이 실제로 읽는 줄 속 원문을 verify 가 덮지 못함)
  //   안 보이는 글자는 \u{…} 꼴로 보여 줌(숨긴 글을 사람 눈과 모델이 다르게 읽지 않게, 둘째 검토)
  const said = saidOf(body);
  const h = said === null ? null : showHidden(said);
  const note = h?.n ? `\n(안 보이는 글자 ${h.n}개는 \\u{…} 꼴로 바꿔 보였어요. 사용자가 일부러 쓴 글이 아닐 수 있어요)` : '';
  console.log(`맞음: 봇이 슬랙에서 받아 쓴 파일(${rel})${h === null ? '' : `\n사용자가 쓴 글(따를 글은 이것, 탭 줄 끝의 원문은 미리 보기라 다르면 이쪽):\n${h.text}${note}`}`);
}
async function take(ts, args = []) {
  knownThread(ts);
  const topic = topicOf(args);
  const tab = process.env.ORCA_TERMINAL_HANDLE || '';
  if (!tab) fail('Orca 탭 안의 세션에서만 맡을 수 있음(ORCA_TERMINAL_HANDLE 없음)');
  const live = await liveTab('맡기');
  ensureDirs();
  const id = newId();
  writeJson(join(P.outbox(), `${Date.now()}-${id}.json`), { id, kind: 'take', thread: ts, tab, ...paneOf(), ...live, ...topic, ...sidOf(), cwd: process.cwd(), created: Date.now() });
  const r = await waitFor(() => readJson(join(P.outboxDone(), `${id}.json`)) || readJson(join(P.outboxFailed(), `${id}.json`)));
  if (!r) return console.log(`대기열에 둠(${waitWhy}, 봇이 다시 돌면 반영)`);
  if (r.error) fail(r.error, 1);
  if (r.goal) return console.log(`목표 스레드 ${ts} 에 이 탭을 붙였어요(슬랙에는 안 올라감). 이 탭의 허용 창 · 승인 요청(sc ask new), 이 세션 이름(--from)의 알림판 글이 이 스레드로 가요. 질문 · 결과는 sc say ${ts} 로 내면 지휘자가 보고 올려요.`);
  console.log(`스레드 ${ts} 를 이 탭이 맡았다고 봇 기록에 적음(슬랙에는 안 올라감). 사용자 답글은 지휘자에게 가고 지휘자가 이 탭에 전해요. 승인 · 거절 결과만 이 탭으로 바로 와요.`);
}

// 아직 안 올라간 질문 · 결과 글(받아 둠 · 봇이 아직 안 본 것), 오래된 것부터
const pendingResults = (ts) =>
  jsonFiles(P.outbox()).map((f) => readJson(f)).filter((o) => o?.kind === 'say' && (o.sort === 'result' || o.sort === 'question') && o.thread === ts).sort((a, b) => (a.created || 0) - (b.created || 0));
const SORT_WORD = { result: '결과', question: '질문' };
const firstLine = (b) => String(b || '').split('\n').map((l) => l.trim()).find(Boolean)?.slice(0, 80) || '';

// 통과는 결과 한 개(번호 · 본문 해시)에 묶는다: 검토하지 않은 다음 결과나 바뀐 본문은 올라가지 않음(2단계 첫 검토).
//   번호는 꼭 받는다(번호 없이 하나뿐인 것을 고르면 sc show 로 본 뒤 세션이 낸 새 결과가 골라질 수 있음, 둘째 검토)
async function pass(ts, rid, args = []) {
  knownThread(ts);
  const tab = process.env.ORCA_TERMINAL_HANDLE || '';
  if (!tab) fail('Orca 탭 안의 지휘자 세션에서만 올릴 수 있음(ORCA_TERMINAL_HANDLE 없음)');
  const list = pendingResults(ts);
  if (!list.length) fail(`스레드 ${ts} 에 받아 둔 질문 · 결과 글이 없음(맡은 세션이 sc say ${ts} --question · --result 를 낸 뒤에 하세요).`, 1);
  if (!rid || rid.startsWith('--')) fail(`글 번호를 함께 넣으세요: sc show ${ts} 로 보고 sc pass ${ts} <글 번호> --as <글.md>`, 1);
  const r0 = list.find((o) => o.id === rid);
  if (!r0) fail(`글 ${rid} 가 없음(이미 올라갔거나 새 글로 바뀜). sc show ${ts} 로 다시 보세요.`, 1);
  const w = SORT_WORD[r0.sort];
  // 올라가는 글은 지휘자가 쓴 말: 세션 글을 그대로 올리지 않고 지휘자가 다시 쓴 글을 올림. 세션 글은 닫힘
  const asFile = opt(args, '--as');
  if (asFile === undefined) fail(`올라가는 글은 지휘자 말로 써요: sc show ${ts} 로 본 ${w}을 지휘자가 사용자에게 쓰듯 다시 써서 파일로 두고 sc pass ${ts} ${rid} --as <글.md>`, 1);
  if (!existsSync(asFile)) fail(`글 파일이 없음: ${asFile}`);
  const body = readFileSync(asFile, 'utf8');
  checkBody(body, '지휘자 글');
  form(body, '지휘자 글');
  voice(body, r0.sort === 'question' ? '질문' : '끝', r0.sort === 'question' ? '질문' : '결과 글');
  const stepsOk = stepsOkOf(args);
  followGate(body, r0.sort, '지휘자 글', { choices: choicesOf(args, r0.sort === 'question') || [], stepsOk });
  const choices = choicesOf(args, r0.sort === 'question');
  slackGate({ text: body, ask: true, choices: choices || [] });
  if (r0.sort === 'question') shareGate(body, args);
  etaGate(body);
  ensureDirs();
  const id = newId();
  const imgs = Array.isArray(r0.images) && r0.images.length ? { images: r0.images } : {};
  stepsOkSaid('지휘자 글', stepsOk);
  writeJson(join(P.outbox(), `${Date.now()}-${id}.json`), { id, kind: 'say', sort: r0.sort, thread: ts, body, as: r0.id, ...imgs, ...(args.includes('--no-buttons') ? { buttons: false } : {}), ...(choices ? { choices } : {}), ...(r0.sort === 'question' && args.includes('--user-share') ? { userShare: true } : {}), ...(stepsOk ? { stepsOk } : {}), ...topicOf(args), ...sidOf(), tab, cwd: process.cwd(), created: Date.now() });
  const d = await waitItem(id, () => readJson(join(P.outboxDone(), `${id}.json`)) || readJson(join(P.outboxFailed(), `${id}.json`)));
  if (!d) return console.log(`대기열에 둠(${waitWhy}, 봇이 다시 돌면 올림): 지휘자 글(${w} ${r0.id} 대신)`);
  if (d.error) fail(`봇이 올리지 못함: ${d.error}`, 1);
  console.log(`지휘자 글로 슬랙에 올림(${w} ${r0.id} 「${firstLine(r0.body)}」 대신, 세션 글은 닫음): ${d.link || id}`);
}

// 목표 스레드: 지휘자 탭에서만
async function goal(op, args) {
  const tab = process.env.ORCA_TERMINAL_HANDLE || '';
  if (!tab) fail('Orca 탭 안의 지휘자 세션에서만(ORCA_TERMINAL_HANDLE 없음)');
  const id = newId();
  let o;
  if (op === 'new') {
    const { topic } = topicOf(args);
    if (!topic) fail('목표 이름을 --topic "<30자 안>" 으로');
    const file = opt(args, '--file');
    let text = opt(args, '--text');
    if (file !== undefined) {
      if (!existsSync(file)) fail(`글 파일이 없음: ${file}`);
      text = readFileSync(file, 'utf8');
    }
    text = String(text ?? '').trim();
    if (text) {
      checkBody(text, '목표 첫 글');
      form(text, '목표 첫 글');
      const pii = findPii(text);
      if (pii) fail(`글에 개인정보 꼴(${pii})이 있어 올리지 않음`);
      etaGate(text);
    }
    // 첫 글도 사용자에게 보이니 할 일 안내 꼴을 봄(작업 끝 검토)
    const stepsOk = stepsOkOf(args);
    if (text && !stepsOk) stepsGate(text, '목표 첫 글', { kind: 'goal', cond: true });
    o = { id, kind: 'goal', op: 'new', topic, ...(text ? { text } : {}), ...(text && stepsOk ? { stepsOk } : {}) };
  } else if (op === 'done') {
    const ts = args[0];
    knownThread(ts);
    o = { id, kind: 'goal', op: 'done', thread: ts };
  } else fail('sc goal new --topic "<목표 이름>" [--text "<첫 글>"] | sc goal done <스레드>');
  ensureDirs();
  if (o.stepsOk) stepsOkSaid('목표 첫 글', o.stepsOk);
  writeJson(join(P.outbox(), `${Date.now()}-${id}.json`), { ...o, ...sidOf(), tab, cwd: process.cwd(), created: Date.now() });
  const r = await waitItem(id, () => readJson(join(P.outboxDone(), `${id}.json`)) || readJson(join(P.outboxFailed(), `${id}.json`)));
  if (!r) return console.log(`대기열에 둠(${waitWhy}, 봇이 다시 돌면 반영): ${id}`);
  if (r.error) fail(`봇이 못 함: ${r.error}`, 1);
  if (op === 'done') return console.log(`목표 스레드 ${r.thread} 를 닫았어요(뿌리 글에 「끝남」, 붙은 탭은 풀림): ${r.link || ''}`.trim());
  console.log(`${r.existed ? '같은 이름의 열린 목표 스레드가 있어 그 스레드를 써요' : '목표 스레드를 열었어요'}: ${r.link || ''} 스레드 ${r.thread}\n맡길 세션에 이 번호를 주고, 그 세션이 먼저 sc take ${r.thread} 를 돌리게 하세요. 알림판 글은 --thread ${r.thread} 나 같은 --topic 으로.`);
}

// Orca 에서 받은 답으로 슬랙 쪽을 닫음. 닫기 · 표시만, 승인으로 치지 않음
async function close(ts, args = []) {
  knownThread(ts);
  const tab = process.env.ORCA_TERMINAL_HANDLE || '';
  if (!tab) fail('Orca 탭 안의 세션에서만(ORCA_TERMINAL_HANDLE 없음)');
  const items = opts(args, '--item');
  for (const x of items) if (!ID_RE.test(x)) fail(`--item 은 항목 번호(10자리, sc close ${ts} --check 가 보여 줌): ${String(x).slice(0, 30)}`);
  const check = args.includes('--check');
  ensureDirs();
  const id = newId();
  // --check · --item 은 close-pick 으로: 새 sc 가 옛 봇과 섞여도 옛 봇은 모르는 종류로 거절해 한꺼번에 닫지 않음(작업 끝 검토)
  writeJson(join(P.outbox(), `${Date.now()}-${id}.json`), { id, kind: items.length || check ? 'close-pick' : 'close', thread: ts, ...sidOf(), tab, cwd: process.cwd(), created: Date.now(), ...(items.length ? { items } : {}), ...(check ? { check: true } : {}) });
  const r = await waitFor(() => readJson(join(P.outboxDone(), `${id}.json`)) || readJson(join(P.outboxFailed(), `${id}.json`)));
  if (!r) return console.log(`대기열에 둠(${waitWhy}, 봇이 다시 돌면 ${check ? '봄' : '닫음'}): ${id}`);
  if (r.error === '모르는 종류') fail('설치된 봇이 옛 판이라 --check · --item 을 몰라요(아무것도 닫지 않음). 새 판을 깐 뒤 다시 하세요', 1);
  if (r.error) fail(r.error, 1);
  if ((items.length || check) && !Array.isArray(r.list) && !r.skipped) fail('설치된 봇이 닫은 목록을 주지 않았어요(옛 판). 슬랙 스레드에서 무엇이 닫혔는지 보세요', 1);
  const lines = [...(r.list || []), ...(r.gone || [])].map((x) => `\n  - ${x}`).join('');
  if (r.check) return console.log(r.list?.length ? `sc close ${ts} 가 닫을 것 ${r.list.length}개(아직 안 닫음, 하나만 닫으려면 --item <번호>):${lines}` : `닫을 열린 질문 · 승인 카드 · 알림판 항목이 없어요${lines}`);
  if (r.skipped) return console.log(`닫을 것 없음: ${r.skipped}`);
  console.log(`슬랙 쪽 ${r.closed}개를 「처리됨(Orca 에서 답하심)」으로 닫았어요(승인으로 치지 않음): ${r.link || r.thread}${lines}`);
}

// 받아 둔 결과의 이미지(지휘자가 Read 로 열어 보고 통과시킴, 통과는 이 그림들까지 묶임)
const imageLines = (o) => (Array.isArray(o.images) && o.images.length ? `\n  [이미지 ${o.images.length}장, 글 아래에 올라감. 열어 보고 검토]\n${o.images.map((x) => `  - ${x.path} (${x.type}, ${Math.max(1, Math.round((x.size || 0) / 1024))}KB, 원래 이름 ${x.name})`).join('\n')}` : '');
function show(ts) {
  const t = knownThread(ts);
  const at = (x) => new Date(x || 0).toTimeString().slice(0, 5);
  // 진행 · 메모는 다른 탭 것이면 슬랙에 안 올라가고 여기에만
  const last = (t.progress || []).slice(-5).map((p) => `  ${at(p.at)} ${p.text}`).join('\n');
  const notes = (t.notes || []).slice(-5).map((p) => `  ${at(p.at)} ${p.text}`).join('\n');
  const held = pendingResults(ts);
  const gate = held.length
    ? `\n  지휘자를 기다리는 글 ${held.length}개(세션이 쓴 그대로. 지휘자 말로 다시 써서 sc pass ${ts} <글 번호> --as <글.md>, 사용자가 Orca 에서 이미 답했으면 sc close ${ts}):` +
      held.map((o) => `\n  ----- ${SORT_WORD[o.sort]} ${o.id} (${at(o.created)}, ${o.held ? '받아 둠' : '봇이 아직 안 봄'}, ${String(o.body || '').length}자) -----\n${o.body}${imageLines(o)}\n  ----- ${SORT_WORD[o.sort]} ${o.id} 끝 -----`).join('')
    : '';
  console.log(`스레드 ${ts}\n  상태: ${t.status}\n  맡은 탭: ${t.ownerTitle || t.owner || '지휘자'}\n  받은 글: ${t.n || 0}개\n${last ? `  최근 진행:\n${last}` : '  진행 글 없음'}${notes ? `\n  메모(슬랙에 안 올림):\n${notes}` : ''}${gate}`);
}

// 명령마다 받는 옵션: v 는 값을 받는 것, f 는 값 없는 것. 모르는 옵션 · 남는 값은 조용히 넘기지 않고 실패로(옛 sc 가
//   pass --as 를 모른 채 넘겨 지휘자가 고친 글 대신 세션 원문이 올라감)
const FLAGS = {
  say: { v: ['--progress', '--result', '--question', '--note', '--image', '--topic', '--choice', '--steps-ok'], f: ['--no-buttons', '--user-share'] },
  ask: { v: ['--what', '--cmd', '--detail', '--ttl', '--topic', '--replaces', '--steps-ok'], f: [] },
  'ask:up': { v: [], f: [] },
  notify: { v: ['--text', '--file', '--detail-file', '--from', '--item', '--to', '--todo', '--thread', '--topic', '--steps-ok'], f: ['--new', '--user-share', '--no-buttons'] },
  'notify:끝남': { v: ['--item'], f: [] }, // 끝남은 알림판 번호만 씀(글 · 스레드를 붙여도 버려지니 받지 않음, 작업 끝 검토)
  take: { v: ['--topic'], f: [] },
  pass: { v: ['--as', '--topic', '--choice', '--steps-ok'], f: ['--no-buttons', '--user-share'] },
  'goal:new': { v: ['--topic', '--text', '--file', '--steps-ok'], f: [] },
  'goal:done': { v: [], f: [] },
  close: { v: ['--item'], f: ['--check'] },
  show: { v: [], f: [] },
  verify: { v: [], f: [] },
};
function checkArgs(key, args, positional = 0) {
  const spec = FLAGS[key];
  if (!spec) return;
  const cmd = key.replace(':', ' ');
  const known = [...spec.v, ...spec.f];
  let pos = 0;
  for (let i = 0; i < args.length; i++) {
    const a = String(args[i]);
    if (spec.v.includes(a)) { i++; continue; }
    if (spec.f.includes(a)) continue;
    if (/^--?[A-Za-z]/.test(a)) fail(`sc ${cmd} 는 ${a} 를 몰라요. 쓸 수 있는 옵션: ${known.join(' ') || '없음'}${a === '--as' ? '(이 봇 판이 옛 판이면 설치 확인)' : ''}`);
    if (pos++ < positional) continue;
    fail(`sc ${cmd} 에 옵션 없는 값 「${a.replace(/\s+/g, ' ').slice(0, 40)}」이 남아요. 글은 따옴표로 묶었는지 보세요`);
  }
}

const [cmd, ts, ...rest] = process.argv.slice(2);
if (!cmd || cmd === 'help' || cmd === '--help') {
  console.log(USAGE);
  process.exit(0);
}
// 첫 값(스레드 번호 · 종류 · 글 번호)을 빠뜨리면 옵션 검사보다 먼저 그것을 알려 줌(작업 끝 검토)
const FIRST = { say: '스레드 번호', ask: '스레드 번호 · new · up', notify: '종류(결과 · 결정 · 할 일 · 위험 · 답 · 처리됨)', take: '스레드 번호', pass: '스레드 번호', goal: 'new 나 done', close: '스레드 번호', show: '스레드 번호', verify: '승인 번호' };
if (Object.hasOwn(FIRST, cmd) && (!ts || /^-/.test(ts))) fail(`sc ${cmd} 다음에는 ${FIRST[cmd]}부터 써 주세요\n${USAGE}`);
// pass 에 글 번호가 없으면 옵션 검사를 건너뛰고 pass 가 받아 둔 글이 있는지와 함께 알려 줌(예전 안내 그대로)
if (cmd === 'pass') { if (rest[0] && !/^-/.test(rest[0])) checkArgs(cmd, rest.slice(1)); }
else if (cmd === 'goal') checkArgs(ts === 'done' ? 'goal:done' : 'goal:new', rest, ts === 'done' ? 1 : 0);
else if (cmd === 'notify') checkArgs(NOTICE[String(ts).trim()] === '끝남' ? 'notify:끝남' : 'notify', rest);
else if (cmd === 'ask' && ts === 'up') checkArgs('ask:up', rest, 1);
else checkArgs(cmd, rest);
if (cmd === 'say') await say(ts, rest);
else if (cmd === 'ask' && ts === 'up') await askUp(rest[0]);
else if (cmd === 'ask') await ask(ts, rest);
else if (cmd === 'notify') await notify(ts, rest);
else if (cmd === 'take') await take(ts, rest);
else if (cmd === 'pass') await pass(ts, rest[0], rest.slice(1));
else if (cmd === 'goal') await goal(ts, rest);
else if (cmd === 'close') await close(ts, rest);
else if (cmd === 'show') show(ts);
else if (cmd === 'verify') verify(ts);
else fail(`모르는 명령: ${cmd}\n${USAGE}`);
