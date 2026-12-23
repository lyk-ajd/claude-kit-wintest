#!/usr/bin/env python3
"""플러그인 마켓 폴더 만들기: plugin/ 과 묶은 키트 꾸러미를 합쳐 낸다. 올리지는 않는다(git push 없음).
쓰기: python3 -I make-plugin.py <꾸러미.tar.gz> <출력 폴더>
버전은 꾸러미 안 CHANGES.md 맨 위 「N판 수정 M」에서 뽑는다(10판 수정 40 → 10.40.0). 버전 글자가 바뀌어야 받는 쪽이 새로 받는다."""
import hashlib, json, os, re, shutil, sys, tarfile
sys.stdout.reconfigure(encoding='utf-8')   # 윈도우 기본 글자 표로는 한글을 못 찍음
HERE = os.path.dirname(os.path.abspath(__file__))
pack, out = sys.argv[1], os.path.abspath(sys.argv[2])
with tarfile.open(pack) as t:
    n = next(x for x in t.getnames() if re.fullmatch(r'[^/]+/CHANGES\.md', x))
    top = re.search(r'^## (\d+판(?: 수정 \d+)?)', t.extractfile(n).read().decode('utf-8'), re.M).group(1)
m = re.fullmatch(r'(\d+)판(?: 수정 (\d+))?', top)
ver = f'{m[1]}.{m[2] or 0}.0'
dst = os.path.join(out, 'plugins', 'conductor-kit')
if os.path.exists(dst):
    shutil.rmtree(dst)
shutil.copytree(os.path.join(HERE, 'plugin'), dst, ignore=shutil.ignore_patterns('.DS_Store', '__pycache__'))
os.makedirs(os.path.join(dst, 'kit'))
shutil.copyfile(pack, os.path.join(dst, 'kit', 'setup-kit.tar.gz'))
with open(pack, 'rb') as f:
    sha = hashlib.sha256(f.read()).hexdigest()


def wr(p, s):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


wr(os.path.join(dst, 'kit', 'SHA256'), f'{sha}  setup-kit.tar.gz\n')
wr(os.path.join(dst, 'kit', 'VERSION'), top + '\n')
p = os.path.join(dst, '.claude-plugin', 'plugin.json')
with open(p, encoding='utf-8') as f:
    d = json.load(f)
d['version'] = ver
wr(p, json.dumps(d, ensure_ascii=False, indent=2) + '\n')
wr(os.path.join(out, '.claude-plugin', 'marketplace.json'), json.dumps({
    'name': 'conductor-kit', 'owner': {'name': 'conductor-kit'}, 'description': 'Claude 활용 키트 새 버전 받기',
    'plugins': [{'name': 'conductor-kit', 'source': './plugins/conductor-kit', 'description': d['description']}]}, ensure_ascii=False, indent=2) + '\n')
print(f'플러그인 {ver} ({top}) · 꾸러미 {sha[:12]}')
