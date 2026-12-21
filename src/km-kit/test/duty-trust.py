# 당번 도구 duty-watch.py 의 신뢰 창 · auto mode 창 누르기(--trust)와 창 모양 판정을 가짜 화면으로 시험한다(orca 에 닿지 않게 run 을 바꿔 끼움)
#   권한 모드 전환 창(Claude Code 2.1.332): bypass 로 바꾸는 창은 무엇도 안 보내고, auto 설정 소개 창은 Stay in 줄만 고르는지, 감시가 일반 허용 창 길로 넘기지 않는지도 본다
# 쓰는 법: python3 -B -I tests/duty-trust.py [duty-watch.py 경로, 기본은 키트 사본]
import os, sys, types, json, tempfile, shutil
P = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'kit', 'conductor', '.claude', 'conductor', 'duty-watch.py')
src = open(P, encoding='utf-8').read()
cut = src.index("if TRUST_H is not None:")
_tmp = tempfile.mkdtemp()   # 상태 폴더(state/)가 키트 안에 생기지 않게 임시 폴더에 둔 셈으로 돌림
if os.path.isdir(os.path.join(os.path.dirname(os.path.abspath(P)), 'lib')):   # duty-watch 는 자기 옆 lib/(Orca 자리 · 윈도우 공용 함수)를 불러 같이 둔다
    shutil.copytree(os.path.join(os.path.dirname(os.path.abspath(P)), 'lib'), os.path.join(_tmp, 'lib'))
mod = types.ModuleType('dw'); mod.__dict__['__file__'] = os.path.join(_tmp, 'duty-watch.py')
sys.argv = ['duty-watch.py', '--check']
exec(compile(src[:cut], P, 'exec'), mod.__dict__)
mod.time.sleep = lambda s: None
mod.__dict__['AUTO_WAIT'] = 0
sent = []
def mk(screens):
    st = {'i': 0}
    def run(*a):
        if a[:2] == ('terminal', 'read'):
            sc = screens[min(st['i'], len(screens) - 1)]
            return json.dumps({'result': {'terminal': {'source': 'screen', 'tail': sc}}})
        if a[:2] == ('terminal', 'send'):
            sent.append(a[-1]); st['i'] += 1
        return ''
    return run
Q = 'Is this a project you created or one you trust?'
no = [Q, '❯ No, exit', '  Yes, I trust this folder']
yes = [Q, '  No, exit', '❯ Yes, I trust this folder']
aY = ['Make auto mode your default permission mode?', '❯ Yes, set auto mode as my default', '  No, keep current mode']
aN = ['Make auto mode your default permission mode?', '  Yes, set auto mode as my default', '❯ No, keep current mode']
chat = ['설명: 창에는 Yes, I trust this folder 와 No, exit 가 있어요', '', '', '', '❯ ']
D, U, E = '\x1b[B', '\x1b[A', '\r'
cases = [
  ('위에서 시작', [no, yes, ['done']], '예 고름', [D, E]),
  ('이미 예', [yes, ['done']], '예 고름', [E]),
  ('꺼짐', [no, yes, ["folder isn't trusted"]], '실패: 폴더를 믿지 않음으로 꺼짐', [D, E]),
  ('창 없음', [['hello']], '신뢰 창 없음(아무것도 안 보냄)', []),
  ('신뢰 뒤 auto 창은 아니오', [no, yes, aY, aN, ['done']], '예 고름 · auto mode 아니오 고름', [D, E, D, E]),
  ('auto 창만 남은 탭', [aY, aN, ['done']], 'auto mode 아니오 고름', [D, E]),
  ('대화 글 속 글귀는 창 아님', [chat], '신뢰 창 없음(아무것도 안 보냄)', []),
]
ok = 0
OPEN_OUT = json.dumps({'result': {'terminal': {'handle': 'term_x', 'title': 'x'}}})
box = ['╭─ Accessing workspace: ────────╮', '│ /work/new-proj', '│ Quick safety check: Is this a project you created or one you trust?',
       '│ ❯ No, exit', '│   Yes, I trust this folder', '│ Enter to confirm · Esc to cancel', '╰──────────────╯']
boxy = [x.replace('│ ❯ No', '│   No').replace('│   Yes', '│ ❯ Yes') for x in box]
# Claude Code 2.1.353: 창 머리 「Accessing workspace」 없음, 질문이 소문자 「is this a project」(12-21 실행 파일 대조)
box353 = ['╭──────────────╮'] + [x.replace('Is this', 'is this') for x in box[1:]]
boxy353 = [x.replace('│ ❯ No', '│   No').replace('│   Yes', '│ ❯ Yes') for x in box353]
fake = [Q, '❯ No, exit', '  Yes, I trust this folder', '', '╭──────╮', '│ ❯ ', '╰──────╯', '  ? for shortcuts']
cases += [
  ('테두리 · 바닥 줄이 있는 실제 꼴', [box, boxy, ['done']], '예 고름', [D, E]),
  ('2.1.353 꼴(창 머리 없이 소문자 질문)도 예 고름', [box353, boxy353, ['done']], '예 고름', [D, E]),
  ('세션 출력 아래 입력 칸이 있으면 창 아님', [fake], '신뢰 창 없음(아무것도 안 보냄)', []),
  ('세션 출력 표시(⏺)가 있으면 안 보냄', [['⏺ 결과를 정리했어요'] + no], '신뢰 창 없음(아무것도 안 보냄)', []),
  ('창 머리가 없으면 안 보냄', [['❯ No, exit', '  Yes, I trust this folder']], '신뢰 창 없음(아무것도 안 보냄)', []),
  ('선택지 아래 다른 글이 있으면 안 보냄', [no + ['다음 줄 글']], '신뢰 창 없음(아무것도 안 보냄)', []),
]
W = '창에 이 폴더 설정 경고(훅 · 미리 허용 · 폴더 더함 · 헤더 명령 · 밖 파일)가 보임(아무것도 안 보냄)'
def warn(line):   # 실제 꼴 상자의 창 머리 아래에 경고 줄 하나를 끼움
    return box[:3] + ['│ ⚠ ' + line] + box[3:]
cases += [(f'경고 줄이면 안 보냄: {w[:24]}', [warn(w), boxy, ['done']], W, []) for w in [
    'This folder configures hooks that can run commands without asking, declared in .claude/settings.json',
    'This folder pre-approves 3 tool permissions in .claude/settings.local.json:',
    'This folder adds 1 directory to the workspace in .claude/settings.json:',
    'This folder runs commands to mint HTTP headers (headersHelper), declared in .mcp.json',
    "This project's CLAUDE.md or .claude/rules imports files outside the current working directory."]]
# 첫 화면에는 없고 Enter 직전 화면에 경고가 나타나도 Enter 는 보내지 않음(화살표만)
cases.append(('누르기 직전에 경고가 생기면 Enter 안 보냄', [box, warn('This folder configures hooks that can run commands without asking')], 'Yes 줄 없음(화살표 1번 보냄, Enter 안 보냄)', None))
# 권한 모드 전환 창(한 창에 제목 두 갈래, 번호 없음, 기본 줄은 Stay in). 실제 판 코드의 선택지 순서대로 그림
BT = 'Switch to bypass permissions?'
ST = 'Auto mode can learn your environment: set it up?'
SU = 'Set up auto mode for your environment'
SW, SY, UB, AB = 'Switch to auto mode', 'Stay in default mode', 'Use bypass permissions for this session', 'Always start in bypass permissions when you launch with it'
def mode(title, cur=SY, setup=False, always=True, extra=(), opts=None):
    o = opts or ([SU] if setup else []) + ['Switch to plan mode', SW, SY, UB] + ([AB] if always else [])
    body = (['│ Setup teaches auto mode about your repos, tools, and services. It takes about a minute.', '│'] if title == ST else [])
    return (['╭─ ' + title + ' ─────╮', '│'] + body + ['│ In bypass permissions mode, Claude Code will not ask for your approval before running potentially dangerous commands.', '│']
            + list(extra) + ['│ ' + ('❯ ' if x == cur else '  ') + x for x in o]
            + ['│', '│ ↑/↓ to navigate · Enter to confirm · shift+tab to cycle · Esc to cancel', '╰──────────────╯'])
FOOT345 = ' tab to amend · ctrl+x r to report unwanted prompt · esc to cancel'   # 2.1.345 권한 창 바닥 줄(12-11 14:06 작성자 맥 당번 실화면, 소문자 · 60자 넘음)
mB, mBu, mBa = mode(BT), mode(BT, cur=UB), mode(BT, always=False)
mS, mSu, mSw = mode(ST, setup=True), mode(ST, setup=True, cur=UB), mode(ST, setup=True, cur=SW)
NP = mod.MODE_NOPRESS
cases += [
  ('bypass 창은 아무것도 안 보냄(기본 줄 Stay)', [mB, ['done']], NP, []),
  ('bypass 창 ❯ 가 bypass 줄이어도 안 보냄', [mBu, ['done']], NP, []),
  ('bypass 창 Always 줄 없는 꼴도 안 보냄', [mBa, ['done']], NP, []),
  ('제목이 둘 다 보이면 bypass 로 보고 안 보냄', [mode(ST, setup=True, extra=['│ ' + BT]), ['done']], NP, []),
  ('제목 없이 bypass 줄만 보여도 안 보냄', [mB[4:], ['done']], NP, []),
  ('auto 설정 창은 Stay in 줄만(Enter 하나)', [mS, ['done']], 'auto 설정 아니오 고름', [E]),
  ('auto 설정 창 ❯ 가 bypass 줄이면 위로 하나 뒤 Stay', [mSu, mS, ['done']], 'auto 설정 아니오 고름', [U, E]),
  ('auto 설정 창 ❯ 가 다른 모드 줄이면 안 보냄', [mSw, ['done']], 'auto 설정 창 남음 · ❯ 줄을 하나로 못 찾음(아무것도 안 보냄)', []),
  ('auto 설정 창 Stay 줄이 없으면 안 보냄', [mode(ST, setup=True, opts=[SU, 'Switch to plan mode', SW, UB]), ['done']], 'auto 설정 창 남음(아니오 줄 못 찾음, 아무것도 안 보냄)', []),
  ('auto 설정 창 위에 세션 출력 표시(⏺)면 안 보냄', [['⏺ 결과를 정리했어요'] + mS, ['done']], 'auto 설정 창 남음(아니오 줄 못 찾음, 아무것도 안 보냄)', []),
  ('auto 설정 창 Enter 뒤에도 남으면 알림', [mS, mS], 'auto 설정 창 남음(Enter 뒤에도)', [E]),
  ('신뢰 예 뒤 bypass 창은 안 보냄', [no, yes, mB, ['done']], '예 고름 · ' + NP, [D, E]),
  ('신뢰 예 뒤 auto 설정 창은 Stay', [no, yes, mS, ['done']], '예 고름 · auto 설정 아니오 고름', [D, E, E]),
]
for name, scr, want, wsent in cases:
    sent.clear(); mod.__dict__['run'] = mk(scr)
    if os.path.exists(mod.OPENED): os.remove(mod.OPENED)
    mod.opened_record(OPEN_OUT)
    got = mod.trust_yes('term_x')
    good = got == want and (sent == wsent if wsent is not None else E not in sent)
    ok += good
    print('통과' if good else '실패', name, '|', got, sent)
# 문서 글이 접혀 두 글귀가 붙어 보여도 ❯ 가 없으면 창 아님(10판 수정 4 작업 끝 검토)
doc = ['폴더 신뢰 창(번호 없이 "No, exit" 위 ·', '"Yes, I trust this folder" 아래)에는 "1" 이 먹지 않습니다', '', '❯ ']
# 지휘자가 --opened 로 적지 않았거나 120초가 지난 탭에는 아무것도 보내지 않음
lim = []
for label, setup in [('적지 않은 탭', lambda: None), ('120초 지난 탭', lambda: json.dump({'term_x': mod.time.time() - 121}, open(mod.OPENED, 'w'))),
                     ('다른 핸들만 적힘', lambda: mod.opened_record(json.dumps({'handle': 'term_y'}))), ('핸들 없는 출력', lambda: mod.opened_record('not json'))]:
    sent.clear(); mod.__dict__['run'] = mk([no, yes, ['done']])
    if os.path.exists(mod.OPENED): os.remove(mod.OPENED)
    setup()
    got = mod.trust_yes('term_x')
    good = got.startswith('지휘자가 --opened') and sent == []
    lim.append(good)
    print('통과' if good else '실패', label, '|', got, sent)
# 적지 않은 탭이어도 auto mode 창은 아니오를 고름(계정 전환으로 다시 연 탭 등). 신뢰 예만 막힘
sent.clear(); mod.__dict__['run'] = mk([aY, aN, ['done']])
if os.path.exists(mod.OPENED): os.remove(mod.OPENED)
got = mod.trust_yes('term_x'); good = got == 'auto mode 아니오 고름' and sent == [D, E]
lim.append(good); print('통과' if good else '실패', '적지 않은 탭의 auto 창은 아니오 |', got, sent)
for label, scr, want, wsent in [('적지 않은 탭의 bypass 창은 안 보냄', [mB, ['done']], NP, []), ('적지 않은 탭의 auto 설정 창은 Stay', [mS, ['done']], 'auto 설정 아니오 고름', [E])]:
    sent.clear(); mod.__dict__['run'] = mk(scr)
    if os.path.exists(mod.OPENED): os.remove(mod.OPENED)
    got = mod.trust_yes('term_x'); good = got == want and sent == wsent
    lim.append(good); print('통과' if good else '실패', label, '|', got, sent)
# 감시 루프: 모드 창은 2분 넘게 남으면 그 창 글로만 깨우고 일반 허용 창 길([허용 창])로 넘기지 않음. 글은 그 탭에 아무것도 보내지 않음
import io, contextlib
def watch(scr, drawn=None):   # drawn: 그려진 화면(--screen) 읽기가 기본 읽기(stream)와 다를 때
    try:
        os.remove(mod.PROMPT_STATE)   # 앞 시험의 2분 시계(상태 파일)가 남지 않게
    except OSError:
        pass
    clock = {'t': 1_000_000.0}
    def now():
        clock['t'] += 20
        return clock['t']
    fake_t = types.SimpleNamespace(time=now, sleep=lambda s: None, strftime=mod.time.strftime, localtime=mod.time.localtime)
    snd = []
    def run(*a):
        if a[:2] == ('terminal', 'list'):
            return json.dumps({'result': {'terminals': [{'handle': 'term_w', 'tabId': 't1', 'leafId': 'l1'}]}})
        if a[:2] == ('terminal', 'read'):
            v = drawn if drawn is not None and '--screen' in a else scr
            return json.dumps({'result': {'terminal': {'source': 'screen', 'tail': (v() if callable(v) else v) + ['──────── 작업 세션 ─']}}})
        if a[:2] == ('terminal', 'send'):
            snd.append(a)
        return ''
    keep = {k: mod.__dict__.get(k) for k in ('time', 'run', 'sync_plan', 'agents', 'goal_rows', 'new_anomalies', 'deferred', 'save_deferred', 'posted', 'hold_prompt', 'closed_worktrees')}
    mod.__dict__.update(time=fake_t, run=run, sync_plan=lambda: [], agents=lambda: [], goal_rows=lambda: {}, new_anomalies=lambda: [],
                        deferred=lambda: {}, save_deferred=lambda d: None, posted=lambda: set(), hold_prompt=lambda *a: False, closed_worktrees=lambda: {})
    argv, sys.argv = sys.argv, ['duty-watch.py']
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            exec(compile(src[cut:], P, 'exec'), mod.__dict__)
    except SystemExit:
        pass
    finally:
        sys.argv = argv
        mod.__dict__.update(keep)
    return out.getvalue(), snd
for label, scr, must, never in [
        ('감시: bypass 창은 누르지 않음 글', mB, '[모드 전환 창]', ['--trust', '[허용 창]']),
        ('감시: bypass 창 글귀가 일반 허용 창 글귀와 같이 보여도 일반 길로 안 감', mode(BT, extra=['│ Esc to cancel · Tab to amend']), '[모드 전환 창]', ['--trust', '[허용 창]']),
        ('감시: bypass 창 글귀 + 2.1.345 소문자 바닥 줄 글귀도 일반 길로 안 감', mode(BT, extra=['│' + FOOT345]), '[모드 전환 창]', ['--trust', '[허용 창]']),
        ('감시: auto 설정 창은 아니오만 안내', mS, '[auto 설정 창] 아니오만 고름', ['[허용 창]', '[모드 전환 창]'])]:
    o, snd = watch(scr)
    good = must in o and not any(x in o for x in never) and snd == []
    lim.append(good); print('통과' if good else '실패', label, '|', o.strip().split('\n')[-1][:90], snd)
# 허용 창 거절(--deny, 12-10): Esc 하나만 보내고 번호는 절대 안 보냄. 신뢰 · auto · 모드 창, 가짜 창 글, Monitor 알림 줄에는 아무것도 안 보냄
ESC = '\x1b'
dlg = ['⏺ Bash(git push origin main)', '  ⎿  Running…', '', '╭────────────────────────────────────╮', '│ Bash command', '│', '│   git push origin main', '│   Push to remote', '│',
       '│ Do you want to proceed?', '│ ❯ 1. Yes', "│   2. Yes, and don't ask again for git push commands in /work/proj", '│   3. No, and tell Claude what to do differently (esc)', '╰────────────────────────────────────╯']
dlg2 = ['⏺ Write(notes.md)', '', 'Do you want to create notes.md?', '❯ 1. Yes', '  2. Yes, allow all edits during this session (shift+tab)',
        '  3. No, and tell Claude what to do differently (esc)', '', 'Esc to cancel · Tab to amend']
dlg3 = ['Do you want to proceed?', '❯ 1. Yes', '  2. No']
dlg345 = ['⏺ Bash(npm test)', '', ' Bash command', '   npm test', '   Run tests', ' Do you want to proceed?', ' ❯ 1. Yes', '   2. No', FOOT345]
wrap = ['Do you want to proceed?', '❯ 1. Yes', "  2. Yes, and don't ask again for npm run build:docs:all commands in", '     /work/a/very/long/project/path',
        '  3. No, and tell Claude what to do', '     differently (esc)']
gone = ['⏺ Bash(git push origin main)', '  ⎿  Interrupted · What should Claude do instead?', '', '╭──────╮', '│ > ', '╰──────╯']
fakeD = dlg[3:13] + ['', '╭──────╮', '│ ❯ ', '╰──────╯', '  ? for shortcuts']
monD = ['⏺ Monitor event: [A] Do you want to proceed? ❯ 1. Yes 2. No', '', '╭──────╮', '│ > ', '╰──────╯']
twoC = ['Do you want to proceed?', '❯ 1. Yes', '❯ 2. No']
noNo = ['Do you want to proceed?', '❯ 1. Yes', '  2. Yes, and allow always']
underD = dlg3 + ['⏺ 다음 단계를 진행해요']
NOT = '거절할 허용 창 모양이 아님(아무것도 안 보냄)'
def arm(scr0, h='term_x', t0=1000.0):
    # 감시가 깨울 때처럼 그 창을 상태 파일에 적고 알림에 찍힐 열쇠를 돌려줌
    rec = [mod.prompt_shape(h, mod.prompt_tail(scr0)), t0]
    mod.save_prompt_seen({h: rec})
    return mod.occ_key(rec)
monL = ['⏺ Monitor event: [A] 다른 탭 화면을 옮긴 알림이 길어 꺾임', '  Do you want to proceed? ❯ 1. Yes 2. No', '', '╭──────╮', '│ > ', '╰──────╯']
inbox = dlg3 + ['', '╭──────╮', '│ > ', '╰──────╯', '  ? for shortcuts']
chatNo = ['⏺ 고를 것:', '  ❯ 1. Yes', '  2. No', '', '> ']
exitD = ['Do you want to proceed?', '❯ 1. Yes', '  2. No, exit']   # 신뢰 글귀 없이 No, exit 만(Esc 가 Claude 를 끌 수 있는 꼴)
padD = dlg + [''] * 20
for label, scr, want, wsent in [
        ('세 줄 창(2 가 예 + 다시 묻지 않기)은 Esc 하나', [dlg, gone], '거절함(Esc)', [ESC]),
        ('편집 창 · 2.1.340 바닥 줄(Esc to cancel · Tab to amend) 꼴도 Esc 하나', [dlg2, gone], '거절함(Esc)', [ESC]),
        ('2.1.345 권한 창 실화면(❯ 1. Yes · 2. No · 소문자 바닥 줄)도 Esc 하나', [dlg345, gone], '거절함(Esc)', [ESC]),
        ('2.1.345 실화면 윈도우 꼴(CRLF)도 Esc 하나', [[x + '\r' for x in dlg345], gone], '거절함(Esc)', [ESC]),
        ('두 줄 창도 번호 대신 Esc', [dlg3, gone], '거절함(Esc)', [ESC]),
        ('긴 선택지가 꺾여도 Esc', [wrap, gone], '거절함(Esc)', [ESC]),
        ('Esc 뒤에도 남으면 알림판으로', [dlg, dlg], '창 남음(Esc 뒤에도, 알림판 할 일로)', [ESC]),
        ('신뢰 창에는 Esc 도 안 보냄(Claude 꺼짐)', [box], '신뢰 창이라 Esc 도 안 보냄(알림판 할 일로)', []),
        ('auto mode 창에는 안 보냄', [aY], 'auto 창이라 Esc 도 안 보냄(알림판 할 일로)', []),
        ('bypass 전환 창에는 안 보냄', [mB], '모드 전환 창이라 Esc 도 안 보냄(알림판 할 일로)', []),
        ('지난 출력의 창 글 아래 입력 칸이 있으면 안 보냄', [fakeD], NOT, []),
        ('Monitor 알림 줄에 옮겨 적힌 창 글에는 안 보냄', [monD], NOT, []),
        ('❯ 가 둘이면 안 보냄', [twoC], NOT, []),
        ('No 줄이 없으면 안 보냄', [noNo], NOT, []),
        ('선택지 아래 세션 출력이 있으면 안 보냄', [underD], NOT, []),
        ('창 없음', [['hello']], NOT, []),
        ('창 아래 빈 줄이 많아도(새 탭 · /clear 뒤) Esc', [padD, gone], '거절함(Esc)', [ESC]),
        ('꺾인 Monitor 알림 둘째 줄의 창 글에는 안 보냄', [monL], NOT, []),
        ('창 글 아래 > 입력 칸 · ? for shortcuts 면 안 보냄', [inbox], NOT, []),
        ('대화 글 번호 목록이 No 로 끝나고 > 입력 칸이면 안 보냄', [chatNo], NOT, []),
        ('No, exit 줄(신뢰 창 꼴)에는 안 보냄', [exitD], NOT, [])]:
    sent.clear(); mod.__dict__['run'] = mk(scr)
    got = mod.deny_prompt('term_x', arm(scr[0]))
    good = got == want and sent == wsent and not any(s.strip().isdigit() or s == E for s in sent)
    lim.append(good); print('통과' if good else '실패', '거절:', label, '|', got, [repr(s) for s in sent])
sent.clear(); mod.__dict__['run'] = lambda *a: (_ for _ in ()).throw(RuntimeError('읽기 실패')) if a[:2] == ('terminal', 'read') else sent.append(a[-1])
got = mod.deny_prompt('term_x', 'ab' * 8); good = got == '화면 못 읽음(아무것도 안 보냄)' and sent == []
lim.append(good); print('통과' if good else '실패', '거절: 화면 못 읽으면 안 보냄 |', got, sent)
# 열쇠: 깨운 그 창일 때만. 열쇠가 없거나 다르면(그새 사람이 누르고 새 창이 뜸) 아무것도 안 보냄
dlgF = [x.replace('│   git push origin main', '│   git push --force origin main') for x in dlg]   # 선택지 글은 같고 창 속 명령만 다름
dlgE1 = ['⏺ Update(notes.md)', '', '╭────╮', '│ Edit file', '│ 1 - old', '│ 1 + new A', '│', '│ Do you want to make this edit to notes.md?', '│ ❯ 1. Yes',
         '│   2. Yes, allow all edits during this session (shift+tab)', '│   3. No, and tell Claude what to do differently (esc)', '╰────╯']
dlgE2 = [x.replace('new A', 'new B') for x in dlgE1]
kA = arm(dlg)
for label, key, scr, want in [
        ('열쇠 없으면 안 보냄', '', [dlg], '열쇠를 주세요'),
        ('깨운 뒤 명령만 다른 창(push → push --force)이 떴으면 안 보냄', kA, [dlgF], '깨운 그 창이 아님'),
        ('같은 창이면 위쪽 진행 줄이 바뀌어도 같은 열쇠', kA, [['  ⎿  +7 more tool uses'] + dlg, gone], '거절함(Esc)'),
        ('같은 파일 편집이라도 diff 가 다른 창이면 안 보냄', 'E1', [dlgE2], '깨운 그 창이 아님'),
        ('감시 기록이 없으면 안 보냄', 'none', [dlg], '깨운 그 창이 아님'),
        ('닫혔다 다시 뜬 같은 창(처음 본 시각이 다름)은 안 보냄', 'again', [dlg], '깨운 그 창이 아님')]:
    if key == 'E1':
        key = arm(dlgE1)
    elif key == 'none':
        key = arm(dlg); mod.save_prompt_seen({})
    elif key == 'again':
        key = arm(dlg, t0=1000.0); arm(dlg, t0=5000.0)
    else:
        arm(dlg)
    sent.clear(); mod.__dict__['run'] = mk(scr)
    got = mod.deny_prompt('term_x', key)
    good = got.startswith(want) and (sent == [ESC] if want == '거절함(Esc)' else sent == [])
    lim.append(good); print('통과' if good else '실패', '거절 열쇠:', label, '|', got, [repr(s) for s in sent])
# 감시: 보통 허용 창은 2분 넘게 남았을 때 --deny 안내로 깨우고(탭에는 아무것도 안 보냄), Monitor 알림 줄만 있는 화면은 허용 창으로 깨우지 않음
for label, scr, must, never in [
        ('감시: 보통 허용 창은 2분 뒤 --deny 안내(핸들 + 열쇠)', dlg, '--deny term_w KEY', ['--trust', '[모드 전환 창]']),
        ('감시: 창 위 진행 줄이 읽을 때마다 바뀌어도 2분 시계는 이어 셈', (lambda c=[0]: (c.__setitem__(0, c[0] + 1), ['  ⎿  +%d more tool uses' % c[0]] + dlg)[1]), '[허용 창] 2분 넘게 남음', ['--trust']),
        ('감시: Monitor 알림 줄은 허용 창 아님', monD, '시간 끝', ['[허용 창]'])]:
    o, snd = watch(scr)
    if 'KEY' in must:   # 알림의 열쇠가 상태 파일에 적힌 창(처음 본 시각 포함)의 열쇠와 같아야 --deny 가 받음
        rec = mod.prompt_seen().get('term_w')
        must = must.replace('KEY', mod.occ_key(rec) if rec else '기록 없음')
    good = must in o and not any(x in o for x in never) and snd == []
    lim.append(good); print('통과' if good else '실패', label, '|', o.strip().split('\n')[-1][:90], snd)
# 감시: 맨 아래 3줄이 입력 칸 꼬리면 위쪽 글귀(지시 글 · 지난 창 글 · diff)로 깨지 않음, 창이 입력 칸을 가리면 깸(12-11).
#   윈도우(Orca 윈도우판의 Claude Code)도 맨 아래 꼴이 같은지: 줄 끝 \r(CRLF) · 입력 줄 > · 선택 줄 > 1.(유니코드 못 쓰는 터미널의 대체 글자)로 같은 판정
past = ['⏺ 지휘자 지시: 창이 뜨면 아래처럼 보여요', '  Do you want to proceed?', '  ❯ 1. Yes', '    2. No', '']
inB = ['╭────────────────╮', '│ >              │', '╰────────────────╯', '  ⏵⏵ bypass permissions on (shift+tab to cycle)']
inN = ['────────────────', '❯ ', '────────────────', '  ? for shortcuts']
inP = ['╭────────────────╮', '│ >              │', '╰────────────────╯', '  ⏸ plan mode on (shift+tab to cycle)']
permN = dlg345   # 2.1.345 권한 창 실화면 꼴(❯ 1. Yes · 2. No · 소문자 바닥 줄)
permNF = ['⏺ Bash(npm test)', '', ' Bash command', '   npm test', '   Run tests', ' Do you want to proceed?', ' ❯ 1. Yes',
          "   2. Yes, and don't ask again for npm test commands in /work/proj", '   3. No, and tell Claude what to do differently (esc)']   # 바닥 줄이 아예 없는 꼴(앞으로의 판 대비)
editN = ['⏺ Write(notes.md)', '', ' Do you want to create notes.md?', ' ❯ 1. Yes', '   2. Yes, allow all edits during this session (shift+tab)',
         '   3. No, and tell Claude what to do differently (esc)']
modeN = [x for x in mB if 'to navigate' not in x]   # 모드 전환 창 바닥 줄이 없는 꼴(맨 아래가 Use bypass permissions for … 선택지 · 테두리)
crlf = lambda ls: [x + '\r' for x in ls]
winP = lambda ls: [x.replace('❯', '>') for x in ls]
# 실측 쉬는 화면 꼴(키트 slack-conductor 시험의 screens.json live-2 · live-5): 빈 ❯ 입력 줄 아래 모드 줄, 그 아래에 /rc · 백그라운드 작업 · 업데이트 알림 줄
NAMEL, RULE = '─' * 40 + ' 세션 - main ─', '─' * 60
live2 = [NAMEL, '❯', RULE, '  ⏵⏵ bypass permissions on · 4 shells · ⧉ page · ↓ to manage       2% until auto-compact', '                  /rc',
         '  ⏺ main', '  ◯ general-purpose  waiting on 1 shell · since 3:17 AM']
live5 = [NAMEL, '❯', RULE, '  ⏵⏵ bypass permissions on (shift+tab to cycle) · ⧉ page', '            ✔ Update installed · Restart to update',
         '            new task? /clear to save 200k tokens', '                  /rc']
draft = [NAMEL, '❯ 이따 볼 것', RULE, '  ⏵⏵ bypass permissions on (shift+tab to cycle)', '                  /rc', '  ⏺ main']
slash = [NAMEL, '❯ /re', RULE, '  /remote-control     Connect this terminal for remote-control sessions', '  /release-notes      View release notes']
# 작업 끝 검토 둘째 바퀴: 모드 전환 창 바닥 줄이 테두리 · 꺾임으로 아래에서 넷째 줄 위로 밀린 꼴, 꺾인 선택지 둘째 줄이 > 로 시작하는 권한 창
mPush = mB[:-1] + ['│', mB[-1]]
mWrap = [y for x in mB for y in (['│ ↑/↓ to navigate · Enter to confirm · shift+tab to cycle · Esc', '│ to cancel'] if 'to navigate' in x else [x])]
wrapGT = [' Do you want to proceed?', ' ❯ 1. Yes', '   2. Yes, and always allow echo hi', '      > /tmp/x * from this project', '   3. No, and tell Claude what to do differently (esc)']
automN = ['  Make auto mode your default permission mode?', '  Auto mode lets Claude handle permission prompts automatically.',
          '  ❯ Yes, set auto mode as my default permission mode', '    No, keep bypass permissions']
for label, scr, must, never in [
        ('감시: 위쪽 창 글 + 쉬는 화면 live-2 꼴(모드 줄 아래 /rc · 백그라운드 줄) → 안 깸', past + live2, '시간 끝', ['[허용 창]']),
        ('감시: 위쪽 창 글 + 쉬는 화면 live-5 꼴(모드 줄 아래 업데이트 · /clear 줄) → 안 깸', past + live5, '시간 끝', ['[허용 창]']),
        ('감시: 위쪽 창 글 + 입력 칸 초안 글(아래 모드 줄 · 백그라운드 줄) → 안 깸', past + draft, '시간 끝', ['[허용 창]']),
        ('감시: 위쪽 창 글 + 슬래시 명령 목록 → 안 깸', past + slash, '시간 끝', ['[허용 창]']),
        ('감시: 위쪽 대화 글에 ❯ 1. Yes 가 있고 맨 아래가 입력 칸(⏵⏵ bypass permissions on) → 안 깸', past + inB, '시간 끝', ['[허용 창]']),
        ('감시: 위쪽 창 글 + 맨 아래 빈 ❯ 입력 줄 · ? for shortcuts → 안 깸', past + inN, '시간 끝', ['[허용 창]']),
        ('감시: 위쪽 창 글 + 계획 모드 입력 칸(⏸) → 안 깸', past + inP, '시간 끝', ['[허용 창]']),
        ('감시: 위쪽에 신뢰 창 글귀 + 맨 아래 입력 칸 → 안 깸(10분 뒤 한 번 깨움도 없음)', ['⏺ 설명: Yes, I trust this folder 와 No, exit 줄이 있어요', ''] + inB, '시간 끝', ['[허용 창]', '[신뢰']),
        ('감시: 2.1.345 권한 창 실화면(❯ 1. Yes · 2. No · 소문자 바닥 줄) → 깸', permN, '[허용 창] 2분 넘게 남음', ['--trust']),
        ('감시: 권한 창 바닥 줄이 아예 없는 꼴 → 깸', permNF, '[허용 창] 2분 넘게 남음', ['--trust']),
        ('감시: 2.1.345 실화면 바닥 줄만 남은 꼴(창 머리 · ❯ 1. Yes 가 화면 위로 밀림) → 창 모양 아님으로 10분 뒤 한 번 깸(12-21 원본 438d1e9)', [' Do you want to', '   2. No', FOOT345], '[허용 창 글귀, 창 모양 아님', ['--trust', '--deny term_']),
        ('감시: 편집 창 선택지의 (shift+tab) 은 입력 칸 꼬리가 아님 → 깸', editN, '[허용 창] 2분 넘게 남음', ['--trust']),
        ('감시: 모드 전환 창(Use bypass permissions for …, 바닥 줄 없음) → 깸', modeN, '[모드 전환 창]', ['--trust', '[허용 창]']),
        ('감시: 모드 전환 창 바닥 줄에 shift+tab to cycle 가 있어도 → 깸', mB, '[모드 전환 창]', ['--trust', '[허용 창]']),
        ('감시: 모드 전환 창 바닥 줄이 테두리로 넷째 줄 위로 밀려도 → 깸', mPush, '[모드 전환 창]', ['--trust', '[허용 창]']),
        ('감시: 모드 전환 창 바닥 줄이 꺾여 밀려도 → 깸', mWrap, '[모드 전환 창]', ['--trust', '[허용 창]']),
        ('감시: 꺾인 선택지 둘째 줄이 > 로 시작하는 권한 창 → 깸', wrapGT, '[허용 창] 2분 넘게 남음', ['--trust']),
        ('감시(윈도우 CRLF · > 입력 줄): 위쪽 창 글 + 맨 아래 입력 칸 → 안 깸', crlf(winP(past + inN)), '시간 끝', ['[허용 창]']),
        ('감시(윈도우 CRLF · > 선택 줄): 2.1.345 권한 창 실화면 꼴 → 깸', crlf(winP(permN)), '[허용 창] 2분 넘게 남음', ['--trust']),
        ('감시(윈도우 CRLF · > 선택 줄): 권한 창 바닥 줄이 아예 없는 꼴 → 깸', crlf(winP(permNF)), '[허용 창] 2분 넘게 남음', ['--trust']),
        ('감시(윈도우 CRLF): 모드 전환 창 → 깸', crlf(mB), '[모드 전환 창]', ['--trust', '[허용 창]'])]:
    o, snd = watch(scr)
    good = must in o and not any(x in o for x in never) and snd == []
    lim.append(good); print('통과' if good else '실패', label, '|', o.strip().split('\n')[-1][:90], snd)
# 입력 칸 판정은 그려진 화면(--screen)으로만: 기본 읽기(stream)는 다시 그린 줄이 겹쳐 끝줄을 믿을 수 없다(키트 작업 끝 검토)
for label, scr, drawn, must, never in [
        ('감시: 기본 읽기 끝은 옛 입력 칸 꼬리인데 그려진 화면은 권한 창 → 깸', past + inB, permN, '[허용 창] 2분 넘게 남음', ['--trust']),
        ('감시: 기본 읽기는 창처럼 보여도 그려진 화면이 입력 칸 → 안 깸', permN, past + inB, '시간 끝', ['[허용 창]'])]:
    o, snd = watch(scr, drawn)
    good = must in o and not any(x in o for x in never) and snd == []
    lim.append(good); print('통과' if good else '실패', label, '|', o.strip().split('\n')[-1][:90], snd)
ai = [(mod.at_input(past + inB), True), (mod.at_input(crlf(winP(past + inN))), True), (mod.at_input(permN), False), (mod.at_input(editN), False),
      (mod.at_input(mB), False), (mod.at_input(modeN), False), (mod.at_input([]), False), (mod.at_input(None), False), (mod.at_input(inB + ['', '', '']), True),
      (mod.at_input(past + live2), True), (mod.at_input(past + live5), True), (mod.at_input(past + draft), True), (mod.at_input(past + slash), True),
      (mod.at_input(automN), False), (mod.at_input(crlf(winP(automN))), False), (mod.at_input(draft[:2]), False), (mod.at_input(permNF), False),
      (mod.at_input(mPush + ['─' * 20 + ' 작업 세션 ─']), False), (mod.at_input(mWrap + ['─' * 20 + ' 작업 세션 ─']), False), (mod.at_input(wrapGT), False),
      (mod.at_input(crlf(winP(mPush))), False)]
# 2.1.345 바닥 줄은 대소문자 없이 창 바닥 줄 · 허용 창 글귀로 봄, 세션이 일하는 줄(esc to interrupt)은 바닥 줄이 아님
fp = [(bool(mod.FOOTER.search(FOOT345)), True), (bool(mod.PROMPT.search(FOOT345)), True), (bool(mod.FOOTER.search('✻ Working… (esc to interrupt)')), False),
      (bool(mod.FOOTER.search('  ⏵⏵ bypass permissions on · esc to interrupt')), False), (bool(mod.PROMPT.search('ctrl+x r 로 신고')), False)]
good = all(a == b for a, b in fp)
lim.append(good); print('통과' if good else '실패', '2.1.345 바닥 줄 판정(FOOTER · PROMPT) 다섯', '|', [a for a, b in fp])
good = all(a == b for a, b in ai)
lim.append(good); print('통과' if good else '실패', f'at_input 판정 {len(ai)}', '|', [a for a, b in ai])
ok += sum(lim); cases += [None] * len(lim)
mod.opened_record(OPEN_OUT); os.chmod(mod.OPENED, 0o644); mod.opened_record(OPEN_OUT)   # 앞서 644 로 있던 파일도 600 으로
st = os.stat(mod.OPENED).st_mode & 0o777
# 명령 줄 --opened: 받은 출력을 그대로 다시 찍고 핸들을 적음(임시 폴더의 사본으로)
import subprocess
cp = shutil.copy(P, os.path.join(_tmp, 'cli.py'))
r = subprocess.run([sys.executable, '-I', cp, '--opened'], input=OPEN_OUT, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)   # 자식은 UTF-8 로 씀(윈도우 기본 코드 페이지로 읽으면 깨짐)
rec = json.load(open(os.path.join(_tmp, 'state', 'opened-tabs.json'), encoding='utf-8'))
good = r.stdout == OPEN_OUT and 'term_x' in rec and '적음' in r.stderr
print('통과' if good else '실패', '--opened 명령 줄 |', r.stderr.strip()[:80]); ok += good; cases.append(None)
print('통과' if st == 0o600 else '실패', '기록 파일 600 |', oct(st)); ok += st == 0o600; cases.append(None)
# 실제 Claude Code 판의 창 글귀 대조(이 맥에 판이 있을 때만): 감시 · 누르기가 찾는 글귀가 실행 파일에 그대로 있나. 판이 글귀를 바꾸면 여기서 먼저 걸림
import glob, mmap
_vs = sorted((v for v in glob.glob(os.path.expanduser('~/.local/share/claude/versions/*')) if os.path.isfile(v)), key=os.path.getmtime)   # 12-16 무렵부터 bundles/ 폴더가 같이 있음(판 이름은 그 안 실행 파일로 가는 링크)
if _vs:
    _want = ['Is this a project you created or one you trust', 'Yes, I trust this folder', 'No, exit', 'Make auto mode your default permission mode',
             'Yes, set auto mode as my default', 'No, keep ', 'This folder configures hooks', 'These will apply without asking', 'External imports',
             BT, ST, 'Stay in ', UB, AB, 'Use bypass permissions for ', SU,
             'No, and tell Claude what to do differently', "and don't ask again", 'Do you want to proceed?', 'Esc to cancel']
    with open(_vs[-1], 'rb') as _f, mmap.mmap(_f.fileno(), 0, access=mmap.ACCESS_READ) as _m:
        # 첫 글자 소문자로 바뀐 꼴은 실제로 바뀐 두 글귀(2.1.353 「is this a project」 · 「esc to cancel」, 감시 정규식도 대소문자 없이 봄)만 받는다.
        # 다른 글귀(예: 신뢰 창 훅 경고)가 바뀌면 대소문자를 가리는 정규식이 놓치니 여기서 걸려야 한다(키트 작업 끝 검토 12-21)
        _lc = {'Is this a project you created or one you trust', 'Esc to cancel'}
        _miss = [w for w in _want if _m.find(w.encode()) < 0 and not (w in _lc and _m.find((w[:1].lower() + w[1:]).encode()) >= 0)]
    _re_ok = all(r.search(w) for r, w in ((mod.TRUST, _want[1]), (mod.TRUST_NO, _want[2]), (mod.AUTO, _want[4]), (mod.AUTO_NO, 'No, keep default'), (mod.SPECIAL, _want[0]), (mod.SPECIAL, 'is this a project you created or one you trust'), (mod.TRUST_WARN, _want[6]),
                                            (mod.BYPASS, BT), (mod.SETUP, ST), (mod.MODE_STAY, SY), (mod.MODE_BYPASS, UB), (mod.MODE_BYPASS, AB), (mod.SPECIAL, BT), (mod.SPECIAL, ST),
                                            (mod.DENY_NO, '  3. No, and tell Claude what to do differently (esc)'), (mod.PROMPT, 'Do you want to proceed?')))
    good = not _miss and _re_ok
    print('통과' if good else '실패', '실제 판 창 글귀 대조 |', os.path.basename(_vs[-1]), '없는 글귀:', _miss or '없음', '정규식:', _re_ok); ok += good; cases.append(None)
else:
    print('건너뜀 실제 판 창 글귀 대조(이 맥에 ~/.local/share/claude/versions 없음)')
kinds = [(mod.dialog_kind(mB), '모드 전환'), (mod.dialog_kind(mBu), '모드 전환'), (mod.dialog_kind(mS), 'auto 설정'), (mod.dialog_kind(mB[4:]), '모드 전환'),
         (mod.dialog_kind(mode(ST, setup=True, extra=['│ ' + BT])), '모드 전환'), (mod.dialog_kind(mSw), None),
         (mod.dialog_kind(no), '신뢰'), (mod.dialog_kind(box353), '신뢰'), (mod.dialog_kind(aY), 'auto'), (mod.dialog_kind(chat), None), (mod.dialog_kind(None), None), (mod.dialog_kind(doc), None)]
kok = sum(a == b for a, b in kinds)
print(f'trust_yes {ok}/{len(cases)} · dialog_kind {kok}/{len(kinds)}')
shutil.rmtree(_tmp, ignore_errors=True)
sys.exit(0 if ok == len(cases) and kok == len(kinds) else 1)
