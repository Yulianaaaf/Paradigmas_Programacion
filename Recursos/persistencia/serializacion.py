import hashlib
import json
from datetime import datetime
from typing import Any, Dict, List, Mapping

from ..modelos import Actividad, Recurso
from ..planificacion import Asignacion, Planificacion
from ..reglas import Incidencia, InformeValidacion, Retraso



def fecha_a_texto(valor: datetime) -> str:
    return valor.isoformat(timespec="minutes")


def texto_a_fecha(texto: str) -> datetime:
    return datetime.fromisoformat(texto)



def recurso_a_dict(recurso: Recurso) -> Dict[str, Any]:
    return {
        "id": recurso.id,
        "nombre": recurso.nombre,
        "tipo": recurso.tipo,
        "habilidades": list(recurso.habilidades),
        "capacidad": recurso.capacidad,
        "costo_hora": float(recurso.costo_hora),
        "disponibilidad_inicio": fecha_a_texto(recurso.disponibilidad_inicio),
        "disponibilidad_fin": fecha_a_texto(recurso.disponibilidad_fin),
        "activo": recurso.activo,
    }


def recurso_desde_dict(datos: Mapping[str, Any]) -> Recurso:
    """Construye el recurso sin validar reglas de negocio (eso lo hace validacion.py)."""
    return Recurso(
        id=datos["id"],
        nombre=datos["nombre"],
        tipo=datos["tipo"],
        habilidades=list(datos["habilidades"]),
        capacidad=datos["capacidad"],
        costo_hora=float(datos["costo_hora"]),
        disponibilidad_inicio=texto_a_fecha(datos["disponibilidad_inicio"]),
        disponibilidad_fin=texto_a_fecha(datos["disponibilidad_fin"]),
        activo=datos["activo"],
    )


def actividad_a_dict(actividad: Actividad) -> Dict[str, Any]:
    return {
        "id": actividad.id,
        "descripcion": actividad.descripcion,
        "duracion": float(actividad.duracion),
        "prioridad": actividad.prioridad,
        "fecha_inicio": fecha_a_texto(actividad.fecha_inicio),
        "fecha_limite": fecha_a_texto(actividad.fecha_limite),
        "habilidades": list(actividad.habilidades),
        "cantidad_recursos": actividad.cantidad_recursos,
        "dependencias": list(actividad.dependencias),
        "estado": actividad.estado,
    }


def actividad_desde_dict(datos: Mapping[str, Any]) -> Actividad:
    """Construye la actividad sin validar reglas de negocio (eso lo hace validacion.py)."""
    return Actividad(
        id=datos["id"],
        descripcion=datos["descripcion"],
        duracion=float(datos["duracion"]),
        prioridad=datos["prioridad"],
        fecha_inicio=texto_a_fecha(datos["fecha_inicio"]),
        fecha_limite=texto_a_fecha(datos["fecha_limite"]),
        habilidades=list(datos["habilidades"]),
        cantidad_recursos=datos["cantidad_recursos"],
        dependencias=list(datos["dependencias"]),
        estado=datos["estado"],
    )


def datos_a_dict(recursos: Mapping[str, Recurso],
                 actividades: Mapping[str, Actividad]) -> Dict[str, List[Dict[str, Any]]]:
    """Recursos y actividades ordenados por ID, para que el resultado no dependa
    del orden en que se agregaron."""
    return {
        "recursos": [recurso_a_dict(recursos[i]) for i in sorted(recursos)],
        "actividades": [actividad_a_dict(actividades[i]) for i in sorted(actividades)],
    }



def asignacion_a_dict(asignacion: Asignacion) -> Dict[str, Any]:
    return {
        "actividad_id": asignacion.actividad_id,
        "recursos_ids": list(asignacion.recursos_ids),
        "inicio": fecha_a_texto(asignacion.inicio),
        "fin": fecha_a_texto(asignacion.fin),
    }


def asignacion_desde_dict(datos: Mapping[str, Any]) -> Asignacion:
    return Asignacion(
        actividad_id=datos["actividad_id"],
        recursos_ids=tuple(datos["recursos_ids"]),
        inicio=texto_a_fecha(datos["inicio"]),
        fin=texto_a_fecha(datos["fin"]),
    )


def planificacion_a_dict(plan: Planificacion) -> Dict[str, Any]:
    return {
        "id": plan.id,
        "algoritmo": plan.algoritmo,
        "asignaciones": [asignacion_a_dict(a) for a in plan.asignaciones],
        "pendientes": {clave: plan.pendientes[clave] for clave in sorted(plan.pendientes)},
    }


def planificacion_desde_dict(datos: Mapping[str, Any]) -> Planificacion:
    return Planificacion(
        id=datos["id"],
        asignaciones=tuple(asignacion_desde_dict(a) for a in datos["asignaciones"]),
        algoritmo=datos["algoritmo"],
        pendientes=dict(datos["pendientes"]),
    )


def informe_a_dict(informe: InformeValidacion) -> Dict[str, Any]:
    return {
        "planificacion_id": informe.planificacion_id,
        "estado": informe.estado,
        "incidencias": [
            {
                "codigo": i.codigo,
                "descripcion": i.descripcion,
                "actividades": list(i.actividades),
                "recurso_id": i.recurso_id,
                "contexto": i.contexto,
            }
            for i in informe.incidencias
        ],
        "retrasos": [
            {
                "actividad_id": r.actividad_id,
                "fin": fecha_a_texto(r.fin),
                "fecha_limite": fecha_a_texto(r.fecha_limite),
                "horas": r.horas,
            }
            for r in informe.retrasos
        ],
    }


def informe_desde_dict(datos: Mapping[str, Any]) -> InformeValidacion:
    return InformeValidacion(
        planificacion_id=datos["planificacion_id"],
        incidencias=tuple(
            Incidencia(i["codigo"], i["descripcion"], tuple(i["actividades"]),
                       i["recurso_id"], i["contexto"])
            for i in datos["incidencias"]
        ),
        retrasos=tuple(
            Retraso(r["actividad_id"], texto_a_fecha(r["fin"]),
                    texto_a_fecha(r["fecha_limite"]), r["horas"])
            for r in datos["retrasos"]
        ),
    )



def json_canonico(datos: Any) -> str:
    """Mismo contenido -> mismo texto: claves ordenadas y sin espacios."""
    return json.dumps(datos, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def huella(datos: Any) -> str:
    """Huella SHA-256 del contenido. Dos escenarios con la misma huella tienen
    exactamente los mismos datos (sirve para saber si dos ejecuciones son comparables)."""
    return hashlib.sha256(json_canonico(datos).encode("utf-8")).hexdigest()


def huella_datos(recursos: Mapping[str, Recurso], actividades: Mapping[str, Actividad]) -> str:
    return huella(datos_a_dict(recursos, actividades))
