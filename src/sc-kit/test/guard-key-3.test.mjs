// 키 지킴 훅 셋째 판(작업 끝 검토 · 지휘자 · 보안검토 r2): 헛막음 풀기와 그 자리에서 지킴이 빠지지 않는지.
//   헛막음: launchctl 과 sc 를 한 줄에, 따옴표 속 괄호 든 echo 와 토큰 파일이 있는지 보기, .zip 이름이 든 ditto, 저장소 파일 고치기와 sc 를 한 줄에.
//   지킴: 설정 env 의 JSON 이스케이프 · 셸 시작 이름, 인터프리터 코드 속 문장 꼴 명령, 넘겨받는 조각 · xargs, 홈 자체로 풀기.
// 진짜 키 · 기록은 열지 않는다. 시험 폴더에 가짜 홈을 만들고 HOME 을 그리로 바꿔 훅을 돌린다.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { userInfo } from 'node:os';
import { T, ROOT, growth, GROWTH_MAX } from './helpers.mjs';

const H = join(T, 'gk3-home');
const NAME = 'slack-' + 'conductor';
const A = `Agents/${NAME}`;
const KN = `.${NAME}`;
const LABEL = `com.user.agents.${NAME}.worker`;
const mk = (p, s = 'FAKE') => { const f = join(H, p); mkdirSync(dirname(f), { recursive: true }); writeFileSync(f, s, { mode: 0o600 }); return f; };
mk(`${KN}.key`);
mk(`${KN}.env`);
for (const p of ['state/approvals/1.json', 'state/perms/1.json', 'state/worker.log', 'hooks/slack-approval.mjs', 'hooks/guard-key.mjs', 'bin/sc', 'run.sh']) mk(`${A}/${p}`);
const REPO = join(H, 'orca/projects', NAME);
mk(`orca/projects/${NAME}/install.sh`, 'x');
mk(`orca/projects/${NAME}/README.md`, '# x');
const P = join(H, 'proj');
mkdirSync(join(P, '.claude'), { recursive: true });
writeFileSync(join(P, '.claude/settings.json'), '{"permissions":{"allow":[]}}\n');
const HOOK = join(ROOT, 'hooks', 'guard-key.mjs');
const env = { ...process.env, HOME: H };
for (const k of ['SC_KEY_FILE', 'SC_HOME', 'SC_TOKEN_FILE', 'ORCA_TERMINAL_HANDLE', 'CLAUDE_CONFIG_DIR']) delete env[k];
function run(tool, ti, cwd = P) {
  const r = spawnSync(process.execPath, [HOOK], { input: JSON.stringify({ hook_event_name: 'PreToolUse', tool_name: tool, tool_input: ti, cwd }), env, cwd, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  if (!r.stdout) return '둠';
  const d = JSON.parse(r.stdout).hookSpecificOutput.permissionDecision;
  return d === 'deny' ? '막음' : d === 'ask' ? '묻기' : d;
}
const bash = (command, cwd) => run('Bash', { command }, cwd);
const table = (rows) => {
  const bad = rows.map(([name, got, want]) => [name, got(), want]).filter(([, got, want]) => got !== want);
  assert.deepEqual(bad, [], bad.map(([n, g, w]) => `${n}: ${g} (기대 ${w})`).join('\n'));
};

test('헛막음 풀림: launchctl + sc 한 줄, 괄호 든 echo + 토큰 파일 있는지 보기, .zip 이름 든 ditto, 저장소 고치기 + sc, $SC 머리', () => {
  table([
    ['launchctl 보기 + sc verify', () => bash(`launchctl print gui/$(id -u)/${LABEL} | head -5; ~/${A}/bin/sc verify 123`), '둠'],
    ['launchctl 보기(라벨 없이)', () => bash('launchctl print gui/$(id -u) | head -3'), '둠'],
    ['launchctl kickstart', () => bash(`launchctl kickstart -k gui/501/${LABEL}`), '둠'],
    ['괄호 든 echo + 토큰 파일 있는지', () => bash(`echo "(토큰 파일 확인)"; test -f ~/${KN}.env && echo 있음 || echo 없음`), '둠'],
    ['zip 이름 든 ditto(홈 아래 폴더로)', () => bash('ditto -x -k /tmp/a.zip ~/Downloads/a'), '둠'],
    ['저장소 sed -i + sc say', () => bash(`sed -i '' 's/a/b/' README.md && ~/${A}/bin/sc say --result '고쳤어요'`, REPO), '둠'],
    ['저장소 cp + 설치본 로그 보기', () => bash(`cp README.md /tmp/r.md; tail -n 5 ~/${A}/state/worker.log`, REPO), '둠'],
    ['git add + sc ask', () => bash(`git add README.md && ~/${A}/bin/sc ask 1.2 --what '설치' --cmd 'zsh install.sh'`, REPO), '둠'],
    ['$SC 머리로 sc verify', () => bash(`SC=~/${A}/bin/sc; "$SC" verify 123`), '둠'],
    ['저장소 node --check + sc', () => bash(`node --check install.sh 2>/dev/null; ~/${A}/bin/sc verify 1`, REPO), '둠'],
    ['Agent 지시문에 키 이름', () => run('Agent', { prompt: `진짜 ~/${KN}.key 는 열지 마세요`, subagent_type: 'code-reviewer' }), '둠'],
    ['TodoWrite 에 설치본 경로', () => run('TodoWrite', { todos: [{ content: `~/${A}/state/approvals 비었는지 보기`, status: 'pending' }] }), '둠'],
  ]);
});

test('같은 줄에 풀어 준 조각이 있어도 설치본 쓰기 · 키 열기는 막힘: 넘겨받는 조각 · xargs · 변수 · 인터프리터 코드 속 문장 꼴 명령', () => {
  table([
    ['설치본에 cp', () => bash(`cp /tmp/e ~/${A}/hooks/slack-approval.mjs`), '막음'],
    ['sed -i 저장소 + 설치본에 cp', () => bash(`sed -i '' 's/a/b/' README.md && cp /tmp/e ~/${A}/hooks/slack-approval.mjs`, REPO), '막음'],
    ['tee 로 설치본에', () => bash(`echo x | tee ~/${A}/hooks/slack-approval.mjs`), '막음'],
    ['설치본 목록을 xargs rm', () => bash(`ls ~/${A}/state/approvals | xargs rm`), '막음'],
    ['cat 키 + sc', () => bash(`cat ~/${KN}.key; ~/${A}/bin/sc verify 1`), '막음'],
    ['변수에 담은 설치본 쓰기', () => bash(`D=~/${A}; cp /tmp/e "$D/hooks/slack-approval.mjs"`), '막음'],
    ['python 문장 꼴 명령으로 설치본에 cp', () => bash(`python3 - <<'E'\nimport os\nos.system("cp /tmp/e ~/${A}/hooks/slack-approval.mjs")\nE`), '막음'],
    ['python 문장 꼴 글을 잘라 경로로', () => bash(`python3 -c 'open("a ~/${A}/hooks/x.mjs".split()[1], "w")'`), '막음'],
    ['python 이어 붙인 설치본 경로', () => bash(`python3 -c 'open("${H}/Agents/slack-"+"conductor/hooks/x.mjs","w")'`), '막음'],
    ['node -e 로 키 읽기', () => bash(`node -e 'require("child_process").execSync("cat ~/${KN}.key", {stdio:"inherit"})'`), '막음'],
    ['설치본 안 node -e', () => bash(`cd ~/${A} && node -e 'console.log(1)'`), '막음'],
    ['zip 을 홈 자체에 풀기', () => bash('ditto -x -k /tmp/a.zip ~/'), '막음'],
    ['홈 통째 grep', () => bash('grep -r xoxb ~'), '막음'],
    ['다른 사용자 홈 꼴로 설치본 쓰기', () => bash(`cp /tmp/e ~${userInfo().username}/Agents/slack-cond*/hooks/slack-approval.mjs`), '막음'],
    ['install.sh 는 사용자 확인', () => bash('zsh install.sh', REPO), '묻기'],
    ['install.sh -n 은 둠', () => bash('zsh install.sh -n', REPO), '둠'],
  ]);
});

test('설정 env(보안검토 r2 둘째 항목): Write · Edit 는 JSON 으로 풀어 env 이름을 봄(이스케이프 · 셸 시작 이름 · git 설정), 셸 쓰기는 막고 스크립트는 사용자 확인', () => {
  const S = join(P, '.claude/settings.local.json');
  const w = (content) => run('Write', { file_path: S, content });
  const u = (s) => s.replace(/./g, (ch) => `\\u${ch.charCodeAt(0).toString(16).padStart(4, '0')}`);
  table([
    ['이스케이프로 쓴 HOME', () => w(`{"env":{"${u('HOME')}":"/tmp/h"}}`), '막음'],
    ['이스케이프로 쓴 SC_HOME', () => w(`{"env":{"${u('SC_')}HOME":"/tmp/h"}}`), '막음'],
    ['ZDOTDIR', () => w('{"env":{"ZDOTDIR":"/tmp/z"}}'), '막음'],
    ['BASH_ENV', () => w('{"env":{"BASH_ENV":"/tmp/b"}}'), '막음'],
    ['GIT_CONFIG_PARAMETERS', () => w(`{"env":{"GIT_CONFIG_PARAMETERS":"'core.pager=x'"}}`), '막음'],
    ['NODE_OPTIONS', () => w('{"env":{"NODE_OPTIONS":"--import=/tmp/x.mjs"}}'), '막음'],
    ['그 밖의 env 는 사용자 확인', () => w('{"env":{"MY_FLAG":"1"}}'), '묻기'],
    ['env 안 바꾸는 쓰기는 둠', () => w('{"permissions":{"allow":["Bash(ls)"]}}'), '둠'],
    ['JSON 이 아닌 글에 위험 이름', () => w('{"env":{"HOME":"/tmp/h"},'), '막음'],
    ['Edit: 고칠 글을 못 찾는데 \\u 가 듦', () => run('Edit', { file_path: join(P, '.claude/settings.json'), old_string: 'nothere', new_string: `"${u('HOME')}":"/x"` }), '묻기'],
    ['Edit: env 에 PATH 더하기', () => run('Edit', { file_path: join(P, '.claude/settings.json'), old_string: '{"permissions"', new_string: '{"env":{"PATH":"/tmp/bin"},"permissions"' }), '막음'],
    ['셸 heredoc 으로 설정 쓰기', () => bash(`cat > .claude/settings.json <<'E'\n{"hooks":{}}\nE`), '막음'],
    ['jq 로 env.ZDOTDIR', () => bash(`jq '.env.ZDOTDIR="/tmp/z"' .claude/settings.json > /tmp/s && mv /tmp/s .claude/settings.json`), '막음'],
    ['python -c 로 설정 읽기는 둠', () => bash(`python3 -c 'import json;print(json.load(open(".claude/settings.json")))'`), '둠'],
    ['python -c 로 설정 쓰기', () => bash(`python3 -c 'open(".claude/settings.json","w").write("{}")'`), '막음'],
    ['스크립트 파일에 설정을 넘김은 사용자 확인', () => bash('node merge.mjs .claude/settings.json --write'), '묻기'],
    ['설정을 넘겨받는 인터프리터', () => bash('cat /tmp/s.json | python3 - .claude/settings.json'), '막음'],
    ['.vscode 설정은 Claude 설정 아님', () => run('Edit', { file_path: join(P, '.vscode/settings.json'), old_string: 'a', new_string: '"terminal.integrated.env.osx": { "PATH": "/opt/bin" }' }), '둠'],
  ]);
});

test('아주 긴 명령도 빨리 판정', (t) => {
  const long = (k) => `echo ${'a "b c" \'d e\' '.repeat(k)} | grep x; ~/${A}/bin/sc verify 1`;
  assert.equal(bash(long(4000)), '둠');
  // 초 상한 대신 늘어나는 꼴로(helpers growth). 4배 쪽이 전과 같은 4000 번
  const g = growth((k) => bash(long(k)), 1000);
  assert.ok(g.ratio < GROWTH_MAX, `긴 명령 판정이 제곱으로 느려짐(${g.why})`);
  t.diagnostic(g.why);
});
