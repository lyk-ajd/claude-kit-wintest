"""duty-watch.py 의 허용 창 거절(--deny) · 계정 복사 창 · 허용 창 판정 시험(12-21 원본 438d1e9 를 키트에 옮김).
진짜 Orca 에 닿지 않는다: duty-watch.py 를 임시 폴더에 둔 셈으로 불러(상태 파일도 임시 폴더) run 을 가짜 화면으로 바꿔 끼운다.
  python3 -I .claude/conductor/lib/test_duty_watch.py
지키는 것:
(1) 인자: --deny <핸들> <열쇠> 를 빼고 남은 위치 인자(시간 · 건너뛸 이름)는 그대로, 열쇠가 없으면 둘만 뺌, --hook-ok 는 위치 인자가 아님
(2) --deny 는 Esc 하나만 보내고 번호 · 엔터는 보내지 않음. 신뢰 · auto · 모드 전환 · 계정 복사 · 스스로 막히는 · 훅 표시 창, 지난 출력 · 대화 글 속 창 글에는 아무것도 안 보냄
    (거절 사례에 실화면 이름 테두리 줄 · 머리 줄과 선택지 사이에 상자가 낀 창 · 윈도우 「> 1.」 선택 표시를 더함)
(3) 열쇠: 깨운 그 창일 때만 보냄(push → push --force, diff 만 다른 편집 창, 닫혔다 다시 뜬 창은 다른 열쇠), 위쪽 진행 줄이 바뀌어도 같은 열쇠
(4) 감시: 보통 허용 창은 2분 뒤 --deny 안내(열쇠 = 상태 파일 기록), 입력 칸 위 diff 본문 「❯ 1. Yes」는 안 깸(그려진 화면을 못 읽어도),
    창 모양이 아닌 글귀는 10분 전엔 안 깸, 계정 복사 창 둘은 2분 뒤 [계정 복사 창] 으로 깨우고 아무것도 안 보냄, 대화 글 속 계정 문구는 안 깸,
    남은 시각이 바뀌는 스스로 막히는 창은 같은 시계로 이어 셈, 감시는 어떤 탭에도 키를 보내지 않음
(5) Orca 알림: 계정 복사 창은 그 탭을 Orca 알림에 띄우고 당번을 깨우지 않음(건너뛸 이름 · --scope 밖도), 못 띄운 탭만 깨움. 벨이 켠 읽지 않음 표시는 새 답으로 안 봄
    (벨 도구 자체는 test_orca_bell.py)
키트에서만: 당번은 예를 누르지 않아 push 창도 보통 허용 창 안내만 붙고, 훅 표시 창은 「flagged by a hook」 글귀로만 가른다.
출력: 줄마다 「통과 …」 · 「틀림 …」, 끝 줄 「맞음 n / 틀림 m / 전체 k」. 틀림이 있으면 끝 코드 1."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8')
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(os.path.dirname(HERE), 'duty-watch.py')
SRC = open(P, encoding='utf-8').read()
CUT = SRC.index('if TRUST_H is not None:')
TMP = tempfile.mkdtemp()
shutil.copytree(HERE, os.path.join(TMP, 'lib'), ignore=shutil.ignore_patterns('__pycache__', 'test_*'))
os.makedirs(os.path.join(TMP, 'state'), exist_ok=True)
ok_n, bad = 0, []


def check(label, ok, detail=''):
    global ok_n
    if ok:
        ok_n += 1
        print('통과 ' + label)
    else:
        bad.append(label)
        print('틀림 ' + label + (': ' + str(detail) if detail else ''))


def load(argv):
    m = types.ModuleType('dw')
    m.__dict__['__file__'] = os.path.join(TMP, 'duty-watch.py')
    keep, sys.argv = sys.argv, argv
    try:
        exec(compile(SRC[:CUT], P, 'exec'), m.__dict__)
    finally:
        sys.argv = keep
    return m


# (1) 인자
a = load(['duty-watch.py', '--deny', 'term_x', '0123456789abcdef', '240', 'X'])
check('인자: --deny 핸들 열쇠 뒤 위치 인자 그대로', (a.DENY_H, a.DENY_KEY, a.LIMIT, 'X' in a.SKIP) == ('term_x', '0123456789abcdef', 240.0, True),
      (a.DENY_H, a.DENY_KEY, a.LIMIT, a.SKIP))
a = load(['duty-watch.py', '--deny', 'term_x', '240', 'X', '--hook-ok'])
check('인자: 열쇠가 없으면 둘만 빼고, --hook-ok 는 위치 인자 아님', (a.DENY_H, a.DENY_KEY, a.LIMIT, 'X' in a.SKIP, a.HOOK_OK, '--hook-ok' in a.SKIP) ==
      ('term_x', '', 240.0, True, True, False), (a.DENY_H, a.DENY_KEY, a.LIMIT, a.SKIP, a.HOOK_OK))
a = load(['duty-watch.py', '240', '--allow-all', '지휘자 - 당번'])
check('인자: --deny 가 없으면 그대로', (a.DENY_H, a.LIMIT, '지휘자 - 당번' in a.SKIP) == (None, 240.0, True), (a.DENY_H, a.LIMIT, a.SKIP))
cp = shutil.copy(P, os.path.join(TMP, 'cli.py'))
r = subprocess.run([sys.executable, '-I', cp, '--deny', 'term_x'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
check('명령 줄: 열쇠 없이 --deny 면 아무것도 안 보내고 안내만', r.stdout.startswith('열쇠를 주세요') and r.returncode == 0, (r.stdout[:80], r.stderr[-200:]))

mod = load(['duty-watch.py', '--check'])
mod.time.sleep = lambda s: None
sent = []


def mk(screens, drawn=True):
    st = {'i': 0}

    def run(*a):
        if a[:2] == ('terminal', 'read'):
            sc = screens[min(st['i'], len(screens) - 1)]
            src = 'screen' if drawn or '--screen' not in a else 'stream'
            return json.dumps({'result': {'terminal': {'source': src, 'tail': sc}}})
        if a[:2] == ('terminal', 'send'):
            sent.append(a[-1])
            st['i'] += 1
        return ''
    return run


ESC, E = '\x1b', '\r'
FOOT345 = ' tab to amend · ctrl+x r to report unwanted prompt · esc to cancel'
NAME = '─' * 82 + ' 작업 세션 - main 2 ─'   # 실화면 이름 테두리 줄(약 100자)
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
monL = ['⏺ Monitor event: [A] 다른 탭 화면을 옮긴 알림이 길어 꺾임', '  Do you want to proceed? ❯ 1. Yes 2. No', '', '╭──────╮', '│ > ', '╰──────╯']
twoC = ['Do you want to proceed?', '❯ 1. Yes', '❯ 2. No']
noNo = ['Do you want to proceed?', '❯ 1. Yes', '  2. Yes, and allow always']
underD = dlg3 + ['⏺ 다음 단계를 진행해요']
inbox = dlg3 + ['', '╭──────╮', '│ > ', '╰──────╯', '  ? for shortcuts']
chatNo = ['⏺ 고를 것:', '  ❯ 1. Yes', '  2. No', '', '> ']
exitD = ['Do you want to proceed?', '❯ 1. Yes', '  2. No, exit']
padD = dlg + [''] * 20
box = ['╭─ Accessing workspace: ────────╮', '│ /work/new-proj', '│ Quick safety check: Is this a project you created or one you trust?',
       '│ ❯ No, exit', '│   Yes, I trust this folder', '│ Enter to confirm · Esc to cancel', '╰──────────────╯']
aY = ['Make auto mode your default permission mode?', '❯ Yes, set auto mode as my default', '  No, keep current mode']
mB = ['╭──────╮', '│ Switch to bypass permissions?', '│ ❯ 1. Use bypass permissions for this session', '│   2. Stay in auto mode', '│ Enter to confirm · Esc to cancel', '╰──────╯']
acct1 = ['', ' This session belongs to another account (old@example.com).', '', ' ❯ 1. Exit Claude Code', '   2. Change login',
         '   3. Copy to new@example.com and continue', '', ' Enter to confirm · Esc to cancel']
acct2 = ['', ' Copy this session to new@example.com?', ' Its history will be copied into that account.', '', ' ❯ 1. Continue', '   2. Go Back', '', ' Enter to confirm · Esc to cancel']
blk = ['⏺ Bash(rm -rf build)', '', ' ⚠ Claude Code will automatically block this request in 1:39, to avoid holding up an unattended', ' session', '',
       ' Do you want to proceed?', ' ❯ 1. Yes', '   2. No', FOOT345]
hookF = ['⏺ Bash(git rebase --continue)', '', ' Do you want to proceed?', ' ❯ 1. Yes', '   2. No', ' ↑ 39 more lines · flagged by a hook', FOOT345]
hookP = ['⏺ Bash(git push origin feat)', '', ' │ Hook PreToolUse:Bash requires confirmation for this command:', ' │ git push 감지: push·머지·배포는 사용자 확인 후에만 실행합니다.',
         ' settings.json to update hooks', '', ' Do you want to proceed?', ' ❯ 1. Yes', '   2. No', FOOT345]
artR = ['⏺ Artifact(read index.html of "배포 할 일")', '  ⎿  Waiting…', '› Message from @code-reviewer (ctrl+o to expand)', '─' * 101,
        ' "배포 할 일" was made by someone else. Let Claude read it?', '╌' * 101, ' │ This artifact was created outside your organization.',
        ' │ https://claude.ai/artifact/AAAA', ' │ (shared with anyone with the link)', '╌' * 101, ' ❯ 1. Yes', '   2. No', ' Esc to cancel · Tab to amend', NAME]
acct1nf = acct1[:-2]   # 2.1.345 바닥 줄 없는 계정 복사 창1
winP = [x.replace('❯', '>') + '\r' for x in dlg345]   # 윈도우: 선택 표시 > · 줄 끝 CRLF
winA = [x.replace('❯', '>') + '\r' for x in acct1nf]   # 윈도우 바닥 줄 없는 계정 복사 창1(키트 작업 끝 검토 12-21)
NOT = '거절할 허용 창 모양이 아님(아무것도 안 보냄)'


def arm(scr0, h='term_x', t0=1000.0):
    # 감시가 깨울 때처럼 그 창을 상태 파일에 적고 알림에 찍힐 열쇠를 돌려줌
    rec = [mod.prompt_shape(h, mod.prompt_tail(scr0)), t0]
    mod.save_prompt_seen({h: rec})
    return mod.occ_key(rec)


check('dialog_kind: 신뢰 · auto · 모드 전환 시험 화면이 그 창으로 잡힘', [bool(mod.dialog_kind(x)) for x in (box, aY, mB)] == [True, True, True],
      [mod.dialog_kind(x) for x in (box, aY, mB)])

# (2) 거절 사례
for label, scr, want, wsent, hook_ok in [
        ('세 줄 창(2 가 예 + 다시 묻지 않기)은 Esc 하나', [dlg, gone], '거절함(Esc)', [ESC], False),
        ('편집 창 · 2.1.340 바닥 줄 모양도 Esc 하나', [dlg2, gone], '거절함(Esc)', [ESC], False),
        ('2.1.345 권한 창 실화면(❯ 1. Yes · 2. No · 소문자 바닥 줄)도 Esc 하나', [dlg345, gone], '거절함(Esc)', [ESC], False),
        ('2.1.345 실화면 윈도우 줄 끝(CRLF)도 Esc 하나', [[x + '\r' for x in dlg345], gone], '거절함(Esc)', [ESC], False),
        ('실화면 이름 테두리 줄(약 100자)이 바닥 줄 아래 있어도 Esc 하나', [dlg345 + [NAME], gone], '거절함(Esc)', [ESC], False),
        ('머리 줄과 선택지 사이에 상자가 낀 창(Artifact 읽기 실화면)도 Esc 하나', [artR, gone], '거절함(Esc)', [ESC], False),
        ('두 줄 창도 번호 대신 Esc', [dlg3, gone], '거절함(Esc)', [ESC], False),
        ('윈도우 선택 표시 「> 1.」 · CRLF 권한 창도 Esc 하나', [winP, gone], '거절함(Esc)', [ESC], False),
        ('바닥 줄 없는 계정 복사 창1 에도 안 보냄', [acct1nf], '계정 복사 창이라 아무것도 안 보냄(사용자 몫, 알림판 한 줄)', [], False),
        ('윈도우 「> 1.」 · CRLF 계정 복사 창1 에도 안 보냄', [winA], '계정 복사 창이라 아무것도 안 보냄(사용자 몫, 알림판 한 줄)', [], False),
        ('긴 선택지가 꺾여도 Esc', [wrap, gone], '거절함(Esc)', [ESC], False),
        ('창 아래 빈 줄이 많아도(새 탭 · /clear 뒤) Esc', [padD, gone], '거절함(Esc)', [ESC], False),
        ('Esc 뒤에도 남으면 알림판으로', [dlg, dlg], '창 남음(Esc 뒤에도, 알림판 할 일로)', [ESC], False),
        ('신뢰 창에는 Esc 도 안 보냄(Claude 꺼짐)', [box], '신뢰 창이라 Esc 도 안 보냄(알림판 할 일로)', [], False),
        ('auto mode 창에는 안 보냄', [aY], 'auto 창이라 Esc 도 안 보냄(알림판 할 일로)', [], False),
        ('bypass 전환 창에는 안 보냄', [mB], '모드 전환 창이라 Esc 도 안 보냄(알림판 할 일로)', [], False),
        ('계정 복사 창1(기본값 Exit)에는 Esc 도 안 보냄', [acct1], '계정 복사 창이라 아무것도 안 보냄(사용자 몫, 알림판 한 줄)', [], False),
        ('계정 복사 창2(Continue / Go Back)에도 안 보냄', [acct2], '계정 복사 창이라 아무것도 안 보냄(사용자 몫, 알림판 한 줄)', [], False),
        ('스스로 막히는 창(남은 시각)에는 안 보냄', [blk], '스스로 막히는 창(남은 시각 표시)이라 안 보냄(기다리고 기록만)', [], False),
        ('훅이 표시한 창(flagged by a hook)에는 안 보냄', [hookF], '훅이 표시한 창이라 안 보냄(알림판 할 일로, 사용자가 거절하라고 하면 --hook-ok)', [], False),
        ('옛 모양 push 막이 훅 창(git push 감지)은 push 창 규칙대로 Esc 하나', [hookP, gone], '거절함(Esc)', [ESC], False),
        ('훅이 표시한 창도 --hook-ok 면 Esc 하나', [hookF, gone], '거절함(Esc)', [ESC], True),
        ('지난 출력의 창 글 아래 입력 칸이 있으면 안 보냄', [fakeD], NOT, [], False),
        ('Monitor 알림 줄에 옮겨 적힌 창 글에는 안 보냄', [monD], NOT, [], False),
        ('꺾인 Monitor 알림 둘째 줄의 창 글에는 안 보냄', [monL], NOT, [], False),
        ('❯ 가 둘이면 안 보냄', [twoC], NOT, [], False),
        ('No 줄이 없으면 안 보냄', [noNo], NOT, [], False),
        ('선택지 아래 세션 출력이 있으면 안 보냄', [underD], NOT, [], False),
        ('창 글 아래 > 입력 칸 · ? for shortcuts 면 안 보냄', [inbox], NOT, [], False),
        ('대화 글 번호 목록이 No 로 끝나고 > 입력 칸이면 안 보냄', [chatNo], NOT, [], False),
        ('No, exit 줄(신뢰 창 모양)에는 안 보냄', [exitD], NOT, [], False),
        ('창 없음', [['hello']], NOT, [], False)]:
    sent.clear()
    mod.__dict__['run'] = mk(scr)
    got = mod.deny_prompt('term_x', arm(scr[0]), hook_ok)
    good = got == want and sent == wsent and not any(s.strip().isdigit() or s == E for s in sent)
    check('거절: ' + label, good, (got, [repr(s) for s in sent]))
sent.clear()
mod.__dict__['run'] = mk([dlg345], drawn=False)
arm(dlg345)
got = mod.deny_prompt('term_x', arm(dlg345))
check('거절: 그려진 화면을 못 읽으면(screen-unavailable) 안 보냄', got == '화면 못 읽음(아무것도 안 보냄)' and sent == [], (got, sent))
sent.clear()
mod.__dict__['run'] = lambda *a: (_ for _ in ()).throw(RuntimeError('읽기 실패')) if a[:2] == ('terminal', 'read') else sent.append(a[-1])
got = mod.deny_prompt('term_x', 'ab' * 8)
check('거절: 화면 읽기가 깨지면 안 보냄', got == '화면 못 읽음(아무것도 안 보냄)' and sent == [], (got, sent))

sent.clear()
mod.__dict__['run'] = mk([dlg345, gone])
got = mod.deny_prompt('term_x', arm(dlg345))
check('거절: 거절하면 그 탭의 2분 시계 기록을 지움(같은 창이 다시 뜨면 새 열쇠)', got == '거절함(Esc)' and 'term_x' not in mod.prompt_seen(), (got, mod.prompt_seen()))
sent.clear()
_r = mk([dlg345])
_c = {'n': 0}


def _run_after_none(*a):
    # Esc 뒤 그려진 화면 읽기만 실패
    if a[:2] == ('terminal', 'read') and '--screen' in a and sent:
        return ''
    return _r(*a)


mod.__dict__['run'] = _run_after_none
got = mod.deny_prompt('term_x', arm(dlg345))
check('거절: Esc 뒤 화면을 못 읽어도 기록을 지움', got.startswith('Esc 보냄, 뒤 화면 못 읽음') and sent == [ESC] and 'term_x' not in mod.prompt_seen(), (got, sent, mod.prompt_seen()))
sent.clear()
mod.__dict__['run'] = mk([dlg345, dlg345])
got = mod.deny_prompt('term_x', arm(dlg345))
check('거절: Esc 뒤에도 창이 남으면 기록을 그대로 둠', got.startswith('창 남음') and 'term_x' in mod.prompt_seen(), (got, mod.prompt_seen()))

# (3) 열쇠
dlgF = [x.replace('│   git push origin main', '│   git push --force origin main') for x in dlg]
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
        key = arm(dlg)
        mod.save_prompt_seen({})
    elif key == 'again':
        key = arm(dlg, t0=1000.0)
        arm(dlg, t0=5000.0)
    else:
        arm(dlg)
    sent.clear()
    mod.__dict__['run'] = mk(scr)
    got = mod.deny_prompt('term_x', key)
    good = got.startswith(want) and (sent == [ESC] if want == '거절함(Esc)' else sent == [])
    check('열쇠: ' + label, good, (got, [repr(s) for s in sent]))


# (4) 감시 루프: 가짜 시계(부를 때마다 5초) · 가짜 탭 하나로 본 루프를 돌림
def no_bell(*a, **k):
    raise SystemExit('시험에서 진짜 벨 도구를 부름')


BELLS, BELL = [], {'v': False, 'why': ''}   # 부른 탭들. v: False 면 못 띄움(당번을 깨우는 길), True 면 Orca 알림에 띄움
mod.orca_bell.ring = mod.orca_bell._call = no_bell
mod.orca_bell.notify = lambda h, pane=None, wt=None, **k: BELLS.append((h, pane, wt)) or BELL['v']
mod.orca_bell.why_not = lambda: BELL['why']


def watch(scr, drawn=None, tabs=None, keep_state=False):
    # scr: 기본 읽기 화면(함수면 읽을 때마다 부름). drawn: 그려진 화면(None 이면 scr 와 같음, 'none' 이면 screen-unavailable)
    # tabs: 탭 여럿이면 {핸들: (scr, drawn)}
    tabs = tabs or {'term_w': (scr, drawn)}
    try:
        if not keep_state:   # 앞 시험의 2분 시계(상태 파일)가 남지 않게
            os.remove(mod.PROMPT_STATE)
    except OSError:
        pass
    BELLS.clear()
    clock = {'t': 1_000_000.0}

    def now():
        clock['t'] += 5
        return clock['t']
    fake_t = types.SimpleNamespace(time=now, sleep=lambda s: None, strftime=mod.time.strftime, localtime=mod.time.localtime)
    snd = []

    def run(*a):
        if a[:2] == ('terminal', 'list'):
            return json.dumps({'result': {'terminals': [{'handle': h, 'tabId': 't' + h, 'leafId': 'l1', 'worktreePath': '/wt/' + h} for h in tabs]}})
        if a[:2] == ('terminal', 'read'):
            h = a[a.index('--terminal') + 1]
            sc, dr = tabs[h]
            v = dr if dr is not None and '--screen' in a else sc
            v = v() if callable(v) else v
            if v == 'none':
                return json.dumps({'result': {'terminal': {'source': 'stream', 'tail': []}}})
            if v is None:   # 읽기 실패(시간 초과 등): 빈 출력
                return ''
            return json.dumps({'result': {'terminal': {'source': 'screen', 'tail': v + ['──────── 작업 세션 ' + h[-1] + ' ─']}}})
        if a[:2] == ('terminal', 'send'):
            snd.append(a)
        return ''
    names = ('time', 'run', 'sync_plan', 'agents', 'goal_rows', 'new_anomalies', 'deferred', 'save_deferred', 'posted', 'hold_prompt',
             'closed_worktrees', 'agent_events', 'awake_since')
    keep = {k: mod.__dict__.get(k) for k in names}
    mod.__dict__.update(time=fake_t, run=run, sync_plan=lambda: [], agents=lambda: [], goal_rows=lambda: {}, new_anomalies=lambda: [],
                        deferred=lambda: {}, save_deferred=lambda d: None, posted=lambda: set(), hold_prompt=lambda *a: False,
                        closed_worktrees=lambda: {}, agent_events=lambda *a, **k: ([], []), awake_since=lambda: 0)
    argv, sys.argv = sys.argv, ['duty-watch.py']
    out = io.StringIO()
    t_start = clock['t']
    try:
        with contextlib.redirect_stdout(out):
            exec(compile(SRC[CUT:], P, 'exec'), mod.__dict__)
    except SystemExit:
        pass
    finally:
        sys.argv = argv
        mod.__dict__.update(keep)
    return out.getvalue(), snd, clock['t'] - t_start, t_start


inB = ['', '──────── 작업 세션 ─', '❯ ', '────────', '  ⏵⏵ bypass permissions on (shift+tab to cycle)']
diffB = ['⏺ Update(docs/duty.md)', '  ⎿  Added 4 lines', '      12 +  Do you want to proceed?', '      13 +  ❯ 1. Yes', '      14 +    2. No', '']
textB = ['⏺ 안내: 창에 Do you want to proceed? 가 뜨면 아래처럼 고르세요', '  ❯ 1. Yes 를 고르면 그대로 갑니다', '✻ Working… (esc to interrupt)']


def blk_t():
    c = blk_t.__dict__.setdefault('n', [119])
    c[0] = max(1, c[0] - 1)
    return [x.replace('1:39', '%d:%02d' % divmod(c[0], 60)) for x in blk]


for label, scr, drawn, must, never, t_min, t_max in [
        ('보통 허용 창은 2분 뒤 --deny 안내(핸들 + 열쇠)', dlg345, None, '--deny term_w KEY', ['--trust', '[모드 전환 창]', '창 모양 아님'], 120, 400),
        ('그려진 화면을 못 읽어도 기본 읽기가 창 모양이면 2분 뒤 깸', dlg345, 'none', '[허용 창] 2분 넘게 남음', ['창 모양 아님'], 120, 400),
        ('입력 칸 위 diff 본문 「❯ 1. Yes」는 안 깸', diffB + inB, None, '시간 끝', ['[허용 창'], 0, 10 ** 9),
        ('그려진 화면을 못 읽고 기본 읽기 끝이 입력 칸인 diff 본문은 10분 뒤 한 번(키트: 건너뛰지 않음)', diffB + inB, 'none', '창 모양 아님(그려진 화면 못 읽음)', ['--deny term_w', '[허용 창] 2분'], 600, 10 ** 9),
        ('그려진 화면을 못 읽고 기본 읽기 끝에 옛 입력 칸 꼬리가 남은 진짜 창도 10분 뒤 한 번은 깸', dlg345 + inB, 'none', '창 모양 아님(그려진 화면 못 읽음)', ['--deny term_w', '[허용 창] 2분'], 600, 10 ** 9),
        ('창 모양이 아닌 글귀(그려진 화면 못 읽음)는 10분 뒤 한 번', textB, 'none', '창 모양 아님(그려진 화면 못 읽음)', ['--deny term_w', '[허용 창] 2분'], 600, 10 ** 9),
        ('창 모양이 아닌 글귀(그려진 화면도 같음)는 10분 뒤 한 번', textB, None, '창 모양 아님(머리 줄 아래 번호 선택지가 맨 아래에 없음)', ['--deny term_w', '[허용 창] 2분'], 600, 10 ** 9),
        ('계정 복사 창1 은 2분 뒤 [계정 복사 창], --deny 안내 없음', acct1, None, '[계정 복사 창]', ['--deny term_w', '[허용 창] 2분'], 120, 400),
        ('계정 복사 창2 도 2분 뒤 [계정 복사 창]', acct2, None, '[계정 복사 창]', ['--deny term_w', '[허용 창] 2분'], 120, 400),
        ('대화 글 속 계정 복사 문구 + 입력 칸은 안 깸', ['⏺ 창에 「This session belongs to another account」 가 뜨면 고르지 않아요', ''] + inB, None, '시간 끝', ['[계정 복사 창]', '[허용 창'], 0, 10 ** 9),
        ('남은 시각이 바뀌는 스스로 막히는 창은 같은 시계로 2분 뒤 한 번', blk_t, None, '[스스로 막히는 창]', ['창 모양 아님'], 120, 400),
        ('훅이 표시한 창은 Esc 없이 지휘자에게 안내', hookF, None, '[훅이 표시한 창]', ['창 모양 아님'], 120, 400),
        ('push 창도 보통 허용 창대로 2분 뒤 --deny 안내(키트 당번은 예를 누르지 않음)', dlg, None, '[허용 창] 2분 넘게 남음', ['창 모양 아님', '[push'], 120, 400),
        ('2.1.345 바닥 줄만 남은 화면(머리 줄 · ❯ 1. Yes 가 위로 밀림)도 10분 뒤 한 번은 깸', [' Do you want to', '   2. No', FOOT345], None, '[허용 창 글귀, 창 모양 아님', [], 600, 10 ** 9),
        ('Monitor 알림 줄은 허용 창 아님', monD, None, '시간 끝', ['[허용 창'], 0, 10 ** 9),
        ('윈도우 선택 표시 「> 1.」 권한 창도 2분 뒤 --deny 안내', winP, None, '[허용 창] 2분 넘게 남음', ['창 모양 아님'], 120, 400),
        ('바닥 줄 없는 계정 복사 창1 도 2분 뒤 [계정 복사 창]', acct1nf, None, '[계정 복사 창]', ['--deny term_w', '[허용 창] 2분'], 120, 400),
        ('윈도우 「> 1.」 · CRLF 계정 복사 창1 도 2분 뒤 [계정 복사 창]', winA, None, '[계정 복사 창]', ['--deny term_w', '[허용 창] 2분'], 120, 400)]:
    o, snd, el, _ = watch(scr, drawn)
    if 'KEY' in must:   # 알림의 열쇠가 상태 파일에 적힌 창(처음 본 시각 포함)의 열쇠와 같아야 --deny 가 받음
        rec = mod.prompt_seen().get('term_w')
        must = must.replace('KEY', mod.occ_key(rec) if rec else '기록 없음')
    good = must in o and not any(x in o for x in never) and snd == [] and (must == '시간 끝' or t_min <= el <= t_max)
    check('감시: ' + label, good, (o.strip().split('\n')[-1][:160], len(snd), int(el)))

o, snd, el, _ = watch(None, tabs={'term_a': (acct1, None), 'term_b': (acct2, None), 'term_c': (inB, None)})
check('감시: 계정 복사 창이 두 탭에 걸리면 한 번만 깨우고 두 탭 · 두 열쇠를 같이 적음',
      o.count('[계정 복사 창]') == 1 and '2곳' in o and 'term_a' in o and 'term_b' in o and o.split('\n')[0].count(' ') >= 4 and snd == [], (o.strip().split('\n')[-3:], len(snd)))
_late = {'i': 0}


def late_acct():
    # 처음 몇 바퀴는 입력 칸, 그 뒤 계정 복사 창(다른 탭보다 늦게 뜸)
    _late['i'] += 1
    return inB if _late['i'] < 4 else acct1


o, snd, el, _ = watch(None, tabs={'term_a': (acct1, None), 'term_b': (late_acct, None)})
check('감시: 늦게 뜬 계정 복사 탭(2분 안 됨)도 먼저 2분 넘은 탭과 같이 한 번에 실림', o.count('[계정 복사 창]') == 1 and '2곳' in o and 'term_b' in o and snd == [],
      (o.strip().split('\n')[-3:], len(snd)))
_n = {'i': 0}


def glitch():
    # 세 번째 기본 읽기만 실패(빈 출력): 2분 시계 · 열쇠가 처음 본 때 그대로여야 함
    _n['i'] += 1
    return None if _n['i'] == 3 else dlg345


o, snd, el, t0 = watch(None, tabs={'term_w': (glitch, dlg345)})
rec = mod.prompt_seen().get('term_w')
check('감시: 화면 읽기가 한 번 튀어도 2분 시계는 처음 본 때부터(열쇠 그대로)', '[허용 창] 2분' in o and rec and rec[1] - t0 < 40 and ('열쇠 ' + mod.occ_key(rec)) in o,
      (o.strip().split('\n')[-1][:120], rec and int(rec[1] - t0)))
_live = {'term_w': (dlg345, None)}
watch(None, tabs=_live)
mod.save_prompt_seen({**mod.prompt_seen(), 'term_gone': ['x' * 16, 1.0]})
o, snd, el, t0 = watch(None, tabs={'term_w': (dlg345, None), 'term_q': (['hello'], None)}, keep_state=True)
check('감시: 목록에 없는(닫힌) 탭의 기록은 지움', 'term_gone' not in mod.prompt_seen() and 'term_w' in mod.prompt_seen(), sorted(mod.prompt_seen()))

# (5) Orca 알림
last = lambda o: o.strip().split('\n')[-1][:160]
o, snd, el, _ = watch(None, tabs={'term_a': (acct1, None)})
check('알림: 못 띄운 탭은 예전처럼 당번을 깨움', '[계정 복사 창]' in o and 'Orca 알림에 못 띄움. 알림판에' in o and snd == [] and BELLS[0] == ('term_a', 'tterm_a:l1', '/wt/term_a'), (last(o), BELLS[:1]))
BELL['why'] = '「터미널 벨」이 꺼져 있음'
o, snd, el, _ = watch(None, tabs={'term_a': (acct1, None)})
check('알림: 설정이 꺼져 있으면 그 까닭과 켜는 자리를 같이 알림', 'Orca 알림에 못 띄움(「터미널 벨」이 꺼져 있음. 켜면 다음부터' in o, last(o))
BELL.update(v=True, why='')
o, snd, el, _ = watch(None, tabs={'term_a': (acct1, None), 'term_b': (acct2, None), 'term_c': (inB, None), 'term_d': (dlg345, None)})
check('알림: 띄운 탭은 당번을 깨우지 않고, 보통 허용 창은 그대로 깨움', '[계정 복사 창]' not in o and '[허용 창] 2분' in o and {h for h, _, _ in BELLS} == {'term_a', 'term_b'} and snd == [], (last(o), BELLS[:3]))
o, snd, el, _ = watch(None, tabs={'term_t': (['⏺ This session belongs to another account · Copy to … and continue 창이 떴어요', ''] + inB, None)})
check('알림: 창 글귀가 대화에만 있으면 띄우지 않음', BELLS == [] and '시간 끝' in o, BELLS)
_g = {'i': 0}


def second():   # 그려진 화면이 번갈아 안 읽히고, 기본 읽기 끝에는 옛 입력 칸 꼬리가 남음
    _g['i'] += 1
    return 'none' if _g['i'] % 2 else acct1


o, snd, el, _ = watch(None, tabs={'term_a': (acct1 + inB[-3:], second)})
check('알림: 두 번째 읽기에서야 창이 잡혀도 띄우고 당번을 깨우지 않음', bool(BELLS) and '[계정 복사 창]' not in o and snd == [], (len(BELLS), last(o)))
_skip = mod.SKIP
mod.SKIP = {'작업 세션 a'}
o, snd, el, _ = watch(None, tabs={'term_a': (acct1, None)})
check('알림: 건너뛸 이름의 탭도 띄움', bool(BELLS) and '시간 끝' in o, (len(BELLS), last(o)))
BELL['v'] = False
o, snd, el, _ = watch(None, tabs={'term_a': (acct1, None)})
check('알림: 건너뛸 이름의 탭은 못 띄워도 당번을 깨우지 않음(예전대로)', '시간 끝' in o, last(o))
mod.SKIP = _skip


def boom(*a, **k):
    raise RuntimeError('x')


_notify, mod.orca_bell.notify = mod.orca_bell.notify, boom
o, snd, el, _ = watch(None, tabs={'term_a': (acct1, None)})
check('알림: 벨 도구가 멈춰도 감시는 돌고 글로 알림', '[계정 복사 창]' in o, last(o))
mod.orca_bell.notify = _notify
# 벨이 켠 읽지 않음 표시: 울리기 전에 읽혀 있던 답만 읽음으로 봄
_js, _rb = mod.js, mod.orca_bell.read_before_bell
ag = dict(state='done', paneKey='x:y', stateStartedAt=1, lastAssistantMessage='어제 답')
mod.orca_bell.read_before_bell = lambda path=None: {'/wt/a': {mod.orca_bell.msg_key(ag)}}
for name, k, want in (('벨 전에 읽은 답은 읽음으로 봄', {}, False), ('벨 뒤에 온 새 답은 읽지 않음', {'lastAssistantMessage': '새 답'}, True), ('같은 글로 끝난 새 답도 읽지 않음', {'stateStartedAt': 2}, True),
                      ('다른 탭의 같은 글도 읽지 않음', {'paneKey': 'z:y'}, True)):
    mod.js = lambda *a: {'worktrees': [dict(path='/wt/a', repo='시험', displayName='창', unread=True, lastOutputAt=1, agents=[{**ag, **k}])]}
    check('알림: ' + name, [a['unread'] for a in mod.agents()] == [want], mod.agents())
mod.js, mod.orca_bell.read_before_bell = _js, _rb

shutil.rmtree(TMP, ignore_errors=True)
print(f'맞음 {ok_n} / 틀림 {len(bad)} / 전체 {ok_n + len(bad)}')
sys.exit(1 if bad else 0)
