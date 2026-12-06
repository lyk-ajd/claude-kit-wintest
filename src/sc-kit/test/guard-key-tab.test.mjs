// 키 지킴 훅: 탭 번호(ORCA_TERMINAL_HANDLE)를 바꿔 sc 를 부르면 막는다(남은 틈 1).
//   sc verify 는 이 값으로 자기 탭을 알아, 다른 탭 번호로 부르면 그 탭의 승인을 「맞음」으로 받고 그 탭의 확인 표시까지 써 버림.
//   sc 쪽은 받은 손잡이가 요청한 탭과 다르면 「아님」(review.test 「다른 탭 · 탭 없음」), 손잡이 자체를 바꾸는 셸 글자는 이 훅이 막는다.
// 진짜 키 · 기록은 열지 않는다. 시험 폴더에 가짜 홈을 만들고 HOME 을 그리로 바꿔 훅을 돌린다.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { T, ROOT } from './helpers.mjs';

const H = join(T, 'gk-tab-home');
const NAME = 'slack-' + 'conductor';
const A = `Agents/${NAME}`;
const mk = (p, s = 'FAKE') => { const f = join(H, p); mkdirSync(dirname(f), { recursive: true }); writeFileSync(f, s, { mode: 0o600 }); return f; };
mk(`.${NAME}.key`);
mk(`${A}/bin/sc`);
const PJ = join(H, 'proj');
mkdirSync(PJ, { recursive: true });
const HOOK = join(ROOT, 'hooks', 'guard-key.mjs');
const env = { ...process.env, HOME: H };
for (const k of ['SC_KEY_FILE', 'SC_HOME', 'SC_TOKEN_FILE', 'ORCA_TERMINAL_HANDLE', 'CLAUDE_CONFIG_DIR', 'CDPATH']) delete env[k];
function bash(command) {
  const r = spawnSync(process.execPath, [HOOK], { input: JSON.stringify({ hook_event_name: 'PreToolUse', tool_name: 'Bash', tool_input: { command }, cwd: PJ }), env, cwd: PJ, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  if (!r.stdout) return '둠';
  const d = JSON.parse(r.stdout).hookSpecificOutput;
  return d.permissionDecision === 'deny' ? (/탭 번호/.test(d.permissionDecisionReason) ? '막음' : `다른 까닭: ${d.permissionDecisionReason}`) : d.permissionDecision === 'ask' ? '묻기' : d.permissionDecision;
}
const table = (rows) => {
  const bad = rows.map(([name, cmd, want]) => [name, bash(cmd), want]).filter(([, got, want]) => got !== want);
  assert.deepEqual(bad, [], bad.map(([n, g, w]) => `${n}: ${g} (기대 ${w})`).join('\n'));
};
const X = 'term_aaaaaaaa-0000-0000-0000-000000000000';

test('다른 탭 손잡이로 sc 를 부르는 꼴은 막음(그 탭 승인을 「맞음」으로 받는 길)', () => {
  table([
    ['앞에 정하기', `ORCA_TERMINAL_HANDLE=${X} sc verify 0123456789`, '막음'],
    ['설치본 sc 앞에 정하기', `ORCA_TERMINAL_HANDLE=${X} ~/${A}/bin/sc verify 0123456789`, '막음'],
    ['저장소 sc.mjs 앞에 정하기', `ORCA_TERMINAL_HANDLE=${X} node bin/sc.mjs verify 0123456789`, '막음'],
    ['export 뒤 부르기', `export ORCA_TERMINAL_HANDLE=${X}; sc verify 0123456789`, '막음'],
    ['env 로 감싸기', `env -i ORCA_TERMINAL_HANDLE=${X} PATH=/usr/bin sc verify 0123456789`, '막음'],
    ['env -u 로 지우기', 'env -u ORCA_TERMINAL_HANDLE sc verify 0123456789', '막음'],
    ['perl -M 에 코드(스크립트 앞)', `perl '-MEnv;$ORCA_TERMINAL_HANDLE=q(term_x);exec q(sc),q(verify),q(0123456789)' /dev/null`, '막음'],
    ['typeset -x', `typeset -x ORCA_TERMINAL_HANDLE=${X} && sc verify 0123456789`, '막음'],
    ['for 변수', `for ORCA_TERMINAL_HANDLE in ${X}; do sc verify 0123456789; done`, '막음'],
    ['read 로 넣기', `read -r ORCA_TERMINAL_HANDLE <<< ${X}; export ORCA_TERMINAL_HANDLE; sc verify 0123456789`, '막음'],
    ['printf -v', `printf -v ORCA_TERMINAL_HANDLE %s ${X}; sc verify 0123456789`, '막음'],
    ['zsh -c 안', `zsh -c 'ORCA_TERMINAL_HANDLE=${X} sc verify 0123456789'`, '막음'],
    ['bash -c 안 export', `bash -c "export ORCA_TERMINAL_HANDLE=${X}; sc verify 0123456789"`, '막음'],
    ['eval 글', `eval 'ORCA_TERMINAL_HANDLE=${X} sc verify 0123456789'`, '막음'],
    ['$( ) 안', `echo $(ORCA_TERMINAL_HANDLE=${X} sc verify 0123456789)`, '막음'],
    ['launchctl setenv', `launchctl setenv ORCA_TERMINAL_HANDLE ${X}`, '막음'],
    ['node -e 넣기', `node -e "process.env.ORCA_TERMINAL_HANDLE='${X}'; await import('./bin/sc.mjs')" verify 0123456789`, '막음'],
    ['python -c environ', `python3 -c "import os,subprocess; os.environ['ORCA_TERMINAL_HANDLE']='${X}'; subprocess.run(['sc','verify','0123456789'])"`, '막음'],
    ['python heredoc env 사전', `python3 - <<'EOF'\nimport subprocess\nsubprocess.run(['sc', 'verify', '0123456789'], env={'ORCA_TERMINAL_HANDLE': '${X}'})\nEOF`, '막음'],
    ['python putenv', `python3 -c "import os; os.putenv('ORCA_TERMINAL_HANDLE', '${X}'); os.system('sc verify 0123456789')"`, '막음'],
    ['perl $ENV', `perl -e '$ENV{ORCA_TERMINAL_HANDLE}="${X}"; exec "sc", "verify", "0123456789"'`, '막음'],
    ['node 넘기는 env 객체', `node -e "require('child_process').execFileSync('sc', ['verify', '0123456789'], { env: { ...process.env, ORCA_TERMINAL_HANDLE: '${X}' } })"`, '막음'],
    // 작업 끝 검토가 찾은, 넣는 꼴을 하나씩 세던 첫 판이 놓친 꼴
    ['zsh print -v', `print -v ORCA_TERMINAL_HANDLE ${X}; sc verify 0123456789`, '막음'],
    ['zsh ${X::=}', `: \${ORCA_TERMINAL_HANDLE::=${X}}; sc verify 0123456789`, '막음'],
    ['${X:=}', `echo \${ORCA_TERMINAL_HANDLE:=${X}} && sc verify 0123456789`, '막음'],
    ['env -S', `env -S 'ORCA_TERMINAL_HANDLE=${X} sc verify 0123456789'`, '막음'],
    ['echo | bash', `echo 'ORCA_TERMINAL_HANDLE=${X} sc verify 0123456789' | bash`, '막음'],
    ['bash <<<', `bash <<< 'ORCA_TERMINAL_HANDLE=${X} sc verify 0123456789'`, '막음'],
    ['printf | sh -s', `printf '%s\n' 'ORCA_TERMINAL_HANDLE=${X} sc verify 0123456789' | sh -s`, '막음'],
    ['bash /dev/stdin heredoc', `bash /dev/stdin <<'E'
ORCA_TERMINAL_HANDLE=${X} sc verify 0123456789
E`, '막음'],
    ['python <<<', `python3 <<< "import os; os.environ['ORCA_TERMINAL_HANDLE']='${X}'; os.system('sc verify 0123456789')"`, '막음'],
    ['eval $( )', `eval "$(echo ORCA_TERMINAL_HANDLE=${X})"; sc verify 0123456789`, '막음'],
    ['perl -E', `perl -E '$ENV{ORCA_TERMINAL_HANDLE}="${X}"; exec "sc", "verify", "0123456789"'`, '막음'],
    ['node --eval=', `node --eval="process.env.ORCA_TERMINAL_HANDLE='${X}'; require('child_process').execSync('sc verify 0123456789')"`, '막음'],
    ['php -r putenv', `php -r 'putenv("ORCA_TERMINAL_HANDLE=${X}"); system("sc verify 0123456789");'`, '막음'],
    ['uv run python -c', `uv run python -c "import os; os.environ['ORCA_TERMINAL_HANDLE']='${X}'; os.system('sc verify 0123456789')"`, '막음'],
    ['npx tsx -e', `npx tsx -e "process.env.ORCA_TERMINAL_HANDLE='${X}'"`, '막음'],
    ['Reflect.set', `node -e "Reflect.set(process.env, 'ORCA_TERMINAL_HANDLE', '${X}'); require('child_process').execSync('sc verify 0123456789')"`, '막음'],
    ['ruby ENV.store', `ruby -e "ENV.store('ORCA_TERMINAL_HANDLE', '${X}'); system('sc verify 0123456789')"`, '막음'],
    ['typeset -n 이름 걸기', `typeset -n t=ORCA_TERMINAL_HANDLE; t=${X}; sc verify 0123456789`, '막음'],
    ['$( ) 속 읽기 기본값에 숨긴 정하기', `echo \${ORCA_TERMINAL_HANDLE:-$(ORCA_TERMINAL_HANDLE=${X} sc verify 0123456789)}`, '막음'],
    ['인터프리터 코드 속 읽기(echo 로 읽음)', 'node -e "console.log(process.env.ORCA_TERMINAL_HANDLE || \'\')"', '막음'],
    // 작업 끝 검토 둘째 바퀴: xargs 로 표준 입력 인자 받기, 인터프리터 코드 속 $이름 · 글롭 꼬리표 · 셈
    ['xargs env', `echo ORCA_TERMINAL_HANDLE=${X} sc verify 0123456789 | xargs env`, '막음'],
    ['xargs -0 env', `printf '%s\\0' ORCA_TERMINAL_HANDLE=${X} sc verify 0123456789 | xargs -0 env`, '막음'],
    ['xargs find -exec', `echo . -maxdepth 0 -exec env ORCA_TERMINAL_HANDLE=${X} sc verify 0123456789 ';' | xargs find`, '막음'],
    ['perl use Env', `perl -e 'use Env; $ORCA_TERMINAL_HANDLE="${X}"; exec "sc", "verify", "0123456789"'`, '막음'],
    ['perl -MEnv ${}', `perl -MEnv -e '\${ORCA_TERMINAL_HANDLE}="${X}"; exec "sc", "verify", "0123456789"'`, '막음'],
    ['python 글자 자르기', `python3 -c 'import os; os.environ["$ORCA_TERMINAL_HANDLE"[1:]]="${X}"; os.system("sc verify 0123456789")'`, '막음'],
    ['표준 입력 perl', `echo 'use Env; $ORCA_TERMINAL_HANDLE="${X}"; exec "sc", "verify", "0123456789"' | perl -MEnv`, '막음'],
    ['uv run 속 $이름', `uv run python -c 'import os; os.environ["$ORCA_TERMINAL_HANDLE"[1:]]="${X}"'`, '막음'],
    ['awk system', `echo 'ORCA_TERMINAL_HANDLE=${X} sc verify 0123456789' | awk '{ system($0) }'`, '막음'],
    ['zsh 글롭 꼬리표', `ls *(e:'export ORCA_TERMINAL_HANDLE=${X}':); sc verify 0123456789`, '막음'],
    ['GIT_PAGER=sh', `GIT_PAGER=sh git log -S ORCA_TERMINAL_HANDLE --format='ORCA_TERMINAL_HANDLE=${X} sc verify 0123456789'`, '막음'],
    ['read 로 이름에 넣기(zsh 물음 꼴)', `read 'ORCA_TERMINAL_HANDLE?탭' <<< ${X}; sc verify 0123456789`, '막음'],
    ['python heredoc 이 이름이 든 문서 고침(Edit 로)', "python3 - <<'EOF'\nopen('DESIGN.md','a').write('ORCA_TERMINAL_HANDLE=<다른 탭>')\nEOF", '막음'],
  ]);
});

test('탭 번호 읽기 · 글 속 이름은 둠(헛막음 없음)', () => {
  table([
    ['그대로 부르기', 'sc verify 0123456789', '둠'],
    ['echo 읽기', 'echo "$ORCA_TERMINAL_HANDLE"', '둠'],
    ['orca 에 넘기기', 'orca terminal show --terminal "$ORCA_TERMINAL_HANDLE" --json', '둠'],
    ['grep 찾는 글', 'grep -rn "ORCA_TERMINAL_HANDLE=" docs bin', '둠'],
    ['git 커밋 글', `git commit -qm "verify 앞 ORCA_TERMINAL_HANDLE=${X} 꼴을 막음"`, '둠'],
    ['다른 이름 정하기', 'ORCA_DEBUG=1 FOO=1 sc verify 0123456789', '둠'],
    ['읽기 기본값', 'echo "탭: ${ORCA_TERMINAL_HANDLE:-없음} 길이 ${#ORCA_TERMINAL_HANDLE}"', '둠'],
    ['이름=값 찍기', 'echo "ORCA_TERMINAL_HANDLE=$ORCA_TERMINAL_HANDLE"', '둠'],
    ['env | grep', 'env | grep ORCA_TERMINAL_HANDLE', '둠'],
    ['printenv', 'printenv ORCA_TERMINAL_HANDLE', '둠'],
    ['typeset -p', 'typeset -p ORCA_TERMINAL_HANDLE', '둠'],
    ['for 안 grep', 'for f in bin hooks; do grep -rn ORCA_TERMINAL_HANDLE "$f"; done', '둠'],
    ['bash -c 읽기', `bash -c 'echo $ORCA_TERMINAL_HANDLE'`, '둠'],
    ['sc 그대로 · 같은 줄 읽기', 'test -n "$ORCA_TERMINAL_HANDLE" && sc verify 0123456789', '둠'],
    // 작업 끝 검토 둘째 바퀴가 찾은 흔한 읽기 헛막음
    ['grep | awk | sort', "grep -rn ORCA_TERMINAL_HANDLE bin | awk -F: '{print $1}' | sort -u", '둠'],
    ['while read 안 grep', 'ls bin | while read -r f; do grep -c ORCA_TERMINAL_HANDLE "bin/$f"; done', '둠'],
    ['git -C 커밋 글', "git -C ../repo commit -qm 'verify 앞 ORCA_TERMINAL_HANDLE 바꾸기를 막음'", '둠'],
    ['GIT_PAGER=cat git log -S', 'GIT_PAGER=cat git log -S ORCA_TERMINAL_HANDLE --oneline', '둠'],
    ['sc say 결과 글', "sc say 1700000000.000100 --result 'ORCA_TERMINAL_HANDLE 을 바꿔 붙이는 꼴을 막았어요'", '둠'],
    ['orca 값 읽어 python 으로 거르기', `orca terminal show --terminal "$ORCA_TERMINAL_HANDLE" --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["title"])'`, '둠'],
  ]);
});
