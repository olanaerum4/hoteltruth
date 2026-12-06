import json,subprocess
T=json.load(open("timing.json"))
names={"v1":"snipt-watch-it-work","v2":"snipt-before-after","v3":"snipt-edit-by-deleting-words"}
for k,name in names.items():
    lines=T[k]["lines"]; total=T[k]["total"]
    ins=["-framerate","30","-i",f"f{k[1]}/%04d.jpg","-i",f"music_{k}.mp3"]; f=[]; labs=[]
    for i,l in enumerate(lines):
        ins+=["-i",f"vo/{k}_{i}.wav"]; ms=int(l["start"]*1000)
        f.append(f"[{i+2}:a]adelay={ms}|{ms},apad[v{i}]"); labs.append(f"[v{i}]")
    f.append("".join(labs)+f"amix=inputs={len(lines)}:normalize=0:duration=longest,atrim=0:{total},volume=1.5,asplit=2[vo][sc]")
    f.append("[1:a]apad,atrim=0:%s,volume=0.7[m];[m][sc]sidechaincompress=threshold=0.03:ratio=6:attack=15:release=300[md]"%total)
    f.append(f"[md][vo]amix=inputs=2:normalize=0:duration=first,afade=t=out:st={total-1.0}:d=1,alimiter=limit=0.95[a]")
    out=f"/home/user/hoteltruth/klipp/promo/{name}.mp4"
    subprocess.run(["ffmpeg","-loglevel","error","-y",*ins,"-filter_complex",";".join(f),"-map","0:v","-map","[a]","-c:v","libx264","-preset","slow","-crf","18","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-t",str(total),"-movflags","+faststart",out],check=True)
    print(out, subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",out],capture_output=True,text=True).stdout.strip())
