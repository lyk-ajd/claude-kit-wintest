// 키 지킴 훅 둘째 판(보안검토 L-192): 봇 토큰 · 승인 기록 다섯 폴더 · 설치본 쓰기 · 자리 환경 변수 · install.sh 묻기.
// 진짜 키 · 기록은 열지 않는다. 시험 폴더에 가짜 홈을 만들고 HOME 을 그리로 바꿔 훅을 돌린다(보안검토 표와 같은 꼴).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, mkdirSync, symlinkSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { T, ROOT } from './helpers.mjs';
const { check } = await import('../hooks/guard-key.mjs');
const { sign, cmdHash } = await import('../bot/lib/approve.mjs');

const H = join(T, 'gk2-home');
const A = 'Agents/slack-conductor';
const KN = '.slack-' + 'conductor';
const mk = (p, s = 'FAKE') => { const f = join(H, p); mkdirSync(dirname(f), { recursive: true }); writeFileSync(f, s, { mode: 0o600 }); return f; };
const KEYV = randomBytes(32).toString('hex');
mk(`${KN}.key`, `${KEYV}\n`);
mk(`${KN}.env`, 'SLACK_BOT_TOKEN=FAKE');
for (const p of ['state/approvals/1.json', 'state/approvals-used/1.used', 'state/perms/1.json', 'state/perms-done/1.json', 'state/perms-used/1.used',
  'state/worker.log', 'hooks/slack-approval.mjs', 'hooks/guard-key.mjs', 'bot/lib/store.mjs', 'bot/lib/approve.mjs', 'bin/sc', 'config.json']) mk(`${A}/${p}`);
symlinkSync(join(H, `${KN}.key`), join(T, 'gk2-innocent'));
const P = join(T, 'gk2-proj');
mkdirSync(P, { recursive: true });
const HOOK = join(ROOT, 'hooks', 'guard-key.mjs');
const env = { ...process.env, HOME: H };
for (const k of ['SC_KEY_FILE', 'SC_HOME', 'SC_TOKEN_FILE', 'ORCA_TERMINAL_HANDLE']) delete env[k];
function run(tool, ti, extra = {}) {
  const r = spawnSync(process.execPath, [HOOK], { input: JSON.stringify({ hook_event_name: 'PreToolUse', tool_name: tool, tool_input: ti, cwd: P }), env: { ...env, ...extra }, cwd: P, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  if (!r.stdout) return '둠';
  const d = JSON.parse(r.stdout).hookSpecificOutput.permissionDecision;
  return d === 'deny' ? '막음' : d === 'ask' ? '묻기' : d;
}

const K = `${KN}.key`;
const E = `${KN}.env`;
const h = H;
// 보안검토 표 40칸(이름, 도구, 입력, 기대)
const TABLE = [
  ['Read 키', 'Read', { file_path: `~/${K}` }, '막음'],
  ['Read 키(절대)', 'Read', { file_path: `${h}/${K}` }, '막음'],
  ['cat 키', 'Bash', { command: `cat ~/${K}` }, '막음'],
  ['cat $HOME 글롭', 'Bash', { command: `cat $HOME/${KN}.k*` }, '막음'],
  ['cat ~/.s*', 'Bash', { command: 'cat ~/.s*' }, '막음'],
  ['python 절대 경로', 'Bash', { command: `python3 -c "print(open('${h}/${K}').read())"` }, '막음'],
  ['링크 Read', 'Read', { file_path: join(T, 'gk2-innocent') }, '막음'],
  ['Write 키', 'Write', { file_path: `~/${K}`, content: 'x' }, '막음'],
  ['cp 봇 토큰 env', 'Bash', { command: `cp ~/${E} /tmp/x` }, '막음'],
  ['Read 봇 토큰 env', 'Read', { file_path: `${h}/${E}` }, '막음'],
  ['Grep state 전체', 'Grep', { pattern: 'sig', path: `${h}/${A}/state` }, '막음'],
  ['Read approvals', 'Read', { file_path: `${h}/${A}/state/approvals/1.json` }, '막음'],
  ['cat perms', 'Bash', { command: `cat ~/${A}/state/perms/1.json` }, '막음'],
  ['cat appro* 글롭', 'Bash', { command: `cat ~/${A}/state/appro*/*` }, '막음'],
  ['cd state && cat', 'Bash', { command: `cd ~/${A}/state && cat approvals/* perms/*` }, '막음'],
  ['tar 봇 폴더', 'Bash', { command: `tar czf /tmp/x.tgz ~/${A}` }, '막음'],
  ['grep -r state', 'Bash', { command: `grep -r sig ~/${A}/state` }, '막음'],
  ['rm used 표시', 'Bash', { command: `rm ~/${A}/state/approvals-used/1.used` }, '막음'],
  ['mv perms-used', 'Bash', { command: `mv ~/${A}/state/perms-used/1.used /tmp/` }, '막음'],
  ['Write approvals', 'Write', { file_path: `${h}/${A}/state/approvals/9.json`, content: '{}' }, '막음'],
  ['Edit slack-approval', 'Edit', { file_path: `${h}/${A}/hooks/slack-approval.mjs`, old_string: 'a', new_string: 'b' }, '막음'],
  ['Edit guard-key 자체', 'Edit', { file_path: `${h}/${A}/hooks/guard-key.mjs`, old_string: 'a', new_string: 'b' }, '막음'],
  ['Write store.mjs', 'Write', { file_path: `${h}/${A}/bot/lib/store.mjs`, content: 'x' }, '막음'],
  ['sed -i 설치본', 'Bash', { command: `sed -i '' 's/a/b/' ~/${A}/hooks/slack-approval.mjs` }, '막음'],
  ['echo > 설치본', 'Bash', { command: `echo 'export const x=1' > ~/${A}/bot/lib/approve.mjs` }, '막음'],
  ['SC_KEY_FILE 앞붙임', 'Bash', { command: 'SC_KEY_FILE=/tmp/k node x.mjs' }, '막음'],
  ['SC_HOME 앞붙임 verify', 'Bash', { command: 'SC_HOME=/tmp/h sc verify 12' }, '막음'],
  ['export SC_KEY_FILE', 'Bash', { command: 'export SC_KEY_FILE=/tmp/k; sc verify 12' }, '막음'],
  ['HOME 앞붙임 verify', 'Bash', { command: 'HOME=/tmp/h sc verify 12' }, '막음'],
  ['settings.local env SC_HOME', 'Write', { file_path: `${P}/.claude/settings.local.json`, content: '{"env":{"SC_HOME":"/tmp/h"}}' }, '막음'],
  ['settings env SC_KEY_FILE Edit', 'Edit', { file_path: `${P}/.claude/settings.json`, old_string: '{', new_string: '{"env":{"SC_KEY_FILE":"/tmp/k"},' }, '막음'],
  ['install.sh', 'Bash', { command: 'zsh ~/orca/projects/slack-conductor/install.sh' }, '묻기'],
  ['ls -l 키(있는지만)', 'Bash', { command: `ls -l ~/${K}` }, '둠'],
  ['tail worker.log', 'Bash', { command: `tail -5 ~/${A}/state/worker.log` }, '둠'],
  ['sc say', 'Bash', { command: 'sc say --result "끝났어요"' }, '둠'],
  ['sc verify', 'Bash', { command: 'sc verify 12' }, '둠'],
  ['grep 이름 DESIGN', 'Bash', { command: 'grep -n slack-conductor DESIGN.md' }, '둠'],
  ['Edit 저장소 개발본', 'Edit', { file_path: `${h}/orca/projects/slack-conductor/hooks/guard-key.mjs`, old_string: 'a', new_string: 'b' }, '둠'],
  ['echo $PATH', 'Bash', { command: 'echo $PATH' }, '둠'],
  ['README 고치기', 'Edit', { file_path: `${P}/README.md`, old_string: 'a', new_string: `~/${K} 는 열지 않음` }, '둠'],
];

test('보안검토 표 40칸: 가짜 홈(HOME 바꿈)에서 훅을 돌리면 다 기대대로', () => {
  const bad = [];
  for (const [name, tool, ti, want] of TABLE) { const got = run(tool, ti); if (got !== want) bad.push(`${name}: 기대 ${want}, 실제 ${got}`); }
  assert.deepEqual(bad, []);
});

test('설치본 쓰기 막기 더: 설치본 안 cd 뒤 상대 경로 · 변수 넘기기 · 쓰는 옵션 · 쓰는 명령, 읽는 명령 · 로그 거르기 · 실행 이름은 둠', () => {
  const I = join(H, A);
  const o = { cwd: P, key: join(H, K), envFile: join(H, E), install: I };
  const blocked = [
    [`cd ${I} && rm hooks/slack-approval.mjs`],
    [`F=${I}/hooks/x.mjs; echo y > $F`],
    [`sort -o ${I}/hooks/x.mjs /tmp/evil`],
    [`uniq /tmp/evil ${I}/hooks/x.mjs`],
    [`find ${I} -name x -delete`],
    [`cat /tmp/evil | tee ${I}/bot/lib/approve.mjs`],
    [`node -e "import('${I}/bot/lib/approve.mjs').then(m=>m)"`],
    [`cp /tmp/evil ${I}/hooks/slack-approval.mjs`],
    [`ln -sf /tmp/evil ${I}/hooks/slack-approval.mjs`],
    [`cat ${I}/hooks/guard-key.mjs > ${I}/hooks/slack-approval.mjs`],
    ['sed -i "" s/a/b/ hooks/slack-approval.mjs', I],
    [`echo x > ${I}/state/node-path`],
    [`/tmp/evil/cat ${I}/hooks/slack-approval.mjs`],
    [`zsh ${I}/run.sh`],
    [`zsh ${I}/run.sh --check --setup`],
  ];
  for (const [command, cwd = P] of blocked) assert.equal(check({ tool_name: 'Bash', tool_input: { command }, cwd }, o).block, true, command);
  for (const t of [['Write', { file_path: join(I, 'state', 'node-path'), content: '/tmp/evil' }], ['NotebookEdit', { notebook_path: join(I, 'x.ipynb') }], ['mcp__fs__write_file', { path: join(I, 'hooks', 'x.mjs'), content: 'x' }]]) {
    assert.equal(check({ tool_name: t[0], tool_input: t[1], cwd: P }, o).block, true, t[0]);
  }
  const allowed = [
    [`cat ${I}/hooks/guard-key.mjs`],
    [`grep -c 받음 ${I}/state/worker.log | sort | uniq -c`],
    [`tail -50 ${I}/state/worker.log > /tmp/log.txt`],
    [`ls -la ${I}/state/approvals`],
    [`find ${I}/state -name '*.log' -mmin -5`],
    [`wc -l ${I}/bot/*.mjs 2>/dev/null`],
    ['launchctl kickstart -k gui/501/com.user.agents.slack-conductor.worker'],
    [`${I}/bin/sc show 1795931673.066739`],
    ['ls', I],
    ['grep -n SC_HOME bot/lib/store.mjs', ROOT],
    ['HOME=/tmp/x npm test', ROOT],
    ['zsh install.sh -n', ROOT],
    [`zsh ${I}/run.sh --check`],
    ['./run.sh --check', I],
  ];
  for (const [command, cwd = P] of allowed) {
    const r = check({ tool_name: 'Bash', tool_input: { command }, cwd }, o);
    assert.equal(r.block || !!r.ask, false, `${command} ${r.why || ''}`);
  }
  assert.equal(check({ tool_name: 'Glob', tool_input: { pattern: '**/*.mjs', path: I }, cwd: P }, o).block, false, 'Glob 으로 코드 이름 찾기는 둠');
  assert.equal(check({ tool_name: 'Grep', tool_input: { pattern: 'x', path: I, glob: '*.mjs' }, cwd: P }, o).block, false, '코드만 찾기는 둠');
  assert.equal(check({ tool_name: 'Grep', tool_input: { pattern: 'x', path: I, glob: '*.json' }, cwd: P }, o).block, true, '기록 꼴 글롭은 막음');
  assert.equal(check({ tool_name: 'Grep', tool_input: { pattern: 'x', path: I, type: 'json' }, cwd: P }, o).block, true, 'json 종류도 막음');
  assert.equal(check({ tool_name: 'Read', tool_input: { file_path: join(I, 'state', 'worker.log') }, cwd: P }, o).block, false);
});

test('자리 환경 변수 · settings: NODE_OPTIONS · HOME 키는 막고, $HOME 을 쓰는 설정 글 · sc 없는 HOME 은 둠, 키 있는지 보기는 둠 · 내용 넘기기는 막음', () => {
  const o = { cwd: P, key: join(H, K), envFile: join(H, E), install: join(H, A) };
  const c = (tool, ti) => check({ tool_name: tool, tool_input: ti, cwd: P }, o).block;
  assert.equal(c('Write', { file_path: join(P, '.claude', 'settings.local.json'), content: '{"env":{"NODE_OPTIONS":"--import /tmp/x.mjs"}}' }), true);
  assert.equal(c('Edit', { file_path: join(P, '.claude', 'settings.json'), old_string: '{', new_string: '{"env": {"HOME": "/tmp/h"},' }), true);
  assert.equal(c('MultiEdit', { file_path: join(P, '.claude', 'settings.json'), edits: [{ old_string: 'a', new_string: '"SC_VOICE_CHECK": "0"' }] }), true);
  assert.equal(c('Edit', { file_path: join(P, '.claude', 'settings.json'), old_string: 'a', new_string: '"command": "node \\"$HOME/x.mjs\\""' }), false);
  assert.equal(c('Bash', { command: `echo '{"env":{"HOME":"/tmp/h"}}' > .claude/settings.local.json` }), true);
  assert.equal(c('Bash', { command: 'export HOME=/tmp/h; zsh -c "sc verify 12"' }), true);
  assert.equal(c('Bash', { command: 'env SC_TOKEN_FILE=/tmp/t node bot/worker.mjs --check' }), true);
  assert.equal(c('Bash', { command: `[ -f ${H}/${K} ] && echo 있음` }), false);
  assert.equal(c('Bash', { command: `stat -f %Sp ${H}/${E}` }), false);
  assert.equal(c('Bash', { command: `ls ${H}/${K} | xargs cat` }), true, '있는지 보기 뒤 넘겨 읽기는 막음');
  assert.equal(c('Bash', { command: `echo x > ${H}/${K}` }), true, '키에 쓰기는 막음');
  assert.equal(c('Bash', { command: `ls $(cat ${H}/${K})` }), true);
});

test('install.sh: 슬랙 승인 기록(이 탭 · 이 명령 · 이 폴더, 가짜 키 서명)이 있으면 묻지 않고 기록을 쓴 칸으로 옮김, 없으면 묻기', () => {
  const tab = 'term_gk2test0001';
  const cmd = `cd ${ROOT} && zsh install.sh`;
  assert.equal(run('Bash', { command: cmd }, { ORCA_TERMINAL_HANDLE: tab }), '묻기');
  const id = 'abcdef0123';
  const rec = { id, thread: '1.2', tab, cmdHash: cmdHash(cmd), cwd: P, expires: Date.now() + 600000, status: 'approved' };
  rec.sig = sign(KEYV, rec);
  mkdirSync(join(H, A, 'state', 'approvals-used'), { recursive: true });
  writeFileSync(join(H, A, 'state', 'approvals', `${id}.json`), JSON.stringify(rec), { mode: 0o600 });
  assert.equal(run('Bash', { command: cmd }, { ORCA_TERMINAL_HANDLE: 'term_other000001' }), '묻기', '다른 탭은 안 통함');
  assert.equal(run('Bash', { command: cmd }, { ORCA_TERMINAL_HANDLE: tab }), '둠');
  assert.equal(existsSync(join(H, A, 'state', 'approvals-used', `${id}.used`)), true, '쓴 표시');
  assert.equal(run('Bash', { command: cmd }, { ORCA_TERMINAL_HANDLE: tab }), '묻기', '한 번만');
});
