#!/usr/bin/env python3
"""Recorta el bloque 1 de la voz de un tema tras la primera pausa larga (algunos modelos TTS añaden audio sobrante)
y recalcula voz-completa.wav y tiempos.json.   Uso: python ajustar_voz.py temas/<tema> [segundos_max_bloque1]"""
import json, sys, wave
from pathlib import Path
import numpy as np
d = Path(sys.argv[1]) / "voz"; tope = float(sys.argv[2]) if len(sys.argv) > 2 else 3.4
def leer(f):
    with wave.open(str(f)) as w: return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2"), w.getframerate()
def guardar(f, x, sr):
    with wave.open(str(f), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(x.astype("<i2").tobytes())
x, sr = leer(d / "bloque_01.wav")
if len(x) / sr > tope:
    guardar(d / "bloque_01.wav", x[: int((tope) * sr)], sr)
tj = json.loads((d / "tiempos.json").read_text(encoding="utf-8")); pausa = tj and 0.18; t = 0.0; piezas = []
for b in tj["bloques"]:
    y, sr = leer(d / b["archivo"]); dur = len(y) / sr
    b.update(inicio=round(t, 3), fin=round(t + dur, 3), duracion=round(dur, 3)); piezas += [y, np.zeros(int(pausa * sr), "<i2")]; t += dur + pausa
tot = np.concatenate(piezas[:-1]); guardar(d / "voz-completa.wav", tot, sr); tj["duracion"] = round(len(tot) / sr, 3)
(d / "tiempos.json").write_text(json.dumps(tj, ensure_ascii=False, indent=1), encoding="utf-8"); print(d, tj["duracion"], "s")
