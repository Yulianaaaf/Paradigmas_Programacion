import csv
from dataclasses import replace

from ..algoritmo_base import AlgoritmoGreedy, ejecutar
from ..algoritmo_genetico import AlgoritmoGenetico
from ..comparacion import (
    calcular_veredicto,
    comparar_ejecuciones,
    comparar_metricas,
    ejecutar_experimento,
)
from ..escenarios.generador import generar_escenario
from ..menu_comparacion import menu_comparar_resultados


def test_diferencias_porcentajes_mejor_y_valores_nulos():
    filas = comparar_metricas(
        {"asignadas": 10, "pendientes": 2, "costo_total": 100, "aptitud": None},
        {"asignadas": 13, "pendientes": 1, "costo_total": 125, "aptitud": 4.0},
    )
    por_clave = {fila["clave"]: fila for fila in filas}
    assert por_clave["asignadas"]["diferencia_absoluta"] == 3
    assert por_clave["asignadas"]["mejor"] == "B"
    assert por_clave["costo_total"]["diferencia_pct"] == 25
    assert por_clave["aptitud"]["diferencia_pct"] is None

    cero = comparar_metricas(
        {"asignadas": 0, "pendientes": 2, "costo_total": 0},
        {"asignadas": 1, "pendientes": 1, "costo_total": 0},
    )
    assert next(f for f in cero if f["clave"] == "costo_total")["diferencia_pct"] is None


def test_veredicto_prioriza_asignadas_factibilidad_y_empates():
    base = {"factible": True, "violaciones": 0, "pendientes": 6,
            "retraso_total_horas": 0, "costo_total": 100}
    mas_asignadas_mas_costo = {
        **base, "pendientes": 3, "costo_total": 125,
    }
    no_factible = {**base, "factible": False}
    assert calcular_veredicto(base, mas_asignadas_mas_costo) == "MEJORÓ"
    assert calcular_veredicto(base, no_factible) == "EMPEORÓ"
    assert calcular_veredicto(base, dict(base)) == "SIN CAMBIO"


def test_escenarios_distintos_no_se_comparan(sesion_limpia):
    escenario = generar_escenario("pequeno", 2026)
    resultado = ejecutar(
        AlgoritmoGreedy(), escenario.recursos, escenario.actividades, "E001")
    registro = sesion_limpia.registrar_resultado(
        resultado, AlgoritmoGreedy.nombre, {})
    otro = replace(registro, escenario_id="OTRO", huella_escenario="otra-huella")
    comparacion = comparar_ejecuciones(registro, otro)
    assert comparacion["comparables"] is False
    assert "no se compararon" in comparacion["motivo"]


def test_experimento_genera_resumen_y_historial_csv(tmp_path):
    resultado = ejecutar_experimento(
        tamanos=("pequeno",),
        semilla_escenario=2026,
        repeticiones=2,
        parametros_genetico={
            "poblacion": 6,
            "generaciones": 5,
            "prob_cruce": 0.9,
            "prob_mutacion": 0.15,
            "elitismo": 1,
            "tamano_torneo": 3,
            "paciencia": 0,
            "procesos": 1,
        },
        semilla_base=2026,
        carpeta_exportacion=tmp_path,
    )
    escenario = resultado["escenarios"]["pequeno"]
    assert len(escenario["semillas"]) == 2
    assert len(escenario["historial_aptitud"]) == 5
    assert escenario["greedy"]["asignadas"] + escenario["greedy"]["pendientes"] == 20
    assert (tmp_path / "experimento3_resumen.csv").exists()
    fitness = tmp_path / "experimento3_fitness_pequeno.csv"
    assert fitness.exists()
    with fitness.open(encoding="utf-8", newline="") as archivo:
        filas = list(csv.DictReader(archivo))
    assert list(filas[0]) == ["generacion", "aptitud"]
    assert len(filas) == 5


def test_menu_compara_ejecuciones_del_mismo_escenario(
    teclado, capsys, sesion_limpia
):
    escenario = generar_escenario("pequeno", 2026)
    sesion_limpia.cargar_escenario(escenario)
    resultado_base = ejecutar(
        AlgoritmoGreedy(), escenario.recursos, escenario.actividades, "E001")
    sesion_limpia.registrar_resultado(
        resultado_base, AlgoritmoGreedy.nombre, {})
    genetico = AlgoritmoGenetico(poblacion=4, generaciones=2, semilla=2026)
    resultado_genetico = ejecutar(
        genetico, escenario.recursos, escenario.actividades, "E002")
    sesion_limpia.registrar_resultado(
        resultado_genetico, genetico.nombre, {
            "poblacion": 4, "generaciones": 2, "prob_cruce": 0.9,
            "prob_mutacion": 0.15, "elitismo": 2, "tamano_torneo": 3,
            "paciencia": 10, "procesos": 1,
        }, genetico.semilla_usada, genetico.aptitud)
    teclado("1", "", "", "0")

    menu_comparar_resultados()

    salida = capsys.readouterr().out
    assert "VEREDICTO DE B RESPECTO A A" in salida
    assert "Actividades con cambios de horario o recursos" in salida
    fila_aptitud = next(linea for linea in salida.splitlines()
                        if linea.startswith("Aptitud (fitness)"))
    celdas_aptitud = [celda.strip() for celda in fila_aptitud.split("|")]
    assert celdas_aptitud[1] == "-"
    assert celdas_aptitud[2] == f"{genetico.aptitud:,.2f}"
