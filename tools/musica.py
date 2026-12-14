"""Música de fondo sintetizada desde cero (sin copyright) para los reels de noticias.

Cama electrónica suave en La menor (Am · F · C · G): pad, arpegio, bajo, bombo y
charles. Va por debajo de la voz; la mezcla final la hace video_noticia.py.

musica(segundos, bpm=124, semilla=151) -> np.ndarray float32 (n, 2) a 44.1 kHz
woosh(segundos=0.6) -> np.ndarray float32 (n, 2): barrido de ruido para los cambios de bloque
"""
import numpy as np

SR = 44100
# acordes (notas MIDI) y raíz del bajo
PROGRESION = [([57, 60, 64, 69], 45), ([53, 57, 60, 65], 41), ([48, 52, 55, 60], 36), ([55, 59, 62, 67], 43)]


def _hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def _lp_rapido(x, corte):
    """Paso bajo por FFT para pistas largas."""
    n = len(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    h = 1 / np.sqrt(1 + (f / corte) ** 4)
    return np.fft.irfft(np.fft.rfft(x) * h, n)


def _hp_rapido(x, corte):
    n = len(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    h = 1 / np.sqrt(1 + (corte / np.maximum(f, 1e-3)) ** 4)
    return np.fft.irfft(np.fft.rfft(x) * h, n)


def musica(segundos, bpm=124, semilla=151):
    rng = np.random.default_rng(semilla)
    n = int(segundos * SR)
    beat = 60 / bpm
    compas = beat * 4
    t = np.arange(n) / SR
    L = np.zeros(n, np.float32)
    R = np.zeros(n, np.float32)

    # Pad: sierras desafinadas por acorde, filtradas, con ataque lento
    pad = np.zeros(n)
    padR = np.zeros(n)
    for k in range(int(segundos / compas) + 1):
        acorde, _ = PROGRESION[k % 4]
        a, b = int(k * compas * SR), min(n, int((k + 1) * compas * SR))
        if a >= n:
            break
        tt = np.arange(b - a) / SR
        env = np.minimum(1, tt / 0.35) * np.minimum(1, (compas - tt) / 0.25)
        for m in acorde:
            for det, lado in ((-0.11, 0), (0.11, 1)):
                f = _hz(m + det)
                saw = 2 * ((tt * f + rng.random()) % 1) - 1
                (pad if lado == 0 else padR)[a:b] += saw * env * 0.05
    pad = _lp_rapido(pad, 1400)
    padR = _lp_rapido(padR, 1400)
    L += pad.astype(np.float32)
    R += padR.astype(np.float32)

    # Arpegio: semicorcheas con notas del acorde, triangular con caída exponencial y eco
    arp = np.zeros(n)
    paso = beat / 4
    dur = int(0.22 * SR)
    tt = np.arange(dur) / SR
    patron = [0, 2, 1, 3, 2, 1, 3, 2]
    for i in range(int(segundos / paso)):
        k = int(i * paso / compas)
        acorde, _ = PROGRESION[k % 4]
        m = acorde[patron[i % 8] % len(acorde)] + 12
        a = int(i * paso * SR)
        if a + dur > n:
            break
        f = _hz(m)
        tri = 2 * np.abs(2 * ((tt * f) % 1) - 1) - 1
        vel = 0.9 if i % 4 == 0 else 0.6
        arp[a:a + dur] += tri * np.exp(-tt * 18) * 0.06 * vel
    eco = int(beat * 0.75 * SR)
    arpL = arp.copy()
    arpR = np.zeros(n)
    arpR[eco:] += arp[:-eco] * 0.45
    arpL[2 * eco:] += arp[:-2 * eco] * 0.2
    L += _lp_rapido(arpL, 3500).astype(np.float32)
    R += _lp_rapido(arpR + arp * 0.6, 3500).astype(np.float32)

    # Bajo: corcheas en la raíz, seno con un poco de armónico
    bajo = np.zeros(n)
    dur = int(beat / 2 * SR * 0.9)
    tt = np.arange(dur) / SR
    for i in range(int(segundos / (beat / 2))):
        k = int(i * (beat / 2) / compas)
        _, raiz = PROGRESION[k % 4]
        a = int(i * beat / 2 * SR)
        if a + dur > n:
            break
        f = _hz(raiz)
        env = np.minimum(1, tt / 0.005) * np.exp(-tt * 5)
        bajo[a:a + dur] += (np.sin(2 * np.pi * f * tt) + 0.25 * np.sin(4 * np.pi * f * tt)) * env * 0.16
    L += bajo.astype(np.float32)
    R += bajo.astype(np.float32)

    # Bombo en cada tiempo (entra en el segundo compás) y charles en los contratiempos
    dur = int(0.35 * SR)
    tt = np.arange(dur) / SR
    fase = 2 * np.pi * np.cumsum(45 + 75 * np.exp(-tt * 30)) / SR
    bombo = np.sin(fase) * np.exp(-tt * 9) * 0.30
    ruido = _hp_rapido(rng.standard_normal(int(0.06 * SR)), 7000)
    charles = ruido * np.exp(-np.arange(len(ruido)) / SR * 70) * 0.05
    for i in range(int(segundos / beat)):
        a = int(i * beat * SR)
        if i >= 4 and a + dur <= n:
            L[a:a + dur] += bombo
            R[a:a + dur] += bombo
        b = int((i + 0.5) * beat * SR)
        if b + len(charles) <= n:
            L[b:b + len(charles)] += charles * 0.8
            R[b:b + len(charles)] += charles

    out = np.stack([L, R], 1)
    # entrada y salida suaves
    fi, fo = int(0.25 * SR), int(1.5 * SR)
    out[:fi] *= np.linspace(0, 1, fi)[:, None]
    out[-fo:] *= np.linspace(1, 0, fo)[:, None]
    return out / max(1e-6, np.abs(out).max()) * 0.5


def woosh(segundos=0.6, semilla=7):
    rng = np.random.default_rng(semilla)
    n = int(segundos * SR)
    x = rng.standard_normal(n)
    x = _hp_rapido(_lp_rapido(x, 5000), 600)
    t = np.linspace(0, 1, n)
    env = np.sin(np.pi * t) ** 2
    y = (x * env) / max(1e-6, np.abs(x).max()) * 0.35
    return np.stack([y * (1 - 0.3 * t), y * (0.7 + 0.3 * t)], 1).astype(np.float32)
