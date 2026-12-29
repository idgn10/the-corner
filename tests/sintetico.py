"""Boxeador simulado: puntos del cuerpo inventados, con golpes en los instantes que se piden.

Sirve para probar las reglas sabiendo la respuesta correcta, sin videos de nadie. No mide cuanto acierta la app con
personas reales: el movimiento es una version simplificada.
"""
import numpy as np
import pandas as pd

FPS = 60
SIZE = (404, 720)

# Diestro en guardia y en diagonal: hombros a 80 px y tronco de 170 px (pixeles; la y crece hacia abajo)
CUERPO = {
    "nose": (230, 150),
    "l_shoulder": (230, 230), "r_shoulder": (150, 230),
    "l_elbow": (250, 290), "r_elbow": (170, 290),
    "l_wrist": (265, 190), "r_wrist": (215, 195),
    "l_hip": (215, 400), "r_hip": (165, 400),
    "l_knee": (230, 500), "r_knee": (150, 500),
    "l_ankle": (240, 620), "r_ankle": (140, 620),
}


def en_guardia(segundos, fps=FPS):
    """Alguien quieto en guardia. Mismas columnas que boxeo.pose.extract_landmarks."""
    n = round(segundos * fps)
    datos = {"frame": np.arange(n), "t": np.arange(n) / fps}
    for nombre, (x, y) in CUERPO.items():
        datos[f"{nombre}_x"], datos[f"{nombre}_y"] = np.full(n, float(x)), np.full(n, float(y))
        datos[f"{nombre}_v"] = np.ones(n)
    return pd.DataFrame(datos)


def _mover(df, punto, destino, i, u):
    """Lleva `punto` hacia `destino` en el frame i: u = 0 en su sitio, u = 1 en el destino."""
    for eje, origen, fin in zip("xy", CUERPO[punto], destino):
        df.at[i, f"{punto}_{eje}"] = origen + (fin - origen) * u


def recto(df, t, mano="l", fps=FPS, dura=0.36, estirado=1.0, mantiene=0.0):
    """Golpe recto que sale en t y vuelve a la guardia. estirado=1: brazo recto. mantiene: segundos con el brazo fuera."""
    hx, hy = CUERPO[f"{mano}_shoulder"]
    codo = (hx + 70 * estirado, hy - 2 + 40 * (1 - estirado))
    muneca = (hx + 140 * estirado, hy - 5)
    ida = dura / 2
    for j in range(round((dura + mantiene) * fps) + 1):
        i = round(t * fps) + j
        if i >= len(df):
            break
        s = j / fps
        fase = s if s < ida else (ida if s <= ida + mantiene else s - mantiene)
        u = float(np.sin(np.pi * min(fase, dura) / dura))
        _mover(df, f"{mano}_elbow", codo, i, u)
        _mover(df, f"{mano}_wrist", muneca, i, u)


def uno_dos(df, t, separacion, fps=FPS):
    recto(df, t, "l", fps)
    recto(df, t + separacion, "r", fps)


def bajar_mano(df, desde, hasta, mano="r", fps=FPS):
    """Deja la mano caida, a la altura de la cadera, entre dos instantes."""
    x, _ = CUERPO[f"{mano}_shoulder"]
    a, b = round(desde * fps), round(hasta * fps)
    df.loc[a:b, [f"{mano}_elbow_x", f"{mano}_elbow_y"]] = (x + 5, 320)
    df.loc[a:b, [f"{mano}_wrist_x", f"{mano}_wrist_y"]] = (x + 10, 400)


def agacharse(df, t, fps=FPS, dura=0.7, baja=100):
    """Esquiva: la cabeza, los hombros y los brazos bajan y vuelven a subir."""
    for j in range(round(dura * fps) + 1):
        i = round(t * fps) + j
        if i >= len(df):
            break
        for p in ("nose", "l_shoulder", "r_shoulder", "l_elbow", "r_elbow", "l_wrist", "r_wrist"):
            df.at[i, f"{p}_y"] += baja * np.sin(np.pi * j / (dura * fps))


def crochet(df, t, mano="l", fps=FPS, dura=0.3):
    """Codo a la altura del hombro, brazo doblado y puno a la altura de la cabeza."""
    x, y = CUERPO[f"{mano}_shoulder"]
    for j in range(round(dura * fps) + 1):
        i = round(t * fps) + j
        if i >= len(df):
            break
        u = float(np.sin(np.pi * j / (dura * fps)))
        _mover(df, f"{mano}_elbow", (x + 60, y - 5), i, u)
        _mover(df, f"{mano}_wrist", (x + 25, y - 55), i, u)
