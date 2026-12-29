"""El analisis en Python sigue dando lo guardado en tests/casos (los mismos casos que comprueba la version web)."""
import json
import sys
from pathlib import Path

import pytest

CASOS = Path(__file__).resolve().parent / "casos"
sys.path.insert(0, str(CASOS))

from generar import analizar_csv  # noqa: E402

ESPERADO = json.loads((CASOS / "esperado.json").read_text(encoding="utf-8"))


def test_misma_version_de_puntuacion():
    from boxeo.scoring import SCORING_VERSION

    assert ESPERADO["scoring_version"] == SCORING_VERSION


@pytest.mark.parametrize("nombre", ESPERADO["casos"])
def test_caso(nombre):
    assert analizar_csv(CASOS / f"{nombre}.csv") == ESPERADO["casos"][nombre]
