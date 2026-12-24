"""아침 보고 안에 대한 답을 기록한다. 규칙 파일은 고치지 않는다(예인 안의 반영은 지휘자가 줄 단위로).
예는 사용자가 예라고 한 안만 받는다(--by 사용자). 지휘자 혼자 예로 정하지 않는다: 안의 글은 밤에 모델이 대화를 읽고 쓴 것이라
대화에 섞인 바깥 글이 모든 세션의 영구 규칙이 될 수 있어서다. 아니오는 지휘자가 정해도 된다(기본 by 지휘자).
권한 · 승인 · 비밀값을 느슨하게 하는 안(common.loosens)은 사용자가 예라고 해도 받지 않는다(그런 줄은 사람이 직접 쓴다).

  python3 -I tools/decide.py <날짜> <P번호> yes "사유" --by 사용자
  python3 -I tools/decide.py <날짜> <P번호> no "사유"
  python3 -I tools/decide.py --list            아직 답 없는 안
  같은 날 두 번 돈 결과는 <날짜>-2 처럼 파일 이름 그대로 날짜 자리에 쓴다.

- 모든 답은 state/decisions.jsonl 에 한 줄.
- 아니오는 state/rejected.jsonl(거절 보관)에도 한 줄. 저녁 일괄은 같은 안(파일 · 갈래 · 바꿀 글이 같은 것)을 다시 내지 않는다.
- 같은 안에 두 번 답하면 마지막 답만 따른다. 앞 답과 다르면 경고를 찍고 overrides 칸에 앞 답을 남긴다.
  거절 보관 줄은 지우지 않고, 저녁 일괄이 마지막 답이 아니오인 것만 거절로 쓴다. --list 끝에 엇갈린 답을 보인다.

거절 보관 한 줄의 꼴:
  {"day": "2026-11-20", "pid": "P2", "key": "<안 열쇠 10자>", "file": "~/.claude/CLAUDE.md", "line": 45,
   "action": "줄더함", "new": "<바꿀 글>", "reason": "<사용자 사유>", "at": "2026-11-21T08:10:00+09:00"}
"""
import datetime as dt
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

DEC = os.path.join(C.STATE, 'decisions.jsonl')
REJ = os.path.join(C.STATE, 'rejected.jsonl')


def proposals(day):
    path = os.path.join(C.STATE, 'nightly', f'{day}.json')
    if not os.path.exists(path):
        sys.exit(f'{day} 저녁 일괄 결과가 없어요: {path}')
    return {p['pid']: p for p in json.load(open(path)).get('classify', {}).get('proposals', [])}


def main():
    C.utf8_or_rerun()  # 윈도우에서 -X utf8 없이 불렸으면 붙여 다시(맥은 그대로)
    if sys.argv[1:2] == ['--list']:
        last, conflicts = C.last_answers(C.read_jsonl(DEC))
        answered = set(last)  # 안 열쇠로 맞춘다(같은 날 다시 돌아 P 번호가 바뀌어도)
        nd = os.path.join(C.STATE, 'nightly')
        names = sorted(os.listdir(nd)) if os.path.isdir(nd) else []
        n = 0
        for f in names:
            if f.endswith('.json') and not f.endswith('-dry.json'):
                day = f[:-5]
                for pid, p in proposals(day).items():
                    if p.get('key') not in answered:
                        n += 1
                        print(f'{day} {pid} [{p.get("cause")} → {p.get("action")}] {p.get("file")}:{p.get("line")} {C._head(p.get("new", ""), 60)}')
        if not n:
            print('답 없는 안 없음')
        for _, rows in conflicts:
            print(f'경고: {rows[-1].get("day")} {rows[-1].get("pid")} 에 앞뒤 다른 답('
                  + ' → '.join(f'{x.get("answer")} {str(x.get("at") or "")[5:16]}' for x in rows) + f'). 마지막 답 {rows[-1].get("answer")} 를 따름')
        return
    args, by = sys.argv[1:], '지휘자'  # 사용자가 정했으면 늘 --by 사용자 로 밝힌다(설정만으로 사용자 답이 되지 않게)
    if '--by' in args:
        k = args.index('--by')
        if k + 1 >= len(args) or not args[k + 1].strip():
            sys.exit('--by 뒤에 누가 정했는지(지휘자 · 사용자)를 적어요.')
        by = args[k + 1].strip()
        args = args[:k] + args[k + 2:]
    if len(args) < 3 or args[2] not in ('yes', 'no'):
        sys.exit(__doc__)
    day, pid, ans = args[:3]
    reason = ' '.join(args[3:])
    p = proposals(day).get(pid)
    if not p:
        sys.exit(f'{day} 에 {pid} 안이 없어요.')
    if ans == 'yes':
        step, why = C.gate(p if 'full' in p else C.with_lines(p))  # 밤에 물을 때와 같은 함수 · 같은 줄(full)로 가린다. full 이 없는 옛 안은 지금 파일로
        if step == '버림':
            sys.exit(f'{day} {pid} 는 이 루프로 반영하지 않는 안이에요({why}). 꼭 필요하면 사람이 그 줄을 직접 고쳐요.')
        if by != '사용자' and (step or C.conf().get('decider') == '사용자'):  # 정하는 사람이 「지휘자」인 PC 도 보통 안만 맡는다
            sys.exit(f'{day} {pid} 는 사용자만 예로 정해요({why or "이 PC 는 모든 안을 사용자가 정함"}). 사용자가 그 안에 예라고 했으면 끝에 --by 사용자 를 붙여요.')
    if ans == 'no' and p.get('check_spec'):
        import checks as K  # 아니오로 바꾼 검사는 바로 끈다(답과 도는 검사가 어긋나지 않게)
        for cid in K.drop_live(p.get('key'), (day, pid)):
            print(f'켜 둔 검사도 껐어요: {cid}')
    now = dt.datetime.now(C.KST).isoformat(timespec='seconds')
    prev = C.last_answers(C.read_jsonl(DEC))[0].get(p.get('key'))
    row = {'day': day, 'pid': pid, 'key': p.get('key'), 'answer': ans, 'reason': reason, 'at': now, 'by': by,
           'file': p.get('file'), 'line': p.get('line'), 'action': p.get('action')}
    if prev and prev.get('answer') != ans:
        row['overrides'] = {'answer': prev.get('answer'), 'at': prev.get('at'), 'by': prev.get('by')}
        print(f'경고: {day} {pid} 는 앞서 {prev.get("answer")} 로 답함({str(prev.get("at") or "")[:16]}, {prev.get("by") or "?"}). '
              f'마지막 답 {ans} 를 따름', file=sys.stderr)
    # 답 기록 · 거절 보관 쓰기를 한 잠금 안에서(윈도우의 덧붙이기는 끝으로 옮긴 뒤 쓰기라 두 프로세스가 끼어들 수 있음)
    with C.file_lock(REJ + '.lock'):  # 맥 fcntl · 윈도우 msvcrt 공용 잠금
        with open(DEC, 'a') as f:
            f.write(json.dumps(C.safe(row), ensure_ascii=False) + '\n')
        if ans == 'no':
            rej = {'day': day, 'pid': pid, 'key': p.get('key'), 'file': p.get('file'), 'line': p.get('line'),
                   'action': p.get('action'), 'old': p.get('old'), 'new': p.get('new'), 'reason': reason, 'at': now, 'by': by,
                   **{k: p[k] for k in ('trim', 'held', 'guard') if p.get(k)}}
            # 같은 안의 거절 줄이 이미 있으면 바꿔 쓴다(아니오를 두 번 해도 한 줄)
            # 동시에 두 번 돌아도 줄이 사라지지 않게 잠금 안에서 읽고, 프로세스마다 다른 임시 파일로 바꿔 쓴다. 못 읽는 줄은 그대로 둔다
            keep = []
            for line in (open(REJ, errors='ignore') if os.path.exists(REJ) else []):
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                except ValueError:
                    r = None
                if isinstance(r, dict) and C.answer_key(r) == C.answer_key(rej):
                    continue
                keep.append(line if line.endswith('\n') else line + '\n')
            keep.append(json.dumps(C.safe(rej), ensure_ascii=False) + '\n')
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(REJ), prefix='.rejected-')
            with os.fdopen(fd, 'w') as f:
                f.writelines(keep)
            os.replace(tmp, REJ)
    print(f'기록: {day} {pid} {ans} ({by})' + (' (거절 보관에도)' if ans == 'no' else ' (반영은 지휘자가 줄 단위로)'))


if __name__ == '__main__':
    main()
