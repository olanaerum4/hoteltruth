import sys, glob, os
from PIL import Image, ImageDraw
fs = sorted(glob.glob("out/preview_*.png"), key=lambda f: float(f.split("_")[1][:-4]))
cols = 6; w, h = 360, 640; rows = (len(fs) + cols - 1) // cols
S = Image.new("RGB", (cols * (w + 8), rows * (h + 40)), "white"); d = ImageDraw.Draw(S)
for i, f in enumerate(fs):
    x, y = (i % cols) * (w + 8), (i // cols) * (h + 40)
    S.paste(Image.open(f).convert("RGB").resize((w, h)), (x, y + 34)); d.text((x + 6, y + 8), f.split("_")[1][:-4] + " s", fill="black")
S.save(sys.argv[1] if len(sys.argv) > 1 else "out/sheet.png")
