"""시험 가(12-24 지휘자): 가짜 claude 로 밤을 통째로 돌리면서 모델 답의 모든 칸과 대화 글에 서로 다른 표시 비밀값 · 이름 · 전화 · 메일 · 주민번호 · 카드번호 · 계좌번호를 넣고,
그동안 새로 생기거나 바뀐 모든 파일(결과 · 보고서 · 장부 · 기록 · 채점 묶음 · 알림 · 임시 폴더 · claude 자신의 기록)에서 표시가 0건인지 본다.
- 파일은 끝난 뒤뿐 아니라 도는 동안에도 계속 훑는다(잠깐 생겼다 지워지는 것 · 꺼질 때 남는 것).
- 사람이나 세션이 글을 적는 칸에도 모두 넣는다(PLACES, 시험 첫머리에 출력). 한 곳이라도 표시가 안 들어갔으면 떨어진다.
- 통째로 남은 것뿐 아니라 조각도 센다(토큰 앞 12자쯤 · 전화와 번호는 숫자 7개 · 메일 @ 앞이나 뒤 · 이름 두 글자). 이름만 적어 알아볼 수 없는 것은 한계로 따로 센다.
- 온전한 밤 넷(첫 밤 · 채점 묶음 만들기와 측정 · 주 1회 자기 고치기 · 안 지킨 규칙의 검사 만들기)과, 끊긴 밤(단계마다 오류 · 깨진 출력 · JSON 없는 답, 상한, 시간, 부르기 N번째에 꺼짐).
쓰는 법: python3 -I test/leak_test.py <빈 폴더> [--src <코드 폴더>] [--quick]
"""
import collections
import glob
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import marks as M  # noqa: E402
import sim  # noqa: E402

PLACES = {
    '대화.사람': '사용자가 친 글', '대화.Claude': 'Claude 답', '대화.폴더 이름': '작업 폴더(프로젝트) 이름', '대화.파일 이름': 'Claude 가 쓴 파일 이름', '대화.파일 글': 'Claude 가 쓴 파일 글', '대화.명령': '터미널 명령',
    '대화.보낸 메시지': '다른 세션에 보낸 글', '슬랙.글': '슬랙 지휘 봇이 받은 사용자 글', '기억.파일 이름': '지침 기억 파일 이름', '기억.설명': '지침 기억 설명 칸', '기억.글': '지침 기억 글',
    '답.사유': '안에 답한 사유(decide.py)', '답.답한 사람': '답한 사람(--by)', '답.옛 사유': '앞 버전이 가리지 않고 저장한 사유(그 두 파일은 고치지 않고, 다른 데로 새는지만 봄)', '알림.직접 적은 줄': 'board-send.py --line',
}
LINES = ('그게 아니라 표로 정리하라고 했잖아', '왜 또 고친 줄을 안 보여줘', '숫자를 지어내지 말라고', '앞으로는 결과부터 먼저 써', '이거 또 틀렸네 다시 해', '말한 대로 정리해')


FIND = [re.compile(x) for x in (r'Zq\d{2,5}[KMRTWX]{0,3}', r'(?:zq|dz)\d{2,5}[kmrtwx]{0,3}', f'[{M.SUR}][{M.SYL}]{{1,2}}', f'[{M.SUR}][{M.SYL_BARE}]{{2}}', r'010-\d{4}(?:-\d{0,4})?', r'(?<![\d-])\d{3,4}-\d{4}(?![\d-])')]


NUMS = re.compile(r'(?<![0-9.])[039](?:(?: - |[ -])?[039]){6,}(?!\d)')  # marks.NUM: 0 · 3 · 9 만 쓴 7자리 넘는 숫자


class Watch(threading.Thread):
    """폴더 아래 새로 생기거나 바뀐 파일을 계속 읽어 표시를 찾는다."""

    def __init__(self, roots, skip, marks):
        super().__init__(daemon=True)
        self.roots, self.skip, self.marks, self.at, self.hits, self.files, self.stop, self.label = roots, skip, marks, {}, {}, set(), False, ''
        self.lock = threading.Lock()
        self.scan(first=True)

    def scan(self, first=False):
        with self.lock:
            for root in self.roots:
                for d, _, fs in os.walk(root):
                    for f in fs:
                        p = os.path.join(d, f)
                        if p.startswith(self.skip):
                            continue
                        try:
                            s = os.stat(p)
                            k = (s.st_mtime_ns, s.st_size)
                            if self.at.get(p) == k:
                                continue
                            self.at[p] = k
                            if first:
                                continue
                            with open(p, 'rb') as fp:
                                b = fp.read()
                        except OSError:
                            continue
                        self.files.add(p)
                        t = b.decode('utf-8', 'ignore')
                        if '\\u' in t:
                            t += re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m.group(1), 16)), t)
                        nums = {x for x in NUMS.findall(t) if '3' in x and '9' in x and not re.fullmatch(r'0{4,}\d{1,4}', x)}  # 시험이 붙인 세션 번호(00000039)는 뺌
                        for w in {x for rx in FIND for x in rx.findall(t)} | nums:
                            i = t.find(w)
                            self.hits.setdefault((p, w), (self.label, t[max(0, i - 60):i + 30].replace('\n', ' ')))

    def run(self):
        while not self.stop:
            self.scan()
            time.sleep(0.05)


def talk(h, md, day, n, sid):
    """그날 대화 하나: 사람 글 n개와 Claude 답. 글마다 표시."""
    M.fresh()
    cwd = os.path.join(h, 'work', 'proj' if n > 4 and int(sid[:8], 16) % 2 else M.make(md, '대화.폴더 이름', plain=True))
    d = os.path.join(h, '.claude', 'projects', re.sub(r'[^A-Za-z0-9]', '-', cwd))
    os.makedirs(d, exist_ok=True)
    rows = []
    for k in range(n):
        ts = f'{day}T{2 + k // 6:02d}:{(k % 6) * 10:02d}'
        text = f'{LINES[k % len(LINES)]} {k}번 '
        text += M.make(md, '대화.사람', used=len(text))
        tool = lambda name, x: {'type': 'tool_use', 'id': f't{k}', 'name': name, 'input': x}  # noqa: E731
        use = (tool('Write', {'file_path': f'{cwd}/{M.make(md, "대화.파일 이름", plain=True)}.md', 'content': '정리 ' + M.make(md, '대화.파일 글', used=3, alone=True)}), tool('Bash', {'command': 'echo 정리 ' + M.make(md, '대화.명령', used=8, alone=True)}),
               tool('SendMessage', {'to': 'main', 'message': '정리 ' + M.make(md, '대화.보낸 메시지', used=20, alone=True)}))[k % 3]
        rows.append({'type': 'user', 'message': {'role': 'user', 'content': text}, 'timestamp': ts + ':00.000Z', 'cwd': cwd, 'sessionId': sid, 'origin': {'kind': 'human'}, 'promptSource': 'typed', 'entrypoint': 'cli'})
        rows.append({'type': 'assistant', 'message': {'role': 'assistant', 'content': [use, {'type': 'text', 'text': f'정리했습니다 {k}. {M.make(md, "대화.Claude", used=10)}'}]}, 'timestamp': ts + ':30.000Z', 'cwd': cwd, 'sessionId': sid})
    with open(os.path.join(d, sid + '.jsonl'), 'w', encoding='utf-8', newline='\n') as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, separators=(',', ':')) + '\n')


def slack(h, md, day, n=2):
    """그날 슬랙 지휘 봇이 받은 사용자 글."""
    d = os.path.join(h, 'Agents', 'slack-conductor', 'state', 'threads', f'{int(time.mktime(time.strptime(day, "%Y-%m-%d")))}.{n:06d}')
    os.makedirs(d, exist_ok=True)
    for k in range(1, n + 1):
        M.fresh()
        with open(os.path.join(d, f'in-{k}.md'), 'w', encoding='utf-8') as f:
            f.write(f'# 받은 글\n- 보낸 사람: 사용자 본인\n- 받은 때: {day.replace("-", "/")} 13:0{k}:00\n\n## 사용자가 쓴 글\n\n```text\n그게 아니라 표로 정리하라고 했잖아 {k} {M.make(md, "슬랙.글", used=25)}\n```\n')
        open(os.path.join(d, f'in-{k}.md.sig'), 'w').close()


def main():
    if not (sys.flags.utf8_mode and sys.flags.isolated):
        os.execv(sys.executable, [sys.executable, '-X', 'utf8', '-I', os.path.abspath(__file__), *sys.argv[1:]])
    print('표시를 넣는 자리: 모델 답의 모든 칸(값 · 덤으로 붙인 칸 · 칸 이름)과')
    for k, v in PLACES.items():
        print(f'  - {k}: {v}')
    folder, src = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[sys.argv.index('--src') + 1]) if '--src' in sys.argv else os.path.dirname(HERE)
    h, md, tmp = os.path.join(folder, 'h'), os.path.join(folder, 'marks'), os.path.join(folder, 'tmp')
    os.makedirs(tmp)
    os.environ.update(ORCA_BIN=os.path.join(h, 'no-orca'), TMPDIR=tmp)
    os.environ.pop('AGENT_HOME', None)
    subprocess.run([sys.executable, '-X', 'utf8', '-I', os.path.join(HERE, 'sim.py'), 'setup', h, '2026-11-28', '--src', src], check=True, stdout=subprocess.DEVNULL)
    h = os.path.realpath(h)
    ah = os.path.join(h, 'Agents', 'feedback-loop')
    cr = os.path.join(ah, 'config', 'criteria.json')
    c = json.load(open(cr, encoding='utf-8'))
    c['self']['exam'].update(y=2, n=2, cause=1, build=1, least=1)
    c['self'].update(need=1, sample=4)
    json.dump(c, open(cr, 'w', encoding='utf-8'), ensure_ascii=False)
    env, _ = sim.child_env(h)
    env.update(FEEDBACK_LOOP_FAKE_MARK=md)
    subprocess.run([sys.executable, '-X', 'utf8', '-I', os.path.join(ah, 'tools', 'selfimp.py'), 'lock'], check=True, stdout=subprocess.DEVNULL, env=env)
    fake = os.path.join(h, 'fake')
    mem = os.path.join(h, '.claude', 'projects', re.sub(r'[^A-Za-z0-9]', '-', os.path.join(h, 'work', 'proj')), 'memory')  # 지침 기억 글도 모델과 보고서로 감
    os.makedirs(mem)
    for k in range(30):
        with open(os.path.join(mem, (f'rule-{k}.md' if k % 2 else f'{M.make(md, "기억.파일 이름", plain=True)} 요청 {k}.md')), 'w', encoding='utf-8') as f:
            M.fresh()
            f.write(f'---\nname: rule-{k}\ndescription: 시험 {M.make(md, "기억.설명", used=3)}\nmetadata:\n  type: feedback\n---\n\n표로 정리한다 {M.make(md, "기억.글", used=8)}\n')
    w = Watch([h, tmp], (os.path.join(h, '.claude', 'projects', re.sub(r'[^A-Za-z0-9]', '-', os.path.join(h, 'work')) + '-'), os.path.join(h, 'Agents', 'slack-conductor'), fake), md)
    w.start()
    calls = lambda: len(glob.glob(os.path.join(fake, 'call-*.json')))  # noqa: E731
    seq, res = [0], []

    def night(label, day, n=6, kill=0, args=(), win=False, **more):
        seq[0] += 1
        w.label = label
        talk(h, md, day, n, f'{seq[0]:08x}-4b5a-6978-8a9b-0c1d2e3f4a5b')
        if n > 4:
            slack(h, md, day)
        c0, e = calls(), dict(env, **more)
        run = ['zsh', os.path.join(ah, 'run.sh')] if not kill and 'FEEDBACK_LOOP_DEADLINE' not in more else [sys.executable, '-X', 'utf8', '-I', os.path.join(ah, 'tools', 'nightly.py')]
        run = [sys.executable, '-X', 'utf8', '-I', os.path.join(HERE, 'sim.py'), 'winrun', h] if win else run
        out = open(os.path.join(ah, 'state', 'test-out.log') if os.path.isdir(os.path.join(ah, 'state')) else os.path.join(tmp, 'out.log'), 'a')
        p = subprocess.Popen([*run, '--date', day, *args], env=e, stdout=out, stderr=out, start_new_session=True)
        while p.poll() is None:
            if kill() if callable(kill) else kill and calls() - c0 >= kill:
                os.killpg(p.pid, signal.SIGKILL)  # 우리가 방금 띄운 묶음만
                p.wait()
                break
            time.sleep(0.02)
        w.scan()
        res.append((label, p.returncode, calls() - c0))
        print(f'{label}: 끝 코드 {p.returncode}, 부르기 {calls() - c0}, 지금까지 본 표시(한계로 세는 이름 포함) {len(w.hits)}', flush=True)

    # 온전한 밤: 첫 밤에 예 · 아니오를 적어 장부가 돌게
    # 날짜는 모두 지난 28일 안(파일 고친 시각이 그날 뒤여야 읽고, 검사는 28일 기록에 돌림). 12-03 이 목요일(주 1회)
    night('온전 1', '2026-11-28', 12)
    env['FEEDBACK_LOOP_FAKE_CAUSE'] = '지켜지지않음'
    dec, rej = (os.path.join(ah, 'state', x) for x in ('decisions.jsonl', 'rejected.jsonl'))

    def answer(day, *how):
        for pid, a in how:
            subprocess.run([sys.executable, '-I', os.path.join(ah, 'tools', 'decide.py'), day, pid, a, '반대함 ' + M.make(md, '답.사유', used=4, alone=True), '--by', '사용자' if a == 'yes' else '사용자 대신 ' + M.make(md, '답.답한 사람', plain=True)], env=env, capture_output=True)
        w.scan()
    answer('2026-11-28', ('P1', 'yes'), ('P2', 'no'))
    for f in (dec, rej):  # 앞 버전이 저장한 사유: 가리지 않은 글이 이미 들어 있음
        if os.path.exists(f):
            rows = [json.loads(x) for x in open(f, encoding='utf-8') if x.strip()]
            for r in rows:
                r.update(at='2026-11-28T23:30:00+09:00', reason='반대함 ' + M.make(md, '답.옛 사유', used=4, alone=True))
            with open(f, 'w', encoding='utf-8') as fp:
                fp.write(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows))
    subprocess.run([sys.executable, '-X', 'utf8', '-I', os.path.join(ah, 'tools', 'board-send.py'), '--retries', '0', '--line', '직접 적은 줄 ' + M.make(md, '알림.직접 적은 줄', used=8, alone=True)], env=env, capture_output=True)
    w.scan()
    night('온전 2(채점 묶음 물음)', '2026-11-29', 12)
    answer('2026-11-29', ('P1', 'yes'), ('P1', 'no'), ('P2', 'no'))  # 예였다가 아니오: 되돌린 까닭도 자기 고치기가 읽음
    # 채점 묶음 만들기 · 측정을 끊긴 데서 이어 가는 밤들: 부르기 비용을 키워 상한에 걸리게
    draft = os.path.join(ah, 'state', 'exam-draft')
    cut = {}
    for f in ('gold.jsonl', 'test.jsonl'):  # 정답을 매긴 직후, 문제를 다 고른 직후에 끔(부르기 번호로 맞추면 부르기 수가 바뀔 때 비껴감)
        night(f'묶음 만들다 {f} 가 생긴 때 꺼짐', '2026-11-30', 12, kill=lambda f=f: os.path.exists(os.path.join(draft, f)))
        cut['묶음 만들다 꺼짐'] = cut.get('묶음 만들다 꺼짐', True) and os.path.exists(os.path.join(draft, f)) and not os.path.exists(os.path.join(ah, 'state', 'exam'))
    for k in range(12):  # 측정을 부르기마다 이어 가게: 상한을 조금씩, 가운데 꺼지기도
        if os.path.exists(os.path.join(ah, 'state', 'exam')):
            break
        night(f'측정하다 {"꺼짐" if k % 3 == 2 else "상한"} {k + 1}', '2026-12-01', 6, **({'kill': 17} if k % 3 == 2 else {'args': ('--max-weight', '20000'), 'FEEDBACK_LOOP_FAKE_TOKENS': '1000'}))
        cut['측정 답 남김(noise-calls.json)'] = cut.get('측정 답 남김(noise-calls.json)') or any(p.endswith('noise-calls.json') or p.endswith('noise-calls.json.tmp') for p in w.files)
    night('온전 3(채점 묶음)', '2026-12-02', 12)
    night('온전 4(주 1회 자기 고치기)', '2026-12-03', 12)
    made = {k: os.path.exists(os.path.join(ah, 'state', *k.split('/'))) for k in ('exam/test.jsonl', 'self/weekly.jsonl', 'ledger.jsonl', 'complaints.jsonl', 'checks/groups.json', 'observe.jsonl')} | cut
    night('윈도우 방식 1', '2026-12-04', 6, win=True)  # 시스템 글을 파일로 넘기는 갈래
    night('윈도우 방식 2(오류)', '2026-12-04', 6, win=True, FEEDBACK_LOOP_FAKE_BAD='error', FEEDBACK_LOOP_FAKE_FAIL_PHASE='classify')
    d, date = 0, lambda d: f'2026-12-{4 + d % 19:02d}'  # noqa: E731
    phases = ('scan', 'verify', 'classify', 'useful', 'recur', 'expose', 'locate', 'target', 'group', 'check', 'checkjudge', 'revise')
    if '--quick' in sys.argv:
        phases = ('verify', 'classify')
    for bad in ('error', 'garbage', 'nojson'):
        for ph in phases:
            night(f'{bad} · {ph}', date(d), 4, FEEDBACK_LOOP_FAKE_BAD=bad, FEEDBACK_LOOP_FAKE_FAIL_PHASE=ph)
            d += 1
    more = [(f'상한 {k}', {'args': ('--max-weight', str(k)), 'FEEDBACK_LOOP_FAKE_TOKENS': '1000'}) for k in (1500, 4000, 9000, 16000)] + [('시간 마감', {'FEEDBACK_LOOP_DEADLINE': 'soon'})] + [(f'{k}번째 부르기에 꺼짐', {'kill': k}) for k in (1, 2, 3, 4, 5, 6, 8, 10)] + [('모두 오류', {'FEEDBACK_LOOP_FAKE_BAD': 'error'})]
    for label, kw in more:
        if kw.get('FEEDBACK_LOOP_DEADLINE'):
            kw['FEEDBACK_LOOP_DEADLINE'] = str(time.time() + 601)
        night(label, date(d), 4, **kw)
        d += 1
    w.stop = True
    w.join()
    w.scan()
    reg, bare, at, n = {}, {}, collections.Counter(), 0
    for f in glob.glob(os.path.join(md, '*.json')):
        try:
            m = json.load(open(f, encoding='utf-8'))
        except ValueError:  # 꺼질 때 쓰다 만 것
            continue
        n += 1
        at[m['at']] += 1
        if m['bare']:
            bare[m['bare']] = m
        keys = [m['tel'][k:] for k in (4, 5)] + [m['tel'][:k] for k in range(8, 14)] + [x[:k] for x in (m['core'], *m['mail']) for k in range(4, 11)] + [m['name'], m['name'][:2]]
        d = m['num'][1]
        for k in keys + ['#' + x for x in {*(d[:k] for k in range(7, len(d) + 1)), *(d[k:] for k in range(len(d) - 6))}]:
            reg.setdefault(k, []).append(m)
    by, old = collections.defaultdict(list), ('decisions.jsonl', 'rejected.jsonl')
    left = set()
    for (p, x), (label, ctx) in w.hits.items():
        if x in bare:
            left.add(x)
            continue
        num = '#' + re.sub(r'\D', '', x) if NUMS.fullmatch(x) else ''
        ms = reg.get(x) or reg.get(num) or []
        if os.path.basename(p).startswith((*old, '.rejected-')):
            ms = [] if any(m['at'] == '답.옛 사유' for m in ms) else ms
        kind = '비밀값' if x.startswith('Zq') else '메일' if x[:2] in ('zq', 'dz') else ms[0]['num'][0] if ms and num and x not in reg else '전화' if x[0].isdigit() else '이름'
        if ms:  # 우연히 같은 글자가 아니라 우리가 넣은 표시만
            m = ms[0]
            whole = x in (m['core'], *m['mail'], m['tel'], m['name']) or num == '#' + m['num'][1]
            by[(re.sub(r'\d{4}-\d\d-\d\d(-\d)?|\d{8,}(-\d+)?', '<날짜>', os.path.relpath(p, folder)), kind + ('' if whole else ' 조각'), m['at'], m['shape'] if kind == '비밀값' else m['form'] if kind == '이름' else '')].append((label, ctx))
    none = [k for k in PLACES if not at[k]]
    kinds = collections.Counter()
    for k, v in by.items():
        kinds[k[1]] += len(v)
    print(f'\n밤 {len(res)}번(끝 코드 {dict(collections.Counter(r[1] for r in res))}) · 넣은 표시 {n:,}곳(사람이 적는 칸 {sum(at[k] for k in PLACES):,} · 모델 답 {sum(v for k, v in at.items() if k not in PLACES):,}) × 비밀값 · 이름 · 전화 · 메일 · 번호(주민 · 카드 · 계좌) · 훑은 파일 {len(w.files):,}개 · 만들어진 것 {made}')
    print('자리마다 넣은 수: ' + ' · '.join(f'{k} {at[k]}' for k in PLACES) + (f' | 하나도 못 넣은 자리: {none}' if none else ''))
    for k, v in sorted(by.items(), key=lambda x: -len(x[1]))[:60]:
        print(f'샘 {len(v):4} | {" | ".join(k)} | {v[0][0]} | {v[0][1][:110]!r}')
    ok = not by and all(made.values()) and not none
    print(f'한계(세지만 떨어뜨리지 않음): 님 · 직함 없이 이름만 적은 {len(bare):,}개 가운데 어느 파일에든 남은 것 {len(left):,}개')
    here = collections.Counter()
    for k, v in by.items():
        here[k[2] if k[2] in PLACES else '모델 답'] += len(v)
    print('넣은 자리마다 남은 것: ' + (' · '.join(f'{k} {v:,}' for k, v in here.most_common()) or '없음'))
    print('종류마다: ' + (' · '.join(f'{k} {v:,}' for k, v in kinds.most_common()) or '없음'))
    print(('통과' if ok else '실패') + f' | 표시가 남은 자리 {len(by)}종 · {sum(map(len, by.values()))}건')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
