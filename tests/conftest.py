"""Lo comun de las pruebas: pasar puntos del cuerpo por el analisis de verdad, sin video."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

import sintetico  # noqa: E402


@pytest.fixture
def analizar(monkeypatch, tmp_path):
    """boxeo.pipeline.analyze (el de la app) con la pose que se le da y sin generar el video de salida."""
    import boxeo.pipeline as pl

    def _analizar(df, fps=sintetico.FPS, stance=None, size=sintetico.SIZE):
        info = {"fps": fps, "size": size, "n_frames": len(df), "max_frames": len(df)}
        monkeypatch.setattr(pl, "extract_landmarks", lambda path, cfg, progress=None: (df.copy(), dict(info)))
        monkeypatch.setattr(pl, "render_video", lambda *a, **k: None)
        # Las reglas, también donde está models/golpes.json: el boxeador simulado no se mueve como una persona
        monkeypatch.setattr(pl, "reconocer", lambda *a: None)
        return pl.analyze("simulado.mp4", tmp_path, pl.load_config(stance=stance))

    return _analizar
