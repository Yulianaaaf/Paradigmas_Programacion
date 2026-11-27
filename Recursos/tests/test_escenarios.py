import copy
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ..escenarios.escenario import EscenarioInvalido, cadena_mas_larga, resumen_escenario
from ..escenarios.generador import TAMANOS, generar_escenario
from ..escenarios.validacion import (
    escenario_a_dict,
    escenario_desde_dict,
    exportar_escenario_json,
    importar_escenario_json,
)
from ..modelos import PRIORIDADES

CARPETA_PROYECTO = Path(__file__).resolve().parents[2]


@pytest.fixture
def mediano():
    return generar_escenario("mediano", 2026)


def datos_validos():
    return escenario_a_dict(generar_escenario("pequeno", 7))


@pytest.mark.parametrize("tamano, actividades, recursos", [
    ("pequeno", 20, 5), ("mediano", 100, 20), ("grande", 500, 50)])
def test_genera_la_cantidad_exacta_con_ids_unicos(tamano, actividades, recursos):
    escenario = generar_escenario(tamano, 2026)
    assert len(escenario.actividades) == actividades
    assert len(escenario.recursos) == recursos
    assert sorted(escenario.actividades) == [f"A{i:03d}" for i in range(1, actividades + 1)]
    assert sorted(escenario.recursos) == [f"R{i:03d}" for i in range(1, recursos + 1)]


def test_misma_semilla_mismos_datos_y_otra_semilla_datos_distintos(mediano):
    assert generar_escenario("mediano", 2026) == mediano
    assert generar_escenario("mediano", 2027) != mediano
    assert generar_escenario("mediano", 2027).huella != mediano.huella


def test_reproducible_entre_procesos_distintos(mediano):
    codigo = ("from Recursos.escenarios.generador import generar_escenario;"
              "print(generar_escenario('mediano', 2026).huella)")
    huellas = set()
    for semilla_hash in ("1", "999"):
        entorno = {**os.environ, "PYTHONHASHSEED": semilla_hash}
        salida = subprocess.run([sys.executable, "-c", codigo], cwd=CARPETA_PROYECTO,
                                env=entorno, capture_output=True, text=True, check=True)
        huellas.add(salida.stdout.strip())
    assert huellas == {mediano.huella}


def test_datos_generados_cumplen_las_validaciones_de_rf01_y_rf02():
    escenario = generar_escenario("grande", 2026)
    for r in escenario.recursos.values():
        assert r.capacidad >= 1 and r.costo_hora >= 0 and r.habilidades
        assert r.disponibilidad_inicio < r.disponibilidad_fin
    for a in escenario.actividades.values():
        assert a.duracion > 0 and a.cantidad_recursos >= 1 and a.habilidades
        assert a.fecha_inicio < a.fecha_limite
    assert escenario_desde_dict(escenario_a_dict(escenario)) == escenario


def test_dependencias_existentes_y_sin_ciclos(mediano):
    for actividad in mediano.actividades.values():
        for dependencia in actividad.dependencias:
            assert dependencia in mediano.actividades
            assert dependencia < actividad.id  
    assert cadena_mas_larga(mediano.actividades) >= 2


def test_prioridades_distintas_y_habilidades_compatibles_solo_en_parte():
    for tamano in TAMANOS:
        resumen = resumen_escenario(generar_escenario(tamano, 2026))
        assert all(resumen["actividades_por_prioridad"][p] > 0 for p in PRIORIDADES)
        assert resumen["actividades_con_recursos_suficientes"] > 0
        assert resumen["actividades_sin_recursos_suficientes"] > 0


def test_registra_semilla_y_configuracion(mediano):
    assert mediano.id == "ESC-MED-2026"
    assert mediano.semilla == 2026
    assert mediano.configuracion["semilla"] == 2026
    assert mediano.configuracion["actividades"] == 100
    assert mediano.configuracion["recursos"] == 20


@pytest.mark.parametrize("tamano, semilla", [("enorme", 1), ("mediano", "2026"), ("mediano", 3.5)])
def test_parametros_invalidos_se_rechazan(tamano, semilla):
    with pytest.raises(ValueError):
        generar_escenario(tamano, semilla)



def test_exportar_e_importar_json_devuelve_el_mismo_escenario(tmp_path, mediano):
    ruta = exportar_escenario_json(mediano, tmp_path / "mediano.json")
    assert importar_escenario_json(ruta) == mediano


def test_rechaza_id_duplicado():
    datos = datos_validos()
    datos["recursos"].append(copy.deepcopy(datos["recursos"][0]))
    with pytest.raises(EscenarioInvalido) as error:
        escenario_desde_dict(datos)
    assert any("ID duplicado" in e for e in error.value.errores)


def test_rechaza_dependencia_inexistente_y_ciclo_mostrando_la_cadena():
    datos = datos_validos()
    actividades = datos["actividades"]
    actividades[0]["dependencias"] = ["A999"]
    actividades[1]["dependencias"] = ["A003"]
    actividades[2]["dependencias"] = ["A002"]
    with pytest.raises(EscenarioInvalido) as error:
        escenario_desde_dict(datos)
    errores = " | ".join(error.value.errores)
    assert "A999, que no existe" in errores
    assert "Ciclo de dependencias: A002 -> A003 -> A002" in errores


def test_reporta_todos_los_errores_juntos():
    datos = datos_validos()
    datos["recursos"][0]["capacidad"] = 0
    datos["recursos"][1]["costo_hora"] = -10
    datos["recursos"][2]["disponibilidad_fin"] = datos["recursos"][2]["disponibilidad_inicio"]
    datos["actividades"][0]["prioridad"] = "urgente"
    datos["actividades"][1]["duracion"] = 0
    with pytest.raises(EscenarioInvalido) as error:
        escenario_desde_dict(datos)
    assert len(error.value.errores) == 5


def test_rechaza_esquema_incorrecto():
    datos = datos_validos()
    del datos["recursos"][0]["capacidad"]
    datos["actividades"] = "no es una lista"
    with pytest.raises(EscenarioInvalido) as error:
        escenario_desde_dict(datos)
    errores = " | ".join(error.value.errores)
    assert "falta el campo 'capacidad'" in errores
    assert "'actividades' debe ser una lista" in errores


def test_archivo_json_danado_da_error_controlado(tmp_path):
    ruta = tmp_path / "danado.json"
    ruta.write_text('{"formato": "escenario-sc250", "recursos": [', encoding="utf-8")
    with pytest.raises(EscenarioInvalido) as error:
        importar_escenario_json(ruta)
    assert "no es un JSON válido" in error.value.errores[0]
    with pytest.raises(EscenarioInvalido):
        importar_escenario_json(tmp_path / "no_existe.json")
