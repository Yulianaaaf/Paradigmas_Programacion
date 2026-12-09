
import time
from pathlib import Path
from typing import Optional

from .escenarios.escenario import Escenario, EscenarioInvalido, formatear_fecha, resumen_escenario
from .escenarios.generador import TAMANOS, generar_escenario
from .escenarios.validacion import exportar_escenario_json, importar_escenario_json
from .funciones import confirmar, pausar
from .menu_planificacion import cargar_datos_demo
from .persistencia.repositorio import ErrorPersistencia
from .sesion import sesion

CARPETA_EXPORTACIONES = Path(__file__).resolve().parent / "exportaciones"
SEMILLA_POR_DEFECTO = 2026
OPCIONES_TAMANO = {"1": "pequeno", "2": "mediano", "3": "grande"}
MAX_ERRORES_EN_PANTALLA = 15


def leer_semilla() -> int:
    while True:
        texto = input(f"Semilla (Enter = {SEMILLA_POR_DEFECTO}): ").strip()
        if not texto:
            return SEMILLA_POR_DEFECTO
        try:
            return int(texto)
        except ValueError:
            print("Error: la semilla debe ser un número entero.")


def leer_tamano() -> Optional[str]:
    print("\nTamaño del escenario:")
    for opcion, clave in OPCIONES_TAMANO.items():
        datos = TAMANOS[clave]
        print(f"{opcion}. {datos['nombre']} ({datos['actividades']} actividades / "
              f"{datos['recursos']} recursos)")
    opcion = input("Elegí el tamaño (0 = cancelar): ").strip()
    if opcion not in OPCIONES_TAMANO:
        if opcion != "0":
            print("Opción inválida.")
        return None
    return OPCIONES_TAMANO[opcion]


def confirmar_reemplazo() -> bool:
    """Pide confirmación si ya hay datos en memoria."""
    if not sesion.hay_datos():
        return True
    print("\nAtención: los recursos, actividades y planificaciones en memoria se reemplazarán.")
    sin_guardar = sesion.ejecuciones_sin_guardar()
    if sin_guardar:
        print(f"Las ejecuciones sin guardar ({', '.join(sin_guardar)}) no se pierden: "
              "se pueden guardar después en «Historial y persistencia».")
    return confirmar("¿Continuar?")


def mostrar_errores(error: EscenarioInvalido) -> None:
    print(f"\nNo se cargó el escenario: se encontraron {len(error.errores)} error(es).")
    for mensaje in error.errores[:MAX_ERRORES_EN_PANTALLA]:
        print(f"  - {mensaje}")
    if len(error.errores) > MAX_ERRORES_EN_PANTALLA:
        print(f"  ... y {len(error.errores) - MAX_ERRORES_EN_PANTALLA} más.")
    print("Los datos en memoria no se modificaron.")


def mostrar_resumen(escenario: Escenario) -> None:
    r = resumen_escenario(escenario)
    print(f"\nRESUMEN DEL ESCENARIO {r['id']} ({r['nombre']})")
    print("-" * 60)
    semilla = r["semilla"] if r["semilla"] is not None else "(no aplica)"
    print(f"Semilla: {semilla}")
    print(f"Horizonte: {formatear_fecha(r['horizonte_inicio'])} a {formatear_fecha(r['horizonte_fin'])}")
    print(f"\nRecursos: {r['recursos']} ({r['recursos_activos']} activos)")
    for tipo, cantidad in r["recursos_por_tipo"].items():
        print(f"  {tipo:<18}{cantidad:>5}")
    print(f"  Costo por hora: {r['costo_hora_minimo']:,.2f} a {r['costo_hora_maximo']:,.2f}")
    print(f"\nActividades: {r['actividades']}")
    for prioridad, cantidad in r["actividades_por_prioridad"].items():
        print(f"  {prioridad:<18}{cantidad:>5}")
    print(f"\nDependencias: {r['dependencias_totales']} en {r['actividades_con_dependencias']} "
          f"actividades (cadena más larga: {r['cadena_mas_larga']} actividades)")
    print(f"Actividades con recursos compatibles suficientes: "
          f"{r['actividades_con_recursos_suficientes']}")
    print(f"Actividades sin recursos compatibles suficientes: "
          f"{r['actividades_sin_recursos_suficientes']}")


def generar() -> None:
    clave = leer_tamano()
    if clave is None:
        return
    semilla = leer_semilla()
    if not confirmar_reemplazo():
        print("Operación cancelada. No se modificaron los datos.")
        return

    datos = TAMANOS[clave]
    print(f"\nGenerando escenario {datos['nombre']} con semilla {semilla}...")
    inicio = time.perf_counter()
    escenario = generar_escenario(clave, semilla)
    sesion.cargar_escenario(escenario)
    segundos = time.perf_counter() - inicio
    print(f"Escenario {escenario.id} generado y cargado en {segundos:.2f} s "
          f"({len(escenario.recursos)} recursos, {len(escenario.actividades)} actividades).")
    mostrar_resumen(escenario)

    if confirmar("\n¿Guardar el escenario en el historial?"):
        guardar_actual()


def cargar_desde_historial() -> None:
    try:
        guardados = sesion.repositorio.listar_escenarios()
    except ErrorPersistencia as error:
        print(f"Error: {error}")
        return
    if not guardados:
        print("No hay escenarios guardados en el historial.")
        return

    print(f"\n{'ID':<28}{'Tamaño':<10}{'Semilla':>9}{'Recursos':>10}{'Actividades':>13}")
    print("-" * 70)
    for e in guardados:
        semilla = "-" if e["semilla"] is None else e["semilla"]
        print(f"{e['id']:<28}{e['tamano']:<10}{semilla:>9}{e['cantidad_recursos']:>10}"
              f"{e['cantidad_actividades']:>13}")

    texto = input("ID del escenario a cargar: ").strip()
    identificador = next((e["id"] for e in guardados if e["id"].upper() == texto.upper()), None)
    if identificador is None:
        print("No existe un escenario guardado con ese ID.")
        return
    try:
        escenario = sesion.repositorio.obtener_escenario(identificador)
    except ErrorPersistencia as error:
        print(f"Error: {error}")
        return
    if not confirmar_reemplazo():
        print("Operación cancelada. No se modificaron los datos.")
        return
    sesion.cargar_escenario(escenario)
    print(f"Escenario {escenario.descripcion_corta()} cargado.")


def cargar_desde_archivo() -> None:
    print(f"Los escenarios exportados se guardan en: {CARPETA_EXPORTACIONES}")
    ruta = input("Ruta del archivo JSON: ").strip().strip('"')
    if not ruta:
        print("Operación cancelada.")
        return
    try:
        escenario = importar_escenario_json(ruta)
    except EscenarioInvalido as error:
        mostrar_errores(error)
        return
    if not confirmar_reemplazo():
        print("Operación cancelada. No se modificaron los datos.")
        return
    sesion.cargar_escenario(escenario)
    print(f"Escenario {escenario.descripcion_corta()} validado y cargado.")
    mostrar_resumen(escenario)


def guardar_actual() -> None:
    if not sesion.hay_datos():
        print("No hay datos para guardar. Generá o cargá un escenario primero.")
        return
    try:
        escenario, nuevo = sesion.guardar_escenario_actual()
    except (ErrorPersistencia, ValueError) as error:
        print(f"Error: {error} El escenario no se guardó.")
        return
    if nuevo:
        print(f"Escenario {escenario.id} guardado en el historial ({sesion.repositorio.ruta}).")
    else:
        print(f"El escenario {escenario.id} ya estaba guardado con los mismos datos.")


def exportar_actual() -> None:
    if not sesion.hay_datos():
        print("No hay datos para exportar. Generá o cargá un escenario primero.")
        return
    escenario = sesion.escenario_de_los_datos_actuales()
    sugerida = CARPETA_EXPORTACIONES / f"{escenario.id}.json"
    ruta = Path(input(f"Archivo de destino (Enter = {sugerida}): ").strip().strip('"') or sugerida)
    if ruta.suffix.lower() != ".json":
        ruta = ruta.with_name(ruta.name + ".json")
    try:
        destino = exportar_escenario_json(escenario, ruta)
    except OSError as error:
        print(f"Error: no se pudo escribir el archivo ({error}).")
        return
    print(f"Escenario {escenario.id} exportado a {destino}")


def ver_resumen() -> None:
    if not sesion.hay_datos():
        print("No hay un escenario cargado. Generá o cargá uno primero.")
        return
    mostrar_resumen(sesion.escenario_de_los_datos_actuales())


def menu_escenarios() -> None:
    opciones = {
        "1": generar,
        "2": cargar_desde_historial,
        "3": cargar_desde_archivo,
        "4": guardar_actual,
        "5": exportar_actual,
        "6": ver_resumen,
        "7": cargar_datos_demo,
    }
    while True:
        print("\n========== RF-08: ESCENARIOS ==========")
        print(f"Escenario actual: {sesion.descripcion_escenario()}")
        print("1. Generar escenario (pequeño, mediano o grande, con semilla)")
        print("2. Cargar escenario guardado en el historial")
        print("3. Cargar escenario desde archivo JSON")
        print("4. Guardar escenario actual en el historial")
        print("5. Exportar escenario actual a JSON")
        print("6. Ver resumen")
        print("7. Agregar datos de demostración del equipo (incluye DEMO-ERR)")
        print("0. Volver al menú principal")

        opcion = input("Elegí una opción: ").strip()
        if opcion == "0":
            break
        accion = opciones.get(opcion)
        if accion is None:
            print("Opción inválida.")
        else:
            accion()
        pausar()
