# Paradigmas_Programacion

# Sistema Inteligente de Planificación y Optimización de Recursos

Proyecto final · SC-250 Paradigmas de Programación · Escuela de Ingeniería en Sistemas de Computación, Universidad Fidélitas.

Sistema en Python que planifica recursos (humanos, equipos y unidades operativas) para un conjunto de actividades con prioridades, fechas límite y dependencias. Integra cinco paradigmas y técnicas:

| Paradigma / técnica | Dónde se aplica |
|---|---|
| Orientado a objetos | Modelo de dominio, jerarquía de reglas (`Regla`) y de algoritmos (`Planificador`) |
| Imperativo | Algoritmo base greedy (RF-04) |
| Funcional | Métricas con funciones puras, `map`/`filter`/`reduce` y lambdas (RF-06) |
| Lógico / declarativo | Motor de reglas explícitas y comprobables (RF-03) |
| Evolutivo | Algoritmo genético implementado desde cero (RF-05) |
| Paralelo | Evaluaciones independientes con procesos (`ProcessPoolExecutor`, RF-07) |

## Requisitos

- Python **3.12 o superior**.
- El sistema usa **solo la biblioteca estándar**: no hay dependencias que instalar para ejecutarlo.
- Para correr las pruebas se necesita `pytest`:

```bash
pip install pytest
```

## Ejecución

Desde la carpeta raíz del repositorio (la que contiene `Recursos/`):

```bash
python -m Recursos.main
```

Se abre un menú de consola. Por defecto la base de datos es `Recursos/datos/planificador.db`; se puede cambiar con la variable de entorno `PLANIFICADOR_BD`:

```bash
PLANIFICADOR_BD=/ruta/mi_base.db python -m Recursos.main      # Linux / macOS
$env:PLANIFICADOR_BD="C:\ruta\mi_base.db"; python -m Recursos.main   # PowerShell
```

### Menú principal

| Opción | Función | RF |
|---|---|---|
| 1 | Recursos: registrar, listar, consultar, editar, desactivar | RF-01 |
| 2 | Actividades: registrar, listar, consultar, editar, eliminar pendientes | RF-02 |
| 3 | Escenarios: generar (pequeño, mediano, grande), cargar, guardar, exportar y ver resumen | RF-08 |
| 4 | Validar una planificación con el motor de reglas | RF-03 |
| 5 | Ejecutar el algoritmo inicial (greedy) | RF-04 |
| 6 | Ejecutar el algoritmo genético | RF-05 |
| 7 | Análisis funcional y comparación funcional vs. imperativo | RF-06 |
| 8 | Procesamiento paralelo: secuencial, paralelo y comparar | RF-07 |
| 9 | Comparación de resultados y experimento reproducible | RF-09 |
| 10 | Historial y persistencia (guardar, abrir, exportar, eliminar) | RF-10 |
| A | Ayuda con la secuencia demostrativa | RF-11 |

### Secuencia demostrativa mínima

1. Opción **3**: generar un escenario (por ejemplo, mediano con semilla 2026).
2. Opciones **1** y **2**: consultar recursos y actividades.
3. Opción **5**: ejecutar el algoritmo inicial. Al terminar, `G` guarda la ejecución y `V` muestra el resultado.
4. Opción **4**: validar la planificación obtenida (por ejemplo, `E001`).
5. Opción **6**: ejecutar el genético (Enter acepta los valores por defecto).
6. Opción **9**: comparar las dos ejecuciones.
7. Opción **8**: comparar secuencial y paralelo.
8. Opción **10**: abrir una ejecución guardada y comprobar que muestra los mismos resultados.

## Pruebas

```bash
python -m pytest Recursos/tests
```

Hay 138 casos de prueba en 13 archivos: reglas (positivas y negativas), algoritmos, escenarios, persistencia, paralelismo, menús e integración, con casos inválidos y límites.

## Arquitectura

```
Recursos/
├── modelos.py              Entidades Recurso y Actividad; constantes de dominio
├── planificacion.py        Asignacion y Planificacion (inmutables)
├── reglas.py               Motor de reglas (RF-03)
├── algoritmo_base.py       Interfaz Planificador y algoritmo greedy (RF-04)
├── algoritmo_genetico.py   Algoritmo genético (RF-05)
├── transformaciones/       Funciones puras y versión imperativa (RF-06)
├── paralelismo/            Evaluación secuencial y paralela (RF-07)
├── escenarios/             Generador, validación de esquema y resumen (RF-08)
├── comparacion.py          Comparación de ejecuciones y experimento (RF-09)
├── persistencia/           SQLite, serialización y registro de ejecuciones (RF-10)
├── sesion.py               Estado de la sesión: escenario y ejecuciones en memoria
├── recursos.py, actividad.py          Gestión interactiva (RF-01, RF-02)
├── menu_*.py, main.py                 Interfaz de consola (RF-11)
├── exportaciones/          CSV de resultados experimentales
├── datos/                  Base de datos SQLite
└── tests/                  Pruebas automatizadas
```

**Separación de capas.** `reglas.py`, `algoritmo_base.py`, `algoritmo_genetico.py`, `transformaciones/`, `paralelismo/` y `escenarios/` no leen del teclado ni imprimen: devuelven datos. Solo los módulos `menu_*.py`, `recursos.py`, `actividad.py` y `main.py` interactúan con la consola. La persistencia usa SQLite sin depender de la interfaz.

**Polimorfismo.** `Planificador` (clase abstracta) define `planificar()`; `AlgoritmoGreedy` y `AlgoritmoGenetico` la implementan, y la función `ejecutar()` los corre, mide el tiempo con reloj monotónico y valida el resultado con el motor de reglas, sin distinguir cuál es.

**Inmutabilidad.** `Asignacion`, `Planificacion`, `Escenario` y los informes del motor son `dataclass(frozen=True)`. El motor de reglas no modifica ninguna planificación.

## Motor de reglas (RF-03)

Cada regla es una clase que hereda de `Regla` y devuelve una lista de `Incidencia` (código, descripción, actividades, recurso y contexto). `MotorReglas.validar()` aplica todas las reglas y calcula los retrasos por separado.

| Código | Regla | Qué comprueba |
|---|---|---|
| R01 | Integridad de referencias | Existen la actividad y los recursos de cada asignación |
| R02 | Estado activo | Ningún recurso asignado está inactivo |
| R03 | Habilidades compatibles | El recurso tiene todas las habilidades requeridas |
| R04 | Disponibilidad completa | El intervalo asignado cabe en la disponibilidad del recurso |
| R05 | Capacidad simultánea | No se supera la capacidad del recurso; informa el intervalo superpuesto |
| R06 | Cantidad de recursos | Se asignó exactamente la cantidad requerida |
| R07 | Dependencias terminadas | Cada dependencia termina antes del inicio de la actividad |
| R08 | Inicio permitido | La actividad no empieza antes de su fecha de inicio |
| R09 | Inexistencia de conflictos | Sin asignaciones duplicadas y con la duración correcta |
| R10 | Dependencias sin ciclos | El grafo de dependencias es acíclico |

**Retrasos.** Un retraso respecto de la fecha límite es una *penalización*, no una violación: se informa en un apartado separado y no vuelve NO FACTIBLE a la planificación.

**Estado global.** `FACTIBLE` si no hay ninguna incidencia; `NO FACTIBLE` en caso contrario. `InformeValidacion.agrupar()` ordena las incidencias por regla, actividad o recurso.

**Cómo agregar una regla.** Se crea una clase que herede de `Regla` (o de `ReglaPorAsignacion`), se le asigna un código único y se registra con `motor.agregar_regla(MiRegla())`. No hay que modificar el motor. Un código repetido lanza `ValueError`.

## Algoritmo base (RF-04)

Heurística greedy imperativa y determinista:

1. Toma las actividades pendientes y las ordena por prioridad (mayor primero), luego por fecha límite y luego por ID. Una actividad solo entra al orden cuando sus dependencias pendientes ya entraron.
2. Para cada actividad calcula el inicio mínimo: su fecha de inicio permitido o el fin de sus dependencias, el mayor.
3. Filtra los recursos activos que tienen las habilidades requeridas y los ordena por costo por hora.
4. Prueba los instantes candidatos en orden (inicio mínimo, inicio de disponibilidad de un recurso, fin de otras asignaciones) y toma el primero donde haya suficientes recursos libres, con disponibilidad completa y capacidad concurrente.
5. Si no hay horario factible, la actividad queda **pendiente** con el motivo. Nunca inventa disponibilidad.

## Algoritmo genético (RF-05)

Implementado desde cero (sin bibliotecas de optimización).

- **Cromosoma:** una permutación de los IDs de las actividades pendientes. Representa el orden en que se asignan.
- **Decodificación:** el orden se ajusta para respetar las dependencias y se asigna actividad por actividad con la misma lógica del greedy (`AlgoritmoGreedy.asignar`). Como cada asignación pasa por las comprobaciones de habilidades, disponibilidad y capacidad, un cromosoma nunca produce un conflicto de recursos; una actividad que no se puede ubicar queda pendiente. Esta decodificación hace el papel de *reparación*.
- **Población inicial:** el orden del greedy más permutaciones aleatorias, hasta completar el tamaño configurado.
- **Selección:** torneo.
- **Cruce:** OX (*order crossover*), que conserva una subsecuencia de un padre y completa con el orden del otro sin duplicados.
- **Mutación:** intercambio de dos posiciones.
- **Elitismo:** los mejores individuos pasan intactos a la siguiente generación.
- **Parada:** número máximo de generaciones o *paciencia* (generaciones consecutivas sin mejora; 0 la desactiva).
- **Reproducibilidad:** la semilla se registra con cada ejecución. Si no se indica, se genera una y se muestra.
- **Paralelismo opcional:** la evaluación de la población puede repartirse entre procesos.

### Función de aptitud (se minimiza)

```
aptitud = pendientes × 10^15
        + violaciones_duras × 10^12
        + horas_de_retraso × 10^6
        + costo_total
```

Los pesos están en `algoritmo_genetico.py` (`PESO_PENDIENTE`, `PESO_VIOLACION`, `PESO_RETRASO_HORA`). Establecen una jerarquía lexicográfica: un solo cambio en un término más importante pesa más que cualquier mejora en los siguientes.

- **Evita favorecer soluciones con muchas actividades sin asignar.** Dejar una actividad pendiente cuesta mucho más que cualquier ahorro posible de costo o retraso. Un plan más barato porque asigna menos nunca gana a uno que asigna más.
- **Distingue factibilidad de calidad.** Las violaciones duras pesan más que el retraso y el costo. La aptitud no sustituye la validación: el resultado final siempre se valida con el motor de reglas, y solo se declara FACTIBLE si no hay incidencias.

## Programación funcional (RF-06)

`transformaciones/analisis_funcional.py` implementa filtrado, ordenamiento, agrupación, transformación y métricas con funciones puras, `map`, `filter`, `reduce` y lambdas, sin variables globales mutables. Las métricas disponibles son: recursos activos, actividades por prioridad (agrupadas y contadas), actividades ordenadas, costo por recurso, tareas retrasadas y utilización por recurso.

`transformaciones/analisis_imperativo.py` implementa tres operaciones equivalentes con bucles y acumuladores. `comparacion_enfoques.py` las ejecuta sobre los mismos datos y verifica que den el mismo resultado y que los datos de entrada no cambien.

| Operación | Versión funcional | Versión imperativa |
|---|---|---|
| Filtrar recursos activos | `filter` con lambda | Bucle con `append` a una lista |
| Calcular costo total | `map` + `reduce` | Bucle con acumulador mutable |
| Agrupar actividades por prioridad | `reduce` que devuelve un diccionario nuevo en cada paso | Bucle que modifica un diccionario |

**Efectos secundarios.** La versión funcional no modifica sus entradas: cada paso devuelve valores nuevos, así que ejecutarla dos veces sobre la misma entrada da el mismo resultado y se puede razonar sobre cada función por separado. La versión imperativa modifica variables locales (acumuladores, listas y diccionarios) durante el cálculo. Aquí esa mutación es local y controlada, y por eso ambas versiones son equivalentes, pero obliga a seguir el estado paso a paso.

## Procesamiento paralelo (RF-07)

Cada evaluación genera un plan aleatorio a partir de una semilla (`base + i`) y lo valida con el motor de reglas. Es una carga independiente y limitada por CPU, así que se reparte con `ProcessPoolExecutor` (procesos, no hilos, para evitar el GIL) y no se comparte estado mutable. Ambas modalidades corren el mismo conjunto de semillas, se miden con `time.perf_counter()` y se verifica que los resultados coincidan.

```
aceleración = tiempo_secuencial / tiempo_paralelo
```

Una aceleración menor que 1 significa que el paralelo fue más lento: crear los procesos y copiarles los datos cuesta más que lo que se ahorra cuando cada evaluación es corta. El sistema lo informa y no asume que el paralelo siempre es mejor. Los errores de una evaluación se registran como fallos sin detener las demás.

## Escenarios (RF-08)

| Tamaño | Actividades | Recursos | Horizonte |
|---|---|---|---|
| Pequeño | 20 | 5 | 3 días |
| Mediano | 100 | 20 | 7 días |
| Grande | 500 | 50 | 14 días |

`generar_escenario(tamano, semilla)` usa `random.Random(semilla)`: la misma semilla produce los mismos datos, incluso entre procesos distintos; otra semilla produce datos distintos. Se generan recursos de los tres tipos, algunos inactivos, con habilidades, costos y disponibilidades variadas; actividades con las cuatro prioridades; y dependencias solo hacia actividades anteriores, lo que garantiza que no haya ciclos. Algunas actividades piden habilidades escasas, para que existan casos que no se pueden asignar.

Los escenarios se guardan y cargan en JSON (formato `escenario-sc250`) o desde SQLite. Al cargar se valida el esquema y las referencias; si hay errores se informan todos y no se carga un escenario incompleto.

## Persistencia (RF-10)

Se guardan en SQLite escenarios y ejecuciones (ID, fecha, algoritmo, parámetros, semilla, planificación resultante, métricas y diagnóstico de reglas). Las operaciones usan transacciones para no dejar registros parciales. Abrir una ejecución muestra exactamente lo guardado, sin recalcular; «Ejecutar de nuevo» la repite y muestra si el resultado coincide. Un archivo dañado produce un error controlado (`ArchivoCorrupto`) y el programa sigue funcionando.

## Experimentos y resultados

El experimento de `ejecutar_experimento()` (opción 9 del menú) corre el greedy y el genético sobre los tres tamaños con semilla 2026 y 5 repeticiones, y escribe en `Recursos/exportaciones/`:

- `experimento3_resumen.csv`: métricas de cada algoritmo por tamaño.
- `experimento3_fitness_<tamano>.csv`: aptitud por generación.

Parámetros del genético: población 30, 40 generaciones, cruce 0,9, mutación 0,15, elitismo 1, torneo de tamaño 2, paciencia 10.

| Escenario | Algoritmo | Asignadas | Pendientes | Costo total | Retraso (h) | Tiempo (s) |
|---|---|---|---|---|---|---|
| Pequeño | Greedy | 14 | 6 | 511.000 | 8 | 0,0002 |
| Pequeño | Genético | 14 | 6 | 511.000 | 0 | 0,11 |
| Mediano | Greedy | 71 | 29 | 2.571.000 | 549 | 0,002 |
| Mediano | Genético | 71 | 29 | 2.549.000 | 540 | 2,24 |
| Grande | Greedy | 408 | 92 | 13.887.500 | 5.226 | 0,06 |
| Grande | Genético | 408 | 92 | 13.816.000 | 5.159 | 77,4 |

Todas las planificaciones resultaron FACTIBLES. El genético mejora el retraso y, en los escenarios mediano y grande, el costo, pero con un costo de tiempo muy superior al del greedy. El genético no logra asignar más actividades que el greedy en ninguno de los tres escenarios. Los datos completos y su interpretación están en el artículo científico.

## Decisiones y limitaciones

- Cada recurso tiene un único intervalo de disponibilidad.
- El genético optimiza el *orden* de asignación; la asignación concreta de recursos y horarios la decide el mismo procedimiento voraz que usa el algoritmo base.
- Las actividades `completada` o `cancelada` no se planifican; una dependencia `completada` se considera cumplida.
- La interfaz es de consola y sirve solo para cargar datos, ejecutar procesos y consultar resultados.
