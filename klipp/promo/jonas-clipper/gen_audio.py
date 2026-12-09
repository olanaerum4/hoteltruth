"""Music bed + SFX via ElevenLabs."""
import json, urllib.request, os
H = {"Content-Type": "application/json", "xi-api-key": "dummy"}
def post(url, body, out):
    if os.path.exists(out): return
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode(), headers=H), timeout=240)
        open(out, "wb").write(r.read()); print("ok", out)
    except urllib.error.HTTPError as e:
        print("FAIL", out, e.code, e.read()[:300])
post("https://api.elevenlabs.io/v1/music",
     {"prompt": "Instrumental, no vocals. 34 seconds. Starts dark, minimal and tense: low muted synth pulse and soft ticking, 85 bpm feel. "
                "At 9 seconds it switches to bright, bouncy, playful indie-pop with claps, plucky synths and warm bass at 112 bpm, confident and fun. Ends with a clean button at 33 seconds.",
      "music_length_ms": 34000}, "music/bed.mp3")
S = {
  "whoosh": "fast clean whoosh transition, short, modern UI",
  "pop": "single cartoon bubble pop, short, playful UI sound",
  "hit": "short punchy bass hit with a snap, modern motion graphics",
  "cash": "cash register cha-ching, short, clean",
  "error": "short low digital error buzz, negative",
  "tick": "single soft mechanical counter tick, very short",
  "stamp": "rubber stamp slam on paper, short, punchy",
  "swipe": "soft paper swipe slide, short",
}
for k, txt in S.items():
    post("https://api.elevenlabs.io/v1/sound-generation", {"text": txt, "duration_seconds": 0.8 if k not in ("cash","whoosh") else 1.2, "prompt_influence": 0.6}, f"sfx/{k}.mp3")
