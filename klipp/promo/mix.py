import subprocess
starts=[0.3,3.3,7.6,13.7,18.9,22.3]; ends=[3.2,7.25,13.2,18.6,21.9,25.9]
for name in ["jessica","liam","laura"]:
    ins=["-i","snipt-promo-16x9.mp4","-i","music.mp3"]; f=[]; labs=[]
    for i,(s,e) in enumerate(zip(starts,ends)):
        p=f"vo/{name}_{i}.mp3"; ins+=["-i",p]
        d=float(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p],capture_output=True,text=True).stdout)
        tempo=max(1.0,d/(e-s)); 
        f.append(f"[{i+2}:a]atempo={tempo:.3f},adelay={int(s*1000)}|{int(s*1000)},apad[v{i}]"); labs.append(f"[v{i}]")
        if tempo>1: print(name,i,"tempo",round(tempo,3))
    f.append("".join(labs)+f"amix=inputs=6:normalize=0:duration=longest,atrim=0:26,volume=1.6,asplit=2[vo][sc]")
    f.append("[1:a]volume=0.7[m];[m][sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=400[md]")
    f.append("[md][vo]amix=inputs=2:normalize=0:duration=first,afade=t=out:st=25:d=1,alimiter=limit=0.95[a]")
    subprocess.run(["ffmpeg","-loglevel","error","-y",*ins,"-filter_complex",";".join(f),"-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-b:a","192k","-t","26","-movflags","+faststart",f"/home/user/hoteltruth/klipp/promo/voice-sample-{name}.mp4"],check=True)
    print("done",name)
