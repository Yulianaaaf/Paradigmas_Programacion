import pytest

from ..actividad import actividades
from ..menu_planificacion import planificaciones
from ..recursos import recursos
from ..sesion import sesion


@pytest.fixture
def sesion_limpia(tmp_path):
    respaldo = (dict(recursos), dict(actividades), dict(planificaciones),
                sesion.escenario_actual, dict(sesion.ejecuciones), sesion.ruta_bd)
    recursos.clear()
    actividades.clear()
    planificaciones.clear()
    sesion.escenario_actual = None
    sesion.ejecuciones.clear()
    sesion.usar_base_de_datos(tmp_path / "prueba.db")

    yield sesion

    recursos.clear(); recursos.update(respaldo[0])
    actividades.clear(); actividades.update(respaldo[1])
    planificaciones.clear(); planificaciones.update(respaldo[2])
    sesion.escenario_actual = respaldo[3]
    sesion.ejecuciones.clear(); sesion.ejecuciones.update(respaldo[4])
    sesion.usar_base_de_datos(respaldo[5])


@pytest.fixture
def teclado(monkeypatch):

    def escribir(*respuestas):
        pendientes = iter(respuestas)

        def falso_input(mensaje=""):
            try:
                return next(pendientes)
            except StopIteration:
                raise EOFError
        monkeypatch.setattr("builtins.input", falso_input)

    return escribir
