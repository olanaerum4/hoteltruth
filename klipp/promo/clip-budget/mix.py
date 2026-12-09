"""Voice + lo-fi bed (ducked) + a few soft SFX -> out/clip-budget-9x16.mp4 (-14 LUFS)."""
import json, subprocess

TL = json.load(open("timeline.json"))
W = {s["id"]: [x["t"] for x in s["words"]] for s in TL["scenes"]}
w = lambda s, i: W[s][i]
total = TL["total"]

# typing sound per note line: same start/end as the LINES in video.html
typing = [(w("budget", 0), w("budget", 3) + .35), (w("budget", 4), w("budget", 7) + .25),
          (w("opus", 5) - .05, w("opus", 11) + .2), (w("opus", 11) + .2, w("over", 0)),
          (w("over", 2), w("over", 7) + .2), (w("snipt", 3) - .05, w("snipt", 5) + .1),
          (w("snipt", 6), w("snipt", 9) + .25), (w("left", 0), w("left", 2)),
          (w("cents", 1) - .05, w("cents", 4) + .1), (w("cta", 0), w("cta", 4) + .25)]
cues = [("strike", w("snipt", 0), .5), ("strike", w("snipt", 0) + .3, .45),
        ("ding", w("left", 2), .35), ("ding", w("cents", 4) - .1, .35),
        ("whoosh", w("what", 0) - .3, .4), ("whoosh", w("cents", 0) - .2, .35)]

args = ["ffmpeg", "-v", "error", "-y", "-i", "out/video_silent.mp4", "-i", "voice.wav", "-i", "music/bed.mp3"]
f = [f"[2]atrim=0:{total},afade=t=in:d=0.4,afade=t=out:st={total - 1.4}:d=1.4,volume=0.42[mus]",
     "[1]asplit=2[v1][v2]",
     "[mus][v2]sidechaincompress=threshold=0.04:ratio=4:attack=20:release=400[duck]"]
labels, n = [], 3
for a, b in typing:
    d = min(2.0, max(0.2, b - a)); ms = int(a * 1000)
    args += ["-i", "sfx/type.mp3"]
    f.append(f"[{n}]atrim=0:{d:.3f},afade=t=out:st={max(0, d - 0.08):.3f}:d=0.08,volume=0.28,adelay={ms}|{ms}[s{n}]")
    labels.append(f"[s{n}]"); n += 1
for name, t, v in cues:
    args += ["-i", f"sfx/{name}.mp3"]; ms = int(max(0, t) * 1000)
    f.append(f"[{n}]volume={v},adelay={ms}|{ms}[s{n}]"); labels.append(f"[s{n}]"); n += 1
f.append(f"[v1][duck]{''.join(labels)}amix=inputs={2 + len(labels)}:normalize=0,atrim=0:{total},"
         "loudnorm=I=-14:TP=-1.5:LRA=11[a]")
args += ["-filter_complex", ";".join(f), "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac",
         "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-shortest", "out/clip-budget-9x16.mp4"]
subprocess.run(args, check=True)
print("ok")
