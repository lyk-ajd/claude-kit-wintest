"""합성 시험 묶음(정답을 아는 녹음) 만들기 · 채점 · 모델 고르기 · 실제 통화 재채점 · 회귀 시험.
맥 `say` 한국어 음성으로 메모·통화(스테레오/모노)·회의를 만든다. 합성 음성은 실제보다 쉬운 편이라
실제 통화가 들어오면 채널(스테레오)을 정답으로 다시 채점해 설정을 바로잡는다(7.7)."""
import json, shutil, subprocess, sys, time
from datetime import datetime
from pathlib import Path

import numpy as np

from . import core
from .core import SR

VOICE = {'나': ('Reed', 185), '김민기': ('Grandpa', 175), '박서연': ('Shelley', 180), '이준호': ('Rocko', 190),
         '최유나': ('Yuna', 185), '손님1': ('Flo', 180), '손님2': ('Sandy', 175), '손님3': ('Grandma', 165), '손님4': ('Eddy', 170)}

# (이름, 종류, 파일 이름, 대사들). 대사의 '+' 는 앞 사람 말 끝에 겹쳐 말하기.
SCENARIOS = [
    ('memo-1', 'memo', '음성 메모 261104_093000.m4a', [
        ('나', '아 맞다. 견적서 안내 문구, 다음 주 화요일까지 확인해서 민기님한테 회신해야지.'),
        ('나', '그리고 상담 대시보드 지표 정의 문서는 이번 주 금요일까지 초안 써야 한다. 잊지 말기.'),
        ('나', '마케팅실 실험 결과 공유 회의는 목요일 오후 세 시로 잡혀 있음.')]),
    ('call-kim', 'call', '통화 녹음 김민기_261104_103000.m4a', [
        ('김민기', '여보세요, 저 김민기입니다. 지금 통화 괜찮으세요?'),
        ('나', '네 민기님, 괜찮아요. 말씀하세요.'),
        ('김민기', '다름이 아니라 견적서 새 안내 문구를 정해야 해서요. 다음 주 화요일까지 문구 확인해서 회신 주실 수 있을까요?'),
        ('나', '네, 제가 화요일까지 확인해서 보내 드릴게요.'),
        ('김민기', '감사합니다. 그리고 발송은 메일로 하기로 정했어요. 문자 대체 발송은 이번에는 안 하고요.'),
        ('나', '알겠습니다. 그럼 대체 발송 비용은 이번 견적에서 빼면 되겠네요.'),
        ('김민기', '네 맞아요. 그럼 화요일에 다시 연락드릴게요.'),
        ('나', '네, 들어가세요.')]),
    ('meeting-crm', 'meeting', '회의 상담 대시보드 주간 261104_140000.m4a', [
        ('박서연', '자, 상담 대시보드 프로젝트 주간 회의 시작할게요. 준호님, 지난주 대시보드 작업 어디까지 됐어요?'),
        ('이준호', '지표 정의가 아직 확정이 안 돼서, 화면은 만들어 두고 숫자 연결만 남았습니다.'),
        ('나', '지표 정의 문서는 제가 이번 주 금요일까지 초안 써서 공유드릴게요.'),
        ('박서연', '좋아요. 그럼 대시보드 오픈은 다음 달 첫째 주로 정합시다.'),
        ('+이준호', '네.'),
        ('이준호', '그리고 마케팅실에서 상담 전환율도 같이 보고 싶다고 요청이 왔습니다.'),
        ('박서연', '그건 이번 범위에는 넣지 말고, 다음 분기 과제로 따로 올려 주세요. 준호님이 정리해 주시고요.'),
        ('이준호', '알겠습니다. 제가 다음 주 월요일까지 과제 문서로 정리하겠습니다.'),
        ('나', '하나 궁금한 게, 상담 데이터는 CRM 서버에서 바로 가져올 수 있나요? 아니면 따로 적재가 필요한가요?'),
        ('박서연', '그건 아직 모르겠네요. 플랫폼 팀에 확인이 필요해요.'),
        ('나', '네, 제가 플랫폼 팀에 물어볼게요.')]),
    ('meeting-seo', 'meeting', '회의 SEO 점검 261105_110000.m4a', [
        ('최유나', 'SEO 점검 결과부터 공유드릴게요. 지역 랜딩 페이지 중복이 많아서 색인이 잘 안 되고 있습니다.'),
        ('박서연', '그럼 지역 페이지는 대표 페이지로 합치는 걸로 하죠. 지난번에 지역별로 다 살리기로 했던 건 취소하고요.'),
        ('나', '네, 그게 맞는 것 같아요. 아 그리고 팀장님, 상담 대시보드 지표 정의 문서는 어제 보내 드렸어요.'),
        ('박서연', '네 봤어요, 고마워요.'),
        ('이준호', '합친 페이지로는 영구 리다이렉트를 거는 게 맞을까요?'),
        ('최유나', '네, 영구 리다이렉트로 하고 캐노니컬도 같이 정리하겠습니다. 제가 다음 주 수요일까지 목록 만들어 올릴게요.'),
        ('나', '그리고 견적서 안내 문구 확인해서 민기님께 회신하는 거, 화요일까지 꼭 할게요.'),
        ('+박서연', '좋아요.'),
        ('박서연', '오늘은 여기까지 하죠.')]),
    ('call-lee', 'call', '통화 녹음 이준호_261105_141500.m4a', [
        ('이준호', '네, 이준호입니다.'),
        ('나', '준호님, 상담 전환율 과제 문서 혹시 정리되셨어요?'),
        ('이준호', '네 방금 올렸어요. 그리고 플랫폼 팀 답이 왔는데, 상담 데이터는 CRM 서버에서 바로 가져올 수 있대요.'),
        ('나', '아 잘됐네요. 그럼 제가 플랫폼 팀에 물어보는 건 안 해도 되겠네요.'),
        ('이준호', '네, 그건 정리됐습니다.')]),
    ('meeting-guest', 'meeting', '회의 협력사 261105_160000.m4a', [
        ('손님1', '오늘 협력사 미팅은 다음 달 공동 프로모션 일정을 정하려고 모였습니다.'),
        ('손님2', '저희 쪽은 둘째 주가 좋습니다. 첫째 주는 내부 행사가 있어서요.'),
        ('손님3', '그럼 둘째 주 화요일에 시작하고, 두 주 동안 진행하는 걸로 할까요?'),
        ('손님4', '좋습니다. 배너 시안은 저희가 다음 주까지 만들어 드리겠습니다.'),
        ('+손님1', '네.'),
        ('손님1', '정산 방식은 지난번처럼 월말 정산으로 하면 될 것 같습니다.'),
        ('손님2', '네, 그렇게 하시죠. 세부 조건은 메일로 다시 정리해서 보내 드릴게요.'),
        ('손님3', '감사합니다. 그럼 오늘은 여기까지 하겠습니다.')]),
]


def can_synth():
    """합성 목소리(맥 say)로 시험 녹음을 만들 수 있나. 윈도우판은 없어서 합성 채점을 건너뛴다."""
    return sys.platform == 'darwin' and shutil.which('say') is not None


def _tts(who, text, out):
    voice, rate = VOICE[who]
    voice = voice if voice == 'Yuna' else f'{voice} (한국어(한국))'   # 짧은 이름은 영어 음성으로 잡힌다
    subprocess.run(['say', '-v', voice, '-r', str(rate), '-o', str(out), '--file-format=WAVE', '--data-format=LEI16@16000', text],
                   check=True, capture_output=True)
    x = core.read_wav(out)
    act = np.where(np.abs(x) > 0.01)[0]
    return x[max(act[0] - 160, 0):act[-1] + 160] if len(act) else x


def _ffilter(x, flt, work):
    i, o = work / '_i.wav', work / '_o.wav'
    core.write_wav(i, x)
    core.sh([core.tool('ffmpeg'), '-nostdin', '-y', '-v', 'error', '-i', i, '-af', flt, '-ar', SR, '-ac', 1, o])
    y = core.read_wav(o); i.unlink(); o.unlink()
    return y[:len(x)] if len(y) >= len(x) else np.pad(y, (0, len(x) - len(y)))


def build(root, force=False):
    """시험 묶음 만들기 → root/<이름>/{audio.m4a, truth.json} (통화는 스테레오 m4a 도 함께)."""
    root.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    for name, kind, fname, lines in SCENARIOS:
        d = root / name
        if (d / 'truth.json').exists() and not force:
            continue
        d.mkdir(exist_ok=True)
        clips, t, segs = [], 0.4, []
        for k, (who, text) in enumerate(lines):
            overlap = who.startswith('+'); who = who.lstrip('+')
            x = _tts(who, text, d / f'_{k}.wav'); (d / f'_{k}.wav').unlink()
            start = max(0.0, t - 0.35) if overlap else t
            clips.append((who, start, x)); segs.append([round(start, 2), round(start + len(x) / SR, 2), who])
            t = max(t, start + len(x) / SR) + (0 if overlap else rng.uniform(0.25, 0.8))
        n = int((t + 0.5) * SR)
        people = list(dict.fromkeys(w for w, _, _ in clips))
        tracks = {w: np.zeros(n, np.float32) for w in people}
        for who, start, x in clips:
            a = int(start * SR); tracks[who][a:a + len(x)] += x
        if kind == 'meeting':   # 회의실: 사람마다 거리(크기)·울림이 다르고 배경 소음
            gains = dict(zip(people, rng.uniform(0.45, 1.0, len(people))))
            mix = sum(_ffilter(tracks[w] * gains[w], 'aecho=0.8:0.7:35|70:0.3|0.15', d) for w in people)
        else:                   # 전화: 300~3400Hz 대역, 상대방은 조금 작게
            for w in people:
                tracks[w] = _ffilter(tracks[w] * (1.0 if w == '나' else 0.7), 'highpass=f=300,lowpass=f=3400', d)
            mix = sum(tracks.values())
        mix = mix + rng.normal(0, 0.003, n).astype(np.float32)
        mix *= 0.8 / (np.max(np.abs(mix)) + 1e-9)
        core.write_wav(d / '_m.wav', mix)
        _aac(d / '_m.wav', d / 'audio.m4a')
        if kind == 'call':      # 스테레오 판: 왼쪽 = 나, 오른쪽 = 상대
            other = [w for w in people if w != '나'][0]
            st = np.stack([tracks['나'], tracks[other]], 1) + rng.normal(0, 0.002, (n, 2)).astype(np.float32)
            core.write_wav(d / '_s.wav', st * 0.8 / (np.max(np.abs(st)) + 1e-9))
            _aac(d / '_s.wav', d / 'audio-stereo.m4a', 2)
        for f in d.glob('_*.wav'):
            f.unlink()
        (d / 'truth.json').write_text(json.dumps({'kind': kind, 'filename': fname, 'segments': segs,
                                                  'script': ' '.join(x for _, x in lines), 'speakers': people},
                                                 ensure_ascii=False, indent=1))
    return [root / n for n, *_ in SCENARIOS]


def _aac(src, dst, ch=1):
    core.sh([core.tool('ffmpeg'), '-nostdin', '-y', '-v', 'error', '-i', src, '-ac', ch, '-c:a', 'aac', '-b:a', '64k', dst])


# ── 채점 ───────────────────────────────────────────────
def _truth_at(segs, a, b):
    best, ov = None, 0
    for s, e, who in segs:
        o = min(b, e) - max(a, s)
        if o > ov:
            best, ov = who, o
    return best


def speaker_score(words, truth_segs):
    """단어 화자 정확도(%), 모델 화자를 정답 화자에 가장 많이 겹치는 쪽으로 1:1 대응시킨 뒤."""
    pairs = [(_truth_at(truth_segs, w['s'], w['e']), w.get('spk')) for w in words]
    pairs = [(t, h) for t, h in pairs if t]
    if not pairs:
        return 0.0, 0
    cnt = {}
    for t, h in pairs:
        cnt[(h, t)] = cnt.get((h, t), 0) + 1
    m, used_h, used_t = {}, set(), set()
    for (h, t), c in sorted(cnt.items(), key=lambda kv: -kv[1]):
        if h not in used_h and t not in used_t:
            m[h] = t; used_h.add(h); used_t.add(t)
    ok = sum(1 for t, h in pairs if m.get(h) == t)
    return round(100 * ok / len(pairs), 1), len({h for _, h in pairs if h})


def cer(ref, hyp):
    import re
    norm = lambda s: re.sub(r'[^0-9A-Za-z가-힣]', '', s)
    r, h = norm(ref), norm(hyp)
    prev = list(range(len(h) + 1))
    for i, rc in enumerate(r, 1):
        cur = [i] + [0] * len(h)
        for j, hc in enumerate(h, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rc != hc))
        prev = cur
    return round(100 * prev[-1] / max(len(r), 1), 1)


THRESHOLDS = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8]


def run_eval(root, out, whisper_models=None, emb_models=None, thresholds=None):
    """받아쓰기 모델별 오류율·속도, 화자 구분 모델×기준값별 정확도 → out/eval.json"""
    s = core.settings()
    files = build(root)
    res = {'at': f'{datetime.now():%F %H:%M}', 'stt': {}, 'diar': {}, 'audio_sec': 0, 'diar_sec': {}}
    words_by = {}
    for d in files:
        tr = json.loads((d / 'truth.json').read_text())
        work = out / d.name; work.mkdir(parents=True, exist_ok=True)
        core.to_wav(d / 'audio.m4a', work / 'mono.wav')
        x = core.read_wav(work / 'mono.wav'); res['audio_sec'] += len(x) / SR
        for wm in whisper_models or core.WHISPER_MODELS:
            t0 = time.time()
            words = core.transcribe(work / 'mono.wav', work / f'stt-{wm}', dict(s, whisper_model=wm))
            r = res['stt'].setdefault(wm, {'sec': 0, 'cer': {}})
            r['sec'] += time.time() - t0
            r['cer'][d.name] = cer(tr['script'], ' '.join(w['w'] for w in words))
            words_by.setdefault(d.name, words)      # 화자 채점은 첫 모델(turbo) 단어로
        words = words_by[d.name]
        for em in emb_models or core.EMB_MODELS:
            for th in thresholds or THRESHOLDS:
                t0 = time.time()
                segs = core.diarize(x, s, -1, em, th)
                res['diar_sec'][em] = res['diar_sec'].get(em, 0) + time.time() - t0
                acc, n = speaker_score(core.assign_speakers([dict(w) for w in words], segs), tr['segments'])
                res['diar'].setdefault(f'{em}|{th}', {})[d.name] = {'acc': acc, 'n': n, 'truth_n': len(tr['speakers'])}
            if tr['kind'] == 'call':    # 통화는 실제로 2명 힌트를 준다
                segs = core.diarize(x, s, 2, em, 0.5)
                acc, _ = speaker_score(core.assign_speakers([dict(w) for w in words], segs), tr['segments'])
                res['diar'].setdefault(f'{em}|n2', {})[d.name] = {'acc': acc, 'n': 2, 'truth_n': 2}
        if tr['kind'] == 'call':        # 스테레오 판은 채널로 나눈다, 채널 방식 자체도 채점
            core.to_wav(d / 'audio-stereo.m4a', work / 'stereo.wav', 2)
            segs = core.channel_segments(core.read_wav(work / 'stereo.wav'))
            acc = speaker_score(core.assign_speakers([dict(w) for w in words], segs), tr['segments'])[0] if segs else 0
            res['diar'].setdefault('channel', {})[d.name] = {'acc': acc, 'n': 2, 'truth_n': 2}
    (out / 'eval.json').write_text(json.dumps(res, ensure_ascii=False, indent=1))
    return res


def choose(res, real=None):
    """평균 정확도가 가장 높은 화자 모델·기준값(실제 통화 결과가 있으면 두 배 무게)과 받아쓰기 모델."""
    def mean_acc(key, files=None):
        v = [r['acc'] for f, r in res['diar'].get(key, {}).items() if not files or f in files]
        return sum(v) / len(v) if v else 0
    best = None
    for key in res['diar']:
        if '|' not in key or key.endswith('|n2'):
            continue
        em, th = key.split('|')
        score = mean_acc(key)
        if real:
            rv = [r.get(key) for r in real if r.get(key) is not None]
            if rv:
                score = (score + 2 * sum(rv) / len(rv)) / 3
        speed = res['diar_sec'].get(em, 0)
        if best is None or score > best[0] + 0.05 or (abs(score - best[0]) <= 0.05 and speed < best[3]):
            best = (score, em, float(th), speed)
    stt = res['stt']
    avg = {m: sum(r['cer'].values()) / len(r['cer']) for m, r in stt.items()}
    wm = core.WHISPER_MODELS[0]
    if core.WHISPER_MODELS[1] in avg and avg[wm] - avg[core.WHISPER_MODELS[1]] > 2.0:
        wm = core.WHISPER_MODELS[1]   # turbo 가 2%p 넘게 나쁠 때만 느린 모델
    return {'emb_model': best[1], 'cluster_threshold': best[2], 'whisper_model': wm, 'score': round(best[0], 1)}


def voice_threshold(root, emb_model):
    """정답 구간으로 사람별 지문을 만들어, 같은 사람(다른 녹음)과 다른 사람의 유사도 사이 기준값."""
    prints = []
    for d in build(root):
        tr = json.loads((d / 'truth.json').read_text())
        x = core.read_wav(core.to_wav(d / 'audio.m4a', d / '_v.wav')); (d / '_v.wav').unlink()
        for who, (v, sec) in core.embed_speakers(x, [tuple(s) for s in tr['segments']], emb_model).items():
            prints.append((who, d.name, v))
    same, diff = [], []
    for i in range(len(prints)):
        for j in range(i + 1, len(prints)):
            (a, fa, va), (b, fb, vb) = prints[i], prints[j]
            if fa == fb or {a, b} == {'나', '손님4'}:   # Reed·Eddy 는 합성기에서 사실상 같은 목소리(0.93) → 제외
                continue
            (same if a == b else diff).append(float(va @ vb))
    lo, hi = (max(diff) if diff else 0.3), (min(same) if same else 0.9)
    th = round(min(max((lo + hi) / 2, core.BOUNDS['voice_match'][0]), core.BOUNDS['voice_match'][1]), 2)
    return th, {'same_min': round(hi, 3), 'diff_max': round(lo, 3), 'same_n': len(same), 'diff_n': len(diff)}


def report_md(res, pick, vinfo):
    sec = res['audio_sec']
    lines = [f"# 화자 구분·받아쓰기 시험 ({res['at']}, 합성 {len(SCENARIOS)}건 · {sec / 60:.1f}분)", '',
             '## 받아쓰기', '| 모델 | 평균 글자 오류율 | 1시간 환산 처리 시간 |', '|---|---|---|']
    for m, r in res['stt'].items():
        lines.append(f"| {m} | {sum(r['cer'].values()) / len(r['cer']):.1f}% | {r['sec'] / sec * 60:.1f}분 |")
    lines += ['', '## 화자 구분 (단어 화자 정확도 %, 화자 수 모를 때)', '| 모델·기준값 | ' + ' | '.join(n for n, *_ in SCENARIOS) + ' | 평균 |',
              '|---|' + '---|' * (len(SCENARIOS) + 1)]
    for key, r in sorted(res['diar'].items()):
        vals = [r.get(n, {}).get('acc') for n, *_ in SCENARIOS]
        cells = ['-' if v is None else f"{v:.0f} ({r[n]['n']}/{r[n]['truth_n']})" for v, (n, *_) in zip(vals, SCENARIOS)]
        got = [v for v in vals if v is not None]
        lines.append(f"| {key} | {' | '.join(cells)} | {sum(got) / len(got):.1f} |")
    n_runs = len(THRESHOLDS) + 1
    lines += ['', '괄호 = (찾은 화자 수/실제 화자 수). `n2` = 통화에 "2명" 힌트, `channel` = 스테레오 통화를 채널로 나눔.',
              '', '## 고른 설정',
              f"- 화자 모델 `{pick['emb_model']}` · 기준값 {pick['cluster_threshold']} (평균 {pick['score']}%)",
              f"- 받아쓰기 `{pick['whisper_model']}`",
              f"- 목소리 일치 기준 {vinfo[0]} (같은 사람 최소 {vinfo[1]['same_min']}, 다른 사람 최대 {vinfo[1]['diff_max']})",
              f"- 1시간 녹음 처리 시간(받아쓰기 + 화자 구분): 약 {(res['stt'][pick['whisper_model']]['sec'] + res['diar_sec'][pick['emb_model']] / n_runs) / sec * 60:.1f}분"]
    return '\n'.join(lines) + '\n'


def rescore_real(work, record_id, real_dir):
    """실제 스테레오 통화: 채널을 정답으로 모든 후보를 다시 채점해 real_dir/<id>.json 에 남긴다."""
    st = core.read_wav(work / 'stereo.wav')
    truth = core.channel_segments(st)
    if not truth:
        return None
    x = core.read_wav(work / 'mono.wav'); s = core.settings()
    words = json.loads((work / 'analysis.json').read_text())['words']
    out = {}
    for em in core.EMB_MODELS:
        for th in THRESHOLDS:
            segs = core.diarize(x, s, -1, em, th)
            out[f'{em}|{th}'] = speaker_score(core.assign_speakers([dict(w) for w in words], segs), truth)[0]
    real_dir.mkdir(parents=True, exist_ok=True)
    (real_dir / f'{record_id}.json').write_text(json.dumps(out))
    return out
