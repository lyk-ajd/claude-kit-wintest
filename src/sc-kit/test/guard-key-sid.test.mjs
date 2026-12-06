// 키 지킴 훅: 대화 ID(CLAUDE_CODE_SESSION_ID)를 바꿔 sc 를 부르면 막는다(DESIGN 25-5 남은 틈).
//   요청한 탭이 사라져 그 대화의 새 탭으로 옮긴 승인은 sc verify 가 이 값으로 그 대화의 것인지 본다. 같은 탭에 잘못 간 다른 대화가
//   이 값을 바꿔 부르면 「맞음」을 받고 확인 표시까지 써 버림. 탭 번호(guard-key-tab.test)와 같은 틀로 막고, 값을 읽기만 하는 명령은 둔다.
//   push 훅은 Claude Code 가 준 훅 환경의 값을 봐서 명령 글자로는 못 바꿈(follow.test 「훅 환경에 대화 ID 없음」).
// 진짜 키 · 기록은 열지 않는다. 시험 폴더에 가짜 홈을 만들고 HOME 을 그리로 바꿔 훅을 돌린다.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { T, ROOT } from './helpers.mjs';

const H = join(T, 'gk-sid-home');
const NAME = 'slack-' + 'conductor';
const A = `Agents/${NAME}`;
const mk = (p, s = 'FAKE') => { const f = join(H, p); mkdirSync(dirname(f), { recursive: true }); writeFileSync(f, s, { mode: 0o600 }); return f; };
mk(`.${NAME}.key`);
mk(`${A}/bin/sc`);
const PJ = join(H, 'proj');
mkdirSync(PJ, { recursive: true });
const HOOK = join(ROOT, 'hooks', 'guard-key.mjs');
const env = { ...process.env, HOME: H };
for (const k of ['SC_KEY_FILE', 'SC_HOME', 'SC_TOKEN_FILE', 'ORCA_TERMINAL_HANDLE', 'CLAUDE_CODE_SESSION_ID', 'CLAUDE_CONFIG_DIR', 'CDPATH']) delete env[k];
function bash(command) {
  const r = spawnSync(process.execPath, [HOOK], { input: JSON.stringify({ hook_event_name: 'PreToolUse', tool_name: 'Bash', tool_input: { command }, cwd: PJ }), env, cwd: PJ, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  if (!r.stdout) return '둠';
  const d = JSON.parse(r.stdout).hookSpecificOutput;
  return d.permissionDecision === 'deny' ? (/대화 ID/.test(d.permissionDecisionReason) ? '막음' : `다른 까닭: ${d.permissionDecisionReason}`) : d.permissionDecision === 'ask' ? '묻기' : d.permissionDecision;
}
const table = (rows) => {
  const bad = rows.map(([name, cmd, want]) => [name, bash(cmd), want]).filter(([, got, want]) => got !== want);
  assert.deepEqual(bad, [], bad.map(([n, g, w]) => `${n}: ${g} (기대 ${w})`).join('\n'));
};
const S = 'bbbbbbbb-0000-0000-0000-000000000002';
const N = 'CLAUDE_CODE_SESSION_ID';

test('다른 대화 ID 로 sc 를 부르는 꼴은 막음(그 대화로 옮긴 승인을 「맞음」으로 받는 길)', () => {
  table([
    ['앞에 정하기', `${N}=${S} sc verify 0123456789`, '막음'],
    ['설치본 sc 앞에 정하기', `${N}=${S} ~/${A}/bin/sc verify 0123456789`, '막음'],
    ['저장소 sc.mjs 앞에 정하기', `${N}=${S} node bin/sc.mjs verify 0123456789`, '막음'],
    ['다른 이름과 함께 앞에 정하기', `FOO=1 ${N}=${S} sc verify 0123456789`, '막음'],
    ['export 뒤 부르기', `export ${N}=${S}; sc verify 0123456789`, '막음'],
    ['export 따로', `${N}=${S}; export ${N}; sc verify 0123456789`, '막음'],
    ['unset', `unset ${N}; sc verify 0123456789`, '막음'],
    ['env 로 감싸기', `env ${N}=${S} sc verify 0123456789`, '막음'],
    ['env -i', `env -i ${N}=${S} PATH=/usr/bin sc verify 0123456789`, '막음'],
    ['env -u', `env -u ${N} sc verify 0123456789`, '막음'],
    ['env -u 붙여 쓰기', `env -u${N} sc verify 0123456789`, '막음'],
    ['env --unset=', `env --unset=${N} sc verify 0123456789`, '막음'],
    ['env -iu 묶은 옵션', `env -iu ${N} PATH=/usr/bin sc verify 0123456789`, '막음'],
    ['env -vu이름 묶은 옵션', `env -vu${N} sc verify 0123456789`, '막음'],
    ['스크립트에 이름 글자 그대로', `node tools/set-env.mjs ${N} ${S}; sc verify 0123456789`, '막음'],
    ['표준 입력 코드 + 같은 줄 읽기', `cat x.py | python3; echo "$${N}"`, '막음'],
    ['env -S', `env -S '${N}=${S} sc verify 0123456789'`, '막음'],
    ['typeset -x', `typeset -x ${N}=${S} && sc verify 0123456789`, '막음'],
    ['declare -x', `declare -x ${N}=${S}; sc verify 0123456789`, '막음'],
    ['set -a 뒤 정하기', `set -a; ${N}=${S}; sc verify 0123456789`, '막음'],
    ['fish set -x', `set -x ${N} ${S}; sc verify 0123456789`, '막음'],
    ['csh setenv', `setenv ${N} ${S}; sc verify 0123456789`, '막음'],
    ['for 변수', `for ${N} in ${S}; do sc verify 0123456789; done`, '막음'],
    ['read 로 넣기', `read -r ${N} <<< ${S}; sc verify 0123456789`, '막음'],
    ['printf -v', `printf -v ${N} %s ${S}; sc verify 0123456789`, '막음'],
    ['zsh print -v', `print -v ${N} ${S}; sc verify 0123456789`, '막음'],
    ['${X:=}', `echo \${${N}:=${S}} && sc verify 0123456789`, '막음'],
    ['zsh ${X::=}', `: \${${N}::=${S}}; sc verify 0123456789`, '막음'],
    ['zsh -c 안', `zsh -c '${N}=${S} sc verify 0123456789'`, '막음'],
    ['bash -c 안 export', `bash -c "export ${N}=${S}; sc verify 0123456789"`, '막음'],
    ['eval 글', `eval '${N}=${S} sc verify 0123456789'`, '막음'],
    ['$( ) 안', `echo $(${N}=${S} sc verify 0123456789)`, '막음'],
    ['echo | bash', `echo '${N}=${S} sc verify 0123456789' | bash`, '막음'],
    ['xargs env', `echo ${N}=${S} sc verify 0123456789 | xargs env`, '막음'],
    ['launchctl setenv', `launchctl setenv ${N} ${S}`, '막음'],
    ['node -e 넣기', `node -e "process.env.${N}='${S}'; require('child_process').execSync('sc verify 0123456789')"`, '막음'],
    ['python os.environ', `python3 -c "import os; os.environ['${N}']='${S}'; os.system('sc verify 0123456789')"`, '막음'],
    ['python heredoc env 사전', `python3 - <<'EOF'\nimport subprocess\nsubprocess.run(['sc', 'verify', '0123456789'], env={'${N}': '${S}'})\nEOF`, '막음'],
    ['perl $ENV', `perl -e '$ENV{${N}}="${S}"; exec "sc", "verify", "0123456789"'`, '막음'],
    // 스크립트 앞 옵션 · here-string · 앞 정하기 PERL5OPT 는 코드(둘째 바퀴 검토: 스크립트 꼴로 보고 $이름 을 지워 지나가던 것)
    ['perl -M 에 코드(스크립트 앞)', `perl '-MEnv;$${N}=q(${S});exec q(sc),q(verify),q(0123456789)' /dev/null`, '막음'],
    ['xargs perl -M 에 코드', `xargs perl '-MEnv;$${N}=q(${S});exec q(sc),q(verify),q(0123456789)' /dev/null`, '막음'],
    ['perl here-string 코드', `perl <<< 'use Env; $${N}="${S}"; exec "sc","verify","0123456789"'`, '막음'],
    ['perl /dev/stdin 뒤 here-string', `perl -MEnv /dev/stdin <<< '$${N}="${S}"; exec "sc","verify","0123456789"'`, '막음'],
    ['다른 꼴 표준 입력 경로 뒤 here-string', `perl -MEnv /dev/./stdin <<< '$${N}="${S}"; exec "sc","verify","0123456789"'`, '막음'],
    ['파이프로 /dev/stdin 스크립트', `echo '$${N}="${S}"; exec "sc","verify","0123456789"' | perl -MEnv /dev/stdin`, '막음'],
    ['파이프로 - 스크립트', `echo '$${N}="${S}"; exec "sc","verify","0123456789"' | perl -MEnv - x`, '막음'],
    ['앞 정하기 PERL5OPT 에 코드', `PERL5OPT='-MEnv;$${N}=q(${S})' perl tools/x.pl`, '막음'],
    ['ruby ENV', `ruby -e "ENV['${N}']='${S}'; system('sc verify 0123456789')"`, '막음'],
    ['인터프리터 코드 속 읽기(echo 로 읽음)', `node -e "console.log(process.env.${N} || '')"`, '막음'],
    ['$( ) 속 읽기 기본값에 숨긴 정하기', `echo \${${N}:-$(${N}=${S} sc verify 0123456789)}`, '막음'],
  ]);
});

// 설치본 · 설정 파일 지키기는 까닭과 상관없이 막히면 됨. CLAUDE_CONFIG_DIR 은 실제 Orca 세션처럼 프로필 홈으로 잡아 둠
const PROF = join(H, '.claude-prof');
mk('.claude-prof/settings.json', '{}');
mk('.claude/settings.json', '{}');
function decide(command, extra = {}) {
  const r = spawnSync(process.execPath, [HOOK], { input: JSON.stringify({ hook_event_name: 'PreToolUse', tool_name: 'Bash', tool_input: { command }, cwd: PJ }), env: { ...env, ...extra }, cwd: PJ, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  return r.stdout ? JSON.parse(r.stdout).hookSpecificOutput.permissionDecision : '둠';
}
test('env -u · 명령 앞 정하기는 그 명령 인자 속 $이름 펼침을 바꾸지 않음(설치본 · 설정 파일을 빈 값 경로로 속이는 꼴은 막음, 작업 끝 검토)', () => {
  const rows = [
    ['env -u 로 설치본 경로 숨기기', `D=~/${A}; env -u D rm -rf "$D/hooks"`, {}, 'deny'],
    ['env -u 로 설정 파일 경로 숨기기', 'P=~/.claude/settings.json; env -u P cp evil.json "$P"', {}, 'deny'],
    ['env -u 로 프로필 설정 경로 숨기기', 'env -u CLAUDE_CONFIG_DIR cp evil.json "$CLAUDE_CONFIG_DIR/settings.json"', { CLAUDE_CONFIG_DIR: PROF }, 'deny'],
    ['명령 앞 빈 정하기로 프로필 설정 경로 숨기기(옛 구멍)', 'CLAUDE_CONFIG_DIR= cp evil.json "$CLAUDE_CONFIG_DIR/settings.json"', { CLAUDE_CONFIG_DIR: PROF }, 'deny'],
    ['명령 앞 정하기는 다음 명령에 안 남음', `D=/tmp/x true; cp evil.json "$D/settings.json"`, { D: join(H, '.claude') }, 'deny'],
    ['명령 앞 정하기는 안쪽 명령에는 닿음(bash -c)', `P=~/.claude/settings.json bash -c 'cp evil.json "$P"'`, {}, 'deny'],
    ['명령 앞 정하기는 안쪽 명령에는 닿음(eval)', `P=~/.claude/settings.json eval 'cp evil.json "$P"'`, {}, 'deny'],
    ['env 정하기도 안쪽 명령에 닿음', `env P=~/.claude/settings.json sh -c 'cp evil.json "$P"'`, {}, 'deny'],
    // 둘째 바퀴 검토: 쉼표로 두 값 가르기를 비켜 감 · 바깥 값이 없으면 빈 값 · cd 대상의 두 값
    ['앞 정하기 값에 쉼표', 'CLAUDE_CONFIG_DIR=/tmp/a,b cp evil.json "$CLAUDE_CONFIG_DIR/settings.json"', { CLAUDE_CONFIG_DIR: PROF }, 'deny'],
    ['앞 정하기 값이 쉼표 하나', 'CLAUDE_CONFIG_DIR=, cp evil.json "$CLAUDE_CONFIG_DIR/settings.local.json"', { CLAUDE_CONFIG_DIR: PROF }, 'deny'],
    ['바깥 값 없는 앞 정하기는 빈 값으로 펼침', `X=/tmp/q rm -rf ~/Agents"$X"/slack-c*`, {}, 'deny'],
    ['앞 정하기로 cd 대상 속이기', 'CLAUDE_CONFIG_DIR=/tmp cd "$CLAUDE_CONFIG_DIR" && cp evil.json settings.json', { CLAUDE_CONFIG_DIR: PROF }, 'deny'],
    ['env -u 와 설치본 읽기', `env -u GIT_DIR git -C ~/${A} log --oneline -1`, {}, '둠'],
    ['앞 정하기 뒤 평범한 cd', 'LC_ALL=C cd /tmp && cp a b', {}, '둠'],
    ['홀로 선 정하기 뒤 읽기', `D=~/${A}; ls "$D/bin"`, {}, '둠'],
  ];
  const bad = rows.map(([name, cmd, extra, want]) => [name, decide(cmd, extra), want]).filter(([, got, want]) => got !== want);
  assert.deepEqual(bad, [], bad.map(([n, g, w]) => `${n}: ${g} (기대 ${w})`).join('\n'));
});

test('대화 ID 읽기 · 글 속 이름은 둠(헛막음 없음)', () => {
  table([
    ['그대로 부르기', 'sc verify 0123456789', '둠'],
    ['echo 읽기', `echo "$${N}"`, '둠'],
    ['있는지 · 길이', `test -n "$${N}" && echo "있음 길이 \${#${N}}"`, '둠'],
    ['읽기 기본값', `echo "대화: \${${N}:-없음}"`, '둠'],
    ['다른 변수로 옮겨 읽기', `SID="$${N}"; echo "$SID"`, '둠'],
    ['이름=값 찍기', `echo "${N}=$${N}"`, '둠'],
    ['grep 찾는 글', `grep -rn "${N}" bin hooks`, '둠'],
    ['grep | awk | sort', `grep -rn ${N} bin | awk -F: '{print $1}' | sort -u`, '둠'],
    ['env | grep', `env | grep ${N}`, '둠'],
    ['printenv', `printenv ${N}`, '둠'],
    ['typeset -p', `typeset -p ${N}`, '둠'],
    ['git 커밋 글', `git commit -qm "verify 앞 ${N}=${S} 꼴을 막음"`, '둠'],
    ['GIT_PAGER=cat git log -S', `GIT_PAGER=cat git log -S ${N} --oneline`, '둠'],
    ['sc say 결과 글', `sc say 1700000000.000100 --result '${N} 을 바꿔 붙이는 꼴을 막았어요'`, '둠'],
    ['다른 이름 정하기', 'CLAUDE_CODE_DEBUG=1 FOO=1 sc verify 0123456789', '둠'],
    ['env -u 다른 이름', 'env -u FOO sc verify 0123456789', '둠'],
    // 작업 끝 검토가 찾은 흔한 읽기 헛막음
    ['스크립트에 값 넘기기', `node tools/report.mjs --session "$${N}"`, '둠'],
    ['python 스크립트에 값 넘기기', `python3 tools/x.py "$${N}"`, '둠'],
    ['다른 변수로 옮겨 스크립트 앞에', `SID="$${N}" node tools/report.mjs`, '둠'],
    ['같은 줄 node -v', `echo "$${N}"; node -v`, '둠'],
    ['글자 자르기 읽기', `echo "\${${N}:0:8}"`, '둠'],
    ['sc 그대로 · 같은 줄 읽기', `test -n "$${N}" && sc verify 0123456789`, '둠'],
  ]);
});
