"""Voice + lo-fi bed (ducked) + soft SFX -> out/jonas-3d-9x16.mp4 (-14 LUFS). Reuses clip-budget voice, music and SFX."""
import json, subprocess
TL = json.load(open("timeline.json")); W = {s["id"]: [x["t"] for x in s["words"]] for s in TL["scenes"]}
w = lambda s, i: W[s][i]; total = TL["total"]
typing = [(0.3, w("over", 2) - 0.1), (w("left", 2) + 0.3, w("what", 0) - 0.6), (w("cents", 0) + 0.5, w("cta", 0) - 0.3)]
cues = [("ding", w("budget", 4) - .1, .25), ("ding", w("opus", 5) - .1, .22), ("strike", w("over", 2) - .05, .35),
        ("strike", w("snipt", 0), .45), ("ding", w("snipt", 3) - .1, .3), ("ding", w("left", 0) - .1, .35),
        ("whoosh", w("what", 0) - .6, .45), ("whoosh", w("cents", 0) - .3, .4), ("ding", w("cents", 1) - .1, .3), ("ding", w("cta", 3) - .15, .35)]
args = ["ffmpeg", "-v", "error", "-y", "-i", "out/video_silent.mp4", "-i", "voice.wav", "-i", "music/bed.mp3"]
f = [f"[2]atrim=0:{total},afade=t=in:d=0.4,afade=t=out:st={total - 1.4}:d=1.4,volume=0.42[mus]", "[1]asplit=2[v1][v2]",
     "[mus][v2]sidechaincompress=threshold=0.04:ratio=4:attack=20:release=400[duck]"]
labels, n = [], 3
for a, b in typing:
    t0 = a
    while t0 < b - 0.2:                      # loop the 2 s typing sample across the interval
        d = min(2.0, b - t0); ms = int(t0 * 1000); args += ["-i", "sfx/type.mp3"]
        f.append(f"[{n}]atrim=0:{d:.3f},afade=t=out:st={max(0, d - 0.1):.3f}:d=0.1,volume=0.16,adelay={ms}|{ms}[s{n}]"); labels.append(f"[s{n}]"); n += 1
        t0 += d
for name, t, v in cues:
    args += ["-i", f"sfx/{name}.mp3"]; ms = int(max(0, t) * 1000)
    f.append(f"[{n}]volume={v},adelay={ms}|{ms}[s{n}]"); labels.append(f"[s{n}]"); n += 1
f.append(f"[v1][duck]{''.join(labels)}amix=inputs={2 + len(labels)}:normalize=0,atrim=0:{total},loudnorm=I=-14:TP=-1.5:LRA=11[a]")
args += ["-filter_complex", ";".join(f), "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-movflags", "+faststart", "-shortest", "out/jonas-3d-9x16.mp4"]
subprocess.run(args, check=True); print("ok")
