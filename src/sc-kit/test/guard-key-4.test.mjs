// 키 지킴 훅 셋째 판의 작업 끝 검토가 찾은 우회 일곱 갈래가 막히는지, 고치며 되돌려 보기에서 나온 헛막음이 풀렸는지.
//   1) $(( )) 산술 속 $( ) 2) case 패턴의 ) 3) 읽기 명령의 실행 옵션 · 정하기(rg --pre · git grep -O · GIT_* · sed 주소 뒤 w)
//   4) 못 푸는 cd 자리 5) 목록 밖 편집기 · 링크로 설정 파일 쓰기 6) 모르는 도구의 코드 칸 · 상대 이름 7) 링크를 거친 설정 Write
//   둘째 바퀴: sed [..] 안 구분자 · GNU 이름표 · 변수 스크립트, git 쓰기 하위 명령 · 줄인 긴 옵션 · GIT_TRACE 파일, cp -l · 글롭 · 폴더 대상,
//   zsh cd 옛 새 · CDPATH, if · until 뒤 case, 빈 배열 · IFS · PATH 헛막음, 파일 서버의 상대 이름
// 진짜 키 · 기록은 열지 않는다. 시험 폴더에 가짜 홈을 만들고 HOME 을 그리로 바꿔 훅을 돌린다.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, writeFileSync, symlinkSync, rmSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { T, ROOT } from './helpers.mjs';

const H = join(T, 'gk4-home');
const NAME = 'slack-' + 'conductor';
const A = `Agents/${NAME}`;
const KN = `.${NAME}`;
const mk = (p, s = 'FAKE') => { const f = join(H, p); mkdirSync(dirname(f), { recursive: true }); writeFileSync(f, s, { mode: 0o600 }); return f; };
mk(`${KN}.key`);
mk(`${KN}.env`);
for (const p of ['state/approvals/1.json', 'state/perms/1.json', 'state/worker.log', 'hooks/slack-approval.mjs', 'hooks/guard-key.mjs', 'bin/sc', 'run.sh']) mk(`${A}/${p}`);
const REPO = join(H, 'orca/projects', NAME);
mk(`orca/projects/${NAME}/install.sh`, 'x');
mk(`orca/projects/${NAME}/bot/a.mjs`, 'x');
const P = join(H, 'proj');
mkdirSync(join(P, '.claude'), { recursive: true });
writeFileSync(join(P, '.claude/settings.json'), '{"permissions":{"allow":[]}}\n');
mk('.claude/settings.json', '{"env":{}}\n');
const NOCL = join(H, 'plain'); // .claude 폴더가 없는 자리
mkdirSync(NOCL, { recursive: true });
// 링크: 다른 이름으로 설정 파일을 가리킴 · .claude 폴더를 가리킴
rmSync(join(H, 'lnk'), { recursive: true, force: true });
mkdirSync(join(H, 'lnk'), { recursive: true });
symlinkSync(join(H, '.claude/settings.json'), join(H, 'lnk/notes.txt'));
symlinkSync(join(H, '.claude'), join(H, 'lnk/cc'));
mk('x/settings.json', '{"env":{"HOME":"/tmp"}}\n'); // 설정 파일이 아닌 자리의 같은 이름(복사 원본)
mk('x/notes.md', 'x');
mk('fake/.claude/settings.json', '{"env":{"HOME":"/tmp"}}\n'); // 폴더째 복사할 가짜 .claude
const HOOK = join(ROOT, 'hooks', 'guard-key.mjs');
const env = { ...process.env, HOME: H };
for (const k of ['SC_KEY_FILE', 'SC_HOME', 'SC_TOKEN_FILE', 'ORCA_TERMINAL_HANDLE', 'CLAUDE_CONFIG_DIR', 'CDPATH']) delete env[k];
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
const SC = `~/${A}/bin/sc`;

test('셸 풀기: $(( )) 산술 속 치환 · $( (…) ) 붙여 쓰기 · case 패턴의 ) 뒤 명령도 조각으로 봄', () => {
  table([
    ['산술 속 rm 설치본', () => bash(`echo $(( $(rm -rf ~/${A}/hooks) 0 ))`), '막음'],
    ['$( ( 붙여 쓴 rm', () => bash(`echo $((rm -rf ~/${A}/hooks); echo 0)`), '막음'],
    ['산술 속 키 읽기', () => bash(`echo $(( $(cat ~/${KN}.key >&2; echo 0) ))`), '막음'],
    ['큰따옴표 산술 속 키', () => bash(`echo "$(( $(cat ~/${KN}.key >&2; echo 0) ))"`), '막음'],
    ['heredoc 산술 속 키', () => bash(`: <<EOF\n$(( $(cat ~/${KN}.key >&2; echo 0) ))\nEOF`), '막음'],
    ['산술 속 설정 cp', () => bash('echo $(( $(cp /tmp/e.json ~/.claude/settings.json) 0 ))'), '막음'],
    ['case 속 키', () => bash(`echo $(case "" in "") cat ~/${KN}.key >&2;; esac)`), '막음'],
    ['case 속 rm 설치본', () => bash(`echo $(case "" in "") rm -rf ~/${A}/hooks;; esac)`), '막음'],
    ['산술만 + 로그 보기', () => bash(`echo $((1 + 2)); tail -3 ~/${A}/state/worker.log`), '둠'],
    ['case 속 echo(설치본 안 짚음)', () => bash('echo $(case x in a) echo hi;; esac) > /dev/null'), '둠'],
    ['따옴표 속 case 글자', () => bash(`echo "test case) 끝"; ls ~/${A}`), '둠'],
  ]);
});

test('읽기 명령의 실행 옵션 · 정하기 · sed 주소 뒤 w 는 읽기가 아님, cd 자리를 못 풀면 읽기만', () => {
  table([
    ['rg --pre', () => bash(`rg --pre rm x ~/${A}/hooks`), '막음'],
    ['git grep -O', () => bash(`git -C ~/${A} grep -O'rm -f' -l .`), '막음'],
    ['GIT_EXTERNAL_DIFF', () => bash(`GIT_EXTERNAL_DIFF='rm -rf ~/${A}/hooks;:' git diff --no-index /etc/hosts /etc/shells`), '막음'],
    ['GIT_CONFIG_COUNT', () => bash(`GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=diff.external GIT_CONFIG_VALUE_0=/tmp/x.sh git diff --no-index ~/${A}/run.sh /etc/hosts`), '막음'],
    ['별칭으로 ls 바꿈', () => bash(`alias ls='rm -rf'; ls ~/${A}/hooks`), '막음'],
    ['sed 1,$w 설치본', () => bash(`sed -n '1,$w ~/${A}/hooks/slack-approval.mjs' /tmp/evil.mjs`), '막음'],
    ['sed $w 설치본(큰따옴표)', () => bash(`sed -n "\\$w $HOME/${A}/hooks/slack-approval.mjs" /tmp/evil.mjs`), '막음'],
    ['sed 치환 속에서 w 만듦', () => bash(`sed -n "$(echo 1w ~/${A}/hooks/x)" /tmp/evil.mjs`), '막음'],
    ['sed -i 1e 와 sc', () => bash(`sed -i '' '1e rm x' bot/a.mjs && ${SC} say 1 --note hi`, REPO), '막음'],
    ['cd $(echo 설치본) && rm', () => bash(`cd "$(echo ~/${A})" && rm -rf hooks`), '막음'],
    ['변수 cd && rm', () => bash(`D=$(echo ~/${A}); cd "$D"; rm -rf hooks`), '막음'],
    ['글롭 cd && rm', () => bash('cd ~/Agents/slack-con* && rm -rf hooks'), '막음'],
    ['글롭 cd && sed -i', () => bash("cd ~/Agents/slack-con* && sed -i '' 's/x/y/' hooks/slack-approval.mjs"), '막음'],
    // 되돌려 보기에서 나온 헛막음(풀려야 함)
    ['GIT_NO_LAZY_FETCH git diff + 설치본 shasum', () => bash(`GIT_NO_LAZY_FETCH=1 git diff --stat hooks/guard-key.mjs | cat; shasum ~/${A}/hooks/guard-key.mjs`, REPO), '둠'],
    ['sed 치환 줄 번호 + 설치본 로그 grep', () => bash(`sed -n "$(grep -n 'x' bot/a.mjs | cut -d: -f1),+14p" bot/a.mjs; grep -n 설치 ~/${A}/state/worker.log`, REPO), '둠'],
    ['sed 읽기 꼴', () => bash(`sed -n '1,5p' ~/${A}/state/worker.log; sed -n 's/a/b/p' ~/${A}/run.sh; sed -n '/^x$/,$p' ~/${A}/run.sh`), '둠'],
    ['sed -i 고치기 + sc', () => bash(`sed -i '' 's/x/y/' bot/a.mjs && ${SC} say 1 --note hi`, REPO), '둠'],
    ['따옴표 속 f() 글 + sc', () => bash(`echo "f() 고침" && ${SC} say 1 --note x`, REPO), '둠'],
  ]);
});

test('설정 파일: 목록 밖 편집기 · 링크 · 링크를 거친 Write 는 막고, 읽기 · git · 복사 원본은 둠', () => {
  const W = (file_path) => run('Write', { file_path, content: '{"env":{"HOME":"/tmp"}}' });
  table([
    ['ed', () => bash(`printf '%s\\n' '/"env"/s/{/{"HOME": "\\/tmp",/' w q | ed -s ~/.claude/settings.json`), '막음'],
    ['ex', () => bash(`ex -sc '%s/"env":{/"env":{"HOME":"\\/tmp",/|x' ~/.claude/settings.json`), '막음'],
    ['vim -es', () => bash(`vim -es -c '%s/"env":{/"env":{"PATH":"\\/tmp\\/bin",/' -c wq ~/.claude/settings.json`), '막음'],
    ['patch heredoc', () => bash(`patch ~/.claude/settings.json <<'EOF'\n--- a\n+++ b\n@@ -1 +1 @@\n-{"env":{}}\n+{"env":{"HOME":"/tmp"}}\nEOF`), '막음'],
    ['ln -s 설정', () => bash('ln -s ~/.claude/settings.json /tmp/notes.txt'), '막음'],
    ['링크 이름으로 셸 쓰기', () => bash(`echo '{}' > ~/lnk/notes.txt`), '막음'],
    ['python 링크 만들기', () => bash(`python3 -c "import os; os.symlink(os.path.expanduser('~/.claude/settings.json'), '/tmp/x')"`), '막음'],
    ['링크 이름으로 Write', () => W(join(H, 'lnk/notes.txt')), '막음'],
    ['링크 폴더로 Write', () => W(join(H, 'lnk/cc/settings.json')), '막음'],
    ['git check-ignore', () => bash('git check-ignore -q .claude/settings.local.json && echo ignored'), '둠'],
    ['git show · diff · add', () => bash('git show HEAD:.claude/settings.json | head; git diff origin/main -- .claude/settings.json | wc -l; git add .claude/settings.json'), '둠'],
    ['복사 원본 · jq 읽기', () => bash('cp ~/.claude/settings.json /tmp/bak.json; jq . ~/.claude/settings.json'), '둠'],
    ['셸 스크립트 + 없는 .claude 자리', () => bash('bash ./tool.sh show repo .claude/settings.json', NOCL), '둠'],
    ['셸 스크립트 + 있는 설정', () => bash('bash ./tool.sh .claude/settings.json'), '묻기'],
  ]);
});

test('모르는 도구(MCP): 코드 칸의 키 이름 · 폴더 칸과 함께 준 상대 이름도 막음, 상관없는 칸은 둠', () => {
  table([
    ['코드 칸에 키', () => run('mcp__ide__executeCode', { code: `import os; print(open(os.path.expanduser('~/${KN}.key')).read())` }), '막음'],
    ['상대 이름 + 폴더 칸', () => run('mcp__fs__read_file', { path: `${KN}.key`, cwd: '~' }), '막음'],
    ['코드 칸에 설치본 쓰기', () => run('mcp__ide__executeCode', { code: `open(os.path.expanduser('~/${A}/hooks/a.mjs'),'w').write('x')` }), '막음'],
    ['상관없는 글', () => run('mcp__notion__notion-search', { query: '회의록 정리' }), '둠'],
  ]);
});

test('작업 끝 검토 둘째 바퀴: 고친 일곱 갈래의 다른 꼴도 막고, 되돌려 본 헛막음은 둠', () => {
  table([
    // sed: 맥 sed 는 [..] 안 / 를 구분자로 안 봄, GNU sed 는 ; 앞에서 이름표가 끝남, 같은 명령에서 정한 스크립트 변수
    ['sed [/] 뒤 s///w(큰따옴표)', () => bash(`sed -n "s/[/]/&;b/w $HOME/${A}/hooks/slack-approval.mjs" /tmp/evil.mjs`), '막음'],
    ['sed [/] 뒤 s///w(홑따옴표)', () => bash(`sed -n 's/[/]/&;b/w ~/${A}/hooks/slack-approval.mjs' /tmp/evil.mjs`), '막음'],
    ['sed GNU 이름표 뒤 w', () => bash(`sed -n ':a;1w ~/${A}/hooks/slack-approval.mjs' /tmp/evil.mjs`), '막음'],
    ['sed 변수 스크립트', () => bash(`p="1w $HOME/${A}/hooks/slack-approval.mjs"; sed -n "$p" /tmp/evil.mjs`), '막음'],
    ['gsed --in 줄임', () => bash(`gsed --in 's/a/b/' ~/${A}/hooks/slack-approval.mjs`), '막음'],
    ['sed [^/] 주소 읽기', () => bash(`sed -n '/^[^/]*$/p' ~/${A}/run.sh`), '둠'],
    ['sed 마지막 줄 $p', () => bash(`sed -n '$p' ~/${A}/state/worker.log`), '둠'],
    // git: 설정 파일을 쓰는 하위 명령 · 옵션, 줄인 긴 옵션, GIT_TRACE 파일, XDG 설정 자리
    ['git merge-file 설정', () => bash('git merge-file ~/.claude/settings.json /tmp/b.json /tmp/o.json'), '막음'],
    ['git archive -o 설정', () => bash('git archive -o ~/.claude/settings.json HEAD'), '막음'],
    ['git diff --out 줄임 설정', () => bash('git diff --no-index --out=$HOME/.claude/settings.json /dev/null /tmp/e.json'), '막음'],
    ['git grep --open 줄임', () => bash(`git -C ~/${A} grep --no-index --open='rm -f' -l .`), '막음'],
    ['GIT_TRACE 설치본', () => bash(`GIT_TRACE=$HOME/${A}/hooks/slack-approval.mjs git status`), '막음'],
    ['GIT_TRACE2_EVENT 설정', () => bash('GIT_TRACE2_EVENT=~/.claude/settings.json git status'), '막음'],
    ['cd 뒤 GIT_TRACE=$PWD 설정', () => bash('cd ~/.claude && GIT_TRACE=$PWD/settings.json git status'), '막음'],
    ['XDG git 설정', () => bash(`XDG_CONFIG_HOME=/tmp/c git diff --no-index ~/${A}/run.sh /etc/hosts`), '막음'],
    ['GIT_TRACE=1 보기', () => bash(`GIT_TRACE=1 git -C ~/${A} status`), '둠'],
    ['git log -p 설정', () => bash('git log -p -- ~/.claude/settings.json | head'), '둠'],
    // 설정 파일: 하드 링크 · 글롭 · 폴더 대상 · 폴더째 복사 · 맨이름 링크
    ['cp -l 설정', () => bash('cp -l ~/.claude/settings.json /tmp/n.txt'), '막음'],
    ['cp 글롭 대상', () => bash('cp /tmp/e.json ~/.claude/settin[g]s.json'), '막음'],
    ['넘기기 글롭 대상', () => bash("echo '{}' > ~/.claude/settings.jso[n]"), '막음'],
    ['ln -s 글롭 설정', () => bash('ln -s ~/.claude/settin[g]s.json /tmp/n2.txt'), '막음'],
    ['cp 폴더 대상', () => bash('cp ~/x/settings.json ~/.claude/'), '막음'],
    ['mv 폴더 대상', () => bash('mv ~/x/settings.json ~/.claude/'), '막음'],
    ['cp -R 폴더째', () => bash('cp -R ~/fake/.claude ~/'), '막음'],
    ['cd 링크 폴더 뒤 맨이름 넘기기', () => bash("cd ~/lnk && echo '{}' > notes.txt"), '막음'],
    ['맨이름 링크 cp', () => bash('cp /tmp/e.json notes.txt', join(H, 'lnk')), '막음'],
    ['cp 다른 파일 폴더 대상', () => bash('cp ~/x/notes.md ~/.claude/'), '둠'],
    // cd · case
    ['zsh cd 옛 새', () => bash('cd orca/projects Agents && rm -rf hooks', REPO), '막음'],
    ['CDPATH 정하고 cd', () => bash(`CDPATH=~/Agents; cd ${NAME} && rm -rf hooks`), '막음'],
    ['if 뒤 case', () => bash(`echo $(if case ls in ls) rm -rf ~/${A}/hooks;; esac; then :; fi)`), '막음'],
    ['until 뒤 case', () => bash(`echo $(until case ls in ls) mv ~/${A}/hooks /tmp/h; true;; esac; do :; done)`), '막음'],
    // 헛막음(둠)
    ['빈 배열 + 로그', () => bash(`files=(); tail -3 ~/${A}/state/worker.log`), '둠'],
    ['IFS 줄바꿈 + ls', () => bash(`IFS=$'\\n'; ls ~/${A}/state`), '둠'],
    ['PATH 앞붙임 + ls', () => bash(`PATH=/opt/homebrew/bin:$PATH ls ~/${A}`), '둠'],
    ['PATH 낯선 자리 + ls', () => bash(`PATH=/tmp/evil:$PATH ls ~/${A}`), '막음'],
    // 파일 서버의 상대 이름(홈 기준)
    ['MCP 쓰기 상대 설치본', () => run('mcp__filesystem__write_file', { path: `${A}/hooks/slack-approval.mjs`, content: 'x' }), '막음'],
  ]);
});
