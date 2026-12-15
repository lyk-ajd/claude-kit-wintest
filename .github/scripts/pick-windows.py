"""윈도우 시험에서 돌릴 프로젝트를 고른다(ubuntu 에서 돌아 윈도우 분을 쓰지 않음).
후보: src/<이름>/test/ci.ps1 (원본 세션이 보낸 개발본) 과 키트 꾸러미 안 conductor-kit/projects/<이름>/test/ci.ps1. 같은 이름이면 src 가 앞선다.
고르기: 가지가 wintest-<이름> 이면 src/<이름> 하나만(원본 세션이 스스로 돌리는 가지). 손으로 돌릴 때 ONLY 가 all 이면 모두, 쉼표 목록이면 그것만. push 면 바뀐 곳만(꾸러미 · 이 워크플로가 바뀌면 꾸러미 쪽 모두, src/<이름>/ 이 바뀌면 그 이름).
묶음 나누기: ci.ps1 에 「# ci-part <이름>: <경로 …>」 줄이 있는 프로젝트는 ci.ps1 이 -Part main · <이름> 을 받는다(이름은 영소문자 · 숫자 · -, 봇은 ocr).
  main 은 늘 돌고, <이름> 잡(오래 걸리는 언어 팩 깔기 · 모델 받기 같은 것)은 다른 잡으로 나란히 돌되 아래일 때만 돈다:
  손으로 돌리며 PART=always(옛 이름 OCR=always 도), push 인데 앞 커밋이 없음(가지 첫 push), 그 줄의 경로나 .github/ 가 바뀜, 꾸러미 쪽 프로젝트인데 꾸러미가 바뀜.
GITHUB_OUTPUT 에 matrix(JSON, 항목마다 name · root · part) 와 any(true/false) 를 쓴다."""
import json, os, re, subprocess, sys

for _s in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

KIT = 'public/kit/10/setup-kit.tar.gz'
cand = {}
if os.path.isfile(KIT):
    names = subprocess.run(['tar', '-tzf', KIT], capture_output=True, text=True, encoding='utf-8', check=True).stdout.split('\n')
    for n in names:
        m = re.fullmatch(r'conductor-kit/projects/([^/]+)/test/ci\.ps1', n.strip())
        if m:
            cand[m.group(1)] = 'kit'
if os.path.isdir('src'):
    for d in sorted(os.listdir('src')):
        if os.path.isfile(os.path.join('src', d, 'test', 'ci.ps1')):
            cand[d] = 'src'

only = (os.environ.get('ONLY') or '').strip()
before = (os.environ.get('BEFORE') or '').strip()
ref = (os.environ.get('REF') or '').strip()
event = (os.environ.get('EVENT') or '').strip()
part_in = (os.environ.get('PART') or os.environ.get('OCR') or '').strip()

changed = None
if before and set(before) != {'0'}:
    r = subprocess.run(['git', 'diff', '--name-only', before, 'HEAD'], capture_output=True, text=True, encoding='utf-8')
    if r.returncode == 0:
        changed = [x for x in r.stdout.split('\n') if x]

pick = set()
if ref.startswith('wintest-') and not (only and only != 'all'):
    own = ref[len('wintest-'):]
    pick = {own} if cand.get(own) == 'src' else set()
    if not pick:
        print('가지', ref, '에 맞는 src/' + own + '/test/ci.ps1 이 없음', file=sys.stderr)
elif only == 'all':
    pick = set(cand)
elif only:
    pick = {x.strip() for x in only.split(',') if x.strip()} & set(cand)
else:
    if changed is None:
        pick = set(cand)
    else:
        for c in changed:
            if c.startswith('public/kit/') or c.startswith('.github/'):
                pick |= {k for k, v in cand.items() if v == 'kit'}
            m = re.match(r'src/([^/]+)/', c)
            if m and m.group(1) in cand:
                pick.add(m.group(1))
        if any(c.startswith('.github/') for c in changed):
            pick |= set(cand)


def ci_text(name):
    if cand[name] == 'src':
        with open(os.path.join('src', name, 'test', 'ci.ps1'), encoding='utf-8-sig', errors='replace') as f:
            return f.read()
    r = subprocess.run(['tar', '-xOzf', KIT, f'conductor-kit/projects/{name}/test/ci.ps1'], capture_output=True, text=True, encoding='utf-8', errors='replace')
    return r.stdout if r.returncode == 0 else ''


def part_of(name):
    m = re.search(r'^# ci-part ([a-z0-9-]+):(.*)$', ci_text(name), re.M)
    return (m.group(1), m.group(2).split()) if m and m.group(1) != 'main' else (None, None)


def part_due(name, paths):
    if event == 'workflow_dispatch':
        return part_in == 'always'
    if changed is None:
        return True
    if any(c.startswith('.github/') for c in changed):
        return True
    if cand[name] == 'kit':
        return any(c.startswith('public/kit/') for c in changed)
    pre = f'src/{name}/'
    return any(c.startswith(pre) and (c[len(pre):] in paths or any(c[len(pre):].startswith(p.rstrip('/') + '/') for p in paths)) for c in changed)


inc = []
for k in sorted(pick):
    pn, paths = part_of(k)
    if pn is None:
        inc.append({'name': k, 'root': cand[k], 'part': ''})
        continue
    inc.append({'name': k, 'root': cand[k], 'part': 'main'})
    if part_due(k, paths):
        inc.append({'name': k, 'root': cand[k], 'part': pn})
print('후보:', cand, '고름:', [(i['name'], i['part']) for i in inc], '바뀐 파일:', '모름' if changed is None else len(changed), file=sys.stderr)
print('matrix=' + json.dumps({'include': inc}, ensure_ascii=False))
print('any=' + ('true' if inc else 'false'))
