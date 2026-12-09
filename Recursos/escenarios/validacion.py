import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Union

from ..modelos import ESTADOS_ACTIVIDAD, PRIORIDADES, TIPOS_RECURSO
from ..persistencia.serializacion import (
    actividad_desde_dict,
    datos_a_dict,
    recurso_desde_dict,
)
from ..reglas import buscar_ciclo
from .escenario import Escenario, EscenarioInvalido

FORMATO = "escenario-sc250"
VERSION_FORMATO = 1

Ruta = Union[str, Path]



def escenario_a_dict(escenario: Escenario) -> Dict[str, Any]:
    datos = datos_a_dict(escenario.recursos, escenario.actividades)
    return {
        "formato": FORMATO,
        "version": VERSION_FORMATO,
        "escenario": {
            "id": escenario.id,
            "nombre": escenario.nombre,
            "tamano": escenario.tamano,
            "semilla": escenario.semilla,
            "configuracion": dict(escenario.configuracion),
        },
        "recursos": datos["recursos"],
        "actividades": datos["actividades"],
    }



def es_entero(valor: Any) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool)


def es_numero(valor: Any) -> bool:
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def es_lista_de_textos(valor: Any) -> bool:
    return isinstance(valor, list) and all(isinstance(x, str) and x.strip() for x in valor)


def leer_fecha(valor: Any) -> Optional[datetime]:
    if not isinstance(valor, str):
        return None
    try:
        return datetime.fromisoformat(valor)
    except ValueError:
        return None


CAMPOS_RECURSO = {
    "id": (lambda v: isinstance(v, str) and v.strip() != "", "debe ser un texto no vacío"),
    "nombre": (lambda v: isinstance(v, str) and v.strip() != "", "debe ser un texto no vacío"),
    "tipo": (lambda v: v in TIPOS_RECURSO, f"debe ser uno de: {', '.join(TIPOS_RECURSO)}"),
    "habilidades": (lambda v: es_lista_de_textos(v) and len(v) > 0,
                    "debe ser una lista no vacía de textos"),
    "capacidad": (lambda v: es_entero(v) and v >= 1, "debe ser un entero mayor o igual a 1"),
    "costo_hora": (lambda v: es_numero(v) and v >= 0, "debe ser un número mayor o igual a 0"),
    "disponibilidad_inicio": (lambda v: leer_fecha(v) is not None,
                              "debe ser una fecha AAAA-MM-DDTHH:MM"),
    "disponibilidad_fin": (lambda v: leer_fecha(v) is not None,
                           "debe ser una fecha AAAA-MM-DDTHH:MM"),
    "activo": (lambda v: isinstance(v, bool), "debe ser true o false"),
}

CAMPOS_ACTIVIDAD = {
    "id": (lambda v: isinstance(v, str) and v.strip() != "", "debe ser un texto no vacío"),
    "descripcion": (lambda v: isinstance(v, str) and v.strip() != "", "debe ser un texto no vacío"),
    "duracion": (lambda v: es_numero(v) and v > 0, "debe ser un número mayor que 0"),
    "prioridad": (lambda v: v in PRIORIDADES, f"debe ser una de: {', '.join(PRIORIDADES)}"),
    "fecha_inicio": (lambda v: leer_fecha(v) is not None, "debe ser una fecha AAAA-MM-DDTHH:MM"),
    "fecha_limite": (lambda v: leer_fecha(v) is not None, "debe ser una fecha AAAA-MM-DDTHH:MM"),
    "habilidades": (lambda v: es_lista_de_textos(v) and len(v) > 0,
                    "debe ser una lista no vacía de textos"),
    "cantidad_recursos": (lambda v: es_entero(v) and v >= 1, "debe ser un entero mayor o igual a 1"),
    "dependencias": (lambda v: es_lista_de_textos(v), "debe ser una lista de IDs"),
    "estado": (lambda v: v in ESTADOS_ACTIVIDAD, f"debe ser uno de: {', '.join(ESTADOS_ACTIVIDAD)}"),
}


def errores_de_campos(elemento: Any, campos: Mapping[str, Any], etiqueta: str) -> List[str]:
    if not isinstance(elemento, dict):
        return [f"{etiqueta}: debe ser un objeto JSON"]
    errores = [f"{etiqueta}: falta el campo '{c}'" for c in campos if c not in elemento]
    errores += [f"{etiqueta}: '{c}' {mensaje} (valor: {elemento[c]!r})"
                for c, (es_valido, mensaje) in campos.items()
                if c in elemento and not es_valido(elemento[c])]
    return errores


def etiqueta(tipo: str, posicion: int, elemento: Any) -> str:
    identificador = elemento.get("id") if isinstance(elemento, dict) else None
    return f"{tipo} #{posicion}" + (f" ({identificador})" if identificador else "")


def errores_de_ids(elementos: List[Any], tipo: str) -> List[str]:
    vistos, errores = set(), []
    for elemento in elementos:
        identificador = elemento.get("id") if isinstance(elemento, dict) else None
        if isinstance(identificador, str):
            if identificador in vistos:
                errores.append(f"{tipo} {identificador}: ID duplicado")
            vistos.add(identificador)
    return errores


def validar_recursos(recursos: List[Any]) -> List[str]:
    errores = errores_de_ids(recursos, "Recurso")
    for posicion, recurso in enumerate(recursos, start=1):
        nombre = etiqueta("Recurso", posicion, recurso)
        errores_campos = errores_de_campos(recurso, CAMPOS_RECURSO, nombre)
        errores += errores_campos
        if not errores_campos:
            inicio = leer_fecha(recurso["disponibilidad_inicio"])
            fin = leer_fecha(recurso["disponibilidad_fin"])
            if inicio >= fin:
                errores.append(f"{nombre}: el inicio de disponibilidad debe ser anterior al fin")
    return errores


def validar_actividades(actividades: List[Any]) -> List[str]:
    errores = errores_de_ids(actividades, "Actividad")
    ids = {a["id"] for a in actividades if isinstance(a, dict) and isinstance(a.get("id"), str)}
    grafo: Dict[str, List[str]] = {}

    for posicion, actividad in enumerate(actividades, start=1):
        nombre = etiqueta("Actividad", posicion, actividad)
        errores_campos = errores_de_campos(actividad, CAMPOS_ACTIVIDAD, nombre)
        errores += errores_campos
        if errores_campos:
            continue

        if leer_fecha(actividad["fecha_inicio"]) >= leer_fecha(actividad["fecha_limite"]):
            errores.append(f"{nombre}: la fecha de inicio debe ser anterior a la fecha límite")

        dependencias = actividad["dependencias"]
        if len(dependencias) != len(set(dependencias)):
            errores.append(f"{nombre}: tiene dependencias repetidas")
        for dependencia in dependencias:
            if dependencia == actividad["id"]:
                errores.append(f"{nombre}: no puede depender de sí misma")
            elif dependencia not in ids:
                errores.append(f"{nombre}: depende de {dependencia}, que no existe")
        grafo[actividad["id"]] = [d for d in dependencias if d in ids and d != actividad["id"]]

    revisados: set = set()
    for inicio in sorted(grafo):
        ciclo = buscar_ciclo(grafo, inicio, [], revisados)
        if ciclo:
            errores.append("Ciclo de dependencias: " + " -> ".join(ciclo))
            break
    return errores


def validar_dict_escenario(datos: Any) -> List[str]:
    """Devuelve la lista de errores (vacía si el escenario es válido)."""
    if not isinstance(datos, dict):
        return ["El contenido debe ser un objeto JSON con 'escenario', 'recursos' y 'actividades'"]

    errores = []
    if datos.get("formato") != FORMATO:
        errores.append(f"'formato' debe ser '{FORMATO}' (valor: {datos.get('formato')!r})")
    if datos.get("version") != VERSION_FORMATO:
        errores.append(f"'version' debe ser {VERSION_FORMATO} (valor: {datos.get('version')!r})")

    meta = datos.get("escenario")
    if not isinstance(meta, dict):
        errores.append("Falta el objeto 'escenario' con id, nombre, tamano, semilla y configuracion")
    else:
        if not (isinstance(meta.get("id"), str) and meta["id"].strip()):
            errores.append("escenario: 'id' debe ser un texto no vacío")
        if not isinstance(meta.get("nombre"), str):
            errores.append("escenario: 'nombre' debe ser un texto")
        if not isinstance(meta.get("tamano"), str):
            errores.append("escenario: 'tamano' debe ser un texto")
        if meta.get("semilla") is not None and not es_entero(meta.get("semilla")):
            errores.append("escenario: 'semilla' debe ser un entero o null")
        if not isinstance(meta.get("configuracion", {}), dict):
            errores.append("escenario: 'configuracion' debe ser un objeto")

    for clave, validar in (("recursos", validar_recursos), ("actividades", validar_actividades)):
        lista = datos.get(clave)
        if not isinstance(lista, list):
            errores.append(f"'{clave}' debe ser una lista")
        elif not lista:
            errores.append(f"'{clave}' no puede estar vacía")
        else:
            errores += validar(lista)
    return errores


def escenario_desde_dict(datos: Any) -> Escenario:
    errores = validar_dict_escenario(datos)
    if errores:
        raise EscenarioInvalido(errores)

    meta = datos["escenario"]
    recursos = [recurso_desde_dict(r) for r in datos["recursos"]]
    actividades = [actividad_desde_dict(a) for a in datos["actividades"]]
    return Escenario(
        id=meta["id"].strip(),
        nombre=meta["nombre"],
        tamano=meta["tamano"],
        semilla=meta.get("semilla"),
        configuracion=dict(meta.get("configuracion", {})),
        recursos={r.id: r for r in recursos},
        actividades={a.id: a for a in actividades},
    )



def escribir_json(ruta: Ruta, contenido: Any) -> Path:
    """Escritura atómica: primero a un archivo temporal y luego se reemplaza.
    Si algo falla a la mitad, el archivo anterior queda intacto."""
    destino = Path(ruta)
    destino.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporal = tempfile.mkstemp(dir=destino.parent, suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
            json.dump(contenido, archivo, ensure_ascii=False, indent=2)
        os.chmod(temporal, 0o644) 
        os.replace(temporal, destino)
    except BaseException:
        if os.path.exists(temporal):
            os.remove(temporal)
        raise
    return destino


def leer_json(ruta: Ruta) -> Any:
    """Lee un JSON. Si no existe o está dañado lanza EscenarioInvalido con el motivo."""
    origen = Path(ruta)
    if not origen.is_file():
        raise EscenarioInvalido([f"No existe el archivo: {origen}"])
    try:
        return json.loads(origen.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise EscenarioInvalido([
            f"El archivo no es un JSON válido (línea {error.lineno}, columna {error.colno}): {error.msg}"
        ]) from error
    except UnicodeDecodeError as error:
        raise EscenarioInvalido(["El archivo no está en UTF-8 o está dañado"]) from error


def exportar_escenario_json(escenario: Escenario, ruta: Ruta) -> Path:
    return escribir_json(ruta, escenario_a_dict(escenario))


def importar_escenario_json(ruta: Ruta) -> Escenario:
    return escenario_desde_dict(leer_json(ruta))
