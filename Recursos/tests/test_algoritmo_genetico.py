import random
from datetime import datetime, timedelta

import pytest

from ..algoritmo_base import ordenar
from ..algoritmo_genetico import AlgoritmoGenetico, _evaluar_cromosoma
from ..escenarios.generador import generar_escenario
from ..menu_genetico import menu_algoritmo_genetico
from ..menu_planificacion import planificaciones
from ..modelos import Actividad, Recurso
from ..paralelismo.comparador_paralelo import obtener_maximo_procesos
from ..persistencia.ejecuciones import ejecutar_de_nuevo, ejecutar_y_registrar
from ..reglas import MotorReglas
from ..sesion import sesion


def _caso_minimo():
    inicio = datetime(2026, 10, 20, 8)
    recurso = Recurso("R001", "Recurso", "humano", ["electricidad"], 1, 1000,
                      inicio, inicio + timedelta(hours=8))
    actividad = Actividad("A001", "Actividad", 2, "media", inicio,
                          inicio + timedelta(hours=4), ["electricidad"], 1, [])
    return {"R001": recurso}, {"A001": actividad}


def test_genetico_es_reproducible_y_no_pierde_la_base():
    escenario = generar_escenario("pequeno", 2026)
    parametros = dict(poblacion=6, generaciones=5, semilla=2026)
    primero = AlgoritmoGenetico(**parametros)
    segundo = AlgoritmoGenetico(**parametros)
    plan_a = primero.planificar(escenario.recursos, escenario.actividades, "P001")
    plan_b = segundo.planificar(escenario.recursos, escenario.actividades, "P001")
    orden, _ = ordenar([a for a in escenario.actividades.values()
                        if a.estado == "pendiente"])
    aptitud_greedy, _ = _evaluar_cromosoma(
        tuple(a.id for a in orden), escenario.recursos, escenario.actividades)

    assert plan_a == plan_b
    assert plan_a.algoritmo == AlgoritmoGenetico.nombre
    assert MotorReglas().validar(
        plan_a, escenario.recursos, escenario.actividades).factible
    assert primero.aptitud == segundo.aptitud
    assert primero.aptitud <= aptitud_greedy
    assert primero.generaciones_ejecutadas == len(primero.historial_aptitud)


@pytest.mark.parametrize("parametros", [
    {"poblacion": 1},
    {"generaciones": 0},
    {"prob_cruce": 1.1},
    {"prob_mutacion": -0.1},
    {"elitismo": 30},
    {"tamano_torneo": 0},
    {"paciencia": -1},
    {"procesos": 0},
])
def test_rechaza_parametros_invalidos(parametros):
    with pytest.raises(ValueError):
        AlgoritmoGenetico(**parametros)


def test_exige_recursos_activos_y_actividades_pendientes():
    recursos, actividades = _caso_minimo()
    with pytest.raises(ValueError, match="recursos activos"):
        AlgoritmoGenetico(poblacion=2).planificar(
            {"R001": Recurso(**{**recursos["R001"].__dict__, "activo": False})},
            actividades)
    with pytest.raises(ValueError, match="recursos activos"):
        AlgoritmoGenetico(poblacion=2).planificar(recursos, {})


def test_operadores_conservan_permutaciones():
    padre_a = ("A", "B", "C", "D", "E")
    padre_b = ("E", "D", "C", "B", "A")
    generador = random.Random(2026)
    for _ in range(30):
        cruce = AlgoritmoGenetico.cruzar(padre_a, padre_b, generador)
        mutacion = AlgoritmoGenetico.mutar(cruce, generador)
        assert sorted(cruce) == sorted(padre_a)
        assert sorted(mutacion) == sorted(padre_a)


def test_paciencia_cero_ejecuta_todo_y_paciencia_detiene():
    recursos, actividades = _caso_minimo()
    con_parada = AlgoritmoGenetico(
        poblacion=2, generaciones=100, elitismo=0, paciencia=1, semilla=10)
    sin_parada = AlgoritmoGenetico(
        poblacion=2, generaciones=5, elitismo=0, paciencia=0, semilla=10)

    con_parada.planificar(recursos, actividades)
    sin_parada.planificar(recursos, actividades)

    assert con_parada.generaciones_ejecutadas < 100
    assert sin_parada.generaciones_ejecutadas == 5


def test_evaluacion_paralela_coincide_con_secuencial():
    if obtener_maximo_procesos() < 2:
        pytest.skip("El entorno solo permite un proceso.")
    escenario = generar_escenario("pequeno", 2026)
    parametros = dict(poblacion=4, generaciones=2, semilla=2026)
    secuencial = AlgoritmoGenetico(**parametros, procesos=1)
    paralelo = AlgoritmoGenetico(**parametros, procesos=2)

    plan_secuencial = secuencial.planificar(
        escenario.recursos, escenario.actividades, "P001")
    plan_paralelo = paralelo.planificar(
        escenario.recursos, escenario.actividades, "P001")

    assert plan_paralelo == plan_secuencial
    assert paralelo.aptitud == secuencial.aptitud


def test_crear_y_reproducir_registro_genetico():
    escenario = generar_escenario("pequeno", 2026)
    parametros = {
        "poblacion": 4,
        "generaciones": 2,
        "prob_cruce": 0.9,
        "prob_mutacion": 0.15,
        "elitismo": 1,
        "tamano_torneo": 3,
        "paciencia": 0,
        "procesos": 1,
    }
    planificador = AlgoritmoGenetico(**parametros, semilla=2026)
    registro = ejecutar_y_registrar(
        planificador, escenario, "E-GA", parametros, planificador.semilla)
    _, diferencias = ejecutar_de_nuevo(registro, escenario)
    assert diferencias == []


def test_menu_guarda_ejecucion_y_plan(teclado, capsys, sesion_limpia):
    escenario = generar_escenario("pequeno", 2026)
    sesion_limpia.cargar_escenario(escenario)
    teclado("", "", "", "", "", "", "", "", "s")

    menu_algoritmo_genetico()

    salida = capsys.readouterr().out
    assert "RF-05: ALGORITMO GENÉTICO" in salida
    assert "Planificación E001 lista en memoria" in salida
    assert "E001" in sesion.ejecuciones
    assert "E001" in planificaciones
