#!/usr/bin/env python3
"""Crea la voz en off a partir de un guion usando Gemini TTS (la misma API que quiz_voice_studio*.html).

Uso:
  python crear_voz.py --guion ../motion-3d/<tema>/guion.txt
  python crear_voz.py --texto "Hola, esto es una prueba" --salida prueba
  python crear_voz.py --guion guion.txt --voz Fenrir --estilo casual

El guion es un .txt con UNA línea por bloque de voz (las líneas vacías y las que empiezan por # se ignoran).
Salida (carpeta `voz/` junto al guion, o --salida):
  bloque_01.wav, bloque_02.wav ...   un audio por línea
  voz-completa.wav                   todos unidos con una pausa corta
  tiempos.json                       inicio/fin de cada línea en segundos (para sincronizar la animación)

La clave API se lee de la variable GEMINI_API_KEY o del archivo `apy key.txt` de esta carpeta.
Nunca se imprime ni se copia a ningún otro sitio.
"""
import argparse, base64, json, os, re, sys, time, urllib.request, urllib.error, wave
from pathlib import Path
import numpy as np

AQUI = Path(__file__).resolve().parent
MODELO = os.environ.get("GEMINI_TTS_MODELO", "gemini-2.5-flash-preview-tts")  # p. ej. gemini-3.1-flash-tts-preview si se agota la cuota diaria
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODELO}:generateContent"
VOCES = ["Fenrir", "Puck", "Zephyr", "Kore", "Aoede", "Charon"]
ESTILOS = {
    "explicativo": "Habla en español neutro como un divulgador de mecánica: energía media-alta, ritmo ágil, claro y cercano, sin gritar:",
    "gancho": "Habla en español con energía desbordante y curiosidad, ritmo rápido, voz clara que atrapa en el primer segundo:",
    "exalted": "Habla con energía desbordante, ritmo entusiasta, voz muy clara y fluida:",
    "suspenseful": "Habla con suspenso dramático y pronunciación muy fluida:",
    "fast": "Habla de forma rápida, dinámica y moderna:",
    "casual": "Habla con voz natural, fluida y profesional:",
}
SR_SALIDA = 24000


def leer_clave():
    k = os.environ.get("GEMINI_API_KEY", "").strip()
    if not k:
        f = AQUI / "apy key.txt"
        if f.exists():
            txt = f.read_text(encoding="utf-8", errors="ignore").strip()
            k = txt.split(":", 1)[1].strip() if ":" in txt else txt
    if not k:
        sys.exit("No hay clave API: define GEMINI_API_KEY o pon 'apy key.txt' en la carpeta de la herramienta.")
    return k


def sintetizar(texto, voz, estilo, clave, intentos=5):
    cuerpo = {
        "contents": [{"parts": [{"text": f"{ESTILOS.get(estilo, estilo)} {texto}"}]}],
        "generationConfig": {"responseModalities": ["AUDIO"],
                             "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voz}}}},
    }
    datos = json.dumps(cuerpo).encode("utf-8")
    for n in range(intentos):
        req = urllib.request.Request(URL, data=datos, method="POST",
                                     headers={"Content-Type": "application/json", "x-goog-api-key": clave})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                j = json.load(r)
            parte = j["candidates"][0]["content"]["parts"][0]["inlineData"]
            m = re.search(r"rate=(\d+)", parte.get("mimeType", ""))
            return np.frombuffer(base64.b64decode(parte["data"]), dtype="<i2"), int(m.group(1)) if m else 24000
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "ignore")[:300]
            if e.code in (429, 500, 503) and n < intentos - 1:
                espera = 8 * (n + 1)
                print(f"   (HTTP {e.code}, reintento en {espera}s)")
                time.sleep(espera); continue
            sys.exit(f"Error de la API ({e.code}): {re.sub(r'AIza[0-9A-Za-z_-]+|AQ\\.[0-9A-Za-z_-]+', '[clave]', msg)}")
        except (KeyError, IndexError):
            if n < intentos - 1:
                time.sleep(3); continue
            sys.exit("La API respondió sin audio.")
        except Exception as e:
            if n < intentos - 1:
                time.sleep(3); continue
            sys.exit(f"Fallo de red: {type(e).__name__}")


def recortar(x, sr, margen=0.08, umbral=0.012):
    f = x.astype(np.float32) / 32768
    idx = np.where(np.abs(f) > umbral)[0]
    if len(idx) == 0:
        return x
    a, b = max(idx[0] - int(margen * sr), 0), min(idx[-1] + int(margen * sr), len(x))
    return x[a:b]


def guardar_wav(ruta, x, sr):
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(x.astype("<i2").tobytes())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--guion"); ap.add_argument("--texto")
    ap.add_argument("--voz", default="Fenrir", choices=VOCES)
    ap.add_argument("--estilo", default="explicativo")
    ap.add_argument("--salida"); ap.add_argument("--continuar", action="store_true", help="reutiliza los bloque_NN.wav ya creados (si el límite de la API cortó a mitad)"); ap.add_argument("--pausa", type=float, default=0.18, help="segundos entre bloques")
    a = ap.parse_args()
    if bool(a.guion) == bool(a.texto):
        sys.exit("Usa --guion archivo.txt  o  --texto \"...\"")
    if a.guion:
        gp = Path(a.guion).resolve()
        lineas = [l.strip() for l in gp.read_text(encoding="utf-8").splitlines() if l.strip() and not l.strip().startswith("#")]
        out = Path(a.salida).resolve() if a.salida else gp.parent / "voz"
    else:
        lineas = [a.texto.strip()]; out = Path(a.salida or "voz").resolve()
    out.mkdir(parents=True, exist_ok=True)
    clave = leer_clave()
    piezas, tiempos, t = [], [], 0.0
    pausa = np.zeros(int(a.pausa * SR_SALIDA), dtype="<i2")
    for i, txt in enumerate(lineas, 1):
        f = out / f"bloque_{i:02d}.wav"
        if a.continuar and f.exists():
            with wave.open(str(f)) as w: x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
            print(f"[{i}/{len(lineas)}] (ya hecho) {txt[:60]}"); d = len(x) / SR_SALIDA
            tiempos.append({"n": i, "texto": txt, "inicio": round(t, 3), "fin": round(t + d, 3), "duracion": round(d, 3), "archivo": f.name}); piezas += [x, pausa]; t += d + a.pausa
            continue
        print(f"[{i}/{len(lineas)}] {txt[:70]}")
        x, sr = sintetizar(txt.replace('*', ''), a.voz, a.estilo, clave)   # los *asteriscos* (palabra resaltada en el subtítulo) no se leen
        x = recortar(x, sr)
        if sr != SR_SALIDA:
            x = np.interp(np.linspace(0, len(x) - 1, int(len(x) * SR_SALIDA / sr)), np.arange(len(x)), x).astype("<i2")
        f = out / f"bloque_{i:02d}.wav"; guardar_wav(f, x, SR_SALIDA)
        d = len(x) / SR_SALIDA
        tiempos.append({"n": i, "texto": txt, "inicio": round(t, 3), "fin": round(t + d, 3), "duracion": round(d, 3), "archivo": f.name})
        piezas += [x, pausa]; t += d + a.pausa
        if i < len(lineas):
            time.sleep(1.0)
    total = np.concatenate(piezas[:-1]) if len(piezas) > 1 else piezas[0]
    guardar_wav(out / "voz-completa.wav", total, SR_SALIDA)
    (out / "tiempos.json").write_text(json.dumps({"voz": a.voz, "estilo": a.estilo, "duracion": round(len(total) / SR_SALIDA, 3), "bloques": tiempos}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nVOZ: {out / 'voz-completa.wav'}  ({len(total) / SR_SALIDA:.1f} s, {len(lineas)} bloques)\nTIEMPOS: {out / 'tiempos.json'}")


if __name__ == "__main__":
    main()
