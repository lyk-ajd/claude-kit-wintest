// 안 지키는 규칙을 잡는 검사 묶음. 설치할 때 등록하지 않음: 사용자가 첫 검사 안에 예라고 하면 지휘자가 붙인다(install/checks-hook.json).
// 읽는 것은 사용자가 예라고 한 검사(state/checks/live.json)뿐이다. 밤마다 생기는 초안(checks.json)은 읽지 않는다.
// 검사 꼴과 셈은 tools/checks.py 와 같다. 검사가 몇 개든 파일 하나를 한 번 읽는다.
//
// 읽는 것은 사용자가 예라고 한 검사(state/checks/live.json, checks.py --on)뿐이다. 밤마다 생기는 초안(checks.json)은 읽지 않는다.
//
// 쓰는 법 둘
//  1) 이미 도는 훅 안에서: import { run } from '<설치 폴더>/install/checks.mjs'; const hits = run(hookInput)
//     새 프로세스가 늘지 않는다.
//  2) 따로 붙이기(키트 기본): install/checks-hook.json 의 세 항목을 설정에(표준 입력으로 훅 JSON 을 받음).
// 「막음」 검사가 걸리면 끝 코드 2 와 까닭, 「알림」 검사는 맥락으로 한 줄만 넣는다. 무엇이 잘못돼도 막지 않고 0 으로 끝난다.
// 답을 마칠 때(Stop) 알림은 Claude 가 같은 턴에서 한 번 더 답하게 한다(공식 문서 hooks). 되풀이는 stop_hook_active 로 한 번만.
import { readFileSync, realpathSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const CAP = 20000
const FILE = process.env.FEEDBACK_LOOP_CHECKS || join(homedir(), 'Agents', 'feedback-loop', 'state', 'checks', 'live.json')

export function load(file = FILE) {
  try {
    // 못 읽는 검사 하나 때문에 나머지까지 꺼지지 않게 검사마다 따로
    return JSON.parse(readFileSync(file, 'utf8')).flatMap((s) => { try { return [ready(s)] } catch { return [] } })
  } catch {
    return []
  }
}

export function ready(s) {
  return {
    ...s,
    _scope: s.scope ? new RegExp(s.scope) : null,
    _any: (s.any || []).map((p) => new RegExp(p)),
    _all: (s.all || []).map((p) => new RegExp(p)),
    _not: (s.not || []).map((p) => new RegExp(p)),
  }
}

export function hit(c, x) {
  if (x.where !== c.where) return false
  const text = String(x.text || '').slice(0, CAP)
  if (c._scope && !c._scope.test(x.where === 'file' ? String(x.path || '') : text)) return false
  return (!c._any.length || c._any.some((r) => r.test(text))) && c._all.every((r) => r.test(text)) && !c._not.some((r) => r.test(text))
}

// 훅 입력 → 볼 글. 답을 마칠 때(Stop)는 마지막 글, 명령은 실행 전, 파일은 저장 뒤
export function items(h) {
  const t = h.tool_input || {}
  if (h.hook_event_name === 'Stop') return h.stop_hook_active ? [] : [{ where: 'say', text: h.last_assistant_message || '' }]
  if (h.tool_name === 'Bash') return [{ where: 'cmd', text: t.command || '' }]
  if (h.tool_name === 'SendMessage') return [{ where: 'cmd', text: `SendMessage ${t.to}\n${t.message || ''}` }]
  if (['Write', 'Edit', 'MultiEdit'].includes(h.tool_name))
    return [{ where: 'file', path: t.file_path || '', text: t.content || t.new_string || (t.edits || []).map((e) => e.new_string || '').join('\n') }]
  return []
}

export function run(h, specs = load()) {
  const xs = items(h)
  return specs.filter((c) => xs.some((x) => hit(c, x)))
}

// 부른 파일이 이 파일인가: 폴더를 다른 곳으로 이어 둔(심볼릭 링크) 컴퓨터에서도 맞게 실제 경로로 견준다
const real = (p) => { try { return realpathSync(p) } catch { return p } }
if (process.argv[1] && real(fileURLToPath(import.meta.url)) === real(process.argv[1])) {
  if (process.argv[2] === '--check') { // checks.py --on 이 켜기 전에 부름: 이 검사를 읽을 수 있나
    try { ready(JSON.parse(readFileSync(0, 'utf8'))) } catch (e) { process.stderr.write(String(e.message || e)); process.exitCode = 1 }
  } else try {
    const h = JSON.parse(readFileSync(0, 'utf8'))
    const hits = run(h)
    const stop = hits.filter((c) => c.mode === '막음')
    if (stop.length) {
      process.stderr.write(stop.map((c) => `[규칙 검사] ${c.say}`).join('\n') + '\n')
      process.exitCode = 2
    } else if (hits.length) {
      process.stdout.write(JSON.stringify({ hookSpecificOutput: { hookEventName: h.hook_event_name, additionalContext: hits.map((c) => `[규칙 검사] ${c.say}`).join('\n') } }))
    }
  } catch {}
}
