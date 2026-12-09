import copy
import os
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple, Union

from .actividad import actividades
from .algoritmo_base import ResultadoEjecucion
from .escenarios.escenario import Escenario
from .persistencia.ejecuciones import RegistroEjecucion, crear_registro
from .persistencia.repositorio import ErrorPersistencia, RUTA_POR_DEFECTO, RepositorioSQLite
from .persistencia.serializacion import huella_datos
from .recursos import recursos


@dataclass(frozen=True)
class EjecucionSesion:
    registro: RegistroEjecucion
    escenario: Escenario          
    guardada: bool = False


class Sesion:

    def __init__(self, ruta_bd: Union[str, Path] = RUTA_POR_DEFECTO) -> None:
        self.ruta_bd = Path(ruta_bd)
        self.escenario_actual: Optional[Escenario] = None
        self.ejecuciones: Dict[str, EjecucionSesion] = {}
        self._repositorio: Optional[RepositorioSQLite] = None


    @property
    def repositorio(self) -> RepositorioSQLite:
        """Se abre la primera vez que se usa. Puede lanzar ArchivoCorrupto."""
        if self._repositorio is None:
            self._repositorio = RepositorioSQLite(self.ruta_bd)
        return self._repositorio

    def usar_base_de_datos(self, ruta: Union[str, Path]) -> None:
        self.ruta_bd = Path(ruta)
        self._repositorio = None


    def hay_datos(self) -> bool:
        return bool(recursos) or bool(actividades)

    def hay_escenario(self) -> bool:
        """Hay con qué planificar: al menos un recurso activo y una actividad pendiente."""
        return (any(r.activo for r in recursos.values())
                and any(a.estado == "pendiente" for a in actividades.values()))

    def cargar_escenario(self, escenario: Escenario) -> None:
        """Reemplaza los datos en memoria por los del escenario (copias, para que
        las ediciones de RF-01/RF-02 no modifiquen el escenario original)."""
        from .menu_planificacion import planificaciones  
        recursos.clear()
        recursos.update(copy.deepcopy(escenario.recursos))
        actividades.clear()
        actividades.update(copy.deepcopy(escenario.actividades))
        planificaciones.clear()  
        self.escenario_actual = escenario

    def escenario_de_los_datos_actuales(self) -> Escenario:
        """Escenario con los datos que hay en memoria ahora mismo.

        Si coinciden con el escenario cargado, devuelve ese. Si se editaron con
        RF-01/RF-02 o se ingresaron a mano, crea uno nuevo cuyo ID sale de la
        huella de los datos (mismos datos -> mismo ID)."""
        huella = huella_datos(recursos, actividades)
        actual = self.escenario_actual
        if actual is not None and actual.huella == huella:
            return actual

        sufijo = huella[:6].upper()
        if actual is not None:
            identificador, nombre = f"{actual.id}-MOD-{sufijo}", f"Modificado de {actual.id}"
            configuracion: Dict[str, Any] = {"origen": "modificado", "base": actual.id}
        else:
            identificador, nombre = f"ESC-MAN-{sufijo}", "Datos ingresados manualmente"
            configuracion = {"origen": "manual"}
        return Escenario(identificador, nombre, "manual", None, configuracion,
                         copy.deepcopy(dict(recursos)), copy.deepcopy(dict(actividades)))

    def descripcion_escenario(self) -> str:
        if not self.hay_datos():
            return "ninguno"
        actual = self.escenario_actual
        if actual is not None and actual.huella == huella_datos(recursos, actividades):
            nombre = actual.id
        else:
            nombre = "datos en memoria (modificados o ingresados a mano)"
        return f"{nombre} · {len(recursos)} recursos · {len(actividades)} actividades"

    def guardar_escenario_actual(self) -> Tuple[Escenario, bool]:
        if not recursos or not actividades:
            raise ValueError("Se necesita al menos un recurso y una actividad para guardar.")
        escenario = self.escenario_de_los_datos_actuales()
        nuevo = self.repositorio.guardar_escenario(escenario)
        self.escenario_actual = escenario
        return escenario, nuevo


    def siguiente_id_ejecucion(self) -> str:
        """E001, E002, ... sin repetir los de esta sesión ni los ya guardados."""
        from .menu_planificacion import planificaciones

        usados = set(planificaciones) | set(self.ejecuciones)
        try:
            usados |= set(self.repositorio.ids_ejecuciones())
        except ErrorPersistencia:
            pass  
        numeros = [int(i[1:]) for i in usados if i[:1] == "E" and i[1:].isdigit()]
        return f"E{max(numeros, default=0) + 1:03d}"

    def registrar_resultado(self, resultado: ResultadoEjecucion, algoritmo: str,
                            parametros: Mapping[str, Any], semilla: Optional[int] = None,
                            aptitud: Optional[float] = None) -> RegistroEjecucion:
        """Lo llaman RF-04 y RF-05 después de ejecutar un algoritmo."""
        escenario = self.escenario_de_los_datos_actuales()
        registro = crear_registro(resultado.planificacion.id, datetime.now(), escenario,
                                  algoritmo, parametros, semilla, resultado, aptitud)
        self.ejecuciones[registro.id] = EjecucionSesion(registro, escenario)
        return registro

    def ejecuciones_sin_guardar(self) -> List[str]:
        return [i for i, e in self.ejecuciones.items() if not e.guardada]

    def guardar_ejecucion(self, id_ejecucion: str) -> RegistroEjecucion:
        ejecucion = self.ejecuciones.get(id_ejecucion)
        if ejecucion is None:
            raise ValueError(f"No hay una ejecución {id_ejecucion} en esta sesión.")
        if ejecucion.guardada:
            raise ValueError(f"La ejecución {id_ejecucion} ya está guardada en el historial.")
        self.repositorio.guardar_ejecucion(ejecucion.registro, ejecucion.escenario)
        self.ejecuciones[id_ejecucion] = replace(ejecucion, guardada=True)
        return ejecucion.registro

    def cargar_ejecucion_en_sesion(self, registro: RegistroEjecucion, escenario: Escenario) -> None:
        """Pone en memoria el escenario y la planificación de una ejecución guardada,
        para validarla (RF-03), analizarla (RF-06) o compararla (RF-09)."""
        from .menu_planificacion import planificaciones

        self.cargar_escenario(escenario)
        planificaciones[registro.planificacion.id] = registro.planificacion
        self.ejecuciones[registro.id] = EjecucionSesion(registro, escenario, guardada=True)


sesion = Sesion(os.environ.get("PLANIFICADOR_BD", RUTA_POR_DEFECTO))
