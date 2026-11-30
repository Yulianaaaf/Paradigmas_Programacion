from datetime import datetime

from ..algoritmo_base import AlgoritmoGreedy
from ..escenarios.generador import generar_escenario
from ..persistencia.ejecuciones import ejecutar_y_registrar
from ..recursos import recursos


def test_siguiente_id_no_repite_los_guardados(sesion_limpia):
    escenario = generar_escenario("pequeno", 2026)
    registro = ejecutar_y_registrar(AlgoritmoGreedy(), escenario, "E007", {}, None,
                                    datetime(2026, 11, 20, 19, 30))
    sesion_limpia.repositorio.guardar_ejecucion(registro, escenario)
    assert sesion_limpia.siguiente_id_ejecucion() == "E008"


def test_datos_editados_se_guardan_como_escenario_nuevo(sesion_limpia):
    sesion_limpia.cargar_escenario(generar_escenario("pequeno", 2026))
    recursos["R001"].activo = False  
    escenario = sesion_limpia.escenario_de_los_datos_actuales()
    assert escenario.id.startswith("ESC-PEQ-2026-MOD-")
    assert generar_escenario("pequeno", 2026).recursos["R001"].activo is True
