#!/bin/zsh
# voice-archive 실행 환경 준비 (여러 번 실행해도 안전: 이미 있는 것은 건너뜀)
#   setup.sh          brew 패키지 · 파이썬 venv · 모델 받기 · 회의 엔진(long_engine) 준비
#   setup.sh -n       무엇을 할지 보여 주기만
# 모델·venv 위치: $VA_HOME (기본 ~/Agents/voice-archive) 아래 models/ · venv/
# install.sh 는 rsync(--delete 없음)라 이 폴더들을 지우지 않는다.
set -e
DRY=0; [[ $1 == -n ]] && DRY=1
VA_HOME=${VA_HOME:-$HOME/Agents/voice-archive}
M=$VA_HOME/models
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
# 다른 패키지를 건드리지 않게: 자동 갱신·의존 패키지 올리기 끔
export HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_INSTALL_UPGRADE=1 HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK=1 HOMEBREW_NO_ENV_HINTS=1

say_() { print -r -- "[setup] $*"; }
run() { (( DRY )) && say_ "(미리보기) $*" || "$@"; }

# 1) brew
for f in ffmpeg whisper-cpp rclone; do
  if brew list --versions $f >/dev/null 2>&1; then say_ "brew $f 있음"; else run brew install $f; fi
done

# 2) 파이썬 venv (sherpa-onnx 2.0.1 은 cp314 arm64 바퀴 파일이 있어 기본 3.14 사용)
#    패키지 판은 모두 == 로 고정하고, 소스 빌드 없이 PyPI 바퀴 파일만 받는다(--only-binary). 올릴 때는 판을 바꾸고 시험한 뒤에 고친다
PIP_PINS=(sherpa-onnx==2.0.1 sherpa-onnx-core==2.0.1 numpy==2.5.4)
if [[ ! -x $VA_HOME/venv/bin/python ]]; then
  run mkdir -p $VA_HOME
  run /opt/homebrew/bin/python3 -m venv $VA_HOME/venv
fi
if (( ! DRY )); then
  # 고정한 판과 같은 것만 이미 있는 것으로 본다(다르면 고정한 판으로 맞춘다)
  $VA_HOME/venv/bin/python -c 'import sys, importlib.metadata as m
for p in sys.argv[1:]:
    n, v = p.split("==")
    assert m.version(n) == v' $PIP_PINS 2>/dev/null \
    || $VA_HOME/venv/bin/pip install -q --only-binary :all: $PIP_PINS
  say_ "venv: $($VA_HOME/venv/bin/python -c 'import sherpa_onnx,numpy;print("sherpa-onnx",sherpa_onnx.__version__,"numpy",numpy.__version__)')"
fi

# 3) 모델 (이름 SHA-256 주소): 받는 중 끊기면 .part 에서 이어 받는다
#    Hugging Face 는 커밋(revision)을 주소에 고정하고, 받은 파일의 SHA-256 이 아래 값과 같을 때만 쓴다.
#    다르면 지우지 않고 옆으로 옮겨(.bad) 멈춘다. 값은 Hugging Face 공개 API(lfs.oid) · GitHub 릴리스 digest 에서 얻은 것
HF=https://huggingface.co
GH=https://github.com/k2-fsa/sherpa-onnx/releases/download
REV_WHISPER=5359861c739e955e79d9a303bcbc70fb988958b1   # ggerganov/whisper.cpp
REV_VAD=9ffd54a1e1ee413ddf265af9913beaf518d1639b       # ggml-org/whisper-vad
MODELS=(
  "ggml-large-v3-turbo.bin  1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69  $HF/ggerganov/whisper.cpp/resolve/$REV_WHISPER/ggml-large-v3-turbo.bin"
  "ggml-large-v3.bin        64d182b440b98d5203c4f9bd541544d84c605196c4f7b845dfa11fb23594d1e2  $HF/ggerganov/whisper.cpp/resolve/$REV_WHISPER/ggml-large-v3.bin"
  "ggml-silero-v5.1.2.bin   29940d98d42b91fbd05ce489f3ecf7c72f0a42f027e4875919a28fb4c04ea2cf  $HF/ggml-org/whisper-vad/resolve/$REV_VAD/ggml-silero-v5.1.2.bin"
  "seg-pyannote-3-0.tar.bz2 24615ee884c897d9d2ba09bb4d30da6bb1b15e685065962db5b02e76e4996488  $GH/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2"
  "emb-campplus-zh_en.onnx  53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b  $GH/speaker-recongition-models/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"
  "emb-wespeaker-r34.onnx   e9848563da86f263117134dfd7ad63c92355b37de492b55e325400c9d9c39012  $GH/speaker-recongition-models/wespeaker_en_voxceleb_resnet34_LM.onnx"
  "emb-titanet-small.onnx   ad4a1802485d8b34c722d2a9d04249662f2ece5d28a7a039063ca22f515a789e  $GH/speaker-recongition-models/nemo_en_titanet_small.onnx"
)

# 받은 파일(.part)의 SHA-256 확인: verify_sha <파일> <기대 값>. 다르면 .bad 로 옮기고 1
verify_sha() {
  local f=$1 want=$2 got
  got=$(shasum -a 256 "$f" | awk '{print $1}')
  [[ -n $want && $got == $want ]] && return 0
  mv -f "$f" "${f%.part}.bad"
  say_ "SHA-256 이 달라서 쓰지 않음: ${${f:t}%.part}"
  say_ "  받은 값 $got"
  say_ "  기대 값 $want"
  say_ "  파일은 지우지 않고 옆으로 옮김: ${f%.part}.bad (원인을 확인한 뒤 지우고 다시 실행)"
  return 1
}
run mkdir -p $M
for line in $MODELS; do
  name=${line%% *}; url=${line##* }; sha=${${=line}[2]}
  [[ $name == *.tar.bz2 ]] && done_mark=$M/${name%.tar.bz2} || done_mark=$M/$name
  if [[ -e $done_mark ]]; then say_ "모델 $name 있음"; continue; fi
  if (( DRY )); then say_ "(미리보기) 받기 $name ← $url"; continue; fi
  curl -fL --retry 3 -C - -s -o "$M/$name.part" "$url"
  verify_sha "$M/$name.part" "$sha" || exit 1
  mv "$M/$name.part" "$M/$name"
  if [[ $name == *.tar.bz2 ]]; then
    tmp=$M/.x-$$; mkdir -p $tmp; tar -xjf "$M/$name" -C $tmp
    mv $tmp/*(/[1]) "$done_mark"; rm -rf $tmp "$M/$name"
  fi
  say_ "모델 $name 받음 ($(du -h ${done_mark} | tail -1 | cut -f1))"
done
# 4) 회의 · 통화 엔진 (settings 의 long_engine, 기본 vibevoice: 전용 venv VA_HOME/engines/mlx-audio + 모델 약 9GB, tools/va/asr.py)
if (( DRY )); then
  [[ -x $VA_HOME/venv/bin/python ]] && (cd ${0:A:h} && $VA_HOME/venv/bin/python -m va engines | sed 's/^/[setup] (미리보기) /')
else
  (cd ${0:A:h} && $VA_HOME/venv/bin/python -m va engine-setup | sed 's/^/[setup] /')
fi
say_ "완료"
