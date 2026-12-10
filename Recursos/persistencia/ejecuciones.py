import math
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from ..algoritmo_base import (
    AlgoritmoGreedy,
    Planificador,
    ResultadoEjecucion,
    costo_asignacion,
    ejecutar,
)
from ..escenarios.escenario import Escenario
from ..modelos import Actividad, Recurso
from ..planificacion import Planificacion
from ..reglas import InformeValidacion
from ..transformaciones.analisis_funcional import calcular_utilizacion
from .serializacion import (
    fecha_a_texto,
    informe_a_dict,
    informe_desde_dict,
    planificacion_a_dict,
    planificacion_desde_dict,
)

METRICAS_VARIABLES = ("tiempo_segundos",)


@dataclass(frozen=True)
class RegistroEjecucion:
    id: str
    fecha: datetime
    escenario_id: str
    huella_escenario: str
    algoritmo: str
    parametros: Dict[str, Any]
    semilla: Optional[int]
    planificacion: Planificacion
    metricas: Dict[str, Any]
    diagnostico: InformeValidacion

    @property
    def estado(self) -> str:
        return self.diagnostico.estado



def calcular_metricas(plan: Planificacion, informe: InformeValidacion,
                      recursos: Mapping[str, Recurso], actividades: Mapping[str, Actividad],
                      tiempo_segundos: Optional[float] = None,
                      aptitud: Optional[float] = None) -> Dict[str, Any]:
    """Métricas de una ejecución. Son las que necesita RF-09 para comparar."""
    usados = sorted({r for a in plan.asignaciones for r in a.recursos_ids})
    activos = [r for r in recursos.values() if r.activo]
    utilizaciones = [calcular_utilizacion(r, plan.asignaciones) for r in activos]
    por_regla: Dict[str, int] = {}
    for incidencia in informe.incidencias:
        por_regla[incidencia.codigo] = por_regla.get(incidencia.codigo, 0) + 1

    return {
        "asignadas": len(plan.asignaciones),
        "pendientes": len(plan.pendientes),
        "costo_total": round(sum(costo_asignacion(a, recursos) for a in plan.asignaciones), 2),
        "retraso_total_horas": round(informe.retraso_total_horas, 2),
        "actividades_retrasadas": len(informe.retrasos),
        "recursos_usados": len(usados),
        "utilizacion_promedio_pct": round(sum(utilizaciones) / len(utilizaciones), 2)
        if utilizaciones else 0.0,
        "violaciones": len(informe.incidencias),
        "violaciones_por_regla": dict(sorted(por_regla.items())),
        "factible": informe.factible,
        "tiempo_segundos": round(tiempo_segundos, 6) if tiempo_segundos is not None else None,
        "aptitud": aptitud,
    }


def crear_registro(id_ejecucion: str, fecha: datetime, escenario: Escenario, algoritmo: str,
                   parametros: Mapping[str, Any], semilla: Optional[int],
                   resultado: ResultadoEjecucion, aptitud: Optional[float] = None
                   ) -> RegistroEjecucion:
    plan = resultado.planificacion
    metricas = calcular_metricas(plan, resultado.informe, escenario.recursos,
                                 escenario.actividades, resultado.tiempo_segundos, aptitud)
    return RegistroEjecucion(
        id=id_ejecucion,
        fecha=fecha.replace(microsecond=0),  
        escenario_id=escenario.id,
        huella_escenario=escenario.huella,
        algoritmo=algoritmo,
        parametros=dict(parametros),
        semilla=semilla,
        planificacion=plan,
        metricas=metricas,
        diagnostico=resultado.informe,
    )



def registro_a_dict(registro: RegistroEjecucion) -> Dict[str, Any]:
    return {
        "id": registro.id,
        "fecha": registro.fecha.isoformat(timespec="seconds"),
        "escenario_id": registro.escenario_id,
        "huella_escenario": registro.huella_escenario,
        "algoritmo": registro.algoritmo,
        "parametros": dict(registro.parametros),
        "semilla": registro.semilla,
        "estado": registro.estado,
        "planificacion": planificacion_a_dict(registro.planificacion),
        "metricas": dict(registro.metricas),
        "diagnostico": informe_a_dict(registro.diagnostico),
    }


def registro_desde_dict(datos: Mapping[str, Any]) -> RegistroEjecucion:
    return RegistroEjecucion(
        id=datos["id"],
        fecha=datetime.fromisoformat(datos["fecha"]),
        escenario_id=datos["escenario_id"],
        huella_escenario=datos["huella_escenario"],
        algoritmo=datos["algoritmo"],
        parametros=dict(datos["parametros"]),
        semilla=datos["semilla"],
        planificacion=planificacion_desde_dict(datos["planificacion"]),
        metricas=dict(datos["metricas"]),
        diagnostico=informe_desde_dict(datos["diagnostico"]),
    )



FabricaPlanificador = Callable[[Mapping[str, Any], Optional[int]], Planificador]

_fabricas: Dict[str, FabricaPlanificador] = {
    AlgoritmoGreedy.nombre: lambda parametros, semilla: AlgoritmoGreedy(),
}


def registrar_planificador(nombre: str, fabrica: FabricaPlanificador) -> None:
    """Para RF-05: registrar_planificador(AlgoritmoGenetico.nombre,
    lambda p, s: AlgoritmoGenetico(**p, semilla=s))."""
    _fabricas[nombre] = fabrica


def algoritmos_registrados() -> List[str]:
    return sorted(_fabricas)


def crear_planificador(algoritmo: str, parametros: Mapping[str, Any],
                       semilla: Optional[int]) -> Planificador:
    if algoritmo == "Algoritmo genético" and algoritmo not in _fabricas:
        from ..algoritmo_genetico import AlgoritmoGenetico

        registrar_planificador(
            AlgoritmoGenetico.nombre,
            lambda p, s: AlgoritmoGenetico(**p, semilla=s),
        )
    if algoritmo not in _fabricas:
        raise ValueError(f"No hay un planificador registrado para «{algoritmo}». "
                         f"Disponibles: {', '.join(algoritmos_registrados())}")
    return _fabricas[algoritmo](parametros, semilla)


def ejecutar_y_registrar(planificador: Planificador, escenario: Escenario, id_ejecucion: str,
                         parametros: Mapping[str, Any], semilla: Optional[int],
                         fecha: Optional[datetime] = None) -> RegistroEjecucion:
    resultado = ejecutar(planificador, escenario.recursos, escenario.actividades, id_ejecucion)
    aptitud = getattr(planificador, "aptitud", None)
    return crear_registro(id_ejecucion, fecha or datetime.now(), escenario,
                          getattr(planificador, "nombre", type(planificador).__name__),
                          parametros, semilla, resultado, aptitud)



def firma_asignaciones(plan: Planificacion) -> List[Tuple[str, Tuple[str, ...], str, str]]:
    return sorted((a.actividad_id, tuple(sorted(a.recursos_ids)), fecha_a_texto(a.inicio),
                   fecha_a_texto(a.fin)) for a in plan.asignaciones)


def iguales(a: Any, b: Any) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6)
    return a == b


def diferencias_entre(original: RegistroEjecucion, nuevo: RegistroEjecucion) -> List[str]:
    """Lista vacía = la ejecución es reproducible (salvo el tiempo de cómputo)."""
    diferencias = []
    if original.huella_escenario != nuevo.huella_escenario:
        diferencias.append("Los datos del escenario no son los mismos")
    if firma_asignaciones(original.planificacion) != firma_asignaciones(nuevo.planificacion):
        diferencias.append("Las asignaciones son distintas")
    if original.planificacion.pendientes != nuevo.planificacion.pendientes:
        diferencias.append("Las actividades pendientes o sus motivos son distintos")
    for clave in sorted(set(original.metricas) | set(nuevo.metricas)):
        if clave in METRICAS_VARIABLES:
            continue
        if not iguales(original.metricas.get(clave), nuevo.metricas.get(clave)):
            diferencias.append(f"Métrica «{clave}»: {original.metricas.get(clave)} "
                               f"vs {nuevo.metricas.get(clave)}")
    if original.estado != nuevo.estado:
        diferencias.append(f"Factibilidad: {original.estado} vs {nuevo.estado}")
    return diferencias


def ejecutar_de_nuevo(original: RegistroEjecucion, escenario: Escenario
                      ) -> Tuple[RegistroEjecucion, List[str]]:
    """Corre otra vez el mismo algoritmo, con los mismos parámetros y semilla,
    sobre el escenario guardado. Devuelve (nuevo registro, diferencias)."""
    if escenario.huella != original.huella_escenario:
        raise ValueError(f"El escenario {escenario.id} cambió desde que se guardó "
                         f"{original.id}: la comparación no sería válida.")
    planificador = crear_planificador(original.algoritmo, original.parametros, original.semilla)
    nuevo = ejecutar_y_registrar(planificador, escenario, original.planificacion.id,
                                 original.parametros, original.semilla)
    nuevo = replace(nuevo, id=f"{original.id}-R")
    return nuevo, diferencias_entre(original, nuevo)


def son_comparables(a: RegistroEjecucion, b: RegistroEjecucion) -> bool:
    """Para RF-09: dos ejecuciones son comparables si usaron exactamente los
    mismos datos de entrada (misma huella de escenario)."""
    return a.huella_escenario == b.huella_escenario
