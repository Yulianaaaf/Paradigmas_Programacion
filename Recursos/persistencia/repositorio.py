import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Union

from ..escenarios.escenario import Escenario, EscenarioInvalido
from ..escenarios.validacion import escenario_a_dict, escenario_desde_dict, escribir_json
from .ejecuciones import RegistroEjecucion, registro_a_dict, registro_desde_dict
from .serializacion import json_canonico

Ruta = Union[str, Path]

RUTA_POR_DEFECTO = Path(__file__).resolve().parent.parent / "datos" / "planificador.db"



class ErrorPersistencia(Exception):
    """Error controlado de persistencia: el menú lo muestra sin cerrar el programa."""


class ArchivoCorrupto(ErrorPersistencia):
    pass


class RegistroNoEncontrado(ErrorPersistencia):
    pass


class RegistroDuplicado(ErrorPersistencia):
    pass


class IntegridadReferencial(ErrorPersistencia):
    pass


ESQUEMA = """
CREATE TABLE IF NOT EXISTS escenarios (
    id                   TEXT PRIMARY KEY,
    nombre               TEXT NOT NULL,
    tamano               TEXT NOT NULL,
    semilla              INTEGER,
    cantidad_recursos    INTEGER NOT NULL,
    cantidad_actividades INTEGER NOT NULL,
    huella               TEXT NOT NULL,
    contenido            TEXT NOT NULL,
    guardado_en          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ejecuciones (
    id               TEXT PRIMARY KEY,
    fecha            TEXT NOT NULL,
    escenario_id     TEXT NOT NULL REFERENCES escenarios(id) ON DELETE RESTRICT,
    huella_escenario TEXT NOT NULL,
    algoritmo        TEXT NOT NULL,
    semilla          INTEGER,
    estado           TEXT NOT NULL,
    contenido        TEXT NOT NULL,
    guardado_en      TEXT NOT NULL
);
"""


def ahora() -> str:
    return datetime.now().isoformat(timespec="seconds")


class RepositorioSQLite:

    def __init__(self, ruta: Ruta = RUTA_POR_DEFECTO) -> None:
        self._ruta = Path(ruta)
        self._ruta.parent.mkdir(parents=True, exist_ok=True)
        with self._conexion() as conexion:
            conexion.executescript(ESQUEMA)

    @property
    def ruta(self) -> Path:
        return self._ruta

    @contextmanager
    def _conexion(self) -> Iterator[sqlite3.Connection]:
        conexion = None
        try:
            conexion = sqlite3.connect(self._ruta)
            conexion.row_factory = sqlite3.Row
            conexion.execute("PRAGMA foreign_keys = ON")
            with conexion: 
                yield conexion
        except sqlite3.DatabaseError as error:
            if isinstance(error, sqlite3.IntegrityError):
                raise
            raise ArchivoCorrupto(
                f"No se pudo usar el archivo de datos {self._ruta}: está dañado, no es una "
                f"base SQLite válida o no se puede abrir ({error})."
            ) from error
        finally:
            if conexion is not None:
                conexion.close()

    @staticmethod
    def _leer_json(texto: str, descripcion: str) -> Any:
        try:
            return json.loads(texto)
        except (json.JSONDecodeError, TypeError) as error:
            raise ArchivoCorrupto(f"{descripcion} está dañado: {error}") from error


    def guardar_escenario(self, escenario: Escenario) -> bool:
        """Guarda el escenario. Devuelve False si ya estaba guardado con los mismos datos."""
        with self._conexion() as conexion:
            return self._insertar_escenario(conexion, escenario)

    def _insertar_escenario(self, conexion: sqlite3.Connection, escenario: Escenario) -> bool:
        fila = conexion.execute("SELECT huella FROM escenarios WHERE id = ?",
                                (escenario.id,)).fetchone()
        if fila is not None:
            if fila["huella"] == escenario.huella:
                return False
            raise RegistroDuplicado(
                f"Ya existe un escenario {escenario.id} con datos distintos.")
        conexion.execute(
            "INSERT INTO escenarios VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (escenario.id, escenario.nombre, escenario.tamano, escenario.semilla,
             len(escenario.recursos), len(escenario.actividades), escenario.huella,
             json_canonico(escenario_a_dict(escenario)), ahora()))
        return True

    def obtener_escenario(self, id_escenario: str) -> Escenario:
        with self._conexion() as conexion:
            fila = conexion.execute("SELECT contenido FROM escenarios WHERE id = ?",
                                    (id_escenario,)).fetchone()
        if fila is None:
            raise RegistroNoEncontrado(f"No existe el escenario {id_escenario}.")
        datos = self._leer_json(fila["contenido"], f"El escenario {id_escenario}")
        try:
            return escenario_desde_dict(datos)
        except EscenarioInvalido as error:
            raise ArchivoCorrupto(f"El escenario {id_escenario} guardado no es válido: "
                                  + "; ".join(error.errores[:3])) from error

    def buscar_escenario_por_huella(self, huella: str) -> Optional[str]:
        with self._conexion() as conexion:
            fila = conexion.execute("SELECT id FROM escenarios WHERE huella = ? ORDER BY id",
                                    (huella,)).fetchone()
        return fila["id"] if fila else None

    def existe_escenario(self, id_escenario: str) -> bool:
        with self._conexion() as conexion:
            return conexion.execute("SELECT 1 FROM escenarios WHERE id = ?",
                                    (id_escenario,)).fetchone() is not None

    def listar_escenarios(self) -> List[Dict[str, Any]]:
        with self._conexion() as conexion:
            filas = conexion.execute(
                "SELECT id, nombre, tamano, semilla, cantidad_recursos, cantidad_actividades, "
                "guardado_en FROM escenarios ORDER BY guardado_en, id").fetchall()
        return [dict(fila) for fila in filas]

    def eliminar_escenario(self, id_escenario: str) -> None:
        with self._conexion() as conexion:
            usos = [f["id"] for f in conexion.execute(
                "SELECT id FROM ejecuciones WHERE escenario_id = ? ORDER BY id", (id_escenario,))]
            if usos:
                raise IntegridadReferencial(
                    f"El escenario {id_escenario} tiene ejecuciones guardadas "
                    f"({', '.join(usos)}). Eliminá primero esas ejecuciones.")
            borradas = conexion.execute("DELETE FROM escenarios WHERE id = ?",
                                        (id_escenario,)).rowcount
        if borradas == 0:
            raise RegistroNoEncontrado(f"No existe el escenario {id_escenario}.")


    def guardar_ejecucion(self, registro: RegistroEjecucion,
                          escenario: Optional[Escenario] = None) -> None:
        """Guarda la ejecución. Si se pasa el escenario y aún no está guardado,
        se guarda en la MISMA transacción: o se guardan los dos o ninguno."""
        with self._conexion() as conexion:
            if escenario is not None:
                if escenario.id != registro.escenario_id:
                    raise ValueError("El escenario no corresponde a la ejecución.")
                self._insertar_escenario(conexion, escenario)
            existe = conexion.execute("SELECT 1 FROM escenarios WHERE id = ?",
                                      (registro.escenario_id,)).fetchone()
            if existe is None:
                raise IntegridadReferencial(
                    f"El escenario {registro.escenario_id} no está guardado.")
            if conexion.execute("SELECT 1 FROM ejecuciones WHERE id = ?",
                                (registro.id,)).fetchone():
                raise RegistroDuplicado(f"Ya existe una ejecución guardada con ID {registro.id}.")
            conexion.execute(
                "INSERT INTO ejecuciones VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (registro.id, registro.fecha.isoformat(timespec="seconds"), registro.escenario_id,
                 registro.huella_escenario, registro.algoritmo, registro.semilla,
                 registro.estado, json_canonico(registro_a_dict(registro)), ahora()))

    def obtener_ejecucion(self, id_ejecucion: str) -> RegistroEjecucion:
        """Devuelve la ejecución tal como se guardó: no recalcula nada."""
        with self._conexion() as conexion:
            fila = conexion.execute("SELECT contenido FROM ejecuciones WHERE id = ?",
                                    (id_ejecucion,)).fetchone()
        if fila is None:
            raise RegistroNoEncontrado(f"No existe la ejecución {id_ejecucion}.")
        datos = self._leer_json(fila["contenido"], f"La ejecución {id_ejecucion}")
        try:
            return registro_desde_dict(datos)
        except (KeyError, TypeError, ValueError) as error:
            raise ArchivoCorrupto(f"La ejecución {id_ejecucion} está incompleta o dañada: "
                                  f"{error}") from error

    def listar_ejecuciones(self) -> List[Dict[str, Any]]:
        with self._conexion() as conexion:
            filas = conexion.execute(
                "SELECT id, fecha, algoritmo, semilla, escenario_id, estado FROM ejecuciones "
                "ORDER BY fecha, id").fetchall()
        return [dict(fila) for fila in filas]

    def ids_ejecuciones(self) -> List[str]:
        with self._conexion() as conexion:
            return [f["id"] for f in conexion.execute("SELECT id FROM ejecuciones ORDER BY id")]

    def eliminar_ejecucion(self, id_ejecucion: str) -> None:
        with self._conexion() as conexion:
            borradas = conexion.execute("DELETE FROM ejecuciones WHERE id = ?",
                                        (id_ejecucion,)).rowcount
        if borradas == 0:
            raise RegistroNoEncontrado(f"No existe la ejecución {id_ejecucion}.")

    def exportar_ejecucion(self, id_ejecucion: str, ruta: Ruta) -> Path:
        """Exporta a JSON la ejecución junto con su escenario completo."""
        registro = self.obtener_ejecucion(id_ejecucion)
        escenario = self.obtener_escenario(registro.escenario_id)
        return escribir_json(ruta, {
            "formato": "ejecucion-sc250",
            "version": 1,
            "ejecucion": registro_a_dict(registro),
            "escenario": escenario_a_dict(escenario),
        })
