# cartoon-shorts

Vertical cartoon shorts drawn in code (Remotion), with a local AI voice and backgrounds. No paid generation.

1. `scripts/voice.py 1`: narration (Qwen3-TTS, Apache-2.0) into `vo/`. Needs `pip install qwen-tts`.
2. `scripts/align.py vo/q1.wav`: word timings (faster-whisper, `av<19`). Copy the JSON to `src/vo.json`.
   The sample sped the voice up 1.13x with ffmpeg `atempo` and divided the timings by 1.13.
3. `scripts/backgrounds.py`: backgrounds (FLUX.2 klein 4B, Apache-2.0) into `bg/`. Needs `pip install diffusers accelerate`.
4. `node render.mjs all`: silent video into `out/v.mp4`. `node render.mjs still 1.5 3` renders stills.
5. `scripts/audio.py`: music and sound effects into `out/` (numpy, scipy). Mix with ffmpeg, voice on top.

Behind a restricted network set `HF_HUB_DISABLE_XET=1` for model downloads.
Characters: `Man` (kid, pal, gran), `Swing`, `Bench`, `Pigeon`, `Cell`, `Drop` in `src/index.tsx`.
