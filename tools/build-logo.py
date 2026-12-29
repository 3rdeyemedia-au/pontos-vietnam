# Cuts the supplied Pontos Vietnam logo into pieces and puts it on the container in the film.
# Run from the project folder:  python tools/build-logo.py <work folder>
# Needs ffmpeg, and ../assets/videos/kaema-truck-film.mp4 (the film with a blank container).
import sys, os, json, subprocess, shutil, glob
import cv2, numpy as np
from PIL import Image
WORK = sys.argv[1]
MASTER, TRACK = "../assets/videos/kaema-truck-film.mp4", "../assets/film/container-side-track.json"
HELD = "t"                                     # the T stays on the cable and rides the container down
IN = {"n": (43, -240), "o2": (45, 240), "o1": (47, -280), "s": (49, 280), "p": (51, -300), "vn": (53, -300), "bar": (55, 300)}   # film: first frame, slide distance

# ---- the supplied logo, cut apart but never redrawn ----
src_logo = np.array(Image.open("tools/logo/pontos-vietnam-white.png").convert("RGBA"))
alpha = src_logo[..., 3]; CH, CW = alpha.shape
BASE = 600                                      # above: PONTOS. below: VIETNAM and the bar
CUTS = {"p": (0, 344), "o1": (344, 680), "n": (680, 981), "t": (981, 1248), "o2": (1248, 1540), "s": (1540, CW), "vn": (0, 645), "bar": (645, CW)}
pieces, mid = {}, {}
for n, (x0, x1) in CUTS.items():
    y0, y1 = (BASE, CH) if n in ("vn", "bar") else (0, BASE)
    a = np.zeros_like(alpha); a[y0:y1, x0:x1] = alpha[y0:y1, x0:x1]; pieces[n] = a
    xs = np.where(a.max(0) > 127)[0]; mid[n] = (xs[0] + xs[-1] + 1) / 2 / CW
assert (sum(a.astype(int) for a in pieces.values()) == alpha).all(), "pieces must add up to the original"
def white(a): return Image.fromarray(np.dstack([np.full_like(a, 255)] * 3 + [a]))
shutil.rmtree("public/img/logo", ignore_errors=True); os.makedirs("public/img/logo")
for n, a in pieces.items(): white(a).save(f"public/img/logo/{n}.png", optimize=True)
shutil.copyfile("tools/logo/pontos-vietnam-white.png", "public/img/logo.png")
icon = Image.new("RGB", (192, 192), "#0b1020"); g = white(pieces["p"]); g = g.crop(g.getchannel("A").getbbox())   # the P of the logo itself
g = g.resize((round(g.width * 132 / g.height), 132), Image.LANCZOS); icon.paste(g, ((192 - g.width) // 2, 30), g); icon.save("public/img/icon.png", optimize=True)
print("logo canvas", CW, CH, "held letter centre %.4f" % mid[HELD])

# ---- lettering, frame by frame ----
q = np.array(json.load(open(TRACK))["quads"], float)
W, H = 4320, 1200; k = H * .74 / CH; ox, oy = (W - CW * k) / 2, (H - CH * k) / 2
def card(f):
    c = np.zeros((H, W), np.float32)
    for n, a in pieces.items():
        t, dx = 1., 0
        if n in IN: st, dx = IN[n]; t = float(np.clip((f - st) / 13, 0, 1))
        if t <= 0: continue
        M = np.float32([[k, 0, ox + 1.5 * dx * (1 - t) ** 3], [0, k, oy]])
        c += cv2.warpAffine(a.astype(np.float32), M, (W, H)) * min(1, t * 1.6)
    return np.clip(c, 0, 255).astype(np.uint8)
over = f"{WORK}/over"; shutil.rmtree(over, ignore_errors=True); os.makedirs(over)
SS, full = 3, card(999)
for i in range(361):
    m = np.zeros((1080, 1920), np.uint8)
    if i < len(q):
        d = q[i]; width = min(d[1, 0] - d[0, 0], d[2, 0] - d[3, 0])
        if width > 14:
            c = full if i > 67 else card(i)
            for _ in range(int(np.clip(np.floor(np.log2(W / (width * SS))), 0, 4))): c = cv2.pyrDown(c)
            h, w = c.shape
            M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), np.float32(d * SS))
            m = cv2.resize(cv2.warpPerspective(c, M, (1920 * SS, 1080 * SS)), (1920, 1080), interpolation=cv2.INTER_AREA)
    cv2.imwrite(f"{over}/{i:03d}.png", np.dstack([np.full_like(m, 255)] * 3 + [m]), [cv2.IMWRITE_PNG_COMPRESSION, 1])
M = cv2.getPerspectiveTransform(np.float32([[0, 0], [W, 0], [W, H], [0, H]]), np.float32(q[0]))
r = cv2.perspectiveTransform(np.float32([[[ox, oy], [ox + CW * k, oy], [ox, oy + CH * k]]]), M)[0]
print(".hang left %.1f top %.1f width %.1f height %.1f" % (*r[0], r[1][0] - r[0][0], r[2][1] - r[0][1]))

# ---- film for desktop, stills for phones, share picture ----
def ff(*a): subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)
src = ["-i", MASTER, "-framerate", "24", "-i", f"{over}/%03d.png"]
lay = "[0:v][1:v]overlay=format=auto:shortest=1"
ff(*src, "-filter_complex", lay + ",format=yuv420p", "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "23.5", "-g", "4", "-keyint_min", "4",
   "-sc_threshold", "0", "-bf", "0", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-movflags", "+faststart", "public/film.mp4")
st = f"{WORK}/stills"; shutil.rmtree(st, ignore_errors=True); os.makedirs(st)
ff(*src, "-filter_complex", lay + ",select='not(mod(n,2))',scale=1280:720:flags=lanczos", "-fps_mode", "passthrough", "-start_number", "0", f"{st}/%03d.png")
for p in sorted(glob.glob(f"{st}/*.png")): Image.open(p).convert("RGB").save(f"public/frames/{os.path.basename(p)[:-4]}.webp", quality=72, method=6)
og = Image.open(f"{st}/050.png").convert("RGB").resize((1200, 675), Image.LANCZOS).crop((0, 25, 1200, 655)); og.save("public/img/og.jpg", quality=86)
print("film", os.path.getsize("public/film.mp4"), "stills", len(os.listdir(st)))
