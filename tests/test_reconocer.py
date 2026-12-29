"""El lector del modelo de golpes (boxeo/reconocer.py), con un modelo de juguete. No mide cuánto acierta el de verdad."""
import json

import numpy as np

import boxeo.reconocer as rc
from boxeo.metrics import add_features
from boxeo.pipeline import load_config
from sintetico import en_guardia, recto

ESTIRADO_L = 14 * len(rc.VENTANA) + len(rc.VENTANA) // 2   # brazo adelantado estirado, en el instante central
HOJA = {"rasgo": [-1], "umbral": [0], "falta_izq": [0], "izq": [0], "der": [0], "valor": [0.0]}


def modelo_de_juguete(ruta):
    """Dice "recto de la mano adelantada" cuando ese brazo pasa de 0,6 troncos; si no se ve, nada."""
    arbol = {"rasgo": [ESTIRADO_L, -1, -1], "umbral": [0.6, 0, 0], "falta_izq": [1, 0, 0], "izq": [1, 0, 0],
             "der": [2, 0, 0], "valor": [0.0, -9.0, 9.0]}
    ruta.write_text(json.dumps({"base": [5.0] + [0.0] * 6, "arboles": [[HOJA, arbol] + [HOJA] * 5]}))


def analizar(df, monkeypatch, ruta, stance="orthodox"):
    monkeypatch.setattr(rc, "cargar", lambda carga=rc.cargar.__wrapped__: carga(ruta))
    cfg = load_config(stance=stance)
    return rc.reconocer(add_features(df, 60, cfg), 60, cfg)


def test_sin_modelo_siguen_las_reglas(monkeypatch, tmp_path):
    assert analizar(en_guardia(5), monkeypatch, tmp_path / "no_existe.json") is None


def test_reconoce_cada_golpe_una_vez_y_encuentra_el_pico(monkeypatch, tmp_path):
    modelo_de_juguete(tmp_path / "m.json")
    df = en_guardia(8)
    for t in (2, 4, 6):
        recto(df, t, "l")
    rectos, curvos = analizar(df, monkeypatch, tmp_path / "m.json")
    assert [g["type"] for g in rectos] == ["jab"] * 3 and curvos == []
    assert np.allclose([g["t_peak"] for g in rectos], [2.18, 4.18, 6.18], atol=0.05)


def test_el_zurdo_cambia_de_mano(monkeypatch, tmp_path):
    modelo_de_juguete(tmp_path / "m.json")
    df = en_guardia(5)
    recto(df, 2, "r")
    rectos, _ = analizar(df, monkeypatch, tmp_path / "m.json", "southpaw")
    assert [(g["type"], g["hand"]) for g in rectos] == [("jab", "right")]


def test_un_brazo_tapado_no_se_inventa(monkeypatch, tmp_path):
    modelo_de_juguete(tmp_path / "m.json")
    df = en_guardia(5)
    recto(df, 2, "l")
    df[["l_wrist_x", "l_wrist_y", "l_elbow_x", "l_elbow_y"]] = np.nan
    assert analizar(df, monkeypatch, tmp_path / "m.json") == ([], [])
