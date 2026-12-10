"""RF-09: comparación reproducible y experimento de algoritmos."""

import csv
import math
import os
import shutil
import statistics
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .algoritmo_base import AlgoritmoGreedy, ejecutar
from .algoritmo_genetico import (
    ELITISMO_POR_DEFECTO,
    GENERACIONES_POR_DEFECTO,
    PACIENCIA_POR_DEFECTO,
    POBLACION_POR_DEFECTO,
    PROB_CRUCE_POR_DEFECTO,
    PROB_MUTACION_POR_DEFECTO,
    PROCESOS_POR_DEFECTO,
    TAMANO_TORNEO_POR_DEFECTO,
    AlgoritmoGenetico,
)
from .escenarios.generador import generar_escenario
from .persistencia.ejecuciones import (
    RegistroEjecucion,
    calcular_metricas,
    firma_asignaciones,
    son_comparables,
)

CARPETA_EXPORTACIONES = Path(__file__).resolve().parent / "exportaciones"
METRICAS_COMPARACION = (
    "asignadas",
    "pendientes",
    "costo_total",
    "retraso_total_horas",
    "actividades_retrasadas",
    "recursos_usados",
    "utilizacion_promedio_pct",
    "violaciones",
    "factible",
    "tiempo_segundos",
    "aptitud",
)
NOMBRES_METRICAS = {
    "asignadas": "Actividades asignadas",
    "pendientes": "Actividades pendientes",
    "costo_total": "Costo total",
    "retraso_total_horas": "Retraso total (h)",
    "actividades_retrasadas": "Actividades retrasadas",
    "recursos_usados": "Recursos utilizados",
    "utilizacion_promedio_pct": "Utilización promedio (%)",
    "violaciones": "Violaciones",
    "factible": "Factible",
    "tiempo_segundos": "Tiempo (s)",
    "aptitud": "Aptitud",
}
PREFERENCIAS = {
    "asignadas": "max",
    "pendientes": "min",
    "costo_total": "min",
    "retraso_total_horas": "min",
    "actividades_retrasadas": "min",
    "violaciones": "min",
    "factible": "max",
    "tiempo_segundos": "min",
    "aptitud": "min",
}
PARAMETROS_GENETICO_POR_DEFECTO: Dict[str, Any] = {
    "poblacion": POBLACION_POR_DEFECTO,
    "generaciones": GENERACIONES_POR_DEFECTO,
    "prob_cruce": PROB_CRUCE_POR_DEFECTO,
    "prob_mutacion": PROB_MUTACION_POR_DEFECTO,
    "elitismo": ELITISMO_POR_DEFECTO,
    "tamano_torneo": TAMANO_TORNEO_POR_DEFECTO,
    "paciencia": PACIENCIA_POR_DEFECTO,
    "procesos": PROCESOS_POR_DEFECTO,
}


def _metricas(ejecucion: Any) -> Mapping[str, Any]:
    return ejecucion.metricas if hasattr(ejecucion, "metricas") else ejecucion


def _texto_mejor(clave: str, a: Any, b: Any) -> str:
    if a is None or b is None:
        return "-"
    if clave not in PREFERENCIAS:
        return "-"
    if clave == "factible":
        return "A" if a and not b else "B" if b and not a else "Igual"
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if clave in ("costo_total", "retraso_total_horas") and math.isclose(
                float(a), float(b), rel_tol=1e-9, abs_tol=1e-6):
            return "Igual"
        if a == b:
            return "Igual"
        b_es_mejor = b > a if PREFERENCIAS[clave] == "max" else b < a
        return "B" if b_es_mejor else "A"
    return "Igual" if a == b else "-"


def comparar_metricas(ejecucion_a: Any, ejecucion_b: Any) -> List[Dict[str, Any]]:
    """Calcula diferencias métricas sin modificar los registros de entrada."""
    metricas_a = _metricas(ejecucion_a)
    metricas_b = _metricas(ejecucion_b)
    filas = []
    for clave in METRICAS_COMPARACION:
        valor_a, valor_b = metricas_a.get(clave), metricas_b.get(clave)
        diferencia: Optional[float] = None
        diferencia_pct: Optional[float] = None
        if (isinstance(valor_a, (int, float)) and not isinstance(valor_a, bool)
                and isinstance(valor_b, (int, float)) and not isinstance(valor_b, bool)):
            diferencia = float(valor_b) - float(valor_a)
            if valor_a != 0:
                diferencia_pct = diferencia / abs(float(valor_a)) * 100
        filas.append({
            "clave": clave,
            "metrica": NOMBRES_METRICAS[clave],
            "a": valor_a,
            "b": valor_b,
            "diferencia_absoluta": abs(diferencia) if diferencia is not None else None,
            "diferencia_pct": diferencia_pct,
            "mejor": _texto_mejor(clave, valor_a, valor_b),
        })
    return filas


def calcular_veredicto(ejecucion_a: Any, ejecucion_b: Any) -> str:
    """Prioriza factibilidad, violaciones, pendientes, retraso y costo, en ese orden."""
    a, b = _metricas(ejecucion_a), _metricas(ejecucion_b)
    factible_a, factible_b = a.get("factible"), b.get("factible")
    if isinstance(factible_a, bool) and isinstance(factible_b, bool):
        if factible_a != factible_b:
            return "MEJORÓ" if factible_b else "EMPEORÓ"

    for clave, direccion in (
        ("violaciones", "min"),
        ("pendientes", "min"),
        ("retraso_total_horas", "min"),
        ("costo_total", "min"),
    ):
        valor_a, valor_b = a.get(clave), b.get(clave)
        if valor_a is None or valor_b is None:
            continue
        if clave in ("retraso_total_horas", "costo_total") and math.isclose(
                float(valor_a), float(valor_b), rel_tol=1e-9, abs_tol=1e-6):
            continue
        if valor_a == valor_b:
            continue
        b_es_mejor = valor_b < valor_a if direccion == "min" else valor_b > valor_a
        return "MEJORÓ" if b_es_mejor else "EMPEORÓ"
    return "SIN CAMBIO"


def diferencias_asignaciones(
    plan_a: Any,
    plan_b: Any,
    limite: int = 15,
) -> Dict[str, Any]:
    """Compara recurso y horario por actividad; incluye altas y bajas."""
    asignaciones_a = {fila[0]: fila[1:] for fila in firma_asignaciones(plan_a)}
    asignaciones_b = {fila[0]: fila[1:] for fila in firma_asignaciones(plan_b)}
    ids_cambiados = sorted(
        actividad_id for actividad_id in set(asignaciones_a) | set(asignaciones_b)
        if asignaciones_a.get(actividad_id) != asignaciones_b.get(actividad_id)
    )
    return {"total": len(ids_cambiados), "actividades": ids_cambiados[:limite]}


def interpretar_comparacion(ejecucion_a: Any, ejecucion_b: Any) -> str:
    """Redacta un resumen breve de asignaciones, retraso, costo y tiempo."""
    a, b = _metricas(ejecucion_a), _metricas(ejecucion_b)
    delta_asignadas = int(b.get("asignadas", 0) or 0) - int(a.get("asignadas", 0) or 0)
    if delta_asignadas > 0:
        asignadas = f"asignó {delta_asignadas} actividades más"
    elif delta_asignadas < 0:
        asignadas = f"asignó {abs(delta_asignadas)} actividades menos"
    else:
        asignadas = "mantuvo la misma cantidad de actividades asignadas"

    delta_retraso = float(b.get("retraso_total_horas", 0) or 0) \
        - float(a.get("retraso_total_horas", 0) or 0)
    if delta_retraso < 0:
        retraso = f"redujo el retraso en {abs(delta_retraso):,.2f} h"
    elif delta_retraso > 0:
        retraso = f"aumentó el retraso en {delta_retraso:,.2f} h"
    else:
        retraso = "mantuvo el mismo retraso"

    costo_a, costo_b = a.get("costo_total"), b.get("costo_total")
    if isinstance(costo_a, (int, float)) and isinstance(costo_b, (int, float)):
        porcentaje_costo = ((costo_b - costo_a) / abs(costo_a) * 100
                            if costo_a else None)
        cambio_costo = (
            f"{'aumentó' if costo_b > costo_a else 'redujo'} el costo en "
            f"{abs(porcentaje_costo):.1f}%"
            if porcentaje_costo is not None and costo_b != costo_a
            else "mantuvo el mismo costo"
        )
    else:
        cambio_costo = "no permite calcular el cambio de costo"

    tiempo_a, tiempo_b = a.get("tiempo_segundos"), b.get("tiempo_segundos")
    if isinstance(tiempo_a, (int, float)) and isinstance(tiempo_b, (int, float)):
        if tiempo_a > 0:
            factor = tiempo_b / tiempo_a
            tiempo = f"tardó {factor:.1f} veces más" if factor >= 1 else \
                f"tardó {1 / factor:.1f} veces menos" if factor > 0 else "no registró tiempo"
        else:
            tiempo = "el tiempo base fue cero; no se calcula una razón"
    else:
        tiempo = "no hay datos suficientes de tiempo"
    nombre_b = getattr(ejecucion_b, "algoritmo", "B")
    return f"{nombre_b} {asignadas}, {retraso} y {cambio_costo}.\n" \
        f"El veredicto prioriza calidad y factibilidad; el tiempo es un costo aparte: {tiempo}."


def comparar_ejecuciones(
    ejecucion_a: RegistroEjecucion,
    ejecucion_b: RegistroEjecucion,
) -> Dict[str, Any]:
    """Compara registros solo si comparten la huella exacta del escenario."""
    if not son_comparables(ejecucion_a, ejecucion_b):
        return {
            "comparables": False,
            "motivo": (
                f"Los escenarios no coinciden ({ejecucion_a.escenario_id} frente a "
                f"{ejecucion_b.escenario_id}); no se compararon las métricas."
            ),
        }
    return {
        "comparables": True,
        "motivo": "",
        "filas": comparar_metricas(ejecucion_a, ejecucion_b),
        "veredicto": calcular_veredicto(ejecucion_a, ejecucion_b),
        "interpretacion": interpretar_comparacion(ejecucion_a, ejecucion_b),
        "diferencias_asignaciones": diferencias_asignaciones(
            ejecucion_a.planificacion, ejecucion_b.planificacion),
    }


def _clave_calidad(metricas: Mapping[str, Any]) -> Tuple[Any, ...]:
    """Ordena resultados por la misma prioridad del veredicto."""
    return (
        not bool(metricas.get("factible")),
        metricas.get("violaciones") if metricas.get("violaciones") is not None else math.inf,
        metricas.get("pendientes") if metricas.get("pendientes") is not None else math.inf,
        metricas.get("retraso_total_horas")
        if metricas.get("retraso_total_horas") is not None else math.inf,
        metricas.get("costo_total") if metricas.get("costo_total") is not None else math.inf,
    )


def _resumen_csv(
    resultados: Mapping[str, Any],
    parametros: Mapping[str, Any],
    semilla_escenario: int,
    semilla_base: int,
    repeticiones: int,
) -> List[Dict[str, Any]]:
    filas = []
    for tamano, escenario in resultados.items():
        for algoritmo, metricas in (
            ("Algoritmo inicial (greedy)", escenario["greedy"]),
            ("Algoritmo genético", escenario["genetico"]),
        ):
            es_genetico = algoritmo == "Algoritmo genético"
            filas.append({
                "escenario": tamano,
                "id_escenario": escenario["escenario_id"],
                "algoritmo": algoritmo,
                "costo_total": metricas["costo_total"],
                "asignadas": metricas["asignadas"],
                "pendientes": metricas["pendientes"],
                "retraso_total_horas": metricas["retraso_total_horas"],
                "factible": metricas["factible"],
                "tiempo_segundos": metricas["tiempo_segundos"],
                "costo_total_mediana": (
                    escenario["genetico_mediana"]["costo_total"] if es_genetico else None),
                "tiempo_segundos_mediana": (
                    escenario["genetico_mediana"]["tiempo_segundos"] if es_genetico else None),
                "aptitud": metricas["aptitud"],
                "semilla_escenario": semilla_escenario,
                "semilla_genetico_base": semilla_base,
                "repeticiones": repeticiones,
                "parametros_genetico": ";".join(
                    f"{clave}={valor}" for clave, valor in sorted(parametros.items())),
            })
    return filas


def exportar_experimento(
    resultados: Mapping[str, Any],
    carpeta_exportacion: Path,
    parametros: Mapping[str, Any],
    semilla_escenario: int,
    semilla_base: int,
    repeticiones: int,
) -> List[Path]:
    """Escribe los CSV al final, preparando antes todos los archivos temporales."""
    carpeta_exportacion.mkdir(parents=True, exist_ok=True)
    contenidos: Dict[str, Tuple[Sequence[str], Iterable[Mapping[str, Any]]]] = {}
    columnas = (
        "escenario", "id_escenario", "algoritmo", "costo_total", "asignadas",
        "pendientes", "retraso_total_horas", "factible", "tiempo_segundos",
        "aptitud", "semilla_escenario", "semilla_genetico_base", "repeticiones",
        "parametros_genetico", "costo_total_mediana", "tiempo_segundos_mediana",
    )
    contenidos["experimento3_resumen.csv"] = (
        columnas, _resumen_csv(resultados, parametros, semilla_escenario,
                               semilla_base, repeticiones))
    for tamano, escenario in resultados.items():
        contenidos[f"experimento3_fitness_{tamano}.csv"] = (
            ("generacion", "aptitud"),
            ({"generacion": numero, "aptitud": aptitud}
             for numero, aptitud in enumerate(escenario["historial_aptitud"], start=1)),
        )

    temporales: List[Tuple[Path, Path]] = []
    respaldos: List[Tuple[Path, Path]] = []
    publicados: List[Path] = []
    try:
        for nombre, (campos, filas) in contenidos.items():
            descriptor, temporal = tempfile.mkstemp(
                prefix=f".{nombre}.", suffix=".tmp", dir=carpeta_exportacion)
            ruta_temporal = Path(temporal)
            destino = carpeta_exportacion / nombre
            temporales.append((ruta_temporal, destino))
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as archivo:
                escritor = csv.DictWriter(archivo, fieldnames=campos)
                escritor.writeheader()
                escritor.writerows(filas)
        for temporal, destino in temporales:
            if destino.exists():
                descriptor, respaldo = tempfile.mkstemp(
                    prefix=f".{destino.name}.", suffix=".bak", dir=carpeta_exportacion)
                os.close(descriptor)
                ruta_respaldo = Path(respaldo)
                respaldos.append((ruta_respaldo, destino))
                shutil.copy2(destino, ruta_respaldo)
            publicados.append(destino)
            os.replace(temporal, destino)
    except BaseException:
        for destino in reversed(publicados):
            respaldo = next((ruta for ruta, original in respaldos if original == destino), None)
            if respaldo is not None and respaldo.exists():
                os.replace(respaldo, destino)
            else:
                destino.unlink(missing_ok=True)
        for temporal, _ in temporales:
            temporal.unlink(missing_ok=True)
        for respaldo, _ in respaldos:
            respaldo.unlink(missing_ok=True)
        raise
    for respaldo, _ in respaldos:
        respaldo.unlink(missing_ok=True)
    return [destino for _, destino in temporales]


def ejecutar_experimento(
    tamanos: Sequence[str] = ("pequeno", "mediano", "grande"),
    semilla_escenario: int = 2026,
    repeticiones: int = 5,
    parametros_genetico: Optional[Mapping[str, Any]] = None,
    semilla_base: int = 2026,
    carpeta_exportacion: Path = CARPETA_EXPORTACIONES,
) -> Dict[str, Any]:
    """Ejecuta greedy y genético sin registrar resultados ni usar la sesión."""
    if isinstance(repeticiones, bool) or not isinstance(repeticiones, int) or repeticiones < 1:
        raise ValueError("Las repeticiones deben ser un entero mayor o igual a 1.")
    if isinstance(semilla_base, bool) or not isinstance(semilla_base, int):
        raise ValueError("La semilla base debe ser un entero.")
    if isinstance(semilla_escenario, bool) or not isinstance(semilla_escenario, int):
        raise ValueError("La semilla del escenario debe ser un entero.")
    if not tamanos:
        raise ValueError("Debe seleccionar al menos un tamaño de escenario.")
    parametros = dict(parametros_genetico or PARAMETROS_GENETICO_POR_DEFECTO)
    if "semilla" in parametros:
        raise ValueError("La semilla del algoritmo se determina por repetición.")

    por_tamano: Dict[str, Any] = {}
    for tamano in tamanos:
        escenario = generar_escenario(tamano, semilla_escenario)
        metricas_greedy: List[Dict[str, Any]] = []
        plan_greedy = None
        for numero in range(repeticiones):
            resultado_greedy = ejecutar(
                AlgoritmoGreedy(), escenario.recursos, escenario.actividades,
                f"EXPERIMENTO-G-{numero + 1}")
            plan_greedy = resultado_greedy.planificacion
            metricas_greedy.append(calcular_metricas(
                resultado_greedy.planificacion, resultado_greedy.informe,
                escenario.recursos, escenario.actividades,
                resultado_greedy.tiempo_segundos))
        if plan_greedy is None:
            raise RuntimeError("No se obtuvo una planificación greedy para el experimento.")
        greedy = dict(metricas_greedy[0])
        greedy["tiempo_segundos"] = statistics.median(
            metrica["tiempo_segundos"] for metrica in metricas_greedy)

        corridas = []
        for numero in range(repeticiones):
            semilla = semilla_base + numero
            planificador = AlgoritmoGenetico(**parametros, semilla=semilla)
            resultado = ejecutar(
                planificador, escenario.recursos, escenario.actividades,
                f"EXPERIMENTO-GA-{numero + 1}")
            metricas = calcular_metricas(
                resultado.planificacion, resultado.informe,
                escenario.recursos, escenario.actividades,
                resultado.tiempo_segundos, planificador.aptitud)
            corridas.append({
                "metricas": metricas,
                "planificacion": resultado.planificacion,
                "historial_aptitud": list(planificador.historial_aptitud),
                "semilla": planificador.semilla_usada,
            })
        mejor = min(corridas, key=lambda corrida: _clave_calidad(corrida["metricas"]))
        genetico = dict(mejor["metricas"])
        genetico_mediana = {
            "costo_total": statistics.median(
                corrida["metricas"]["costo_total"] for corrida in corridas),
            "tiempo_segundos": statistics.median(
                corrida["metricas"]["tiempo_segundos"] for corrida in corridas),
        }
        diferencias = {
            clave: genetico[clave] - greedy[clave]
            for clave in ("asignadas", "pendientes", "costo_total",
                          "retraso_total_horas")
        }
        diferencias["costo_total"] = (
            genetico_mediana["costo_total"] - greedy["costo_total"])
        por_tamano[tamano] = {
            "escenario_id": escenario.id,
            "greedy": greedy,
            "genetico": genetico,
            "genetico_mediana": genetico_mediana,
            "diferencias": diferencias,
            "veredicto": calcular_veredicto(greedy, genetico),
            "historial_aptitud": mejor["historial_aptitud"],
            "semilla_mejor": mejor["semilla"],
            "semillas": [corrida["semilla"] for corrida in corridas],
            "diferencias_asignaciones": diferencias_asignaciones(
                plan_greedy, mejor["planificacion"]),
        }

    rutas = exportar_experimento(
        por_tamano, Path(carpeta_exportacion), parametros, semilla_escenario,
        semilla_base, repeticiones)
    return {
        "parametros_genetico": parametros,
        "semilla_escenario": semilla_escenario,
        "semilla_base": semilla_base,
        "repeticiones": repeticiones,
        "escenarios": por_tamano,
        "archivos_exportados": rutas,
    }
