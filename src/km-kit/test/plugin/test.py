#!/usr/bin/env python3
"""플러그인 로컬 시험(모델 안 부름, 진짜 Claude 설정에 안 닿음). 맥 · 윈도우 같음.
쓰기: python -I -B tests/plugin/test.py <꾸러미.tar.gz> <없는 새 폴더>
마켓은 이 컴퓨터 안 git 저장소로 만들어 실제 배포처럼 캐시에 복사되게 한다. 설정 폴더는 CLAUDE_CONFIG_DIR 로, 홈은 가짜로."""
import hashlib, json, os, shutil, subprocess, sys, tarfile
sys.stdout.reconfigure(encoding='utf-8')
PACK, F = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
assert not os.path.exists(F), '이미 있음: ' + F
REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
os.makedirs(F)
F = os.path.realpath(F)
H, CFG, MK = os.path.join(F, 'home'), os.path.join(F, 'home', '.claude'), os.path.join(F, 'market')
os.makedirs(CFG)
ENV = {k: v for k, v in os.environ.items() if not k.startswith(('CLAUDE', 'ANTHROPIC', 'ORCA'))}
ENV.update(HOME=H, USERPROFILE=H, CLAUDE_CONFIG_DIR=CFG, GIT_CONFIG_GLOBAL=os.path.join(F, 'gitconfig'), GIT_CONFIG_NOSYSTEM='1', GIT_TERMINAL_PROMPT='0')
open(ENV['GIT_CONFIG_GLOBAL'], 'w').write('[user]\n\tname = kit-test\n\temail = kit-test@localhost\n[init]\n\tdefaultBranch = main\n[protocol "file"]\n\tallow = always\n'
    # Claude 는 file:// 마켓을 안 받는다: 가짜 https 주소를 이 컴퓨터 안 저장소로 돌려 git 복제 길을 그대로 지나가게 한다(인터넷에 안 나감)
    + '[url "file://' + ('/' if os.name == 'nt' else '') + F.replace('\\', '/') + '/"]\n\tinsteadOf = https://kit.test/\n')
CLAUDE = shutil.which('claude')
bad = []


def ck(n, ok, note=''):
    print(('통과 ' if ok else '실패 ') + n + ('' if ok else f'  ({str(note)[:600]})'), flush=True)
    if not ok:
        bad.append(n)


def run(*a, cwd=None, env=None, inp=None):
    r = subprocess.run(list(a), cwd=cwd or F, env=env or ENV, input=inp, capture_output=True, encoding='utf-8', errors='replace', timeout=120)
    return r.returncode, r.stdout, r.stderr


def cl(*a):
    return run(CLAUDE, 'plugin', *a)


def repack(ver, name):
    """꾸러미에서 버전 줄만 바꾼 사본(새 버전이 나온 때 흉내)"""
    d = os.path.join(F, 'x-' + name)
    with tarfile.open(PACK) as t:
        t.extractall(d, filter='data')
    top = os.path.join(d, os.listdir(d)[0])
    p = os.path.join(top, 'CHANGES.md')
    s = open(p, encoding='utf-8').read()
    i = s.index('\n## ')
    open(p, 'w', encoding='utf-8', newline='\n').write(s[:i] + f'\n## {ver} (2030-01-01)\n' + s[i:])
    out = os.path.join(F, name + '.tar.gz')
    with tarfile.open(out, 'w:gz') as t:
        t.add(top, arcname=os.path.basename(top))
    return out


def publish(pack):
    rc, o, e = run(sys.executable, '-I', '-B', os.path.join(REPO, 'make-plugin.py'), pack, MK)
    assert rc == 0, o + e
    run('git', 'init', '-q', cwd=MK)
    run('git', 'add', '-A', cwd=MK)
    rc, o2, e = run('git', 'commit', '-qm', o.strip(), cwd=MK)
    assert rc == 0, o2 + e


def inst():
    try:
        d = json.load(open(os.path.join(CFG, 'plugins', 'installed_plugins.json'), encoding='utf-8'))['plugins']['conductor-kit@conductor-kit'][0]
        return d['version'], d['installPath']
    except Exception as x:
        return repr(x), ''


def notice(root, ent='cli', data='data'):
    env = dict(ENV, CLAUDE_CODE_ENTRYPOINT=ent, CLAUDE_PLUGIN_ROOT=root, CLAUDE_PLUGIN_DATA=os.path.join(F, data))
    rc, o, e = run('node', os.path.join(root, 'scripts', 'new-version.mjs'), env=env, inp='{"hook_event_name":"SessionStart","source":"startup"}')
    assert rc == 0, e
    return json.loads(o) if o.strip() else None


def record(ver):
    os.makedirs(os.path.join(H, '.conductor-kit'), exist_ok=True)
    json.dump({'version': 1, 'ver': ver}, open(os.path.join(H, '.conductor-kit', 'installed.json'), 'w', encoding='utf-8'), ensure_ascii=False)


publish(PACK)
rc, o, e = cl('validate', MK)
ck('마켓 형식 검사', rc == 0, o + e)
rc, o, e = cl('validate', os.path.join(MK, 'plugins', 'conductor-kit'), '--strict')
ck('플러그인 형식 검사(엄격)', rc == 0, o + e)
rc, o, e = cl('marketplace', 'add', 'https://kit.test/market/.git')
ck('git 저장소 마켓 더하기', rc == 0, o + e)
rc, o, e = cl('install', 'conductor-kit@conductor-kit')
v1, r1 = inst()
ck('설치', rc == 0 and os.path.isfile(os.path.join(r1, 'kit', 'setup-kit.tar.gz')), (o + e, v1))
ck('꾸러미가 그대로 옴(SHA-256)', bool(r1) and hashlib.sha256(open(os.path.join(r1, 'kit', 'setup-kit.tar.gz'), 'rb').read()).hexdigest() == hashlib.sha256(open(PACK, 'rb').read()).hexdigest())
rc, o, e = cl('details', 'conductor-kit@conductor-kit')
ck('훅 하나 · 스킬 하나로 읽힘', rc == 0 and 'SessionStart' in o and 'update' in o, o + e)
print('   늘 드는 토큰:', ' '.join(x.strip() for x in o.splitlines() if 'token' in x.lower() or '토큰' in x)[:300])

ck('키트를 안 깐 컴퓨터에는 알리지 않음', notice(r1) is None)
ver = open(os.path.join(r1, 'kit', 'VERSION'), encoding='utf-8').read().strip()
record(ver)
ck('이미 같은 버전이면 알리지 않음', notice(r1) is None)
record('10판 수정 39')
ck('밤에 도는 claude -p 에는 알리지 않음', notice(r1, 'sdk-cli') is None)
n = notice(r1)
ck('옛 버전이면 한 줄 알림', bool(n) and '업데이트해 줘' in n['systemMessage'] and n['hookSpecificOutput']['hookEventName'] == 'SessionStart', n)
ck('같은 날 두 번째 세션에는 알리지 않음', notice(r1) is None)
os.remove(os.path.join(H, '.conductor-kit', 'installed.json'))
open(os.path.join(CFG, 'conductor-project'), 'w').write(H + '\n')
ck('설치 기록이 없던 옛 컴퓨터에도 알림', bool(notice(r1, data='data2')))

publish(repack('99판', 'new'))
rc, o, e = cl('marketplace', 'update', 'conductor-kit')
rc2, o2, e2 = cl('update', 'conductor-kit@conductor-kit')
v2, r2 = inst()
ck('새 버전 받기', rc == 0 and rc2 == 0 and v2 == '99.0.0' and v2 != v1, (o + e + o2 + e2, v1, v2))
record('10판 수정 40')
ck('받은 뒤 새 세션에 알림(전날 알렸어도 버전이 다르면 다시)', bool(notice(r2)))

# 스킬 2 · 3번 명령을 그대로 돌려 옛 키트를 옮기고 풀리는지
sk = open(os.path.join(r2, 'skills', 'update', 'SKILL.md'), encoding='utf-8').read()
blocks = [b.split('```')[0].replace('${CLAUDE_PLUGIN_ROOT}', r2.replace('\\', '/')) for b in sk.split('```bash\n')[1:]]
os.makedirs(os.path.join(H, 'conductor-kit'), exist_ok=True)
open(os.path.join(H, 'conductor-kit', 'PROGRESS.md'), 'w').write('old\n')
bash = shutil.which('bash')
if os.name == 'nt' and os.path.isfile(r'C:\Program Files\Git\bin\bash.exe'):
    bash = r'C:\Program Files\Git\bin\bash.exe'
rc, o, e = run(bash, '-c', blocks[0])
ck('스킬 2번: 온전한지 보기', rc == 0 and 'OK' in o, o + e)
# 옛 키트를 못 옮기는 때(백업 자리에 파일이 있음)와 꾸러미가 깨진 때: 옛 키트를 그대로 두고 멈춰야 한다
KB, KP = os.path.join(H, 'conductor-kit-backup'), os.path.join(H, 'conductor-kit', 'PROGRESS.md')
intact = lambda: os.path.isfile(KP) and open(KP).read() == 'old\n' and os.listdir(os.path.dirname(KP)) == ['PROGRESS.md']
open(KB, 'w').write('x')
rc, o, e = run(bash, '-c', blocks[1])
ck('스킬 3번: 옛 키트를 못 옮기면 그 위에 풀지 않고 멈춤', '멈춤' in o and intact(), o + e)
os.remove(KB)
broken = os.path.join(F, 'broken')
os.makedirs(os.path.join(broken, 'kit'))
open(os.path.join(broken, 'kit', 'setup-kit.tar.gz'), 'wb').write(b'x' * 40)
rc, o, e = run(bash, '-c', blocks[1].replace(r2.replace('\\', '/'), broken.replace('\\', '/')))
ck('스킬 3번: 꾸러미가 깨졌으면 옛 키트를 옮기지 않고 멈춤', '멈춤' in o and intact(), o + e)
rc, o, e = run(bash, '-c', blocks[1])
bk = [os.path.join(a, x) for a, _, b in os.walk(os.path.join(H, 'conductor-kit-backup')) for x in b if x == 'PROGRESS.md']
ck('스킬 3번: 옛 키트를 옮기고 새 키트를 풂', rc == 0 and len(bk) == 1 and os.path.isfile(os.path.join(H, 'conductor-kit', 'global', 'kit-update.py')), (o + e, bk))
rc, o, e = cl('uninstall', 'conductor-kit@conductor-kit')
ck('플러그인을 지워도 깔린 키트는 그대로', rc == 0 and os.path.isfile(os.path.join(H, 'conductor-kit', 'INSTALL.md')), o + e)
print(f'\n{len(bad)} 실패' if bad else '\n시험 모두 통과')
sys.exit(1 if bad else 0)
