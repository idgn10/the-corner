"""Las reglas con golpes simulados: aqui se sabe la respuesta correcta.

Uso: python -m pytest tests
"""
import numpy as np
import pytest

from boxeo.scoring import linear
from sintetico import agacharse, bajar_mano, crochet, en_guardia, recto, uno_dos


def golpes(r):
    return r["metrics"]["n_left"], r["metrics"]["n_right"]


def nota(r, metrica):
    return r["subscores"][metrica]["score"]


def sesion(golpe, n=10, cada=2.0, fps=60):
    """n repeticiones de `golpe(df, t)`, una cada `cada` segundos."""
    df = en_guardia(n * cada + 2, fps)
    for k in range(n):
        golpe(df, 1 + k * cada)
    return df


# ---------- Contar golpes ----------

def test_cuenta_jabs_y_directos(analizar):
    assert golpes(analizar(sesion(lambda d, t: recto(d, t, "l")))) == (10, 0)
    assert golpes(analizar(sesion(lambda d, t: recto(d, t, "r")))) == (0, 10)


def test_quieto_en_guardia_no_son_golpes_ni_hay_nota(analizar):
    r = analizar(en_guardia(12))
    assert golpes(r) == (0, 0)
    assert r["total"] is None


def test_zurdo_cambia_jab_por_directo(analizar):
    df = sesion(lambda d, t: recto(d, t, "l"))
    assert {p["type"] for p in analizar(df)["punches"]} == {"jab"}
    assert {p["type"] for p in analizar(df, stance="southpaw")["punches"]} == {"directo"}


@pytest.mark.parametrize("fps", [30, 60, 120])
def test_mismo_conteo_a_distintos_fps(analizar, fps):
    df = sesion(lambda d, t: recto(d, t, "l", fps), fps=fps)
    assert golpes(analizar(df, fps=fps)) == (10, 0)


def test_curvos_y_esquivas_no_cuentan_como_rectos(analizar):
    r = analizar(sesion(lambda d, t: crochet(d, t)))
    assert golpes(r) == (0, 0)
    assert r["metrics"]["moves_beta"]["crochet"] == 10

    df = sesion(lambda d, t: recto(d, t), cada=3)
    for k in range(9):
        agacharse(df, 2.2 + 3 * k)
    r = analizar(df)
    assert golpes(r) == (10, 0)
    assert r["metrics"]["moves_beta"]["esquiva"] == 9


# ---------- La tecnica peor baja la nota que toca ----------

def test_brazo_corto_baja_la_extension(analizar):
    bien = analizar(sesion(lambda d, t: recto(d, t)))
    corto = analizar(sesion(lambda d, t: recto(d, t, estirado=0.7)))
    assert golpes(corto) == golpes(bien) == (10, 0)  # un golpe corto sigue siendo un golpe
    assert nota(bien, "extension") == 100
    assert nota(corto, "extension") == 0


def test_bajar_la_otra_mano_baja_mano_contraria_y_guardia(analizar):
    df = sesion(lambda d, t: recto(d, t, "l"))
    bajar_mano(df, 4, 16)
    bien, mal = analizar(sesion(lambda d, t: recto(d, t, "l"))), analizar(df)
    assert golpes(mal) == golpes(bien)
    for m in ("other_hand", "guard"):
        assert nota(bien, m) == 100
        assert nota(mal, m) < 50
    assert mal["total"] < bien["total"]


# ---------- Mejor sin nota que una nota falsa ----------

def test_con_menos_de_5_rectos_no_hay_nota(analizar):
    assert analizar(sesion(lambda d, t: recto(d, t), n=4, cada=3))["total"] is None
    assert analizar(sesion(lambda d, t: recto(d, t), n=5, cada=3))["total"] is not None


def test_si_no_se_ven_los_brazos_no_hay_nota(analizar):
    df = sesion(lambda d, t: recto(d, t))
    df.loc[df["frame"] % 60 < 40, [f"{s}_{p}_{c}" for s in "lr" for p in ("elbow", "wrist") for c in "xyv"]] = np.nan
    r = analizar(df)
    assert r["quality"]["level"] == "baja"
    assert r["total"] is None


@pytest.mark.parametrize("frames", [1, 2, 600])
def test_sin_nadie_en_la_imagen_no_falla(analizar, frames):
    df = en_guardia(10).iloc[:frames].copy()
    df[[c for c in df if c.endswith(("_x", "_y", "_v"))]] = np.nan
    r = analizar(df)
    assert golpes(r) == (0, 0)
    assert r["total"] is None


def test_escala_de_las_notas():
    assert [linear(v, 40, 90) for v in (0, 40, 65, 90, 100)] == [0, 0, 50, 100, 100]
    assert [linear(v, 0.8, 0.4) for v in (1.5, 0.6, 0.1)] == [0, 50, 100]  # menos es mejor
    assert linear(None, 40, 90) is None


# ---------- Fallos conocidos, sin arreglar todavia ----------
# Con strict=True, el dia que se arregle la regla la prueba avisa: entonces se quita la marca.
# Arreglarlos mueve notas: antes, tabla de antes y despues y decision de Ignacio (CLAUDE.md).

@pytest.mark.xfail(strict=True, reason="un 1-2 rapido y limpio puntua como mala tecnica")
def test_un_1_2_rapido_puntua_como_uno_lento(analizar):
    lento, rapido = (analizar(sesion(lambda d, t: uno_dos(d, t, s))) for s in (0.4, 0.2))
    assert golpes(lento) == golpes(rapido) == (10, 10)
    assert abs(lento["total"] - rapido["total"]) <= 5


@pytest.mark.xfail(strict=True, reason="un golpe con el brazo fuera unos 0,35 s cuenta dos veces")
def test_un_golpe_mantenido_cuenta_una_vez(analizar):
    assert golpes(analizar(sesion(lambda d, t: recto(d, t, mantiene=0.35)))) == (10, 0)
