"""Reconocimiento de golpes con un modelo entrenado: recto, crochet y uppercut, con la mano adelantada o la atrasada.

Mira ±1/3 s de pose alrededor de cada instante (a 30 por segundo, referida al cuerpo) y dice si ahí hay un golpe y de qué
tipo. Son árboles de decisión guardados en models/golpes.json: aquí solo se leen, con numpy, sin más dependencias.
Si el archivo no está, el análisis sigue con las reglas de punches.py y moves.py (docs/DECISIONES.md, punto 25).

Usa todos los puntos que estima MediaPipe, también los poco visibles: en diagonal, la mano de atrás se tapa a menudo.
"""
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from boxeo.metrics import SIDES

MODELO = Path(__file__).resolve().parent.parent / "models" / "golpes.json"
FPS = 30
PUNTOS = ("nose", "l_shoulder", "r_shoulder", "l_elbow", "r_elbow", "l_wrist", "r_wrist")
VENTANA = np.arange(-10, 11, 2)
CLASES = (None, ("recto", "a"), ("recto", "t"), ("crochet", "a"), ("crochet", "t"), ("uppercut", "a"), ("uppercut", "t"))
UMBRAL, SEPARACION, MISMO_GOLPE, BORDE, SUELTO = 0.5, 5, 8, 6, 90   # probabilidad mínima y fotogramas (a 30 por segundo)


def a_30(df, fps):
    """{punto: (n, 2)} a 30 por segundo, por interpolación. Con las columnas _xr/_yr si están (sin filtrar por visibilidad)."""
    n = int((len(df) - 1) / fps * FPS) + 1
    t = np.arange(n) * fps / FPS
    i = np.minimum(t.astype(int), len(df) - 1)
    j, f = np.minimum(i + 1, len(df) - 1), t - i
    out = {}
    for p in PUNTOS + ("l_hip", "r_hip"):
        ejes = []
        for eje in "xy":
            v = df[f"{p}_{eje}r" if f"{p}_{eje}r" in df else f"{p}_{eje}"].to_numpy(float)
            ejes.append(np.where(f < 1e-6, v[i], v[i] * (1 - f) + v[j] * f))
        out[p] = np.stack(ejes, 1)
    return out


def al_cuerpo(P, zurdo=False):
    """Puntos con origen entre las caderas, en troncos, x hacia donde mira y y hacia arriba. l = mano adelantada."""
    Q = {}
    for k, v in P.items():
        v = pd.DataFrame(v).interpolate(limit=6, limit_area="inside")
        Q[k] = v.rolling(3, center=True, min_periods=1).median().where(v.notna()).to_numpy()
    cadera, hombros = (Q["l_hip"] + Q["r_hip"]) / 2, (Q["l_shoulder"] + Q["r_shoulder"]) / 2
    tronco = pd.Series(np.hypot(*(hombros - cadera).T)).rolling(121, center=True, min_periods=5).quantile(0.8).to_numpy()
    mira = np.sign(pd.Series(Q["nose"][:, 0] - hombros[:, 0]).rolling(121, center=True, min_periods=5).median().to_numpy())
    mira[mira == 0] = 1
    eje = np.stack([mira, -np.ones(len(mira))], 1)

    def de(k):
        return ("r" if k[0] == "l" else "l") + k[1:] if zurdo and k != "nose" else k
    return {k: (Q[de(k)] - cadera) / tronco[:, None] * eje for k in PUNTOS}


def rasgos(Z):
    """(fotogramas, rasgos): trayectorias, brazo estirado, ángulo del codo y velocidad de cada muñeca en la ventana."""
    n = len(Z["nose"])
    idx = np.arange(n)[:, None] + VENTANA
    dentro, idx = (idx >= 0) & (idx < n), np.clip(idx, 0, n - 1)
    cols = []

    def serie(x):
        cols.append(np.where(dentro, x[idx], np.nan))
    for k in PUNTOS:
        serie(Z[k][:, 0])
        serie(Z[k][:, 1])
    for s in "lr":
        hombro, codo, muneca = Z[f"{s}_shoulder"], Z[f"{s}_elbow"], Z[f"{s}_wrist"]
        brazo, a, b = muneca - hombro, hombro - codo, muneca - codo
        serie(np.hypot(*brazo.T))
        cos = (a * b).sum(1) / (np.hypot(*a.T) * np.hypot(*b.T) + 1e-9)
        serie(np.degrees(np.arccos(np.clip(cos, -1, 1))))
        v = np.gradient(brazo, axis=0) * FPS
        serie(v[:, 0])
        serie(v[:, 1])
    return np.concatenate(cols, 1).astype(np.float32)


@lru_cache(maxsize=1)
def cargar(ruta=MODELO):
    if not Path(ruta).exists():
        return None
    m = json.loads(Path(ruta).read_text(encoding="utf-8"))
    return {"base": np.array(m["base"]), "arboles": [
        [{k: np.array(v, float if k in ("umbral", "valor") else int) for k, v in a.items()} for a in ronda]
        for ronda in m["arboles"]]}


def probabilidades(X, modelo):
    """(fotogramas, clases): suma de los árboles de cada clase y softmax. rasgo = -1 es una hoja."""
    total = np.tile(modelo["base"], (len(X), 1))
    filas = np.arange(len(X))
    for ronda in modelo["arboles"]:
        for c, a in enumerate(ronda):
            nodo = np.zeros(len(X), int)
            while True:
                r = a["rasgo"][nodo]
                if (r < 0).all():
                    break
                x = X[filas, np.maximum(r, 0)].astype(float)
                izq = np.where(np.isnan(x), a["falta_izq"][nodo] == 1, x <= a["umbral"][nodo])
                nodo = np.where(r < 0, nodo, np.where(izq, a["izq"][nodo], a["der"][nodo]))
            total[:, c] += a["valor"][nodo]
    e = np.exp(total - total.max(1, keepdims=True))
    return e / e.sum(1, keepdims=True)


def elegir(p):
    """[(fotograma a 30, tipo, mano)]: los instantes más claros, sin repetir el mismo golpe."""
    q = pd.DataFrame(p).rolling(3, center=True, min_periods=1).mean().to_numpy()
    golpe, out = 1 - q[:, 0], []
    for i in np.argsort(-golpe, kind="stable"):
        if golpe[i] < UMBRAL:
            break
        if i < BORDE or i >= len(golpe) - BORDE:
            continue
        k = 1 + int(np.argmax(q[i, 1:]))
        if all(abs(i - j) >= (MISMO_GOLPE if k == c else SEPARACION) for j, c in out):
            out.append((int(i), k))
    out = sorted(out)
    # Un golpe suelto al empezar o al acabar, a más de 3 s de los demás, suele ser colocarse o ir a parar la cámara
    if len(out) > 2 and out[1][0] - out[0][0] > SUELTO:
        out = out[1:]
    if len(out) > 2 and out[-1][0] - out[-2][0] > SUELTO:
        out = out[:-1]
    return [(i, *CLASES[k]) for i, k in out]


def reconocer(df, fps, cfg):
    """(rectos, curvos) con el formato de detect_punches y detect_moves, o None si no hay modelo.
    `df` debe traer las columnas de metrics.add_features."""
    modelo = cargar()
    if modelo is None or len(df) < fps:  # menos de 1 s de vídeo
        return None
    zurdo = cfg["stance"] != "orthodox"
    p = probabilidades(rasgos(al_cuerpo(a_30(df, fps), zurdo)), modelo)
    mano = {"a": "right", "t": "left"} if zurdo else {"a": "left", "t": "right"}
    rectos, curvos = [], []
    for i, tipo, cual in elegir(p):
        c = round(i / FPS * fps)
        hand = mano[cual]
        if tipo == "recto":
            g = _recto(df, fps, cfg, hand, c)
            if g and not any(o["hand"] == hand and o["frame_peak"] == g["frame_peak"] for o in rectos):
                rectos.append({"hand": hand, "type": "jab" if cual == "a" else "directo", **g})
        else:
            a, b = max(0, c - round(0.15 * fps)), min(len(df) - 1, c + round(0.15 * fps))
            curvos.append({"type": tipo, "hand": hand, "frame_start": a, "frame_end": b,
                           "t_start": round(a / fps, 2), "t_end": round(b / fps, 2), "t": round(c / fps, 2)})
    return sorted(rectos, key=lambda g: g["t_peak"]), curvos


def _recto(df, fps, cfg, hand, c):
    """Inicio, pico (brazo más estirado) y medidas de un recto reconocido alrededor del fotograma c."""
    s = SIDES[hand]
    reach, codo, vel = (df[f"{k}_{s}"].to_numpy(float) for k in ("reach", "elbow", "speed"))
    a, b = max(0, c - round(0.15 * fps)), min(len(df), c + round(0.15 * fps) + 1)
    if np.all(np.isnan(reach[a:b])):
        return None
    pico = a + int(np.nanargmax(reach[a:b]))
    j0 = max(0, pico - round(cfg["punches"]["max_rise_seconds"] * fps))
    ini = j0 + int(np.nanargmin(reach[j0:pico + 1]))

    def maximo(x):
        return round(float(np.nanmax(x)), 2) if np.isfinite(x).any() else None
    ang = maximo(codo[ini:pico + 2])
    return {"frame_start": ini, "frame_peak": pico, "t_start": round(ini / fps, 3), "t_peak": round(pico / fps, 3),
            "angle_peak": None if ang is None else round(ang, 1), "peak_speed": maximo(vel[ini:pico + 1]),
            "reach_gain": round(float(reach[pico] - reach[ini]), 2)}
