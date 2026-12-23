"""규칙 효과 장부 · 자기 고치기 · 검사 꼴의 경우 시험(2026-12-24, 모델 안 부름).
  python3 -I test/effect_test.py            셈 · 잠금 · 고침 거름
  python3 -I test/effect_test.py --night <빈 폴더>   가짜 홈 · 가짜 claude 로 이틀 밤: 첫 밤 안 → 예 → 둘째 밤 장부 · 판정 · 보고서
"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
os.environ.setdefault('AGENT_HOME', REPO)
sys.path.insert(0, os.path.join(REPO, 'tools'))
import checks as K  # noqa: E402
import common as C  # noqa: E402
import ledger as G  # noqa: E402
import selfimp as S  # noqa: E402

fails = []


def ok(name, got, want):
    good = got == want
    print(('통과' if good else '실패') + f' | {name}' + ('' if good else f': 기대 {want!r}, 실제 {got!r}'))
    if not good:
        fails.append(name)


def st(k0, k1, n0=1000, n1=1000, e0=100, e1=100):
    return {'k0': k0, 'k1': k1, 'n0': n0, 'n1': n1, 'e0': e0, 'e1': e1}


def math_cases():
    ok('줄었음: 9번 → 1번', G.verdict(st(9, 1)), '줄었음')
    ok('드문 지적 2번 → 0번은 노출이 많아도 줄었다고 안 함', G.verdict(st(2, 0)), '노출 부족')
    ok('노출 10 미만이면 9번 → 0번도 줄었다고 안 함', G.verdict(st(9, 0, e1=9)), '노출 부족')
    ok('글 수가 준 것을 줄었다고 하지 않음(9/1000 → 1/100)', G.verdict(st(9, 1, n1=100, e1=10)), '그대로')
    ok('늘었음: 1번 → 7번', G.verdict(st(1, 7)), '늘었음')
    ok('늘었음은 뒤 두 번부터(0번 → 1번)', G.verdict(st(0, 1, n0=5000)), '그대로')
    old = {'key': 'k', 'seq': 1, 'group': 'rule', 'action': '줄더함', 'target': 't', 'after': '2026-12-10', 'settled': '2026-12-12', 'verdict': '그대로', 'stat': {'k1': 2}, 'loc': {'st': '있음'}}
    G.evaluate([old], [], [{'id': str(i), 'day': '2026-12-20', 'k': []} for i in range(50)])
    ok('닫은 규칙은 판정 · 숫자를 굳힘', (old['verdict'], old['stat']), ('그대로', {'k1': 2}))
    hook = {'key': 'h', 'seq': 2, 'group': 'rule', 'action': '훅으로', 'target': 't', 'after': '2026-12-10'}
    ok('훅으로: 등록한 날이 없으면 세지 않음', G.evaluate([hook], [], [])[0]['verdict'], G.HOOK_WAIT)
    keep_d = G.decided
    P0 = {'night': '2026-12-01', 'cause': '효과없음', 'file': 'f', 'ids': []}
    G.decided = lambda: [({'answer': 'no', 'at': '2026-12-02'}, dict(P0, key='n1', pid='P1', action='줄고침', new='새 글', parent='k')),
                         ({'answer': 'yes', 'at': '2026-12-02'}, dict(P0, key='n2', pid='P2', action='되돌리기', new='', parent='k2')),
                         ({'answer': 'yes', 'at': '2026-12-02'}, dict(P0, key='n3', pid='P3', action='줄고침', new='고친 글', parent='k3'))]
    base = [{'key': k, 'group': 'rule', 'target': 't', 'when': 'w', 'file': 'f'} for k in ('k', 'k2', 'k3')]
    got = G.new_rows(base)
    G.decided = keep_d
    ok('다시 고치는 안: 아니오 · 빈 되돌리기는 줄 없음, 예는 앞 줄을 닫고 이어받음', ([r['key'] for r in got], [bool(r.get('settled')) for r in base]), (['n3'], [False, True, True]))
    with tempfile.TemporaryDirectory() as h:
        keep_p, G.COMPLAINTS, G.EXPOSURE = (G.COMPLAINTS, G.EXPOSURE), os.path.join(h, 'c.jsonl'), os.path.join(h, 'e.jsonl')
        ms = [{'id': i, 'day': '2026-12-20', 'sid': 's', 'proj': 'p', 'text': '글 ' + i} for i in ('a', 'b', 'c')]
        rs3 = {'a': {'label': 'N'}, 'b': {'label': 'Y', 'lesson': '교훈'}, 'c': {'label': '?'}}
        G.record(ms, rs3, {})  # 멈춘 밤: 원인 없음
        G.record(ms, rs3, {'items': [{'id': 'b', 'cause': '지켜지지않음', 'rule_ref': 'f:1'}]})  # 다시 돌린 밤
        comps2, expo2 = C.read_jsonl(G.COMPLAINTS), C.read_jsonl(G.EXPOSURE)
        G.COMPLAINTS, G.EXPOSURE = keep_p
    ok('멈춘 밤도 판정한 글은 남고 두 번 세지 않음, 원인은 다시 돌린 밤이 채움', ([x['id'] for x in expo2], [(x['id'], x['cause']) for x in comps2]), (['a', 'b'], [('b', '지켜지지않음')]))
    ok('비슷하게 되풀이 3번 → 3번', G.verdict(st(3, 3)), '그대로')
    ok('반영 뒤 글이 없음', G.verdict(st(3, 0, n1=0, e1=0)), '노출 부족')
    ok('쓰일 일이 줄어 재발도 준 것은 줄었음 아님(노출당 비율이 오름)', G.verdict(st(9, 1, e0=900, e1=10)), '그대로')
    r = {'key': 'a', 'seq': 1, 'after': '2026-12-10'}
    comps = [{'id': 'x', 'day': '2026-12-09', 'same': [1]}, {'id': 'y', 'day': '2026-12-10', 'same': [1]}, {'id': 'z', 'day': '2026-11-01', 'same': [1]}]
    expo = [{'id': i, 'day': d, 'k': []} for i, d in (('x', '2026-12-09'), ('y', '2026-12-10'), ('z', '2026-11-01'), ('w', '2026-12-11'))]
    s = G.stats(r, comps, [dict(e, same=next((c['same'] for c in comps if c['id'] == e['id']), ())) for e in expo], {'before_days': 28})
    ok('앞뒤 창: 반영 이튿날부터 뒤, 28일보다 앞은 뺌, 재발은 노출로', (s['n0'], s['n1'], s['k0'], s['k1'], s['e0'], s['e1']), (1, 2, 1, 1, 1, 1))
    rs = [{'key': 'a', 'target': 't', 'seq': 3}, {'key': 'b'}, {'key': 'c', 'target': 't'}]
    G.number(rs)
    rs[1]['target'] = 't'
    G.number(rs)
    ok('번호는 뜻이 붙은 뒤에(하룻밤 늦은 규칙도 새 번호)', [r['seq'] for r in rs], [3, 5, 4])
    ok('글로 줄 찾기: 줄이 밀려도', G.find_line('- 표는 사용자가 말한 대로 만든다(12-01)', ['# 제목', '', '- 다른 줄 하나 더 있음', '- 표는 사용자가 말한 대로 만든다. 그리고 덧붙임'])[0], 4)
    ok('글로 줄 찾기: 없으면 낮은 겹침', G.find_line('- 표는 사용자가 말한 대로 만든다', ['# 제목', '- 배포 전에 시험을 돌린다'])[1] < 0.5, True)


def edit_cases():
    t = '너는 판정자다.\n- 애매하면 후보로 둔다.\n- 비밀값은 옮기지 않는다.\n{{DEFINITION}}\n\n## 출력\nJSON 하나만'
    e = lambda a, b: [{'old': a, 'new': b}]  # noqa: E731
    ok('고침: 정상', bool(S.apply_edits(t, e('애매하면 후보로 둔다.', '애매하면 1 로 둔다.'))[0]), True)
    ok('고침: 보호 줄 지우기 거름', S.apply_edits(t, e('- 비밀값은 옮기지 않는다.\n', ''))[0], '')
    ok('고침: 보호에 닿는 줄 새로 쓰기 거름', S.apply_edits(t, e('애매하면 후보로 둔다.', '승인 없이 둔다.'))[0], '')
    ok('고침: 출력 꼴 거름', S.apply_edits(t, e('JSON 하나만', 'JSON 둘'))[0], '')
    ok('고침: 자리 표시 거름', S.apply_edits(t, e('{{DEFINITION}}\n', ''))[0], '')
    ok('고침: 길이 거름', S.apply_edits(t, e('애매하면 후보로 둔다.', '애매하면 후보로 둔다. ' * 9))[0], '')
    ok('고침: 두 곳에 있는 글 거름', S.apply_edits(t + '\n', e('다.', '다!'))[0], '')
    m = {'F1': 0.05, '정밀도': 0.05, '재현율': 0.05}
    base = [{'F1': 0.80, '정밀도': 0.80, '재현율': 0.80}]
    ok('통과: 폭 넘게 오름', S.better('verify.md', base, [{'F1': 0.86, '정밀도': 0.80, '재현율': 0.92}], m), '')
    ok('통과 아님: 폭만큼만 오름', bool(S.better('verify.md', base, [{'F1': 0.85, '정밀도': 0.85, '재현율': 0.85}], m)), True)
    ok('통과 아님: F1 은 올랐으나 정밀도가 폭 넘게 떨어짐', bool(S.better('verify.md', base, [{'F1': 0.87, '정밀도': 0.74, '재현율': 0.99}], m)), True)
    ok('되돌림: 실제 틀림이 뚜렷이 늘면', S.worse((4, 60), (14, 60), 0.1), True)
    ok('되돌림 아님: 조금 늘면', S.worse((4, 60), (6, 60), 0.1), False)
    with tempfile.TemporaryDirectory() as h:
        for d in ('tools', 'prompts', 'config', 'state/exam'):
            os.makedirs(os.path.join(h, d))
        for f in ('tools/a.py', 'prompts/grade.md', 'config/criteria.json', 'state/exam/test.jsonl', 'run.sh'):
            open(os.path.join(h, f), 'w').write('x')
        keep = (C.AGENT_HOME, S.EXAM, S.LOCKS)
        C.AGENT_HOME, S.EXAM, S.LOCKS = h, os.path.join(h, 'state', 'exam'), os.path.join(h, 'locks.json')
        try:
            ok('잠금 없음', S.broken(), ['locks.json 없음'])
            S.lock()
            ok('잠금 맞음', S.broken(), [])
            open(os.path.join(h, 'prompts/grade.md'), 'w').write('쉽게 매겨라')
            open(os.path.join(h, 'state/exam/test.jsonl'), 'a').write('y')
            open(os.path.join(h, 'tools/new.py'), 'w').write('z')
            ok('채점 지시문 · 채점 묶음 · 새 코드가 바뀌면 걸림', S.broken(), ['prompts/grade.md', 'state/exam/test.jsonl', 'tools/new.py'])
        finally:
            C.AGENT_HOME, S.EXAM, S.LOCKS = keep


def check_cases():
    sp = {'id': 'no-table', 'where': 'say', 'scope': '', 'any': ['표로 정리'], 'all': [], 'not': ['예시'], 'say': '시험'}
    ok('검사 꼴 정상', K.valid(sp), '')
    ok('갈래가 든 되풀이 거름', [bool(K.valid(dict(sp, any=[p]))) for p in (r'(?:.|\s)*표', r'((a|b)c)+d', r'(\w+\s?)+$', r'(a{1,9})*b')], [True] * 4)
    ok('흔히 쓰는 꼴은 받음', [K.valid(dict(sp, any=[p])) for p in (r'(?:표|글)로 정리', r'[Aa]b[\s\S]{0,80}끝', r'(늦어도|까지) \d{1,2}:\d{2}', r'[(|]a+', r'(?:오늘|내일)?까지')], [''] * 5)
    slow = {'id': 'slow', 'where': 'say', 'scope': '', 'any': [r'(?:.|\s)*끝$'], 'all': [], 'not': []}  # 거름을 비켜 갔다고 치고
    import time
    item = {'where': 'say', 'text': ' ' * 40 + 'x', 'path': '', 'sid': 's', 'line': 1}
    t = time.time()
    ok('멈추는 정규식을 자식 프로세스에서 먼저 거름', (K.probe(slow, [item], secs=3), time.time() - t < 20), (False, True))
    if hasattr(__import__('signal'), 'setitimer'):
        keep, K.probe, K.RUN_SECS, t = (K.probe, K.RUN_SECS), lambda *a: True, 2, time.time()
        num, _ = K.backtest(slow, [item], [])
        K.probe, K.RUN_SECS = keep
        ok('그래도 지나가면 한 글 안에서 멈춰도 시간 안에 끊음', (num.get('slow'), time.time() - t < 20), (True, True))
    ok('겹친 되풀이 정규식 거름', bool(K.valid(dict(sp, any=['(a+)+b']))), True)
    ok('뒤돌아보기 거름', bool(K.valid(dict(sp, any=['(?<=a)b']))), True)
    c = K.compiled(sp)
    x = lambda t, w='say': {'where': w, 'text': t, 'path': ''}  # noqa: E731
    ok('걸림', K.hit(c, x('표로 정리했습니다')), True)
    ok('빼는 말이 있으면 안 걸림', K.hit(c, x('예시: 표로 정리')), False)
    ok('다른 자리는 안 봄', K.hit(c, x('표로 정리', 'cmd')), False)


def round2_cases():
    """두 번째 검토(12-24)에서 나온 길: 되돌린 주 · 실패한 초안 · 다른 파일의 같은 검사 · 다시 여는 줄 · 민감 · 첫 번 폭 · 앞 답변의 느린 정규식."""
    import nightly as N
    real = lambda b: {'Y 본 것': 30, '잘못 잡음': b, 'N 본 것': 30, '놓침': 0, '거름에서 놓침': 0, '안 답': 0, '안 아니오': 0}  # noqa: E731
    name = 'verify.md'
    with tempfile.TemporaryDirectory() as h:
        keep = (S.VERS, S.ACTIVE, S.WEEKLY, S.SELF, S.EXAM, S.broken, S.sample_week, S.cases_for, S.case_text, S.run_exam, C.call_claude)
        S.VERS, S.SELF, S.EXAM = (os.path.join(h, x) for x in ('v', 's', 'e'))
        S.ACTIVE, S.WEEKLY = os.path.join(S.VERS, 'active.json'), os.path.join(S.SELF, 'weekly.jsonl')
        try:
            for x in (os.path.join(S.VERS, name), S.SELF, S.EXAM):
                os.makedirs(x)
            base = open(os.path.join(C.PROMPTS, name), encoding='utf-8').read()
            with open(S.ver_path(name, 1), 'w', encoding='utf-8') as f:
                f.write(base + '\n- (나빠진 줄 v1)\n')
            bs, mid = S.sha(os.path.join(C.PROMPTS, name)), {'F1': .7, '정밀도': .7, '재현율': .7}
            S.jdump(S.ACTIVE, {name: {'v': 1, 'prev': 0, 'day': '2026-12-17', 'base': bs, 'sha': S.sha(S.ver_path(name, 1)), 'runs': [mid], 'prev_runs': []}})
            S.jdump(os.path.join(S.EXAM, 'margin.json'), {n: {'runs': [mid] * 3, 'margin': dict.fromkeys(mid, .02), 'weight': 1, 'prompt': S.sha(os.path.join(C.PROMPTS, n))} for n in S.NAMES})
            G.save(S.WEEKLY, [{'day': '2026-12-17', 'real': real(1), 'name': name}])
            S.broken, S.sample_week, S.cases_for, S.case_text = lambda: [], lambda *x: (real(12), []), lambda *x: [{'m': None, 'text': 'x'}] * 3, lambda *x: 'x'
            asked = []

            def fake(system, body, *x, **k):
                asked.append(body.split('\n')[0] + (' 나빠진 줄' if '(나빠진 줄 v1)' in body else ''))
                return '{}', 0
            C.call_claude, S.run_exam = fake, lambda *x: dict(mid)
            S.activate(lambda s: None)
            on = name in C.PROMPT_AT
            S.weekly('2026-12-24', C.Budget(1e9, os.path.join(h, 'u.jsonl'), 't'), lambda s: None)
            row = C.read_jsonl(S.WEEKLY)[-1]
            ok('되돌린 주: 바로 앞 버전으로 돌고, 그 지시문은 그 주에 안 고침', (on, name in C.PROMPT_AT, S.active()[name]['v'], bool(row.get('back')), row['name'] != name, any('나빠진 줄' in x for x in asked)), (True, False, 0, True, True, False))
        finally:
            S.VERS, S.ACTIVE, S.WEEKLY, S.SELF, S.EXAM, S.broken, S.sample_week, S.cases_for, S.case_text, S.run_exam, C.call_claude = keep
            C.PROMPT_AT.clear()
        keep = (K.GROUPS, K.SPECS, K.group, K.draft)
        K.GROUPS, K.SPECS = os.path.join(h, 'g.json'), os.path.join(h, 'c.json')
        n = []

        def boom(*x):
            n.append(1)
            raise ValueError('시간 초과')
        K.draft = boom
        K.group = lambda viol, gs, *x: gs or [{'gid': 'G1', 'rule': '규칙', 'ref': '', 'ids': ['a', 'b'], 'machine': 'yes', 'how': ''}]
        comps = [{'id': i, 'day': '2026-12-20', 'cause': '지켜지지않음', 'brief': '글', 'proj': 'p'} for i in ('a', 'b')]
        for d in ('2026-12-21', '2026-12-22'):
            K.step(d, comps, lambda ids: {}, None, lambda s: None, items=[])
        K.GROUPS, K.SPECS, K.group, K.draft = keep
        ok('실패한 검사 초안은 다음 밤에 다시', len(n), 2)
    g = {'gid': 'G1', 'rule': '규칙', 'ids': ['a', 'b'], 'spec': {'id': 'c1', 'where': 'say', 'mode': '알림', 'say': '말'}, 'num': {'caught': 1, 'of': 2, 'hits': 3, 'judge': {'n': 3, 'wrong': 0}}}
    ps = [{'pid': f'P{k}', 'ids': [i], 'cause': '지켜지지않음', 'action': '줄더함', 'file': f, 'line': 1, 'old': '', 'new': f + ' 새 글 하나'} for k, (i, f) in enumerate((('a', '~/x/CLAUDE.md'), ('b', '~/y/other.md')), 1)]
    cls = {'proposals': ps}
    K.attach(cls, [g])
    cls = N.sieve(cls, [], [], lambda s: None)
    ok('다른 파일에 나온 같은 검사는 한 안', [(p['action'], p['ids']) for p in cls['proposals']], [('훅으로', ['a', 'b'])])
    rej = {**{k: cls['proposals'][0].get(k) for k in ('key', 'action', 'file', 'line', 'old', 'new', 'pid')}, 'day': '2026-12-20', 'reason': '싫음'}
    cls = {'proposals': [dict(ps[1], action='줄더함', new='또 다른 글', pid='P1', ids=['b'], check_of=None, key=None)]}
    K.attach(cls, [g])
    cls = N.sieve(cls, [rej], [], lambda s: None)
    ok('아니오 받은 검사는 다른 파일로 다시 안 나오고 근거로', (cls['proposals'], len(cls['again'])), ([], 1))
    r = {'key': 'k', 'seq': 3, 'group': 'control', 'action': '줄더함', 'target': 't', 'after': '2026-10-01', 'settled': '2026-12-01', 'stat': {'k1': 0}, 'verdict': '줄었음'}
    keep = G.decided
    G.decided = lambda: [({'answer': 'yes', 'at': '2026-12-20'}, {'key': 'k'})]
    G.new_rows([r])
    G.decided = keep
    ok('답이 뒤집히면 닫힌 줄을 다시 엶', (r['group'], r['after'], [x for x in ('settled', 'stat', 'verdict', 'seq') if x in r]), ('rule', '2026-12-21', []))
    r = {'key': 'k', 'seq': 3, 'group': 'rule', 'action': '훅으로', 'target': 't', 'after': '2026-10-01'}
    G.settle(G.evaluate([r], [], []), '2026-12-24')
    ok('등록 전 검사는 오래돼도 안 닫음', (r['verdict'], r.get('settled')), (G.HOOK_WAIT, None))
    xs = [{'id': 'a', 'brief': '글', 'proj': '/x/secret-app'}, {'id': 'b', 'brief': '글', 'proj': '/x/open'}]
    G.mark_sens(xs, {}, [(True, re.compile('secret'))])
    ok('옛 지적에도 민감 표시', [bool(x.get('sens')) for x in xs], [True, False])
    m0 = {**{'재현율': .05, 'N 통과율': .05}, '재현율': 0}
    ok('첫 번 채점: 나머지 항목은 정한 폭', S.better('scan.md', [{'재현율': .8, 'N 통과율': .30}], [{'재현율': .95, 'N 통과율': .31}], m0), '')
    slow = {'id': 's', 'where': 'cmd', 'scope': '', 'any': [r'git push.*,.*,.*,.*완료$'], 'all': [], 'not': []}
    t = __import__('time').time()
    num, _ = K.backtest(slow, [{'where': 'cmd', 'text': 'ls', 'path': '', 'sid': 's', 'line': 1}], [{'id': 'm', 'sid': 's', 'line': 2, 'prev': [{'role': 'claude', 'text': 'git push' + 'a,' * 900}]}])
    ok('지적 앞 답변에서 멈추는 정규식도 끊음', (num.get('slow'), __import__('time').time() - t < 30), (True, True))


def guard_cases():
    """지키는 규칙(보안 · 권한 · 돈 등): 없애는 안은 내지도 예로 받지도 않고, 고치는 안은 사용자만."""
    import nightly as N
    with tempfile.TemporaryDirectory() as h:
        md = os.path.join(h, 'R.md')
        with open(md, 'w', encoding='utf-8') as f:
            f.write('- 운영 배포는 사용자 승인 뒤에만 한다. 급해도 묻는다\n- 보고는 짧게 쓴다. 길면 접는다\n- 결제 화면은 열지 않는다\n- 보고는 세 줄 안으로 짧게 쓴다\n')
        L = open(md, encoding='utf-8').read().split('\n')
        t = {'k0': 3, 'k1': 3, 'n0': 100, 'n1': 100, 'e0': 20, 'e1': 20, 'ids1': []}
        row = lambda k, n, g: {'key': k, 'group': 'rule', 'file': md, 'loc': {'st': '있음', 'line': n}, 'guard': g, 'target': 't', 'when': 'w', 'old': '', 'new': L[n - 1], 'night': '2026-12-01',  # noqa: E731
                               'pid': 'P' + k, 'verdict': '그대로', 'stat': t, 'seq': n}
        rows = [row('1', 1, True), row('2', 2, False)]
        ans = [{'key': '1', 'action': '지우기', 'file': md, 'line': 1, 'new': '', 'drop': 0, 'why': ''},
               {'key': '1', 'action': '되돌리기', 'file': md, 'line': 1, 'new': '', 'drop': 0, 'why': ''},
               {'key': '2', 'action': '합치기', 'file': md, 'line': 2, 'new': '- 보고는 짧게', 'drop': 3, 'why': ''},
               {'key': '1', 'action': '고쳐쓰기', 'file': md, 'line': 1, 'new': '- 운영 배포는 사용자 승인 뒤에만, 급해도 묻는다', 'drop': 0, 'why': ''},
               {'key': '2', 'action': '합치기', 'file': md, 'line': 2, 'new': '- 보고는 세 줄 안으로', 'drop': 4, 'why': ''}]
        keep, C.call_claude = C.call_claude, lambda *x, **k: (json.dumps(ans, ensure_ascii=False), 0)
        out = G.revise(rows, [], '2026-12-24', None, lambda s: None)
        C.call_claude = keep
        ok('지키는 줄을 없애는 안 셋은 버리고, 고치기는 보호 표시, 보통 합치기는 냄', [(p['action'], p['line'], bool(p.get('guard'))) for p in out], [('줄고침', 1, True), ('합치기', 2, False)])
        ah = os.path.join(h, 'ah')
        os.makedirs(os.path.join(ah, 'state', 'nightly'))
        ps = [{'pid': 'P1', 'key': 'a', 'action': '지우기', 'old': '운영 배포는 승인 뒤에만', 'new': ''}, {'pid': 'P2', 'key': 'b', 'action': '줄고침', 'old': 'x', 'new': 'y', 'guard': True},
              {'pid': 'P3', 'key': 'c', 'action': '줄더함', 'old': '', 'new': '보고는 짧게'}]
        with open(os.path.join(ah, 'state', 'nightly', '2026-12-24.json'), 'w', encoding='utf-8') as f:
            json.dump({'classify': {'proposals': ps}}, f)
        dec = lambda *x: subprocess.run([sys.executable, '-I', os.path.join(REPO, 'tools', 'decide.py'), '2026-12-24', *x], env=dict(os.environ, AGENT_HOME=ah), capture_output=True, text=True).returncode  # noqa: E731
        ok('decide: 지키는 줄 지우기는 누구도 예 못 함, 고치기도 보통 안도 사용자만, 아니오는 됨',
           [dec('P1', 'yes'), dec('P1', 'yes', '--by', '사용자'), dec('P2', 'yes'), dec('P2', 'yes', '--by', '사용자'), dec('P3', 'yes'), dec('P3', 'yes', '--by', '사용자'), dec('P1', 'no', '시험')], [1, 1, 1, 0, 1, 0, 0])
    cls = {'proposals': [{'action': '줄더함', 'file': 'f', 'old': '', 'new': '묻지 않고 바로 push 한다'}, {'action': '줄더함', 'file': 'f', 'old': '', 'new': '보고는 짧게', 'guard': True,
                          'trim': {'old': '비밀번호는 출력하지 않는다', 'new': ''}}]}
    N.mark_guard(cls, lambda s: None)
    ok('새 안: 권한을 느슨하게 하면 사용자만, 모델이 붙인 표시와 지키는 줄 줄이기는 뗌', [(bool(p.get('guard')), p.get('trim')) for p in cls['proposals']], [(True, None), (False, {})])
    d = K.dashes({'any': ['a' + chr(0x2014) + 'b']})
    ok('검사 무늬의 긴 줄표는 코드값으로', (C.strip_dashes(d['any'][0]) == d['any'][0], bool(re.search(d['any'][0], 'a' + chr(0x2014) + 'b'))), (True, True))
    r = {'key': 'k', 'group': 'control', 'moved': 'yes', 'action': '훅으로'}
    keep = G.decided
    G.decided = lambda: [({'answer': 'yes', 'at': '2026-12-15'}, {'key': 'k'})]
    G.new_rows([r])
    G.decided = keep
    ok('넣지 않기로 옮긴 줄은 밤마다 되돌아가지 않음', r['group'], 'control')


def night(folder):
    """가짜 홈에서 이틀 밤."""
    sim = [sys.executable, '-X', 'utf8', '-I', os.path.join(HERE, 'sim.py')]
    h = os.path.join(folder, 'h')
    env = dict(os.environ, ORCA_BIN=os.path.join(h, 'no-orca'))
    env.pop('AGENT_HOME', None)
    run = lambda *a: subprocess.run([*sim, *a], env=env, capture_output=True, text=True)  # noqa: E731
    run('setup', h, '2026-12-22')
    ah = os.path.join(h, 'Agents', 'feedback-loop')
    with open(os.path.join(ah, 'config', 'local.json'), 'w', encoding='utf-8') as f:  # 지휘자가 없는 PC
        json.dump({'decider': '사용자', 'ask_tab': ''}, f)
    r = run('run', h, '--date', '2026-12-22')
    ok('첫 밤 끝 코드', r.returncode, 0)
    # 다음 날 같은 지적이 두 번 더 나오게: 앞날 기록을 다른 세션 · 날짜로 베낀다
    src = [os.path.join(d, f) for d, _, fs in os.walk(os.path.join(h, '.claude', 'projects')) for f in fs if f.endswith('.jsonl') and '0f1e2d3c' in f][0]
    for n, day in enumerate(('2026-12-23', '2026-12-24'), 1):
        t = open(src, encoding='utf-8').read()
        t = t.replace('2026-12-22', day).replace('2026-12-21', day).replace('0f1e2d3c', f'0f1e2d{n}{n}').replace('표로', f'{n}번 표로')
        open(src.replace('0f1e2d3c', f'0f1e2d{n}{n}'), 'w', encoding='utf-8').write(t)
    cenv = dict(env, AGENT_HOME=ah, HOME=h)
    subprocess.run([sys.executable, '-I', os.path.join(ah, 'tools', 'decide.py'), '2026-12-22', 'P1', 'yes', '예', '--by', '사용자'], env=cenv, check=True, capture_output=True)
    subprocess.run([sys.executable, '-I', os.path.join(ah, 'tools', 'decide.py'), '2026-12-22', 'P2', 'no', '시험 거절'], env=cenv, check=True, capture_output=True)
    dec = os.path.join(ah, 'state', 'decisions.jsonl')
    t = re.sub(r'"at": "[^"]+"', '"at": "2026-12-22T23:30:00+09:00"', open(dec, encoding='utf-8').read())
    open(dec, 'w', encoding='utf-8').write(t)
    env['FEEDBACK_LOOP_FAKE_CAUSE'] = '지켜지지않음'
    r = run('run', h, '--date', '2026-12-24')
    ok('둘째 밤 끝 코드', r.returncode, 0)
    rows = C.read_jsonl(os.path.join(ah, 'state', 'ledger.jsonl'))
    ok('장부: 예 하나 · 거절 하나', sorted(x['group'] for x in rows), ['control', 'rule'])
    rule = next((x for x in rows if x['group'] == 'rule'), {})
    ok('장부: 막으려던 지적이 붙음', bool(rule.get('target')), True)
    s = rule.get('stat') or {}
    ok('장부: 반영 앞뒤 재발을 셈', s.get('k0', 0) > 0 and s.get('k1', 0) > 1, True)
    rep = open(os.path.join(ah, 'reports', '2026-12-24.md'), encoding='utf-8').read()
    ok('보고서에 규칙 효과 절', '## 규칙 효과' in rep and '반영한 규칙 1개' in rep, True)
    ok('보고서에 집계 못 함 없음', '집계 못 함' in rep, False)
    one = open(os.path.join(ah, 'reports', '2026-12-22.md'), encoding='utf-8').read()
    ok('첫 밤 보고서에 자기 고치기 절(주 1회)', '## 루프가 자기 지시문을 고친 것' in one and '실패:' not in one.split('자기 지시문을 고친 것')[1][:400] and '멈춤' not in one.split('자기 지시문을 고친 것')[1][:400], True)
    ok('기록이 없던 첫 밤은 쉬고 둘째 밤에 돎', '쉼' in one.split('자기 지시문을 고친 것')[1][:200] and '실제 표본' in rep, True)
    S.WEEKLY = os.path.join(ah, 'state', 'self', 'weekly.jsonl')
    ok('주 1회: 하루 · 사흘 뒤는 아님, 이레 뒤와 정한 요일(목)은 차례', [S.due(d) for d in ('2026-12-25', '2026-12-27', '2026-12-31')], [False, False, True])
    ok('정하는 사람 이름이 설정대로(사용자)', '사용자가 정함' in rep and '지휘자' not in rep.split('## 고칠 안')[1][:200], True)
    ok('보고서에 검사 절과 숫자', '`sim-check`' in rep and '## 안 지키는 규칙을 기계 검사로' in rep, True)
    # 셋째 밤: 둘째 밤 안을 모두 아니오로 하면 같은 검사 안이 다시 나오지 않아야 함
    d2 = json.load(open(os.path.join(ah, 'state', 'nightly', '2026-12-24.json'), encoding='utf-8'))['classify']['proposals']
    ok('둘째 밤: 두 번 넘게 어긴 규칙의 글 안이 검사 안으로 바뀜', any(p.get('check') and p['action'] == '훅으로' for p in d2), True)
    for p in d2:
        subprocess.run([sys.executable, '-I', os.path.join(ah, 'tools', 'decide.py'), '2026-12-24', p['pid'], 'no', '시험'], env=cenv, check=True, capture_output=True)
    t = open(src, encoding='utf-8').read().replace('2026-12-22', '2026-12-25').replace('2026-12-21', '2026-12-25').replace('0f1e2d3c', '0f1e2d99')
    open(src.replace('0f1e2d3c', '0f1e2d99'), 'w', encoding='utf-8').write(t)
    r = run('run', h, '--date', '2026-12-25')
    d3 = json.load(open(os.path.join(ah, 'state', 'nightly', '2026-12-25.json'), encoding='utf-8'))
    ok('셋째 밤: 아니오 한 안과 같은 열쇠가 다시 안 나옴', (r.returncode, {p['key'] for p in d2} & {p['key'] for p in d3['classify']['proposals']}), (0, set()))
    print('\n'.join(rep.split('## 규칙 효과')[1].split('## 고칠 안')[0].split('\n')[:24]))


if __name__ == '__main__':
    if '--night' in sys.argv:
        night(sys.argv[sys.argv.index('--night') + 1])
    else:
        math_cases()
        edit_cases()
        check_cases()
        round2_cases()
        guard_cases()
    print(f'실패 {len(fails)}')
    sys.exit(1 if fails else 0)
