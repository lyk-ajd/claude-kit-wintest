"""mem-care.py 시험(맥 · 윈도우 공통). Orca 를 부르지 않고 가짜 목록으로 재울 곳 고르기 · 하루 한 번 · 알림 판단을 보고,
이 플랫폼의 실제 측정과 명령줄(--quiet 끝 코드)을 본다.
  python test_mem_care.py
끝 코드: 0 통과, 1 실패."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8')
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), 'mem-care.py')
TMP = tempfile.mkdtemp(prefix='memcare-test-')
os.environ['MEMCARE_STATE'] = TMP
os.environ['ORCA_BIN'] = os.path.join(TMP, 'no-orca')   # 진짜 Orca 에 닿지 않게: 탭 정리가 붙은 뒤로 poll() 을 그냥 부르면 진짜 탭이 닫힌다
sp = importlib.util.spec_from_file_location('memcare', SCRIPT)
mc = importlib.util.module_from_spec(sp)
sp.loader.exec_module(mc)


def no_orca(*a, **k):
    raise RuntimeError('시험에서 진짜 Orca 를 부름: ' + ' '.join(map(str, a)))


real_orca, mc._orca = mc._orca, no_orca
real_sleep_one = mc.sleep_one
mc.tab_tidy.live = lambda: {}

fails = []
passes = []


def check(label, ok, detail=''):
    print(('통과 ' if ok else '실패 ') + label + (': ' + str(detail) if detail else ''))
    (passes if ok else fails).append(label)


def reset():
    for f in os.listdir(TMP):
        os.remove(os.path.join(TMP, f))


H = 3600000
NOW = 1_800_000_000_000
REPO = mc.REPO
OWN = 'own-repo'
mc.own_repo_ids = lambda: {OWN}
AG = [
    dict(worktreeId=f'{OWN}::{REPO}', repo='지휘자', workspace='main', state='done', updatedAt=NOW - 100 * H),             # 지휘자 프로젝트 main
    dict(worktreeId=f'{OWN}::/w/aide', repo='지휘자', workspace='당번', state='done', updatedAt=NOW - 100 * H),           # 지휘자 프로젝트 조수
    dict(worktreeId='r1::/w/a', repo='앱', workspace='a', state='done', updatedAt=NOW - 30 * H),                         # 재움
    dict(worktreeId='r1::/w/b', repo='앱', workspace='b', state='done', updatedAt=NOW - 30 * H),                         # 세션 하나가 일하는 중
    dict(worktreeId='r1::/w/b', repo='앱', workspace='b', state='working', updatedAt=NOW - 30 * H),
    dict(worktreeId='r1::/w/c', repo='앱', workspace='c', state='done', updatedAt=NOW - 5 * H),                          # 덜 쉼
    dict(worktreeId='r1::/w/d', repo='앱', workspace='d', state='done', updatedAt=NOW - 50 * H),                         # 빼는 목록(정확히)
    dict(worktreeId='r2::/w/e', repo='운영', workspace='e', state='done', updatedAt=NOW - 50 * H),                       # 빼는 목록(프로젝트 전체)
    dict(worktreeId='r1::/w/f', repo='앱', workspace='f', state='done', updatedAt=NOW - 40 * H),                         # 이미 재움, 갱신 없음
    dict(worktreeId='r1::/w/g', repo='앱', workspace='g', state='waiting', updatedAt=NOW - 90 * H),                      # 묻는 중
]
mc.agents = lambda: AG

# 1) 재울 곳 고르기
reset()
with open(mc.KEEP, 'w', encoding='utf8') as f:
    f.write('# 빼는 곳\n앱|d   # 사용자와 이어서 이야기할 세션\n운영|*\n')
got = mc.candidates(now_ms=NOW, slept={'r1::/w/f': NOW - 40 * H})
names = sorted(x[1] for x in got)
check('재울 곳은 24시간 넘게 쉬고 모두 done 이며 빼는 곳이 아닌 것만', names == ['앱 › a'], names)
check('지휘자 프로젝트(저장소 id · 자기 폴더)는 늘 뺌', not any('지휘자' in n for n in names))
check('쉰 시간 반올림', got and got[0][2] == 30, got)
lim = dict(mc.DEFAULTS, idle_h=4)
names4 = sorted(x[1] for x in mc.candidates(now_ms=NOW, slept={}, lim=lim))
check('기준 시간을 4로 낮추면 덜 쉰 곳과 이미 재운 곳도 들어옴(빼는 곳 · 일하는 곳 · 묻는 곳은 그대로 뺌)', names4 == ['앱 › a', '앱 › c', '앱 › f'], names4)

# 2) 지휘자 프로젝트를 못 찾으면 재우지 않음
saved = mc.own_repo_ids
mc.own_repo_ids = lambda: set()
calls = []
mc.sleep_one = lambda w: calls.append(w) or True
r = mc.run_sleep()
check('지휘자 프로젝트를 못 찾으면 아무것도 안 재움', r is None and calls == [], (r, calls))
log = open(mc.LOG, encoding='utf8').read()
check('못 찾은 까닭을 기록에 남김', '못 찾음' in log, log[-120:])
mc.own_repo_ids = saved

# 3) 재우기 결과 기록: 성공만 다시 안 부를 목록에
reset()
with open(mc.KEEP, 'w', encoding='utf8') as f:
    f.write('앱|d\n운영|*\n')
mc.time.sleep = lambda s: None
real_now = time.time()
for a in AG:
    a['updatedAt'] = a['updatedAt'] - NOW + int(real_now * 1000)
mc.sleep_one = lambda w: w != 'r1::/w/f'
r = mc.run_sleep()
st = mc._load(mc.ST, {})
check('재운 곳 · 실패한 곳을 나눠 돌려줌', r == (['앱 › a'], ['앱 › f']), r)
check('성공한 곳만 다시 안 부를 목록에', set(st.get('slept', {})) == {'r1::/w/a'}, st.get('slept'))
r2 = mc.run_sleep()
check('갱신 없는 곳은 다음 날 다시 부르지 않고 실패한 곳은 다시 시도', r2 == ([], ['앱 › f']), r2)

# 4) 하루 한 번: 04시 전에는 안 재우고, 04시 뒤 첫 확인에 한 번
reset()
n = []
mc.run_sleep = lambda dry=False: n.append(1)
mc.measure = lambda: {}


def at(h, day=10):
    return time.mktime((2026, 12, day, h, 30, 0, 0, 0, -1))


mc.poll(at(3))
check('04시 전에는 재우지 않음', n == [], n)
mc.poll(at(9))
check('04시에 PC 가 꺼져 있었어도 그날 첫 확인 때 한 번', n == [1], n)
mc.poll(at(15))
check('같은 날 두 번째는 안 함', n == [1], n)
mc.poll(at(5, day=11))
check('다음 날 다시 한 번', n == [1, 1], n)

# 4-1) 새벽 탭 정리: 재우기 앞에 한 번, 알릴 줄은 그대로 돌려주고, 실패해도 재우기 · 측정은 간다
reset()
n, days = [], []


def night(told, today):
    n.append('tidy')
    days.append((told, today))
    return ('[탭 정리] 처음' if not told else None), {'closed': 0}


mc.run_sleep = lambda dry=False: n.append('sleep')
kept = mc.tab_tidy.night, mc.tab_tidy.record
mc.tab_tidy.night, mc.tab_tidy.record = night, lambda: n.append('record')
got = mc.poll(at(5))
check('탭 정리는 재우기 앞에, 처음 알릴 줄을 돌려줌', n == ['tidy', 'sleep', 'record'] and got == '[탭 정리] 처음', (n, got))
check('화면에 나왔다고 적기 전에는 다음 확인 때 다시 돌려줌(그새 꺼져도 목록을 놓치지 않게)', mc.poll(at(5) + 300) == '[탭 정리] 처음' and not mc._load(mc.ST, {}).get('tidy_told') and n[3:] == [], n)
mc.said('2026-12-10')
check('같은 날 다시 부르지 않고, 탭의 대화 번호는 한 시간마다 적음', mc.poll(at(5) + 600) is None and mc.poll(at(7)) is None and n[3:] == ['record'], n)
check('다음 날은 알린 날을 넘겨 부름', mc.poll(at(5, day=11)) is None and days == [(None, '2026-12-10'), ('2026-12-10', '2026-12-11')], days)
mc.tab_tidy.night = mc.tab_tidy.record = lambda *a: 1 / 0
n.clear()
check('탭 정리가 실패해도 재우기 · 측정은 그대로', mc.poll(at(5, day=12)) is None and n == ['sleep'] and mc._load(mc.ST, {}).get('measured') == at(5, day=12), n)
check('실패는 기록에 남고 처음 알린 날은 그대로', 'division' in open(mc.LOG, encoding='utf8').read() and mc._load(mc.ST, {}).get('tidy_told') == '2026-12-10')
mc.tab_tidy.night, mc.tab_tidy.record = kept
saved_bin = os.environ.pop('ORCA_BIN')
for name, f in (('닫기', lambda: real_orca('terminal', 'close', '--terminal', 'x')), ('읽기', lambda: real_orca('agent', 'list')), ('재우기', lambda: real_sleep_one('w'))):
    try:
        f()
        check(f'시험 중에 어느 Orca 인지 안 줬으면 {name}도 바로 끝냄', False)
    except SystemExit as e:
        check(f'시험 중에 어느 Orca 인지 안 줬으면 {name}도 바로 끝냄', '시험 중' in str(e), e)
os.environ['ORCA_BIN'] = saved_bin
mc.run_sleep = lambda dry=False: None

# 4-2) 빼는 목록 · 기준 파일: 못 읽으면 하나도 닫지 않고 한 번 알림
Stop = mc.tab_tidy.Stop


def put(path, s):
    with open(path, 'wb') as f:
        f.write(s if isinstance(s, bytes) else s.encode('utf-8'))


def why(f):
    try:
        return ('됨', f())
    except Stop as e:
        return ('멈춤', str(e))


reset()
check('빼는 목록 파일이 없음: 아직 목록을 보여 준 적이 없으면 빈 목록', why(mc.keep_strict) == ('됨', set()))
mc._save(mc.ST, {'tidy_told': '2026-12-10'})
check('빼는 목록 파일이 없음: 그 뒤에는 멈춤', why(mc.keep_strict)[0] == '멈춤' and mc.keep_list() == set())
for name, s in (('통째로 빔', ''), ('다른 인코딩', '앱|d'.encode('cp949')), ('막대가 없는 줄', '# 머리글\n앱\n'), ('프로젝트만 있는 줄', '앱|\n'), ('워크트리만 있는 줄', '|d\n')):
    put(mc.KEEP, s)
    check(f'빼는 목록: {name}이면 멈춤', why(mc.keep_strict)[0] == '멈춤', why(mc.keep_strict))
put(mc.KEEP, '\ufeff앱|d # 까닭\r\n\r\n  # 메모\r\n운영 | *\r\n')
check('빼는 목록: BOM · CRLF · 빈 줄 · 메모는 읽음', why(mc.keep_strict) == ('됨', {('앱', 'd'), ('운영', '*')}), why(mc.keep_strict))
put(mc.KEEP, mc.KEEP_HEAD)
check('빼는 목록: 처음 만들어 두는 머리글만 있으면 뺄 곳이 없는 것', why(mc.keep_strict) == ('됨', set()))
tl = lambda: why(mc.tidy_limits)
check('기준 파일이 없으면 기본값', tl() == ('됨', {k: v for k, v in mc.DEFAULTS.items() if k.startswith('tidy')}))
for name, s in (('깨진 JSON', '{"tidy": 0'), ('묶음이 아님', '[1]'), ('글자 값', '{"tidy": "off"}'), ('0일', '{"tidy_old_d": 0}'), ('모르는 이름', '{"tidy_off": 1}'), ('NaN', '{"tidy_old_d": NaN}'), ('null', '{"tidy": null}')):
    put(mc.LIM, s)
    check(f'기준 파일: {name}이면 멈춤', tl()[0] == '멈춤', tl())
put(mc.LIM, '{"tidy": false, "tidy_old_d": 14, "free_min": 15}')
check('기준 파일: false 도 끔으로 읽고, 다른 기준은 그대로', tl()[0] == '됨' and not tl()[1]['tidy'] and tl()[1]['tidy_old_d'] == 14 and mc.limits()['free_min'] == 15, tl())

calls = []
W = dict(worktreeId='r1::/w/a', repo='앱', displayName='a', isActive=False)
t_old = time.time() - 9 * 86400


def fake_orca(*a, **k):
    calls.append(a)
    return {('terminal', 'list'): {'terminals': [dict(handle='h', tabId='t', leafId='l', worktreeId='r1::/w/a', worktreePath='/w/a', title='옛 탭', connected=False, lastOutputAt=t_old * 1000)]},
            ('agent', 'list'): {'agents': []}, ('worktree', 'ps'): {'worktrees': [W]}, ('terminal', 'close'): {}}[a[:2]]


closed = lambda: sum(a[1] == 'close' for a in calls)


def dawn(day):
    """새벽 확인 한 번과, 글이 화면에 나온 뒤 적기까지(당번이 부르는 순서 그대로)"""
    msg = mc.poll(at(5, day=day))
    mc.said(f'2026-12-{day:02d}')
    return msg


mc._orca = fake_orca
kept_tail, mc.tab_tidy.tail_info = mc.tab_tidy.tail_info, lambda sid, now, size=0: (t_old, None, False)


def start(**st):
    reset()
    calls.clear()
    mc._save(mc.ST, st)
    mc._save(os.path.join(TMP, 'tab-sids.json'), {'t:l': {'sid': 's-1', 'seen': int(time.time())}})


start()
msg = mc.poll(at(5))
check('목록이 화면에 나오기 전에 꺼졌으면 다음 새벽에도 닫지 않고 다시 보여 줌', mc.poll(at(5, day=11)) == msg and closed() == 0, calls)
start()
msg = dawn(10)
check('처음 켠 컴퓨터: 첫날은 닫지 않고 목록을 보여 주고, 빼는 목록 파일을 만들어 둠', closed() == 0 and '앱 › a 「옛 탭」' in (msg or '') and open(mc.KEEP, encoding='utf-8').read() == mc.KEEP_HEAD, (msg, calls))
check('다음 날: 닫고, 기록이 남음', dawn(11) is None and closed() == 1 and [d['sid'] for d, _ in mc.tab_tidy.closed()] == ['s-1'], calls)
start(tidy_told='2026-12-09')
check('못 읽었다는 알림도 화면에 나온 뒤에만 알린 것으로 침', mc.poll(at(5)) == mc.poll(at(5) + 600) != None and 'tidy_stop' not in mc._load(mc.ST, {}))
start(tidy_told='2026-12-09')
msg = dawn(10)
check('빼는 목록 파일이 없어진 날: 하나도 닫지 않고 알림', closed() == 0 and (msg or '').startswith('[탭 정리] 빼는 목록 파일이 없어졌어요') and '하나도 닫지 않' in msg, (msg, calls))
check('같은 까닭은 다음 날 다시 알리지 않고, 여전히 안 닫음', dawn(11) is None and closed() == 0)
put(mc.KEEP, '운영|*\n')
msg = dawn(12)
check('빼는 목록의 프로젝트 이름이 Orca 에 없는 날: 하나도 닫지 않고 알림', closed() == 0 and '「운영」' in (msg or ''), (msg, calls))
put(mc.KEEP, '앱|*\n')
check('고치면 다시 돌고, 빼 둔 곳은 그대로', dawn(13) is None and closed() == 0 and 'tidy_stop' not in mc._load(mc.ST, {}))
put(mc.LIM, '{"tidy": 0')
msg = dawn(14)
check('기준 파일이 깨진 날: 하나도 닫지 않고 알림', closed() == 0 and '기준 파일' in (msg or ''), (msg, calls))
os.remove(mc.LIM)
put(mc.KEEP, mc.KEEP_HEAD)
check('머리글만 있으면 뺄 곳이 없는 것으로 보고 닫음', dawn(15) is None and closed() == 1, calls)
mc._orca, mc.tab_tidy.tail_info = no_orca, kept_tail

# 5) 알림 판단(맥 · 윈도우 기준 모두, 플랫폼과 상관없이)
L = dict(mc.DEFAULTS)
st = {}
r1 = mc.judge({'free_pct': 15}, st, L, win=False)
r2 = mc.judge({'free_pct': 12}, st, L, win=False)
check('맥: 여유 20% 밑 한 번은 조용', r1 == ([], []), r1)
check('맥: 두 번 이어지면 재시작 권유', len(r2[0]) == 1 and '두 시간' in r2[0][0], r2)
r3 = mc.judge({'free_pct': 50}, st, L, win=False)
check('맥: 여유가 돌아오면 이어짐을 끊음', st['low_run'] == 0 and r3 == ([], []), (st, r3))
r4 = mc.judge({'free_pct': 50, 'swap_gb': 21, 'fseventsd_gb': 13}, {}, L, win=False)
check('맥: 스왑 · fseventsd 넘으면 바로', len(r4[0]) == 2, r4)
st = {}
mc.judge({'avail_pct': 8}, st, L, win=True)
w2 = mc.judge({'avail_pct': 7, 'commit_pct': 95, 'total_gb': 32, 'vmmem_gb': 12}, st, L, win=True)
check('윈도우: 사용 가능 10% 밑 두 번 + 커밋 90% 넘음은 재시작 까닭 둘', len(w2[0]) == 2, w2)
check('윈도우: vmmem 이 메모리 25% 넘으면 WSL 끄기 까닭', len(w2[1]) == 1 and 'vmmem' in w2[1][0], w2)
w3 = mc.judge({'avail_pct': 40, 'commit_pct': 60, 'total_gb': 32, 'vmmem_gb': 6}, {}, L, win=True)
check('윈도우: 기준 안이면 조용', w3 == ([], []), w3)
w4 = mc.judge({'avail_pct': 40, 'commit_pct': 60, 'total_gb': 0, 'vmmem_gb': 6}, {}, L, win=True)
check('윈도우: 전체 메모리를 못 읽으면 vmmem 판단 안 함', w4 == ([], []), w4)

# 6) 알림 글과 하루 한 번
reset()
mc.measure = lambda: ({'avail_pct': 5, 'total_gb': 16, 'commit_pct': 50, 'vmmem_gb': 0} if mc.WIN else {'free_pct': 5})
mc._save(mc.ST, {'slept_on': time.strftime('%Y-%m-%d', time.localtime(at(9))), 'low_run': 1})
m1 = mc.poll(at(9))
check('두 번째 낮은 측정에서 알림 한 줄', bool(m1) and m1.startswith('[PC 메모리] 재시작이 필요해 보여요'), m1)
m2 = mc.poll(at(11))
check('같은 날 같은 알림은 다시 안 냄', m2 is None, m2)
m3 = mc.poll(at(10, day=11))
check('다음 날은 다시 냄', bool(m3), m3)
check('한 시간 안 다시 부르면 재지 않음', mc.poll(at(10, day=11) + 600) is None)
reset()
mc.WIN = True
mc.measure = lambda: {'avail_pct': 50, 'total_gb': 16, 'commit_pct': 50, 'vmmem_gb': 6}
mc._save(mc.ST, {'slept_on': time.strftime('%Y-%m-%d', time.localtime(at(9)))})
m4 = mc.poll(at(9))
check('윈도우: vmmem 만 크면 재시작 대신 wsl --shutdown 안내', bool(m4) and 'wsl --shutdown' in m4 and '재시작이 필요' not in m4, m4)
mc.WIN = mc.orca_paths.is_windows()

# 7) 기준 바꾸기 파일
reset()
with open(mc.LIM, 'w', encoding='utf8') as f:
    json.dump({'free_min': 30, 'idle_h': 'x', 'nope': 1, 'commit_max': True}, f)
L2 = mc.limits()
check('기준 파일: 숫자인 아는 이름만 받음', L2['free_min'] == 30 and L2['idle_h'] == 24 and 'nope' not in L2 and L2['commit_max'] == 90, L2)

# 8) 이 플랫폼의 실제 측정
sp2 = importlib.util.spec_from_file_location('memcare2', SCRIPT)
real = importlib.util.module_from_spec(sp2)
sp2.loader.exec_module(real)
t0 = time.time()
m = real.measure()
keys = ['total_gb', 'avail_pct', 'commit_pct', 'claude_gb', 'vmmem_gb'] if real.WIN else ['free_pct', 'swap_gb', 'fseventsd_gb', 'claude_gb']
check(f'실제 측정에 {", ".join(keys)} 이 모두 있음({round(time.time() - t0, 1)}초)', all(k in m for k in keys), m)
if real.WIN:
    check('윈도우 측정 값이 말이 됨', 0 < m.get('avail_pct', -1) <= 100 and 0 < m.get('commit_pct', -1) <= 100 and m.get('total_gb', 0) > 0, m)

# 9) 명령줄: --quiet 는 알릴 것이 없으면 아무것도 안 찍고 0, 있으면 한 줄과 2
env = dict(os.environ, MEMCARE_STATE=TMP, ORCA_BIN='no-such-orca')
reset()
real._save(real.ST, {'slept_on': time.strftime('%Y-%m-%d'), 'measured': time.time()})
p = subprocess.run([sys.executable, '-I', SCRIPT, '--quiet'], capture_output=True, text=True, encoding='utf8', env=env)
check('--quiet: 알릴 것 없으면 조용히 0', p.returncode == 0 and p.stdout.strip() == '', (p.returncode, p.stdout, p.stderr[-300:]))
reset()
real._save(real.ST, {'slept_on': time.strftime('%Y-%m-%d'), 'low_run': 1})
with open(real.LIM, 'w', encoding='utf8') as f:
    json.dump({'free_min': 101, 'avail_min': 101}, f)
p = subprocess.run([sys.executable, '-I', SCRIPT, '--quiet'], capture_output=True, text=True, encoding='utf8', env=env)
check('--quiet: 실제 측정이 기준 밑이면 한 줄 찍고 2', p.returncode == 2 and p.stdout.startswith('[PC 메모리]'), (p.returncode, p.stdout, p.stderr[-300:]))
reset()
p = subprocess.run([sys.executable, '-I', SCRIPT, '--dry'], capture_output=True, text=True, encoding='utf8', env=env)
check('--dry: Orca 가 없어도 측정은 찍고 재울 곳은 못 셈이라고 말함', p.returncode == 0 and '지금 측정' in p.stdout and '못 셈' in p.stdout, (p.returncode, p.stdout[-300:], p.stderr[-300:]))


def _wt_repo(prefix):
    """git 저장소(main) 하나와 그 워크트리 하나를 임시로 만든다. 못 만들면 None(git 없음)."""
    base = tempfile.mkdtemp(prefix=prefix)
    m, w = os.path.join(base, 'main'), os.path.join(base, 'duty')
    g = ['git', '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'init.defaultBranch=main']
    try:
        os.makedirs(m)
        open(os.path.join(m, 'a.txt'), 'w').close()
        for c in (['init', '-q', m], ['-C', m, 'add', 'a.txt'], ['-C', m, 'commit', '-qm', 'a'], ['-C', m, 'worktree', 'add', '-q', w]):
            subprocess.run(g + c, check=True, capture_output=True, stdin=subprocess.DEVNULL)
    except Exception:
        return None
    return m, w

# 당번은 자기 워크트리에서 돈다: 워크트리 사본도 지휘자 저장소 · 빼는 목록은 main 기준이어야 함(Orca 목록 · 지휘자가 적은 sleep-keep)
import shutil
r = _wt_repo('memcare-wt-')
if r:
    m, w = r
    dst = os.path.join(w, '.claude', 'conductor')
    os.makedirs(os.path.join(dst, 'lib'))
    shutil.copy(SCRIPT, dst)
    for f in ('orca_paths.py', 'winproc.py', 'tab_tidy.py'):
        shutil.copy(os.path.join(HERE, f), os.path.join(dst, 'lib'))
    code = ('import importlib.util,sys;s=importlib.util.spec_from_file_location("m",sys.argv[1]);x=importlib.util.module_from_spec(s);'
            's.loader.exec_module(x);print(x.REPO);print(x.KEEP)')
    env2 = {k: v for k, v in os.environ.items() if k != 'MEMCARE_STATE'}
    p = subprocess.run([sys.executable, '-I', '-c', code, os.path.join(dst, 'mem-care.py')], capture_output=True, text=True, encoding='utf-8', env=env2)
    lines = p.stdout.splitlines()
    same = lambda a, b: os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))
    ok = p.returncode == 0 and len(lines) == 2 and same(lines[0], m) and same(lines[1], os.path.join(m, '.claude', 'conductor', 'state', 'sleep-keep.txt'))
    check('워크트리(당번)에서 돌려도 지휘자 저장소 · sleep-keep 은 main 기준', ok, (p.returncode, lines, p.stderr[-300:]))
else:
    print('못 봄 워크트리 시험: git 이 없음')

print(f'합계 통과 {len(passes)} · 실패 {len(fails)}' + (' (' + ', '.join(fails) + ')' if fails else ''))
sys.exit(1 if fails else 0)
