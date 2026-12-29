#!/usr/bin/env bash
# Installs the video-editing toolkit for a fresh session (Linux, Node 20+, uv, git, ffmpeg).
# Everything third-party goes to ~/video-tools and ~/.claude/skills, not into this repository.
# Usage: bash scripts/setup-video-tools.sh
set -u
T=${VIDEO_TOOLS_HOME:-$HOME/video-tools}; SK=$HOME/.claude/skills; REPO=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$T/logs" "$SK"

pin() { # name url commit : shallow checkout of one fixed commit
  local d=$T/$1
  [ "$(git -C "$d" rev-parse HEAD 2>/dev/null)" = "$3" ] && return 0
  mkdir -p "$d" && git -C "$d" init -q && { git -C "$d" remote add origin "$2" 2>/dev/null || true; } &&
    git -C "$d" fetch -q --depth 1 origin "$3" && git -C "$d" checkout -q -f FETCH_HEAD
}
link() { # skill-name source-dir : never replaces a real folder
  if [ -e "$SK/$1" ] && [ ! -L "$SK/$1" ]; then echo "kept existing $SK/$1"; else ln -sfn "$2" "$SK/$1"; fi
}

ffmpeg_skill() { npm i -g --no-audit --no-fund ffmpeg-skill@5.5.1; }
herk()     { if [ -f "$REPO/herk-edit-kit/package.json" ]; then cd "$REPO/herk-edit-kit" && npm ci --no-audit --no-fund; fi; }
remotion() { pin remotion-skills https://github.com/remotion-dev/skills 2d814248b8204fd4ee081ec67a8d334f020a3b88 && link remotion-best-practices "$T/remotion-skills/skills/remotion-best-practices"; }
shotcraft(){ pin video-shotcraft https://github.com/Vincentwei1021/video-shotcraft ab34074c46f78e9bce3ea8455203d5c684f136eb && link video-shotcraft "$T/video-shotcraft"; }
pixelfx()  { pin pixelfx https://github.com/patch-gg/pixelfx 5294518ce7c72e48b6100a744596e0acf57f2826 && link pixelfx "$T/pixelfx/skills/pixelfx"; }
flow()     { pin googleflow-prompter https://github.com/phatlines/googleflow-prompter 229e344d8c3c732b9c951fbc33682136bf7d2cd2 && link flow "$T/googleflow-prompter/flow"; }
gemini()   { pin gemini-skills https://github.com/google-gemini/gemini-skills f4f25e3c8b55af599231b0a00f97dfd56d031cb2 && link gemini-omni-flash-api "$T/gemini-skills/skills/gemini-omni-flash-api"; }
elevenlabs() { # needs an ElevenLabs API key saved for api.elevenlabs.io in the environment's network secrets
  pin elevenlabs-skills https://github.com/elevenlabs/skills 0b96c4747da23706eb3dcd1a305f3424417d3c10 || return 1
  local k; for k in text-to-speech sound-effects music voice-isolator; do link elevenlabs-$k "$T/elevenlabs-skills/$k"; done
}
lemo() {
  pin lemo-opuscar https://github.com/lemomo-ai/lemo-opuscar 439b98af08b04400f8fd8a8dd19cd773c0c96532 && link lemo-opuscar "$T/lemo-opuscar/plugin/skills/lemo-opuscar" &&
  ln -sfn "$T/lemo-opuscar" "$HOME/lemo-opuscar" && cd "$T/lemo-opuscar" && npm ci --no-audit --no-fund &&
  { [ -x .venv/bin/python ] || uv venv -q --python 3.12 .venv; } && uv pip install -q --python .venv/bin/python -r requirements.txt &&
  # the skill's own "installed" markers (same checksums as its setup.sh), so it doesn't reinstall
  cat package.json package-lock.json | cksum | cut -d' ' -f1 > node_modules/.lemo-ok &&
  echo "$(cksum < requirements.txt | cut -d' ' -f1)-$(.venv/bin/python -V 2>&1 | cut -d. -f1,2)" > .venv/.lemo-core
}
python_tools() { # beat detection, maths animation (manim builds against Pango)
  if ! pkg-config --exists pangocairo; then
    apt-get install -y -q libpango1.0-dev libcairo2-dev pkg-config || { apt-get update -q; apt-get install -y -q libpango1.0-dev libcairo2-dev pkg-config; } || return 1
  fi
  { [ -x "$T/py/bin/python" ] || uv venv -q --python 3.13 "$T/py"; } && uv pip install -q --python "$T/py/bin/python" librosa==1.1.0 manim==0.22.1
}
blender() { # Blender as a Python module (headless) + the MCP server for a desktop Blender
  { [ -x "$T/blender/bin/python" ] || uv venv -q --python 3.13 "$T/blender"; } && uv pip install -q --python "$T/blender/bin/python" bpy==5.3.1 mcp-for-blender==2.7.0
}
rapier() {
  mkdir -p "$T/rapier" && cd "$T/rapier" && { [ -f package.json ] || echo '{"name":"rapier-kit","private":true}' > package.json; } &&
  npm i --no-audit --no-fund @react-three/rapier@2.2.0 @react-three/fiber@9 three react@19 react-dom@19
}

jobs="ffmpeg_skill herk remotion shotcraft pixelfx flow gemini elevenlabs lemo python_tools blender rapier"
declare -A pid
for j in $jobs; do ( $j ) > "$T/logs/$j.log" 2>&1 & pid[$j]=$!; done
bad=0
for j in $jobs; do if wait "${pid[$j]}"; then echo "ok    $j"; else echo "FAIL  $j (see $T/logs/$j.log)"; bad=1; fi; done
exit $bad
