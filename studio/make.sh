#!/bin/bash
# ./make.sh episodes/001-escrow  -> <episode>/release/ with everything needed for upload
set -e; cd "$(dirname "$0")"; EP=$1; R=$EP/release; mkdir -p "$R" models
[ -d node_modules ] || npm ci --silent
python3 -c "import kokoro_onnx, soundfile" 2>/dev/null || pip install -q kokoro-onnx soundfile numpy
export KOKORO_DIR=${KOKORO_DIR:-$PWD/models}
for f in kokoro-v1.0.onnx voices-v1.0.bin; do [ -s "$KOKORO_DIR/$f" ] || curl -fsSL -o "$KOKORO_DIR/$f" "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/$f"; done
[ -f "$EP/model.py" ] && python3 "$EP/model.py" >/dev/null
python3 tools/tts.py "$EP"
python3 tools/audio.py "$EP" & A=$!
node tools/render.js "$EP"; wait $A
ffmpeg -y -loglevel error -i "$EP/build/video.mp4" -i "$EP/build/mix.wav" -map 0:v -map 1:a -c:v copy -af loudnorm=I=-14:TP=-1.5:LRA=11 -ar 48000 -c:a aac -b:a 192k -shortest -movflags +faststart "$R/video.mp4"
python3 tools/srt.py "$EP" "$R/subtitles.srt"
node "$EP/thumb.js" "$R"
