#!/usr/bin/env python3
"""토큰 훅의 「맥락 비대」 기준 시험: python3 -B tests/ctx-limit.py. 폴더 설정 → 윗 폴더 → 전역 설정 순으로 요약 문턱을 읽는가(가짜 홈)"""
import importlib.util, json, os, sys, tempfile
H = os.path.realpath(tempfile.mkdtemp())
os.environ['HOME'] = os.environ['USERPROFILE'] = H
sys.stdout.reconfigure(encoding='utf-8')
sp = importlib.util.spec_from_file_location('tb', os.environ.get('TOKEN_BUDGET') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'kit', 'global', 'hooks', 'token-budget.py'))
m = importlib.util.module_from_spec(sp)
sp.loader.exec_module(m)
D, bad = 290000, 0


def put(d, v):
    os.makedirs(os.path.join(H, d, '.claude'), exist_ok=True)
    with open(os.path.join(H, d, '.claude', 'settings' + '.json'), 'w') as f:
        json.dump({'autoCompactWindow': v}, f)


def ck(n, got, want):
    global bad
    bad += got != want
    print(('통과 ' if got == want else '실패 ') + n, got)


p = os.path.join(H, 'a', 'b')
os.makedirs(p)
ck('설정이 없으면 기본', m.ctx_lim(p, D), D)
put('', 400000)
ck('전역 설정 40만', m.ctx_lim(p, D), 430000)
ck('홈 밖 폴더도 전역 설정', m.ctx_lim(tempfile.gettempdir(), D), 430000)
put('a', 500000)
ck('윗 폴더 설정이 전역보다 먼저', m.ctx_lim(p, D), 530000)
put('', 200000)
ck('기본보다 작게는 안 내려감', m.ctx_lim(os.path.join(H, 'x'), D), D)
sys.exit(1 if bad else 0)
