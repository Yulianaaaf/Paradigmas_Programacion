import copy
import json

from ..actividad import actividades
from ..escenarios.generador import generar_escenario
from ..escenarios.validacion import escenario_a_dict
from ..menu_escenarios import cargar_desde_archivo, generar
from ..menu_historial import menu_historial
from ..recursos import recursos


def test_generar_desde_el_menu_carga_el_escenario(teclado, capsys, sesion_limpia):
    teclado("2", "", "n")
    generar()
    assert "Escenario ESC-MED-2026 generado y cargado" in capsys.readouterr().out
    assert sesion_limpia.escenario_actual.id == "ESC-MED-2026"
    assert len(recursos) == 20 and len(actividades) == 100


def test_escenario_invalido_no_modifica_los_datos_en_memoria(tmp_path, teclado, sesion_limpia):
    sesion_limpia.cargar_escenario(generar_escenario("pequeno", 1))
    antes = (copy.deepcopy(recursos), copy.deepcopy(actividades))

    datos = escenario_a_dict(generar_escenario("pequeno", 7))
    datos["actividades"][0]["dependencias"] = ["A001"]
    ruta = tmp_path / "invalido.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    teclado(str(ruta))

    cargar_desde_archivo()

    assert (recursos, actividades) == antes
    assert sesion_limpia.escenario_actual.id == "ESC-PEQ-1"


def test_historial_con_base_danada_muestra_error_sin_caerse(tmp_path, teclado, capsys,
                                                             sesion_limpia):
    ruta = tmp_path / "danada.db"
    ruta.write_text("esto no es una base de datos", encoding="utf-8")
    sesion_limpia.usar_base_de_datos(ruta)
    teclado("")

    menu_historial()

    salida = capsys.readouterr().out
    assert "Error:" in salida and "dañado" in salida
