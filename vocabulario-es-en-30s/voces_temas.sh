#!/bin/bash
# Genera la voz de los 4 temas, uno tras otro (evita el límite por minuto)
cd "$(dirname "$0")/temas"
export GEMINI_TTS_MODELO="${GEMINI_TTS_MODELO:-gemini-3.1-flash-tts-preview}"
for k in ${TEMAS:-frutas animales colores comida}; do
  (cd $k && python3 "../../../herramienta para crear audios/crear_voz.py" --guion guion.txt --voz Fenrir --estilo "${ESTILO:-explicativo}" --continuar > voz.log 2>&1; echo "$k: $?" >> ../resultado.log)
done
