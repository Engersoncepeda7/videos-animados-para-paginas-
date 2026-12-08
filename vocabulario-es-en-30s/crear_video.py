#!/usr/bin/env python3
"""Video vertical 1080x1920 de 30 s (sin llamada a la acción; termina en la última palabra): 7 palabras (ESPAÑOL principal, inglés secundario).

Requiere antes la voz:  python "../herramienta para crear audios/crear_voz.py" --guion guion.txt --voz Fenrir
Uso:  python crear_video.py   ->  vocabulario-es-en-30s.mp4
Las escenas siguen los tiempos de voz/tiempos.json (una escena por línea del guion).
"""
import json, math, subprocess, sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

AQUI = Path(__file__).resolve().parent
W, H, FPS, TOTAL = 1080, 1920, 30, 30.0
INTER = "/usr/share/fonts/opentype/inter/Inter-Black.otf"
INTER_B = "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf"
EMOJI = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"

# Paleta de fondos (arriba, abajo) que se reparte entre las 7 palabras
PALETA = [((255, 99, 99), (255, 80, 80)), ((255, 190, 80), (255, 165, 50)), ((80, 215, 170), (60, 200, 150)),
          ((255, 215, 70), (255, 200, 50)), ((90, 175, 255), (60, 150, 255)), ((175, 125, 255), (150, 100, 245)),
          ((255, 130, 185), (255, 105, 165))]
DATOS = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else AQUI   # carpeta con tema.json, guion.txt y voz/
TEMA = json.loads((DATOS / "tema.json").read_text(encoding="utf-8"))
# [emoji, ESPAÑOL, ENGLISH, color arriba, color abajo]; "fondo" en tema.json sustituye la paleta (p. ej. colores)
PALABRAS = [(e, es, en, *(PALETA[i] if "fondo" not in TEMA else map(tuple, TEMA["fondo"])))
            for i, (e, es, en) in enumerate(TEMA["palabras"])]
INTRO_BG = ((255, 120, 90), (255, 170, 210))
OUTRO_BG = ((115, 90, 230), (225, 110, 180))


def font(path, size):
    return ImageFont.truetype(path, size)


_cache, _grande = {}, {}
def emoji_img(ch, size):
    """Emoji Noto en vectorial (SVG) -> se rasteriza a 760 px y se reduce: nítido a cualquier tamaño."""
    k = (ch, size)
    if k not in _cache:
        if ch not in _grande:
            import cairosvg, io
            code = "-".join(f"{ord(c):x}" for c in ch if ord(c) != 0xfe0f)
            png = cairosvg.svg2png(url=str(AQUI / "emoji" / f"emoji_u{code}.svg"), output_width=760, output_height=760)
            im = Image.open(io.BytesIO(png)).convert("RGBA")
            _grande[ch] = im.crop(im.getbbox())
        g = _grande[ch]
        s = size / max(g.size)
        _cache[k] = g.resize((max(1, int(g.width * s)), max(1, int(g.height * s))), Image.LANCZOS)
    return _cache[k]


def out_back(t, s=1.9):
    t = min(max(t, 0), 1) - 1
    return t * t * ((s + 1) * t + s) + 1

def out_cubic(t):
    t = min(max(t, 0), 1)
    return 1 - (1 - t) ** 3


def gradiente(c1, c2):
    a = np.linspace(0, 1, H)[:, None, None]
    arr = (np.array(c1)[None, None, :] * (1 - a) + np.array(c2)[None, None, :] * a)
    return np.repeat(arr, W, axis=1).astype(np.uint8)


_bg = {}
def fondo(idx, c1, c2, t):
    """Degradado + burbujas que flotan."""
    if idx not in _bg:
        _bg[idx] = Image.fromarray(gradiente(c1, c2)).convert("RGBA")
    im = _bg[idx].copy()
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    rng = np.random.default_rng(idx * 7 + 3)
    for _ in range(9):
        x, y, r = rng.uniform(0, W), rng.uniform(0, H), rng.uniform(50, 130)
        sp = rng.uniform(25, 60)
        yy = (y - t * sp) % (H + 2 * r) - r
        d.ellipse((x - r, yy - r, x + r, yy + r), fill=(255, 255, 255, 34))
    return Image.alpha_composite(im, ov)


def sombra(base, box, radio, dy=12, alpha=90):
    sh = Image.new("RGBA", base.size, (0, 0, 0, 0))
    x0, y0, x1, y1 = box
    ImageDraw.Draw(sh).rounded_rectangle((x0, y0 + dy, x1, y1 + dy), radio, fill=(0, 0, 0, alpha))
    sh = sh.filter(ImageFilter.GaussianBlur(10))
    return Image.alpha_composite(base, sh)


def texto_centrado(d, cx, cy, txt, f, fill, sombra_px=0):
    if sombra_px:
        d.text((cx, cy + sombra_px), txt, font=f, fill=(0, 0, 0, 70), anchor="mm")
    d.text((cx, cy), txt, font=f, fill=fill, anchor="mm")


def pildora(base, cx, cy, w, h, bg, etiqueta, palabra, f_pal, f_et, c_pal, c_et, escala=1.0, alpha=1.0, dx=0, dy=0):
    """Píldora con etiqueta (ES/EN) a la izquierda y palabra centrada."""
    if alpha <= 0 or escala <= 0:
        return base
    capa = Image.new("RGBA", (w + 80, h + 80), (0, 0, 0, 0))
    cb = Image.new("RGBA", capa.size, (0, 0, 0, 0))
    box = (40, 40, 40 + w, 40 + h)
    cb = sombra(cb, box, h // 2.6, dy=10)
    d = ImageDraw.Draw(cb)
    d.rounded_rectangle(box, h // 2.6, fill=bg)
    d.text((box[0] + 38, 40 + h / 2), etiqueta, font=f_et, fill=c_et, anchor="lm")
    d.text((40 + w / 2 + 28, 40 + h / 2 + 2), palabra, font=f_pal, fill=c_pal, anchor="mm")
    if escala != 1.0:
        cb = cb.resize((int(cb.width * escala), int(cb.height * escala)), Image.LANCZOS)
    if alpha < 1:
        a = cb.getchannel("A").point(lambda v: int(v * alpha))
        cb.putalpha(a)
    base.alpha_composite(cb, (int(cx - cb.width / 2 + dx), int(cy - cb.height / 2 + dy)))
    return base


def puntos(base, activo, total=7):
    d = ImageDraw.Draw(base)
    for i in range(total):
        x = W / 2 + (i - (total - 1) / 2) * 34
        d.ellipse((x - 9, 70 - 9, x + 9, 70 + 9), fill=(255, 255, 255, 255 if i < activo else 110))


def insignia(base, txt, color):
    f = font(INTER_B, 30)
    d = ImageDraw.Draw(base)
    w = d.textlength(txt, font=f) + 70
    box = (W / 2 - w / 2, 120, W / 2 + w / 2, 186)
    d.rounded_rectangle(box, 33, fill=color + (255,))
    d.text((W / 2, 153), txt, font=f, fill=(255, 255, 255, 255), anchor="mm")


def escena_palabra(i, t, td, d_voz):
    """t = segundos desde el inicio de la escena; td = duración de la escena."""
    emo, es, en, c1, c2 = PALABRAS[i]
    im = fondo(i + 1, c1, c2, t + i * 3)
    puntos(im, i + 1)
    oscuro = tuple(int(v * 0.55) for v in c1)
    insignia(im, f"PALABRA {i+1} / 7  ·  WORD {i+1} / 7", oscuro)
    # emoji: entra con rebote y flota
    k = out_back(t / 0.55)
    flot = math.sin(t * 3.2) * 14
    ee = emoji_img(emo, int(560 * max(k, 0.01)))
    im.alpha_composite(ee, (int(W / 2 - ee.width / 2), int(600 - ee.height / 2 + flot)))
    # ESPAÑOL (principal): grande, aparece con la voz
    ts = 0.25
    k = out_back((t - ts) / 0.45)
    f_es = font(INTER, 150 if len(es) <= 5 else 130 if len(es) <= 7 else 112)
    im = pildora(im, W / 2, 1180, 900, 250, (30, 30, 34, 255), "ES", es, f_es, font(INTER_B, 36),
                 (255, 214, 10, 255), (190, 190, 195, 255), escala=max(k, 0.001) if k > 0 else 0,
                 alpha=min(1, (t - ts) / 0.15))
    # INGLÉS (secundario): más pequeño, entra cuando se dice "en inglés"
    te = ts + d_voz * 0.58
    k = out_cubic((t - te) / 0.35)
    im = pildora(im, W / 2, 1480, 700, 170, (255, 255, 255, 255), "EN", en, font(INTER, 92), font(INTER_B, 30),
                 (30, 30, 34, 255), (120, 120, 125, 255), alpha=k, dy=(1 - k) * 60)
    return im


def escena_intro(t, td, d_voz):
    im = fondo(0, *INTRO_BG, t)
    d = ImageDraw.Draw(im)
    if TEMA.get("titulo"):
        insignia(im, TEMA["titulo"], (150, 60, 70)); d = ImageDraw.Draw(im)
    k = out_back(t / 0.6)
    f7 = font(INTER, int(520 * max(k, 0.01)))
    texto_centrado(d, W / 2, 520, "7", f7, (255, 255, 255, 255), 10)
    a = out_cubic((t - 0.35) / 0.4)
    if a > 0:
        l = Image.new("RGBA", (W, H), (0, 0, 0, 0)); dl = ImageDraw.Draw(l)
        texto_centrado(dl, W / 2, 960, "PALABRAS", font(INTER, 150), (255, 255, 255, 255), 6)
        texto_centrado(dl, W / 2, 1105, "EN 30 SEGUNDOS", font(INTER, 82), (255, 244, 220, 255), 5)
        l.putalpha(l.getchannel("A").point(lambda v: int(v * a)))
        im = Image.alpha_composite(im, l); d = ImageDraw.Draw(im)
    b = out_cubic((t - 1.1) / 0.4)
    if b > 0:
        l = Image.new("RGBA", (W, H), (0, 0, 0, 0)); dl = ImageDraw.Draw(l)
        texto_centrado(dl, W / 2, 1260, "7 WORDS IN 30 SECONDS", font(INTER_B, 48), (255, 255, 255, 235))
        l.putalpha(l.getchannel("A").point(lambda v: int(v * b)))
        im = Image.alpha_composite(im, l)
    # emojis que aparecen uno a uno
    for j, (emo, *_r) in enumerate(PALABRAS):
        kk = out_back((t - 1.2 - j * 0.28) / 0.4)
        if kk > 0:
            e = emoji_img(emo, int(110 * kk))
            x = W / 2 + (j - 3) * 140
            im.alpha_composite(e, (int(x - e.width / 2), int(1500 - e.height / 2 - math.sin(t * 4 + j) * 8)))
    return im


def escena_final(t, td, d_voz):
    im = fondo(9, *OUTRO_BG, t)
    d = ImageDraw.Draw(im)
    puntos(im, 7)
    k = out_back(t / 0.55)
    late = 1 + 0.07 * math.sin(t * 6)
    e = emoji_img("❤️", int(520 * max(k, 0.01) * late))
    im.alpha_composite(e, (int(W / 2 - e.width / 2), int(620 - e.height / 2)))
    a = out_cubic((t - 0.3) / 0.4)
    if a > 0:
        l = Image.new("RGBA", (W, H), (0, 0, 0, 0)); dl = ImageDraw.Draw(l)
        texto_centrado(dl, W / 2, 1050, "¡MUY BIEN!", font(INTER, 150), (255, 255, 255, 255), 6)
        texto_centrado(dl, W / 2, 1185, "GREAT JOB!", font(INTER, 70), (255, 232, 190, 255), 4)
        l.putalpha(l.getchannel("A").point(lambda v: int(v * a)))
        im = Image.alpha_composite(im, l)
    b = out_cubic((t - 0.9) / 0.4)
    if b > 0:
        im = pildora(im, W / 2, 1480, 860, 230, (255, 255, 255, 255), "", "", font(INTER, 10), font(INTER, 10),
                     (0, 0, 0, 255), (0, 0, 0, 255), alpha=b, dy=(1 - b) * 50)
        l = Image.new("RGBA", (W, H), (0, 0, 0, 0)); dl = ImageDraw.Draw(l)
        texto_centrado(dl, W / 2, 1450 + (1 - b) * 50, "SIGUE PARA MÁS", font(INTER, 76), (225, 50, 130, 255))
        texto_centrado(dl, W / 2, 1535 + (1 - b) * 50, "FOLLOW FOR MORE", font(INTER_B, 44), (110, 110, 120, 255))
        l.putalpha(l.getchannel("A").point(lambda v: int(v * b)))
        im = Image.alpha_composite(im, l)
    return im


# ---------- línea de tiempo ----------
def plan():
    tj = json.loads((DATOS / "voz" / "tiempos.json").read_text(encoding="utf-8"))
    ds = [b["duracion"] for b in tj["bloques"]]
    assert len(ds) == 8, "el guion debe tener 8 líneas"
    pad = (TOTAL - sum(ds)) / 8
    if pad < 0.35:
        sys.exit(f"La voz dura demasiado ({sum(ds):.1f}s) para {TOTAL}s; acorta el guion.")
    escenas, t = [], 0.0
    for i, d in enumerate(ds):
        dur = d + pad
        escenas.append({"ini": t, "dur": dur, "voz": d, "audio": DATOS / "voz" / tj["bloques"][i]["archivo"]})
        t += dur
    return escenas


ESC = None
def frame(n):
    global ESC
    if ESC is None:
        ESC = plan()
    t = n / FPS
    for i, e in enumerate(ESC):
        if t < e["ini"] + e["dur"] or i == len(ESC) - 1:
            lt = t - e["ini"]
            if i == 0: im = escena_intro(lt, e["dur"], e["voz"])
            else: im = escena_palabra(i - 1, lt, e["dur"], e["voz"])
            return im.convert("RGB").tobytes()


def main():
    esc = plan()
    audio_in, filtros = [], []
    for i, e in enumerate(esc):
        audio_in += ["-i", str(e["audio"])]
        ms = int((e["ini"] + 0.25) * 1000)
        filtros.append(f"[{i+1}:a]aresample=44100,adelay={ms}|{ms}[a{i}]")
    mezcla = ";".join(filtros) + ";" + "".join(f"[a{i}]" for i in range(len(esc))) + \
        f"amix=inputs={len(esc)}:normalize=0,apad=whole_dur={TOTAL},atrim=0:{TOTAL}[a]"
    salida = DATOS / "video.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", *audio_in, "-filter_complex", mezcla, "-map", "0:v", "-map", "[a]",
           "-c:v", "libx264", "-preset", "slow", "-crf", "14", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "1", "-t", str(TOTAL), "-movflags", "+faststart", str(salida)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with Pool() as pool:
        for k, raw in enumerate(pool.imap(frame, range(int(TOTAL * FPS)), chunksize=4)):
            p.stdin.write(raw)
            if k % 150 == 0: print(f"frame {k}/{int(TOTAL*FPS)}", flush=True)
    p.stdin.close(); p.wait()
    print("LISTO:", salida)


if __name__ == "__main__":
    main()
