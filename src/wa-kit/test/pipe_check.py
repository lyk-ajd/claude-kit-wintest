"""한 번 돌린 처리 결과가 맞는지 본다(시험용 저장소). 줄 꼴: 통과 | 이름 | 내용
  python -X utf8 -I test\\pipe_check.py <kb> <state> <가짜 claude 기록 폴더> <가짜 드라이브> <이름표> [글자 오류율 상한]
글자 오류율은 본보기 녹음의 대본(test\\sample\\script.txt)과 견준다(큰 모델 묶음에서만)."""
import json, os, re, sys
from pathlib import Path

kb, st, fake, drive, label = [Path(a) for a in sys.argv[1:5]] + [sys.argv[5]]
limit = float(sys.argv[6]) if len(sys.argv) > 6 else None
bad = 0


def check(name, cond, detail=''):
    global bad
    bad += not cond
    print(f"{'통과' if cond else '실패'} | {label}: {name} | {str(detail)[:240]}", flush=True)


def cer(ref, hyp):
    r, h = (re.sub(r'[^가-힣A-Za-z0-9]', '', x) for x in (ref, hyp))
    prev = list(range(len(h) + 1))
    for i, a in enumerate(r, 1):
        cur = [i]
        for j, b in enumerate(h, 1):
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + (a != b)))
        prev = cur
    return round(100 * prev[-1] / max(len(r), 1), 1)


recs = sorted((kb / '.va/records').glob('*.json'))
check('기록 하나', len(recs) == 1, [p.name for p in recs])
if recs:
    d = json.loads(recs[0].read_text(encoding='utf-8'))
    md = kb / 'records' / d['date'][:4] / d['date'][5:7] / (d['id'] + '.md')
    body = md.read_text(encoding='utf-8') if md.exists() else ''
    check('기록 문서', '# 협력사 연동 회의' in body and '�' not in body, md.name)
    said = ''.join(u.get('t') or u.get('text') or '' for u in d['utts'])
    check('받아쓰기', len(d['utts']) >= 3 and len(re.findall('[가-힣]', said)) >= 20, f"{len(d['utts'])}토막, 한글 {len(re.findall('[가-힣]', said))}자: {said[:60]}")
    check('화자 구분', len(d['speakers']) >= 2, f"{len(d['speakers'])}명, {d.get('diar')}, {d.get('models')}")
    check('회의록', '## 회의록' in body and '연동은 API 방식' in (d.get('minutes') or ''), len(d.get('minutes') or ''))
    check('걸린 시간 기록', bool(d.get('timing')), f"녹음 {d.get('duration')}초, {d.get('timing')}")
    check('원본 음성을 저장소로', (kb / d['audio']).is_file(), d['audio'])
    if limit is not None:
        ref = (Path(__file__).with_name('sample') / 'script.txt').read_text(encoding='utf-8')
        n = max(1, round(d['duration'] / 45.2))
        c = cer(ref * n, said)
        check(f'글자 오류율 {limit}% 아래', c < limit, f'{c}% ({d["models"].get("whisper")})')
todo = (kb / 'todo/todo.md').read_text(encoding='utf-8') if (kb / 'todo/todo.md').exists() else ''
check('내 할 일', '연동 문서 초안 보내기' in todo and '테스트 계정 만들기' not in todo, todo.count('- [ ]'))
check('업무 흐름', any((kb / 'flows').glob('*.md')), [p.name for p in (kb / 'flows').glob('*.md')])
left = [str(p) for p in (st / 'work').rglob('*.wav')]
check('변환 wav 정리', not left, left)
src = [p.name for p in drive.rglob('*') if p.is_file()]
check('드라이브 원본 치움', not src, src)
check('도는 중 표시 지움', not (st / 'running.json').exists() and (st / 'last-check').exists())
log = (st / 'run.log').read_text(encoding='utf-8')
check('오류 없음', 'Traceback' not in log and '실행 실패' not in log, (re.findall(r'.*(?:Traceback|Error|실행 실패|알림 못 띄움).*', log) or [''])[-1])
if (kb / '.git').exists():
    check('저장소 git', any((kb / '.git/logs').rglob('HEAD')), '')
calls = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(fake.glob('call-*.json'))]
kinds = [c['kind'] for c in calls]
check('claude 를 부름', {'record', 'minutes'} <= set(kinds) and 'other' not in kinds, kinds)
r = next((c for c in calls if c['kind'] == 'record'), None)
if r:
    a = r['args']
    src_ok = '--setting-sources' in a and a[a.index('--setting-sources') + 1] == 'project'
    check('claude 격리 인자', src_ok and '--no-chrome' in a and '--strict-mcp-config' in a and a[a.index('--tools') + 1] == '', [x[:30] for x in a])
    check('claude 모델 · 노력', a[a.index('--model') + 1] == 'claude-opus-5-5' and a[a.index('--effort') + 1] == 'xhigh')
    check('claude 에 한글이 그대로', '받아쓰기' in r['text'] and '�' not in r['text'] and '동료' in r['system'], r['system'][:40])
    if os.name == 'nt':
        check('시스템 글은 파일로', '--system-prompt-file' in a and '--system-prompt' not in a)
sys.exit(1 if bad else 0)
