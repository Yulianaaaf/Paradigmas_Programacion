
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Mapping, Optional

from ..modelos import Actividad, PRIORIDADES, Recurso, TIPOS_RECURSO
from ..persistencia.serializacion import datos_a_dict, huella
from ..reglas import habilidades


class EscenarioInvalido(ValueError):
    

    def __init__(self, errores: List[str]) -> None:
        self.errores = list(errores)
        super().__init__(f"El escenario tiene {len(self.errores)} error(es)")


@dataclass(frozen=True)
class Escenario:
    id: str
    nombre: str
    tamano: str                   
    semilla: Optional[int]
    configuracion: Dict[str, Any] = field(default_factory=dict)
    recursos: Dict[str, Recurso] = field(default_factory=dict)
    actividades: Dict[str, Actividad] = field(default_factory=dict)

    @property
    def huella(self) -> str:
        return huella(datos_a_dict(self.recursos, self.actividades))

    def descripcion_corta(self) -> str:
        semilla = f", semilla {self.semilla}" if self.semilla is not None else ""
        return (f"{self.id} ({self.nombre}{semilla}): {len(self.recursos)} recursos, "
                f"{len(self.actividades)} actividades")



def cadena_mas_larga(actividades: Mapping[str, Actividad]) -> int:
    """Cantidad de actividades en la cadena de dependencias más larga.

    Se calcula sin recursión (orden topológico), así no falla con cadenas
    largas. Supone que no hay ciclos (la validación ya los descarta)."""
    profundidad: Dict[str, int] = {}
    pendientes = sorted(actividades)
    while pendientes:
        siguientes = []
        for actividad_id in pendientes:
            deps = [d for d in actividades[actividad_id].dependencias if d in actividades]
            if all(d in profundidad for d in deps):
                profundidad[actividad_id] = 1 + max((profundidad[d] for d in deps), default=0)
            else:
                siguientes.append(actividad_id)
        if len(siguientes) == len(pendientes):
            break 
        pendientes = siguientes
    return max(profundidad.values(), default=0)


def recursos_compatibles(actividad: Actividad, recursos: Mapping[str, Recurso]) -> List[str]:
    requeridas = habilidades(actividad.habilidades)
    return sorted(r.id for r in recursos.values()
                  if r.activo and requeridas <= habilidades(r.habilidades))


def resumen_escenario(escenario: Escenario) -> Dict[str, Any]:
    recursos = escenario.recursos
    actividades = escenario.actividades
    tipos = Counter(r.tipo for r in recursos.values())
    prioridades = Counter(a.prioridad for a in actividades.values())
    costos = [r.costo_hora for r in recursos.values()]
    con_dependencias = [a for a in actividades.values() if a.dependencias]
    cubiertas = [a for a in actividades.values()
                 if len(recursos_compatibles(a, recursos)) >= a.cantidad_recursos]
    inicios = [a.fecha_inicio for a in actividades.values()]
    limites = [a.fecha_limite for a in actividades.values()]

    return {
        "id": escenario.id,
        "nombre": escenario.nombre,
        "semilla": escenario.semilla,
        "recursos": len(recursos),
        "recursos_activos": sum(1 for r in recursos.values() if r.activo),
        "recursos_por_tipo": {t: tipos.get(t, 0) for t in TIPOS_RECURSO},
        "costo_hora_minimo": min(costos, default=0.0),
        "costo_hora_maximo": max(costos, default=0.0),
        "actividades": len(actividades),
        "actividades_por_prioridad": {p: prioridades.get(p, 0) for p in PRIORIDADES},
        "actividades_con_dependencias": len(con_dependencias),
        "dependencias_totales": sum(len(a.dependencias) for a in actividades.values()),
        "cadena_mas_larga": cadena_mas_larga(actividades),
        "actividades_con_recursos_suficientes": len(cubiertas),
        "actividades_sin_recursos_suficientes": len(actividades) - len(cubiertas),
        "horizonte_inicio": min(inicios, default=None),
        "horizonte_fin": max(limites, default=None),
        "configuracion": dict(escenario.configuracion),
    }


def formatear_fecha(valor: Optional[datetime]) -> str:
    return valor.strftime("%Y-%m-%d %H:%M") if valor else "-"
