"""시험용 가짜 orca CLI(2026-12-06, Orca 있는 PC 맞대기용). test/sim.py setup --orca 가 가짜 홈 .local/bin/orca 로 이어 둔다.

- 탭 둘(「지휘자 - 알림」 · 「지휘자」)이 Claude 입력 상자 화면이고, 보낸 글은 FAKE_ORCA_LOG(기본 $HOME/sent.log)에 「탭<TAB>글」로 남긴다.
- FAKE_ORCA_NOTAB=1 이면 탭이 없다(Orca 는 있는데 알림 탭을 안 만든 PC).
"""
import json
import os
import sys

a = sys.argv[1:]
tabs = [] if os.environ.get('FAKE_ORCA_NOTAB') else [
    {'handle': 'term_alert0001', 'title': '지휘자 - 알림', 'connected': True, 'lastOutputAt': 2},
    {'handle': 'term_chief0001', 'title': '지휘자', 'connected': True, 'lastOutputAt': 1}]


def name(h):
    return next(t['title'] for t in tabs if t['handle'] == h)


def arg(k):
    return a[a.index(k) + 1]


if a[:2] == ['terminal', 'list']:
    r = {'terminals': tabs}
elif a[:2] == ['terminal', 'read']:
    n = name(arg('--terminal'))
    r = {'terminal': {'lines': ['이전 출력', f'─ {n} ─', '❯', '─' * 40, '  ⏵⏵ bypass permissions on']}}
elif a[:2] == ['terminal', 'send']:
    log = os.environ.get('FAKE_ORCA_LOG') or os.path.join(os.path.expanduser('~'), 'sent.log')
    with open(log, 'a', encoding='utf-8') as f:
        f.write(name(arg('--terminal')) + '\t' + arg('--text') + '\n')
    r = {'send': {'accepted': True}}
else:
    print(json.dumps({'ok': False, 'error': 'unknown'}))
    sys.exit(1)
print(json.dumps({'ok': True, 'result': r}, ensure_ascii=False))
