import json,subprocess
S=json.load(open("scripts.json")); VID="FGY2WhTYpPnrIDTdsKH5"; T={}
def dur(p): return float(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p],capture_output=True,text=True).stdout)
for k,lines in S.items():
    t=0.35; out=[]
    for i,l in enumerate(lines):
        raw=f"vo/{k}_{i}.mp3"; w=f"vo/{k}_{i}.wav"
        body=json.dumps({"text":l,"model_id":"eleven_multilingual_v2","previous_text":" ".join(lines[:i]) or None,"next_text":" ".join(lines[i+1:]) or None,
          "voice_settings":{"stability":0.4,"similarity_boost":0.8,"style":0.4,"use_speaker_boost":True,"speed":1.12}})
        subprocess.run(["curl","-sS","-X","POST",f"https://api.elevenlabs.io/v1/text-to-speech/{VID}?output_format=mp3_44100_128","-H","xi-api-key: dummy","-H","Content-Type: application/json","-d",body,"-o",raw],check=True)
        # trim silence at both ends
        subprocess.run(["ffmpeg","-loglevel","error","-y","-i",raw,"-af","silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,apad=pad_dur=0.04","-ar","44100","-ac","2",w],check=True)
        d=dur(w); out.append({"start":round(t,3),"dur":round(d,3),"text":l}); t+=d+0.18
    T[k]={"lines":out,"total":round(t+1.4,2)}
    print(k,[ (o["start"],o["dur"]) for o in out],"total",T[k]["total"],flush=True)
json.dump(T,open("timing.json","w"),indent=1)
