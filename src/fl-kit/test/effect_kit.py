"""키트 코드로 원본 시험(effect_test.py)을 그대로 돌린다: 코드를 새 폴더에 복사해 설정 세 값만 원본처럼 두고 거기서 돌림.
키트 설정(사용자가 정함 · 버림 · 30일 정리 켬)에서의 동작은 kit_guard_test.py 가 본다.
  python3 -I -B test/effect_kit.py <없는 새 폴더>"""
import json
import os
import shutil
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
to = os.path.abspath(sys.argv[1])
shutil.copytree(REPO, to, ignore=shutil.ignore_patterns('__pycache__', 'state', 'reports'))


def put(name, **kv):
    p = os.path.join(to, 'config', name)
    d = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
    with open(p, 'w', encoding='utf-8') as f:
        json.dump({**d, **kv}, f, ensure_ascii=False, indent=1)


put('criteria.json', loosen='사용자만')
put('default.json', decider='지휘자', tidy=False)
put('local.json', decider='지휘자', ask_tab='지휘자')
sys.exit(subprocess.run([sys.executable, '-X', 'utf8', '-I', '-B', os.path.join(to, 'test', 'effect_test.py'), *sys.argv[2:]]).returncode)
