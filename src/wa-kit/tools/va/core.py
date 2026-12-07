"""voice-archive 공통: 경로 · 설정 · 음성 처리(변환 → 받아쓰기 → 화자 구분 → 맞추기).
판단은 하지 않는다. 판단은 Claude(llm.py), 쓰기는 kb.py · todo.py."""
import json, os, re, shutil, stat, subprocess, sys, time, wave
from datetime import datetime
from pathlib import Path

import numpy as np

HOME = Path.home()
AGENT_HOME = Path(__file__).resolve().parents[2]
VA_HOME = Path(os.environ.get('VA_HOME', HOME / 'Agents/voice-archive'))
MODELS = VA_HOME / 'models'
KB = Path(os.environ.get('VA_KB', HOME / 'VoiceArchive'))
STATE = Path(os.environ.get('VA_STATE', AGENT_HOME / 'state'))
BIN = '/opt/homebrew/bin'
SR = 16000
IS_WIN = os.name == 'nt'   # 윈도우판: 실행 파일은 설치 폴더 bin\, 맥 전용 엔진 · 알림 · 합성 목소리는 건너뜀


def tool(name):
    """외부 실행 파일 위치. 설치 폴더 bin(윈도우판이 받아 둠) → 맥 Homebrew → PATH. 맥은 예전처럼 /opt/homebrew/bin 이 먼저 잡힌다."""
    for d in (VA_HOME / 'bin', Path(BIN)):
        for n in ((name + '.exe', name) if IS_WIN else (name,)):
            if (d / n).is_file():
                return str(d / n)
    return shutil.which(name) or name     # 못 찾으면 이름 그대로(실패 오류에 이름이 보이게)


def native(p):
    """윈도우에서 C 프로그램(whisper.cpp · sherpa-onnx)에 넘길 경로. 그 프로그램들은 인자를 시스템 글자표로 받아 한글 경로가 깨지므로
    한글이 든 경로는 8.3 짧은 이름(ASCII)으로 바꾼다. 아직 없는 파일은 있는 윗폴더까지만 바꾼다. 맥 · ASCII 경로는 그대로."""
    s = str(p)
    if not IS_WIN or s.isascii():
        return s
    import ctypes
    q, tail = Path(s), []
    while not q.exists() and q.parent != q:
        tail.insert(0, q.name); q = q.parent
    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(q), buf, 32768)
    short = buf.value if 0 < n < 32768 else str(q)
    return str(Path(short, *tail))


def utf8_argv():
    """C 프로그램에 한글 인자를 그대로 줄 수 있나. 윈도우는 시스템 글자표가 UTF-8(65001)일 때만."""
    if not IS_WIN:
        return True
    import ctypes
    return ctypes.windll.kernel32.GetACP() == 65001


def rmtree(path):
    """폴더 통째 지우기. 윈도우는 .git 안 읽기 전용 파일에서 멈추므로 쓰기 권한을 풀고 다시 지운다."""
    def again(fn, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        fn(p)
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=again)
    else:
        shutil.rmtree(path, onerror=again)


def venv_python(d):
    """venv 안 파이썬 위치(윈도우 Scripts\\python.exe, 맥 bin/python)."""
    return Path(d) / ('Scripts/python.exe' if IS_WIN else 'bin/python')


def base_python():
    """전용 venv(엔진 · 흐름 임베딩)를 만들 파이썬. 맥은 예전처럼 Homebrew 파이썬, 없으면 지금 파이썬."""
    return '/opt/homebrew/bin/python3' if Path('/opt/homebrew/bin/python3').exists() else sys.executable

EMB_MODELS = ['emb-campplus-zh_en.onnx', 'emb-wespeaker-r34.onnx', 'emb-titanet-small.onnx']
WHISPER_MODELS = ['ggml-large-v3-turbo.bin', 'ggml-large-v3.bin']
DEFAULTS = {
    'whisper_model': WHISPER_MODELS[0],
    'whisper_threads': 8 if not IS_WIN else max(1, min(8, os.cpu_count() or 4)),   # 윈도우 PC 는 코어 수까지만
    'vad_threshold': 0.5,
    'emb_model': 'emb-titanet-small.onnx',   # 합성 채점 2026-11-04: 93.6% (campplus 91.9, wespeaker 59)
    'cluster_threshold': 0.6,   # 화자 수를 모를 때 묶는 기준 (작을수록 더 잘게 나눔)
    'absorb_sec': 3.0,          # 말한 시간이 이보다 짧은 화자 조각은 가장 비슷한 주요 화자에 합친다
    'absorb_frac': 0.015,       # 또는 전체 말한 시간의 이 비율보다 짧으면 (2026-11-05 실제 회의 31분이 86명으로 쪼개짐)
    'merge_same_voice': 0.85,   # 화자 묶음끼리 목소리 지문(긴 말 평균)이 이만큼 같으면 한 사람으로 합친다
                                # (2026-11-05 면접 2명이 9묶음: 같은 사람 0.88~0.98, 다른 사람 0.43~0.71)
    'voice_match': 0.8,         # 같은 사람으로 볼 코사인 유사도. 보수적으로 시작, 주간 점검이 확정 화자로 다시 맞춘다
    'claude_model': 'claude-opus-5-5',  # 작성자 기본값: 정리·회의록·물어보기 모두 Opus 5.5 + 노력 xhigh(토큰은 다른 방법으로 줄임). 설치할 때 사람이 정한다
    'claude_effort': 'xhigh',   # claude --effort (low·medium·high·xhigh·max)
    'minutes_model': 'claude-opus-5-5',  # 회의록(1분 넘는 녹음): 전문을 양식대로 글로
    'minutes_min_sec': 60,
    'minutes_layout': 'B',      # 회의록 양식 A·B·C·D (minutes.py). 작성자 기본값 B(결론 먼저)
    'utt_gap': 1.2,             # 이 초보다 쉬면 문장을 끊는다
    'start_after': '',          # 'YYYY-MM-DD HH:MM'. 이보다 먼저 녹음된 파일은 처리하지 않는다(예전 녹음 거르기)
    'long_engine': 'whisper' if IS_WIN else 'vibevoice',   # 회의 · 통화(여러 사람)의 받아쓰기 + 화자 구분 엔진 (asr.ENGINES). 'whisper' 면 예전 방식.
                                # 윈도우는 whisper(VibeVoice 는 애플 칩 전용 mlx-audio)
                                # 작성자 기본값(11-06 8종 비교에서 화자 섞임 0줄 · 긴 녹음 오류 최저). 메모리 48GB 미만이면 'whisper'. 짧은 메모는 whisper 가 더 정확해 그대로
    'long_min_sec': 60,         # 이보다 짧은 녹음은 long_engine 을 쓰지 않는다
    'long_skip_sec': 60,        # long_engine 에 넣지 않을 무음 구간의 최소 길이(앞뒤 여유를 뺀 뒤). 0 이면 끔. asr.quiet
                                # (11-13 87분 회의 중 16분이 주변 소리뿐이었는데 엔진이 그 구간에 시간을 씀. 지난 긴 녹음 44건 비교에서 30초는 실제 말을 뺐고 60초는 안 뺌)
    'long_skip_pad': 5.0,       # 말소리 근거 앞뒤로 이만큼(초)은 늘 남긴다
    'long_skip_vad': 0.2,       # 무음 찾기용 Silero VAD 기준(받아쓰기용 vad_threshold 0.5 보다 민감하게, 작은 말도 말로 본다)
    'chunk_link': 0.75,         # long_engine 조각 사이 같은 사람으로 이을 목소리 유사도 (같은 사람 0.88~0.98, 다른 사람 0.43~0.71 실측)
    'long_small_sec': 10,       # long_engine: 이은 뒤 말한 시간이 이보다 짧은 화자(짧은 회의는 전체의 absorb_frac 까지 낮춤)는 목소리가 같을 때만 합치고 아니면 '?'
                                # (긴 회의에서 몇 초뿐인 조각 화자가 여럿 생기던 문제, asr.settle_small)
    'flows': True,              # 업무 흐름(flow.py): 새 기록의 조각을 여러 회의에 걸친 일 단위로 묶기(Claude)
    'flow_emb': True,           # 흐름 후보를 한국어 임베딩으로 고르기(engines/st 가 있을 때만). 끄면 Claude 가 흐름 목록만 보고 정한다
}
# 설정값이 움직일 수 있는 범위 (7.7 자기 점검이 이 밖으로는 못 바꾼다)
# voice_match 바닥 0.75(기준: 아는 다른 사람 쌍이 '확정' 으로 붙는 것 0): 실제 다른 사람 쌍 최대 0.71,
# 목소리 아닌 근거(호칭 · 통화 연락처 · 혼잣말)로 이름이 정해진 지문끼리 0.59(77쌍), 그 남 지문과 내 지문 중심 0.58. 주간 점검이 11-23 에
# 0.8 → 0.45 로 내려 한 회의에서 화자 셋을 다 '나 확정' 으로 붙이는 일이 생김(36건). 합성 목소리 다른 화자 최대 0.844 는 사람이 아니라 뺌.
BOUNDS = {'vad_threshold': (0.3, 0.7), 'cluster_threshold': (0.2, 0.95), 'voice_match': (0.75, 0.85), 'chunk_link': (0.6, 0.95),
          'whisper_model': WHISPER_MODELS, 'emb_model': EMB_MODELS}
HALLUCINATION = re.compile(r'시청해\s*주셔서|구독과\s*좋아요|좋아요와\s*구독|MBC\s*뉴스|자막\s*(제공|by)|다음\s*영상에서|한글자막')


def _ansi(s):
    """메모장이 「ANSI」(cp949)로 저장한 모양: 글자표에 없는 글자는 물음표(이모지는 둘)."""
    def one(c):
        try:
            return c.encode('cp949').decode('cp949')
        except UnicodeEncodeError:
            return '??' if ord(c) > 0xffff else '?'
    return ''.join(map(one, s))


def read_user_text(p, todo=False):
    """사용자가 편집기로 고치는 파일(todo.md 등). 메모장이 BOM 을 붙이거나 「유니코드」(UTF-16) · 「ANSI」(한글 윈도우 글자표 cp949)로 저장해도 읽는다. 아니면 예외.
    ANSI 로 저장하면 그림 글자가 물음표로 바뀐다 → 할 일 파일(todo=True)은 우리가 붙인 표(기한 · 끝난 날 · 급함)를 되살린다(안 그러면 모든 문구 · 기한을 사용자가 고친 것이 된다)."""
    b = Path(p).read_bytes()
    if b[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return b.decode('utf-16').replace('\r\n', '\n')
    try:
        return b.decode('utf-8-sig').replace('\r\n', '\n')
    except UnicodeDecodeError:
        t = b.decode('cp949').replace('\r\n', '\n')
    if todo:
        try:        # 우리가 쓴 줄(.state.json)이 물음표로 바뀌기만 한 것이면 그 줄로 되돌린다
            s = json.loads(Path(p).with_name('.state.json').read_text(encoding='utf-8'))
            ours = {_ansi(x): x for x in [*(it.get('rendered') or '' for it in s.get('items', {}).values()), *s.get('read', {}).values(), *s.get('adopted', {})]}
        except (OSError, ValueError, AttributeError):
            ours = {}
        t = '\n'.join(ours.get(x, x) for x in t.split('\n'))
        t = re.sub(r'(?m)(?<= )\?\? (?=\d{4}-\d\d-\d\d)', '\U0001f4c5 ', t)
        t = re.sub(r'(?m)(?<= )\? (?=\d{4}-\d\d-\d\d)', '\u2705 ', t)
        t = re.sub(r'(?m)^(- \[[ xX]\] .*?) \?{1,2}(?= #| \(| \[\[| <!--|$)', r'\1', t)
    return t


def nodash(x):
    """긴 줄표(U+2014) · 엔 대시(U+2013)를 없앤다(작성자 규칙). 숫자 사이는 물결(00:00~01:28), 나머지는 쉼표. 문자열·목록·사전을 모두 훑는다."""
    if isinstance(x, str):
        x = re.sub(r'(\d)\s*[\u2014\u2013]\s*(\d)', r'\1~\2', x)
        x = re.sub(r'\s*[\u2014\u2013]+\s*', ', ', x)
        return re.sub(r',\s*,', ',', x).replace('(, ', '(').replace(', )', ')')
    if isinstance(x, list):
        return [nodash(v) for v in x]
    if isinstance(x, dict):
        return {k: nodash(v) for k, v in x.items()}
    return x


def log(msg):
    STATE.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now():%F %T} {msg}"
    if os.isatty(1):
        print(line, flush=True)
    with open(STATE / 'run.log', 'a', encoding='utf-8') as f:
        f.write(line + '\n')


# ── 잠깐 지나가는 실패: failed/ 로 보내지 않고 다시 한다(11-06 14:57 인터넷 3~4분 끊김으로 통화 1건이 failed 로 감) ──
TRANSIENT = re.compile(r"ENOTFOUND|EAI_AGAIN|ECONNRESET|ECONNREFUSED|ECONNABORTED|ETIMEDOUT|EHOSTUNREACH|ENETUNREACH|EPIPE|"
                       r"socket hang up|Can't reach the API|Connection error|connection (?:reset|refused|closed|aborted)|"
                       r"network|timed? ?out|overloaded|rate.?limit|usage limit|limit reached|"
                       r"Internal server error|Bad Gateway|Service Unavailable|\b(?:429|500|502|503|504|529)\b", re.I)


def transient(e):
    """다시 하면 될 실패인가: 인터넷 끊김 · 연결 오류 · 시간 초과 · Claude 서버 5xx · 과부하 · 사용량 한도."""
    return isinstance(e, (subprocess.TimeoutExpired, ConnectionError, TimeoutError)) or bool(TRANSIENT.search(f'{type(e).__name__}: {e}'))


def online(host='api.anthropic.com'):
    """이름 풀이(DNS)가 되는가. 끊겼으면 처리를 시작하지 않고 미룬다."""
    import socket
    try:
        socket.getaddrinfo(host, 443)
        return True
    except OSError:
        return False


def heartbeat():
    """긴 처리 중에 잠금(state/lock)의 시각을 새로 한다. run.sh 는 3시간 넘은 잠금을 죽은 실행으로 보고 지운다."""
    try:
        os.utime(STATE / 'lock')
    except OSError:
        pass


def sh(cmd, **kw):
    # errors='replace': whisper-cli 가 한글 한 글자를 잘라 내보내면 깨진 바이트가 섞여 녹음 전체가 실패했다(11-09 · 11-10)
    return subprocess.run([str(c) for c in cmd], check=True, capture_output=True, text=True, encoding='utf-8', errors='replace', **kw).stdout


def settings(kb=None):
    s = dict(DEFAULTS)
    p = (kb or KB) / 'settings.json'
    if p.exists():
        s.update({k: v for k, v in json.loads(p.read_text(encoding='utf-8')).items() if k in DEFAULTS})
    for k, b in BOUNDS.items():     # 저장된 값이 안전 범위 밖이면(범위를 좁히기 전에 저장된 값 등) 범위 끝으로
        if isinstance(b, tuple) and isinstance(s.get(k), (int, float)):
            s[k] = min(max(s[k], b[0]), b[1])
    return s


def save_settings(changes, why, kb=None):
    """범위(BOUNDS) 안의 값만 바꾸고, 바꾼 이유를 history 에 남긴다. git 이 이전 값을 보관한다."""
    p = (kb or KB) / 'settings.json'
    cur = json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
    applied = {}
    for k, v in changes.items():
        b = BOUNDS.get(k)
        if k not in DEFAULTS or (isinstance(b, list) and v not in b) or (isinstance(b, tuple) and not b[0] <= v <= b[1]):
            continue
        if cur.get(k, DEFAULTS[k]) != v:
            cur[k] = applied[k] = v
    if applied:
        cur.setdefault('history', []).append({'at': f"{datetime.now():%F %H:%M}", 'changes': applied, 'why': why})
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cur, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return applied


# ── 오디오 ──────────────────────────────────────────────
def probe(path):
    d = json.loads(sh([tool('ffprobe'), '-v', 'error', '-show_entries', 'stream=channels:format=duration', '-of', 'json', path]))
    return int(d['streams'][0]['channels']), float(d['format']['duration'])


def to_wav(src, dst, channels=1):
    sh([tool('ffmpeg'), '-nostdin', '-y', '-v', 'error', '-i', src, '-ar', SR, '-ac', channels, '-c:a', 'pcm_s16le', dst])
    return dst


def read_wav(path):
    with wave.open(str(path)) as w:
        ch, n = w.getnchannels(), w.getnframes()
        x = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768
    return x.reshape(-1, ch) if ch > 1 else x


def write_wav(path, x, sr=SR):
    x = np.clip(np.asarray(x, dtype=np.float32), -1, 1)
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1 if x.ndim == 1 else x.shape[1]); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((x * 32767).astype(np.int16).tobytes())


def _runs(labels, hop, min_len=0.3):
    """프레임별 라벨 → (시작, 끝, 라벨) 구간. 짧은 구간은 앞 구간에 붙인다."""
    segs = []
    for i, lab in enumerate(labels):
        if lab is None:
            continue
        t = i * hop
        if segs and segs[-1][2] == lab and t - segs[-1][1] <= hop * 3:
            segs[-1][1] = t + hop
        else:
            segs.append([t, t + hop, lab])
    out = []
    for s in segs:
        if s[1] - s[0] < min_len and out and out[-1][2] == s[2]:
            out[-1][1] = s[1]
        elif s[1] - s[0] >= min_len:
            out.append(s)
    return [tuple(s) for s in out]


def channel_segments(x):
    """진짜 스테레오(한 채널에 한 사람)면 채널 에너지로 화자 구간을 만든다. 아니면 None.
    통화에서는 이것이 화자 구분이자, 모델 채점의 정답이다."""
    if x.ndim != 2 or x.shape[1] != 2:
        return None
    L, R = x[:, 0], x[:, 1]
    if min(np.sqrt(np.mean(L ** 2)), np.sqrt(np.mean(R ** 2))) < 1e-4:
        return None
    if np.corrcoef(L[::4], R[::4])[0, 1] > 0.6:   # 같은 소리를 두 채널에 넣은 가짜 스테레오
        return None
    hop = 0.1; n = int(SR * hop); m = len(L) // n
    eL = 10 * np.log10(np.mean(L[:m * n].reshape(m, n) ** 2, axis=1) + 1e-10)
    eR = 10 * np.log10(np.mean(R[:m * n].reshape(m, n) ** 2, axis=1) + 1e-10)
    floor = max(np.percentile(np.maximum(eL, eR), 20) + 10, np.max(np.maximum(eL, eR)) - 45)
    labels = [None if max(a, b) < floor else ('L' if a >= b else 'R') for a, b in zip(eL, eR)]
    return _runs(labels, hop)


# ── 받아쓰기 (whisper.cpp + Silero VAD) ────────────────────
def whisper_prompt(prompt):
    """kb.vocab 힌트를 whisper 용으로: 낱말 순서를 뒤집는다(중요한 말이 끝에 와야 whisper.cpp 가 버리지 않음, transcribe 주석)."""
    return ', '.join(reversed(prompt[:600].split(', ')))


def transcribe(wav, out_base, s, prompt=None):
    """단어 단위 [{s, e, w, p}] (초). -ml 1 -sow 로 단어마다 시각을 받는다."""
    cmd = [tool('whisper-cli'), '-m', native(MODELS / s['whisper_model']), '-f', native(wav), '-l', 'ko', '-t', s['whisper_threads'],
           '-ml', '1', '-sow', '-ojf', '-of', native(out_base), '-np',
           '--vad', '-vm', native(MODELS / 'ggml-silero-v5.1.2.bin'), '-vt', s['vad_threshold']]
    if prompt and utf8_argv():      # 한글 윈도우 글자표(cp949)로 깨진 힌트는 오류율을 8.5 → 18.2 로 올렸다(UTF-8 힌트 8.4, 합성 6건) → 빼는 편이 낫다
        # whisper.cpp 는 프롬프트가 길면 앞을 버리고 끝 n_text_ctx/2(224)토큰만 쓴다(src/whisper.cpp 'prompt_past1.end() - n_take1').
        # kb.vocab 은 중요한 말(내 이름 · 바로잡은 말 · 자주 나온 사람)을 앞에 두므로 낱말 순서를 뒤집어 끝에 오게 한다
        cmd += ['--prompt', whisper_prompt(prompt)]
    sh(cmd)
    return parse_whisper(f'{out_base}.json')


def vad_segments(wav, threshold):
    """Silero VAD 만 따로 돌려 말소리 구간 [(시작, 끝)] 초. whisper.cpp 의 whisper-vad-speech-segments(출력은 1/100초 단위).
    87분 녹음 7초. long_engine 에 넣지 않을 무음 구간을 찾는 근거 하나(asr.heard)."""
    out = sh([tool('whisper-vad-speech-segments'), '-f', native(wav), '-vm', native(MODELS / 'ggml-silero-v5.1.2.bin'), '-vt', threshold, '-np', '-t', 4])
    return [(float(a) / 100, float(b) / 100) for a, b in re.findall(r'start = ([\d.]+), end = ([\d.]+)', out)]


def parse_whisper(path):
    data = json.loads(Path(path).read_text(encoding='utf-8', errors='replace'))
    words = []
    for seg in data.get('transcription', []):
        w = seg['text'].strip()
        if not w:
            continue
        ps = [t['p'] for t in seg.get('tokens', []) if not t['text'].startswith('[_')]
        words.append({'s': seg['offsets']['from'] / 1000, 'e': seg['offsets']['to'] / 1000, 'w': w,
                      'p': round(float(np.mean(ps)), 3) if ps else 0.0})
    return words


# ── 화자 구분 (sherpa-onnx) ───────────────────────────────
def diarize(x, s, n_speakers=-1, emb_model=None, threshold=None):
    import sherpa_onnx as so
    cfg = so.OfflineSpeakerDiarizationConfig(
        segmentation=so.OfflineSpeakerSegmentationModelConfig(
            pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(model=native(MODELS / 'seg-pyannote-3-0/model.onnx')),
            num_threads=4),
        embedding=so.SpeakerEmbeddingExtractorConfig(model=native(MODELS / (emb_model or s['emb_model'])), num_threads=4),
        clustering=so.FastClusteringConfig(num_clusters=n_speakers, threshold=threshold or s['cluster_threshold']),
        min_duration_on=0.3, min_duration_off=0.5)
    sd = so.OfflineSpeakerDiarization(cfg)
    # 끝에 무음 1초를 붙인다. sherpa-onnx 2.0.1 은 녹음 끝에 걸친 짧은 조각의 지문을 뽑다가 C++ 에서 프로세스를 끝내 버린다
    # ("This segment is too short", 파이썬 예외가 아니라 잡을 수 없음). 작성자 맥에서 163.8초 녹음 하나가 그대로 2,593번 죽어
    # 뒤 녹음 9개가 이틀 넘게 멈췄음. 실측: 뒤에 붙이면 정상, 앞에만 붙이면 그대로 죽음. 뒤에 붙여서 시각은 그대로이고, 붙인 구간은 잘라 낸다.
    end = len(x) / SR
    xp = np.concatenate([np.asarray(x, dtype=np.float32), np.zeros(SR, dtype=np.float32)])
    res = sd.process(np.ascontiguousarray(xp)).sort_by_start_time()
    segs = [(r.start, min(r.end, end), f'S{r.speaker}') for r in res if r.start < end]
    if n_speakers != -1:
        return segs
    em = emb_model or s['emb_model']
    return merge_same_voice(x, absorb_small(x, segs, em, s), em, s)


def merge_same_voice(x, segs, emb_model, s):
    """같은 사람이 여러 묶음으로 갈라진 것을 합친다. 짧은 구간마다 뽑는 지문은 흔들려서 기준값(cluster_threshold)으로는
    갈라지지만, 묶음별로 긴 말을 모아 평균 낸 지문은 같은 사람끼리 거의 같다(실측 0.88~0.98). 가장 비슷한 두 묶음을
    merge_same_voice 이상인 동안 하나씩 합친다(말한 시간 가중 평균)."""
    thr = s.get('merge_same_voice', 0.85)
    if not thr or thr >= 1:
        return segs
    emb = embed_speakers(x, segs, emb_model)
    talk = {}
    for a, b, k in segs:
        talk[k] = talk.get(k, 0) + b - a
    cent = {k: (emb[k][0] * talk[k], talk[k]) for k in emb}
    alias = {}
    while len(cent) > 1:
        ks = list(cent)
        best, pair = -1.0, None
        for i in range(len(ks)):
            vi = cent[ks[i]][0] / (np.linalg.norm(cent[ks[i]][0]) + 1e-9)
            for j in range(i + 1, len(ks)):
                vj = cent[ks[j]][0] / (np.linalg.norm(cent[ks[j]][0]) + 1e-9)
                sim = float(np.dot(vi, vj))
                if sim > best:
                    best, pair = sim, (ks[i], ks[j])
        if best < thr:
            break
        a, b = pair if cent[pair[0]][1] >= cent[pair[1]][1] else pair[::-1]   # 많이 말한 쪽 이름으로
        cent[a] = (cent[a][0] + cent[b][0], cent[a][1] + cent[b][1]); del cent[b]
        alias[b] = a
    def root(k):
        while k in alias:
            k = alias[k]
        return k
    return [(a, b, root(k)) for a, b, k in segs] if alias else segs


def absorb_small(x, segs, emb_model, s):
    """잘게 쪼개진 조각 화자를 주요 화자에 합친다. 실제 회의실 녹음은 한 사람의 짧은 말·겹친 말이 따로 묶여
    20분 회의가 32명, 31분이 86명이 됐다(주요 화자 3~9명이 말한 시간 80~95%). 기준값을 0.9 까지 올려도 조각은 남았다.
    조각(말한 시간 absorb_sec 초 또는 전체의 absorb_frac 미만) → 목소리 지문이 가장 가까운 주요 화자,
    지문을 못 뽑는 조각(짧은 구간뿐) → 시간상 가장 가까운 주요 화자 구간."""
    talk = {}
    for a, b, k in segs:
        talk[k] = talk.get(k, 0) + b - a
    total = sum(talk.values())
    if not total:
        return segs
    floor = max(s.get('absorb_sec', 3.0), s.get('absorb_frac', 0.015) * total)
    main = {k for k, v in talk.items() if v >= floor} or {max(talk, key=talk.get)}
    small = [k for k in talk if k not in main]
    if not small:
        return segs
    emb = embed_speakers(x, segs, emb_model, min_seg=0.6)
    target = {}
    for k in small:
        cands = [m for m in main if m in emb]
        if k in emb and cands:
            target[k] = max(cands, key=lambda m: float(np.dot(emb[k][0], emb[m][0])))
    mains = [t for t in segs if t[2] in main]
    out = []
    for a, b, k in segs:
        if k not in main:
            k = target.get(k) or min(mains, key=lambda m: max(m[0] - b, a - m[1], 0))[2]
        out.append((a, b, k))
    return sorted(out)


_extractors = {}
EMB_PIECE_SEC = 60      # titanet onnx 는 122.88초(12288 프레임)가 넘는 구간에서 멈춘다(11-10: 2분 넘게 이어 말한 구간에서 실패) → 길면 나눠서


def embed_speakers(x, segs, emb_model, max_sec=90, min_seg=1.0):
    """화자마다 목소리 지문(정규화된 평균 임베딩)과 쓴 길이(초)."""
    import sherpa_onnx as so
    if emb_model not in _extractors:
        _extractors[emb_model] = so.SpeakerEmbeddingExtractor(
            so.SpeakerEmbeddingExtractorConfig(model=native(MODELS / emb_model), num_threads=4))
    ex = _extractors[emb_model]
    acc = {}
    for a, b, spk in sorted(segs, key=lambda t: t[0] - t[1]):   # 긴 구간부터
        if b - a < min_seg or acc.get(spk, (0, 0))[1] >= max_sec:
            continue
        n = int(np.ceil((b - a) / EMB_PIECE_SEC))
        for i in range(n):                                      # 긴 구간은 같은 길이 조각으로(마지막 조각이 너무 짧지 않게)
            pa, pb = a + (b - a) * i / n, a + (b - a) * (i + 1) / n
            if acc.get(spk, (0, 0))[1] >= max_sec:
                break
            try:
                st = ex.create_stream(); st.accept_waveform(SR, x[int(pa * SR):int(pb * SR)]); st.input_finished()
                v = np.array(ex.compute(st)); v /= np.linalg.norm(v) + 1e-9
            except Exception as e:                              # 모델이 못 받는 조각 하나 때문에 녹음 전체가 실패하지 않게
                log(f'  목소리 지문 조각 건너뜀 {spk} {pa:.0f}~{pb:.0f}초: {type(e).__name__}: {str(e)[-80:]}')
                continue
            sv, sec = acc.get(spk, (0, 0))
            acc[spk] = (sv + v * (pb - pa), sec + (pb - pa))
    return {k: (v / (np.linalg.norm(v) + 1e-9), round(sec, 1)) for k, (v, sec) in acc.items()}


# ── 맞추기: 단어 → 화자 → 문장 ─────────────────────────────
def assign_speakers(words, segs):
    for w in words:
        best, gap = None, 9e9
        for a, b, spk in segs:
            ov = min(w['e'], b) - max(w['s'], a)
            d = -ov if ov > 0 else max(a - w['e'], w['s'] - b)
            if d < gap:
                best, gap = spk, d
        w['spk'] = best if gap < 2.0 else None
    return words


def utterances(words, gap):
    utts = []
    for w in words:
        u = utts[-1] if utts else None
        if u and u['spk'] == w['spk'] and w['s'] - u['e'] < gap and not (u['t'][-1:] in '.?!' and len(u['t']) > 80):
            u['t'] += ' ' + w['w']; u['e'] = w['e']; u['ps'].append(w['p'])
        else:
            utts.append({'s': w['s'], 'e': w['e'], 'spk': w['spk'], 't': w['w'], 'ps': [w['p']]})
    for u in utts:
        u['p'] = round(float(np.mean(u.pop('ps'))), 2)
    return mark_suspect(utts)


def mark_suspect(utts):
    """환각 의심 표시: 유튜브 자막 같은 문구, 같은 문장이 세 번 이상 연달아 나옴."""
    for u in utts:
        u['suspect'] = bool(HALLUCINATION.search(u['t']))
    for i in range(2, len(utts)):
        if utts[i]['t'] == utts[i - 1]['t'] == utts[i - 2]['t']:
            for j in (i - 2, i - 1, i):
                utts[j]['suspect'] = True
    return utts


def relabel(utts, segs):
    """S0, S1 … 을 처음 말한 순서대로 A, B, C … 로."""
    order = []
    for u in utts:
        if u['spk'] and u['spk'] not in order:
            order.append(u['spk'])
    m = {k: chr(65 + i) for i, k in enumerate(order)}
    for u in utts:
        u['spk'] = m.get(u['spk'], '?')
    return m


def analyze(src, kind, work, s, prompt=None, n_speakers=None):
    """녹음 1건 → 문장(화자·시각)·화자별 지문·처리 시간. 판단 없음.
    kind = 받은 폴더(call · meeting · memo). 회의 · 통화(여러 사람)는 whisper 다음에 long_engine 으로 다시 한다(asr.py)."""
    from . import asr
    work.mkdir(parents=True, exist_ok=True)
    ch, dur = probe(src)
    t0 = time.time()
    mono = to_wav(src, work / 'mono.wav', 1)
    x = read_wav(mono)
    chan = channel_segments(read_wav(to_wav(src, work / 'stereo.wav', 2))) if ch == 2 else None
    t1 = time.time()
    words = transcribe(mono, work / 'stt', s, prompt)
    t2 = time.time()
    if chan:
        segs, how = chan, 'channel'
    else:
        n = n_speakers or -1        # 통화도 '2명' 힌트보다 기준값으로 나누는 편이 합성 채점에서 나았다(titanet 84% vs 53%)
        segs, how = diarize(x, s, n), 'model'
    t3 = time.time()
    assign_speakers(words, segs)
    utts = utterances(words, s['utt_gap'])
    eng = asr.pick(s, kind, dur, utts, how)
    long = asr.run_long(eng, x, words, s, work, prompt, speech=asr.heard(mono, segs, s)) if eng else None
    t4 = time.time()
    if long:
        utts, segs, info = long; how = eng
        emb = embed_speakers(x, segs, s['emb_model'])
        voices = {k: {'emb': v.tolist(), 'sec': sec} for k, (v, sec) in emb.items()}
    else:
        m = relabel(utts, segs)
        emb = embed_speakers(x, segs, s['emb_model'])
        voices = {m[k]: {'emb': v.tolist(), 'sec': sec} for k, (v, sec) in emb.items() if k in m}
    talk = {}
    for u in utts:
        talk[u['spk']] = talk.get(u['spk'], 0) + u['e'] - u['s']
    return {'duration': round(dur, 1), 'channels': ch, 'diar': how, 'utts': utts, 'voices': voices, 'words': words,
            'talk_sec': {k: round(v, 1) for k, v in talk.items()},
            'timing': {'convert': round(t1 - t0, 1), 'stt': round(t2 - t1, 1), 'diar': round(t3 - t2, 1),
                       **({'long': round(t4 - t3, 1)} if eng else {})},
            'models': {'whisper': s['whisper_model'], 'emb': s['emb_model'], 'threshold': s['cluster_threshold'],
                       **({'long': info} if long else {'long_failed': eng} if eng else {})}}


def fmt_ts(sec):
    sec = int(sec)
    return f'{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}' if sec >= 3600 else f'{sec // 60:02d}:{sec % 60:02d}'
