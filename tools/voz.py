"""Genera la voz en off de los reels (se ejecuta en GitHub Actions).

Lee cada pedido reels/voz/pedidos/<id>.json que aún no tenga salida y crea
reels/voz/<id>/linea-01.mp3, linea-02.mp3... (una pista por frase) y
reels/voz/<id>/voz.json con la duración de cada pista.

Pedido:
{
  "voz": "es-ES-AlvaroNeural",   # opcional
  "velocidad": "+8%",            # opcional
  "tono": "+0Hz",                # opcional
  "lineas": ["Frase 1.", "Frase 2."]
}
"""
import asyncio
import glob
import json
import os
import subprocess

import edge_tts

VOZ = "es-ES-AlvaroNeural"


def duracion(ruta):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", ruta], capture_output=True, text=True)
    return round(float(out.stdout.strip()), 3)


async def generar(pedido_path):
    pid = os.path.splitext(os.path.basename(pedido_path))[0]
    salida = os.path.join("reels", "voz", pid)
    if os.path.exists(os.path.join(salida, "voz.json")):
        return
    pedido = json.load(open(pedido_path, encoding="utf-8"))
    os.makedirs(salida, exist_ok=True)
    voz = pedido.get("voz", VOZ)
    pistas = []
    for i, texto in enumerate(pedido["lineas"], 1):
        ruta = os.path.join(salida, f"linea-{i:02d}.mp3")
        for intento in range(3):
            try:
                com = edge_tts.Communicate(texto, voz, rate=pedido.get("velocidad", "+8%"),
                                           pitch=pedido.get("tono", "+0Hz"))
                await com.save(ruta)
                break
            except Exception as e:  # reintenta cortes puntuales del servicio
                print(f"Reintento {intento + 1} en la línea {i}: {e}")
                await asyncio.sleep(3)
        else:
            raise SystemExit(f"No se pudo generar la línea {i} de {pid}")
        pistas.append({"archivo": f"linea-{i:02d}.mp3", "texto": texto, "duracion": duracion(ruta)})
    json.dump({"id": pid, "voz": voz, "pistas": pistas,
               "total": round(sum(p["duracion"] for p in pistas), 3)},
              open(os.path.join(salida, "voz.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"{pid}: {len(pistas)} pistas")


async def main():
    for p in sorted(glob.glob("reels/voz/pedidos/*.json")):
        await generar(p)


asyncio.run(main())
