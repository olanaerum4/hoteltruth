# Snipt promo videos

Each folder is one video: `script.json` (lines + voice) → `tts.py` (ElevenLabs voice, word timings → `timeline.json`, `voice.wav`)
→ `video.html` (deterministic `render(t)`) → `render.js` (Playwright, 30 fps → `out/video_silent.mp4`) → `mix.py` (voice, ducked music, SFX, −14 LUFS).
`gen_audio.py` makes the music bed and SFX. Generated audio, frames and MP4s are git-ignored.

| Folder | Video |
| --- | --- |
| `jonas-clipper/` | "Jonas the clipper": OpusClip $29 vs Snipt $9, Liam voice, 1.22× (≈31 s) |
| `clip-budget/` | "My clipping budget": native notes-style, lo-fi bed, Liam voice (≈24 s) |
| `jonas-3d/` | 3D Jonas (three.js, built in code: pink hoodie, headset) in his room; same voice as clip-budget (≈24 s). `npm i` first; render.js serves promo/ over http |
| `story/` | First draft (podcast Jonas), voice only |

Phone clips use the real Snipt example outputs in `web/examples/`. Extract their frames once:

    cd jonas-clipper && for c in 1_podcast 2_gaming 3_vlog; do mkdir -p frames/clips/$c; ffmpeg -i ../../web/examples/$c.mp4 -vf fps=30,scale=432:768 -q:v 3 frames/clips/$c/%04d.jpg; done

(`clip-budget/frames` is a symlink to `jonas-clipper/frames`.)

Run: `python3 tts.py && python3 gen_audio.py && node render.js --preview 1,5,10 && node render.js && python3 mix.py`

Prices in the videos (check on the day you post): OpusClip Pro $29/mo for 300 min (opus.pro/pricing, Dec 2026); Snipt Pro $9/mo for 300 min (launch price, code defaults).
