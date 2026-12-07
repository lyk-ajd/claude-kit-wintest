"""시험용 가짜 claude: 실제 claude 자리에서(VA_CLAUDE) 받은 지시문의 꼴을 보고 형식에 맞는 답을 낸다. 네트워크 · 계정을 쓰지 않는다.
받은 인자와 지시문 앞부분을 VA_FAKE_DIR\\call-*.json 에 남긴다(시험이 격리 인자 · 한글이 깨지지 않았는지 본다)."""
import json, os, re, sys, time, uuid
from pathlib import Path

args = sys.argv[1:]
text = sys.stdin.buffer.read().decode('utf-8')


def opt(name):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else None


sysfile = opt('--system-prompt-file')
system = Path(sysfile).read_text(encoding='utf-8') if sysfile else (opt('--system-prompt') or '')


def record():
    labels = re.findall(r'(?m)^- (\S+): 말한 시간', text) or ['A']
    names = ['나', '김민기', '박서연', '이도현']
    ts = re.findall(r'(?m)^\[(\d{1,2}:\d\d(?::\d\d)?)\] ', text) or ['00:01']
    return {'title': '협력사 연동 회의', 'kind': '회의', 'areas': [], 'projects': [],
            'speakers': [{'label': l, 'name': names[i] if i < len(names) else '미상', 'confidence': '추정', 'basis': '시험'} for i, l in enumerate(labels)],
            'summary': ['연동 방식을 정함', '문서는 다음 주까지 받기로 함'],
            'decisions': [{'text': '연동은 API 로 한다', 'by': labels[0], 'ts': ts[0], 'project': None, 'supersedes': None}],
            'actions': [{'text': '연동 문서 초안 보내기', 'owner': '나', 'owner_confidence': '추정', 'requested_by': '김민기', 'due': '2026-11-12', 'ts': ts[0],
                         'project': None, 'type': '회신·확인', 'mine': True, 'match': {'id': None, 'relation': '새 일'}},
                        {'text': '테스트 계정 만들기', 'owner': '박서연', 'owner_confidence': '추정', 'requested_by': None, 'due': None, 'ts': ts[-1],
                         'project': None, 'type': '회신·확인', 'mine': False, 'match': {'id': None, 'relation': '새 일'}}],
            'facts': [{'text': '협력사는 두 곳', 'ts': ts[0]}], 'ideas': [], 'open_questions': [{'text': '비용은 누가 내나', 'ts': ts[-1], 'project': None}],
            'resolves': [], 'entities': [], 'closes': [], 'candidates': [], 'sensitive': False}


def minutes():
    return {'type': '의사결정', 'title': '협력사 연동 회의', 'purpose': '연동 방식 확정', 'summary': ['연동은 API 방식'], 'background': ['수기 접수'],
            'participants': [{'name': '나', 'role': ''}],
            'agenda': [{'title': '연동 방식', 'as_is': ['수기 접수'], 'problem': ['누락'], 'discussion': ['API 와 파일 비교'], 'direction': ['API'],
                        'conclusion': 'API 방식 확정', 'status': '결정'}],
            'decisions': [{'what': '연동은 API 방식', 'why': '누락 방지', 'by': '회의'}],
            'actions': [{'task': '연동 문서 초안 보내기', 'owner': '나', 'due': '2026-11-12', 'done_when': ''}],
            'issues': [{'item': '비용 부담 주체', 'kind': '미결', 'owner': '미정', 'ask_to': ''}], 'next_steps': ['다음 주 점검'], 'facts': ['협력사 두 곳']}


def flow_assign():
    m = re.search(r'## 조각\n(\[.*?\])\n\n## 출력', text, re.S)
    ids = [x['id'] for x in json.loads(m.group(1))] if m else []
    return {'new_topics': [{'key': 'n1', 'name': '협력사 연동', 'desc': '협력사 시스템과 잇는 일'}], 'assign': [{'id': i, 'to': 'n1'} for i in ids], 'supersedes': [],
            'state': [{'to': 'n1', 'state': '11/5 회의에서 API 방식으로 정함. 다음은 문서 초안.'}]}


ask = opt('--output-format') != 'json'
if ask:
    kind, answer = 'ask', '이번 주 할 일은 하나예요. 근거: `records/2026/11/2026-11-05-1600-협력사-연동-회의.md` `00:05`'
    if '느리게' in text.split('질문:')[-1]:
        time.sleep(60)
elif '회의에 함께 있었던 유능한 PM' in text:
    kind, answer = 'minutes', minutes()
elif '## 조각' in text and 'new_topics' in text:
    kind, answer = 'flow', flow_assign()
elif '결정 충돌 찾기' in text:
    kind, answer = 'nightly', {'conflicts': []}
elif '업무 흐름 밤 정리(볶기)' in text:
    kind, answer = 'roast', {}
elif '주간 자기 점검자' in text:
    kind, answer = 'weekly', {'merge_areas': [], 'add_areas': [], 'retire_areas': [], 'merge_entities': [], 'improvements': [], 'summary': '바꿀 것 없음'}
elif '## 받아쓰기 (`[분:초] 화자: 말`)' in text:
    kind, answer = 'record', record()
else:
    kind, answer = 'other', {}
d = os.environ.get('VA_FAKE_DIR')
if d:
    Path(d).mkdir(parents=True, exist_ok=True)
    Path(d, f'call-{time.time_ns()}-{kind}.json').write_text(json.dumps({'kind': kind, 'args': args, 'system': system, 'text': text[:20000]}, ensure_ascii=False),
                                                             encoding='utf-8')
out = answer if ask else json.dumps({'type': 'result', 'is_error': False, 'result': json.dumps(answer, ensure_ascii=False),
                                     'session_id': opt('--resume') or str(uuid.uuid4())}, ensure_ascii=False)
sys.stdout.buffer.write(out.encode('utf-8'))
