"""Baja al repo los archivos pedidos por el agente de vídeos (se ejecuta en GitHub Actions).

Pedido reels/descargas/<id>.json:
{"archivos": [{"url": "https://...", "destino": "reels/presentador/2026-12-15-tema.mp4"}]}
Escribe reels/descargas/<id>.ok con el tamaño de cada archivo (o el error).
"""
import glob
import json
import os
import urllib.request

for pedido in sorted(glob.glob("reels/descargas/*.json")):
    marca = pedido[:-5] + ".ok"
    if os.path.exists(marca):
        continue
    resultado = []
    for a in json.load(open(pedido, encoding="utf-8"))["archivos"]:
        destino = os.path.normpath(a["destino"])
        if not destino.startswith("reels" + os.sep) or ".." in destino:
            resultado.append({"destino": a["destino"], "error": "destino fuera de reels/"})
            continue
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        try:
            req = urllib.request.Request(a["url"], headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=120) as r, open(destino, "wb") as f:
                f.write(r.read())
            resultado.append({"destino": destino, "bytes": os.path.getsize(destino)})
        except Exception as e:  # se apunta el error y el agente decide
            resultado.append({"destino": destino, "error": str(e)})
    json.dump(resultado, open(marca, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(marca, resultado)
