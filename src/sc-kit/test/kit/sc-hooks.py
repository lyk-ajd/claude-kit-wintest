#!/usr/bin/env python3
# 슬랙 지휘 봇 묶음 4절 6번: 전역 settings(와 링크가 아닌 Orca 계정 프로필 settings)에 봇 훅을 건다.
#   python3 -I ~/conductor-kit/parts/sc-hooks.py <허용 창 슬랙 예|아니오> <node 자리> <settings 파일>...
# - 키 지킴 훅(PreToolUse, matcher *)은 늘, 허용 창 훅(PermissionRequest)은 첫 인자가 「예」일 때만. 같은 줄이 있으면 그대로,
#   옛 판 줄(좁은 matcher · $HOME · node 이름)이면 그 훅만 같은 자리에서 새 줄로 바꾼다(다른 훅 줄 · 다른 칸은 그대로).
# - 그 설정에 장치 고치기 막기(묶음 3 결정 (더), permissions.deny 의 훅 줄)가 켜져 있으면 봇 설치 폴더 줄도 deny 에 더한다.
#   고치기 막기 규칙은 Claude 의 Edit · Write 도구와 셸 쓰기만 막고 python 같은 스크립트는 막지 못한다(실수 막기용).
# - 바꾸기 전 사본(<파일>.bak-<시각>)을 두고, 다 쓴 판이 JSON 으로 읽힐 때만 바꿔 놓는다.
# 블록 안 heredoc 이 아니라 파일인 까닭: 키 지킴 훅이 이미 걸린 맥에서는 설정 파일을 고치는 heredoc 코드가 막히고, 편집 도구는
#   고치기 막기 규칙에 막힌다. 이 파일을 설정 경로와 함께 돌리면 키 지킴 훅이 사람에게 허용 창으로 묻는다(사람이 보고 예).
# 윈도우: Claude Code 가 훅 명령을 Git Bash 로 돌리므로 훅 · node 자리를 Git Bash 꼴(C:\x → /c/x)로 적는다. 부를 때는 py -3 -X utf8 -I.
import json, os, shlex, shutil, subprocess, sys, time

for _s in (sys.stdout, sys.stderr):  # 윈도우 파이프 글자표(cp949 · cp1252)에서 한글 줄이 깨지거나 멈추지 않게
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
WIN = os.name == 'nt'


def gb(p):
    """윈도우 경로를 Git Bash 가 읽는 꼴로(드라이브 C: 는 /c, \\ 는 /). 맥은 그대로."""
    if not WIN:
        return p
    p = os.path.abspath(p).replace('\\', '/')
    return '/' + p[0].lower() + p[2:] if len(p) > 1 and p[1] == ':' else p


DENY_ON = ('Edit(~/.claude/hooks/*.mjs)', 'Edit(//**/.claude/hooks/**)')   # 결정 (더)의 훅 줄(키트 줄 · 더 넓게 막는 꼴): 있으면 고치기 막기를 고른 것
DENY_BOT = 'Edit(~/Agents/slack-conductor/**)'   # 봇 설치 폴더(봇 코드 · 설정)를 편집 도구 · 셸 쓰기로 고치지 못하게

if len(sys.argv) < 4 or sys.argv[1] not in ('예', '아니오'):
    sys.exit('쓰는 법: sc-hooks.py <예|아니오> <node 자리> <settings 파일>...')
perm, node, seen = sys.argv[1] == '예', sys.argv[2], set()
if WIN:
    ok = lambda x: os.path.isabs(x) and os.path.isfile(x) and x.lower().endswith('.exe')
    if node and not node.lower().endswith('.exe') and os.path.isfile(node + '.exe'):
        node += '.exe'   # Git Bash 의 type -P node 는 .exe 를 뗀 자리를 줌
    if ok(node):   # 윈도우 껍데기(volta · fnm · nvm-windows 링크)도 실제 자리로
        r = subprocess.run([node, '-p', 'process.execPath'], capture_output=True, text=True).stdout.strip()
        node = r if ok(r) else node
else:
    ok = lambda x: x.startswith('/') and os.path.isfile(x) and os.access(x, os.X_OK)
if not ok(node):
    sys.exit('node 실행 파일 자리를 못 찾음(PATH 에 없음): 아무것도 바꾸지 않음. node 를 깐 뒤 다시')
# 껍데기(asdf · mise · nodenv 의 shims, volta)는 env 로 실제 node 를 고르고 fnm 은 셸마다 임시 링크라, 실제 node 자리를 받아 적는다
if any(x in node for x in ('/shims/', '/.volta/', 'fnm_multishells')):
    r = subprocess.run([node, '-p', 'process.execPath'], capture_output=True, text=True).stdout.strip()
    if not ok(r):
        sys.exit('node 껍데기(' + node + ')에서 실제 자리를 못 받음: 아무것도 바꾸지 않음')
    node = r
if any(x in node for x in ('/.nvm/', '/fnm/', '/.asdf/', '/.volta/', '/mise/', '/.nodenv/')):
    print('알림: node 가 판마다 다른 자리(' + node + '). 그 판을 지우면 키 지킴 훅은 PATH 의 node 로 돎(확인 블록이 알림), node 판을 바꾸면 이 블록을 다시')
B, q = gb(os.path.expanduser('~')) + '/Agents/slack-conductor/', shlex.quote
# node 자리가 없어지면(판 지움) 훅이 말없이 꺼지지 않게 그때만 PATH 의 node 로 돈다
want = [('PreToolUse', 'slack-conductor/hooks/guard-key.mjs', {'type': 'command', 'command': f'f={q(B + "hooks/guard-key.mjs")}; [ -f "$f" ] || exit 0; n={q(gb(node))}; [ -x "$n" ] || n=node; exec "$n" "$f"'})]
if perm:
    want.append(('PermissionRequest', 'slack-conductor/bin/perm-hook', {'type': 'command', 'timeout': 1800, 'command': f'f={q(B + "bin/perm-hook")}; [ -x "$f" ] || exit 0; exec "$f"'}))
for p in sys.argv[3:]:
    p = os.path.realpath(p)   # 프로필이 개인 설정으로 가는 링크면 한 번만
    if p in seen or not os.path.isfile(p):
        continue
    seen.add(p)
    pp = p.replace('\\', '/')
    print('설정:', '개인' if 'claude-profiles/' not in pp else '프로필 ' + pp.split('claude-profiles/')[1][:8])
    s = json.load(open(p, encoding='utf-8'))
    H = s.setdefault('hooks', {})
    # 키 지킴 훅이 아직 없으면 봇을 처음(또는 지운 뒤 다시) 거는 것: 지난 기록의 「사람이 지운 봇 줄」은 보지 않는다
    fresh = not any('slack-conductor/hooks/guard-key.mjs' in (h.get('command') or '') for e in H.get('PreToolUse') or [] for h in e.get('hooks') or [])
    new = False
    for ev, key, hk in want:
        arr = H.setdefault(ev, [])
        hits = [(e, h) for e in arr for h in e.get('hooks', []) if key in (h.get('command') or '')]
        if len(hits) == 1 and hits[0][0].get('matcher') == '*' and hits[0][1] == hk:
            print('이미 있음:', ev, key)
            continue
        # 옛 판 줄이면 그 훅만 빼고 같은 자리에 새 줄 하나(같은 묶음의 다른 훅 · 다른 묶음은 그대로)
        at = arr.index(hits[0][0]) if hits else len(arr)
        for e, h in hits:
            e['hooks'].remove(h)
        arr[:] = [e for e in arr if e.get('hooks') or not any(e is x for x, _ in hits)]
        arr.insert(min(at, len(arr)), {'matcher': '*', 'hooks': [hk]})
        new = True
        print(f'바꿈(옛 줄 {len(hits)}개를 새 줄로):' if hits else '더함:', ev, key)
    pm = s.get('permissions')
    deny = pm.get('deny') if isinstance(pm, dict) else None
    # merge-settings 와 같은 기록(state/kit-deny.json): 전에 넣은 봇 줄이 지금 없으면 사람이 /permissions 로 지운 것이라 다시 넣지 않는다
    kd_path = os.path.join(os.path.dirname(os.path.realpath(p)), 'state', 'kit-deny.json')
    try:
        kd = json.load(open(kd_path, encoding='utf-8'))
        kd = kd if isinstance(kd, dict) else {}
    except (OSError, ValueError):
        kd = {}
    kd_new = False
    if isinstance(deny, list) and any(x in deny for x in DENY_ON):
        if DENY_BOT in deny:
            print('이미 있음: permissions.deny 봇 폴더 고치기 막기')
        elif DENY_BOT in (kd.get('added') or []) and not fresh:
            print('건너뜀: permissions.deny 봇 폴더 줄(전에 넣었는데 지금 없어 사람이 지운 것으로 봄, 다시 켜려면 merge-settings.py --deny --write 뒤 이 블록을 다시)')
        else:
            deny.append(DENY_BOT)
            new = kd_new = True
            print('더함: permissions.deny', DENY_BOT, '(봇 폴더를 편집 도구 · 셸 쓰기로 고치지 못하게)')
    if new:
        shutil.copy(p, p + time.strftime('.bak-%Y%m%d-%H%M%S'))
        t = p + '.tmp-sc'   # 임시 파일도 처음부터 원본 권한(600 등)으로, 다 쓴 판이 JSON 으로 읽힐 때만 바꿔 놓고, 실패하면 지움
        if os.path.lexists(t):
            os.unlink(t)
        fd = os.open(t, os.O_WRONLY | os.O_CREAT | os.O_EXCL, os.stat(p).st_mode & 0o777)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as w:
                w.write(json.dumps(s, ensure_ascii=False, indent=2) + '\n')
            shutil.copymode(p, t)
            json.load(open(t, encoding='utf-8'))
            os.replace(t, p)
        except BaseException:
            if os.path.lexists(t):
                os.unlink(t)
            raise
        if kd_new:
            kd['added'] = sorted(set(kd.get('added') or []) | {DENY_BOT})
            kd.setdefault('off', False)
            os.makedirs(os.path.dirname(kd_path), exist_ok=True)
            with open(kd_path + '.tmp-sc', 'w', encoding='utf-8') as w:
                w.write(json.dumps(kd, ensure_ascii=False, indent=1) + '\n')
            os.replace(kd_path + '.tmp-sc', kd_path)
