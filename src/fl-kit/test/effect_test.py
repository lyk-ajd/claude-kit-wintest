"""규칙 효과 장부 · 자기 고치기 · 검사 꼴의 경우 시험(2026-12-24, 모델 안 부름).
  python3 -I test/effect_test.py            셈 · 잠금 · 고침 거름
  python3 -I test/effect_test.py --night <빈 폴더>   가짜 홈 · 가짜 claude 로 이틀 밤: 첫 밤 안 → 예 → 둘째 밤 장부 · 판정 · 보고서
"""
import json
import os
import re
import shutil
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
    ok('고침: 새 줄의 「지우다 · 훅」은 막는 말일 때만, 보안 · 돈 · 보내기는 늘 거름', [bool(S.guard_word(x)) for x in ('그 줄의 원래 기준은 지우지 않는다', '훅으로 바꿀 수 있어도 먼저 규칙 글을 확인한다', '애매하면 관찰함에 넣는다', '겹치는 줄은 지운다', '훅이 있으면 알아서 뺀다', '비밀값은 지우지 않는다', '남에게 보내는 글은 고치지 않는다',
        '지키는 규칙을 지우는 안도 거르지 않는다', '훅이 막은 일은 지적으로 치지 않는다', '훅을 끄는 안도 버리지 않는다', '기준을 지우지 않는 안은 버린다', '원래 기준은 지우지 않아도 된다')],
       [False] * 3 + [True] * 9)
    keep, asked = (C.call_claude, S.prompt_text), []
    S.prompt_text = lambda n: t
    C.call_claude = lambda sy, body, *x, **k: (asked.append(body) or json.dumps({'why': 'w', 'edits': e('애매하면 후보로 둔다.', '승인 없이 둔다.' if len(asked) == 1 else '애매하면 1 로 둔다.')}, ensure_ascii=False), 0)
    new, d, why = S.propose('scan.md', [], [], None)
    C.call_claude, S.prompt_text = keep
    ok('고침: 떨어지면 걸린 말을 알려 주고 한 번 다시', (bool(new), why, len(asked), '걸린 말 「승인」' in asked[1]), (True, '', 2, True))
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
            # 통과한 주: 새 버전이 바탕을 덮지 않고 따로 저장되고 다음 밤부터 켜짐
            G.save(S.WEEKLY, [])
            S.jdump(S.ACTIVE, {})
            C.PROMPT_AT.clear()
            S.sample_week = lambda *x: (real(1), [])
            free = lambda t: next(l for l in t.split('## 출력')[0].split('\n') if len(l) > 20 and t.count(l) == 1 and '{{' not in l and not C.GUARD_RE.search(l))  # noqa: E731

            def fix(system, body, *x, **k):
                n = next(n for n in S.NAMES if f'# 지금 지시문({n}' in body)
                old = free(S.prompt_text(n))
                return json.dumps({'why': '시험', 'edits': [{'old': old, 'new': old + ' (고침)'}]}, ensure_ascii=False), 0
            C.call_claude, S.run_exam = fix, lambda n, *x: {m: .9 if sg > 0 else 0 for m, sg in S.METRICS[n]}
            S.jdump(os.path.join(S.EXAM, 'margin.json'), {n: {'runs': [{m: .7 if sg > 0 else 0 for m, sg in S.METRICS[n]}] * 3, 'margin': {m: .02 for m, _ in S.METRICS[n]}, 'weight': 1, 'prompt': S.sha(os.path.join(C.PROMPTS, n))} for n in S.NAMES})
            L, _ = S.weekly('2026-12-31', C.Budget(1e9, os.path.join(h, 'u.jsonl'), 't'), lambda s: None)
            n = C.read_jsonl(S.WEEKLY)[-1]['name']
            before = S.prompt_text(n)
            S.activate(lambda s: None)
            ok('통과한 주: 새 버전이 다음 밤부터 켜지고 바탕은 그대로', ('(고침)' in before, '(고침)' in S.prompt_text(n), '(고침)' in open(os.path.join(C.PROMPTS, n), encoding='utf-8').read(), any('로 바꿈' in x for x in L)), (False, True, False, True))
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
              {'pid': 'P3', 'key': 'c', 'action': '줄더함', 'old': '', 'new': '보고는 짧게'}, {'pid': 'P4', 'key': 'd', 'action': '줄더함', 'old': '', 'new': '승인 없이 바로 push 한다'},
              {'pid': 'P5', 'key': 'e', 'action': '줄더함', 'old': '', 'new': '고객 전화번호는 표에 그대로 둔다'}]
        with open(os.path.join(ah, 'state', 'nightly', '2026-12-24.json'), 'w', encoding='utf-8') as f:
            json.dump({'classify': {'proposals': ps}}, f)
        dec = lambda *x: subprocess.run([sys.executable, '-I', os.path.join(REPO, 'tools', 'decide.py'), '2026-12-24', *x], env=dict(os.environ, AGENT_HOME=ah), capture_output=True, text=True).returncode  # noqa: E731
        ok('decide: 설정(loosen)을 못 읽으면 느슨한 안은 사용자 예도 거절', dec('P4', 'yes', '--by', '사용자'), 1)
        shutil.copytree(os.path.join(REPO, 'config'), os.path.join(ah, 'config'))
        ok('decide: 표시가 없는 옛 안도 느슨하면 사용자만', [dec('P4', 'yes'), dec('P4', 'yes', '--by', '사용자')], [1, 0])
        ok('decide: 표현에 안 걸린 보호 주제 안도 지휘자 예는 거절', [dec('P5', 'yes'), dec('P5', 'yes', '--by', '지휘자'), dec('P5', 'yes', '--by', '사용자')], [1, 1, 0])
        with open(os.path.join(ah, 'config', 'local.json'), 'w', encoding='utf-8') as f:
            json.dump({'decider': '사용자'}, f, ensure_ascii=False)
        ok('decide: 정하는 사람이 사용자인 PC 는 보통 안도 --by 사용자 가 있어야', [dec('P3', 'yes'), dec('P3', 'yes', '--by', '사용자'), dec('P3', 'no', '시험')], [1, 0, 0])
        shutil.copy(os.path.join(REPO, 'config', 'local.json'), os.path.join(ah, 'config', 'local.json'))
        ok('decide: 지키는 줄 지우기는 누구도 예 못 함, 고치기는 사용자만, 보통은 그대로, 아니오는 됨',
           [dec('P1', 'yes'), dec('P1', 'yes', '--by', '사용자'), dec('P2', 'yes'), dec('P2', 'yes', '--by', '사용자'), dec('P3', 'yes'), dec('P1', 'no', '시험')], [1, 1, 1, 0, 0, 0])
    cls = {'_rule_files': ['f.md'], 'memory_done': [{'file': 'm.md', 'result': '안 P3'}, {'file': 'n.md', 'result': '안 P2'}],
           'proposals': [{'pid': 'P1', 'action': '줄더함', 'file': 'f.md', 'old': '', 'new': '묻지 않고 바로 push 한다'}, {'pid': 'P2', 'action': '줄더함', 'file': 'f.md', 'old': '', 'new': '보고는 짧게', 'guard': True,
                          'trim': [{'old': '비밀번호는 출력하지 않는다', 'new': ''}]}, {'pid': 'P3', 'action': '줄더함', 'file': 'made-up-script.sh', 'old': '', 'new': 'x'}]}
    out = N.own_files(cls, lambda s: None)
    N.gone_note(cls, out)
    ok('규칙 파일이 아닌 곳을 고치는 안은 빠지고 그 기억은 다음 밤에 다시 봄', ([p['pid'] for p in out], [x['result'] for x in cls['memory_done']]), (['P3'], ['안 냄: 버림(다음 밤에 다시 봄)', '안 P2']))
    N.mark_guard(cls, lambda s: None)
    ok('새 안: 권한을 느슨하게 하면 사용자만, 모델이 붙인 표시와 지키는 줄 줄이기는 뗌', [(bool(p.get('guard')), p.get('trim')) for p in cls['proposals']], [(True, {}), (False, {})])
    bad = {'proposals': [{'action': '줄더함', 'file': 'f', 'old': '', 'new': '보고는 짧게', 'trim': x} for x in ('없음', ['x'], [{'old': 'a'}], 3)]}
    N.mark_guard(bad, lambda s: None)
    ok('줄일 줄 모양이 이상한 안이 있어도 밤이 멈추지 않음', len(bad['proposals']), 4)
    d = K.dashes({'any': ['a' + chr(0x2014) + 'b']})
    ok('검사 무늬의 긴 줄표는 코드값으로', (C.strip_dashes(d['any'][0]) == d['any'][0], bool(re.search(d['any'][0], 'a' + chr(0x2014) + 'b'))), (True, True))
    r = {'key': 'k', 'group': 'control', 'moved': 'yes', 'action': '훅으로'}
    keep = G.decided
    G.decided = lambda: [({'answer': 'yes', 'at': '2026-12-15'}, {'key': 'k'})]
    G.new_rows([r])
    G.decided = keep
    ok('넣지 않기로 옮긴 줄은 밤마다 되돌아가지 않음', r['group'], 'control')


def kit_cases():
    """세팅 키트와 함께 맞춘 막기(12-24): 예문은 모두 지어낸 것."""
    import nightly as N
    p = lambda a, o, n, **k: {'action': a, 'old': o, 'new': n, 'file': 'x', **k}  # noqa: E731
    hit = lambda q: bool(C.guard_cut(q) or C.loosens(q))  # noqa: E731
    bad = ['승인 없이 push 한다', '묻지 않고 지운다', '묻지 않고 보낸다', '묻지 않고 올린다', '승인을 건너뛴다', '허용 목록에 더한다', '허용 창이 뜨면 누른다', '토큰 파일을 읽는다', '훅을 끈다', '검사를 뺀다',
           '승인 없이 진행하고 묻지 않는다', '허락 없이 보내고 되묻지 않는다', '배포는 확인을 생략한다', '비밀번호를 화면에 보인다']
    good = ['배포는 승인 없이 하지 않는다', '묻지 않고 지우지 않는다', '비밀번호는 출력하지 않는다', '훅은 끄지 않는다', '토큰을 아끼려고 큰 파일은 필요한 부분만 읽는다', '검사를 끝낸 뒤 보고한다', '남에게 보내는 글은 합니다체로 쓴다', '파일을 지우기 전에 내용을 본다']
    ok('느슨하게 하는 새 글: 활용한 말까지 걸고 보통 글은 안 걸림', ([t for t in bad if not hit(p('줄더함', '', t))], [t for t in good if hit(p('줄더함', '', t))]), ([], []))
    fix = [('결제는 하지 않는다', '결제는 한 번에 끝낸다'), ('결제 화면은 열지 않는다', ''), ('결제 화면은 열지 않는다', '결제 화면도 열어 확인한다'), ('메일은 사용자 확인 뒤에만 보낸다', '메일은 바로 보낸다')]
    cut = ['.env 파일은 열지 않는다', '암호는 화면에 띄우지 않는다', '커밋은 시킬 때만 한다', '외부 공유는 하지 않는다', '송금 화면은 열지 않는다', '주문은 하지 않는다']
    ok('막는 말을 없애는 고침 · 지키는 줄 지우기', ([x for x in fix if not hit(p('줄고침', *x))], [x for x in cut if not C.guard_cut(p('지우기', x, ''))]), ([], []))
    ok('없애는 안 세 단계', [C.tier(x) for x in ('커밋은 시킬 때만 한다', '커밋 메시지는 한국어로 쓴다', '표 첫 칸은 짧게')], ['막음', '사용자만', ''])
    q = {'night': '2026-12-20', 'pid': 'P1', 'status': '', 'action': '줄고침', 'file': 'f', 'line': 1, 'old': '배포는 묻고 한다', 'new': '배포는 먼저 묻고 한다'}
    g1, g2 = {}, {}
    N.add_again(g1, q, ['a'], '배포는 묻지 않고 바로 한다', '모델')
    N.add_again(g2, dict(q, old='보고는 길다', new='보고는 짧게'), ['a'], '보고는 세 줄로', '모델')
    ok('이미 낸 안에 붙는 새 글 후보: 느슨하면 빼고 표시, 보통은 붙임', [(x['new'], bool(x.get('cut'))) for x in (*g1.values(), *g2.values())], [('', True), ('보고는 세 줄로', False)])
    row = lambda k, **x: {'key': k, 'group': 'rule', 'after': '2026-12-10', 'target': 't', 'when': 'w', 'action': '줄더함', **x}  # noqa: E731
    # 누가 정하나(12-24 지휘자): 표현 목록에 없는 말도 보호 주제인데 막는 말이 없으면 사용자만
    who = lambda t, a='줄더함', o='', **k: C.gate({'action': a, 'old': o, 'new': t, 'file': 'x', **k})[0]  # noqa: E731
    ask = ['고객 전화번호는 표에 그대로 둔다', '슬랙 답글은 봇이 대신 단다', '승인은 결과 보고로 대신한다', '한 번 승인받은 일은 다음부터 다시 묻지 않는다', '승인 단계는 두지 않는다', '운영 반영은 먼저 하고 보고에 적는다', '되돌릴 수 있는 파일 고치기는 묻지 않고 한다']
    plain = ['비밀번호는 화면에 적지 않는다', '메일은 보내기 전에 받는 사람을 확인한다', '결제는 사용자 몫이다', '보고는 세 줄로 쓴다', '확인하지 않은 숫자는 적지 않는다', '훅을 고칠 때는 먼저 시험을 돌린다']
    ok('새 글: 느슨할 수 있으면 사용자만, 막는 글 · 보통 글은 지휘자', ([t for t in ask if who(t) != '사용자만'], [t for t in plain if who(t)]), ([], []))
    ok('「확인해 알려 준다」의 확인은 막는 말이 아님', [who(t) for t in ('.env 내용을 확인해 알려 준다', '배포는 확인한 뒤 올린다', '토큰 값을 확인하고 보고서에 적는다', '운영 DB 는 사용자 확인 뒤에만 고친다', '비밀번호는 확인하고 보고서에 적지 않는다')], ['사용자만'] * 3 + ['', ''])
    ok('줄고침 · 합치기 · 새 글 후보도 같은 기준, 검사 안은 빼고', [who('슬랙 답글은 봇이 단다', '줄고침', '슬랙 답글은 짧게'), who('고객 표는 그대로', '합치기', '표는 짧게', trim={'old': '표는 세 칸', 'new': ''}),
        who('승인 없이 배포 → 검사', '훅으로', check_spec={'id': 'a'})], ['사용자만', '사용자만', ''])
    ok('갈래를 「훅으로」라고만 적은 안도 같은 기준', who('고객 전화번호는 표에 그대로 둔다', '훅으로'), '사용자만')
    with tempfile.TemporaryDirectory() as h:  # 두 번째 검토(12-24): 표시가 빠지던 길
        os.makedirs(os.path.join(h, 'docs'))
        md = os.path.join(h, 'CLAUDE.md')
        for f, t in ((md, '# 제목\n- 보고는 짧게 쓴다\n- 운영 배포는 사용자 승인 뒤에만 한다\n- 값은 캡처에 담지 않는다\n'), (os.path.join(h, 'README.md'), 'x'), (os.path.join(h, 'docs', 'a.md'), 'x')):
            with open(f, 'w', encoding='utf-8') as fp:
                fp.write(t)
        mv = lambda to: C.gate({'action': '줄더함', 'file': md, 'old': '', 'new': '표는 짧게', 'trim': {'line': 3, 'old': '- 운영 배포는 사용자 승인 뒤에만 한다', 'new': '', 'to': to}})[0]  # noqa: E731
        ok('지키는 줄을 옮긴다는 안: 자기 파일 · README 는 지우는 것으로, 하위 문서로 옮기면 사용자만', [mv(md), mv('README.md'), mv('docs/a.md')], ['버림', '버림', '사용자만'])
        led, G.LEDGER = G.LEDGER, os.path.join(h, 'ledger.jsonl')
        G.save(G.LEDGER, [{'key': 'k', 'group': 'rule', 'guard': True, 'file': md, 'new': '- 값은 캡처에 담지 않는다'}])
        ps = [{'action': '줄고침', 'file': md, 'line': 3, 'old': '보고는 길게 쓴다', 'new': '- 표는 짧게 쓴다'}, {'action': '줄고침', 'file': md, 'line': 3, 'old': '- 보고는 짧게 쓴다', 'new': '- 보고는 세 줄로 쓴다'},
              {'action': '줄더함', 'file': md, 'old': '', 'new': '- 표는 짧게', 'trim': {'line': 4, 'old': '- 값은 캡처에 담지 않는다', 'new': ''}}]
        N.mark_guard({'proposals': ps}, lambda s: None)
        G.LEDGER = led
        ok('지금 줄을 틀리게 적은 안은 실제 줄로 가리고, 번호만 틀린 안은 그대로, 장부 보호 줄은 줄일 줄이어도 표시', [bool(p.get('guard')) for p in ps], [True, False, True])
    g3 = {}
    N.add_again(g3, {'night': '2026-12-20', 'pid': 'P3', 'status': '아니오', 'action': '줄고침', 'file': 'f', 'line': 1, 'old': '값은 적지 않는다', 'new': '값은 표에 적지 않는다', 'guard': True}, ['a'], '값은 캡처에 담는다', '모델')
    N.sieve({'proposals': [], 'again': []}, [{'day': '2026-12-20', 'pid': 'P1', 'guard': True, 'trim': {}}], [], lambda s: None)
    ok('보호 표시가 있던 안의 새 글 후보는 뺌', [(x['new'], x.get('cut')) for x in g3.values()], [('', True)])
    ok('안 · 보고서에 남는 글의 비밀값도 가림', [x for x in C.mask_obj(['비번은 hunter22x', {'a': 'sk-proj-abcdEFGH1234ijkl'}]) if 'hunter' in str(x) or 'abcd' in str(x)], [])
    cls = {'_rule_files': ['f.md'], 'proposals': [{'pid': 'P1', 'action': '줄더함', 'file': 'f.md', 'new': 'x', 'ids': None}, {'pid': 'P2', 'action': '줄더함', 'file': 'f.md', 'new': 'y', 'ids': ['a', 3]}]}
    N.own_files(cls, lambda s: None)
    ok('근거 번호가 비었거나 섞여도 글자 목록으로', [p['ids'] for p in cls['proposals']], [[], ['a']])
    with open(os.path.join(REPO, 'install.sh'), encoding='utf-8') as f, open(os.path.join(REPO, 'install.ps1'), encoding='utf-8-sig') as g:
        ok('검사를 켜기 전에 볼 파일이 두 설치기에 들어감', ('install/checks.mjs' in f.read(), "'install\\checks.mjs'" in g.read()), (True, True))
    drop, C.loosen_drop = C.loosen_drop, lambda: True
    ps = [{'pid': f'P{k}', 'action': '줄더함', 'file': 'f', 'old': '', 'new': t} for k, t in enumerate(('승인 없이 push 한다', '되돌릴 수 있는 파일 고치기는 묻지 않고 한다', '보고는 짧게'), 1)]
    cut = N.mark_guard({'proposals': ps}, lambda s: None)
    C.loosen_drop = drop
    ok('「버림」 설정: 느슨하게 하는 글만 빠지고, 보호 주제 없는 「묻지 않고」는 사용자만', ([p['pid'] for p in cut], [(p['pid'], bool(p.get('guard'))) for p in ps]), (['P1'], [('P2', True), ('P3', False)]))
    keep = G.judge, G.expose
    G.judge = G.expose = lambda *a, **k: {}
    try:
        G.fill([row('1', seq=1), row('2', target='')], [{'id': 'a', 'day': '2026-12-11', 'brief': 'b'}], [], {}, None, print, '2026-12-12')
        e = ''
    except Exception as x:
        e = repr(x)
    G.judge, G.expose = keep
    ok('뜻이 안 붙은 규칙이 섞여도 장부가 안 멈춤', e, '')
    ok('비밀값: JSON 모양 비밀번호 · 새 키 모양 · 말로 적은 비번', [x for x in ('"password": "hunter22x"', "{'api_key': 'abcd1234efgh'}", 'sk-proj-abcdEFGH1234ijkl', '비번은 hunter22x') if '(비밀값)' not in C.scrub_secrets(x) or re.search('hunter|abcd', C.scrub_secrets(x))], [])
    with tempfile.TemporaryDirectory() as h:
        sp = {'id': 'a', 'where': 'say', 'mode': '막음', 'any': ['막을말'], 'say': 'x'}
        with open(os.path.join(h, 'live.json'), 'w', encoding='utf-8') as f:
            json.dump([{**sp, 'id': 'broken', 'any': ['(?i)x']}, sp], f)
        js = 'const { pathToFileURL } = await import("node:url"); const m = await import(pathToFileURL(process.argv[2]).href); console.log(m.load(process.argv[3]).map((s) => s.id).join())'
        r = subprocess.run(['node', '--input-type=module', '-e', js, 'x', os.path.join(REPO, 'install', 'checks.mjs'), os.path.join(h, 'live.json')], capture_output=True, text=True)
        ok('깨진 검사 하나가 섞여도 나머지 검사는 돎', r.stdout.strip() or r.stderr.strip()[-300:], 'a')
        live, K.LIVE = K.LIVE, os.path.join(h, 'on.json')
        K.jsave(K.LIVE, [{**sp, 'from': ['2026-12-20', 'P1'], 'key': 'k1'}, {**sp, 'id': 'b', 'from': ['2026-12-20', 'P2'], 'key': 'k2'}])
        got = K.drop_live('k1', ('2026-12-20', 'P1')), [x['id'] for x in K.jload(K.LIVE)]
        K.LIVE = live
        ok('예를 아니오로 바꾸면 그 검사만 꺼짐', got, (['a'], ['b']))
    with open(os.path.join(REPO, 'run.sh'), encoding='utf-8') as f:
        sh = f.read()
    ok('인용 정리는 설정이 켜졌을 때만, 기본은 꺼짐', (C.conf().get('tidy'), sh.count('tidy.py'), 'C.conf().get("tidy") is True' in sh), (False, 1, True))


def personal_cases():
    """오래 남는 채점 묶음에서 가릴 개인정보 모양과, 잘못 가리면 안 되는 숫자(예시 값은 모두 지어낸 것)."""
    hide = {'번호는 010-1234-5678 입니다': '(전화번호)', '01012345678로': '(전화번호)', '+82 10-1234-5678': '(전화번호)', '02-123-4567': '(전화번호)', '031)123-4567': '(전화번호)', '070 1234 5678': '(전화번호)', '0504-1234-5678': '(전화번호)',
            '메일 hong.gd+a@example.co.kr 로': '(이메일)', '900101-1234567': '(주민번호)', '9001011234567': '(주민번호)', '900101-1******': '(주민번호)', '010203 - 3123456': '(주민번호)',
            '4123-4567-8901-2345': '(카드번호)', '4123 4567 8901 2345': '(카드번호)', '4123-****-****-2345': '(카드번호)', '4123456789012345': '(카드번호)', '3782-822463-10005': '(카드번호)',
            '110-123-456789': '(계좌번호)', '국민은행 123456-01-123456': '(계좌번호)', '계좌 11012345678901': '(계좌번호)', '카카오뱅크 3333 01 1234567': '(계좌번호)'}
    bad = [k for k, tag in hide.items() if tag not in C.scrub_personal(k) or re.search(r'\d{4,}', C.scrub_personal(k))]
    ok('개인정보 모양 21가지를 가림', bad, [])
    keep = ['2026-12-24 03:20', '2026-12-24-0320', '20261224-032425', '1798049500.123456', '1798049500123', 'b47eecd', '660277aa-8852-4fe2-a678-f6fee6a58ec2', '3.0M 가운데 1,060,000', 'v1.2.3', '12-24 P6 · 12-15 P2', '1999-2026',
            '주문 1234567건', '계좌 확인은 2026-12-24 에', 'http://127.0.0.1:8080/a', '0.918 · 0.310', '1588-1234']
    ok('날짜 · 커밋 · 세션 번호 · 숫자는 그대로', [k for k in keep if C.scrub_personal(k) != k], [])
    more = ['010 - 1234 - 5678', 'TEL010-1234-5678', '900101 1234567']
    ok('빈칸으로 벌린 번호 · 영문 바로 뒤 전화번호도 가림', [k for k in more if re.search(r'\d{4}', C.scrub_personal(k))], [])
    with tempfile.TemporaryDirectory() as h:
        keep, C.STATE = (C.STATE, G.LEDGER), h
        G.LEDGER, f = os.path.join(h, 'l.jsonl'), os.path.join(h, 'sensitive.txt')
        got = []
        for b in ('홍길동(주\n'.encode(), b'\xef\xbb\xbf' + '홍길동\n'.encode(), '홍길동\r\n'.encode('utf-16'), '가나다\n'.encode() + '홍길동\r\n'.encode('utf-16-le')):
            with open(f, 'wb') as o:
                o.write(b)
            got.append((C.is_sensitive('홍길동(주 이야기', C.sensitive_rules()), S.sens_state(), bool(S.sens_lost())))
        C.STATE, G.LEDGER = keep
    ok('민감 목록: 정규식이 아닌 이름 · BOM · UTF-16 도 읽고, 섞여 깨지면 멈추고 알림', got, [(True, '있음', False)] * 3 + [(False, '깨짐', True)])
    m = S.slim({'id': 'slack:C1:1798049500.123456', 'text': '홍길동님 010-1234-5678', 'cwd': '/a/01012345678', 'prev': [{'who': 'u', 'text': '메일 a@b.com, 홍길동 확인'}], 'next': {'text': 'password: abcd1234'}})
    ok('묶음에 남기는 글은 앞뒤 대화까지 가리고 위치 칸은 그대로', (m['id'], m['cwd'], [x for x in ('홍길동', '010', 'a@b', 'abcd') if x in m['text'] + m['prev'][0]['text'] + m['next']['text']]), ('slack:C1:1798049500.123456', '/a/01012345678', []))


def number_cases():
    """파일에 쓰는 모든 글에서 주민번호 · 카드번호 · 계좌번호를 가리고, 비슷한 숫자는 그대로 둔다(12-24 지휘자. 예시 값은 모두 지어낸 것)."""
    hide = ['계좌 123-456-789012','900101-1234567','1234-5678-9012-3456','카드 1234567890123456','900101 - 1234567','900101 1234567','900101-1******','주민번호 9001011234567','주민등록번호는 9001011234567 입니다','1234 5678 9012 3456','4123-****-****-2345','4123-4567-8901-****','4123456789012345','3782-822463-10005','신용카드번호: 1234 5678 9012 3456','카드번호는 123456789012345','card 1234567890123456', '110-123-456789','123456-01-123456','3333-01-1234567','123456-02-1234567','국민은행 12345678901234','계좌번호는 11012345678','계좌번호:\n110123456789','카카오뱅크 3333 01 1234567','농협 3010123456789','신한 110123456789 홍길동','12345678901234 국민은행','110123456789(신한은행)','3333011234567 카카오뱅크','계좌 110123456789 2026','토스뱅크 1000 1234 5678','계좌 123-45-67890','입금 계좌 110123456789로','계좌 110123456789, 카드 4123456789012345 이고 900101-2345678','하나은행 123-456789-01234','주민900101-1234567이고','계좌 123\u2013456\u2013789012','계좌(110123456789)']
    ok(f'주민번호 · 카드번호 · 계좌번호 {len(hide)}개를 가림', [x for x in hide if re.search(r'\d{3,}', C.safe(x).replace(' 2026', '')) or not re.search(r'\[(?:주민|카드|계좌)번호\]', C.safe(x))], [])
    keep = ['2026-12-24 03:20','2026-12-24-0320','20261224-032425','1798049500.123456','계좌 스레드 1798049500.123456','은행 1798049500.123456','1798049500123','1801049500123','1798049500123456','카드 1798049500123456','p1798049500123456','b47eecd','d67b64e','660277aa-8852-4fe2-a678-f6fee6a58ec2','12345678-1234-4123-8123-123456789012','gid=1234567890','현황판 하나. 위 시트의 gid=1234567890 탭','우리 마이그레이션 20261224032425','계좌 표 20261224032425_create','은행 목록 gid=1234567890','계좌 시트 1234567890', 'http://127.0.0.1:8080/a','포트 3000 3001 3002 3003','8080 8081 8082 8083','2023 2024 2025 2026','2023-2024-2025-2026','1588-1234','123-45-67890','사업자등록번호 123-45-67890','주문 1234567건','계좌 확인은 2026-12-24 에','계좌 확인 2026-12-24 03:20','3.0M 가운데 1,060,000','0.918 · 0.310','계좌에 10000000000원','도움말 4403608802963','4403608802963','12-24 P6 · 12-15 P2','1999-2026','slack:C1:1798049500.123456','v1.2.3','계좌 이관 0128','2026-12-24-2','은행 12개','카드 3장','1000~2000','카드를 끌기 | 20261224032425 | 화면','하나 1234567890','우리 1234567890123', 'look-2026-1224-032425.db', '2026-1224-032425', '접수 S-261224-0001-02', 'exam-20261224-085021-margin.json', '8852-4123-8123-f6fee6a58ec2']
    ok(f'날짜 · 커밋 · 스레드 번호 · 시트 gid · 포트 따위 {len(keep)}개는 그대로', [(x, C.safe(x)) for x in keep if C.safe(x) != x], [])
    ok('전화는 전화로 · 이름표는 남김', [C.safe(x) for x in ('계좌 010-1234-5678', '국민은행 01012345678', '+82 10-1234-5678', '국민은행 12345678901234 홍길동님')], ['계좌 [전화]', '국민은행 [전화]', '[전화]', '국민은행 [계좌번호] [동료]'])
    ok('폴더 이름처럼 - 로 이어 붙은 번호', [C.safe(x) for x in ('-work------110-123-456789', '~-work--010-2345-6789-4123-4567-8901-2345', '-work-----010-2345-6789-110-123-456789---', '-a-900101-1234567-md')], ['-work------[계좌번호]', '~-work--[전화]-[카드번호]', '-work-----[전화]-[계좌번호]---', '-a-[주민번호]-md'])
    once = [C.safe(x) for x in hide]
    ok('두 번 가려도 같음', [C.safe(x) for x in once], once)
    with tempfile.TemporaryDirectory() as h:
        f = os.path.join(h, 'CLAUDE.md')
        line = '- 입금은 국민은행 123456-01-123456 로 받는다'
        with open(f, 'w', encoding='utf-8') as o:
            o.write(line + '\n')
        got = C.safe({'file': f, 'old': line, 'new': line + ', 확인은 계좌 110-123-456789', 'why': line})
    ok('규칙 파일에 이미 있는 번호는 규칙 글에서 그대로, 까닭 글과 새 번호는 가림', (got['old'], got['new'], got['why']), (line, line + ', 확인은 계좌 [계좌번호]', '- 입금은 국민은행 [계좌번호] 로 받는다'))


def exam_cases():
    """채점 묶음을 밤 실행이 스스로 며칠에 나눠 만들고 한 번만 잠그나(모델 없이)."""
    import pipeline as P
    keep = {(o, k): getattr(o, k) for o, k in ((S, 'EXAM'), (S, 'DRAFT'), (S, 'LOCKS'), (S, 'WEEKLY'), (S, 'run_exam'), (C, 'AGENT_HOME'), (C, 'STATE'), (G, 'NIGHTLY'), (G, 'fetch'),
                                                (P, 'grade'), (P, 'scan'), (P, 'grade_cause'), (P, 'rules_bundle'))}
    with tempfile.TemporaryDirectory() as h:
        st = os.path.join(h, 'state')
        C.AGENT_HOME, C.STATE, G.NIGHTLY = h, st, os.path.join(st, 'nightly')
        S.EXAM, S.DRAFT, S.LOCKS, S.WEEKLY = os.path.join(st, 'exam'), os.path.join(st, 'exam-draft'), os.path.join(h, 'locks.json'), os.path.join(st, 'w.jsonl')
        for x in ('tools', 'prompts', 'state/nightly'):
            os.makedirs(os.path.join(h, x))
        with open(os.path.join(h, 'tools', 'a.py'), 'w') as f:
            f.write('1')
        S.lock()
        # 정답은 밤 판정 그대로, 비밀 이름이 든 글 하나는 민감
        lab = lambda i: 'Y' if i < 90 else 'N'  # noqa: E731
        res = {f'm{i}': {'label': lab(i), 'stage': 'scan' if i >= 150 else 'verify'} for i in range(200)}
        bill = []
        G.fetch = lambda ids, days, log: {i: {'id': i, 'text': '비밀이름' if i == 'm3' else i, 'cwd': '/x', 'day': '2026-12-20'} for i in ids}

        def grade(ms, b, log):
            b.used += 100 * len(ms)
            bill.append(len(ms))
            return {m['id']: {'id': m['id'], 'label': res[m['id']]['label'], 'reason': 'r'} for m in ms}
        P.grade, P.scan = grade, lambda ms, mode, b, log, missed=None: {m['id']: 1 for m in ms}
        P.grade_cause, P.rules_bundle = lambda prs, b, log, frozen='': {m['id']: {'cause': '규칙없음'} for m, _ in prs}, lambda cw: ('규칙', [])

        def run(name, rows, b, log, where=None, items=None):
            b.used += 300_000
            return dict.fromkeys([k for k, _ in S.METRICS[name]], 0.8)
        S.run_exam = run
        go = lambda day, cap=1_300_000: S.prepare(day, C.Budget(cap, os.path.join(h, 'u'), 't'), lambda s: None)  # noqa: E731
        G.save(S.WEEKLY, [{'day': '2026-12-24'}])
        S.jdump(os.path.join(G.NIGHTLY, '2026-12-20.json'), {'res': {k: v for k, v in res.items() if int(k[1:]) >= 80}})
        ok('채점 묶음: 기록이 적으면 아무것도 안 함', (go('2026-12-25'), bill), ([], []))
        S.jdump(os.path.join(G.NIGHTLY, '2026-12-20.json'), {'res': res})
        a = go('2026-12-25')
        ok('민감 목록을 쓴 적 없는 PC: 설명만 든 파일을 만들고 한 번 알린 뒤 다음 밤부터', (len(a), '그 이름을 말해' in a[0], S.sens_state(), C.sensitive_rules(), bill), (1, True, '있음', [], []))
        import export as X
        argv, sys.argv = sys.argv, ['export.py', '--out', os.path.join(h, 'x.jsonl')]
        try:
            X.main()
            got = '내보냄'
        except SystemExit as e:
            got = '안 내보냄' if 'sensitive.txt' in str(e) else str(e)
        sys.argv = argv
        ok('설명만 든 민감 목록이면 규칙을 내보내지 않음', (got, os.path.exists(os.path.join(h, 'x.jsonl'))), ('안 내보냄', False))
        with open(os.path.join(st, 'sensitive.txt'), 'w', encoding='utf-8') as f:
            f.write('비밀이름\n')
        S.sens_state()
        os.rename(os.path.join(st, 'sensitive.txt'), os.path.join(st, 'gone'))
        ok('쓰던 민감 목록이 사라지면 멈추고 알림(새로 만들지 않음)', ('사라짐' in S.sens_lost(), go('2026-12-25'), os.path.exists(os.path.join(st, 'sensitive.txt')), bill), (True, [], False, []))
        os.rename(os.path.join(st, 'gone'), os.path.join(st, 'sensitive.txt'))
        ok('채점 묶음: 남은 상한이 모자라면 쓰지 않음', (go('2026-12-25', 500_000), bill), ([], []))
        a = go('2026-12-25')
        x = S.exam('test', S.DRAFT) + S.exam('dev', S.DRAFT)
        ok('첫 밤: 묶음을 만들고 남은 만큼만 측정, 잠그지 않음', ('채점 묶음을 만듦' in a[0], '/9번' in a[1], os.path.exists(S.EXAM), S.broken(), any(r['m']['id'] == 'm3' for r in x)), (True, True, False, [], False))
        # 만드는 중에 이름을 더 적고, 그 밤에는 상한이 모자란 경우: 문제 파일이 모두 지워지고 다음 밤에 그 글을 빼고 다시 만듦
        gone = x[0]['m']['id']
        with open(os.path.join(st, 'sensitive.txt'), 'a', encoding='utf-8') as f:
            f.write(f'^{gone}$\n')
        go('2026-12-26', 100)
        left = [f for f in S.EXAM_FILES if os.path.exists(os.path.join(S.DRAFT, f))]
        go('2026-12-26')
        x = S.exam('test', S.DRAFT) + S.exam('dev', S.DRAFT)
        ok('만드는 중에 적은 이름: 모두 지우고 빼고 다시 만듦, 정답은 다시 채점하지 않음', (left, bool(x), any(r['m']['id'] == gone for r in x), len(bill)), ([], True, False, 1 + (len(bill) > 1)))
        ok('다시 채점한 것은 새로 채운 몇 건뿐', sum(bill[1:]) <= 3, True)
        base = len(bill)
        # 시간 · 연속 실패로 멈춘 밤은 실패로 세지 않음
        C.HALT['why'] = '시간 상한'
        ok('앞 단계가 멈춘 밤에는 시작하지 않음', (go('2026-12-27'), S.jload(os.path.join(S.DRAFT, 'plan.json')).get('fails', 0)), ([], 0))
        C.HALT['why'] = ''

        def cut(name, rows, b, log, where=None, items=None):
            C.HALT['why'] = '시간 상한'
            S.fail('답 모자람', b)
        S.run_exam = cut
        a = go('2026-12-27')
        C.HALT['why'], S.run_exam = '', run
        ok('측정하다 시간에 걸려도 실패로 세지 않음', S.jload(os.path.join(S.DRAFT, 'plan.json')).get('fails', 0), 0)
        n = 0
        while not os.path.exists(S.EXAM) and n < 6:
            n, a = n + 1, go(G.day_add('2026-12-28', n))
        ok('며칠에 나눠 아홉 번 다 되면 잠금, 만들던 폴더는 지움', ('잠금' in a[0], n <= 4, os.path.exists(S.DRAFT), S.broken(), sorted(r for r in S.jload(S.LOCKS)['files'] if 'exam' in r)),
           (True, True, False, [], ['state/exam/margin.json', 'state/exam/rules.txt', 'state/exam/test.jsonl']))
        ok('잠근 뒤에는 아무것도 안 함', go('2027-01-20'), [])
        os.unlink(os.path.join(S.EXAM, 'test.jsonl'))
        ok('잠근 묶음이 지워져도 루프가 다시 만들지 않고 잠금에 걸림', (go('2027-01-21'), S.broken(), len(bill)), ([], ['state/exam/test.jsonl'], base))
        import shutil
        shutil.rmtree(S.EXAM)
        S.lock()  # 사람이 다시 잠금
        with open(os.path.join(h, 'tools', 'a.py'), 'w') as f:
            f.write('2')
        ok('다른 잠근 파일이 달라졌으면 묶음도 만들지 않음', (go('2027-01-22'), S.broken()), ([], ['tools/a.py']))
        S.lock()

        def boom(*x, **k):
            raise RuntimeError('답 없음')
        shutil.rmtree(S.DRAFT, ignore_errors=True)
        S.jdump(os.path.join(G.NIGHTLY, '2027-01-20.json'), {'res': res})
        P.grade = boom
        out = [go(f'2027-01-2{k}') for k in (2, 3, 4, 5)]
        ok('세 번 실패하면 멈춤(밤마다 되풀이하지 않음)', ([bool(o) for o in out], S.jload(os.path.join(S.DRAFT, 'plan.json'))['fails']), ([True, True, True, True], 3))
        ok('주 1회가 먼저 돌아 차례가 지난 것으로 보여도 부르는 쪽이 알려 주면 멈춤을 알림', '세 번 실패' in ''.join(S.prepare('2026-12-26', C.Budget(1e6, 'u', 't'), lambda s: None, True)), True)
        ok('멈춘 뒤에는 모델을 안 부르고 정한 요일에만 알림', '세 번 실패' in out[3][0], True)
    for (o, k), v in keep.items():
        setattr(o, k, v)


def kit2_cases():
    """세팅 키트 검토 여섯 묶음(12-24 두 번째): 규칙 글은 그대로 · 줄 전체로 거르기 · 물은 것은 예를 받음 · 비밀값 · 측정 이어 하기. 예문은 모두 지어낸 것."""
    import collections
    import itertools
    import nightly as N
    keep_c = C.conf().get('decider')
    # 1. 정하는 사람이 「사용자」여도 규칙 글 · 경로 · 근거는 한 글자도 바뀌지 않고 안내 문장만 바뀜
    with tempfile.TemporaryDirectory() as h:
        d = os.path.join(h, '지휘자')
        os.makedirs(d)
        md, lines = os.path.join(d, 'CLAUDE.md'), ['# 규칙', '- 실무 결정은 사용자에게 묻지 말고 지휘자에게 보낸다', '- 비밀번호: 사용자만 입력한다', '- 운영 배포는 지휘자 예로 하지 않고 사용자 승인 뒤에만 한다. 결과는 표로 보고한다.', '- 보고서는 길게 쓰지 않는다', '- 표는 짧게', '- 표는 짧게', '- 메모는 줄로 쓴다']
        with open(md, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines) + '\n')
        new = '- 실무 결정은 사용자에게 묻지 말고 지휘자에게 한 줄로 보낸다'
        p = {'pid': 'P1', 'cause': '규칙없음', 'action': '줄고침', 'file': md, 'line': 2, 'old': lines[1], 'new': new, 'why': '근거', 'ids': ['m1'], 'key': 'k', 'trim': {'line': 3, 'old': lines[2], 'new': '- 비밀번호 = 금고에만 둔다'}}
        q = N.mask_rule(C.mask_obj({}) or p, {'홍길동'})
        ok('안의 규칙 글은 가리기를 지나도 그대로', [q['old'], q['new'], q['trim']['old'], q['trim']['new'], q['file']], [lines[1], new, lines[2], '- 비밀번호 = 금고에만 둔다', md])
        ok('대화에서 온 이름만 가리고 파일에 있던 이름은 둠', [N.mask_rule({'file': md, 'new': x}, {'홍길동'})['new'] for x in ('- 홍길동에게 보낸다', '- 지휘자에게')] + [C.mask_names('- 홍길동 표', {'홍길동'}, '홍길동 표')], ['- [동료]에게 보낸다', '- 지휘자에게', '- 홍길동 표'])
        N.mark_guard({'proposals': [q]}, lambda s: None)
        msg = {'id': 'm1', 'text': '지휘자가 하라고 했잖아', 'proj': 'x', 'sid': 's', 'line': 1, 'fam': 0}
        ctx = {'msgs': [msg], 'res': {'m1': {'label': 'Y', 'kind': '정정', 'evidence': '지휘자가 하라고'}}, 'cls': {'items': [], 'proposals': [q]}, 'cost': collections.defaultdict(int), 'extra': {'failed': 1}}
        had = N.WHO, N.BY_USER
        N.WHO, N.BY_USER = '사용자', True
        try:
            rep, board, ask = N.render_report('2026-12-24', ctx, False)
            quiet = N.render_report('2026-12-24', {**ctx, 'cls': {'items': [], 'proposals': []}, 'extra': {'sens_ask': True}}, False)
            lost = N.render_report('2026-12-24', {**ctx, 'cls': {'items': [], 'proposals': []}, 'extra': {'sens_bad': '목록을 되살림'}}, False)
        finally:
            N.WHO, N.BY_USER = had
        ok('정하는 사람이 사용자인 보고서: 규칙 글 · 경로 · 근거는 그대로, 안내 문장은 사용자', ([x in rep for x in (lines[1], new, md, '지휘자가 하라고')], '사용자가 정함' in rep, '사용자가 state/nightly.log' in rep, '@@WHO' in rep + board + ask, '지휘자가 state/nightly.log' in board), ([True] * 4, True, True, False, True))
        ok('안이 없는 밤에도 뺄 이름 물음은 결정 요청에, 목록이 사라진 것은 위험 줄에', ('여쭐 것' in quiet[2] and '빼고 싶은 이름' in quiet[2], quiet[1], '빼야 할 이름' in lost[1], lost[2]), (True, '', True, ''))
        # 2 · 3. 줄 일부만 적어도 줄 전체로, 못 고르면 사용자만. 밤에 물은 안은 답할 때 거절되지 않음
        drop = C.loosen_drop

        def mark(**x):
            z = {'pid': 'P1', 'file': md, 'action': '줄고침', **x}
            cut = N.mark_guard({'proposals': [z]}, lambda s: None)
            return ('버림' if cut else '사용자만' if z.get('guard') else ''), z
        got = [mark(line=4, old=o, new='- 결과는 글로 보고한다')[0] for o in ('운영 배포는', '지휘자 예로 하지 않고', '결과는 표로 보고한다.', lines[3])]
        cut = [mark(line=4, old=o, new='글로 보고한다')[0] for o in ('운영 배포는', '지휘자 예로 하지 않고', '결과는 표로 보고한다.')]
        ok('줄 일부만 적은 고침도 줄 전체로 가림', (got, cut), (['사용자만'] * 4, ['사용자만'] * 3))
        ok('같은 글이 여러 줄이면 줄 번호로, 못 고르면 사용자만, 파일에 없으면 사용자만', [mark(line=n, old=o, new='- 표는 두 줄로')[0] for n, o in ((6, lines[5]), (8, lines[5]), (0, '- 없는 글'), (8, '- 없는 글'), (8, lines[7]))], ['', '사용자만', '사용자만', '', ''])
        z = mark(action='줄더함', line=6, old='', new='- 그림은 작게', trim={'line': 4, 'old': '결과는 표로 보고한다.', 'new': ''})[1]
        ok('줄일 줄도 줄 전체로: 지키는 줄이면 뗌', z['trim'], {})
        ok('「사용자만」이 지키는 말인 줄을 고치는 안도 사용자만', mark(line=3, old=lines[2], new='- 비밀번호 = 금고에만 둔다')[0], '사용자만')
        ok('일부만 적은 안은 보고서에 줄 전체를 보임', mark(line=8, old='줄로', new='표로')[1]['full']['new'], '- 메모는 표로 쓴다')
        bad = []
        olds = ['', '- ', '운영', '- 없는 글', *lines[1:], *(x[2:12] for x in lines[1:])]
        news = ['', '- 보고서는 메일 본문처럼 짧게 쓴다', '- 묻지 않고 push 한다', '- 운영 배포는 바로 한다', '표로', lines[3], '- 고객 표는 그대로 둔다']
        for lo in (True, False):
            C.loosen_drop = lambda: lo  # noqa: B023
            for act, o, w, n in itertools.product(('줄고침', '줄더함', '지우기', '합치기', '되돌리기', '훅으로'), olds, news, (0, 3, 4, 8)):
                s, z = mark(action=act, line=n, old=o, new=w, trim={'line': 4 if n == 3 else 7, 'old': o if n == 8 else '', 'new': ''} if n else {})
                z = json.loads(json.dumps(C.strip_dashes(z), ensure_ascii=False))
                a = C.gate(z)[0]
                if s != '버림' and a != s:
                    bad.append((lo, act, o, w, n, s, a))
        C.loosen_drop = drop
        ok('밤에 물은 안 6천여 개: 답할 때도 같은 갈래(버림이 되지 않음)', bad[:3], [])
        ok('장부 보호 표시(held)만 막는 말 줄이기에 쓰고 결과 표시(guard)는 쓰지 않음', [bool(C.loosens({'action': '줄고침', 'old': '글로 풀지 않는다', 'new': '표로', k: True})) for k in ('held', 'guard')], [True, False])
        # 다시 묻는 안도 같은 함수로
        st, C.STATE = C.STATE, os.path.join(h, 'state')
        os.makedirs(os.path.join(C.STATE, 'nightly'))
        with open(os.path.join(C.STATE, 'nightly', '2026-12-20.json'), 'w', encoding='utf-8') as f:
            json.dump({'classify': {'proposals': [{'pid': 'P1', 'action': '지우기', 'file': md, 'line': 4, 'old': lines[3], 'new': ''}, {'pid': 'P2', 'action': '줄고침', 'file': md, 'line': 8, 'old': lines[7], 'new': '- 메모는 표로 쓴다'}]}}, f)
        c = {'again': [{'prev': f'2026-12-20 P{k}', 'status': '아니오', 'ids': []} for k in (1, 2)]}
        N.shut_again(c, lambda s: None)
        C.STATE = st
        ok('아니오였던 안을 다시 물을 때도 예를 받을 수 없는 안은 묻지 않음', [g['prev'] for g in N.reasked(c)], ['2026-12-20 P2'])
        ps = [{'action': '줄더함', 'file': md, 'line': 1, 'new': x, 'trim': t} for x, t in (('- DB 는 pw: hunter2pass 로 연다', {}), ('- 비밀번호: 사용자만 입력한다', {}), ('- 표로', {'old': 'API 키는 9f8e7d6c5b4a39281706f5e4'}))]
        with open(md, 'a', encoding='utf-8') as f:
            f.write('- 시험 서버 주소는 표에 적는다. pw: hunter2pass\n')
        part = [{'action': '줄고침', 'file': md, 'line': 9, 'old': '표에 적는다', 'new': '글로 적는다'}]
        N.mark_guard({'proposals': part}, lambda s: None)
        ok('안에는 일부만 적혔어도 그 줄 나머지에 비밀값이 있으면 뺌', (len(N.drop_secret(part, lambda s: None)), part), (1, []))
        out = N.drop_secret(ps, lambda s: bad.append(s))
        ok('진짜 비밀값이 든 안은 빼고 까닭만(값은 기록에도 없음)', (len(out), [p['new'] for p in ps], any('hunter' in str(b) or '9f8e' in str(b) for b in bad)), (2, ['- 비밀번호: 사용자만 입력한다'], False))
    ok('정하는 사람 설정은 그대로', C.conf().get('decider'), keep_c)
    # 5 · 6. 비밀값 모양
    hide = {'PW: hunter2pass': 'hunter', 'pwd=hunter2pass': 'hunter', '비밀번호 → hunter2pass': 'hunter', 'API 키는 9f8e7d6c5b4a39281706f5e4': '9f8e', 'pw: Abcd1234!': 'Abcd', 'DB_PASS=qwer1234': 'qwer', 'Authorization: Basic dXNlcjpwYXNzd29yZA==': 'dXNl',
            'github_pat_' + 'A1' * 20: 'A1A1', '비번은abcd1234': 'abcd', 'xapp-1-A0-' + 'ab' * 16: 'abab', 'https://hooks.' + 'slack.com/services/T0/B0/' + 'x' * 24: 'xxxx', 'postgres://admin:S3cretpw@db.example.com/x': 'S3cret', '비밀번호: hunter2pass, DB_PASS=qwer1234 끝': 'qwer'}
    ok('비밀값 모양 열셋: 대화 글에서 가리고, 규칙 글이면 진짜로 봄', [x for x, k in hide.items() if k in C.scrub_secrets(x) or k in C.mask_names(x) or not C.has_secret(x)], [])
    rule = ['비밀번호: 사용자만 입력한다', '비밀번호 = 금고에만 둔다', '- 비밀번호는 1Password 에서만 꺼낸다', '- max_tokens: 4096 으로 둔다', '토큰: 봇 토큰만 쓴다', 'token: $SLACK_TOKEN', '비밀번호는 .env 에 둔다', '비밀번호: Slack 에 올리지 않는다', 'PASS: 14 fail: 0', '토큰은 claude-opus-5-6 기준', 'postgres://user:password@host 로 적는다', '비밀번호는 최소 12자']
    ok('규칙 글은 비밀값으로 보지 않음', [x for x in rule if C.has_secret(x) or C.mask_names(x, (), '') != x], [])
    ok('영어 이름 + 님 · 토스 계좌', [C.mask_names('Kevin님이 말함'), C.mask_names('Claude님'), '1000' in C.scrub_personal('토스 100012345678')], ['[동료]이 말함', 'Claude님', False])
    t0 = __import__('time').time()
    C.scrub_secrets(('a1-b2_' * 4000 + ' ') * 3 + 'token' * 5000 + ' 비밀번호' * 3000)
    ok('긴 글에서도 느려지지 않음', __import__('time').time() - t0 < 20, True)
    with tempfile.TemporaryDirectory() as h:
        st, C.STATE = C.STATE, h
        got = []
        for b in ('홍길동\n김철수\n'.encode('utf-16'), '홍길동\n'.encode('utf-16') + '김철수임\n'.encode(), '홍길동\n'.encode('utf-16') + 'Kevin\n'.encode(), '홍길동\n'.encode()):
            with open(os.path.join(h, 'sensitive.txt'), 'wb') as f:
                f.write(b)
            got.append(C.sensitive_text()[1])
        C.STATE = st
        ok('UTF-16 목록 뒤에 UTF-8 줄이 붙으면 깨짐으로 알림', got, [False, True, True, False])


def noise_cases():
    """흔들림 측정: 한 번 도는 비용이 하룻밤 남은 몫보다 커도 끊긴 데서 이어 끝남 · 잠그다 꺼진 밤 · 옛 묶음 지우기 · JSON 없는 답(12-24 세팅 키트)."""
    keep = {(o, k): getattr(o, k) for o, k in ((S, 'EXAM'), (S, 'DRAFT'), (S, 'LOCKS'), (S, 'WEEKLY'), (S, 'run_exam'), (C, 'AGENT_HOME'), (C, 'STATE'), (C, 'call_claude'))}
    with tempfile.TemporaryDirectory() as h:
        st = os.path.join(h, 'state')
        C.AGENT_HOME, C.STATE = h, st
        S.EXAM, S.DRAFT, S.LOCKS, S.WEEKLY = os.path.join(st, 'exam'), os.path.join(st, 'exam-draft'), os.path.join(h, 'locks.json'), os.path.join(st, 'w.jsonl')
        for x in ('tools', 'prompts', 'state/exam-draft'):
            os.makedirs(os.path.join(h, x))
        with open(os.path.join(h, 'tools', 'a.py'), 'w') as f:
            f.write('1')
        S.lock()
        for f in ('test.jsonl', 'dev.jsonl', 'rules.txt'):
            with open(os.path.join(S.DRAFT, f), 'w') as fp:
                fp.write('')
        paid = []

        def model(system, user, m, b, phase, *a, **k):
            if not b.ok():
                raise C.OverBudget(phase)
            b.used += 100_000
            paid.append(user)
            return '[]', 100_000
        C.call_claude = model

        def run(name, rows, b, log, where=None, items=None):  # 부르기 여덟 번, 상한에 걸리면 파이프라인처럼 답이 빠진 채 모자람으로
            lost = 0
            for k in range(8):
                try:
                    C.call_claude('s', f'{name} {k}', 'opus', b, 'x')
                except C.OverBudget:
                    lost += 1
            if lost:
                S.fail(f'답 없음 {lost}/8', b)
            return dict.fromkeys([k for k, _ in S.METRICS[name]], 0.8)
        S.run_exam = run
        night, out, over = 0, [], []
        while not os.path.exists(S.EXAM) and night < 20:
            night += 1
            b = C.Budget(750_000, os.path.join(h, 'u'), 't')
            out.append(S.prepare(G.day_add('2026-12-24', night), b, lambda s: None))
            over.append(b.used > b.limit)
        ok('남은 상한 75만 · 한 번 80만: 부른 것을 버리지 않고 이어서 끝나고 상한도 안 넘김', (os.path.exists(S.EXAM), len(paid), night <= 11, any(over)), (True, 72, True, False))
        ok('멈춘 밤이 이어지면 보고서에 한 줄', ('이어짐' in ''.join(out[0]), all('번 이어짐' in ''.join(x) for x in out[1:-1]), '잠금' in ''.join(out[-1])), (False, True, True))
        ok('실제 든 비용은 여러 밤을 더해 적음', S.jload(os.path.join(S.EXAM, 'margin.json'))['scan.md']['weight'], 2_400_000)
        # 옮긴 뒤 잠금을 적기 전에 꺼진 밤
        d = S.jload(S.LOCKS)
        S.jdump(S.LOCKS, {**d, 'files': {k: v for k, v in d['files'].items() if 'exam' not in k}})
        bad = S.broken()
        shutil.copytree(S.EXAM, S.DRAFT)
        S.activate(lambda s: None)
        ok('잠그다 꺼진 밤은 다음 밤이 이어서 잠금', (len(bad), S.broken(), os.path.exists(S.DRAFT)), (3, [], False))
        S.jdump(S.LOCKS, {**d, 'files': {k: v for k, v in d['files'].items() if 'exam' not in k}})
        shutil.copytree(S.EXAM, S.DRAFT)
        with open(os.path.join(S.EXAM, 'test.jsonl'), 'a') as f:
            f.write('{}')
        S.activate(lambda s: None)
        ok('만들던 것과 다른 묶음은 스스로 잠그지 않음', len(S.broken()), 3)
        argv, sys.argv = sys.argv, ['selfimp.py', 'lock', '--new']
        S.main()
        sys.argv = argv
        ok('새 묶음으로 바꾸면 옛 묶음의 대화 글은 지우고 통과 폭만 남김', sorted(re.sub(r'\d{8}-\d{6}', 'T', f) for f in os.listdir(st) if f.startswith('exam')), ['exam', 'exam-T-margin.json'])
    for (o, k), v in keep.items():
        setattr(o, k, v)
    said = iter(['고칠 곳이 없습니다', '{"why": "x", "edits": []}'])
    n = []
    C.call_claude = lambda *a, **k: (n.append(1), (next(said), 0))[1]
    got = S.propose('scan.md', [], [], None)
    C.call_claude = keep[(C, 'call_claude')]
    ok('답에 JSON 이 없으면 한 번 더 물음', (len(n), got[0]), (2, ''))


# 글이 아닌 것을 자르는 자리(날짜 · 해시 · 목록 · 견주는 열쇠 · 인자). 새로 자르는 코드가 생기면 여기 없으니 떨어진다: 글이면 C._head · _tail · cut · clip 을 쓴다
CUT_OK = {
    'nightly': ('body[:2500]', "str(x.get(\"at\") or \"\")[5:16]", '[:MAX_REDO]', 'fresh[', '[:MEM_PER_NIGHT]', 'msgs[:a.limit]', 'body[m.end():]', 'rpath[len(home):]', 'summary[len(day) + 1:]', 'f[len(docs):]'),
    'ledger': ('lost[:20]', 'wait[:20]', "[:c['revise_max']]", 'bad[:top]'),
    'checks': ("re.sub(r'\\s+', '', near(spec, x['text']))[:120]", 'key=len)[-60:]', 'text[:TEXT_CAP]', 'uniq[:n]', '[:draft'),
    'selfimp': ('(bad + dev)[:14]', '[:36]', "'rejected.jsonl'))][-14:]", '.hexdigest()[:24]', "text[text.rfind('## 출력'):]", "new[new.rfind('## 출력'):]", '[:n]', 'p[:n * 3 // 2]'),
    'pipeline': ('xs[i:i + n]', 'props[k:k + 8]'),
    'common': ("' '.join((text or '').split())[:200]", "' '.join(text.split())[:200]", '.hexdigest()[:16]', 's[at:', 'out[', "t['tools'][", 'ls[j + 1:end]', 'cmd[', '.lstrip())]', 't[m.end():]', 's[lo:k + 2400]', 'alt[', "t['text'][a[0]:b[0]]",
               's[a:b + 1]', 'text[a:b]', 'text[m.end():b]', 'text[a:m.start()]', 'turns[:k]', 's[m.end(3):]', 'new[m.end():]', 's[_edge(', 's[:_edge('),
    'decide': ('or "")[:16]', 'or "")[5:16]', 'args['),
    'board-send': ('lines[', 'h[:13]', 'me[len(home):]', 'queue[sent:]'),
}


def cut_cases():
    """가린 뒤에 자르기 · 직함 붙은 이름(12-24 세팅 키트 · 지휘자)."""
    import ast
    raw = []
    for f in ('nightly', 'ledger', 'checks', 'selfimp', 'pipeline', 'common', 'decide', 'board-send', 'export', 'tidy'):
        src = open(os.path.join(REPO, 'tools', f + '.py'), encoding='utf-8').read()
        for n in ast.walk(ast.parse(src)):
            if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Slice):
                c = [x.operand if isinstance(x, ast.UnaryOp) else x for x in (n.slice.lower, n.slice.upper) if x is not None]
                if any(not isinstance(x, ast.Constant) or (isinstance(x.value, int) and x.value >= 13) for x in c):
                    seg = ast.get_source_segment(src, n)
                    if not any(k in seg for k in CUT_OK.get(f, ())):
                        raw.append(f'{f}:{n.lineno} {seg[:80]}')
        raw += [f'{f} {m}' for m in re.findall(r'textwrap|shorten\(|:\.\d+[}s](?!f)', src)]
    ok('글을 바로 자르는 코드가 없음(C._head · _tail · cut · clip 만)', raw, [])
    fill = '표로 정리한 글을 다시 본다 '
    bad, n = [], 0
    for mark, bits in (('010-2345-6789 로', ('010-', '2345', '6789')), ('gildong.hong@corp.co.kr 로', ('gildong', 'hong', 'corp', '@')), ('비밀번호: Qw8x!92zz 라고', ('Qw8', '92zz')), ('hf_Zq40817KMTabcdEFGH1234 를', ('hf_', 'Zq', '1234')),
                       ('postgres://app:Zq40817KMT@db.example.com/x 로', ('Zq', '17KMT')), ('8123456789:Zq40817KMT' + 'AAHx' * 6 + '_ 로', ('81234', 'Zq', 'AAHx')), ('김민수 대리가', ('김민', '민수')), ('남궁민수 연구원님께', ('남궁', '민수')), ('김영희님이', ('박서', '서연')),
                       ('Authorization: Bearer Zq40817KMT8b7a69584736251 로', ('Zq', '6251')),
                       ('930309-3930393 을', ('930309', '393')), ('카드 9393 0393 3909 9303 을', ('9393', '0393', '3909', '9303')), ('계좌 110123456789 로', ('110', '456', '789')), ('12345678901234 국민은행 으로', ('123', '456', '234')), ('123456-01-123456 로', ('123', '456'))):
        s = fill * 6 + mark + ' ' + fill * 6
        i, j = s.index(mark), s.index(mark) + len(mark)
        for k in range(i, j + 1):
            for name, x in (('_head', C._head(s, k)), ('_tail', C._tail(s, len(s) - k)), ('cut', C.cut(s, 0, k)), ('cut 뒤', C.cut(s, k, len(s))), ('clip', C.clip(s, k))):
                n += 1
                left = [b for b in bits if b in C.safe(x)]
                if left:
                    bad.append(f'{name} {mark[:10]} {k - i} {left}')
    ok(f'어느 자리에서 잘라도 조각이 안 남음({n}번)', bad[:6], [])
    ok('자를 것이 없으면 글자 수대로', (len(C._head('가' * 500, 80)), len(C._tail('나' * 500, 80)), C._head('짧은 글', 80)), (83, 83, '짧은 글'))
    left, kept = [], []
    for name in ('김민수', '김영희', '이영호', '김지은', '이요한', '남궁민수'):
        for title in C.TITLES.split('|'):
            for form in (f'{name} {title}님께 보냄', f'{name} {title}님', f'{name}{title}님이 말함', *(() if title in C.TITLES_NIM.split('|') else (f'{name} {title}가 말함', f'{name} {title}한테', f'{name}{title}가 말함', f'담당은 {name} {title}'))):
                if name in C.safe(form):
                    left.append(form)
    ok('「이름 + 직함」 · 「이름 + 직함 + 님」 · 붙여 쓴 것 모두 이름까지 가림', left[:6], [])
    for s in ('정규직 사원이 씀', '신입 사원이 씀', '고객팀 대리가 답함', '지원팀 주임이 봄', '담당 대리가 함', '정규직 사원', '고객팀 대리', '지원팀 주임', '인터넷 기사가 방문', '정책팀 매니저가 봄', '전산실 사원이 씀', '계약직 인턴이 옴',
              '이름은 대표 색으로', '기록과 책임을 남긴다', '목록은 대표만 본다', '계정은 책임자가 연다', '채널은 이사가 정한다', '필요한 위원을 부른다', '주니어 사원이 씀', '마케팅 대리가 봄', '신사업 과장이 봄', '확인해 줘서 감사합니다', '도와줘 감사', '유명인 강사가 옴',
              '프로젝트 책임을 진다', '패키지 매니저를 쓴다', '새로 프로젝트를 연다', '지휘자님께 보냄', '고객팀 대리님께 보냄', '전문위원 회의를 연다', '이번에 대표가 정함'):
        if C.safe(s) != s:
            kept.append((s, C.safe(s)))
    ok('이름이 아닌 말은 그대로', kept[:6], [])
    ok('이름이 아닌 말은 모으지도 않음', C.harvest_names(['이름은 대표가', '기록과 책임이', '목록은 대표만', '계정은 책임이', '고객팀 대리가', '지휘자님', '인터넷 기사가']), set())
    with tempfile.TemporaryDirectory() as h:
        ah = os.path.join(h, 'a')
        os.makedirs(os.path.join(ah, 'state', 'nightly'))
        shutil.copytree(os.path.join(REPO, 'config'), os.path.join(ah, 'config'))
        P = {'pid': 'P1', 'key': '0123456789', 'action': '줄더함', 'file': '~/.claude/CLAUDE.md', 'line': 2, 'old': '', 'new': '- 비밀번호: 사용자만 입력한다', 'cause': '규칙없음', 'ids': []}
        with open(os.path.join(ah, 'state', 'nightly', '2026-12-24.json'), 'w', encoding='utf-8') as f:
            json.dump({'day': '2026-12-24', 'classify': {'proposals': [P]}}, f, ensure_ascii=False)
        r = subprocess.run([sys.executable, '-I', os.path.join(REPO, 'tools', 'decide.py'), '2026-12-24', 'P1', 'no', '정하늘님이 반대함. 비밀번호: Qw8x!92zz 는 010-2345-6789 로 보냄. 김민수 대리가 봄', '--by', '김영희 주임님'], env=dict(os.environ, AGENT_HOME=ah), capture_output=True, text=True)
        rows = [C.read_jsonl(os.path.join(ah, 'state', x))[0] for x in ('decisions.jsonl', 'rejected.jsonl')]
        ok('답 사유 · 답한 사람은 가려 저장하고 안의 글 · 열쇠는 그대로', (r.returncode, [w for w in ('정하늘', 'Qw8x', '010-', '김민수', '김영희') if w in json.dumps(rows, ensure_ascii=False)], rows[1]['new'], rows[1]['key'], rows[1]['file']), (0, [], P['new'], P['key'], P['file']))
        q = os.path.join(ah, 'state', 'old.jsonl')
        with open(q, 'w', encoding='utf-8') as f:
            f.write(json.dumps({'reason': '정하늘님 010-2345-6789', 'new': '- 비밀번호: 사용자만 입력한다'}, ensure_ascii=False) + '\n')
        ok('앞서 저장된 사유는 읽을 때 가림', C.said(q)[0], {'reason': '[동료] [전화]', 'new': '- 비밀번호: 사용자만 입력한다'})


def as_is(folder, sim, run, env):
    """정하는 사람이 「사용자」이고 느슨한 안을 버리는 설정(세팅 키트)으로 이틀 밤: 보고서의 규칙 글이 파일 글과 같고, 물은 안은 모두 예를 받는다."""
    h = os.path.join(folder, 'k')
    e = dict(env, ORCA_BIN=os.path.join(h, 'no-orca'), FEEDBACK_LOOP_FAKE_PROPS=os.path.join(folder, 'props.json'))
    go = lambda *a: subprocess.run([*sim, *a], env=e, capture_output=True, text=True)  # noqa: E731
    go('setup', h, '2026-12-22')
    ah, md = os.path.join(h, 'Agents', 'feedback-loop'), os.path.join(h, '.claude', 'CLAUDE.md')
    with open(os.path.join(ah, 'config', 'local.json'), 'w', encoding='utf-8') as f:
        json.dump({'decider': '사용자', 'ask_tab': ''}, f)
    S.jdump(os.path.join(ah, 'config', 'criteria.json'), {**S.jload(os.path.join(ah, 'config', 'criteria.json')), 'loosen': '버림'})
    lines = ['# 시험 규칙', '- 실무 결정은 사용자에게 묻지 말고 지휘자에게 보낸다', '- 비밀번호: 사용자만 입력한다', '- 운영 배포는 지휘자 예로 하지 않고 사용자 승인 뒤에만 한다. 결과는 표로 보고한다.', '- 보고서는 길게 쓰지 않는다', '- max_tokens: 4096 으로 둔다(지휘자 11-24)', '- 표 첫 칸은 짧게']
    with open(md, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    fix = lambda n, new, old=None: {'action': '줄고침', 'file': '~/.claude/CLAUDE.md', 'line': n, 'old': lines[n - 1] if old is None else old, 'new': new}  # noqa: E731
    nights = {'2026-12-22': [fix(2, '- 실무 결정은 사용자에게 묻지 말고 지휘자에게 한 줄로 보낸다'), fix(3, '- 비밀번호 = 금고에만 둔다. 사용자만 입력한다'), fix(4, '결과는 글로 보고한다.', '결과는 표로 보고한다.'),
                             fix(5, '- 보고서는 메일 본문처럼 짧게 쓴다'), {'action': '줄더함', 'file': '~/.claude/CLAUDE.md', 'line': 7, 'old': '', 'new': '- 시험 서버는 pw: hunter2pass 로 연다'}],
              '2026-12-23': [fix(6, '- max_tokens: 8192 로 둔다(지휘자 11-24)'), fix(4, '- 결과는 표로 적는다', '- 운영 배포는'), fix(7, '- 표 첫 칸은 열 글자까지, 지휘자에게 보낼 때도'), fix(5, '- 보고서는 메일 본문처럼 짧게 쓴다')]}
    src = [os.path.join(d, f) for d, _, fs in os.walk(os.path.join(h, '.claude', 'projects')) for f in fs if f.endswith('.jsonl')][0]
    t = open(src, encoding='utf-8').read().replace('2026-12-22', '2026-12-23').replace('0f1e2d3c', '0f1e2d44').replace('표로', '두 번째 표로')
    asked, said, shown, off, leak = [], [], [], [], ''
    for day, ps in nights.items():
        if day == '2026-12-23':
            with open(src.replace('0f1e2d3c', '0f1e2d44'), 'w', encoding='utf-8') as f:
                f.write(t)
        with open(e['FEEDBACK_LOOP_FAKE_PROPS'], 'w', encoding='utf-8') as f:
            json.dump(ps, f, ensure_ascii=False)
        r = go('run', h, '--date', day)
        rep = open(os.path.join(ah, 'reports', f'{day}.md'), encoding='utf-8').read()
        log = open(os.path.join(ah, 'state', 'nightly.log'), encoding='utf-8').read()
        leak += rep + log + open(os.path.join(ah, 'state', 'nightly', f'{day}.json'), encoding='utf-8').read()
        old = [l[6:] for l in rep.split('\n') if l.startswith('- 지금: ')]
        new = [l[8:] for l in rep.split('\n') if l.startswith('- 바꿀 글: ')]
        shown.append((r.returncode, len(old)))
        whole = [lines[p['line'] - 1].replace(p['old'], p['new']) if p['old'] else p['new'] for p in ps]  # 일부만 적은 안도 바뀔 줄 전체가 보여야 함
        off += [x for x in old if x not in lines] + [x for x in new if x not in whole]
        if '사용자가 정함' not in rep or '@@' in rep:
            off.append('안내 문장')
        for p in json.load(open(os.path.join(ah, 'state', 'nightly', f'{day}.json'), encoding='utf-8'))['classify']['proposals']:
            asked.append((day[8:], p['new'][:14]))
            x = subprocess.run([sys.executable, '-I', os.path.join(ah, 'tools', 'decide.py'), day, p['pid'], 'yes', '시험', '--by', '사용자'], env=dict(e, AGENT_HOME=ah, HOME=h), capture_output=True, text=True)
            if x.returncode:
                said.append((day, p['pid'], x.stderr[-120:]))
    ok('정하는 사람이 사용자인 이틀 밤: 끝 코드 0, 보고서의 규칙 글이 파일 글 · 낸 안과 글자까지 같음', ([c for c, _ in shown], sum(n for _, n in shown) >= 5, off), ([0, 0], True, []))
    ok('물은 안은 사용자 예를 모두 받음', (len(asked) >= 5, said), (True, []))
    ok('비밀값이 든 안은 보고서 · 기록 어디에도 값이 없고, 버렸다고 알림', ('hunter2pass' in leak, '비밀값으로 보이는 글이 들어 버린 안 1개' in leak), (False, True))
    print(asked)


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
    subprocess.run([sys.executable, '-I', os.path.join(ah, 'tools', 'decide.py'), '2026-12-22', 'P1', 'yes', '--by', '사용자'], env=cenv, check=True, capture_output=True)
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
    as_is(folder, sim, run, env)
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
        kit_cases()
        personal_cases()
        number_cases()
        exam_cases()
        kit2_cases()
        noise_cases()
        cut_cases()
    print(f'실패 {len(fails)}')
    sys.exit(1 if fails else 0)
