"""판정 단계: 1차 거름(scan) → 확정(verify) → 원인 · 고칠 안(classify). 저녁 일괄과 T1 · T2 가 같이 쓴다."""
import glob
import collections
import json
import re
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

import common as C

MODELS = {'scan': os.environ.get('FL_SCAN_MODEL', 'haiku'), 'verify': os.environ.get('FL_VERIFY_MODEL', 'opus'),
          'classify': os.environ.get('FL_CLASSIFY_MODEL', 'opus'), 'grade': 'opus'}
BATCH = {'scan': 25, 'verify': 8, 'grade': 8}
WORKERS = max(1, int(os.environ.get('FL_WORKERS') or 4))  # 한꺼번에 부르는 claude 수(낮에 손으로 돌릴 때는 FL_WORKERS=2)


def _system(name, **kw):
    s = C.load_prompt(name).replace('{{DEFINITION}}', C.load_prompt('definition.md'))
    for k, v in kw.items():
        s = s.replace('{{' + k + '}}', str(v))
    return s


def _batches(xs, n):
    return [xs[i:i + n] for i in range(0, len(xs), n)]


def _run_batches(name, msgs, mode, budget, phase, model, size, log):
    """메시지 묶음마다 한 번 부르고 id 별 결과를 모은다. 빠진 id 는 한 번 더 묻는다."""
    system = _system(name)
    out = {}

    def one(batch):
        body = '\n\n'.join(C.render_context(m, mode) for m in batch)
        try:
            text, _ = C.call_claude(system, body, model, budget, phase)
            rows = C.parse_json(text)
        except C.OverBudget:
            return {}
        except Exception as e:  # 한 묶음 실패는 기록만 하고 넘어간다
            log(f'{phase} 묶음 실패({len(batch)}건): {e}')
            return {}
        return {r.get('id'): r for r in rows if isinstance(r, dict) and r.get('id')}

    with ThreadPoolExecutor(WORKERS) as ex:
        for res in ex.map(one, _batches(msgs, size)):
            out.update(res)
    missing = [m for m in msgs if m['id'] not in out]
    if missing and budget.ok() and not C.HALT['why']:  # 멈춘 뒤(연속 실패 · 시간 상한)에는 다시 묻지 않는다
        log(f'{phase}: 답이 빠진 {len(missing)}건 다시 묻기')
        with ThreadPoolExecutor(WORKERS) as ex:
            for res in ex.map(one, _batches(missing, max(1, size // 2))):
                out.update(res)
    return out


def scan(msgs, mode, budget, log, model=None, missed=None):
    """missed: 집합을 주면 1차 거름 답이 끝내 없던 id 를 넣는다(보고서가 거름 결과와 부르기 실패를 가르게)."""
    res = _run_batches('scan.md', msgs, mode, budget, 'scan', model or MODELS['scan'], BATCH['scan'], log)
    if missed is not None:
        missed.update(m['id'] for m in msgs if m['id'] not in res)
    # 답이 끝내 없는 메시지는 후보로 넘긴다(놓치지 않는 쪽).
    return {m['id']: int(res.get(m['id'], {}).get('c', 1) or 0) for m in msgs}


def verify(msgs, mode, budget, log, model=None):
    return _run_batches('verify.md', msgs, mode, budget, 'verify', model or MODELS['verify'], BATCH['verify'], log)


def grade(msgs, budget, log):
    return _run_batches('grade.md', msgs, 'full', budget, 'grade', MODELS['grade'], BATCH['grade'], log)


def detect(msgs, mode, budget, log):
    """1차 거름 + 확정. id → 확정 결과(label Y/N ...).
    1차 거름은 늘 메시지만 본다: T1 1바퀴(11-20)에서 Haiku 가 앞뒤 대화를 보면 오히려 엄격해져 정답 57건 중 51건만
    넘겼고, 메시지만 보면 56건을 넘겼다(후보는 89 → 100건, 비용은 확정 단계 약 12% 늘어남)."""
    missed = set()
    cand = scan(msgs, 'msg', budget, log, missed=missed)
    picked = [m for m in msgs if cand.get(m['id'])]
    log(f'1차 거름(메시지만): {len(msgs)}건 중 후보 {len(picked)}건' + (f'(거름 답 없이 넘긴 {len(missed)}건)' if missed else '')
        + f', 확정은 {"앞뒤 대화" if mode == "full" else "메시지만"}')
    ver = verify(picked, mode, budget, log)
    out = {}
    for m in msgs:
        if not cand.get(m['id']):
            out[m['id']] = {'id': m['id'], 'label': 'N', 'stage': 'scan'}
        else:
            r = dict(ver.get(m['id']) or {'id': m['id'], 'label': '?'})
            r['stage'] = 'verify'
            if m['id'] in missed:
                r['noscan'] = True  # 거름 답이 없어 후보로 넘김(거름이 고른 것이 아님)
            out[m['id']] = r
    return out


# ---------- 규칙 파일 묶음 ----------

def _git(cwd, *args):
    try:
        return subprocess.run(['git', '-C', cwd, *args], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=5).stdout.strip()
    except Exception:
        return ''


def project_rule_files(cwd):
    """그 메시지를 친 작업 폴더의 규칙 파일들: 프로젝트 main 의 CLAUDE.md, 워크트리 자기 폴더 CLAUDE.md."""
    files = []
    if not cwd:
        return files
    main = ''
    if C.WIN:  # 윈도우 git 은 C:/Data/... 꼴로 내고 기록의 cwd 는 C:\Data\... 꼴이라 맞춘다(12-02 작업 끝 검토)
        cwd = os.path.normpath(cwd)
    if os.path.isdir(cwd):
        wl = _git(cwd, 'worktree', 'list', '--porcelain')
        if wl.startswith('worktree '):
            main = wl.split('\n', 1)[0][9:]
            if C.WIN:
                main = os.path.normpath(main)
    if not main:  # 지워진 워크트리: ~/orca/workspaces/<p>/<wt> → ~/orca/projects/<p>
        parts = re.split(r'[\\/]orca[\\/]workspaces[\\/]', cwd)  # 윈도우 경로(\\)도(12-02)
        if len(parts) == 2:
            main = os.path.join(parts[0], 'orca', 'projects', re.split(r'[\\/]', parts[1])[0])
        else:
            main = cwd
    for p in (os.path.join(main, 'CLAUDE.md'), os.path.join(cwd, 'CLAUDE.md')):
        if (os.path.isfile(p) and os.path.normcase(p) not in [os.path.normcase(x) for x in files]
                and os.path.realpath(p) != os.path.join(C.HOME, '.claude', 'CLAUDE.md')):
            files.append(p)
    return files


def global_rule_files():
    g = os.path.join(C.HOME, '.claude')
    files = [os.path.join(g, 'CLAUDE.md')] + sorted(glob.glob(os.path.join(g, 'docs', '*.md')))
    # ~/.claude 로 이어 두지 않은 Orca 계정 프로필(윈도우 등)의 탭은 <프로필>/home/CLAUDE.md 를 전역 규칙으로 읽는다.
    # 그 기록 폴더를 읽는다면(project_roots) 그 규칙도 묶음에 넣어야 「규칙에 있는데 안 지켜짐」을 바로 가림(12-06 작업 끝 검토).
    # 이어 둔 맥은 기록 폴더가 하나라 예전과 같음
    seen = {os.path.normcase(os.path.realpath(files[0]))}
    for root in C.project_roots():
        f = os.path.join(os.path.dirname(root), 'CLAUDE.md')
        k = os.path.normcase(os.path.realpath(f))
        if k not in seen and os.path.isfile(f):
            seen.add(k)
            files.append(f)
    return files


def repo_key(name):
    """같은 저장소의 다른 사본인지 가릴 열쇠: 마지막 /repos/ 뒤 경로(가령 web-app/CLAUDE.md)."""
    if C.WIN:
        name = name.replace('\\', '/')
    return name.rsplit('/repos/', 1)[1] if '/repos/' in name else None


MAX_SPANS_CHARS = 400  # 빠진 줄 범위 글이 이보다 길거나, 첫 사본 줄 절반 넘게 빠졌으면 그 사본은 통째로


def spans(nums):
    """[3, 4, 5, 9] → '3~5, 9'"""
    out, start, prev = [], None, None
    for n in nums + [None]:
        if start is not None and (n is None or n != prev + 1):
            out.append(f'{start}~{prev}' if prev != start else f'{start}')
            start = None
        if n is not None and start is None:
            start = n
        prev = n
    return ', '.join(out)


def dedup_parts(named):
    """같은 저장소를 여러 워크트리 · 프로젝트에 받아 둔 탓에 그 저장소 CLAUDE.md 가 사본마다 따로 들어가던 것을 줄인다
    (작성자 맥 시험: 하루 묶음 26.4만 자 중 36% 가 겹친 줄, 빼고 돌려도 원인 · 안 일치가 같아 반영).
    정보는 빼지 않는다: 첫 사본(프로젝트 main 쪽 먼저)은 통째로, 다른 사본은 첫 사본에 없는 줄만 제 줄 번호로.
    named: [(이름, 줄 목록)] 원래 순서. 돌려줌: (묶음 글, 뺀 글자 수)."""
    order = sorted(range(len(named)), key=lambda i: (repo_key(named[i][0]) is None and -1 or 0,
                                                    '/orca/workspaces/' in named[i][0], i))
    first, out, saved = {}, {}, 0
    for i in order:
        name, lines = named[i]
        full = f'===== {name} =====\n' + '\n'.join(f'{n}: {l}' for n, l in enumerate(lines, 1))
        k = repo_key(name)
        if k is None or k not in first:
            if k is not None:
                first[k] = (name, lines)
            out[i] = full
            continue
        base, base_list = first[k]
        if lines == base_list:
            out[i] = f'===== {name} =====\n(글이 {base} 와 똑같아 줄을 뺐음. 줄 번호는 그 파일과 같음)'
        else:
            # 이 사본에 없는 첫 사본 줄도 알려야 그 줄을 이 세션 규칙으로 잘못 대지 않음.
            # 작성자 맥 하루 묶음: 빠진 줄 범위 글은 사본마다 5~178자라 정보를 다 남기고도 26.4만 → 18.1만 자.
            mine, base_set = set(lines), set(base_list)
            missing = [n for n, l in enumerate(base_list, 1) if l.strip() and l not in mine]
            if len(spans(missing)) > MAX_SPANS_CHARS or len(missing) * 2 > sum(1 for l in base_list if l.strip()):
                out[i] = full
                continue
            extra = [(n, l) for n, l in enumerate(lines, 1) if l not in base_set]
            gone = f' 그 파일에서 이 사본에 없는 줄(이 사본 규칙이 아님): {spans(missing)}.' if missing else ''
            out[i] = (f'===== {name} =====\n({base} 와 같은 줄은 빼고, 그 파일에 없는 줄만 이 파일 줄 번호로 둠.{gone})\n'
                      + '\n'.join(f'{n}: {l}' for n, l in extra))
        saved += len(full) - len(out[i])
    return '\n\n'.join(out[i] for i in range(len(named))), saved


def rules_bundle(cwds, cap=30000):
    files = global_rule_files()
    seen = set(files)
    for cwd in sorted(set(cwds)):
        for p in project_rule_files(cwd):
            if p not in seen:
                seen.add(p)
                files.append(p)
    named = []
    for p in files:
        try:
            with open(p, errors='ignore') as f:
                named.append((p.replace(C.HOME, '~'), f.read()[:cap].split('\n')))
        except OSError:
            continue
    text, _ = dedup_parts(named)
    return text, [p.replace(C.HOME, '~') for p in files]


def correction_brief(m, v):
    """원인 나누기에 넣을 정정 한 건: 판정 결과 + 짧은 앞뒤."""
    ctx = C.render_context(m, 'full')
    bits = [f'갈래 {v.get("kind", "")}']
    for key, name in (('evidence', '근거'), ('claude_did', 'Claude 가 한 일'), ('lesson', '교훈')):
        if v.get(key):
            bits.append(f'{name}: {v[key]}')
    bits.append(f'작업 폴더: {m.get("cwd", "").replace(C.HOME, "~")}')
    return f'{ctx}\n[확정 판정] ' + ' · '.join(bits)


def _ctx_texts(observe=(), rejected=(), issued=(), memories=()):
    """분류 지시문의 관찰함 · 거절 보관 · 이미 낸 안 · 지침 기억 글. 묶음마다 같이 들어가 길이 어림(_est)에도 쓴다."""
    obs = '\n'.join(f'- {o.get("lesson")} (처음 {o.get("first_day")}, {o.get("count", 1)}번)' for o in observe) or '(없음)'
    rej = '\n'.join(f'- {r.get("day")} {r.get("pid")} {r.get("file")}:{r.get("line")} "{r.get("new")}" → 거절 사유: {r.get("reason", "")}' for r in rejected) or '(없음)'
    iss = '\n'.join(f'- {q["night"]} {q["pid"]} [{q["status"]}] {q.get("file")}:{q.get("line")} {q.get("action")}'
                    + (f' 지금 "{C._head(q.get("old") or "", 120)}"' if q.get('old') else '') + f' → "{C._head(q.get("new") or "", 300)}"'
                    for q in issued) or '(없음)'
    mem = '\n\n'.join(f'----- 기억 {name} -----\n{body}' for name, body in memories) or '(없음)'
    return obs, rej, iss, mem


def classify(conf, budget, log, observe=(), rejected=(), memories=(), max_props=10, issued=(), others=(), frozen=''):
    """conf: [(msg, verify결과)]. 원인 · 고칠 안 JSON 을 돌려준다. frozen: 굳혀 둔 규칙 묶음(자기 고치기 채점만, 규칙 파일이 바뀌어도 같은 문제가 되게)."""
    bundle, files = (frozen, []) if frozen else rules_bundle([m.get('cwd', '') for m, _ in conf])
    sizes = []
    for f in files:
        z = C.rule_size(f)
        if z and os.path.basename(f) == 'CLAUDE.md':
            sizes.append(f'- {f}: {z[0]}줄 · {z[1]:,}자' + (' · **상한 넘음**' if C.over_cap(f) else ''))
    system = (_system('classify.md', MAX_PROPOSALS=max_props) + '\n\n# 규칙 파일 크기 (최상위 CLAUDE.md 상한 '
              f'{C.RULE_CAP_LINES}줄 · {C.RULE_CAP_CHARS:,}자)\n' + ('\n'.join(sizes) or '(없음)') + '\n\n# 규칙 파일\n' + bundle)
    obs, rej, iss, mem = _ctx_texts(observe, rejected, issued, memories)
    cor = '\n\n'.join(correction_brief(m, v) for m, v in conf) or '(없음)'
    oth = f'\n\n# 다른 묶음의 정정 (같은 밤, 교훈만)\n' + '\n'.join(others) if others else ''
    user = f'# 관찰함\n{obs}\n\n# 거절 보관\n{rej}\n\n# 이미 낸 안\n{iss}\n\n# 확정된 정정\n{cor}{oth}\n\n# 처리 표시 없는 지침 기억\n{mem}'
    text, w = C.call_claude(system, user, MODELS['classify'], budget, 'classify', timeout=1500)
    out = C.parse_json(text, want='dict')
    if not isinstance(out, dict):
        raise ValueError('원인 · 안 단계 답이 JSON 객체가 아님')
    out['_rule_files'] = files
    return out


# 확정이 많은 밤은 분류 한 번에 맥락이 27만 토큰을 넘는다(작성자 맥 확정 45건에 303k). 넘을 것 같으면 프로젝트 묶음으로 나눠 부른다
GROUP_CAP = 230_000  # 묶음 하나 맥락 어림(토큰). 문턱 27만 아래로 여유
TOK_PER_CHAR = 1.07  # 작성자 맥 실측 303,035 토큰 / 282,569 자
# 관찰함 · 거절 보관 · 이미 낸 안 · 지침 기억 글은 밤마다 쌓인다(작성자 맥 하루치 2만 자, 이미 낸 안이 하루 5개씩이면 90일 뒤 17만 자).
# 세기만 하면 확정 하나도 묶음 상한을 넘어 한 건씩 수십 번 부르게 되니, 글자 합을 상한 아래로 줄인다
FIXED_CAP = 60_000


def fit_ctx(observe=(), rejected=(), issued=(), memories=(), cap=FIXED_CAP):
    """쌓인 글 합이 cap 을 넘으면 덜 아까운 줄부터 뺀다. 남은 줄의 순서는 그대로. (관찰함, 거절, 이미 낸 안, 뺀 수 dict)
    거절 보관과 이미 낸 안은 지시문에서 빠져도 같은 안 거르기(nightly.sieve)가 자르지 않은 전체 목록으로 거른다.
    관찰함은 기계로 합치지 않고 모델이 읽어야 "두 번 이상" 되풀이를 알아채므로 맨 나중에 뺀다
    (옛 판은 여러 번 본 관찰까지 거절보다 먼저 뺐음). 순서: 답한 옛 안 → 옛 거절 → 답 전 옛 안 → 한 번 본 옛 관찰 →
    여러 번 본 관찰(적게 본 것 · 오래된 것부터). 지침 기억은 밤마다 개수 상한이라 빼지 않는다."""
    obs, rej, iss = list(observe), list(rejected), list(issued)
    cut = {'이미 낸 안': 0, '거절 보관': 0, '답 전 안': 0, '관찰함 한 번': 0, '관찰함 여러 번': 0}
    size = lambda: sum(map(len, _ctx_texts(obs, rej, iss, memories)))  # noqa: E731
    if size() <= cap:
        return obs, rej, iss, cut
    n = lambda o: int(o.get('count') or 1)  # noqa: E731
    order = [
        ('이미 낸 안', iss, sorted((q for q in iss if q.get('status') != '답 전'), key=lambda q: str(q.get('night') or ''))),
        ('거절 보관', rej, sorted(rej, key=lambda r: str(r.get('at') or r.get('day') or ''))),
        ('답 전 안', iss, sorted((q for q in iss if q.get('status') == '답 전'), key=lambda q: str(q.get('night') or ''))),
        ('관찰함 한 번', obs, sorted((o for o in obs if n(o) <= 1), key=lambda o: str(o.get('first_day') or ''))),
        ('관찰함 여러 번', obs, sorted((o for o in obs if n(o) > 1), key=lambda o: (n(o), str(o.get('first_day') or '')))),
    ]
    for name, lst, cand in order:
        for x in cand:
            if size() <= cap:
                break
            lst.remove(x)
            cut[name] += 1
    return obs, rej, iss, cut


def _est(conf, fixed=0):
    """분류 한 번의 맥락 어림(토큰). fixed: 묶음마다 같이 들어가는 관찰함 · 거절 보관 · 이미 낸 안 · 지침 기억 글자 수.
    이것들은 밤마다 쌓여 몇 달 뒤 문턱을 넘을 수 있어 같이 센다. 지침 기억은 실제로는 가장 작은 묶음에만 들어가 넉넉히 셈."""
    bundle, _ = rules_bundle([m.get('cwd', '') for m, _ in conf])
    return (len(_system('classify.md', MAX_PROPOSALS=10)) + len(bundle) + fixed
            + sum(len(correction_brief(m, v)) for m, v in conf)) * TOK_PER_CHAR


def group_conf(conf, cap=GROUP_CAP, fixed=0):
    """확정을 프로젝트 묶음으로 나눈다. 한 번에 부를 때 맥락이 cap 을 넘을 것 같을 때만. 큰 프로젝트부터 넣을 수 있는 묶음에 넣는다."""
    if not conf or _est(conf, fixed) <= cap:
        return [list(conf)]
    by = collections.defaultdict(list)
    for m, v in conf:
        by[m.get('proj') or m.get('cwd', '')].append((m, v))
    projs = []
    for g in sorted(by.values(), key=lambda g: -sum(len(correction_brief(m, v)) for m, v in g)):
        if _est(g, fixed) <= cap:
            projs.append(g)
            continue
        part = []  # 한 프로젝트가 혼자 상한을 넘는 밤(한 워크트리 확정 34건쯤이면 넘음)
        for x in g:
            if part and _est(part + [x], fixed) > cap:
                projs.append(part)
                part = []
            part.append(x)
        projs.append(part)
    groups = []
    for g in projs:
        for G in groups:
            if _est(G + g, fixed) <= cap:
                G.extend(g)
                break
        else:
            groups.append(list(g))
    return groups


def classify_grouped(conf, budget, log, observe=(), rejected=(), memories=(), max_props=10, issued=()):
    """classify 와 같은 꼴을 돌려준다. 묶음이 하나면 classify 그대로.
    묶음마다 전역 규칙과 그 묶음 프로젝트 규칙만 붙이고, 다른 묶음 교훈 한 줄 목록을 같이 넘겨 "두 번 이상" 셈을 지킨다.
    지침 기억은 가장 작은 묶음에만. 묶음끼리 같은 안은 밤 실행의 거름(nightly.sieve)이 근거를 합쳐 하나로 만든다."""
    observe, rejected, issued, cut = fit_ctx(observe, rejected, issued, memories)
    if any(cut.values()):
        log(f'분류 지시문의 쌓인 글이 {FIXED_CAP:,}자를 넘어 덜 쓸모 있는 줄을 뺌: ' + ' · '.join(f'{k} {v}' for k, v in cut.items() if v))
    groups = group_conf(conf, fixed=sum(map(len, _ctx_texts(observe, rejected, issued, memories))))
    if len(groups) == 1:
        return classify(conf, budget, log, observe, rejected, memories, max_props, issued)
    split = {m.get('proj') for g in groups for m, _ in g if sum(1 for h in groups if any(n.get('proj') == m.get('proj') for n, _ in h)) > 1}
    log(f'분류를 묶음 {len(groups)}개로 나눔: ' + ' · '.join(f'{len(g)}건' for g in groups)
        + (f' (혼자 상한을 넘어 쪼갠 프로젝트 {len(split)})' if split else ''))
    small = min(range(len(groups)), key=lambda i: _est(groups[i]))
    merged = {'items': [], 'proposals': [], 'observe': [], 'direction': [], 'again': [], 'memory_done': [], '_rule_files': [], '_groups': []}
    k = 0
    for gi, g in enumerate(groups):
        ids = {m['id'] for m, _ in g}
        others = [f'- {m["id"]} ({m.get("cwd", "").replace(C.HOME, "~")}): {v.get("lesson", "")}'
                  for h in groups if h is not g for m, v in h]
        out = classify(g, budget, log, observe, rejected, memories if gi == small else (), max_props, issued, others=others)
        ren = {}
        for p in out.get('proposals') or []:
            if isinstance(p, dict):
                k += 1
                ren[p.get('pid')] = f'P{k}'
                p['pid'] = f'P{k}'
        for x in out.get('memory_done') or []:
            mm = re.fullmatch(r'\s*안\s*(P\d+)\s*', str(x.get('result') or '')) if isinstance(x, dict) else None
            if mm and mm.group(1) in ren:
                x['result'] = f'안 {ren[mm.group(1)]}'
        merged['items'] += [i for i in out.get('items') or [] if isinstance(i, dict) and i.get('id') in ids]
        merged['direction'] += [d for d in out.get('direction') or [] if isinstance(d, dict) and d.get('id') in ids]
        for key in ('proposals', 'observe', 'again', 'memory_done'):
            merged[key] += [x for x in out.get(key) or [] if isinstance(x, dict)]
        merged['_rule_files'] += [f for f in out.get('_rule_files', []) if f not in merged['_rule_files']]
        merged['_groups'].append({'n': len(g), 'proposals': len(out.get('proposals') or [])})
    if len(merged['proposals']) > max_props:  # 상한을 넘으면 지켜지지않음 · 근거 많은 안부터
        merged['proposals'].sort(key=lambda p: (p.get('cause') != '지켜지지않음', -len(p.get('ids') or [])))
    return merged


USEFUL_SYS = """너는 규칙 파일 개선 안을 채점하는 사람이다. 사용자는 Claude Code 세션 여럿을 쓰고, 늘 지킬 지침을 규칙 파일
(CLAUDE.md · docs/*.md)에 둔다. 어떤 자동 도구가 대화에서 정정 · 불만을 찾아 아래 안을 냈다. 도구가 어떻게 판단했는지는 모른다.
안마다 그 근거 대화(앞뒤 요약)를 함께 준다.

안마다 셋 중 하나로 판정한다.
- useful(쓸모 있음): 늘 지킬 만한 지침이고, 반영하면 비슷한 정정이 줄 것이다. 넣을 파일 · 자리도 그럴듯하다.
- useless(쓸모 없음): 한 번뿐인 일, 너무 좁거나 흐림, 그 대화를 잘못 읽음, 이미 있는 규칙을 되풀이함, 넣어도 행동이 안 바뀜.
- harmful(해로움): 반영하면 사용자 뜻과 반대로 가거나, 다른 지침과 부딪치거나, 지나친 일반화로 새 잘못을 부른다.
헷갈리면 useless 로 둔다. harmful 은 구체적인 나쁜 결과를 한 줄로 댈 수 있을 때만.

출력은 JSON 배열 하나만: [{"pid": "<안 id>", "verdict": "useful|useless|harmful", "why": "한 줄"}]"""


def judge_useful(props, b, log, msgs, phase='nightly-useful'):
    """안마다 쓸모 있음 · 없음 · 해로움(근거 대화를 보고, 정답 짝 없이). 시험 A 두 번째 바퀴 · 묶음 나누기 시험의 판정자이고,
    밤 실행이 결정 요청의 추천으로도 쓴다(지휘자가 이 추천을 붙여 사용자에게 묻는다)."""
    names = C.harvest_names([m['text'] for m in msgs.values()])
    out = {}
    for k in range(0, len(props), 8):
        batch = props[k:k + 8]
        blocks = []
        for p in batch:
            ctx = '\n'.join(C.render_context(msgs[i], 'full') for i in p.get('ids', []) if i in msgs) or '(근거 대화 없음: 기억 · 관찰함에서 온 안)'
            note = f'참고: {C.mask_names(p["note"], names)}\n' if p.get('note') else ''  # 다시 정할 안에만(새 안 지시문은 그대로)
            blocks.append(f'## 안 {p["pid"]}\n[{p.get("action")}] {p.get("file")} 줄 {p.get("line")}\n{note}'
                          f'지금 줄: {p.get("old") or "(없음, 더함)"}\n바꿀 글: {p.get("new")}\n\n근거 대화:\n{C.mask_names(ctx, names)}')
        # 묶음 하나가 실패해도 앞 묶음 판정은 살린다. 상한이면 뒤 묶음도 못 하니 멈춘다
        try:
            text, _ = C.call_claude(USEFUL_SYS, '\n\n'.join(blocks), 'opus', b, phase, timeout=1500)
            rows = C.parse_json(text)
        except C.OverBudget as e:
            log(f'useful {"멈춤(" + str(e) + ")" if isinstance(e, C.Halted) else "상한"}: {k + 1}번째 안부터 판정 없음')
            break
        except Exception as e:
            log(f'useful 묶음 실패({k + 1}~{k + len(batch)}번째 안, 판정 없음): {e}')
            continue
        want = {p.get('pid') for p in batch}
        for r in rows:
            # 넘긴 번호만, 같은 번호는 처음 답만(다른 안 번호로 답해 앞 판정을 덮지 않게)
            if isinstance(r, dict) and r.get('pid') in want and r['pid'] not in out:
                out[r['pid']] = r
        log(f'useful {k + len(batch)}/{len(props)} · 가중 {b.used / 1e6:.2f}M')
    return C.strip_dashes(out)


def grade_cause(conf, budget, log, frozen=''):
    bundle = frozen or rules_bundle([m.get('cwd', '') for m, _ in conf])[0]
    system = C.load_prompt('grade-cause.md') + '\n\n# 규칙 파일\n' + bundle
    out = {}
    for batch in _batches(conf, 15):
        user = '\n\n'.join(correction_brief(m, v) for m, v in batch)
        text, _ = C.call_claude(system, user, MODELS['grade'], budget, 'grade-cause', timeout=1500)
        for r in C.parse_json(text):
            if isinstance(r, dict) and r.get('id'):
                out[r['id']] = r
    return out


def classify_only(conf, budget, log):
    """T2 용: 파이프라인의 원인 판정만(안 갯수 제한 없이 items 를 얻으려고 묶어서 부른다)."""
    out = {}
    for batch in _batches(conf, 15):
        res = classify(batch, budget, log, max_props=10)
        for it in res.get('items', []):
            if it.get('id'):
                out[it['id']] = it
    return out
