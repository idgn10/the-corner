"""Casos de comparacion: puntos del cuerpo simulados (CSV) y lo que dice hoy el analisis en Python (esperado.json).

Sirven para que otra version de las reglas (la web en JavaScript) lea los mismos CSV y compruebe que da lo mismo.
Son "lo que sale hoy", con sus fallos conocidos, no "lo correcto".

Uso: python tests/casos/generar.py   (solo si un cambio de reglas esta aprobado: reescribe lo esperado)
"""
import json
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent.parent), str(AQUI.parent)]

import numpy as np  # noqa: E402
from sintetico import (FPS, SIZE, agacharse, bajar_mano, crochet, en_guardia, recto, uno_dos)  # noqa: E402


def _mezcla():
    """Rectos buenos y cortos, crochets, esquivas, una mano que se baja y un rato sin ver un brazo."""
    df = en_guardia(20)
    for t in (1, 2, 3.2, 9, 14):
        recto(df, t, "l")
    for t in (4, 10):
        uno_dos(df, t, 0.4)
    for t in (5.5, 15):
        recto(df, t, "r", estirado=0.75)
    for t in (6.5, 16):
        crochet(df, t, "l")
    for t in (7.5, 12):
        agacharse(df, t)
    bajar_mano(df, 13, 14.8, "r")
    df.loc[17 * FPS:18 * FPS, ["r_elbow_x", "r_elbow_y", "r_elbow_v", "r_wrist_x", "r_wrist_y", "r_wrist_v"]] = np.nan
    return df


def _repetir(golpe, n=8, cada=1.5):
    df = en_guardia(n * cada + 2)
    for k in range(n):
        golpe(df, 1 + k * cada)
    return df


CASOS = {
    "jabs": lambda: _repetir(lambda d, t: recto(d, t, "l")),
    "uno_dos": lambda: _repetir(lambda d, t: uno_dos(d, t, 0.4)),
    "uno_dos_rapido": lambda: _repetir(lambda d, t: uno_dos(d, t, 0.2)),
    "mezcla": _mezcla,
    "sin_nota": lambda: _repetir(lambda d, t: recto(d, t, "l"), n=3, cada=3.5),
}


def resumen(r):
    """Lo que tiene que coincidir entre versiones."""
    return {
        "total": r["total"],
        "fiabilidad": r["quality"]["level"],
        "notas": {k: v["score"] for k, v in r["subscores"].items()},
        "valores": {k: v["value"] for k, v in r["subscores"].items()},
        "golpes": [{k: p[k] for k in ("type", "frame_start", "frame_peak", "other_hand_up", "extended", "recovery_s")}
                   for p in r["punches"]],
        "movimientos": [{k: m[k] for k in ("type", "hand", "frame_start", "frame_end")} for m in r["moves"]],
    }


def analizar_csv(path):
    """Un CSV de casos por el analisis de la app, sin video."""
    import pandas as pd

    import boxeo.pipeline as pl

    df = pd.read_csv(path)
    originales = pl.extract_landmarks, pl.render_video, pl.reconocer
    pl.extract_landmarks = lambda p, cfg, progress=None: (df, {"fps": FPS, "size": SIZE, "n_frames": len(df)})
    pl.render_video = lambda *a, **k: None
    pl.reconocer = lambda *a: None  # las reglas, esté o no el modelo entrenado
    try:
        with tempfile.TemporaryDirectory() as tmp:
            return resumen(pl.analyze("caso.mp4", tmp, pl.load_config()))
    finally:
        pl.extract_landmarks, pl.render_video, pl.reconocer = originales


def main():
    from boxeo.scoring import SCORING_VERSION

    casos = {}
    for nombre, crear in CASOS.items():
        path = AQUI / f"{nombre}.csv"
        crear().round(3).to_csv(path, index=False)
        casos[nombre] = analizar_csv(path)
        print(nombre, "| nota", casos[nombre]["total"], "| rectos", len(casos[nombre]["golpes"]), "| otros",
              len(casos[nombre]["movimientos"]))
    datos = {"scoring_version": SCORING_VERSION, "fps": FPS, "size": SIZE, "stance": "orthodox", "casos": casos}
    (AQUI / "esperado.json").write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
