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

# 3) 풀림: 올린 것만, 「풀림-」 열쇠를 적을 때까지
write({'updated': STAMP, 'open': {}, 'failed': []})
o, r = ev()
check('올린 계정 문제가 풀림으로 옴', o == [] and [k for k, v in r] == [k_acc])
o, r = ev()
check('풀림 열쇠를 적기 전에는 풀림을 다시 찍음', [k for k, v in r] == [k_acc])
post('풀림-' + k_acc)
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
post(*['풀림-' + k for k, v in r])
write({'updated': STAMP, 'open': {}, 'failed': [SECRET + '.m4a', '회의 b.m4a', '새 녹음.m4a']})
o, r = ev(now=NOW + 120)
check('되돌렸다가 같은 이름으로 또 실패하면 다시 깸', len(o) == 1 and o[0][0] not in k_fail)
post(*[k for k, v in o])
write({'updated': STAMP, 'open': {}, 'failed': []})
o, r = ev(now=NOW + 180)
post(*['풀림-' + k for k, v in r])

# 5) stalled 파일
open(os.path.join(AG, 'stalled'), 'w').close()
o, r = ev(now=NOW + 200)
check('stalled 파일이 생기면 1분 처리 멈춤으로 열림', len(o) == 1 and o[0][1][1] == 'stalled')
post(*[k for k, v in o])
os.remove(os.path.join(AG, 'stalled'))
o, r = ev(now=NOW + 260)
check('stalled 가 없어지면 풀림', len(r) == 1 and r[0][1][1] == 'stalled')
post(*['풀림-' + k for k, v in r])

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
post('풀림-' + k_st)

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
check('열쇠 줄에 열림 열쇠와 풀림- 열쇠가 다 있음', ('풀림-' + k_stuck) in first and len(first.split('열쇠 ')[-1].split()) == 2, first)
check('찍힌 글에 글 칸이 안 옮겨짐', SECRET not in out)

print(f'끝: 통과 {sum(res)}, 실패 {len(res) - sum(res)}')
sys.exit(0 if all(res) else 1)
