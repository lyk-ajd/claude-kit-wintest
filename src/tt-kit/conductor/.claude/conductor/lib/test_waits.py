"""waits.py 시험(맥 · 윈도우 공통). 진짜 gh 를 부르지 않고 gh 값을 흉내 내어 넣기 · 막기 · 알리기 · 다시 안 알리기 ·
연속 실패 · 기한 지남을 보고, 명령줄(poll 끝 코드, 한글 출력)을 본다.
  python test_waits.py
끝 코드: 0 통과, 1 실패."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import time
import types

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8')
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), 'waits.py')
TMP = tempfile.mkdtemp(prefix='waits-test-')
os.environ['WAITS_STATE'] = TMP
sp = importlib.util.spec_from_file_location('waits', SCRIPT)
wt = importlib.util.module_from_spec(sp)
sp.loader.exec_module(wt)

fails, passes = [], []


def check(label, ok, detail=''):
    print(('통과 ' if ok else '실패 ') + label + (': ' + str(detail) if detail else ''))
    (passes if ok else fails).append(label)


class R:
    def __init__(self, rc, out, err=''):
        self.returncode, self.stdout, self.stderr = rc, out, err


ANSWER = {'v': (0, '"pending"\n')}
CALLS = []


def fake_run(cmd, **kw):
    CALLS.append((cmd, kw))
    rc, out = ANSWER['v']
    return R(rc, out if rc == 0 else '', '' if rc == 0 else out)


wt.subprocess = types.SimpleNamespace(run=fake_run, DEVNULL=subprocess.DEVNULL)  # 이 시험의 subprocess 는 그대로 둠
GH = ['gh', 'api', 'repos/o/r/pulls/1', '--jq', '.state']
LATER = time.strftime('%Y-%m-%dT%H:%M', time.localtime(time.time() + 86400))
PAST = time.strftime('%Y-%m-%dT%H:%M', time.localtime(time.time() - 600))


def add(idv, until=LATER, cmd=GH, extra=()):
    try:
        wt.main(['add', '--id', idv, '--what', '시험 ' + idv, '--until', until, '--done', 'approved,merged', '--fail', 'denied', *extra, '--', *cmd])
        return None
    except SystemExit as e:
        return str(e)


# 1) 넣기 막기
check('쓰기 옵션(-X POST)은 안 받음', 'gh 읽기' in (add('w', cmd=['gh', 'api', '-X', 'POST', 'x']) or ''))
check('--method=PATCH 도 안 받음', 'gh 읽기' in (add('w', cmd=['gh', 'api', '--method=PATCH', 'x']) or ''))
check('gh 가 아닌 명령은 안 받음', 'gh 읽기' in (add('w', cmd=['curl', 'http://x']) or ''))
check('gh pr merge 는 안 받음', 'gh 읽기' in (add('w', cmd=['gh', 'pr', 'merge', '1']) or ''))
BAD = [['gh', 'api', 'repos/o/r/issues', '-ftitle=x'], ['gh', 'api', 'repos/o/r/issues', '--field=title=x'],
       ['gh', 'api', 'graphql', '--raw-field=query=mutation{x}'], ['gh', 'api', 'x', '--input=body.json'],
       ['gh', 'api', 'x', '-Ftitle=@secret.txt'], ['gh', 'api', 'x', '-XPOST'], ['gh', 'api', 'x', '-f', 'a=b'],
       ['gh', 'api', 'x', '-H', 'X-HTTP-Method-Override: DELETE'], ['gh', 'api', 'x', '--', '-f'],
       ['gh', 'pr', 'view', '1', '--web'], ['gh', 'pr', 'checks', '1', '--watch'],
       ['/tmp/evil/gh', 'api', 'x'], ['./gh', 'api', 'x']]
check('붙여 쓴 쓰기 옵션 · 모르는 옵션 · 경로 붙은 gh 는 안 받음(13가지)', all(not wt.safe(c) for c in BAD), [c for c in BAD if wt.safe(c)])
GOOD = [['gh', 'api', 'repos/o/r/pulls/1', '--jq', '.state'], ['gh', 'api', 'x', '--jq=.state'], ['gh', 'api', 'x', '-q.state'],
        ['gh', 'api', 'x', '-q', '.state', '--paginate'], ['gh', 'pr', 'view', '2', '-R', 'o/r', '--json', 'state,mergedAt', '--jq', '.state'],
        ['gh', 'pr', 'list', '--state', 'merged', '-L', '1', '--json', 'number'], ['gh', 'run', 'view', '9', '--json', 'conclusion', '-q', '.conclusion'],
        ['gh', 'pr', 'checks', '3', '--required', '--json', 'state']]
check('읽기 옵션(--jq · -q 붙여 씀 · --json · -R · --state · -L · --paginate · --required)은 받음', all(wt.safe(c) for c in GOOD), [c for c in GOOD if not wt.safe(c)])
check('--until 꼴이 틀리면 안 받음', 'YYYY' in (add('w', until='내일') or ''))
check('막힌 넣기는 목록에 안 남음', wt.load() == [], wt.load())

# 2) 넣기 · 아직 안 끝남
ANSWER['v'] = (0, '"pending"\n')
check('gh api 읽기는 넣음', add('pr1', extra=('--thread', '123.456')) is None)
check('gh pr view 읽기도 넣음', add('pr2', cmd=['gh', 'pr', 'view', '2', '--json', 'state', '--jq', '.state']) is None)
check('목록에 둘', [i['id'] for i in wt.load()] == ['pr1', 'pr2'])
check('아직이면 알리지 않음', wt.poll() is None)

# 3) 끝남 → 한 번만 알림
ANSWER['v'] = (0, '"approved"\n')
line = wt.poll()
check('끝 값이면 한 줄로 알림', bool(line) and line.startswith('[기다리던 일] pr1') and '끝남: approved' in line and 'rm pr1' in line, line)
check('알린 일에 「알림」 표시', bool([i for i in wt.load() if i['id'] == 'pr1' and i.get('notified')]))
line2 = wt.poll()
check('알린 일은 다시 알리지 않고 다음 일을 봄', bool(line2) and line2.startswith('[기다리던 일] pr2'), line2)
check('둘 다 알린 뒤에는 조용함', wt.poll() is None)
wt.main(['rm', 'pr1'])
wt.main(['rm', 'pr2'])
check('rm 으로 뺌', wt.load() == [])

# 4) 실패 값
add('pr3')
ANSWER['v'] = (0, 'denied\n')
line = wt.poll()
check('실패 값이면 알림', bool(line) and '실패 값: denied' in line, line)
wt.main(['rm', 'pr3'])

# 5) 기한 지남(gh 를 부르기 전에)
add('pr4', until=PAST)
CALLS.clear()
line = wt.poll()
check('기한이 지나면 알림', bool(line) and '기한' in line and '지남' in line, line)
check('기한 지난 일은 gh 를 부르지 않음', CALLS == [], len(CALLS))
wt.main(['rm', 'pr4'])

# 6) 연속 실패 12번(실패 수는 파일에 남아 부를 때마다 이어짐)
add('pr5')
ANSWER['v'] = (1, 'HTTP 404')
got = [wt.poll() for _ in range(11)]
check('11번까지는 조용함', got == [None] * 11, [g for g in got if g])
line = wt.poll()
check('12번째에 알림', bool(line) and '12번 연속 실패' in line and 'HTTP 404' in line, line)
ANSWER['v'] = (0, '"pending"\n')
wt.main(['rm', 'pr5'])
add('pr6')
ANSWER['v'] = (1, 'x')
wt.poll()
ANSWER['v'] = (0, '"pending"\n')
wt.poll()
check('성공하면 실패 수가 0 으로', wt._load(wt.FAILS, {}).get('pr6') == 0, wt._load(wt.FAILS, {}))
wt.main(['rm', 'pr6'])

# 7) 부르는 법: 윈도우는 콘솔 창 없이, 표준 입력은 막고, UTF-8 로 읽음
CALLS.clear()
add('pr7')
kw = CALLS[-1][1] if CALLS else {}
check('gh 를 UTF-8 · 입력 막음 · 시간 제한으로 부름', kw.get('encoding') == 'utf-8' and kw.get('stdin') == subprocess.DEVNULL and kw.get('timeout'), kw)
check('윈도우면 콘솔 창 없이(CREATE_NO_WINDOW), 맥이면 0', kw.get('creationflags') == (0x08000000 if os.name == 'nt' else 0), kw.get('creationflags'))
wt.main(['rm', 'pr7'])

# 8) 명령줄: 빈 목록 poll 은 0, 한글 list 출력이 깨지지 않음
env = dict(os.environ, WAITS_STATE=tempfile.mkdtemp(prefix='waits-cli-'), PYTHONIOENCODING='')
p = subprocess.run([sys.executable, '-I', SCRIPT, 'poll'], capture_output=True, text=True, encoding='utf-8', env=env)
check('poll: 빈 목록이면 조용히 0', p.returncode == 0 and p.stdout.strip() == '', (p.returncode, p.stdout, p.stderr[-300:]))
wt2 = os.path.join(env['WAITS_STATE'], 'waits.json')
with open(wt2, 'w', encoding='utf-8') as f:
    f.write('[{"id":"한글","what":"승인 기다림","until":"' + PAST + '","done":["approved"],"cmd":["gh","api","x"]}]')
p = subprocess.run([sys.executable, '-I', SCRIPT, 'poll'], capture_output=True, text=True, encoding='utf-8', env=env)
check('poll: 알릴 것이 있으면 한글 한 줄 찍고 2', p.returncode == 2 and p.stdout.startswith('[기다리던 일] 한글 | 승인 기다림'), (p.returncode, p.stdout, p.stderr[-300:]))
p = subprocess.run([sys.executable, '-I', SCRIPT, 'list'], capture_output=True, text=True, encoding='utf-8', env=env)
check('list: 알림 표시가 보임', p.returncode == 0 and '알림 ' in p.stdout, p.stdout)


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

# 9) 당번은 자기 워크트리에서 돈다: 지휘자가 main 에 넣은 목록을 워크트리 사본이 봐야 함
import shutil
r = _wt_repo('waits-wt-')
if r:
    m, w = r
    for d in (m, w):
        os.makedirs(os.path.join(d, '.claude', 'conductor'), exist_ok=True)
        shutil.copy(SCRIPT, os.path.join(d, '.claude', 'conductor', 'waits.py'))
    os.makedirs(os.path.join(m, '.claude', 'conductor', 'state'))
    with open(os.path.join(m, '.claude', 'conductor', 'state', 'waits.json'), 'w', encoding='utf-8') as f:
        f.write('[{"id":"main1","what":"main 에 넣음","until":"2099-01-01T00:00","done":["approved"],"cmd":["gh","api","x"]}]')
    env2 = {k: v for k, v in os.environ.items() if k != 'WAITS_STATE'}
    p = subprocess.run([sys.executable, '-I', os.path.join(w, '.claude', 'conductor', 'waits.py'), 'list'], capture_output=True, text=True, encoding='utf-8', env=env2)
    check('워크트리(당번)에서 돌려도 main 의 목록을 봄', p.returncode == 0 and 'main1' in p.stdout, (p.returncode, p.stdout, p.stderr[-300:]))
else:
    print('못 봄 워크트리 시험: git 이 없음')

print(f'합계 통과 {len(passes)} · 실패 {len(fails)}' + (' (' + ', '.join(fails) + ')' if fails else ''))
sys.exit(1 if fails else 0)
