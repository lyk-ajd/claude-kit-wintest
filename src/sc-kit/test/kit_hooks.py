"""키트 전용 봇 설치 조각을 윈도우(와 맥)에서 실제로 돌려 본다(시험 가지 전용, 키트에는 안 들어감).
  python kit_hooks.py <봇 저장소> <키트 조각 폴더> <bash> <node>
키트 조각 폴더: sc-hooks.py · sc-hook-check.py · guard-push-deploy.mjs · slack-conductor.md · slack-conductor-rules.md
줄마다 「통과 | 이름 | 까닭」 · 「실패 | …」 · 「못 봄 | …」. 가짜 홈(한글 · 빈칸 이름) 하나에만 쓴다."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

REPO, KD, BASH, NODE = (os.path.abspath(x) if i != 2 else x for i, x in enumerate(sys.argv[1:5]))
WIN = os.name == 'nt'
PY = sys.executable
F = tempfile.mkdtemp(prefix='sckit-', dir=os.environ.get('RUNNER_TEMP') or None)
H = os.path.join(F, '홈 폴더')
A = os.path.join(H, 'Agents', 'slack-conductor')
SET = os.path.join(H, '.claude', 'settings.json')
NAME = 'slack' + '-conductor'
os.makedirs(os.path.join(H, '.claude'))
shutil.copytree(REPO, A, ignore=shutil.ignore_patterns('.git', 'test', 'node_modules', 'state', 'docs'))
if WIN:
    shutil.copy(os.path.join(REPO, 'win', 'perm-hook'), os.path.join(A, 'bin', 'perm-hook'))   # install.ps1 과 같게
ENV = dict(os.environ, HOME=H, USERPROFILE=H, APPDATA=os.path.join(F, 'appdata'))
for k in ('PYTHONUTF8', 'PYTHONIOENCODING'):
    ENV.pop(k, None)
E0 = dict(ENV, PYTHONUTF8='0')   # -I 는 어차피 무시: 이 PC 기본 글자표(윈도우 러너는 cp1252)
rows = []


def row(ok, name, why=''):
    s = ('통과' if ok is True else '실패' if ok is False else '못 봄') + ' | 키트 조각: ' + name + ' | ' + str(why).replace('\n', ' / ')[:300]
    print(s)
    rows.append(s)


def run(argv, inp=None, env=ENV, cwd=None):
    r = subprocess.run(argv, input=inp.encode('utf-8') if inp is not None else None, capture_output=True, env=env, cwd=cwd, timeout=120)
    out, err = r.stdout, r.stderr
    try:
        o, e, u8 = out.decode('utf-8'), err.decode('utf-8'), True
    except UnicodeDecodeError:
        o, e, u8 = out.decode('utf-8', 'replace'), err.decode('utf-8', 'replace'), False
    return r.returncode, o, e, u8


def gb(p):
    if not WIN:
        return p
    p = os.path.abspath(p).replace('\\', '/')
    return '/' + p[0].lower() + p[2:]


def hook_cmds():
    s = json.load(open(SET, encoding='utf-8'))
    H2 = s.get('hooks') or {}
    gk = [h['command'] for e in H2.get('PreToolUse', []) for h in e.get('hooks', []) if 'guard-key.mjs' in h.get('command', '')]
    ph = [h['command'] for e in H2.get('PermissionRequest', []) for h in e.get('hooks', []) if 'perm-hook' in h.get('command', '')]
    return s, gk, ph


def guard(cmd, tool, text):
    inp = json.dumps({'hook_event_name': 'PreToolUse', 'tool_name': tool, 'tool_input': {'command': text}, 'cwd': H})
    return run([BASH, '-c', cmd], inp=inp)


json.dump({'hooks': {'PreToolUse': [{'matcher': 'Bash', 'hooks': [{'type': 'command', 'command': 'echo other'}]}]},
           'permissions': {'deny': ['Edit(~/.claude/hooks/*.mjs)']}, 'env': {'X': '1'}},
          open(SET, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
SH = os.path.join(KD, 'sc-hooks.py')
CHK = os.path.join(KD, 'sc-hook-check.py')

# 1. 처음 넣기(UTF-8 모드로 부르는 꼴: py -3 -X utf8 -I)
rc, o, e, u8 = run([PY, '-X', 'utf8', '-I', SH, '예', NODE, SET])
s, gk, ph = hook_cmds()
want_f = gb(H) + '/Agents/' + NAME + '/hooks/guard-key.mjs'
ok = rc == 0 and u8 and '더함: PreToolUse' in o and '더함: PermissionRequest' in o and '더함: permissions.deny' in o and len(gk) == 1 and len(ph) == 1
ok = ok and want_f in gk[0] and s['hooks']['PreToolUse'][0]['hooks'][0]['command'] == 'echo other' and s.get('env') == {'X': '1'}
ok = ok and ('Edit(~/Agents/' + NAME + '/**)') in s['permissions']['deny']
row(ok, '훅 넣기(sc-hooks.py 예, -X utf8 -I): 키 지킴 · 허용 창 · deny 줄 더함, 다른 훅 · 칸 그대로, 자리는 Git Bash 꼴' if WIN else '훅 넣기(sc-hooks.py 예)',
    f'끝 {rc} · UTF-8 {u8} / {o.strip()[-160:]} {e.strip()[-160:]} / {(gk or [""])[0][:160]}')

# 2. 다시(이 PC 기본 글자표, -I): 이미 있음, 한글이 UTF-8 로 나옴
before = open(SET, encoding='utf-8').read()
rc, o, e, u8 = run([PY, '-I', SH, '예', NODE, SET], env=E0)
row(rc == 0 and u8 and o.count('이미 있음') == 3 and open(SET, encoding='utf-8').read() == before,
    '다시 넣기(-I, 기본 글자표): 셋 다 「이미 있음」, 설정 그대로, 출력 UTF-8', f'끝 {rc} · UTF-8 {u8} / {o.strip()[-200:]} {e.strip()[-120:]}')

# 3. 확인 도구(읽기만, -I 기본 글자표)
rc, o, e, u8 = run([PY, '-I', CHK], env=E0)
row(rc == 0 and u8 and '개인 JSON 정상 · 키 지킴 정상' in o, '확인 도구(sc-hook-check.py -I): 「키 지킴 정상」', f'끝 {rc} · UTF-8 {u8} / {o.strip()[-200:]} {e.strip()[-120:]}')

# 4. 넣은 키 지킴 훅 명령을 bash 로 실제로: 열쇠 읽기는 막고, 흔한 명령은 둠
if gk:
    r1 = guard(gk[0], 'Bash', 'cat ~/.' + NAME + '.key')
    r2 = guard(gk[0], 'Bash', 'ls')
    r3 = guard(gk[0], 'PowerShell', 'Get-Content $HOME\\.' + NAME + '.key') if WIN else None
    d = lambda r: r[0] == 0 and '"permissionDecision":"deny"' in r[1]
    ok = d(r1) and r2[0] == 0 and 'deny' not in r2[1] and (r3 is None or d(r3))
    row(ok, '넣은 훅 명령을 bash 로: 열쇠 읽기(Bash' + (' · PowerShell' if WIN else '') + ') 막음, ls 는 둠',
        f'{r1[0]} {r1[1][:80]} {r1[2][:80]} / {r2[0]} {r2[1][:60]} {r2[2][:80]}' + (f' / {r3[0]} {r3[1][:60]}' if r3 else ''))
    # 4b. 훅 파일이 없으면 말없이 지나감(봇을 지운 PC)
    g = os.path.join(A, 'hooks', 'guard-key.mjs')
    os.rename(g, g + '.off')
    try:
        r = guard(gk[0], 'Bash', 'cat ~/.' + NAME + '.key')
    finally:
        os.rename(g + '.off', g)
    row(r[0] == 0 and not r[1].strip() and not r[2].strip(), '훅 파일이 없으면 끝 0 · 출력 없음', f'{r[0]} {r[1][:80]} {r[2][:80]}')
    # 4c. 적어 둔 node 가 없어지면 PATH 의 node 로(그 PC 의 bash 에 node 가 있을 때만 잴 수 있음)
    nq = gk[0].split('; n=', 1)[1].split('; ', 1)[0]
    bad = gk[0].replace('n=' + nq, 'n=' + ("'/c/no where/node.exe'" if WIN else "'/no where/node'"))
    rp = run([BASH, '-c', 'command -v node'])
    if rp[0] == 0 and rp[1].strip():
        r = guard(bad, 'Bash', 'cat ~/.' + NAME + '.key')
        row(r[0] == 0 and '"permissionDecision":"deny"' in r[1], '적어 둔 node 가 없어지면 PATH 의 node 로 돌아 그대로 막음', f'{r[0]} {r[1][:80]} {r[2][:120]}')
    else:
        row(None, '적어 둔 node 가 없어지면 PATH 의 node 로', 'bash PATH 에 node 없음')
else:
    row(False, '넣은 훅 명령을 bash 로', '키 지킴 훅 줄이 없음')

# 5. 허용 창 훅 자리: bash 가 실행 파일로 봄(돌리지는 않음: 봇 없이 돌면 결정 없이 끝)
if ph:
    r = run([BASH, '-c', ph[0].replace('exec "$f"', 'echo 실행됨')])
    row(r[0] == 0 and '실행됨' in r[1], '허용 창 훅 명령: [ -x 자리 ] 를 bash 가 참으로 봄', f'{r[0]} {r[1][:60]} {r[2][:120]}')

# 6. 틀린 꼴을 확인 도구가 잡음(matcher 가 * 아님)
good = open(SET, encoding='utf-8').read()
s = json.loads(good)
for e2 in s['hooks']['PreToolUse']:
    if any('guard-key.mjs' in h.get('command', '') for h in e2['hooks']):
        e2['matcher'] = 'Bash'
open(SET, 'w', encoding='utf-8').write(json.dumps(s, ensure_ascii=False))
rc, o, e, u8 = run([PY, '-I', CHK], env=E0)
open(SET, 'w', encoding='utf-8').write(good)
row(rc == 1 and 'matcher 가 * 아님' in o, '확인 도구가 틀린 꼴(matcher Bash)을 잡음', f'끝 {rc} / {o.strip()[-160:]}')

# 7. node 를 Git Bash 의 type -P 꼴(.exe 뗀 자리)로 줘도 됨
if WIN and NODE.lower().endswith('.exe'):
    S2 = os.path.join(F, 'settings2.json')
    open(S2, 'w', encoding='utf-8').write('{}')
    rc, o, e, u8 = run([PY, '-X', 'utf8', '-I', SH, '아니오', NODE[:-4], S2])
    c = json.load(open(S2, encoding='utf-8'))['hooks']['PreToolUse'][0]['hooks'][0]['command'] if rc == 0 else ''
    row(rc == 0 and '.exe' in c and 'PermissionRequest' not in open(S2, encoding='utf-8').read(), 'node 자리를 .exe 없이 줘도 node.exe 로 적음, 「아니오」면 허용 창 훅 없음', f'끝 {rc} / {o.strip()[-120:]} {e.strip()[-120:]} / {c[:160]}')
else:
    row(None, 'node 자리를 .exe 없이', '윈도우에서만')

# 8. push 확인 장치(1번 묶음 이 판): 슬랙 승인 줄 · 붙여 넣은 글 가르기가 이미 들어 있음
GP = os.path.join(F, 'guard-push-deploy.mjs')
shutil.copy(os.path.join(KD, 'guard-push-deploy.mjs'), GP)
r1 = run([NODE, os.path.join(REPO, 'hooks', 'guard-patch.mjs'), GP])
r2 = run([NODE, os.path.join(REPO, 'hooks', 'guard-patch.mjs'), '--paste', GP])
last = lambda r: (r[1].strip().splitlines() or [''])[-1]
row(r1[0] == 0 and r2[0] == 0 and last(r1).startswith('안 바꿈: 이미 들어 있음') and last(r2).startswith('안 바꿈: 이미 들어 있음'),
    'push 확인 장치(이 판): 승인 줄 · 붙여 넣은 글 가르기 「이미 들어 있음」', f'{r1[0]} {last(r1)[:80]} / {r2[0]} {last(r2)[:80]} {r2[2][:80]}')

# 9. 규칙 넣기 블록(명세 4절 6번 heredoc)을 py -X utf8 -I 로: 셋 더함 → 다시 돌리면 이미 최신 · 이미 있음, 한글 그대로
md = open(os.path.join(KD, 'slack-conductor.md'), encoding='utf-8').read()
i = md.index("<<'PY'\n", md.index('6. **규칙 · 훅 넣기**')) + len("<<'PY'\n")
j = md.index('\n   PY\n', i)
code = '\n'.join(l[3:] if l.startswith('   ') else l for l in md[i:j].split('\n')) + '\n'
R = os.path.join(F, 'rules')
os.makedirs(R)
roles, cond, slack = (os.path.join(R, x) for x in ('orca-roles.md', 'CLAUDE.md', 'slack.md'))
open(roles, 'w', encoding='utf-8').write('# 역할\n\n## 지휘모드\n- 한 줄\n')
open(cond, 'w', encoding='utf-8').write('# 지휘자\n- 줄 하나\n')
open(slack, 'w', encoding='utf-8').write('# 슬랙\n\n## 1. 토큰\n- 줄\n\n## 2. 다음\n- 줄\n')
args = [PY, '-X', 'utf8', '-I', '-', os.path.join(KD, 'slack-conductor-rules.md'), roles, cond, slack]
rc1, o1, e1, u1 = run(args, inp=code)
rc2, o2, e2, u2 = run(args, inp=code)
t = open(roles, encoding='utf-8').read()
ok = rc1 == 0 and o1.count('더함:') == 3 and rc2 == 0 and o2.count('이미 최신:') == 2 and '이미 있음:' in o2 and '## 슬랙 지휘 봇' in t and '## 지휘모드' in t
ok = ok and '.' + NAME + '.env' in open(slack, encoding='utf-8').read() and '[슬랙 지휘 봇]' in open(cond, encoding='utf-8').read()
row(ok, '규칙 넣기 블록(-X utf8 -I): 처음 셋 더함, 다시는 이미 최신 · 이미 있음', f'{rc1} {o1.strip()[-120:]} {e1.strip()[-120:]} / {rc2} {o2.strip()[-120:]} {e2.strip()[-80:]}')

bad = sum(r.startswith('실패') for r in rows)
print(f'키트 조각 끝: 통과 {sum(r.startswith("통과") for r in rows)} · 실패 {bad} · 못 봄 {sum(r.startswith("못 봄") for r in rows)}')
sys.exit(1 if bad else 0)
