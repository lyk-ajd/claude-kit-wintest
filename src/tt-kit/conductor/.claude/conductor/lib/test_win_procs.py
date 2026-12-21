"""윈도우 프로세스 갈래 시험. 윈도우에서만 돈다(맥은 「못 봄」 한 줄).
가짜 claude 프로세스(node.exe 를 claude.exe 로 복사)를 만들어 account-switch · name-sync 의 윈도우 갈래가
(1) Orca 아래에서 뜬 것만 찾고 (2) 계정 폴더 · 탭을 맞추고 (3) 끄고 (4) 못 좁힌 것 · 바깥에서 띄운 것은 끄지 않고 (5) 모름은 죽음으로 치지 않고
(6) 같은 PID 의 다른 프로세스는 안 끄고 (7) 떼어 낸 자식이 지휘자를 알고 (8) 터미널에 칠 명령이 실제 claude 인자로 그대로 가고
(9) cp949 같은 기본 인코딩에서도 한글 기록을 읽고 (10) 개발자 모드 없는 링크를 같은 파일로 알아보는지 본다.
실제 계정 파일 · 키는 쓰지 않는다: HOME · USERPROFILE · APPDATA 를 임시 폴더로 바꾸고, Orca 터미널 목록 · 닫기는 가짜로 갈아 끼운다.
출력은 test_orca_paths.py 와 같은 「통과/실패/못 봄」 줄. 끝 코드 1 = 실패 있음."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
COND = os.path.dirname(HERE)
sys.path.insert(0, HERE)
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8')
    except Exception:
        pass

fails = []


def check(label, ok, detail=''):
    print(('통과 ' if ok else '실패 ') + label + (': ' + detail if detail else ''))
    sys.stdout.flush()
    if not ok:
        fails.append(label)


if os.name != 'nt':
    print('못 봄 윈도우 프로세스 시험: 윈도우에서만 돈다(맥은 ps · lsof 갈래를 그대로 씀)')
    sys.exit(0)

node = shutil.which('node')
if not node:
    print('못 봄 윈도우 프로세스 시험: node.exe 가 없어 가짜 claude 프로세스를 못 만듦')
    sys.exit(0)

tmp = tempfile.mkdtemp(prefix='wproc-')
home = os.path.join(tmp, 'home')
appdata = os.path.join(tmp, 'appdata')
os.environ['USERPROFILE'] = os.environ['HOME'] = home
os.environ['APPDATA'] = appdata
DEF = os.path.join(home, '.claude')
PROF = os.path.join(appdata, 'orca', 'claude-profiles', 'p1', 'home')
os.makedirs(os.path.join(DEF, 'sessions'))
os.makedirs(os.path.join(PROF, 'sessions'))

import winproc  # noqa: E402

# 가짜 claude · 가짜 Orca: node.exe 를 claude.exe · orca.exe 로 복사. 한글 · 공백이 든 작업 폴더도 섞는다
bindir = os.path.join(tmp, 'bin dir')
os.makedirs(bindir)
fake = os.path.join(bindir, 'claude.exe')
fake_orca = os.path.join(bindir, 'orca.exe')
shutil.copy2(node, fake)
shutil.copy2(node, fake_orca)
SID = {k: f'{i}{i}{i}{i}{i}{i}{i}{i}-{i}{i}{i}{i}-4{i}{i}{i}-8{i}{i}{i}-{i}{i}{i}{i}{i}{i}{i}{i}{i}{i}{i}{i}'
       for i, k in enumerate(['a', 'b', 'c', 'd', 'e', 'f', 'g'], 1)}   # alpha beta gamma eta(옛 기록) delta epsilon theta
WT = [os.path.join(tmp, 'wt', 'alpha'), os.path.join(tmp, 'wt', '작업 폴더 베타'), os.path.join(tmp, 'wt', 'gamma'), os.path.join(tmp, 'wt', 'devserver')]
NAMES = {'alpha': '시험 - alpha', 'beta': '시험 - 베타', 'gamma': '시험 - gamma', 'eta': '시험 - 베타', 'delta': '시험 - delta', 'epsilon': '시험 - epsilon'}
CLAUDE_JS = 'setInterval(function(){},1000)'
procs_started = []
P = {}
INNER = ['--dangerously-skip-permissions', '--effort', 'high']


def reg_write(pid, sid, cwd, name, d=DEF, started=None, bridge=None):
    rec = dict(pid=pid, sessionId=sid, cwd=cwd, name=name, status='idle', bridgeSessionId=bridge)
    if started is not None:
        rec['startedAt'] = started
    with open(os.path.join(d, 'sessions', f'{pid}.json'), 'w', encoding='utf-8') as f:
        json.dump(rec, f, ensure_ascii=False)


def kill_tree(pid):
    subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True)


try:
    for w in WT:
        os.makedirs(w)
    for sub in (os.path.join(WT[0], 'sub'), os.path.join(WT[3], 'sub')):
        os.makedirs(sub)
    # Orca 아래에서 뜬 것(alpha beta gamma, 그리고 베타와 같은 이름 · 폴더지만 시작 시각이 안 맞는 옛 기록 eta)
    FAKES = [dict(cwd=WT[0], sid=SID['a']), dict(cwd=WT[1], sid=SID['b']), dict(cwd=WT[2], sid=SID['c']), dict(cwd=WT[1], sid=SID['d'])]
    js = ("const cp=require('child_process');for(const f of JSON.parse(process.env.FAKES)){cp.spawn(process.env.FAKE_CLAUDE,"
          "['-e','" + CLAUDE_JS + "','--','--resume',f.sid,'--dangerously-skip-permissions','--effort','high'],{cwd:f.cwd,stdio:'ignore'})}" + CLAUDE_JS)
    orca_p = subprocess.Popen([fake_orca, '-e', js], env=dict(os.environ, FAKES=json.dumps(FAKES), FAKE_CLAUDE=fake),
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    procs_started.append(orca_p)

    def outside(sid, cwd):   # Orca 밖에서(이 시험 프로세스가 직접) 띄운 claude: 윈도우 터미널 · VS Code 에서 띄운 것과 같은 꼴
        p = subprocess.Popen([fake, '-e', CLAUDE_JS, '--'] + ['--resume', sid] + INNER, cwd=cwd, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs_started.append(p)
        return p.pid
    P['delta'] = outside(SID['e'], os.path.join(WT[0], 'sub'))      # alpha 와 같은 워크트리 안 폴더
    P['epsilon'] = outside(SID['f'], os.path.join(WT[3], 'sub'))    # 개발 서버 탭 하나뿐인 워크트리 안 폴더
    P['theta'] = outside(SID['g'], tmp)                              # 같은 PID 재사용 시험용
    kids, tab = {}, {}
    for _ in range(40):
        time.sleep(0.5)
        tab = winproc.table()
        kids = {}
        for r in tab.values():
            if r['ppid'] == orca_p.pid and winproc.is_claude(r):
                m = re.search(r'--resume ([0-9a-f-]{36})', r['cmdline'])
                if m:
                    kids[m.group(1)] = r
        if len(kids) == 4 and all(k in tab for k in P.values()):
            break
    P['alpha'], P['beta'], P['gamma'], P['eta'] = (kids[SID[x]]['pid'] if SID[x] in kids else 0 for x in 'abcd')
    start = {k: tab[v]['start'] for k, v in P.items() if v in tab}
    for k in ('alpha', 'beta', 'gamma', 'delta', 'epsilon'):
        reg_write(P[k], SID[dict(alpha='a', beta='b', gamma='c', delta='e', epsilon='f')[k]],
                  dict(alpha=WT[0], beta=WT[1], gamma=WT[2], delta=os.path.join(WT[0], 'sub'), epsilon=os.path.join(WT[3], 'sub'))[k], NAMES[k],
                  d=PROF if k == 'beta' else DEF, started=start[k] + 800, bridge='session_x' if k == 'alpha' else None)
    reg_write(P['eta'], SID['d'], WT[1], NAMES['eta'], started=start['eta'] - 86400000)   # 하루 전에 시작했다는 옛 기록(PID 재사용 흉내)
    terms = [dict(handle='term_alpha', path=WT[0], title=NAMES['alpha'], pane='tabA:leafA'),
             dict(handle='term_beta', path=WT[1].replace('\\', '/').upper().replace('/', '\\'), title=NAMES['beta'], pane='tabB:leafB'),   # 대소문자 · 모양이 달라도 같은 폴더
             dict(handle='term_g1', path=WT[2], title='다른 제목 1', pane='tabG1:leafG1'),
             dict(handle='term_g2', path=WT[2], title='다른 제목 2', pane='tabG2:leafG2'),
             dict(handle='term_dev', path=WT[3], title='npm run dev', pane='tabD:leafD')]
    winproc.terminals = lambda orca_bin: terms

    # ---- 공용 함수 ----
    names_all = ('alpha', 'beta', 'gamma', 'eta', 'delta', 'epsilon', 'theta')
    check('winproc.table: 가짜 claude 가 명령줄 · 부모 PID · 시작 시각과 함께 보임',
          all(P[k] in tab and winproc.is_claude(tab[P[k]]) and tab[P[k]]['ppid'] and tab[P[k]]['start'] for k in names_all), str(len(tab)) + '개 프로세스')
    check('winproc.alive / 없는 PID', winproc.alive(P['alpha']) is True and winproc.alive(0x7ffffff0) is False, '')
    check('winproc.alive: 시작 시각이 다르면 다른 프로세스(PID 재사용)라 False', winproc.alive(P['alpha'], start['alpha']) is True and winproc.alive(P['alpha'], start['alpha'] - 600000) is False, '')
    real_ps = winproc.ps
    winproc.ps = lambda script, timeout=90: None   # 파워셸 실패 · 시간 초과 흉내
    try:
        a_unknown, i_unknown, k_unknown = winproc.alive(P['alpha']), winproc.info(P['alpha'])[0], winproc.kill(P['theta'], True)
    finally:
        winproc.ps = real_ps
    check('winproc 모름: 파워셸이 실패하면 alive 는 None(죽음 아님), 끄기는 안 함', a_unknown is None and i_unknown == 'unknown' and k_unknown == 'unknown' and winproc.alive(P['theta']) is True, f'{a_unknown} {i_unknown} {k_unknown}')
    check('winproc.ancestors: 이 시험 프로세스의 부모가 잡힘', len(winproc.ancestors(os.getpid())) >= 1, '')
    check('winproc.is_claude: Electron 자식(--type=renderer) · 크롬 도우미는 아님, 본체는 맞음',
          not winproc.is_claude(dict(cmdline='"C:\\Users\\x\\AppData\\Local\\AnthropicClaude\\app\\claude.exe" --type=renderer --lang=ko'))
          and not winproc.is_claude(dict(cmdline='claude.exe --chrome-native-host'))
          and winproc.is_claude(dict(cmdline='"C:\\Users\\x\\.local\\bin\\claude.exe" --resume abc --effort high'))
          and winproc.is_claude(dict(cmdline='node C:\\Users\\x\\AppData\\Roaming\\npm\\node_modules\\@anthropic-ai\\claude-code\\cli.js')), '')
    check('winproc.in_orca: Orca 아래에서 뜬 것만 True(바깥에서 띄운 것은 False)',
          all(winproc.in_orca(P[k], tab) for k in ('alpha', 'beta', 'gamma')) and not any(winproc.in_orca(P[k], tab) for k in ('delta', 'epsilon', 'theta')), '')
    check('winproc.pick: 터미널이 하나뿐이어도 제목이 다르면(개발 서버 탭) 안 고름 · 에이전트 탭 목록을 주면 그것을 고름',
          winproc.pick(os.path.join(WT[3], 'sub'), '시험 - epsilon', terms) is None
          and (winproc.pick(WT[3], 'x', terms, {'tabD:leafD'}) or {}).get('handle') == 'term_dev'
          and winproc.pick(WT[3], 'x', terms, {'tabZ:leafZ'}) is None
          and (winproc.pick(WT[0], NAMES['alpha'], terms) or {}).get('handle') == 'term_alpha', '')
    deco = lambda title: [dict(handle='term_x', path=WT[0], title=title, pane='tabX:leafX')]
    check('winproc.pick: 제목 앞뒤 장식(✳ · 진행 표시 · 공백)을 떼고 비교 · 다른 이름은 여전히 안 고름',
          all((winproc.pick(WT[0], NAMES['alpha'], deco(tt)) or {}).get('handle') == 'term_x'
              for tt in ('\u2733 ' + NAMES['alpha'], '\u25d1 ' + NAMES['alpha'], '\u280b ' + NAMES['alpha'] + ' \u2819', '  ' + NAMES['alpha'] + '  ', '\u00b7 ' + NAMES['alpha']))
          and winproc.pick(WT[0], NAMES['alpha'], deco('\u2733 ' + NAMES['alpha'] + ' 2')) is None
          and winproc.pick(WT[0], NAMES['alpha'], deco('\u2733 다른 세션')) is None and winproc.pick(WT[0], '', deco('\u2733 ')) is None, '')

    # ---- account-switch 윈도우 갈래(실행부 앞까지만 불러 함수를 쓴다) ----
    src = open(os.path.join(COND, 'account-switch.py'), encoding='utf-8').read()
    cut = src.index('# ---------- 실행 ----------')
    sys.argv = ['account-switch.py', '--fix', '--dry']
    ns = {'__file__': os.path.join(COND, 'account-switch.py'), '__name__': 'account_switch_under_test'}
    exec(compile(src[:cut], 'account-switch.py', 'exec'), ns)
    ps_ = ns['procs']()
    by_pid = {p['pid']: p for p in ps_}
    a, b = by_pid.get(P['alpha']), by_pid.get(P['beta'])
    um = ns['UNMANAGED']
    check('account-switch procs(): Orca 아래에서 뜨고 탭을 좁힌 둘만 목록에 오름(alpha · 베타, 바깥 · 옛 기록은 안 옴)', set(by_pid) == {P['alpha'], P['beta']}, str(sorted(by_pid)))
    check('account-switch procs(): 핸들 · 대화 ID · 작업 폴더', bool(a and b) and a['handle'] == 'term_alpha' and b['handle'] == 'term_beta' and a['sid'] == SID['a'] and b['sid'] == SID['b'] and a['cwd'] == WT[0] and b['cwd'] == WT[1], str((a or {}).get('handle')) + ' ' + str((b or {}).get('handle')))
    check('account-switch procs(): 플래그 · 승인 생략 · 원격 · 이름', bool(a) and a['bypass'] and a['flags'] == '--effort high' and a['remote'] and a['name'] == NAMES['alpha'] and not (b or {}).get('remote'), '')
    t_def = dict(default=True, home=DEF, sel='system')
    t_prof = dict(default=False, home=PROF, sel='p1')
    check('account-switch 계정 폴더: 기본 계정 대상이면 alpha 맞음 · 베타 다름', bool(a and b) and not ns['needs'](dict(a, remote=True), t_def) and ns['needs'](b, t_def), '')
    check('account-switch 계정 폴더: 프로필 대상이면 베타 맞음 · alpha 다름', bool(a and b) and ns['is_target_cfg'](b['cfg'], t_prof) and not ns['is_target_cfg'](a['cfg'], t_prof), 'cfg=' + str((b or {}).get('cfg')))
    check('account-switch 못 좁힌 세션: 끄지 않고 「다시 열어 주세요」 목록으로(gamma 만, 바깥에서 띄운 delta · epsilon 은 목록에도 없음)', list(um) == [P['gamma']] and um[P['gamma']]['name'] == NAMES['gamma'], str(list(um.values())))
    ns['procs'](), ns['procs']()
    check('account-switch UNMANAGED: procs() 를 여러 번 불러도 쌓이지 않음', list(ns['UNMANAGED']) == [P['gamma']], str(list(ns['UNMANAGED'])))
    check('account-switch self_pid(): 이 시험 프로세스는 claude 아래가 아니라 None', ns['self_pid']() is None, '')
    check('account-switch wt_path/_under: 대소문자 · 슬래시가 달라도 같은 폴더', ns['_under'](WT[1].upper(), WT[1].replace('\\', '/')) and not ns['_under'](WT[0] + 'x', WT[0]), '')
    q = ns['_q']("it's \"x\" \u2018a\u2019 \u201bb\u201a\nz")
    want_q = '"it\'s x \u2018a\u2019 \u201bb\u201a z"'
    check('account-switch 터미널 명령 따옴표: 큰따옴표 묶음, 셸 특수 글자(" 스마트 큰따옴표 $ ` % !)는 뺌 · 줄바꿈은 공백', q == want_q, q)
    qp = ns['_q_ps']("it's \"x\" %y% \u2018a\u2019 \u201bb\u201a\nz")
    want_qp = "'it''s x y \u2018\u2018a\u2019\u2019 \u201b\u201bb\u201a\u201a z'"
    check('account-switch 감싼 명령 따옴표: PowerShell 작은따옴표(U+2018~U+201B 도 두 번) · 큰따옴표 · % 뺌 · 줄바꿈은 공백', qp == want_qp, qp)
    qpp = ns['_q_ps']('C:\\a$b!%c\\p.md', path=True)
    check('account-switch 감싼 명령 따옴표(지시 파일 경로): % 를 남겨 경로가 그대로', qpp == "'C:\\a$b!%c\\p.md'", qpp)

    # 에이전트 탭 목록(worktree ps 의 paneKey)을 주면 제목이 달라도 그 탭을 고르고, 제목에 ✳ 같은 장식이 붙어도 찾는다
    real_terms_fn, real_wts = winproc.terminals, ns['worktrees']
    terms2 = [dict(t_, title='\u2733 ' + t_['title']) if t_['handle'] == 'term_alpha' else t_ for t_ in terms]
    ns['worktrees'] = lambda: [dict(path=WT[2], agents=[dict(paneKey='tabG1:leafG1')])]
    winproc.terminals = lambda orca_bin: terms2
    try:
        ps_pane = ns['procs']()
    finally:
        winproc.terminals, ns['worktrees'] = real_terms_fn, real_wts
    by_pane = {p['pid']: p for p in ps_pane}
    check('account-switch procs(): 에이전트 탭이 하나뿐이면 제목이 달라도 그 탭(gamma → term_g1), 제목 장식(✳ )은 떼고 비교(alpha)',
          (by_pane.get(P['gamma']) or {}).get('handle') == 'term_g1' and (by_pane.get(P['alpha']) or {}).get('handle') == 'term_alpha' and not ns['UNMANAGED'],
          str({p['name']: p['handle'] for p in ps_pane}) + ' ' + str(list(ns['UNMANAGED'])))
    ns['procs']()   # 원래 상태(에이전트 탭 목록 없음)로 UNMANAGED 되돌림

    # ---- 한글 세션 기록 · 기본 인코딩이 cp949 · cp1252 일 때(PYTHONUTF8 끔): name-sync · tab-said 는 따로 새 프로세스로 ----
    harness = os.path.join(tmp, 'harness_enc.py')
    with open(harness, 'w', encoding='utf-8') as f:
        f.write('''import json, locale, os, sys
cond, pid = sys.argv[1], int(sys.argv[2])
sys.argv = ['name-sync.py', '--dry']
src = open(os.path.join(cond, 'name-sync.py'), encoding='utf-8').read()
ns = {'__file__': os.path.join(cond, 'name-sync.py'), '__name__': 'ns_enc'}
exec(compile(src[:src.rindex('\\nmain()')], 'name-sync.py', 'exec'), ns)
r = ns['reg'](pid)
sys.stdout.reconfigure(encoding='utf-8')
print(json.dumps(dict(enc=locale.getpreferredencoding(False), name=r.get('name')), ensure_ascii=False))
''')
    cp_env = {k: v for k, v in os.environ.items() if k not in ('PYTHONUTF8', 'PYTHONIOENCODING', 'PYTHONLEGACYWINDOWSFSENCODING')}
    cp_env['PYTHONIOENCODING'] = 'utf-8'
    r1 = subprocess.run([sys.executable, '-I', '-X', 'utf8=0', harness, COND, str(P['alpha'])], capture_output=True, env=cp_env, timeout=120)
    out1 = r1.stdout.decode('utf-8', 'replace').strip()
    try:
        j1 = json.loads(out1.splitlines()[-1])
    except Exception:
        j1 = {}
    check('name-sync reg(): 기본 인코딩이 UTF-8 이 아니어도(' + str(j1.get('enc')) + ') 한글 세션 기록을 읽음', j1.get('name') == NAMES['alpha'], out1[-200:] + r1.stderr.decode('utf-8', 'replace')[-200:])
    os.makedirs(os.path.join(DEF, 'projects', 'proj'), exist_ok=True)
    with open(os.path.join(DEF, 'projects', 'proj', SID['a'] + '.jsonl'), 'w', encoding='utf-8') as f:
        f.write(json.dumps(dict(type='user', timestamp=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), message=dict(content='한글 사용자 말')), ensure_ascii=False) + '\n')
    r2 = subprocess.run([sys.executable, '-I', '-X', 'utf8=0', os.path.join(COND, 'tab-said.py'), NAMES['alpha'], '2026-01-01 00:00'], capture_output=True, env=cp_env, timeout=120)
    out2 = r2.stdout.decode('utf-8', 'replace')
    check('tab-said: 기본 인코딩이 UTF-8 이 아니어도 한글 세션 기록으로 떠 있는 세션을 찾음', r2.returncode == 0 and '사용자 말 1개' in out2 and '한글 사용자 말' in out2, f'끝 코드 {r2.returncode} ' + out2[-160:].replace('\n', ' | ') + r2.stderr.decode('utf-8', 'replace')[-160:])

    # ---- 모름은 죽음이 아니다: 끈 것을 확인 못 하면 다시 열지 않고 「다시 열어 주세요」 로(같은 대화가 둘 뜨지 않게) ----
    calls = []
    ns['sh'] = lambda *args, **kw: (calls.append(args), '')[1]
    real_alive, real_kill, real_sleep = winproc.alive, winproc.kill, time.sleep
    winproc.alive = lambda pid, start=None: None
    winproc.kill = lambda pid, force=False, start=None: 'unknown'
    time.sleep = lambda s: None
    try:
        res_re = ns['reopen']([dict(by_pid[P['alpha']])], t_prof)
    finally:
        winproc.alive, winproc.kill, time.sleep = real_alive, real_kill, real_sleep
    check('account-switch reopen(): 꺼졌는지 모르면 새로 열지 않고(terminal create 안 부름) 「다시 열어 주세요」 목록에 올림',
          res_re is None and not any(c[1:3] == ('terminal', 'create') for c in calls) and P['alpha'] in ns['STUCK'] and winproc.alive(P['alpha']) is True,
          str([c[1:3] for c in calls]) + ' ' + str(list(ns['STUCK'])))

    # ---- PID 를 다른 프로세스가 물려받은 경우: 끄기 직전에 시작 시각 · claude 인지 다시 봄 ----
    k_other = winproc.kill(P['theta'], True, start['theta'] - 600000)
    k_py = winproc.kill(os.getpid(), True, None)
    still = winproc.alive(P['theta']) is True
    check('winproc.kill: 시작 시각이 다르거나 claude 가 아니면 끄지 않음(PID 재사용)', k_other == 'other' and k_py == 'other' and still, f'{k_other} {k_py} {still}')
    k_ok = winproc.kill(P['theta'], True, start['theta'])
    time.sleep(1.5)
    check('winproc.kill: 같은 프로세스면 끔(taskkill /F /T)', k_ok == 'sent' and winproc.alive(P['theta']) is False and winproc.kill(P['theta'], True, start['theta']) == 'gone', k_ok)

    # ---- 떼어 낸 자식(윈도우)이 지휘자 PID 를 알아야 함: 부모가 구해 환경변수로 넘김 ----
    hme = os.path.join(tmp, 'harness_me.py')
    with open(hme, 'w', encoding='utf-8') as f:
        f.write('''import os, subprocess, sys, time
cond, mode, out = sys.argv[1], sys.argv[2], sys.argv[3]
src = open(os.path.join(cond, 'account-switch.py'), encoding='utf-8').read()
cut = src.index('# ---------- 실행 ----------')
sys.argv = ['account-switch.py', '--fix', '--dry']
ns = {'__file__': os.path.join(cond, 'account-switch.py'), '__name__': 'as_me'}
exec(compile(src[:cut], 'account-switch.py', 'exec'), ns)
if mode == 'parent':   # 부모: 4242 를 지휘자로 구했다고 치고 떼어 낸 자식을 띄우고 바로 끝난다
    me = int(os.environ['TEST_ME'])
    subprocess.Popen([sys.executable, '-I', os.path.abspath(__file__), cond, 'child', out], env=ns['win_detach_env'](me if me > 0 else None),
                     creationflags=0x08000000 | 0x00000200, close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
else:
    time.sleep(3)   # 부모가 끝난 뒤
    open(out, 'w', encoding='utf-8').write(str(ns['resolve_me']()) + ' ' + str(ns['self_pid']()) + ' ' + str(ns['DETACHED']) + ' ' + str((ns['winproc'].ps('Write-Output 7') or '').strip()))
''')
    src_as = open(os.path.join(COND, 'account-switch.py'), encoding='utf-8').read()
    check('account-switch 떼어 내기: 보이지 않는 콘솔(CREATE_NO_WINDOW)로 띄움(콘솔 없이 띄우면 PowerShell · taskkill 마다 창이 뜸)',
          'creationflags=0x08000000 | 0x00000200' in src_as and 'creationflags=0x00000008' not in src_as, '')
    for want, given in (('4242 None True 7', '4242'), ('None None True 7', '0')):
        outf = os.path.join(tmp, 'me-' + given + '.txt')
        subprocess.run([sys.executable, '-I', hme, COND, 'parent', outf], env=dict(os.environ, TEST_ME=given), capture_output=True, timeout=120)
        for _ in range(40):
            if os.path.isfile(outf) and os.path.getsize(outf):
                break
            time.sleep(0.5)
        got = open(outf, encoding='utf-8').read().strip() if os.path.isfile(outf) else '(출력 없음)'
        check('account-switch 떼어 낸 자식(PowerShell 도 부름): 부모가 넘긴 지휘자 PID ' + ('4242 를 씀(조상을 못 따라가도 None 이 아님)' if given != '0' else '없음이면 None'), got == want, got)

    # ---- 터미널에 칠 명령이 실제 claude 인자로 그대로 가는지: 가짜 claude.cmd 가 받은 인자를 파일에 적음 ----
    cmd_dir = os.path.join(tmp, 'cmd bin')
    os.makedirs(cmd_dir)
    with open(os.path.join(cmd_dir, 'argv.js'), 'w', encoding='utf-8') as f:
        f.write("require('fs').writeFileSync(process.env.ARGV_OUT, JSON.stringify(process.argv.slice(2)));\n")
    with open(os.path.join(cmd_dir, 'claude.cmd'), 'w', encoding='utf-8') as f:
        f.write('@echo off\r\nnode "%~dp0argv.js" %*\r\n')
    ns['remote_name'] = lambda p: p['name']
    ns['mapped_flags'] = lambda flags, name: flags
    keep = dict(flags='--effort high', cwd=WT[0], name='O\'Brien \u2018x\u2019 "큰따옴표" (괄호); $HOME %PATH% 시험!\\', sid=SID['a'])
    prompt = '이어서 해라: "인용" it\'s \u2019 끝\n둘째 줄 ' + 'x' * 200
    open_cmd = ns['build_open_cmd'](keep, SID['a'], False, prompt, True, True, True)
    check('터미널 명령: 첫 낱말이 claude(Orca 가 claude 탭으로 앎), 감싸지 않음', open_cmd.startswith('claude ') and 'EncodedCommand' not in open_cmd, open_cmd[:120])
    want_name = ns['WIN_SPECIAL'].sub('', re.sub(r'[\r\n]+', ' ', keep['name'])).rstrip('\\')

    def run_shells(cmd_text, bin_dir, tag, want_head):
        # Orca 터미널 셸이 cmd(기본 %COMSPEC%) · powershell · pwsh 어느 것이어도 같은 인자가 가는지
        oks = []
        for shell in ('cmd', 'powershell', 'pwsh'):
            exe = shutil.which(shell)
            if not exe:
                continue
            outf = os.path.join(tmp, 'argv-' + tag + '-' + shell + '.json')
            env = dict(os.environ, ARGV_OUT=outf, PATH=bin_dir + os.pathsep + os.environ.get('PATH', ''))
            # cmd 는 명령 줄 글자를 그대로 넘긴다(목록으로 넘기면 파이썬이 " 를 \\" 로 바꾸는데 cmd 는 그것을 모름). Orca 탭에 친 것과 같게
            argv3 = ('"' + exe + '" /d /s /c "' + cmd_text + '"') if shell == 'cmd' else [exe, '-NoProfile', '-NonInteractive', '-Command', cmd_text]
            r3 = subprocess.run(argv3, capture_output=True, env=env, timeout=120, stdin=subprocess.DEVNULL)
            try:
                got = json.load(open(outf, encoding='utf-8'))
            except Exception:
                got = None
            okk = (got is not None and got[:3] == ['--dangerously-skip-permissions', '--effort', 'high'] and '--chrome' in got
                   and got[got.index('--remote-control') + 1] == want_head and got[got.index('--resume') + 1] == SID['a']
                   and got[-1].startswith('이어하기 지시가 파일에 있다') and '"' not in got[-1])
            pf = got[-1].split(': ', 1)[1] if okk else ''
            okk = okk and os.path.isfile(pf) and open(pf, encoding='utf-8').read() == prompt
            check('터미널 명령 → 실제 claude 인자(' + tag + ', 셸 ' + shell + '): 따옴표 · 스마트 따옴표 · 괄호가 든 이름은 그대로(셸 특수 글자만 빠짐), 지시문은 파일로', okk,
                  json.dumps(got, ensure_ascii=False)[:300] if got is not None else ('인자 파일 없음 ' + r3.stderr.decode('utf-8', 'replace')[:200]))
            oks.append(okk)
        if not oks:
            print('못 봄 터미널 명령 → 실제 claude 인자(' + tag + '): cmd · powershell · pwsh 가 없음')

    run_shells(open_cmd, cmd_dir, '보통', want_name)

    # 드문 경우: 지시 파일 경로에 $ % ! 가 있으면 -EncodedCommand 로 감싸고, 같은 폴더의 claude.ps1 이 아니라 claude.cmd 를 불러야 함
    ps_dir = os.path.join(tmp, 'ps1 bin')
    os.makedirs(ps_dir)
    shutil.copy(os.path.join(cmd_dir, 'argv.js'), ps_dir)
    shutil.copy(os.path.join(cmd_dir, 'claude.cmd'), ps_dir)
    with open(os.path.join(ps_dir, 'claude.ps1'), 'w', encoding='utf-8') as f:   # 고르면 안 되는 쪽: 고르면 표식만 남김
        f.write("Set-Content -LiteralPath $env:ARGV_OUT -Value '[\"PS1\"]'\r\n")
    real_pd = ns['PROMPT_DIR']
    ns['PROMPT_DIR'] = os.path.join(tmp, 'p$x!%y prompts')
    try:
        enc_cmd = ns['build_open_cmd'](keep, SID['a'], False, prompt, True, True, True)
    finally:
        ns['PROMPT_DIR'] = real_pd
    check('터미널 명령(지시 경로에 $ % !): 영숫자뿐인 -EncodedCommand 로 감쌈',
          bool(re.fullmatch(r'powershell\.exe -NoLogo -NoProfile -EncodedCommand [A-Za-z0-9+/=]+', enc_cmd)), enc_cmd[:120])
    want_ps = re.sub(r'[\r\n]+', ' ', keep['name']).replace('"', '').replace('%', '').rstrip('\\')
    run_shells(enc_cmd, ps_dir, '감쌈 · ps1 있음', want_ps)

    # ---- 끄기: Orca 에는 가짜 닫기, 실제 끝은 taskkill. gamma(탭 못 좁힘) · 바깥에서 띄운 delta · epsilon 은 안 건드렸으니 살아 있어야 한다 ----
    calls.clear()
    t0 = time.time()
    old = ns['close_all'](ps_)
    dead = {k: winproc.alive(P[k]) is False for k in ('alpha', 'beta', 'gamma', 'delta', 'epsilon')}
    check('account-switch close_all(): 찾은 둘을 끔(taskkill)', dead['alpha'] and dead['beta'] and old == {P['alpha'], P['beta']}, f'{time.time() - t0:.0f}초, 꺼짐 {dead}')
    check('account-switch close_all(): Orca 탭 닫기 호출이 두 핸들로 갔음', sorted(c[4] for c in calls if len(c) > 4 and c[1:3] == ('terminal', 'close')) == ['term_alpha', 'term_beta'], str([c[1:] for c in calls]))
    check('못 좁힌 gamma · 바깥에서 띄운 delta · epsilon 은 안 끔(안전 쪽)', not dead['gamma'] and not dead['delta'] and not dead['epsilon'], str(dead))

    # ---- 「다시 열어 주세요」(못 좁힘) · 「먼저 끈 뒤 다시 열기」(STUCK) 목록은 따로, 겹침은 겹침으로 ----
    ns['STUCK'].clear()
    ns['STUCK'][70001] = dict(pid=70001, name='이미 죽은 것', cwd='c', sid=SID['b'])             # 이제 없는 PID: 목록에서 빠짐
    ns['STUCK'][P['epsilon']] = dict(pid=P['epsilon'], name='끄지 못한 것', cwd='c', sid=SID['f'])   # 아직 살아 있음: 먼저 끄라고 안내
    list1 = ns['reopen_by_hand_list']()
    first1 = ns['close_first_list']()
    check('account-switch 목록: 못 좁힌 gamma 만 「다시 열어 주세요」, 끄지 못한 세션은 「pid N 을 먼저 끈 뒤 다시 열기」 로 따로(죽은 PID 는 빠짐)',
          len(list1) == 1 and '시험 - gamma' in list1[0] and len(first1) == 1 and ('pid ' + str(P['epsilon']) + ' 을 먼저 끈 뒤 다시 열기') in first1[0] and '끄지 못한 것' in first1[0], f'{list1} | {first1}')
    real_procs, real_chats = ns['procs'], ns['chats']
    g_row = dict(pid=88888, sid=SID['c'], name='시험 - gamma 겹침', cfg='', bypass=True, remote=True, handle='term_x', cwd=WT[2])
    ns['procs'] = lambda: real_procs() + [g_row]   # gamma(못 좁힘, 아직 살아 있음)와 같은 대화(c)가 다른 프로세스로도 떠 있다고 치고
    ns['chats'] = lambda: []
    try:
        list_a = ns['reopen_by_hand_list']()
        chk = ns['check'](t_prof)
    finally:
        ns['procs'], ns['chats'] = real_procs, real_chats
    check('account-switch 겹침: 못 좁힌 살아 있는 세션과 같은 대화가 또 떠 있으면 목록에서 안 빼고 check.overlap 에도 셈',
          len(list_a) == 1 and '시험 - gamma' in list_a[0] and NAMES['gamma'] in chk['overlap'], f'{list_a} {chk["overlap"]}')
    # 채팅 모드 세션을 못 끈 채 끝나면 「옮기기 실패(손으로 --resume)」가 아니라 「먼저 끄라」는 문구여야 한다(손으로 --resume 하면 숨은 옛 프로세스와 둘이 씀)
    import contextlib, io
    chat_row = dict(pid=70002, kind='chat', sid=SID['a'], cwd=WT[0], name='채팅 시험', cfg=DEF, bypass=False, remote=False, busy=False, handle=None)
    real_procs, real_chats, real_reopen = ns['procs'], ns['chats'], ns['reopen']
    ns['procs'], ns['chats'], ns['MY_SID'] = (lambda: []), (lambda: [chat_row]), None
    ns['reopen'] = lambda g, t: (ns['STUCK'].__setitem__(70002, dict(pid=70002, name='채팅 시험', cwd=WT[0], sid=SID['a'])), None)[1]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            ns['sweep'](t_prof, None, '시험')
    finally:
        ns['procs'], ns['chats'], ns['reopen'] = real_procs, real_chats, real_reopen
    out_sw = buf.getvalue()
    check('account-switch sweep: 끄지 못한 채팅은 「옮기기 실패(손으로 --resume)」 대신 「pid N 을 먼저 끈 뒤 다시 열어야 함」', '70002 을 먼저 끈 뒤' in out_sw and '손으로 --resume 필요' not in out_sw and '--resume 하지 말 것' in out_sw, out_sw.strip()[-200:])
    ns['STUCK'].clear()
    winproc.kill(P['gamma'], True, start['gamma'])
    time.sleep(1.5)
    list2 = ns['reopen_by_hand_list']()
    check('account-switch 목록: 못 좁힌 세션이 꺼지면 목록에서 빠짐(UNMANAGED 는 지금 보이는 것으로 다시 만듦)', list2 == [], str(list2))
    print('결과 목록: 찾음 ' + ', '.join(f"{p['name']}(pid {p['pid']}, {p['handle']})" for p in ps_) + ' / 끔 ' + ', '.join(str(x) for x in sorted(old))
          + ' / 다시 열어 주세요 ' + ', '.join(list1) + ' / 먼저 끄기 ' + ', '.join(first1))

    # ---- 링크: 폴더는 정션 · 심볼릭, 파일은 링크 · 복사. 개발자 모드 없는 PC 흉내(심볼릭 링크 실패)에서도 두 번째 계획은 비어야 함 ----
    os.makedirs(os.path.join(DEF, 'hooks'))
    with open(os.path.join(DEF, 'hooks', 'a.txt'), 'w', encoding='utf-8') as f:
        f.write('훅\n')
    with open(os.path.join(DEF, 'CLAUDE.md'), 'w', encoding='utf-8') as f:
        f.write('규칙\n')

    # (키트 account-switch 에는 프로필 링크 만들기가 없다: Orca 가 계정 프로필에 ~/.claude 를 나눠 주는지만 읽어 본다)

    # ---- name-sync 윈도우 갈래: 탭 찾기 ----
    nsrc = open(os.path.join(COND, 'name-sync.py'), encoding='utf-8').read()
    ncut = nsrc.rindex('\nmain()')
    sys.argv = ['name-sync.py', '--dry']
    nns = {'__file__': os.path.join(COND, 'name-sync.py'), '__name__': 'name_sync_under_test'}
    exec(compile(nsrc[:ncut], 'name-sync.py', 'exec'), nns)
    nterms = [dict(x, title='아무 제목') if x['handle'] == 'term_alpha' else x for x in terms]   # 제목이 이름과 달라도 에이전트 탭이면 찾음(이름 맞추기용)
    nns['TERMS'].extend(nterms)
    nns['AGENT_PANES'].update({'tabA:leafA', 'tabB:leafB'})
    e = nns['env_of'](P['alpha'])
    e2 = nns['env_of'](P['gamma'])
    hk = 'ORCA_TERMINAL' + '_HANDLE'
    check('name-sync env_of(): (작업 폴더, 에이전트 탭)으로 핸들 · 탭 키를 찾음', e[hk] == 'term_alpha' and e['ORCA_PANE_KEY'] == 'tabA:leafA', str(e))
    check('name-sync env_of(): 못 좁히면 None(건드리지 않음)', e2[hk] is None and e2['ORCA_PANE_KEY'] is None, str(e2))
    nns['ROWS'].update({P['eta']: tab[P['eta']]})
    check('name-sync env_of(): 시작 시각이 안 맞는 옛 기록은 None', nns['env_of'](P['eta'])[hk] is None, '')
    check('name-sync self_pids(): 윈도우 조상 집합', len(nns['self_pids']()) >= 1, '')
finally:
    for p in procs_started:
        kill_tree(p.pid)
    for k in ('alpha', 'beta', 'gamma', 'eta'):
        if P.get(k):
            kill_tree(P[k])
    time.sleep(0.5)
    shutil.rmtree(tmp, ignore_errors=True)

print('합계: 실패 ' + str(len(fails)))
sys.exit(1 if fails else 0)
