import importlib
from dataclasses import dataclass
from typing import Callable, List, Optional

from .actividad import menu_actividades
from .funciones import confirmar, pausar
from .menu_analisis import menu_analisis_funcional, menu_comparar_paralelo
from .menu_escenarios import menu_escenarios
from .menu_historial import menu_historial, mostrar_registro
from .menu_planificacion import ejecutar_algoritmo_inicial, validar_planificacion
from .persistencia.repositorio import ErrorPersistencia
from .recursos import menu_recursos
from .sesion import sesion

MENSAJE_SIN_ESCENARIO = "Debe cargar o generar un escenario"


@dataclass(frozen=True)
class OpcionMenu:
    clave: str
    texto: str
    accion: Callable[[], None]
    requiere_escenario: bool = False
    pausar_al_final: bool = False
    crea_ejecucion: bool = False


def modulo_de_companero(modulo: str, funcion: str, descripcion: str) -> Callable[[], None]:
        def accion() -> None:
        nombre_completo = f"{__package__}.{modulo}"
        try:
            menu = importlib.import_module(nombre_completo)
        except ModuleNotFoundError as error:
            if error.name != nombre_completo:
                raise
            print(f"\nOpción pendiente: {descripcion} todavía no forma parte del sistema "
                  f"(falta {modulo}.py con la función {funcion}()).")
            return
        getattr(menu, funcion)()

    return accion


def mostrar_ayuda() -> None:
    print("\nSECUENCIA DEMOSTRATIVA MÍNIMA (RF-11)")
    pasos = [
        ("Crear o cargar un escenario", "3. Escenarios"),
        ("Consultar recursos y actividades", "1. Recursos, 2. Actividades o 3 > Ver resumen"),
        ("Ejecutar el algoritmo inicial", "5. Algoritmo inicial"),
        ("Revisar asignaciones y restricciones", "4. Validar planificación"),
        ("Ejecutar el algoritmo genético", "6. Algoritmo genético"),
        ("Comparar resultados", "9. Comparación de resultados"),
        ("Prueba secuencial y paralela", "8. Procesamiento paralelo"),
        ("Guardar y recuperar una ejecución", "10. Historial y persistencia"),
    ]
    for numero, (paso, opcion) in enumerate(pasos, start=1):
        print(f"{numero}) {paso:<40} -> {opcion}")


OPCIONES: List[OpcionMenu] = [
    OpcionMenu("1", "Recursos (RF-01)", menu_recursos),
    OpcionMenu("2", "Actividades (RF-02)", menu_actividades),
    OpcionMenu("3", "Escenarios (RF-08)", menu_escenarios),
    OpcionMenu("4", "Validar planificación (RF-03)", validar_planificacion, pausar_al_final=True),
    OpcionMenu("5", "Algoritmo inicial (RF-04)", ejecutar_algoritmo_inicial,
               requiere_escenario=True, pausar_al_final=True, crea_ejecucion=True),
    OpcionMenu("6", "Algoritmo genético (RF-05)",
               modulo_de_companero("menu_genetico", "menu_algoritmo_genetico",
                                   "El algoritmo genético (RF-05)"),
               requiere_escenario=True, pausar_al_final=True, crea_ejecucion=True),
    OpcionMenu("7", "Análisis funcional (RF-06)", menu_analisis_funcional),
    OpcionMenu("8", "Procesamiento paralelo (RF-07)", menu_comparar_paralelo,
               requiere_escenario=True),
    OpcionMenu("9", "Comparación de resultados (RF-09)",
               modulo_de_companero("menu_comparacion", "menu_comparar_resultados",
                                   "La comparación de resultados (RF-09)"),
               pausar_al_final=True),
    OpcionMenu("10", "Historial y persistencia (RF-10)", menu_historial),
    OpcionMenu("A", "Ayuda: secuencia de demostración", mostrar_ayuda, pausar_al_final=True),
]


def buscar_opcion(clave: str) -> Optional[OpcionMenu]:
    return next((o for o in OPCIONES if o.clave == clave.strip().upper()), None)


def ofrecer_resultados(ids_nuevos: List[str]) -> None:
    """Al terminar un algoritmo: mostrar el ID y ofrecer ver o guardar el resultado."""
    for identificador in ids_nuevos:
        registro = sesion.ejecuciones[identificador].registro
        print(f"\nEjecución {identificador} terminada: {registro.estado} · "
              f"{registro.metricas['asignadas']} asignadas · "
              f"{registro.metricas['pendientes']} pendientes.")
        while True:
            guardada = sesion.ejecuciones[identificador].guardada
            opciones = "V = ver resultados" + ("" if guardada else " · G = guardar en el historial")
            eleccion = input(f"{opciones} · Enter = continuar: ").strip().upper()
            if eleccion == "":
                break
            if eleccion == "V":
                mostrar_registro(registro)
            elif eleccion == "G" and not guardada:
                try:
                    sesion.guardar_ejecucion(identificador)
                    print(f"Ejecución {identificador} guardada en el historial.")
                except (ErrorPersistencia, ValueError) as error:
                    print(f"Error: {error} La ejecución no se guardó.")
            else:
                print("Opción inválida.")


def ejecutar_opcion(opcion: OpcionMenu) -> None:
    if opcion.requiere_escenario and not sesion.hay_escenario():
        print(f"\n{MENSAJE_SIN_ESCENARIO}. Use la opción 3 (Escenarios) para generar o cargar uno.")
        pausar()
        return

    antes = set(sesion.ejecuciones)
    try:
        opcion.accion()
    except KeyboardInterrupt:
        print("\nOperación cancelada. Se vuelve al menú principal.")
        return
    except EOFError:
        raise
    except Exception as error: 
        print(f"\nError inesperado en «{opcion.texto}»: {type(error).__name__}: {error}")
        print("La operación no se completó. El sistema sigue funcionando.")
        pausar()
        return

    nuevas = [i for i in sesion.ejecuciones if i not in antes]
    if opcion.crea_ejecucion and nuevas:
        ofrecer_resultados(nuevas)
    elif opcion.pausar_al_final:
        pausar()


def mostrar_menu() -> None:
    print("\n SISTEMA DE PLANIFICACIÓN DE RECURSOS")
    print(f"Escenario: {sesion.descripcion_escenario()}")
    sin_guardar = sesion.ejecuciones_sin_guardar()
    if sin_guardar:
        print(f"Ejecuciones sin guardar: {', '.join(sin_guardar)}")
    for opcion in OPCIONES:
        print(f"{opcion.clave:>2}. {opcion.texto}")
    print(" 0. Salir")


def puede_salir() -> bool:
    sin_guardar = sesion.ejecuciones_sin_guardar()
    if not sin_guardar:
        return True
    return confirmar(f"Hay ejecuciones sin guardar ({', '.join(sin_guardar)}). "
                     "¿Salir de todos modos?")


def main() -> None:
    while True:
        try:
            mostrar_menu()
            clave = input("Elegí una opción: ").strip().upper()
            if clave == "0":
                if puede_salir():
                    break
                continue
            opcion = buscar_opcion(clave)
            if opcion is None:
                print("Opción inválida.")
                continue
            ejecutar_opcion(opcion)
        except KeyboardInterrupt:
            print("\nOperación cancelada.")
        except EOFError:
            print()
            break
    print("Saliendo del sistema...")


if __name__ == "__main__":
    main()
