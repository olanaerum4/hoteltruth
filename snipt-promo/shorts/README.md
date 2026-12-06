# Snipt – 16:9 feature videos

Three short videos built from Snipt's real web UI (`klipp/web/styles.css` and page markup), voiced by ElevenLabs "Laura".

| File | Length | What |
| --- | --- | --- |
| `../snipt-watch-it-work.mp4` | 23 s | Walkthrough: paste link → progress → scored shorts → restyle/edit |
| `../snipt-before-after.mp4` | 14 s | 16:9 podcast vs. the vertical Snipt clip |
| `../snipt-edit-by-deleting-words.mp4` | 14 s | Strike words in the transcript, apply, clip is re-cut |

## Re-render

1. Copy `klipp/web/*` and the files in this folder into one directory and serve it: `python3 -m http.server 8765`
2. Voice: edit `scripts.json`, run `python3 vo.py` (writes `vo/` and `timing.json`; scenes follow the voice timing)
3. Frames: `node rend.js v1 <seconds> f1` (likewise v2 → f2, v3 → f3)
4. Audio + encode: put `music_v1.mp3` … next to it and run `python3 mux.py`

The pages show the real UI driven by a timeline; job data and clip artwork are illustrative.

## Stock footage

The people inside the phones are real Pexels clips (free Pexels license), not illustrations.
Run `../stock.sh` to download and build `stock/s1..s5.webm` (git-ignored), then copy or link
`stock/` next to the served pages. `kit.js` seeks each `<video>` frame-exactly (`K.sync()`),
so renders stay deterministic.

| File | Pexels video |
| --- | --- |
| s1 | https://www.pexels.com/video/8048443/ |
| s2 | https://www.pexels.com/video/6892735/ |
| s3 | https://www.pexels.com/video/8246857/ |
| s4 | https://www.pexels.com/video/6878208/ |
| s5 | https://www.pexels.com/video/4540101/ |
