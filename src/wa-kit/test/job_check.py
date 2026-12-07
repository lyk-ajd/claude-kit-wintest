"""실행기(va_win) · 할 일 읽기(todo) 시험. 빈 시험 폴더에서만 돌린다. 줄 꼴: 통과 | 이름 | 내용
  python -X utf8 -I test\\job_check.py <빈 작업 폴더>        (VA_TEST_ROOT 가 있으면 그 설치본을 시험)"""
import json, os, subprocess, sys, threading, time
from pathlib import Path

work = Path(sys.argv[1]); work.mkdir(parents=True, exist_ok=True)
ROOT = Path(os.environ.get('VA_TEST_ROOT') or Path(__file__).resolve().parents[1])
KB, ST = work / 'kb', work / 'state'
os.environ.update(VA_KB=str(KB), VA_STATE=str(ST), VA_QUIET='1')
os.environ.setdefault('VA_HOME', str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))
import va_win                                   # noqa: E402
va_win.stdio_utf8()
from va import core, evaluate, llm, todo, web   # noqa: E402
assert core.KB == KB and core.STATE == ST, '시험 폴더가 아니면 돌리지 않는다'
bad = 0


def check(name, cond, detail=''):
    global bad
    bad += not cond
    print(f"{'통과' if cond else '실패'} | 실행기: {name} | {str(detail)[:240]}", flush=True)


class Kb:
    root = KB

    def grow(self, *a, **k):
        pass


def md():
    return (KB / 'todo/todo.md').read_text(encoding='utf-8')


def edit(a, b):
    t = md(); assert a in t, (a, t)
    (KB / 'todo/todo.md').write_text(t.replace(a, b), encoding='utf-8')


def fresh(*texts):
    for p in (KB / 'todo').glob('**/*'):
        if p.is_file():
            p.unlink()
    t = todo.Todo(Kb())
    for x in texts:
        t._new(text=x, project=None, due='2026-12-05', type='개인', requested_by=None)
    t.render()
    return t


(KB / 'todo').mkdir(parents=True, exist_ok=True); ST.mkdir(parents=True, exist_ok=True)

# ── 할 일: 처리하는 동안 고친 것 ──
fresh('견적 보내기'); t = todo.Todo(Kb()); t.sync_user_edits()
t.s['items']['t-0001']['due'] = '2026-12-12'          # 처리가 기한을 바꿈
edit('견적 보내기', '견적서 보내기'); t.sync_user_edits(); t.render()
it = t.s['items']['t-0001']
check('처리 중 문구만 고치면 처리가 바꾼 기한은 그대로', it['text'] == '견적서 보내기' and it['due'] == '2026-12-12' and 'due' not in it['locked'], it)
fresh('견적 보내기'); t = todo.Todo(Kb()); edit('- [ ] 견적', '- [x] 견적'); t.sync_user_edits()
done = t.s['items']['t-0001']['status']
edit('- [x] 견적', '- [ ] 견적'); t.sync_user_edits()
check('체크했다가 처리 중에 풀면 다시 열림', done == '끝남' and t.s['items']['t-0001']['status'] == '열림', t.s['items']['t-0001'])
fresh('견적 보내기'); t = todo.Todo(Kb()); (KB / 'todo/todo.md').write_text(md() + '\n- [ ] 김대리한테\n', encoding='utf-8'); t.sync_user_edits()
edit('- [ ] 김대리한테', '- [ ] 김대리한테 견적 전화 📅 2026-12-20'); t.sync_user_edits()
new = [x for x in t.s['items'].values() if '김대리' in x['text']]
check('적던 줄을 처리 중에 마저 써도 할 일은 하나', len(new) == 1 and new[0]['text'] == '김대리한테 견적 전화' and new[0]['due'] == '2026-12-20', new)
t.render(); t2 = todo.Todo(Kb())
check('다시 쓴 뒤에는 바뀐 것이 없음', t2.sync_user_edits() == [] and not t2.s['read'] and len(t2.s['items']) == 2, t2.s.keys())
fresh('견적 보내기'); t = todo.Todo(Kb()); (KB / 'todo/todo.md').write_text(md() + '\n- [ ] 새로 적은 일\n', encoding='utf-8'); t.sync_user_edits()
t._new(text='녹음에서 나온 일', project=None, due=None, type='개인', requested_by=None); t.checkpoint()
t2 = todo.Todo(Kb()); ch = t2.sync_user_edits(); t2.render()
check('다시 쓰기 전에 꺼져도 할 일이 남고 두 번 만들지 않음', bool(ch) and md().count('새로 적은 일') == 1 and md().count('녹음에서 나온 일') == 1, (ch, md().count('새로 적은 일')))
fresh('견적 보내기'); (KB / 'todo/todo.md').write_text(md() + '\n- [x] 벌써 한 일\n', encoding='utf-8'); t = todo.Todo(Kb()); t.sync_user_edits(); t.render()
check('번호가 붙기 전에 체크한 줄은 끝난 일로', [x['status'] for x in t.s['items'].values() if x['text'] == '벌써 한 일'] == ['끝남'] and '벌써 한 일' in md(), md()[-120:])
fresh('견적 보내기', '둘째 일'); (KB / 'todo/todo.md').write_bytes(md().replace('📅', '').encode('cp949', 'ignore'))
ed = web.Edits(va_win.Lock); r = ed.add({'op': 'add', 'text': '화면에서 더한 일', 'due': None})
check('메모장 ANSI(cp949)로 저장한 할 일에 화면에서 더해도 앞의 것이 남음', r == 'saved' and all(x in md() for x in ('견적 보내기', '둘째 일', '화면에서 더한 일')), r)
fresh('견적 보내기'); t = todo.Todo(Kb()); (KB / 'todo/todo.md').write_text(md() + '\n- [x] 벌써 한 일\n', encoding='utf-8'); t.sync_user_edits()
edit('- [x] 벌써 한 일', '- [ ] 벌써 한 일'); t.sync_user_edits()
new = [x['status'] for x in t.s['items'].values() if x['text'] == '벌써 한 일']
check('체크해서 적은 새 줄을 처리 중에 풀어도 할 일은 하나', new == ['열림'], new)
fresh('견적 보내기'); t = todo.Todo(Kb()); (KB / 'todo/todo.md').write_text(md() + '\n- [ ] 김대리한테\n', encoding='utf-8'); t.sync_user_edits()
new = next(x for x in t.s['items'].values() if '김대리' in x['text']); new['due'] = '2026-12-20'      # 처리가 기한을 넣음
edit('- [ ] 김대리한테', '- [ ] 김대리한테 전화'); t.sync_user_edits()
check('새 줄의 문구만 마저 쓰면 처리가 넣은 기한은 그대로', new['text'] == '김대리한테 전화' and new['due'] == '2026-12-20', new)
edit('- [ ] 김대리한테 전화\n', ''); t.sync_user_edits(); t.render()
check('새로 적었다가 처리 중에 지우면 되살아나지 않음', new['status'] == '취소' and '- [ ] 김대리' not in md(), new)
for style in ('ansi', 'utf-16'):
    fresh('견적 보내기', '🎁 선물 ㎏ 확인 ?'); t = todo.Todo(Kb()); t._new(text='급한 일', project=None, due=time.strftime('%Y-%m-%d'), type='개인', requested_by=None); t.render()
    before = json.dumps({k: {x: v[x] for x in ('text', 'due', 'status', 'locked')} for k, v in t.s['items'].items()}, ensure_ascii=False)
    (KB / 'todo/todo.md').write_bytes(core._ansi(md()).encode('cp949') if style == 'ansi' else md().replace('\n', '\r\n').encode('utf-16'))
    t = todo.Todo(Kb()); ch = t.sync_user_edits(); t.render()
    after = json.dumps({k: {x: v[x] for x in ('text', 'due', 'status', 'locked')} for k, v in t.s['items'].items()}, ensure_ascii=False)
    check(f'메모장으로 {style} 저장만 하면 아무것도 바뀌지 않음', ch == [] and after == before and '📅' in md(), (ch, after if after != before else ''))
fresh('견적 보내기', '둘째 일'); (KB / 'todo/todo.md').write_bytes(core._ansi(md()).replace('- [ ] 둘째 일', '- [ ] 둘째 일 자료까지').replace('- [ ] 견적', '- [x] 견적').encode('cp949'))
t = todo.Todo(Kb()); t.sync_user_edits(); a, b = t.s['items']['t-0001'], t.s['items']['t-0002']
check('ANSI 로 저장하며 고친 것만 반영', a['status'] == '끝남' and b['text'] == '둘째 일 자료까지' and a['due'] == b['due'] == '2026-12-05' and 'due' not in b['locked'], (a, b))
(KB / 'todo/todo.md').write_bytes('# 내 할 일\n- [ ] 견적\n'.encode('utf-8') + b'\x81\xff\n'); raw = (KB / 'todo/todo.md').read_bytes()
try:
    web.Edits(va_win.Lock).lines(); got = '읽음'
except UnicodeDecodeError:
    got = '예외'
check('읽지 못하는 할 일 파일은 빈 것으로 보지 않음', got == '예외' and (KB / 'todo/todo.md').read_bytes() == raw, got)
s = web.g_status({'win': va_win, 'edits': web.Edits(va_win.Lock)}, {})
check('할 일 파일을 못 읽어도 상태 줄은 나옴', '읽지 못함' in (s['todo_error'] or '') and 'busy' in s and s['urgent'] == 0, s.get('todo_error'))

# ── 통화 재채점: 합성 목소리가 없는 PC ──
from va import main as vamain                   # noqa: E402
keep, evaluate.can_synth = evaluate.can_synth, lambda: False
try:
    (work / 'call').mkdir(exist_ok=True); (work / 'call/stereo.wav').touch(); vamain.rescore(work / 'call', 'x', Kb()); got = '건너뜀'
except Exception as e:
    got = f'{type(e).__name__}: {e}'
finally:
    evaluate.can_synth = keep
check('합성 목소리가 없으면 통화 재채점을 건너뜀', got == '건너뜀' and not (ST / 'eval').exists(), got)

# ── 실행기 ──
calls = []
va_win.va = lambda cmd, args: calls.append((cmd, list(args), os.environ.get('VA_DRY'), os.environ['VA_KB']))
va_win.has_remote = lambda: True
va_win.fetch = lambda dry=False: None
va_win.keep_awake = lambda on: calls.append(('awake', on))
va_win.stdio_to_log = lambda p: None
lock = va_win.Lock(); assert lock.take()
threading.Timer(5, lock.free).start(); t0 = time.time(); calls.clear()
n = va_win.job('nightly', [], False)
check('밤 정리는 앞 처리가 끝날 때까지 기다렸다가 돎', n == 0 and 4 < time.time() - t0 < 12 and ('nightly', [], None, str(KB)) in calls, (n, round(time.time() - t0, 1), calls))
assert lock.take(); calls.clear(); t0 = time.time(); n = va_win.job('process', [], False); lock.free()
check('1분 작업은 앞 처리가 있으면 바로 비킴', n == 0 and time.time() - t0 < 5 and not calls, (n, calls))
calls.clear(); va_win.job('process', [], False)
check('받을 녹음이 없으면 PC 를 깨워 두지 않음', ('awake', True) not in calls, calls)
(KB / 'inbox/memo').mkdir(parents=True, exist_ok=True); (KB / 'inbox/memo/a.m4a').touch(); calls.clear(); va_win.job('process', [], False)
check('녹음이 있으면 처리하는 동안 깨워 둠', ('awake', True) in calls and calls[-1] == ('awake', False), calls)
(KB / 'inbox/memo/a.m4a').unlink()


def boom(cmd, args):
    raise ValueError('시험 오류')


good, va_win.va = va_win.va, boom
for _ in range(3):
    va_win.job('process', [], False)
from va.main import crash_count             # noqa: E402
crash_count('a.m4a', 1); st_c = web.status(va_win.Lock)['crash']; crash_count('a.m4a', None)
check('녹음마다 세는 값(crash.json)과 섞이지 않음', crash_count('a.m4a', 0) == 0 and 'None' not in str(st_c) and not (ST / 'crash.json').exists(), st_c)
crash = json.loads((ST / 'job-error.json').read_text(encoding='utf-8')); log = (ST / 'run.log').read_text(encoding='utf-8')
check('통째로 터지면 화면에 보이고 긴 기록은 한 번만', crash['n'] == 3 and log.count('Traceback') == 1 and '시험 오류' in (web.status(va_win.Lock)['crash'] or ''), crash)
keep_r, keep_t = va_win.has_remote, va_win.Lock.take
for name, fn in (('부품을 못 불러와도', 'remote'), ('잠금 파일을 못 열어도', 'lock')):
    (ST / 'job-error.json').unlink(missing_ok=True)

    def broken(*a, **k):
        raise (ModuleNotFoundError('numpy') if fn == 'remote' else PermissionError('run.lock'))
    if fn == 'remote':
        va_win.has_remote = broken
    else:
        va_win.Lock.take = broken
    n = va_win.job('process', [], False); va_win.has_remote, va_win.Lock.take = keep_r, keep_t
    check(f'{name} 화면에 보임', n == 1 and json.loads((ST / 'job-error.json').read_text(encoding='utf-8'))['n'] == 1, n)
va_win.va = good; va_win.job('process', [], False)
check('다시 잘 돌면 표시가 사라짐', not (ST / 'job-error.json').exists() and web.status(va_win.Lock)['crash'] is None)
calls.clear(); va_win.main(['reprocess', '--dry', 'x'])
check('--dry 는 어떤 명령이든 시험 자리에만', [c for c in calls if c[0] == 'reprocess'] == [('reprocess', ['x'], '1', str(ST / 'dry-kb'))], calls)
os.environ.pop('VA_DRY', None); os.environ['VA_KB'] = str(KB)
p0 = subprocess.Popen; seen = []; va_win.quiet_children = lambda: None      # 아래 가짜를 감싸지 않게
subprocess.Popen = lambda cmd, **kw: seen.append((cmd, kw))
va_win.main(['bg', 'process', '--dry']); subprocess.Popen = p0
check('bg 도 --dry 를 넘기고 출력을 로그로', seen and seen[0][0][-2:] == ['process', '--dry'] and str(getattr(seen[0][1]['stdout'], 'name', '')).endswith('run.log'), seen and seen[0][0][-2:])
os.environ.pop('VA_DRY', None); os.environ['VA_KB'] = str(KB)
if os.name == 'nt':
    d1, d2 = work / 'WindowsApps', work / 'npm'
    for d, n in ((d1, 'claude.exe'), (d2, 'claude.cmd')):
        d.mkdir(exist_ok=True); (d / n).touch()
    path, va, home = os.environ['PATH'], os.environ.pop('VA_CLAUDE', None), core.HOME
    os.environ['PATH'] = f'{d1}{os.pathsep}{d2}'; core.HOME = work / 'nohome'
    got = llm.claude_bin()
    os.environ['PATH'], core.HOME = path, home
    if va:
        os.environ['VA_CLAUDE'] = va
    check('스토어 별칭(WindowsApps)의 claude 는 부르지 않음', got == str(d2 / 'claude.cmd'), got)
    check('깨질 한글 힌트는 whisper 에 주지 않음', core.utf8_argv() == (__import__('ctypes').windll.kernel32.GetACP() == 65001))
sys.exit(1 if bad else 0)
