from pathlib import Path
from typing import Any, Dict, List, Optional

from .escenarios.escenario import formatear_fecha
from .funciones import confirmar, pausar
from .persistencia.ejecuciones import RegistroEjecucion, ejecutar_de_nuevo
from .persistencia.repositorio import ArchivoCorrupto, ErrorPersistencia, RepositorioSQLite
from .sesion import sesion

CARPETA_EXPORTACIONES = Path(__file__).resolve().parent / "exportaciones"
FILAS_SIN_PREGUNTAR = 25

NOMBRES_METRICAS = {
    "asignadas": "Actividades asignadas",
    "pendientes": "Actividades pendientes",
    "costo_total": "Costo total",
    "retraso_total_horas": "Retraso acumulado (h)",
    "actividades_retrasadas": "Actividades retrasadas",
    "recursos_usados": "Recursos utilizados",
    "utilizacion_promedio_pct": "Utilización promedio (%)",
    "violaciones": "Violaciones de reglas duras",
    "factible": "Factible",
    "tiempo_segundos": "Tiempo de cómputo (s)",
    "aptitud": "Aptitud (fitness)",
}

def texto_valor(valor: Any) -> str:
    if valor is None:
        return "-"
    if isinstance(valor, bool):
        return "Sí" if valor else "No"
    if isinstance(valor, float):
        return f"{valor:,.4f}" if abs(valor) < 1 else f"{valor:,.2f}"
    return str(valor)


def elegir_id(mensaje: str, disponibles: List[str], por_defecto: Optional[str] = None) -> Optional[str]:
    sufijo = f" (Enter = {por_defecto})" if por_defecto else ""
    texto = input(f"{mensaje}{sufijo}: ").strip()
    if not texto and por_defecto:
        return por_defecto
    elegido = next((i for i in disponibles if i.upper() == texto.upper()), None)
    if elegido is None:
        print("No existe un registro con ese ID.")
    return elegido


def mostrar_listas(repositorio: RepositorioSQLite) -> Dict[str, List[Dict[str, Any]]]:
    escenarios = repositorio.listar_escenarios()
    ejecuciones = repositorio.listar_ejecuciones()

    print(f"\nESCENARIOS GUARDADOS ({len(escenarios)})")
    if escenarios:
        print(f"{'ID':<28}{'Guardado':<21}{'Tamaño':<10}{'Semilla':>8}{'Rec.':>6}{'Act.':>6}")
        print("-" * 79)
        for e in escenarios:
            print(f"{e['id']:<28}{e['guardado_en'].replace('T', ' '):<21}{e['tamano']:<10}"
                  f"{texto_valor(e['semilla']):>8}{e['cantidad_recursos']:>6}"
                  f"{e['cantidad_actividades']:>6}")

    print(f"\nEJECUCIONES GUARDADAS ({len(ejecuciones)})")
    if ejecuciones:
        print(f"{'ID':<8}{'Fecha':<21}{'Algoritmo':<28}{'Semilla':>8}  {'Escenario':<22}Estado")
        print("-" * 99)
        for e in ejecuciones:
            print(f"{e['id']:<8}{e['fecha'].replace('T', ' '):<21}{e['algoritmo'][:27]:<28}"
                  f"{texto_valor(e['semilla']):>8}  {e['escenario_id'][:21]:<22}{e['estado']}")
    return {"escenarios": escenarios, "ejecuciones": ejecuciones}


def mostrar_registro(registro: RegistroEjecucion, preguntar: bool = True) -> None:
    """Muestra la ejecución exactamente como quedó guardada (no recalcula nada)."""
    plan = registro.planificacion
    print(f"\n========== EJECUCIÓN {registro.id} ==========")
    print(f"Fecha: {registro.fecha.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Algoritmo: {registro.algoritmo}")
    print(f"Semilla: {texto_valor(registro.semilla)}")
    parametros = ", ".join(f"{k} = {v}" for k, v in registro.parametros.items()) or "(ninguno)"
    print(f"Parámetros: {parametros}")
    print(f"Escenario: {registro.escenario_id} (huella {registro.huella_escenario[:12]})")

    asignaciones = sorted(plan.asignaciones, key=lambda a: (a.inicio, a.actividad_id))
    mostrar_todas = (len(asignaciones) <= FILAS_SIN_PREGUNTAR or not preguntar
                     or confirmar(f"¿Mostrar las {len(asignaciones)} asignaciones completas?"))
    limite = None if mostrar_todas else FILAS_SIN_PREGUNTAR
    visibles = asignaciones[:limite]
    print(f"\nASIGNACIONES ({len(asignaciones)})")
    print(f"{'Actividad':<11}{'Recursos':<22}{'Inicio':<18}{'Fin':<18}")
    print("-" * 69)
    for a in visibles:
        print(f"{a.actividad_id:<11}{', '.join(a.recursos_ids):<22}"
              f"{formatear_fecha(a.inicio):<18}{formatear_fecha(a.fin):<18}")
    if len(visibles) < len(asignaciones):
        print(f"... y {len(asignaciones) - len(visibles)} asignaciones más.")

    if plan.pendientes:
        pendientes = sorted(plan.pendientes.items())
        print(f"\nPENDIENTES ({len(pendientes)})")
        for actividad_id, motivo in pendientes[:limite]:
            print(f"- {actividad_id}: {motivo}")
        if len(pendientes[:limite]) < len(pendientes):
            print(f"... y {len(pendientes) - len(pendientes[:limite])} pendientes más.")

    print("\nMÉTRICAS")
    for clave, nombre in NOMBRES_METRICAS.items():
        print(f"  {nombre:<30}{texto_valor(registro.metricas.get(clave))}")

    diagnostico = registro.diagnostico
    print(f"\nDIAGNÓSTICO DE REGLAS: {diagnostico.estado}")
    por_regla = registro.metricas.get("violaciones_por_regla") or {}
    for codigo, cantidad in por_regla.items():
        print(f"  {codigo}: {cantidad} incidencia(s)")
    if diagnostico.retrasos:
        print(f"  Retrasos (penalización): {len(diagnostico.retrasos)} actividades, "
              f"{diagnostico.retraso_total_horas:,.2f} h en total")


def guardar_ejecucion() -> None:
    sin_guardar = sesion.ejecuciones_sin_guardar()
    if not sin_guardar:
        print("No hay ejecuciones nuevas en esta sesión. Ejecutá primero el algoritmo "
              "inicial (o el genético).")
        return
    print("\nEJECUCIONES DE ESTA SESIÓN SIN GUARDAR")
    for identificador in sin_guardar:
        registro = sesion.ejecuciones[identificador].registro
        print(f"- {identificador}: {registro.algoritmo} · {registro.estado} · "
              f"{registro.metricas['asignadas']} asignadas · costo {registro.metricas['costo_total']:,.2f}")
    identificador = elegir_id("ID de la ejecución a guardar", sin_guardar, sin_guardar[-1])
    if identificador is None:
        return
    print("Guardando...")
    try:
        registro = sesion.guardar_ejecucion(identificador)
    except (ErrorPersistencia, ValueError) as error:
        print(f"Error: {error} La ejecución no se guardó.")
        return
    print(f"Ejecución {registro.id} guardada en el historial (escenario {registro.escenario_id}).")


def ejecutar_otra_vez(repositorio: RepositorioSQLite, registro: RegistroEjecucion) -> None:
    print(f"\nEjecutando de nuevo {registro.id} con el mismo escenario, parámetros y semilla...")
    try:
        escenario = repositorio.obtener_escenario(registro.escenario_id)
        nuevo, diferencias = ejecutar_de_nuevo(registro, escenario)
    except (ErrorPersistencia, ValueError) as error:
        print(f"Error: {error}")
        return

    print(f"\n{'Métrica':<32}{'Guardada':>16}{'Nueva':>16}")
    print("-" * 64)
    for clave, nombre in NOMBRES_METRICAS.items():
        print(f"{nombre:<32}{texto_valor(registro.metricas.get(clave)):>16}"
              f"{texto_valor(nuevo.metricas.get(clave)):>16}")
    if diferencias:
        print("\nResultado: NO REPRODUCIBLE. Diferencias encontradas:")
        for diferencia in diferencias:
            print(f"  - {diferencia}")
    else:
        print("\nResultado: REPRODUCIBLE. Mismas asignaciones, pendientes y métricas "
              "(solo puede variar el tiempo de cómputo).")
    print("La nueva ejecución no se guardó; es solo para comparar.")


def cargar_en_sesion(repositorio: RepositorioSQLite, registro: RegistroEjecucion) -> None:
    try:
        escenario = repositorio.obtener_escenario(registro.escenario_id)
    except ErrorPersistencia as error:
        print(f"Error: {error}")
        return
    if sesion.hay_datos() and not confirmar(
            "Los datos en memoria se reemplazarán por los de esta ejecución. ¿Continuar?"):
        print("Operación cancelada.")
        return
    sesion.cargar_ejecucion_en_sesion(registro, escenario)
    print(f"Escenario {escenario.id} y planificación {registro.planificacion.id} cargados. "
          "Ya se pueden validar (RF-03), analizar (RF-06) o comparar (RF-09).")


def abrir_ejecucion(repositorio: RepositorioSQLite, ids: List[str]) -> None:
    if not ids:
        print("No hay ejecuciones guardadas.")
        return
    identificador = elegir_id("ID de la ejecución a abrir", ids)
    if identificador is None:
        return
    try:
        registro = repositorio.obtener_ejecucion(identificador)
    except ErrorPersistencia as error:
        print(f"Error: {error}")
        return
    mostrar_registro(registro)

    while True:
        print("\n1. Ejecutar de nuevo (comprobar reproducibilidad)")
        print("2. Cargar esta ejecución y su escenario en la sesión")
        print("0. Volver")
        opcion = input("Elegí una opción: ").strip()
        if opcion == "1":
            ejecutar_otra_vez(repositorio, registro)
        elif opcion == "2":
            cargar_en_sesion(repositorio, registro)
        elif opcion == "0":
            return
        else:
            print("Opción inválida.")


def exportar_ejecucion(repositorio: RepositorioSQLite, ids: List[str]) -> None:
    if not ids:
        print("No hay ejecuciones guardadas.")
        return
    identificador = elegir_id("ID de la ejecución a exportar", ids)
    if identificador is None:
        return
    sugerida = CARPETA_EXPORTACIONES / f"ejecucion_{identificador}.json"
    ruta = Path(input(f"Archivo de destino (Enter = {sugerida}): ").strip().strip('"') or sugerida)
    if ruta.suffix.lower() != ".json":
        ruta = ruta.with_name(ruta.name + ".json")
    try:
        destino = repositorio.exportar_ejecucion(identificador, ruta)
    except (ErrorPersistencia, OSError) as error:
        print(f"Error: {error}")
        return
    print(f"Ejecución {identificador} exportada (con su escenario) a {destino}")


def eliminar_ejecucion(repositorio: RepositorioSQLite, ids: List[str]) -> None:
    if not ids:
        print("No hay ejecuciones guardadas.")
        return
    identificador = elegir_id("ID de la ejecución a eliminar", ids)
    if identificador is None:
        return
    if not confirmar(f"¿Eliminar definitivamente la ejecución {identificador}?"):
        print("Operación cancelada.")
        return
    try:
        repositorio.eliminar_ejecucion(identificador)
    except ErrorPersistencia as error:
        print(f"Error: {error}")
        return
    print(f"Ejecución {identificador} eliminada del historial.")


def eliminar_escenario(repositorio: RepositorioSQLite, ids: List[str]) -> None:
    if not ids:
        print("No hay escenarios guardados.")
        return
    identificador = elegir_id("ID del escenario a eliminar", ids)
    if identificador is None:
        return
    if not confirmar(f"¿Eliminar definitivamente el escenario {identificador}?"):
        print("Operación cancelada.")
        return
    try:
        repositorio.eliminar_escenario(identificador)
    except ErrorPersistencia as error:
        print(f"Error: {error}")
        return
    print(f"Escenario {identificador} eliminado del historial.")


def menu_historial() -> None:
    try:
        repositorio = sesion.repositorio
    except ArchivoCorrupto as error:
        print(f"\nError: {error}")
        print("Podés renombrar o borrar ese archivo para empezar con un historial nuevo.")
        pausar()
        return

    while True:
        print("\n========== RF-10: HISTORIAL Y PERSISTENCIA ==========")
        print(f"Base de datos: {repositorio.ruta}")
        try:
            listas = mostrar_listas(repositorio)
        except ErrorPersistencia as error:
            print(f"\nError: {error}")
            pausar()
            return
        ids_ejecuciones = [e["id"] for e in listas["ejecuciones"]]
        ids_escenarios = [e["id"] for e in listas["escenarios"]]
        sin_guardar = sesion.ejecuciones_sin_guardar()

        print("\n1. Guardar ejecución de esta sesión"
              + (f" (sin guardar: {', '.join(sin_guardar)})" if sin_guardar else ""))
        print("2. Abrir ejecución")
        print("3. Exportar ejecución a JSON")
        print("4. Eliminar ejecución")
        print("5. Eliminar escenario")
        print("0. Volver al menú principal")

        opcion = input("Elegí una opción: ").strip()
        if opcion == "0":
            break
        if opcion == "1":
            guardar_ejecucion()
        elif opcion == "2":
            abrir_ejecucion(repositorio, ids_ejecuciones)
        elif opcion == "3":
            exportar_ejecucion(repositorio, ids_ejecuciones)
        elif opcion == "4":
            eliminar_ejecucion(repositorio, ids_ejecuciones)
        elif opcion == "5":
            eliminar_escenario(repositorio, ids_escenarios)
        else:
            print("Opción inválida.")
        pausar()
