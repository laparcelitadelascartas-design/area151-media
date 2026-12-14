"""Reel vertical (1080x1920, 30 fps) de noticias y curiosidades TCG con la estética AREA151.

Uso:
    python3 tools/video_noticia.py pedir  reels/specs/<id>.json   # crea el pedido de voz para GitHub Actions
    python3 tools/video_noticia.py render reels/specs/<id>.json   # monta el vídeo cuando la voz ya está
    python3 tools/video_noticia.py fotos  reels/specs/<id>.json   # solo fotogramas de control (sin vídeo)

Cada escena es una frase de la voz en off (escenas[i].voz) y dura lo que dura esa frase.
La voz la genera el flujo .github/workflows/voz-reels.yml en reels/voz/<id>/.

spec:
{
  "id": "2026-12-15-op-eb06-east-blue",
  "etiqueta": "NOTICIA ONE PIECE TCG",        # cabecera dorada fija arriba
  "fuente": "Fuente: Bandai (oficial) · 12 dic. 2026",   # pie fijo, obligatorio
  "voz": {"voz": "es-ES-AlvaroNeural", "velocidad": "+8%"},   # opcional
  "escenas": [
    {"tipo": "presentador", "video": "reels/presentador/<id>.mp4",      # opcional: clip de vidIQ
     "titulo": ["..."], "destacado": ["..."]},                          # rótulo abajo; habla ella (sin "voz")
    {"tipo": "portada", "voz": "...", "titulo": ["..."], "destacado": ["..."],
     "imagen": {"archivo": "reels/imagenes/x.jpg", "recorte": [x0,y0,x1,y1], "alto": 420},
     "credito": "Imagen: Bandai"},
    {"tipo": "imagen", "voz": "...", "imagen": {...}, "credito": "Imagen: ...", "texto": ["...", "..."]},
    {"tipo": "cifra", "voz": "...", "cifra": "4.026.000 $", "contador": true, "texto": ["..."]},
    {"tipo": "lista", "voz": "...", "titulo": "LO QUE TRAE", "items": ["...", ["texto", "detalle"]]},
    {"tipo": "texto", "voz": "...", "titulo": ["..."], "destacado": ["..."], "texto": ["..."]},
    {"tipo": "cierre", "voz": "...", "pregunta": ["¿LO VAS A", "BUSCAR?"], "texto": ["..."]}
  ],
  "salida": "reels/2026-12-15-op-eb06-east-blue.mp4",
  "portada": "reels/2026-12-15-op-eb06-east-blue-portada.jpg"
}

En las escenas "texto" y "cifra" se puede añadir "imagen" pequeña encima (alto 260–340).
"imagen" admite "forma": "circulo" para un detalle ampliado (lupa).
La escena "presentador" usa el audio del propio clip (la presentadora dice la frase) y se recorta
sola al tramo en que habla. Si no hay clip (sin créditos de vidIQ), se quita la escena y la
portada pasa a ser la primera.
Reglas de diseño (del dueño): todo lo importante entre y=320 y y=1400; sin subtítulos
(los pone él en TikTok); cortes limpios dentro de un bloque y transición solo entre
bloques (portada -> cuerpo -> cierre); el título de la portada sale con una transición
trabajada; sin destellos ni zoom en cada corte; sin adornos en las esquinas ni píldoras
doradas macizas; sin emojis.
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
from historia import fondo  # noqa: E402  mismo fondo que las historias
from musica import SR, musica, woosh  # noqa: E402

W, H, FPS = 1080, 1920, 30
F = "/usr/share/fonts/truetype/google-fonts/"
GOLD = (226, 184, 92)
LAV = (196, 170, 255)
WHITE = (245, 242, 255)
SOFT = (215, 205, 240)
GREY = (170, 160, 200)
MAX_W = 930
ZONA = (450, 1250)          # hueco del contenido de cada escena
Y_ETIQUETA, Y_FUENTE, Y_MARCA = 336, 1282, 1330
ENTRADA = 0.42              # segundos que tarda en entrar cada elemento
ESCALON = 0.09              # retraso entre elementos
LEAD, TAIL = 0.10, 0.28     # silencio antes y después de cada frase
TAIL_PORTADA, TAIL_FINAL = 0.60, 1.6
FUNDIDO = 0.35


def font(weight, size):
    return ImageFont.truetype(F + f"Poppins-{weight}.ttf", size)


def fit(text, weight, size, min_size=36, max_w=MAX_W, sp=0):
    d = ImageDraw.Draw(Image.new("L", (1, 1)))
    while size > min_size:
        f = font(weight, size)
        if d.textlength(text, font=f) + sp * max(0, len(text) - 1) <= max_w:
            return f
        size -= 2
    return font(weight, min_size)


def ease(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


# ---------------------------------------------------------------- elementos
class Elemento:
    """Capa RGBA con posición y animación de entrada (aparece y sube) y salida opcional."""

    def __init__(self, rgba, x, y, t_in=0.0, dy=34, t_out=None, out_dy=-60, zoom=None):
        self.rgba = rgba  # np.uint8 (h, w, 4)
        self.x, self.y = x, y
        self.t_in, self.dy = t_in, dy
        self.t_out, self.out_dy = t_out, out_dy
        self.zoom = zoom  # (escala_inicial, escala_final) para imágenes: movimiento lento continuo

    def estado(self, t, dur_escena):
        a = ease((t - self.t_in) / ENTRADA)
        if a <= 0:
            return 0.0, 0, 1.0
        off = (1 - a) * self.dy
        if self.t_out is not None and t > self.t_out:
            b = ease((t - self.t_out) / 0.38)
            a *= 1 - b
            off += b * self.out_dy
        esc = 1.0
        if self.zoom:
            esc = self.zoom[0] + (self.zoom[1] - self.zoom[0]) * min(1, t / max(0.1, dur_escena))
        return a, off, esc


def capa_texto(text, f, color, sp=0, sombra=True):
    d = ImageDraw.Draw(Image.new("L", (1, 1)))
    widths = [d.textlength(c, font=f) for c in text] if sp else None
    tw = (sum(widths) + sp * (len(text) - 1)) if sp else d.textlength(text, font=f)
    asc, desc = f.getmetrics()
    pad = 24
    img = Image.new("RGBA", (int(tw) + pad * 2, asc + desc + pad * 2), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    if sp:
        x = pad
        for c, w in zip(text, widths):
            dr.text((x, pad), c, font=f, fill=color + (255,))
            x += w + sp
    else:
        dr.text((pad, pad), text, font=f, fill=color + (255,))
    if sombra:  # sombra muy suave para separar del fondo
        a = img.split()[3].filter(ImageFilter.GaussianBlur(10)).point(lambda v: int(v * 0.55))
        sh = Image.new("RGBA", img.size, (10, 4, 24, 0))
        sh.putalpha(a)
        sh.alpha_composite(img)
        img = sh
    return np.array(img), pad


def capa_imagen(ruta, alto, recorte=None, forma=None):
    """Imagen real de la noticia con esquinas redondeadas, borde lavanda fino y halo (como en las historias)."""
    S = 2
    im = Image.open(ruta).convert("RGBA")
    if recorte:
        im = im.crop(tuple(recorte))
    h = alto * S
    w = int(h * im.width / im.height)
    if w > 900 * S:  # imágenes apaisadas: limitar el ancho
        w = 900 * S
        h = int(w * im.height / im.width)
    im = im.resize((w, h), Image.LANCZOS)
    mask = Image.new("L", im.size, 0)
    if forma == "circulo":
        ImageDraw.Draw(mask).ellipse([0, 0, w - 1, h - 1], fill=255)
        im.putalpha(mask)
        ImageDraw.Draw(im).ellipse([0, 0, w - 1, h - 1], outline=LAV + (220,), width=3 * S)
    else:
        r = int(min(w, h) * 0.04)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=r, fill=255)
        im.putalpha(mask)
        ImageDraw.Draw(im).rounded_rectangle([0, 0, w - 1, h - 1], radius=r, outline=LAV + (190,), width=2 * S)
    pad = 44 * S
    out = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    glow = Image.new("RGBA", out.size, (0, 0, 0, 0))
    a = im.split()[3].point(lambda v: 115 if v > 0 else 0)
    glow.paste(Image.new("RGBA", im.size, (150, 110, 255, 255)), (pad, pad), a)
    out.alpha_composite(glow.filter(ImageFilter.GaussianBlur(20 * S)))
    out.alpha_composite(im, (pad, pad))
    out = out.resize((out.width // S, out.height // S), Image.LANCZOS)
    return np.array(out), pad // S


def capa_logo(raiz, diam=260):
    """Logo real de AREA151 (reels/marca/logo-area151.png) con halo lavanda."""
    ruta = os.path.join(raiz, "reels", "marca", "logo-area151.png")
    if not os.path.exists(ruta):
        return capa_ovni(diam)
    lg = Image.open(ruta).convert("RGBA")
    lg = lg.crop(lg.getbbox()).resize((diam, diam), Image.LANCZOS)
    pad = 44
    out = Image.new("RGBA", (diam + pad * 2, diam + pad * 2), (0, 0, 0, 0))
    glow = Image.new("RGBA", out.size, (0, 0, 0, 0))
    a = lg.split()[3].point(lambda v: 130 if v > 0 else 0)
    glow.paste(Image.new("RGBA", lg.size, (150, 110, 255, 255)), (pad, pad), a)
    out.alpha_composite(glow.filter(ImageFilter.GaussianBlur(24)))
    out.alpha_composite(lg, (pad, pad))
    return np.array(out), pad


def capa_ovni(diam=230):
    """Insignia circular con el OVNI (solo si falta el logo)."""
    S = 3
    D = diam * S
    img = Image.new("RGBA", (D, D), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([0, 0, D - 1, D - 1], fill=(48, 22, 92, 235), outline=GOLD + (255,), width=5 * S)
    d.ellipse([14 * S, 14 * S, D - 14 * S, D - 14 * S], outline=GOLD + (90,), width=2 * S)
    cx, cy = D / 2, D * 0.54
    d.ellipse([cx - D * 0.17, cy - D * 0.24, cx + D * 0.17, cy + D * 0.04], fill=(205, 190, 255, 255))
    d.ellipse([cx - D * 0.34, cy - D * 0.09, cx + D * 0.34, cy + D * 0.10], fill=(150, 120, 235, 255))
    d.ellipse([cx - D * 0.34, cy - D * 0.09, cx + D * 0.34, cy + D * 0.03], fill=(178, 150, 250, 255))
    for k in range(4):
        lx = cx - D * 0.18 + k * D * 0.12
        d.ellipse([lx - D * 0.025, cy - D * 0.005, lx + D * 0.025, cy + D * 0.045], fill=GOLD + (255,))
    img = img.resize((diam, diam), Image.LANCZOS)
    pad = 40
    out = Image.new("RGBA", (diam + pad * 2, diam + pad * 2), (0, 0, 0, 0))
    glow = Image.new("RGBA", out.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([pad, pad, pad + diam, pad + diam], fill=(150, 110, 255, 110))
    out.alpha_composite(glow.filter(ImageFilter.GaussianBlur(22)))
    out.alpha_composite(img, (pad, pad))
    return np.array(out), pad


# ---------------------------------------------------------------- presentador
class Clip:
    """Clip de vídeo (la presentadora) a pantalla completa, recortado al tramo en que habla."""

    def __init__(self, ruta, inicio=None, fin=None):
        self.ruta = ruta
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                    "default=nw=1:nk=1", ruta], capture_output=True, text=True).stdout)
        audio = leer_audio(ruta)
        a, b = tramo_hablado(audio, dur)
        self.inicio = inicio if inicio is not None else a
        self.fin = fin if fin is not None else b
        self.audio = audio[int(self.inicio * SR):int(self.fin * SR)]
        self.dur = self.fin - self.inicio
        out = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{self.inicio:.3f}", "-i", ruta, "-t", f"{self.dur:.3f}",
                              "-vf", f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        n = len(out) // (W * H * 3)
        self.frames = np.frombuffer(out[:n * W * H * 3], np.uint8).reshape(n, H, W, 3)
        print(f"  presentador: {self.inicio:.2f}–{self.fin:.2f} s del clip ({n} fotogramas)")

    def frame(self, t):
        return self.frames[min(len(self.frames) - 1, max(0, int(t * FPS)))].copy()


def tramo_hablado(audio, dur):
    """Desde justo antes de que empiece a hablar hasta un poco después de terminar."""
    v = int(0.02 * SR)
    n = len(audio) // v
    if n == 0:
        return 0.0, dur
    rms = np.sqrt(np.mean(audio[:n * v].reshape(n, v) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms)
    db[:20] = -120  # los clips de vídeo IA suelen traer un ruido suelto en los primeros 0,4 s
    voz = np.where(db > db.max() - 28)[0]
    if len(voz) == 0:
        return 0.0, dur
    a = max(0.0, voz[0] * 0.02 - 0.15)
    b = min(dur, (voz[-1] + 1) * 0.02 + 0.45)
    return round(a, 3), round(b, 3)


def igualar(x, objetivo_db=-20):
    """Lleva una pista de voz a un nivel parecido al resto (RMS de las partes con voz)."""
    v = np.abs(x)
    m = v > 10 ** (-40 / 20)
    if m.sum() < SR * 0.2:
        return x
    rms = np.sqrt(np.mean(x[m] ** 2))
    return x * (10 ** (objetivo_db / 20) / rms)


def degradado_inferior():
    """Sombra suave en la parte de abajo para que se lea el rótulo sobre el vídeo."""
    h = H - 980
    a = (np.linspace(0, 1, h) ** 1.4 * 215).astype(np.uint8)
    capa = np.zeros((h, W, 4), np.uint8)
    capa[..., 0], capa[..., 1], capa[..., 2] = 12, 6, 26
    capa[..., 3] = a[:, None]
    return capa


# ---------------------------------------------------------------- escenas
def filas_escena(esc):
    """Devuelve [(tipo, datos, alto_de_fila)] con el contenido de la escena, de arriba abajo."""
    filas = []
    tipo = esc.get("tipo", "texto")
    hay_img = bool(esc.get("imagen"))
    k = 0.82 if hay_img and tipo != "imagen" else 1.0

    def titulo(lineas, color, base, lh):
        for t in lineas:
            f = fit(t.upper(), "Bold", int(base * k))
            filas.append(("texto", (t.upper(), f, color, 0), min(int(lh * k), int(f.size * 1.22))))

    def textos(lineas, color=SOFT, base=44):
        if not lineas:
            return
        filas.append(("hueco", None, 26))
        size = min(fit(t, "Regular", base, 32).size for t in lineas)
        for t in lineas:
            filas.append(("texto", (t, font("Regular", size), color, 0), int(size * 1.45)))

    if hay_img:
        im = esc["imagen"]
        alto = im.get("alto", 560 if tipo == "imagen" else (420 if tipo == "portada" else 300))
        filas.append(("imagen", im | {"alto": alto}, None))
        if esc.get("credito"):
            f = fit(esc["credito"], "Regular", 24, 18)
            filas.append(("texto", (esc["credito"], f, (150, 140, 180), 0), 40))
        filas.append(("hueco", None, 18))

    if tipo == "portada":
        titulo(esc.get("titulo", []), WHITE, 124, 140)
        titulo(esc.get("destacado", []), LAV, 108, 128)
        if esc.get("ficha"):
            filas.append(("hueco", None, 12))
            filas.append(("texto", (esc["ficha"], fit(esc["ficha"], "Medium", 40, 28), GOLD, 0), 64))
    elif tipo == "cifra":
        f = fit(esc["cifra"], "Bold", int(170 * k), 70)
        filas.append(("cifra", (esc["cifra"], f, WHITE, esc.get("contador", False)), int(f.size * 1.18)))
        titulo(esc.get("destacado", []), LAV, 84, 104)
        textos(esc.get("texto", []))
    elif tipo == "lista":
        if esc.get("titulo"):
            t = esc["titulo"].upper()
            filas.append(("texto", (t, fit(t, "Medium", 36, 26, sp=8), GOLD, 8), 70))
            filas.append(("hueco", None, 10))
        items = [i if isinstance(i, list) else [i] for i in esc.get("items", [])]
        size = min(fit(i[0], "Bold", 70, 40, max_w=800).size for i in items) if items else 60
        dets = [i[1] for i in items if len(i) > 1]
        dsize = min(fit(d, "Regular", 42, 30, max_w=800).size for d in dets) if dets else 0
        for i in items:
            det = i[1] if len(i) > 1 else None
            alto = int(size * 1.3) + (int(dsize * 1.45) if det else 0) + 34
            filas.append(("item", (i[0], font("Bold", size), WHITE, det, font("Regular", dsize) if det else None), alto))
    elif tipo == "cierre":
        filas.append(("ovni", None, None))
        filas.append(("hueco", None, 34))
        titulo(esc.get("pregunta", []), WHITE, 104, 122)
        titulo(esc.get("destacado", []), LAV, 84, 104)
        textos(esc.get("texto", []), LAV, 46)
    else:  # texto / imagen
        titulo(esc.get("titulo", []), WHITE, 104, 122)
        titulo(esc.get("destacado", []), LAV, 92, 112)
        if esc.get("ficha"):
            filas.append(("hueco", None, 10))
            filas.append(("texto", (esc["ficha"], fit(esc["ficha"], "Medium", 40, 28), GOLD, 0), 64))
        textos(esc.get("texto", []), WHITE if tipo == "imagen" else SOFT, 50 if tipo == "imagen" else 44)
    return filas


def construir_presentador(esc, dur, etiqueta, fuente):
    """Rótulo abajo (etiqueta, titular y fuente) sobre el vídeo, sin tapar la cara."""
    els = [Elemento(degradado_inferior(), 0, 980, 0.0, dy=0, t_out=dur - 0.40, out_dy=0)]
    filas = []
    et = etiqueta.upper()
    filas.append(capa_texto(et, fit(et, "Medium", 32, 24, sp=8), GOLD, sp=8) + (62,))
    for t in esc.get("titulo", []):
        f = fit(t.upper(), "Bold", 104)
        filas.append(capa_texto(t.upper(), f, WHITE) + (int(f.size * 1.18),))
    for t in esc.get("destacado", []):
        f = fit(t.upper(), "Bold", 90)
        filas.append(capa_texto(t.upper(), f, LAV) + (int(f.size * 1.2),))
    if fuente:
        rgba, pad = capa_texto(fuente, fit(fuente, "Regular", 28, 22), GREY)
        filas.append((rgba, pad - 16, 60))  # 16 px de aire sobre la fuente
    y = 1395 - sum(f[2] for f in filas)
    for k, (rgba, pad, alto) in enumerate(filas):
        els.append(Elemento(rgba, (W - rgba.shape[1]) // 2, y - pad, 0.25 + k * ESCALON, dy=30, t_out=dur - 0.40))
        y += alto
    return els, []


def construir(esc, dur, es_portada=False, raiz="."):
    """Crea los elementos de la escena colocados en la zona central."""
    preparados = []
    for tipo, datos, alto in filas_escena(esc):
        if tipo == "imagen":
            rgba, pad = capa_imagen(os.path.join(raiz, datos["archivo"]), datos["alto"], datos.get("recorte"),
                                    datos.get("forma"))
            preparados.append(("imagen", rgba, pad, rgba.shape[0] - 2 * pad))
        elif tipo == "ovni":
            rgba, pad = capa_logo(raiz)
            preparados.append(("ovni", rgba, pad, rgba.shape[0] - 2 * pad))
        elif tipo == "hueco":
            preparados.append(("hueco", None, 0, alto))
        elif tipo == "cifra":
            texto, f, color, contador = datos
            rgba, pad = capa_texto(texto, f, color)
            preparados.append(("cifra", rgba, pad, alto, (texto, f, color, contador)))
        elif tipo == "item":
            texto, f, color, det, fd = datos
            rgba, pad = capa_texto(texto, f, color)
            extra = capa_texto(det, fd, LAV) if det else None
            preparados.append(("item", rgba, pad, alto, extra, int(f.size * 1.3)))
        else:
            texto, f, color, sp = datos
            rgba, pad = capa_texto(texto, f, color, sp)
            preparados.append(("texto", rgba, pad, alto))
    anchos = [max(p[1].shape[1] - 2 * p[2], (p[4][0].shape[1] - 2 * p[4][1]) if p[4] else 0)
              for p in preparados if p[0] == "item"]
    x_lista = (W - (max(anchos) + 34)) // 2 if anchos else (W - 820) // 2
    total = sum(p[3] for p in preparados)
    y = ZONA[0] + max(0, (ZONA[1] - ZONA[0] - total) // 2)
    if total > ZONA[1] - ZONA[0]:
        print(f"  AVISO: la escena '{esc.get('tipo')}' no cabe ({total}px de {ZONA[1] - ZONA[0]})")
    els, dinamicos = [], []
    n = 0
    t_out = dur - 0.40 if es_portada else None  # la salida termina justo en el corte
    for p in preparados:
        kind, rgba, pad, alto = p[:4]
        if kind == "hueco":
            y += alto
            continue
        t_in = 0.05 + n * ESCALON
        n += 1
        if kind in ("imagen", "ovni"):
            x = (W - rgba.shape[1]) // 2
            e = Elemento(rgba, x, y - pad, t_in, dy=40, t_out=t_out,
                         zoom=(1.0, 1.035) if kind == "imagen" else None)
            els.append(e)
            y += alto
        elif kind == "item":
            # línea lavanda a la izquierda + texto alineado a la izquierda
            x = x_lista + 34
            e = Elemento(rgba, x - pad, y - pad, t_in, dy=0, t_out=t_out)
            e.desde_izq = True
            els.append(e)
            extra, lh = p[4], p[5]
            if extra:
                d_rgba, d_pad = extra
                e2 = Elemento(d_rgba, x - d_pad, y + lh - d_pad, t_in + 0.06, dy=0, t_out=t_out)
                e2.desde_izq = True
                els.append(e2)
            barra = np.zeros((alto - 44, 6, 4), np.uint8)
            barra[..., :3] = GOLD
            barra[..., 3] = 235
            els.append(Elemento(barra, x_lista, y + 14, t_in, dy=0, t_out=t_out))
            y += alto
        else:
            x = (W - rgba.shape[1]) // 2
            e = Elemento(rgba, x, y - pad, t_in, dy=34, t_out=t_out)
            if kind == "cifra":
                dinamicos.append((e, p[4], y))
            els.append(e)
            y += alto
    return els, dinamicos


def contar(texto, progreso):
    """Cuenta hacia arriba la parte numérica de la cifra (formato español: 4.026.000 $)."""
    m = re.search(r"\d[\d.]*(,\d+)?", texto)
    if not m:
        return texto
    num = m.group(0)
    entero = int(num.split(",")[0].replace(".", ""))
    v = int(round(entero * ease(progreso)))
    s = f"{v:,}".replace(",", ".")
    if "," in num:
        s += "," + num.split(",")[1] if progreso >= 1 else ",0"
    return texto[:m.start()] + s + texto[m.end():]


def pegar(frame, rgba, x, y, alpha):
    h, w = rgba.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0 or alpha <= 0:
        return
    src = rgba[y0 - y:y1 - y, x0 - x:x1 - x]
    a = src[..., 3:4].astype(np.float32) * (alpha / 65025.0)
    dst = frame[y0:y1, x0:x1].astype(np.float32)
    frame[y0:y1, x0:x1] = (dst + (src[..., :3].astype(np.float32) - dst) * a).astype(np.uint8)


# ---------------------------------------------------------------- fondo
def fondo_fijo(spec):
    img = fondo()
    dr = ImageDraw.Draw(img)
    et = spec["etiqueta"].upper()
    f, sp = fit(et, "Medium", 34, 24, sp=9), 9
    widths = [dr.textlength(c, font=f) for c in et]
    x = (W - (sum(widths) + sp * (len(et) - 1))) / 2
    for c, w in zip(et, widths):
        dr.text((x, Y_ETIQUETA), c, font=f, fill=GOLD)
        x += w + sp
    dr.line([(W / 2 - 60, Y_ETIQUETA + 64), (W / 2 + 60, Y_ETIQUETA + 64)], fill=GOLD, width=3)
    ft = fit(spec["fuente"], "Regular", 30, 22)
    dr.text(((W - dr.textlength(spec["fuente"], font=ft)) / 2, Y_FUENTE), spec["fuente"], font=ft, fill=GREY)
    mark, f, sp = "AREA151", font("Bold", 44), 10
    widths = [dr.textlength(c, font=f) for c in mark]
    x = (W - (sum(widths) + sp * (len(mark) - 1))) / 2
    for c, w in zip(mark, widths):
        dr.text((x, Y_MARCA), c, font=f, fill=WHITE)
        x += w + sp
    return np.array(img)


def capa_estrellas(seed=7):
    """Estrellas sueltas que bajan muy despacio por detrás (sensación de espacio)."""
    rng = np.random.default_rng(seed)
    st = np.zeros((H * 2, W), np.uint8)
    for _ in range(170):
        x, y, r = rng.integers(0, W), rng.integers(0, H * 2), rng.choice([1, 1, 2])
        cv2.circle(st, (int(x), int(y)), int(r), int(rng.integers(70, 170)), -1, cv2.LINE_AA)
    return cv2.GaussianBlur(st, (0, 0), 0.7)


# ---------------------------------------------------------------- audio
def leer_audio(ruta):
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", ruta, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(out, np.float32).copy()


def recortar_silencio(x, umbral_db=-42, margen=0.04):
    env = np.abs(x)
    idx = np.where(env > 10 ** (umbral_db / 20))[0]
    if len(idx) == 0:
        return x
    a = max(0, idx[0] - int(margen * SR))
    b = min(len(x), idx[-1] + int(margen * 2 * SR))
    return x[a:b]


def paso_alto(x, corte=80):
    n = len(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    h = 1 / np.sqrt(1 + (corte / np.maximum(f, 1e-3)) ** 4)
    return np.fft.irfft(np.fft.rfft(x) * h, n).astype(np.float32)


def comprimir(x):
    """Compresión suave y limitador con anticipación SOLO en la voz; la mezcla final solo lleva
    ganancia lineal (el limitador tanh en la mezcla distorsionaba la voz)."""
    from scipy.io import wavfile
    tmp = tempfile.mkdtemp()
    a, b = os.path.join(tmp, "v.wav"), os.path.join(tmp, "vc.wav")
    wavfile.write(a, SR, x.astype(np.float32))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a, "-af",
                    ("acompressor=threshold=-24dB:ratio=3:attack=2:release=120:makeup=2,"
                     "alimiter=limit=0.35:attack=4:release=50:level=disabled"),
                    "-c:a", "pcm_f32le", b], check=True)
    y = wavfile.read(b)[1].astype(np.float32)
    return np.pad(y, (0, max(0, len(x) - len(y))))[:len(x)]


def medir(ruta):
    out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", ruta, "-af", "ebur128=peak=true",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    i = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", out)[-1])
    p = float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", out)[-1])
    return i, p


# ---------------------------------------------------------------- comandos
def cargar(path):
    spec = json.load(open(path, encoding="utf-8"))
    raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(path))))
    return spec, raiz


def pedir(path):
    spec, raiz = cargar(path)
    lineas = [e["voz"] for e in spec["escenas"] if e.get("voz")]
    pedido = {"lineas": lineas} | spec.get("voz", {})
    destino = os.path.join(raiz, "reels", "voz", "pedidos", spec["id"] + ".json")
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    json.dump(pedido, open(destino, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(destino, f"({len(lineas)} frases, {sum(len(x) for x in lineas)} caracteres)")


def plan(spec, raiz, con_voz=True):
    """Duración y comienzo de cada escena según su frase de voz."""
    voces, tiempos = [], []
    carpeta = os.path.join(raiz, "reels", "voz", spec["id"])
    meta = json.load(open(os.path.join(carpeta, "voz.json"), encoding="utf-8")) if con_voz else None
    t = 0.0
    n = len(spec["escenas"])
    k = 0  # pista de voz que toca
    clips = {}
    for i, esc in enumerate(spec["escenas"]):
        if esc.get("tipo") == "presentador":
            clip = Clip(os.path.join(raiz, esc["video"]), esc.get("inicio"), esc.get("fin"))
            clips[i] = clip
            voces.append(igualar(clip.audio))
            tiempos.append((t, clip.dur, 0.0))
            t += clip.dur
            continue
        if con_voz:
            v = igualar(recortar_silencio(leer_audio(os.path.join(carpeta, meta["pistas"][k]["archivo"]))))
        else:
            v = np.zeros(int(len(esc["voz"]) / 15 * SR), np.float32)
        k += 1
        lead = 0.18 if i == 0 else LEAD
        tail = TAIL_PORTADA if esc.get("tipo") == "portada" else (TAIL_FINAL if i == n - 1 else TAIL)
        dur = lead + len(v) / SR + tail
        voces.append(v)
        tiempos.append((t, dur, lead))
        t += dur
    return voces, tiempos, t, clips


def bloque(esc):
    return {"presentador": -1, "portada": 0, "cierre": 2}.get(esc.get("tipo"), 1)


def render(path, solo_fotos=False):
    spec, raiz = cargar(path)
    voces, tiempos, total, clips = plan(spec, raiz, con_voz=not solo_fotos or os.path.exists(
        os.path.join(raiz, "reels", "voz", spec["id"], "voz.json")))
    print(f"{spec['id']}: {len(spec['escenas'])} escenas, {total:.1f} s")

    base = fondo_fijo(spec)
    estrellas = capa_estrellas()
    escenas = []
    for i, esc in enumerate(spec["escenas"]):
        t0, dur, lead = tiempos[i]
        if esc.get("tipo") == "presentador":
            els, din = construir_presentador(esc, dur, spec["etiqueta"], spec["fuente"])
        else:
            els, din = construir(esc, dur, es_portada=esc.get("tipo") == "portada", raiz=raiz)
        fundido = i > 0 and bloque(esc) != bloque(spec["escenas"][i - 1]) and spec["escenas"][i - 1].get("tipo") != "portada"
        escenas.append((t0, dur, els, din, fundido))

    def fotograma(t):
        i = max(k for k, e in enumerate(escenas) if e[0] <= t + 1e-6)
        t0, dur, els, din, fundido = escenas[i]
        tl = t - t0
        if i in clips:
            fr = clips[i].frame(tl)
        else:
            fr = base.copy()
            off = int(t * 9) % H  # estrellas cayendo despacio
            st = estrellas[H - off:2 * H - off]
            fr = cv2.add(fr, cv2.merge([st, st, st]) // 3)
        for e in els:
            a, dy, esc = e.estado(tl, dur)
            if a <= 0:
                continue
            rgba = e.rgba
            x, y = e.x, e.y + int(round(dy))
            for (ed, datos, _) in din:
                if ed is e and datos[3]:
                    txt = contar(datos[0], (tl - e.t_in) / 0.9)
                    rgba, _ = capa_texto(txt, datos[1], datos[2])
                    x = (W - rgba.shape[1]) // 2
            if esc != 1.0:
                h, w = rgba.shape[:2]
                nw, nh = int(w * esc), int(h * esc)
                rgba = cv2.resize(rgba, (nw, nh), interpolation=cv2.INTER_LINEAR)
                x, y = x - (nw - w) // 2, y - (nh - h) // 2
            if getattr(e, "desde_izq", False):
                x = e.x - int((1 - a) * 40)
            pegar(fr, rgba, x, y, a * 255)
        return fr

    # Fotogramas de control
    fotos = os.path.join(tempfile.gettempdir(), "fotos_" + spec["id"])
    os.makedirs(fotos, exist_ok=True)
    for i, (t0, dur, _, _, _) in enumerate(escenas):
        Image.fromarray(fotograma(t0 + min(dur - 0.05, 1.1))).save(os.path.join(fotos, f"escena-{i + 1:02d}.jpg"), quality=88)
    print("fotogramas de control en", fotos)
    if spec.get("portada"):
        t0, dur, _, _, _ = escenas[0]
        Image.fromarray(fotograma(t0 + min(dur - 0.5, 1.3))).save(os.path.join(raiz, spec["portada"]), quality=92)
    if solo_fotos:
        return

    # Audio: voz + música + transiciones
    n = int(total * SR) + SR
    voz = np.zeros(n, np.float32)
    for v, (t0, dur, lead) in zip(voces, tiempos):
        a = int((t0 + lead) * SR)
        voz[a:a + len(v)] += v
    voz = comprimir(paso_alto(voz))
    mus = musica(total + 1, semilla=sum(map(ord, spec["id"])))[:n]
    env = cv2.GaussianBlur(np.abs(voz).reshape(-1, 1), (1, 0), sigmaX=0, sigmaY=SR * 0.08).ravel()
    env = np.clip(env / (env.max() + 1e-6) * 3, 0, 1)
    gan = 0.26 * (1 - 0.55 * env)
    mezcla = mus * gan[:, None] + voz[:, None] * 0.95
    for i in range(1, len(escenas)):
        if escenas[i][4] or spec["escenas"][i - 1].get("tipo") in ("portada", "presentador"):
            w = woosh(0.55)
            a = max(0, int((escenas[i][0] - 0.3) * SR))
            mezcla[a:a + len(w)] += w[:n - a] * 0.5
    mezcla = mezcla[:int(total * SR)]
    tmp = tempfile.mkdtemp()
    wav = os.path.join(tmp, "mezcla.wav")
    from scipy.io import wavfile
    wavfile.write(wav, SR, mezcla.astype(np.float32))
    lufs, pico = medir(wav)
    g = -14 - lufs
    if pico + g > -1.5:  # ganancia lineal sin limitador (evita la distorsión)
        g = -1.5 - pico
    mezcla *= 10 ** (g / 20)
    wavfile.write(wav, SR, mezcla.astype(np.float32))
    print(f"audio: {lufs:.1f} LUFS -> {lufs + g:.1f} LUFS, pico {pico + g:.1f} dBFS")

    # Vídeo
    salida = os.path.join(raiz, spec["salida"])
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", salida]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    nfr = int(total * FPS)
    previo = None
    for k in range(nfr):
        t = k / FPS
        fr = fotograma(t)
        i = max(j for j, e in enumerate(escenas) if e[0] <= t + 1e-6)
        if escenas[i][4] and t - escenas[i][0] < FUNDIDO and previo is not None:
            a = (t - escenas[i][0]) / FUNDIDO
            fr = cv2.addWeighted(previo, 1 - a, fr, a, 0)
        else:
            if i + 1 < len(escenas) and escenas[i + 1][0] - t <= 1.5 / FPS:
                previo = fr
        p.stdin.write(fr.tobytes())
    p.stdin.close()
    p.wait()
    mb = os.path.getsize(salida) / 1e6
    print(f"{salida}: {total:.1f} s, {mb:.1f} MB")
    if mb > 19:
        print("AVISO: pasa de 19 MB; jsDelivr no sirve archivos de más de 20 MB")


if __name__ == "__main__":
    cmd, path = sys.argv[1], sys.argv[2]
    {"pedir": pedir, "render": render, "fotos": lambda p: render(p, solo_fotos=True)}[cmd](path)
