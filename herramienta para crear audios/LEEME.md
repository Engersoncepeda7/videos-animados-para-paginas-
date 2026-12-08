# Herramienta de voz

- `quiz_voice_studio_para_proyectos_de_claude.html`: estudio web (Gemini TTS) para usar a mano en el navegador.
- `crear_voz.py`: la misma API por consola; la usa Claude automáticamente a partir de `guion.txt`.
  `python crear_voz.py --guion ../motion-3d/<tema>/guion.txt [--voz Fenrir] [--estilo explicativo]`
  Salida: carpeta `voz/` con `bloque_NN.wav`, `voz-completa.wav` y `tiempos.json`.
- `apy key.txt`: tu clave de Google AI Studio (secreta; solo la lee `crear_voz.py`).
- `prueba-fenrir.wav`: muestra de la voz Fenrir.
