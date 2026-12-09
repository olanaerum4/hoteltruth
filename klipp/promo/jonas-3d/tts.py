"""Voice every scene with ElevenLabs (with word timestamps), trim silence, speed up, build timeline.json + voice.wav."""
import json, base64, subprocess, urllib.request, os, sys
S = json.load(open("script.json"))
os.makedirs("audio", exist_ok=True)
def tts(text, path):
    if os.path.exists(path + ".json"): return json.load(open(path + ".json"))
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{S['voice']}/with-timestamps?output_format=mp3_44100_128",
        data=json.dumps({"text": text, "model_id": S["model"],
                         "voice_settings": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.35}}).encode(),
        headers={"Content-Type": "application/json", "xi-api-key": "dummy"})
    d = json.load(urllib.request.urlopen(req))
    open(path + ".mp3", "wb").write(base64.b64decode(d["audio_base64"]))
    json.dump(d["alignment"], open(path + ".json", "w"))
    return d["alignment"]
def words(al, speed, offset_trim):
    out, cur, start = [], "", None
    for ch, a, b in zip(al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]):
        if ch.isspace():
            if cur: out.append({"w": cur, "t": (start - offset_trim) / speed}); cur = ""
            continue
        if not cur: start = a
        cur += ch
    if cur: out.append({"w": cur, "t": (start - offset_trim) / speed})
    return out
t, scenes, parts = 0.25, [], []
for sc in S["scenes"]:
    p = f"audio/{sc['id']}"
    al = tts(sc["say"], p)
    first = al["character_start_times_seconds"][0]; last = al["character_end_times_seconds"][-1]
    lead = max(0, first - 0.03)
    dur_raw = (last + 0.12) - lead
    sp = S["speed"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{lead}", "-t", f"{dur_raw}", "-i", p + ".mp3",
                    "-af", f"atempo={sp},afade=t=out:st={dur_raw/sp-0.05}:d=0.05", "-ar", "48000", "-ac", "2", p + ".wav"], check=True)
    dur = dur_raw / sp
    w = words(al, sp, lead)
    scenes.append({"id": sc["id"], "start": round(t, 3), "dur": round(dur, 3), "words": [{"w": x["w"], "t": round(t + x["t"], 3)} for x in w]})
    parts.append((p + ".wav", t))
    t += dur + 0.17
total = t + 1.6
inputs, filt = [], []
for i, (f, st) in enumerate(parts):
    inputs += ["-i", f]; filt.append(f"[{i}]adelay={int(st*1000)}|{int(st*1000)}[a{i}]")
filt.append("".join(f"[a{i}]" for i in range(len(parts))) + f"amix=inputs={len(parts)}:normalize=0,apad=whole_dur={total}[out]")
subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(filt), "-map", "[out]", "-t", f"{total}", "voice.wav"], check=True)
json.dump({"total": round(total, 3), "scenes": scenes}, open("timeline.json", "w"), indent=1)
print(f"total {total:.2f}s"); [print(s["id"], s["start"], s["dur"]) for s in scenes]
