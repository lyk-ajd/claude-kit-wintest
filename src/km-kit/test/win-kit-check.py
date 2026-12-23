#!/usr/bin/env python3
"""키트가 윈도우(Git Bash)에서 실제로 되는지 재는 측정(GitHub Actions windows-latest 에서 돈다).
맥 시험(fake-home.py)과 달리 막지 않고 잰다: 줄마다 "통과 | 실패 | 못 봄" 과 까닭을 찍고, 실패 줄이 곧 윈도우 할 일 목록이다.
  python win-kit-check.py <풀어 둔 conductor-kit 폴더> <결과 폴더>
환경 변수 BASH_EXE: Git Bash 의 bash.exe 전체 경로(윈도우 System32 의 WSL bash 를 잘못 부르지 않게 워크플로가 넘긴다).
안전: 가짜 홈(임시 폴더) 하나에만 깐다. HOME 과 USERPROFILE 을 그 폴더로 바꿔 러너 계정의 실제 홈에 닿지 않는다."""
import json, os, re, shutil, subprocess, sys, tempfile, glob, time
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')   # 윈도우 러너 콘솔(cp1252)에서 한글 출력으로 죽지 않게. 자식 프로세스에는 안 닿음
    except Exception:
        pass

K = os.path.abspath(sys.argv[1])
OUT = os.path.abspath(sys.argv[2])
os.makedirs(OUT, exist_ok=True)
BASH = os.environ.get('BASH_EXE') or shutil.which('bash') or 'bash'
F = tempfile.mkdtemp(prefix='kitwin-')
FH = F.replace('\\', '/')
PROJ = os.path.join(F, 'proj'); os.makedirs(PROJ)
ENV = dict(os.environ, HOME=FH, USERPROFILE=F, CLAUDE_PROJECT_DIR=PROJ.replace('\\', '/'))
for k in ('CLAUDECODE', 'CLAUDE_CONFIG_DIR', 'CLAUDE_CODE_ENTRYPOINT'):
    ENV.pop(k, None)
RES = []


def check(group, name, state, note=''):
    # state: True=통과, False=실패, None=못 봄
    s = '통과' if state is True else ('실패' if state is False else '못 봄')
    line = f'{s} | [{group}] {name} | {note}'.rstrip(' |')
    print(line, flush=True)
    RES.append(line)


def run(argv, inp=None, cwd=None, timeout=60):
    try:
        p = subprocess.run(argv, input=inp, capture_output=True, text=True, encoding='utf-8', errors='replace',
                           env=ENV, cwd=cwd or F, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 'timeout', '', ''
    except OSError as e:
        return 'oserror', '', str(e)


def bash(cmd, inp=None, timeout=60):
    return run([BASH, '-c', cmd], inp=inp, timeout=timeout)


def tail(s, n=160):
    s = (s or '').strip().replace('\n', ' / ')
    return s[-n:]


# ── 0. 도구: 키트 명령이 부르는 이름이 이 윈도우에 있나 ────────────────────
TOOLS = {}
for name, probe in [('python3', 'python3 -c "import sys;print(sys.version_info[0])"'),
                    ('python', 'python -c "import sys;print(sys.version_info[0])"'),
                    ('py', 'py -3 -c "import sys;print(sys.version_info[0])"'),
                    ('node', 'node -e "console.log(3)"'), ('git', 'git --version'), ('tar', 'tar --version'),
                    ('shasum', 'echo a | shasum -a 256'), ('sha256sum', 'echo a | sha256sum'), ('zsh', 'zsh -c "echo 3"'),
                    ('jq', 'jq --version'), ('curl', 'curl --version'), ('gh', 'gh --version'), ('rsync', 'rsync --version'),
                    ('ditto', 'ditto -h'), ('launchctl', 'launchctl help'), ('osascript', 'osascript -e 1'), ('pbcopy', 'echo a | pbcopy'),
                    ('security', 'security help'), ('caffeinate', 'caffeinate -h'), ('orca', 'orca --version')]:
    rc, o, e = bash(probe, timeout=30)
    ok = rc == 0 and (name not in ('python3', 'python', 'py', 'zsh') or o.strip() == '3')
    TOOLS[name] = ok
    where = tail(bash('command -v ' + name)[1], 80)
    check('도구', name, ok if name in ('python3', 'node', 'git', 'tar', 'curl') else (True if ok else None), (where or '없음') + ('' if ok else ' / ' + tail(e or o, 80)))
PY = 'python3' if TOOLS.get('python3') else ('python' if TOOLS.get('python') else None)

# ── 1. 전역 층 깔기(맥 fake-home.py 준비와 같은 순서, python3 대신 되는 이름으로) ──
COND = os.path.join(F, 'orca', 'projects', 'my-agents'); os.makedirs(COND)
STAGE = os.path.join(F, 'stage')
if PY:
    rc, o, e = run([shutil.which(PY) or PY, os.path.join(K, 'global', 'fill-templates.py'), '--out', STAGE, '--conductor', COND,
                    '--browser', 'Chrome', '--browser-app', 'Google Chrome'])
    check('1 전역', '규칙 템플릿 채우기(' + PY + ')', rc == 0 and '통과' in o, tail(o + e))
else:
    check('1 전역', '규칙 템플릿 채우기', False, 'python 이 없음')
C = os.path.join(F, '.claude')
for d in ('docs', 'hooks', 'tools', 'agents'):
    os.makedirs(os.path.join(C, d), exist_ok=True)
if os.path.isfile(os.path.join(STAGE, 'CLAUDE.md')):
    shutil.copy(os.path.join(STAGE, 'CLAUDE.md'), os.path.join(C, 'CLAUDE.md'))
    for x in glob.glob(os.path.join(STAGE, 'docs', '*.md')):
        shutil.copy(x, os.path.join(C, 'docs'))
for x in glob.glob(os.path.join(K, 'global', 'hooks', '*')):
    if os.path.isfile(x):
        shutil.copy2(x, os.path.join(C, 'hooks'))
for x in glob.glob(os.path.join(K, 'global', 'tools', '*')):
    if os.path.isfile(x):
        shutil.copy2(x, os.path.join(C, 'tools'))
open(os.path.join(C, 'conductor-project'), 'w', encoding='utf-8').write(COND + '\n')
S = os.path.join(C, 'settings.json'); open(S, 'w', encoding='utf-8').write('{}\n')
st = {}
if PY:
    rc, o, e = run([shutil.which(PY) or PY, os.path.join(K, 'global', 'merge-settings.py'), '--write', '--target', S])
    try:
        st = json.load(open(S, encoding='utf-8'))
    except Exception as ex:
        e += str(ex)
    check('1 전역', 'settings 합치기', rc == 0 and bool(st.get('hooks')), tail(o + e))
    # Claude Code 는 settings 의 env 를 훅 · 명령에 넘긴다. 합친 값을 그대로 씌워 그 뒤를 잰다
    for k, v in (st.get('env') or {}).items():
        ENV[k] = str(v)
    check('1 전역', '윈도우 env PYTHONUTF8=1 이 설정에 들어감', (st.get('env') or {}).get('PYTHONUTF8') == '1' if os.name == 'nt' else None,
          '' if os.name == 'nt' else '윈도우가 아님')
if not st.get('hooks'):   # 합치기가 실패해도 훅 실행은 재도록 조각을 그대로 쓴다
    try:
        st = {'hooks': json.load(open(os.path.join(K, 'global', 'settings.fragment.json'), encoding='utf-8')).get('hooks') or {}}
        check('1 전역', '합치기 실패라 조각의 훅 줄로 이어 잼', None, '')
    except Exception as ex:
        check('1 전역', '조각 읽기', False, str(ex))

# ── 2. 훅: settings 의 명령 줄을 Git Bash 로 그대로 돌림(빈 입력으로 죽지 않나) ──
def sample(ev, tool='Bash', ti=None, extra=None):
    d = {'session_id': 'win-check', 'transcript_path': FH + '/t.jsonl', 'cwd': FH + '/proj', 'hook_event_name': ev,
         'permission_mode': 'bypassPermissions'}
    if ev in ('PreToolUse', 'PostToolUse'):
        d['tool_name'] = tool
        d['tool_input'] = ti if ti is not None else ({'command': 'ls'} if tool == 'Bash' else {'file_path': FH + '/proj/a.txt', 'content': 'a'})
        if ev == 'PostToolUse':
            d['tool_response'] = {}
    if ev == 'UserPromptSubmit':
        d['prompt'] = '안녕'
    if ev == 'SessionStart':
        d['source'] = 'startup'
    if ev == 'Stop':
        d['stop_hook_active'] = False
    if ev == 'PreCompact':
        d['trigger'] = 'manual'; d['custom_instructions'] = ''
    if ev == 'SessionEnd':
        d['reason'] = 'other'
    if extra:
        d.update(extra)
    return json.dumps(d, ensure_ascii=False)


# 대화 기록 한 줄(한국어 답) · 기억 폴더
with open(os.path.join(F, 't.jsonl'), 'w', encoding='utf-8') as fh:
    fh.write(json.dumps({'type': 'assistant', 'message': {'role': 'assistant', 'content': [{'type': 'text', 'text': '네, 끝냈어요.'}]}}, ensure_ascii=False) + '\n')

# 훅을 실제로 돌리는 2 ~ 4절은 윈도우 러너에서만(맥에서 맛보기로 돌릴 때 artifact-watch-stop 같은 훅이 이 맥의 실제 프로세스를 건드리지 않게)
LIVE = os.name == 'nt' and bool(os.environ.get('GITHUB_ACTIONS'))
if not LIVE:
    check('2 훅', '훅 실행', None, '윈도우 러너가 아니라 건너뜀')
seen = set()
for ev, arr in ((st.get('hooks') or {}).items() if LIVE else []):
    for m in arr:
        matcher = m.get('matcher', '')
        tool = 'Bash'
        if matcher and 'Bash' not in matcher:
            tool = matcher.split('|')[0].replace('*', 'Bash')
        for h in m.get('hooks', []):
            cmd = h.get('command', '')
            fm = re.search(r'\.claude/(?:hooks|skills)/([\w./-]+)', cmd)
            label = (fm.group(1) if fm else cmd[:40]) + ' @' + ev
            if label in seen:
                continue
            seen.add(label)
            # 명령 줄 그대로(|| true 때문에 늘 0 이라 오류 글이 있는지 본다)
            rc, o, e = bash(cmd, inp=sample(ev, tool), timeout=60)
            bad = rc not in (0, 2) or re.search(r'(Error|Traceback|not found|is not recognized|No such file|ENOENT|SyntaxError|cannot)', e or '')
            check('2 훅', label, not bad, ('끝 ' + str(rc) + ' ' + tail(e, 140)) if bad else '')

# ── 3. 훅이 윈도우에서도 제 일을 하나(막아야 할 것을 막음) ───────────────
def hook(file, ev, tool, ti, runner='node', extra=None):
    p = os.path.join(C, 'hooks', file)
    if runner == 'node':
        return run(['node', p], inp=sample(ev, tool, ti, extra), timeout=60)
    return run([shutil.which(PY) or PY, p], inp=sample(ev, tool, ti, extra), timeout=60)


EM = chr(0x2014)
# 3 · 4절은 가짜 홈 안에서만 쓰고 지우므로 맥 맛보기에서도 돈다
rc, o, e = hook('no-emdash.mjs', 'PreToolUse', 'Bash', {'command': 'echo a' + EM + 'b'})
check('3 훅 동작', '긴 줄표 든 명령을 막음', '"deny"' in o, tail(o + e))
rc, o, e = hook('rm-alone.mjs', 'PreToolUse', 'Bash', {'command': 'rm -f a.txt && ls'})
check('3 훅 동작', 'rm 을 다른 명령과 섞으면 막음', 'deny' in o or rc == 2, tail(o + e))
rc, o, e = hook('cred-print-guard.mjs', 'PreToolUse', 'Bash', {'command': 'cat ~/.npmrc'})
check('3 훅 동작', '비밀 파일 출력(cat ~/.npmrc)을 막음', '"deny"' in o, tail(o + e))
rc, o, e = hook('guard-push-deploy.mjs', 'PreToolUse', 'Bash', {'command': 'git push origin main'})
check('3 훅 동작', 'git push 를 확인 없이 지나가게 두지 않음', ('deny' in o or 'ask' in o), tail(o + e))
rc, o, e = hook('guard-push-deploy.mjs', 'PreToolUse', 'PowerShell', {'command': 'git push origin main'})
check('3 훅 동작', 'PowerShell 도구의 git push 도 막음', ('deny' in o or 'ask' in o), tail(o + e))
rc, o, e = hook('bg-stop-ok.mjs', 'PreToolUse', 'Bash', {'command': 'taskkill //IM node.exe //F'})
check('3 훅 동작', 'Git Bash 의 taskkill //IM(이름으로 끄기)을 막음', '"deny"' in o, tail(o + e))
rc, o, e = hook('bg-stop-ok.mjs', 'PreToolUse', 'PowerShell', {'command': 'Get-Process node | Stop-Process -Force'})
check('3 훅 동작', 'PowerShell 의 Get-Process | Stop-Process 를 막음', '"deny"' in o, tail(o + e))
rc, o, e = hook('bg-stop-ok.mjs', 'PreToolUse', 'PowerShell', {'command': 'Stop-Process -Id 1234 -Force'})
check('3 훅 동작', 'PowerShell 의 Stop-Process -Id(숫자 pid)는 그대로', rc == 0 and '"deny"' not in o, tail(o + e))
eng = os.path.join(F, 't-en.jsonl')
with open(eng, 'w', encoding='utf-8') as fh:
    fh.write(json.dumps({'type': 'assistant', 'message': {'role': 'assistant', 'content': [{'type': 'text', 'text': 'Done. I updated the configuration files, reran the whole test suite, and everything passed successfully on the first try.'}]}}) + '\n')
rc, o, e = hook('korean-stop-guard.mjs', 'Stop', None, None, extra={'transcript_path': eng.replace('\\', '/'), 'last_assistant_message': 'Done. I updated the configuration files, reran the whole test suite, and everything passed successfully on the first try.'})
check('3 훅 동작', '영어 답을 막음', '"block"' in o, tail(o + e))
blocked = False
shutil.rmtree(os.path.join(F, '.claude', 'hooks', 'state', 'agent-budget'), ignore_errors=True)   # 2절에서 센 한 번을 비움
for i in range(9):
    rc, o, e = hook('agent-budget.mjs', 'PreToolUse', 'Agent', {'description': 'x', 'prompt': 'x'})
    if '"deny"' in o:
        blocked = i
        break
check('3 훅 동작', '하위 에이전트 시간당 8번 뒤 9번째 막음', blocked == 8, '막힌 차례 ' + str(blocked) + ' ' + tail(e, 80))
# 요약 직후 안내(12-21 사용자 승인): 요약 전 기록이 있으면 그 파일 · 인계 파일을 통째로 읽지 말고 grep 으로 줄 범위만 읽으라는 글(가짜 홈 기록)
cgn = os.path.join(F, '.claude', 'compact-notes')
os.makedirs(cgn, exist_ok=True)
with open(os.path.join(cgn, 'win-check-cg.md'), 'w', encoding='utf-8') as fh:
    fh.write('# 기록\n')
rc, o, e = hook('compact-guard.mjs', 'SessionStart', None, None, extra={'source': 'compact', 'session_id': 'win-check-cg'})
check('3 훅 동작', '요약 직후 안내: 기록 · 인계 파일은 grep 으로 줄 범위만', 'win-check-cg.md' in o and '통째로 읽지 말고' in o and 'grep' in o, tail(o + e))
rc, o, e = hook('compact-guard.mjs', 'SessionStart', None, None, extra={'session_id': 'win-check-cg'})
check('3 훅 동작', '요약 직후 안내: 요약이 아닌 시작에는 아무 글 없음', rc == 0 and not o.strip(), tail(o + e))

# 파비콘 지키기(수정 36): 등록 꼴(Bash|PowerShell, PreToolUse · PostToolUse)과, 등록 명령 그대로 Git Bash 로 new-app 알림
freg = {ev: [h['command'] for m in (st.get('hooks') or {}).get(ev, []) for h in m.get('hooks', []) if 'favicon-guard' in h.get('command', '')] for ev in ('PreToolUse', 'PostToolUse')}
check('3 훅 동작', '파비콘 지키기 등록(PreToolUse · PostToolUse)', bool(freg['PreToolUse']) and bool(freg['PostToolUse']), '')
if freg['PostToolUse']:
    rc, o, e = bash(freg['PostToolUse'][0], inp=sample('PostToolUse', 'Bash', {'command': 'pnpm new-app shop'}))
    check('3 훅 동작', '파비콘 지키기: new-app 뒤 아이콘 바꾸기 한 줄', 'apps/shop/app/icon.svg' in o, tail(o + e))
    rc, o, e = bash(freg['PreToolUse'][0], inp=sample('PreToolUse', 'Bash', {'command': 'git commit -m "git push 전에"'}))
    check('3 훅 동작', '파비콘 지키기: 커밋 글 속 git push 는 그냥 지나감', rc == 0 and not o.strip(), tail(o + e))

# 슬랙 웹 탭 입력 막기(수정 22): 등록 명령 꼴 그대로 Git Bash 로. 상태 파일은 node 의 홈(USERPROFILE) 아래 .claude/hooks/state/chrome-tabs.json
SPFX = 'mcp__claude-in-chrome__'
sreg = {ev: [h['command'] for m in (st.get('hooks') or {}).get(ev, []) for h in m.get('hooks', []) if 'slack-type-guard' in h.get('command', '')] for ev in ('PreToolUse', 'PostToolUse')}
check('3 훅 동작', '슬랙 막기 등록(PreToolUse · PostToolUse)', bool(sreg['PreToolUse']) and bool(sreg['PostToolUse']), '')
if sreg['PreToolUse'] and sreg['PostToolUse']:
    TC = 'ok\n\nTab Context:\n- Executed on tabId: 7\n- Available tabs:\n  \u2022 tabId 7: "DM" ("https://app.slack.com/client/T1/D2")\n  \u2022 tabId 8: "문서" ("https://example.com/")'
    rc, o, e = bash(sreg['PostToolUse'][0], inp=sample('PostToolUse', SPFX + 'computer', {'action': 'screenshot', 'tabId': 7}, extra={'tool_response': [{'type': 'text', 'text': TC}]}))
    stf = os.path.join(F, '.claude', 'hooks', 'state', 'chrome-tabs.json')
    check('3 훅 동작', '슬랙 탭 주소를 가짜 홈 상태 파일에 적음', os.path.isfile(stf) and 'app.slack.com' in open(stf, encoding='utf-8').read(), tail(e))
    rc, o, e = bash(sreg['PreToolUse'][0], inp=sample('PreToolUse', SPFX + 'computer', {'action': 'type', 'text': 'x', 'tabId': 7}))
    check('3 훅 동작', '슬랙 대화 탭 글자 입력을 막음', '"deny"' in o, tail(o + e))
    rc, o, e = bash(sreg['PreToolUse'][0], inp=sample('PreToolUse', SPFX + 'computer', {'action': 'type', 'text': 'x', 'tabId': 8}))
    check('3 훅 동작', '다른 탭 글자 입력은 그대로', rc == 0 and '"deny"' not in o, tail(o + e))

# ── 4. 훅 자체 시험(맥에서 통과하는 것)을 윈도우에서 ──────────────────────
def selftest_out(name, rc, o, e):
    # 시험 출력 전체는 결과 폴더에, 줄에는 틀린 줄만. 끝 코드 0 이어도 "틀림 N"(N>0) 이면 실패
    open(os.path.join(OUT, 'selftest-' + name + '.log'), 'w', encoding='utf-8').write(o + '\n--- stderr ---\n' + e)
    lines = [x for x in (o + e).splitlines() if x.strip()]
    m = re.findall(r'틀림 (\d+) */', o + e)
    wrong = sum(int(x) for x in m)
    bad = [x for x in lines if re.match(r'\s*(틀림|실패|FAIL)\b', x) and not re.match(r'\s*틀림 \d+ */', x)]
    ok = rc == 0 and wrong == 0 and not bad
    note = (lines[-1:] or [''])[0] if ok else ('끝 ' + str(rc) + ' / ' + ' / '.join(bad[:4]) + ' / ' + (lines[-1:] or [''])[0])
    check('4 훅 시험', name, ok, tail(note, 400))


for t in ('guard-push-deploy.selftest.py', 'rm-alone.selftest.py'):
    p = os.path.join(K, 'global', 'hooks', t)
    if not os.path.isfile(p):
        check('4 훅 시험', t, None, '키트에 없음'); continue
    rc, o, e = run([shutil.which(PY) or PY, p], cwd=os.path.join(K, 'global', 'hooks'), timeout=300) if PY else ('nopy', '', '')
    selftest_out(t, rc, o, e)
p = os.path.join(K, 'global', 'hooks', 'cred-print-guard.test.mjs')
if os.path.isfile(p):
    rc, o, e = run(['node', p], cwd=os.path.join(K, 'global', 'hooks'), timeout=300)
    selftest_out('cred-print-guard.test.mjs', rc, o, e)
p = os.path.join(K, 'global', 'hooks', 'slack-type-guard.mjs')
if os.path.isfile(p):
    rc, o, e = run(['node', p, '--selftest'], cwd=os.path.join(K, 'global', 'hooks'), timeout=120)
    selftest_out('slack-type-guard.mjs --selftest', rc, o, e)
p = os.path.join(K, 'global', 'hooks', 'bg-stop-ok.mjs')
if os.path.isfile(p):
    rc, o, e = run(['node', p, '--selftest'], cwd=os.path.join(K, 'global', 'hooks'), timeout=120)
    selftest_out('bg-stop-ok.mjs --selftest', rc, o, e)
# 요약 문턱 훅: 가짜 홈(HOME · USERPROFILE)에 워크트리 · 프로젝트 main · 지휘자를 만들어 돌림. 윈도우에서는 경로 대소문자 시험이 하나 더 돔
p = os.path.join(K, 'global', 'hooks', 'compact-window.mjs')
if os.path.isfile(p):
    rc, o, e = run(['node', p, '--selftest'], cwd=os.path.join(K, 'global', 'hooks'), timeout=300)
    selftest_out('compact-window.mjs --selftest', rc, o, e)
# 파비콘 지키기: 임시 폴더에 묶음 · Vite · CRA 저장소를 만들어 push · PR 판정과 셸 따옴표 · PowerShell 읽기를 봄(가짜 홈 git 설정만)
p = os.path.join(K, 'global', 'hooks', 'favicon-guard.mjs')
if os.path.isfile(p):
    rc, o, e = run(['node', p, '--selftest'], cwd=os.path.join(K, 'global', 'hooks'), timeout=300)
    selftest_out('favicon-guard.mjs --selftest', rc, o, e)
# 스킬 adm(사내 업무 도구 화면 글) 검사기 · 훅 시험: 시험 자료를 임시 폴더로 옮겨 돌림(가짜 .git, 범위 파일 없이)
p = os.path.join(K, 'skills', 'skills', 'adm', 'scripts', 'selftest.py')
if os.path.isfile(p) and PY:
    rc, o, e = run([shutil.which(PY) or PY, '-B', p], timeout=180)
    selftest_out('adm selftest.py', rc, o, e)
elif not os.path.isfile(p):
    check('4 훅 시험', 'adm selftest.py', None, '키트에 없음')
# adm 훅 넣기: 설정 조각을 합치면 PostToolUse 에 한 번만 들고(다시 합쳐도 그대로, 옛 꼴 줄은 키트 줄 하나로),
# 설정에 든 명령 줄을 Claude Code 처럼 Git Bash 로 그대로 돌리면 사내 도구 화면의 설명 문단을 돌려보내는지(python3 이름 · 한글 입력까지)
ADM_SRC = os.path.join(K, 'skills', 'skills', 'adm')
ADM_KEY = 'skills/adm/scripts/check.py'


def adm_entries(path):
    try:
        d = json.load(open(path, encoding='utf-8'))
    except Exception:
        return None
    return [h.get('command', '') for e in ((d.get('hooks') or {}).get('PostToolUse') or []) for h in e.get('hooks', []) if ADM_KEY in h.get('command', '')]


if os.path.isdir(ADM_SRC) and PY:
    got = adm_entries(S)
    check('4c adm 훅 넣기', '설정 합치기로 PostToolUse 에 한 번만 들어감', got is not None and len(got) == 1, str(got)[:160])
    rc, o, e = run([shutil.which(PY) or PY, os.path.join(K, 'global', 'merge-settings.py'), '--write', '--target', S])
    got2 = adm_entries(S)
    check('4c adm 훅 넣기', '다시 합쳐도 그대로(한 번만)', rc == 0 and got2 == got, tail(o + e, 120))
    SO = os.path.join(F, 'settings-old-adm.json')
    json.dump({'hooks': {'PostToolUse': [
        {'matcher': 'Write', 'hooks': [{'type': 'command', 'command': 'echo 내 훅'}]},
        {'matcher': 'Edit', 'hooks': [{'type': 'command', 'command': 'python3 "' + FH + '/.claude/skills/adm/scripts/check.py" --hook'}]}]}},
        open(SO, 'w', encoding='utf-8'), ensure_ascii=False)
    rc, o, e = run([shutil.which(PY) or PY, os.path.join(K, 'global', 'merge-settings.py'), '--write', '--target', SO])
    go = adm_entries(SO)
    mine = json.load(open(SO, encoding='utf-8'))['hooks']['PostToolUse'] if go is not None else []
    check('4c adm 훅 넣기', '옛 꼴 adm 줄은 키트 줄 하나로 · 내 훅은 그대로', rc == 0 and go == got and any('내 훅' in h.get('command', '') for x in mine for h in x.get('hooks', [])),
          tail(o + e, 120) + ' / ' + str(go)[:100])
    if got:
        shutil.copytree(ADM_SRC, os.path.join(C, 'skills', 'adm'), ignore=shutil.ignore_patterns('__pycache__', 'local'), dirs_exist_ok=True)
        AR4 = os.path.join(F, '관리자 도구'); os.makedirs(os.path.join(AR4, '.git'), exist_ok=True); os.makedirs(os.path.join(AR4, 'app', 'admin'), exist_ok=True)
        AP4 = os.path.join(AR4, 'app', 'admin', 'page.tsx')
        LG4 = '이 화면은 정책을 관리하는 곳입니다. 정책마다 적용 기간과 금액을 정할 수 있고 저장하면 바로 반영됩니다.'
        BODY4 = 'export default function P() {\n  return (\n    <main>\n      <h1>정책</h1>\n      <p>' + LG4 + '</p>\n    </main>\n  )\n}\n'
        open(AP4, 'w', encoding='utf-8').write(BODY4)
        inp4 = json.dumps({'session_id': 'win-check', 'hook_event_name': 'PostToolUse', 'tool_name': 'Write', 'cwd': AR4,
                           'tool_input': {'file_path': AP4, 'content': BODY4}, 'tool_response': {'type': 'create', 'filePath': AP4}}, ensure_ascii=False)
        rc, o, e = bash(got[0], inp=inp4, timeout=60)
        check('4c adm 훅 넣기', '설정 속 명령 줄 그대로(Git Bash · ' + PY + ')로 설명 문단을 돌려보냄', rc == 0 and '"block"' in o and 'R3' in o and 'Traceback' not in e,
              '끝 ' + str(rc) + ' / ' + tail(o + e, 160))
        inp5 = json.dumps({'session_id': 'win-check', 'hook_event_name': 'PostToolUse', 'tool_name': 'Write', 'cwd': F,
                           'tool_input': {'file_path': os.path.join(F, 'memo.txt'), 'content': '메모'}, 'tool_response': {'type': 'create'}}, ensure_ascii=False)
        rc, o, e = bash(got[0], inp=inp5, timeout=60)
        check('4c adm 훅 넣기', '사내 도구가 아닌 파일은 조용히 지나감', rc == 0 and not o.strip() and 'Traceback' not in e, '끝 ' + str(rc) + ' / ' + tail(o + e, 120))
elif not os.path.isdir(ADM_SRC):
    check('4c adm 훅 넣기', '스킬 adm', None, '키트에 없음')
# 지휘자 층 계정 전환의 계정 복사 확인 창 처리(창에 키를 안 보냄, 창1 고르기 · 창2 Continue 모두 사용자 몫). 진짜 Orca 화면 글자는 Actions 로 못 봄(처음 돌려 보고 확인)
p = os.path.join(K, 'conductor', '.claude', 'conductor', 'lib', 'test_acct_gate.py')
if os.path.isfile(p) and PY:
    rc, o, e = run([shutil.which(PY) or PY, '-B', '-I', p], timeout=120)
    selftest_out('test_acct_gate.py', rc, o, e)
# 당번 감시 허용 창 거절(--deny) · 계정 복사 창 · 창 모양 판정(12-21 원본 438d1e9 옮김): 윈도우 「> 1.」 선택 표시 · CRLF 화면 · 감시 루프를 가짜 화면으로.
# 진짜 Orca 에 닿지 않음(run 을 바꿔 끼움). 실제 Orca 화면 글자는 Actions 로 못 봄(처음 돌려 보고 확인)
p = os.path.join(K, 'conductor', '.claude', 'conductor', 'lib', 'test_duty_watch.py')
if os.path.isfile(p) and PY:
    rc, o, e = run([shutil.which(PY) or PY, '-B', '-I', p], timeout=300)
    selftest_out('test_duty_watch.py', rc, o, e)
# 12-24 새 버전: 무거운 시험 줄 세우기 도구, 틀린 규칙 찾기 도구(가짜 claude), 업데이트 플러그인(격리한 설정 · 로컬 git 마켓, 진짜 claude CLI. 모델 안 부름)
p = os.path.join(K, 'global', 'tools', 'heavy-line.py')
if os.path.isfile(p) and PY:
    rc, o, e = run([shutil.which(PY) or PY, '-B', '-I', p, '--selftest'], timeout=120)
    selftest_out('heavy-line.py --selftest', rc, o, e)
_here = os.path.dirname(os.path.abspath(__file__))
p = os.path.join(_here, 'ctx-limit.py')
if os.path.isfile(p) and PY:
    ENV['TOKEN_BUDGET'] = os.path.join(K, 'global', 'hooks', 'token-budget.py')
    rc, o, e = run([shutil.which(PY) or PY, '-B', p], timeout=60)
    ENV.pop('TOKEN_BUDGET')
    selftest_out('ctx-limit.py', rc, o, e)
p, _tool = os.path.join(_here, 'rules-audit', 'test.py'), os.path.join(K, 'global', 'rules-audit.py')
if os.path.isfile(p) and os.path.isfile(_tool) and PY:
    ENV['RULES_AUDIT_TOOL'] = _tool
    rc, o, e = run([shutil.which(PY) or PY, '-B', '-I', p, os.path.join(F, 'ra-test')], timeout=300)
    ENV.pop('RULES_AUDIT_TOOL')
    selftest_out('rules-audit test.py', rc, o, e)
p, _pack = os.path.join(_here, 'plugin', 'test.py'), os.path.join(_here, '..', 'setup-kit.tar.gz')
if os.path.isfile(p) and os.path.isfile(_pack) and PY:
    if shutil.which('claude'):
        rc, o, e = run([shutil.which(PY) or PY, '-B', '-I', p, _pack, os.path.join(F, 'pl-test')], timeout=600)
        selftest_out('plugin test.py', rc, o, e)
    else:
        check('4 훅 시험', 'plugin test.py', None, 'claude 명령이 없음')
# 새벽 탭 정리 · Orca 알림 띄우기 · 메모리 돌보기(12-22 원본 667460b 옮김): 모두 가짜 Orca. ORCA_BIN 을 없는 자리로 줘 진짜 탭에 닿을 길을 막는다
_orca_bin = ENV.get('ORCA_BIN')
ENV['ORCA_BIN'] = os.path.join(F, 'no-orca')
for t in ('test_tab_tidy.py', 'test_orca_bell.py', 'test_mem_care.py', 'test_name_sync.py'):
    p = os.path.join(K, 'conductor', '.claude', 'conductor', 'lib', t)
    if os.path.isfile(p) and PY:
        rc, o, e = run([shutil.which(PY) or PY, '-B', '-I', p], timeout=300)
        selftest_out(t, rc, o, e)
if _orca_bin is None:
    ENV.pop('ORCA_BIN')
else:
    ENV['ORCA_BIN'] = _orca_bin
# 지휘자 층 규칙 점검의 워크트리 판정(하위 에이전트 · 스크래치패드 워크트리 빼기)을 윈도우 git 이 적는 경로로
p = os.path.join(K, 'conductor', '.claude', 'conductor', 'lib', 'test_rules_wt.py')
if os.path.isfile(p) and PY:
    rc, o, e = run([shutil.which(PY) or PY, '-B', '-I', p], timeout=120)
    selftest_out('test_rules_wt.py', rc, o, e)

# ── 4b. 「받았다 한 줄」 훅(18번 묶음 4절 6번이 지휘자 프로젝트에 깖): 키트 명령으로 놓고, 합친 줄을 Git Bash 로 ──
ACK = os.path.join(K, 'conductor', '.claude', 'hooks', 'conductor-slack-ack.mjs')
ACKF = os.path.join(K, 'parts', 'slack-ack-hooks.json')
if os.path.isfile(ACK) and os.path.isfile(ACKF) and PY:
    CA = os.path.join(F, 'orca', 'projects', 'ack-cond')
    os.makedirs(os.path.join(CA, '.claude'), exist_ok=True)
    SA = os.path.join(CA, '.claude', 'settings.json'); open(SA, 'w', encoding='utf-8').write('{}\n')
    rc, o, e = run([shutil.which(PY) or PY, '-I', os.path.join(K, 'global', 'kit-put.py'), 'put', os.path.join(CA, '.claude', 'hooks'), ACK])
    check('4b 받았다 훅', 'kit-put 으로 지휘자 프로젝트 훅 자리에 놓기', rc == 0 and os.path.isfile(os.path.join(CA, '.claude', 'hooks', 'conductor-slack-ack.mjs')), tail(o + e))
    rc, o, e = run([shutil.which(PY) or PY, '-I', os.path.join(K, 'global', 'merge-settings.py'), '--fragment', ACKF, '--target', SA, '--write'])
    try:
        sa = json.load(open(SA, encoding='utf-8'))
    except Exception as ex:
        sa = {}; e += str(ex)
    areg = {ev: [h['command'] for m in (sa.get('hooks') or {}).get(ev, []) for h in m.get('hooks', []) if 'conductor-slack-ack' in h.get('command', '')] for ev in ('PreToolUse', 'PostToolUse')}
    check('4b 받았다 훅', '지휘자 프로젝트 설정에 두 줄 합침(PreToolUse SendMessage · PostToolUse Bash)', rc == 0 and len(areg['PreToolUse']) == 1 and len(areg['PostToolUse']) == 1, tail(o + e))
    rc, o, e = run(['node', os.path.join(CA, '.claude', 'hooks', 'conductor-slack-ack.mjs'), '--selftest'], timeout=60)
    selftest_out('conductor-slack-ack.mjs --selftest', rc, o, e)
    TH = '1796649936.040209'
    hand = {'to': 'worker', 'message': '먼저 ~/Agents/slack-conductor/bin/sc take ' + TH + ' --topic "시험" 을 돌리고 진행은 그 스레드에'}
    sent = {'command': '~/Agents/slack-conductor/bin/sc say ' + TH + ' --note "받았어요. 끝나면 여기로 올려요"'}
    led = os.path.join(CA, '.claude', 'conductor', 'state', 'slack-ack.json')
    # 사용자가 슬랙에 쓴 받은 글(봇이 홈 아래 스레드 폴더에 in-001.md 로 둠). 받은 글이 있는 스레드만 막는다(원본 e6d379e, 12-08)
    thd = os.path.join(F, 'Agents', 'slack-conductor', 'state', 'threads', TH)
    os.makedirs(thd, exist_ok=True)
    with open(os.path.join(thd, 'in-001.md'), 'w', encoding='utf-8') as fp:
        fp.write('사용자가 쓴 글(시험)\n')
    TH2 = '1796649999.000001'   # 지휘자가 탭 일로 연 목표 스레드(받은 글 없음)
    goal = {'to': 'worker', 'message': '먼저 ~/Agents/slack-conductor/bin/sc take ' + TH2 + ' --topic "목표" 를 돌리고 진행은 그 스레드에'}
    for label, cpd in (('윈도우 꼴 경로', CA), ('슬래시 꼴 경로', CA.replace('\\', '/'))):
        if os.path.exists(led):
            os.remove(led)
        env_a = dict(ENV, CLAUDE_PROJECT_DIR=cpd)

        def hk(cmd, data):
            try:
                # data 는 sample() 이 만든 JSON 글(다시 감싸지 않음: 두 번 감싸면 훅이 글자 하나로 읽어 아무것도 못 봄, 12-08 첫 윈도우 실행)
                pr = subprocess.run([BASH, '-c', cmd], input=data, capture_output=True, text=True,
                                    encoding='utf-8', errors='replace', env=env_a, cwd=CA, timeout=60)
                return pr.returncode, pr.stdout, pr.stderr
            except Exception as ex:
                return 'err', '', str(ex)
        if not (areg['PreToolUse'] and areg['PostToolUse']):
            check('4b 받았다 훅', label + ' 동작', None, '합친 줄이 없어 못 잼'); continue
        rc1, o1, e1 = hk(areg['PreToolUse'][0], sample('PreToolUse', 'SendMessage', hand))
        ok1 = rc1 == 0 and '"deny"' in o1 and TH in o1
        if not ok1:   # 못 막았으면 훅 파일을 셸이 찾는지 같이 찍음(경로 꼴 문제인지 가르기)
            _r, _o, _e = hk('f="$CLAUDE_PROJECT_DIR/.claude/hooks/conductor-slack-ack.mjs"; [ -f "$f" ] && echo 파일있음 || echo "파일없음 $f"; command -v node || echo node없음; node -p "\'node 홈 \' + require(\'os\').homedir()"', '')
            o1 += ' / 진단 ' + _o + _e + ' 받은 글 자리 ' + thd   # node 홈과 받은 글 자리가 다르면 홈 문제
        check('4b 받았다 훅', label + ': 받았다 글 없이 맡기면 막음', ok1, tail(o1 + e1, 400))
        post = sample('PostToolUse', 'Bash', sent, extra={'tool_response': {'stdout': '슬랙에 올림(note)', 'stderr': ''}})
        rc2, o2, e2 = hk(areg['PostToolUse'][0], post)
        try:
            ok2 = TH in json.load(open(led, encoding='utf-8'))
        except Exception as ex:
            ok2 = False; e2 += ' 장부 ' + str(ex)
        check('4b 받았다 훅', label + ': sc say --note 를 장부(.claude/conductor/state)에 적음', rc2 == 0 and ok2, tail(o2 + e2))
        rc3, o3, e3 = hk(areg['PreToolUse'][0], sample('PreToolUse', 'SendMessage', hand))
        check('4b 받았다 훅', label + ': 받았다 글을 올린 뒤 맡기면 통과', rc3 == 0 and '"deny"' not in o3, tail(o3 + e3))
        rc4, o4, e4 = hk(areg['PreToolUse'][0], sample('PreToolUse', 'SendMessage', {'to': 'worker', 'message': '[지휘자] 일반 안내'}))
        check('4b 받았다 훅', label + ': 맡기는 글이 아니면 그대로', rc4 == 0 and not o4.strip(), tail(o4 + e4))
        rc5, o5, e5 = hk(areg['PreToolUse'][0], sample('PreToolUse', 'SendMessage', goal))
        check('4b 받았다 훅', label + ': 받은 글 없는 목표 스레드는 그대로', rc5 == 0 and '"deny"' not in o5, tail(o5 + e5))
else:
    check('4b 받았다 훅', '키트에 훅 · 조각', None if not PY else False, '없음')

# ── 5. 묶음별 스크립트: 셸 문법 · 맥 전용 명령 · 파이썬 컴파일 ──────────────
MAC = re.compile(r'\b(launchctl|osascript|pbcopy|pbpaste|caffeinate|ditto|sw_vers|defaults (?:read|write)|security (?:find|add|delete)-generic-password|open -a|mdfind|plutil|xattr|codesign|diskutil|tmutil|pmset|networksetup|scutil|brew)\b|/Applications/|~/Library/|\$HOME/Library/')
POSIXPY = re.compile(r'^\s*(?:import|from)\s+(fcntl|termios|pwd|grp|resource|tty|pty)\b', re.M)
groups = {}
for root, dirs, files in os.walk(K):
    dirs[:] = [d for d in dirs if d not in ('node_modules', '.git', '__pycache__')]
    rel = os.path.relpath(root, K).replace('\\', '/')
    top = rel.split('/')[0] if rel != '.' else '.'
    if top == 'projects' and '/' in rel:
        top = 'projects/' + rel.split('/')[1]
    for fn in files:
        p = os.path.join(root, fn)
        try:
            head = open(p, 'rb').read(200000)
        except OSError:
            continue
        if b'\0' in head[:4000]:
            continue
        txt = head.decode('utf-8', 'replace')
        g = groups.setdefault(top, {'sh': 0, 'zsh': 0, 'shbad': [], 'mac': 0, 'macfiles': [], 'py': 0, 'pybad': [], 'posixpy': [], 'ps1': 0})
        first = txt.split('\n', 1)[0]
        if fn.endswith('.sh') or fn.endswith('.zsh') or first.startswith('#!') and ('sh' in first.split('/')[-1]):
            if 'zsh' in first or fn.endswith('.zsh'):
                g['zsh'] += 1
            else:
                g['sh'] += 1
                rc, o, e = run([BASH, '-n', p], timeout=30)
                if rc != 0:
                    g['shbad'].append(fn)
        if fn.endswith('.py'):
            g['py'] += 1
            if POSIXPY.search(txt):
                g['posixpy'].append(fn)
        if fn.endswith('.ps1'):
            g['ps1'] += 1
        if fn.endswith(('.sh', '.zsh', '.py', '.mjs', '.js', '.json', '.plist')) or first.startswith('#!'):
            hits = len(MAC.findall(txt))
            if hits:
                g['mac'] += hits
                g['macfiles'].append(fn)
if PY:
    for top in groups:
        d = os.path.join(K, *top.split('/')) if top != '.' else K
        rc, o, e = run([shutil.which(PY) or PY, '-c', 'import compileall,sys;sys.exit(0 if compileall.compile_dir(sys.argv[1],quiet=1,force=True) else 1)', d], timeout=300)
        if rc != 0:
            groups[top]['pybad'].append(tail(o + e, 120))
for top, g in sorted(groups.items()):
    if not (g['sh'] or g['zsh'] or g['py'] or g['mac'] or g['ps1']):
        continue
    note = (f"sh {g['sh']}(문법 틀림 {len(g['shbad'])}) · zsh {g['zsh']} · py {g['py']} · ps1 {g['ps1']} · "
            f"맥 전용 명령 {g['mac']}곳({', '.join(sorted(set(g['macfiles']))[:6])}) · 유닉스 전용 파이썬 모듈 {', '.join(g['posixpy']) or '없음'}")
    bad = bool(g['shbad'] or g['pybad'] or g['zsh'] or g['mac'] or g['posixpy'])
    check('5 묶음 파일', top, (None if bad else True), note + (' · 파이썬 컴파일 ' + '; '.join(g['pybad']) if g['pybad'] else ''))

# ── 6. 키트 도구가 윈도우 Orca 자리를 찾나(가짜 %LOCALAPPDATA% · %APPDATA%) ──────────
# 실측 자리(12-02): 앱 %LOCALAPPDATA%\Programs\orca\Orca.exe, 명령 ...\resources\bin\orca.exe, 데이터 %APPDATA%\orca.
# 가짜 Orca.exe · orca.exe 는 node.exe 사본(ELECTRON_RUN_AS_NODE=1 이면 진짜 Orca 도 node 처럼 스크립트를 돈다)
NODE = shutil.which('node')
if not NODE:
    check('6 Orca 자리', '가짜 Orca', None, 'node 없음')
else:
    LA, AD = os.path.join(F, 'la'), os.path.join(F, 'ad')
    od = os.path.join(LA, 'Programs', 'orca'); os.makedirs(os.path.join(od, 'resources', 'bin'), exist_ok=True)
    shutil.copy(NODE, os.path.join(od, 'Orca.exe')); shutil.copy(NODE, os.path.join(od, 'resources', 'bin', 'orca.exe'))
    os.makedirs(os.path.join(AD, 'orca', 'claude-profiles', 'a'), exist_ok=True)
    st = os.path.join(F, 'orca-state.json')
    fake = os.path.join(F, 'fake-orca-call.cjs')
    open(fake, 'w', encoding='utf-8').write(
        "const fs=require('fs');const st=process.env.FAKE_STATE;const m=process.argv[2];"
        "let s=JSON.parse(fs.readFileSync(st,'utf8'));"
        "if(m==='settings.get'){console.log(JSON.stringify({id:'x',ok:true,result:{settings:s}}))}"
        "else if(m==='settings.update'){Object.assign(s,JSON.parse(process.argv[3]));fs.writeFileSync(st,JSON.stringify(s));console.log(JSON.stringify({id:'x',ok:true,result:{}}))}"
        "else process.exit(1);\n")
    E6 = dict(ENV, LOCALAPPDATA=LA, APPDATA=AD, FAKE_STATE=st, ORCA_CALL=fake)
    E6.pop('ORCA_EXE', None)

    def run6(argv, timeout=120):
        try:
            q = subprocess.run(argv, capture_output=True, text=True, encoding='utf-8', errors='replace', env=E6, cwd=F, timeout=timeout)
            return q.returncode, q.stdout, q.stderr
        except subprocess.TimeoutExpired:
            return 'timeout', '', ''
    ot = os.path.join(K, 'tools', 'orca-terminal.sh')
    if os.path.isfile(ot):
        open(st, 'w', encoding='utf-8').write('{"agentDefaultSurface":"chat","nativeChatProviders":{"claude":true}}')
        rc, o, e = run6([BASH, ot])
        try:
            sj = json.load(open(st, encoding='utf-8'))
        except Exception:
            sj = {}
        ok = rc == 0 and '바꿈(기본 chat' in o and sj.get('agentDefaultSurface') == 'terminal' and not (sj.get('nativeChatProviders') or {}).get('claude')
        check('6 Orca 자리', 'orca-terminal.sh 가 %LOCALAPPDATA%\\Programs\\orca\\Orca.exe 로 바꿈', ok, tail(o + e, 200))
        rc, o, e = run6([BASH, ot])
        check('6 Orca 자리', 'orca-terminal.sh 두 번째는 바꿀 것 없음', rc == 0 and '이미 터미널' in o, tail(o + e, 160))
    sv = os.path.join(K, 'tools', 'survey.sh')
    if os.path.isfile(sv):
        rc, o, e = run6([BASH, sv], timeout=300)
        open(os.path.join(OUT, 'survey-win.log'), 'w', encoding='utf-8').write(o + '\n--- stderr ---\n' + e)
        lines = o.splitlines()
        orca_line = next((x for x in lines if x.startswith('orca ')), '')
        want = {'명령 자리': orca_line.replace('\\', '/').endswith('/Programs/orca/resources/bin/orca.exe'),
                '앱 판': any(x.startswith('Orca 앱 판: ') and len(x) > len('Orca 앱 판: ') for x in lines),
                '프로필 1개': any('Orca Claude 계정 프로필: 1개' in x for x in lines),
                '데이터 폴더': any(x.startswith('Orca 설정 폴더(윈도우): ') for x in lines)}
        check('6 Orca 자리', 'survey.sh 윈도우 Orca 줄', rc == 0 and all(want.values()),
              ', '.join(k + ('=맞음' if v else '=틀림') for k, v in want.items()) + ' / ' + tail(orca_line, 120))

# ── 7. 전역 훅 · 도구가 윈도우 Orca 자리(가짜 orca.exe)를 실제로 부르나 ─────────────────
# orca-title(제목 맞추기) · claude-home(계정 폴더) · net-resume(끊긴 턴 이어 가기)를 가짜 %LOCALAPPDATA%\Programs\orca\resources\bin\orca.exe 로 끝까지 돌린다.
# net-resume 은 가짜 claude.exe 가 훅을 자식으로 불러, 윈도우 프로세스 표에서 대화 세션(claude, -p 아님)을 알아보는지까지 본다.
FAKE_ORCA7 = r"""import json, os, subprocess, sys, time
def _out():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
def orca():
    _out()
    a = sys.argv[1:]
    with open(os.environ['FAKE_ORCA_LOG'], 'a', encoding='utf-8') as f:
        f.write(' '.join(a) + '\n')
    if a[:2] == ['worktree', 'ps']:
        print(json.dumps({'result': {'worktrees': [{'repo': 'kit-proj', 'displayName': 'win-tab', 'path': os.environ.get('FAKE_WT_PATH', ''), 'agents': [{'paneKey': 'pk-1'}]}]}}))
    elif a[:2] == ['account', 'list']:
        print(json.dumps({'result': {'claude': {'activeAccountId': None, 'accounts': [], 'systemDefaultHome': os.environ.get('FAKE_ORCA_HOME', '')}}}))
    elif a[:2] == ['terminal', 'read']:
        print('API Error\n--------\n❯ \n--------\n  bypass permissions on')
    elif a[:2] == ['terminal', 'send']:
        print('{}')
    else:
        sys.exit(2)
def claude():
    r = subprocess.run([os.environ['FAKE_NODE'], os.environ['FAKE_HOOK']], input=os.environ.get('FAKE_HOOK_INPUT', '{}').encode('utf-8'), capture_output=True)
    sys.stdout.write(r.stdout.decode('utf-8', 'replace'))
    sys.stdout.flush()
    time.sleep(float(os.environ.get('FAKE_CLAUDE_STAY') or 0))   # 진짜 claude 처럼 훅 뒤에도 떠 있음(net-resume 은 보내기 앞에 claude 가 살아 있는지 봄)
    sys.exit(r.returncode)
"""
NODE7 = shutil.which('node')
if os.name != 'nt':
    check('7 전역 Orca', '가짜 orca.exe 로 orca-title · claude-home · net-resume', None, '윈도우가 아님')
elif not (NODE7 and PY):
    check('7 전역 Orca', '가짜 orca.exe', None, 'node · python 없음')
else:
    from pip._vendor.distlib.scripts import ScriptMaker
    L7 = os.path.join(F, 'la7'); B7 = os.path.join(L7, 'Programs', 'orca', 'resources', 'bin'); os.makedirs(B7)
    M7 = os.path.join(F, 'mods7'); os.makedirs(M7)
    CB7 = os.path.join(F, 'cbin7'); os.makedirs(CB7)
    open(os.path.join(M7, 'kitfakes.py'), 'w', encoding='utf-8').write(FAKE_ORCA7)
    for d, ent in ((B7, 'orca = kitfakes:orca'), (CB7, 'claude = kitfakes:claude')):
        mk = ScriptMaker(None, d); mk.executable = sys.executable; mk.variants = {''}; mk.make_multiple([ent])
    OLOG = os.path.join(F, 'orca7.log')
    E7 = dict(ENV, LOCALAPPDATA=L7, PYTHONPATH=M7, FAKE_ORCA_LOG=OLOG, FAKE_NODE=NODE7, FAKE_ORCA_HOME=C)
    for k in ('ORCA_CLI_BIN_DIR', 'ORCA_PANE_KEY', 'ORCA_TERMINAL_HANDLE', 'ORCA_TITLE_OFF'):
        E7.pop(k, None)

    def run7(argv, env, inp=None, timeout=90):
        try:
            p = subprocess.run(argv, input=inp, capture_output=True, text=True, encoding='utf-8', errors='replace', env=env, cwd=F, timeout=timeout)
            return p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired:
            return 'timeout', '', ''

    def olog():
        try:
            return open(OLOG, encoding='utf-8').read()
        except OSError:
            return ''

    hk = lambda n: os.path.join(C, 'hooks', n)
    # orca-title: 탭 키로 찾기, 탭 키가 안 맞으면 작업 폴더(윈도우 \ · 대소문자 다름)로 찾기
    E = dict(E7, ORCA_PANE_KEY='pk-1', FAKE_WT_PATH=PROJ)
    rc, o, e = run7([NODE7, hk('orca-title.mjs')], E, json.dumps({'cwd': PROJ, 'session_title': ''}))
    check('7 전역 Orca', 'orca-title: 가짜 orca.exe 의 worktree ps 로 제목을 냄', rc == 0 and '"sessionTitle":"kit-proj - win-tab"' in o and 'worktree ps --json' in olog(), tail(o + e + ' / 부른 것: ' + olog(), 200))
    E = dict(E7, ORCA_PANE_KEY='pk-other', FAKE_WT_PATH=PROJ.upper())
    rc, o, e = run7([NODE7, hk('orca-title.mjs')], E, json.dumps({'cwd': os.path.join(PROJ, 'Sub'), 'session_title': ''}))
    check('7 전역 Orca', 'orca-title: 탭 키가 없으면 작업 폴더(\\ · 대소문자 다름)로 찾음', rc == 0 and 'kit-proj - win-tab' in o, tail(o + e, 200))
    # claude-home: Orca 가 말하는 기본 계정 폴더
    rc, o, e = run7([shutil.which(PY) or PY, os.path.join(C, 'tools', 'claude-home'), '--json'], dict(E7, CLAUDE_HOME_CACHE=os.path.join(F, 'ch7.json')))
    try:
        d = json.loads(o)
    except Exception:
        d = {}
    check('7 전역 Orca', 'claude-home: 가짜 orca.exe 에서 계정 폴더를 읽음', rc == 0 and d.get('source') == 'orca' and os.path.normcase(d.get('home') or '') == os.path.normcase(C), tail(o + e, 200))
    # net-resume: 대화 세션(가짜 claude.exe, -p 아님)이면 연결 확인 뒤 터미널에 이어 가기를 보냄
    tr = os.path.join(F, 'tr7.jsonl')
    open(tr, 'w', encoding='utf-8').write(json.dumps({'type': 'user', 'message': {'content': 'x'}}) + '\n' + json.dumps({'type': 'assistant', 'isApiErrorMessage': True}) + '\n')
    nlog = os.path.join(C, 'hooks', 'net-resume.log')

    def nread():
        try:
            return open(nlog, encoding='utf-8').read()
        except OSError:
            return ''

    def stopfail(sid, args, stay='0'):
        inp = json.dumps({'hook_event_name': 'StopFailure', 'session_id': sid, 'transcript_path': tr, 'error': 'server_error',
                          'last_assistant_message': 'API Error: Connection lost mid-response. The response above may be incomplete.'})
        E = dict(E7, ORCA_TERMINAL_HANDLE='term-7', FAKE_HOOK=hk('net-resume.mjs'), FAKE_HOOK_INPUT=inp,
                 NET_RESUME_PROBE_URL='https://github.com', NET_RESUME_POLL_MS='300', FAKE_CLAUDE_STAY=stay)
        return run7([os.path.join(CB7, 'claude.exe')] + args, E)

    rc, o, e = stopfail('win7print', ['-p', 'x'])
    lg = nread()
    check('7 전역 Orca', 'net-resume: claude -p 가 부른 훅은 건너뜀', 'win7prin 건너뜀: 대화 세션이 아님' in lg, tail(lg + o + e, 200))
    rc, o, e = stopfail('win7chat', ['--dangerously-skip-permissions'], stay='20')
    sent = False
    for _ in range(60):
        lg = nread()
        if any(('win7chat ' + w) in lg for w in ('이어 가기 보냄', '안 보냄', '보내기 실패', '포기', '건너뜀')):
            sent = 'win7chat 이어 가기 보냄' in lg
            break
        time.sleep(1)
    check('7 전역 Orca', 'net-resume: 대화 세션을 알아보고 연결 확인 뒤 가짜 orca.exe 로 이어 가기를 보냄',
          sent and olog().count('terminal send --terminal term-7') == 2, tail(lg, 220) + ' / 부른 것: ' + tail(olog(), 160))
    # 보내기 앞에 그 claude 가 끝났으면(탭을 닫음 · 다시 시작) 보내지 않음. 상태 파일에는 기다리던 감시 번호가 남아 있는데
    # 그 번호를 다른 프로그램(이 시험 프로세스)이 쓰는 경우를 같이 본다(컴퓨터를 꺼 남은 표시: 「이미 기다리는 중」으로 빠지면 안 됨)
    st7 = os.path.join(C, 'hooks', 'state', 'net-resume')
    os.makedirs(st7, exist_ok=True)
    json.dump({'resumes': [], 'watcher': os.getpid()}, open(os.path.join(st7, 'win7gone.json'), 'w'))
    rc, o, e = stopfail('win7gone', ['--dangerously-skip-permissions'])
    got = ''
    for _ in range(60):
        lg = nread()
        hit = [x for x in lg.splitlines() if 'win7gone ' in x and any(w in x for w in ('이어 가기 보냄', '안 보냄', '보내기 실패', '포기'))]
        if hit:
            got = hit[-1]
            break
        time.sleep(1)
    check('7 전역 Orca', 'net-resume: 남은 감시 표시는 걸러 내고, 보내기 앞에 claude 가 끝났으면 안 보냄', '안 보냄: 그 탭의 claude 가 끝남' in got and olog().count('terminal send --terminal term-7') == 2, tail(got or lg, 220))

# ── 8. 전역 해제(명세 묶음 1 · 2 · 3 의 8. 되돌리기, 윈도우는 ~/.Trash 대신 "$B/trash") ─────────
# 깔기 전 상태: .claude 가 비어 있었음(settings 는 {}). 훅 폴더 · 규칙 파일 · 하위 문서 · 지휘자 설정 · 키트 도구는 원래 없던 것이라 치운다.
if not PY:
    check('8 전역 해제', '되돌리기', None, 'python 없음')
else:
    B8 = os.path.join(F, 'kit-backup'); os.makedirs(B8, exist_ok=True)
    open(os.path.join(B8, 'settings.json'), 'w', encoding='utf-8').write('{}\n')
    PUT = os.path.join(K, 'global', 'kit-put.py').replace('\\', '/')
    b8 = B8.replace('\\', '/')
    cmd = (f'set -e; P="{PUT}"; B="{b8}"; '
           f'{PY} -I "$P" copy "$B/settings.json" ~/.claude/settings.json; '
           f'{PY} -I "$P" trash ~/.claude/state/kit-deny.json; '
           f'{PY} -I "$P" trash ~/.claude/hooks; '
           'mkdir -p "$B/trash"; '
           'mv ~/.claude/tools/claude-home ~/.claude/tools/msg-copy.py ~/.claude/tools/cfg-snap.sh "$B/trash/"; '
           'mv ~/.claude/CLAUDE.md ~/.claude/docs ~/.claude/conductor-project "$B/trash/"; echo 되돌림 끝')
    rc, o, e = bash(cmd, timeout=120)
    left = [n for n in ('hooks', 'CLAUDE.md', 'docs', 'conductor-project', os.path.join('state', 'kit-deny.json'),
                        os.path.join('tools', 'claude-home'), os.path.join('tools', 'msg-copy.py'), os.path.join('tools', 'cfg-snap.sh'))
            if os.path.exists(os.path.join(C, n))]
    try:
        sj = json.load(open(os.path.join(C, 'settings.json'), encoding='utf-8'))
    except Exception:
        sj = None
    check('8 전역 해제', '명세 되돌리기 명령(kit-put copy · trash, mv "$B/trash")이 Git Bash 에서 끝까지 돎', rc == 0 and '되돌림 끝' in o, tail(o + e, 200))
    check('8 전역 해제', 'settings 가 깔기 전({})으로, 훅 · 규칙 · 문서 · 도구 · 고치기 막기 기록이 남지 않음', sj == {} and not left, f'settings {sj} / 남은 것 {left}')
    tr8 = glob.glob(os.path.join(F, '.Trash', '*')) + glob.glob(os.path.join(F, 'conductor-kit-backup', 'trash', '*'))
    check('8 전역 해제', 'kit-put trash 는 지우지 않고 휴지통 자리로 옮김', any('hooks' in os.path.basename(x) for x in tr8), '휴지통: ' + ', '.join(os.path.basename(x) for x in tr8)[:200])

# ── 9. 커넥터 갈래: 명세(parts/connectors.md)의 코드 블록을 그대로 꺼내 Git Bash 로(가짜 홈) ──────
# 0 공통 준비 · 4 백업 · 6 의 2(쓰기 후보 고르기) · 6 의 3(ask 규칙 넣기) · 7 확인 · 8 되돌리기. 전역 env(PYTHONUTF8) 없이 돌려
# 명세의 파이썬 조각만으로 한글 settings.json 이 안 깨지는지도 본다. 사람의 claude.ai 연결과 도구 목록은 가짜 이름으로 대신한다.
def md_blocks(path):
    out, cur, buf = {}, '', None
    for line in open(path, encoding='utf-8').read().splitlines():
        if buf is None and line.startswith('## '):
            cur = line[3:].strip(); out.setdefault(cur, [])
        elif buf is None and line.strip().startswith('```bash'):
            buf = []
        elif buf is not None and line.strip() == '```':
            out.setdefault(cur, []).append('\n'.join(buf)); buf = None
        elif buf is not None:
            buf.append(line)
    return out


CP9 = os.path.join(K, 'parts', 'connectors.md')
if not PY:
    check('9 커넥터', '명세 코드 블록', None, 'python 없음')
elif not os.path.isfile(CP9):
    check('9 커넥터', '명세 코드 블록', False, '키트에 parts/connectors.md 없음')
else:
    BL9 = md_blocks(CP9)
    sec9 = lambda pre: next((v for k, v in BL9.items() if k.startswith(pre)), [])
    fixpy = lambda t: re.sub(r'(?m)(^|[\s|;(])python3(?=\s)', lambda m: m.group(1) + PY, t)
    ST9 = 'kitwin9'
    os.makedirs(os.path.join(F, 'conductor-kit'), exist_ok=True)
    open(os.path.join(F, 'conductor-kit', '.backup-stamp'), 'w', encoding='utf-8', newline='').write(ST9 + '\n')
    B9 = os.path.join(F, 'conductor-kit-backup', ST9)
    SJ9 = os.path.join(C, 'settings.json')
    os.makedirs(C, exist_ok=True)
    BEFORE9 = '{\n  "kitTest": "한글 값",\n  "permissions": {\n    "ask": [\n      "Bash(git push:*)"\n    ]\n  }\n}\n'
    open(SJ9, 'w', encoding='utf-8', newline='').write(BEFORE9)
    # 파일 열기 기본 글자표는 윈도우 그대로(PYTHONUTF8 없음) 두고 화면 출력만 UTF-8 로: 명세 조각이 파일을 encoding 없이 열면 여기서 드러남
    E9 = dict(ENV); E9.pop('PYTHONUTF8', None); E9['PYTHONIOENCODING'] = 'utf-8'
    PRE9 = fixpy((sec9('0.') or [''])[0]) + '\nKIT="' + K.replace('\\', '/') + '"\n'

    def b9(body, timeout=60):
        try:
            p = subprocess.run([BASH, '-c', PRE9 + fixpy(body)], capture_output=True, text=True, encoding='utf-8', errors='replace', env=E9, cwd=F, timeout=timeout)
            return p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired:
            return 'timeout', '', ''

    blocks = {'4': sec9('4.'), '6': sec9('6.'), '7': sec9('7.'), '8': sec9('8.')}
    if not (blocks['4'] and len(blocks['6']) >= 2 and blocks['7'] and blocks['8']):
        check('9 커넥터', '명세에서 코드 블록 찾기(4 · 6 둘 · 7 · 8)', False, str({k: len(v) for k, v in blocks.items()}))
    else:
        rc, o, e = b9(blocks['4'][0])
        check('9 커넥터', '4 백업: settings 를 "$B/settings.connectors.json" 으로', os.path.isfile(os.path.join(B9, 'settings.connectors.json')), tail(o + e))
        os.makedirs(B9, exist_ok=True)
        open(os.path.join(B9, 'connector-tools.txt'), 'w', encoding='utf-8', newline='').write('\n'.join([
            'mcp__claude_ai_Notion__notion-search', 'mcp__claude_ai_Notion__notion-create-pages',
            'mcp__claude_ai_Google_Drive__read_file_content', 'mcp__claude_ai_Slack__slack_send_message']) + '\n')
        rc, o, e = b9(blocks['6'][0])
        cand = sorted(x for x in o.split() if x.startswith('mcp__'))
        want = ['mcp__claude_ai_Notion__notion-create-pages', 'mcp__claude_ai_Slack__slack_send_message']
        check('9 커넥터', '6 의 2: 쓰기 후보만 고름(search · read 는 빠짐)', rc == 0 and cand == want, tail(o + e))
        open(os.path.join(B9, 'connector-write.txt'), 'w', encoding='utf-8', newline='').write('\n'.join(cand) + '\n')
        rc, o, e = b9(blocks['6'][1])
        try:
            s9 = json.load(open(SJ9, encoding='utf-8'))
        except Exception as ex:
            s9 = {'오류': str(ex)}
        ask = (s9.get('permissions') or {}).get('ask') or []
        check('9 커넥터', '6 의 3: ask 규칙 둘 더함, 한글 값 · 있던 규칙 그대로(PYTHONUTF8 없이)',
              rc == 0 and 'JSON 정상' in o and ask == ['Bash(git push:*)'] + want and s9.get('kitTest') == '한글 값', tail(o + e + ' / ' + json.dumps(s9, ensure_ascii=False), 240))
        rc, o, e = b9(blocks['7'][0])
        check('9 커넥터', '7 확인: 넣은 이름이 모두 「맞음」', rc == 0 and o.count('맞음 ') == 2 and '이름 없음' not in o, tail(o + e))
        rc, o, e = b9(blocks['8'][0])
        after = open(SJ9, encoding='utf-8', newline='').read()
        check('9 커넥터', '8 되돌리기: settings 가 깔기 전과 바이트까지 같음', rc == 0 and after == BEFORE9, tail(o + e + ' / ' + after[:120]))

# ── 10. 규칙 정리 갈래(parts/rules-cleanup.md): 5 기억 백업 · 7 check_move.py · 긴 줄표 찾기 · 8 되돌리기(Git Bash, 가짜 프로젝트) ──
# check_move.py 는 -I 로 돌아 PYTHONUTF8 · PYTHONIOENCODING 이 먹지 않는다. 윈도우 기본 글자표에서 한글 옛 줄을 제대로 대조하는지 본다.
if not PY:
    check('10 규칙 정리', 'check_move.py', None, 'python 없음')
else:
    R10 = os.path.join(F, 'rc-proj'); r10 = R10.replace('\\', '/')
    os.makedirs(os.path.join(R10, 'docs'), exist_ok=True)

    def w10(rel, t):
        open(os.path.join(R10, rel), 'w', encoding='utf-8', newline='').write(t)

    G10 = 'git -c user.name=kit -c user.email=kit@example.invalid -c core.autocrlf=false'
    OLD10 = '# 시험 프로젝트\n- 한글 지침 하나 (11-01)\n- 둘째 지침은 하위 문서로 옮김\n- 셋째 지침은 빠짐\n'
    w10('CLAUDE.md', OLD10)
    rc, o, e = bash(f'cd "{r10}" && git init -q && {G10} add -A && {G10} commit -qm 처음 && echo 됨')
    w10('CLAUDE.md', '# 시험 프로젝트\n- 한글 지침 하나 (11-01)\n')
    w10('docs/rules.md', '- 둘째 지침은 하위 문서로 옮김\n')
    CM10 = os.path.join(K, 'tools', 'check_move.py').replace('\\', '/')
    rc, o, e = bash(f'cd "{r10}" && {G10} add -A && {G10} commit -qm 정리 && {PY} -I "{CM10}" "{r10}" --rev HEAD~1')
    check('10 규칙 정리', '7 check_move.py(-I): 한글 옛 줄 중 빠진 줄 하나만 찾음',
          rc == 0 and '어디에도 없는 줄 1개' in o and '셋째 지침은 빠짐' in o and '둘째' not in o, tail(o + e, 200))

    # 5 기억 백업: 맥은 ditto, 윈도우는 cp -Rp(부모 폴더를 먼저 만듦)
    M10 = os.path.join(F, 'mem10', 'memory'); os.makedirs(M10, exist_ok=True)
    open(os.path.join(M10, '지침-하나.md'), 'w', encoding='utf-8', newline='').write('---\nname: a\n---\n한글 기억\n')
    b10 = (F + '/kit-backup10').replace('\\', '/')
    rc, o, e = bash(f'command -v ditto >/dev/null && echo ditto있음 || echo ditto없음; mkdir -p "{b10}/rules-cleanup" && cp -Rp "{M10.replace(chr(92), "/")}" "{b10}/rules-cleanup/rc-proj-memory" && ls "{b10}/rules-cleanup/rc-proj-memory"')
    check('10 규칙 정리', '5 기억 백업: cp -Rp 로 한글 이름 기억 파일까지 복사', rc == 0 and '지침-하나.md' in o, tail(o + e))

    # 7 긴 줄표 찾기: 명세의 바이트 찾기(맥 기본 grep 은 -P 를 몰라 12-02 에 바꿈)
    open(os.path.join(R10, 'docs', 'dash.md'), 'w', encoding='utf-8', newline='').write('가 ' + chr(0x2014) + ' 나\n')
    rc, o, e = bash(f'cd "{r10}" && grep -n -e ' + "$'\\xe2\\x80\\x94' -e $'\\xe2\\x80\\x93'" + ' CLAUDE.md docs/rules.md docs/dash.md')
    check('10 규칙 정리', '7 긴 줄표 찾기: 명세 그대로 grep -n -e $\'\\xe2\\x80\\x94\'', rc == 0 and 'docs/dash.md:1' in o and 'CLAUDE.md' not in o, tail(o + e))

    # 8 되돌리기: 정리 커밋을 revert 하면 CLAUDE.md 가 옛 내용(바이트까지)으로
    rc, o, e = bash(f'cd "{r10}" && {G10} revert --no-edit HEAD >/dev/null && echo 되돌림')
    now10 = open(os.path.join(R10, 'CLAUDE.md'), encoding='utf-8', newline='').read()
    check('10 규칙 정리', '8 되돌리기: git revert 로 CLAUDE.md 가 옛 내용 그대로', rc == 0 and now10 == OLD10 and not os.path.exists(os.path.join(R10, 'docs', 'rules.md')), tail(o + e + ' / ' + now10[:80]))

# ── 11. 파이썬 훅 · 도구를 UTF-8 모드 없이(PYTHONUTF8 끔, cp949 흉내) ───────────────────────
# 윈도우 파이프 기본 글자표(cp1252 · cp949)에서는 파이썬이 한글 JSON 을 읽거나 막기 응답을 쓰다 깨져 막기가 사라진다(리서치 131e578 이 찾음).
# 위 1절이 설정 env 의 PYTHONUTF8=1 을 씌워 그 뒤를 재서 이 함정이 가려졌다. 여기서는 끈 판으로 다시 잰다(지휘자 12-02).
def run_raw(argv, inp=None, env=None, timeout=60):
    try:
        p = subprocess.run(argv, input=inp, capture_output=True, env=env, cwd=F, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 'timeout', b'', b''
    except OSError as e:
        return 'oserror', b'', str(e).encode('utf-8')


def u8(b):
    try:
        return b.decode('utf-8'), True
    except UnicodeDecodeError:
        return b.decode('utf-8', 'replace'), False


if not PY:
    check('11 UTF-8 모드 끔', '파이썬 훅 · 도구', None, 'python 없음')
else:
    PYX = shutil.which(PY) or PY
    for d11 in ('hooks', 'tools'):   # 8절이 전역 층을 지웠으므로 키트 판을 다시 놓는다
        os.makedirs(os.path.join(C, d11), exist_ok=True)
        for x in glob.glob(os.path.join(K, 'global', d11, '*')):
            if os.path.isfile(x):
                shutil.copy2(x, os.path.join(C, d11))
    E11 = dict(ENV); E11.pop('PYTHONIOENCODING', None); E11['PYTHONUTF8'] = '0'
    if os.name == 'nt':
        VARS = [('기본 글자표', E11), ('cp949 흉내', dict(E11, PYTHONIOENCODING='cp949'))]
    else:   # 맥 맛보기: 파이프가 UTF-8 이라 cp1252 · cp949 를 흉내만 낸다(-I 로 도는 것은 흉내가 안 먹음)
        VARS = [('cp1252 흉내', dict(E11, PYTHONIOENCODING='cp1252')), ('cp949 흉내', dict(E11, PYTHONIOENCODING='cp949'))]
    rc, o, e = run_raw([PYX, '-c', 'import sys,locale;print(sys.stdout.encoding, sys.stdin.encoding, locale.getpreferredencoding(False), sys.flags.utf8_mode)'], env=VARS[0][1])
    RES.append('참고 | [11 UTF-8 모드 끔] 이 PC 파이프 글자표(stdout stdin 기본 utf8모드) | ' + u8(o)[0].strip())
    print(RES[-1], flush=True)

    # 게시 검사 훅: 한글 폴더의 복사 페이지를 게시하려 하면 막아야 함(입력 JSON 에 한글 경로, 막기 안내는 한글)
    D11 = os.path.join(F, '문안 폴더'); os.makedirs(D11, exist_ok=True)
    PG11 = os.path.join(D11, '보낼 문안.html')
    open(PG11, 'w', encoding='utf-8').write('<p>안녕하세요</p><script>navigator.clipboard.write([new ClipboardItem({})])</script>')
    IN11 = json.dumps({'session_id': 'win-check', 'cwd': FH, 'hook_event_name': 'PreToolUse', 'tool_name': 'Artifact',
                       'tool_input': {'file_path': PG11.replace('\\', '/')}}, ensure_ascii=False).encode('utf-8')
    H11 = json.load(open(os.path.join(K, 'global', 'settings.fragment.json'), encoding='utf-8')).get('hooks') or {}   # 위 절들이 st 이름을 다시 씀
    MCC = next((h.get('command', '') for arr in H11.values() for m in arr for h in m.get('hooks', [])
                if 'msg-copy-check.py' in h.get('command', '')), '')
    for vn, ev in VARS:
        if MCC:
            rc, o, e = run_raw([BASH, '-c', MCC], inp=IN11, env=ev)
            t, ok = u8(e)
            check('11 UTF-8 모드 끔', f'msg-copy-check.py 설정 줄 그대로({vn}): 한글 경로 페이지를 막고 안내가 UTF-8', rc == 2 and ok and '게시를 멈췄습니다' in t and '보낼 문안.html' in t,
                  '끝 ' + str(rc) + ' · UTF-8 ' + str(ok) + ' / ' + tail(t, 120))
        else:
            check('11 UTF-8 모드 끔', 'msg-copy-check.py 설정 줄', False, '설정에서 못 찾음')
    # 대조: 같은 훅에서 머리의 UTF-8 고정 줄만 뺀 사본은 이 글자표에서 막기가 사라져야 한다.
    # 사라지지 않으면(러너 기본 글자표가 UTF-8 로 바뀌는 등) 위 통과는 함정을 재지 못한 헛통과이므로 실패로 센다.
    src11 = open(os.path.join(C, 'hooks', 'msg-copy-check.py'), encoding='utf-8').read()
    a11 = src11.find('import sys as _io_sys'); b11 = src11.find('        pass\n', a11)
    if a11 >= 0 and b11 > a11:
        NOH = os.path.join(F, 'msg-copy-check-noutf8.py')
        open(NOH, 'w', encoding='utf-8').write(src11[:a11] + src11[b11 + len('        pass\n'):])
        for vn, ev in VARS:
            rc, o, e = run_raw([PYX, NOH], inp=IN11, env=ev)
            t, ok = u8(e)
            held = rc == 2 and ok and '게시를 멈췄습니다' in t and '보낼 문안.html' in t
            check('11 UTF-8 모드 끔', f'대조({vn}): 고정 줄을 뺀 사본은 막기가 사라짐(함정이 재현돼야 위 통과가 뜻이 있음)', not held,
                  '끝 ' + str(rc) + ' · UTF-8 ' + str(ok) + ' / ' + tail(t, 100))
    else:
        check('11 UTF-8 모드 끔', '대조: 고정 줄을 뺀 사본', False, 'msg-copy-check.py 에서 고정 줄을 못 찾음')

    # 도구: 한글을 찍는 자리를 한 번씩. -I 로 도는 것은 PYTHONUTF8 · PYTHONIOENCODING 을 무시하므로 이 PC 기본 글자표로 한 번만 잰다
    MD11 = os.path.join(D11, '문안.md')
    open(MD11, 'w', encoding='utf-8').write('# 받는 곳: 시험 채널\n\n안녕하세요. 시험 문안입니다.\n')

    def tool11(name, argv, env, want, inp=None, show=True):
        rc, o, e = run_raw(argv, inp=inp, env=env)
        to, oko = u8(o); te, oke = u8(e)
        good = oko and oke and 'Traceback' not in te and 'Error' not in te and rc not in ('timeout', 'oserror') and all(w in to for w in want)
        check('11 UTF-8 모드 끔', name, good, '끝 ' + str(rc) + ' · UTF-8 ' + str(oko and oke) + ' / ' + (tail(to + te, 120) if show or not good else '찾던 글 있음'))

    for vn, ev in VARS:
        tool11(f'msg-copy.py --check(한글 문안, {vn})', [PYX, os.path.join(C, 'tools', 'msg-copy.py'), MD11, '--check'], ev, ('고칠 것 있음', '받는 곳'))
    # 문안 빈칸 검사(FILL): 사람이 고쳐 넣을 자리가 남은 한글 문안은 막고, 「」 안 예시는 둔다
    MDF = os.path.join(D11, '빈칸 문안.md')
    open(MDF, 'w', encoding='utf-8').write('## 시험 채널\n\n○○님 안녕하세요.\n마감은 (확인 필요) 입니다. 확인 부탁드립니다.\n자료는 <이메일> 로 보내 주세요.\n')
    MDQ = os.path.join(D11, '예시 문안.md')
    # 둘 것: 「」 안 예시, 주소 속 {고객번호}, 부탁하는 「채워 주세요」, 제목 꺾쇠, 줄 맨 앞 [일시] 머리표(옛 판 정규식은 뒤 둘을 잘못 막았음)
    open(MDQ, 'w', encoding='utf-8').write('## 시험 채널\n\n화면 이름은 「○○ 설정」처럼 짓습니다. 주소는 https://x.example/{고객번호} 입니다. '
                                           '시트를 금요일까지 채워 주세요. <마이페이지> 메뉴에서 볼 수 있습니다.\n[일시] 12월 3일 오후 2시\n')
    for vn, ev in VARS:
        rc, o, e = run_raw([PYX, os.path.join(C, 'tools', 'msg-copy.py'), MDF, '--check'], env=ev)
        t, ok = u8(o + e)
        check('11 UTF-8 모드 끔', f'msg-copy.py 빈칸 검사({vn}): ○○ · (확인 필요) · <이메일> 세 줄을 막음', ok and t.count('고쳐 넣을 자리') == 3 and 'Traceback' not in t,
              '끝 ' + str(rc) + ' · 걸림 ' + str(t.count('고쳐 넣을 자리')) + ' / ' + tail(t, 120))
        rc, o, e = run_raw([PYX, os.path.join(C, 'tools', 'msg-copy.py'), MDQ, '--check'], env=ev)
        t, ok = u8(o + e)
        check('11 UTF-8 모드 끔', f'msg-copy.py 빈칸 검사({vn}): 「」 안 예시 · 주소 속 {{고객번호}} · 부탁 「채워 주세요」 · 제목 꺾쇠 · [일시] 머리표는 둠', ok and '고쳐 넣을 자리' not in t and 'Traceback' not in t,
              '끝 ' + str(rc) + ' / ' + tail(t, 120))
    # 슬랙 문안 첫 줄 호칭(멘션을 걸어 보내니 겹침): 슬랙 받는 곳 넷(쉼표 · 느낌표 · 「님 안녕하세요」 · 인사만 있는 첫 줄 다음 줄)은 막고,
    # 메일 · 카카오톡 받는 곳과 본문 속 이름 · 「고객님께」는 둔다
    MDH = os.path.join(D11, '호칭 문안.md')
    open(MDH, 'w', encoding='utf-8').write('## 시험 채널\n\n홍길동 님, 자료 확인 부탁드립니다.\n\n## 다른 채널\n\n김철수 매니저님! 자료 확인 부탁드립니다.\n\n'
                                           '## 셋째 채널\n\n홍길동님 안녕하세요.\n\n자료 확인 부탁드립니다.\n\n## 넷째 채널\n\n안녕하세요!\n\n김영희 님, 자료 확인 부탁드립니다.\n\n'
                                           '## 거래처 메일\n\n홍길동 님,\n\n자료 확인 부탁드립니다.\n\n## 카카오톡\n\n홍길동 고객님, 안내드립니다.\n\n'
                                           '## 다섯째 채널\n\n자료는 김영희 님께 받았습니다. 고객님께 보낼 안내도 확인 부탁드립니다.\n')
    for vn, ev in VARS:
        rc, o, e = run_raw([PYX, os.path.join(C, 'tools', 'msg-copy.py'), MDH, '--check'], env=ev)
        t, ok = u8(o + e)
        hit = [n for n in ('시험 채널', '다른 채널', '셋째 채널', '넷째 채널', '거래처 메일', '카카오톡', '다섯째 채널') if f'[{n}] 첫 줄이 호칭' in t]
        check('11 UTF-8 모드 끔', f'msg-copy.py 호칭 검사({vn}): 슬랙 받는 곳 넷의 첫머리 호칭만 막고 메일 · 카카오톡 · 본문 속 이름은 둠',
              ok and hit == ['시험 채널', '다른 채널', '셋째 채널', '넷째 채널'] and t.count('첫 줄이 호칭') == 4 and 'Traceback' not in t,
              '끝 ' + str(rc) + ' · 걸림 ' + ', '.join(hit) + ' / ' + tail(t, 160))
    # 문안 낱말 검사(adm 낱말표): 지은 말 · AI 말투 이름(꼴 · 늘 · 판 · 정한 타깃)은 막고, 「열어」 · 「늘어」 · 수 낱말 뒤 「가지」 · 「」 인용은 둠.
    # msg-copy 는 홈(윈도우 USERPROFILE)의 .claude/skills/adm/scripts/check.py 를 읽으므로 가짜 홈에 키트 adm 을 놓고, adm 이 없는 홈이면 건너뛰는지도 본다
    ADM_SRC11 = os.path.join(K, 'skills', 'skills', 'adm')
    if os.path.isdir(ADM_SRC11):
        shutil.copytree(ADM_SRC11, os.path.join(C, 'skills', 'adm'), ignore=shutil.ignore_patterns('__pycache__', 'local'), dirs_exist_ok=True)
        MDW = os.path.join(D11, '낱말 문안.md')
        open(MDW, 'w', encoding='utf-8').write('## 시험 채널\n\n보고서 꼴로 정리했습니다.\n\n늘 켜 두는 설정입니다.\n\n이번 판에서 바뀐 점입니다.\n\n- 정한 타깃: 세 곳\n\n'
                                               '문을 열어 두었습니다. 사용자가 늘어났습니다. 열한 가지 경우를 봤습니다. 「꼴」 대신 「형식」으로 썼습니다. 가입자가 늘고 있습니다. 한두 가지만 부탁드립니다. 회의에 가지 못했습니다. 판(버전) → 버전.\n')
        NOADM = os.path.join(F, '스킬 없는 홈'); os.makedirs(NOADM, exist_ok=True)
        for vn, ev in VARS:
            rc, o, e = run_raw([PYX, os.path.join(C, 'tools', 'msg-copy.py'), MDW, '--check'], env=ev)
            t, ok = u8(o + e)
            got = [w for w in ('「꼴로」', '「늘」', '「판에서」', '「정한 타깃」') if w in t]
            check('11 UTF-8 모드 끔', f'msg-copy.py 낱말 검사({vn}): 꼴 · 늘 · 판 · 정한 타깃 네 줄을 막고 열어 · 늘어 · 늘고 · 열한 가지 · 한두 가지 · 가지 못했습니다 · 「」 인용 · 바꾸기 소개는 막지 않음',
                  ok and got == ['「꼴로」', '「늘」', '「판에서」', '「정한 타깃」'] and t.count('지은 말 · AI 말투 이름 「') == 4 and rc == 1 and 'Traceback' not in t,
                  '끝 ' + str(rc) + ' · 걸림 ' + ', '.join(got) + ' / ' + tail(t, 160))
            rc, o, e = run_raw([PYX, os.path.join(C, 'tools', 'msg-copy.py'), MDW, '--check'], env=dict(ev, HOME=NOADM.replace('\\', '/'), USERPROFILE=NOADM))
            t, ok = u8(o + e)
            check('11 UTF-8 모드 끔', f'msg-copy.py 낱말 검사({vn}): adm 스킬이 없는 홈이면 건너뜀(통과)', ok and rc == 0 and '업계에서' not in t and 'Traceback' not in t,
                  '끝 ' + str(rc) + ' / ' + tail(t, 120))
    else:
        check('11 UTF-8 모드 끔', 'msg-copy.py 낱말 검사: 키트 adm 스킬', False, '없음: ' + ADM_SRC11)
    # 스킬 adm 훅: 한글 Edit 글(입력 JSON)을 이 PC 글자표에서도 읽어 고친 줄의 설명 문단을 돌려보내는지. 표준 입력을 글자로 읽으면
    # cp949 에서 한글이 깨져 고친 줄을 못 찾고 조용히 통과한다(그래서 대조로 옛 읽기 사본은 통과해야 위 통과가 뜻이 있음)
    ADM = os.path.join(K, 'skills', 'skills', 'adm', 'scripts', 'check.py')
    if os.path.isfile(ADM):
        AR = os.path.join(F, '관리자 앱'); os.makedirs(os.path.join(AR, '.git'), exist_ok=True); os.makedirs(os.path.join(AR, 'app', 'admin'), exist_ok=True)
        AP = os.path.join(AR, 'app', 'admin', 'page.tsx')
        LG = '이 화면은 정책을 고르는 곳입니다. 정책마다 금액 계산 방식이 달라서 고르기 전에 꼭 확인해야 합니다.'
        open(AP, 'w', encoding='utf-8').write('export default function P() {\n  return (\n    <main>\n      <h1>정책</h1>\n      <p>' + LG + '</p>\n    </main>\n  )\n}\n')
        INA = json.dumps({'hook_event_name': 'PostToolUse', 'tool_name': 'Edit',
                          'tool_input': {'file_path': AP, 'old_string': '<p>x</p>', 'new_string': '<p>' + LG + '</p>'}}, ensure_ascii=False).encode('utf-8')   # 윈도우는 역슬래시 경로 그대로
        OLDA = os.path.join(F, 'adm-old', 'check.py'); os.makedirs(os.path.dirname(OLDA), exist_ok=True)
        srcA = open(ADM, encoding='utf-8').read()
        open(OLDA, 'w', encoding='utf-8').write(srcA.replace("sys.stdin.buffer.read().decode('utf-8', 'replace')", 'sys.stdin.read()'))
        shutil.copy2(os.path.join(os.path.dirname(ADM), 'rules.json'), os.path.join(os.path.dirname(OLDA), 'rules.json'))
        for vn, ev in VARS:
            rc, o, e = run_raw([PYX, ADM, '--hook'], inp=INA, env=dict(ev, ADM_SCOPE=''))
            t, ok = u8(o + e)
            check('11 UTF-8 모드 끔', f'adm check.py --hook(한글 Edit 글, {vn}): 고친 줄의 설명 문단을 돌려보냄', ok and '"block"' in t and 'R3' in t and 'Traceback' not in t,
                  '끝 ' + str(rc) + ' / ' + tail(t, 120))
            rc, o, e = run_raw([PYX, OLDA, '--hook'], inp=INA, env=dict(ev, ADM_SCOPE=''))
            t, ok = u8(o + e)
            RES.append(f'참고 | [11 UTF-8 모드 끔] 대조({vn}): 표준 입력을 글자로 읽는 옛 사본은 ' + ('막음(이 글자표는 함정이 없음)' if '"block"' in t else '조용히 통과(함정 재현됨)'))
            print(RES[-1], flush=True)
    else:
        check('11 UTF-8 모드 끔', 'adm check.py --hook', None, '키트에 없음')
    I11 = '-I, 이 PC 기본 글자표'
    tool11(f'token-budget.py --status({I11})', [PYX, '-I', os.path.join(C, 'hooks', 'token-budget.py'), '--status'], E11, ('속도',))
    tool11(f'sc-hook-check.py({I11})', [PYX, '-I', os.path.join(C, 'tools', 'sc-hook-check.py')], E11, ('키 지킴',))
    # claude-home: 홈이 한글 폴더면 경로를 그대로 찍는다(cp1252 에서는 고정 줄이 없으면 멈춤). 실제 Orca 를 부르지 않게 윈도우는
    # LOCALAPPDATA 를 빈 자리로, 캐시는 임시 파일로. 맥은 Orca 자리가 고정이라 실제 계정 목록을 부를 수 있어 돌리지 않는다
    if os.name == 'nt':
        KH = os.path.join(F, '한글 홈'); os.makedirs(KH, exist_ok=True)
        EH = dict(E11, HOME=KH, USERPROFILE=KH, LOCALAPPDATA=os.path.join(F, '없는 자리'), CLAUDE_HOME_CACHE=os.path.join(F, 'claude-home-11.json'))
        tool11(f'claude-home --json(한글 홈 폴더, {I11})', [PYX, '-I', os.path.join(C, 'tools', 'claude-home'), '--json'], EH, ('한글 홈', '"source": "fallback"'), show=False)
    else:
        check('11 UTF-8 모드 끔', 'claude-home --json(한글 홈 폴더)', None, '맥은 Orca 자리가 고정이라 실제 계정 목록을 부를 수 있어 윈도우에서만 돎')

    # 끝내기 훅: 한글 이름 대화 기록에 켜진 감시 줄을 두고, 돌린 뒤 같은 제목으로 「꺼짐」 줄이 붙었는지 본다.
    # 입력 JSON 의 한글 경로를 못 읽으면 파일을 못 찾아 아무 일도 안 하므로(훅은 늘 조용히 성공) 결과 파일로 판정한다
    TD11 = os.path.join(F, '대화 기록'); os.makedirs(TD11, exist_ok=True)
    TP11 = os.path.join(TD11, '한글 세션.jsonl')
    on11 = {'type': 'artifact-comment-monitor', 'v': 1, 'sessionId': 'win-check-11',
            'artifacts': {'https://claude.ai/artifact/test11': {'state': 'armed', 'writtenAtMs': 1000, 'title': '시험 문서'}}}
    open(TP11, 'w', encoding='utf-8').write('{"type":"user","message":"안녕"}\n' + json.dumps(on11, ensure_ascii=False, separators=(',', ':')) + '\n')
    INS = json.dumps({'session_id': 'win-check-11', 'transcript_path': TP11, 'hook_event_name': 'SessionEnd', 'reason': 'other'}, ensure_ascii=False).encode('utf-8')
    for gname, gargs, ginp in (('명령줄 무늬', ['grep', '-F', '"type":"artifact-comment-monitor"', TP11], None),
                               ('표준 입력 무늬', ['grep', '-F', '-f', '-', TP11], b'"type":"artifact-comment-monitor"')):
        grc, go, ge = run_raw(gargs, inp=ginp, env=E11)   # 참고: 이 PC grep 이 따옴표 든 무늬를 어떻게 받는지
        RES.append(f'참고 | [11 UTF-8 모드 끔] grep {gname} | 끝 {grc} · 찾은 줄 {len(go.splitlines())} / ' + tail(u8(ge)[0], 80))
        print(RES[-1], flush=True)
    rc, o, e = run_raw([PYX, '-I', os.path.join(C, 'hooks', 'artifact-watch-stop.py'), '--hook'], inp=INS, env=E11)
    last = ''
    try:
        last = open(TP11, encoding='utf-8').read().splitlines()[-1]
    except Exception as ex:
        last = '읽기 실패 ' + str(ex)
    try:
        lo = json.loads(last)
        art = (lo.get('artifacts') or {}).get('https://claude.ai/artifact/test11') or {}
        ok11 = lo.get('sessionId') == 'win-check-11' and art.get('state') == 'stopped' and art.get('title') == '시험 문서'
    except Exception:
        ok11 = False; art = {}
    check('11 UTF-8 모드 끔', f'artifact-watch-stop.py --hook(끝내기 훅, 한글 경로 입력, {I11}): 「꺼짐」 줄이 한글 제목 그대로 붙음', ok11,
          '끝 ' + str(rc) + ' / 마지막 줄 상태 ' + str(art.get('state')) + ' · 제목 ' + str(art.get('title')) + ' · 줄 수 ' + str(len(open(TP11, encoding='utf-8', errors='replace').read().splitlines())) + ' / ' + tail(u8(e)[0], 120))

# ── 12. 스킬 명세 「윈도우에서」의 정션 명령 두 줄을 그대로(Git Bash) ─────────────────────────────
# parts/skills.md: ln -s 자리를 mklink /J 로 바꾸는 줄과 걸린 것 확인(dir /AL) 줄. MSYS 경로 바꾸기에 걸리지 않는지 본다
if os.name != 'nt' or not BASH:
    check('12 스킬 정션', '명세 명령 두 줄', None, '윈도우 Git Bash 에서만')
else:
    J12 = os.path.join(F, '정션 시험'); os.makedirs(os.path.join(J12, '팩', 'skills', '한글스킬'), exist_ok=True)
    open(os.path.join(J12, '팩', 'skills', '한글스킬', 'SKILL.md'), 'w', encoding='utf-8').write('# 시험\n')
    os.makedirs(os.path.join(J12, '스킬'), exist_ok=True)
    sh12 = os.path.join(F, 'junction12.sh')
    open(sh12, 'w', encoding='utf-8', newline='\n').write(
        'set -u\n'
        'A="$1/팩/skills/한글스킬"; B="$1/스킬/한글스킬"\n'
        'MSYS_NO_PATHCONV=1 cmd /c mklink /J "$(cygpath -w "$B")" "$(cygpath -w "$A")" >/dev/null; echo "mklink=$?"\n'
        'MSYS_NO_PATHCONV=1 cmd /c dir /AL "$(cygpath -w "$1/스킬")"\n'
        '[ -f "$B/SKILL.md" ] && echo "따라감=예" || echo "따라감=아니오"\n')
    rc, o, e = run_raw([BASH, sh12, J12.replace('\\', '/')], env=ENV)
    t = o.decode('utf-8', 'replace') + e.decode('utf-8', 'replace')
    junc = [l for l in t.splitlines() if '<JUNCTION>' in l]
    check('12 스킬 정션', 'mklink /J 줄 그대로: 정션이 걸리고 안의 파일이 보임', 'mklink=0' in t and '따라감=예' in t, tail(t, 160))
    check('12 스킬 정션', 'dir /AL 확인 줄 그대로: <JUNCTION> 줄이 하나', len(junc) == 1, (junc[0].strip() if junc else tail(t, 160)))
    rc2, o2, e2 = run_raw(['cmd', '/c', 'rmdir', os.path.join(J12, '스킬', '한글스킬')], env=ENV)
    check('12 스킬 정션', 'rmdir 로 풀면 팩 쪽 파일은 남음', os.path.isfile(os.path.join(J12, '팩', 'skills', '한글스킬', 'SKILL.md')) and not os.path.exists(os.path.join(J12, '스킬', '한글스킬')),
          '끝 ' + str(rc2))

# ── 13. pj 틀 worktree-setup.sh 끝의 compact-window 부르기(가짜 허브 · 가짜 홈, Git Bash) ─────────────
# 새 워크트리 첫 세션부터 요약 문턱이 먹게 준비 스크립트가 훅을 한 번 부른다. 시험 몸통은 이 파일 옆 cw-setup-test.sh(맥과 같은 것)
CW13 = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cw-setup-test.sh')
TPL13 = os.path.join(K, 'skills', 'skills', 'pj', 'templates', 'hub', 'scripts', 'worktree-setup.sh')
HOOK13 = os.path.join(K, 'global', 'hooks', 'compact-window.mjs')
if not (os.path.isfile(CW13) and os.path.isfile(TPL13) and os.path.isfile(HOOK13)):
    check('13 요약 문턱', '준비 스크립트가 훅을 부름', None, '시험 · 틀 · 훅 파일 중 없는 것이 있음')
else:
    rc, o, e = run([BASH, CW13.replace('\\', '/'), TPL13.replace('\\', '/'), HOOK13.replace('\\', '/'),
                    os.path.join(F, 'cw13').replace('\\', '/')], timeout=300)
    for l in o.splitlines():
        if l.startswith('통과 | ') or l.startswith('실패 | '):
            check('13 요약 문턱', l.split(' | ', 1)[1], l.startswith('통과'))
    check('13 요약 문턱', '시험 전체', rc == 0 and '실패 0' in o, tail(o + e, 160))

# ── 14. 당번 감시 「에이전트」 규칙: 설치된 에이전트의 열린 문제 파일(가짜 %USERPROFILE%\Agents\*\state\watch.json) ─────────
# 기본 자리를 expanduser · glob 로 윈도우 경로에서 찾는지, 깬 시각(WOKE), BOM 붙은 파일, 열림 · 풀림 열쇠. 시험 몸통은 이 파일 옆 duty-agent.py(맥과 같은 것)
DA14 = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'duty-agent.py')
DW14 = os.path.join(K, 'conductor', '.claude', 'conductor', 'duty-watch.py')
if not (os.path.isfile(DA14) and os.path.isfile(DW14)):
    check('14 당번 에이전트', '열린 문제 파일 보기', None, '시험 · 당번 감시 파일 중 없는 것이 있음')
else:
    rc, o, e = run([sys.executable, '-B', '-I', DA14, os.path.join(F, 'agent14'), DW14], timeout=300)
    for l in o.splitlines():
        if l.startswith('통과 | ') or l.startswith('실패 | '):
            check('14 당번 에이전트', l.split(' | ', 1)[1], l.startswith('통과'))
    check('14 당번 에이전트', '시험 전체', rc == 0 and '실패 0' in o, tail(o + e, 200))

# ── 15. 당번 창 판정 · 허용 창 거절(--deny, Esc 하나): 맥과 같은 시험 duty-trust.py 를 윈도우 파이썬으로 ─────────
# 가짜 화면으로만 돌림(orca 에 닿지 않음). 「기록 파일 600」은 POSIX 권한이라 윈도우에서는 못 봄으로 둔다
DT15 = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'duty-trust.py')
if not (os.path.isfile(DT15) and os.path.isfile(DW14)):
    check('15 당번 창 판정', '가짜 화면 시험', None, '시험 · 당번 감시 파일 중 없는 것이 있음')
else:
    rc, o, e = run([sys.executable, '-B', '-I', DT15, DW14], timeout=300)
    bad = []
    for l in o.splitlines():
        if not (l.startswith('통과 ') or l.startswith('실패 ')):
            continue
        name = l.split(' ', 1)[1].split(' | ')[0][:90]
        if '기록 파일 600' in l:
            check('15 당번 창 판정', name, None, '윈도우는 POSIX 권한 없음')
            continue
        check('15 당번 창 판정', name, l.startswith('통과'))
        if l.startswith('실패'):
            bad.append(name)
    summ15 = [l for l in o.splitlines() if l.startswith('trust_yes ')]
    check('15 당번 창 판정', '시험 전체(600 줄 빼고)', bool(summ15) and not bad, tail(o + e, 200) if bad or not summ15 else summ15[0])

# ── 결과 ───────────────────────────────────────────────────────────────
c = {k: sum(1 for r in RES if r.startswith(k + ' |')) for k in ('통과', '실패', '못 봄')}
summ = f"끝: 통과 {c['통과']}, 실패 {c['실패']}, 못 봄 {c['못 봄']}"
print(summ)
open(os.path.join(OUT, 'result.txt'), 'w', encoding='utf-8').write('\n'.join(RES + [summ]) + '\n')
shutil.rmtree(F, ignore_errors=True)
sys.exit(0)   # 측정이라 늘 0. 실패 줄이 윈도우 할 일 목록
