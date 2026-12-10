"""Interfaz de consola para RF-05 (algoritmo genético)."""

from typing import Optional, Tuple

from .actividad import actividades
from .algoritmo_base import costo_asignacion, ejecutar, ordenar
from .algoritmo_genetico import (
    PACIENCIA_POR_DEFECTO,
    POBLACION_POR_DEFECTO,
    PROB_CRUCE_POR_DEFECTO,
    PROB_MUTACION_POR_DEFECTO,
    PROCESOS_POR_DEFECTO,
    TAMANO_TORNEO_POR_DEFECTO,
    ELITISMO_POR_DEFECTO,
    GENERACIONES_POR_DEFECTO,
    AlgoritmoGenetico,
    medir_evaluacion_fitness,
)
from .funciones import confirmar
from .modelos import FORMATO_FECHA
from .menu_planificacion import planificaciones
from .paralelismo.comparador_paralelo import obtener_maximo_procesos
from .recursos import recursos
from .sesion import sesion


def _leer_entero_defecto(mensaje: str, defecto: int, minimo: int,
                         maximo: Optional[int] = None) -> int:
    while True:
        texto = input(f"{mensaje} (Enter = {defecto}): ").strip()
        if not texto:
            return defecto
        try:
            valor = int(texto)
            if valor < minimo or (maximo is not None and valor > maximo):
                rango = f"{minimo} y {maximo}" if maximo is not None else f"{minimo} o más"
                print(f"Error: ingresá un entero entre {rango}.")
                continue
            return valor
        except ValueError:
            print("Error: ingresá un número entero válido.")


def _leer_probabilidad(mensaje: str, defecto: float) -> float:
    while True:
        texto = input(f"{mensaje} (Enter = {defecto}): ").strip().replace(",", ".")
        if not texto:
            return defecto
        try:
            valor = float(texto)
            if not 0 <= valor <= 1:
                print("Error: la probabilidad debe estar entre 0 y 1.")
                continue
            return valor
        except ValueError:
            print("Error: ingresá un número válido.")


def _leer_semilla() -> Optional[int]:
    while True:
        texto = input("Semilla (Enter = aleatoria): ").strip()
        if not texto:
            return None
        try:
            return int(texto)
        except ValueError:
            print("Error: ingresá un número entero o dejá el campo vacío.")


def _resumen_evolucion(historial: Tuple[float, ...]) -> None:
    if not historial:
        print("Sin generaciones evaluadas.")
        return
    print("\nEVOLUCIÓN DE LA APTITUD")
    if len(historial) <= 10:
        indices = list(range(len(historial)))
    else:
        mejor = min(range(len(historial)), key=historial.__getitem__)
        ultimo = len(historial) - 1
        indices = [0]
        if mejor not in (0, ultimo):
            indices.append(mejor)
        indices.append(ultimo)
        for indice in (round(i * ultimo / 9) for i in range(1, 9)):
            if indice not in indices and len(indices) < 10:
                indices.append(indice)
        indices = sorted(indices)
    for indice in indices:
        print(f"Generación {indice + 1:>4}: {historial[indice]:,.2f}")


def menu_algoritmo_genetico() -> None:
    print("\n========== RF-05: ALGORITMO GENÉTICO ==========")
    print(f"Escenario: {len(recursos)} recursos y {len(actividades)} actividades registrados")

    hay_recursos = any(recurso.activo for recurso in recursos.values())
    hay_actividades = any(actividad.estado == "pendiente" for actividad in actividades.values())
    if not hay_recursos or not hay_actividades:
        print("Error: debe registrar recursos activos y actividades pendientes "
              "(o cargar los datos de demostración).")
        return

    maximo_procesos = obtener_maximo_procesos()
    poblacion = _leer_entero_defecto("Tamaño de población", POBLACION_POR_DEFECTO, 2)
    generaciones = _leer_entero_defecto(
        "Cantidad máxima de generaciones", GENERACIONES_POR_DEFECTO, 1)
    prob_cruce = _leer_probabilidad("Probabilidad de cruce", PROB_CRUCE_POR_DEFECTO)
    prob_mutacion = _leer_probabilidad("Probabilidad de mutación", PROB_MUTACION_POR_DEFECTO)
    elitismo = _leer_entero_defecto(
        "Cantidad de individuos élite", min(ELITISMO_POR_DEFECTO, poblacion - 1),
        0, poblacion - 1)
    paciencia = _leer_entero_defecto(
        "Paciencia (0 = sin parada anticipada)", PACIENCIA_POR_DEFECTO, 0)
    procesos = _leer_entero_defecto(
        "Procesos", PROCESOS_POR_DEFECTO, 1, maximo_procesos)
    semilla = _leer_semilla()

    parametros = {
        "poblacion": poblacion,
        "generaciones": generaciones,
        "prob_cruce": prob_cruce,
        "prob_mutacion": prob_mutacion,
        "elitismo": elitismo,
        "tamano_torneo": min(TAMANO_TORNEO_POR_DEFECTO, poblacion),
        "paciencia": paciencia,
        "procesos": procesos,
    }

    try:
        estimacion_uno = medir_evaluacion_fitness(recursos, actividades)
        estimacion = estimacion_uno * poblacion * generaciones
        if estimacion > 30:
            print(f"Advertencia: la estimación conservadora es de {estimacion:.1f} s "
                  f"({estimacion_uno:.4f} s por evaluación).")
        if not confirmar("¿Ejecutar el algoritmo?"):
            return

        print("Procesando...")
        planificador = AlgoritmoGenetico(**parametros, semilla=semilla)
        id_plan = sesion.siguiente_id_ejecucion()
        resultado = ejecutar(planificador, recursos, actividades, id_plan)
        plan = resultado.planificacion
        planificaciones[id_plan] = plan
        sesion.registrar_resultado(
            resultado, AlgoritmoGenetico.nombre, parametros,
            planificador.semilla_usada, planificador.aptitud)
    except ValueError as error:
        print(f"Error: {error}")
        return

    retrasos = {retraso.actividad_id: retraso.horas for retraso in resultado.informe.retrasos}
    print(f"\n{'Actividad':<10}{'Recursos':<16}{'Inicio':<18}{'Fin':<18}"
          f"{'Costo':>12}{'Retraso (h)':>13}  Estado")
    print("-" * 97)
    for asignacion in sorted(plan.asignaciones, key=lambda a: (a.inicio, a.actividad_id)):
        print(f"{asignacion.actividad_id:<10}{', '.join(asignacion.recursos_ids):<16}"
              f"{asignacion.inicio.strftime(FORMATO_FECHA):<18}"
              f"{asignacion.fin.strftime(FORMATO_FECHA):<18}"
              f"{costo_asignacion(asignacion, recursos):>12,.2f}"
              f"{retrasos.get(asignacion.actividad_id, 0):>13.2f}  asignada")
    for actividad_id in sorted(plan.pendientes):
        print(f"{actividad_id:<10}{'-':<16}{'-':<18}{'-':<18}{'-':>12}{'-':>13}  pendiente")

    print("\nRESUMEN")
    print(f"Asignadas: {len(plan.asignaciones)}  |  Pendientes: {len(plan.pendientes)}")
    print(f"Costo acumulado: {resultado.costo_total:,.2f}")
    print(f"Retraso acumulado: {resultado.informe.retraso_total_horas:.2f} h")
    print(f"Tiempo de cómputo: {resultado.tiempo_segundos:.4f} s")
    print(f"Factibilidad: {resultado.informe.estado}")
    print(f"Aptitud final: {planificador.aptitud:,.2f}")
    print(f"Semilla usada: {planificador.semilla_usada}")
    print(f"Generaciones ejecutadas: {planificador.generaciones_ejecutadas}")
    _resumen_evolucion(tuple(planificador.historial_aptitud))

    if plan.pendientes:
        print("\nMOTIVOS DE NO ASIGNACIÓN")
        for actividad_id, motivo in sorted(plan.pendientes.items()):
            print(f"- {actividad_id}: {motivo}")

    print(f"\nPlanificación {id_plan} lista en memoria. Puede revisarla en «Validar planificación»"
          " y guardarla en «Historial y persistencia».")
