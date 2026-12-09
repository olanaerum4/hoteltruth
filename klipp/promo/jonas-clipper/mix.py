"""Voice + ducked music + SFX cued from timeline.json -> out/jonas-clipper-9x16.mp4 (-14 LUFS)."""
import json, subprocess
TL = json.load(open("timeline.json")); W = {s["id"]: [w["t"] for w in s["words"]] for s in TL["scenes"]}
w = lambda s, i: W[s][i]
total = TL["total"]
cues = [("pop", w("jonas",2)-.05), ("pop", w("jonas",7)-.05), ("pop", w("jonas",8)-.05), ("error", w("jonas",13)-.05),
        ("hit", w("red",3)), ("error", w("red",3)+.05), ("whoosh", w("finds",0)-.15), ("hit", w("finds",3)-.08),
        ("swipe", w("finds",4)-.05), ("swipe", w("finds",5)+.08), ("stamp", w("finds",8)-.05), ("pop", w("finds",8)+.08),
        ("hit", w("cents",0)-.08), ("stamp", w("cents",6)+.15)]
cues += [("tick", w("cents",7) + i * 0.13) for i in range(9)] + [("cash", w("cents",7)+1.15), ("pop", w("cents",15)-.1)]
cues += [("swipe", w("vod",0)-.05), ("swipe", w("vod",1)), ("pop", w("vod",5)-.05),
         ("pop", w("vod",7)-.05), ("pop", w("vod",8)), ("pop", w("vod",9)), ("whoosh", w("vod",10)-.2),
         ("pop", w("vod",16)-.1), ("pop", w("vod",16)+.02), ("pop", w("vod",16)+.14), ("pop", w("vod",18)-.05),
         ("hit", w("thatsit",1)-.12), ("pop", w("thatsit",5)-.1), ("swipe", w("cheap",0)-.05), ("stamp", w("cheap",0)+.25),
         ("pop", w("cheap",1)-.05), ("pop", w("cheap",2)), ("whoosh", w("cta",0)-.3), ("hit", w("cta",3)-.1), ("pop", w("cta",4)+.15)]
vol = {"pop": .45, "hit": .5, "whoosh": .45, "swipe": .4, "stamp": .45, "tick": .22, "cash": .45, "error": .35}
# music: source drop is at ~12.45 s; start the bed so the drop lands just after the cream wipe,
# then splice 16 beats back (22.53 -> 13.925 s) so full energy runs to the end.
start = max(0.0, 12.45 - (w("finds", 0) + 0.05))
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "music/bed.mp3", "-filter_complex",
    f"[0]atrim={start:.3f}:22.53,asetpts=PTS-STARTPTS[a];[0]atrim=13.925:36,asetpts=PTS-STARTPTS[b];[a][b]acrossfade=d=0.03:c1=tri:c2=tri",
    "music/bed_edit.wav"], check=True)
args = ["ffmpeg", "-v", "error", "-y", "-i", "out/video_silent.mp4", "-i", "voice.wav", "-i", "music/bed_edit.wav"]
f = [f"[2]atrim=0:{total},afade=t=in:d=0.3,afade=t=out:st={total-1.3}:d=1.3,volume=0.32[mus]",
     "[1]asplit=2[v1][v2]", "[mus][v2]sidechaincompress=threshold=0.03:ratio=6:attack=15:release=350[duck]"]
labels = []
for i, (name, t) in enumerate(cues):
    args += ["-i", f"sfx/{name}.mp3"]; n = 3 + i; ms = max(0, int(t * 1000))
    f.append(f"[{n}]volume={vol[name]},adelay={ms}|{ms}[s{i}]"); labels.append(f"[s{i}]")
f.append(f"[v1][duck]{''.join(labels)}amix=inputs={2+len(labels)}:normalize=0,atrim=0:{total},loudnorm=I=-14:TP=-1.5:LRA=11[a]")
args += ["-filter_complex", ";".join(f), "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-movflags", "+faststart", "-shortest", "out/jonas-clipper-9x16.mp4"]
subprocess.run(args, check=True); print("ok", len(cues), "cues")
