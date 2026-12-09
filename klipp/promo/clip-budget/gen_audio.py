import json, urllib.request, os
H = {"Content-Type": "application/json", "xi-api-key": "dummy"}
def post(url, body, out):
    if os.path.exists(out): return
    try:
        open(out, "wb").write(urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode(), headers=H), timeout=300).read()); print("ok", out)
    except urllib.error.HTTPError as e: print("FAIL", out, e.code, e.read()[:300])
post("https://api.elevenlabs.io/v1/music", {"prompt": "Instrumental only, no vocals. Chill lo-fi hip hop beat, warm Rhodes keys, soft dusty drums, mellow bass, 84 bpm, cozy late-night bedroom vibe, steady and consistent from start to finish with no big drops, 30 seconds.", "music_length_ms": 30000}, "music/bed.mp3")
S = {"type": ("soft quiet laptop keyboard typing, gentle keystrokes, close up", 2.0),
     "strike": ("felt marker pen quick strike through line on paper", 0.7),
     "ding": ("very soft subtle positive notification chime, gentle", 0.9),
     "whoosh": ("very soft gentle air swish transition, subtle", 0.8),
     "tap": ("soft single phone screen tap click, subtle", 0.4)}
for k, (txt, d) in S.items():
    post("https://api.elevenlabs.io/v1/sound-generation", {"text": txt, "duration_seconds": d, "prompt_influence": 0.6}, f"sfx/{k}.mp3")
