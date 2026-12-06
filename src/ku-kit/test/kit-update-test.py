#!/usr/bin/env python3
"""새 판 올리기 시험: 가짜 설치에 사람이 고친 것(커스텀)을 넣고 kit-update.py 를 돌려, 겹친 항목에서만 물음이 나오고
안 겹친 것은 그냥 들어가는지 숫자로 본다. 맥 · 윈도우 같은 파일로 돈다(윈도우는 GitHub Actions 에서 ci.ps1 이 부름).
  python3 -B -I tests/kit-update-test.py [<키트 폴더>]     (기본: 이 저장소의 kit/)
가짜 홈(HOME · USERPROFILE)과 --root 로 임시 폴더 안에서만 쓴다. 끝에 「합계 통과 N · 실패 M」.
겪는 것: ① 옛 판 폴더가 기준(설치 기록 없는 기존 사용자) ② 답을 넣어 적용 → 설치 기록 → 같은 판을 다시 견주면 물음 0
  ③ 기록도 옛 판도 없고 키트 기록(해시)만 ④ 기록이 있는 맥에 다음 판 ⑤ 줄 끝을 CRLF 로 바꿔 저장한 파일 ⑥ 진짜 키트 지도로 설치 기록 → 다시 견줌
  ⑦ 잘못 쓰기 막기: 옛 판이 새 판과 같음 · 잘못된 답 · 답 파일 없음 · 첫 업데이트에서 답 없이 둔 물음 · 자리 값 일부만 줌
  ⑧ detect: 컴퓨터 · 깔린 판(기록 → 옛 판 폴더 → 키트 기록으로 파일 맞춤) · 깔린 묶음 · 새로 생긴 묶음을 스스로 찾고 그 값으로 plan
"""
import json, os, shutil, subprocess, sys, tempfile, hashlib

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(REPO, 'kit')
TOOL = os.path.join(KIT, 'global', 'kit-update.py')
T = tempfile.mkdtemp(prefix='kit-update-test-')
HOME = os.path.join(T, 'home')
os.makedirs(HOME)
ENV = dict(os.environ, HOME=HOME, USERPROFILE=HOME, PYTHONIOENCODING='utf-8')
RES = []


def check(name, ok, note=''):
    RES.append(bool(ok))
    print(('통과' if ok else '실패') + ' | ' + name + (' | ' + str(note) if note else ''), flush=True)


def wr(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f:
        f.write(data if isinstance(data, bytes) else data.encode('utf-8'))


def rd(p):
    with open(p, 'rb') as f:
        return f.read()


def run(*args):
    p = subprocess.run([sys.executable, '-B', '-I', TOOL, *args, '--root', T], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=ENV, stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout + p.stderr


def lines(n, tag='', edits=None):
    out = []
    for i in range(1, n + 1):
        out.append((edits or {}).get(i, 'line %d %s' % (i, tag)))
    return '\n'.join(out) + '\n'


def plan_kinds(path):
    with open(path, encoding='utf-8') as f:
        p = json.load(f)
    by = {}
    for x in p['files']:
        by[os.path.basename(x['dest'])] = x
    return p, by


def norm_sha(b):
    if b.startswith(b'\xef\xbb\xbf'):
        b = b[3:]
    return hashlib.sha256(b.replace(b'\r\n', b'\n')).hexdigest()


# ── 가짜 키트 두 판(옛 · 새) ─────────────────────────────────────────────
OLD = os.path.join(T, 'kit-old')
NEW = os.path.join(T, 'kit-new')
MAP = {'entries': [
    {'item': 'global', 'kit': 'global/hooks/', 'dest': '~/.claude/hooks/'},
    {'item': 'global', 'kit': 'global/tools/', 'dest': '~/.claude/tools/'},
    {'item': 'global', 'kit': 'global/CLAUDE.md.template', 'made': 'CLAUDE.md', 'dest': '~/.claude/CLAUDE.md'},
    {'item': 'conductor', 'kit': 'conductor/.claude/conductor/', 'dest': '$CONDUCTOR/.claude/conductor/', 'optional': ['opt.py']},
    {'item': 'conductor', 'kit': 'conductor/docs/', 'dest': '$CONDUCTOR/docs/'},
]}
BIN_OLD = b'\x00\x01old-binary\x00'
BIN_NEW = b'\x00\x01new-binary\x00'
for k, tag in ((OLD, 'v1'), (NEW, 'v2')):
    v2 = k == NEW
    wr(os.path.join(k, 'CHANGES.md'), '# 판마다\n\n## 시험 %s (%s)\n' % (tag, '2026-12-05' if v2 else '2026-12-01'))
    wr(os.path.join(k, 'update-map.json'), json.dumps(MAP))
    wr(os.path.join(k, 'global/hooks/a.mjs'), lines(20, edits={2: 'kit fix A'} if v2 else None))     # 안 고침 → 새 판
    wr(os.path.join(k, 'global/hooks/b.mjs'), lines(20, edits={2: 'kit fix B'} if v2 else None))     # 다른 곳 고침 → 합침
    wr(os.path.join(k, 'global/hooks/c.mjs'), lines(20, edits={2: 'kit fix C'} if v2 else None))     # 같은 곳 고침 → 물음
    wr(os.path.join(k, 'global/hooks/c2.mjs'), lines(20, edits={5: 'kit fix C2'} if v2 else None))   # 같은 곳 고침 → 물음
    wr(os.path.join(k, 'global/hooks/l.bin'), BIN_NEW if v2 else BIN_OLD)                            # 이진 고침 → 물음
    wr(os.path.join(k, 'global/tools/d.py'), lines(10))                                              # 키트 안 바뀜, 사람 고침 → 그대로
    wr(os.path.join(k, 'global/tools/e.py'), lines(10, 'e'))                                         # 둘 다 안 바뀜
    wr(os.path.join(k, 'conductor/.claude/conductor/x.py'), lines(8, edits={1: 'kit fix X'} if v2 else None))  # 사람이 지움
    wr(os.path.join(k, 'conductor/.claude/conductor/opt.py'), lines(5, 'opt'))                       # 선택 파일, 안 깖
    wr(os.path.join(k, 'conductor/docs/j.md'), lines(12, edits={3: 'kit fix J'} if v2 else None))    # 사람이 CRLF 로만 저장
    wr(os.path.join(k, 'global/CLAUDE.md.template'), 'template ' + tag + '\n')
    if v2:
        wr(os.path.join(k, 'global/tools/f.py'), lines(4, 'f'))                                      # 새 파일
    else:
        wr(os.path.join(k, 'global/hooks/m.mjs'), lines(3, 'm'))                                     # 새 판에서 빠짐
# 채워 만드는 파일(전역 CLAUDE.md): 옛 판 · 새 판으로 채운 모습
MADE_OLD, MADE_NEW = os.path.join(T, 'made-old'), os.path.join(T, 'made-new')
wr(os.path.join(MADE_OLD, 'CLAUDE.md'), lines(30, 'rule'))
wr(os.path.join(MADE_NEW, 'CLAUDE.md'), lines(30, 'rule', edits={28: 'new kit rule 28'}))

# ── 옛 판을 가짜 홈에 깔고 사람이 고친다 ─────────────────────────────────
CL = os.path.join(HOME, '.claude')
COND = os.path.join(HOME, 'orca', 'projects', 'my-agents')
for rel in ('a.mjs', 'b.mjs', 'c.mjs', 'c2.mjs', 'l.bin', 'm.mjs'):
    wr(os.path.join(CL, 'hooks', rel), rd(os.path.join(OLD, 'global/hooks', rel)))
for rel in ('d.py', 'e.py'):
    wr(os.path.join(CL, 'tools', rel), rd(os.path.join(OLD, 'global/tools', rel)))
wr(os.path.join(COND, '.claude/conductor/x.py'), rd(os.path.join(OLD, 'conductor/.claude/conductor/x.py')))
wr(os.path.join(COND, 'docs/j.md'), rd(os.path.join(OLD, 'conductor/docs/j.md')))
wr(os.path.join(CL, 'CLAUDE.md'), rd(os.path.join(MADE_OLD, 'CLAUDE.md')))
# 사람이 고친 것
wr(os.path.join(CL, 'hooks/b.mjs'), lines(20, edits={15: 'my edit B'}))
wr(os.path.join(CL, 'hooks/c.mjs'), lines(20, edits={2: 'my edit C'}))
wr(os.path.join(CL, 'hooks/c2.mjs'), lines(20, edits={5: 'my edit C2', 6: 'my edit C2b'}))
wr(os.path.join(CL, 'hooks/l.bin'), b'\x00\x01my-binary\x00')
wr(os.path.join(CL, 'tools/d.py'), lines(10, edits={4: 'my edit D'}))
os.remove(os.path.join(COND, '.claude/conductor/x.py'))
wr(os.path.join(COND, 'docs/j.md'), rd(os.path.join(OLD, 'conductor/docs/j.md')).replace(b'\n', b'\r\n'))
wr(os.path.join(CL, 'CLAUDE.md'), lines(30, 'rule', edits={3: 'my rule 3'}))
SNAP_CUSTOM = {p: rd(p) for p in (os.path.join(CL, 'hooks/b.mjs'), os.path.join(CL, 'hooks/c.mjs'), os.path.join(CL, 'tools/d.py'), os.path.join(CL, 'CLAUDE.md'))}
VAR = ['--var', 'CONDUCTOR=' + COND]
REC = os.path.join(HOME, '.conductor-kit', 'installed.json')

# ① 옛 판 폴더가 기준(기록 없음)
P1 = os.path.join(T, 'plan1.json')
rc, o = run('plan', '--kit', NEW, '--old', OLD, '--made-new', MADE_NEW, '--made-base', MADE_OLD, '--out', P1, *VAR)
check('① plan 이 돎(옛 판 폴더가 기준)', rc == 0, o.strip().splitlines()[0] if o.strip() else o)
p1, by = plan_kinds(P1)
want = {'a.mjs': 'update', 'b.mjs': 'merge', 'c.mjs': 'ask', 'c2.mjs': 'ask', 'l.bin': 'ask', 'd.py': 'keep', 'e.py': 'same',
        'f.py': 'new', 'x.py': 'absent', 'opt.py': 'optional', 'j.md': 'update', 'CLAUDE.md': 'merge', 'm.mjs': 'gone'}
bad = {k: by.get(k, {}).get('kind') for k, v in want.items() if by.get(k, {}).get('kind') != v}
check('① 파일마다 가르기가 맞음(13개)', not bad, bad or '')
asks = sorted(k for k, x in by.items() if x['kind'] == 'ask')
check('① 겹친 것만 물음: 같은 곳을 고친 둘 · 이진 하나(3개)', asks == ['c.mjs', 'c2.mjs', 'l.bin'], asks)
auto = sorted(k for k, x in by.items() if x['kind'] in ('new', 'update', 'history', 'merge'))
check('① 안 겹친 것은 묻지 않고 넣을 것으로(5개: 안 고침 2 · 합침 2 · 새 파일 1)', auto == ['CLAUDE.md', 'a.mjs', 'b.mjs', 'f.py', 'j.md'], auto)
check('① 물음 까닭 · 추천: 겹침은 합치기, 이진은 그대로 두기', by['c.mjs'].get('why') == 'conflict' and by['c.mjs'].get('rec') == 'merge'
      and by['l.bin'].get('why') == 'binary' and by['l.bin'].get('rec') == 'keep', (by['c.mjs'].get('why'), by['l.bin'].get('why')))
check('① plan 은 아무것도 쓰지 않음(고친 파일 그대로)', all(rd(p) == b for p, b in SNAP_CUSTOM.items()) and not os.path.exists(REC))
rc, o = run('show', P1)
check('① show 가 물을 것 3개와 추천을 보임', rc == 0 and '물을 것 3개' in o and '추천 합치기' in o, o.count('\n'))

# 답: c 는 합치기(Claude 가 쓴 파일), c2 는 그대로, l 은 새 것으로
MC = os.path.join(T, 'merged-c.mjs')
wr(MC, lines(20, edits={2: 'kit fix C + my edit C'}))
ANS = os.path.join(T, 'answers.json')
wr(ANS, json.dumps({os.path.join(CL, 'hooks', 'c.mjs'): 'merge:' + MC, os.path.join(CL, 'hooks', 'c2.mjs'): 'keep',
                    os.path.join(CL, 'hooks', 'l.bin'): 'new'}))
BK = os.path.join(T, 'backup1')
rc, o = run('apply', P1, '--backup', BK, '--answers', ANS)
check('② apply 가 돎', rc == 0, o.strip().splitlines()[0] if o.strip() else o)
b = rd(os.path.join(CL, 'hooks/b.mjs')).decode()
check('② 합침: 사람 줄과 키트 줄이 둘 다 있음(b.mjs)', 'my edit B' in b and 'kit fix B' in b)
cm = rd(os.path.join(CL, 'CLAUDE.md')).decode()
check('② 채워 만든 파일도 합침: 사람 규칙 줄 + 새 판 규칙 줄(CLAUDE.md)', 'my rule 3' in cm and 'new kit rule 28' in cm)
check('② 안 고친 파일은 새 판과 같아짐(a.mjs)', rd(os.path.join(CL, 'hooks/a.mjs')) == rd(os.path.join(NEW, 'global/hooks/a.mjs')))
check('② CRLF 로만 저장한 파일은 안 고친 것으로 보고 새 판으로(j.md)', rd(os.path.join(COND, 'docs/j.md')) == rd(os.path.join(NEW, 'conductor/docs/j.md')))
check('② 새 파일이 들어옴(f.py), 선택 파일 · 지운 파일은 안 들어옴(opt.py · x.py)', os.path.isfile(os.path.join(CL, 'tools/f.py'))
      and not os.path.exists(os.path.join(COND, '.claude/conductor/opt.py')) and not os.path.exists(os.path.join(COND, '.claude/conductor/x.py')))
check('② 키트가 안 바꾼 고친 파일은 그대로(d.py)', rd(os.path.join(CL, 'tools/d.py')) == SNAP_CUSTOM[os.path.join(CL, 'tools/d.py')])
check('② 답대로: 합치기는 Claude 가 쓴 글, 그대로 두기는 사람 것, 새 것으로는 새 판', rd(os.path.join(CL, 'hooks/c.mjs')) == rd(MC)
      and b'my edit C2' in rd(os.path.join(CL, 'hooks/c2.mjs')) and rd(os.path.join(CL, 'hooks/l.bin')) == BIN_NEW)
check('② 새 판에서 빠진 파일은 지우지 않음(m.mjs)', os.path.isfile(os.path.join(CL, 'hooks/m.mjs')))
rc, o = run('written', '--under', COND)
check('② written: 지휘자 프로젝트 안에 쓴 파일만 상대 경로로(docs/j.md 하나)', rc == 0 and o.split() == ['docs/j.md'], o.strip())
_pb = subprocess.run([sys.executable, '-B', '-I', TOOL, 'written', '--under', COND, '--root', T], capture_output=True, env=ENV, stdin=subprocess.DEVNULL)
check('② written: 출력 바이트가 경로와 \\n 뿐(윈도우에서도 \\r 없음)', _pb.returncode == 0 and _pb.stdout == b'docs/j.md\n', repr(_pb.stdout[:60]))
bkb = os.path.join(BK, 'files', 'home', '.claude', 'hooks', 'b.mjs')
check('② 바꾸기 전 파일이 백업에 그대로(b.mjs · c.mjs · CLAUDE.md)', os.path.isfile(bkb) and rd(bkb) == SNAP_CUSTOM[os.path.join(CL, 'hooks/b.mjs')]
      and rd(os.path.join(BK, 'files', 'home', '.claude', 'CLAUDE.md')) == SNAP_CUSTOM[os.path.join(CL, 'CLAUDE.md')])
rec = json.load(open(REC, encoding='utf-8'))
check('② 설치 기록: 판 날짜 · 파일 해시 · 기준 사본', rec.get('date') == '2026-12-05' and len(rec['files']) >= 10
      and all(os.path.isfile(os.path.join(HOME, '.conductor-kit', 'base', e['base'])) for e in rec['files'].values() if e.get('base')),
      '파일 %d개' % len(rec['files']))

P2 = os.path.join(T, 'plan2.json')
rc, o = run('plan', '--kit', NEW, '--made-new', MADE_NEW, '--out', P2)
p2, by2 = plan_kinds(P2)
asks2 = [k for k, x in by2.items() if x['kind'] == 'ask']
check('② 같은 판을 다시 견주면 물음 0(기록이 기준, 고른 답이 남음)', rc == 0 and not asks2 and p2['had_record'], asks2 or {k: x['kind'] for k, x in by2.items()})
check('② 다시 견줘도 넣을 것 0', not [k for k, x in by2.items() if x['kind'] in ('new', 'update', 'history', 'merge')],
      {k: x['kind'] for k, x in by2.items() if x['kind'] in ('new', 'update', 'history', 'merge')})

# ③ 기록도 옛 판도 없는 기존 사용자: 키트 기록(해시)만
HOME3 = os.path.join(T, 'home3')
shutil.copytree(os.path.join(T, 'home'), HOME3, ignore=shutil.ignore_patterns('.conductor-kit'))
# 옛 판 설치 + 고침 상태로 되돌린다
for rel in ('a.mjs', 'b.mjs', 'c.mjs', 'l.bin'):   # 바꾸기 전 모습(백업)으로. c2.mjs 는 그대로 두기로 해 고친 채 남아 있음
    wr(os.path.join(HOME3, '.claude', 'hooks', rel), rd(os.path.join(BK, 'files', 'home', '.claude', 'hooks', rel)))
wr(os.path.join(HOME3, '.claude', 'CLAUDE.md'), SNAP_CUSTOM[os.path.join(CL, 'CLAUDE.md')])
wr(os.path.join(HOME3, 'orca/projects/my-agents/docs/j.md'), rd(os.path.join(OLD, 'conductor/docs/j.md')).replace(b'\n', b'\r\n'))
os.remove(os.path.join(HOME3, '.claude', 'tools', 'f.py'))
NEW3 = os.path.join(T, 'kit-new3')
shutil.copytree(NEW, NEW3)
with open(os.path.join(NEW3, 'kit-history.tsv'), 'w', encoding='utf-8') as f:
    seen = set()
    for k, day in ((OLD, '2026-12-01'), (NEW, '2026-12-05')):
        for d, _, fs in os.walk(k):
            for n in fs:
                if n in ('update-map.json', 'CHANGES.md', 'kit-history.tsv'):
                    continue
                full = os.path.join(d, n)
                key = (norm_sha(rd(full)), os.path.relpath(full, k).replace(os.sep, '/'))
                if key not in seen:
                    seen.add(key)
                    f.write('%s\t%s\t%s\n' % (key[0], key[1], day))
ENV3 = dict(ENV, HOME=HOME3, USERPROFILE=HOME3)
P3 = os.path.join(T, 'plan3.json')
p = subprocess.run([sys.executable, '-B', '-I', TOOL, 'plan', '--kit', NEW3, '--made-new', MADE_NEW, '--out', P3, '--since', '2026-12-03',
                    '--var', 'CONDUCTOR=' + os.path.join(HOME3, 'orca/projects/my-agents'), '--root', T],
                   capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV3, stdin=subprocess.DEVNULL)
p3, by3 = plan_kinds(P3)
want3 = {'a.mjs': 'history', 'j.md': 'history', 'd.py': 'keep', 'e.py': 'same', 'f.py': 'new', 'x.py': 'absent',
         'b.mjs': 'ask', 'c.mjs': 'ask', 'c2.mjs': 'ask', 'l.bin': 'ask', 'CLAUDE.md': 'ask'}
bad3 = {k: by3.get(k, {}).get('kind') for k, v in want3.items() if by3.get(k, {}).get('kind') != v}
check('③ 키트 기록 · 깐 날만: 안 고친 옛 판 파일(CRLF 포함)은 새 판으로, 한 번도 안 바뀐 파일의 고침은 그대로, 깐 뒤 생긴 파일만 새로', p.returncode == 0 and not bad3, bad3 or p.stderr[-300:])
asks3 = sorted(k for k, x in by3.items() if x['kind'] == 'ask')
check('③ 고친 파일은 기준이 없어 물음(5개, 추천 합치기 · 이진은 그대로 두기)', asks3 == ['CLAUDE.md', 'b.mjs', 'c.mjs', 'c2.mjs', 'l.bin']
      and by3['b.mjs'].get('why') == 'nobase' and by3['b.mjs'].get('rec') == 'merge', asks3)

p = subprocess.run([sys.executable, '-B', '-I', TOOL, 'plan', '--kit', NEW3, '--made-new', MADE_NEW, '--out', P3,
                    '--var', 'CONDUCTOR=' + os.path.join(HOME3, 'orca/projects/my-agents'), '--root', T],
                   capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV3, stdin=subprocess.DEVNULL)
p3b, by3b = plan_kinds(P3)
check('③ 깐 날을 모르면 없는 파일은 넣는 쪽(x.py · f.py 새 파일), 물음 수는 같음', by3b['x.py']['kind'] == 'new' and by3b['f.py']['kind'] == 'new'
      and sorted(k for k, x in by3b.items() if x['kind'] == 'ask') == asks3, {k: by3b[k]['kind'] for k in ('x.py', 'f.py')})

# ⑧ detect: 날짜 · 컴퓨터를 사람이 고르지 않고 스스로 찾기(설치 기록 · 옛 판 폴더 · 키트 기록 순)
NEW8 = os.path.join(T, 'kit-new8')
shutil.copytree(NEW3, NEW8)
MAP8 = dict(MAP, entries=MAP['entries'] + [
    {'item': 'research', 'kit': 'projects/research/', 'dest': '$RESEARCH/'},
    {'item': 'newbot', 'kit': 'projects/newbot/', 'dest': '$NEWBOT/'},
    {'item': 'oldapp', 'kit': 'projects/oldapp/', 'dest': '$OLDAPP/'},
    {'item': 'otheros', 'kit': 'projects/otheros/', 'dest': '$OTHEROS/', 'os': 'mac' if os.name == 'nt' else 'win'},
    {'item': 'skills', 'kit': 'skills/', 'dest': '$SKILLS/'},
    {'item': 'app-installer', 'kit': 'skills/skills/ap/', 'dest': '$SKILLS/skills/ap/', 'mark': '~/.claude/skills/ap'},
    {'item': 'sameday', 'kit': 'projects/sameday/', 'dest': '$SAMEDAY/'},
    {'item': 'fresh', 'kit': 'projects/fresh/', 'dest': '$FRESH/'},   # 이번 판에 처음 넣어 키트 기록에 아직 없는 묶음(기록은 커밋 뒤에 생김)
    {'item': 'feedback-loop', 'kit': 'projects/feedback-loop/', 'dest': '$FEEDBACK/'},   # 깐 뒤 새로 생긴 필수 묶음(묻지 않고 깖)
], defaults={'RESEARCH': '~/orca/projects/research', 'NEWBOT': '~/orca/projects/newbot', 'OLDAPP': '~/orca/projects/oldapp',
             'OTHEROS': '~/orca/projects/otheros', 'SKILLS': '~/dev/my-claude-skills', 'SAMEDAY': '~/orca/projects/sameday'})
wr(os.path.join(NEW8, 'update-map.json'), json.dumps(MAP8))
EXTRA8 = (('projects/research/r.py', lines(6, 'r'), '2026-12-01'), ('projects/research/r2.py', lines(6, 'r2'), '2026-12-03'),
          ('projects/newbot/n.py', lines(6, 'n'), '2026-12-05'), ('projects/oldapp/o.py', lines(6, 'o'), '2026-11-30'),
          ('projects/otheros/w.py', lines(6, 'w'), '2026-12-05'), ('skills/skills/doc/x.md', lines(6, 'x'), '2026-11-30'),
          ('skills/skills/ap/a.md', lines(6, 'ap'), '2026-11-30'), ('projects/sameday/s.py', lines(6, 's'), '2026-12-01'),
          ('projects/feedback-loop/fl.py', lines(6, 'fl'), '2026-12-03'))
with open(os.path.join(NEW8, 'kit-history.tsv'), 'a', encoding='utf-8') as f:
    for rel, body, day in EXTRA8:
        wr(os.path.join(NEW8, rel), body)
        f.write('%s\t%s\t%s\n' % (norm_sha(body.encode()), rel, day))
wr(os.path.join(NEW8, 'projects/fresh/fr.py'), lines(6, 'fresh'))   # 키트 기록에 안 적음
COND3 = os.path.join(HOME3, 'orca', 'projects', 'my-agents')
wr(os.path.join(HOME3, 'orca', 'projects', 'research', 'r.py'), lines(6, 'r'))
wr(os.path.join(HOME3, 'orca', 'projects', 'otheros', 'w.py'), lines(6, 'w'))   # 다른 컴퓨터용 줄의 자리에 파일이 있어도 깔린 것으로 안 봄
wr(os.path.join(HOME3, 'orca', 'projects', 'oldapp', 'o.py'), lines(6, 'someone else'))   # 기본 자리에 이름만 같은 남의 폴더(내용이 키트와 다름)
if os.name == 'nt':   # 윈도우: Git Bash 꼴(/c/…)로 적힌 지휘자 자리도 읽음
    _d, _rest = os.path.splitdrive(COND3)
    wr(os.path.join(HOME3, '.claude', 'conductor-project'), '/' + _d[0].lower() + _rest.replace('\\', '/') + '\n')
else:
    wr(os.path.join(HOME3, '.claude', 'conductor-project'), COND3 + '\n')
D8 = os.path.join(T, 'detect8.json')


def detect(env, *extra):
    q = subprocess.run([sys.executable, '-B', '-I', TOOL, 'detect', '--kit', NEW8, '--out', D8, *extra, '--root', T], capture_output=True,
                       text=True, encoding='utf-8', errors='replace', env=env, stdin=subprocess.DEVNULL)
    r = json.load(open(D8, encoding='utf-8')) if q.returncode == 0 and os.path.isfile(D8) else {}
    if os.path.isfile(D8):
        os.remove(D8)
    return q.returncode, q.stdout + q.stderr, r


rc, o, d8 = detect(ENV3)
want_os = 'win' if os.name == 'nt' else ('mac' if sys.platform == 'darwin' else 'linux')
check('⑧ 설치 기록 · 옛 판 폴더가 없는 옛 판 사용자: 깔린 파일을 키트 옛 판들과 맞춰 깐 날을 찾음(12-01, 다음 판 12-05 전)',
      rc == 0 and d8.get('base') == 'history' and d8.get('installed_date') == '2026-12-01' and d8.get('range') == ['2026-12-01', '2026-12-05'],
      (d8.get('base'), d8.get('installed_date'), d8.get('range'), o.strip()[-200:]))
check('⑧ 컴퓨터 종류를 스스로 봄', d8.get('os') == want_os, d8.get('os'))
check('⑧ 고친 파일은 판 찾기에서 빠짐(맞음 < 견줌)', d8.get('checked', 0) > d8.get('matched', 0) > 0, (d8.get('checked'), d8.get('matched')))
check('⑧ 지휘자 자리(conductor-project 첫 줄) · 기본 자리(폴더 있을 때만)를 스스로 찾음',
      d8.get('found_vars', {}).get('CONDUCTOR') == COND3 and os.path.normcase(d8.get('found_vars', {}).get('RESEARCH', '')) ==
      os.path.normcase(os.path.join(HOME3, 'orca', 'projects', 'research')) and 'NEWBOT' not in d8.get('found_vars', {}), d8.get('found_vars'))
check('⑧ 깔린 묶음은 올리고, 깐 뒤 새로 생긴 묶음(깐 날과 같은 날 나온 것 · 키트 기록에 아직 없는 것 포함)만 따로(묻기용), 전부터 있던 안 깐 묶음은 그대로',
      d8.get('installed_items') == ['global', 'conductor', 'research'] and [x['item'] for x in d8.get('new_items', [])] == ['newbot', 'sameday', 'fresh']
      and [x['item'] for x in d8.get('other_items', [])] == ['oldapp', 'skills', 'app-installer'], (d8.get('installed_items'), d8.get('new_items'), d8.get('other_items')))
check('⑧ 깐 뒤 새로 생긴 필수 묶음(피드백 루프)은 묻는 줄이 아니라 필수 줄로 따로(묻지 않고 처음 깔기)',
      [x['item'] for x in d8.get('must_items', [])] == ['feedback-loop'] and '깐 뒤 새로 생긴 필수 묶음' in o
      and 'feedback-loop' not in [x['item'] for x in d8.get('new_items', [])], (d8.get('must_items'), d8.get('new_items')))
check('⑧ 기본 자리에 이름만 같은 남의 폴더(내용이 키트와 다름)는 깔린 것으로 안 봄', 'oldapp' not in d8.get('installed_items', []), d8.get('installed_items'))
check('⑧ 다른 컴퓨터용 줄(os)은 깔린 · 새로 생긴 · 안 깐 묶음 어디에도 안 나옴', all('otheros' not in [x if isinstance(x, str) else x['item'] for x in d8.get(k, [])]
      for k in ('installed_items', 'new_items', 'other_items')), d8.get('installed_items'))
check('⑧ 묶음마다 깐 날(키트 기록으로 찾음)', d8.get('since_items') == {'global': '2026-12-01', 'conductor': '2026-12-01', 'research': '2026-12-01'},
      d8.get('since_items'))
check('⑧ plan 에 줄 값: --only 깔린 묶음 · --since 찾은 깐 날 · --var 찾은 자리',
      d8.get('plan_args', [])[:4] == ['--only', 'global,conductor,research', '--since', '2026-12-01'] and any(x.startswith('CONDUCTOR=') for x in d8.get('plan_args', [])),
      d8.get('plan_args'))
P8D = os.path.join(T, 'plan8d.json')
q = subprocess.run([sys.executable, '-B', '-I', TOOL, 'plan', '--kit', NEW8, '--made-new', MADE_NEW, '--out', P8D, *d8.get('plan_args', []), '--root', T],
                   capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV3, stdin=subprocess.DEVNULL)
p8, by8 = plan_kinds(P8D) if os.path.isfile(P8D) else ({'files': [], 'skipped_entries': []}, {})
asks8 = sorted(k for k, x in by8.items() if x['kind'] == 'ask')
check('⑧ 찾은 값 그대로 plan: 안 고친 옛 판은 새 판으로 · 깐 뒤 생긴 파일은 새로 · 묻는 것은 고친 파일만(③과 같음) · 새 묶음은 손대지 않음',
      q.returncode == 0 and by8.get('a.mjs', {}).get('kind') == 'history' and by8.get('f.py', {}).get('kind') == 'new' and by8.get('r.py', {}).get('kind') == 'same'
      and by8.get('r2.py', {}).get('kind') == 'new'
      and asks8 == asks3 and 'n.py' not in by8 and not p8['skipped_entries'], (q.returncode, asks8, [s.get('kit') for s in p8['skipped_entries']], q.stderr[-200:]))
D8K = os.path.join(T, 'detect8-keep.json')
subprocess.run([sys.executable, '-B', '-I', TOOL, 'detect', '--kit', NEW8, '--out', D8K, '--root', T], capture_output=True, env=ENV3, stdin=subprocess.DEVNULL)
P8E = os.path.join(T, 'plan8e.json')
q = subprocess.run([sys.executable, '-B', '-I', TOOL, 'plan', '--kit', NEW8, '--detected', D8K, '--made-new', MADE_NEW, '--out', P8E, '--root', T],
                   capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV3, stdin=subprocess.DEVNULL)
p8e, by8e = plan_kinds(P8E) if os.path.isfile(P8E) else ({'files': []}, {})
check('⑧ plan --detected 는 찾은 값(--only · --since · --var)을 그대로 씀(위 plan 과 가른 것이 같음)',
      q.returncode == 0 and {k: v['kind'] for k, v in by8e.items()} == {k: v['kind'] for k, v in by8.items()}, (q.returncode, q.stderr[-160:]))
P8F = os.path.join(T, 'plan8f.json')
q = subprocess.run([sys.executable, '-B', '-I', TOOL, 'plan', '--kit', NEW8, '--detected', D8K, '--only', 'newbot', '--made-new', MADE_NEW, '--out', P8F, '--root', T],
                   capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV3, stdin=subprocess.DEVNULL)
p8f, by8f = plan_kinds(P8F) if os.path.isfile(P8F) else ({'files': [], 'skipped_entries': []}, {})
check('⑧ plan --detected 와 같이 준 --only 는 찾은 깔린 묶음에 더해짐(찾은 묶음이 빠지지 않음)', q.returncode == 0
      and {v.get('item') for v in p8f['files']} == {'global', 'conductor', 'research'} and 'newbot' in [s.get('item') for s in p8f.get('skipped_entries', [])],
      (sorted({v.get('item') for v in p8f['files']}), [s.get('item') for s in p8f.get('skipped_entries', [])]))
rc, o, d8b = detect(ENV3, '--old', OLD)
check('⑧ 옛 판 폴더가 있으면 그 판(CHANGES.md 맨 위)을 깐 판으로, --since 는 주지 않음',
      d8b.get('base') == 'old' and d8b.get('installed_ver') == '시험 v1' and d8b.get('installed_date') == '2026-12-01' and d8b.get('since') is None
      and '--since' not in d8b.get('plan_args', []), (d8b.get('base'), d8b.get('installed_ver'), d8b.get('plan_args')))
OLD8 = os.path.join(T, 'kit-old8')   # 옛 판 폴더에 oldapp · research 는 있었고 sameday(같은 날 뒤 판에 생김) · newbot 은 없었음
shutil.copytree(OLD, OLD8)
for rel, body, _day in EXTRA8:
    if rel.startswith(('projects/oldapp/', 'projects/research/r.py', 'skills/')):
        wr(os.path.join(OLD8, rel), body)
rc, o, d8g = detect(ENV3, '--old', OLD8)
check('⑧ 옛 판 폴더가 기준이면 그 폴더에 없던 묶음을 새로 생긴 것으로(옛 판과 같은 날 나온 것도)', d8g.get('base') == 'old'
      and [x['item'] for x in d8g.get('new_items', [])] == ['newbot', 'sameday', 'fresh'] and [x['item'] for x in d8g.get('other_items', [])] == ['oldapp', 'skills', 'app-installer'],
      (d8g.get('new_items'), d8g.get('other_items')))
rc, o, d8c = detect(ENV3, '--old', NEW8)
check('⑧ 옛 판 폴더가 새 판과 같은 판이면(끊긴 뒤 다시 붙임) 빼고 파일로 찾음', d8c.get('base') == 'history' and d8c.get('note'), (d8c.get('base'), d8c.get('note')))
RS1 = os.path.join(HOME, 'orca', 'projects', 'research')
wr(os.path.join(RS1, 'r.py'), lines(6, 'my own research'))   # 기록이 있는 맥: 기본 자리에 이름만 같은 남의 폴더
rc, o, d8d = detect(ENV, '--old', OLD)
check('⑧ 설치 기록이 있으면 기록의 판이 먼저(옛 판 폴더보다)', d8d.get('base') == 'record' and d8d.get('installed_ver') == '시험 v2' and d8d.get('since') is None,
      (d8d.get('base'), d8d.get('installed_ver')))
check('⑧ 설치 기록이 있어도 이름만 같은 남의 폴더는 깔린 것으로 안 봄', d8d.get('installed_items') == ['global', 'conductor'], d8d.get('installed_items'))
wr(os.path.join(RS1, 'r.py'), lines(6, 'r'))
rc, o, d8h = detect(ENV)
check('⑧ 설치 기록에 자리가 빠졌어도 키트 내용과 같은 파일이 있는 묶음은 깔린 것으로(올리기에서 안 빠짐)', d8h.get('installed_items') == ['global', 'conductor', 'research'],
      d8h.get('installed_items'))
shutil.rmtree(RS1)

# 스킬 팩 안의 프로그램 설치 도우미: 팩만 깔려 있으면 도우미 파일도 있으니 켠 표시(~/.claude/skills/ap)로만 가림 · 같은 파일을 두 줄이 잡아도 한 번만
HOME8S = os.path.join(T, 'home8s')
shutil.copytree(HOME3, HOME8S)
ENV8S = dict(ENV, HOME=HOME8S, USERPROFILE=HOME8S)
for rel, body, _day in EXTRA8:
    if rel.startswith('skills/'):
        wr(os.path.join(HOME8S, 'dev', 'my-claude-skills', rel[len('skills/'):]), body)
rc, o, d8s = detect(ENV8S)
check('⑧ 스킬 팩만 깔림: 팩은 깔린 것, 팩 안 도우미는 켠 표시가 없으면 안 깐 것', 'skills' in d8s.get('installed_items', []) and 'app-installer' not in d8s.get('installed_items', []),
      d8s.get('installed_items'))
os.makedirs(os.path.join(HOME8S, '.claude', 'skills', 'ap'))
D8S = os.path.join(T, 'detect8s.json')
subprocess.run([sys.executable, '-B', '-I', TOOL, 'detect', '--kit', NEW8, '--out', D8S, '--root', T], capture_output=True, env=ENV8S, stdin=subprocess.DEVNULL)
d8s2 = json.load(open(D8S, encoding='utf-8'))
P8S = os.path.join(T, 'plan8s.json')
q = subprocess.run([sys.executable, '-B', '-I', TOOL, 'plan', '--kit', NEW8, '--detected', D8S, '--made-new', MADE_NEW, '--out', P8S, '--root', T],
                   capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV8S, stdin=subprocess.DEVNULL)
p8s = json.load(open(P8S, encoding='utf-8')) if os.path.isfile(P8S) else {'files': []}
dests8s = [os.path.normcase(x['dest']) for x in p8s['files']]
check('⑧ 켠 표시가 있으면 도우미도 깔린 것, 팩 · 도우미가 같은 파일을 잡아도 계획에는 한 번만', 'app-installer' in d8s2.get('installed_items', [])
      and q.returncode == 0 and len(dests8s) == len(set(dests8s)) and sum(1 for d in dests8s if d.endswith(os.path.normcase(os.path.join('ap', 'a.md')))) == 1,
      (d8s2.get('installed_items'), q.returncode, len(dests8s) - len(set(dests8s))))

# 묶음마다 깐 날: 한 묶음만 새 판으로 올라 있고 다른 묶음은 옛 판일 때, 늦은 묶음의 새 파일이 「지운 것」으로 빠지지 않음
HOME8F = os.path.join(T, 'home8f')
shutil.copytree(HOME3, HOME8F)
ENV8F = dict(ENV, HOME=HOME8F, USERPROFILE=HOME8F)
wr(os.path.join(HOME8F, '.claude', 'hooks', 'a.mjs'), rd(os.path.join(NEW, 'global/hooks/a.mjs')))
D8F = os.path.join(T, 'detect8f.json')
subprocess.run([sys.executable, '-B', '-I', TOOL, 'detect', '--kit', NEW8, '--out', D8F, '--root', T], capture_output=True, env=ENV8F, stdin=subprocess.DEVNULL)
d8f = json.load(open(D8F, encoding='utf-8'))
P8G = os.path.join(T, 'plan8g.json')
q = subprocess.run([sys.executable, '-B', '-I', TOOL, 'plan', '--kit', NEW8, '--detected', D8F, '--made-new', MADE_NEW, '--out', P8G, '--root', T],
                   capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV8F, stdin=subprocess.DEVNULL)
p8g, by8g = plan_kinds(P8G) if os.path.isfile(P8G) else ({'files': []}, {})
check('⑧ 묶음마다 깐 날이 다르면 묶음마다 따로 봄(늦은 묶음의 깐 뒤 생긴 파일은 새로 넣음, --since 는 한 값으로 주지 않음)',
      (d8f.get('since_items') or {}).get('global') == '2026-12-05' and (d8f.get('since_items') or {}).get('research') == '2026-12-01'
      and '--since' not in d8f.get('plan_args', []) and q.returncode == 0 and by8g.get('r2.py', {}).get('kind') == 'new',
      (d8f.get('since_items'), by8g.get('r2.py', {}).get('kind'), q.stderr[-160:]))

# 본 묶음(seen): 업데이트에서 권했는데 답이 없던 묶음은 다음에도 권하고, 답한 묶음은 다시 권하지 않음 · 처음 설치 기록은 그 판 목록을 다 본 것으로
HOME8R = os.path.join(T, 'home8r')
shutil.copytree(HOME3, HOME8R)
ENV8R = dict(ENV, HOME=HOME8R, USERPROFILE=HOME8R)
D8R = os.path.join(T, 'detect8r.json')
P8R = os.path.join(T, 'plan8r.json')


def run8r(*args):
    return subprocess.run([sys.executable, '-B', '-I', TOOL, *args, '--root', T], capture_output=True, text=True, encoding='utf-8',
                          errors='replace', env=ENV8R, stdin=subprocess.DEVNULL)


run8r('detect', '--kit', NEW8, '--out', D8R)
run8r('plan', '--kit', NEW8, '--detected', D8R, '--made-new', MADE_NEW, '--out', P8R)
qa = run8r('apply', P8R, '--backup', os.path.join(T, 'bk8r'))
rc8r, o8r, d8r = detect(ENV8R)
check('⑧ 업데이트 뒤 다시 보면: 권했는데 답이 없던 묶음은 또 권하고, 전부터 있던 안 깐 묶음은 그대로', qa.returncode == 0 and d8r.get('base') == 'record'
      and [x['item'] for x in d8r.get('new_items', [])] == ['newbot', 'sameday', 'fresh'] and [x['item'] for x in d8r.get('other_items', [])] == ['oldapp', 'skills', 'app-installer'],
      (qa.returncode, d8r.get('new_items'), d8r.get('other_items'), qa.stderr[-160:]))
qs = run8r('seen', '--items', 'newbot', '--detected', D8R)
rc8r, o8r, d8r2 = detect(ENV8R)
check('⑧ 답한 묶음은 본 묶음에 더해져 다음에 다시 권하지 않음', qs.returncode == 0 and [x['item'] for x in d8r2.get('new_items', [])] == ['sameday', 'fresh']
      and 'newbot' in [x['item'] for x in d8r2.get('other_items', [])], (qs.returncode, d8r2.get('new_items'), qs.stderr[-160:]))
HOME8N = os.path.join(T, 'home8n')
shutil.copytree(HOME3, HOME8N)
ENV8N = dict(ENV, HOME=HOME8N, USERPROFILE=HOME8N)
qn = subprocess.run([sys.executable, '-B', '-I', TOOL, 'record', '--kit', NEW8, '--only', 'global,conductor', '--var', 'CONDUCTOR=' + os.path.join(HOME8N, 'orca/projects/my-agents'),
                     '--made-new', MADE_NEW, '--root', T], capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV8N, stdin=subprocess.DEVNULL)
rc, o, d8n = detect(ENV8N)
check('⑧ 처음 설치 기록은 그 판 목록을 다 본 것으로: 같은 판에서는 새로 생긴 묶음 없음(같은 날 판이어도)', qn.returncode == 0 and d8n.get('base') == 'record'
      and d8n.get('new_items') == [], (qn.returncode, d8n.get('new_items'), qn.stderr[-160:]))
HOME8V = os.path.join(T, 'home8v')
shutil.copytree(HOME3, HOME8V)
qv = subprocess.run([sys.executable, '-B', '-I', TOOL, 'record', '--kit', NEW8, '--only', 'global,conductor,research', '--var', 'CONDUCTOR=' + os.path.join(HOME8V, 'orca/projects/my-agents'),
                     '--made-new', MADE_NEW, '--root', T], capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(ENV, HOME=HOME8V, USERPROFILE=HOME8V), stdin=subprocess.DEVNULL)
rv = json.load(open(os.path.join(HOME8V, '.conductor-kit', 'installed.json'), encoding='utf-8')) if os.path.isfile(os.path.join(HOME8V, '.conductor-kit', 'installed.json')) else {}
check('⑧ 처음 설치 기록: --var 를 안 준 묶음도 기본 자리(폴더 있음)에서 찾아 적음(명세 예가 두 변수만 적어 빠지던 것)',
      qv.returncode == 0 and any(v.get('item') == 'research' for v in rv.get('files', {}).values()) and 'RESEARCH' in rv.get('vars', {}),
      (qv.returncode, sorted({v.get('item') for v in rv.get('files', {}).values()}), qv.stdout[-200:]))
q = subprocess.run([sys.executable, '-B', '-I', TOOL, 'plan', '--kit', NEW8, '--only', 'otheros', '--var', 'OTHEROS=' + os.path.join(HOME3, 'orca', 'projects', 'otheros'),
                    '--out', os.path.join(T, 'plan8o.json'), '--root', T], capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV3, stdin=subprocess.DEVNULL)
p8o = json.load(open(os.path.join(T, 'plan8o.json'), encoding='utf-8')) if os.path.isfile(os.path.join(T, 'plan8o.json')) else {'files': ['?']}
check('⑧ plan 도 다른 컴퓨터용 줄(os)은 견주지 않음(그 자리에 같은 이름 파일이 있어도)', q.returncode == 0 and p8o['files'] == [], (q.returncode, len(p8o['files']), q.stderr[-160:]))
HOME8E = os.path.join(T, 'home8e')
os.makedirs(HOME8E)
rc, o, d8e = detect(dict(ENV, HOME=HOME8E, USERPROFILE=HOME8E))
check('⑧ 아무것도 못 찾으면 「못 찾음」, 필수 묶음은 처음 깔기로 남김', rc == 0 and d8e.get('base') == 'none' and d8e.get('installed_items') == ['global', 'conductor']
      and '못 찾음' in o, (d8e.get('base'), d8e.get('installed_items')))

# ④ 기록이 있는 맥(①② 뒤)에 다음 판: c.mjs 는 다른 곳, d.py 는 사람이 안 고친 곳을 키트가 바꿈
NEXT = os.path.join(T, 'kit-next')
shutil.copytree(NEW, NEXT)
wr(os.path.join(NEXT, 'CHANGES.md'), '# 판마다\n\n## 시험 v3 (2026-12-10)\n')
wr(os.path.join(NEXT, 'global/hooks/c.mjs'), lines(20, edits={2: 'kit fix C', 18: 'kit v3 line 18'}))
wr(os.path.join(NEXT, 'global/tools/d.py'), lines(10, edits={9: 'kit v3 D'}))
wr(os.path.join(NEXT, 'global/hooks/c2.mjs'), lines(20, edits={5: 'kit fix C2 again'}))
P4 = os.path.join(T, 'plan4.json')
rc, o = run('plan', '--kit', NEXT, '--made-new', MADE_NEW, '--out', P4)
p4, by4 = plan_kinds(P4)
k4 = {k: by4[k]['kind'] for k in ('c.mjs', 'd.py', 'c2.mjs', 'b.mjs', 'a.mjs')}
check('④ 기록이 기준: 사람이 합친 c.mjs · 고친 d.py 에 키트의 다른 곳 변경은 합침, 그대로 두기로 한 c2.mjs 의 같은 곳은 다시 물음',
      k4 == {'c.mjs': 'merge', 'd.py': 'merge', 'c2.mjs': 'ask', 'b.mjs': 'keep', 'a.mjs': 'same'}, k4)
p4x = json.load(open(P4, encoding='utf-8'))
for x in p4x['files']:
    if x['kind'] == 'merge':
        x['merged'] = os.path.join(T, 'moved-away', os.path.basename(x.get('merged') or 'm'))
P4X = os.path.join(T, 'plan4x.json')
wr(P4X, json.dumps(p4x))
pre4 = {n: rd(os.path.join(CL, n)) for n in ('hooks/c.mjs', 'tools/d.py', 'hooks/a.mjs')}
rec4 = rd(REC)
rc, o = run('apply', P4X, '--backup', os.path.join(T, 'backup4x'))
check('④ 합쳐 둔 파일이 없으면(이어 할 때 계획 폴더를 일부만 옮김) 쓰기 전에 멈춤(파일 · 설치 기록 그대로)', rc != 0 and '합쳐 둔 파일이 없다' in o
      and all(rd(os.path.join(CL, n)) == b for n, b in pre4.items()) and rd(REC) == rec4, o.strip()[-120:])
rc, o = run('apply', P4, '--backup', os.path.join(T, 'backup4'))
c4 = rd(os.path.join(CL, 'hooks/c.mjs')).decode()
d4 = rd(os.path.join(CL, 'tools/d.py')).decode()
check('④ 적용: 사람 줄이 남고 새 줄이 들어옴, 답 없는 물음(c2.mjs)은 그대로', 'kit fix C + my edit C' in c4 and 'kit v3 line 18' in c4
      and 'my edit D' in d4 and 'kit v3 D' in d4 and b'my edit C2' in rd(os.path.join(CL, 'hooks/c2.mjs')), o.strip().splitlines()[-1] if o.strip() else '')
P5 = os.path.join(T, 'plan5.json')
rc, o = run('plan', '--kit', NEXT, '--made-new', MADE_NEW, '--out', P5)
p5, by5 = plan_kinds(P5)
check('④ 답 없이 둔 물음은 다음에도 또 물음(c2.mjs 하나)', sorted(k for k, x in by5.items() if x['kind'] == 'ask') == ['c2.mjs'])

rc, o = run('written', '--under', COND)
check('④ written: 뒤 apply 에서 「이미 같음」이 된 앞 apply 의 파일도 남음(docs/j.md)', rc == 0 and o.split() == ['docs/j.md'], o.strip())
wr(os.path.join(COND, 'docs/j.md'), rd(os.path.join(COND, 'docs/j.md')) + b'my later edit\n')
rc, o = run('written', '--under', COND)
check('④ written: 쓴 뒤 사람이 고친 파일은 담지 않음', rc == 0 and o.split() == [], o.strip())
rc, o = run('written', '--under', os.path.join(T, 'elsewhere'))
check('④ written: 다른 폴더를 주면 빈 목록', rc == 0 and not o.strip(), o.strip())

# ⑤ 계획 뒤에 파일이 바뀌면 쓰지 않음
P6 = os.path.join(T, 'plan6.json')
NEXT2 = os.path.join(T, 'kit-next2')
shutil.copytree(NEXT, NEXT2)
wr(os.path.join(NEXT2, 'global/hooks/a.mjs'), lines(20, edits={2: 'kit fix A', 19: 'kit v4 A'}))
rc, o = run('plan', '--kit', NEXT2, '--made-new', MADE_NEW, '--out', P6)
wr(os.path.join(CL, 'hooks/a.mjs'), lines(20, edits={2: 'kit fix A', 7: 'edited after plan'}))
rc, o = run('apply', P6, '--backup', os.path.join(T, 'backup6'))
check('⑤ 계획 뒤 바뀐 파일은 덮지 않고 「다시 plan」', rc == 1 and '다시 plan' in o and b'edited after plan' in rd(os.path.join(CL, 'hooks/a.mjs')))

# ⑥ 진짜 키트 지도: 지휘자 층을 깐 모습으로 기록 → 다시 견주면 물음 · 넣을 것 0
HOME6 = os.path.join(T, 'home6')
COND6 = os.path.join(HOME6, 'proj', 'conductor')
for sub in ('.claude/conductor', '.claude/hooks', 'docs'):
    src = os.path.join(KIT, 'conductor', sub.replace('/', os.sep))
    for d, dirs, fs in os.walk(src):
        dirs[:] = [x for x in dirs if x != '__pycache__']
        for n in fs:
            if n.endswith('.pyc') or n in ('account-switch.py', 'accounts.example.json', 'effort-map.json'):
                continue
            full = os.path.join(d, n)
            wr(os.path.join(COND6, sub, os.path.relpath(full, src)), rd(full))
ENV6 = dict(ENV, HOME=HOME6, USERPROFILE=HOME6)
REC6 = os.path.join(HOME6, '.conductor-kit', 'installed.json')
p = subprocess.run([sys.executable, '-B', '-I', TOOL, 'record', '--kit', KIT, '--var', 'CONDUCTOR=' + COND6, '--only', 'conductor', '--root', T],
                   capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV6, stdin=subprocess.DEVNULL)
n6 = len(json.load(open(REC6, encoding='utf-8'))['files']) if os.path.isfile(REC6) else 0
check('⑥ 진짜 키트 지도로 설치 기록(지휘자 층)', p.returncode == 0 and n6 > 20, '파일 %d개 %s' % (n6, p.stderr[-200:]))
P7 = os.path.join(T, 'plan7.json')
p = subprocess.run([sys.executable, '-B', '-I', TOOL, 'plan', '--kit', KIT, '--only', 'conductor', '--out', P7, '--root', T],
                   capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV6, stdin=subprocess.DEVNULL)
p7, by7 = plan_kinds(P7) if os.path.isfile(P7) else ({'files': []}, {})
kinds7 = {}
for x in p7['files']:
    kinds7[x['kind']] = kinds7.get(x['kind'], 0) + 1
check('⑥ 기록의 자리 값으로 다시 견주면 모두 같음(물음 0 · 넣을 것 0, 계정 도구 셋은 선택 파일)', p.returncode == 0 and set(kinds7) <= {'same', 'optional'}
      and kinds7.get('optional', 0) == 3, kinds7)
wr(os.path.join(COND6, '.claude', 'conductor', 'mem-care.py'), rd(os.path.join(COND6, '.claude', 'conductor', 'mem-care.py')).replace(b'\n', b'\r\n'))
p = subprocess.run([sys.executable, '-B', '-I', TOOL, 'plan', '--kit', KIT, '--only', 'conductor', '--out', P7, '--root', T],
                   capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV6, stdin=subprocess.DEVNULL)
p7, by7 = plan_kinds(P7)
check('⑥ 윈도우 편집기가 줄 끝만 CRLF 로 바꾼 파일은 「이미 같음」(물음 없음)', by7.get('mem-care.py', {}).get('kind') == 'same', by7.get('mem-care.py', {}).get('kind'))

# ⑦ 잘못 쓰기 막기
P8 = os.path.join(T, 'plan8.json')
rc, o = run('plan', '--kit', NEW, '--old', NEW, '--made-new', MADE_NEW, '--out', P8, *VAR)
check('⑦ 옛 판 폴더가 새 판 자체면 멈춤(끊긴 뒤 다시 붙여 새 판이 이전판으로 옮겨진 때)', rc != 0 and '같은 판' in o and not os.path.exists(P8), o.strip()[-120:])
NEWCOPY = os.path.join(T, 'kit-new-copy')
shutil.copytree(NEW, NEWCOPY)
wr(os.path.join(NEW, 'MANIFEST.sha256'), 'aaa  global/hooks/a.mjs\n')
wr(os.path.join(NEWCOPY, 'MANIFEST.sha256'), 'aaa  global/hooks/a.mjs\n')
rc, o = run('plan', '--kit', NEW, '--old', NEWCOPY, '--made-new', MADE_NEW, '--out', P8, *VAR)
check('⑦ 다른 자리라도 MANIFEST 가 같은 판이면 멈춤', rc != 0 and '같은 판' in o, o.strip()[-120:])
os.remove(os.path.join(NEW, 'MANIFEST.sha256'))
rc, o = run('plan', '--kit', NEW, '--old', os.path.join(T, 'no-such-dir'), '--made-new', MADE_NEW, '--out', P8, *VAR)
check('⑦ 없는 옛 판 폴더를 주면 멈춤', rc != 0 and '없다' in o, o.strip()[-120:])
rc, o = run('plan', '--kit', NEW, '--old', '', '--made-new', MADE_NEW, '--out', os.path.join(T, 'plan8e.json'), *VAR)
check('⑦ 빈 --old(옛 판을 못 찾은 셸 변수 그대로)는 옛 판 없음으로 계획을 만듦', rc == 0 and os.path.isfile(os.path.join(T, 'plan8e.json')), o.strip()[-120:])

REC_BEFORE = rd(REC)
C2_BEFORE = rd(os.path.join(CL, 'hooks/c2.mjs'))
BAD = os.path.join(T, 'answers-bad.json')
wr(BAD, json.dumps({os.path.join(CL, 'hooks', 'c2.mjs'): 'merge'}))
rc, o = run('apply', P5, '--backup', os.path.join(T, 'backup8'), '--answers', BAD)
check('⑦ 잘못된 답(merge 뒤 파일 없음)은 쓰기 전에 멈춤(파일 · 설치 기록 그대로)', rc != 0 and '모르는 답' in o and rd(REC) == REC_BEFORE
      and rd(os.path.join(CL, 'hooks/c2.mjs')) == C2_BEFORE, o.strip()[-120:])
wr(BAD, json.dumps({os.path.join(CL, 'hooks', 'c2.mjs'): 'merge:' + os.path.join(T, 'no-such-merged.mjs')}))
rc, o = run('apply', P5, '--backup', os.path.join(T, 'backup8'), '--answers', BAD)
check('⑦ 합친 파일이 없는 답도 쓰기 전에 멈춤', rc != 0 and '합친 파일이 없다' in o and rd(REC) == REC_BEFORE, o.strip()[-120:])
rc, o = run('apply', P5, '--backup', os.path.join(T, 'backup8'), '--answers', os.path.join(T, 'no-answers.json'))
check('⑦ 답 파일이 없으면 빈 답으로(물음은 그대로 두고 끝까지)', rc == 0 and '답이 없어 그대로 둔 것' in o, o.strip()[-160:])

KEYS = os.path.join(T, 'answers-slash.json')
wr(KEYS, json.dumps({os.path.join(CL, 'hooks', 'c2.mjs').replace(os.sep, '/') + '/../c2.mjs': 'keep'}))
rc, o = run('apply', P5, '--backup', os.path.join(T, 'backup8b'), '--answers', KEYS)
check('⑦ 답 파일 키의 경로 꼴이 달라도(/ · .. 섞임) 맞춰 읽음', rc == 0 and '답이 없어' not in o, o.strip()[-160:])

# 첫 업데이트(설치 기록 없음)에서 답 없이 둔 물음: 다음 판에 옛 판 폴더가 바로 앞 판이 되어도 그 변경이 빠지지 않고 다시 물음
HOME9 = os.path.join(T, 'home9')
CL9 = os.path.join(HOME9, '.claude')
wr(os.path.join(CL9, 'hooks', 'c.mjs'), lines(20, edits={2: 'my edit C'}))   # v1 위에 v2 가 바꿀 같은 줄을 고침
ENV9 = dict(ENV, HOME=HOME9, USERPROFILE=HOME9)
REC9 = os.path.join(HOME9, '.conductor-kit', 'installed.json')


def run9(*args):
    q = subprocess.run([sys.executable, '-B', '-I', TOOL, *args, '--root', T], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=ENV9, stdin=subprocess.DEVNULL)
    return q.returncode, q.stdout + q.stderr


P9 = os.path.join(T, 'plan9.json')
rc, o = run9('plan', '--kit', NEW, '--old', OLD, '--only', 'global', '--out', P9)
p9, by9 = plan_kinds(P9)
rc2, o2 = run9('apply', P9, '--backup', os.path.join(T, 'backup9'))
r9 = json.load(open(REC9, encoding='utf-8')) if os.path.isfile(REC9) else {'files': {}}
e9 = r9['files'].get(os.path.join(CL9, 'hooks', 'c.mjs'), {})
check('⑦ 첫 업데이트에서 답 없이 둔 물음은 이번에 쓴 기준(옛 판)을 기록에 남김', by9.get('c.mjs', {}).get('kind') == 'ask' and rc2 == 0 and e9.get('base')
      and os.path.isfile(os.path.join(HOME9, '.conductor-kit', 'base', e9['base'])), (by9.get('c.mjs', {}).get('kind'), e9))
P10 = os.path.join(T, 'plan10.json')
rc, o = run9('plan', '--kit', NEXT, '--old', NEW, '--only', 'global', '--out', P10)
p10, by10 = plan_kinds(P10)
check('⑦ 다음 판에 옛 판 폴더를 바로 앞 판으로 줘도 답하지 않은 변경이 빠지지 않고 다시 물음(c.mjs)', by10.get('c.mjs', {}).get('kind') == 'ask'
      and by10['c.mjs'].get('base_from') == 'record', (by10.get('c.mjs', {}).get('kind'), by10.get('c.mjs', {}).get('base_from')))

# 자리 값: 설치 기록이 있으면 일부만 줘도 나머지 묶음 자리는 기록에서(지휘자 자리를 안 줘도 건너뛰지 않음)
P11 = os.path.join(T, 'plan11.json')
p = subprocess.run([sys.executable, '-B', '-I', TOOL, 'plan', '--kit', KIT, '--only', 'conductor', '--var', 'SKILLS=' + os.path.join(HOME6, 'pack'),
                    '--out', P11, '--root', T], capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV6, stdin=subprocess.DEVNULL)
p11 = json.load(open(P11, encoding='utf-8')) if os.path.isfile(P11) else {'files': [], 'skipped_entries': ['?']}
check('⑦ --var 를 일부만 줘도 기록의 자리 값과 합침(지휘자 층을 건너뛰지 않음)', p.returncode == 0 and not p11['skipped_entries'] and len(p11['files']) > 20
      and p11['vars'].get('CONDUCTOR') == COND6, (len(p11['files']), p11['skipped_entries'][:2]))

# ⑨ 사람이 끝(또는 앞)에 덧붙이기만 했고 새 판도 그 끝(앞)을 바꿈: 맞닿은 변경이지만 겹친 것이 아니니 묻지 않고 합침(12-06 9판 업데이트 시험)
OLDA, NEWA, HOMEA = os.path.join(T, 'kit-old-a'), os.path.join(T, 'kit-new-a'), os.path.join(T, 'home-a')
MAPA = {'entries': [{'item': 'global', 'kit': 'global/hooks/', 'dest': '~/.claude/hooks/'},
                    {'item': 'global', 'kit': 'global/CLAUDE.md.template', 'made': 'CLAUDE.md', 'dest': '~/.claude/CLAUDE.md'}]}
for k, v2 in ((OLDA, False), (NEWA, True)):
    wr(os.path.join(k, 'update-map.json'), json.dumps(MAPA))
    wr(os.path.join(k, 'CHANGES.md'), '# 판마다\n\n## 시험 (%s)\n' % ('2026-12-06' if v2 else '2026-11-12'))
    wr(os.path.join(k, 'global/CLAUDE.md.template'), 'template\n')
    wr(os.path.join(k, 'global/hooks/g.mjs'), lines(10, 'g', edits={10: 'kit new last line'} if v2 else None))   # 끝을 바꿈
    wr(os.path.join(k, 'global/hooks/h.mjs'), lines(10, 'h', edits={1: 'kit new first line'} if v2 else None))  # 앞을 바꿈
    wr(os.path.join(k, 'global/hooks/i.mjs'), lines(10, 'i', edits={10: 'kit new last i'} if v2 else None))     # 끝을 바꿈, 사람은 끝 줄을 고침
    wr(os.path.join(k, 'global/hooks/j.mjs'), lines(10, 'j', edits={10: 'kit new last j'} if v2 else None))     # 끝을 바꿈, 사람은 끝 줄을 늘림(줄바꿈 없이)
    wr(os.path.join(k, 'global/hooks/k.mjs'), lines(10, 'k') + ('// keep this setting line\n// kit extra\n' if v2 else ''))  # 사람이 덧붙인 줄을 새 판이 흡수
    wr(os.path.join(k, 'global/hooks/l.mjs'), lines(10, 'l', edits={1: 'kit new first l'} if v2 else None))     # 앞을 바꿈, 사람은 첫 줄을 주석 처리
    wr(os.path.join(k, 'global/hooks/m.mjs'), lines(10, 'm', edits={1: 'kit new first m'} if v2 else None) + ('fi\ndone\n' if v2 else ''))  # 사람이 덧붙인 짧은 줄을 새 판이 흡수
MOA, MNA = os.path.join(T, 'made-old-a'), os.path.join(T, 'made-new-a')
wr(os.path.join(MOA, 'CLAUDE.md'), lines(12, 'rule') + '\n## 할 일 안내\n- old tail\n')
wr(os.path.join(MNA, 'CLAUDE.md'), lines(12, 'rule'))   # 새 판이 끝 절을 하위 문서로 옮김
CLA = os.path.join(HOMEA, '.claude')
wr(os.path.join(CLA, 'hooks', 'g.mjs'), lines(10, 'g') + '// my appended note\n')
wr(os.path.join(CLA, 'hooks', 'h.mjs'), '// my top comment\n' + lines(10, 'h'))
wr(os.path.join(CLA, 'hooks', 'i.mjs'), lines(10, 'i', edits={10: 'my last i'}) + '// more\n')
wr(os.path.join(CLA, 'hooks', 'j.mjs'), lines(10, 'j').rstrip('\n') + '0\n')
wr(os.path.join(CLA, 'hooks', 'k.mjs'), lines(10, 'k') + '// keep this setting line\n')
wr(os.path.join(CLA, 'hooks', 'l.mjs'), '# ' + lines(10, 'l'))
wr(os.path.join(CLA, 'hooks', 'm.mjs'), lines(10, 'm') + 'fi\ndone\n')
wr(os.path.join(CLA, 'CLAUDE.md'), rd(os.path.join(MOA, 'CLAUDE.md')).decode() + '\n## 내가 더한 규칙\n- my rule A\n')
ENVA = dict(ENV, HOME=HOMEA, USERPROFILE=HOMEA)


def runa(*args):
    q = subprocess.run([sys.executable, '-B', '-I', TOOL, *args, '--root', T], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=ENVA, stdin=subprocess.DEVNULL)
    return q.returncode, q.stdout + q.stderr


PA = os.path.join(T, 'plan-a.json')
rc, o = runa('plan', '--kit', NEWA, '--old', OLDA, '--made-new', MNA, '--made-base', MOA, '--out', PA)
pa, bya = plan_kinds(PA)
ka = {k: (x['kind'], x.get('how')) for k, x in bya.items()}
check('⑨ 끝 · 앞에 덧붙이기만 한 것은 합침(g.mjs append · h.mjs prepend · CLAUDE.md append), 옛 줄을 고친 것은 그대로 물음(i.mjs)',
      rc == 0 and ka.get('g.mjs') == ('merge', 'append') and ka.get('h.mjs') == ('merge', 'prepend')
      and ka.get('CLAUDE.md') == ('merge', 'append') and ka.get('i.mjs', ('',))[0] == 'ask', ka)
check('⑨ 줄 경계 · 흡수: 끝 줄을 늘린 것(j) · 첫 줄을 주석 처리한 것(l)은 덧붙임으로 안 봄, 새 판이 이미 가진 줄을 덧붙인 것(k)은 두 번 안 넣음',
      ka.get('j.mjs', ('',))[1] != 'append' and ka.get('l.mjs', ('',))[1] != 'prepend' and ka.get('k.mjs', ('',))[1] != 'append'
      and ka.get('j.mjs', ('',))[0] == 'ask' and ka.get('l.mjs', ('',))[0] == 'ask'
      and (ka.get('k.mjs', ('',))[0] == 'ask' or (ka.get('k.mjs', ('',))[0] == 'merge' and rd(bya['k.mjs']['merged']).decode().count('keep this setting') == 1)), ka)
check('⑨ 흡수(짧은 줄): 사람이 덧붙인 8자 미만 줄(fi · done)을 새 판이 이미 가졌으면 두 번 안 넣음(m)',
      ka.get('m.mjs', ('',))[1] != 'append'
      and (ka.get('m.mjs', ('',))[0] == 'ask' or (ka.get('m.mjs', ('',))[0] == 'merge' and rd(bya['m.mjs']['merged']).decode().count('fi\ndone') == 1)), ka)
rc, o = runa('apply', PA, '--backup', os.path.join(T, 'backup-a'))
ga, ha, ca = (rd(os.path.join(CLA, *p)).decode() for p in (('hooks', 'g.mjs'), ('hooks', 'h.mjs'), ('CLAUDE.md',)))
check('⑨ 합친 글: 새 판 + 사람이 덧붙인 줄 그대로, 새 판이 뺀 옛 끝 절은 안 돌아옴',
      rc == 0 and ga == lines(10, 'g', edits={10: 'kit new last line'}) + '// my appended note\n'
      and ha == '// my top comment\n' + lines(10, 'h', edits={1: 'kit new first line'})
      and ca == lines(12, 'rule') + '\n## 내가 더한 규칙\n- my rule A\n' and 'old tail' not in ca, (ga[-40:], ha[:40], ca[-60:]))

ok = sum(RES)
print('합계 통과 %d · 실패 %d' % (ok, len(RES) - ok))
shutil.rmtree(T, ignore_errors=True)
sys.exit(0 if ok == len(RES) else 1)
