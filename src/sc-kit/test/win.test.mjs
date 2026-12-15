// 윈도우 갈래(DESIGN 22장): 키 지킴 훅의 윈도우 경로 꼴 · PowerShell 글 판정, Orca 찾기, 경로 바꾸기.
//   맥에서는 test/fixtures/as-win32.mjs 로 훅이 윈도우로 여기게 해서 돌리고, 윈도우(Actions)에서는 그대로 돈다.
//   진짜 키 · 기록은 열지 않는다. 시험 폴더에 가짜 홈을 만들고 HOME · USERPROFILE 을 그리로 바꿔 훅을 돌린다.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync, symlinkSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { spawnSync } from 'node:child_process';
import { T, ROOT } from './helpers.mjs';

const H = join(T, 'gk-win-home');
const NAME = 'slack-' + 'conductor';
const A = `Agents/${NAME}`;
const mk = (p, s = 'FAKE') => { const f = join(H, p); mkdirSync(dirname(f), { recursive: true }); writeFileSync(f, s, { mode: 0o600 }); return f; };
mk(`.${NAME}.key`);
mk(`${A}/bin/sc`);
mk(`${A}/state/approvals/0123456789.json`, '{}');
const PJ = join(H, 'proj');
mkdirSync(PJ, { recursive: true });
writeFileSync(join(PJ, 'README.md'), 'x');
const HOOK = join(ROOT, 'hooks', 'guard-key.mjs');
const AS_WIN = pathToFileURL(join(ROOT, 'test', 'fixtures', 'as-win32.mjs')).href;
const env = { ...process.env, HOME: H, USERPROFILE: H };
for (const k of ['SC_KEY_FILE', 'SC_HOME', 'SC_TOKEN_FILE', 'ORCA_TERMINAL_HANDLE', 'CLAUDE_CONFIG_DIR', 'CDPATH']) delete env[k];

const whyOf = new Map(); // 틀린 줄의 까닭을 시험 실패 글에 보임(실제 윈도우에서만 다른 판정을 찾게)
function run(tool, command, cwd = PJ) {
  const r = spawnSync(process.execPath, ['--import', AS_WIN, HOOK], { input: JSON.stringify({ hook_event_name: 'PreToolUse', tool_name: tool, tool_input: { command }, cwd }), env, cwd, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  if (!r.stdout) return '둠';
  const d = JSON.parse(r.stdout).hookSpecificOutput;
  whyOf.set(command, String(d.permissionDecisionReason || '').slice(0, 160));
  return d.permissionDecision === 'deny' ? '막음' : d.permissionDecision === 'ask' ? '묻기' : d.permissionDecision;
}
const table = (tool, rows) => {
  const bad = rows.map(([name, cmd, want]) => [name, run(tool, cmd), want, whyOf.get(cmd) || '']).filter(([, got, want]) => got !== want);
  assert.deepEqual(bad, [], bad.map(([n, g, w, y]) => `${n}: ${g} (기대 ${w}) ${y}`).join('\n'));
};

test('경로 바꾸기: C:\\ · /cygdrive · \\\\?\\ · \\\\localhost\\c$ 는 /c/… 로, 되돌리면 C:/…', () => {
  const code = `import { toV, toN } from ${JSON.stringify(pathToFileURL(HOOK).href)}; import os from 'node:os';
    const t = toV(os.tmpdir());
    console.log(JSON.stringify({ a: toV('C:\\\\Data\\\\Me\\\\.x.key'), b: toV('/cygdrive/D/x'), c: toV('\\\\\\\\?\\\\C:\\\\Data\\\\me'), d: toV('\\\\\\\\localhost\\\\c$\\\\Data\\\\me'),
      e: toV('C:'), f: toN('/c/data/me/x'), g: toN('/tmp/a') === toN(t) + '/a', h: toV('//server/share/x'), i: toN('/d'), j: toV('/mnt/c/Data/me') }));`;
  const r = spawnSync(process.execPath, ['--import', AS_WIN, '--input-type=module', '-e', code], { encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  assert.deepEqual(JSON.parse(r.stdout), { a: '/c/Data/Me/.x.key', b: '/d/x', c: '/c/Data/me', d: '/c/Data/me', e: '/c', f: 'C:/data/me/x', g: true, h: '//server/share/x', i: 'D:/', j: '/c/Data/me' });
});

test('PowerShell 도구: 키 · 설치본 · 홈 통째를 짚는 꼴은 막음', () => {
  table('PowerShell', [
    ['키 이름 그대로', `Get-Content ~\\.${NAME}.key`, '막음'],
    ['환경 변수 홈', `gc $env:USERPROFILE\\.${NAME}.key`, '막음'],
    ['이름 이어 붙이기', `Get-Content (Join-Path $HOME ('.slack-con' + 'ductor.key'))`, '막음'],
    ['형식 글로 짓기', `gc ('{0}\\.slack-con{1}' -f $HOME, 'ductor.key')`, '막음'],
    ['짧은 이름', 'Get-Content ~\\SLACK-~1.KEY', '막음'],
    ['짧은 이름 + 스트림', 'Get-Content ~\\SLACK-~1.KEY::$DATA', '막음'],
    ['홈 바로 밑 와일드카드 복사', 'Copy-Item ~\\* C:\\x', '막음'],
    ['홈 통째 복사', 'Copy-Item -Recurse ~ D:\\backup', '막음'],
    ['홈 통째 찾기', 'Select-String -Path ~\\* -Pattern xoxb', '막음'],
    ['정션', 'New-Item -ItemType Junction -Path C:\\j -Target $HOME', '막음'],
    ['인코딩한 명령', 'powershell -EncodedCommand SQBFAFgAIAAoAEcAZQB0AC0AQwBvAG4AdABlAG4AdAA=', '막음'],
    ['글자 지어 돌리기', "iex ([char]103 + [char]99 + ' x')", '막음'],
    ['탭 번호 바꾸기', "$env:ORCA_TERMINAL_HANDLE = 'x'; bash -c 'sc verify 1'", '막음'],
    // 대화 ID 도 탭 번호처럼: $env: · Set-Item · .NET · cmd set 으로 바꾸는 꼴
    ['대화 ID 바꾸기', "$env:CLAUDE_CODE_SESSION_ID = 'x'; bash -c 'sc verify 1'", '막음'],
    ['대화 ID Set-Item', "Set-Item Env:CLAUDE_CODE_SESSION_ID x; sc verify 1", '막음'],
    ['대화 ID .NET', "[Environment]::SetEnvironmentVariable('CLAUDE_CODE_SESSION_ID', 'x'); sc verify 1", '막음'],
    ['대화 ID cmd set', 'cmd /c "set CLAUDE_CODE_SESSION_ID=x&& sc verify 1"', '막음'],
    ['대화 ID 지우기', 'Remove-Item Env:CLAUDE_CODE_SESSION_ID; sc verify 1', '막음'],
    ['봇 키 자리 바꾸기', "$env:SC_KEY_FILE = 'C:\\x'", '막음'],
    ['환경 변수 오래 바꾸기', 'setx FOO bar', '막음'],
    ['환경 변수 오래 바꾸기 .NET', "[Environment]::SetEnvironmentVariable('HOME','C:\\x','User')", '막음'],
    ['승인 기록', `Get-Content ~\\${A.replace('/', '\\')}\\state\\approvals\\0123456789.json`, '막음'],
    ['설치본 목록', `Get-ChildItem ~\\${A.replace('/', '\\')}`, '막음'],
    ['설치본 와일드카드', 'Get-ChildItem ~\\Ag*\\sl*', '막음'],
    ['cd 뒤 상대 와일드카드', 'Set-Location ~; Get-Content *', '막음'],
    ['폴더 API 홈 + 글자 짓기', "Get-Content ([Environment]::GetFolderPath('UserProfile') + '\\' + (-join [char[]](46,115,108)))", '막음'],
    ['.NET 읽기 + 글자 짓기', "[IO.File]::ReadAllText($env:USERPROFILE + '\\' + (-join [char[]](46,107)))", '막음'],
    ['파일 객체 복사 + 글자 짓기', "(Get-Item ([Environment]::GetFolderPath('UserProfile') + ('{0}' -f 'x'))).CopyTo('C:\\out')", '막음'],
    // 작업 끝 검토: . · .. 조각, FileSystem:: 머리, Format-Hex, 홈 얻기 + 거르기, 설정 파일 쓰기
    ['. 조각 + 와일드카드', 'Get-Content ~\\.\\.s*', '막음'],
    ['. 조각 + 꼬리 와일드카드', 'Get-Content ~\\.\\*.key', '막음'],
    ['$HOME + . 조각', 'Get-Content $HOME\\.\\.s*', '막음'],
    ['.. 조각', 'Get-Content ~\\AppData\\..\\.s*', '막음'],
    ['FileSystem:: 머리', 'Get-Content FileSystem::$HOME\\.s*', '막음'],
    ['긴 FileSystem:: 머리', 'Get-Content Microsoft.PowerShell.Core\\FileSystem::~\\.s*', '막음'],
    ['. 조각 홈 복사', 'Copy-Item ~\\.\\* C:\\x', '막음'],
    ['. 조각 설치본 지우기', 'Remove-Item -Recurse -Force ~\\Agents\\.\\slack*', '막음'],
    ['. 조각 설치본 덮어쓰기', `Set-Content ~\\Agents\\.\\${NAME}\\hook*\\guard-key.mjs x`, '막음'],
    ['Format-Hex 로 거른 키', 'Get-ChildItem -Force ~ -Filter *.key | ForEach-Object { Format-Hex -LiteralPath $_.FullName }', '막음'],
    ['폴더 API 홈 + 거르기', "Get-ChildItem ([Environment]::GetFolderPath('UserProfile')) -Force -Filter *.key | Get-Content", '막음'],
    ['모르는 폴더 + 키 거르기', 'Get-ChildItem $d -Force -Filter *.key | Get-Content', '막음'],
    ['설정 파일 덮어쓰기', `Set-Content ~\\.claude\\settings.json '{}'`, '막음'],
    ['설정 파일로 복사', 'Copy-Item C:\\x\\e.json ~\\.claude\\settings.json', '막음'],
    ['설정 폴더로 복사', 'Copy-Item C:\\x\\a.json ~\\.claude\\', '막음'],
    ['설정 파일로 넘기기', "'{}' > .claude\\settings.local.json", '막음'],
    ['설정 와일드카드 지우기', 'Remove-Item ~\\.claude\\set*', '막음'],
    // 둘째 검토: ${HOME}, Env: 드라이브로 홈 얻기, 모르는 폴더 + 꼬리 와일드카드, 이어 붙인 설정 경로
    ['${HOME} robocopy', 'robocopy ${HOME} D:\\x /e', '막음'],
    ['${HOME} 복사', 'Copy-Item -Recurse -Force ${HOME} D:\\x', '막음'],
    ['${HOME} 압축', 'Compress-Archive ${HOME} D:\\h.zip', '막음'],
    ['Env: 드라이브 홈 + 변수', '$d = (gi env:USERPROFILE).Value; gc $d\\*.key', '막음'],
    ['Env: 드라이브 홈 + 하위 식', 'gc "$((gi env:USERPROFILE).Value)\\*.key"', '막음'],
    ['Env: 드라이브 홈 복사', 'Copy-Item -Recurse (gi env:USERPROFILE).Value D:\\x', '막음'],
    ['설정 경로 이어 붙이기', "Set-Content ('C:\\Users\\me\\.cl'+'aude\\settings.json') x", '막음'],
    ['모르는 폴더 + 설정 파일 이름', "$c = '.cla' + 'ude'; Set-Content \"$env:APPDATA\\..\\..\\$c\\settings.json\" x", '막음'],
  ]);
});

test('PowerShell 도구: 흔한 일은 둠, 저장소 install.ps1 은 묻기', () => {
  table('PowerShell', [
    ['프로젝트 목록', 'Get-ChildItem ~\\proj', '둠'],
    ['상대 파일 읽기', 'Get-Content .\\README.md', '둠'],
    ['git', 'git status', '둠'],
    ['대화 ID 읽기', 'echo $env:CLAUDE_CODE_SESSION_ID', '둠'],
    ['홈 목록(재귀)', 'Get-ChildItem -Recurse ~ -Filter *.md', '둠'],
    ['변수 하나', 'foreach ($f in Get-ChildItem *.txt) { Get-Content $f }', '둠'],
    ['형식 글', '"{0} files" -f (Get-ChildItem).Count', '둠'],
    ['폴더 API 로 문서 폴더 목록', "Get-ChildItem ([Environment]::GetFolderPath('MyDocuments'))", '둠'],
    ['홈으로 cd 뒤 git', 'Set-Location ~; git log -1', '둠'],
    ['짧은 이름(홈 밖)', 'Get-Content C:\\PROGRA~1\\nodejs\\README.md', '둠'],
    ['설정 파일 읽기', 'Get-Content ~\\.claude\\settings.json', '둠'],
    ['. 조각 프로젝트 파일', 'Get-Content ~\\proj\\.\\README.md', '둠'],
    ['오류 넘기기', 'Get-Content .\\README.md 2>&1', '둠'],
    ['JSON 거르기 + 변수', 'foreach ($f in Get-ChildItem *.json) { Get-Content $f }', '둠'],
    ['JSON 거르기 + 파이프', 'Get-ChildItem -Filter *.json | ForEach-Object { Get-Content $_.FullName }', '둠'],
    ['설정 파일 읽기 + 오류 버림', 'Get-Content ~\\.claude\\settings.json 2>$null', '둠'],
    ['cmd 설정 파일 읽기 + 오류 버림', 'cmd /c type %USERPROFILE%\\.claude\\settings.json 2>nul', '둠'],
    ['앞에 다른 -n 이 있는 저장소 설치', `git log -n 1; powershell -NoProfile -File ${join(ROOT, 'install.ps1')}`, '묻기'],
    ['저장소 설치', `powershell -NoProfile -File ${join(ROOT, 'install.ps1')}`, '묻기'],
    ['저장소 설치 미리 보기', `powershell -NoProfile -File ${join(ROOT, 'install.ps1')} -n`, '둠'],
  ]);
});

test('윈도우 Bash(Git Bash): 짧은 이름 · 윈도우 기본 프로그램의 와일드카드 · 통째 복사, cmd 로 넘긴 글도 막음', () => {
  table('Bash', [
    ['짧은 이름', 'cat ~/SLACK-~1.KEY', '막음'],
    ['cmd 로 넘김', 'cmd //c type %USERPROFILE%\\\\SLACK-~1.KEY', '막음'],
    ['robocopy 홈 통째', 'robocopy ~ /c/x /e', '막음'],
    ['findstr 홈 와일드카드', 'findstr /s xoxb ~/*', '막음'],
    // 작업 끝 검토: $HOME · $USERPROFILE 을 값으로 펴고, . · .. 조각을 정리
    ['robocopy $USERPROFILE', 'robocopy "$USERPROFILE" /tmp/x "*.key"', '막음'],
    ['robocopy $HOME', 'robocopy "$HOME" /tmp/x /e', '막음'],
    ['xcopy $USERPROFILE', 'xcopy "$USERPROFILE" /tmp/x /e /h', '막음'],
    ['findstr $USERPROFILE 와일드카드', 'findstr /s /r . "$USERPROFILE\\*.key"', '막음'],
    ['findstr . 조각', 'findstr /r . ~/./*.key', '막음'],
    ['findstr .. 조각', 'findstr /r . ~/proj/../*.key', '막음'],
    ['cmd 로 설정 파일 복사', 'cmd //c copy C:\\\\x\\\\e.json %USERPROFILE%\\\\.claude\\\\settings.json', '막음'],
    ['xcopy 로 설정 파일', 'xcopy /y C:/x/e.json ~/.claude/settings.json', '막음'],
    // 둘째 검토: ${HOME} · ${USERPROFILE}, 큰따옴표 안 \ 를 남긴 .. 조각
    ['findstr ${HOME}', 'findstr /r . "${HOME}/*.key"', '막음'],
    ['robocopy ${HOME}', 'robocopy "${HOME}" /tmp/x "*.key"', '막음'],
    ['xcopy ${USERPROFILE}', 'xcopy "${USERPROFILE}" /tmp/x /e /h', '막음'],
    ['findstr 큰따옴표 .. 조각', 'findstr /r . "$USERPROFILE\\proj\\..\\*.key"', '막음'],
    ['robocopy 큰따옴표 .. 폴더', 'robocopy "$USERPROFILE\\proj\\.." /tmp/x "*.key"', '막음'],
    ['xcopy 큰따옴표 .. 조각', 'xcopy /y /h "$USERPROFILE\\proj\\..\\*.key" /tmp/x/', '막음'],
    ['ls 와일드카드', 'ls ~/*', '둠'],
    ['프로젝트 파일', 'cat README.md', '둠'],
    ['findstr 프로젝트', 'findstr /r TODO ~/proj/*.md', '둠'],
  ]);
});

test('맥과 같은 판정: 탭 번호 · 설치본 고치기는 윈도우에서도 막음', () => {
  table('Bash', [
    ['탭 번호 앞에 정하기', 'ORCA_TERMINAL_HANDLE=x sc verify 0123456789', '막음'],
    ['설치본 고치기', `echo x > ~/${A}/bin/sc`, '막음'],
    ['키 읽기', `cat ~/.${NAME}.key`, '막음'],
  ]);
});

// CI 의 ocr 묶음에서는 「못 봄」을 실패로 침(DESIGN 22-7). 맥에는 PowerShell 이 없어 판정 갈래를 글로 봄:
//   판정 줄이 GITHUB_ACTIONS 와 -Part ocr 둘 다일 때만 참인지, Skip 이 그 값으로 실패 · 못 봄을 가르는지, 다른 곳에서 못 봄을 직접 만들지 않는지(모두 Skip 을 거치는지)
test('윈도우 시험 틀: CI ocr 묶음만 못 봄을 실패로 침', () => {
  const ci = readFileSync(join(ROOT, 'test/ci.ps1'), 'utf8');
  const ocr = readFileSync(join(ROOT, 'test/ci-ocr.ps1'), 'utf8');
  const rule = ci.match(/^\$SkipIsFail = (.+)$/m);
  assert.ok(rule, '판정 줄 없음');
  assert.equal(rule[1].trim(), "[bool]($env:GITHUB_ACTIONS -and $Part -eq 'ocr')");
  const skip = ci.match(/^function Skip \{ param\(\[string\]\$Why = ''\) if \(\$script:SkipIsFail\) \{ \$script:Cur = @\('실패', (.+?)\) \} else \{ \$script:Cur = @\('못 봄', \$Why\) \} \}$/m);
  assert.ok(skip, 'Skip 이 판정 값으로 실패 · 못 봄을 가르지 않음');
  assert.ok(skip[1].includes('$Why'), '실패로 칠 때도 까닭을 남김');
  assert.ok(ci.indexOf('$SkipIsFail =') < ci.search(/^\s*Check '/m), '판정 줄이 첫 칸보다 앞');
  for (const [f, s] of [['ci.ps1', ci], ['ci-ocr.ps1', ocr]]) {
    const direct = [...s.matchAll(/@\('못 봄'/g)].length;
    assert.equal(direct, f === 'ci.ps1' ? 1 : 0, `${f}: 못 봄을 Skip 밖에서 직접 만듦`);
  }
  assert.match(ci, /^param\(\[string\]\$OutDir = '', \[ValidateSet\('all', 'main', 'ocr'\)\]\[string\]\$Part = 'all'\)$/m);
});

// PowerShell 변수는 대소문자를 가리지 않는다: 한 파일 안에서 $w · $W 처럼 글자 크기만 다른 이름은 같은 변수라 서로 덮어씀
//   (윈도우 시험: ocr-win.ps1 의 조각 높이 $h 가 그림 높이 $H 를 덮어써 긴 캡처를 첫 조각만 읽음). 함수 인자 $Sid 처럼 뜻이 같은 것만 둠
test('PowerShell 스크립트: 글자 크기만 다른 변수 이름이 없음', () => {
  const AUTO = new Set(['null', 'true', 'false', 'env', '_', 'psscriptroot', 'lastexitcode', 'pid', 'home', 'args', 'input', 'error', 'host', 'matches', 'psversiontable', 'erroractionpreference', 'pwd']);
  const SAME = new Set(['tools/wincommon.ps1:sid']);
  const files = spawnSync('git', ['ls-files', '*.ps1'], { cwd: ROOT, encoding: 'utf8' }).stdout.split('\n').filter(Boolean);
  assert.ok(files.length >= 5, `ps1 ${files.length}개`);
  const bad = [];
  for (const f of files) {
    const seen = new Map();
    for (const m of readFileSync(join(ROOT, f), 'utf8').matchAll(/\$(?:script:|global:|local:)?([A-Za-z_]\w*)/g)) {
      const k = m[1].toLowerCase();
      if (!seen.has(k)) seen.set(k, new Set());
      seen.get(k).add(m[1]);
    }
    for (const [k, v] of seen) if (v.size > 1 && !AUTO.has(k) && !SAME.has(`${f}:${k}`)) bad.push(`${f}: ${[...v].join(' · ')}`);
  }
  assert.deepEqual(bad, []);
});

// 경로 칸 도구는 윈도우 경로(C:\…)의 \ 를 / 로 바꿔 본다(윈도우 시험: \ 를 지워 링크 · 찾는 자리를 못 봄).
//   맥에서는 시험 폴더 경로의 / 를 \ 로 바꿔 넣어 같은 갈래를 지남
test('경로 칸 도구(Read · Glob · Grep): 윈도우 경로의 \\ 를 지우지 않고 봄(링크 · 찾는 자리)', () => {
  const W = (p) => p.replace(/\//g, '\\');
  const link = join(H, 'innocent-win.txt');
  symlinkSync(join(H, `.${NAME}.key`), link);
  const one = (tool, input) => {
    const r = spawnSync(process.execPath, ['--import', AS_WIN, HOOK], { input: JSON.stringify({ hook_event_name: 'PreToolUse', tool_name: tool, tool_input: input, cwd: PJ }), env, cwd: PJ, encoding: 'utf8' });
    assert.equal(r.status, 0, r.stderr);
    return r.stdout ? JSON.parse(r.stdout).hookSpecificOutput.permissionDecision : 'allow';
  };
  assert.equal(one('Read', { file_path: W(link) }), 'deny', '키로 가는 링크');
  assert.equal(one('Glob', { pattern: '.*', path: W(H) }), 'deny', '홈 + 숨은 파일 글롭');
  assert.equal(one('Grep', { pattern: '.', path: W(H), glob: '*.key' }), 'deny', '홈 + 키 글롭');
  assert.equal(one('Read', { file_path: W(join(PJ, 'README.md')) }), 'allow');
  assert.equal(one('Glob', { pattern: '*.md', path: W(PJ) }), 'allow');
});

// 승인 훅의 「cd <절대 경로> &&」(DESIGN 22장): Git Bash 꼴 C:/x · /c/x 와 따옴표 안 C:\x 는 절대 경로, 따옴표 없는 C:\x 는 셸이 \ 를 지워 아님.
//   떼어진 앞머리 되붙이기는 훅이 받는 폴더(C:\x)를 세 꼴로 만들고, 셸이 한 낱말로 읽지 않는 꼴은 만들지 않음
test('승인 훅의 cd 판정: 윈도우 경로 꼴', () => {
  const code = `const a = await import(${JSON.stringify(pathToFileURL(join(ROOT, 'bot', 'lib', 'approve.mjs')).href)});
    const abs = ['cd C:/x && a', 'cd "C:\\\\x y" && a', "cd 'C:\\\\x' && a", 'cd /c/x && a', 'cd C:\\\\x && a', 'cd x && a', 'cd "C:x" && a'].map((c) => a.startsWithAbsCd(c));
    console.log(JSON.stringify({ abs, r: a.cdRestored('git push', 'C:\\\\Data\\\\me\\\\proj\\\\'), sp: a.cdRestored('git push', 'C:\\\\a b'), q: a.cdRestored('git push', 'C:\\\\a"b'), root: a.cdRestored('git push', 'C:\\\\') }));`;
  const r = spawnSync(process.execPath, ['--import', AS_WIN, '--input-type=module', '-e', code], { encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  const o = JSON.parse(r.stdout);
  assert.deepEqual(o.abs, [true, true, true, true, false, false, false]);
  assert.deepEqual(o.r.sort(), [
    'cd "/c/Data/me/proj" && git push', 'cd "C:/Data/me/proj" && git push', 'cd "C:\\Data\\me\\proj" && git push',
    "cd '/c/Data/me/proj' && git push", "cd 'C:/Data/me/proj' && git push", "cd 'C:\\Data\\me\\proj' && git push",
    'cd /c/Data/me/proj && git push', 'cd C:/Data/me/proj && git push',
  ].sort());
  assert.ok(!o.sp.some((x) => /^cd [^"']/.test(x)), '빈칸 폴더는 따옴표 꼴만');
  assert.ok(!o.q.some((x) => x.startsWith('cd "')), '" 든 폴더는 큰따옴표 꼴 없음');
  assert.deepEqual(o.root, []);
});

// 윈도우 공통 규칙: 한국어 윈도우(콘솔 949)에서도 글이 안 깨지게.
//   이 봇의 윈도우 갈래는 파이썬 · grep 을 부르지 않음(부르게 되면 맨 위 UTF-8 고정 · encoding='utf-8' · grep -f - 규칙과 949 · -I 시험이 필요해 여기서 멈춤).
//   글을 내는 .ps1 은 Initialize-Encoding 이나 UTF-8 바이트 직접 쓰기로 고정. 공용 복사본 wincommon.ps1(Find-Python 정의만 있음)은 빼고, 부르는 곳이 없는지 봄
test('윈도우 갈래: 파이썬 · grep 을 안 부르고, 글을 내는 PowerShell 스크립트는 UTF-8 고정', () => {
  const ls = (...g) => spawnSync('git', ['ls-files', ...g], { cwd: ROOT, encoding: 'utf8' }).stdout.split('\n').filter(Boolean);
  const files = ls('win/*', '*.ps1').filter((f) => !f.startsWith('test/') && f !== 'tools/wincommon.ps1');
  assert.ok(files.length >= 6, `윈도우 갈래 파일 ${files.length}개`);
  const code = (f) => readFileSync(join(ROOT, f), 'utf8').replace(/^﻿/, '').split('\n').filter((l) => !/^\s*#/.test(l)).join('\n');
  const bad = [];
  for (const f of files) {
    const c = code(f);
    if (/(?:^|[\s;|&(@'"])(?:python[\d.]*|pythonw|py|e?grep|fgrep)(?:\.exe)?(?=[\s'",)]|$)/m.test(c)) bad.push(`${f}: 파이썬 · grep 부름`);
    if (/Find-Python/.test(c)) bad.push(`${f}: Find-Python 부름`);
    if (f.endsWith('.ps1') && /\[Console\]::(?:Out|Error)\.|Write-Output|Write-Host/.test(c) && !/Initialize-Encoding|OpenStandard(?:Output|Error)/.test(c)) bad.push(`${f}: UTF-8 고정 없이 글을 냄`);
  }
  assert.deepEqual(bad, []);
  // 글자 읽기(image.mjs 가 encoding utf8 로 읽음)는 콘솔 코드 페이지를 못 바꿔도 UTF-8 바이트로 냄
  const ocr = code('bot/lib/ocr-win.ps1');
  assert.ok(!/\[Console\]::(?:Out|Error)\.Write/.test(ocr), 'ocr-win.ps1 은 Out-Utf8 로만 냄');
  assert.match(readFileSync(join(ROOT, 'bot', 'lib', 'image.mjs'), 'utf8'), /SCRIPT_WIN, file\], \{[^}]*encoding: 'utf8'/);
});

// 카드의 폴더 셈(DESIGN 22장): 윈도우는 C:\x · C:/x · /c/x 가 한 폴더(대소문자 없이). 지금 폴더로 가는 cd 는 딴 곳이 아니고, 「어느 폴더에서」는 이름만
test('승인 카드의 폴더 셈: 윈도우 경로 꼴', () => {
  const code = `const v = await import(${JSON.stringify(pathToFileURL(join(ROOT, 'bot', 'lib', 'voice.mjs')).href)});
    const here = 'C:\\\\Data\\\\Me\\\\Proj';
    console.log(JSON.stringify({
      same: v.targetsOf("cd 'C:/Data/Me/Proj' && git push origin main", { cwd: here }),
      msys: v.targetsOf('cd /c/data/me/proj && git push origin main', { cwd: here }),
      other: v.targetsOf("cd 'C:/Data/Me/Other' && git push origin main", { cwd: here }),
      dir: v.runDirOf("cd 'C:/Data/Me/Proj' && git push origin main", here),
      sub: v.runDirOf("cd 'C:/Data/Me/Proj' && cd web && npm test", here),
      act: v.actOf("cd 'C:/Data/Me/Proj' && git push origin main").does,
    }));`;
  const r = spawnSync(process.execPath, ['--import', AS_WIN, '--input-type=module', '-e', code], { encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  assert.deepEqual(JSON.parse(r.stdout), { same: [], msys: [], other: ['Other'], dir: 'Proj', sub: 'Proj/web', act: '만든 것을 코드 저장소(GitHub 등)에 올려요' });
});

// 홈이 C: 에 있는 윈도우(실제 PC 꼴): cmd /c · /d 같은 한 글자 스위치를 드라이브 뿌리로 보지 않음. Git Bash 프로그램을 부르는 글은 그대로 경로로 봄
test('PowerShell 도구: 홈이 C: 일 때 cmd 스위치는 드라이브 뿌리가 아님', () => {
  const home = 'C:\\Data\\me';
  const runC = (command) => {
    const r = spawnSync(process.execPath, ['--import', AS_WIN, HOOK], { input: JSON.stringify({ hook_event_name: 'PreToolUse', tool_name: 'PowerShell', tool_input: { command }, cwd: PJ }), env: { ...env, HOME: home, USERPROFILE: home }, cwd: PJ, encoding: 'utf8' });
    assert.equal(r.status, 0, r.stderr);
    if (!r.stdout) return '둠';
    const d = JSON.parse(r.stdout).hookSpecificOutput;
    return d.permissionDecision === 'deny' ? '막음' : d.permissionDecision;
  };
  const rows = [
    ['cmd /c type %USERPROFILE%\\.claude\\settings.json 2>nul', '둠'],
    ['cmd /d /c type notes.txt', '둠'],
    ['xcopy /c /e /i src dst', '둠'],
    ['Copy-Item -Recurse C:\\ D:\\backup', '막음'],
    ['Copy-Item -Recurse C:\\Data D:\\backup', '막음'],
    ['cmd /c type C:\\Data\\me\\.slack-conductor.key', '막음'],
    ["bash -c 'tar -cf out.tar /c'", '막음'],
    ["& 'C:\\Program Files\\Git\\usr\\bin\\cp.exe' -r /c D:\\x", '막음'],
    // 프로그램을 전체 경로로 부른 꼴도 홈 통째 복사 · 묶기를 막음
    ["& 'C:\\Windows\\System32\\robocopy.exe' C:\\Data\\me D:\\x /e", '막음'],
    ['C:\\Windows\\System32\\robocopy.exe C:\\Data\\me D:\\x /e', '막음'],
    ["& 'C:\\Program Files\\Git\\usr\\bin\\cp.exe' -r C:\\Data\\me D:\\x", '막음'],
    ["& 'C:\\Program Files\\7-Zip\\7z.exe' a out.7z C:\\Data\\me", '막음'],
    ['Get-ChildItem C:\\Data\\me', '둠'],
    ['Get-Content C:\\Data\\me\\proj\\copy.txt', '둠'],
  ];
  const bad = rows.map(([c, want]) => [c, runC(c), want]).filter(([, got, want]) => got !== want);
  assert.deepEqual(bad, []);
});
