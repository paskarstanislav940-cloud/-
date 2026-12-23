---
name: new-video
description: Produce a finished, upload-ready YouTube episode (video, subtitles, thumbnails, description) for the "number behind the bill" channel using studio/. Use when the user asks for the next video or names a topic.
---
The user only uploads. Do everything else, and report in Russian. The video itself is in US English.

1. **Research.** Search primary sources (regulators, court filings, statutes). Keep only claims you can source; note disputes and the other side. Hedge what is unverified.
2. **Model.** Write `studio/episodes/NNN-slug/model.py`. Every example number must come from it. Find a counterintuitive result; if there is none, change the angle.
3. **Script.** 1,250-1,500 words, `script.txt` format as in episode 001. Open on one concrete number that does not add up. No invented expert persona, no personal advice, "lawsuit alleges" rather than accusations.
4. **Do not clone episode 001.** New structure, new central visual metaphor, new simulation, new palette emphasis. YouTube demonetizes templated series; reuse `lib/engine.js` props, not scenes.
5. **Scenes.** Something changes on screen every 3-6 seconds; no near-empty frame longer than 2 seconds; bars to scale or labelled. Run `tools/tts.py`, then `render.js --sheet`, and look at every sheet for overlap and clipping.
6. **Build** with `make.sh` (run in the background; the render takes several minutes). Then check: `tools/check_voice.py`, final contact sheet from the mp4, duration, loudness near -14 LUFS.
7. **Package.** Write `release/UPLOAD.md` like episode 001, including what the user must check by hand. Send video, subtitles, thumbnails and UPLOAD.md with SendUserFile. Commit sources, not mp4/wav.
