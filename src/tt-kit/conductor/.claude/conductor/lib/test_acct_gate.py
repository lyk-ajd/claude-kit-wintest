"""계정 복사 확인 창 처리 시험(account-switch.py 의 gate_state · acct_gate, Claude Code 2.1.340 부터 뜨는 창).
맥 · 윈도우 모두 돈다. 진짜 Orca · Claude Code 는 쓰지 않는다: account-switch.py 에서 함수와 GATE 상수만 꺼내
가짜 터미널 화면에 붙여, 보내는 키를 적어 본다. 창은 두 가지다: 2.1.340 은 창1(맨 아래 「Enter to confirm」) → 창2 Continue,
2.1.345 는 창1 에 「Enter to confirm」 줄이 없고 「Copy to … and continue」를 고르면 창2 없이 바로 복사된다(12-11). 지키는 것:
(1) 창에 키를 하나도 보내지 않음(창1 고르기 · 창2 Continue 모두 대화 기록을 넘기는 동의라 사용자 몫)
(2) 2.1.345 창1 도 창으로 봄(맨 아래 3줄이 입력 칸 꼬리가 아니고 마지막 ❯ 줄이 창 선택지), 줄 끝이 CRLF 여도 같음
(3) 대화에 문구가 글로 남은 탭 · 계획 모드 · 슬래시 명령 목록은 창이 아님(0)
(4) 원격 예비 명령은 창이 떠 있으면 글자도 안 넣고, 글자가 입력 칸에 보이고 선택 창이 아닐 때만 Enter, reopen 은 창 처리를 그보다 먼저
(5) 이어하기 지시: 이번 실행이 연 탭을 닫고 다시 열면 지시를 다시 넣고(reopened), 그 밖에 이미 지시를 넣은 대화는 안 넣음
(6) 점검(sweep): 새 계정 탭이 창이면 다시 열지 않고 겹친 탭만 닫음 · 옛 계정 탭만 창이면 다시 엶 · --only 밖 탭에 키 안 넣음 · --no-self,
    이번 실행이 연 탭이 원격만 없으면 다시 열지 않고(겹친 탭이 와도 그 탭을 남김), 창에 걸린 탭은 동의 대기로 적음
(7) 끝 알림: 지휘자 탭이 선택 창(계정 복사 · 권한 확인, 바닥 줄 없이 ❯ 번호 줄만 있어도)이면 글 · Enter 를 안 넣고(지난 대화에 남은 ❯ 1. 글은 창 아님),
    입력 칸에 늦게 들어간 예비 명령 글자는 먼저 실행해 비움
출력: 줄마다 「통과 …」 · 「틀림 …」, 끝 줄 「맞음 n / 틀림 m / 전체 k」. 틀림이 있으면 끝 코드 1."""
import ast
import re
import os
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8')
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), 'account-switch.py')
TEXT = open(SRC, encoding='utf-8').read()
TREE = ast.parse(TEXT)

ok_n, bad = 0, []


def check(label, ok, detail=''):
    global ok_n
    if ok:
        ok_n += 1
        print('통과 ' + label)
    else:
        bad.append(label)
        print('틀림 ' + label + (': ' + str(detail) if detail else ''))


def pick(names):
    # 모듈 맨 위의 GATE 상수와 고른 함수만 꺼낸다(스크립트 전체를 불러오면 계정 전환이 돈다)
    keep = []
    for n in TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name in names:
            keep.append(n)
        elif isinstance(n, ast.Assign) and any(isinstance(t, ast.Tuple) and any(getattr(e, 'id', '') == 'GATE1' for e in t.elts) for t in n.targets):
            keep.append(n)
    return ast.Module(body=keep, type_ignores=[])


class Term:
    """가짜 탭 하나. mode: 'w1'(2.1.340 창1, 맨 아래 Enter to confirm) · 'w1n'(2.1.345 창1, 그 줄 없음) · 'w2'(창2) · 'exit'(꺼짐)
    · 'copied'(2.1.345 창1 에서 Copy 를 골라 바로 복사됨) · 'idle'(쉬는 입력 칸) · 'chat'(대화 화면). 창1 의 ❯ 는 opts 의 cur 줄에 있다."""

    def __init__(self, mode='w1', opts=('1. Exit', '2. Copy to new-account and continue'), cur=0, gap=0, arrows_work=True, crlf=False, chat_tail=None,
                 lag=0, late=False, below=None, flicker=None, inp='', echo_lag=0):
        self.mode, self.opts, self.cur, self.gap, self.arrows, self.crlf = mode, list(opts), cur, gap, arrows_work, crlf
        self.chat_tail = chat_tail
        self.sent = []
        self.lag, self.shown, self.queue = lag, cur, []   # 화면에 보이는 ❯ 는 화살표 뒤 lag 번 읽은 뒤에야 바뀜(진짜 위치는 cur)
        self.late, self.inp, self.below = late, inp, below
        self.echo_lag, self.echo_q = echo_lag, []   # 쉬는 탭: 넣은 글자가 echo_lag 번 읽은 뒤에야 입력 칸에 보임
        self.flicker, self.reads = flicker or {}, 0   # {몇 번째 읽기: 그때만 ❯ 가 보이는 줄}: 그리다 만 화면

    def screen(self):
        for q in self.queue:
            q[0] -= 1
        while self.queue and self.queue[0][0] < 0:
            self.shown = self.queue.pop(0)[1]
        for q in self.echo_q:
            q[0] -= 1
        while self.echo_q and self.echo_q[0][0] < 0:
            self.inp += self.echo_q.pop(0)[1]
        self.reads += 1
        shown = self.flicker.get(self.reads, self.shown)
        if self.mode in ('w1', 'w1n'):
            ls = ['', ' Resume session', '', ' This session belongs to another account', ' It was started while signed in as old-account.', '']
            for i, o in enumerate(self.opts):
                ls.append((' ❯ ' if i == shown else '   ') + o)
                if i == 0:
                    ls += ['   (explain)'] * self.gap
            ls += self.below if self.below is not None else (['', ' Enter to confirm · Esc to cancel'] if self.mode == 'w1' else ['', ''])
        elif self.mode == 'w2':
            ls = ['', ' Copy this session to new-account?', ' The conversation history will be copied to the new account.', '',
                  '   Continue', ' ❯ Go Back', '', ' Enter to confirm · Esc to cancel']
        elif self.mode == 'copied':
            ls = ['', ' Copied to new-account', '', '╭──────╮', '│ >    │', '╰──────╯', '  ? for shortcuts']
        elif self.mode == 'exit':
            ls = ['', 'PS C:\\work> ']
        elif self.mode == 'idle':
            ls = ['> 앞 대화', '', '╭────────────────────╮', '│ > ' + self.inp, '╰────────────────────╯', '  ? for shortcuts']
        else:
            ls = list(self.chat_tail or [])
        return ('\r\n' if self.crlf else '\n').join(ls)

    def send(self, key):
        self.sent.append(key)
        if self.mode == 'idle':
            if self.late and key not in ('\r', '\x1b'):
                self.mode = 'w1'   # 글자를 받는 순간 창이 뜸: 글자는 창이 먹고 입력 칸에 안 남음
            elif key == '\r':
                self.inp = ''
            elif key != '\x1b':
                self.echo_q.append([self.echo_lag, key])
            return
        if self.mode not in ('w1', 'w1n'):
            return
        if key == '\x1b[B' and self.arrows:
            self.cur = (self.cur + 1) % len(self.opts)   # 끝에서 처음으로 돌아감(화살표가 하나 더 들어가면 Exit 로 감)
            self.queue.append([self.lag, self.cur])
        elif key == '\r':
            self.mode = ('w2' if self.mode == 'w1' else 'copied') if 'Copy to' in self.opts[self.cur] else 'exit'


BASE = ('gate_state', 'acct_gate', 'dialog_up', 'input_has', 'remote_enter', 'remote_cmd')
OPTS_N = ('1. Exit Claude Code', '2. Change login', '3. Copy to new-account and continue')   # 2.1.345 창1 선택지


def env(term, dry=False, names=BASE, extra=None):
    ns = {'DRY': dry, 'O': 'orca'}

    class _T:
        @staticmethod
        def sleep(_s):
            return None
    ns['time'] = _T
    terms = term if isinstance(term, dict) else None   # 탭이 여럿이면 {핸들: Term}
    ns['screen'] = lambda h: (terms[h] if terms else term).screen()

    def sh(*a, **k):
        if 'send' in a and '--text' in a:
            h = a[a.index('--terminal') + 1] if '--terminal' in a else None
            (terms[h] if terms else term).send(a[a.index('--text') + 1])
        return ''
    ns['sh'] = sh
    ns.update(extra or {})
    exec(compile(pick(set(names)), SRC, 'exec'), ns)
    return ns


# (1) 창에는 키를 하나도 안 보냄: 2.1.340 창1 · 창2 · 2.1.345 창1 모두
t = Term()
r = env(t)['acct_gate']('h1')
check('2.1.340 창1: 키 0번 · 1(사용자가 Copy to … and continue 고르기 대기)', r == 1 and t.sent == [] and t.mode == 'w1', (r, t.sent, t.mode))
t = Term(mode='w2')
r = env(t)['acct_gate']('h1')
check('창2: 키 0번 · 2(사용자 Continue 대기)', r == 2 and t.sent == [], (r, t.sent))
t = Term(mode='w1n', opts=OPTS_N)
r = env(t)['acct_gate']('h1')
check('2.1.345 창1(Enter to confirm 줄 없음): 창으로 봄(1) · 키 0번', r == 1 and t.sent == [] and t.mode == 'w1n', (r, t.sent, t.mode))
bad_cur = [c for c in range(3) if env(Term(mode='w1n', opts=OPTS_N, cur=c))['gate_state']('h1') != 1]
check('2.1.345 창1: ❯ 가 Exit Claude Code · Change login · Copy to 어느 줄에 있어도 1', not bad_cur, bad_cur)
t = Term(mode='w1n', opts=OPTS_N, crlf=True)
check('2.1.345 창1: 줄 끝이 CRLF(윈도우 콘솔)여도 1', env(t)['gate_state']('h1') == 1)
t = Term(mode='w1n', opts=OPTS_N, below=[' Esc to cancel'])
r = env(t)['acct_gate']('h1')
check('2.1.345 창1 아래에 Esc 줄이 붙어도 1 · 키 0번', r == 1 and t.sent == [], (r, t.sent))
bad_below = [b for b in (['', ' /srv/work/project', ' Esc to cancel'], ['', ' /workspace'], ['', ' /login 으로 다른 계정에 들어갈 수 있어요'])
             if env(Term(mode='w1n', opts=OPTS_N, below=b))['gate_state']('h1') != 1]
check('2.1.345 창1 아래에 / 로 시작하는 줄(경로 · 안내)이 있어도 1(입력 줄만 대화 글로 봄)', not bad_below, bad_below)
WRAP = ['', ' Resume session', '', ' This session belongs to another', ' account', ' It was started while signed in as old-account.', '',
        ' ❯ 1. Exit Claude Code', '   2. Change login', '   3. Copy to new-account-with-a-very-long-name-for-a-narrow', '      tab and continue', '']
wr = {crlf: env(Term(mode='chat', chat_tail=WRAP, crlf=crlf))['gate_state']('h1') for crlf in (False, True)}
check('2.1.345 창1: 좁은 탭에서 창 문구 · Copy to … and continue 줄이 꺾여도 1(LF · CRLF)', wr == {False: 1, True: 1}, wr)
t = Term(mode='w1n', opts=OPTS_N)
r = env(t, dry=True)['acct_gate']('h1')
check('미리 보기(--dry)도 같은 판정 · 키 0번', r == 1 and t.sent == [], (r, t.sent))
check('탭 핸들이 없으면 0', env(Term())['gate_state'](None) == 0)

# 지난 판(화살표 · Enter 로 창1 을 넘기던 때)의 어려운 화면들: 늦게 그려짐 · 그리다 만 화면 · 대상 줄이 멂 · 화살표 안 먹음 ·
# 선택지 셋 · 맨 아래가 다른 선택 창. 어느 것도 키를 넣지 않는다
cases = []
for mode, opts in (('w1', ('1. Exit', '2. Copy to new-account and continue')), ('w1', ('1. Exit', '2. Copy to new-account and continue', '3. Start a new session')),
                   ('w1n', OPTS_N)):
    for kw in ({}, {'lag': 3}, {'flicker': {2: 1}}, {'flicker': {4: 99}}, {'gap': 4}, {'arrows_work': False}, {'cur': 1}, {'crlf': True},
               {'cur': 1, 'below': ['', ' Do you want to proceed?', ' ❯ 1. Yes', '   2. No', '', ' Enter to confirm · Esc to cancel']}):
        t = Term(mode=mode, opts=opts, **kw)
        ns = env(t)
        for _ in range(3):
            ns['acct_gate']('h1')
        if t.sent or t.mode not in ('w1', 'w1n'):
            cases.append((mode, kw, t.sent, t.mode))
check('창1 화면 27가지(늦게 그려짐 · 그리다 만 화면 · 멂 · 화살표 안 먹음 · 셋 · CRLF · 아래 다른 창)에 세 번씩 불러도 키 0번', not cases, cases[:2])
check('창1 을 넘기던 gate_pos 는 지움 · acct_gate 는 키를 보내는 sh 를 안 부름',
      'def gate_pos' not in TEXT and 'sh(' not in (ast.get_source_segment(TEXT, next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == 'acct_gate')) or ''))

# (3) 창이 아닌 화면: 대화에 창 문구가 글로 남음 · 계획 모드 · 슬래시 명령 목록 · 이미 복사된 탭
QUOTE = ['> 계정 전환 뒤 「This session belongs to another account」 창이 떴어요. 아래처럼 골라 주세요',
         '  ❯ 1. Exit Claude Code', '    3. Copy to new-account and continue', '  Enter to confirm 을 누르면 넘어가요', '']
not_gate = {
    '대화 속 문구(맨 아래 ⏵⏵ bypass permissions)': QUOTE + ['╭────────╮', '│ >      │', '╰────────╯', '  ⏵⏵ bypass permissions on (shift+tab to cycle)'],
    '대화 속 문구(맨 아래 ? for shortcuts)': QUOTE + ['╭────────╮', '│ >      │', '╰────────╯', '  ? for shortcuts'],
    '대화 속 문구(맨 아래 Ctrl-C again)': QUOTE + ['╭────────╮', '│ >      │', '╰────────╯', '  Press Ctrl-C again to exit'],
    '계획 모드(맨 아래 ⏸ plan mode)': QUOTE + ['╭────────╮', '│ >      │', '╰────────╯', '  ⏸ plan mode on (shift+tab to cycle)'],
    '슬래시 명령 목록(입력 /co)': QUOTE + ['╭────────╮', '│ > /co  │', '╰────────╯', '  /compact   Clear conversation history but keep a summary',
                                       '  /config    Open config panel', "  /copy      Copy Claude's last response to clipboard"],
    '슬래시 명령 목록(❯ 로 고른 줄)': QUOTE + ['❯ /co', "❯ /copy      Copy Claude's last response to clipboard", '  /config    Open config panel',
                                         '  /compact   Clear conversation history but keep a summary'],
    '슬래시 명령 목록(고른 줄 설명에 창 선택지 낱말)': QUOTE + ['❯ /ex', '❯ /exit      Exit Claude Code', '  /export    Export the conversation'],
}
wrong = {}
for k, tail in not_gate.items():
    for crlf in (False, True):
        t = Term(mode='chat', chat_tail=tail, crlf=crlf)
        ns = env(t)
        st, r = ns['gate_state']('h1'), ns['acct_gate']('h1')
        if st or r or t.sent:
            wrong[k + (' CRLF' if crlf else '')] = (st, r, t.sent)
check('창이 아닌 화면 일곱(대화 속 문구 셋 · 계획 모드 · 슬래시 목록 셋, LF · CRLF) 모두 0 · 키 0번', not wrong, wrong)
t = Term(mode='copied')
check('2.1.345 창1 에서 사용자가 골라 복사된 탭(Copied to …)은 0', env(t)['gate_state']('h1') == 0)

# (4) 원격 예비 명령
t = Term(mode='idle')
r = env(t)['remote_cmd']('h1')
check('예비 명령: 입력 칸에 글자가 보이면 Enter(True)', r is True and t.sent == ['/remote-control', '\r'], (r, t.sent))
t = Term(mode='idle', late=True)
r = env(t)['remote_cmd']('h1')
check('예비 명령: 글자를 넣는 순간 창이 뜨면 Enter 를 안 넣음(False)', r is False and '\r' not in t.sent and t.mode == 'w1', (r, t.sent, t.mode))
t = Term(mode='idle', echo_lag=3)
r = env(t)['remote_cmd']('h1')
check('예비 명령: 글자가 늦게 보여도 기다렸다가 Enter(True)', r is True and t.sent == ['/remote-control', '\r'], (r, t.sent))
t = Term(mode='chat', chat_tail=['> /remote-control', '', '╭──────╮', '│ >    │', '╰──────╯', '  ? for shortcuts'])
r = env(t)['remote_cmd']('h1')
check('예비 명령: 지난 대화 줄에 글자가 있어도 입력 칸이 비면 Enter 를 안 넣음', r is False and '\r' not in t.sent, (r, t.sent))


class SlashTerm(Term):
    """쉬는 탭(새 화면 꼴). 입력 칸에 글자가 들어가면 맨 아래가 슬래시 명령 목록으로 바뀌어 모드 줄이 안 보인다. 위쪽 대화에 창 글이 남음"""

    def __init__(self, box=False, **kw):
        super().__init__(mode='idle', **kw)
        self.box = box

    def screen(self):
        Term.screen(self)   # 늦게 보이는 글자 줄을 흘려 보냄
        top = ['> 지휘자', ' Do you want to proceed?', ' ❯ 1. Yes', '   2. No', '', '⏺ 했어요']
        inp = (['╭' + '─' * 30 + '╮', '│ > ' + self.inp, '╰' + '─' * 30 + '╯'] if self.box else ['─' * 40 + ' 세션 - main ─', '❯ ' + self.inp, '─' * 60])
        low = (['  /remote-control     Connect this terminal for remote-control sessions', '  /release-notes      View release notes']
               if self.inp else ['  ⏵⏵ bypass permissions on (shift+tab to cycle)'])
        return ('\r\n' if self.crlf else '\n').join(top + inp + low)


for box in (False, True):
    t = SlashTerm(box=box)
    r = env(t)['remote_cmd']('h1')
    check('예비 명령: 글자를 넣으면 맨 아래가 슬래시 목록으로 바뀌고 위쪽에 ❯ 1. Yes 가 남아도 Enter(True)' + (' 상자 입력 칸' if box else ''),
          r is True and t.sent == ['/remote-control', '\r'], (r, t.sent))
t = Term(mode='chat', chat_tail=['  Resuming session…'])
r = env(t)['remote_cmd']('h1')
check('예비 명령: 입력 칸에 글자가 안 보이면 Enter 를 안 넣음(False)', r is False and '\r' not in t.sent, (r, t.sent))
for mode, opts in (('w1', ('1. Exit', '2. Copy to new-account and continue')), ('w1n', OPTS_N), ('w2', ())):
    t = Term(mode=mode, opts=opts or ('1. Exit', '2. Copy to new-account and continue'))
    r = env(t)['remote_cmd']('h1')
    check(f'예비 명령: 창({mode})이 이미 떠 있으면 글자도 안 넣음(False · 키 0번)', r is False and t.sent == [], (r, t.sent))
fn = next((n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == 'reopen'), None)
body = ast.get_source_segment(TEXT, fn) if fn else ''
i_gate, i_ret, i_rc = body.find('acct_gate('), body.find('return q', body.find('acct_gate(')), body.find('remote_cmd(')
check('reopen 은 창 처리 → 창이면 돌아감 → 그 뒤에만 예비 명령(remote_cmd), Enter 를 함께 넣는 옛 방식 없음',
      0 <= i_gate < i_ret < i_rc and "'/remote-control', '--enter'" not in TEXT, (i_gate, i_ret, i_rc))
rl = next((ln for ln in body.splitlines() if 'remote_cmd(' in ln and ln.strip().startswith('if not remote_cmd')), '')
pre = body[:body.find(rl)] if rl else ''
check('reopen 의 예비 명령 조건은 창 판정(gate_state · dialog_up)으로 봄(「Enter to confirm」 글자만 보던 옛 방식 없음)',
      "'Enter to confirm' not in screen(q['handle'])" not in body and 'not (gate_state(q[\'handle\']) or dialog_up(q[\'handle\']))' in pre, rl)

# (5) 이어하기 지시: 이번 실행이 연 탭을 다시 열면 지시를 다시 넣고, 그 밖에 이미 넣은 대화는 안 넣음
cp_extra = {'NOPROMPT': False, 'PROMPTED': {'s1'}, 'MY_SID': 's9', 'BUSY': {'s1', 's9'}, 'BG': {}, 'CRONS': {}}
cp = env(Term(), names=('cont_prompt',), extra=dict(cp_extra))['cont_prompt']
a, b = cp('s1', True, reopened=True), cp('s1', True)
check('이어하기 지시: 이미 지시를 넣은 대화도 이번 실행이 연 탭을 닫고 다시 열면(reopened) 다시 넣음', bool(a) and '자동 이어하기' in a, a)
check('이어하기 지시: 이미 지시를 넣은 대화를 다른 까닭으로 다시 열면 안 넣음(같은 일이 두 탭에서 돌지 않게)', b is None, b)
c = env(Term(), names=('cont_prompt',), extra=dict(cp_extra, NOPROMPT=True))['cont_prompt']('s1', True, reopened=True)
check('이어하기 지시: --no-prompt 면 reopened 여도 안 넣음 · 지휘자 대화도 안 넣음', c is None and cp('s9', True, reopened=True) is None, c)
pl = next((ln for ln in body.splitlines() if 'cont_prompt(' in ln), '')
check('reopen 은 묶음에 이번 실행이 연 프로세스(OPENED)가 있으면 reopened 로 넘김', 'reopened=' in pl and 'OPENED' in pl, pl.strip()[:120])


# (6) 점검(sweep): 진짜 sweep 을 가짜 세션 목록 · 탭에 붙여 돌린다
def sweep_extra(ps, rec, only='', noself=False, my_sid=None, skipbusy=False, opened=(11,), include_idle=True, bg=None, crons=None):
    class _Ex:
        def __init__(self, _n):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def map(self, f, xs):
            return [f(x) for x in xs]
    return {
        'procs': lambda: [dict(p) for p in ps], 'chats': lambda: [],
        'needs': lambda p, t: p['cfg'] != t or not p['remote'], 'is_target_cfg': lambda cfg, t: cfg == t,
        'alive': lambda pid: True, 'orca_name': lambda cwd: cwd.rsplit('/', 1)[-1],
        'close_all': lambda g: rec['closed'].extend(p['pid'] for p in g),
        'reopen': lambda g, t: rec['reopened'].append(g[0]['sid']) or {'pid': 999},
        'log': lambda *a: rec['logs'].append(' '.join(str(x) for x in a)),
        'ThreadPoolExecutor': _Ex, 'CONSENT': {}, 'OPENED': set(opened), 'STUCK': {}, 'CHATS_MOVED': set(), 'CHATS_LOST': set(),
        'ONLY': [x.strip() for x in only.split(',') if x.strip()] or None, 'IDLE_ONLY': False, 'SKIPBUSY': skipbusy, 'NOSELF': noself, 'MY_SID': my_sid, 'FORCE': False,
        # 쉬는 세션 거르기(기본 켜짐)는 아래 따로 시험한다. 앞 시험들은 예전처럼 쉬는 세션도 다시 여는 갈래(--include-idle)로 본다
        'INCLUDE_IDLE': include_idle, 'BUSY': set(), 'BG': dict(bg or {}), 'CRONS': dict(crons or {}), 'RESUMEWORK': False,
        'IDLE_LEFT': set(), 'SETMODEL': None, 'SETEFFORT': None, 'ALL': False, 'EFFMAP': None, 'WIN': False, 're': re,
        'FORCE_BYPASS': False, 'FORCE_REMOTE': True,   # 원격을 늘 켜는 설정(needs 가 원격 없는 탭을 고르는 것과 맞춤)
    }


def run_sweep(ps, terms, idle_left=(), setmodel=None, **kw):
    rec = {'closed': [], 'reopened': [], 'logs': []}
    kw_ex = sweep_extra(ps, rec, **kw)
    kw_ex.update(IDLE_LEFT=set(idle_left), SETMODEL=setmodel)
    ns = env(terms, names=BASE + ('sweep', 'only_remote_missing', 'only_hit', 'working', 'fix_hint', '_q'), extra=kw_ex)
    ns.setdefault('shlex', __import__('shlex'))
    n = ns['sweep']('new', 1, '2차')
    run_sweep.idle_left = set(ns['IDLE_LEFT'])
    return n, rec, ns['CONSENT']


def P(pid, sid, h, cfg, name='a', busy=False, remote=False, bypass=True):
    return dict(pid=pid, sid=sid, cwd='/w/' + name, handle=h, cfg=cfg, name=name, busy=busy, remote=remote, bypass=bypass, kind='term')


def W1N(**kw):
    return Term(mode='w1n', opts=OPTS_N, **kw)


# 새 계정 탭(스크립트가 연 11, 창2) + Orca 가 늦게 연 같은 대화의 옛 계정 탭(12): 11 만 남기고 12 닫음, 다시 열지 않음
terms = {'h11': Term(mode='w2'), 'h12': Term(mode='chat', chat_tail=['> 일하는 중'])}
n, rec, cons = run_sweep([P(11, 's1', 'h11', 'new'), P(12, 's1', 'h12', 'old')], terms)
check('점검: 새 계정 탭이 창이면 다시 열지 않고 겹친 탭만 닫고 동의 대기 목록에',
      n == 0 and rec['reopened'] == [] and rec['closed'] == [12] and cons.get('s1') == 'a', (n, rec['reopened'], rec['closed'], cons))
# 새 계정 탭이 2.1.345 창1 · 2.1.340 창1: 키 없이 그대로 두고 대기 목록에(「원격만 안 붙음」으로 적지 않음)
for tm, lab in ((W1N(), '2.1.345'), (Term(), '2.1.340')):
    terms = {'h11': tm}
    n, rec, cons = run_sweep([P(11, 's1', 'h11', 'new')], terms)
    check(f'점검: 새 계정 탭이 {lab} 창1 이면 키 0번 · 다시 열지 않고 동의 대기 목록에(원격만 없는 탭으로 안 봄)',
          tm.sent == [] and tm.mode in ('w1', 'w1n') and n == 0 and rec['reopened'] == [] and cons.get('s1') == 'a'
          and not any('원격만' in x for x in rec['logs']), (tm.sent, n, rec['reopened'], cons, rec['logs']))
# 옛 계정 탭만 창1(2.1.345): 키를 안 넣고 다시 엶
terms = {'h21': W1N()}
n, rec, cons = run_sweep([P(21, 's2', 'h21', 'old')], terms)
check('점검: 옛 계정 탭만 창이면 키 없이 다시 엶', terms['h21'].sent == [] and rec['reopened'] == ['s2'] and not cons, (terms['h21'].sent, rec['reopened'], cons))
# --only b: a 탭(창1)에는 키를 안 넣음
terms = {'h11': W1N(), 'h31': Term(mode='chat', chat_tail=['> b'])}
n, rec, cons = run_sweep([P(11, 's1', 'h11', 'new', name='a'), P(31, 's3', 'h31', 'old', name='b')], terms, only='b')
check('점검: --only 밖 탭에는 키를 안 넣음', terms['h11'].sent == [] and rec['reopened'] == ['s3'], (terms['h11'].sent, rec['reopened']))
# 일하는 중 거르기(SKIPBUSY): 거른 묶음의 창 탭에는 키를 안 넣음
terms = {'h11': W1N(), 'h12': Term(mode='chat', chat_tail=['> 일하는 중'])}
n, rec, cons = run_sweep([P(11, 's1', 'h11', 'new'), P(12, 's1', 'h12', 'old', busy=True)], terms, skipbusy=True)
check('점검: 일하는 중이라 거른 묶음에는 키를 안 넣음', terms['h11'].sent == [] and rec['closed'] == [] and n == 0, (terms['h11'].sent, rec['closed']))
# 사용자가 동의해 이어 일하는 새 계정 탭(11, 원격 켜짐) + Orca 가 늦게 연 같은 대화의 창 탭(14): 창 탭에 키를 안 넣고 reopen 에 맡김(11 을 남김)
terms = {'h11': Term(mode='chat', chat_tail=['> 이어서 일하는 중', '  ? for shortcuts']), 'h14': W1N()}
n, rec, cons = run_sweep([P(11, 's1', 'h11', 'new', busy=True, remote=True), P(14, 's1', 'h14', 'new')], terms)
check('점검: 창 없이 도는 탭이 있으면 창 탭에 키를 안 넣고 그 탭을 닫지 않음(reopen 이 정리)',
      terms['h14'].sent == [] and rec['closed'] == [] and rec['reopened'] == ['s1'] and not cons, (terms['h14'].sent, rec['closed'], rec['reopened'], cons))
# 창 탭 둘: 스크립트가 연 11 은 창1, Orca 가 연 12 는 창2 → 12 를 남기고 11 은 키 없이 닫음
for t11, lab in ((Term(gap=4), '2.1.340 창1'), (W1N(), '2.1.345 창1')):
    terms = {'h11': t11, 'h12': Term(mode='w2')}
    n, rec, cons = run_sweep([P(11, 's1', 'h11', 'new'), P(12, 's1', 'h12', 'new')], terms)
    check(f'점검: 창 탭이 여럿이면 창2 탭을 남기고 나머지({lab})는 키 없이 닫음', rec['closed'] == [11] and t11.sent == [] and terms['h12'].sent == [] and n == 0,
          (rec['closed'], t11.sent, terms['h12'].sent, n))
# --no-self: 지휘자 대화(s9)는 닫지도 열지도 않음
terms = {'h91': Term(mode='chat', chat_tail=['> 지휘자']), 'h92': Term(mode='chat', chat_tail=['> 지휘자'])}
n, rec, cons = run_sweep([P(91, 's9', 'h91', 'old'), P(92, 's9', 'h92', 'new')], terms, noself=True, my_sid='s9')
check('점검: --no-self 면 지휘자 대화 탭은 안 건드림', rec['closed'] == [] and rec['reopened'] == [], (rec['closed'], rec['reopened']))
# 이번 실행이 새 계정으로 연 탭(11)이 원격만 안 붙음: 다시 열지 않고 알리기만. 이번 실행이 안 연 같은 상태의 탭(21)은 다시 엶
terms = {'h11': Term(mode='chat', chat_tail=['> 이어서 일하는 중', '  ⏵⏵ bypass permissions on (shift+tab to cycle)']),
         'h21': Term(mode='chat', chat_tail=['> 쉼', '  ? for shortcuts'])}
n, rec, cons = run_sweep([P(11, 's1', 'h11', 'new', name='a'), P(21, 's2', 'h21', 'new', name='b')], terms)
check('점검: 이번 실행이 연 탭이 원격만 없으면 다시 열지 않음(check.no_remote 로 알림) · 안 연 탭은 다시 엶',
      rec['reopened'] == ['s2'] and rec['closed'] == [] and any('원격만' in x and 'a' in x for x in rec['logs']), (rec['reopened'], rec['logs']))
terms = {'h11': Term(mode='chat', chat_tail=['> 일하는 중', '  ? for shortcuts'])}
n, rec, cons = run_sweep([P(11, 's1', 'h11', 'new', bypass=False)], terms)
check('점검: 승인 생략을 늘 켜지 않으면 승인 생략이 아니어도 원격만 없는 탭으로 봄(다시 안 엶)', rec['reopened'] == [], rec['reopened'])
rec = {'closed': [], 'reopened': [], 'logs': []}
ns = env(terms, names=('only_remote_missing',), extra=dict(sweep_extra([], rec), FORCE_BYPASS=True))
check('점검: 승인 생략을 늘 켜면 승인 생략이 아닌 탭은 원격만 없는 탭이 아님(다시 열 대상에 남음)',
      ns['only_remote_missing'](P(11, 's1', 'h11', 'new', bypass=False), 'new') is False and ns['only_remote_missing'](P(11, 's1', 'h11', 'new'), 'new') is True)
ns = env(terms, names=('only_remote_missing',), extra=dict(sweep_extra([], rec), FORCE_REMOTE=False))
check('점검: 원격을 늘 켜지 않으면 원격만 없는 탭 판정은 해당 없음(False)', ns['only_remote_missing'](P(11, 's1', 'h11', 'new'), 'new') is False)


# 이번 실행이 연 탭(11, 원격만 없음, 창 없이 일하는 중) + Orca 가 늦게 연 같은 대화의 창 탭(14): 창 갈래가 14 를 남기고 11 을 닫지 않고 reopen 에 맡김
terms = {'h11': Term(mode='chat', chat_tail=['> 이어서 일하는 중', '  ⏵⏵ bypass permissions on (shift+tab to cycle)']), 'h14': W1N()}
n, rec, cons = run_sweep([P(11, 's1', 'h11', 'new', busy=True), P(14, 's1', 'h14', 'new')], terms)
check('점검: 이번 실행이 연 탭이 원격만 없고 창 없이 일하면, 같은 대화의 창 탭이 와도 그 탭을 닫지 않고 reopen 에 맡김(키 0번)',
      rec['closed'] == [] and rec['reopened'] == ['s1'] and not cons and terms['h14'].sent == [], (rec['closed'], rec['reopened'], cons))


# reopen: 이번 실행이 연 탭(11, 원격만 없음)과 Orca 가 늦게 연 겹친 탭(12)이 오면 11 을 남기고 12 만 닫음
def run_reopen(group, terms):
    rec = {'closed': [], 'reopened': [], 'logs': []}
    ex = sweep_extra([], rec)
    ns = env(terms, names=BASE + ('reopen', 'only_remote_missing', 'only_hit', 'working', 'fix_hint'), extra=ex)
    try:
        return ns['reopen'](group, 'new'), rec
    except Exception as e:   # 남길 탭을 못 찾아 다시 여는 길로 가면 가짜 환경에 없는 함수에서 멈춘다
        return repr(e)[:80], rec


terms = {'h11': Term(mode='chat', chat_tail=['> 이어서 일하는 중', '  ⏵⏵ bypass permissions on (shift+tab to cycle)']), 'h12': Term(mode='chat', chat_tail=['> 옛 계정'])}
q, rec = run_reopen([P(11, 's1', 'h11', 'new'), P(12, 's1', 'h12', 'old')], terms)
check('reopen: 이번 실행이 연 탭이 원격만 없으면 그 탭을 남기고 겹친 탭만 닫음(다시 열지 않음)',
      isinstance(q, dict) and q.get('pid') == 11 and rec['closed'] == [12], (q, rec['closed']))
terms = {'h11': Term(mode='chat', chat_tail=['> 이어서 일하는 중', '  ⏵⏵ bypass permissions on (shift+tab to cycle)']), 'h14': W1N()}
q, rec = run_reopen([P(11, 's1', 'h11', 'new', busy=True), P(14, 's1', 'h14', 'new')], terms)
check('reopen: 원격만 없는 이번 실행 탭 + 창 탭이면 그 탭을 남기고 창 탭만 닫음(키 0번)',
      isinstance(q, dict) and q.get('pid') == 11 and rec['closed'] == [14] and terms['h14'].sent == [], (q, rec['closed'], terms['h14'].sent))
gl = next((ln for ln in body.splitlines() if ln.strip().startswith('good = ')), '')
check('reopen 은 창에 걸린 탭을 「맞게 열린 탭」으로 남기지 않음', 'not gate_state(' in gl and 'only_remote_missing(' in gl, gl.strip()[:160])

# (6-1) 끝날 때 창이 남은 탭: Orca 알림에 띄우고, 못 띄운 탭만 글로 알릴 목록에. 읽음으로 되돌릴 목록에서도 뺌
def top(test):
    return [n for n in TREE.body if test(ast.get_source_segment(TEXT, n) or '')]


_end = top(lambda x: x.startswith('if TO_READ:') or x.startswith('_gated = ') or x.startswith("res['consent_wait'] = ") or x.startswith("res['bell_failed'] = ") or x.startswith("if res['bell_failed']"))
check('끝 처리 줄 다섯을 찾음', len(_end) == 5, [ast.get_source_segment(TEXT, n)[:60] for n in _end])


def run_end(notify, why=''):
    terms = {'h1': W1N(), 'h2': W1N(), 'h3': Term(mode='chat', chat_tail=['> 일하는 중', '  ? for shortcuts'])}
    ps = [dict(pid=i, sid=f's{i}', handle=f'h{i}', cwd=f'/w/{i}', name=f'세션{i}') for i in (1, 2, 3)]
    seen = []
    bell_tool = type('B', (), dict(notify=staticmethod(lambda h, pane=None, wt=None: seen.append((h, wt)) or notify(h)), why_not=staticmethod(lambda: why)))
    ns = env(terms, names=BASE + ('bell',), extra={'procs': lambda: ps, 'TO_READ': {'/w/1', '/w/3'}, 'wt_path': lambda c: c, 'orca_bell': bell_tool, 'CONSENT': {'s1': '앱 › 하나'},
                                                   'orca_name': lambda c: None, 'res': {}})
    exec(compile(ast.Module(body=_end, type_ignores=[]), SRC, 'exec'), ns)
    return ns['res'], ns['TO_READ'], seen, [t.sent for t in terms.values()]


r, tr, seen, sent = run_end(lambda h: h == 'h1', 'Orca 설정이 꺼져 있음')
check('창이 뜬 탭마다 Orca 알림에 띄우고 못 띄운 탭만 bell_failed 와 까닭으로 남김',
      r == {'consent_wait': ['세션2', '앱 › 하나'], 'bell_failed': ['세션2'], 'bell_hint': 'Orca 설정이 꺼져 있음'} and seen == [('h1', '/w/1'), ('h2', '/w/2')], (r, seen))
check('창이 뜬 탭은 읽음으로 되돌리지 않고, 창에는 아무것도 안 보냄', tr == {'/w/3'} and sent == [[], [], []], (tr, sent))
r, tr, seen, sent = run_end(lambda h: True, '꺼져 있음')
check('모두 띄웠으면 글로 알릴 것이 없음', r == {'consent_wait': ['세션2', '앱 › 하나'], 'bell_failed': []}, r)
r, tr, seen, sent = run_end(lambda h: 1 / 0)
check('벨 도구가 오류를 내도 멈추지 않고 못 띄운 것으로 봄', r.get('bell_failed') == ['세션2', '앱 › 하나'] and 'bell_hint' not in r, r)

# (7) 끝 알림: 지휘자 탭이 창이면 글 · Enter 를 안 넣음, 창이 아니면 넣음
tail = next(n for n in reversed(TREE.body) if isinstance(n, ast.If) and 'NOSELF' in ast.get_source_segment(TEXT, n.test))


def run_tail(term):
    ns = env(term, names=BASE, extra={'me': 5, 'NOSELF': False, 'ONLY': None, 'WITHSELF': False, 'MY_P': None, 'orca_name': lambda c: None, 'log': lambda *a: None,
                                      'procs': lambda: [{'pid': 5, 'handle': 'h5'}]})
    exec(compile(ast.Module(body=[tail], type_ignores=[]), SRC, 'exec'), ns)
    return term.sent


t = Term(mode='w2')
check('끝 알림: 지휘자 탭이 창2 면 글 · Enter 를 안 넣음', run_tail(t) == [], t.sent)
_calls = []
_t5 = Term(mode='chat', chat_tail=['> 지휘자', '  ? for shortcuts'])
_ns = env(_t5, names=BASE, extra={'me': 5, 'NOSELF': False, 'ONLY': None, 'WITHSELF': False, 'MY_P': {'pid': 5, 'cwd': '/w/지휘자'},
                                  'orca_name': lambda c: '지휘자 프로젝트', 'log': lambda *a: None, 'procs': lambda: [{'pid': 5, 'handle': 'h5'}]})
_sh0 = _ns['sh']
_ns['sh'] = lambda *a, **k: (_calls.append(a), _sh0(*a, **k))[1]
exec(compile(ast.Module(body=[tail], type_ignores=[]), SRC, 'exec'), _ns)
_ren = [a for a in _calls if 'rename' in a]
check('끝: 지휘자 탭 제목을 Orca 이름으로 한 번 되돌림(지휘자 핸들로)',
      len(_ren) == 1 and 'h5' in _ren[0] and '지휘자 프로젝트' in _ren[0], _ren)
t = W1N()
check('끝 알림: 지휘자 탭이 2.1.345 창1 이면 글 · Enter 를 안 넣음', run_tail(t) == [], t.sent)
t = Term(mode='chat', chat_tail=['> 지휘자', '  ? for shortcuts'])
check('끝 알림: 창이 아니면 알림 글을 넣음', len(run_tail(t)) == 1 and '지휘자 자동 알림' in t.sent[0], t.sent[:1])
t = Term(mode='chat', chat_tail=['> 지휘자', ' Do you want to allow this?', ' ❯ 1. Yes', '   2. No', '', ' Esc to cancel · Tab to amend'])
check('끝 알림: 지휘자 탭 맨 아래가 2.1.340 권한 창(바닥 줄 Esc to cancel · Tab to amend)이면 글 · Enter 를 안 넣음', run_tail(t) == [], t.sent)
# 2.1.345 권한 창 실화면(12-11 14:06 작성자 맥 당번): 맨 아래 3줄이 ❯ 1. Yes · 2. No · 소문자 바닥 줄(Enter to confirm 없음)
FOOT345 = ' tab to amend · ctrl+x r to report unwanted prompt · esc to cancel'
PERM_345 = ['> 지휘자', ' Bash command', '   git status', ' Do you want to proceed?', ' ❯ 1. Yes', '   2. No', FOOT345]
for crlf in (False, True):
    t = Term(mode='chat', chat_tail=PERM_345, crlf=crlf)
    d = env(Term(mode='chat', chat_tail=PERM_345, crlf=crlf))['dialog_up']('h1')
    check('끝 알림: 2.1.345 권한 창 실화면(소문자 바닥 줄) → 창(글 · Enter 를 안 넣음)' + (' CRLF' if crlf else ''), d is True and run_tail(t) == [], (d, t.sent))
# 바닥 줄 규칙만으로도: ❯ 표시가 안 그려져 아래에서 첫 ❯ · > 줄이 위쪽 빈 입력 줄 흔적이어도 소문자 바닥 줄이면 창
FOOT_ONLY = ['❯', ' Do you want to proceed?', '   1. Yes', '   2. No', FOOT345]
d = env(Term(mode='chat', chat_tail=FOOT_ONLY))['dialog_up']('h1')
check('dialog_up: 소문자 바닥 줄(esc to cancel)은 대소문자 없이 창으로 봄', d is True, d)
# 바닥 줄이 아예 없는 꼴(앞으로의 판 대비): 아래에서 첫 ❯ · > 줄이 번호 줄이면 창
PERM_N = ['> 지휘자', ' Bash command', '   git status', ' Do you want to proceed?', ' ❯ 1. Yes', "   2. Yes, and don't ask again for git commands", '   3. No', '']
for crlf in (False, True):
    t = Term(mode='chat', chat_tail=PERM_N, crlf=crlf)
    d = env(Term(mode='chat', chat_tail=PERM_N, crlf=crlf))['dialog_up']('h1')
    check('끝 알림: 권한 창 바닥 줄이 아예 없는 꼴 → 창(글 · Enter 를 안 넣음)' + (' CRLF' if crlf else ''), d is True and run_tail(t) == [], (d, t.sent))
# 바닥 줄 없는 편집 창: 선택지 「(shift+tab)」은 입력 칸 꼬리가 아님(꼬리는 「shift+tab to cycle」)
EDIT_N = ['> 지휘자', ' Do you want to create notes.md?', ' ❯ 1. Yes', '   2. Yes, allow all edits during this session (shift+tab)',
          '   3. No, and tell Claude what to do differently (esc)', '']
t = Term(mode='chat', chat_tail=EDIT_N)
d = env(Term(mode='chat', chat_tail=EDIT_N))['dialog_up']('h1')
check('끝 알림: 바닥 줄 없는 편집 창(선택지에 (shift+tab)) → 창(글 · Enter 를 안 넣음)', d is True and run_tail(t) == [], (d, t.sent))
# 입력 칸인데 지난 대화에 ❯ 1. Yes 글이 남은 탭: 맨 아래 3줄이 입력 칸 꼬리라 창이 아님
PAST = ['> 지휘자', ' Do you want to proceed?', ' ❯ 1. Yes', '   2. No', '', '⏺ 했어요', '', '╭────────────────╮', '│ >              │', '╰────────────────╯',
        '  ⏵⏵ bypass permissions on (shift+tab to cycle)']
for crlf in (False, True):
    t = Term(mode='chat', chat_tail=PAST, crlf=crlf)
    d = env(Term(mode='chat', chat_tail=PAST, crlf=crlf))['dialog_up']('h1')
    check('끝 알림: 입력 칸인데 지난 대화에 ❯ 1. Yes 글 → 창 아님(알림 글을 넣음)' + (' CRLF' if crlf else ''),
          d is False and len(run_tail(t)) == 1 and '지휘자 자동 알림' in t.sent[0], (d, t.sent[:1]))
# 아래에서 첫 ❯ · > 줄 판정의 가장자리: 번호 줄 · 그 밖의 글은 창, 빈 줄 · 슬래시 명령은 창 아님, 글 아래에 입력 칸 꼬리가 있으면 입력 칸의 초안
def du(lines):
    return env(Term(mode='chat', chat_tail=['> 앞 대화'] + lines + ['']))['dialog_up']('h1')
edge = {'❯ 10. Ten': True, '│ ❯ 2. No │': True, '> 1. Yes': True, '> Yes, set auto mode as my default permission mode': True, '❯ 1개 남음': True,
        '❯ /co': False, '❯': False, '│ >      │': False, '│ > /remote-control │': False}
bad_edge = {k: du([k]) for k, v in edge.items() if du([k]) is not v}
MODE_N = ['╭─ Switch to bypass permissions? ─────╮', '│ In bypass permissions mode, Claude Code will not ask for your approval.', '│', '│   Switch to plan mode',
          '│   Switch to auto mode', '│ ❯ Stay in default mode', '│   Use bypass permissions for this session',
          '│   Always start in bypass permissions when you launch with it', '│', '╰──────────────╯']
DRAFT = ['⏺ 했어요', '─' * 40 + ' 세션 - main ─', '❯ 이따 볼 것', '─' * 60, '  ⏵⏵ bypass permissions on (shift+tab to cycle)', '                    /rc']
more = {'모드 전환 창 바닥 줄 없음(번호 없음, 아래가 Use bypass permissions for … 선택지)': (MODE_N, True),
        '입력 칸 초안 글 + 그 아래 모드 줄(맨 아래 /rc)': (DRAFT, False), '입력 칸 초안 글인데 아래에 모드 줄이 안 보임': (DRAFT[:3], True)}
# 작업 끝 검토 둘째 바퀴: 모드 전환 창 바닥 줄(…shift+tab to cycle…)이 테두리 · 꺾임으로 아래에서 넷째 줄 위로 밀림, 선택지 설명이 길어 ❯ 1. 이 위로 밀림,
# 꺾인 선택지 둘째 줄이 > 로 시작함 → 모두 창
MFOOT = '│ ↑/↓ to navigate · Enter to confirm · shift+tab to cycle · Esc to cancel'
MODE_PUSH = MODE_N[:-1] + [MFOOT, '│', '╰──────────────╯', '─' * 40 + ' 세션 - main ─']
MODE_WRAP = MODE_N[:-1] + ['│ ↑/↓ to navigate · Enter to confirm · shift+tab to cycle · Esc', '│ to cancel', '╰──────────────╯', '─' * 40 + ' 세션 - main ─']
MODE_WRAP_B = [x.replace('│ ❯ Stay in default mode', '│   Stay in default mode').replace('│   Use bypass permissions for this session', '│ ❯ Use bypass permissions for this session') for x in MODE_WRAP]
ASK_LONG = [' 어느 쪽으로 할까요?', ' ❯ 1. 사과'] + ['     사과를 고르면 이어서 할 일 %d' % k for k in range(16)] + ['   2. 배', '     배를 고릅니다.', '   3. Type something.']
WRAP_GT = [' Do you want to proceed?', ' ❯ 1. Yes', '   2. Yes, and always allow echo hi', '      > /tmp/x * from this project', '   3. No']
more.update({'모드 전환 창 바닥 줄이 테두리로 넷째 줄 위로 밀림': (MODE_PUSH, True), '모드 전환 창 바닥 줄이 꺾여 넷째 줄 위로 밀림': (MODE_WRAP, True),
             '꺾여 밀린 모드 전환 창에서 ❯ 를 bypass 줄로 옮겨 둠': (MODE_WRAP_B, True), '선택지 설명이 길어 ❯ 1. 이 끝 14줄 위로 밀린 선택 창': (ASK_LONG, True),
             '꺾인 선택지 둘째 줄이 들여쓴 > 로 시작하는 권한 창': (WRAP_GT, True)})
bad_more = {k: du(v) for k, (v, w) in more.items() if du(v) is not w}
check('dialog_up 아래에서 첫 ❯ · > 줄: 번호 줄(❯ 1. · 윈도우 > 1.)은 창, 빈 줄 · 슬래시 명령은 창 아님, 그 밖의 글은 아래에 입력 칸 꼬리가 있을 때만 창 아님, 핸들 없음은 창 아님',
      bad_edge == {} and bad_more == {} and env(Term(mode='idle'))['dialog_up'](None) is False, (bad_edge, bad_more))
# 실측 화면 꼴(키트 slack-conductor 시험의 screens.json): 세션 이름 줄 아래 빈 ❯ 입력 줄, 모드 줄 아래에 /rc · 백그라운드 · 업데이트 줄이 더 붙음.
# 위쪽 대화에 창 글(❯ 1. Yes)이 남아도 창이 아님. auto 기본값 창 · 바닥 줄 없는 신뢰 창은 번호가 없어도 창
RULE, NAMEL = '─' * 60, '─' * 40 + ' 세션 - main ─'
LIVE2 = ['⏺ (앞 대화)', ' Do you want to proceed?', ' ❯ 1. Yes', '   2. No', '✻ Worked for 2m 33s · done 1:15 PM · 4 shells still running', NAMEL, '❯', RULE,
         '  ⏵⏵ bypass permissions on · 4 shells · ⧉ page · ↓ to manage                2% until auto-compact', '                    /rc',
         '  ⏺ main', '  ◯ general-purpose  waiting on 1 shell · since 3:17 AM']
LIVE5 = ['⏺ (앞 대화)', ' ❯ 1. Yes', '   2. No', '✻ Worked for 1m 33s · done 4:19 AM', NAMEL, '❯', RULE, '  ⏵⏵ bypass permissions on (shift+tab to cycle) · ⧉ page',
         '                ✔ Update installed · Restart to update', '                new task? /clear to save 200k tokens', '                    /rc']
AUTOM = ['⏺ (앞 대화)', RULE, '  Make auto mode your default permission mode?', '  Auto mode lets Claude handle permission prompts automatically.',
         '  ❯ Yes, set auto mode as my default permission mode', '    No, keep bypass permissions']
TRUSTN = [' Quick safety check: Is this a project you created or one you trust?', ' ❯ 1. Yes, I trust this folder', '   2. No, exit']
for label, scr, want in [('쉬는 화면 live-2 꼴(모드 줄 아래 /rc · 백그라운드 줄) + 위쪽 창 글 → 창 아님', LIVE2, False),
                         ('쉬는 화면 live-5 꼴(모드 줄 아래 업데이트 · /clear 줄) + 위쪽 창 글 → 창 아님', LIVE5, False),
                         ('auto 기본값 창(번호 · 바닥 줄 없음) → 창(Enter 가 Yes 를 누르지 않게)', AUTOM, True),
                         ('신뢰 창 바닥 줄 없음 → 창(Enter 가 No, exit 를 누르지 않게)', TRUSTN, True)]:
    for crlf in (False, True):
        t = Term(mode='chat', chat_tail=scr, crlf=crlf)
        d = env(Term(mode='chat', chat_tail=scr, crlf=crlf))['dialog_up']('h1')
        sent = run_tail(t)
        ok_ = d is want and (sent == [] if want else (len(sent) == 1 and '지휘자 자동 알림' in sent[0]))
        check('끝 알림: ' + label + (' CRLF' if crlf else ''), ok_, (d, sent[:1]))
t = Term(mode='idle', inp='/remote-control')
sent = run_tail(t)
check('끝 알림: 입력 칸에 늦게 들어간 예비 명령 글자는 먼저 실행해 비우고 알림을 따로 넣음',
      len(sent) == 2 and sent[0] == '\r' and '지휘자 자동 알림' in sent[1] and not sent[1].startswith('/remote-control'), sent[:2])
check('끝 기록에 consent_wait 목록 · 알림 글이 「Copy to … and continue」 고르기도 사용자 몫이라고 알림',
      "res['consent_wait']" in TEXT and '「Copy to … and continue」 고르기 · Continue 는 사용자 몫' in TEXT)


# (8) 쉬는 세션은 다시 열지 않음(기본) · 여럿 --only · 잠금 · 모델 일괄 · 예비 명령 글자 지우기
terms = {'h21': Term(mode='chat', chat_tail=['> 쉼', '  ? for shortcuts'])}
n, rec, cons = run_sweep([P(21, 's2', 'h21', 'old')], terms, include_idle=False)
check('쉬는 세션: 기본은 옛 계정 쉬는 탭을 다시 열지 않고 기록에 「--fix --only」 안내',
      rec['reopened'] == [] and rec['closed'] == [] and any('쉬는 세션 1개' in x and '--only' in x for x in rec['logs']), (rec['reopened'], rec['logs']))
check('쉬는 세션: 일부러 남긴 대화를 IDLE_LEFT 에 적음(check 가 idle_left 로 따로 냄)', run_sweep.idle_left == {'s2'}, run_sweep.idle_left)
ns = {'procs': lambda: [P(21, 's2', 'h21', 'old', name='쉼'), P(22, 's3', 'h22', 'old', name='남음')],
      'chats': lambda: [dict(P(23, 's4', None, 'old', name='채팅 쉼'), kind='chat'), dict(P(24, 's5', None, 'old', name='채팅 남음'), kind='chat')],
      'is_target_cfg': lambda cfg, t: cfg == t, 'FORCE_BYPASS': False, 'FORCE_REMOTE': False, 'WIN': False, 'UNMANAGED': {},
      'CHATS_MOVED': set(), 'CHATS_LOST': set(), 'IDLE_LEFT': {'s2', 's4'}}
exec(compile(pick({'check'}), SRC, 'exec'), ns)
r = ns['check']('new')
check('끝 점검: 쉬어서 남긴 세션은 wrong_account · chat_wrong_account 가 아니라 idle_left 에(남은 일로 보지 않게)',
      r['wrong_account'] == ['남음'] and r['chat_wrong_account'] == ['채팅 남음'] and r['idle_left'] == ['쉼', '채팅 쉼'], r)
ns.update(procs=lambda: [P(21, 's2', 'h21', 'new', name='모델만 쉼'), P(22, 's3', 'h22', 'new', name='원격 없음')], chats=lambda: [],
          IDLE_LEFT={'s2'}, FORCE_REMOTE=True)
r = ns['check']('new')
check('끝 점검: 계정이 같아도(--all --set-model) 쉬어서 남긴 세션은 idle_left 에, 원격 늘 켜기의 no_remote 에서는 뺌',
      r['idle_left'] == ['모델만 쉼'] and r['no_remote'] == ['원격 없음'] and r['wrong_account'] == [], r)
n, rec, cons = run_sweep([P(21, 's2', 'h21', 'old', busy=True)], {'h21': Term(mode='chat', chat_tail=['> 일함'])}, include_idle=False, idle_left={'s2'})
check('쉬는 세션: 앞 차례에 쉬다가 이번에 다시 여는 세션은 IDLE_LEFT 에서 뺌(실패하면 wrong_account 로 보이게)',
      rec['reopened'] == ['s2'] and run_sweep.idle_left == set(), (rec['reopened'], run_sweep.idle_left))
n, rec, cons = run_sweep([P(21, 's2', 'h21', 'old')], {'h21': Term(mode='chat', chat_tail=['> 쉼'])}, include_idle=False, setmodel='claude-opus-5-5')
check('쉬는 세션 기록 줄: 모델을 정한 실행이면 일 줄 때 명령에 --all --set-model <그 값> 까지',
      any('--fix --only "<이름>" --all --set-model claude-opus-5-5' in x for x in rec['logs']), rec['logs'])
_dry = next(n for n in TREE.body if isinstance(n, ast.Assign) and any(getattr(x, 'id', '') == '_idle_dry' for x in n.targets))
_sidsn = next(n for n in TREE.body if isinstance(n, ast.Assign) and any(getattr(x, 'id', '') == '_sids' for x in n.targets))
_todo = next(n for n in TREE.body if isinstance(n, ast.Assign) and any(getattr(x, 'id', '') == 'todo' for x in n.targets))
_oth = [P(21, 's2', 'h21', 'old', name='쉼'), P(22, 's3', 'h22', 'old', name='일함', busy=True), P(23, 's4', 'h23', 'old', name='겹침'), P(24, 's4', 'h24', 'new', name='겹침')]
for only, inc, want in ((None, False, ['겹침', '일함']), (None, True, ['겹침', '쉼', '일함']), (['쉼'], False, ['쉼'])):
    ns = {'others': _oth, '_chats0': [], 'me': 5, 'is_target_cfg': lambda cfg, t: cfg == t, 'ONLY': only, 'INCLUDE_IDLE': inc, 'FIX': True,
          'BUSY': set(), 'BG': {}, 'CRONS': {}, 'needs': lambda p, t: p['cfg'] != t, 'only_hit': lambda n: n in (only or []), 't': 'new'}
    exec(compile(pick({'working'}), SRC, 'exec'), ns)
    exec(compile(ast.Module(body=[_sidsn, _dry, _todo], type_ignores=[]), SRC, 'exec'), ns)
    check(f'--fix --dry 목록이 실제 실행처럼 쉬는 세션을 뺌(--only {only} · --include-idle {inc})', ns['todo'] == want, ns['todo'])
ns.update(others=[P(21, 's2', 'h21', 'old', name='쉼')], _chats0=[dict(P(31, 's2', None, 'old', name='쉼'), kind='chat')], ONLY=None, INCLUDE_IDLE=False)
exec(compile(ast.Module(body=[_sidsn, _dry, _todo], type_ignores=[]), SRC, 'exec'), ns)
check('--fix --dry: 같은 대화가 터미널 탭 · 채팅으로 겹치면 쉬어도 다시 열 목록에(sweep 이 겹침으로 정리하듯)', ns['todo'] == ['쉼'], ns['todo'])
check('채팅 모드 세션 목록은 한 번만 받아 같이 씀', TEXT.count('_chats0 = chats()') == 1 and 'for c in chats() if c[\'sid\'] and c[\'pid\'] != me' not in TEXT)
check('채팅 모드 세션도 백그라운드 · 예약을 봄(쉬는 채팅으로 잘못 걸러 옛 계정에 남기지 않게)',
      "_seen = [p['sid'] for p in others] + [c['sid'] for c in _chats0" in TEXT and 'BG.update({s: open_bg(s) for s in _seen})' in TEXT
      and 'CRONS.update({s: open_crons(s) for s in _seen})' in TEXT)
n, rec, cons = run_sweep([P(21, 's2', 'h21', 'old', busy=True)], terms, include_idle=False)
check('쉬는 세션: 일하는 탭은 기본에서도 다시 엶', rec['reopened'] == ['s2'], rec['reopened'])
for kw, lab in ((dict(bg={'s2': ['npm run dev']}), '백그라운드'), (dict(crons={'s2': ['매일 9시']}), '예약')):
    n, rec, cons = run_sweep([P(21, 's2', 'h21', 'old')], terms, include_idle=False, **kw)
    check(f'쉬는 세션: {lab}이 있던 탭은 쉬어도 다시 엶', rec['reopened'] == ['s2'], rec['reopened'])
terms = {'h11': Term(mode='chat', chat_tail=['> 쉼', '  ? for shortcuts']), 'h12': Term(mode='chat', chat_tail=['> 쉼'])}
n, rec, cons = run_sweep([P(11, 's1', 'h11', 'new', remote=True), P(12, 's1', 'h12', 'old')], terms, include_idle=False)
check('쉬는 세션: 같은 대화가 두 탭에 열린 겹침은 쉬어도 정리함', rec['reopened'] == ['s1'], (rec['reopened'], rec['logs']))
terms = {'h11': Term(mode='chat', chat_tail=['> a']), 'h31': Term(mode='chat', chat_tail=['> b']), 'h41': Term(mode='chat', chat_tail=['> c'])}
n, rec, cons = run_sweep([P(11, 's1', 'h11', 'old', name='프로젝트 A - main'), P(31, 's3', 'h31', 'old', name='프로젝트 B - main'),
                          P(41, 's4', 'h41', 'old', name='프로젝트 C - main')], terms, only='프로젝트 A, 프로젝트 C', include_idle=False)
check('--only 쉼표 여럿: 고른 두 세션만 다시 엶(쉬어도, --only 는 쉬는 세션 거르기보다 먼저)', sorted(rec['reopened']) == ['s1', 's4'], rec['reopened'])
ns = {}
exec(compile(pick({'only_hit'}), SRC, 'exec'), ns)
ns['ONLY'] = None
check('--only 없으면 only_hit 은 늘 False', ns['only_hit']('아무 이름') is False)

t = Term(mode='chat', chat_tail=['  Resuming session…'])
r = env(t)['remote_cmd']('h1')
check('예비 명령: 글자가 끝내 안 보이면 줄 지우기(Ctrl+U)를 이어 넣어 남은 글자가 뒤 입력과 붙지 않게', r is False and t.sent == ['/remote-control', '\x15'], (r, t.sent))
t = Term(mode='idle', late=True)
r = env(t)['remote_cmd']('h1')
check('예비 명령: 창이 뜬 탭에는 줄 지우기도 안 넣음', '\x15' not in t.sent, t.sent)

ns = {'re': re}
exec(compile(pick({'mapped_flags'}), SRC, 'exec'), ns)
ns.update(SETMODEL='claude-opus-5-5', SETEFFORT='xhigh', EFFMAP={'default': 'high', 'xhigh': []})
check('--set-model · --set-effort: 원래 --model · --effort 를 바꾸고 effort-map 보다 먼저',
      ns['mapped_flags']('--model=sonnet --effort high --chrome', 'a').split() == ['--chrome', '--model', 'claude-opus-5-5', '--effort', 'xhigh'],
      ns['mapped_flags']('--model=sonnet --effort high --chrome', 'a'))
ns.update(SETMODEL=None, SETEFFORT=None, EFFMAP=None)
check('--set-model 없으면 꼴 그대로', ns['mapped_flags']('--model opus --effort high', 'a') == '--model opus --effort high')
import shlex
ns.update(SETMODEL='opus[1m]', SETEFFORT=None, _q=shlex.quote)
check('--set-model 값에 [ ] 가 있으면 탭 셸 따옴표로 묶음(맥 zsh 가 파일 이름 찾기로 읽지 않게)',
      ns['mapped_flags']('', 'a') == "--model 'opus[1m]'", ns['mapped_flags']('', 'a'))
check('--set-model 값 따옴표는 그 탭 셸 꼴(윈도우 큰따옴표 · PowerShell 작은따옴표)을 받음',
      ns['mapped_flags']('', 'a', lambda v: '"' + v + '"') == '--model "opus[1m]"', ns['mapped_flags']('', 'a', lambda v: '"' + v + '"'))
ns.update(SETMODEL='claude-opus-5-5')
ns.update(SETMODEL=None, SETEFFORT='xhigh')
check('떠 있던 세션 명령줄의 [ ] 든 --model 값도 다시 묶음(다음 전환이 다시 열 때 zsh 에서 안 깨지게)',
      ns['mapped_flags']('--model opus[1m] --chrome', 'a').split() == ["--model", "'opus[1m]'", '--chrome', '--effort', 'xhigh'],
      ns['mapped_flags']('--model opus[1m] --chrome', 'a'))
ns.update(SETMODEL='claude-opus-5-5', SETEFFORT=None)
check('--set-model 보통 값은 따옴표 없이(전과 같은 명령)', ns['mapped_flags']('', 'a', lambda v: '"' + v + '"') == '--model claude-opus-5-5')
_val = next(n for n in TREE.body if isinstance(n, ast.For) and '_nm' in ast.get_source_segment(TEXT, n.target))
for argv, sm, se, want_stop in ((['--set-effort', '--all'], None, '--all', True), (['--set-model'], None, None, True),
                          (['--set-model', 'opus; rm -rf x'], 'opus; rm -rf x', None, True), (['--set-model', 'opus[1m]', '--set-effort', 'xhigh'], 'opus[1m]', 'xhigh', False)):
    ns = {'args': argv, 'SETMODEL': sm, 'SETEFFORT': se, 're': re, 'sys': sys}
    try:
        exec(compile(ast.Module(body=[_val], type_ignores=[]), SRC, 'exec'), ns)
        stopped = False
    except SystemExit:
        stopped = True
    check(f'--set-model · --set-effort 값 검사: {argv} → ' + ('끄기 전에 멈춤' if want_stop else '통과'), stopped is want_stop, stopped)

import subprocess, tempfile
lock_dir = tempfile.mkdtemp(prefix='acct-lock-')
# 진짜 프로세스로 재는 갈래는 이 컴퓨터 꼴로: 맥 · 리눅스는 ps, 윈도우는 키트 lib/winproc.py(PowerShell)
_win = os.name == 'nt'
if _win:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import winproc as _wp
ns = {'os': os, 'WIN': _win, 'winproc': _wp if _win else None, 'TS': 'T', 'LOCK': os.path.join(lock_dir, 'account-switch.lock'),
      'sh': lambda *a, **k: subprocess.run(list(a), capture_output=True, text=True).stdout}
exec(compile(pick({'other_run', 'take_lock'}), SRC, 'exec'), ns)
check('잠금: 잠금 파일이 없으면 다른 실행 없음', ns['other_run']() is None)
ns['take_lock']()
check('잠금: 자기가 잡은 잠금은 막지 않음', ns['other_run']() is None and open(ns['LOCK']).read().split()[0] == str(os.getpid()))
other = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)', 'account-switch.py'])
try:
    open(ns['LOCK'], 'w').write(f'{other.pid} T\n')
    check('잠금: 다른 계정 전환이 살아 있으면 그 pid 를 돌려줌(새 실행은 멈춤)', ns['other_run']() == other.pid, ns['other_run']())
finally:
    other.kill()
    other.wait()
check('잠금: 그 실행이 끝났으면(남은 잠금 파일) 막지 않음', ns['other_run']() is None)
# 같은 번호를 쓰는 다른 프로그램: 부모 셸은 명령줄에 이 도구 이름이 들 수 있어 새로 띄운 프로세스로 본다
stranger = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'])
SPID = stranger.pid
open(ns['LOCK'], 'w').write(f'{SPID} T\n')
check('잠금: 같은 번호를 다른 프로그램이 쓰면 막지 않음', ns['other_run']() is None)
ns.update(WIN=True, winproc=type('W', (), {'info': staticmethod(lambda pid: ('unknown', None))}))
check('잠금(윈도우): 프로세스를 못 읽으면(모름) 막지 않음', ns['other_run']() is None)
ns['winproc'] = type('W', (), {'info': staticmethod(lambda pid: ('ok', {'cmdline': 'python.exe -I account-switch.py 개인'}))})
check('잠금(윈도우): 명령줄이 계정 전환이면 막음', ns['other_run']() == SPID)
ns['winproc'] = type('W', (), {'info': staticmethod(lambda pid: ('ok', {'cmdline': 'notepad.exe'}))})
check('잠금(윈도우): 같은 번호를 다른 프로그램이 다시 쓰면 막지 않음', ns['other_run']() is None)
stranger.kill()
stranger.wait()
check('잠금: 쓰는 법 검사 뒤 · 떼어 낸 뒤 두 번 보고, 떼어 낸 뒤에 잡음',
      TEXT.index('_busy_run = other_run()') < TEXT.index('take_lock()\n') and TEXT.index('if other_run():') < TEXT.index('take_lock()\n')
      and TEXT.index("sys.exit('대상 계정을 적어라") < TEXT.index('_busy_run = other_run()'))


# 지휘자 12-16 원본 d84f008 따라잡기: 처방 줄 따옴표 · --all · --effort-map, dry 쉬는 세션 · 채팅 줄, 시작 때 일하던 채팅
import shlex as _shlex, shutil
_fh = {'re': re, 'shlex': _shlex, 'WIN_SPECIAL': re.compile('["“”„‟$`%!]')}
exec(compile(pick({'fix_hint', '_q'}), SRC, 'exec'), _fh)
_fh.update(WIN=False, ALL=False, EFFMAP=None, FORCE_BYPASS=False, SETMODEL='opus[1m]', SETEFFORT=None)
_h = _fh['fix_hint']()
check("처방 줄: 맥은 [ ] 든 모델 값을 작은따옴표로 묶음(zsh 가 opus[1m] 을 파일 이름 찾기로 읽어 멈추지 않게)",
      "--all --set-model 'opus[1m]'" in _h, _h)
if shutil.which('zsh'):
    _r = subprocess.run(['zsh', '-fc', "printf '%s\\n' " + _h.replace('"<이름>"', 'x')], capture_output=True, text=True)
    check('처방 줄: 실제 zsh 에 그대로 붙여도 값이 opus[1m] 한 낱말로 들어감', _r.returncode == 0 and _r.stdout.split('\n')[-2] == 'opus[1m]',
          (_r.returncode, _r.stdout, _r.stderr))
_fh.update(WIN=True)
_h = _fh['fix_hint']()
check('처방 줄: 윈도우는 큰따옴표(cmd · PowerShell · Git Bash 모두 한 인자)', '--set-model "opus[1m]"' in _h, _h)
_fh.update(WIN=False, SETMODEL='claude-opus-5-5', SETEFFORT='xhigh')
_h = _fh['fix_hint']()
check('처방 줄: 보통 값은 따옴표 없이 그대로', _h.endswith('--all --set-model claude-opus-5-5 --set-effort xhigh'), _h)
_fh.update(SETMODEL=None, SETEFFORT=None, ALL=True)
_h = _fh['fix_hint']()
check('처방 줄: --all 만 준 실행도 --all 을 넘김(안 넘기면 needs() 가 같은 계정 세션을 안 엶)', _h == '--fix --only "<이름>" --all', _h)
_fh.update(ALL=False, EFFMAP={'default': 'high'})
_h = _fh['fix_hint']()
check('처방 줄: --effort-map 으로 돈 실행은 --effort-map 도 넘김', _h == '--fix --only "<이름>" --effort-map', _h)
_fh.update(EFFMAP=None, FORCE_BYPASS=True)
_h = _fh['fix_hint']()
check('처방 줄: --skip-permissions 로 돈 실행은 그것도 넘김(없으면 needs() 가 승인 생략 아닌 쉬는 세션을 안 엶)',
      _h == '--fix --only "<이름>" --skip-permissions', _h)
_fh.update(FORCE_BYPASS=False)
check('처방 줄: 아무것도 안 정한 계정 전환은 --fix --only 만', _fh['fix_hint']() == '--fix --only "<이름>"', _fh['fix_hint']())

_show = next(n for n in TREE.body if isinstance(n, ast.Assign) and any(getattr(x, 'id', '') == '_idle_show' for x in n.targets))
for fix in (True, False):
    ns = {'_idle_dry': [P(21, 's2', 'h21', 'old', name='쉼'), P(22, 's3', 'h22', 'new', name='이미 맞음')], 't': 'new', 'FIX': fix,
          'needs': lambda p, t: p['cfg'] != t}
    exec(compile(ast.Module(body=[_show], type_ignores=[]), SRC, 'exec'), ns)
    check(f'dry 쉬는 세션 줄: 이미 대상에 맞게 떠 있는 쉬는 세션은 뺌(--fix {fix})', ns['_idle_show'] == ['쉼'], ns['_idle_show'])
check('dry 쉬는 세션 줄은 _idle_show 로 찍음(옛 「FIX and needs or not FIX」 없음)',
      'if _idle_show:' in TEXT and 'FIX and needs(p, t) or not FIX' not in TEXT)

_cs = {}
exec(compile(pick({'chat_state', 'working'}), SRC, 'exec'), _cs)
def _C(sid, cfg, name, busy=False):
    return dict(P(40, sid, None, cfg, name=name, busy=busy), kind='chat')
_skb = False
for only, inc, c, term, bg, want in (
        (['다른'], False, _C('c1', 'old', '밖'), set(), {}, '--only 밖이라 그대로'),
        (None, False, _C('c2', 'new', '맞음'), set(), {}, '계정 맞음'),
        (None, False, _C('c3', 'new', '맞음 겹침'), {'c3'}, {}, '계정 맞음 · 같은 대화 탭이 있어 채팅만 닫음'),
        (None, False, _C('c4', 'new', '맞음 겹침 일함', busy=True), {'c4'}, {}, '계정 맞음'),
        (None, False, _C('c5', 'old', '다름 겹침', busy=True), {'c5'}, {}, '계정 다름 · 같은 대화 탭과 묶어 터미널 탭 하나로 정리(채팅은 닫음)'),
        (None, False, _C('c6', 'old', '쉼'), set(), {}, '계정 다름 · 쉬어서 남김'),
        (None, False, _C('c7', 'old', '백그라운드'), set(), {'c7': ['npm run dev']}, '계정 다름 · 옮김'),
        (None, True, _C('c8', 'old', '쉼 다 엶'), set(), {}, '계정 다름 · 옮김'),
        (['쉼 콕'], False, _C('c9', 'old', '쉼 콕'), set(), {}, '계정 다름 · 옮김'),
        (None, False, dict(_C('c10', 'old', '지휘자'), pid=5), set(), {}, '지휘자 자신(지휘자 단계에서 다룸)'),
        (None, False, _C('', 'old', '대화 모름'), set(), {}, '대화 · 폴더를 몰라 그대로'),
        (None, False, dict(_C('c12', 'old', '폴더 모름'), cwd=''), set(), {}, '대화 · 폴더를 몰라 그대로'),
        (None, False, _C('my', 'old', '지휘자 대화 채팅'), set(), {}, '지휘자 대화를 연 채팅이라 닫음'),
        ('NOSELF', False, _C('my', 'old', '지휘자 대화 채팅'), set(), {}, '지휘자 대화라 그대로(--no-self)'),
        ('SKIPBUSY', False, _C('c13', 'old', '일함', busy=True), set(), {}, '계정 다름 · 일하는 중이라 건너뜀(--skip-busy)'),
        (None, False, _C('c13', 'old', '일함', busy=True), set(), {}, '계정 다름 · 옮김')):
    _flag, only = (only, None) if only in ('NOSELF', 'SKIPBUSY') else (None, only)
    _cs.update(ONLY=only, INCLUDE_IDLE=inc, BUSY=set(), BG=bg, CRONS={}, is_target_cfg=lambda cfg, t: cfg == t,
               only_hit=lambda n, _o=only: any(x in n for x in (_o or [])), MY_SID='my', NOSELF=_flag == 'NOSELF', SKIPBUSY=_flag == 'SKIPBUSY')
    _st = _cs['chat_state'](c, 'new', term, 5)
    check(f'dry 채팅 줄이 sweep 과 같게: {c["name"]}{" " + _flag if _flag else ""} → {want}', _st == want, _st)
check('dry 채팅 줄은 chat_state 를 같은 대화 터미널 탭 목록 · 지휘자 pid 와 함께 부름', 'chat_state(c, t, _term, me)' in TEXT and "_term = {p['sid'] for p in others}" in TEXT)

_busy_chat = next(n for n in TREE.body if isinstance(n, ast.Expr) and 'c.get(\'busy\')' in ast.get_source_segment(TEXT, n)
                  and ast.get_source_segment(TEXT, n).startswith('BUSY.update'))
ns = {'BUSY': set(), 'me': 5, 't': 'new', 'is_target_cfg': lambda cfg, t: cfg == t,
      '_chats0': [_C('c1', 'old', '일함', busy=True), _C('c2', 'old', '쉼'), dict(_C('c3', 'old', '나', busy=True), pid=5), _C('c4', 'new', '대상 계정 일함', busy=True)]}
exec(compile(ast.Module(body=[_busy_chat], type_ignores=[]), SRC, 'exec'), ns)
check('시작 때 일하던 채팅도 BUSY 에(옮긴 새 탭이 계정 복사 창에 걸려도 쉬는 세션으로 남기지 않게, 지휘자 자신은 뺌)', 'c1' in ns['BUSY'] and 'c3' not in ns['BUSY'], ns['BUSY'])
check('대상 계정에서 일하는 채팅은 BUSY 에 안 넣음(sweep 이 안 옮기는데 넣으면 같은 대화의 쉬는 터미널 탭을 다시 열어 두 곳이 같이 이음)',
      ns['BUSY'] == {'c1'}, ns['BUSY'])
check('시작 때 채팅 BUSY 는 BG · CRONS 를 채우기 전(같은 차례의 sweep 이 씀)',
      TEXT.index("BUSY.update(c['sid'] for c in _chats0") < TEXT.index('BG.update({s: open_bg(s) for s in _seen})'))

print(f'맞음 {ok_n} / 틀림 {len(bad)} / 전체 {ok_n + len(bad)}')
sys.exit(1 if bad else 0)
