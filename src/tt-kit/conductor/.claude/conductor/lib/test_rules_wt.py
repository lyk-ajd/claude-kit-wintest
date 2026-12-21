#!/usr/bin/env python3
# rules-check.sh 의 워크트리 점검(worktrees · unmerged)을 진짜 git 워크트리로 재는 시험. 맥 · 윈도우 같이 돈다.
#   python3 -I .claude/conductor/lib/test_rules_wt.py
# 보는 것: 하위 에이전트 격리 워크트리(.claude/worktrees/agent-*)는 CLAUDE.md 뒤처짐에서 빠지고, 그 커밋이 부모 쪽 브랜치에 이미
# 있으면 안 합친 기록에서도 빠진다. 부모에 없는 커밋은 그대로 잡는다. 스크래치패드 안 임시 워크트리는 둘 다에서 빠진다.
# 보통 워크트리는 전처럼 뒤처짐 · 안 합친 기록을 잡는다. 임시 폴더 하나 안에서만 만들고 끝에 지운다.
import ast, os, re, shutil, subprocess, sys, tempfile, time

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8')
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), 'rules-check.sh')
TEXT = open(SRC, encoding='utf-8').read()
PY = re.search(r"<<'PY'\n(.*?)\nPY\n", TEXT, re.S).group(1)
TREE = ast.parse(PY)

ok_n, bad = 0, []


def check(label, cond, detail=''):
    global ok_n
    if cond:
        ok_n += 1
        print('통과 ' + label)
    else:
        bad.append(label)
        print('틀림 ' + label + (': ' + str(detail) if detail else ''))


def pick(names):
    keep = [n for n in TREE.body if isinstance(n, (ast.Import, ast.ImportFrom))
            or (isinstance(n, ast.FunctionDef) and n.name in names)
            or (isinstance(n, ast.Assign) and any(getattr(t, 'id', '') == 'STALE_SEC' for t in n.targets))]
    return ast.Module(body=keep, type_ignores=[])


ns = {}
exec(compile(pick({'git', 'unmerged', 'worktrees'}), SRC, 'exec'), ns)
check('rules-check.sh 안 파이썬에서 git · unmerged · worktrees 를 꺼냄', all(k in ns for k in ('git', 'unmerged', 'worktrees')))
if 'STALE_SEC' not in ns:
    ns['STALE_SEC'] = 86400

OLD = str(int(time.time()) - 3 * 86400) + ' +0000'   # 하루 넘게 묵은 기록이어야 안 합친 기록으로 잡힌다
ENV = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.invalid', GIT_COMMITTER_NAME='t',
           GIT_COMMITTER_EMAIL='t@example.invalid', GIT_AUTHOR_DATE=OLD, GIT_COMMITTER_DATE=OLD)


def g(path, *a):
    r = subprocess.run(['git', '-C', path, *a], capture_output=True, text=True, env=ENV)
    if r.returncode:
        raise RuntimeError(' '.join(a) + ': ' + r.stderr.strip())
    return r.stdout.strip()


def commit(path, name, body):
    with open(os.path.join(path, name), 'w', encoding='utf-8') as f:
        f.write(body)
    g(path, 'add', '-A')
    g(path, 'commit', '-q', '-m', name)


tmp = tempfile.mkdtemp(prefix='rules-wt-')
try:
    root = os.path.join(tmp, 'hub')
    os.makedirs(root)
    g(root, 'init', '-q', '-b', 'main')
    commit(root, 'CLAUDE.md', '# 규칙\n')
    # 보통 워크트리 둘: feat(부모, 안 합친 커밋 A) · old(CLAUDE.md 가 뒤처짐)
    g(root, 'worktree', 'add', '-q', '-b', 'feat', os.path.join(tmp, 'wt-feat'))
    commit(os.path.join(tmp, 'wt-feat'), 'a.txt', 'A\n')
    g(root, 'worktree', 'add', '-q', '-b', 'old', os.path.join(tmp, 'wt-old'))
    commit(os.path.join(tmp, 'wt-old'), 'CLAUDE.md', '# 옛 규칙\n')
    # 하위 에이전트 워크트리 둘: agent-in(부모 feat 의 커밋 A 만) · agent-own(부모에 없는 커밋 B). 둘 다 CLAUDE.md 가 main 과 다름
    agents = os.path.join(root, '.claude', 'worktrees')
    g(root, 'worktree', 'add', '-q', '-b', 'agent-in', os.path.join(agents, 'agent-in'), 'feat')
    commit(os.path.join(agents, 'agent-in'), 'CLAUDE.md', '# 에이전트 규칙\n')
    g(os.path.join(agents, 'agent-in'), 'reset', '-q', '--hard', 'feat')   # 커밋은 부모와 같게, 아래에서 CLAUDE.md 만 작업본으로 바꿈
    with open(os.path.join(agents, 'agent-in', 'CLAUDE.md'), 'w', encoding='utf-8') as f:
        f.write('# 작업본만 다름\n')
    g(root, 'worktree', 'add', '-q', '-b', 'agent-own', os.path.join(agents, 'agent-own'))
    commit(os.path.join(agents, 'agent-own'), 'b.txt', 'B\n')
    # 세션 스크래치패드 안 임시 워크트리(안 합친 커밋 C, CLAUDE.md 다름)
    sp = os.path.join(tmp, 'claude-x', 'scratchpad', 'wt-tmp')
    g(root, 'worktree', 'add', '-q', '-b', 'tmpwork', sp)
    commit(sp, 'CLAUDE.md', '# 임시\n')

    listing = g(root, 'worktree', 'list', '--porcelain')
    check('git 이 워크트리 경로를 / 로 적음(윈도우도 같은 판정 문자열을 씀)',
          '/.claude/worktrees/agent-in' in listing and '/scratchpad/wt-tmp' in listing, listing.replace('\n', ' | ')[:300])

    n, lag, um = ns['worktrees'](root)
    names = {x[0] for x in um}
    check('워크트리 다섯을 셈', n == 5, n)
    check('보통 워크트리: CLAUDE.md 가 다른 wt-old 는 뒤처짐으로 잡음', 'wt-old' in lag, lag)
    check('하위 에이전트 워크트리는 CLAUDE.md 가 달라도 뒤처짐에서 뺌', not any(x.startswith('agent-') for x in lag), lag)
    check('스크래치패드 임시 워크트리는 뒤처짐에서 뺌', 'wt-tmp' not in lag, lag)
    check('보통 워크트리의 안 합친 기록은 그대로 잡음(wt-feat 1건)', any(x[0] == 'wt-feat' and x[1] == 1 for x in um), um)
    check('하위 에이전트 커밋이 부모 브랜치(feat)에 이미 있으면 안 합친 기록에서 뺌', 'agent-in' not in names, um)
    check('부모에 없는 하위 에이전트 커밋은 안 합친 기록으로 잡음(agent-own 1건)', any(x[0] == 'agent-own' and x[1] == 1 for x in um), um)
    check('스크래치패드 임시 워크트리는 안 합친 기록에서도 뺌', 'wt-tmp' not in names, um)
    # 부모 하나가 안 풀리면(커밋 없는 워크트리의 브랜치) git 한 번 거르기가 실패한다. 그때도 풀리는 부모로는 거른다
    ent = {x.split('\n')[0][9:]: x for x in listing.split('\n\n') if x.startswith('worktree ')}
    e_in = next(v for k, v in ent.items() if k.endswith('/agent-in'))
    e_own = next(v for k, v in ent.items() if k.endswith('/agent-own'))
    r_in = ns['unmerged'](root, e_in, ['feat', 'unborn-branch'])
    r_own = ns['unmerged'](root, e_own, ['feat', 'unborn-branch'])
    check('부모 하나가 안 풀려도(커밋 없는 브랜치) 풀리는 부모(feat)에 이미 있는 커밋은 뺌', r_in is None, r_in)
    check('부모 하나가 안 풀려도 부모에 없는 커밋은 그대로 잡음(agent-own 1건)', bool(r_own) and r_own[0] == 1, r_own)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f'맞음 {ok_n} / 틀림 {len(bad)} / 전체 {ok_n + len(bad)}')
sys.exit(1 if bad else 0)
