"""Hace que la presentadora diga un audio con Wav2Lip (se ejecuta en GitHub Actions).

Pedido reels/labios/<id>.json:
{"base": "reels/presentador/avatar-heygen-base.mp4",  # vídeo de la presentadora (se repite ida y vuelta)
 "audio": "reels/labios/<id>.wav",                     # lo que tiene que decir (mp3 o wav)
 "salida": "reels/presentador/<id>-labios.mp4"}
Escribe reels/labios/<id>.ok con el resultado o el error.
"""
import glob
import json
import os
import subprocess
import time

W2L = "/tmp/Wav2Lip"
MODELO = os.path.expanduser("~/w2l/wav2lip_gan.pth")


def dur(ruta):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                 "default=nw=1:nk=1", ruta], capture_output=True, text=True).stdout)


for pedido in sorted(glob.glob("reels/labios/*.json")):
    marca = pedido[:-5] + ".ok"
    if os.path.exists(marca):
        continue
    p = json.load(open(pedido, encoding="utf-8"))
    t0 = time.time()
    try:
        audio_src = os.path.abspath(p["audio"])
        audio = "/tmp/audio.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", audio_src, "-ac", "1", "-ar", "16000", audio], check=True)
        base = os.path.abspath(p["base"])
        # base ida y vuelta (sin saltos), repetida hasta cubrir el audio, a 25 fps
        ida_vuelta = "/tmp/ida_vuelta.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", base, "-filter_complex",
                        "[0:v]fps=25,split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1[v]",
                        "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", ida_vuelta],
                       check=True)
        veces = int(dur(audio) // dur(ida_vuelta)) + 1
        base_larga = "/tmp/base_larga.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-stream_loop", str(veces - 1), "-i", ida_vuelta,
                        "-t", f"{dur(audio) + 0.5:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                        base_larga], check=True)
        salida = os.path.abspath(p["salida"])
        os.makedirs(os.path.dirname(salida), exist_ok=True)
        os.makedirs(os.path.join(W2L, "temp"), exist_ok=True)
        subprocess.run(["python", "inference.py", "--checkpoint_path", MODELO, "--face", base_larga,
                        "--audio", audio, "--outfile", salida, "--pads", "0", "15", "0", "0",
                        "--face_det_batch_size", "8", "--wav2lip_batch_size", "64"], cwd=W2L, check=True)
        res = {"ok": True, "salida": p["salida"], "segundos": round(time.time() - t0)}
    except Exception as e:
        res = {"ok": False, "error": str(e), "segundos": round(time.time() - t0)}
    json.dump(res, open(marca, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(marca, res)
