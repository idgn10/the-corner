"""La app arranca y el ejemplo carga sin errores (Streamlit AppTest: ejecuta app.py sin navegador)."""
import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
APP = str(ROOT / "app.py")
DEMO = json.loads((ROOT / "demo" / "metrics.json").read_text(encoding="utf-8"))
TIMEOUT = 120  # la primera ejecucion importa MediaPipe y OpenCV


def _html(at):
    """Todo el HTML de la pagina (la app pinta casi todo con st.html)."""
    return "\n".join(e.proto.body for e in at.get("html"))


def _sin_errores(at):
    assert not at.exception, f"la app da un error: {at.exception[0].message}"
    assert not at.error, f"la app muestra un error: {at.error[0].value}"


def _ficha_del_ejemplo(at):
    assert f'class="tc-total">{DEMO["total"]}<' in _html(at), f"la ficha no muestra la nota ({DEMO['total']})"
    assert at.get("video"), "falta el vídeo del ejemplo"


def test_arranca_y_abre_el_ejemplo_con_el_boton():
    at = AppTest.from_file(APP, default_timeout=TIMEOUT).run()
    _sin_errores(at)
    next(b for b in at.button if b.label == "Ver un ejemplo").click().run()
    _sin_errores(at)
    _ficha_del_ejemplo(at)


def test_ejemplo_por_enlace():
    """El enlace ?demo=1 abre directamente el ejemplo."""
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    at.query_params["demo"] = "1"
    at.run()
    _sin_errores(at)
    _ficha_del_ejemplo(at)
