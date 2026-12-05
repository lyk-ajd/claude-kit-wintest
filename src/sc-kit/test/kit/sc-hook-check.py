#!/usr/bin/env python3
# 슬랙 지휘 봇의 키 지킴 훅(과 「허용 창 슬랙: 예」면 허용 창 훅)이 설정 파일마다 봇 묶음 4절 6번 꼴로 걸렸는지 본다.
# 읽기만 하고 아무것도 바꾸지 않는다. 개인 설정(~/.claude/settings.json, 다른 곳으로 가는 링크면 그 실제 파일)과
# Orca 계정 프로필 설정을 실제 파일 기준으로 한 번씩 보고, 파일마다 「키 지킴 정상」 또는 고칠 까닭을 한 줄 찍는다.
# 쓰는 법: python3 -I ~/.claude/tools/sc-hook-check.py   (끝 코드 0 = 모두 정상, 1 = 고칠 것 있음)
import sys as _io_sys
for _s in (_io_sys.stdin, _io_sys.stdout, _io_sys.stderr):  # 윈도우는 파이프 글자표가 cp949 · cp1252 라 한글이 깨지거나 훅 막기 응답이 사라진다: UTF-8 로 고정
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
import glob
import json
import os
import shlex
import sys

HOME = os.path.expanduser('~')
# 윈도우: 훅 명령은 Git Bash 가 돌려 자리가 /c/… 꼴로 적힌다(sc-hooks.py). 명령 속 자리는 그 꼴로 견주고, 파일은 윈도우 자리로 본다
WIN = os.name == 'nt'


def gb(p):
    if not WIN:
        return p
    p = os.path.abspath(p).replace('\\', '/')
    return '/' + p[0].lower() + p[2:] if len(p) > 1 and p[1] == ':' else p


def fs(p):
    """명령에 적힌 자리를 이 컴퓨터 파일 자리로(윈도우 /c/x → C:/x)."""
    if WIN and len(p) > 2 and p[0] == '/' and p[1].isalpha() and (len(p) == 2 or p[2] == '/'):
        return p[1].upper() + ':' + p[2:]
    return p


B = gb(HOME) + '/Agents/slack-conductor/'
# 껍데기(asdf · mise · nodenv 의 shims, volta)는 env 로 실제 node 를 고르고, fnm 은 셸마다 만드는 임시 링크
SHIMS = ('/shims/', '/.volta/', 'fnm_multishells') + (('/volta/', '/fnm/') if WIN else ())
GK_KEY, PH_KEY = 'slack-conductor/hooks/guard-key.mjs', 'slack-conductor/bin/perm-hook'
GKP, PHP = B + 'hooks/guard-key.mjs', B + 'bin/perm-hook'


def words(c):
    lx = shlex.shlex(c, posix=True, punctuation_chars=True)
    lx.whitespace_split = True
    try:
        return list(lx)
    except ValueError:
        return []


def exe(x):
    if WIN:   # 윈도우는 실행 권한 비트가 없다: .exe 이거나 Git Bash 가 돌리는 #! 스크립트면 실행 파일
        f = fs(x)
        if not (x.startswith('/') and os.path.isfile(f)):
            return False
        if f.lower().endswith('.exe'):
            return True
        try:
            return open(f, 'rb').read(2) == b'#!'
        except OSError:
            return False
    return x.startswith('/') and os.path.isfile(x) and os.access(x, os.X_OK)


def path_err(x, want):
    if '$' in x or x.startswith('~'):
        return f'훅 자리가 $HOME · ~ 꼴({x}): 설정의 env 로 다른 파일을 끼울 수 있어 절대 경로로'
    if not x.startswith('/'):
        return f'훅 자리가 절대 경로가 아님({x})' + (', Git Bash 꼴 /c/… 로' if WIN else '')
    if (x.lower() != want.lower()) if WIN else (x != want):
        return f'훅 자리가 이 맥 봇 자리와 다름({x})'
    return ''


def statements(c):
    """명령을 「;」 조각으로 나눈다. 큰따옴표 없는 $f · $n, 「`」 · 줄바꿈이 있으면 None(셸이 낱말을 쪼개거나 다른 것을 돌림)."""
    if any(ch in c for ch in '`\n'):
        return None, '명령 안에 「`」 · 줄바꿈'
    for v in ('f', 'n'):
        if c.count('$' + v) != c.count('"$' + v + '"'):
            return None, f'${v} 를 큰따옴표로 감싸지 않음'
    w = words(c)
    if not w:
        return None, '명령을 읽지 못함'
    st, cur = [], []
    for x in w + [';']:
        if x == ';':
            if cur:
                st.append(cur)
            cur = []
        else:
            cur.append(x)
    return st, ''


def lead_path(st, want):
    """맨 앞 f=<자리> 를 떼고 (자리, 남은 조각, 자리를 가리키는 낱말, 잘못) 을 준다. f= 가 없으면 명령 끝 낱말을 자리로 본다."""
    if st and len(st[0]) == 1 and st[0][0].startswith('f='):
        f = st[0][0][2:]
        return f, st[1:], '$f', path_err(f, want)
    f = st[-1][-1] if st and st[-1] else ''
    return f, st, f, path_err(f, want)


def judge_gk(c):
    """키 지킴 훅 명령을 기능으로 본다: 순서대로 f=<자리>? · [ -f 자리 ] || exit 0? · n=<node>? · [ -x "$n" ] || n=node? · exec? <node> <자리>.
    돌려주는 것: (잘못, 알림, node 자리, PATH 로 물러남)."""
    st, why = statements(c)
    if st is None:
        return why, [], '', False
    f, st, ref, why = lead_path(st, GKP)
    if why:
        return why, [], '', False
    i, notes, node, fb, guard = 0, [], None, False, False
    if i < len(st) and st[i] == ['[', '-f', ref, ']', '||', 'exit', '0']:
        guard, i = True, i + 1
    if i < len(st) and len(st[i]) == 1 and st[i][0].startswith('n='):
        node, i = st[i][0][2:], i + 1
        if i < len(st) and st[i] == ['[', '-x', '$n', ']', '||', 'n=node']:
            fb, i = True, i + 1
    last = st[i:]
    if not last:
        return '끝 실행 조각이 없음', [], '', False
    if len(last) != 1:
        return '모르는 조각이 있음(' + ' '.join(last[0])[:60] + ')', [], '', False
    run = last[0][1:] if last[0][:1] == ['exec'] else last[0]
    if len(run) != 2 or run[1] != ref or (node is None) == (run[0] == '$n'):
        return '끝 실행 조각이 「exec <node> <훅 자리>」 꼴이 아님(' + ' '.join(last[0])[:60] + ')', [], '', False
    if node is None:
        node = run[0]
    if not guard:
        notes.append('봇을 지우면 도구마다 훅 오류가 뜸')
    if not fb:
        notes.append('적어 둔 node 가 없어지면 훅이 꺼짐: node 를 옮기거나 판을 바꾸면 4절 6번을 다시')
    return '', notes, node, fb


def judge_ph(c):
    """허용 창 훅 명령: f=<자리>? 뒤에 「[ -x 자리 ] || exit 0; exec? 자리」 나 「[ -x 자리 ] && exec 자리; exit 0」, 또는 「exec? 자리」 하나."""
    st, why = statements(c)
    if st is None:
        return why, []
    f, st, ref, why = lead_path(st, PHP)
    if why:
        return why, []
    E = (['exec', ref], [ref])
    if len(st) == 2 and st[0] == ['[', '-x', ref, ']', '||', 'exit', '0'] and st[1] in E:
        return '', []
    if st == [['[', '-x', ref, ']', '&&', 'exec', ref], ['exit', '0']]:
        return '', []
    if len(st) == 1 and st[0] in E:
        return '', ['봇을 지우면 허용 창마다 훅 오류가 뜸']
    return '모르는 조각이 있음(' + ' '.join(' '.join(x) for x in st)[:60] + ')', []


def judge(hooks):
    bad, notes = [], []
    for ev, key, need in (('PreToolUse', GK_KEY, True), ('PermissionRequest', PH_KEY, False)):
        name = key.rsplit('/', 1)[1]
        g = [(e.get('matcher'), h) for e in hooks.get(ev, []) for h in e.get('hooks', []) if key in (h.get('command') or '')]
        if not g and not need:
            continue
        if len(g) != 1:
            bad.append(f'{name} 묶음이 {len(g)}개')
            continue
        m, h = g[0]
        c = h.get('command') or ''
        if m != '*':
            bad.append(f'{name} matcher 가 * 아님')
        if name == 'perm-hook':
            why, nt = judge_ph(c)
            if why:
                bad.append(f'{name} 훅 명령이 4절 6번 꼴과 다름({why}, 그 꼴로 바꿈)')
                continue
            notes += nt
            if h.get('timeout') != 1800:
                bad.append('perm-hook timeout 이 1800 아님')
            if not exe(PHP):
                bad.append('perm-hook 이 없거나 실행 권한 없음(4절 3번 설치를 다시)')
            continue
        why, nt, n, fb = judge_gk(c)
        if why:
            bad.append(f'{name} 훅 명령이 4절 6번 꼴과 다름({why}, 그 꼴로 바꿈)')
        elif not os.path.isfile(fs(GKP)):
            bad.append('guard-key 훅 파일이 없음(4절 3번 설치를 다시, 없으면 훅이 말없이 지나감)')
        elif not (n.startswith('/') and os.path.basename(n).lower() in (('node.exe', 'node') if WIN else ('node',))):
            bad.append(f'node 자리가 절대 경로의 node 가 아님({n})')
        elif not exe(n):
            bad.append(f'node({n})가 없어져 PATH 의 node 로 돎: 4절 6번을 다시' if fb else f'node({n})가 없어 키 지킴 훅이 돌지 못함: 4절 6번을 다시')
        elif any(x in n.lower() if WIN else x in n for x in SHIMS):
            bad.append(f'node 자리가 껍데기 · 임시 링크({n}): 4절 6번 블록이 적는 실제 자리로')
        else:
            notes += nt
    return bad, notes


def main():
    prof = (os.environ.get('APPDATA') or os.path.join(HOME, 'AppData', 'Roaming')) + '/orca' if WIN else HOME + '/Library/Application Support/orca'
    files = [HOME + '/.claude/settings.json'] + sorted(glob.glob(glob.escape(prof) + '/claude-profiles/*/home/settings.json'))
    seen, rc = set(), 0
    for p in files:
        r = os.path.realpath(p)
        if r in seen or not os.path.isfile(r):
            continue
        seen.add(r)
        rr = r.replace('\\', '/')
        where = '프로필 ' + rr.split('claude-profiles/')[1][:8] if 'claude-profiles/' in rr else '개인'
        try:
            s = json.load(open(r, encoding='utf-8'))
            bad, notes = judge(s.get('hooks') or {})
        except (OSError, ValueError, AttributeError, TypeError) as e:
            print(where, '설정을 못 읽음:', type(e).__name__, str(e)[:120])
            rc = 1
            continue
        rc |= bool(bad)
        print(where, 'JSON 정상 · 키 지킴', ', '.join(bad) or '정상' + (f'(알림: {"; ".join(notes)})' if notes else ''))
    if not seen:
        print('설정 파일이 없음: 4절 6번 첫 블록을 먼저')
        rc = 1
    return rc


if __name__ == '__main__':
    sys.exit(main())
