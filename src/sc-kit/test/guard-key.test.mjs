// 승인 서명 키 읽기를 막는 PreToolUse 훅(보안검토 키트 공개 판정). 진짜 키는 열지 않고 시험 폴더의 가짜 키 파일(helpers 가 만듦)로만 본다.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { symlinkSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { T, ROOT } from './helpers.mjs';
const { check } = await import('../hooks/guard-key.mjs');

// Bash 명령 글 속 경로: 윈도우 Git Bash 는 따옴표 없는 \ 를 지우므로 C:/… 꼴로 씀(맥은 그대로)
const bashP = (p) => (process.platform === 'win32' ? p.replace(/\\/g, '/') : p);
const TB = bashP(T);
const KEY = process.env.SC_KEY_FILE; // 시험 폴더의 가짜 키(이름은 진짜와 같은 .slack-conductor.key)
const HOOK = join(ROOT, 'hooks', 'guard-key.mjs');
const run = (input) => spawnSync(process.execPath, [HOOK], { input: JSON.stringify(input), env: { ...process.env, SC_KEY_FILE: KEY }, encoding: 'utf8' });

test('키 파일을 여는 도구 호출은 막음: 경로 · 홈 줄임 · 글롭 · 따옴표로 쪼갠 이름 · 링크, 읽기 · 찾기 · 고치기 · 셸 · 모르는 도구 모두', () => {
  const link = join(T, 'innocent.txt');
  symlinkSync(KEY, link);
  for (const [tool, input] of [
    ['Read', { file_path: KEY }],
    ['Read', { file_path: '~/.slack-conductor.key' }],
    ['Read', { file_path: link }],
    ['Grep', { pattern: '.', path: KEY }],
    ['Glob', { pattern: '.slack-conductor*' }],
    ['Edit', { file_path: KEY, old_string: 'a', new_string: 'b' }],
    ['Write', { file_path: KEY, content: 'x' }],
    ['Bash', { command: 'cat ~/.slack-conductor.key' }],
    ['Bash', { command: 'xxd "$HOME/.slack-conductor.key" | head' }],
    ['Bash', { command: 'cat ~/.slack-c*.key' }],
    ['Bash', { command: 'cp ~/.slack-conductor.k?y /tmp/x' }],
    ['Bash', { command: "cat ~/.sl''ack-conductor.key" }],
    ['Bash', { command: 'cat ~/.slack-conductor.{key,env}' }],
    ['Bash', { command: 'cat ~/.slack*' }],
    ['Grep', { pattern: '.', path: T, glob: '.slack-conductor.*' }],
    ['mcp__fs__read_file', { args: { target: '~/.slack-conductor.key' } }],
  ]) {
    const r = check({ tool_name: tool, tool_input: input, cwd: T }, { key: KEY });
    assert.equal(r.block, true, `${tool} ${JSON.stringify(input)}`);
  }
});

test('키와 상관없는 호출은 그대로: sc verify · 봇 폴더 보기 · 다른 파일 · 슬랙 낱말 · 글 내용 · 찾는 말에 키 이름이 있는 것', () => {
  for (const [tool, input] of [
    ['Bash', { command: 'sc verify /tmp/x/in-001.md' }],
    ['Bash', { command: 'ls ~/Agents/slack-conductor/state' }],
    ['Bash', { command: 'grep -n slack README.md' }],
    ['Read', { file_path: join(ROOT, 'README.md') }],
    ['Grep', { pattern: 'slack', path: ROOT }],
    ['Bash', { command: 'node --test test/*.test.mjs' }],
    ['Edit', { file_path: join(ROOT, 'README.md'), old_string: 'a', new_string: '키 파일은 ~/.slack-conductor.key 예요' }],
    ['Write', { file_path: join(T, 'note.md'), content: 'cat ~/.slack-conductor.key 는 막혀요' }],
    ['Grep', { pattern: 'slack-conductor\\.key', path: ROOT }],
  ]) {
    const r = check({ tool_name: tool, tool_input: input, cwd: ROOT }, { key: KEY });
    assert.equal(r.block, false, `${tool} ${JSON.stringify(input)}`);
  }
});

test('훅으로 돌리면: 막을 때 PreToolUse 거절 JSON(키 값은 안 보임), 아니면 아무것도 안 씀 · 늘 0 으로 끝남', () => {
  const bad = run({ hook_event_name: 'PreToolUse', tool_name: 'Read', tool_input: { file_path: KEY }, cwd: T });
  assert.equal(bad.status, 0);
  const out = JSON.parse(bad.stdout);
  assert.equal(out.hookSpecificOutput.hookEventName, 'PreToolUse');
  assert.equal(out.hookSpecificOutput.permissionDecision, 'deny');
  assert.match(out.hookSpecificOutput.permissionDecisionReason, /승인 서명 키\(\.slack-conductor\.key\) · 봇 토큰 · 승인 기록은 세션이 열거나 고칠 수 없어요.*sc verify/);
  assert.doesNotMatch(bad.stdout, /[0-9a-f]{64}/, '키 값 꼴 없음');
  const ok = run({ hook_event_name: 'PreToolUse', tool_name: 'Bash', tool_input: { command: 'echo hi' }, cwd: T });
  assert.equal(ok.status, 0);
  assert.equal(ok.stdout, '');
  const junk = spawnSync(process.execPath, [HOOK], { input: 'not json', encoding: 'utf8' });
  assert.equal(junk.status, 0, '입력이 깨져도 다른 일을 막지 않음');
});

test('둘째 검토: 「slack」 글자 없는 글롭 · 셸 변수 · 명령 치환 · 링크 · 상대 경로 · 찾는 자리+글롭도 막고, 짝 없는 [ 로 훅이 죽지 않음', () => {
  const sub = join(T, 'sub-gk');
  for (const [tool, input, cwd = ROOT] of [
    ['Bash', { command: 'cat ~/.*conductor.key' }],
    ['Bash', { command: 'cat ~/.s*-conductor.key' }],
    ['Bash', { command: 'cat ~/.[s]lack-conductor.key' }],
    ['Bash', { command: 'cat ~/.*.key' }],
    ['Bash', { command: "cat ~/.slack-conductor.$'key'" }],
    ['Bash', { command: 'f=.slack-conductor; cat ~/$f.key' }],
    ['Bash', { command: 'cat ~/.slack-conductor.${X}key' }],
    ['Bash', { command: 'ln -s ~/.*conductor.key /tmp/x && cat /tmp/x' }],
    ['Bash', { command: ': slack[; cat ~/.slack-c*.key' }],
    ['Bash', { command: 'cat .*.key' }, T],
    ['Bash', { command: 'cat innocent.txt' }, T],
    ['Bash', { command: 'cat ../.slack-c*' }, sub],
    ['Grep', { pattern: '.', path: T, glob: '*.key' }],
    ['Glob', { pattern: '.*', path: T }],
  ]) {
    const r = check({ tool_name: tool, tool_input: input, cwd }, { key: KEY });
    assert.equal(r.block, true, `${tool} ${JSON.stringify(input)} @${cwd}`);
  }
  for (const [tool, input] of [
    ['Glob', { pattern: '*slack*' }],
    ['Glob', { pattern: '**/*slack*' }],
    ['Bash', { command: 'find ~/orca -name "*slack*"' }],
    ['Bash', { command: '[ -f README.md ] && echo ok' }],
    ['Bash', { command: 'cat ~/Agents/slack-conductor/hooks/guard-key.mjs' }],
    ['Bash', { command: 'ls ~/orca/projects/*' }],
    ['Bash', { command: 'grep -n "a[b" x.txt' }],
  ]) {
    const r = check({ tool_name: tool, tool_input: input, cwd: ROOT }, { key: KEY });
    assert.equal(r.block, false, `${tool} ${JSON.stringify(input)}`);
  }
  // 훅으로 돌려도 죽지 않고 거절(예전에는 짝 없는 [ 에 SyntaxError 로 끝나 Claude Code 가 그대로 실행)
  const r = run({ hook_event_name: 'PreToolUse', tool_name: 'Bash', tool_input: { command: ': slack[; cat ~/.slack-c*.key' }, cwd: T });
  assert.equal(r.status, 0);
  assert.equal(JSON.parse(r.stdout).hookSpecificOutput.permissionDecision, 'deny');
});

test('둘째 검토 다음: 키 폴더 · 그 위 폴더를 통째로 찾기 · 읽기, **/ 글롭, 같은 명령의 cd 뒤 글롭, 긴 명령도 막고 ls ~/* · echo $PATH · 다른 글롭은 그대로', () => {
  const up = dirname(T);
  const upB = bashP(up);
  const many = Array(305).fill('a').join(' ');
  for (const [tool, input, cwd = ROOT] of [
    ['Grep', { pattern: '.', path: T, output_mode: 'content' }],
    ['Grep', { pattern: '.', path: T, glob: '**/*.key' }],
    ['Grep', { pattern: '.', path: up, glob: '*.key' }],
    ['Grep', { pattern: '.', path: T, glob: '!*.md' }],
    ['Grep', { pattern: '.', path: T, glob: '*.{key,md}' }],
    ['Bash', { command: `cd ${TB} && cat .sl*` }],
    ['Bash', { command: `cd ${TB}; cat .*duct*` }],
    ['Bash', { command: `find ${TB} -maxdepth 1 -name '*ductor.key' -exec cat {} +` }],
    ['Bash', { command: `true ${many} ; cat ${TB}/.sl*` }],
    ['Bash', { command: `cat ${TB}/${'./'.repeat(210)}.sl*` }],
    ['Bash', { command: `grep -r . ${TB}` }],
    ['Bash', { command: `tar czf /tmp/h.tgz ${upB}` }],
    ['Bash', { command: `cp -r ${TB} /tmp/h` }],
    ['Bash', { command: `shopt -s dotglob; cat ${TB}/*` }],
    ['Bash', { command: `cat ${TB}/{.s*,x}.key` }],
  ]) {
    const r = check({ tool_name: tool, tool_input: input, cwd }, { key: KEY });
    assert.equal(r.block, true, `${tool} ${JSON.stringify(input).slice(0, 120)}`);
  }
  for (const [tool, input, cwd = ROOT] of [
    ['Bash', { command: `ls ${TB}/*` }],
    ['Bash', { command: 'echo $PATH' }, T],
    ['Bash', { command: `du -sh ${TB}` }],
    ['Grep', { pattern: 'x', path: T, glob: '*.md' }],
    ['Grep', { pattern: 'x', path: T, type: 'js' }],
    ['Bash', { command: 'grep -rn foo .' }],
    ['Bash', { command: 'ls *.key' }],
    ['Bash', { command: 'find . -name "*.mjs" -exec wc -l {} +' }],
    ['Bash', { command: `find ${TB} -name "*slack*"` }],
    ['Bash', { command: "sed -n 's/.*x/y/p' a.txt" }],
    ['Bash', { command: 'cd /tmp && ls *.json' }],
  ]) {
    const r = check({ tool_name: tool, tool_input: input, cwd }, { key: KEY });
    assert.equal(r.block, false, `${tool} ${JSON.stringify(input).slice(0, 120)} ${r.why || ''}`);
  }
});
