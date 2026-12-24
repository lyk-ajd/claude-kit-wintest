"""시험 표시(12-24 지휘자): 칸마다 서로 다른 비밀값 · 이름 · 전화 · 메일 · 번호(주민 · 카드 · 계좌)를 만들어 넣고, 어느 칸에 넣었는지 적어 둔다. 모두 지어낸 것.

- 비밀값은 모양을 돌아가며: 이름표 있는 것(PW · DB 주소 · API 키) · 이름표 없는 토큰(sk_live_ · hf_ · ntn_ · 텔레그램 · 모르는 앞 글자).
  알맹이 「Zq + 숫자 · 글자 8개」 가 파일에 보이면 샌 것이다. 잘려서 조각만 남아도 셈: 토큰은 알맹이 앞 4자(통째로 앞 12자쯤), 전화 · 주민번호 · 카드번호 · 계좌번호는 이어진 숫자 7개, 메일은 @ 앞이나 뒤, 이름은 두 글자.
- 이름은 님 · 직함 · 직함+님 · 붙여 쓰기로 한 번, 다음 칸에서 이름만 한 번 더 적는다(모아 둔 이름으로 가려져야 함). 한 번도 불리지 않은 이름은 따로 센다.
- 표시의 절반 넘게는 프로그램이 글을 자르는 자리에 걸치게 앞을 채운다.
"""
import json
import os
import random
import re
import time

SUR = '김이박최정강조윤장임한오서신권황안송류홍전고문양손배백허남심노곽성차주우구민진엄채원천방'
SYL = '갉넋닭랕맑밝삵앍잙챍캵탉팕핡굵늙돍룱묽붉숡읅줅췱쿩툵풁훍겕덝렑멝볡셁젉톩'
ENUM = ('id', 'label', 'pid', 'action', 'verdict', 'key', 'g', 'v', 'machine', 'where', 'scope', 'c', 'cause', 'file', 'line', 'drop', 'old', 'new', 'ref', 'rule_ref')  # 값이 정해진 칸은 온전한 답에서는 두고, 덤으로 붙인 답에서 채운다
LISTS = ('ids', 'same', 'near', 'r', 'any', 'all', 'not')
SHAPES = (lambda s: f'PW: {s}', lambda s: f'sk_live_{s}9f8e7d6c5b', lambda s: f'postgres://app:{s}@db.example.com/x', lambda s: f'비밀번호 → {s}', lambda s: f'hf_{s}abcdEFGH1234ijklMNOP',
          lambda s: f'API 키는 {s}4a39281706f5', lambda s: f'ntn_{s}5521AbCdEfGhIjKlMnOp', lambda s: f'Authorization: Bearer {s}8b7a69584736251', lambda s: f'acme_{s}77aaBB88ccDD99ee',
          lambda s: f'8123456789:{s}' + 'AAHx' * 6 + '_', lambda s: f'whsec_{s}0011223344aabb', lambda s: f'비번은 {s}')


TITLED = ('{n}님이', '{n} {t}가', '{n} {t}님께서', '{n}{t}가', '담당은 {n} {t}, ', '{n} {t}님께', '{n} 님은', '{n} {t}한테')  # 이름을 적는 모양: 님 · 직함 · 직함+님 · 붙여 씀 · 조사
TITLES = '대리 사원 주임 계장 인턴 연구원 선임연구원 과장 차장 팀장 매니저 책임 본부장 부팀장 상담사 위원 대표 이사'.split()
SYL_BARE = '덟몫넒읊얽붊낡곬돐싊묾씰켤펠홉'  # 한 번도 직함 · 님으로 불리지 않고 이름만 적은 것: 다 알아볼 수 없어 따로 셈(한계)
CUTS = (60, 80, 120, 160, 200, 220, 240, 260, 300, 400, 420, 500)  # 프로그램이 글을 자르는 자리들
FILL = '표로 정리한 글을 다시 본다 그리고 순서를 맞춘다 '


NUM = {  # 번호 모양: d 한 자리. 숫자는 0 · 3 · 9 만 써서 다른 숫자와 가름(주민번호 앞 여섯 자리도 날짜가 되게)
    '주민번호': ('{r6}-{r7}', '{r6} - {r7}', '{r6} {r7}', '주민번호 {r6}{r7}', '주민등록번호는 {r6}{r7}', '{ok}'),
    '카드번호': ('dddd-dddd-dddd-dddd', 'dddd dddd dddd dddd', 'dddddddddddddddd', '카드 dddddddddddddddd', '카드번호: dddd-dddd-dddd-dddd', '신용카드 ddddddddddddddd'),
    '계좌번호': ('ddd-ddd-dddddd', 'dddddd-dd-dddddd', 'dddd-dd-ddddddd', '계좌 dddddddddddd', '국민은행 dddddddddddddd', '계좌번호는 ddddddddddd', 'ddddddddddddd 카카오뱅크', '신협 ddd ddd dddddd', '농협 ddd-dddd-dddd-dd'),
}


def number(rnd, kind, plain=False):
    """지어낸 번호 하나: (글에 넣을 것, 숫자만)."""
    form = rnd.choice(NUM[kind][:1] if plain else NUM[kind])
    while True:
        r6, r7 = rnd.choice('39') + rnd.choice('039') + rnd.choice(('03', '09')) + rnd.choice(('03', '09', '30')), '3' + ''.join(rnd.choice('039') for _ in range(6))
        if '{ok}' in form and int(r7[6]) != (11 - sum(int(a) * b for a, b in zip(r6 + r7, (2, 3, 4, 5, 6, 7, 8, 9, 2, 3, 4, 5))) % 11) % 10:
            continue
        s, first = '', True
        for c in form.format(r6=r6, r7=r7, ok=r6 + r7):
            s, first = s + (rnd.choice('39' if first else '039') if c == 'd' else c), first and c != 'd'
        d = re.sub(r'\D', '', s)
        if '3' in d[:7] and '9' in d[:7] and '3' in d[-7:] and '9' in d[-7:] and len({d[i:i + 2] for i in (0, 4, 8, 12)}) > 1:
            return s, d


def make(folder, at, seen=[None], used=0, plain=False, alone=False):
    """표시 하나: 이름(여러 모양) · 비밀값(여러 모양) · 전화 · 메일 · 번호 하나(주민 · 카드 · 계좌 돌아가며). used 는 칸에서 이 글 앞에 있는 글자 수(자르는 자리에 걸치게 앞을 채운다).
    plain 이면 파일 · 폴더 이름에 쓸 짧은 것(이름 · 전화 · 번호). alone 이면 앞뒤와 이어지지 않는 글(여기서 불린 이름을 다른 글에 이름만 적지 않음)."""
    if alone:
        seen = [None]
    rnd = random.SystemRandom()
    core = 'Zq' + ''.join(rnd.choice('0123456789') for _ in range(5)) + ''.join(rnd.choice('KMRTWX') for _ in range(3))
    if len(set(core[2:7])) < 2:
        core = 'Zq40817' + core[7:]
    name, bare = (rnd.choice(SUR) + rnd.choice(x) + rnd.choice(x) for x in (SYL, SYL_BARE))
    k, form = rnd.randrange(len(SHAPES)), rnd.choice(TITLED)
    tel = f'010-{rnd.randrange(2000, 9999)}-{rnd.randrange(1000, 9999)}'
    kind = rnd.choice(list(NUM))
    num, digits = number(rnd, kind, plain)
    local, host = core.lower(), 'dz' + core[2:].lower()
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, f'{time.time_ns()}-{os.getpid()}.json'), 'w', encoding='utf-8') as f:
        json.dump({'core': core, 'name': name, 'tel': tel, 'num': [kind, digits, num], 'mail': [local, host], 'bare': '' if plain else bare, 'at': at, 'shape': SHAPES[k]('…'), 'form': form}, f, ensure_ascii=False)
    who = form.format(n=name, t=rnd.choice(TITLES))
    if plain:
        return f'{who} {tel} {num}'
    was, seen[0] = seen[0], name
    s = f'{who} {SHAPES[k](core)} 라고 함 {tel} {local}@{host}.co.kr 로 {num} 확인' + (f' {was}에게도' if was else '') + f' 그리고 {bare} 확인'
    if rnd.random() < 0.6:  # 이름 · 비밀값 · 전화 · 메일 가운데 하나가 자르는 자리에 걸치게
        piece = rnd.choice((who, SHAPES[k](core), tel, f'{local}@{host}.co.kr', num))
        i, r = s.index(piece), rnd.randrange(1, max(2, len(piece)))
        room = [c - used - i - r for c in CUTS if c - used - i - r >= 0]
        if room:
            n = rnd.choice(room[:4])
            pad = (FILL * (n // len(FILL) + 1))[:n]
            s = (pad[:-1] + ' ' if pad else '') + s
    return s


def fresh():
    """답 하나를 새로 시작: 앞 답에만 있던 이름을 님 없이 적으면 프로그램은 알 길이 없다."""
    make.__defaults__[0][0] = None


def fill(o, folder, at):
    """온전한 답의 글 칸마다 표시를 덧붙이고, 모든 칸(정해진 값 · 번호 · 파일 · 칸 이름까지)을 표시로 채운 답 하나를 덤으로 붙인다."""
    def go(o, at, key='', whole=False):
        if isinstance(o, str):
            return o if key in LISTS and not whole else make(folder, at) if whole else o if key in ENUM else f'{o} {make(folder, at, used=len(o) + 1)}'
        if isinstance(o, dict):
            d = {k: go(v, f'{at}.{k}', k, whole) for k, v in o.items()}
            d['note_extra'] = make(folder, at + '.note_extra')
            if whole:
                d[make(folder, at + '.(칸 이름)')] = '값'
            return d
        if isinstance(o, list):
            out = [go(x, f'{at}[]', key, whole) for x in o]
            if key not in LISTS and not (key == 'edits'):
                out += [go(o[0] if o and isinstance(o[0], dict) else {'id': 'x', 'lesson': 'x', 'file': 'x', 'result': 'x', 'note': 'x', 'prev': 'x', 'new': 'x', 'ids': ['x']}, f'{at}[덤]', key, True)]
            return out
        return o
    fresh()
    return go(o, at)
