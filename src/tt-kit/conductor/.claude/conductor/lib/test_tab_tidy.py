"""새벽 탭 정리(tab_tidy.py) 시험(맥 · 윈도우 공통). 실제 Orca 를 부르지 않고 가짜 목록 · 가짜 대화 파일로
고르기 · 사실 모으기 · 화면 판단 · 닫기 흐름 · 처음 알림을 본다.
  python3 -I -B test_tab_tidy.py
끝 코드: 0 통과, 1 실패."""
import calendar, json, os, shutil, sys, tempfile, time, types
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tab_tidy as m

N, H, D = 1_800_000_000, 3600, 86400
ok = bad = 0
LIM = dict(tidy=1, tidy_old_d=7, tidy_copy_h=24, tidy_max=30)


def check(name, c, extra=''):
    global ok, bad
    ok, bad = ok + bool(c), bad + (not c)
    print('통과' if c else '실패', name, '' if c else f': {extra}')


def row(h, **k):
    d = dict(pane=h, twin=False, since=0, wid='r::/w', cwd='/w', title=h, repo='가', ws='나', own=False, looking=False, live=True, pid=1, remote=False,
             sid='s' + h, used=N - 2 * H, src=None, cron=False, busy=False, connected=True, out=N - 2 * H, at=N - 30 * H)
    return {**d, **k}


def got(rows, keep=frozenset(), **lim):
    return {r['pane']: w for r, w in m.pick(rows, N, keep, dict(LIM, **lim))}


# 1) 고르기
OFF = dict(live=False, connected=False, pid=None)
OLD = dict(used=N - 9 * D, out=N - 9 * D, at=N - 9 * D)
check('방금 쓴 탭은 그대로', got([row('a')]) == {})
check('겹침: 켜진 쪽을 남기고 재워진 쪽을 닫음', got([row('a', sid='x', **OFF), row('b', sid='x')]) == {'a': '겹침'})
for o in (1, -1):
    check('겹침: 둘 다 켜졌으면 마지막에 쓴 쪽을 남김(순서와 상관없이)', got([row('a', sid='x', at=N - 40 * H), row('b', sid='x', at=N - 30 * H)][::o]) == {'a': '겹침'})
check('겹침: 오늘 쓴 탭이 둘이면 둘 다 그대로(나눈 말이 서로 다를 수 있음)', got([row('a', sid='x', at=N - 5 * H), row('b', sid='x', at=N - 3 * H)]) == {})
check('겹침: 재워진 쪽이 더 나중에 쓰던 것이면 그대로', got([row('a', sid='x', at=N - 26 * H, **OFF), row('b', sid='x', at=N - 40 * H)]) == {})
check('겹침: 언제 썼는지 모르는 탭은 그대로', got([row('a', sid='x', at=0), row('b', sid='x')]) == {} and got([row('a', sid='x', at=0), row('b', sid='x', at=0)]) == {})
check('겹침: 원격으로 이어진 탭은 남길 탭도 원격일 때만 닫음', got([row('a', sid='x', at=N - 40 * H, remote=True), row('b', sid='x')]) == {}
      and got([row('a', sid='x', at=N - 40 * H, remote=True), row('b', sid='x', remote=True)]) == {'a': '겹침'})
check('겹침: 일하는 쪽은 둘 다 그대로', got([row('a', sid='x', busy=True), row('b', sid='x', busy=True)]) == {})
check('겹침: 다 꺼져 있으면 닫지 않음', got([row('a', sid='x', **OFF), row('b', sid='x', live=False, pid=None)]) == {})
check('겹침: 셋이면 하나만 남김', len(got([row(h, sid='x') for h in 'abc'])) == 2)
check('쉼: 7일 쉰 탭은 닫음, 6일은 그대로', got([row('a', used=N - 7 * D), row('b', used=N - 6 * D)]) == {'a': '쉼'})
check('쉼: 날 수는 기준 파일로 바꿈', got([row('a', used=N - 7 * D)], tidy_old_d=14) == {})
check('쉼: 읽으려고 다시 연 탭은 하루 동안 그대로', got([row('a', **OLD, since=N - 2 * H)]) == {} and got([row('a', **OLD, since=N - 2 * D)]) == {'a': '쉼'})
check('쉼: 계정을 바꿔 새로 뜬 탭(방금 움직인 것으로 보임)도 연 지 오래면 닫음', got([row('a', **{**OLD, 'at': N - 2 * H}, since=N - 9 * D)]) == {'a': '쉼'})
check('쉼: Orca 의 agent 목록에 없는 탭은 연 때로 봄', got([row('a', **{**OLD, 'at': 0}, since=N - 9 * D)]) == {'a': '쉼'} and got([row('a', **{**OLD, 'at': 0}, since=N - 5 * H)]) == {})
check('쉼: 재워진 탭도 7일이면 닫음', got([row('a', used=N - 7 * D, **OFF)]) == {'a': '쉼'})
check('Claude 가 끝나고 셸이 살아 있는 터미널은 그대로', got([row('a', **OLD, live=False, pid=None)]) == {})
for name, k in (('일하는 중', dict(busy=True)), ('지휘자 프로젝트', dict(own=True)), ('지금 보고 있는 워크트리', dict(looking=True)), ('세션 예약을 건 대화', dict(cron=True)),
                ('프로젝트 이름을 모르는 탭', dict(repo=None)), ('대화 번호를 모르는 탭', dict(sid=None)), ('마지막 말 시각을 모르는 탭', dict(used=None)),
                ('한 시간 안에 화면이 바뀐 탭', dict(out=N - 1800)), ('같은 자리에 둘이 잡힌 탭', dict(twin=True))):
    check(f'7일 쉬어도 그대로: {name}', got([row('a', **{**OLD, **k})]) == {})
check('빼는 목록: 워크트리 하나와 프로젝트 전체', got([row('a', **OLD), row('b', repo='다', **OLD), row('c', repo='라', **OLD)], {('가', '나'), ('다', '*')}) == {'c': '쉼'})
check('복사본: 원래 대화가 같은 폴더에 켜져 있고 하루 쉬면 닫음', got([row('a', src='sb', used=N - 25 * H), row('b')]) == {'a': '복사본'})
check('복사본: 오늘 다시 연 탭은 그대로', got([row('a', src='sb', used=N - 25 * H, since=N - 5 * H), row('b')]) == {})
check('복사본: 원래 대화가 안 켜져 있으면 그대로', got([row('a', src='sz', used=N - 25 * H), row('b', sid='sz', **OFF)]) == {})
check('복사본: 다른 워크트리면 그대로', got([row('a', src='sb', used=N - 25 * H), row('b', wid='r::/z')]) == {})
for o in (1, -1):
    check('복사본: 원래 대화가 이번에 닫힐 탭이면 그대로(순서와 상관없이)', got([row('b', used=N - 9 * D), row('a', src='sb', used=N - 25 * H)][::o]) == {'b': '쉼'})

# 2) 화면 판단
line = chr(0x2500) * 20
check('화면: 빈 입력 칸이면 닫아도 됨(맥 ❯ · 윈도우 >)', m.screen_ok(['끝냈어요', line, '❯ ', line, '  ⏵⏵ bypass permissions on']) and m.screen_ok(['done', '| >      |', '  ? for shortcuts']))
check('화면: 쓰다 만 글(draft)이 있으면 안 됨', not m.screen_ok(['끝냈어요', line, '❯ ', line], '이거 다시'))
check('화면: 입력 칸에 글이 보여도 안 됨', not m.screen_ok(['끝냈어요', line, '❯ 이거 다시', line]))
check('화면: 선택 창이면 안 됨', not m.screen_ok([' ❯ 1. Yes', '   2. No', ' Enter to confirm · Esc to cancel']))
check('화면: 계정 복사 창이면 안 됨', not m.screen_ok([' This session belongs to another account', ' ❯ 1. Exit Claude Code']))
check('화면: 입력 칸이 안 보이거나 못 읽으면 안 됨', not m.screen_ok(['글만 있음']) and not m.screen_ok([]) and not m.screen_ok(None))

tmp = tempfile.mkdtemp(prefix='tab-tidy-test-')
T = int(time.time())
real = dict(live=m.live, facts=m.facts, shells=m.shells, homes=m._homes, tail=m.tail_info)

# 3) 대화 파일에서 마지막 말 · 복사본 · 예약 읽기
home = os.path.join(tmp, 'home')
m._homes = lambda: [home]
os.makedirs(os.path.join(home, 'projects', 'p'))
os.makedirs(os.path.join(home, 'sessions'))
iso = lambda t: time.strftime('%Y-%m-%dT%H:%M:%S.000Z', time.gmtime(t))


def talk(sid, *rows):
    with open(os.path.join(home, 'projects', 'p', sid + '.jsonl'), 'w', encoding='utf-8') as f:
        for r in rows:
            f.write(json.dumps(r, separators=(',', ':'), ensure_ascii=False) + '\n')


say = lambda t, **k: {'type': 'user', 'timestamp': iso(t), 'message': {'content': '말'}, **k}
cron = lambda t: {'type': 'assistant', 'timestamp': iso(t), 'message': {'content': [{'type': 'tool_use', 'name': 'CronCreate', 'input': {}}]}}
talk('s1', say(T - 9 * D), say(T - 8 * D), {'type': 'system', 'timestamp': iso(T)}, say(T - H, isMeta=True))
check('마지막 말 시각: UTC 로 읽고 시스템 줄 · 덧붙은 줄은 안 셈', m.tail_info('s1', T) == (T - 8 * D, None, False), m.tail_info('s1', T))
talk('s2', say(T - 3 * D, forkedFrom={'sessionId': 's1'}))
talk('s3', say(T - 3 * D, forkedFrom={'sessionId': 's1'}), say(T - 2 * D))
check('복사본: 새 말이 없을 때만 원래 대화 번호', m.tail_info('s2', T)[1] == 's1' and m.tail_info('s3', T)[1] is None)
talk('s4', cron(T - 3 * D), say(T - 2 * D))
talk('s5', cron(T - 8 * D), say(T - 2 * D))
check('세션 예약: 7일 안에 건 것만', m.tail_info('s4', T)[2] is True and m.tail_info('s5', T)[2] is False)
check('대화 파일이 없으면 모름', m.tail_info('none', T) == (None, None, False))

# 4) 프로세스 → 탭
P1, P2 = '1' * 8 + '-1111-1111-1111-' + '1' * 12 + ':' + '2' * 8 + '-2222-2222-2222-' + '2' * 12, '3' * 8 + '-1111-1111-1111-' + '1' * 12 + ':' + '2' * 8 + '-2222-2222-2222-' + '2' * 12


def session(pid, start, **k):
    with open(os.path.join(home, 'sessions', f'{pid}.json'), 'w', encoding='utf-8') as f:
        json.dump(dict(sessionId=f's{pid}', status='idle', startedAt=start, **k), f)


session(11, (T - 3600) * 1000, bridgeSessionId='b')
session(12, (T - 90 * D) * 1000)      # 프로세스 번호가 되쓰인 옛 기록
if not m.WIN:
    _sh = m._sh
    PS = {'-axo': '  11 01:00:00 /opt/bin/claude\n  12 01:00:00 claude\n  13 00:10 claude\n  14 02-01:00:00 zsh\n',
          'eww': f'  11 claude --resume x ORCA_PANE_KEY={P1} A=1\n  12 claude ORCA_PANE_KEY={P2}\n  13 claude ORCA_PANE_KEY={P1}\n'}
    m._sh = lambda *a, **k: PS[a[1]]
    L = m._mac_claudes()
    check('맥: 환경변수의 탭 열쇠로 찾고, 옛 기록 · 기록 없는 프로세스는 뺌', list(L) == [P1] and L[P1]['pid'] == 11, L)
    m._sh = _sh
wp = m.winproc
saved = wp.table, wp.pane_claudes
start = (T - 3600) * 1000
TAB = {r['pid']: r for r in (
    dict(pid=10, ppid=9, name='node.exe', cmdline=r'node C:\npm\node_modules\@anthropic-ai\claude-code\cli.js', start=start),
    dict(pid=11, ppid=10, name='claude.exe', cmdline=r'C:\npm\claude.exe', start=start),
    dict(pid=20, ppid=11, name='cmd.exe', cmdline='cmd /c npx mcp', start=start + 5000),
    dict(pid=21, ppid=11, name='node.exe', cmdline='node server.js', start=start + 900000))}
wp.table, wp.pane_claudes = lambda: TAB, lambda o, tab=None: {P1: TAB[10]}
W = m._win_claudes()
check('윈도우: npm 설치본은 감싼 node 아래 본체의 기록을 씀', W.get(P1, {}).get('pid') == 11 and W[P1]['reg']['sessionId'] == 's11', W)
_w, m.WIN = m.WIN, True
check('윈도우: 뜨자마자 생긴 cmd(MCP 서버)는 뒤에서 도는 명령으로 안 봄', m.shells(11) is False)
TAB[22] = dict(pid=22, ppid=11, name='cmd.exe', cmdline='cmd /c npm run dev', start=start + 120000)
check('윈도우: 나중에 생긴 cmd 는 봄', m.shells(11) is True)
TAB[22] = dict(pid=22, ppid=11, name='bash.exe', cmdline='bash -c x', start=start + 1000)
check('윈도우: bash · PowerShell 은 늘 봄', m.shells(11) is True)
check('윈도우: 프로세스를 못 찾으면 있다고 봄', m.shells(999) is True)
wp.pane_claudes = lambda o, tab=None: None
try:
    m._win_claudes()
    check('윈도우: 탭 정보를 못 읽으면 예외(그날은 정리 안 함)', False)
except RuntimeError:
    check('윈도우: 탭 정보를 못 읽으면 예외(그날은 정리 안 함)', True)
m.WIN = _w
wp.table, wp.pane_claudes = saved
# 진짜 표 만들기와 부모 따라가기
fake_orca = os.path.join(tmp, 'mem.json')
_run, wp.subprocess.run = wp.subprocess.run, lambda *a, **k: type('R', (), dict(returncode=0, stdout=json.dumps(
    {'result': {'worktrees': [{'sessions': [dict(pid=5, paneKey='P'), dict(pid=6, paneKey='Q'), dict(pid=7, paneKey='R')]}]}})))()
C = lambda pid, ppid, cmd='claude.exe', start=100000: dict(pid=pid, ppid=ppid, name='', cmdline=cmd, start=start)
tab = {r['pid']: r for r in (C(5, 1, 'pwsh.exe', 1000), C(50, 5), C(51, 50, 'bash.exe'), C(52, 51), C(6, 1, 'pwsh.exe', 1000), C(60, 6), C(61, 6),
                             C(7, 1, 'pwsh.exe', 900000), C(70, 7), C(80, 81), C(81, 80, 'x'))}
got_p = wp.pane_claudes('orca', tab)
wp.subprocess.run = _run
check('탭 → claude: 세션이 띄운 claude · 한 탭에 둘 · 번호를 물려받은 부모 · 도는 고리는 뺌', {k: v['pid'] for k, v in got_p.items()} == {'P': 50}, got_p)

# 5) 사실 모으기(가짜 Orca)
KEEP = set()
m.use(os.path.join(tmp, 'state'), lambda *a: LIST[a[:2]], lambda: {'own'}, lambda: KEEP, lambda: LIM)
os.makedirs(m.C.state)
LIST = {('terminal', 'list'): {'terminals': [
            dict(handle='h1', tabId='t1', leafId='l1', worktreeId='r::/a', worktreePath='/a', title='하나', connected=True, lastOutputAt=(T - 2 * H) * 1000),
            dict(handle='h2', tabId='t1', leafId='l2', worktreeId='r::/a', worktreePath='/a', connected=False),
            dict(handle='h3', tabId='x', leafId='l3', recordedPaneKey='t3:l3', worktreeId='own::/c', worktreePath='/c', connected=True),
            dict(handle='h4', tabId='t4', leafId='l4', worktreeId='r::/a', worktreePath='/a', connected=True, title='넷'),
            dict(handle='h5', tabId='t5', leafId='l5', worktreeId='r::/a', worktreePath='/a', connected=False),
            dict(handle='h6', tabId='t6', leafId='l6', worktreeId='r::/a', worktreePath='/a', connected=False, lastOutputAt=(T - H) * 1000),
            dict(handle='h7', tabId='t7', leafId='l7', worktreeId='r::/a', worktreePath='/a', connected=False),
            dict(handle='h8', tabId='y', leafId='l8', recordedPaneKey='t7:l7', worktreeId='r::/a', worktreePath='/a', connected=True)]},
        ('agent', 'list'): {'agents': [dict(paneKey='t1:l1', state='working', updatedAt=(T - 5 * H) * 1000), dict(paneKey='t1:l2', state='done', updatedAt=(T - 9 * H) * 1000),
                                          dict(paneKey='t5:l5', state='done', updatedAt=(T - 9 * H) * 1000)]},
        ('worktree', 'ps'): {'worktrees': [dict(worktreeId='r::/a', repo='가', displayName='나', isActive=True), dict(worktreeId='own::/c', repo='지휘자', displayName='main', isActive=False)]}}
m.live = lambda: {'t1:l1': dict(pid=1, start=(T - 3 * H) * 1000, sid='s1', cwd='/a/안쪽', status='idle', remote=False), 't4:l4': dict(pid=4, start=(T - 3 * H) * 1000, sid='s4', cwd=None, status='idle', remote=False)}
m._save(m._sids(), {'t1:l2': dict(sid='s2', cwd='/a/속', seen=T), 't5:l5': dict(sid='s5', seen=T - 10 * H), 't6:l6': dict(sid='s6', seen=T - 2 * H), 't7:l7': dict(sid='s7', seen=T)})
facts = lambda: dict(zip([t['handle'] for t in LIST['terminal', 'list']['terminals']], m.facts(T)))
F = facts()
check('사실: 켜진 탭의 대화 · 상태 · 보고 있는 곳 · 마지막으로 일한 때', (F['h1']['sid'], F['h1']['busy'], F['h1']['looking'], F['h1']['at'], F['h1']['cwd']) == ('s1', True, True, T - 3 * H, '/a/안쪽'), F['h1'])
check('사실: 재워진 탭은 적어 둔 대화 번호를 씀', (F['h2']['sid'], F['h2']['live'], F['h2']['src'], F['h2']['at'], F['h2']['cwd']) == ('s2', False, 's1', T - 9 * H, '/a/속'), F['h2'])
check('사실: 번호를 적은 뒤에 또 쓴 재워진 탭은 대화 번호를 모르는 것으로 둠(그새 다른 대화일 수 있음)', F['h5']['sid'] is None and F['h6']['sid'] is None and F['h7']['sid'] is None, (F['h5'], F['h6'], F['h7']))
check('사실: agent 목록에 없는 켜진 탭은 언제 썼는지 모름(0), 연 때는 따로', (F['h4']['sid'], F['h4']['at'], F['h4']['since'], F['h4']['cwd']) == ('s4', 0, T - 3 * H, '/a'), F['h4'])
check('사실: 같은 자리에 둘이 잡히면 표시해 둠(닫지 않음)', F['h7']['twin'] and F['h8']['twin'] and not F['h1']['twin'])
_ag, LIST['agent', 'list'] = LIST['agent', 'list'], {'다른 이름': []}
try:
    m.facts(T)
    check('사실: agent 목록이 다른 모양이면 예외(그날은 정리 안 함)', False)
except KeyError:
    check('사실: agent 목록이 다른 모양이면 예외(그날은 정리 안 함)', True)
LIST['agent', 'list'] = _ag
LIST['worktree', 'ps']['worktrees'].pop(0)
check('사실: 워크트리 목록에 없는 탭은 이름을 모르는 것으로 둠(닫지 않음)', [facts()[h]['repo'] for h in ('h1', 'h2')] == [None, None])
check('사실: 지휘자 프로젝트는 저장소 id 로 가림, 떨어진 칸은 원래 열쇠', F['h3']['own'] and F['h3']['pane'] == 't3:l3', F['h3'])
m.use(m.C.state, m.C.orca, lambda: set(), m.C.keep, m.C.lim)
try:
    m.facts(T)
    check('사실: 지휘자 프로젝트를 못 찾으면 예외', False)
except RuntimeError:
    check('사실: 지휘자 프로젝트를 못 찾으면 예외', True)

# 6) 닫기 흐름: 목록을 부를 때마다 번호가 새로 나오는 가짜 Orca
calls, GEN, NOTED = [], [0], []


def fake(*a):
    calls.append(a)
    if a[:2] == ('terminal', 'list'):
        GEN[0] += 1
        return {'terminals': [dict(handle=f'{h}#{GEN[0]}', tabId=h.split('.')[0], leafId=h, connected=c, lastOutputAt=OUT.get(h, 0) * 1000, **REC.get(h, {})) for h, c in CONN.items()]}
    if a[:2] == ('worktree', 'ps'):
        return {'worktrees': [dict(worktreeId=f'r::{"/w" if i == 0 else i}', repo=x, displayName=y, isActive=i == 0 and bool(LOOK)) for i, (x, y) in enumerate(WTS)]}
    h, _, g = a[3].partition('#')
    if g != str(GEN[0]):
        raise RuntimeError('terminal_handle_stale')
    a = (*a[:3], h, *a[4:])
    calls[-1] = a
    if a[:2] == ('terminal', 'close'):
        NOTED.append((a[3], sum(d['cwd'] == '/w' for d, _ in m.closed())))   # 닫는 순간 이미 적혀 있는 줄 수
        if a[3] == 'e':
            raise RuntimeError('닫기 실패')
        return {}
    return {'terminal': SCR.get(a[3], dict(source='screen', tail=['❯ ']))}


WTS = [('가', '나'), ('지휘자', 'main')]
OUT, REC, LOOK = {}, {}, []        # 화면이 바뀐 때 · 화면에서 떨어진 칸의 원래 열쇠 · 지금 보고 있음
R = lambda h, **k: row(h, **{'pane': f"{h.split('.')[0]}:{h}", **k})
closes = lambda: [c for c in calls if c[1] == 'close']
m.use(m.C.state, fake, lambda: {'own'}, lambda: KEEP, lambda: LIM)
m.shells = lambda pid: pid == 6
alive = lambda sid, pid, status='idle': dict(pid=pid, start=1, sid=sid, cwd='/w', status=status, remote=False)
SCR = {'b': dict(source='screen', tail=['❯ '], draft='쓰던 글'), 'y': dict(source='screen-unavailable', tail=['❯ '])}
CONN = {**{h: True for h in 'abcefghw'}, 'd.1': False, 'd.2': True}
LIVE = {'a': alive('sa', 1), 'b': alive('sb', 2), 'c': alive('sc', 3, 'busy'), 'e': alive('se', 5), 'g': alive('다른 대화', 7), 'h': alive('sh', 6)}
m.live = lambda: {f"{h.split('.')[0]}:{h}": v for h, v in LIVE.items()}
o = dict(used=T - 9 * D, out=T - 9 * D, at=T - 9 * D)
FACTS = [R('a', pid=1, **o), R('b', pid=2, **o), R('c', pid=3, **o), R('d.1', **OFF, **o), R('e', pid=5, **o), R('f', used=T, out=T),
         R('w', **OFF, **o), R('h', pid=6, **o), R('g', pid=7, **o)]
m.facts = lambda now=None: FACTS
check('목록만 볼 때는 아무것도 닫지 않음', len(m.plan()) == 8 and not closes(), calls)
r = m.run()
check('쓰다 만 글 · 그새 일 시작 · 그새 깨어남 · 뒤에서 도는 명령 · 대화가 바뀜 · 닫기 실패는 남김', r['closed'] == 2 and len(r['held']) == 6 and r['left'] == 0 and {c[3] for c in closes()} == {'a', 'd.1', 'e'}, (r, closes()))
check('닫는 순간에는 이미 기록이 있음(기록 먼저)', [n for _, n in NOTED][:3] == [1, 2, 3], NOTED)
check('칸이 하나면 탭째, 나눠 쓰는 탭은 그 칸만 닫음', ('terminal', 'close', '--terminal', 'a', '--tab') in calls and ('terminal', 'close', '--terminal', 'd.1') in calls, closes())
log = [d for d, _ in m.closed()]
check('닫기 전에 번호를 적고, 실패하면 실패 줄을 더함', sorted(x['sid'] for x in log) == ['sa', 'sd.1', 'se', 'se'] and '닫기 실패' in [x['why'] for x in log if x['sid'] == 'se'][-1], log)
if not m.WIN:
    check('기록 파일은 나만 읽음', os.stat(m._p('closed-tabs.jsonl')).st_mode & 0o077 == 0 and os.stat(m._sids()).st_mode & 0o077 == 0)
def left_open(name, undo):
    calls.clear()
    FACTS[:] = [R('a', pid=1, **o)]
    r = m.run()
    check(name, r['closed'] == 0 and len(r['held']) == 1 and not closes(), (r, closes()))
    undo()


LOOK.append(1)
left_open('고른 뒤에 그 워크트리를 열어 보면 닫지 않음', LOOK.clear)
OUT['a'] = T - 5
left_open('고른 뒤에 화면이 바뀌었으면 닫지 않음', OUT.clear)
CONN['t'], REC['t'] = True, dict(recordedPaneKey='a:a')
left_open('같은 자리에 둘이 잡히면 닫지 않음', REC.clear)
REC['t'] = dict(recordedPaneKey='a:t')
calls.clear()
check('화면에서 떨어진 칸이 있는 탭은 탭째 닫지 않음', m.run()['closed'] == 1 and closes() == [('terminal', 'close', '--terminal', 'a')], closes())
REC.clear()
CONN.pop('t')
calls.clear()
FACTS = [R('a', pid=1, sid='x', at=T - 3 * D, out=T - 3 * D), R('y', pid=9, sid='x', at=T - 2 * D, out=T - 2 * D)]
CONN['y'] = True
LIVE = {'a': alive('x', 1), 'y': alive('x', 9)}
r = m.run()
check('겹침: 남길 탭이 안 읽히면 닫지 않음', r['closed'] == 0 and len(r['held']) == 1 and not closes(), r)
SCR['y'] = dict(source='screen', tail=[' This session belongs to another account', ' ❯ 1. Exit Claude Code'])
r = m.run()
check('겹침: 남길 탭이 창에 걸려 있으면 닫지 않음', r['closed'] == 0 and len(r['held']) == 1 and not closes(), r)
SCR.pop('y')
LIVE = {'a': alive('x', 1)}
r = m.run()
check('겹침: 남길 탭의 대화가 그새 끝났으면 닫지 않음', r['closed'] == 0 and len(r['held']) == 1 and not closes(), r)
LIVE = {'a': alive('x', 1), 'y': alive('x', 9)}
r = m.run()
check('겹침: 남길 탭이 살아 있으면 나머지를 닫음', r['closed'] == 1 and [c[3] for c in closes()] == ['a'], (r, calls))
LIVE = {}
CONN = {f'z{i}': False for i in range(40)}
FACTS = [R(f'z{i}', **OFF, **o) for i in range(40)]
r = m.run()
check('하룻밤 30개까지, 나머지는 다음 날', r['closed'] == 30 and r['left'] == 10, r)
_mx, m.MAX_S = m.MAX_S, -1
r = m.run()
check('시간 상한을 넘기면 더 닫지 않고 남김', r['closed'] == 0 and r['left'] == 40, r)
m.MAX_S = _mx
KEEP.add(('가', '나'))
check('빼는 목록에 적은 곳은 닫지 않음', m.run()['closed'] == 0)
KEEP.clear()


def stops(f):
    """Stop 으로 끝나고 하나도 안 닫았으면 그 까닭"""
    n = len(closes())
    try:
        f()
    except m.Stop as e:
        return len(closes()) == n and str(e)
    return False


# 6-1) 설정을 못 읽거나 이름이 안 맞으면 하나도 닫지 않음
KEEP.add(('가', '없는 워크트리'))
check('빼는 목록의 워크트리 이름이 Orca 에 없으면 그 프로젝트를 통째로 둠(이름을 바꾼 것일 수 있음)', m.run()['closed'] == 0)
KEEP.clear()
KEEP.add(('이름이 바뀐 프로젝트', '*'))
check('빼는 목록의 프로젝트 이름이 Orca 에 없으면 하나도 안 닫음', '이름이 바뀐 프로젝트' in (stops(m.run) or '') and stops(m.plan) and stops(lambda: m.night('2026-12-31', '2027-01-01')))
KEEP.clear()
nfd = lambda s: m.unicodedata.normalize('NFD', s)
WTS[0] = (nfd('가'), nfd('나'))
KEEP.add(('가', '나'))
FACTS = [dict(r, repo=nfd('가'), ws=nfd('나')) for r in FACTS]
check('빼는 목록: 자모가 풀린 이름(맥 폴더)도 같은 이름으로 봄', m.run()['closed'] == 0)
WTS[0] = ('가', '나')
KEEP.clear()
FACTS = [dict(r, repo='가', ws='나') for r in FACTS]


def broken(why):
    def f():
        raise m.Stop(why)
    return f


good = m.C
m.use(good.state, good.orca, good.own, broken('목록을 못 읽음'), good.lim)
check('빼는 목록을 못 읽으면 하나도 안 닫음', stops(m.run) == '목록을 못 읽음' and stops(lambda: m.night('2026-12-31', '2027-01-01')))
m.use(good.state, good.orca, good.own, good.keep, broken('기준을 못 읽음'))
check('기준 파일을 못 읽으면 하나도 안 닫음', stops(m.run) == '기준을 못 읽음' and stops(lambda: m.night('2026-12-31', '2027-01-01')))
m.use(good.state, good.orca, good.own, good.keep, good.lim)
_note, m.note = m.note, lambda *a: (_ for _ in ()).throw(OSError('디스크가 꽉 참'))
n0 = len(closes())
try:
    m.run()
    check('기록을 못 적으면 닫지 않음', False)
except OSError:
    check('기록을 못 적으면 닫지 않음', len(closes()) == n0)
m.note = _note

# 7) 처음 알림: 첫날은 알리기만, 다음 날부터 말없이 닫음
calls.clear()
msg, res = m.night(None, '2027-01-01')
check('첫날: 닫지 않고 목록을 보여 줌(20개까지, 나머지는 수만)', msg and msg.startswith('[탭 정리] ') and '40개' in msg and '\n- 가 › 나 「z0」: 7일 넘게 안 쓴 탭, 마지막 말 ' in msg
      and len(msg.splitlines()) == 22 and '그 밖에 20개' in msg and not closes(), (msg, res))
check('목록을 보여 준 적이 없으면 며칠이 지나도 닫지 않고 다시 목록만', m.night(None, '2027-01-05')[0] == msg and not closes())
check('보여 준 날 다시 불러도 닫지 않음', m.night('2027-01-01', '2027-01-01') == (None, {'closed': 0}) and not closes())
msg, res = m.night('2027-01-01', '2027-01-02')
check('다음 날부터 말없이 닫음', msg is None and res['closed'] == 30 and len(closes()) == 30, res)
FACTS = []
check('닫을 것이 없는 날은 알리지 않음', m.night(None, '2027-01-01') == (None, {'closed': 0}))
LIM['tidy'] = 0
check('끄면 아무것도 안 함', m.night('2027-01-01', '2027-01-03') == (None, {'off': True}))
LIM['tidy'] = 1

# 8) 연 때(since): 한 시간마다 적는 record() 를 흉내 낸 시계로 돌려 봄
_live, _time, now = m.live, m.time, [0]
m.time = types.SimpleNamespace(**{k: getattr(_time, k) for k in ('strftime', 'localtime', 'monotonic', 'sleep')}, time=lambda: now[0])


def ages(days, tabs, every=H):
    """tabs(시각) → {탭: (대화, 뜬 시각)} 을 days 일 동안 한 시간마다 적고, 끝에 탭마다 연 지 며칠로 보는지"""
    m._save(m._sids(), {})
    for i in range(int(days * D / every) + 1):
        now[0] = T + i * every
        L = {k: dict(pid=1, start=st * 1000, sid=sid, cwd='/w', status='idle', remote=False) for k, (sid, st) in tabs(now[0]).items()}
        m.live = lambda: L
        m.record()
    s = m._load(m._sids(), {})
    return {k: round((now[0] - s[k]['since']) / D, 1) for k in L}


boot = lambda t: T + (t - T) // D * D       # 날마다 같은 때에 모든 탭이 새로 뜸
check('연 때: 날마다 새로 뜨는 탭도 처음 연 때를 이음(계정 바꾸기 · PC 껐다 켜기)', ages(9, lambda t: {'a': ('s1', boot(t))}) == {'a': 9.0})
check('연 때: 새로 뜨며 자리가 바뀌어도 이음', ages(9, lambda t: {f'a{(t - T) // D}': ('s1', boot(t))}) == {'a9': 9.0})
check('연 때: 켜 둔 대화를 다른 탭에 하나 더 열면 그 탭은 연 때부터', ages(9, lambda t: {'a': ('s1', T), **({'b': ('s1', T + 8 * D)} if t >= T + 8 * D else {})}) == {'a': 9.0, 'b': 1.0})
check('연 때: 꺼져 있던 탭을 다시 열면 그때부터', ages(9, lambda t: {'z': ('s0', T), **({} if T + 2 * D < t < T + 8 * D else {'a': ('s1', T if t < T + 8 * D else T + 8 * D)})})['a'] == 1.0)
check('연 때: 같은 탭에서 다른 대화를 열면(/clear · /resume) 프로세스가 오래됐어도 그때부터', ages(9, lambda t: {'a': ('s1' if t < T + 8 * D else 's2', T)}) == {'a': 1.0})
m._save(m._sids(), {'a': dict(sid='s1', seen=T, since=T - 5 * D), 'b': dict(sid='s2', seen=T, since=T - 5 * D)})
m.forget('a')
check('닫은 탭의 줄은 지움(바로 다시 열면 새로 연 것)', list(m._load(m._sids(), {})) == ['b'])
m.live, m.time = _live, _time

# 9) 다시 여는 명령
d = dict(cwd="/a b/it's", sid='u-1')
check('다시 여는 명령: 맥은 셸 따옴표, 윈도우는 PowerShell 5.1 문법', m.reopen(d, False) == "cd '/a b/it'\"'\"'s' && claude --resume u-1"
      and m.reopen(d, True) == "Set-Location -LiteralPath '/a b/it''s'; claude --resume u-1", (m.reopen(d, False), m.reopen(d, True)))
shutil.rmtree(tmp, ignore_errors=True)
print(f'합계 통과 {ok} · 실패 {bad}')
sys.exit(bool(bad))
