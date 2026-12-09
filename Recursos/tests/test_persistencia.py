import json
import sqlite3
from dataclasses import replace
from datetime import datetime

import pytest

from ..algoritmo_base import AlgoritmoGreedy
from ..escenarios.generador import generar_escenario
from ..escenarios.validacion import leer_json
from ..persistencia import ejecuciones
from ..persistencia.ejecuciones import (
    calcular_metricas,
    diferencias_entre,
    ejecutar_de_nuevo,
    ejecutar_y_registrar,
    son_comparables,
)
from ..persistencia.repositorio import (
    ArchivoCorrupto,
    IntegridadReferencial,
    RegistroDuplicado,
    RegistroNoEncontrado,
    RepositorioSQLite,
)
from ..reglas import MotorReglas

FECHA = datetime(2026, 11, 20, 19, 30)


@pytest.fixture
def escenario():
    return generar_escenario("pequeno", 2026)


@pytest.fixture
def registro(escenario):
    return ejecutar_y_registrar(AlgoritmoGreedy(), escenario, "E001",
                                {"criterio": "prioridad"}, None, FECHA)


@pytest.fixture
def ruta(tmp_path):
    return tmp_path / "historial.db"


def test_guardar_cerrar_y_reabrir_devuelve_exactamente_lo_mismo(ruta, escenario, registro):
    RepositorioSQLite(ruta).guardar_ejecucion(registro, escenario)

    recuperado = RepositorioSQLite(ruta).obtener_ejecucion("E001")  

    assert recuperado == registro
    assert recuperado.parametros == {"criterio": "prioridad"}
    assert recuperado.planificacion.asignaciones == registro.planificacion.asignaciones
    assert recuperado.metricas == registro.metricas
    assert recuperado.diagnostico == registro.diagnostico


def test_abrir_no_recalcula(ruta, escenario, registro, monkeypatch):
    RepositorioSQLite(ruta).guardar_ejecucion(registro, escenario)

    def prohibido(*args, **kwargs):
        raise AssertionError("Abrir una ejecución no debe volver a validar ni calcular")

    monkeypatch.setattr(MotorReglas, "validar", prohibido)
    monkeypatch.setattr(ejecuciones, "calcular_metricas", prohibido)
    assert RepositorioSQLite(ruta).obtener_ejecucion("E001").metricas == registro.metricas


def test_listado_muestra_id_fecha_algoritmo_semilla_y_estado(ruta, escenario, registro):
    repositorio = RepositorioSQLite(ruta)
    repositorio.guardar_ejecucion(registro, escenario)
    fila = repositorio.listar_ejecuciones()[0]
    assert fila == {"id": "E001", "fecha": "2026-11-20T19:30:00",
                    "algoritmo": AlgoritmoGreedy.nombre, "semilla": None,
                    "escenario_id": "ESC-PEQ-2026", "estado": "FACTIBLE"}
    assert repositorio.listar_escenarios()[0]["id"] == "ESC-PEQ-2026"


def test_archivo_que_no_es_sqlite_da_error_controlado(tmp_path):
    ruta = tmp_path / "corrupta.db"
    ruta.write_text("esto no es una base de datos", encoding="utf-8")
    with pytest.raises(ArchivoCorrupto) as error:
        RepositorioSQLite(ruta)
    assert "dañado" in str(error.value)


def test_registro_con_json_danado_da_error_controlado(ruta, escenario, registro):
    RepositorioSQLite(ruta).guardar_ejecucion(registro, escenario)
    with sqlite3.connect(ruta) as conexion:
        conexion.execute("UPDATE ejecuciones SET contenido = '{roto' WHERE id = 'E001'")
    conexion.close()
    with pytest.raises(ArchivoCorrupto):
        RepositorioSQLite(ruta).obtener_ejecucion("E001")


def test_no_permite_ids_duplicados(ruta, escenario, registro):
    repositorio = RepositorioSQLite(ruta)
    repositorio.guardar_ejecucion(registro, escenario)
    with pytest.raises(RegistroDuplicado):
        repositorio.guardar_ejecucion(registro, escenario)
    otro = replace(generar_escenario("pequeno", 1), id="ESC-PEQ-2026")
    with pytest.raises(RegistroDuplicado):
        repositorio.guardar_escenario(otro)
    assert repositorio.guardar_escenario(escenario) is False


def test_guardado_atomico_si_falla_no_queda_nada(ruta, escenario, registro):
    repositorio = RepositorioSQLite(ruta)
    otro_escenario = replace(escenario, id="OTRO")
    with pytest.raises(ValueError):
        repositorio.guardar_ejecucion(registro, otro_escenario)  
    with pytest.raises(IntegridadReferencial):
        repositorio.guardar_ejecucion(registro) 
    assert repositorio.listar_ejecuciones() == []
    assert repositorio.listar_escenarios() == []


def test_eliminar_ejecucion_y_escenario_respetando_referencias(ruta, escenario, registro):
    repositorio = RepositorioSQLite(ruta)
    repositorio.guardar_ejecucion(registro, escenario)
    with pytest.raises(IntegridadReferencial):
        repositorio.eliminar_escenario("ESC-PEQ-2026")  
    repositorio.eliminar_ejecucion("E001")
    repositorio.eliminar_escenario("ESC-PEQ-2026")
    assert repositorio.listar_ejecuciones() == [] and repositorio.listar_escenarios() == []
    with pytest.raises(RegistroNoEncontrado):
        repositorio.eliminar_ejecucion("E001")


def test_exportar_ejecucion_a_json_con_su_escenario(ruta, tmp_path, escenario, registro):
    repositorio = RepositorioSQLite(ruta)
    repositorio.guardar_ejecucion(registro, escenario)
    destino = repositorio.exportar_ejecucion("E001", tmp_path / "exportes" / "E001.json")
    contenido = leer_json(destino)
    assert contenido["ejecucion"]["id"] == "E001"
    assert contenido["ejecucion"]["metricas"] == json.loads(json.dumps(registro.metricas))
    assert len(contenido["escenario"]["actividades"]) == 20


def test_ejecutar_de_nuevo_es_reproducible(escenario, registro):
    nuevo, diferencias = ejecutar_de_nuevo(registro, escenario)
    assert diferencias == []
    assert nuevo.id == "E001-R"
    assert son_comparables(registro, nuevo)


def test_detecta_cuando_una_ejecucion_no_coincide(escenario, registro):
    metricas = {**registro.metricas, "costo_total": registro.metricas["costo_total"] + 1}
    alterado = replace(registro, metricas=metricas)
    assert any("costo_total" in d for d in diferencias_entre(registro, alterado))
    otro = generar_escenario("pequeno", 1)
    with pytest.raises(ValueError):
        ejecutar_de_nuevo(registro, otro)  


def test_metricas_para_rf09(escenario, registro):
    m = registro.metricas
    assert m["asignadas"] + m["pendientes"] == 20
    assert m["factible"] is True and m["violaciones"] == 0
    assert m["costo_total"] > 0 and m["tiempo_segundos"] is not None
    assert calcular_metricas(registro.planificacion, registro.diagnostico, escenario.recursos,
                             escenario.actividades)["costo_total"] == m["costo_total"]
