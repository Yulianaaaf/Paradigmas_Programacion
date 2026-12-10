"""Interfaz de consola para RF-09 (comparación y experimento 3)."""

from typing import List, Optional, Tuple

from .comparacion import (
    CARPETA_EXPORTACIONES,
    PARAMETROS_GENETICO_POR_DEFECTO,
    comparar_ejecuciones,
    ejecutar_experimento,
)
from .funciones import confirmar
from .menu_historial import NOMBRES_METRICAS, texto_valor
from .paralelismo.comparador_paralelo import obtener_maximo_procesos
from .persistencia.ejecuciones import RegistroEjecucion
from .persistencia.repositorio import ErrorPersistencia
from .sesion import sesion


def _obtener_ejecuciones() -> Tuple[List[RegistroEjecucion], Optional[str]]:
    registros = {
        identificador: ejecucion.registro
        for identificador, ejecucion in sesion.ejecuciones.items()
    }
    error_historial = None
    try:
        for fila in sesion.repositorio.listar_ejecuciones():
            registros[fila["id"]] = sesion.repositorio.obtener_ejecucion(fila["id"])
    except ErrorPersistencia as error:
        error_historial = str(error)
    return sorted(registros.values(), key=lambda registro: (registro.fecha, registro.id)), \
        error_historial


def _seleccionar_registro(
    registros: List[RegistroEjecucion],
    etiqueta: str,
    sugerido: Optional[str],
) -> Optional[RegistroEjecucion]:
    texto_sugerido = f" (Enter = {sugerido})" if sugerido else ""
    valor = input(f"ID de ejecución {etiqueta}{texto_sugerido}: ").strip()
    if not valor and sugerido:
        valor = sugerido
    registro = next((item for item in registros if item.id.upper() == valor.upper()), None)
    if registro is None:
        print("No existe una ejecución con ese ID.")
    return registro


def _sugerir_par(registros: List[RegistroEjecucion]) -> Tuple[Optional[str], Optional[str]]:
    greedy = "Algoritmo inicial (greedy)"
    genetico = "Algoritmo genético"
    pares = [
        (a, b) for a in registros for b in registros
        if a.algoritmo == greedy and b.algoritmo == genetico
        and a.huella_escenario == b.huella_escenario
    ]
    if not pares:
        return None, None
    base, candidato = max(pares, key=lambda par: (par[0].fecha, par[1].fecha))
    return base.id, candidato.id


def _mostrar_comparacion(
    ejecucion_a: RegistroEjecucion,
    ejecucion_b: RegistroEjecucion,
) -> None:
    comparacion = comparar_ejecuciones(ejecucion_a, ejecucion_b)
    if not comparacion["comparables"]:
        print(f"No se pueden comparar: {comparacion['motivo']}")
        return

    print(f"\nA: {ejecucion_a.id} · {ejecucion_a.algoritmo} · {ejecucion_a.escenario_id}")
    print(f"B: {ejecucion_b.id} · {ejecucion_b.algoritmo} · {ejecucion_b.escenario_id}")
    filas = comparacion["filas"]
    ancho_a = max(15, *(len(texto_valor(fila["a"])) for fila in filas))
    ancho_b = max(15, *(len(texto_valor(fila["b"])) for fila in filas))
    ancho_diferencia = max(
        16, *(len(texto_valor(fila["diferencia_absoluta"])) for fila in filas))
    encabezado = (f"{'Métrica':<31} | {'A':>{ancho_a}} | {'B':>{ancho_b}} | "
                  f"{'Dif. absoluta':>{ancho_diferencia}} | {'Dif. %':>12} | Mejor")
    print("\n" + encabezado)
    print("-" * len(encabezado))
    for fila in filas:
        diferencia_pct = (f"{fila['diferencia_pct']:.2f}%"
                          if fila["diferencia_pct"] is not None else "-")
        print(f"{NOMBRES_METRICAS.get(fila['clave'], fila['metrica']):<31}"
              f" | {texto_valor(fila['a']):>{ancho_a}}"
              f" | {texto_valor(fila['b']):>{ancho_b}}"
              f" | {texto_valor(fila['diferencia_absoluta']):>{ancho_diferencia}}"
              f" | {diferencia_pct:>12} | {fila['mejor']}")

    print(f"\nVEREDICTO DE B RESPECTO A A: {comparacion['veredicto']}")
    diferencias = comparacion["diferencias_asignaciones"]
    print(f"Actividades con cambios de horario o recursos: {diferencias['total']}")
    if diferencias["actividades"]:
        print("IDs: " + ", ".join(diferencias["actividades"]))
        if diferencias["total"] > len(diferencias["actividades"]):
            print(f"... y {diferencias['total'] - len(diferencias['actividades'])} más.")
    print("\n" + comparacion["interpretacion"])


def comparar_dos_ejecuciones() -> None:
    registros, error_historial = _obtener_ejecuciones()
    if error_historial:
        print(f"Error: no se pudo leer el historial: {error_historial}")
    if len(registros) < 2:
        print("Se necesitan al menos dos ejecuciones; ejecute el algoritmo inicial "
              "(opción 5) y el genético (opción 6).")
        return

    print("\nEJECUCIONES DISPONIBLES")
    print(f"{'ID':<9}{'Algoritmo':<30}{'Escenario':<24}Factibilidad")
    print("-" * 82)
    for registro in registros:
        print(f"{registro.id:<9}{registro.algoritmo[:29]:<30}"
              f"{registro.escenario_id[:23]:<24}{registro.estado}")

    sugerido_a, sugerido_b = _sugerir_par(registros)
    ejecucion_a = _seleccionar_registro(registros, "A (base)", sugerido_a)
    if ejecucion_a is None:
        return
    ejecucion_b = _seleccionar_registro(registros, "B (candidato)", sugerido_b)
    if ejecucion_b is None:
        return
    if ejecucion_a.id == ejecucion_b.id:
        print("Error: seleccione dos ejecuciones distintas.")
        return
    _mostrar_comparacion(ejecucion_a, ejecucion_b)


def _leer_entero(mensaje: str, defecto: int, minimo: Optional[int],
                 maximo: Optional[int] = None) -> int:
    while True:
        texto = input(f"{mensaje} (Enter = {defecto}): ").strip()
        if not texto:
            return defecto
        try:
            valor = int(texto)
            if ((minimo is not None and valor < minimo)
                    or (maximo is not None and valor > maximo)):
                print("Error: el valor está fuera del rango permitido.")
                continue
            return valor
        except ValueError:
            print("Error: ingresá un número entero válido.")


def _leer_decimal(mensaje: str, defecto: float) -> float:
    while True:
        texto = input(f"{mensaje} (Enter = {defecto}): ").strip().replace(",", ".")
        if not texto:
            return defecto
        try:
            valor = float(texto)
            if not 0 <= valor <= 1:
                print("Error: el valor debe estar entre 0 y 1.")
                continue
            return valor
        except ValueError:
            print("Error: ingresá un número válido.")


def _leer_tamanos() -> Tuple[str, ...]:
    while True:
        texto = input("Tamaños separados por coma (Enter = pequeno): ").strip().lower()
        if not texto:
            return ("pequeno",)
        nombres = {"1": "pequeno", "2": "mediano", "3": "grande"}
        tamanos = tuple(nombres.get(valor.strip(), valor.strip())
                        for valor in texto.split(",") if valor.strip())
        if tamanos and all(tamano in ("pequeno", "mediano", "grande") for tamano in tamanos):
            return tuple(dict.fromkeys(tamanos))
        print("Error: usá pequeno, mediano o grande (también se acepta 1, 2 o 3).")


def _ejecutar_experimento_menu() -> None:
    tamanos = _leer_tamanos()
    parametros_defecto = PARAMETROS_GENETICO_POR_DEFECTO
    poblacion = _leer_entero("Población", parametros_defecto["poblacion"], 2)
    generaciones = _leer_entero("Generaciones", parametros_defecto["generaciones"], 1)
    prob_cruce = _leer_decimal("Probabilidad de cruce", parametros_defecto["prob_cruce"])
    prob_mutacion = _leer_decimal(
        "Probabilidad de mutación", parametros_defecto["prob_mutacion"])
    elitismo = _leer_entero("Elitismo", min(parametros_defecto["elitismo"], poblacion - 1),
                            0, poblacion - 1)
    paciencia = _leer_entero("Paciencia (0 = desactivada)",
                             parametros_defecto["paciencia"], 0)
    procesos = _leer_entero(
        "Procesos", parametros_defecto["procesos"], 1, obtener_maximo_procesos())
    repeticiones = _leer_entero("Repeticiones", 5, 1)
    semilla_escenario = _leer_entero("Semilla del escenario", 2026, None)
    semilla_base = _leer_entero("Semilla base del genético", 2026, None)
    parametros = {
        "poblacion": poblacion,
        "generaciones": generaciones,
        "prob_cruce": prob_cruce,
        "prob_mutacion": prob_mutacion,
        "elitismo": elitismo,
        "tamano_torneo": min(parametros_defecto["tamano_torneo"], poblacion),
        "paciencia": paciencia,
        "procesos": procesos,
    }
    if "grande" in tamanos:
        print("Advertencia: el escenario grande (500 actividades) puede tardar varios minutos.")
        if not confirmar("¿Continuar con el experimento?"):
            return

    print("\nParámetros del experimento")
    print(f"Población: {poblacion} · Generaciones: {generaciones} · "
          f"Cruce: {prob_cruce} · Mutación: {prob_mutacion}")
    print(f"Paciencia: {paciencia} · Semilla base: {semilla_base} · "
          f"Repeticiones: {repeticiones}")
    try:
        resultados = ejecutar_experimento(
            tamanos=tamanos,
            semilla_escenario=semilla_escenario,
            repeticiones=repeticiones,
            parametros_genetico=parametros,
            semilla_base=semilla_base,
            carpeta_exportacion=CARPETA_EXPORTACIONES,
        )
    except (OSError, ValueError) as error:
        print(f"Error: no se completó el experimento: {error}")
        return

    for tamano, escenario in resultados["escenarios"].items():
        base = escenario["greedy"]
        genetico = escenario["genetico"]
        mediana = escenario["genetico_mediana"]
        print(f"\nESCENARIO {tamano.upper()} · {escenario['escenario_id']}")
        print(f"{'Métrica':<25}{'Algoritmo inicial':>22}{'Genético':>20}{'Diferencia':>18}")
        print("-" * 85)
        filas = (
            ("Costo total", base["costo_total"], mediana["costo_total"],
             mediana["costo_total"] - base["costo_total"]),
            ("Asignadas", base["asignadas"], genetico["asignadas"],
             genetico["asignadas"] - base["asignadas"]),
            ("Pendientes", base["pendientes"], genetico["pendientes"],
             genetico["pendientes"] - base["pendientes"]),
            ("Retraso total (h)", base["retraso_total_horas"],
             genetico["retraso_total_horas"],
             genetico["retraso_total_horas"] - base["retraso_total_horas"]),
            ("Factibilidad", base["factible"], genetico["factible"], ""),
            ("Tiempo (s)", base["tiempo_segundos"], mediana["tiempo_segundos"],
             mediana["tiempo_segundos"] - base["tiempo_segundos"]),
        )
        for nombre, inicial, algoritmo_genetico, diferencia in filas:
            print(f"{nombre:<25}{texto_valor(inicial):>22}"
                  f"{texto_valor(algoritmo_genetico):>20}"
                  f"{texto_valor(diferencia) if diferencia != '' else '-':>18}")
        print(f"Veredicto del genético: {escenario['veredicto']}. "
              f"Mejor corrida: semilla {escenario['semilla_mejor']}; "
              f"mediana de costo {mediana['costo_total']:,.2f}.")

    print("\nArchivos exportados:")
    for ruta in resultados["archivos_exportados"]:
        print(f"- {ruta}")


def menu_comparar_resultados() -> None:
    while True:
        print("\n========== RF-09: COMPARACIÓN DE RESULTADOS ==========")
        print("1. Comparar dos ejecuciones")
        print("2. Experimento 3: algoritmo inicial vs. genético")
        print("0. Volver al menú principal")
        opcion = input("Elegí una opción: ").strip()
        if opcion == "0":
            return
        if opcion == "1":
            comparar_dos_ejecuciones()
        elif opcion == "2":
            _ejecutar_experimento_menu()
        else:
            print("Opción inválida.")
