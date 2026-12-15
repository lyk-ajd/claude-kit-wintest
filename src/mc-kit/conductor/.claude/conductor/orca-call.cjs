// Orca 내부 호출 한 번 부르기(2026-11-08). orca 명령 도구에 없는 일(프로젝트 그룹 만들기 · 옮기기, 프로젝트 설정 바꾸기)에 쓴다.
// 사용: ELECTRON_RUN_AS_NODE=1 /Applications/Orca.app/Contents/MacOS/Orca .claude/conductor/orca-call.cjs <호출> '<json 인수>'
//   (윈도우는 Orca 설치 폴더의 Orca.exe 로 같은 꼴: ELECTRON_RUN_AS_NODE=1 "$LOCALAPPDATA/Programs/orca/Orca.exe" .claude/conductor/orca-call.cjs ...
//    Git Bash · cmd /c · 파이썬 subprocess 로 부른다. PowerShell & 는 출력이 안 잡힘. Orca 앱 안 CLI 폴더는 실행한 Orca 위치로 찾고, 못 찾으면 ORCA_CLI_DIR 로 준다)
//   그룹 목록: projectGroup.list   그룹 만들기: projectGroup.create '{"name":"이름"}'
//   그룹으로 옮기기: projectGroup.moveProject '{"repo":"id:<repo id>","groupId":"<그룹 id>","order":0}'
//   프로젝트 설정 바꾸기(설정 스크립트 등, orca 명령에 없음): repo.update '{"repo":"id:<repo id>","updates":{"hookSettings":{...}}}'
//     먼저 repo.show '{"repo":"id:<repo id>"}' 로 지금 값을 보고, 바꿀 칸만 넣는다(작성자 맥 2026-11-09, 폴더를 옮기며 비었던 설정 스크립트를 되살림)
// 실행 중인 Orca 의 orca-data.json 을 직접 고치지 않으려고 이 길을 쓴다. 읽기 호출(…list · …show)로 먼저 확인한다.
const fs = require('node:fs')
const path = require('node:path')
const { pathToFileURL } = require('node:url')
const sub = path.join('app.asar.unpacked', 'out', 'cli')
const cands = [
  process.env.ORCA_CLI_DIR,
  process.resourcesPath && path.join(process.resourcesPath, sub),
  path.join(path.dirname(process.execPath), '..', 'Resources', sub),  // 맥: Orca.app/Contents/MacOS/Orca
  path.join(path.dirname(process.execPath), 'resources', sub),        // 윈도우 · 리눅스: <설치 폴더>/Orca(.exe)
  path.join(process.env.LOCALAPPDATA || path.join(require('node:os').homedir(), 'AppData', 'Local'), 'Programs', 'orca', 'resources', sub),  // 윈도우 기본 설치 자리
  '/Applications/Orca.app/Contents/Resources/' + sub,
].filter(Boolean)
// Orca 1.4 부터 runtime/client.js(CommonJS), 그 전은 runtime-client.js(ESM). 둘 다 없으면 Orca 가 또 바뀐 것
const FILES = [path.join('runtime', 'client.js'), 'runtime-client.js']
const D = cands.find(d => FILES.some(f => fs.existsSync(path.join(d, f))))
if (!D) { console.error('오류: Orca 앱 안 CLI 폴더를 찾지 못함. ELECTRON_RUN_AS_NODE=1 로 Orca 실행 파일에서 돌리거나 ORCA_CLI_DIR 를 준다'); process.exit(1) }
;(async () => {
  const NEW = path.join(D, FILES[0]), OLD = path.join(D, FILES[1])
  const { RuntimeClient } = fs.existsSync(NEW) ? require(NEW) : await import(pathToFileURL(OLD).href)
  const c = new RuntimeClient(undefined, 15000, null, null)
  const params = process.argv[3] ? JSON.parse(process.argv[3]) : undefined
  try { const r = await c.call(process.argv[2], params); console.log(JSON.stringify(r, null, 1)) }
  catch (e) { console.error('오류:', e && (e.code || ''), e && e.message); process.exit(1) }
})()
