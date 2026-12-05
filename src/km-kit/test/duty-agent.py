# 당번 도구 duty-watch.py 의 「에이전트」 규칙(설치된 에이전트의 열린 문제 파일 보기)을 가짜 홈 · 가짜 watch.json 으로 시험한다.
#   맥 · 윈도우 같음: 기본 자리(~/Agents/*/state/watch.json)를 홈(HOME · USERPROFILE)을 바꿔 그대로 찾는지도 본다(윈도우는 expanduser 가 USERPROFILE).
#   orca 에 닿지 않는다(감시 루프는 Orca 부르는 함수를 바꿔 끼워 한 바퀴만 돌림).
# 쓰는 법: python3 -B -I tests/duty-agent.py <없는 새 폴더> [duty-watch.py 경로, 기본은 키트 사본]
import io, json, os, shutil, sys, time, types, contextlib
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')   # 윈도우 러너 콘솔(cp1252)에서 한글 출력으로 죽지 않게
    except Exception:
        pass

if len(sys.argv) < 2 or os.path.exists(sys.argv[1]):
    print('쓰는 법: python3 -B -I tests/duty-agent.py <없는 새 폴더> [duty-watch.py]')
    sys.exit(2)
F = os.path.abspath(sys.argv[1])
P = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'kit', 'conductor', '.claude', 'conductor', 'duty-watch.py')
os.makedirs(F)
HOME = os.path.join(F, 'home')
os.makedirs(HOME)
os.environ['HOME'] = HOME
os.environ['USERPROFILE'] = HOME
os.environ.pop('DUTY_AGENT_GLOB', None)
os.environ['DUTY_AGENT_OPEN'] = os.path.join(F, 'agent-open.json')

src = open(P, encoding='utf-8').read()
cut = src.index('if TRUST_H is not None:')
tool = os.path.join(F, 'tool')   # 상태 폴더(state/)가 키트 안에 생기지 않게 사본 자리에서 돌림
os.makedirs(tool)
lib = os.path.join(os.path.dirname(os.path.abspath(P)), 'lib')
if os.path.isdir(lib):
    shutil.copytree(lib, os.path.join(tool, 'lib'))
mod = types.ModuleType('dw')
mod.__dict__['__file__'] = os.path.join(tool, 'duty-watch.py')
sys.argv = ['duty-watch.py', '--check']
exec(compile(src[:cut], P, 'exec'), mod.__dict__)
mod.__dict__['t0'] = time.time()

res = []


def check(name, cond, extra=''):
    res.append(bool(cond))
    print(('통과 | ' if cond else '실패 | ') + name + ((' : ' + extra) if extra and not cond else ''))


AG = os.path.join(HOME, 'Agents', 'voice-archive', 'state')
os.makedirs(AG)
WJ = os.path.join(AG, 'watch.json')
NOW = time.time()
STAMP = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(NOW))


def write(obj, bom=False, raw=None):
    with open(WJ, 'w', encoding='utf-8-sig' if bom else 'utf-8') as f:
        f.write(raw if raw is not None else json.dumps(obj, ensure_ascii=False))


def post(*keys):
    with open(mod.POSTED, 'a', encoding='utf8') as f:
        f.write(' '.join(keys) + '\n')


def ev(now=None, awake=0):
    return mod.agent_events(now=now or NOW, awake_since=awake)


SECRET = '김비밀 통화 녹음 0101234'

# 1) 기본 자리를 홈 아래에서 찾음(윈도우는 USERPROFILE)
check('기본 자리가 바꾼 홈 아래 Agents 를 봄', os.path.normcase(os.path.abspath(mod.AGENT_GLOB)).startswith(os.path.normcase(os.path.abspath(HOME))), mod.AGENT_GLOB)
o, r = ev()
check('파일이 없으면 아무것도 안 열림', o == [] and r == [])

# 2) 계정 문제 열림 → 올리기 전까지 되풀이 → 올리면 조용
write({'updated': STAMP, 'open': {'account': {'since': '2026-12-04 10:00', 'text': SECRET}}, 'failed': []})
o, r = ev()
check('계정 문제가 새로 열림', len(o) == 1 and o[0][1][1] == 'account' and r == [])
lines = mod.agent_lines(o)
check('알림 줄에 글 칸(text)이 안 옮겨짐', SECRET not in ' '.join(lines) and '계정 문제' in lines[0], ' '.join(lines))
k_acc = o[0][0]
o, r = ev()
check('올리기 전에는 같은 것을 다시 찍음', [k for k, v in o] == [k_acc])
post(k_acc)
o, r = ev()
check('열쇠를 적으면 다시 안 깸', o == [] and r == [])

# 3) 풀림: 올린 것만, 풀림 열쇠(ok-)를 적을 때까지
write({'updated': STAMP, 'open': {}, 'failed': []})
o, r = ev()
check('올린 계정 문제가 풀림으로 옴', o == [] and [k for k, v in r] == [k_acc])
o, r = ev()
check('풀림 열쇠를 적기 전에는 풀림을 다시 찍음', [k for k, v in r] == [k_acc])
post('ok-' + k_acc)
o, r = ev()
check('풀림 열쇠를 적으면 조용', o == [] and r == [])
saved = json.load(open(os.environ['DUTY_AGENT_OPEN'], encoding='utf8'))
check('풀림을 적은 뒤 열린 목록에서 빠짐', k_acc not in saved['open'])

# 4) 실패 녹음: 녹음마다 열쇠, 이름은 안 남음
write({'updated': STAMP, 'open': {}, 'failed': [SECRET + '.m4a', '회의 b.m4a']})
o, r = ev()
check('실패 녹음 두 건이 따로 열림', len(o) == 2 and all(v[1] == 'failed' for k, v in o))
lines = mod.agent_lines(o)
check('실패는 한 줄로 묶여 건수가 찍힘', len(lines) == 1 and '2건' in lines[0], ' '.join(lines))
raw_state = open(os.environ['DUTY_AGENT_OPEN'], encoding='utf8').read()
check('감시 상태 파일에 녹음 이름이 안 남음', SECRET not in raw_state and '회의 b' not in raw_state)
post(*[k for k, v in o])
k_fail = {k for k, v in o}
write({'updated': STAMP, 'open': {}, 'failed': [SECRET + '.m4a', '회의 b.m4a', '새 녹음.m4a']})
o, r = ev()
check('실패 폴더에 남은 것이 있어도 새 실패 한 건을 잡음', len(o) == 1 and r == [])
post(*[k for k, v in o])
# 되돌려 다시 처리 → 같은 이름으로 또 실패하면 새 열쇠
write({'updated': STAMP, 'open': {}, 'failed': ['회의 b.m4a', '새 녹음.m4a']})
o, r = ev(now=NOW + 60)
post(*['ok-' + k for k, v in r])
write({'updated': STAMP, 'open': {}, 'failed': [SECRET + '.m4a', '회의 b.m4a', '새 녹음.m4a']})
o, r = ev(now=NOW + 120)
check('되돌렸다가 같은 이름으로 또 실패하면 다시 깸', len(o) == 1 and o[0][0] not in k_fail)
post(*[k for k, v in o])
write({'updated': STAMP, 'open': {}, 'failed': []})
o, r = ev(now=NOW + 180)
post(*['ok-' + k for k, v in r])

# 5) stalled 파일
open(os.path.join(AG, 'stalled'), 'w').close()
o, r = ev(now=NOW + 200)
check('stalled 파일이 생기면 1분 처리 멈춤으로 열림', len(o) == 1 and o[0][1][1] == 'stalled')
post(*[k for k, v in o])
os.remove(os.path.join(AG, 'stalled'))
o, r = ev(now=NOW + 260)
check('stalled 가 없어지면 풀림', len(r) == 1 and r[0][1][1] == 'stalled')
post(*['ok-' + k for k, v in r])

# 6) 갱신 멈춤: 깬 직후 유예, 유예 중에는 거짓 풀림도 없음
OLD = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(NOW - 3 * 3600))
write({'updated': OLD, 'open': {}, 'failed': []})
o, r = ev(now=NOW, awake=NOW - 5 * 60)
check('깬 지 20분 안이면 갱신 멈춤을 안 봄', o == [] and r == [])
o, r = ev(now=NOW, awake=NOW - 3600)
check('깬 지 오래면 감시 파일이 60분 넘게 안 바뀐 것을 잡음', len(o) == 1 and o[0][1][1] == 'stale' and '180분째' in o[0][1][3], str(o))
k_st = o[0][0]
post(k_st)
o, r = ev(now=NOW + 30, awake=NOW + 10)
check('다시 잠들었다 깬 유예 중에도 updated 가 그대로면 풀림으로 안 침', o == [] and r == [])
write({'updated': STAMP, 'open': {}, 'failed': []})
o, r = ev(now=NOW + 60, awake=NOW - 3600)
check('updated 가 새로 바뀌면 풀림', [k for k, v in r] == [k_st])
post('ok-' + k_st)

# 7) 못 읽는 파일: 거짓 풀림 없음, 다른 에이전트는 계속
write({'updated': STAMP, 'open': {'stuck': {'since': '2026-12-05 09:00', 'text': 'x'}}, 'failed': []})
o, r = ev(now=NOW + 400)
k_stuck = o[0][0]
post(k_stuck)
AG2 = os.path.join(HOME, 'Agents', 'other-agent', 'state')
os.makedirs(AG2)
with open(os.path.join(AG2, 'watch.json'), 'w', encoding='utf-8') as f:
    json.dump({'updated': STAMP, 'open': {'account': {'since': '2026-12-05 11:00'}}}, f)
write(None, raw='{깨진 json')
o, r = ev(now=NOW + 460)
check('파일을 못 읽으면 올린 것을 풀림으로 안 침', r == [], str(r))
check('한 에이전트를 못 읽어도 다른 에이전트는 봄', len(o) == 1 and o[0][1][0] == 'other-agent', str(o))
post(*[k for k, v in o])
write(None, raw='[1, 2]')
o, r = ev(now=NOW + 520)
check('꼴이 다른 파일(목록)도 못 읽음으로 침', r == [] and o == [])

# 8) BOM 붙은 파일(윈도우에서 쓴 꼴)도 읽음
write({'updated': STAMP, 'open': {'stuck': {'since': '2026-12-05 09:00'}}, 'failed': []}, bom=True)
o, r = ev(now=NOW + 580)
check('BOM 붙은 파일을 읽고 같은 문제로 봄(새로 안 열림 · 안 풀림)', o == [] and r == [], f'{o} {r}')
check('BOM 붙은 파일을 못 읽음이 아니라 읽음으로 침(updated 가 읽힘)', mod.agent_problems(NOW + 590)[1].get('voice-archive') == STAMP)

# 8-1) 당번이 열쇠 줄 하나를 다른 인코딩(윈도우 PowerShell 5.1 의 cp949)으로 적어도 나머지 열쇠는 살아 있음
with open(mod.POSTED, 'ab') as f:
    f.write('풀림-0000 한글줄\n'.encode('cp949'))
check('열쇠 파일에 cp949 줄이 섞여도 앞서 적은 열쇠를 읽음', k_acc in mod.posted() and k_stuck in mod.posted())

# 8-2) 미룬 정기 실행 포기(job)도 설명이 붙어 열림
write({'updated': STAMP, 'open': {'stuck': {'since': '2026-12-05 09:00'}, 'job': {'since': '2026-12-05 02:00', 'text': SECRET}}, 'failed': []})
cur, _ = mod.agent_problems(NOW + 600, 0)
jobs = [v for v in cur.values() if v[1] == 'job']
check('미룬 정기 실행 포기(job)가 설명과 함께 잡힘', len(jobs) == 1 and '세 번' in jobs[0][3] and SECRET not in ' '.join(jobs[0]), str(jobs))
write({'updated': STAMP, 'open': {'stuck': {'since': '2026-12-05 09:00'}}, 'failed': []})

# 9) 깬 시각: 루프가 본 깸(WOKE)이 더 늦으면 그것
mod.WOKE = NOW + 999
check('루프가 본 깸(WOKE)이 깬 시각으로 쓰임', mod.awake_since() >= NOW + 999)
mod.WOKE = 0
check('깬 시각이 감시를 건 시각보다 앞서지 않음(윈도우는 이 값)', mod.awake_since() >= (mod.t0 if sys.platform != 'darwin' else 0))

# 10) 감시 루프 한 바퀴: 열림과 풀림을 한 번에 찍고 열쇠를 모두 줌(Orca 부르는 함수는 바꿔 끼움)
write({'updated': STAMP, 'open': {'account': {'since': '2026-12-05 12:00', 'text': SECRET}}, 'failed': []})   # stuck 풀림 + account 열림
rest = src[cut:]
start = rest.index('_dfr = ')
loop_src = rest[start:]
g = mod.__dict__
g['agents'] = lambda: []
g['js'] = lambda *a, **k: {'terminals': []}
g['goal_rows'] = lambda: {}
g['new_anomalies'] = lambda: []
g['closed_worktrees'] = lambda: {}
g['sync_plan'] = lambda: []
g['time'].sleep = lambda s: None
g['LIMIT'] = 1
buf = io.StringIO()
code = None
try:
    with contextlib.redirect_stdout(buf):
        exec(compile(loop_src, P, 'exec'), g)
except SystemExit as e:
    code = e.code
out = buf.getvalue()
first = out.splitlines()[0] if out else ''
check('루프가 에이전트 깸으로 끝남(끝 코드 0)', code == 0 and first.startswith('에이전트 voice-archive'), out[:300])
check('찍힌 글에 새로 열림과 풀림이 같이 있음', '새로 열림:' in out and '풀림:' in out, out[:300])
check('열쇠 줄에 열림 열쇠와 풀림 열쇠(ok-)가 다 있음', ('ok-' + k_stuck) in first and len(first.split('열쇠 ')[-1].split()) == 2, first)
check('찍힌 글에 글 칸이 안 옮겨짐', SECRET not in out)

# 11~13) 감시 루프를 가짜 시계로 여러 바퀴: 잠들었다 깬 뒤 갱신 멈춤을 잘못 깨우지 않는지(맥 · 윈도우 길 모두)
REAL_TIME = g['time']


class FakeTime:
    def __init__(self, start, jumps=()):
        self.now = start
        self.jumps = list(jumps)   # sleep 이 부를 때마다 앞에서 하나씩 더함(없으면 쉰 만큼)

    def __getattr__(self, n):
        return getattr(REAL_TIME, n)

    def time(self):
        return self.now

    def sleep(self, s):
        self.now += self.jumps.pop(0) if self.jumps else s


def run_loop(ft, tag, limit_min, mac=None):
    g['time'] = ft
    g['LIMIT'] = limit_min
    g['WOKE'] = 0
    g['AGENT_OPEN'] = os.path.join(F, f'open-{tag}.json')
    g['AGENT_AWAKE'] = os.path.join(F, f'awake-{tag}.json')
    g['MAC'] = (sys.platform == 'darwin') if mac is None else mac
    b = io.StringIO()
    c = None
    try:
        with contextlib.redirect_stdout(b):
            exec(compile(loop_src, P, 'exec'), g)
    except SystemExit as e:
        c = e.code
    finally:
        g['time'] = REAL_TIME
    return c, b.getvalue()


def fresh(at):
    # 감시 파일만 남기고(updated = at), 다른 에이전트는 치움
    shutil.rmtree(os.path.join(HOME, 'Agents', 'other-agent'), ignore_errors=True)
    write({'updated': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(at)), 'open': {}, 'failed': []})


T1 = NOW + 7 * 3600
fresh(T1)
check('(대조) 3시간 낡은 감시 파일은 유예가 없으면 갱신 멈춤으로 잡힘',
      any(v[1] == 'stale' for v in mod.agent_problems(T1 + 3 * 3600, T1)[0].values()))
# 11) 바퀴 사이(45초 쉼)에 3시간 잠듦 → 다음 바퀴가 WOKE 를 적고 유예
ft = FakeTime(T1, [3 * 3600])
c, out = run_loop(ft, 'between', 190)
check('바퀴 사이에 잠들었다 깨면 갱신 멈춤으로 안 깨움(루프가 WOKE 를 적음)', c is None and '시간 끝' in out and 'stale' not in out, out[:300])
# 12) 한 바퀴의 일 도중에 3시간 잠듦 → 같은 바퀴의 에이전트 보기 앞에서 WOKE
T2 = T1 + 10 * 3600
fresh(T2)
ft = FakeTime(T2)
_na = []


def na_sleep():
    if not _na:
        _na.append(1)
        ft.now += 3 * 3600
    return []


g['new_anomalies'] = na_sleep
c, out = run_loop(ft, 'inside', 185)
g['new_anomalies'] = lambda: []
check('바퀴 도중에 잠들었다 깨도 갱신 멈춤으로 안 깨움', c is None and '시간 끝' in out and 'stale' not in out, out[:300])
# 13) 윈도우 길: 다시 건 감시가 앞 감시의 깬 시각을 이어 씀
T3 = T2 + 10 * 3600
fresh(T3 - 3 * 3600)
with open(os.path.join(F, 'awake-rearm.json'), 'w', encoding='utf8') as f:
    json.dump({'beat': T3 - 60, 'since': T3 - 5 * 3600}, f)
ft = FakeTime(T3)
c, out = run_loop(ft, 'rearm', 2, mac=False)
check('윈도우: 앞 감시가 1분 전에 돌았으면 깬 시각을 이어 써서 갱신 멈춤을 바로 잡음', c == 0 and out.startswith('에이전트 voice-archive') and 'stale' in out, out[:300])
aw = json.load(open(os.path.join(F, 'awake-rearm.json'), encoding='utf8'))
check('윈도우: 바퀴마다 마지막 바퀴와 이어 쓴 깬 시각을 적음', aw['beat'] == T3 and aw['since'] == T3 - 5 * 3600, str(aw))
T4 = T3 + 10 * 3600
fresh(T4 - 3 * 3600)
with open(os.path.join(F, 'awake-gap.json'), 'w', encoding='utf8') as f:
    json.dump({'beat': T4 - 2 * 3600, 'since': T4 - 5 * 3600}, f)
ft = FakeTime(T4)
c, out = run_loop(ft, 'gap', 2, mac=False)
check('윈도우: 앞 감시가 2시간 전이면(잠들었을 수 있음) 건 시각부터 유예', c is None and 'stale' not in out, out[:300])
aw = json.load(open(os.path.join(F, 'awake-gap.json'), encoding='utf8'))
check('윈도우: 그때 적는 깬 시각은 건 시각', aw['since'] == T4, str(aw))

print(f'끝: 통과 {sum(res)}, 실패 {len(res) - sum(res)}')
sys.exit(0 if all(res) else 1)
