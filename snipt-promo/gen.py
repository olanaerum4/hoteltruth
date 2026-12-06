import json, subprocess, sys
voices={"jessica":"cgSgspJ2msm6clMCkdW9","liam":"TX3LPaxmHKxFdv7VOQHJ","laura":"FGY2WhTYpPnrIDTdsKH5"}
lines=["Your two-hour recording...","...has a few great minutes in it. Snipt finds them.","Three to five clips, cropped to vertical, with captions that follow every word.","Transcribed. Edited by AI. Cut and ready to post.","Starts on the hook. Ends on a full thought.","Snipt. Long video in. Clips out."]
for name,vid in voices.items():
    for i,l in enumerate(lines):
        body=json.dumps({"text":l,"model_id":"eleven_multilingual_v2","previous_text":" ".join(lines[:i]) or None,"next_text":" ".join(lines[i+1:]) or None,"voice_settings":{"stability":0.4,"similarity_boost":0.8,"style":0.35,"use_speaker_boost":True}})
        out=f"vo/{name}_{i}.mp3"
        r=subprocess.run(["curl","-sS","-X","POST",f"https://api.elevenlabs.io/v1/text-to-speech/{vid}?output_format=mp3_44100_128","-H","xi-api-key: dummy","-H","Content-Type: application/json","-d",body,"-o",out,"-w","%{http_code}"],capture_output=True,text=True)
        d=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",out],capture_output=True,text=True).stdout.strip()
        print(name,i,r.stdout,d,flush=True)
