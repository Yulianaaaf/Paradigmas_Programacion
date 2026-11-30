from .. import main as menu_principal
from ..escenarios.generador import generar_escenario
from ..main import OpcionMenu, ejecutar_opcion


def test_genetico_sin_escenario_pide_cargar_o_generar(teclado, capsys, sesion_limpia):
    teclado("6", "", "0")
    menu_principal.main()
    salida = capsys.readouterr().out
    assert "Debe cargar o generar un escenario" in salida
    assert "Saliendo del sistema" in salida


def test_opcion_de_companero_pendiente_no_rompe_el_menu(teclado, capsys, sesion_limpia):
    sesion_limpia.cargar_escenario(generar_escenario("pequeno", 2026))
    teclado("6", "", "9", "", "0")
    menu_principal.main()
    salida = capsys.readouterr().out
    assert "Opción pendiente: El algoritmo genético (RF-05)" in salida
    assert "Opción pendiente: La comparación de resultados (RF-09)" in salida


def test_error_inesperado_se_informa_sin_decir_exito(teclado, capsys, sesion_limpia):
    teclado("")
    ejecutar_opcion(OpcionMenu("X", "Opción que falla", lambda: 1 / 0))
    salida = capsys.readouterr().out
    assert "Error inesperado en «Opción que falla»: ZeroDivisionError" in salida
    assert "no se completó" in salida
    assert "éxito" not in salida.lower() and "guardad" not in salida.lower()


def test_fin_de_entrada_cierra_el_programa_sin_error(teclado, capsys, sesion_limpia):
    teclado()
    menu_principal.main()
    assert "Saliendo del sistema" in capsys.readouterr().out


def test_al_terminar_el_algoritmo_muestra_id_y_permite_guardar(teclado, capsys, sesion_limpia):
    sesion_limpia.cargar_escenario(generar_escenario("pequeno", 2026))
    teclado("5", "s", "G", "", "0")
    menu_principal.main()
    salida = capsys.readouterr().out
    assert "Ejecución E001 terminada: FACTIBLE" in salida
    assert "Ejecución E001 guardada en el historial." in salida
    assert sesion_limpia.repositorio.ids_ejecuciones() == ["E001"]
