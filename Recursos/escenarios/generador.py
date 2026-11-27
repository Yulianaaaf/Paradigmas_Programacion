import random
from datetime import datetime, timedelta
from typing import Any, Dict, List, Tuple

from ..modelos import Actividad, PRIORIDADES, Recurso
from .escenario import Escenario

VERSION_GENERADOR = 1

FECHA_BASE = datetime(2026, 10, 19, 8, 0)

TAMANOS: Dict[str, Dict[str, Any]] = {
    "pequeno": {"nombre": "Pequeño", "abreviatura": "PEQ", "actividades": 20, "recursos": 5, "dias": 3},
    "mediano": {"nombre": "Mediano", "abreviatura": "MED", "actividades": 100, "recursos": 20, "dias": 7},
    "grande": {"nombre": "Grande", "abreviatura": "GRA", "actividades": 500, "recursos": 50, "dias": 14},
}

HABILIDADES_POR_TIPO: Dict[str, List[str]] = {
    "humano": ["electricidad", "soldadura", "inspeccion", "plomeria", "redes", "pintura", "mecanica"],
    "equipo": ["izaje", "excavacion", "transporte"],
    "unidad operativa": ["transporte", "inspeccion", "redes", "seguridad"],
}

HABILIDADES_ESCASAS = ["buceo industrial", "alta tension", "certificacion nuclear"]

DESCRIPCIONES = {
    "electricidad": "Instalación eléctrica",
    "soldadura": "Soldadura de estructura",
    "inspeccion": "Inspección técnica",
    "plomeria": "Reparación de tubería",
    "redes": "Configuración de red",
    "pintura": "Pintura de superficie",
    "mecanica": "Mantenimiento mecánico",
    "izaje": "Izaje de equipo",
    "excavacion": "Excavación de zanja",
    "transporte": "Traslado de materiales",
    "seguridad": "Revisión de seguridad",
}

NOMBRES = ["Ana", "Luis", "Carlos", "María", "Sofía", "Diego", "Valeria", "Andrés",
           "Laura", "José", "Daniela", "Pablo", "Camila", "Jorge", "Paula", "Esteban"]
EQUIPOS = ["Grúa", "Montacargas", "Retroexcavadora", "Camión", "Plataforma elevadora"]

PESOS_TIPO = [("humano", 70), ("equipo", 20), ("unidad operativa", 10)]
PESOS_PRIORIDAD = [("baja", 25), ("media", 35), ("alta", 25), ("critica", 15)]
DURACIONES = [1, 2, 2, 3, 3, 4, 4, 5, 6, 8]         
HOLGURAS = [0, 2, 4, 8, 12, 24, 48, 72]              

PROB_INACTIVO = 0.05
PROB_COMPATIBLE = 0.85
PROB_DEPENDENCIA = 0.30
VENTANA_DEPENDENCIAS = 8   


def normalizar_tamano(tamano: str) -> str:
    clave = tamano.strip().lower().replace("ñ", "n")
    if clave not in TAMANOS:
        raise ValueError(f"Tamaño inválido: {tamano!r}. Use pequeno, mediano o grande.")
    return clave


def elegir_con_peso(generador: random.Random, opciones: List[Tuple[str, int]]) -> str:
    valores = [valor for valor, _ in opciones]
    pesos = [peso for _, peso in opciones]
    return generador.choices(valores, weights=pesos, k=1)[0]


def generar_recurso(numero: int, generador: random.Random, dias: int) -> Recurso:
    tipo = elegir_con_peso(generador, PESOS_TIPO)
    pool = HABILIDADES_POR_TIPO[tipo]
    cantidad_habilidades = generador.randint(1, min(3, len(pool)))
    habilidades_recurso = sorted(generador.sample(pool, cantidad_habilidades))

    if tipo == "humano":
        nombre = f"{generador.choice(NOMBRES)} ({habilidades_recurso[0]})"
        capacidad = 2 if generador.random() < 0.10 else 1
        costo = float(generador.randrange(3000, 9001, 500))
    elif tipo == "equipo":
        nombre = f"{generador.choice(EQUIPOS)} {numero:02d}"
        capacidad = generador.randint(1, 2)
        costo = float(generador.randrange(8000, 20001, 1000))
    else:
        nombre = f"Unidad operativa {numero:02d}"
        capacidad = generador.randint(2, 4)
        costo = float(generador.randrange(15000, 40001, 1000))

    if generador.random() < 0.15:
        dia = generador.randint(0, dias - 1)
        hora = generador.choice([8, 13])
        inicio = FECHA_BASE + timedelta(days=dia, hours=hora - 8)
        fin = inicio + timedelta(hours=4)
    else:
        dia_inicio = generador.randint(0, max(0, dias // 4))
        dia_fin = generador.randint(min(dias - 1, dia_inicio + max(1, dias // 2)), dias - 1)
        inicio = FECHA_BASE + timedelta(days=dia_inicio)
        fin = FECHA_BASE + timedelta(days=dia_fin, hours=10) 

    return Recurso(
        id=f"R{numero:03d}",
        nombre=nombre,
        tipo=tipo,
        habilidades=habilidades_recurso,
        capacidad=capacidad,
        costo_hora=costo,
        disponibilidad_inicio=inicio,
        disponibilidad_fin=fin,
        activo=generador.random() >= PROB_INACTIVO,
    )



def elegir_habilidades(generador: random.Random, recursos: List[Recurso],
                       forzar_incompatible: bool) -> List[str]:
    if not forzar_incompatible and generador.random() < PROB_COMPATIBLE:
        modelo = generador.choice(recursos)
        cantidad = 2 if len(modelo.habilidades) >= 2 and generador.random() < 0.3 else 1
        return sorted(generador.sample(modelo.habilidades, cantidad))

    if forzar_incompatible or generador.random() < 0.5:
        return [generador.choice(HABILIDADES_ESCASAS)]
    todas = sorted({h for pool in HABILIDADES_POR_TIPO.values() for h in pool})
    return sorted(generador.sample(todas, 2))


def elegir_dependencias(generador: random.Random, indice: int) -> List[str]:
    if indice == 0 or generador.random() >= PROB_DEPENDENCIA:
        return []
    anteriores = list(range(max(0, indice - VENTANA_DEPENDENCIAS), indice))
    cantidad = min(len(anteriores), generador.choice([1, 1, 2]))
    elegidas = sorted(generador.sample(anteriores, cantidad))
    return [f"A{i + 1:03d}" for i in elegidas]


def generar_actividad(indice: int, generador: random.Random, recursos: List[Recurso],
                      dias: int, prioridad: str, forzar_incompatible: bool) -> Actividad:
    habilidades_actividad = elegir_habilidades(generador, recursos, forzar_incompatible)
    duracion = float(generador.choice(DURACIONES))
    inicio = FECHA_BASE + timedelta(days=generador.randint(0, max(0, dias - 2)),
                                    hours=generador.randint(0, 6))
    limite = inicio + timedelta(hours=duracion + generador.choice(HOLGURAS))
    sorteo = generador.random()
    cantidad = 3 if sorteo < 0.05 else 2 if sorteo < 0.25 else 1
    descripcion = DESCRIPCIONES.get(habilidades_actividad[0], "Trabajo especializado")

    return Actividad(
        id=f"A{indice + 1:03d}",
        descripcion=f"{descripcion} {indice + 1}",
        duracion=duracion,
        prioridad=prioridad,
        fecha_inicio=inicio,
        fecha_limite=limite,
        habilidades=habilidades_actividad,
        cantidad_recursos=cantidad,
        dependencias=elegir_dependencias(generador, indice),
    )


def generar_prioridades(generador: random.Random, cantidad: int) -> List[str]:
    """Prioridades con pesos; si falta alguna de las cuatro, se fuerza."""
    prioridades = [elegir_con_peso(generador, PESOS_PRIORIDAD) for _ in range(cantidad)]
    faltantes = [p for p in PRIORIDADES if p not in prioridades]
    for posicion, prioridad in zip(generador.sample(range(cantidad), len(faltantes)), faltantes):
        prioridades[posicion] = prioridad
    return prioridades



def generar_escenario(tamano: str, semilla: int) -> Escenario:
    if isinstance(semilla, bool) or not isinstance(semilla, int):
        raise ValueError("La semilla debe ser un número entero.")

    clave = normalizar_tamano(tamano)
    config = TAMANOS[clave]
    generador = random.Random(semilla)

    recursos = [generar_recurso(n, generador, config["dias"])
                for n in range(1, config["recursos"] + 1)]
    activos = [r for r in recursos if r.activo] or recursos
    prioridades = generar_prioridades(generador, config["actividades"])

    ultima = config["actividades"] - 1
    actividades = [
        generar_actividad(i, generador, activos, config["dias"], prioridades[i],
                          forzar_incompatible=(i == ultima))
        for i in range(config["actividades"])
    ]

    configuracion = {
        "origen": "generado",
        "tamano": clave,
        "recursos": config["recursos"],
        "actividades": config["actividades"],
        "dias_horizonte": config["dias"],
        "fecha_base": FECHA_BASE.isoformat(timespec="minutes"),
        "semilla": semilla,
        "version_generador": VERSION_GENERADOR,
    }

    return Escenario(
        id=f"ESC-{config['abreviatura']}-{semilla}",
        nombre=config["nombre"],
        tamano=clave,
        semilla=semilla,
        configuracion=configuracion,
        recursos={r.id: r for r in recursos},
        actividades={a.id: a for a in actividades},
    )
