from ..escenarios.generador import generar_escenario
from ..menu_planificacion import ejecutar_algoritmo_inicial, planificaciones
from ..reglas import MotorReglas
from ..sesion import Sesion


def test_flujo_demostrativo_completo(teclado, sesion_limpia):
    sesion_limpia.cargar_escenario(generar_escenario("mediano", 2026))
    teclado("s")
    ejecutar_algoritmo_inicial()
    original = sesion_limpia.guardar_ejecucion("E001")

    reabierta = Sesion(sesion_limpia.ruta_bd)
    recuperado = reabierta.repositorio.obtener_ejecucion("E001")
    escenario = reabierta.repositorio.obtener_escenario(recuperado.escenario_id)
    assert recuperado == original
    assert escenario.id == "ESC-MED-2026"

    reabierta.cargar_ejecucion_en_sesion(recuperado, escenario)
    informe = MotorReglas().validar(planificaciones["E001"], escenario.recursos,
                                    escenario.actividades)
    assert informe.estado == original.estado == "FACTIBLE"
