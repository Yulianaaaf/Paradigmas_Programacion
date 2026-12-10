"""RF-05: algoritmo genético para la planificación de recursos."""

import random
import secrets
import time
from concurrent.futures import ProcessPoolExecutor
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from .algoritmo_base import (
    Actividades,
    AlgoritmoGreedy,
    Planificador,
    Recursos,
    costo_asignacion,
    ordenar,
)
from .modelos import Actividad, Recurso
from .planificacion import Asignacion, Planificacion
from .reglas import MotorReglas
from .paralelismo.comparador_paralelo import obtener_maximo_procesos
from .persistencia.ejecuciones import registrar_planificador

POBLACION_POR_DEFECTO = 30
GENERACIONES_POR_DEFECTO = 40
PROB_CRUCE_POR_DEFECTO = 0.9
PROB_MUTACION_POR_DEFECTO = 0.15
ELITISMO_POR_DEFECTO = 1
TAMANO_TORNEO_POR_DEFECTO = 2
PACIENCIA_POR_DEFECTO = 10
PROCESOS_POR_DEFECTO = 1

# Aptitud = pendientes*1e15 + violaciones*1e12 + retraso_horas*1e6 + costo.
PESO_PENDIENTE = 1e15
PESO_VIOLACION = 1e12
PESO_RETRASO_HORA = 1e6

Orden = Tuple[str, ...]
Evaluacion = Tuple[float, Planificacion]

_RECURSOS_PROCESO: Optional[Recursos] = None
_ACTIVIDADES_PROCESO: Optional[Actividades] = None
_ID_PLAN_PROCESO = "GENETICO"


def _decodificar_orden(
    orden: Sequence[str],
    recursos: Recursos,
    actividades: Actividades,
    id_planificacion: str,
) -> Planificacion:
    """Convierte una permutación en un plan, respetando dependencias pendientes."""
    activos = sorted((r for r in recursos.values() if r.activo),
                     key=lambda r: (r.costo_hora, r.id))
    pendientes = {a.id: a for a in actividades.values() if a.estado == "pendiente"}
    posiciones = {actividad_id: indice for indice, actividad_id in enumerate(orden)}
    restantes = sorted(pendientes.values(),
                       key=lambda a: (posiciones.get(a.id, len(posiciones)), a.id))
    orden_decodificado: List[Actividad] = []
    ordenados = set()

    while restantes:
        siguiente = next(
            (actividad for actividad in restantes
             if all(dependencia not in pendientes or dependencia in ordenados
                    for dependencia in actividad.dependencias)),
            None,
        )
        if siguiente is None:
            break
        orden_decodificado.append(siguiente)
        ordenados.add(siguiente.id)
        restantes.remove(siguiente)

    asignador = AlgoritmoGreedy()
    asignadas: Dict[str, Asignacion] = {}
    motivos: Dict[str, str] = {}
    for actividad in orden_decodificado:
        resultado = asignador.asignar(actividad, activos, asignadas, actividades)
        if isinstance(resultado, Asignacion):
            asignadas[actividad.id] = resultado
        else:
            motivos[actividad.id] = resultado

    for actividad in restantes:
        motivos[actividad.id] = "Sus dependencias forman un ciclo"

    return Planificacion(id_planificacion, tuple(asignadas.values()),
                         AlgoritmoGenetico.nombre, motivos)


def _evaluar_cromosoma(
    orden: Orden,
    recursos: Recursos,
    actividades: Actividades,
    id_planificacion: str = "GENETICO",
) -> Evaluacion:
    """Evalúa un cromosoma con el motor real de reglas."""
    plan = _decodificar_orden(orden, recursos, actividades, id_planificacion)
    informe = MotorReglas().validar(plan, recursos, actividades)
    costo = sum(costo_asignacion(asignacion, recursos) for asignacion in plan.asignaciones)
    aptitud = (
        len(plan.pendientes) * PESO_PENDIENTE
        + len(informe.incidencias) * PESO_VIOLACION
        + informe.retraso_total_horas * PESO_RETRASO_HORA
        + costo
    )
    return float(aptitud), plan


def _inicializar_proceso(
    recursos: Recursos,
    actividades: Actividades,
    id_planificacion: str,
) -> None:
    global _RECURSOS_PROCESO, _ACTIVIDADES_PROCESO, _ID_PLAN_PROCESO
    _RECURSOS_PROCESO = recursos
    _ACTIVIDADES_PROCESO = actividades
    _ID_PLAN_PROCESO = id_planificacion


def _evaluar_cromosoma_en_proceso(orden: Orden) -> Evaluacion:
    if _RECURSOS_PROCESO is None or _ACTIVIDADES_PROCESO is None:
        raise RuntimeError("El proceso genético no recibió los datos del escenario.")
    return _evaluar_cromosoma(
        orden, _RECURSOS_PROCESO, _ACTIVIDADES_PROCESO, _ID_PLAN_PROCESO)


def medir_evaluacion_fitness(recursos: Recursos, actividades: Actividades) -> float:
    """Mide una evaluación base para estimar la duración desde el menú."""
    pendientes = [a for a in actividades.values() if a.estado == "pendiente"]
    orden, _ = ordenar(pendientes)
    inicio = time.perf_counter()
    _evaluar_cromosoma(tuple(a.id for a in orden), recursos, actividades)
    return time.perf_counter() - inicio


class AlgoritmoGenetico(Planificador):
    """Permuta IDs pendientes y decodifica el orden respetando dependencias.

    La asignación reutiliza AlgoritmoGreedy.asignar, incluidas habilidades,
    disponibilidad y capacidad. La búsqueda termina por generaciones o paciencia.
    """

    nombre = "Algoritmo genético"

    def __init__(
        self,
        poblacion: int = POBLACION_POR_DEFECTO,
        generaciones: int = GENERACIONES_POR_DEFECTO,
        prob_cruce: float = PROB_CRUCE_POR_DEFECTO,
        prob_mutacion: float = PROB_MUTACION_POR_DEFECTO,
        elitismo: int = ELITISMO_POR_DEFECTO,
        tamano_torneo: int = TAMANO_TORNEO_POR_DEFECTO,
        paciencia: int = PACIENCIA_POR_DEFECTO,
        procesos: int = PROCESOS_POR_DEFECTO,
        semilla: Optional[int] = None,
    ) -> None:
        self._validar_parametros(poblacion, generaciones, prob_cruce, prob_mutacion,
                                 elitismo, tamano_torneo, paciencia, procesos, semilla)
        self.poblacion = poblacion
        self.generaciones = generaciones
        self.prob_cruce = prob_cruce
        self.prob_mutacion = prob_mutacion
        self.elitismo = elitismo
        self.tamano_torneo = tamano_torneo
        self.paciencia = paciencia
        self.procesos = procesos
        self.semilla = semilla
        self.aptitud = float("inf")
        self.historial_aptitud: List[float] = []
        self.generaciones_ejecutadas = 0
        self.semilla_usada: Optional[int] = None

    @staticmethod
    def _validar_parametros(
        poblacion: int,
        generaciones: int,
        prob_cruce: float,
        prob_mutacion: float,
        elitismo: int,
        tamano_torneo: int,
        paciencia: int,
        procesos: int,
        semilla: Optional[int],
    ) -> None:
        if isinstance(poblacion, bool) or not isinstance(poblacion, int) or poblacion < 2:
            raise ValueError("La población debe ser un entero mayor o igual a 2.")
        if isinstance(generaciones, bool) or not isinstance(generaciones, int) or generaciones < 1:
            raise ValueError("Las generaciones deben ser un entero mayor o igual a 1.")
        for nombre, valor in (("probabilidad de cruce", prob_cruce),
                              ("probabilidad de mutación", prob_mutacion)):
            if (isinstance(valor, bool) or not isinstance(valor, (int, float))
                    or not 0 <= valor <= 1):
                raise ValueError(f"La {nombre} debe estar entre 0 y 1.")
        if isinstance(elitismo, bool) or not isinstance(elitismo, int) \
                or not 0 <= elitismo < poblacion:
            raise ValueError("El elitismo debe ser un entero entre 0 y población - 1.")
        if (isinstance(tamano_torneo, bool) or not isinstance(tamano_torneo, int)
                or not 1 <= tamano_torneo <= poblacion):
            raise ValueError("El tamaño del torneo debe estar entre 1 y población.")
        if isinstance(paciencia, bool) or not isinstance(paciencia, int) or paciencia < 0:
            raise ValueError("La paciencia debe ser un entero mayor o igual a 0.")
        maximo = obtener_maximo_procesos()
        if isinstance(procesos, bool) or not isinstance(procesos, int) \
                or not 1 <= procesos <= maximo:
            raise ValueError(f"Los procesos deben ser un entero entre 1 y {maximo}.")
        if semilla is not None and (isinstance(semilla, bool) or not isinstance(semilla, int)):
            raise ValueError("La semilla debe ser un número entero o None.")

    @staticmethod
    def cruzar(orden_a: Orden, orden_b: Orden, generador: random.Random) -> Orden:
        """Cruce OX: conserva una subsecuencia y completa el orden sin duplicados."""
        if len(orden_a) < 2:
            return tuple(orden_a)
        inicio, fin = sorted(generador.sample(range(len(orden_a)), 2))
        segmento = orden_a[inicio:fin + 1]
        resto = [gen for gen in orden_b if gen not in segmento]
        return tuple(resto[:inicio] + list(segmento) + resto[inicio:])

    @staticmethod
    def mutar(orden: Orden, generador: random.Random) -> Orden:
        """Intercambia dos posiciones y conserva la permutación."""
        mutable = list(orden)
        if len(mutable) > 1:
            primero, segundo = generador.sample(range(len(mutable)), 2)
            mutable[primero], mutable[segundo] = mutable[segundo], mutable[primero]
        return tuple(mutable)

    def _seleccionar(self, poblacion: List[Orden], aptitudes: List[float],
                     generador: random.Random) -> Orden:
        candidatos = generador.sample(range(len(poblacion)), self.tamano_torneo)
        ganador = min(candidatos, key=lambda indice: (aptitudes[indice], indice))
        return poblacion[ganador]

    def _nueva_poblacion(
        self,
        poblacion: List[Orden],
        aptitudes: List[float],
        generador: random.Random,
    ) -> List[Orden]:
        mejores = sorted(range(len(poblacion)), key=lambda i: (aptitudes[i], i))
        siguiente = [poblacion[i] for i in mejores[:self.elitismo]]
        while len(siguiente) < self.poblacion:
            padre_a = self._seleccionar(poblacion, aptitudes, generador)
            padre_b = self._seleccionar(poblacion, aptitudes, generador)
            hijo = (self.cruzar(padre_a, padre_b, generador)
                    if generador.random() < self.prob_cruce else tuple(padre_a))
            if generador.random() < self.prob_mutacion:
                hijo = self.mutar(hijo, generador)
            siguiente.append(hijo)
        return siguiente

    def planificar(
        self,
        recursos: Recursos,
        actividades: Actividades,
        id_planificacion: str = "P001",
    ) -> Planificacion:
        activos = any(recurso.activo for recurso in recursos.values())
        pendientes = [actividad for actividad in actividades.values()
                      if actividad.estado == "pendiente"]
        if not activos or not pendientes:
            raise ValueError("Se necesitan recursos activos y actividades pendientes")

        semilla = self.semilla if self.semilla is not None else secrets.randbits(64)
        self.semilla_usada = semilla
        generador = random.Random(semilla)
        orden_base, bloqueadas = ordenar(pendientes)
        individuo_base = tuple(actividad.id for actividad in orden_base + bloqueadas)
        poblacion: List[Orden] = [individuo_base]
        while len(poblacion) < self.poblacion:
            individuo = list(individuo_base)
            generador.shuffle(individuo)
            poblacion.append(tuple(individuo))

        mejor_plan: Optional[Planificacion] = None
        mejor_aptitud = float("inf")
        sin_mejora = 0
        self.historial_aptitud = []
        self.generaciones_ejecutadas = 0

        def evaluar_secuencial(ordenes: List[Orden]) -> List[Evaluacion]:
            return [_evaluar_cromosoma(orden, recursos, actividades, id_planificacion)
                    for orden in ordenes]

        def recorrer(
            evaluador: Callable[[List[Orden]], List[Evaluacion]],
        ) -> Planificacion:
            nonlocal mejor_plan, mejor_aptitud, sin_mejora
            for numero_generacion in range(self.generaciones):
                resultados = evaluador(poblacion)
                aptitudes = [resultado[0] for resultado in resultados]
                indice_mejor = min(range(len(resultados)), key=lambda i: (aptitudes[i], i))
                aptitud_generacion, plan_generacion = resultados[indice_mejor]
                if aptitud_generacion < mejor_aptitud:
                    mejor_aptitud = aptitud_generacion
                    mejor_plan = plan_generacion
                    sin_mejora = 0
                else:
                    sin_mejora += 1

                self.aptitud = mejor_aptitud
                self.historial_aptitud.append(mejor_aptitud)
                self.generaciones_ejecutadas = numero_generacion + 1
                if self.paciencia and sin_mejora >= self.paciencia:
                    break
                if numero_generacion + 1 < self.generaciones:
                    poblacion[:] = self._nueva_poblacion(poblacion, aptitudes, generador)

            if mejor_plan is None:
                raise RuntimeError("El algoritmo genético no evaluó ningún individuo.")
            return mejor_plan

        if self.procesos == 1:
            plan = recorrer(evaluar_secuencial)
        else:
            with ProcessPoolExecutor(
                max_workers=self.procesos,
                initializer=_inicializar_proceso,
                initargs=(recursos, actividades, id_planificacion),
            ) as ejecutor:
                plan = recorrer(lambda ordenes: list(ejecutor.map(
                    _evaluar_cromosoma_en_proceso, ordenes)))

        return Planificacion(plan.id, plan.asignaciones, self.nombre, dict(plan.pendientes))


registrar_planificador(
    AlgoritmoGenetico.nombre,
    lambda parametros, semilla: AlgoritmoGenetico(**parametros, semilla=semilla),
)
