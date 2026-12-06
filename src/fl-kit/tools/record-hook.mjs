// 피드백 루프 기록 훅 (UserPromptSubmit)
// 사람이 친 글이 낱말 규칙(정정 · 되풀이 · 불만 · 금지)에 걸리면 위치만 <에이전트>/state/inbox.jsonl 에 한 줄 적는다.
// - 원문은 적지 않는다(세션 id · 기록 파일 바이트 위치 · 시각 · 프로젝트 · 걸린 갈래 · 글자 수).
// - Claude 에게 아무것도 되돌려 넣지 않는다(출력 없음). 낱말 규칙 정밀도가 30% 라 셋 중 둘은 잡음이다(리서치 C3 · C19).
// - 판정은 저녁 일괄(tools/nightly.py)이 앞뒤 대화를 읽고 한다. 이 훅은 후보 표시와 장치 동작 확인용이다.
// - 오류는 조용히 끝낸다. 어떤 경우에도 대화를 막지 않는다.
import { appendFileSync, mkdirSync, statSync, readFileSync } from 'node:fs'
import { dirname, basename, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const FAMILIES = {
  정정: /(그게 아니|아니\s*(야|지|라|고|요|잖)|말고|틀렸|틀린|잘못\s*(했|된|됐|알|이해)|그런 뜻|그 뜻이 아니)/,
  되풀이: /(또\s|또야|자꾸|몇\s*번|했잖|말했잖|알려줬|얘기했|말했는데|했는데\s*왜|라고\s*했|라니까|다시\s*말)/,
  불만: /(왜\s*(이렇게|자꾸|또|안|못|아직|계속|그렇게)|이상하|이상해|답답|짜증|엉망|별로|제대로|어이없|황당|불편)/,
  금지: /(하지\s*마|하지마|쓰지\s*마|쓰지마|말라고|하지\s*말라|넣지\s*마|띄우지\s*마|묻지\s*마)/,
}

try {
  if (/^sdk/.test(process.env.CLAUDE_CODE_ENTRYPOINT || '')) process.exit(0) // 헤드리스 실행
  const input = JSON.parse(readFileSync(0, 'utf8') || '{}')
  const text = String(input.prompt || '').trim()
  if (!text || text.length > 1500 || /^[<[]/.test(text) || text.startsWith('Caveat') ||
      text.includes('This session is being continued')) process.exit(0)
  const tp = String(input.transcript_path || '')
  const proj = basename(dirname(tp))
  if (/-Agents-/.test(proj) || proj.includes('feedback-loop-state-work')) process.exit(0)
  const fam = Object.entries(FAMILIES).filter(([, r]) => r.test(text)).map(([k]) => k)
  if (!fam.length) process.exit(0)
  let offset = 0
  try { offset = statSync(tp).size } catch { /* 새 세션 */ }
  const home = process.env.FEEDBACK_LOOP_HOME || dirname(dirname(fileURLToPath(import.meta.url)))
  const state = join(home, 'state')
  mkdirSync(state, { recursive: true })
  appendFileSync(join(state, 'inbox.jsonl'), JSON.stringify({
    ts: Math.floor(Date.now() / 1000), sid: String(input.session_id || ''), proj, offset, fam, len: text.length,
  }) + '\n')
} catch { /* 조용히 끝낸다 */ }
process.exit(0)
