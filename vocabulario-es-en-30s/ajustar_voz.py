#!/usr/bin/env python3
"""Limpia cada bloque (quita la ráfaga de ruido que algunos modelos TTS añaden al final y el chasquido inicial, aplica fundidos)
y recorta el bloque 1 de la voz de un tema tras la primera pausa larga (algunos modelos TTS añaden audio sobrante)
y recalcula voz-completa.wav y tiempos.json.   Uso: python ajustar_voz.py temas/<tema> [segundos_max_bloque1]"""
import json, sys, wave
from pathlib import Path
import numpy as np
d = Path(sys.argv[1]) / "voz"; tope = float(sys.argv[2]) if len(sys.argv) > 2 else 3.4
def leer(f):
    with wave.open(str(f)) as w: return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2"), w.getframerate()
def guardar(f, x, sr):
    with wave.open(str(f), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(x.astype("<i2").tobytes())
def limpiar(x, sr):
    x = x.astype(np.float32)
    # 1) ráfaga final: ruido a plena escala (RMS enorme, con huecos de ceros) tras la voz -> cortar donde empieza.
    #    El habla real queda siempre muy por debajo (RMS < ~9000) y su cola es casi silencio.
    w = int(0.005 * sr); fin = len(x); i = len(x) - w
    while i >= 0:
        seg = x[i:i + w]; rms = float(np.sqrt((seg ** 2).mean()))
        if rms > 1500 or rms == 0: fin = i; i -= w
        else: break
    if fin < len(x) - int(0.02 * sr): x = x[:fin]
    else: fin = len(x)
    x = x[:fin]
    # 2) chasquido inicial: primeros 4 ms a cero si son anormalmente fuertes
    k = int(0.004 * sr)
    if np.abs(x[:k]).max() > 0.25 * 32768: x[:k] = 0
    # 3) fundidos
    fi, fo = int(0.008 * sr), int(0.03 * sr)
    x[:fi] *= np.linspace(0, 1, fi); x[-fo:] *= np.linspace(1, 0, fo)
    return x.astype("<i2")

for f in sorted(d.glob("bloque_0*.wav")):
    y, sr = leer(f); guardar(f, limpiar(y, sr), sr)
x, sr = leer(d / "bloque_01.wav")
if len(x) / sr > tope:
    guardar(d / "bloque_01.wav", x[: int((tope) * sr)], sr)
tj = json.loads((d / "tiempos.json").read_text(encoding="utf-8")); pausa = tj and 0.18; t = 0.0; piezas = []
for b in tj["bloques"]:
    y, sr = leer(d / b["archivo"]); dur = len(y) / sr
    b.update(inicio=round(t, 3), fin=round(t + dur, 3), duracion=round(dur, 3)); piezas += [y, np.zeros(int(pausa * sr), "<i2")]; t += dur + pausa
tot = np.concatenate(piezas[:-1]); guardar(d / "voz-completa.wav", tot, sr); tj["duracion"] = round(len(tot) / sr, 3)
(d / "tiempos.json").write_text(json.dumps(tj, ensure_ascii=False, indent=1), encoding="utf-8"); print(d, tj["duracion"], "s")
