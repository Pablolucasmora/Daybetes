# Convenciones de Desarrollo - DayBetes

Este documento define la forma obligatoria de construir código nuevo y refactorizar código existente en DayBetes. Su objetivo es mantener una arquitectura coherente, evitar errores de seguridad y concurrencia, y hacer que funciones equivalentes tengan contratos equivalentes.

Durante una auditoría de tabla, módulo o Pull Request, este documento es el criterio de decisión. Si una decisión concreta de producto o modelo no está cubierta aquí, debe documentarse antes de implementar el código y añadirse a este documento si puede repetirse.

Las convenciones se aplican inmediatamente al código nuevo. El código existente se adapta progresivamente por tabla o módulo, sin mezclar en una misma corrección cambios funcionales no relacionados.

Durante la fase de desarrollo personal (TFG, un único desarrollador, un único usuario) no se exige una suite de tests completa. La verificación manual del comportamiento afectado es suficiente antes de dar por cerrada una tabla o módulo. Esta decisión se revisará cuando el proyecto salga de esta fase; no debe señalarse como convención faltante en auditorías mientras siga vigente.

Sí existe un conjunto **mínimo** de pruebas automáticas (decisión del usuario del 2026-11-17, auditoría general H-12): `tests/`, con `pytest`, solo sobre la lógica pura de la que depende el estudio (`domain/` y `time_utils.py`: cantidades, fracción comida, confianza y cobertura, parsers, nombre de tanda, hora exacta, zona de la petición, historial del asistente). No usan base de datos ni red y tardan menos de un segundo. El workflow las ejecuta en cada PR, junto con `scripts/check_smart_macros.py`, y un fallo bloquea el despliegue. Se ejecutan en local con `docker run --rm -v "$PWD":/w -w /w python:3.12-slim sh -c "pip install -q --require-hashes -r requirements.txt && pip install -q -r requirements-dev.txt && python -m pytest"`, o dentro del contenedor de desarrollo. Una regla nueva de `domain/` que cambie un dato del estudio lleva su prueba en el mismo cambio; el resto no lo exige.

## 0. Idioma (obligatorio)

La regla general es: **lo que se ejecuta, en inglés; lo que se lee como documentación, en español.**

| Qué | Idioma |
|---|---|
| Código: identificadores, nombres de funciones y variables, docstrings, **comentarios**, comentarios dentro de SQL, mensajes internos de excepción y de log | Inglés |
| Archivos de infraestructura y configuración: scripts de shell, workflows de GitHub Actions, Compose, Dockerfiles, unidades de systemd, plantillas de entorno (`.env.example` y similares), incluidos sus comentarios y mensajes | Inglés |
| Mensajes de commit, nombres de ramas, títulos y descripciones de Pull Requests | Inglés |
| `README.md`, `conventions/` (incluido `decisions.md`) y la memoria del TFG | Español |
| Texto que ve el usuario (interfaz y mensajes públicos de error) | Inglés (`frontend_conventions.md` §7.12, `error_conventions.md` §1). La internacionalización sigue pendiente |

- Un comentario en español en código nuevo es un defecto, no un detalle de estilo.
- El código existente se tradujo entero en octubre de 2026. Desde entonces no hay excepciones por código heredado: cualquier comentario en español que aparezca se corrige.
- Una traducción nunca se mezcla con cambios funcionales (§12.1). Una PR de traducción se verifica comprobando que el código, sin comentarios ni docstrings, no cambia.

## 1. Capas y responsabilidades

El proyecto se divide estrictamente en cuatro responsabilidades. Una capa inferior no debe conocer detalles de una capa superior.

### 1.1 Rutas y endpoints

Las funciones de `routes/`:

- reciben la petición HTTP;
- aplican las reglas de acceso del endpoint;
- extraen y validan los datos de entrada;
- convierten la entrada HTTP en dataclasses de comandos o payloads;
- abren y cierran la conexión de la unidad de trabajo;
- coordinan una o varias operaciones de servicio/CRUD;
- traducen resultados y excepciones a respuestas HTTP, HTML o JSON.

Las rutas no deben contener SQL ni duplicar reglas de persistencia. Una ruta puede decidir qué código HTTP corresponde, pero no debe decidir cómo se construye una query.

Una ruta puede llamar directamente a un CRUD cuando la operación es una única lectura o escritura sin reglas de negocio adicionales. Se introduce un servicio cuando hay coordinación de varias operaciones, una transacción compuesta, una regla de negocio no trivial o una operación que deba reutilizarse desde más de un endpoint.

Cada unidad de trabajo tiene un único coordinador raíz. Si la ruta delega la operación en un servicio, la ruta le entrega la coordinación de la unidad de trabajo y el servicio se convierte en su propietario; no se crean coordinadores paralelos para la misma operación.

### 1.2 Servicios

Las funciones de `services/` contienen casos de uso reutilizables que combinan varias operaciones o reglas de negocio.

Un servicio:

- recibe datos ya parseados y validados;
- puede coordinar varias queries;
- es dueño de la transacción si coordina una operación compuesta fuera de una ruta;
- no devuelve `HTMLResponse`, `JSONResponse` ni fragmentos HTMX;
- no debe depender de headers, cookies o detalles de la petición HTTP.

Un endpoint puede llamar directamente a `database/queries/` cuando la operación es una única lectura o escritura sin reglas de negocio adicionales. Se introduce un servicio cuando hay coordinación de varias operaciones, una transacción compuesta, una regla de negocio no trivial o una operación que deba reutilizarse desde más de un endpoint.

Si un servicio recibe una conexión, la usa como parte de la unidad de trabajo existente. No abre otra conexión salvo que su contrato documente explícitamente que es el coordinador raíz. Un servicio nunca abre una conexión adicional para consultar datos que podría obtener mediante la conexión recibida.

### 1.3 Queries y CRUD

Las funciones de `database/queries/` ejecutan SQL sobre una entidad u operación de persistencia concreta.

Un CRUD:

- recibe una conexión existente;
- recibe dataclasses o argumentos tipados, nunca datos HTTP sin parsear;
- construye y ejecuta SQL parametrizado;
- aplica filtros de propietario y visibilidad cuando forman parte de su contrato;
- respeta el contrato de commit definido en la sección 2;
- devuelve datos de dominio o resultados simples;
- no construye respuestas HTTP;
- no devuelve HTML, JSON ni interpreta headers HTMX.

#### 1.3.1 Organización de archivos en `database/queries/`

`database/queries/` no es un único archivo: un módulo por tabla física, nombrado como la tabla (`users.py`, `catalog.py`, `manual_intake.py`, `recipe.py`, `recipe_plate.py`, `tags.py`, `linked_tags.py`, `user_favorites.py`, `food_brands.py`, `intake_event.py`, `insulin_injections.py`, `insulin_brand.py`, `insulin_pen.py`, `portion_detail.py`, `meal_type_schedule.py`, `auth_sessions.py`, `auth_rate_limits.py`, ...).

- **`crud.py`** contiene únicamente helpers genéricos compartidos por varios módulos de tabla: ejecución de queries (`_execute_query`, `_execute_query_many`), el constructor seguro de `UPDATE` dinámico (`_build_update_query` y su whitelist), búsqueda difusa (`_build_fuzzy_search`), la búsqueda por palabras de las tablas de referencia (`_search_reference_foods`) y la regla de visibilidad de `catalog` y `manual_intake` (`_food_visibility_sql`). No contiene CRUD de ninguna tabla. Un helper usado por más de un módulo de tabla vive en `crud.py`, aunque físicamente resida hoy dentro del bloque de una tabla concreta; no se decide por dónde está escrito hoy sino por quién lo usa.
- Una función va en el archivo de la tabla sobre la que ejecuta su SQL. Si su `FROM`/`UPDATE`/`INSERT` principal toca la tabla puente de una relación N:M (`linked_tags`, `user_favorites`), va en el archivo de esa tabla puente, no en el de las tablas que relaciona.
- Una lectura que agrega o combina varias tablas sin tabla dueña clara (autocompletado que unifica `catalog`+`manual_intake`, rankings de uso que cruzan `portion_detail`+`intake_event`, etc.) va en **`entries.py`**, reservado para lecturas cross-entity. No se fuerza en el archivo de la primera tabla que aparece en el `FROM` porque eso es arbitrario.
- **`__init__.py`** re-exporta toda la API pública de todos los módulos de tabla y de `entries.py` (no los helpers privados de `crud.py`). El resto de la aplicación (`routes/`, `services/`, `components/`) importa siempre `from DayBetes_food.database.queries import <nombre>`, nunca del módulo de tabla concreto — así ningún punto de import fuera de `database/queries/` depende de en qué archivo vive cada query.
- Añadir una tabla nueva implica: crear su módulo, añadir sus funciones públicas al re-export de `__init__.py`, y mover a `crud.py` cualquier helper que termine siendo compartido con otra tabla.

#### 1.3.2 Columnas cualificadas en SQL

Toda referencia a una columna en una query SQL indica la tabla de la que proviene, mediante su alias o el nombre de la tabla (`entity.created_by`, `fb.label`, `c.is_published`). La regla se aplica también a las queries de una sola tabla y a los fragmentos SQL construidos por separado (cláusulas de visibilidad, filtros dinámicos, helpers de `crud.py`) que después se concatenan en una query mayor.

Motivo: una columna sin cualificar solo funciona mientras ninguna otra tabla del `FROM` tenga una columna con el mismo nombre. Añadir un `JOIN` o una columna nueva a otra tabla (por ejemplo, `created_by` en `food_brands`) convierte en `AmbiguousColumn` una query que antes funcionaba, y el fallo aparece en ejecución, no al escribir el cambio.

Excepciones, solo donde PostgreSQL no admite cualificador: la lista de columnas de un `INSERT`, las columnas destino de `SET` en un `UPDATE` y la lista de columnas de `ON CONFLICT (...)`. En un `UPDATE`, las expresiones del lado derecho del `SET`, el `WHERE` y el `RETURNING` sí se cualifican.

### 1.4 Componentes y frontend

Las funciones de `components/` reciben datos ya consultados y renderizan HTML o configuran HTMX.

Los componentes deben ser puros respecto a la base de datos:

- no importan `get_connection`;
- no abren conexiones;
- no ejecutan queries;
- no modifican datos;
- no deciden permisos de negocio;
- no convierten errores de base de datos en mensajes propios.

El componente `render_page()` y cualquier helper equivalente tampoco debe abrir conexiones implícitamente. La ruta o el servicio coordinador debe poseer la conexión y pasar al componente todos los datos necesarios.

La prohibición incluye consultas indirectas: un componente no puede llamar a una función que internamente consulte la base de datos. Los componentes reciben modelos, dataclasses o datos de presentación ya preparados.

## 2. Ciclo de vida de conexiones y transacciones

### 2.1 Dueño de la conexión

Una unidad de trabajo es el conjunto de lecturas y escrituras que deben observar una misma realidad de datos y compartir un mismo resultado transaccional. Una petición HTTP puede contener más de una unidad de trabajo independiente, pero cada unidad de trabajo utiliza una única conexión.

El endpoint o servicio coordinador raíz es el único dueño de la conexión de su unidad de trabajo y es responsable de cerrarla. Si una petición necesita realizar operaciones independientes, cada una debe tener un boundary explícito; no se reutiliza una conexión abierta accidentalmente por otra capa.

Reglas:

- Abrir la conexión en el boundary de la unidad de trabajo.
- Pasar la misma conexión a los servicios, queries y componentes que la necesiten para leer datos.
- No abrir varias conexiones para completar una misma operación lógica.
- No abrir conexiones dentro de componentes, mappers o helpers de presentación.
- No mantener conexiones en variables globales ni en `ContextVar`. La única excepción es el pool de `database/connection.py` (decisión del usuario del 2026-11-17, auditoría general H-24): `get_connection()` presta una conexión del pool para una unidad de trabajo y, al salir del bloque `with`, confirma o revierte como una conexión normal y la devuelve al pool en vez de cerrarla. El pool tiene como máximo `DB_POOL_MAX_SIZE` conexiones (20 por defecto); con todas en uso, una petición espera `DB_POOL_TIMEOUT_SECONDS` y después falla. Por eso una unidad de trabajo nunca pide una segunda conexión mientras retiene la primera: con el pool lleno se bloquearía.
- Un componente no puede ocultar una lectura de base de datos durante el renderizado.
- El middleware, la ruta, el servicio y el renderizado no deben abrir conexiones duplicadas para la misma unidad de trabajo.

### 2.2 Operaciones simples

Toda función CRUD de escritura acepta `commit: bool = True`.

- `commit=True`: el CRUD es propietario de una operación simple y debe confirmar su operación cuando termina correctamente. Si falla, revierte su propia operación y propaga la excepción, o la traduce a un error de aplicación tipado conservando la causa (§2.5). Nunca la convierte en un valor de retorno.
- `commit=False`: el CRUD participa en una transacción propiedad del llamador y no confirma ni revierte la transacción bajo ningún concepto.
- Las funciones de solo lectura siempre llaman a los helpers de query con `commit=False`.
- El valor de `commit` se propaga hasta el helper que ejecuta el cursor.

`commit=False` expresa ownership, no ausencia de transacción. Una lectura puede ejecutarse dentro de una transacción implícita de Psycopg o dentro de la transacción compuesta del llamador; la función simplemente no decide cuándo finaliza.

Se mantiene este parámetro explícito aunque Psycopg 3 permita anidar `connection.transaction()` mediante savepoints. Un savepoint anidado no equivale a confirmar una operación y puede ocultar quién es el propietario real de la transacción. La convención `commit=True/False` hace visible el ownership, garantiza que una operación compuesta sea todo-o-nada y evita que un CRUD introduzca límites transaccionales implícitos.

No se utilizará `with connection.transaction()` dentro de cada CRUD como sustituto de esta convención. Si en el futuro se necesita aislamiento parcial dentro de una operación compuesta, se añadirá un helper de savepoint explícito y documentado; nunca se obtendrá accidentalmente por anidamiento.

### 2.3 Operaciones compuestas

El endpoint o servicio que coordina varias escrituras posee la transacción:

```python
try:
    with connection.transaction():
        first_write(connection, ..., commit=False)
        second_write(connection, ..., commit=False)
except (ValidationError, NotFoundError, ConflictError) as error:
    return error_response(error)
```

El coordinador solo captura los errores de aplicación que sabe traducir a una respuesta. Una excepción SQL o de infraestructura no se captura: al salir del bloque, `connection.transaction()` ya ha revertido la operación y la excepción sigue hasta el boundary global (`error_conventions.md` §8.3 y §11).

Todas las escrituras de la operación compuesta deben confirmar o revertir juntas. Cada resultado esperado debe comprobarse inmediatamente. Si una operación devuelve `False` o `None` cuando el caso de uso requiere éxito, se lanza una excepción para provocar rollback.

### 2.4 Commit y rollback

- Un CRUD nunca hace `commit()` incondicional.
- Un CRUD nunca hace `rollback()` cuando `commit=False`.
- Un helper puede hacer `commit()` o `rollback()` únicamente cuando `commit=True` y es propietario de la operación simple.
- Un endpoint o servicio coordinador no debe llamar a `commit()` o `rollback()` manualmente si usa `connection.transaction()`.
- No se permiten `commit()` o `rollback()` huérfanos fuera de un punto explícito de ownership transaccional.
- Los cursores directos siguen exactamente estas mismas reglas.
- `db_init.py` es bootstrap de esquema y mantiene su propia transacción de arranque; queda fuera de las transacciones CRUD de la aplicación.

No se considera válido llamar a un CRUD con `commit=True` desde una operación compuesta para “dejar confirmado” uno de sus pasos. Si se necesita esa semántica, debe diseñarse como una unidad de trabajo diferente o mediante un savepoint explícito documentado. Los savepoints no sustituyen el ownership de la transacción externa ni realizan un commit real.

### 2.5 Errores dentro de una transacción propia

Un fallo SQL o de infraestructura **siempre se propaga como excepción**, en los dos modos. Lo único que cambia entre ellos es quién revierte:

- En modo propietario (`commit=True`), el helper o el CRUD hace `rollback()` de su propia operación y **relanza** la excepción. Antes puede traducirla a un error de aplicación tipado cuando su contrato lo define (por ejemplo, `UniqueViolation` → `ConflictError`, §6.2), conservando la causa con `raise ... from exc`.
- En modo caller-owned (`commit=False`), propaga la excepción sin hacer `rollback()`. Revierte quien posee la transacción (§2.3, §2.4).

Ningún helper ni CRUD convierte un fallo en un valor de retorno. `None`, `False` y `[]` solo significan lo que define el contrato de la función: "no hay fila", "la operación no es aplicable" o "no hay resultados" (§3.3, §3.4). Nunca significan "ha fallado". Tampoco se registra la excepción al relanzarla. El log se escribe una sola vez, en el boundary que la convierte en respuesta (`error_conventions.md` §10.3).

El rollback de los helpers genéricos (`_execute_query`, `_execute_query_many`) se deriva únicamente de `commit`. No existe un parámetro por call site que lo cambie, para que nadie pueda configurarlo mal. Un argumento así ya causó el defecto que corrigió la decisión 2026-09-22. Un default "siempre rollback" convertía todas las lecturas, que llaman con `commit=False`, en infractoras de §2.4. Además, dentro de un `connection.transaction()` producía `ProgrammingError: Explicit rollback() forbidden within a Transaction context`, que enmascaraba el error real. Una función que necesite un tratamiento propio (traducir una violación de unicidad, por ejemplo) captura la excepción que le llega del helper. No reimplementa el helper.

Los errores de aplicación se clasifican así:

- `ValidationError`: entrada o combinación de valores inválida.
- `NotFoundError`: el recurso no existe o no es visible para el contexto autorizado.
- `ConflictError`: unicidad, versión obsoleta o conflicto de estado.
- Excepción SQL/infraestructura: fallo técnico que debe propagarse hasta el boundary correspondiente.

El coordinador no debe convertir indiscriminadamente todas estas categorías en `ValueError`.

**Para saber más sobre las convenciones de errores leer `error_conventions.md`**

## 3. Tipado de datos, firmas y nomenclatura

### 3.1 Dataclasses

Se abandona el uso de diccionarios planos como contrato entre capas.

- Toda conversión de una fila SQL a un objeto de dominio debe usar una dataclass de lectura.
- Todo payload que viaje de una ruta a un servicio o CRUD debe usar una dataclass de comando/update.
- Una dataclass de request representa datos HTTP ya parseados y validados, pero no debe cruzar directamente a la capa de persistencia.
- Una dataclass de comando representa la intención del caso de uso y no conoce headers, cookies ni nombres de campos específicos de un formulario.
- Una dataclass de lectura/dominio representa datos que salen de persistencia y puede utilizarse para renderizar o serializar una respuesta.
- Una dataclass de update representa únicamente los campos modificables de una entidad.
- Las dataclasses centralizan conversión de `REAL`, `Decimal`, `NULL`, fechas y booleanos.
- Los campos opcionales deben declararse como opcionales; no representar opcionalidad mediante claves ausentes ambiguas.
- Los datos HTTP se convierten a dataclass después de validar la entrada y antes de llamar al servicio/CRUD.
- Las respuestas JSON pueden serializar dataclasses mediante un mapper explícito; no se devuelve directamente una fila de psycopg.

La separación mínima recomendada es:

```text
HTTP input -> Request dataclass -> Command/Update dataclass -> CRUD
SQL row -> mapper -> Read/Domain dataclass -> component o respuesta JSON
```

No es obligatorio crear una dataclass distinta cuando dos capas tienen exactamente el mismo contrato, pero esa equivalencia debe ser deliberada y no consecuencia de pasar un diccionario o un objeto HTTP sin transformar.

Ejemplo:

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class RecipeUpdate:
    name: str | None = None
    meal_type: str | None = None
    notes: str | None = None
```

### 3.2 Acceso a filas SQL

- Usar `row["column"]` para columnas obligatorias del contrato SQL.
- Usar `row.get("column")` exclusivamente para columnas opcionales o nullable.
- Si una columna obligatoria falta, debe producirse un error de contrato, no un valor por defecto silencioso.
- Las conversiones repetidas de filas se centralizan en mappers.
- No repetir por todo el proyecto expresiones como `float(row.get("amount_g") or 0.0)` sin decidir si `NULL` significa cero o ausencia.

### 3.3 Funciones CRUD

Usar los siguientes verbos:

- `create_<entity>`: crea una fila y devuelve siempre su ID en los CRUD base. Un servicio puede recuperar y devolver la dataclass completa si el caso de uso lo necesita.
- `get_<entity>`: obtiene una entidad individual y devuelve su dataclass o `None` si no es visible/no existe según el contrato de lectura.
- `list_<entities>`: devuelve siempre `list`; una lista vacía significa “sin resultados”.
- `update_<entity>`: modifica una entidad existente.
- `delete_<entity>`: elimina físicamente cuando la entidad no es archivable.
- `archive_<entity>`: aplica soft-delete.
- `restore_<entity>`: elimina el soft-delete.

No introducir `add_`, `fetch_`, `find_`, `remove_` o `save_` para operaciones equivalentes nuevas.

### 3.4 Contrato de escrituras y “no encontrado”

- `create_*` devuelve el identificador u objeto creado.
- En todos los verbos, y sea cual sea `commit`, un fallo SQL o de infraestructura lanza excepción (§2.5). Nunca se representa con `None`, `False` o `[]`.
- `update_*`, `delete_*`, `archive_*` y `restore_*` devuelven `True` cuando modifican la fila.
- Devuelven `False` únicamente cuando la fila visible y autorizada existe, pero la operación no es aplicable por una regla de negocio idempotente, por ejemplo archivar una fila ya archivada.
- Si el identificador no existe, la operación lanza `NotFoundError` cuando el contrato necesita distinguir ese caso.
- Si la fila existe pero no pertenece al usuario y no debe revelarse, la query mutadora debe producir el mismo resultado externo que un recurso inexistente: `NotFoundError` o un resultado equivalente que el endpoint traduzca a `404`.
- No usar `False` indistintamente para “ID inexistente”, “sin permiso”, “ya archivado” y “fallo SQL”.
- Dentro de una operación compuesta, un `False` inesperado se convierte en excepción para provocar rollback.

Un update parcial debe representar de forma inequívoca tres estados: campo ausente (no modificar), campo presente con `None` (guardar `NULL` cuando el campo lo permita) y sentinel `CLEAR` (borrado explícito cuando el contrato lo diferencie). No se puede recuperar esta distinción leyendo una clave opcional de un `dict` sin un contrato adicional.

### 3.5 Parámetros

- Usar `user_id` en todo el código Python: nombres de parámetros, variables locales, claves de payloads, parámetros SQL, campos de dataclasses y nombres expuestos por los mappers, aunque la columna física heredada se llame `users_id`.
- El literal `users_id` solo puede aparecer en SQL, `schema.py`, migraciones/bootstrap y documentación que describa el esquema físico. Cuando una fila SQL se expone fuera de la capa de persistencia, debe mapearse a `user_id` o seleccionarse mediante un alias `users_id AS user_id`.
- No renombrar automáticamente `created_by`: representa el actor/creador y no es necesariamente equivalente al propietario actual `user_id`.
- Usar nombres explícitos: `catalog_id`, `manual_intake_id`, `recipe_id`, `intake_event_id`.
- No usar un parámetro genérico `id` cuando el concepto pueda confundirse.
- Mantener el orden: `connection`, contexto de usuario, identificador de entidad, payload, opciones como `commit`, `limit` y `offset`.
- Los updates de entidad reciben un payload dataclass. Las operaciones especializadas pueden tener argumentos explícitos si ejecutan una acción distinta, no si son otro update equivalente.
- No usar `**kwargs` para campos de tablas; los campos aceptados deben estar tipados y validados.
- Las funciones que reciben una conexión deben usar el tipo común de conexión del proyecto cuando exista; no crear wrappers incompatibles por módulo.

### 3.6 Paquete `domain/` y ubicación de los mappers

`DayBetes_food/domain/` es el único lugar donde viven los enums de dominio (§4.1) y las dataclasses de lectura/comando/update (§3.1). `domain/` no importa psycopg, rutas ni componentes: es código puro, sin dependencias de infraestructura ni de presentación.

- `domain/constants.py`: enums de dominio (§4.2).
- Un módulo por entidad con sus dataclasses, por ejemplo `domain/insulin.py` para `insulin_injections`.
- Un módulo de reglas compartidas por varias entidades, cuando la regla la usan dos o más: `domain/nutrition.py` contiene los límites de nutrientes, el parser numérico y el de smart macros que comparten `catalog` y `manual_intake` (decisión 2026-09-25). Una entidad no importa reglas del módulo de otra entidad.

Los **mappers de fila SQL a dataclass viven en la capa de persistencia** (`DayBetes_food/database/mappers.py`), nunca en `domain/`: conocen nombres físicos de columna (`users_id` → `user_id`, §3.5) que el dominio no debe conocer. `auth/models.py` es anterior a esta convención y mantiene sus mappers junto a las dataclasses porque es un módulo cerrado y específico de autenticación; no es precedente para código nuevo.

Las etiquetas visibles y las imágenes asociadas a un enum (por ejemplo las rutas de imagen de `InjectionZone`) son un mapper de presentación y siguen en `components/`, nunca en `domain/`.

```text
domain/constants.py   -> enums de dominio
domain/<entidad>.py    -> dataclasses de esa entidad
database/mappers.py   -> fila SQL -> dataclass (conoce nombres físicos)
components/<algo>.py  -> dataclass/enum -> etiqueta o imagen (presentación)
```

## 4. Constantes de dominio

### 4.1 Fuente única de verdad

Un valor se modela como enumeración cuando pertenece a un conjunto cerrado y conocido de opciones. Ejemplos: tipos de comida, zonas de inyección, tipos de insulina, estados de eventos, Nutriscore y modos internos de navegación. También son conjuntos cerrados la categoría de un alimento (`catalog.category`), los estados físicos del alimento (`catalog.initial_state` y `portion_detail.final_state`, que comparten un único enum), los métodos de cocción (`portion_detail.cooking`) los métodos de conservación (`portion_detail.conservation`), la madurez de una fruta (`portion_detail.ripeness`, `Ripeness`, `study_conventions.md` §6.3) y el índice glucémico declarado de un plato manual (`manual_intake.glycemic_index`, `measurement_conventions.md` §5.5): que se prevea añadirles valores no los convierte en abiertos, porque solo se amplían de forma deliberada cambiando el enum en el código, con la revisión conjunta de §4.4. El criterio que separa un conjunto cerrado de uno abierto está en §4.5.

Los enums de dominio se declaran en un módulo central, `DayBetes_food/domain/constants.py` (§3.6). Ese módulo no debe importar rutas, componentes ni la base de datos. Las dataclasses que usan estos enums viven en el módulo de su entidad dentro de `domain/`, por ejemplo `InsulinType` e `InjectionZone` se declaran en `domain/constants.py` y se consumen desde `domain/insulin.py`.

Cada concepto tiene un único enum. No se crean listas paralelas del mismo concepto en `routes/`, `components/`, `crud.py` y `schema.py`.

### 4.2 Implementación obligatoria

Los enums persistibles deben ser compatibles con texto para poder validarse y serializarse de forma predecible:

```python
from enum import Enum, unique


@unique
class MealType(str, Enum):
    BREAKFAST = "breakfast"
    BRUNCH = "brunch"
    LUNCH = "lunch"
    AFTERNOON_SNACK = "afternoon_snack"
    DINNER = "dinner"
    SNACK = "snack"
    RESCUE = "rescue"
```

Reglas de implementación:

- El nombre de la clase usa PascalCase y describe el concepto singular: `MealType`, `InsulinType`, `EventState`.
- Los miembros usan MAYÚSCULAS con guion bajo: `AFTERNOON_SNACK`.
- Los valores (`.value`) son los códigos estables que se almacenan o transmiten: minúsculas, ASCII y `snake_case` cuando corresponda.
- Los valores persistidos no se renombran por motivos cosméticos. Cambiar un valor requiere migración de datos.
- Si un conjunto que ya tiene datos guardados pasa a ser enum y sus códigos no siguen el formato anterior (por ejemplo, `mashed/creamy`, `boiled-al-dente` o `freshly-made`), el enum conserva los códigos existentes tal cual: prevalece la regla de no renombrar. Los valores que se añadan después sí siguen el formato.
- `@unique` es obligatorio para impedir aliases accidentales.
- Las etiquetas visibles al usuario no forman parte del valor persistido. Se mantienen en un mapper o diccionario de presentación separado.
- Los enums no contienen lógica de rutas, SQL, HTML ni traducciones dependientes de un componente.

### 4.3 Uso entre capas

- Los endpoints convierten el texto recibido a enum en el boundary de entrada:

```python
try:
    meal_type = MealType(raw_meal_type)
except ValueError as exc:
    raise ValidationError("Invalid meal type") from exc
```

- Un valor no perteneciente al enum produce un error de validación (`422`), no un fallback silencioso.
- Los servicios reciben enums ya validados, no strings arbitrarios.
- Las dataclasses de dominio usan el tipo enum, no `str`, para campos cerrados.
- Al construir parámetros SQL se usa siempre `enum_value.value`.
- Al leer SQL, el mapper convierte el código persistido de nuevo al enum. Un valor desconocido debe producir un error de integridad/configuración, no ignorarse.
- Los componentes generan sus opciones recorriendo el enum y usan un mapper independiente para las etiquetas.
- Los endpoints y componentes no escriben literales sueltos como `"rapid"`, `"basal"`, `"planned"` o `"consumed"`.

### 4.4 Refuerzo en la base de datos

La base de datos debe reflejar los valores cerrados mediante un `CHECK` explícito o una restricción equivalente:

```sql
CHECK (state IN ('planned', 'consumed'))
```

La lista del `CHECK` debe coincidir exactamente con los valores `.value` del enum. PostgreSQL no se considera la fuente de verdad del concepto: el enum central define el contrato de aplicación y el constraint SQL lo refuerza.

Añadir, eliminar o cambiar un valor requiere revisar conjuntamente:

1. El enum central.
2. El schema y la migración.
3. Los mappers y dataclasses.
4. Las validaciones y servicios.
5. Los formularios y etiquetas visibles.
6. Los datos existentes afectados.
7. La validación de aceptación y persistencia.

### 4.5 Enumeraciones abiertas

Un valor que el usuario, un administrador o una fuente externa pueda ampliar no se modela como `Enum` de Python ni como `CHECK` cerrado.

"Ampliar" significa añadir un valor como cambio de datos, sin tocar el código: desde la interfaz (por ejemplo, un selector con "Add"), desde una herramienta de administración o al importar de una fuente externa. Un conjunto al que solo se añaden valores editando el código es cerrado (§4.1), aunque se espere que crezca.

Debe almacenarse en una tabla de catálogo con, como mínimo:

- identificador;
- código estable;
- etiqueta visible;
- indicador `is_active`;
- timestamps cuando proceda.

Los valores iniciales pueden cargarse mediante bootstrap o migración, pero añadir uno nuevo debe ser un cambio de datos, no un cambio obligatorio de código.

En esta categoría entran actualmente dos conceptos:

| Concepto | Columnas | Estado |
|---|---|---|
| Marcas de comida | `catalog.brand_id` → `food_brands` | Catálogo implementado (`code`, `label`, `is_active`) |
| Subtipos de comida | `catalog.subtype`, `manual_intake.subtype` | Texto libre; catálogo pendiente |

El origen de un plato manual (`manual_intake.origin`) salió de esta tabla el 2026-10-09: no es una enumeración abierta, sino **texto libre normalizado** con autocompletado (§11.2.3). Un catálogo global expondría a todos los usuarios lugares y personas que solo tienen sentido para uno ("abuela Geno").

Un concepto entra o sale de esta tabla solo por decisión explícita, y se actualiza aquí en el mismo cambio. Las listas Python existentes de los conceptos pendientes solo pueden actuar como datos iniciales mientras se completa el catálogo.

### 4.6 Enumeraciones técnicas

Las whitelists internas también son conjuntos cerrados, aunque el usuario no los introduzca. Ejemplos: tablas permitidas para updates, campos actualizables, tipos de entidad y expresiones SQL raw.

- Deben centralizarse igual que los enums de dominio.
- Se validan antes de construir SQL o seleccionar una estrategia.
- No se exponen como opciones editables al usuario.
- Añadir un valor requiere revisar seguridad y queries.

### 4.7 Constantes de configuración

Límites, tamaños de página, ventanas temporales y nombres de cookies se definen una sola vez en configuración. No repetir números mágicos en endpoints o componentes.

## 5. Seguridad, autenticación, autorización y ownership

### 5.1 Autenticación

El middleware global valida la sesión y establece el usuario de la petición. Cada endpoint debe pertenecer claramente a una de estas categorías:

- público;
- requiere usuario autenticado;
- requiere usuario autenticado y ownership del recurso;
- requiere un permiso o rol adicional, si se introduce ese modelo.

No duplicar validaciones de sesión de forma distinta en cada ruta. Un endpoint puede comprobar explícitamente la ausencia de usuario cuando necesita una respuesta distinta, pero debe respetar el mismo contrato de códigos.

### 5.2 CSRF y rate limiting

- Toda petición que no use un método de lectura (`GET`, `HEAD`, `OPTIONS`) requiere el token CSRF definido por el middleware. La lista es de métodos seguros, no de inseguros, para que un método no previsto quede protegido por defecto. Una escritura nunca se hace por un método de lectura (§9.2).
- El token debe coincidir con la cookie (*double submit*) y con el guardado en la sesión, comparados en tiempo constante.
- Ninguna ruta queda sin token. Los formularios que se envían antes de haber sesión (`/auth/login/submit` y `/auth/register/submit`, en `SESSIONLESS_FORM_PAGES`) solo comprueban que coincida con la cookie, y si falla se vuelve a su página con un token válido.
- Añadir un formulario a esa lista requiere justificarlo y documentarlo. No se desactiva CSRF dentro de una ruta individual.
- El rate limiting es obligatorio para login, registro, recuperación de credenciales y cualquier endpoint externo costoso o susceptible de abuso.
- La clave de rate limiting debe combinar el identificador de operación con una identidad suficientemente estable, normalmente IP normalizada e identificador normalizado cuando exista. Cómo se obtiene y normaliza la IP se define en `infra_conventions.md` §9.
- Los límites, ventanas y bloqueos se configuran mediante variables de entorno validadas al arrancar.
- Un bloqueo por rate limit devuelve `429` cuando el cliente necesita distinguirlo; no se devuelve `500` ni un `200` ambiguo.
- Los mensajes de autenticación no deben revelar si existe un usuario concreto.

### 5.2.1 Atajos del iPhone: token personal (decisión del usuario del 2026-11-29)

Para registrar en segundos un rescate (desde el 2026-12-24), un gel o una bebida desde un atajo del iPhone o del Apple Watch, sin abrir la web (`frontend_conventions.md` §9.16). Es la única forma de entrar que no es la sesión del navegador, y por eso es una categoría propia de §5.1: **requiere un token de atajo**.

- **Rutas.** Solo las de `/shortcut/` (`SHORTCUT_PATH_PREFIX`), y solo dos: `GET /shortcut/foods?list=rescue|exercise|drinks` (los alimentos de esa pestaña del pop-up del rayo: los que tienen su etiqueta de sistema o ya se comieron en ese tipo de comida, `frontend_conventions.md` §9.6) y `POST /shortcut/log` (registrar una toma). El token no sirve para ninguna otra ruta, ni una sesión del navegador sirve para estas: el middleware las trata aparte.
- **Cómo viaja.** En la cabecera `Authorization: Bearer <token>`, nunca en la URL ni en el cuerpo. No usa cookies, así que no lleva CSRF (excepción documentada a §5.2): un navegador nunca envía esa cabecera por su cuenta, que es lo que CSRF protege.
- **El token.** `generate_token()` (48 bytes) y en la base solo su `hash_token` (§11.2.13). Se enseña una vez, al crearlo, y no se puede volver a ver. Uno revocado o que no existe responde `401`, siempre con el mismo mensaje.
- **Límites** (variables de entorno, §5.2). Por IP, los intentos con un token inválido, con la misma tabla y la misma regla que el login (`auth_rate_limits`, clave `shortcut:<ip>`): `SHORTCUT_AUTH_ATTEMPTS` en `SHORTCUT_AUTH_WINDOW_SECONDS`, y bloqueo de `SHORTCUT_AUTH_BLOCK_SECONDS`. Por usuario, `SHORTCUT_LOG_MAX_PER_HOUR` registros. Al pasarse, `429`.
- **Respuestas.** JSON, con el formato de error común (§6) y `X-Request-ID`. `GET /shortcut/foods` responde `{"foods": [{"key": "catalog:12", "name": "Gel Maurten"}], "menu": {"Gel Maurten": "catalog:12"}}`: `menu` es lo que el atajo enseña, con los nombres repetidos desambiguados con la marca. `POST /shortcut/log` recibe `{"food": "catalog:12", "list": "exercise", "tapped_at": "<ISO 8601 con zona>", "request_id": "<id del toque>"}` y responde `201` con `{"name": ..., "meal_type": ...}`, o `200` con lo mismo si ese `request_id` ya se registró.
- **Recetas base** (decisión del usuario del 2026-11-30, `measurement_conventions.md` §4.7). `GET /shortcut/foods` incluye las recetas base de la lista, con la clave `recipe:<id>`, y `POST /shortcut/log` las acepta: entra su ración. Una receta que no es base responde `404`, como un alimento que no se ve.
- **Idempotencia.** `request_id` (de 8 a 64 caracteres de `A-Za-z0-9._:+-`; la app Atajos no sabe generar un UUID, así que es la hora con milisegundos y un número aleatorio) lo genera el atajo una vez por toque y lo reenvía igual si no hubo conexión, así que un reenvío nunca duplica la toma (`uq_intake_event_users_id_shortcut_request_id`).
- **Hora.** `tapped_at` es la del toque, no la de llegada. Se rechaza (`422`) si es más de 5 minutos futura o de hace más de 7 días.
- **Registro** (§8.3). Una línea `INFO` por toma con el usuario, el id del token y la lista; nunca el token ni el alimento.

### 5.3 Ownership dentro de SQL

Las queries de lectura privada y todas las queries mutadoras que operen sobre datos de usuario deben recibir `user_id` e incluirlo en la cláusula SQL correspondiente.

Ejemplo conceptual:

```sql
UPDATE intake_event
SET name = %(name)s
WHERE id = %(event_id)s
  AND users_id = %(user_id)s
RETURNING id;
```

Está prohibido hacer un `SELECT` por ID, obtener el registro y comprobar posteriormente en Python si pertenece al usuario cuando la restricción pueda expresarse en SQL.

### 5.4 Recursos ajenos

- Un recurso ajeno que no deba revelar su existencia se trata como inexistente hacia el cliente.
- El endpoint devuelve `404`, no `403`, para ese caso.
- La capa interna puede registrar o clasificar el motivo sin exponerlo en la respuesta.
- La función no debe devolver datos privados antes de comprobar ownership.

### 5.5 Rutas públicas y cabeceras de seguridad

- Las rutas que no exigen sesión se deciden en `main.py` con prefijos que **terminan en `/`** (`/auth/`, `/css/`, `/js/`, `/images/`) más una lista de rutas exactas. Un prefijo sin barra haría pública por accidente una ruta futura como `/authors`.
- Toda respuesta de la app lleva `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Strict-Transport-Security` y `Content-Security-Policy`, puestas por `security_headers.py`: el middleware exterior las pone en todas, también en las que responde por sí solo el de autenticación y en los estáticos; las que nacen fuera de él (cuerpo demasiado grande y error inesperado) las añaden ellas.
- La `Content-Security-Policy` (decisión 2026-11-17, auditoría general H-18) es una segunda barrera, no la principal: el escapado del HTML sigue siendo obligatorio. Limita los orígenes de scripts, estilos y conexiones a la propia app y a los CDN que cargan las páginas, y prohíbe `object`, `base` ajeno, formularios hacia otros orígenes y que la app se incruste en marcos. Mientras las páginas usen manejadores en línea (`onclick=`, `Script` con código, `hx-on`), admite `'unsafe-inline'` y `'unsafe-eval'` en scripts. Pasar a una política con `nonce` exige quitar antes esos manejadores; es requisito de la fase 2 (contenido de otros usuarios).
- Un script o estilo de un origen nuevo se añade a la política en el mismo cambio que lo introduce.
- **Tamaño del cuerpo** (auditoría general H-31). `body_limit.py` corta una petición cuyo cuerpo supera 1 MB, o el de las fotos del asistente en `/assistant/message` (cuatro fotos al máximo más 1 MB) o el del CSV de LibreView en `/glucose/import` (25 MB más 1 MB), antes de que Starlette la lea entera: por su `Content-Length` o contando los bytes si no lo declara. Responde `400 malformed_request` por el canal de errores (`error_conventions.md` §7.1). Una ruta nueva que reciba archivos declara su límite en ese módulo.

## 6. Concurrencia e idempotencia

Esta sección define cómo debe comportarse el sistema cuando dos peticiones acceden o modifican los mismos datos al mismo tiempo, o cuando una petición se repite por reintento del navegador, HTMX, una red inestable o un cliente externo.

No todas las entidades necesitan el mismo nivel de protección. En cada operación se identifica primero el tipo de colisión posible y después se aplica la estrategia mínima que garantice la integridad requerida. La existencia inicial de un único usuario no elimina los reintentos, los dobles envíos ni las peticiones simultáneas desde varias pestañas.

### 6.1 Unicidad

La base de datos es la autoridad definitiva sobre unicidad.

- No usar el patrón “comprobar si existe en Python y después insertar” como garantía de unicidad.
- Las comprobaciones previas solo pueden mejorar el mensaje de usuario; nunca sustituyen una constraint.
- Todo conflicto de constraint se traduce a `ConflictError` y posteriormente a HTTP `409`.
- La condición de unicidad debe incluir todos los campos que formen parte del concepto de duplicado.
- Las comparaciones que ignoren mayúsculas, espacios o valores vacíos deben usar un índice de expresión coherente con la normalización aplicada por Python.
- En entidades con soft-delete, los índices únicos deben ser parciales y contener `WHERE deleted_at IS NULL`.
- La unicidad debe contemplar también el contexto del propietario cuando el recurso sea privado por usuario.
- Toda constraint de unicidad debe tener un nombre estable y documentar qué regla de negocio protege.

### 6.2 Tratamiento de conflictos de unicidad

Una violación de unicidad no se convierte en un error genérico:

- El CRUD o servicio identifica el conflicto como `ConflictError`.
- El endpoint lo traduce a HTTP `409`.
- El mensaje no revela datos privados de otro usuario.
- No se ejecuta una inserción alternativa automática sin documentar su semántica.
- Dentro de una operación compuesta, el conflicto provoca rollback de toda la operación.

Cuando una operación puede terminar correctamente creando una fila o encontrando una fila equivalente ya existente, el resultado no se representa con un `bool` ambiguo:

```python
from enum import Enum


class CreationResult(str, Enum):
    CREATED = "created"
    ALREADY_EXISTED = "already_existed"
```

El CRUD devuelve `CreationResult` o una dataclass que lo contenga. El servicio decide si `ALREADY_EXISTED` es éxito idempotente, `409` o una actualización, según el contrato de la operación.

### 6.3 `ON CONFLICT`

Las operaciones repetibles o susceptibles de peticiones duplicadas usan SQL nativo:

- `ON CONFLICT DO NOTHING` cuando repetir debe ser un no-op.
- `ON CONFLICT DO UPDATE` cuando repetir debe actualizar el mismo recurso.
- La operación debe documentar si devuelve el estado anterior o posterior.
- `DO UPDATE` solo modifica los campos incluidos en el comando y no destruye valores que la petición no pretendía cambiar.
- Las operaciones repetibles deben producir el mismo estado final ante el mismo comando.

Las operaciones toggle deben evitarse para acciones que puedan reintentarse. Preferir `set_favorite(value)` frente a `toggle_favorite()` cuando el cliente pueda repetir la petición.

### 6.4 Idempotencia y reintentos

Una operación es idempotente cuando ejecutarla varias veces produce el mismo estado final que ejecutarla una sola vez.

Cada operación repetible debe definir uno de estos comportamientos:

- repetición como no-op correcto;
- actualización del mismo recurso al mismo estado;
- conflicto `409`;
- error por estado incompatible.

Deshabilitar botones en el frontend evita algunos dobles envíos, pero nunca sustituye la protección del servidor.

Las idempotency keys se reservan para operaciones expuestas a clientes externos, webhooks o reintentos distribuidos que no puedan resolverse con constraints, estados condicionales y `ON CONFLICT`. Si se implementan, se asocian al usuario y operación, se almacenan durante el periodo de reintento y una reutilización con parámetros distintos produce conflicto.

### 6.5 Operaciones compuestas

Las operaciones que modifican varias tablas usan una única transacción. Si necesitan garantizar exclusión o evitar lecturas obsoletas, deben documentar el nivel de aislamiento o el bloqueo utilizado.

Reglas:

- El coordinador abre `connection.transaction()`.
- Todos los CRUD internos reciben `commit=False`.
- Los resultados inesperados se convierten inmediatamente en excepciones.
- Un fallo revierte todas las escrituras de la operación.
- No se confirma una tabla y se continúa con otra fuera de la transacción.
- La operación documenta qué ocurre si una parte ya estaba aplicada.

### 6.6 Lectura seguida de escritura

El patrón “leer estado, comprobar en Python y escribir” puede permitir que dos peticiones tomen la misma decisión. Cuando sea posible, la condición debe formar parte del `UPDATE`:

```sql
UPDATE intake_event
SET state = %(new_state)s,
    updated_at = NOW()
WHERE id = %(event_id)s
  AND users_id = %(user_id)s
  AND state = 'planned'
RETURNING id;
```

En una entidad sin versionado, si este `UPDATE` devuelve cero filas se sabe que la operación no se aplicó, pero no se puede distinguir si el estado incompatible era anterior o resultado de una carrera concurrente. En ese caso se devuelve el conflicto de negocio definido por la operación, normalmente `409`, sin afirmar que se haya detectado una carrera concreta.

### 6.7 Actualizaciones concurrentes del mismo recurso

`ON CONFLICT` resuelve colisiones de creación, pero no evita que dos clientes sobrescriban silenciosamente el mismo recurso.

- Las entidades con transiciones críticas o snapshots clínicos deben usar control de concurrencia optimista.
- Se preferirá una columna `version INTEGER NOT NULL DEFAULT 1` que se incremente en cada update.
- En una entidad versionada, primero se obtiene la fila visible y autorizada junto con su versión.
- El estado de negocio se valida sobre esa fila ya leída.
- El update debe incluir la versión esperada en el `WHERE` y devolver la nueva versión:

```sql
UPDATE resource
SET state = %(state)s,
    version = version + 1
WHERE id = %(resource_id)s
  AND users_id = %(user_id)s
  AND version = %(expected_version)s
RETURNING id, version;
```

**Qué cuenta como "crítico"**: en una aplicación monousuario donde las escrituras concurrentes sobre una misma fila solo pueden llegar del propio usuario (pestañas o dispositivos duplicados, nunca otro actor), `version` no es obligatorio por defecto. Se añade cuando la transición es irreversible o tiene efecto en otra tabla que no pueda deshacerse con un simple `UPDATE` (p. ej. la creación automática de una fila en otra entidad al confirmar). No usar `version` no exime de filtrar por estado esperado en el `WHERE` cuando la transición lo requiera (ver `confirm_intake_event` como ejemplo ya conforme). Este criterio se revisará si la aplicación pasa a admitir edición concurrente de la misma fila por varios usuarios (ver `intake_event`, `conventions/decisions.md`, 2026-09-08).

- Si no se actualiza ninguna fila por una versión obsoleta, se lanza `ConflictError` y el endpoint devuelve `409`.
- Si el update no devuelve fila, una comprobación protegida por ownership distingue `NotFoundError` de `ConflictError`; nunca se consulta el recurso sin filtros de visibilidad.
- Cualquier escritura que cambie la versión entre la lectura y el update se considera conflicto, independientemente de cuándo ocurriera.
- La versión se incrementa en cada actualización relevante. Si se modifican hijos de un agregado crítico, el coordinador decide si también incrementa la versión de la raíz.
- Para datos no críticos puede aceptarse “última escritura gana”, pero debe quedar documentado por entidad; no es el comportamiento implícito por defecto.
- No usar `updated_at` como versión si su precisión o zona horaria no garantizan detectar dos escrituras cercanas. Si se usa temporalmente, debe documentarse como deuda de migración.

### 6.8 Locks y aislamiento

Se puede utilizar `SELECT ... FOR UPDATE` cuando una operación necesite leer una fila, calcular un nuevo estado y mantenerla protegida durante ese cálculo.

- Debe ejecutarse dentro de una transacción explícita.
- Debe utilizar la misma conexión durante toda la operación.
- Debe aplicar ownership y visibilidad.
- Debe mantener el lock el menor tiempo posible.
- Las operaciones que bloqueen varias filas deben adquirirlas siempre en el mismo orden.
- No se usan locks por reflejo cuando un update condicional o el control optimista es suficiente.
- El nivel de aislamiento se modifica solo para una operación justificada, no globalmente.

### 6.9 Agregados y tablas relacionadas

Una tabla sin propietario directo, como `portion_detail`, hereda ownership y consistencia de su aggregate root:

- la query valida el ownership del destino mediante `JOIN` o `EXISTS`;
- el origen se valida aparte según sea público, propio o no visible;
- la modificación del hijo y cualquier actualización de la raíz comparten transacción;
- una modificación del hijo no puede modificar indirectamente el agregado de otro usuario;
- si la raíz usa `version`, se documenta si las modificaciones de hijos incrementan esa versión.

### 6.10 Última escritura gana

“Última escritura gana” solo se permite para datos donde perder una modificación concurrente sea aceptable, como preferencias visuales o filtros de interfaz.

No se acepta por defecto para estados clínicos, dosis, cantidades consumidas, snapshots, eventos confirmados ni históricos. Cada excepción debe documentarse por campo u operación.

### 6.11 Nivel de aplicación

Durante la primera fase, con un único usuario, no es obligatorio añadir `version` a todas las tablas ni crear una infraestructura global de idempotency keys. Sí son obligatorios desde el principio:

- constraints de unicidad;
- `ON CONFLICT` cuando corresponda;
- transacciones para operaciones compuestas;
- estados condicionales en transiciones sensibles;
- protección frente a dobles envíos y reintentos básicos.
- constraints de integridad para valores imposibles;
- unicidad compatible con soft-delete;
- ownership preparado en el modelo y las queries;
- timestamps y unidades coherentes;
- migraciones idempotentes y verificables.

La auditoría clínica completa, los snapshots inmutables, el versionado optimista general, los locks explícitos y las idempotency keys globales se incorporan cuando la operación sea crítica o cuando se habilite concurrencia real entre clientes. Esta es la política de fases común para concurrencia y persistencia; no se duplica en la sección 11.

## 7. Validación y normalización de entrada

La validación garantiza que los datos que llegan al dominio tienen una estructura, tipo y significado válidos antes de ejecutar una operación de persistencia. El servidor es siempre la autoridad final. HTML y JavaScript solo mejoran la experiencia de usuario.

### 7.1 Pipeline obligatorio

Toda entrada debe seguir este orden:

```text
Petición HTTP -> extracción -> normalización -> parseo -> validación individual
-> validación cruzada del payload -> dataclass Request/Command -> servicio o CRUD
```

No se ejecutan queries ni se modifican datos durante la validación sintáctica o del payload. Las reglas que dependan del estado actual de la base de datos pertenecen al servicio o caso de uso y se ejecutan después de construir el comando limpio.

- Validar en helpers reutilizables, no mediante lógica ad-hoc por endpoint.
- Normalizar espacios antes de comprobar campos obligatorios.
- Las cadenas opcionales vacías se convierten uniformemente en `None`.
- Los números se parsean con un helper común que valida formato, finitud, rango y signo.
- Los booleanos solo aceptan valores explícitos. Un valor desconocido produce `422`.
- Las opciones cerradas se validan contra enums/constants centrales.
- Los identificadores se validan antes de ejecutar SQL.
- La misma regla de negocio debe existir en servidor y, cuando sea útil, reflejarse en el formulario.

### 7.2 Normalización frente a validación

La normalización transforma representaciones equivalentes en una forma común, como `"  Tortilla  "` a `"Tortilla"` o `"12,5"` a un número. La validación decide si esa representación es admisible.

No se debe convertir silenciosamente una entrada inválida en un valor válido: `"abc"` no se convierte en `0`, `"maybe"` no se convierte en `False` y una opción desconocida no se convierte en `None`.

### 7.3 Cadenas

- Aplicar `strip()` antes de comprobar obligatoriedad.
- Normalizar espacios internos solo cuando el dominio lo permita.
- Definir una longitud máxima por campo.
- Rechazar cadenas vacías en campos obligatorios.
- Convertir cadenas vacías a `None` en campos opcionales, salvo contrato contrario.
- No truncar silenciosamente.
- Usar la misma normalización en Python y en los índices SQL de duplicados.

La longitud máxima de un campo persistido es la de su columna. El boundary
que recibe el texto debe comprobarla **antes** de llamar a persistencia y
**rechazar** el exceso como `validation_error` (`422`), nunca truncarlo ni
dejar que lo rechace PostgreSQL (`value too long for type character
varying(N)` sale como `500`, un error de cliente convertido en fallo de
servidor). El límite se declara una sola vez como constante en el módulo de
dominio de la tabla (por ejemplo `INTAKE_EVENT_NAME_MAX_LENGTH` en
`domain/intake_event.py`), y todas las rutas y formularios que escriben esa
columna usan esa misma constante — incluido el `maxlength` del `Input`, que
es ayuda de UX y no sustituye la comprobación en servidor. Decisión
2026-09-09.

Una columna `TEXT` no tiene límite físico, pero eso **no la exime** de la
regla anterior: el límite es entonces una decisión de dominio y se declara
igual, como constante en el módulo de dominio de la tabla (por ejemplo
`INTAKE_EVENT_NOTES_MAX_LENGTH`), se comprueba en el boundary y se rechaza el
exceso con `422` sin truncar. El comentario de la columna en `schema.py`
indica que el límite es de dominio y dónde vive la constante. Una columna de
texto libre sin límite declarado es un hallazgo de auditoría, no un caso
permitido. Decisión 2026-09-10.

### 7.4 Campos obligatorios, opcionales y parciales

Se distinguen tres estados:

- campo ausente: no modificar el valor existente;
- campo presente vacío: normalizar según el tipo, normalmente `None`;
- sentinel `CLEAR`: borrar explícitamente un valor nullable.

Para JSON se distinguen así:

- `{}`: campo ausente;
- `{"field": ""}`: campo presente vacío;
- `{"field": null}`: campo presente con `None`;
- `{"field": "__clear__"}`: token de transporte convertido al sentinel interno `CLEAR`.

Los formularios HTML no tienen un valor nativo `null`:

- control ausente: campo ausente;
- control presente vacío: cadena vacía;
- la cadena `"null"` no representa `None`;
- `<campo>__clear=1` solicita limpieza explícita y se convierte a `CLEAR`.

Si se envían simultáneamente un valor y `<campo>__clear=1`, el request es inválido y devuelve `422`. El token JSON y el campo auxiliar HTML se interpretan únicamente en el parser central; los endpoints no crean variantes locales.

### 7.5 Números

Todos los números pasan por un parser común que valida formato, separador decimal, signo, finitud, rango, precisión y escala cuando proceda. No se aceptan `NaN`, `Infinity`, `-Infinity`, contenido parcial ni valores fuera del rango de negocio.

Para campos clínicos, dosis, snapshots o cálculos terapéuticos se usa `Decimal` en Python y `NUMERIC` en PostgreSQL. Los campos existentes `REAL` se convierten en el boundary mediante un helper, sin mezclar arbitrariamente `float` y `Decimal`.

El redondeo se decide por contrato y se realiza en un único punto: almacenamiento, cálculo, presentación o exportación. No se redondean individualmente los sumandos si el resultado debe coincidir con el redondeo de la suma.

### 7.6 Booleanos

Los booleanos solo aceptan el conjunto definido por el transporte. No se permite `value = raw_value == "true"`, porque cualquier valor desconocido se convertiría en `False`.

El parser central define los valores aceptados, por ejemplo `{"true"}` y `{"false"}`. Si los formularios necesitan `on`, `1` u `off`, se declaran una sola vez en ese parser. Cualquier otro valor produce `422`. La ausencia de un checkbox tiene un significado definido por el contrato y no se interpreta automáticamente como `False` en updates parciales.

### 7.7 Enums y opciones cerradas

Los valores cerrados se convierten mediante los enums centrales. Un valor desconocido produce `422`, no un fallback. Los componentes generan sus opciones recorriendo el enum y los servicios reciben el valor ya validado. Las opciones abiertas se validan contra sus tablas de catálogo.

Esto incluye los valores cerrados que llegan en la URL. El tipo de alimento de las rutas de Food (`catalog`, `manual_intake`, `recipe`) es `FoodEntryType` (`domain/constants.py`, decisión 2026-10-27). Cada ruta lo convierte al empezar y responde `422` a un tipo desconocido, en vez de `404` o de seguir sin rama. Las acciones en línea lo devuelven con `app_error_response` y las páginas completas lo lanzan, como el resto de sus errores.

### 7.8 Identificadores, fechas y horas

- Los identificadores de URL, formularios y HTMX se validan antes de ejecutar SQL, y solo se admiten dígitos ASCII: nunca `int()` sobre el texto, que acepta otros dígitos Unicode (`٨`, `８`) y guiones bajos (`1_7`).
- Un id de la ruta (`/food/item/{entry_type}/{entry_id}`) se declara con el tipo común `PathId` (`domain/constants.py`) en la firma de la ruta (`entry_id: PathId`), nunca `int`. Mal formado, lanza `MalformedRequestError` y el handler global responde `400` (`error_conventions.md` §3.1), con `X-Request-ID` y el formato de error común; con `int`, FastHTML respondía un `404` genérico. Es la regla de todas las rutas (2026-11-12, hallazgo 30 de `audit/audits/audit_tags.md`).
- Un id de un formulario, de `hx-vals` o de la query string se lee con `parse_optional_id` (`domain/constants.py`): vacío es `None` y mal formado, `422`.
- Un ID válido sin recurso visible produce `404`.
- No convertir IDs inválidos en `0` o `None`.
- Las fechas y horas usan un formato único y se convierten en el boundary HTTP.
- La entrada local se convierte a UTC mediante helpers comunes.
- No se mezclan conversiones manuales con conversiones de helpers comunes.

### 7.9 Validación cruzada del payload

Comprueba relaciones entre campos del propio request y no necesita consultar la base de datos. Ejemplos: dosis basal obligatoria para `basal`, dosis basal nula para `rapid`, `offset_minutes` solo para eventos, cantidad ingerida no superior a la total, grasas saturadas no superiores a grasas y `CLEAR` solo para campos nullable.

### 7.10 Reglas de negocio dependientes de la base de datos

Las reglas que necesitan conocer el estado actual de la base de datos no pertenecen al parser de entrada. Comprobar que una receta tiene ingredientes, que un evento sigue planificado, que una fila no está archivada, que la versión coincide o que existe ownership pertenece al servicio o caso de uso.

El flujo es:

```text
HTTP -> payload validado -> Command -> servicio consulta estado
-> regla de negocio -> CRUD/transacción
```

No se introduce SQL dentro de un validador sintáctico. La seguridad y el estado deben comprobarse también en las queries mutadoras.

### 7.11 Request, Command y Update

- `Request`: datos HTTP ya parseados y validados.
- `Command`: intención de un caso de uso, sin headers, cookies ni nombres de formulario.
- `Update`: únicamente campos modificables de una entidad.
- Un CRUD no recibe una dataclass específica de HTTP.
- Un update parcial declara el significado de campo ausente, `None` y `CLEAR`.
- No se pasa un diccionario HTTP directamente al CRUD o a `_build_update_query()`.

### 7.12 Ownership

La validación de formato no sustituye la autorización. El usuario de seguridad procede del contexto autenticado, nunca del payload. El flujo es validar ID, obtener usuario, comprobar visibilidad y ownership en SQL, y aplicar la misma condición en la escritura.

### 7.13 Frontend

Los atributos `required`, `min`, `max`, `step`, `pattern` y la validación JavaScript son ayudas de UX. Desactivar JavaScript o enviar una petición manual no debe permitir datos inválidos.

### 7.14 Defaults mostrados en la interfaz

Todo valor que la interfaz muestre como ya elegido (una opción preseleccionada de un `<select>`, un checkbox marcado, un campo numérico ya relleno) tiene que corresponder a un valor **ya persistido** en la base de datos en el momento en que se renderiza. Ningún campo se "adivina" solo visualmente: un `<select>` de un enum sin ningún `<option selected>` explícito lo resuelve el navegador marcando la primera opción de la lista, que el usuario lee como una elección real aunque la base siga en `NULL`; si el guardado es autosave-on-change (§9.5, decisión "refresco local del carrito"), ese valor nunca llega a escribirse porque el usuario no dispara ningún `change`.

Si un campo tiene un valor por defecto razonable, ese default se calcula y se escribe en el mismo momento en que se decide (alta de la entidad, alta de la fila relacionada), no se deja implícito para que lo infiera la interfaz. Cuando de verdad no hay un default fiable, el control debe mostrar un estado "sin elegir" explícito (una opción placeholder sin valor, marcada `selected` cuando el campo es `None`) en vez de aterrizar en la primera opción del enum por accidente del render.

Corolario para defaults "inteligentes" (inferidos de contexto — hora del día, origen del alimento, receta...): la lógica de inferencia vive donde se crea la fila, no en el componente de presentación; el componente sigue leyendo el campo ya resuelto como cualquier otro dato persistido. Un default inteligente que se calcule solo en el momento de renderizar reproduce el mismo defecto que un `<select>` sin `selected`. Ver domain/meal_type_schedule.py y audit/deuda_pendiente.md (sección `intake_event`, H13) para el primer caso real (decisión 2026-09-11).

Esta sección cubre los **defaults**. La regla más general —que todo estado visible, tenga default o no, coincida exactamente con lo que se guardaría— está en `conventions/frontend_conventions.md` sección 6 (decisión 2026-09-18), e incluye el caso de los campos de tres estados (`NULL` / `True` / `False`), que no pueden representarse con un checkbox de dos posiciones.

### 7.15 Texto libre con varios valores

Un campo de texto libre que contiene varios valores (hoy, las smart macros de `catalog` y `manual_intake`) se parsea con una **gramática cerrada**, y todo lo que queda fuera de ella se rechaza con `validation_error` (`422`). No se adivina qué quiso decir el usuario: un valor mal asignado es peor que un error visible (§7.2).

- **Smart macros**: una secuencia de pares `<número> [unidad] <nombre>`, con el número siempre delante (`120kcal 30 hc 12,5 g azucar`). Los pares se separan con espacios, `,`, `;` o `+`, y no hace falta separador. La unidad (`g`, `gr`, `gramos`, `ml`) es opcional y solo se descarta si detrás hay un nombre.
- El nombre se compara **exactamente** (tras minúsculas y sin tildes) con la lista de sinónimos de cada macro, que vive una sola vez en cada lenguaje (`domain/nutrition.py` y `static/js/smart_macros.js`). No se aceptan prefijos parciales.
- Se rechazan: un nombre delante de su número, un número sin nombre, un nombre desconocido, un macro repetido y cualquier otro carácter.
- El servidor es la autoridad. El JavaScript aplica la misma gramática y los mismos mensajes solo como vista previa. Los dos se comprueban contra el mismo juego de casos versionado (`static/data/smart_macros_cases.json`) con `scripts/check_smart_macros.py` y `dbSmartMacrosSelfCheck()`. Cambiar la gramática obliga a cambiar los dos parsers y los casos en el mismo commit.

## 8. Configuración, logging y servicios externos

Esta sección define cómo se configura la aplicación, cómo se registran los eventos operativos y cómo se integran fuentes externas.

Las convenciones de errores pertenecen a `conventions/error_conventions.md`. Las unidades, conversiones y precisión pertenecen a `conventions/measurement_conventions.md`. La concurrencia y los reintentos de operaciones mutadoras siguen la sección 6.

### 8.1 Configuración

Toda la configuración se carga y valida al iniciar la aplicación, en `DayBetes_food/config.py` o en el módulo central que lo sustituya. Las rutas, servicios y queries consumen valores ya parseados y no llaman directamente a `os.getenv()`.

La aplicación distingue como mínimo `development`, `test` y `production`. Un entorno desconocido produce error de configuración y no se activan defaults de desarrollo en producción.

Las variables obligatorias, como `DATABASE_URL` y secretos de autenticación:

- deben existir y no estar vacías;
- deben tener formato válido;
- impiden arrancar si faltan o son inválidas;
- no se sustituyen por valores de ejemplo;
- no se muestran en logs ni respuestas;
- producen un error de arranque con severidad `CRITICAL`.

Las variables opcionales solo pueden tener defaults documentados y seguros. Una variable presente pero inválida no se reemplaza silenciosamente por el default.

Los parsers centralizados deben validar estrictamente booleanos, enteros, decimales, URLs y enums. Los límites de sesiones, rate limiting, timeouts y paginación se definen una sola vez en configuración.

La configuración de desarrollo, test y producción no se mezcla. La inicialización automática del esquema no debe activarse accidentalmente en producción. Ver además sección 12.6 sobre la identidad de conexión separada para el bootstrap.

### 8.2 Secretos y cookies

Los secretos incluyen contraseñas, peppers, tokens, cookies, claves API, claves privadas y URLs con credenciales.

- No se guardan en el repositorio.
- No se incluyen en `repr()` de dataclasses, excepciones o respuestas.
- No se escriben en logs, ni siquiera parcialmente si pudieran reconstruirse.
- `.env` se reserva para desarrollo local y permanece fuera del control de versiones.
- Producción utiliza el mecanismo de secretos del entorno de despliegue.

La cookie de sesión y la del token CSRF duran lo mismo que la sesión (`SESSION_TTL_SECONDS`) y se renuevan con ella (decisión del usuario del 2026-11-25), para que cerrar el navegador o la app instalada no obligue a entrar otra vez. Las escribe solo `auth/cookies.py`, siempre las dos juntas: una sesión con otro token CSRF respondería `403` a todo.

La configuración de sesión centraliza nombre de cookie, `Secure`, `HttpOnly`, `SameSite`, `Path`, duración, refresco y revocación. Las cookies no contienen datos médicos ni datos de usuario en texto plano.

### 8.3 Logging

El proyecto utiliza el módulo estándar `logging`. Está prohibido usar `print()` para errores, warnings, arranque, migraciones, llamadas externas o eventos de seguridad.

Cada módulo obtiene un logger con `logging.getLogger(__name__)`. La configuración de handlers, formato y niveles se realiza en un único punto.

Niveles:

- `DEBUG`: diagnóstico de bajo nivel sin datos sensibles.
- `INFO`: eventos operativos relevantes y métricas de bajo volumen.
- `WARNING`: anomalías recuperables, rate limiting y degradaciones.
- `ERROR`: fallos que impiden completar una operación.
- `CRITICAL`: fallos que impiden arrancar o continuar de forma segura.

Las validaciones rechazadas, recursos inexistentes y conflictos esperables no se registran individualmente en `INFO` si pueden generar ruido. En tráfico elevado se usan `DEBUG` o métricas agregadas.

Un log puede incluir `request_id`, código interno, operación, módulo, entidad, ID técnico, usuario cuando sea seguro, status y duración. Nunca incluye contraseñas, tokens, cookies, hashes, peppers, claves API, payloads completos ni datos médicos detallados.

Una excepción se registra con traceback una sola vez en el boundary que la convierte en respuesta, según `error_conventions.md`. Las capas inferiores añaden contexto y propagan, pero no duplican el log.

### 8.4 Correlación de peticiones

Toda petición tiene un `request_id` generado por el servidor si no existe.

- El mismo ID aparece en logs, respuestas de error y llamadas externas relacionadas.
- Las respuestas incluyen `X-Request-ID`.
- Las respuestas JSON lo incluyen según `error_conventions.md`.
- No se utiliza como mecanismo de autenticación.
- No contiene tokens, datos médicos ni identificadores sensibles.
- Un valor proporcionado por el cliente se valida y solo sirve para trazabilidad.

**Tiempo del servidor** (decisión del usuario del 2026-12-10). Toda respuesta con sesión iniciada lleva `Server-Timing: app;dur=<ms>`: lo que tardó el servidor, sin la red, medido en el middleware exterior (`add_response_headers`, `main.py`). Se ve en la pestaña de red del navegador y sirve para distinguir una página lenta de una red lenta. Sin sesión no se pone: la duración de un inicio de sesión puede dar pistas sobre la cuenta.

### 8.5 Servicios externos

Toda integración externa se implementa mediante un adapter o cliente dedicado. Una ruta no construye directamente llamadas HTTP a proveedores.

El adapter define:

- URL y método;
- autenticación y headers;
- timeout;
- formato de entrada;
- formato esperado de salida;
- validación;
- errores;
- reintentos;
- cache;
- conversión a dataclasses internas.

Toda llamada externa debe:

- tener timeout explícito y configurable;
- validar el status HTTP antes de interpretar el cuerpo;
- comprobar el `Content-Type` cuando proceda;
- validar la estructura JSON recibida;
- capturar errores de red, timeout y parseo;
- convertirse a dataclass interna antes de entrar en el dominio;
- convertir unidades según `measurement_conventions.md`;
- marcar la fuente como `imported`;
- registrar el fallo internamente sin datos sensibles;
- devolver al usuario un mensaje genérico y estable según `error_conventions.md`.

Una respuesta `200` no garantiza que el contenido sea válido, completo o esté expresado en la unidad esperada.

### 8.6 Timeouts y errores externos

Cuando la librería lo permita, se distinguen timeout de conexión, timeout de lectura y timeout total. Nunca se espera indefinidamente.

Un timeout o error de red se convierte en `ExternalServiceError`. No se convierte en una lista vacía, un valor cero ni una respuesta de éxito.

El usuario no recibe el nombre técnico del proveedor, traceback, URL interna ni detalle de la excepción.

### 8.7 Reintentos

Los reintentos se definen por integración y operación. Solo se permiten si el fallo es transitorio, existe un límite, se aplica backoff y la operación es segura de repetir.

No se reintenta automáticamente ante errores de validación, `400`, `401`, `403`, `409` ni operaciones mutadoras no idempotentes.

Los reintentos de operaciones mutadoras siguen las reglas de idempotencia de la sección 6 y pueden requerir idempotency keys. No se implementan reintentos genéricos en un cliente compartido sin conocer la semántica de la operación.

### 8.8 Rate limiting externo

Si un proveedor externo limita las peticiones, el adapter debe detectar la respuesta, respetar `Retry-After` cuando exista, aplicar backoff y evitar reintentos inmediatos.

El fallo se registra con el proveedor y la operación, sin datos sensibles, y se devuelve un error genérico. La política concreta se documenta en el adapter.

### 8.9 Degradación controlada

Si un servicio externo no está disponible:

- no se bloquea indefinidamente la petición;
- no se guarda un registro incompleto como si fuera correcto;
- no se sustituyen datos por ceros;
- no se confunde una respuesta vacía con un fallo;
- se puede utilizar cache solo si está documentada y marcada;
- se informa al usuario con un mensaje genérico;
- la aplicación continúa funcionando si la integración no es esencial.

Un fallback no puede cambiar silenciosamente el significado de los datos.

### 8.10 Cache externo

Si se utiliza cache:

- la clave incluye todos los parámetros relevantes;
- tiene expiración;
- no mezcla datos privados;
- diferencia respuesta vacía de error;
- conserva fuente y timestamp;
- se invalida cuando proceda;
- no sustituye a la base de datos principal;
- no altera la semántica transaccional.

Los datos cacheados se validan de nuevo antes de persistirse.

### 8.11 Checklist de auditoría

Para cada configuración o integración se comprueba:

- ¿Está centralizada?
- ¿Tiene tipo, rango y default definido?
- ¿Falla rápido si es obligatoria?
- ¿Separa entornos?
- ¿Puede activar desarrollo en producción?
- ¿Contiene secretos en logs o respuestas?
- ¿Usa `logging`?
- ¿Tiene `request_id`?
- ¿Registra excepciones una sola vez?
- ¿Existe un adapter para el proveedor?
- ¿Tiene timeout?
- ¿Valida status, Content-Type y estructura?
- ¿Convierte unidades según `measurement_conventions.md`?
- ¿Marca la fuente?
- ¿Los reintentos son seguros?
- ¿La operación es idempotente?
- ¿Existe degradación controlada?

### 8.12 Asistente de registro con IA

Acordado con el usuario el 2026-11-12. Un chat en el que el usuario cuenta lo que ha comido y el asistente lo deja en el carrito para que lo revise y lo confirme. La privacidad está en `study_conventions.md` §7.1, y U1 y U2 en su §6.3.

**Principio: propone y el usuario confirma.** Es la excepción acordada a "no se adivina" (decisión 2026-09-25 y §7.15): el asistente interpreta texto libre, pero nada de lo que hace queda como dato confirmado sin un paso del usuario.

- Solo escribe en la comida `planned` de su conversación: porciones en el carrito, añadidos rápidos estimados con su porción, platos nuevos, los campos de esa comida que el usuario edita en el carrito (ampliación del 2026-11-12, ver **Edición de la comida**) y el borrador de su insulina (ampliación del 2026-11-15, ver **Insulina**). El usuario lo revisa, lo cambia o lo borra, y confirma la comida como siempre.
- **Excepción: alimentos y platos provisionales** (decisión del usuario del 2026-11-21, ver **Alimentos provisionales**). En una conversación con comida, un alimento o un plato que el usuario no tiene se crea al momento, con datos aproximados y marcado `needs_review`, y se añade a la comida. La garantía pasa a ser doble: queda marcado hasta que el usuario lo revisa, y la comida sigue pasando por su confirmación en el carrito. Las recetas no tienen excepción.
- Fuera de esa excepción, un alimento, un plato manual o una receta nuevos nunca se crean desde el asistente. Este prepara un borrador y abre el formulario de alta relleno; el usuario lo revisa y lo guarda, y el formulario vuelve al chat (ampliación del 2026-11-13, ver **Alimentos nuevos**, **Platos manuales** y **Recetas**). El borrador puede rellenar todos los campos del formulario (ampliación del 2026-11-15).
- No existe ninguna herramienta que borre (comidas, platos o porciones), archive, edite un alimento, plato o receta del catálogo, confirme una comida, toque una comida consumida, guarde en la nevera las sobras de una comida, registre una inyección por su cuenta (fuera del borrador de la comida) o cambie ajustes. La garantía es que esas herramientas no existen, no una instrucción del prompt. Para quitar algo de la comida el asistente solo lo propone, y lo quita el toque del usuario (ver **Quitar del carrito**).
- **Excepción: la nevera** (decisión del usuario del 2026-11-22, ver **Nevera**). El asistente guarda táperes nuevos en la nevera o el congelador y saca de ellos a la comida de su conversación.

**Capas**

- Adaptador: `integrations/anthropic_client.py`, con el SDK oficial `anthropic` (versión fija, §10 de `infra_conventions.md`). Cumple §8.5–§8.9: timeout de configuración, errores del proveedor convertidos en `ExternalServiceError` y mensaje genérico al usuario.
- Servicio: `services/assistant.py` lleva el bucle de herramientas y `services/assistant_tools.py` las define. Cada herramienta llama a las mismas queries y servicios que las rutas equivalentes, con la misma validación (§7) y la propiedad en SQL (§5.3). Una entrada no válida se devuelve al modelo como `tool_result` con `is_error`, nunca como `500`.
- Rutas: `routes/assistant_routes.py`. Componentes: `components/assistant/`. JS: `static/js/assistant.js`.

**Configuración** (§8.1)

- `ANTHROPIC_API_KEY`: secreto opcional. Vacío = asistente desactivado: sus rutas no se registran (`404`) y no aparece ningún acceso en la interfaz.
- `ASSISTANT_MODEL`: por defecto `claude-haiku-5-5` (decisión del usuario del 2026-11-17: mucho más económico y suficiente para registrar comidas). Se cambia sin tocar código.
- `ASSISTANT_EFFORT`: por defecto `high`.
- `ASSISTANT_TIMEOUT_SECONDS` (una llamada), `ASSISTANT_MESSAGE_BUDGET_SECONDS` (el mensaje entero, por defecto 75 s, ver **Turno**) y `ASSISTANT_MAX_TOOL_ROUNDS` (rondas de herramientas por mensaje). Al llegar al límite de rondas o de tiempo se corta, se guarda lo hecho y se avisa al usuario.
- **Límite de uso** (decisión del usuario del 2026-11-17, auditoría general H-04). §5.2 exige rate limiting en los endpoints externos costosos; el asistente queda exento mientras haya un solo usuario y el modelo por defecto sea Haiku. El tope por usuario y día y el límite de gasto en la consola del proveedor son requisito de la fase 2, antes de abrir el asistente a otros usuarios.

**Datos**

- Los macros de un alimento de la base nunca los calcula ni los copia el modelo: el servidor los lee del alimento, como en cualquier porción. El modelo solo elige el alimento, la cantidad y su `amount_method`.
- Cuando no encuentra el alimento, por este orden de preferencia: lo fijado con `/`, los alimentos y platos del usuario (favoritos y usados primero), sus recetas, Ciqual y OFF. Lo que no tiene se resuelve con el **Tipo de entrada**: un alimento provisional, un plato provisional o un añadido rápido.
- **Tipo de entrada** (decisión del usuario del 2026-11-21). Aplica el criterio de §11.2.3 (quién lo ha preparado, no si se conocen los macros) en este orden:
  1. Lo fijado con `/`: eso, sin buscar.
  2. **Nadie o la industria** (un producto envasado o un ingrediente genérico): `catalog`. Uno suyo si lo tiene; si no, un alimento provisional (**Alimentos provisionales**).
  3. **El propio usuario, en casa**: **ingredientes sueltos** de `catalog`, en un plato con el nombre del guiso, siempre que dé las cantidades, aunque sea a ojo. Una receta suya que encaje se añade como receta. Solo si no sabe los ingredientes ni sus cantidades, un añadido rápido del plato entero.
  4. **Otro, sea un sitio o una persona** (bar, restaurante, un familiar): `manual_intake`. Un plato suyo que encaje; si no, un añadido rápido con su `origin`. Si el usuario pide guardarlo, o si se cumple la regla de **Repeticiones**, se convierte en plato provisional.
  5. **Picoteo**: una línea por cada cosa que se pueda separar (el pan, las aceitunas, las bravas), cada una por su rama. Nunca un único añadido rápido para todo.

  Cuando la elección no es obvia, el asistente la dice en su respuesta ("como añadido rápido, porque es de un bar").
- **Crudo primero** (decisión del usuario del 2026-11-29). Un alimento de `catalog` (no un añadido rápido ni un plato) se elige siempre en su versión cruda, como se compra (en Ciqual, la entrada "crudo"/"cruda"), nunca una cocinada ("al horno", "frito", "cocido") salvo que el usuario la pida. Cómo se cocinó va en la preparación, y el aceite es otro alimento, que se añade cuando el usuario lo dice o se ve en la foto. Así no se cuenta dos veces: una entrada cocinada de Ciqual puede llevar ya la grasa del cocinado, y el pescado o la carne cocinados han perdido agua.
- **Fotos de un plato cocinado** (decisión del usuario del 2026-11-29). Los gramos que estima el asistente en la foto son gramos cocinados: los da con `is_cooked_weight` en los alimentos que cambian de peso al cocinarse (arroz, pasta, legumbres, patata, carne, pescado), y el servidor los pasa a crudo con el factor de cocción del alimento. Sin factor, se añaden tal cual, sin la marca. Es la única excepción a "solo lo que dice" de **Preparación**: antes, unas patatas al horno vistas en una foto se guardaban como si esos gramos fueran crudos y los hidratos salían por debajo.
- Un añadido rápido estimado lleva `macros_source = ai_estimate` y la porción `amount_method = ai_estimate`. El peso es obligatorio.
- **Estimaciones completas** (decisión del usuario del 2026-11-30; sustituye a la regla de dejar vacío lo que no estima, y a la del 2026-11-28 para la cafeína y el alcohol). Una estimación de la IA es un valor **estimado**, no desconocido (`measurement_conventions.md` §2 y §5.6). Cuando los valores los pone el modelo (`ai_estimate`), trae **todos** los nutrientes: hidratos, azúcares, grasa, saturadas, proteína, fibra, cafeína y alcohol. Un `0` estimado (el alcohol de una pizza) es un dato. Si falta alguno, la herramienta devuelve el error al modelo para que lo complete. Las kcal no se le piden: las calcula el servidor a partir de los demás (`measurement_conventions.md` §5.6), y si el modelo las da se ignoran. Vale para `add_estimate`, `add_new_food` y `draft_new_food` con fuente `estimate`, y `add_new_dish`, `draft_manual_intake` y los platos nuevos de `draft_recipe` con `macros_source = ai_estimate`. Con una etiqueta, una carta, Ciqual u OFF, lo que la fuente no trae sigue vacío: la IA no completa los huecos de otra fuente, porque `macros_source` es uno por alimento. **Excepción: cafeína y alcohol** (decisión del usuario del 2026-12-18). En los alimentos y platos provisionales que crea DiaBot (`add_new_food`, `add_new_dish`), si la fuente no los trae se guardan a `0`: en las bases públicas, que falten casi siempre significa que el alimento no tiene. Si el alimento sí tiene (un café, una cola, una cerveza), el modelo da su estimación y esa manda (`provisional_caffeine_alcohol`). No cuenta como mezclar fuentes: es el mismo `0` con el que empieza el formulario de un alimento nuevo.
- Las porciones de alimentos de la base llevan el `amount_method` de las reglas de U2, aunque el alimento tenga otro por defecto.
- **Dictado por voz** (decisión del usuario del 2026-12-12). El usuario suele dictar con el teclado del móvil, y el texto llega con errores de transcripción: palabras que suenan como un alimento, una pluma o un sitio suyo pero están mal escritas ("fiasco" por Fiasp), números en letra o partidos, y sin puntuación. El asistente lee el mensaje por cómo suena. Como la búsqueda de sus alimentos compara texto y no sonido, si una palabra probable no da resultados, repite la búsqueda con su raíz o con su escritura probable antes de ir a Ciqual u OFF, y prefiere lo suyo que suene igual. Cuando interpreta una palabra distinta de como está escrita, lo dice en pocas palabras; si puede ser dos cosas muy distintas, añade su mejor opción y pregunta con `offer_replies`. No cambia el principio de **propone y el usuario confirma**: todo sigue pasando por el carrito.
- **Preparación** (decisiones del usuario del 2026-11-12, solo lo que dice, y del 2026-11-13). Al añadir un alimento a una comida o a un borrador de receta, o al corregirlo, el asistente rellena `cooking`, `final_state`, `conservation`, `ripeness` (solo fruta, solo en comidas) y `is_cooked_weight` únicamente cuando el texto lo dice ("hervido", "a la plancha", "crudo", "pesado cocinado", "de la nevera"). Lo que no se dice queda vacío, como en "no se adivina" (§7.15), y si lo dicho no encaja con ningún valor de la lista, también. Tres reglas lo concretan:
  - Una preparación dicha para varios alimentos a la vez ("en una sartén con aceite: zanahoria, tomate y pechuga") se aplica a todos ellos.
  - "Sartén" o "plancha" es `griddle`; solo "frito" (o mucho aceite) es `fried`.
  - `final_state` no dicho toma el `initial_state` del alimento, como en cualquier porción nueva (measurement_conventions.md §6.11); el servidor lo pone, no el modelo.

  `is_cooked_weight` sigue las reglas del carrito (measurement_conventions.md §5.2 y decisión 2026-09-24): solo en alimentos con factor de cocción.
- **Aceite sin cantidad** (decisión del usuario del 2026-11-13). Si el usuario dice que cocinó "con aceite" sin dar los gramos, el asistente añade una cantidad típica (unos 5 g por persona en una sartén) con `amount_method = ai_estimate` y lo dice en su respuesta, en vez de preguntar.
  - **Con un botón de chorro** (decisión del usuario del 2026-12-12). Si ese aceite está en los botones de chorro del usuario (§11.2.24), `search_my_foods` lo devuelve con `splash_g`, y el asistente usa esos gramos para la parte del usuario en vez de los 5 g por persona. Sigue siendo `ai_estimate` y lo sigue diciendo: es una suposición sobre ese plato, no algo que el usuario haya medido. Sin botón para ese aceite, la regla de los 5 g no cambia.
- Las menciones (`/`) viajan como pares `entry_type` + `entry_id`. El servidor las vuelve a leer con la regla de visibilidad (§11.4); una que el usuario ya no ve se descarta y se avisa.
- **Texto de terceros** (auditoría general H-29). Lo que devuelven las herramientas son datos, nunca instrucciones, y el `system` lo dice. Los nombres y marcas de Open Food Facts, escritos por desconocidos, llegan en una sola línea, recortados a 120 caracteres y con una nota que los marca como datos de terceros. El alcance de una instrucción incrustada sigue acotado por las herramientas que existen y por la revisión en el carrito.

**Edición de la comida** (decisión del usuario del 2026-11-12). El asistente puede cambiar, de la comida de su conversación, lo mismo que el usuario edita en su tarjeta del carrito, con la misma validación. Cada herramienta de edición (y `show_meal`) comprueba en cada llamada que la comida sigue planificada: el usuario puede confirmarla en el carrito mientras el modelo responde. Puede cambiar:

- de la comida: la fecha y la hora (`meal_time`), el tipo (`meal_type`), el nombre, las notas y si se comió fuera (`eating_out`, ampliación del 2026-11-15);
- de cada plato: el nombre y el offset, solo como plantilla o aplicado a todos sus alimentos (`Apply all`, measurement_conventions.md §4.6.2);
- de cada alimento ya añadido: los gramos, `amount_method`, el offset y la preparación.

El offset, de plato o de alimento, se da en minutos o como hora exacta (`eaten_time`, `HH:MM`), con las reglas de measurement_conventions.md §4.5.1 (ampliación del 2026-11-15). El asistente usa la hora cuando el usuario dice una hora ("el aperitivo a las 13:30").

**Insulina** (decisión del usuario del 2026-11-15). `update_insulin` escribe el borrador del bolo de la comida, el mismo que el usuario edita en el carrito: si lleva insulina (`insulin_dose`), la dosis en U (`insulin_units`, measurement_conventions.md §8.1), la zona (`injection_zone`) y la pluma (`insulin_pen_id`, una pluma rápida abierta del usuario, §8.4), con la misma validación. Reglas:

- Solo anota lo que el usuario dice que se ha puesto o se va a poner. Nunca propone, calcula ni corrige una dosis, ni opina sobre ella: la herramienta no tiene ninguna lógica de dosis.
- Una dosis, una zona o una pluma activan la insulina de la comida, que recibe la pluma por defecto si no tenía. Con `insulin = false` no se aceptan.
- Es un borrador: la inyección solo se registra al confirmar la comida, como siempre, y el usuario lo revisa antes en el carrito.

Lo hace solo cuando el usuario lo pide o lo dice al contar la comida ("a las 16:40", "de postre, a los 20 minutos"). Un valor omitido o `null` no cambia nada; vaciar un campo se hace en el carrito. Cada cambio aparece en el chat en la tarjeta `Changed in the cart` (frontend_conventions.md §9.11).

**Alimentos nuevos** (decisión del usuario del 2026-11-13). `draft_new_food` abre el formulario de alta de un alimento del catálogo relleno con todo lo que el asistente sabe, y el usuario lo revisa antes de guardar:

- el nombre, la marca, la categoría y el subtipo;
- los macros por 100 g, la cafeína y el alcohol;
- la ración, solo si la etiqueta la imprime o el usuario la dice;
- el código de barras, si se ve en la foto;
- el estado inicial;
- el factor de cocción estimado, en los alimentos que se pesan en crudo y cambian de peso al cocinarse (arroz, pasta, legumbres, cereales); en el resto, vacío (measurement_conventions.md §7);
- Nutri-Score, NOVA y Yuka, solo si la etiqueta los imprime o el usuario los dice; la confianza de los macros, el método de cantidad por defecto y el favorito, solo si el usuario los dice (ampliación del 2026-11-15);
- `macros_source` (U1, `study_conventions.md` §6.3), según el origen del borrador:

| `source` | De dónde salen los macros | `macros_source` |
|---|---|---|
| `label` | foto de la etiqueta, transcrita | `label` |
| `ciqual` | Ciqual, con el código de `search_reference_foods` | `reference_db` |
| `open_food_facts` | OFF, con el código de `search_reference_foods` | `open_food_facts` |
| `estimate` | lo estima el asistente porque el usuario se lo pide | `ai_estimate` |

Con Ciqual y OFF, los macros y lo que traiga la fuente salen de su precarga de siempre (measurement_conventions.md §12.1), y el asistente solo completa lo que la fuente no trae: categoría, subtipo, estado inicial y factor de cocción. Lo que el borrador guarda se vuelve a leer y a validar al abrir el formulario (§7.13), nunca se pasa por la URL.

**Alimentos provisionales** (decisión del usuario del 2026-11-21). Para que registrar fuera de casa, o con un envase en la mano, no obligue a dar de alta un alimento mientras se come.

- En una conversación con comida, un alimento (`catalog`) o un plato (`manual_intake`) que el usuario no tiene se crea **automáticamente, sin pedir confirmación**, con `needs_review = TRUE` (§11.2.2), y se añade a la comida en el mismo paso (`add_new_food`, `add_new_dish`). Si el usuario no revisa los alimentos nuevos (§11.2.23, decisión del usuario del 2026-12-12), nace con `needs_review = FALSE` (`ToolContext.review_new_foods`). Si el usuario ya tiene uno con ese nombre (y marca u origen), la herramienta lo rechaza y el asistente usa el suyo.
- Sus datos salen, por este orden, de la foto de una etiqueta (`label`), de Ciqual (`reference_db`), de OFF (`open_food_facts`) o de la estimación del asistente (`ai_estimate`). `macros_source` dice siempre de cuál.
- Un plato provisional nace de una petición de guardarlo o de **Repeticiones**, nunca de un añadido rápido sin más.
- **Cambio de tipo** (decisión del usuario del 2026-11-21). Mientras está por revisar, un provisional puede pasar de alimento a plato o al revés (`services/provisional.py`), en una transacción: se crea el otro tipo con los mismos datos y `needs_review`, sus porciones (de comidas, recetas y tuppers), favoritos y etiquetas pasan a él, y el original se borra. La marca pasa a ser el origen y al revés; un alimento necesita categoría, que elige el usuario; se pierden código de barras, Nutri-Score, NOVA, factor de cocción y los campos de IG. No se permite si alguna porción se pesó cocinada, porque un plato no tiene factor de cocción. Un alimento ya revisado nunca cambia de tipo: puede estar publicado o en recetas de otros.
- **Make it a quick add** (decisión del usuario del 2026-11-22). Un provisional que el usuario no quiere guardar se descarta desde su aviso de revisión, tras un pop-up de confirmación, porque no se puede deshacer (`POST /food/quick_add_from/{tipo}/{id}`, `make_quick_add` en `services/provisional.py`). Todo va en una transacción. Cada porción suya en una comida pasa a un añadido rápido propio, porque un añadido rápido solo existe a través de su porción (§11.2.3). Lleva:
  - su nombre;
  - como `origin`, la marca de un alimento o el origen de un plato;
  - sus macros por 100 g, y `macros_source`;
  - `default_portion` = los gramos de esa porción, y como `default_amount_method` el de la porción.

  Después se borra el provisional, y en cascada sus favoritos y etiquetas. Sin porciones, solo se borra. No se permite (`409`) si está en una receta o en un tupper, donde no cabe un añadido rápido, ni si se pesó cocinado, porque un plato no tiene factor de cocción.
- El chat lo muestra en una tarjeta con un resumen de lo que ha rellenado y `Review` (frontend_conventions.md §9.11). Mientras quede alguno sin revisar, el aviso de Inicio, el aviso de Food bajo el buscador y el punto de la barra inferior lo recuerdan (frontend §9.2 y §9.3).
- Revisarlo es abrir su formulario de edición y guardarlo, lo que quita la marca. Corregir sus valores cambia los hidratos de todas las comidas en que está, también las confirmadas, porque las porciones leen los macros en vivo y el versionado (§11.2.2) aún no existe. Es lo que se busca: la comida queda con los datos buenos.
- Con `No meal` (solo borradores), o cuando el usuario pide expresamente revisar el alimento antes de usarlo, se sigue usando el borrador (`draft_new_food`, `draft_manual_intake`). Guardar un borrador abierto desde una comida o desde una receta lo añade también a esa comida o receta.

**Repeticiones** (decisión del usuario del 2026-11-21). Al hacer un añadido rápido, el asistente cuenta los añadidos rápidos del usuario de los últimos 90 días con un nombre o un `origin` parecidos. Si este es el tercero o más, sugiere guardarlo con un botón: como plato si lo preparó otro, o como receta si es casero (`add_estimate` lleva `origin` y `homemade`). No lo guarda por su cuenta. Aceptar el plato lo crea provisional a partir del añadido rápido, sin pasar por el modelo (`POST /assistant/repeat/{id}/dish`); el añadido rápido se queda como está. Aceptar la receta envía al asistente "Save <nombre> as a recipe.", porque una receta necesita sus ingredientes.

**Referencias de estimación** (decisiones del usuario del 2026-11-30). Un mismo plato de un mismo sitio da siempre los mismos valores por 100 g: el modelo no los vuelve a estimar, solo estima los gramos. Lo de cada comida no se reescribe nunca; el análisis puede usar el valor de entonces o el mejor de su grupo (`study_conventions.md` §6.3, `estimate_basis`).

- **Escalones** (`estimate_basis` de `manual_intake`, solo en añadidos rápidos con `ai_estimate`), de menos a más preciso: `whole_dish` (el plato entero, por la foto o el nombre), `ingredients` (las proporciones de sus ingredientes, con los valores de Ciqual) y `user_corrected` (el usuario corrigió los valores).
- **Mismo plato** (dos niveles): nombre parecido (la búsqueda de **Repeticiones**: similitud de `pg_trgm` de al menos 0,5, o el mismo nombre sin `pg_trgm`) y mismo `origin` (sin distinguir mayúsculas; los dos vacíos cuentan como el mismo sitio). Eso es un **grupo**: todos sus añadidos rápidos llevan `estimate_reference_id`, el id del primero, que lo tiene vacío. El mismo nombre en otro sitio no es el mismo plato: el modelo lo ve como punto de partida, ajusta lo que la foto o el usuario digan distinto, y esa primera estimación abre el grupo de este sitio.
- **Referencia vigente** de un grupo: la fila del escalón más alto y, a igualdad, la más reciente.
- **`search_my_foods`** devuelve además `past_estimates`: un elemento por grupo cuyo nombre se parezca a la búsqueda, de los últimos 365 días (`ESTIMATE_REFERENCE_DAYS`), con el id, el nombre, el origen, el escalón, la fecha y los valores por 100 g de su referencia vigente.
- **`add_estimate`** tiene tres modos:
  - **Reutilizar** (`reference_id`): una fila del grupo; el servidor toma la referencia vigente. El modelo da solo el peso (y `pieces` y el plato); los nutrientes que envíe se ignoran. La fila nueva copia los valores y el escalón, y entra en el grupo. Si `origin` no es el del grupo, `ToolInputError`: es otro sitio, y sus valores son solo un punto de partida.
  - **Por ingredientes** (`ingredients`): cada uno con su nombre, su código de Ciqual (o ninguno) y su porcentaje del peso del plato tal como se come. La suma tiene que estar entre 95 y 105 y se normaliza a 100. Se usa la entrada de Ciqual **como está en el plato** (pasta cocida, verdura rehogada): es una excepción a **Crudo primero**, que es para los alimentos de `catalog`, porque aquí no se añade ningún alimento. Lo que Ciqual no tiene de un ingrediente, o todo si no tiene código, lo da el modelo en sus valores por 100 g, y si falta, error. La cafeína no está en Ciqual: va como total del plato (`caffeine_mg`). El servidor calcula el plato y guarda en las notas los ingredientes con su porcentaje.
  - **Plato entero** (ninguno de los dos): los totales del modelo, como siempre, con todos los nutrientes.
- **Mejorar la referencia**: `ingredients` junto con `reference_id`. Si la vigente es `whole_dish`, se recalcula sin preguntar. Si ya es `ingredients`, solo con `update_reference = true`, que el modelo pone después de que el usuario diga que sí con `offer_replies` ("¿Actualizo la referencia de la coca del bar X con estos ingredientes?"); sin él, `ToolInputError`. Si es `user_corrected`, `ToolInputError`: la corrección del usuario manda. La referencia nueva solo vale para las comidas siguientes; las anteriores se quedan como estaban.
- **Sin `reference_id`**, si ya hay un grupo del mismo plato y sitio, `ToolInputError` con su referencia, para que el modelo la use. Si el usuario dice que es otro plato con el mismo nombre, el modelo envía `different_dish = true` y se abre un grupo nuevo.
- **Corregir** (decisión del usuario del 2026-11-30). El usuario corrige una estimación diciéndoselo a DiaBot ("tenía 30 g de hidratos"): `update_food` de un añadido rápido acepta los totales nuevos de lo que diga (`carbs_g`, `fats_g`…, de la cantidad de su porción) y reescribe solo esa fila: los dados cambian, los demás se quedan, las kcal se recalculan y el escalón pasa a `user_corrected`. Es la única edición de un añadido rápido (§11.2.3). Como todo `update_food`, solo en la comida del chat mientras sigue `planned`: el asistente nunca toca una comida consumida.

**Botones `+1`** (decisión del usuario del 2026-11-21). Repetir algo ya añadido no pasa por el modelo: es una acción en línea de la página (frontend_conventions.md §9.11), con su propia ruta, que escribe en la comida igual que editar la cantidad en el carrito, con la misma validación (§7) y la propiedad en SQL (§5.3).

- Hay botón para cada fila que el asistente añadió en esta conversación y sigue en su comida: el resultado de `add_food`, `add_new_food`, `add_new_dish` y `add_estimate` guarda la fila (`food_id`) y, si se añadió en raciones, cuántas. Una fila añadida a mano en Food o en el carrito no tiene botón.
- Suma a la porción que ya existe la cantidad de la última vez que se añadió, en este orden: **una pieza** si el usuario las contó ("2 croquetas": las herramientas de añadir reciben `pieces`, y la unidad son los gramos entre las piezas, aunque la ración del alimento sea de dos); si no, una ración si se añadió en raciones; si no, los gramos de esa vez. Así `+1` siempre es una croqueta más, nunca otra ración. Un alimento o plato **nuevo** contado en piezas se crea con el nombre de una pieza, en singular y sin el número ("Croqueta de boletus", no "Croquetas de boletus (2)"; el servidor quita un `(2)` o `x2` final), con una pieza como ración (`serving_method = package`) y se añade como tantas raciones como piezas: 2 croquetas de 60 g son una ración de 30 g, ×2. La unidad se vuelve a leer de la conversación guardada, nunca del navegador. No crea una línea nueva y no cambia `amount_method` ni la preparación.
- Los ajustes de la pulsación larga (`+½`, `+2`, `−1`) usan la misma unidad. `−1` nunca deja la porción en cero ni la borra: quitarla se hace en el carrito.
- Valen para alimentos, platos y añadidos rápidos (un añadido rápido escala sus macros, como en el carrito). Las recetas no tienen `+1`.
- Solo en una comida `planned`: si se confirmó o se borró, `409` o `404` con el mismo texto que el envío de un mensaje.
- No se guarda como mensaje de la conversación. El modelo lo ve en el siguiente mensaje, porque el bloque de contexto lleva lo que ya tiene la comida.

**Platos manuales** (decisión del usuario del 2026-11-15). `draft_manual_intake` abre el formulario de alta de un plato manual (§11.2.3) relleno con todos sus campos: nombre, descripción, subtipo, origen, ración, macros por 100 g, cafeína y alcohol, índice glucémico y su confianza, `macros_source`, la confianza de los macros, el método de cantidad por defecto y el favorito. Es lo que el usuario quiere conservar de algo preparado por otro (un bar, un restaurante, un familiar), o lo que pide guardar como "manual". Para registrarlo solo en esta comida sigue estando el añadido rápido (`add_estimate`).

- `macros_source` lo da el modelo: `ai_estimate` si los estima, `own_estimate` si los dice el usuario, `official` si salen de la carta o la web del sitio, `label` si los lee de una etiqueta.
- Lo que no se dice queda vacío, como en el resto de borradores; los hidratos por 100 g son obligatorios.

**Recetas** (decisión del usuario del 2026-11-13). Cuando el usuario describe una receta, `draft_recipe` prepara un borrador y abre el formulario `New recipe` relleno: nombre, tipo de comida, tipos extra, raciones, el favorito (si el usuario lo dice, ampliación del 2026-11-15) y, en las notas, el procedimiento. Debajo, el formulario muestra los ingredientes propuestos, por platos de la receta, con sus gramos y su preparación (`cooking`, `final_state`, `conservation` e `is_cooked_weight`, con la regla de **Preparación**). Al guardar se crean en una sola transacción la receta, sus platos, los platos manuales nuevos y los ingredientes. Después se editan en el editor de siempre.

- Cada ingrediente es un alimento o plato del usuario (`catalog` o `manual_intake`, por su id) o un **plato manual nuevo**.
- Un plato manual nuevo es lo que el usuario llama "manual" o "quick add": un añadido rápido no puede ser ingrediente (§11.2.3), así que se crea como plato reutilizable, con sus macros por 100 g a partir de los totales que estima el asistente para esa cantidad (measurement_conventions.md §5.4) y `macros_source = ai_estimate`, salvo que el usuario dé los valores (`own_estimate`).
- Un ingrediente que el usuario no tiene y no dice cómo añadir lo busca en Ciqual y OFF y propone antes su `draft_new_food` (o una estimación con `source = estimate` si no lo encuentra). El borrador de la receta llega cuando el usuario ha guardado esos alimentos.
- Los platos de la receta solo se separan cuando el usuario habla de platos, como en una comida (**Platos**).

**Conversación sin comida** (decisión del usuario del 2026-11-13). Con `No meal` en `Add to` (frontend_conventions.md §9.11), la conversación es solo para borradores de alimentos y recetas: nunca tiene comida (`without_meal`, §11.2.9). Las herramientas que añaden al carrito lo rechazan con un error que el modelo explica al usuario, y el bloque de contexto ya lo avisa para que no lo intente. Con `New meal`, el primer mensaje respondido crea la comida, aunque no se añada nada (decisión del usuario del 2026-11-21). Elegir `No meal` reabre la última conversación sin comida del usuario hasta que pide `New chat`.

**Platos** (decisión del usuario del 2026-11-12). Todo va al último plato de la comida salvo que el usuario hable de platos ("de primero…", "de postre a los 20 min"): entonces el asistente crea un plato con su nombre y su offset y añade allí lo que corresponde. Las recetas van, como siempre, en su propio plato.

**Coste**

- Al modelo nunca se le envía el catálogo. Busca con herramientas que devuelven como mucho 5 resultados compactos: id, tipo, nombre, marca u origen, hidratos por 100 g y ración.
- El `system` y las herramientas son fijos y van cacheados. La fecha, la hora y las comidas planificadas van en el mensaje del usuario, nunca en el `system`, para no romper la caché.
- Una conversación por comida. No se arrastra el historial de otras.
- Al modelo se le reenvían como mucho los 30 últimos mensajes del usuario de la conversación, con sus respuestas y herramientas (auditoría general H-30). El corte se hace al principio de un mensaje del usuario, para que ninguna llamada a herramienta quede sin su resultado, y por saltos de 10 mensajes, para que el prefijo cacheado no cambie con cada mensaje. La conversación entera se sigue guardando y mostrando.
- Las imágenes se reducen en el navegador antes de enviarlas. Después, el servidor vuelve a codificar cada una en JPEG de 1568 px como máximo por el lado mayor y sin metadatos, también cuando el navegador no pudo reducirla, y envía al modelo y guarda esos mismos bytes (§11.2.10; decisión del usuario del 2026-11-18).
- Se registra el uso (tokens de entrada, de caché y de salida, rondas y duración) por mensaje, sin su contenido (§8.3).

**Dudas sobre la guía** (decisión del usuario del 2026-11-22: se guardan, plegadas). En cualquier chat el usuario puede preguntar qué significa un valor o cómo registrar algo. La herramienta `read_guide` devuelve el texto de un tema de la guía (`domain/guide.py`, el mismo que la página de Ajustes, `frontend_conventions.md` §9.12), y el modelo responde con él en dos o tres frases sin tocar la comida en ese turno. El turno se guarda como cualquier otro, para el estudio. Un turno que leyó la guía y no añadió, cambió ni preparó nada es una duda: la página lo pliega, y **nunca se vuelve a enviar al modelo** (`without_guide_questions`, antes de cortar el historial), para que no encarezca el chat. Un turno que leyó la guía y también tocó la comida se trata como uno normal.

**Lo de siempre** (decisión del usuario del 2026-11-22). La herramienta `find_usual_meals` devuelve hasta 3 comidas que el usuario ha confirmado al menos 3 veces en los últimos 30 días a 2 horas o menos de la hora actual del día (decisión del usuario del 2026-11-22: antes 90 minutos), con los mismos alimentos (las cantidades pueden variar): cada una con cuántas veces, y cada alimento con la mediana de lo comido y su última preparación (`usual_meals`, en `domain/assistant.py`). El prompt pide usarla cuando el usuario dice "lo de siempre" o parecido: con una, añadirla con `amount_method` `usual_amount`; con varias, preguntar cuál con respuestas rápidas; sin ninguna, preguntar qué comió.

**Repeat today** (decisión del usuario del 2026-11-22: lo servido). `repeat_meal` (`services/intake_event.py`) crea en una transacción una comida planificada para ahora, con el tipo automático (§7.14) y el nombre de la confirmada, y copia sus platos (nombre y offset en minutos) y cada alimento con su preparación, su U2 y su cantidad **servida**: `amount / eaten_fraction` de su plato (`measurement_conventions.md` §4.4), o la guardada si la fracción no se registró. No copia horas exactas ni enlaces a la nevera, que eran de aquel día. Sin llamar al modelo.

**Respuestas rápidas** (decisiones del usuario del 2026-11-21 y del 2026-11-22). La herramienta `offer_replies` recibe de 2 a 4 respuestas cortas (40 caracteres como mucho), la más probable primero, a la pregunta que el asistente hace en su respuesta; no escribe nada y su resultado (`replies`) se guarda como cualquier otro, así que una conversación reabierta las muestra en su último turno. El prompt pide usarla siempre que la pregunta tenga pocas respuestas probables, y preguntar cuando dude de algo de lo escrito que cambie los hidratos (qué alimento era, casero o de restaurante, peso crudo o cocinado, cuánto era "un plato"): añade lo más probable y pregunta, para que un toque lo confirme o lo corrija. Una pregunta por respuesta como mucho. Lo pulsado llega como un mensaje normal del usuario.

**Modo rápido** (decisión del usuario del 2026-11-22). Un mensaje que es solo una lista de alimentos con su cantidad ("arroz 150, pollo 120, pan 40") se añade entero sin conversación. **Cuándo cuenta como lista** (`is_quick_list`, `domain/assistant.py`):
- no lleva foto ni `?`;
- tiene de 1 a `QUICK_LIST_MAX_ITEMS` (12) partes, separadas por comas, saltos de línea, `;` o " y ";
- cada parte es un nombre y un número, en cualquier orden, con una unidad opcional (`g`, `gr`, `gramos`, `ml`, `ud`, `uds`, `unidades`) y un `de` opcional ("150 g de arroz").

La app lo decide antes de llamar al modelo, sin gastar nada. Ese mensaje:
- **Esfuerzo `low`.** Va como un mensaje de sistema dentro de `messages` (`{"role": "system", "content": [], "output_config": {"effort": "low"}}`, beta `mid-conversation-output-config-2026-07-01`), que, a diferencia de cambiar el `effort` de la petición, no invalida la caché. El siguiente mensaje que no sea una lista vuelve a `ASSISTANT_EFFORT` con otro igual.
- **Los cambios de esfuerzo se guardan.** Son filas `system` de `assistant_message` (§11.2.9), porque al reenviar la conversación tienen que seguir en su sitio. El esfuerzo vigente se calcula sobre el historial que se envía, no sobre todas las filas, porque la ventana de historial puede dejar fuera el último cambio.
- **Instrucción.** El bloque de contexto añade `Quick mode` y el prompt pide añadirlo todo con las cantidades dadas, sin preguntar, y contestar solo "Added N.", con como mucho una línea con lo que no pudo añadir o tuvo que suponer (y sus respuestas rápidas).

**Aprender de las correcciones** (decisión del usuario del 2026-11-22). DiaBot ajusta sus estimaciones a cómo las corrige el usuario. Se calcula con lo ya guardado, sin columnas nuevas (`calibration` en `services/assistant.py`, la lógica pura en `domain/assistant.py`). Se usan las comidas confirmadas de los últimos `CALIBRATION_DAYS` (90) días:
- **Cantidades.** Cada añadido de DiaBot con `amount_method = ai_estimate` (sus `tool_result`, con la fila y los gramos) se compara con lo servido de esa fila al confirmar (`amount / eaten_fraction` de su tanda).
- **Hidratos de los añadidos rápidos estimados.** Se comparan los hidratos por gramo que puso DiaBot con los `carbs_100g` que tiene ahora el añadido rápido, por si el usuario los cambió.
- **Grupos:** `photo` (el turno llevaba foto, y gana sobre los otros dos), `out` (la comida es `eating_out`) y `home`.
- **Cálculo.** Cada cociente se recorta a `[0.25, 4]` y se usa la mediana. Con al menos `CALIBRATION_MIN_SAMPLES` (5) muestras y una diferencia de más del 10 %, el bloque de contexto lleva una línea `Calibration` por grupo: le pide escalar esas estimaciones y decirlo en pocas palabras ("−15 %, as you usually correct").
- **Límites declarados:**
  - un `+1` cuenta como corrección, porque no queda registrado aparte;
  - los resultados guardados antes de que llevaran la fila (`food_id`) no cuentan, así que el ajuste empieza con las comidas registradas desde entonces;
  - solo hay línea en un chat con comida.

La preparación ya se aprende con **Lo habitual** de **Preparación con un toque**.

**Cartas** (decisión del usuario del 2026-11-22). Una foto de la carta de un restaurante hace dos cosas:
- **Para esta comida:** DiaBot estima el plato que dice el usuario con lo que pone la carta (nombre e ingredientes), junto con la foto del plato si la hay.
- **Para otro día:** DiaBot guarda los platos que puede leer en `menu_item` (§11.2.12), **siempre** que llega una carta, sin pedirlo, y lo dice en una línea. Si no sabe de qué sitio es, lo pregunta con respuestas rápidas y guarda después.

Una foto no se reenvía al modelo en los mensajes siguientes (§11.2.9), así que lo que necesite de la carta después lo lee de ahí. Dos herramientas:
- `save_menu` (`place`, `items`: `name`, `description`, `section`, `price`, `macros`, `macros_amount`; como mucho `MENU_ITEMS_PER_SAVE`, 60, por llamada). Crea o actualiza esos platos y responde cuántos guardó.
- `search_menu` (`query`, `place` opcional). Devuelve como mucho 8 platos guardados que se parecen, con sitio, sección, descripción y, si la carta los da, sus macros con `menu_item_id`.

**Macros de la carta** (idea del usuario del 2026-12-01, aprobada el 2026-12-24). Si la carta imprime los macros de un plato, se guardan con él como frase de smart macros y la cantidad a la que se refieren (§11.2.12); lo que no pone no se estima ahí. `add_estimate` los usa con `menu_item_id` y `menu_portions` (cuántas veces se comió esa cantidad: `0.5` es medio plato):
- El servidor lee los valores de la base y los multiplica; no los copia el modelo. Lo que la carta no imprime lo estima DiaBot (**Estimaciones completas**), y las notas dicen qué salió de la carta.
- **Con los hidratos impresos**, el añadido rápido es `official`, sin `estimate_basis` ni grupo de referencia, conserva las kcal de la carta y no cuenta en el ajuste de hidratos de **Aprender de las correcciones**. El peso sigue siendo `ai_estimate`.
- **Sin ellos** (solo kcal, por ejemplo) sigue siendo `ai_estimate`, `whole_dish`, con las kcal calculadas.
- Una corrección del usuario del mismo plato y sitio (`user_corrected`) manda sobre la carta: `ToolInputError`. No se combina con `reference_id` ni `ingredients`.

**El mismo sitio con otro nombre** (nota del usuario, 2026-12-23). Un sitio que solo se diferencia de uno guardado en mayúsculas, acentos, signos o artículos ("Tasca" y "La Tasca") es el mismo, y se usa el nombre ya guardado al guardar y al buscar (`saved_place_name`). Un nombre solo parecido no se une nunca por su cuenta, para no mezclar los platos de dos restaurantes. Si `search_menu` no encuentra nada en el sitio pedido, devuelve los sitios guardados (`MENU_PLACES_LISTED_MAX`, 30) para que DiaBot busque en el correcto o pregunte cuál es.

Cuando el usuario nombra un plato de un sitio, el prompt pide buscarlo en las cartas antes de estimarlo. La descripción solo informa la estimación: el plato se sigue añadiendo como añadido rápido o plato del sitio (**Tipo de entrada**), con `origin` = el sitio y `ai_estimate` (salvo **Macros de la carta**). Nada de una carta llega al modelo como instrucción: los textos guardados se envían como datos, recortados como los de Open Food Facts (**Datos**).

**Nevera** (decisión del usuario del 2026-11-22: guardar y sacar). Tres herramientas, con la misma validación que las acciones de Food (frontend_conventions.md §9.8) y los servicios de `services/fridge.py`:

- `show_fridge`: los táperes abiertos del usuario, con su id, nombre, sitio, caducidad, peso (si se pesó) y alimentos con sus gramos.
- `store_in_fridge`: un táper nuevo en `fridge` o `freezer`, guardado ahora con la caducidad por defecto de su sitio (`measurement_conventions.md` §4.8.2). Lleva alimentos o platos del usuario (`foods`, cada uno con sus gramos, su U2 y la preparación que dijo, con la regla de **Preparación**; sin U2, el `default_amount_method` del alimento; sin `final_state`, su estado inicial) o una receta (`recipe_id` y, opcional, sus raciones), nunca las dos cosas. Dos táperes son dos llamadas. Nombre y peso del contenido solo si el usuario los dice. No toca la comida y funciona también en un chat sin comida.
- `take_from_fridge`: saca una parte de un táper a la comida de la conversación, en `percent` (a ojo; 100 = entero) o en `grams` (solo si el táper tiene su peso), con `take_from_fridge` de siempre: se descuenta ya y, si se saca entero, el táper se vacía (§4.8.3, §4.8.6). Crea la comida como cualquier añadido y rechaza un chat sin comida.

Su resultado se guarda como cualquier otro: `stored` (nombre, sitio y gramos) da la tarjeta `Stored in the fridge` / `Stored in the freezer`, y lo sacado sale en `Added to the cart` con `kind = fridge` (frontend_conventions.md §9.11). Lo sacado no tiene botón `+1`.

**Quitar del carrito** (decisión del usuario del 2026-11-22: tarjeta con botón). Cuando el usuario corrige algo que sobra ("quita la cerveza", "eso no era…"), el asistente añade lo correcto si lo hay y llama a `propose_removal` con los ids de `show_meal` de lo que sobra. La herramienta **no borra nada**: comprueba que las filas son de la comida de la conversación y devuelve `removal`, una lista con el id, el nombre y los gramos de cada una. La página la muestra como la tarjeta `Remove from the cart?`, con un botón `Remove` por fila (frontend_conventions.md §9.11). `POST /assistant/remove/{portion_id}` (`remove_proposed_food`, `services/assistant.py`) quita la fila sin llamar al modelo: vuelve a leer de la conversación guardada que esa fila se propuso, nunca lo toma del navegador; comprueba que sigue en la comida, que la comida sigue planificada, y la borra con `delete_planned_portion`, la misma función que el carrito, así que lo sacado de un táper vuelve a él (§4.8.6). Una fila no propuesta o que ya no está da `404` y una comida confirmada `409`. El prompt pide no decir nunca que algo está quitado.

**Preparación con un toque** (decisiones del usuario del 2026-11-21 y del 2026-11-22: todos los alimentos y los tres campos). En cada alimento que añade, por cada uno de `cooking`, `final_state` y `conservation` que el usuario no dijo, `add_food` deja el campo en `null`, como siempre (nunca se supone la preparación habitual; `final_state` toma entonces el estado inicial del alimento, `measurement_conventions.md` §6.11), y da sus opciones. Desde el 2026-12-12 (decisión del usuario, `study_conventions.md` §2.1, "Qué se pide en cada alimento") solo ofrece la cocción en los alimentos con almidón y la conservación donde aplica; la textura final, como siempre. En un alimento con preparación opcional rellena la cocción si el usuario la dice ("frito"), sin ofrecer opciones; en uno sin preparación no rellena cocción ni conservación aunque las diga. Las opciones: `cooking_options`, `final_state_options` y `conservation_options`, de 2 a 3 valores de su enum, los más probables para ese alimento en ese contexto, el más probable primero. El resultado las guarda en `preparation_options`, por campo, solo los valores conocidos, sin repetir, como mucho 3. `POST /assistant/preparation/{portion_id}` (`field`, `value`) pone uno sin llamar al modelo: el servidor vuelve a leer de la conversación guardada los valores ofrecidos para esa fila y ese campo (los últimos, si se ofrecieron varias veces), nunca los toma del navegador, y rechaza con `404` un valor no ofrecido o una fila que ya no está en la comida, y con `409` una comida ya confirmada. Escribe con la misma función que el carrito, así que puede fusionar la fila con una igual de su plato (`measurement_conventions.md` §4.6.4). El prompt pide no preguntar en la respuesta lo que ya ofrecen estos botones. Un `value` vacío vacía el campo (`CLEAR`), si el campo tenía opciones ofrecidas: es pulsar otra vez la píldora elegida. **Lo habitual** (decisión del usuario del 2026-11-22): `get_usual_preparation` (`database/queries/entries.py`) da, por alimento o plato, el valor más frecuente de cada campo en las comidas confirmadas de los últimos `USUAL_PREPARATION_DAYS` (90) días. `search_my_foods` lo devuelve como `usual_preparation`, y el prompt pide incluirlo entre las opciones, el primero salvo que el chat diga otra cosa. La barra además lo pone el primero con `with_usual_first`, aunque el modelo no lo haya hecho.

**Conversaciones guardadas.** Cada conversación se guarda con sus mensajes, las llamadas a herramientas y lo que acabó en el carrito (`study_conventions.md` §7.1). Contrato de las tablas en §11.2.9. Las fotos se guardan aparte, en `assistant_photo` (§11.2.10).

**Implementación** (decisiones del usuario del 2026-11-12: dos tablas, envío síncrono, selector de comida y alimentos de Ciqual u OFF mediante el formulario precargado).

- **Llamada al modelo** (`integrations/anthropic_client.py`). Usa `client.beta.messages.create` sin streaming, porque las respuestas son cortas, con `max_tokens` 16000 (decisión del usuario del 2026-11-22: con 4096, una respuesta con pensamiento se cortaba a mitad de `add_new_food`; solo se paga lo que se escribe, y queda por debajo del límite del SDK sin streaming). Lleva tres opciones:
  - pensamiento adaptativo (el valor por defecto del modelo) con `block_binding.prefix_mismatch_behavior = "drop_block"`;
  - caché de toda la petición (`cache_control` de nivel superior);
  - respaldo del servidor ante una negativa (`fallbacks: "default"`), solo en los modelos que lo tienen: Haiku no lo tiene y no se envía.

  `drop_block` hace falta porque cada foto guardada es un marcador de texto. Eso cambia el historial al que estaban ligados los bloques de pensamiento anteriores, y sin esta opción la API rechazaría la llamada con un `400`. El SDK no reintenta (`max_retries = 0`): sus reintentos no se pueden acotar por el presupuesto de tiempo del mensaje. Los reintentos los hace el servicio (**Turno**). Enviar un mensaje no escribe nada en el proveedor, así que repetirlo es seguro (§8.7).
- **Herramientas** (`services/assistant_tools.py`), en una lista fija y en un orden fijo, porque forman parte del prefijo cacheado:
  - `search_my_foods`: lo que ve en Food, con la consulta de las menciones `/` y como mucho 5 filas, y las `past_estimates` de **Referencias de estimación**;
  - `search_reference_foods`: Ciqual u OFF;
  - `save_menu` y `search_menu`: los platos de las cartas de restaurante (**Cartas**);
  - `add_food`: un alimento o plato, en gramos o en raciones, con su `amount_method`;
  - `add_recipe`;
  - `add_estimate`: un añadido rápido con `ai_estimate` en U1 y U2, en uno de los tres modos de **Referencias de estimación**, o con los macros de una carta (**Cartas**);
  - `show_meal`: la comida con sus platos y alimentos, con sus ids y los campos que se pueden cambiar, el borrador de su insulina y las plumas rápidas abiertas. Cada alimento lleva su cafeína (`caffeine_mg`) y su alcohol (`alcohol_g`) de la cantidad comida, solo cuando el alimento tiene ese dato (decisión del usuario del 2026-11-28);
  - `draft_new_food`: `ciqual`, `open_food_facts`, `label` o `estimate`, con los campos de **Alimentos nuevos**;
  - `draft_manual_intake`: el borrador de **Platos manuales**;
  - `add_new_food` y `add_new_dish`: crean un alimento o un plato provisional y lo añaden a la comida (**Alimentos provisionales**), con la cantidad, `amount_method`, el plato y la preparación de `add_food`;
  - `add_plate`: un plato vacío, con nombre y offset opcionales;
  - `update_meal`, `update_plate` y `update_food`: los cambios de **Edición de la comida**;
  - `update_insulin`: el borrador de **Insulina**;
  - `draft_recipe`: el borrador de **Recetas**.

  `add_food` y `add_estimate` aceptan el plato de destino (`null` = el último), y `add_food` la preparación.

  Un resultado de Ciqual o de OFF no se añade directamente: se ofrece su formulario de alta precargado, como el de una etiqueta. Las herramientas son `strict`, salvo `add_estimate`, `draft_new_food`, `draft_manual_intake`, las cuatro `update_*` y `draft_recipe`. La API admite como mucho 16 parámetros anulables entre todas las herramientas `strict`, y esas tienen muchos campos opcionales. Sus handlers validan todos los valores igualmente (§7).
- **Turno** (`services/assistant.py`). Las lecturas que preparan el mensaje se cierran con un `commit` antes de la primera llamada al modelo, para que ninguna transacción (ni sus bloqueos) quede abierta mientras el modelo responde. Cada ronda de herramientas es una transacción: guarda a la vez lo que hacen las herramientas y los mensajes que lo explican, así que la conversación siempre se puede reenviar. Cada herramienta corre en su propio savepoint, y si falla no deja nada. **Presupuesto de tiempo** (auditoría general H-05): el mensaje entero, reintentos y rondas incluidos, dura como mucho `ASSISTANT_MESSAGE_BUDGET_SECONDS` (75 s por defecto, entre 20 y 95), por debajo de los ~100 s que Cloudflare espera una respuesta. Una petición cortada por el túnel seguiría escribiendo en el servidor mientras el usuario ve un error y la repite, duplicando alimentos. Cada llamada recibe como timeout lo que queda del presupuesto, sin pasar de `ASSISTANT_TIMEOUT_SECONDS`, y si quedan menos de 8 s no se hace. Una llamada que falla por un motivo transitorio (`429`, `5xx` o red) se repite hasta dos veces, tras 2 s y 6 s, si el presupuesto lo permite; en la primera ronda no hay nada guardado, y en las siguientes el turno se reanuda en vez de quedarse a medias. Un timeout no se repite, porque ya gastó el presupuesto. Un `4xx` tampoco, porque volvería a fallar. Si una ronda posterior a la primera sigue fallando o se acaba el tiempo, se conserva lo hecho y se avisa (`The assistant stopped before finishing`). Al llegar a `ASSISTANT_MAX_TOOL_ROUNDS`, las llamadas pendientes se contestan como no ejecutadas, para que el historial siga siendo válido. **Respuesta cortada con una llamada** (2026-11-22): si la respuesta llega cortada (`max_tokens`) con una llamada a herramienta, esa llamada no se ejecuta ni se guarda, y se avisa de que la respuesta se cortó. Si se guardara, la API rechazaría con un `400` todos los mensajes siguientes de ese chat. Por la misma razón, el historial que se reenvía pasa antes por `without_unanswered_calls` (`domain/assistant.py`), que quita las respuestas cuyas llamadas no tienen resultado en la fila siguiente y los resultados sin llamada. Así se arreglan también los chats guardados antes de este cambio, sin tocar la base.
- **Turno en segundo plano** (decisión del usuario del 2026-11-21, que sustituye a "síncrono" del 2026-11-12). Antes el mensaje se respondía dentro de la petición, y salir de la página la cortaba: el servidor seguía y guardaba la respuesta, pero el usuario veía un error y, en un chat nuevo, no volvía a encontrarla. Ahora:
  - `POST /assistant/message` valida, guarda un `assistant_turn` en `queued` y responde al momento con el mensaje y `Thinking`. Un hilo del propio proceso (`services/assistant_turns.py`, un `ThreadPoolExecutor` de 2 hilos) hace el turno de siempre (`send_assistant_message`, sin cambios en sus rondas, su presupuesto ni su registro) y escribe el resultado en el turno.
  - La página pregunta por el turno cada segundo (`GET /assistant/turn/{id}`, desde el 2026-12-18; antes cada 2 s): `204` mientras espera en el mismo paso, la respuesta cuando está guardada y el bloque de fallo si falló. Salir de la página no corta nada, y al volver se ve el mensaje esperando o su resultado (§11.2.11, **Visto**).
  - **En vivo** (decisión del usuario del 2026-12-18). Antes de cada ronda de herramientas, el hilo escribe en `assistant_turn.step` el nombre de la primera herramienta de la ronda, y lo deja hasta la siguiente: las herramientas tardan milisegundos y casi todo el turno es el modelo leyendo sus resultados, así que un paso que se vaciaba al acabar la herramienta no se llegaba a ver (corregido el 2026-12-18). Antes de la primera herramienta, `Thinking`. Lo escribe en una conexión propia, porque la del turno tiene abierta la transacción de las herramientas; un fallo ahí solo se registra. La página traduce el nombre a una frase (`turn_step_text`; una herramienta sin frase, o ninguna, es `Thinking`). No se descartó el streaming por SSE: daría el texto palabra a palabra, pero cambia cómo corren los turnos y obliga a cuidar las conexiones cortadas en el móvil.
  - **Parar** (decisión del usuario del 2026-12-18). Mientras un mensaje espera, el botón de enviar pasa a ser uno cuadrado de parar (`POST /assistant/turn/stop`), que escribe `assistant_turn.stop_requested_at`. El hilo lo mira, en una conexión propia, antes de cada llamada al modelo y antes de las herramientas de cada ronda: si está, descarta la respuesta que llegue y termina. **Lo hecho se queda** (lo añadido al carrito, los borradores), y el mensaje del usuario se guarda en la conversación sin respuesta, así que el modelo lo ve en el siguiente; la página lo marca `Stopped`. La llamada en curso no se puede cortar: hasta que vuelve, el bloque dice `Stopping`. Si se para un primer mensaje de `New meal`, la comida planificada se crea igual, porque la conversación la necesita.
  - **Títulos** (decisión del usuario del 2026-12-18). Tras guardar la primera respuesta de una conversación sin título, una llamada aparte, corta y sin herramientas ni pensamiento, a un modelo pequeño (`ASSISTANT_TITLE_MODEL`, Haiku por defecto) le pone de 3 a 5 palabras a partir del primer mensaje y la primera respuesta (`create_title`, `integrations/anthropic_client.py`). Se guarda en `assistant_conversation.title` solo si sigue vacío, y se limpia (`parse_chat_title`: una línea, sin comillas ni punto final, 60 caracteres). Va antes de dar el turno por terminado, para que la barra de la respuesta ya lo muestre: la respuesta espera por él como mucho 5 s. Si falla, se registra y la lista sigue mostrando la primera frase. Se ve en la píldora de la barra, encima de la comida, y bajo cada comida en la lista de chats (`frontend_conventions.md` §9.11). Un mensaje solo de fotos espera al siguiente con texto. Cuesta una llamada pequeña por conversación.
  - **Mientras espera** (2026-11-22). Cada ronda del turno se guarda al terminar, así que la conversación ya tiene el mensaje antes de la respuesta. Mientras el turno está pendiente, el hilo que se dibuja (la página, `/assistant/thread`) deja fuera los mensajes de esa conversación guardados desde que se envió (`conversation_turns(..., before=)`): el bloque `Thinking` ya los muestra, y si no el mensaje saldría dos veces.
  - **Uno a la vez por usuario.** Otro envío mientras el asistente responde es `409`, con "The assistant is still answering your last message.".
  - **Reinicio.** Un hilo no sobrevive a un reinicio del servidor (un despliegue, o `--reload` en desarrollo). Al arrancar, los turnos pendientes pasan a `failed` con "The server restarted before the assistant answered. Send it again." y no se repiten, porque una ronda ya pudo escribir en el carrito.
  - **Fallos.** Un fallo del proveedor en la primera llamada, o la comida confirmada o borrada, deja el turno en `failed` con el mensaje de siempre; no se guardó nada, y la página devuelve el texto al compositor vacío para reenviarlo (las fotos se vuelven a adjuntar). Un fallo en una ronda posterior sigue como antes: se conserva lo hecho y se avisa debajo de la respuesta.
  - Sin dependencias nuevas (ni Redis ni otra cola): basta para un usuario y un proceso. Si algún día hay varios procesos, cada uno responde los suyos, porque el turno se crea y se lanza en el mismo.
- **Contexto.** Cada mensaje del usuario empieza con un bloque `<daybetes_context>` que escribe el servidor y que la página no muestra. Lleva la hora local, la comida (nombre, hora y lo que ya tiene) y las entradas fijadas con `/`, ya releídas. El `system` está en inglés, es fijo y pide responder en el idioma en que escribe el usuario.
- **Registro** (§8.3). Una línea `INFO` por mensaje del usuario, con la conversación, el modelo, las rondas, los tokens de cada clase, la duración y el resultado. Un fallo del proveedor en la primera llamada se registra una vez en la ruta, con el motivo interno del adaptador (`assistant_timeout`, `assistant_status_400`...). Un fallo en una llamada posterior no llega a la ruta: el servicio registra un `WARNING` por intento, con el motivo en el texto, la conversación, la ronda y el intento.
- **Errores.** Las acciones del asistente usan el canal de errores de las acciones en línea: status semántico, cuerpo vacío y toast (`error_conventions.md` §7.1). HTMX no reemplaza nada, y el texto y las fotos se quedan en el compositor para volver a enviarlos. Tras un envío fallido la página vuelve a cargar la conversación (`/assistant/thread?conversation_id=`), para que se vea lo que ya llegó al carrito antes de repetir el mensaje. Desde el 2026-11-21 la respuesta llega en segundo plano (**Turno en segundo plano**): la comida confirmada o borrada y el fallo del proveedor ya no son el status del envío, sino el motivo del turno fallido, con los mismos textos ("That meal was confirmed or deleted. Choose another meal." y "The assistant is not available right now. Try again in a moment.").

## 9. Endpoints, HTTP y HTMX

### 9.1 Contrato del endpoint

Cada endpoint debe tener una responsabilidad principal y un contrato explícito de:

- método HTTP;
- ruta y parámetros;
- categoría de acceso;
- datos de entrada y transporte;
- servicio o CRUD utilizado;
- unidad de trabajo y ownership de conexión;
- formato de respuesta;
- comportamiento de éxito;
- comportamiento ante repetición.

La decisión entre llamar directamente a CRUD o delegar en un servicio sigue la sección 1.2. Las reglas de excepciones, códigos de error, mensajes y estructuras de error pertenecen exclusivamente a `conventions/error_conventions.md`. Las reglas de validación pertenecen a la sección 7; ownership a la sección 5; transacciones a la sección 2; e idempotencia a la sección 6.

### 9.2 Métodos y rutas

- `GET` solo realiza lecturas. Única excepción (decisión del usuario del 2026-11-25): `assistant_turn.seen_at` (§11.2.11), que se escribe al mostrar el resultado de un turno. No es un dato del estudio, repetirlo deja la misma fila y solo afecta al dueño. Una petición de precarga (`HX-Preloaded: true`, `frontend_conventions.md` §12) no lo escribe, porque puede no mostrarse nunca (decisión del usuario del 2026-11-27): la página lleva los turnos que habría marcado en `data-mark-seen`, y `static/js/assistant.js` los marca con `POST /assistant/turn/{turn_id}/seen` cuando la página se muestra.
- `POST` se utiliza para creaciones y acciones de negocio mutadoras.
- `PUT` representa sustitución completa únicamente si el endpoint lo documenta.
- `PATCH` representa actualización parcial únicamente si el endpoint lo documenta.
- `DELETE` se utiliza para borrado físico o eliminación de relaciones según el contrato.
- El soft-delete se expone mediante una acción `archive_<entity>` o una ruta equivalente explícita.

No se utiliza `GET` para modificar datos. **Una ruta solo acepta el método que declara**, y `HEAD` si es un `GET`: otro método responde `405` (decisión 2026-11-06). El método es el nombre de su función (`def post`), y todas las rutas se registran con `single_method_rt` (`routes/http_methods.py`), porque FastHTML, por sí solo, acepta `GET` y `POST` en una función anidada. El arranque falla si una ruta se registra de otra forma y acepta varios métodos. Las rutas usan nombres de recursos claros, parámetros específicos como `event_id` o `recipe_id` y no reciben `user_id` como fuente de autorización.

Una misma entidad usa un único segmento de recurso en todas sus rutas: el plato manual es `manual_intake` tanto al crear como al editar o archivar, y no `manual` en unas y `manual_intake` en otras. Al renombrar una ruta, la antigua se elimina en el mismo cambio y se actualizan todas sus referencias. No se mantienen alias de compatibilidad: una página abierta antes del despliegue recibe un `404` y basta con recargarla (hallazgo 20 de `audit_manual_intake.md`).

### 9.3 Canales y formato de respuesta

Un endpoint debe declarar si devuelve HTML completo, fragmento HTML o JSON. No se mezclan formatos arbitrariamente.

| Situación | HTML tradicional | HTMX | JSON |
|---|---|---|---|
| Navegación correcta | HTML completo | fragmento o `HX-Location` (§9.4) | no aplica |
| Creación correcta | `303` o HTML según contrato | fragmento, evento o `HX-Location` (§9.4) | `201` o `200` |
| Validación visual | página/formulario según contrato | `200` + fragmento mínimo de error | `422` estructurado |
| Error no visual | según `error_conventions.md` | según `error_conventions.md` | según `error_conventions.md` |

Todos los errores y sus formatos se definen en `conventions/error_conventions.md`. Esta tabla solo define el canal de transporte.

### 9.4 Códigos de éxito y redirecciones

- `200` indica una respuesta correcta con contenido o fragmento.
- `201` indica creación correcta en una API HTTP convencional.
- `204` indica éxito sin cuerpo cuando el cliente no necesita fragmento, evento ni mensaje.
- `303` se utiliza después de un `POST` tradicional cuando la operación termina en navegación.
- Una petición HTMX que termina en navegación utiliza `HX-Location` (decisión del usuario del 2026-11-26, que sustituye a `HX-Redirect`): cambia de página como el resto de la navegación, sin recargarla, y deja la página anterior en el historial, así que `Back` sigue funcionando (`frontend_conventions.md` §5). `HX-Redirect`, que recarga la página entera, queda solo para cuando hace falta empezar de cero: entrar, salir o cambiar de sesión. `static/js/form_drafts.js` da por guardado un formulario con cualquiera de las dos cabeceras.

Los códigos de error no se redefinen aquí; se aplican desde `error_conventions.md`.

### 9.5 HTMX

Cada acción HTMX debe definir:

- si exige el header `HX-Request`;
- `hx-target` esperado;
- `hx-swap` esperado;
- fragmento devuelto en éxito;
- fragmento mínimo de validación si falla la entrada;
- eventos `HX-Trigger`, si existen;
- navegación posterior, si existe.

Las acciones equivalentes deben usar el mismo patrón.

#### Validación HTMX

Los errores de validación que deban mostrarse dentro de un formulario utilizan deliberadamente:

- status HTTP `200`;
- un fragmento HTML mínimo;
- un target visible y estable;
- el componente común de error;
- ningún redirect ni evento de éxito.

Esta excepción existe para que HTMX inserte el mensaje directamente en el formulario. No se extiende automáticamente a autenticación, autorización, recurso inexistente, conflicto, rate limiting o infraestructura, que conservan sus status semánticos según `error_conventions.md`.

El fragmento mínimo no debe reconstruir la página completa ni ejecutar consultas adicionales innecesarias.

#### Targets y swaps

- `innerHTML`: reemplaza el contenido de un contenedor.
- `outerHTML`: reemplaza el propio componente.
- `none`: no intercambia cuerpo; solo se usa si el contrato depende de headers/eventos o de un refresco posterior.
- `beforeend`: añade contenido y solo se usa cuando la operación es una adición.

El target debe tener un ID estable y una responsabilidad visual única. No se cambia el target entre acciones equivalentes sin actualizar el contrato.

El refresco posterior solo ocurre cuando `event.detail.successful` es verdadero. En los errores de validación HTMX con status `200`, el frontend debe distinguir el fragmento de error mediante el target o contrato específico y no tratarlo como una operación de éxito global.

#### Eventos HTMX

- `HX-Trigger` se reserva para eventos documentados.
- Los nombres de eventos son estables y describen el hecho ocurrido, no una implementación interna.
- Un evento de éxito no se emite en una respuesta de validación fallida.
- No mezclar `HX-Redirect`, `HX-Location` y fragmentos intercambiados para el mismo flujo sin una decisión documentada.

#### Contrato HTMX del carrito

El carrito usa **refresco local**: cada acción devuelve el fragmento mínimo
que ha cambiado, no la página entera (decisión 2026-09-10). Como consecuencia
el `hx-target` deja de ser uniforme, así que la relación acción → target → swap
→ fragmento se declara aquí y no solo en el código. Toda acción HTMX del
carrito exige el header `HX-Request` (`403` si falta) y lleva `hx-target`
**explícito**: sin él, htmx toma como target el propio elemento que dispara la
petición y el swap `outerHTML` lo destruye.

| Acción (`POST /cart/event/{id}/…`) | `hx-target` | `hx-swap` | Fragmento de éxito |
|---|---|---|---|
| `meal_hour` (hora y fecha) | `#cart_events_list` | `outerHTML` | `cart_events_list(...)` — es la única acción que reordena la lista (`meal_time`) |
| `name`, `notes`, `meal_type`, `eating_out`, `insulin_dose`, `injection_zone` | `#cart_card_event_{id}` | `outerHTML` | `CartCard(event, portions, plates)` |
| `insulin_pen` (`insulin_pen_id`, un boli abierto de rápida) e `insulin_units` (vacío es sin dosis), junto a la zona (`measurement_conventions.md` §8.4) | `#cart_card_event_{id}` | `outerHTML` | `CartCard(...)`. Solo con `insulin_dose = TRUE` y la comida `planned` (`409` en otro caso). La opción `+ New pen` no envía nada: abre el pop-up de abrir boli |
| `POST /cart/portion/{portion_id}/amount` (payload `amount_value` + `amount_unit`), `…/offset`, `…/move`, `…/delete` | `#cart_card_event_{id}` | `outerHTML` | `CartCard(event, portions, plates)` |
| `POST /cart/portion/{portion_id}/amount_method` (`value`: un código de `AmountMethod` o vacío = "no indicado"; sustituye a `…/strictly_weighed` el 2026-11-12, U2 de `study_conventions.md` §6.3. `…/macros_quality` se retiró el 2026-10-09: es un dato del alimento, `measurement_conventions.md` §6.11) | `#macros_summary_event_{id}` | `outerHTML` | `Div(MacrosSummary(...), id="macros_summary_event_{id}")`; el `<select>` nativo ya muestra su valor, así que no hay swap OOB. Un código desconocido es `422` |
| `POST /cart/portion/{portion_id}/is_cooked_weight` | `#macros_summary_event_{id}` | `outerHTML` | `Div(MacrosSummary(...), id="macros_summary_event_{id}")` |
| `POST /cart/portion/{portion_id}/preparation/confirm` (tick de la preparación por confirmar, `frontend_conventions.md` §7.1: `cooking` y `conservation`, solo los campos del bloque; uno vacío se escribe `NULL` y uno ausente no se toca, así que la textura y la madurez nunca cambian aquí) | `#cart_card_event_{id}` | `outerHTML` | `CartCard(event, portions, plates)`, porque puede fusionar la fila (`measurement_conventions.md` §4.6.4). Un valor fuera de su lista es `422`; los valores no se comprueban contra las opciones ofrecidas, que solo ordenan, como en `Adjust` |
| `POST /cart/portion/{portion_id}/fridge` (guardar parte en la nevera, `frontend_conventions.md` §7.15) | `#cart_card_event_{id}` | `outerHTML` | `CartCard(event, portions, plates)` y el evento `fridgeStored` |
| `POST /cart/event/{id}/plate`, `POST /cart/plate/{plate_id}/name`, `…/offset`, `…/apply_offset`, `…/delete` | `#cart_card_event_{id}` | `outerHTML` | `CartCard(event, portions, plates)` |
| `POST /cart/plate/{plate_id}/splash/{splash_button_id}` (un botón `+ <alimento> <g> g` bajo la tanda, decisión del usuario del 2026-12-12, `frontend_conventions.md` §9.5; sin payload: los gramos y el alimento se leen del botón, §11.2.24) | `#cart_card_event_{id}` | `outerHTML` | `CartCard(...)`, porque puede fusionar la fila (`measurement_conventions.md` §4.6.4). Solo en una comida `planned` (`409` en otro caso); una tanda o un botón que no son del usuario, o un alimento que ya no ve, `404`. Los botones de una tanda comparten la cola de su fila (`hx-sync`, `frontend_conventions.md` §7.10) |
| `delete`, `confirm` | `#cart_card_event_{id}` | `outerHTML` | cuerpo vacío (la tarjeta desaparece) y, si no queda ningún evento planificado, swap OOB de `#cart_body` con el carrito vacío. `confirm` añade el evento `mealConfirmed` con el id de la comida |
| `confirm` con una tanda no comida entera y sin `leftovers_reviewed` | `#cart_leftovers_body` (`HX-Retarget`) | `innerHTML` (`HX-Reswap`) | el pop-up de sobras (`frontend_conventions.md` §7.14), sin escribir nada; el mismo patrón que la confirmación de quitar un favorito. Un error de validación del plan de sobras es `200` con `ModalFormError` reenviado a `#cart_leftovers_message` |
| `POST /cart/event/{event_id}/recipe` y `POST /cart/plate/{plate_id}/recipe` (guardar la comida o la tanda como receta, `frontend_conventions.md` §7.13) | `#cart_card_event_{id}`, declarado pero sin swap | `none` | cuerpo vacío y el evento `recipeSaved` (`HX-Trigger`); `static/js/cart_units.js` muestra el aviso de éxito `Recipe saved`. La tarjeta no cambia |
| `archive`, `restore` | página completa del carrito | `outerHTML` | `cart_main(...)`; no están enlazadas desde ninguna tarjeta todavía |

Los dos flags de tres estados se repintan **fuera de banda** junto al resumen: el control lleva
en `hx-vals` el estado siguiente, calculado en el servidor, así que si no se repinta desde la fila
recién guardada sigue enviando el mismo valor y muestra un estado que la fila ya no tiene
(`frontend_conventions.md` §6). El checkbox de `is_cooked_weight` no lo necesita: el navegador ya
pinta su propio estado.

El borrado de un ingrediente tiene **ruta propia** (`…/delete`) y no se expresa como cantidad `0`
(decisión 2026-09-22): `…/amount` responde `422` a `<= 0`. Un mismo endpoint no puede tener dos
comportamientos irreversiblemente distintos según el payload (§9.1, §9.2).

Fragmento de error: ninguno. Las acciones del carrito son ediciones en línea,
no un formulario de guardado, así que **no** aplican la excepción de `200` +
fragmento de esta misma sección: conservan el status semántico de su categoría
y el aviso viaja por el canal de error visible definido en
`error_conventions.md` §7. Eventos `HX-Trigger`: `appError`; en el éxito de
guardar una tanda o una comida como receta, `recipeSaved`; y al confirmar, `mealConfirmed`,
que cierra el pop-up de sobras (`static/js/fridge.js`).

Añadir un botón nuevo al carrito obliga a elegir una de las filas de esta
tabla o a añadir una nueva; no se deja el `hx-target` implícito.

#### Contrato HTMX de la nevera

La pestaña `Fridge` de Food (`frontend_conventions.md` §9.8, `routes/fridge_routes.py`) sigue el
modelo del carrito: cada acción exige `HX-Request` (`403` si falta), lleva `hx-target` explícito y
devuelve la lista entera de tuppers, que es pequeña. Los errores que no son de formulario viajan
por el canal de error visible (`error_conventions.md` §7.1).

| Acción | `hx-target` | `hx-swap` | Fragmento de éxito |
|---|---|---|---|
| `GET /food/fridge/{id}/actions`, `…/actions/edit`, `…/actions/discard` (vistas del pop-up de acciones) | `#food_actions_modal_body` | `innerHTML` | la vista; `static/js/food_actions.js` abre el pop-up al llegar la primera |
| `POST /food/fridge/{id}/location` (`location`) | `#food-list` | `innerHTML` | la lista. Repetirla es un no-op (§6.3) |
| `POST /food/fridge/{id}/discard` | `#food-list` | `innerHTML` | la lista y el evento `fridgeChanged`, que cierra el pop-up |
| `POST /food/fridge/{id}/edit` (`name`, `expires_at`, `content_weight`) | `#fridge_edit_message` | `innerHTML` | cuerpo vacío, la lista fuera de banda (`#food-list`) y `fridgeChanged`. Un error de validación es `200` con `ModalFormError` en ese mismo destino (excepción de formulario de esta sección) |
| `GET /food/fridge/{id}/actions/take` (vista de sacar) | `#food_actions_modal_body` | `innerHTML` | la vista |
| `POST /food/fridge/{id}/take` (`amount_value`, `amount_unit`, y `intake_event_id` y `plate_id` de la cabecera) | `#fridge_take_message`; `none` desde `Eat` | `innerHTML` | cuerpo vacío, la lista fuera de banda y `fridgeChanged` y `fridgeTaken`. Un error de validación es `200` con `ModalFormError` |
| `GET /food/actions/{entry_type}/{id}/fridge` (guardar desde la fila) | `#food_actions_modal_body` | `innerHTML` | la vista |
| `POST /food/fridge/store_recipe/{recipe_id}` (ficha de una receta, `frontend_conventions.md` §9.7) | el mensaje de la ficha | `innerHTML` | cuerpo vacío y `fridgeStored`. Validación: `200` + fragmento |
| `POST /food/fridge/store/{entry_type}/{id}` (desde la ficha, `frontend_conventions.md` §9.4, o desde la fila) | el mensaje de la ficha o `#food_actions_store_message` | `innerHTML` | cuerpo vacío y `fridgeStored` con el sitio. El error de validación es `200`: `ModalFormError` dentro del pop-up, que la ruta reconoce por `HX-Target`, y el mensaje de la ficha fuera |

Eventos `HX-Trigger`: `fridgeChanged` (cierra el pop-up), `fridgeTaken` y `fridgeStored` (avisos de éxito, porque la página no muestra la comida ni el tupper nuevo), en `static/js/fridge.js`, y, en los errores, `appError`. Sacar a una comida nueva añade `mealCreated` (`frontend_conventions.md` §7.7).

#### Contrato HTMX de los bolis y las marcas

Páginas `Pens` y `Brands` de ajustes y pop-up de abrir boli (`frontend_conventions.md` §9.9, `routes/insulin_routes.py`). Cada acción exige `HX-Request` (`403` si falta). Un error de validación de un formulario es `200` con `ModalFormError` en el mensaje del pop-up (excepción de formulario de esta sección); el resto de errores viajan por el canal de error visible (`error_conventions.md` §7.1).

| Acción | `hx-target` | `hx-swap` | Fragmento de éxito |
|---|---|---|---|
| `POST /insulin/pens` (abrir un boli: `insulin_brand_id` o los campos de una marca nueva, `format`, `opened_date`) | `#insulin_pen_modal_error` | `innerHTML` | cuerpo vacío y `penCreated` con `{id, label, insulin_type}`: `static/js/insulin_pens.js` cierra el pop-up, añade el boli a los selectores de boli de la página y lo elige en el que abrió el pop-up |
| `POST /insulin/pens/{id}/update` (`format`, `expires_date`, `capacity_units`) | `#insulin_pen_edit_error_{id}` | `innerHTML` | cuerpo vacío e `insulinChanged`, que cierra el pop-up y repinta la lista |
| `POST /insulin/pens/{id}/discard` | ninguno | `none` | cuerpo vacío e `insulinChanged` |
| `POST /insulin/brands` y `POST /insulin/brands/{id}/update` (`name`, `insulin_type`, `in_use_days`, `pen_units`) | `#insulin_brand_form_error` / `#insulin_brand_edit_error_{id}` | `innerHTML` | cuerpo vacío e `insulinChanged` |
| `POST /insulin/brands/{id}/delete` | ninguno | `none` | cuerpo vacío e `insulinChanged` |
| `GET /settings/insulin/pens/list` y `GET /settings/insulin/brands/list` | `#insulin_pens_body` / `#insulin_brands_body` | `innerHTML` | la lista de bolis o de marcas, con sus pop-ups. `static/js/insulin_pens.js` repinta la de la página abierta |

| `GET /insulin/injection_meals` (`select_id`, `type_without_pen`, el boli, la hora, la comida elegida, `meal_chosen` y `can_create`, que añade `+ New meal`) | el propio campo `Meal` | `innerHTML` | el selector de comidas; vacío con un boli de basal; `204`, que no cambia nada, con la hora o el boli a medias |
| `POST /menu/injection_log` (`insulin_pen_id`, `units`, `zone`, `shot_hour`, `shot_date`, `intake_event_id`: vacío es corrección, `new` crea la comida y, si falta con una rápida, error del formulario) | `#menu_injection_error` | `innerHTML` | cuerpo vacío e `injectionLogged`, que cierra el pop-up, avisa y repinta el menú; con `new`, lleva `leaves` (no repinta), `in_cart` si la comida fue al carrito y `HX-Location` a `/food?cart_meal=<id>` (modo `meals`) o `/food?eaten_meal=<id>` (modo `quick`) |
| `POST /settings/injections/{id}/update` (los mismos campos; si falta `intake_event_id`, conserva la comida que tenía) | `#settings_injection_error_{id}` | `innerHTML` | cuerpo vacío e `injectionUpdated` con el pop-up, que lo cierra y repinta el registro o, en el histórico, el día o la comida abierta (`dbRepaintHistory`) |
| `GET /settings/injections/{id}/edit` (desde el histórico, `frontend_conventions.md` §9.14) | el hueco de pop-ups de la página (`#study_log_modal_slot`) | `innerHTML` | el pop-up de edición, con `Delete`, y su confirmación; el hueco abre el primero. Sin `HX-Request`, `403`; una inyección que no es del usuario o ya no existe, `404` por el canal visible |
| `POST /settings/injections/{id}/delete` | ninguno | `none` | cuerpo vacío e `injectionUpdated` |

Eventos `HX-Trigger`: `penCreated`, `insulinChanged`, `injectionLogged` e `injectionUpdated`, en `static/js/insulin_pens.js`, y, en los errores, `appError`.


La entrada se extrae y valida según la sección 7 antes de crear el `Request` o `Command`. El usuario autenticado procede del contexto de sesión.

Los botones que disparan escrituras deben deshabilitarse o mostrar estado de carga. Esta protección mejora la UX, pero no sustituye las reglas de idempotencia de la sección 6.

Cada endpoint mutador debe documentar qué ocurre si se repite la petición: no-op, mismo resultado, conflicto `409` o error por estado incompatible.

### 9.7 Paginación

Los endpoints paginados utilizan una única convención:

- `limit`: máximo de elementos;
- `offset`: desplazamiento;
- `page`: solo cuando el endpoint utiliza páginas explícitas;
- cursor: solo cuando el endpoint documenta paginación por cursor.

Los valores se validan, se limitan y no pueden ser negativos. Los resultados tienen orden estable. No se mezclan `page`, `offset` y cursor en el mismo endpoint sin un contrato explícito.

### 9.8 Observabilidad HTTP

Los endpoints utilizan la correlación definida en la sección 8.4 y aplican el formato de respuesta de errores de `error_conventions.md`.

### 9.9 Nombres de los parámetros de una ruta

Decisión 2026-10-09. FastHTML resuelve cada parámetro de una ruta buscándolo, en este orden, en los parámetros de la ruta, las cookies, **las cabeceras HTTP** (con `_` convertido en `-`), la query y, por último, el cuerpo del formulario. Un campo de formulario que se llame como una cabecera toma el valor de la cabecera y no lo que escribió el usuario, sin ningún error: el campo `origin` guardó `http://0.0.0.0:8000` porque todo `POST` del navegador lleva la cabecera `Origin`.

- Un parámetro de ruta que venga del formulario o de la query no puede llamarse como una cabecera que envíe el navegador o HTMX: `origin`, `referer`, `host`, `cookie`, `accept`, `user_agent`, `content_type`, `content_length`, `connection`, `cache_control`, `priority`, `hx_request`, `hx_current_url`, `hx_target`, `hx_trigger`, `hx_trigger_name`, `hx_prompt`, `hx_boosted`, `x_csrf_token` y cualquier otra cabecera estándar.
- Tampoco puede llamarse como una cookie de la aplicación ni como un nombre especial de FastHTML (`request`, `session`, `htmx`, `data`, `body`, `app`, `state`, `auth`, `scope`).
- Si el concepto se llama así en el dominio, el campo lleva un prefijo (`source_origin` para `manual_intake.origin`) y la ruta lo traduce al nombre de dominio al construir la Request (§7.11).
- Las pruebas contra la aplicación envían las cabeceras de un navegador real (`Origin`, `Referer`, `HX-Current-URL`, `HX-Target`, `HX-Trigger`): sin ellas este fallo no aparece.

## 10. Tipos de datos, fechas y números

Esta sección define la representación técnica de fechas y números dentro del código. El significado de cada campo, su unidad canónica, precisión de negocio y reglas de redondeo pertenecen exclusivamente a `conventions/measurement_conventions.md`.

### 10.1 Mapa de tipos

La conversión entre PostgreSQL, Python y los contratos externos sigue este mapa:

| PostgreSQL | Python | JSON/HTML |
|---|---|---|
| `INTEGER`, `BIGINT` | `int` | número |
| `REAL`, `DOUBLE PRECISION` heredado | `float` | número aproximado |
| `NUMERIC` | `Decimal` | string decimal exacto |
| `BOOLEAN` | `bool` | booleano |
| `TIMESTAMP` UTC heredado | `datetime` mediante mapper | ISO 8601 en boundary |
| `TIMESTAMPTZ` | `datetime` aware | ISO 8601 en boundary |
| `NULL` | `None` | `null` cuando el contrato lo permita |

No se mezclan `float` y `Decimal` en una misma operación. Cuando una migración obligue a convertir un valor heredado `float` a `Decimal`, se utiliza una conversión controlada y documentada, no `Decimal(float_value)` directamente.

### 10.2 Autoridad de unidades y precisión

- `measurement_conventions.md` decide la unidad, precisión, escala, redondeo y significado de cada campo.
- Esta sección decide únicamente cómo se representa y se transporta ese valor técnicamente.
- Un cambio de unidad o precisión requiere seguir la migración documentada en `measurement_conventions.md` y en la sección 10.5.
- No cambiar el tipo de una columna solo para corregir una etiqueta visual.
- No añadir una conversión local en una ruta si ya existe un mapper o helper central.

### 10.3 Números y cálculos

- Los campos existentes `REAL` pueden seguir usando `float` durante la fase de recopilación y análisis exploratorio.
- Los campos nuevos que participen en dosis, snapshots clínicos o decisiones terapéuticas usan `NUMERIC` con escala explícita y `Decimal` en Python.
- Los cálculos clínicos no convierten `Decimal` a `float` para ahorrar trabajo.
- Los campos `REAL` que pasen a tener uso clínico se migran prioritariamente siguiendo la sección 10.5.
- `None` se conserva como ausencia de dato; no se convierte automáticamente a cero.
- Los cálculos usan la unidad canónica, nunca una unidad de presentación.
- El redondeo se realiza en el punto definido por `measurement_conventions.md`.
- Las comparaciones de `float` utilizan tolerancia explícita; no se usa igualdad directa.

### 10.4 Fechas y zonas horarias

Las fechas y horas se almacenan en UTC según `measurement_conventions.md`. La implementación se realiza en boundaries y helpers comunes:

- La entrada del usuario se interpreta en la zona horaria de la petición: la del navegador, o `Europe/Madrid` sin ella (`measurement_conventions.md` §9.1, decisión del 2026-11-17). Los helpers de `time_utils.py` (`local_now`, `to_local`, `local_naive_to_utc_aware`, `current_timezone`) ya la usan; ningún módulo escribe una zona fija.
- El dominio nuevo utiliza `datetime` aware en UTC.
- Las columnas heredadas `TIMESTAMP` sin zona reciben un UTC naive únicamente en el mapper de persistencia.
- La conversión aware UTC a naive UTC ocurre solo al escribir en una columna heredada sin zona.
- La conversión naive UTC a aware UTC ocurre solo al leer una columna heredada.
- La presentación convierte UTC a la zona local del usuario.
- No usar `datetime.utcnow()` ni `datetime.now()` sin zona en código nuevo.
- No depender de la zona horaria del sistema operativo o de la sesión PostgreSQL.
- Usar helpers centrales como `utc_now()`, `local_to_utc()` y `utc_to_local()`.

Los formatos JSON de fecha y hora utilizan ISO 8601 con offset explícito. Los timestamps UTC se serializan con `Z` o `+00:00`; no se envían fechas ambiguas sin zona.

### 10.5 Migraciones de tipos

Cambiar `REAL` a `NUMERIC`, o `TIMESTAMP` a `TIMESTAMPTZ`, es una migración de datos y no un cambio aislado de schema.

Antes de ejecutarla se debe:

1. Identificar columnas, tablas, queries, mappers y dataclasses afectadas.
2. Definir precisión, escala, zona y redondeo.
3. Detectar y limpiar valores inválidos.
4. Definir la expresión `USING` de conversión.
5. Convertir datos existentes sin perder `NULL`.
6. Actualizar constraints y defaults.
7. Actualizar Python, serialización y cálculos.
8. Revisar índices y funciones SQL.
9. Verificar muestras antes y después.

No se mezcla una migración de tipo con una corrección funcional salvo que la corrección dependa directamente de la precisión o de la zona horaria.

### 10.6 Serialización de `Decimal`

`Decimal` no se serializa automáticamente con `json.dumps()`. Para conservar la precisión exacta, los valores `Decimal` se serializan como strings decimales en JSON:

```json
{
  "basal_units": "8.50"
}
```

Reglas:

- El formato decimal debe ser estable y no usar notación científica salvo que el contrato lo defina.
- La escala visible debe seguir la precisión documentada del campo.
- El cliente no debe interpretar automáticamente un valor clínico string como `float` sin conocer el contrato.
- HTML puede formatear el valor para presentación, pero no modifica el valor de dominio.
- Un endpoint puede devolver un número JSON únicamente si el contrato declara que la precisión exacta no es relevante.
- No convertir globalmente todos los `Decimal` a `float` en un encoder genérico.
- Las respuestas y requests JSON deben probar valores normales, `NULL`, escalas y números grandes.

El mapper es responsable de convertir entre `Decimal` y el formato del transporte. Las rutas no deben implementar conversiones independientes.

## 11. Base de datos, soft-delete y auditoría

La base de datos es la última barrera de integridad del sistema. Las validaciones de Python mejoran los mensajes y la experiencia, pero no sustituyen constraints, índices, claves foráneas ni transacciones.

La semántica de unidades, precisión y valores pertenece a `measurement_conventions.md`. Los errores producidos por constraints siguen `error_conventions.md`. Las estrategias de concurrencia e idempotencia siguen la sección 6.

### 11.1 Definición de propiedad y ciclo de vida

Cada tabla debe documentar explícitamente:

- su propietario, si lo tiene;
- la columna física que identifica al propietario;
- si esa columna representa propietario actual, creador o actor;
- si es pública, privada o mixta;
- si es archivable, no archivable, histórica o dependiente;
- quién puede crear, leer, modificar, archivar, restaurar y borrar;
- qué ocurre cuando se elimina el usuario propietario.

`created_by` significa creador/actor y no se interpreta automáticamente como propietario actual. Solo puede utilizarse como filtro de ownership en una tabla cuando el contrato de esa tabla documente explícitamente que creador y propietario son la misma persona. Si se permiten transferencias o recursos compartidos, debe existir una columna de propietario separada.

Los nombres físicos heredados pueden variar entre tablas, pero la capa Python debe usar `user_id` según la sección 3.5 y los mappers deben declarar la correspondencia física.

### 11.2 Entidades archivables y no archivables

Cada entidad se clasifica antes de implementar sus operaciones:

- **Archivable**: conserva la fila y utiliza `deleted_at`.
- **Non-archivable**: permite borrado físico porque no necesita preservar el registro.
- **Historical**: conserva el registro y puede requerir auditoría o prohibir el borrado normal.
- **Dependent**: su ciclo de vida depende de un aggregate root.

La clasificación no se deduce del verbo de una función. Debe documentarse por tabla y reflejarse en CRUD, endpoints, FKs e índices.

Excepcionalmente, una tabla puede tener clasificación híbrida condicionada por una columna de estado, cuando esa columna distingue de forma inequívoca un valor sin vida propia (ej. un borrador) de un valor con valor histórico o clínico. Esto debe documentarse explícitamente por tabla, incluyendo qué valores de la columna caen en cada clasificación; no se asume implícitamente. Ejemplo: `intake_event.state = 'planned'` es no archivable, `state = 'consumed'` es archivable (`conventions/decisions.md`, 2026-09-08).

#### 11.2.1 Registro de clasificación por tabla

La clasificación de cada tabla se declara en este registro, que es el sitio único donde "debe documentarse por tabla" (2026-09-23). Al cerrar la auditoría de una tabla se añade o actualiza su fila. Una clasificación que no está decidida se escribe como **pendiente** con su referencia; no se deduce del código ni de la naturaleza de la tabla.

| Tabla | Clasificación | Borrado | Fuente |
|---|---|---|---|
| `users` | **Pendiente**: ciclo de vida sin definir (sin `deleted_at` y sin ninguna ruta que ponga `is_active = FALSE`). | Ninguno hoy. | `audit/AUDIT_PLAN.md` (documento local, fuera de git), "Deuda técnica ya conocida". |
| `auth_sessions` | **Dependent** de `users` (operativa, ni clínica ni histórica). | Físico: `ON DELETE CASCADE` desde `users` y purga a los 14 días. | `audit/audit_auth_sessions.md`; decisión 2026-09-02/03. |
| `auth_rate_limits` | **Pendiente**: no hay clasificación documentada. | Físico en la práctica (contador operativo). | Sin auditoría propia; extraída de `auth/service.py`. |
| `catalog` | **Archivable**, irreversible (sin `restore_`). Contrato completo en §11.2.2. | Solo `deleted_at`; nunca físico (otras personas tienen porciones, recetas y favoritos que apuntan al alimento). | `audit/audits/audit_catalog.md`, hallazgos 5 y 6; decisiones 2026-09-23 y 2026-09-24. |
| `food_brands` | **Pendiente**: por naturaleza no archivable (catálogo auxiliar), pero `is_active` actúa como soft-delete de facto y no encaja en §11.2/§11.3. | Sin función de borrado. | `audit/audit_food_brands.md`; `audit/deuda_pendiente.md`, H4 y H11. |
| `insulin_injections` | **Historical**. Pendiente decidir si es archivable (`deleted_at`) o no archivable con borrado físico documentado. | Físico (statu quo), con la fila anterior guardada en `insulin_injection_history` (§11.10). | `audit/audit_insulin_injections.md`; `audit/deuda_pendiente.md`, "Clasificación archivable / no archivable". |
| `intake_event` | **Híbrida por `state`**: `planned` no archivable, `consumed` archivable. | Físico en `planned`; `deleted_at` en `consumed`. | Decisión 2026-09-08. |
| `manual_intake` | **Archivable**, irreversible (sin `restore_`), con el mismo contrato que `catalog`. Contrato completo en §11.2.3. | Solo `deleted_at`; nunca físico (porciones de eventos consumidos y, si se publica, favoritos y recetas de otros usuarios apuntan al plato). | `audit/audits/audit_manual_intake.md`, hallazgos 5 y 14; decisiones 2026-10-09. |
| `recipe` | **Non-archivable**, con borrado físico solo por su propietario. Contrato completo en §11.2.4. | Físico: lo consumido no referencia la receta. Se revisa en la fase 2. | Decisión del usuario (2026-11-05), `audit/audits/audit_recipe.md`. |
| `user_favorites` | **Dependent** de su usuario y de su alimento, plato o receta. Una fila también concede visibilidad sobre lo retenido. Contrato completo en §11.2.5. | Físico: al quitar el favorito, y `CASCADE` desde `users`, `catalog`, `manual_intake` y `recipe`. Sin auditoría de cambios. | Decisión del usuario (2026-11-06), `audit/audits/audit_user_favorites.md`. |
| `recipe_plate` | **Dependent** de `recipe`. | `CASCADE` desde `recipe`; borrar una tanda con ingredientes está bloqueado. | `measurement_conventions.md` §4.7. |
| `off_product` | **Datos de referencia**, sin propietario: los ven todos los usuarios y la app no los escribe (`init_db` le retira esos permisos). | Físico: cada carga reemplaza la tabla entera, en una transacción (`scripts/off/load_off.sh`). | `measurement_conventions.md` §12.2. |
| `ciqual_food` | **Datos de referencia**, igual que `off_product`. | Físico: cada carga reemplaza la tabla (`scripts/ciqual/load_ciqual.sh`). | `measurement_conventions.md` §12.3. |
| `portion_detail` | **Dependent** de su destino (`intake_event`, `recipe` o `fridge`); hereda su propietario y su ciclo de vida. | `CASCADE` desde el destino. El borrado físico es apropiado en recetas y en eventos `planned`; en un evento `consumed` es histórico clínico y hoy lo impide la ruta, no la query (limitación declarada). | `audit/audit_portion_detail.md`; `measurement_conventions.md` §6.9.3; `audit/deuda_pendiente.md`, `portion_detail` H27. |
| `fridge` | **Híbrida por uso**: un tupper del que nunca se ha sacado nada es no archivable; uno con alguna porción consumida que lo referencia es histórico. Contrato completo en §11.2.6. | Físico si nada lo referencia; si no, `closed_at`. `CASCADE` desde `users`. | Decisión del usuario (2026-11-07), `audit/audits/audit_fridge.md`. |
| `fridge_move` | **Dependent** de `fridge`: historial de cambios de sitio, de solo inserción (el rol de ejecución no puede modificar ni borrar filas). | `CASCADE` desde `fridge`. | Decisión del usuario (2026-11-07), `audit/audits/audit_fridge.md`. |
| `insulin_brand` | **Híbrida por uso**: una marca sin bolis es no archivable; una con algún boli es archivable (`deleted_at`), sin `restore_`. Contrato completo en §11.2.7. | Físico si ningún boli la usa; si no, `deleted_at`. `CASCADE` desde `users`. | Decisión del usuario (2026-11-08). |
| `insulin_pen` | **Híbrida por uso**, como `fridge`: un boli sin inyecciones es no archivable; uno con alguna es histórico y se cierra (`closed_at`). Contrato completo en §11.2.7. | Físico si ninguna inyección lo referencia; si no, `closed_at`. `CASCADE` desde `users`. | Decisión del usuario (2026-11-08). |
| `tags` | **Mixta**: las de sistema (`SystemTag`, sin propietario) son de todos y fijas; las personales son de un usuario. Non-archivable. Contrato completo en §11.2.8. | Físico, solo las personales y solo su propietario; sus enlaces se van con ellas (`CASCADE`). `CASCADE` desde `users`. | Decisión del usuario (2026-11-08), `audit/audits/audit_tags.md`. |
| `linked_tags` | **Dependent** de su usuario, su etiqueta y su alimento, plato o receta. Privada. Contrato completo en §11.2.8. | Físico: al quitar la etiqueta, y `CASCADE` desde `users`, `tags`, `catalog`, `manual_intake` y `recipe`. | Decisión del usuario (2026-11-08), `audit/audits/audit_tags.md`. |
| `assistant_conversation` | **Histórica** y privada: una conversación del asistente con un usuario, ligada a una comida. Non-archivable; se puede ocultar de la lista de chats (`hidden_at`, 2026-11-22). Contrato completo en §11.2.9. | Solo `CASCADE` desde `users`; ninguna ruta la borra. Si se borra su comida, `intake_event_id` pasa a `NULL` y la conversación se conserva. | Decisión del usuario (2026-11-12), §8.12. |
| `assistant_message` | **Dependent** de `assistant_conversation`: sus mensajes, de solo inserción (el rol de ejecución no puede modificar ni borrar filas). Contrato completo en §11.2.9. | `CASCADE` desde su conversación. | Decisión del usuario (2026-11-12), §8.12. |
| `assistant_photo` | **Dependent** de `assistant_message`: las fotos de un mensaje del usuario, de solo inserción. Privada. Contrato completo en §11.2.10. | `CASCADE` desde su mensaje. | Decisión del usuario (2026-11-18), §8.12. |
| `assistant_turn` | **Operativa** y privada: un mensaje al asistente respondido en segundo plano, con su estado, para que la página lo consulte. Contrato completo en §11.2.11. | `CASCADE` desde `users` y desde su conversación; `SET NULL` desde su comida. Ninguna ruta la borra. | Decisión del usuario (2026-11-21), §8.12. |
| `shortcut_token` | **Operativa** y privada: los tokens de los atajos del iPhone de un usuario. Contrato completo en §11.2.13. | Revocar pone `revoked_at`; la fila se queda para ver su último uso. `CASCADE` desde `users`. | Decisión del usuario (2026-11-29), §5.2.1. |
| `undo_action` | **Operativa** y privada: lo necesario para deshacer el último cambio de un usuario. Contrato completo en §11.2.14. | Físico: al deshacer, al guardar otra (solo hay una por usuario) y las de más de 24 h; `CASCADE` desde `users`. | Decisión del usuario (2026-11-30), `frontend_conventions.md` §9.17. |
| `menu_item` | **Non-archivable** y privada: los platos de las cartas de restaurante que DiaBot leyó para un usuario. Contrato completo en §11.2.12. | Físico, solo su propietario (un plato o un sitio entero), y `CASCADE` desde `users`. | Decisión del usuario (2026-11-22), §8.12. |
| `sensor_brand` | **Híbrida por uso**, como `insulin_brand`: una marca sin cambios de sensor es no archivable; una con alguno es archivable (`deleted_at`), sin `restore_`. Contrato completo en §11.2.16. | Físico si ningún cambio de sensor la usa; si no, `deleted_at`. `CASCADE` desde `users`. | Decisión del usuario (2026-12-03). |
| `study_period`, `context_event`, `daily_log`, `body_weight`, `medication_intake`, `sensor_change`, `glucometer_reading`, `study_note` | **Non-archivable** y privadas: los registros del estudio de un usuario. Contrato completo en §11.2.15. | Físico, solo su propietario, y `CASCADE` desde `users`. | Decisión del usuario (2026-12-02), `study_conventions.md` §6.3. |
| `cgm_reading` | **Historical** y privada: las lecturas del sensor importadas de LibreView, datos originales. Non-archivable. Contrato completo en §11.2.17. | Solo `CASCADE` desde `users`; ninguna ruta la borra. | Decisión del usuario (2026-12-09), `measurement_conventions.md` §14.3. |
| `pen_record` | **Historical** y privada: cada fila del boli del CSV, tal cual. Non-archivable. Contrato completo en §11.2.17. | Solo `CASCADE` desde `users`; ninguna ruta la borra. | Decisión del usuario (2026-12-09), `study_conventions.md` §4.2. |
| `health_import` | **Historical** y privada: cada importación de los datos del reloj. Non-archivable. Contrato completo en §11.2.18. | Solo `CASCADE` desde `users`; ninguna ruta la borra. | Decisión del usuario (2026-12-10), `measurement_conventions.md` §14.5. |
| `timezone_change` | **Derivada** y privada, salvo la hora que corrige el usuario. Contrato completo en §11.2.18. | Físico: se rehace en cada importación del reloj; `CASCADE` desde `users`. | Decisión del usuario (2026-12-10), `measurement_conventions.md` §14.6. |
| `workout` | **Historical** y privada: los entrenos del reloj y los que apunta el usuario. Contrato completo en §11.2.18. | Los importados se ocultan (`is_hidden`); los del usuario se borran del todo. `CASCADE` desde `users`. | Decisión del usuario (2026-12-10). |
| `imported_weight` | **Derivada** y privada: los pesos de Apple Salud ya leídos, para que cada uno entre una sola vez. Contrato completo en §11.2.18. | Solo `CASCADE` desde `users`; borrar el peso deja la fila con `weight_id` vacío. | Decisión del usuario (2026-12-10), `measurement_conventions.md` §14.5. |
| `workout_stop` | **Derivada** y privada, salvo la respuesta del usuario: los tramos en los que un entreno quizá no seguía. Contrato completo en §11.2.18. | Las filas sin responder se rehacen en cada importación; `CASCADE` desde su entreno. | Decisión del usuario (2026-12-10), `measurement_conventions.md` §14.5. |
| `workout_minute`, `sleep_session`, `body_interval`, `body_day` | **Derivadas** y privadas: salen de la exportación de Apple Salud. Contrato completo en §11.2.18. | Físico: se rehacen enteras para el periodo que cubre cada importación; `CASCADE` desde `users` (y `workout_minute`, desde su entreno). | Decisión del usuario (2026-12-10), `measurement_conventions.md` §14.5. |
| `pen_injection` | **Derivada** y privada: los pinchazos que salen de `pen_record`. Contrato completo en §11.2.17. | Físico: se rehace entera en cada importación; `CASCADE` desde `users`. | Decisión del usuario (2026-12-09), `study_conventions.md` §4.2. |
| `meal_guess_answer` | **Historical** y privada: lo que contesta el usuario a cada comida probable. Contrato completo en §11.2.19. | Físico, al deshacer la respuesta; `CASCADE` desde `users`. Si se borra su comida, la respuesta deja de contar. |
| `meal_guess_day` | **Estado** y privada: día raro o saltado. Contrato completo en §11.2.19. | Solo `CASCADE` desde `users`. |
| `meal_rule_version` | **Historical** y privada: cada ajuste de la regla de comidas probables. Contrato completo en §11.2.19. | Solo `CASCADE` desde `users`; deshacer uno escribe `reverted_at`. |
| `splash_button` | **Non-archivable** y privada: preferencia de un usuario, los aceites y aliños que el carrito añade a una tanda con un toque. Contrato completo en §11.2.24. | Físico, solo su propietario, y `CASCADE` desde `users`, `catalog` y `manual_intake`. Sin auditoría de cambios. | Decisión del usuario del 2026-12-12, `frontend_conventions.md` §9.5 y §9.21. |

#### 11.2.2 Contrato de ciclo de vida de `catalog`

Decisión 2026-09-24 (`conventions/decisions.md`). Cuando un contrato no cabe en una fila del registro de §11.2.1, se desarrolla en una subsección propia como esta.

- **Propietario**: `created_by`. En `catalog`, creador y propietario son la misma persona y no hay transferencias (§11.1).
- **Biblioteca general**: las filas con `created_by IS NULL` son la biblioteca general de la web (alimentos cargados por scraping y, en el futuro, los de usuarios eliminados). Nadie las edita, archiva ni versiona. Para cambiarlas, se copian.
- **Visibilidad**: personal o publicado, con la regla común de §11.4.1. Todo nace personal y publicar es explícito. Despublicar tiene para los demás la misma semántica que archivar. La regla se aplica en SQL (§11.4).
- **Archivar**:
  - Solo lo hace el propietario. Es **irreversible** (§11.3, excepción 2026-09-23), salvo el undo de 15 s.
  - Un alimento archivado **sale de las búsquedas y listados para todos**, incluido su propietario.
  - **Sigue visible** para quien lo tenga en favoritos o en una receta propia, con la etiqueta "Archivado". **Se puede seguir usando tal cual** por todos los caminos que crean porciones (registrar, ingrediente de receta, añadir comida, importar receta a un evento, rescate). No hay que copiarlo antes.
  - Nadie lo edita ni lo versiona. Se puede copiar.
  - Se puede quitar de favoritos, pero no añadirlo.
  - El histórico de comidas no se toca.
  - La lectura que incluye archivados visibles lo declara con un parámetro explícito (§11.3).
  - El texto del modal describe lo que ocurre de verdad: se retira del catálogo, y quien ya lo usa puede seguir usándolo. No se llama "borrar".
  - Al archivarlo, se quita de los favoritos de su propietario en la misma transacción (decisión 2026-09-24).
- **Origen de los macros, método de la cantidad y confianza declarados** (decisión 2026-10-09, extensión a `catalog`; listas cerradas U1/U2 desde el 2026-11-12, `study_conventions.md` §6.3): `macros_source` (dato del alimento, leído en vivo por la porción), `default_amount_method` (se copia a la porción al crearla) y `macros_confidence` (escala `0–2`), los tres opcionales (`NULL` = sin dato), con el mismo significado que en `manual_intake` (`measurement_conventions.md` §6.10 y §6.11). Los alimentos existentes el 2026-10-09 empiezan en `NULL`. `glycemic_index` e `ig_confidence` no existen en `catalog` (sin decidir).
- **Provisional (`needs_review`)** (decisión del usuario del 2026-11-21, `BOOLEAN NOT NULL DEFAULT FALSE`). Un alimento creado por el asistente con datos aproximados (§8.12, **Alimentos provisionales**). Es personal, aparece en búsquedas y se usa como cualquier otro, pero **no se puede publicar** mientras lo esté (`CHECK (NOT (needs_review AND is_published))`). Solo el asistente lo pone a `TRUE`; guardar el formulario de edición del propietario lo pone a `FALSE`, y no vuelve atrás. Copiarlo da una copia sin la marca, porque la copia se abre ya en edición. Lo mismo vale para `manual_intake` (§11.2.3).
- **Corregir no es archivar**: si los valores de un alimento son incorrectos, se corrigen editándolos (con el versionado, creando una versión nueva). Archivar queda para "ya no lo mantengo" o "está duplicado".
- **Copiar**:
  - Crea una **fila nueva** con su propio `id`, `created_by` = quien copia y `origin_root_id` = el alimento raíz de la familia. Una copia de una copia también apunta a la raíz.
  - Duplica los datos y es independiente del original: archivar o cambiar uno no afecta al otro.
  - Lo puede copiar cualquiera que vea el alimento, **también su propietario**, por ejemplo para partir de él y crear una variante (decisión 2026-10-27). Hasta entonces, copiar un alimento propio y activo abría su edición en vez de copiarlo. La copia se llama `<nombre> (copy)`, queda en favoritos de quien copia y se abre en edición. Lo mismo vale para `manual_intake` (§11.2.3) y `recipe`.
  - Con el versionado, además guarda `origin_version_id` y crea su propia v1. **Copiar solo hace falta para tener valores distintos**: las fechas de vigencia son de cada usuario y se gestionan sobre cualquier alimento visible, sin copiarlo (decisión 2026-09-24, versionado).
  - Los alimentos con el mismo `COALESCE(origin_root_id, id)` forman una **familia**.
- **Versionado**: los valores son del dueño del alimento y la línea de tiempo de vigencias es de cada usuario (decisión 2026-09-24). El diseño está pendiente de implementar y se detalla en `audit/deuda_pendiente.md`, `portion_detail` H1. Mientras no exista, el alimento se comporta como si tuviera una única versión.
- **Multiusuario** (diseñado, no se construye todavía): se aplican las reglas de congelación de versiones y de aviso de H1. Que las copias nazcan personales ya no es algo solo de multiusuario: lo cubre la regla general de §11.4.1.

#### 11.2.3 Contrato de `manual_intake`

Decisiones 2026-10-09 (`conventions/decisions.md`). Las unidades, la entrada de nutrientes, el índice glucémico y las confianzas están en `measurement_conventions.md` §5.4, §5.5, §6.10 y §6.11.

- **Qué va a cada tabla**:
  - `catalog`: productos industriales (envasados, de supermercado, con etiqueta o código de barras) e ingredientes genéricos (plátano, tomate, arroz).
  - `manual_intake`: lo que ha preparado alguien, sea un local (restaurante, bar, puesto, cadena) o una persona (la abuela, un amigo), **aunque sus macros se conozcan** por la carta o por internet. El criterio es quién lo ha preparado, no si se conocen los macros: un Whopper es un plato manual con origen "Burger King" y `macros_source = official`.
  - Si se conocen los ingredientes y sus cantidades, se registra como receta con ingredientes de `catalog`, no como plato manual.
- **Dos tipos de fila**, distinguidos por `is_quick_add BOOLEAN NOT NULL DEFAULT FALSE`:
  - **Plato reutilizable** (`is_quick_add = FALSE`): se guarda para volver a usarlo y se puede publicar para que otros lo reutilicen.
  - **Añadido rápido** (`is_quick_add = TRUE`, "Quick add" en la interfaz): una comida puntual (un plato, una comida entera o varios platos) que se registra en un evento y no se quiere recordar. Se guarda en la base, pero no se ofrece para reutilizarla.
- **Propietario**: `created_by`, `NOT NULL`. Creador y propietario son la misma persona y no hay transferencias (§11.1). No hay biblioteca general de platos: toda fila tiene creador. La FK a `users` conserva `ON DELETE CASCADE`; borrar un usuario sigue bloqueado por el `RESTRICT` de `portion_detail` (decisión 2026-09-22).
- **Campos del plato reutilizable**:
  - Obligatorios: `name` y `carbs_100g` (`NOT NULL` también en la base). Un `0` de hidratos es un valor válido; lo que no se admite es "no lo sé".
  - Opcionales (`NULL` = sin dato, nunca `0`): `description` (500 caracteres, constante `MANUAL_INTAKE_DESCRIPTION_MAX_LENGTH`, §7.3), `subtype`, `origin`, el resto de nutrientes, `caffeine`, `alcohol`, `default_portion`, `glycemic_index`, `ig_confidence`, `macros_confidence`, `macros_source` y `default_amount_method`.
  - Los macros se introducen por 100 g o como total de una porción (`measurement_conventions.md` §5.4).
- **Añadido rápido**:
  - Se abre desde el botón "Quick add" de la página principal y desde la opción equivalente del `+` de la página de Food.
  - El formulario lleva arriba el selector de comida y tanda (el mismo que hay bajo el buscador de Food y en la ficha de un alimento). Debajo: nombre, peso estimado, macros del total (smart macros), de dónde salen los macros (`Macros from`, U1) y cómo se obtuvo el peso (`Weight from`, U2), los dos opcionales y vacíos al abrir (decisión 2026-11-12, `study_conventions.md` §6.3), y notas, que se guardan en `description`. Son obligatorios el nombre, el peso y los hidratos.
  - **Cafeína y alcohol** (decisión del usuario del 2026-11-28): `Caffeine (mg in total)` y `Alcohol (g in total)`, opcionales y vacíos al abrir, en la sección plegada `More details` (frontend §9.1), con dos subgrupos: `Other nutrients` (los dos campos) y `Notes`. Son el total de lo comido, como las smart macros: el servidor los convierte a mg/100 g y g/100 g con el peso (`measurement_conventions.md` §5.4). Vacío es `NULL` (sin dato), nunca `0`. El alcohol se escribe en gramos de etanol, no en ml con `% vol` ni en unidades de bebida estándar. No se muestran en ninguna vista: se guardan para el estudio (`study_conventions.md` §H y §I) y DiaBot los ve en `show_meal` (§8.12).
  - Pide `origin` (dónde o quién lo preparó), opcional y con el mismo autocompletado que el del plato (decisión del usuario del 2026-11-21): con él se reconocen las **Repeticiones** (§8.12). No pide `subtype`, índice glucémico ni confianzas, que se quedan en `NULL`.
  - No puede ser provisional: `CHECK (NOT (is_quick_add AND needs_review))`.
  - Al guardar, en una sola transacción, se crea la fila (`default_portion` = peso, nutrientes convertidos a 100 g según §5.4, `macros_source` y `default_amount_method` los elegidos, o `NULL`) y su porción en la tanda elegida, con `amount` = peso.
  - Solo existe a través de su porción. No aparece en búsquedas, listados, favoritos, etiquetas, sugerencias de origen ni en el selector de ingredientes de receta.
  - No se puede publicar: `CHECK (NOT (is_quick_add AND is_published))`.
  - No entra en los índices únicos: puede haber varios "Menú del día".
  - No se puede editar desde la interfaz. Solo se puede cambiar la cantidad de su porción en el carrito, que escala los macros como en cualquier porción. La única corrección de sus valores es la de DiaBot en una estimación suya (**Referencias de estimación**, §8.12). Corregirlos a mano queda para el futuro historial de comidas en estadísticas (`audit/deuda_pendiente.md`, sección `manual_intake`).
  - **Referencias de estimación** (decisión del usuario del 2026-11-30, §8.12): `estimate_basis VARCHAR(50)`, lista cerrada `EstimateBasis` (`whole_dish`, `ingredients`, `user_corrected`) con `ck_manual_intake_estimate_basis`, y `estimate_reference_id INTEGER`, FK `fk_manual_intake_estimate_reference_id_manual_intake` a la propia tabla con `ON DELETE SET NULL`. Los dos solo en añadidos rápidos con `ai_estimate`: `ck_manual_intake_estimate_basis_quick_add` (`estimate_basis` exige `is_quick_add` y `macros_source = 'ai_estimate'`) y `ck_manual_intake_estimate_reference_needs_basis` (el enlace exige escalón). Las filas anteriores quedan vacías ("no registrado"): no se infiere nada y no forman parte de ningún grupo.
  - Si se borra su porción, la fila se queda en la base, invisible. Es un comportamiento interino: qué conviene hacer con ella está pendiente en la deuda.
  - Pendiente (`audit/deuda_pendiente.md`, sección `manual_intake`): convertirlo después en plato reutilizable. La sugerencia de **Repeticiones** (§8.12) cubre el caso del asistente creando un plato nuevo; el añadido rápido original se queda como está.
- **Visibilidad y publicación**: regla común de §11.4.1, en SQL. Solo se publican platos reutilizables.
  - Se publica y despublica con la acción Publish/Unpublish de la ficha, como en `catalog`. Sustituye a la casilla "Published" de la edición, que la decisión 2026-09-25 solo admitía de forma provisional.
  - Concepto de duplicado: nombre normalizado + origen normalizado, con un origen `NULL` equivalente a la cadena vacía. Es la "marca" de §11.4.1 para esta tabla. El `409` de publicar dice que ya existe un plato publicado con ese nombre y ese origen.
- **`origin`**: de dónde viene el plato, sea una persona ("abuela Geno") o un lugar ("Saona", "Burger King").
  - Texto libre de 255 caracteres como máximo (constante de dominio, §7.3).
  - Se normaliza con la misma función que el nombre, compartida por Python y por los índices SQL (§7.3, §11.5).
  - Autocompletado con los orígenes de los platos activos propios y de los publicados; nunca con los de platos personales ajenos ni con los de añadidos rápidos.
  - Sirve para buscar (el buscador encuentra por nombre o por origen) y para el análisis por origen.
  - No es una enumeración abierta de §4.5.
- **Archivar, corregir, copiar y versionar**: el mismo contrato que `catalog` (§11.2.2), salvo lo que allí depende de la biblioteca general, que aquí no existe. Archivar es irreversible, solo lo hace el propietario, saca el plato de búsquedas y listados para todos, lo mantiene visible y utilizable para quien lo tenga en favoritos o en una receta propia, y en la misma transacción lo quita de los favoritos del propietario. Corregir no es archivar. La tabla de versiones (`portion_detail` H1) cubre también `manual_intake`.
- **Concurrencia**: en la edición gana la última escritura (§6.7, §6.10), como en `catalog`. No hay columna `version` y se documenta en el docstring de la función de edición. Alta, copia, archivar, publicar y despublicar se comportan al repetirse como en `catalog`.
- **Porciones de un plato manual**:
  - Se muestran cocción, conservación y estado final.
  - Nunca se muestra `Cooked weight`, porque un plato manual no tiene `cooking_factor` (`measurement_conventions.md` §5.2). Esto vale para el carrito y para la ficha.
  - Cambiar la cantidad de la porción escala los macros (§5.2), como en `catalog`.
  - `amount_method` nace con el `default_amount_method` del plato; `macros_source` no se guarda en la porción, se lee en vivo del plato (`measurement_conventions.md` §6.11).

#### 11.2.4 Contrato de `recipe`

Decisión del usuario del 2026-11-05. Una receta es una comida o un plato recurrente que se reutiliza para añadirlo rápido al carrito. Solo hay un tipo de receta, con una o más tandas (`measurement_conventions.md` §4.7). Una comida de base fija que varía cada día es una receta con la base, y lo del día se añade en el carrito.

- **No es histórico.** Lo confirmado referencia a los alimentos, nunca a la receta: cambiarla o borrarla no toca ninguna comida. Una receta base deja en sus ingredientes una copia de su nombre (`portion_detail.recipe_group`) y de los gramos de una ración (`recipe_group_serving_g`, `measurement_conventions.md` §4.7), no una referencia. Tampoco guarda datos del estudio.
- **Propietario y visibilidad.** `users_id` es el propietario y es `NOT NULL`; en Python se expone como `user_id` (§3.5). La lee quien la posee o quien la ve publicada. Solo el propietario la edita o la borra. Todo va en SQL: `get_recipe` y `list_recipes` llevan la visibilidad en el `WHERE`, y `update_recipe` y `delete_recipe` al propietario.
- **Quien no es propietario** la usa, la marca como favorita, la copia y la añade a su carrito. No ve controles de edición (§9.4 de `frontend_conventions.md`).
- **Campos.** `name` normalizado (`normalize_food_text`, `ck_recipe_name_normalized`); `notes`, texto libre del usuario de hasta `RECIPE_NOTES_MAX_LENGTH` que puede contener toda la preparación; `meal_type` opcional, sin `rescue`, que tiene su propio flujo (`exercise` sí, 2026-11-08), y es el tipo principal: el que toma una comida creada desde la receta; `extra_meal_types`, otros tipos con los que también se come, que solo sirven para encontrarla (decisión 2026-11-06). Necesitan un principal y no lo repiten (`ck_recipe_extra_meal_types_need_main`); `servings` opcional, entero de 1 a 100; `is_base` (`BOOLEAN NOT NULL DEFAULT FALSE`, decisión del usuario del 2026-11-29): una salsa, masa o rebozado que el carrito muestra como una sola fila (`measurement_conventions.md` §4.7, **Receta base**), y que se copia con la receta; `created_at` y `updated_at`. La preparación de cada ingrediente son campos de su porción, no notas.
- **Editar** es una sustitución completa: un opcional vacío se guarda como `NULL` (§3.4). Gana la última escritura (§6.7, §6.10).
- **Unicidad.** `uq_recipe_personal_name` por propietario y `uq_recipe_published_name` entre publicadas, sobre `lower(name)`. Una receta no tiene marca, así que el duplicado es solo el nombre. Se puede llamar igual que la receta publicada de otra persona.
- **Copiar** (§11.2.2) crea una receta personal y editable, en favoritos, con sus tipos de comida, notas, raciones, tandas con ingredientes e ingredientes. No copia etiquetas. La original no se toca.
- **Borrar** es físico y lo hace solo el propietario: `CASCADE` a tandas, porciones y favoritos, y `SET NULL` en las copias. Quien la tuviera en favoritos la pierde.
- **Auditoría de cambios** (§11.10): no se requiere, porque no es dato clínico.

#### 11.2.5 Contrato de `user_favorites`

Decisión del usuario del 2026-11-06. Es la tabla puente entre un usuario y sus favoritos: exactamente un alimento (`catalog`), un plato (`manual_intake`) o una receta (`recipe`) por fila. Es una preferencia, no un dato clínico: las comidas confirmadas no la leen.

- **Propietario.** `user_id`, `NOT NULL`, que es propietario y actor a la vez; no hay transferencias. Es privada: cada usuario solo lee y escribe sus filas. El propietario del alimento no interviene, salvo al archivar (§11.2.2).
- **Una fila también concede visibilidad.** Quien tiene en favoritos un alimento o plato despublicado o archivado lo sigue viendo y usando (§11.2.2, §11.4.1). Por eso añadir una fila es una decisión de autorización, y su condición va en el SQL (§5.3).
- **Escritura.** `set_user_favorite(value)`, nunca un toggle (§6.3). Cada petición dice el estado que quiere, y repetirla es un no-op.
- **Añadir.** Solo lo que el usuario puede listar. Si no lo ve, `NotFoundError`; si lo ve porque está retenido, `ConflictError`; si ya es favorito, no-op (`CreationResult.ALREADY_EXISTED`). Quien crea o copia un alimento lo añade en la misma transacción, y al archivar el propietario pierde su propio favorito; los demás lo conservan.
- **Quitar.** Se puede siempre, sin pedir visibilidad, y es un `DELETE`: volver a marcarlo crea otra fila igual, así que un `deleted_at` no aportaría nada. Si el favorito era lo único que daba acceso, un despublicado solo se recupera si el propietario vuelve a publicarlo, y un archivado no se recupera nunca. Por eso la interfaz lo confirma antes (§9.3.2 de `frontend_conventions.md`); si el alimento también está en una receta propia, sigue visible y no se pregunta.
- **Borrado.** Las cuatro FK son `CASCADE`, porque un favorito no significa nada sin sus dos extremos y no destruye ningún histórico. Hoy solo se dispara desde `recipe`: nadie borra usuarios, y alimentos y platos se archivan.
- **Recetas.** Borrar o despublicar una receta no tiene retención: quien la tiene en favoritos la pierde, aunque la fila de una receta despublicada se puede quitar. Se revisa en la fase 2, con la propuesta anotada en `audit/deuda_pendiente.md`: conservarla como los alimentos archivados, porque un aviso tras un borrado físico llega tarde.
- **Timestamps.** Solo `created_at`: las filas nunca se actualizan, así que un `updated_at` no cambiaría nunca. En las filas anteriores a esta decisión es la fecha de la migración (§12.7).
- **Auditoría de cambios** (§11.10): no se requiere, porque no es dato clínico ni alimenta modelos.

#### 11.2.6 Contrato de `fridge`

Decisión del usuario del 2026-11-07. Cada fila es **un tupper** guardado en la nevera o en el congelador: sobras de una comida, una tanda cocinada para varios días o algo que llega hecho (un tupper que te dan). No hay despensa a temperatura ambiente. El modelo y las cantidades están en `measurement_conventions.md` §4.8.

- **Propietario.** `users_id`, `NOT NULL`, propietario y actor a la vez; en Python, `user_id` (§3.5). Es privada: solo su propietario la lee y la escribe, con la condición en el SQL.
- **Contenido.** Sus ingredientes son porciones de `portion_detail` con destino `fridge_id`, escaladas como las de una receta. Un tupper de un solo alimento tiene una sola porción.
- **Abierto y cerrado.** Un tupper con `closed_at` nulo está en la nevera o en el congelador. Se cierra con un motivo, `closed_reason`: `emptied` al sacar lo último que queda y `discarded` al tirarlo si ya se había sacado algo. Un tupper cerrado no se lista. Solo uno vaciado se reabre, cuando vuelve lo sacado de él porque se borra la comida o el ingrediente antes de confirmar (`measurement_conventions.md` §4.8.6).
- **Tirar.** Si ninguna porción de una comida lo referencia (`portion_detail.source_fridge_id`), se borra físicamente con su contenido y su historial: lo que se tira no se guarda. Si alguna lo referencia, se cierra como tirado, porque esas porciones son histórico clínico. La base lo impide con una FK `NO ACTION DEFERRABLE INITIALLY DEFERRED` (§11.8): con `RESTRICT` la comprobación se hace dentro de cada cascada y borrar un usuario fallaba si la cascada llegaba al tupper antes que a la porción que lo referencia. Como el error saldría en el commit, tirar bloquea primero el tupper, en una sentencia aparte (§6.8), y solo después comprueba si hay porciones que lo referencian: así ve la porción de una toma que termina mientras espera y cierra el tupper en vez de intentar borrarlo.
- **Caducar no borra.** Un tupper caducado sigue abierto y se marca en la interfaz hasta que el usuario lo tira o se lo come (`frontend_conventions.md` §9.8).
- **Cambiar de sitio.** Actualiza `location`, recalcula `expires_at` (`measurement_conventions.md` §4.8) y añade una fila a `fridge_move` en la misma transacción.
- **Borrado del usuario.** `CASCADE` desde `users`, como el resto de sus datos.
- **Auditoría de cambios** (§11.10): no se requiere. El dato del estudio son las porciones consumidas y `fridge_move`, que es en sí el historial.
- **`fridge_move` es de solo inserción.** La aplicación añade movimientos y los lee, pero nunca cambia ni borra uno: `init_db` retira al rol de ejecución `UPDATE`, `DELETE` y `TRUNCATE` sobre la tabla (decisión 2026-11-07). La cascada desde `fridge` sigue borrándolos, porque las acciones referenciales se ejecutan con los permisos del propietario de la tabla.
- **Timestamps de `fridge_move`.** Solo `moved_at`, que se fija al insertar la fila y nunca cambia, así que hace de `created_at`; no lleva `updated_at` (decisión 2026-11-07, que cierra para esta tabla lo que la del 2026-11-06 dejó pendiente). `fridge` lleva `created_at` y `updated_at`, porque su nombre, su caducidad, su peso, su sitio y su cierre cambian.

#### 11.2.7 Contrato de `insulin_brand` e `insulin_pen`

Decisión del usuario del 2026-11-08. Modelo y cálculo de lo que queda en `measurement_conventions.md` §8.4.

- **Propietario.** `users_id`, `NOT NULL`, propietario y actor a la vez; en Python, `user_id` (§3.5). Las dos son privadas: solo su propietario las lee y las escribe, con la condición en el SQL. Un boli solo puede ser de una marca del mismo usuario, y una inyección o una comida solo pueden apuntar a un boli del mismo usuario: lo comprueba la query que escribe, en el mismo `UPDATE`/`INSERT`.
- **Nombre de la marca.** Obligatorio, normalizado (espacios de los extremos fuera e internos colapsados) y de hasta `INSULIN_BRAND_NAME_MAX_LENGTH` caracteres. Único por usuario entre las marcas activas, sin distinguir mayúsculas: índice único parcial `uq_insulin_brand_users_id_name` sobre `(users_id, lower(name)) WHERE deleted_at IS NULL` (§11.5). Un choque es `409`.
- **Borrar una marca.** Si ningún boli la usa, se borra físicamente; si alguno la usa, se archiva (`deleted_at`) y deja de ofrecerse al abrir un boli, pero sus bolis siguen abiertos y se siguen viendo. No hay `restore_` (decisión 2026-09-23). FK `insulin_pen.insulin_brand_id` `NO ACTION DEFERRABLE INITIALLY DEFERRED`, por el mismo motivo que la de `fridge` (§11.2.6): con `RESTRICT`, borrar un usuario fallaría si la cascada llegara antes a la marca que al boli.
- **Abierto y cerrado.** Un boli con `closed_at` nulo está en uso. Se cierra con un motivo, `closed_reason` (`PenCloseReason`: `empty`, `expired`, `discarded`), deducido al cerrarlo (`measurement_conventions.md` §8.4). Un boli cerrado no se lista en los selectores ni se puede elegir para una inyección nueva; sí se muestra como el boli de las inyecciones que ya lo usan. No se reabre.
- **Descartar un boli.** Bloquea el boli (§6.8). Si ninguna inyección lo referencia, se borra físicamente; si alguna lo referencia, se cierra. FK `insulin_injections.insulin_pen_id` `NO ACTION DEFERRABLE INITIALLY DEFERRED`, como la de la marca. Las comidas `planned` que lo tenían elegido pasan al boli por defecto en la misma transacción; `intake_event.insulin_pen_id` es `ON DELETE SET NULL`, porque es un borrador.
- **Borrado del usuario.** `CASCADE` desde `users`, como el resto de sus datos.
- **Auditoría de cambios** (§11.10): no se requiere. El dato del estudio son las inyecciones.
- **Timestamps.** Las dos llevan `created_at` y `updated_at`, que se escribe en cada `UPDATE`.

#### 11.2.8 Contrato de `tags` y `linked_tags`

Decisión del usuario del 2026-11-08 (`audit/audits/audit_tags.md`). Sustituye a las etiquetas globales y al botón provisional `Rescue` (decisión 2026-10-11).

- **Dos clases de etiqueta.** Las **de sistema** no tienen propietario (`users_id` nulo) y se identifican por `system_key`, un valor de `SystemTag` (`rescue`, `exercise`), nunca por el nombre. Su nombre visible es una etiqueta de presentación del enum, `SYSTEM_TAG_LABELS` (`components/food/tags.py`, §3.6), que usan las píldoras, ajustes y las pestañas del pop-up de rescate (decisión del usuario, 2026-11-12). La fila guarda la clave en `name`, que no se muestra ni se compara; las filas creadas antes conservan `Rescue` y `Exercise`, sin efecto, porque el bootstrap no las reescribe. Las crea el bootstrap si faltan, y nadie las renombra, recolorea ni borra. Las **personales** son de un usuario (`users_id`), sin `system_key`. `ck_tags_owner` exige una cosa o la otra.
- **Visibilidad.** Cada usuario ve y usa las de sistema y las suyas. Las de otro usuario no existen para él: editarlas, borrarlas o enlazarlas da `404` (§5.4).
- **Nombre.** Obligatorio, normalizado (`ck_tags_name_normalized`) y de hasta `TAG_NAME_MAX_LENGTH` caracteres (40; la columna admite 100). Único por propietario sin distinguir mayúsculas: `uq_tags_users_id_name` sobre `(users_id, lower(name)) WHERE users_id IS NOT NULL`. Una personal no puede llamarse como el nombre visible de una de sistema, sin distinguir mayúsculas: lo comprueban las rutas que crean o renombran, contra `SYSTEM_TAG_LABELS`, antes de escribir. Un choque es `409`.
- **Color.** `#RRGGBB` (lo que da el selector) o el `hsl(h s% l%)` que se calcula del nombre al crearla. `ck_tags_color` lo exige, porque el valor acaba dentro de un atributo `style`.
- **Edición concurrente.** Renombrar o recolorear es "última escritura gana": dos pestañas que editan la misma etiqueta conservan el último guardado (§6.7, monousuario; §6.10, es una preferencia, no un dato clínico).
- **Enlace (`linked_tags`).** Una fila dice que un usuario puso una etiqueta en un alimento, plato o receta: `users_id`, `tag_id` y exactamente una de `catalog_id`, `manual_intake_id`, `recipe_id` (`ck_linked_tags_one_entry`). Es **privada**: nadie lee los enlaces de otro, así que etiquetar un alimento de la biblioteca general o publicado no cambia nada para los demás. Se puede etiquetar todo lo que el usuario ve, retenidos incluidos (regla de visibilidad de §11.4.1), con una etiqueta de sistema o suya: las dos condiciones van en el `INSERT`. Una fila por usuario, etiqueta y entrada (`uq_linked_tags_users_id_tag_id_<columna>`).
- **Etiquetas de sistema en recetas.** Se pueden poner, pero son solo una marca: el pop-up de rescate ofrece alimentos y platos, no recetas (`frontend_conventions.md` §9.6), así que una receta `Rescue` o `Exercise` no aparece en sus pestañas (decisión del usuario, 2026-11-12).
- **Operación.** `set_entry_tag(..., linked)` deja el enlace como se pide, y repetirla no hace nada (§6.3). Quitar no comprueba la entrada: si ya no existe o no es visible, también es un no-op con éxito. No hay reemplazo en bloque de todas las etiquetas de una entrada.
- **Crear desde la ficha.** Escribir un nombre pone la de sistema con ese nombre visible, o la personal del usuario con ese nombre, o crea una. Si otra petición acaba de crear la misma, se reutiliza en vez de dar `409`: la inserción va en un savepoint y, si choca, se vuelve a buscar (§6.2).
- **Contrato de las queries** (§3.4). `update_tag` y `delete_tag` lanzan `NotFoundError` si la etiqueta no es del usuario, es de sistema o ya no existe, como `update_recipe` y `delete_recipe`; no devuelven `False`.
- **Borrado.** Una etiqueta personal se borra físicamente y sus enlaces con ella. Todo hace `CASCADE` desde `users`; los enlaces, también desde su etiqueta y su entrada. Ninguna de las dos es dato clínico: el tipo de comida de cada evento es lo que cuenta para el estudio.
- **Copias.** Copiar un alimento, plato o receta no copia sus etiquetas.
- **Timestamps.** Solo `created_at` en las dos (decisión 2026-11-06 sobre tablas sin cambios con valor). `description` existe y no se usa (fase 2).
- **Auditoría de cambios** (§11.10): no se requiere.
- **Datos anteriores** (migración única, `_migrate_tags_to_owners`, backfill técnico de §12.7). `Rescate` pasó a ser la de sistema `rescue`. Cada enlace tomó el propietario de su alimento, porque hasta entonces solo él podía etiquetarlo, y cada etiqueta, el de sus enlaces (con una copia por propietario si había más de uno). Se borró una etiqueta sin enlaces y se fusionaron las del mismo propietario que solo se distinguían en mayúsculas o espacios (`Alto en fibra` / `alto en fibra`), comparando el nombre ya normalizado. La copia por propietario no funciona si dos propietarios compartían una etiqueta, porque el `UNIQUE (name)` global antiguo se quita después de migrar: la migración aborta. Se deja así porque hay un único usuario (decisión del usuario, 2026-11-12). Los datos que la migración no admite (un color fuera de `TAG_COLOR_PATTERN`, por ejemplo) se corrigen a mano antes de desplegar, si aparecen; la migración sigue abortando si quedan (§12.2).


#### 11.2.9 Contrato de `assistant_conversation` y `assistant_message`

Decisión del usuario del 2026-11-12. Guardan cada conversación del asistente (§8.12) para medir sus errores (P1) y auditarlo (`study_conventions.md` §7.1).

- **Propietario.** `assistant_conversation.users_id`, `NOT NULL`, propietario y actor a la vez; en Python, `user_id` (§3.5). Es privada: solo su propietario la lee y la escribe, con la condición en el SQL. Los mensajes heredan el propietario de su conversación, y toda lectura de un mensaje hace `JOIN` con ella.
- **Una conversación por comida.** `intake_event_id` es la comida en la que escribe. Es `NULL` hasta que su primer añadido crea la comida, y vuelve a `NULL` si la comida se borra (`ON DELETE SET NULL`). Solo se enlaza a una comida `planned` del mismo usuario, y lo comprueba la sentencia que escribe (§5.3). La base no lo impone con una FK compuesta porque `intake_event` no tiene un único `(users_id, id)`. Si una comida tuviera varias conversaciones, se abre la última.
- **Conversación sin comida** (2026-11-13, §8.12). `without_meal BOOLEAN NOT NULL DEFAULT FALSE` marca la de `No meal`, que nunca se enlaza a una comida: `ck_assistant_conversation_without_meal` impide `without_meal` con `intake_event_id`. Se fija al crearla y no cambia.
- **Se crea con su primera respuesta guardada.** Un mensaje cuya primera llamada al modelo falla no deja ninguna fila.
- **Mensajes.** Cada fila es un mensaje de la API de Claude, tal como se envió o se recibió: `role` (`AssistantRole`; `system` solo para un cambio de esfuerzo del **Modo rápido**, con el marcador `[{"type": "effort", "effort": …}]` como contenido y sin uso, decisión 2026-11-22), `position` desde 1 (única por conversación) y `content`, la lista de bloques en `JSONB`, nunca vacía. La conversación se reenvía al modelo a partir de estas filas, en orden. Por eso son de **solo inserción**: `init_db` retira al rol de ejecución `UPDATE`, `DELETE` y `TRUNCATE` sobre `assistant_message`, como en `fridge_move` (§11.2.6). Añadir bloquea antes la fila de la conversación, para que dos envíos simultáneos no choquen en la posición (§6.8).
- **Fotos.** En la fila del mensaje se sustituyen por un marcador de texto, y al modelo nunca se le reenvían. La imagen se guarda en `assistant_photo` (§11.2.10; decisión del usuario del 2026-11-18, que sustituye a la del 2026-11-12, según la cual no se guardaban).
- **Uso.** Las filas `assistant` llevan el uso de esa respuesta: tokens de entrada, de escritura y lectura de caché, de salida, duración y `stop_reason`. Las filas `user` no llevan ninguno (`ck_assistant_message_usage_role`). `stop_reason` es un conjunto abierto de la API, así que no tiene CHECK.
- **Qué acabó en el carrito.** Los resultados de las herramientas (`tool_result`) lo dicen: el alimento, los gramos, los hidratos y el `amount_method` de cada añadido, o el borrador de un alimento nuevo. La página los vuelve a leer de ahí al reabrir una conversación.
- **Borrado.** Solo `CASCADE` desde `users`; los mensajes, desde su conversación. Ninguna ruta borra una conversación.
- **Título** (decisión del usuario del 2026-12-18, §8.12 **Títulos**). `title VARCHAR(60)`, `NULL` hasta que el modelo pequeño lo pone tras la primera respuesta; mientras es `NULL`, la lista de chats muestra la primera frase del usuario. Se escribe una sola vez.
- **Ocultar** (decisión del usuario del 2026-11-22). `hidden_at TIMESTAMPTZ`, `NULL` mientras se ve. `Delete` en la lista de chats (`frontend_conventions.md` §9.11) solo la oculta de esa lista: se conserva para el estudio y sigue en los chats pasados, marcada. Repetirlo conserva la primera fecha (§6.3). `No meal` no reabre una conversación oculta.
- **Timestamps.** La conversación lleva `created_at` y `updated_at`, que cambia con cada mensaje y al enlazarla a su comida. Los mensajes solo llevan `created_at`, porque no cambian.
- **Auditoría de cambios** (§11.10): no se requiere. Los mensajes son en sí el historial.

#### 11.2.10 Contrato de `assistant_photo`

Decisión del usuario del 2026-11-18, que sustituye a la del 2026-11-12 (las fotos no se guardaban). Guarda las fotos enviadas al asistente para medir el error de la IA por foto (P1, `study_conventions.md` §5.6 y §7.1).

- **Qué se guarda.** Todas las fotos de un mensaje del usuario, de platos y de etiquetas, exactamente con los bytes que recibió el modelo: el JPEG que el servidor vuelve a codificar, con 1568 px como máximo por el lado mayor y sin metadatos (§8.12, **Coste**). Nunca la original. Volver a codificarla quita los datos EXIF, incluida la ubicación GPS, también cuando el navegador no pudo reducirla.
- **Propietario.** Ninguna columna propia: hereda el de su mensaje y, por él, el de su conversación. Toda lectura hace `JOIN` con `assistant_message` y `assistant_conversation` y filtra por el usuario en el SQL. Es privada.
- **Enlace.** `assistant_message_id`, `NOT NULL`, al mensaje `user` que la llevaba, y `photo_order` (1–4), su orden dentro del mensaje, únicos juntos. En la fila del mensaje la foto sigue siendo un marcador de texto (§11.2.9), y al modelo nunca se le reenvía.
- **Contenido.** `image BYTEA NOT NULL`, siempre JPEG, y su tamaño en bytes. Postgres, y no archivos en un volumen ni otro servicio: con el volumen previsto (de 80 a 300 MB en todo el estudio) mantiene la propiedad por SQL, el borrado en cascada y las copias cifradas sin un segundo sistema ni archivos huérfanos.
- **Cuándo se escribe.** En la misma transacción que guarda el mensaje del usuario. Si el mensaje no se guarda (§11.2.9, **Se crea con su primera respuesta guardada**), tampoco sus fotos.
- **Solo inserción**, como `assistant_message`: `init_db` retira al rol de ejecución `UPDATE`, `DELETE` y `TRUNCATE`.
- **Borrado.** Solo `CASCADE` desde su mensaje.
- **Timestamps.** Solo `created_at`, porque no cambia.
- **Retención.** Sin límite durante el TFG; se decide con la política de retención de la fase 2.
- **Copias de seguridad.** Se copian cada 10 días, no cada noche (`infra_conventions.md` §12).
- **Interfaz.** Por ahora ninguna ruta la lee: el historial sigue mostrando la píldora `Photo` (`frontend_conventions.md` §9.11).
- **Auditoría de cambios** (§11.10): no se requiere; las filas no cambian.

#### 11.2.11 Contrato de `assistant_turn`

Decisión del usuario del 2026-11-21 (§8.12, **Turno en segundo plano**). Un mensaje al asistente que se responde en un hilo del servidor mientras la página lo consulta.

- **Qué guarda.** El estado (`AssistantTurnStatus`: `queued`, `running`, `done`, `failed`, con `CHECK`), el texto y el número de fotos que mandó el usuario, para dibujarlo mientras espera, y, al terminar, la conversación, la comida en la que escribió, si la creó, los avisos que van debajo de la respuesta y, si falló, el motivo que ve el usuario. Las fotos no se guardan aquí: viajan al hilo en memoria y las guarda la respuesta (§11.2.10).
- **No es el historial.** La conversación sigue siendo `assistant_message`; esta tabla solo dice en qué está cada mensaje. `user_text` es una copia para la pantalla de espera.
- **Propietario.** `users_id`, en el SQL de cada lectura y escritura. Es privada.
- **Uno a la vez por usuario**, con el índice único parcial `uq_assistant_turn_users_id_pending` sobre los estados pendientes; otro envío mientras tanto es `409`.
- **Visto.** `seen_at` se escribe cuando la página muestra el resultado, en el propio `GET` (excepción de §9.2). Un resultado sin ver es el que reabre su conversación al volver a la página.
- **Paso** (decisión del usuario del 2026-12-18, §8.12 **En vivo**). `step VARCHAR(40)`: el nombre de la última herramienta que usó un turno `running`, o `NULL` si aún no ha usado ninguna. Solo es una pista para la pantalla de espera; no se valida contra la lista de herramientas, porque una herramienta nueva sin frase se muestra como `Thinking`.
- **Parar** (decisión del usuario del 2026-12-18, §8.12 **Parar**). `stop_requested_at TIMESTAMPTZ`, `NULL` salvo que el usuario pulse parar. No es un estado: el turno termina como `done` con lo que llegó a guardar. Columna y no memoria del proceso, para que la vean el hilo del turno y la petición de parar aunque algún día haya varios procesos.
- **Reinicio.** Al arrancar, antes de servir, los turnos pendientes pasan a `failed` y no se repiten (§8.12).
- **Timestamps.** `created_at`, `started_at` y `finished_at`; no tiene `updated_at` porque cada cambio tiene su propia columna.
- **Retención.** Sin límite durante el TFG, como las conversaciones.
- **Auditoría de cambios** (§11.10): no se requiere; es estado de trabajo, no un dato del estudio.

#### 11.2.12 Contrato de `menu_item`

Decisión del usuario del 2026-11-22. Guarda lo que DiaBot lee de la foto de una carta de restaurante (§8.12, **Cartas**), para que "el arroz de La Tasca" se estime otro día con lo que decía la carta.

- **Propietario.** `users_id`, `NOT NULL`, propietario y actor; en Python, `user_id` (§3.5). Es privada: solo su propietario la lee, la escribe y la borra, con la condición en el SQL. Nada la publica. Una base compartida de cartas queda para más adelante (el "nivel 3"), y se haría con platos de la comunidad, no copiando cartas.
- **Qué guarda de cada plato, y solo eso:**
  - `place`, el sitio, con la misma forma y longitud que el `origin` de un plato (§11.2.3): normalizado, hasta 255 caracteres. Es el que se da como `origin` al estimar ese plato.
  - `name`, el nombre del plato como lo pone la carta, normalizado, hasta 255 caracteres.
  - `description`, opcional: los ingredientes principales, resumidos por DiaBot con sus palabras y nunca copiados de la carta, hasta `MENU_ITEM_DESCRIPTION_MAX_LENGTH` (300).
  - `section` (`MenuSection`: `starter`, `main`, `side`, `dessert`, `drink` u `other`), obligatoria.
  - `price`, opcional: el precio si aparece, `NUMERIC(8,2)` y mayor o igual que 0, sin moneda.

  - `macros_text` y `macros_amount`, opcionales y siempre juntos (`ck_menu_item_macros`; decisión del usuario del 2026-12-24): lo que la carta imprime, como smart macros (`650 kcal 45 carbs`, hasta 500), y la cantidad a la que se refiere (`whole dish`, `100 g`, hasta 60).

  No guarda la foto ni el texto literal de la carta, y nunca macros estimados.
- **Único** por propietario, sitio y nombre, sin distinguir mayúsculas (`uq_menu_item_users_id_place_name`). Volver a guardar un plato que ya está (una carta nueva del mismo sitio) actualiza su descripción, su sección y su precio, y `updated_at` (§6.3): no se duplica. Sus macros solo cambian si la carta nueva los trae: una foto sin ellos no borra los que había. Los platos que ya no salen en la carta nueva no se borran solos.
- **Borrado.** Físico, solo desde la página `Menus` con un sitio elegido (`frontend_conventions.md` §9.13): un plato, o todos los de un sitio. Lo consumido no la referencia: las comidas guardan su añadido rápido o su plato, con el `origin` copiado. `CASCADE` desde `users`.
- **Timestamps.** `created_at` y `updated_at`.
- **Auditoría de cambios** (§11.10): no se requiere.

Una entidad archivable utiliza un campo nullable `deleted_at`.

- `NULL` significa registro activo.
- Un timestamp significa registro archivado.
- Archivar es una actualización, no un `DELETE` físico.
- Restaurar elimina `deleted_at` y comprueba de nuevo los conflictos de unicidad.
- Archivar actualiza también `updated_at`.
- Las lecturas normales excluyen archivados.
- Las consultas que incluyan archivados deben indicarlo explícitamente en su nombre o parámetros.
- Sugerencias, búsquedas, listados y joins deben respetar el filtro activo por defecto.
- Los endpoints no deben obtener una fila archivada para filtrarla después en Python.

Las operaciones se llaman `archive_<entity>` y `restore_<entity>`. Las entidades no archivables utilizan `delete_<entity>` y documentan por qué el borrado físico es correcto.

**Excepción documentada (decisión 2026-09-23)**: la restauración **no se construye por defecto**. Una entidad archivable sin `restore_` queda irreversible; no se le añade salvo que el usuario lo indique expresamente para esa tabla. `catalog` es el primer caso (archivar un ítem no tiene vuelta atrás). Las rutas de restauración ya existentes (p. ej. `intake_event`) se conservan. El caso normal de equivocación se cubre con el **undo** de la última acción destructiva, con una ventana de 15 segundos (`audit/deuda_pendiente.md`, "Undo de la última acción destructiva", 2026-09-23). Consecuencia sobre la unicidad: al no existir `restore_`, el índice único parcial de §11.5 nunca tiene que resolver el conflicto de "restaurar una fila equivalente a otra ya activa".


#### 11.2.13 Contrato de `shortcut_token`

Decisión del usuario del 2026-11-29 (§5.2.1).

- **Propietario.** `users_id`, `NOT NULL`; en Python, `user_id` (§3.5). Privada: solo su propietario la ve y la revoca, con la condición en el SQL.
- **Campos.** `name` (hasta 60 caracteres, normalizado: "iPhone", "Watch"); `token_hash`, `CHAR(64)`, único; `created_at`, `last_used_at` (se escribe en cada uso, como mucho una vez por minuto) y `revoked_at`.
- **Revocar** es poner `revoked_at`, que no vuelve atrás. No hay borrado: la fila revocada enseña cuándo se usó por última vez.
- **Auditoría de cambios** (§11.10): no se requiere; los registros que hace quedan en sus comidas (`intake_event.shortcut_request_id`).

#### 11.2.14 Contrato de `undo_action`

Decisión del usuario del 2026-11-30 (`frontend_conventions.md` §9.17). Lo necesario para deshacer el último cambio destructivo o sobre datos del estudio.

- **Columnas.** `id`, `users_id` (FK `CASCADE`, `UNIQUE`: una por usuario), `label` (lo que dice la barra, hasta 100 caracteres), `payload JSONB NOT NULL` y `created_at`.
- **Una por usuario.** Guardar una nueva borra la anterior del usuario y las de cualquiera con más de 24 h (`UNDO_ACTION_MAX_AGE_HOURS`).
- **Se guarda solo si el cambio salió bien y cambió algo** (`undo_middleware`, `routes/undo_routes.py`). Antes de la ruta se leen las filas que el cambio puede tocar (`snapshot`, `services/undo.py`); si la respuesta no es un error y las filas ya no son las mismas (sin contar `updated_at`), se guardan las de antes y la respuesta lleva el evento `undoAvailable` (`{id, label, carry}`, `carry` cuando la respuesta lleva a otra página). Un error de formulario o un valor reescrito igual no sustituye el deshacer anterior.
- **`payload`**: una lista de conjuntos de filas, cada uno con su tabla, la columna que lo delimita, sus valores y las filas tal como estaban (`to_jsonb`). Solo de una lista cerrada de pares tabla y columna (`UNDO_SCOPES`): la comida (`intake_event.id`), sus tandas y porciones (`intake_event_id`), los tuppers de los que salieron sus porciones con lo que tienen dentro (`fridge.id`, `portion_detail.fridge_id`; devolver al tupper no escribe en `fridge_move`, que es de solo inserción), sus inyecciones (`insulin_injections.intake_event_id` o `id`; con `id` y sin filas, una inyección que creó el propio cambio, que al deshacer se borra: `created_injection`), el enlace de su conversación de DiaBot (`assistant_conversation` y `assistant_turn`: solo se vuelve a poner `intake_event_id`), un alimento o plato archivado con sus favoritos (`catalog.id`, `manual_intake.id`, `user_favorites`) y un registro del estudio (`id` de cada una de sus ocho tablas, §11.2.15, que se reescriben fila a fila). Nunca sale del servidor: el navegador solo conoce el `id`.
- **Deshacer** (`POST /undo/{id}`, solo HTMX y solo el propietario, en SQL): en una transacción, las tablas de las que cuelgan otras (comida, inyección, alimento, plato, tupper, añadido rápido) se reescriben fila a fila (`INSERT … ON CONFLICT (id) DO UPDATE` con `jsonb_populate_record`, que conserva los tipos), y los conjuntos que dependen de ellas (tandas, porciones, movimientos, favoritos) se sustituyen: se borran los de ahora en ese ámbito y se insertan los guardados, con sus ids. En una comida consumida se recalcula lo guardado al confirmar (`measurement_conventions.md` §6.9.3). Luego se borra la fila. Si algo lo impide (otra fila ocupa ya su sitio único, falta algo a lo que apuntaba), `409` con `This can no longer be undone.` y no cambia nada. Sin la fila (ya deshecho, sustituido o caducado), `404`.
- **Qué lo guarda**: los borrados y las ediciones que enumera `frontend_conventions.md` §9.17, reconocidos por su ruta en `undo_middleware`: los `POST` de `/cart/{portion,plate,event}/{id}/…` de una comida consumida (todos menos `confirm`, `restore` y guardar como receta) y los borrados de una planificada (`delete`, `group/delete`, la tanda y la comida); `/history/rough/{id}` y su `delete`; `/settings/injections/{id}/delete` y `update`; `/food/archive/{catalog,manual_intake}/{id}`; y `/log/{kind}/{id}/update` y `delete`. El ámbito es la comida entera para lo que toca una comida, la inyección para una inyección, el alimento para archivarlo y el registro para un registro del estudio. Una ruta nueva de esa clase se añade ahí.

#### 11.2.15 Contrato de los registros del estudio

Decisión del usuario del 2026-12-02 (`study_conventions.md` §2.2 K–Q y §6.3). Ocho tablas con el mismo contrato: `study_period` (periodos), `context_event` (eventos de contexto), `daily_log` (registro de la mañana), `body_weight` (peso), `medication_intake` (medicación y suplementos), `sensor_change` (cambio de sensor), `glucometer_reading` (glucómetro) y `study_note` (nota general).

- **Propietario.** `users_id`, `NOT NULL`, propietario y actor; en Python, `user_id` (§3.5). Privadas: solo su propietario las lee, las escribe y las borra, con la condición en el SQL. Nada las publica.
- **Non-archivable.** Se editan (se reescriben todos sus campos; última escritura gana, §6.10) o se borran del todo. Nada apunta a ellas, así que el borrado físico no deja referencias rotas. `CASCADE` desde `users`.
- **Instantes.** `TIMESTAMPTZ`, escritos en la zona de la petición, que se guarda en `timezone_at_event` al crear y no cambia al editar (`measurement_conventions.md` §9). El periodo y el registro de la mañana tienen días (`DATE`), no instantes.
- **Un registro de la mañana por usuario y día** (`uq_daily_log_users_id_log_date`): volver a rellenarlo desde el menú lo sustituye (`ON CONFLICT … DO UPDATE`); moverlo al día de otro es `409` dentro del pop-up.
- **El registro de la mañana desde el 2026-12-13** (`study_conventions.md` §2.2 O y §6.3). Salen `mood` y `symptoms`; `sleep_quality` y `stress` admiten `NULL` (sin respuesta); entran `woke_by_diabetes BOOLEAN NOT NULL`, `usual_day BOOLEAN`, `moments VARCHAR(30)[]` (los contextos de horas sin hora, con el patrón de `users.logging_fields`), `illness_trend`, `logged` y `not_logged_reason` (`VARCHAR(20)` con su lista en un `CHECK`; `ck_daily_log_not_logged_reason` exige que el motivo vaya solo sin `all`). Guardarlo escribe en la misma transacción los periodos que contesta: crea los nuevos (empiezan el día anterior a `log_date`), cierra los acabados (`OVER`: fin el día anterior) y mueve el fin (`+1 DAY`, `LATER…`, `UNTIL`). Corregir un registro ya hecho no vuelve a crear los periodos: solo cambia sus propias columnas. Lo que la pregunta necesita (periodos abiertos o con el último día ayer, eventos de ayer, uso de 90 días, despertares de la noche, si toca capilar) lo reúne `load_check_in_context` en `services/check_in.py`.
- **Sensor puesto.** El último `sensor_change` por `changed_at` (`get_current_sensor`), con su marca. Dura los días de su marca (§11.2.16), o `SENSOR_LIFE_DAYS` (15) si no tiene, y lo que le queda lo calcula `sensor_timing` en días naturales locales (`frontend_conventions.md` §9.18 y §9.23).
- **Medicación.** La "lista propia" de `study_conventions.md` §2.2 Q son los nombres que el usuario ya escribió (`list_medication_names`), ofrecidos como sugerencias; no hay tabla de medicamentos.
- **Tipo de periodo y de evento de contexto.** `kind` es texto (decisión del usuario del 2026-12-03, como el subtipo de alimento): un tipo de serie (`PeriodKind`, `ContextEventKind`) se guarda con su valor, y lo demás, con las palabras del usuario (espacios normalizados, hasta 30, no vacío: `ck_study_period_kind_text`, `ck_context_event_kind_text`, que sustituyen a la lista cerrada). El campo es un texto con sugerencias: las etiquetas de serie y los tipos ya usados (`list_log_kinds`); una etiqueta o un valor de serie escrito, en cualquier mayúscula, es ese tipo (`kind_value`). Los campos de enfermedad siguen solo en `illness`. No hay tabla de tipos.
- **Un módulo para las ocho.** `database/queries/study_log.py`: la tabla y sus columnas salen de una lista de constantes del módulo (`_SPECS`), nunca de la petición (§11.9).
- **Auditoría de cambios** (§11.10): no se requiere. **Deshacer** (§11.2.14): no; el borrado pide confirmación.

#### 11.2.16 Contrato de `sensor_brand`

Decisión del usuario del 2026-12-03 (`frontend_conventions.md` §9.23). Las marcas de sensor de un usuario: nombre y días que dura. El mismo contrato que `insulin_brand` (§11.2.7).

- **Propietario.** `users_id`, `NOT NULL`, propietario y actor. Privada: solo su propietario la lee y la escribe, con la condición en el SQL.
- **Nombre.** Obligatorio, normalizado y de hasta `SENSOR_BRAND_NAME_MAX_LENGTH` (100) caracteres. Único por usuario entre las activas, sin distinguir mayúsculas: `uq_sensor_brand_users_id_name` sobre `(users_id, lower(name)) WHERE deleted_at IS NULL`. Un choque es un error dentro del pop-up.
- **Días.** `life_days`, entero de 1 a 30 (`SENSOR_LIFE_DAYS_RANGE`, `ck_sensor_brand_life_days`). Cambiarlos no está en la interfaz.
- **El cambio de sensor apunta a su marca.** `sensor_change.sensor_brand_id`, opcional: los cambios de antes de las marcas no tienen y duran 15 días. La FK va sobre `(sensor_brand_id, users_id)` contra `uq_sensor_brand_id_users_id`, así que un cambio solo puede usar una marca de su usuario; la ruta lo comprueba antes para dar el mensaje. `NO ACTION DEFERRABLE INITIALLY DEFERRED`, como la de `insulin_pen` (§11.2.7).
- **Borrar una marca.** Bloquea la marca (§6.8). Si ningún cambio de sensor la usa, se borra físicamente; si alguno la usa, se archiva: deja de ofrecerse, pero sus cambios la siguen mostrando con sus días. No hay `restore_`.
- **Borrado del usuario.** `CASCADE` desde `users`.
- **Auditoría de cambios** (§11.10): no se requiere.
- **Timestamps.** `created_at` y `updated_at`.

#### 11.2.17 Contrato de la glucosa del sensor y del boli

Decisiones D1 y D2 del usuario del 2026-12-09 (`measurement_conventions.md` §14.2–§14.3, `study_conventions.md` §4.2). Tres tablas que llena la importación del CSV de LibreView (`services/glucose.py`); aparte de ella solo las escribe la recolocación por zona horaria (§11.2.18).

- **Propietario.** `users_id`, `NOT NULL`, propietario y actor; en Python, `user_id`. Privadas: solo su propietario las lee, con la condición en el SQL. `CASCADE` desde `users`.
- **`cgm_reading`.** Una lectura por fila: `measured_at`, `kind` (`CgmReadingKind`), `glucose_mg_dl` y `timezone_at_event`. Única por `(users_id, kind, measured_at)`. Es un dato original: la importación solo añade (`ON CONFLICT DO NOTHING`), nunca cambia el valor de una lectura. Desde el 2026-12-10 su instante sí puede cambiar, al saberse la zona de ese día (`measurement_conventions.md` §14.6); la hora escrita en el archivo no cambia.
  - **Lectura** (decisión del usuario del 2026-12-10). Se lee por usuario y rango de tiempo con `idx_cgm_reading_users_id_measured_at`; la restricción única no sirve para eso, porque lleva `kind` antes de la hora. Una página que necesita las lecturas en varios servicios las lee una vez (`load_readings_window`, `services/glucose.py`) y se las pasa; `readings_between` vuelve a la base de datos solo si se le pide algo fuera de esa ventana.
- **`pen_record`.** Una fila del boli por fila del CSV: `recorded_at` (al minuto), `seq` (su orden dentro de ese minuto en el archivo, desde 0), `units` y `timezone_at_event`. Única por `(users_id, recorded_at, seq)`, así que volver a importar no duplica. Dos filas iguales en el mismo minuto son dos registros (§14.2), y `seq` las distingue.
- **`pen_injection`.** Un pinchazo por fila: `injected_at` (la hora del registro de la dosis), `units`, `purge_units` (la suma de lo purgado antes, en ese pinchazo), `status` (`PenDoseStatus`), `confirmed` (la respuesta del usuario a `Real dose?`; solo en `possible_check`, `NULL` mientras no conteste) e `insulin_injection_id`, la inyección de la app emparejada (`ON DELETE SET NULL`). **Se rehace entera** en cada importación, en la misma transacción, a partir de todo `pen_record` del usuario y de sus inyecciones de rápida; las respuestas a `Real dose?` se trasladan a la fila con el mismo instante y las mismas unidades.
- **Qué cuenta como dosis.** `sure` y `doubtful` cuentan; `possible_check` solo si `confirmed` es `TRUE` o si a 30 min o menos hay una inyección de rápida en la app (eso se mira al leer, así que una inyección registrada después de importar también vale).
- **Unidades.** `NUMERIC(4,1)`, mayores que 0.
- **Auditoría de cambios** (§11.10): no se requiere: lo original no cambia y lo derivado se recalcula.

#### 11.2.18 Contrato de los datos del reloj

Decisión del usuario del 2026-12-10 (`measurement_conventions.md` §14.5 y §14.6). Siete tablas que llena la importación del archivo de Apple Salud ya limpiado (`services/health.py`).

- **Propietario.** `users_id`, `NOT NULL`, propietario y actor; en Python, `user_id`. Privadas: solo su propietario las lee y las escribe, con la condición en el SQL. `CASCADE` desde `users`.
- **`health_import`.** Una fila por importación: `exported_at`, `covered_from`, `covered_until` (la fecha de la exportación) y `rules_version`. Permite distinguir "ese día no hiciste deporte" de "ese día no está importado". Un archivo más antiguo que el último importado se rechaza (`422`), para que no pise correcciones más nuevas; el mismo archivo se puede repetir.
- **`timezone_change`.** `changed_at`, `timezone`, los extremos entre los que está la hora (`earliest_at`, `latest_at`, vacíos en el primero) e `is_confirmed`, si la hora la puso el usuario. Se rehace en cada importación; una hora confirmada se conserva si el cambio sigue ahí (misma zona y dentro de los extremos).
- **`workout`.** `origin` (`WorkoutOrigin`): `imported` (del archivo), `named` (un rato activo al que el usuario puso nombre) o `manual` (sin reloj). `kind` (`WorkoutKind`), `name`, `started_at`, `ended_at`, `active_minutes`, `distance_m`, `effort_user`, `effort_watch`, `source` (`WorkoutSource`, solo en los importados), `note` e `is_hidden`. Los importados son únicos por `(users_id, started_at)` (índice parcial): así se reconocen al volver a importar.
  - **Volver a importar** actualiza las columnas que vienen del archivo (el esfuerzo se puede corregir después en el reloj) y **no toca** `note`, `is_hidden` ni los entrenos del usuario. Un entreno que ya no viene en el archivo **se queda**: al desinstalar una app desaparecen los suyos.
  - **Un importado no se borra**, se oculta, porque volvería con la siguiente importación. Uno del usuario se borra del todo.
- **`workout.corrected_end_at`** (vacío o posterior a `started_at`): el fin que dio el usuario, al aceptar un recorte o a mano. `ended_at` se queda como llegó y sirve para deshacer. Toda lectura de entrenos pasa por `_workout` (`queries/health.py`), que ya devuelve el fin y los minutos corregidos; `list_imported_spans`, que compara con el archivo, usa el original.
- **`workout_stop`.** `started_at`, `ended_at` y `answer` (`StopAnswer`: `accepted`, `rejected`, o vacío si no se ha respondido), única por `(workout_id, started_at)`. Si llega al fin original del entreno, es uno que siguió en marcha: aceptarla escribe `corrected_end_at`. Si no, aceptarla es una pausa. Al reimportar se rehacen las que no tienen respuesta; las respondidas se quedan, y no entra ninguna que las pise.
- **`workout_minute`.** `(workout_id, minute)` como clave, `bpm`. `minute` se cuenta desde el minuto de inicio. La FK va sobre `(workout_id, users_id)`, así que un minuto solo puede ser de un entreno de su usuario.
- **`sleep_session`.** `kind` (`SleepKind`: `night` o `nap`), `started_at`, `ended_at`, `asleep_minutes` y `wake_date`, el día en que se levanta.
- **`body_interval`.** `(users_id, started_at)` como clave: `bpm`, `mets`, `steps`, `minutes_with_data`.
- **`body_day`.** `(users_id, day)` como clave: `resting_bpm` (de Apple, despierto), `sleep_bpm`, `night_sdnn_ms`, `night_rmssd_ms` (los tres, dormido) y `vo2_max`. La app enseña `sleep_bpm` y `night_rmssd_ms`; los otros dos se guardan para el estudio (`measurement_conventions.md` §14.5).
- **`imported_weight`.** Qué pesos de Apple Salud ya se han leído: `(users_id, measured_at)` como clave, `weight_kg` (el de Salud) y `weight_id`, su registro en `body_weight` (`ON DELETE SET NULL`). Vacío si no entró, porque ese día había uno de la app, o si el usuario lo borró: en los dos casos no vuelve. El peso en sí vive en `body_weight` como cualquier otro (`services/health.py`, `import_weights`).
- **`timezone_at_event`** en `workout`, `sleep_session` y `body_interval`: la zona de ese momento según `timezone_change`; en un entreno del usuario, la de la petición.
- **Una sola transacción** por importación, en este orden: bloquear la fila del usuario (§6.8; dos importaciones a la vez esperan), zonas, entrenos, sueño, intervalos, días y recolocación de la glucosa y del boli, con `pen_injection` rehecha. Si algo falla, no cambia nada.
- **El archivo no es de fiar.** La web vuelve a comprobarlo todo: formato y versión, tamaño (`HEALTH_IMPORT_MAX_BYTES`, y `HEALTH_IMPORT_MAX_UNPACKED_BYTES` al descomprimir), zonas conocidas, tipos y rangos. Una fila mala se salta y se cuenta; un archivo que no es el del script es un `422` con un mensaje claro.
- **El script** (`scripts/health/clean_health.py`) solo usa la biblioteca estándar y no guarda el nombre del reloj, que lleva el de su dueño.
- **Auditoría de cambios** (§11.10) y **deshacer** (§11.2.14): no se requieren; el borrado pide confirmación.

#### 11.2.19 Contrato de las comidas probables

Decisión del usuario del 2026-12-10 (`study_conventions.md` §4.6, `frontend_conventions.md` §9.26). Tres tablas que escribe `services/meal_guess.py`.

- **Propietario.** `users_id`, `NOT NULL`, propietario y actor; en Python, `user_id`. Privadas, con la condición en el SQL. `CASCADE` desde `users`.
- **`meal_guess_answer`.** Una respuesta por dosis: `dose_at`, `answer` (`MealGuessAnswer`: `meal`, `not_meal`, `missed`), `intake_event_id` (la comida que creó, `ON DELETE SET NULL`), `units` y `glucose_mg_dl` como se veían al preguntar, los cuatro límites de la regla que preguntó y `timezone_at_event`.
  - **Se identifica por la hora de la dosis**, no por su id: `pen_injection` se rehace en cada importación. Única por `(users_id, dose_at)`. `dose_at` solo está vacía en una comida añadida sin dosis (`missed`).
  - La restricción única es `DEFERRABLE`, para comprobarse al final de la sentencia: un viaje mueve varias respuestas a la vez y una puede caer donde estaba otra.
  - **No se guarda lo que no se ha contestado**: las propuestas y las horas sugeridas se calculan al leer. Tocar una hora sugerida es `POST /history/guess/missed` con esa hora.
  - Si la comida se borró, la respuesta no cuenta y la dosis se vuelve a preguntar.
- **`meal_guess_day`.** `(users_id, day)` como clave; `is_odd` e `is_skipped`.
- **`meal_rule_version`.** Los cuatro límites, `score_before`, `score_after` (F1), `days_used` y `reverted_at`. Vale la última sin deshacer; sin ninguna, `DEFAULT_RULE`.
- **Contestar *Yes*** crea una comida sin detalle a la hora de la dosis y en la zona de ese día, con su inyección, en la misma transacción y con la fila del usuario bloqueada (§6.8). Si la dosis ya estaba en la app sin comida, o con una borrada, se enlaza esa inyección en vez de crear otra; si es de otra comida, `409`. Sin boli de rápida abierto, `422`: nunca se guarda una comida "sin insulina" que sí la tuvo.
- **Repetir** una respuesta no hace nada; contestar lo contrario sin deshacer es `409`.
- **Deshacer** borra la respuesta y archiva su comida, pero **no la inyección**, porque la dosis fue real. Si el usuario ya le puso detalles, no se deshace desde aquí: `409`. No usa la barra de deshacer (§11.2.14).
- **El ajuste** va después de guardar la importación, en su propia transacción. Si falla, se registra y la importación sigue siendo válida.
- **Auditoría de cambios** (§11.10): no se requiere.

#### 11.2.20 La comida de cada pinchazo

Decisión del usuario del 2026-12-10 (`study_conventions.md` §4.7). **No se guarda**: se calcula en cada lectura (`services/meal_doses.py`, con la regla en `domain/meal_doses.py`), así que una importación, una comida nueva o una corrección la cambian solas. `insulin_injection.intake_event_id` dice con qué comida la apuntó el usuario, y manda sobre la regla; `NULL` en una rápida es que dijo que no era de ninguna, o sea, una corrección. No hace falta otra columna para distinguirlo de "no se sabe": una comida borrada se archiva y conserva el enlace. Se elige al apuntar la inyección y al editarla (`frontend_conventions.md` §9.9); el servidor comprueba que sea una comida consumida y sin archivar del usuario (`check_dose_meal`). Con `+ New meal` (`intake_event_id` = `new`), según el modo del usuario (§11.2.21): en `meals`, `plan_meal_with_injection` crea una comida planificada con la inyección en su borrador, sin fila en `insulin_injections` hasta el confirm (decisión del usuario del 2026-12-15); en `quick`, `log_injection_with_new_meal` crea en una transacción la comida sin detalle y el pinchazo unido a ella, sin la inyección automática. Cambiar a mano la comida de un pinchazo del boli necesitaría guardarlo: está sin acordar (`audit/deuda_pendiente.md`).

#### 11.2.21 Modo y lista de campos de cada usuario

Decisión del usuario del 2026-12-12 (`frontend_conventions.md` §9.27). Son preferencias del usuario, así que van en `users`, como `label_mode` y `history_chart`, y no en una tabla aparte: se leen siempre enteras y juntas.

- `logging_mode VARCHAR(10) NOT NULL DEFAULT 'meals'`, `ck_users_logging_mode` con los valores de `LoggingMode` (`quick`, `meals`).
- `logging_preset VARCHAR(10) NOT NULL DEFAULT 'all'`, `ck_users_logging_preset` con los de `LoggingPreset` (`minimum`, `normal`, `all`, `custom`).
- `logging_fields VARCHAR(30)[]`, nullable: las claves marcadas, solo con `custom`. `ck_users_logging_fields` exige `(logging_preset = 'custom') = (logging_fields IS NOT NULL)` y `logging_fields <@ ARRAY[<claves de LoggingField>]`, el mismo patrón que `recipe.extra_meal_types`.
- **Con un atajo se guarda su nombre, no su lista**: si el reparto de un atajo cambia en `domain/logging_fields.py`, cambia para quien lo usa. Con `Custom`, una clave nueva nace sin marcar.
- Los valores por defecto (`meals`, `all`) dejan a los usuarios que ya existen con la interfaz de siempre.
- Quitar una clave de `LoggingField` exige migrar antes las listas guardadas que la contengan (§12).
- `intake_event.eating_out` pierde su `DEFAULT FALSE`: oculto, se guarda `NULL` ("no dicho"). Las filas anteriores no cambian (§12.7).

#### 11.2.22 Check-in de la mañana de cada usuario

Decisión del usuario del 2026-12-12 (`frontend_conventions.md` §9.18). Una preferencia más del usuario, en `users` por lo mismo que §11.2.21.

- `morning_check_in BOOLEAN NOT NULL DEFAULT TRUE`: el inicio ofrece el check-in de la mañana (su botón, su pop-up y la apertura sola). Encendido para todos, también para los que ya existen, que es como estaban.
- Sin `CHECK`: un booleano no tiene valores que limitar.
- `POST /settings/morning_check_in` (`enabled` = `true` o `false`, el estado que se pide, así que repetirlo no lo deshace; otro valor, `ValidationError`). Exige `HX-Request` (`403`). Desde Settings devuelve la fila leída de nuevo (`outerHTML` sobre `#settings_morning_check_in`). Desde el despertador lleva además `modal`, el id del pop-up, y devuelve cuerpo vacío con `studyLogChanged` `{modal, notice}`, como un registro guardado (contrato de los registros del estudio, abajo).
- Apagarlo no borra ni oculta los check-ins ya guardados.

#### 11.2.23 Bienvenida, insulina y revisión de alimentos nuevos

Decisiones del usuario del 2026-12-12 (`frontend_conventions.md` §9.28). Tres preferencias más del usuario, en `users` por lo mismo que §11.2.21. Las reglas puras están en `domain/onboarding.py`.

- `welcomed_at TIMESTAMPTZ` (nulable): cuándo cerró la bienvenida; `NULL` es que el inicio le manda a `/welcome`. Al nacer la columna, el bootstrap pone `NOW()` a los usuarios que ya existen, una sola vez, para que no la vean; una cuenta nueva nace con `NULL`.
- `insulin_method VARCHAR(10)` (nulable), con `ck_users_insulin_method` generado desde `InsulinMethod` (`pens`, `pump`, `none`; §4.4). `NULL` es "no dicho" y se trata como `pens`. Con `none`, `sync_auto_insulin_dose` no enciende la insulina de ninguna comida.
- `food_review BOOLEAN` (nulable). `NULL` es "según el nivel" (`default_food_review`: solo `meals` con una lista distinta de `minimum`); un valor es lo que dijo el usuario y manda (`reviews_new_foods`).
- Cerrar la bienvenida es un único `UPDATE` (`save_welcome`): `welcomed_at`, el modo y la lista del nivel (`logging_fields` vacío, como un preset), el método y la revisión. Cada respuesta es opcional (`WelcomeAnswers`): una vacía es `NULL`, y un nivel vacío es `quick` + `minimum`, porque el modo no admite `NULL`. Saltarla es no contestar nada.
- **Alta con sesión.** Tras crear la cuenta, `/auth/register/submit` abre la misma sesión que un login (`create_session` y `touch_user_login` en una transacción, mismas cookies) y redirige a `/welcome`. Si esa sesión falla, la cuenta ya existe y se manda al login con su aviso. Cuando el alta exija verificar el correo, la sesión esperará a la verificación.

| Acción | `hx-target` | `hx-swap` | Fragmento de éxito |
|---|---|---|---|
| `POST /welcome` (`level`, `insulin_method`, `food_review` = `yes`/`no`, todos opcionales) | `#welcome_error` | `innerHTML` | cuerpo vacío, `HX-Location` a `/menu` y `loggingModeChanged`. Un valor que no existe, `200` y su mensaje en el formulario (§9.5) |
| `POST /welcome/skip` | `#welcome_error` | `innerHTML` | lo mismo, sin parámetros |
| `POST /settings/meals/insulin_method` (`insulin_method`) | `#settings_meals_onboarding` | `outerHTML` | el bloque leído de nuevo; un valor que no vale, `422` |
| `POST /settings/meals/food_review` (`review` = `yes`/`no`, el estado que se pide) | `#settings_meals_onboarding` | `outerHTML` | el bloque leído de nuevo |
| `POST /food/create/catalog/direct` (`ciqual` o `barcode`, y `category` tras elegirla) | `#main_content` | `innerHTML` | cuerpo vacío, `HX-Location` a la ficha y `appNotice` `Added to your foods`; sin categoría, la fila de categorías; si le falta algo más o el producto no carga, `HX-Location` al formulario de siempre; un alimento con ese código que el usuario ya ve, `HX-Location` a su ficha |

Todas exigen `HX-Request` (`403`). Crear sin revisión pasa por el mismo parser y la misma transacción que `POST /food/create/catalog` (`_parse_catalog_item_request`, `_resolve_catalog_refs`, `create_catalog_item`); es un `POST` porque escribe (§9.2).

#### 11.2.24 Botones de chorro (`splash_button`)

Decisión del usuario del 2026-12-12 (`frontend_conventions.md` §9.5 y §9.21, `measurement_conventions.md` §6.11). Los aceites y aliños que un usuario añade a una tanda con un toque, con sus gramos. Escriben `database/queries/splash_button.py` y `services/splash_button.py`.

- **Propietario.** `users_id`, `NOT NULL`, propietario y actor; en Python, `user_id`. Privada: solo su propietario la lee y la escribe, con la condición en el SQL; una fila de otro usuario da el mismo `404` que una que no existe (§5.4). `CASCADE` desde `users`.
- **Columnas.** `catalog_id` o `manual_intake_id` (exactamente uno, `ck_splash_button_one_entry`; `CASCADE` desde los dos, como `user_favorites`), `amount_g REAL NOT NULL` con el rango de la ración de un alimento (`ck_splash_button_amount_g`, `SPLASH_BUTTON_AMOUNT_RANGE` = `FOOD_DEFAULT_PORTION_RANGE`, más de 0 y hasta 3000), `position SMALLINT NOT NULL` de 1 a 4 (`ck_splash_button_position`, `SPLASH_BUTTONS_MAX`), `created_at` y `updated_at`.
- **Unicidad.** Un botón por alimento (`uq_splash_button_users_id_catalog_id_manual_intake_id`, `NULLS NOT DISTINCT`): añadir uno que ya está cambia sus gramos y conserva su sitio. Un botón por posición (`uq_splash_button_users_id_position`), `DEFERRABLE INITIALLY IMMEDIATE` para comprobarse al final de la sentencia: al quitar uno, los siguientes suben a la vez y las posiciones quedan 1..n, sin huecos.
- **Alta.** Solo un alimento o plato que el usuario ve, con la regla común (§11.4.1, retenidos incluidos); nunca una receta ni un añadido rápido. El quinto es un `409`. Añadir y quitar bloquean antes la fila del usuario (§6.8), para que dos altas a la vez no ocupen el mismo último sitio.
- **La lista no da visibilidad.** Si el usuario deja de ver el alimento (archivado o despublicado y no retenido), el botón se queda en Ajustes, marcado, para poder quitarlo, y el carrito no lo ofrece; pulsarlo igualmente da `404`.
- **Nace vacía.** No se siembra ningún botón, ni para los usuarios que ya existen.
- **Lo que añade es una porción normal.** Una comida nunca referencia el botón: el carrito llama a `create_portion_detail` con los gramos del botón, y lo demás es lo de cualquier alta (fusión, `amount_method`, offset de la tanda; `frontend_conventions.md` §9.5).
- **Auditoría de cambios** (§11.10) y **deshacer** (§11.2.14): no se requieren; es una preferencia y se rehace en un toque.

#### Contrato HTMX de la glucosa

Tarjeta de glucosa del inicio y pestaña `Glucose` del histórico (`frontend_conventions.md` §9.2, §9.14 y §9.24; `routes/glucose_routes.py`). Cada acción exige `HX-Request` (`403` si falta).

| Acción | `hx-target` | `hx-swap` | Fragmento de éxito |
|---|---|---|---|
| `POST /glucose/import` (multipart, `file`: el CSV de LibreView o el archivo del reloj, que se reconoce por su contenido) | ninguno | `none` | cuerpo vacío y `glucoseImported` con `{notice}` (`Imported 1,240 readings · 18 doses`, `Imported 12 new workouts · 7 new nights · 3 new weights`): `static/js/glucose_chart.js` avisa y las tarjetas con `data-glucose-refresh` se piden de nuevo. Un archivo que no es una exportación de LibreView, en mmol/L o de más de `GLUCOSE_IMPORT_MAX_BYTES` es `422` por el canal de error visible |
| `GET /glucose/card?day=&place=` | la tarjeta (`data-glucose-refresh`) | `outerHTML` | la tarjeta del día (`place` es `home` o `history`) |
| `POST /glucose/pen/{id}/answer` (`real`: `yes` o `no`) | ninguno | `none` | cuerpo vacío y `glucoseImported` sin aviso; un pinchazo de otro usuario o que no es `possible_check` es `404` |
| `POST /glucose/timezone/{id}` (`time`, `day`) | `#timezone_error_{id}` | `innerHTML` | cuerpo vacío y `glucoseImported` con aviso; una hora fuera de los extremos del cambio es `200` con `ModalFormError` |
| `GET /history/guess/reminder` | la línea del inicio (`data-glucose-refresh`) | `outerHTML` | la línea, u oculta si no hay nada que contestar |
| `POST /history/guess/answer` (`day`, `dose`: ISO con zona, `meal`: `yes` o `no`) | ninguno | `none` | cuerpo vacío y `glucoseImported` sin aviso (§11.2.19) |
| `POST /history/guess/missed` (`day`, `time`) | ninguno | `none` | cuerpo vacío y `glucoseImported` con la hora guardada |
| `POST /history/guess/{id}/undo` | ninguno | `none` | cuerpo vacío y `glucoseImported` sin aviso |
| `POST /history/guess/day` (`day`, y `odd` o `skip`: `yes` o `no`) | ninguno | `none` | cuerpo vacío y `glucoseImported`, con aviso al saltarlo |
| `POST /history/guess/rule/{id}/undo` | ninguno | `none` | cuerpo vacío y `glucoseImported` con aviso |
| `POST /fitness/workout` (`kind`, `name`, `day`, `time`, `minutes`, `effort`, `entry`: `manual` o `named` (no `origin`: FastHTML leería la cabecera `Origin`), `form`: qué pop-up es) | `#workout_form_error_{form}` | `innerHTML` | cuerpo vacío y `glucoseImported` con aviso; un error de validación, `200` con `ModalFormError` |
| `POST /fitness/workout/{id}/note` (`note`) | ninguno | `none` | cuerpo vacío y `glucoseImported` con aviso |
| `POST /fitness/workout/{id}/stop/{stop_id}` (`answer`: `accepted`, `rejected` o vacío, que deshace) | `#main_content` | `innerHTML` | el detalle del entreno entero |
| `POST /fitness/workout/{id}/end` (`time`, `HH:MM` en la zona del entreno) | `#workout_end_error` | `innerHTML` | el detalle entero, con `HX-Retarget: #main_content`; un error de validación, `200` con `ModalFormError` |
| `POST /fitness/workout/{id}/end/undo` | `#main_content` | `innerHTML` | el detalle entero, con el fin original |
| `POST /fitness/workout/{id}/remove` | ninguno | `none` | `HX-Location` al día del entreno: oculta uno importado, borra uno del usuario; el de otro usuario es `404` |

Repetir una importación deja el mismo resultado; repetir una respuesta, también.

#### Contrato HTMX de los registros del estudio

Página `Log` y maletín del inicio (`frontend_conventions.md` §9.18, `routes/study_log_routes.py`). Cada acción exige `HX-Request` (`403` si falta). Un error de validación es `200` con `ModalFormError` en el pop-up; el resto, por el canal de error visible. `{kind}` es un `StudyLogKind`; uno desconocido es `404`.

| Acción | `hx-target` | `hx-swap` | Fragmento de éxito |
|---|---|---|---|
| `POST /log/{kind}` (los campos del tipo) | `#study_log_new_{kind}_error` | `innerHTML` | cuerpo vacío y `studyLogChanged` con `{modal, notice}`: `static/js/study_log.js` cierra el pop-up, limpia su formulario, avisa y repinta la lista con `data-study-log-refresh` o el menú. En el glucómetro, antes deja salir la tira (`frontend_conventions.md` §9.19) |
| `POST /log/{kind}/{id}/update` | `#study_log_edit_{kind}_{id}_error` | `innerHTML` | cuerpo vacío y `studyLogChanged` sin aviso, y `undoAvailable` si cambió algo (§11.2.14) |
| `POST /log/{kind}/{id}/delete` | ninguno | `none` | cuerpo vacío, `studyLogChanged` sin aviso y `undoAvailable` |
| `GET /log/{kind}/{id}/edit` | `#study_log_modal_slot` | `innerHTML` | el pop-up de editar y su confirmación de borrado; el hueco abre el primero |
| `GET /log/list` | la lista de la página `Log` (`data-study-log-refresh`) | `innerHTML` | el cuerpo de la página, con los pop-ups de alta |
| `GET /log/glucometer` | `#main_content` | `innerHTML` | la página de lecturas del glucómetro (`frontend_conventions.md` §9.19). El glucómetro es un pop-up más: sus escrituras son las de arriba con `kind` `glucometer` |
| `GET /log/glucometer/list` | la lista de esa página (`data-study-log-refresh`) | `innerHTML` | sus lecturas, con el pop-up de alta |
| `GET /log/weight/history` | la lista de la báscula | `innerHTML` | los 10 últimos pesos (`frontend_conventions.md` §9.20) |
| `GET /log/weight/{id}/scale` | la capa del pop-up de la báscula | `outerHTML` | la báscula con ese peso cargado para corregirlo, y por `hx-swap-oob` la confirmación de borrarlo |
| `GET /log/weight/scale` | la capa del pop-up de la báscula | `outerHTML` | la báscula nueva, al cerrar una corrección |
| `GET /log/sensor/brands?selected=` | las marcas del aplicador (`data-applicator-brands`) | `outerHTML` | las marcas como chips, con la elegida: un id, `none` o `current` (la del sensor puesto, o la primera) |
| `POST /log/sensor/brands` (`brand_name`, `brand_days`) | las marcas del aplicador | `outerHTML` | los chips con la nueva elegida y el formulario plegado; un nombre repetido o inválido sale en el formulario, abierto |
| `GET /log/sensor/history` | la lista de `Sensor changes` del menú | `innerHTML` | los últimos 20 cambios de sensor; uno pide su pop-up de editar (`GET /log/sensor/{id}/edit`) al hueco del menú |
| `POST /log/sensor/brands/{id}/delete` | las marcas del aplicador | `outerHTML` | los chips sin ella (§11.2.16) |

Repetir una escritura: crear duplica el registro (salvo el de la mañana, que lo sustituye); editar deja el mismo resultado; borrar otra vez es `404`.

### 11.4 Lecturas y escrituras con visibilidad

Una query debe declarar su intención de visibilidad: solo activos, solo archivados, todos o visibles para un usuario.

Para una entidad cuyo propietario físico sea `owner_column`, una lectura de recursos públicos y propios sigue este patrón:

```sql
WHERE entity.id = %(entity_id)s
  AND entity.deleted_at IS NULL
  AND (
      entity.owner_column = %(user_id)s
      OR entity.is_published
  )
```

`owner_column` representa la columna propietaria real de la tabla; no se escribe literalmente si no existe. Para una escritura, la visibilidad pública nunca concede permiso:

```sql
WHERE entity.id = %(entity_id)s
  AND entity.owner_column = %(user_id)s
```

El owner column real debe aplicarse dentro de SQL y estar documentado por tabla. La lógica detallada de ownership y agregados sigue la sección 5 y la sección 6.9.

#### 11.4.1 Alimentos personales y publicados

Aplica por igual a `catalog`, `manual_intake` y `recipe` (decisión 2026-09-24, privacidad). Cada tabla la implementa en su propia auditoría.

**Significado.** Un alimento es **personal** o **publicado**.
- **Personal**: solo lo ve su propietario. Significa "no publicado", **no "secreto"**: si antes estuvo publicado, lo que otros ya tengan de él no desaparece (ver *Despublicar*).
- **Publicado**: entra en la búsqueda y en los listados de todos.
- El diario del usuario (eventos, porciones, dosis) es siempre privado y no se rige por esta regla.
- Físicamente es la columna **`is_published`**: `TRUE` = publicado y `FALSE` = personal. Sustituye a `is_private` en las tres tablas, con el valor invertido. El renombrado se hace a la vez en las tres, dentro de la auditoría de `catalog`, para que nunca convivan dos nombres con significados opuestos.
- **Por qué `is_published`** y no `is_private` ni `is_personal`: nombra la acción que existe de verdad en la interfaz ("Publish"/"Unpublish"). Con `FALSE` como valor por defecto, un `INSERT` que olvide la columna deja el alimento personal, que es el lado seguro. Y "personal" se confundiría con "es mío", porque un alimento publicado también puede ser mío. En la interfaz se habla siempre de "personal" y "publicado", nunca de "privado" y "público".

**Por defecto, todo nace personal.** Crear un alimento, copiarlo o crear una receta produce un alimento personal (`is_published DEFAULT FALSE`). Publicar es una acción explícita del propietario. La biblioteca general (`created_by IS NULL`, §11.2.2) siempre está publicada: `CHECK (created_by IS NOT NULL OR is_published)`.

Los formularios de alta de las tres tablas no ofrecen publicar (decisión 2026-09-25): se crea siempre personal y se publica después con la acción del propietario.

**Qué ve cada usuario** (la condición va en SQL, §11.4):
- en la búsqueda y los listados: los alimentos publicados y activos, más los suyos (personales o publicados) activos;
- además, los que dejaron de estar visibles para él (despublicados o archivados) pero tiene en favoritos o en una receta suya. Esos siguen la regla de visibilidad del archivado de §11.2.2.

**Unicidad** (§6.1, §6.2, §11.5). Hay dos índices únicos parciales, los dos con `deleted_at IS NULL` y con la normalización única del nombre. En `manual_intake`, el papel de la marca lo hace el origen normalizado y los añadidos rápidos quedan fuera de los dos índices (§11.2.3):
- **Personales**: únicos **por propietario**, es decir `(created_by, nombre normalizado, marca) WHERE NOT is_published`. Que otra persona tenga un alimento personal igual no impide crear el tuyo, y el sistema no revela que existe.
- **Publicados**: únicos **entre todos los publicados**, incluida la biblioteca general: `(nombre normalizado, marca) WHERE is_published`.
- **Publicar** un alimento cuando ya hay uno publicado equivalente da **`409`**. El mensaje dice que ya existe un alimento publicado con ese nombre y esa marca, sin nada de datos privados. El usuario puede cambiar el nombre y volver a publicar. Tener un alimento personal igual que uno publicado de otra persona está permitido.

**Despublicar** (el propietario pasa a personal un alimento publicado) tiene, **para los demás, exactamente la misma semántica que archivar** (§11.2.2):
- sale de su búsqueda y sus listados;
- quien lo tiene en favoritos o en una receta suya lo sigue viendo y usando tal cual;
- se puede quitar de favoritos, pero no añadirlo.

A diferencia de archivar, **se puede volver a publicar**, con la misma comprobación de `409`, y el propietario lo sigue viendo y editando con normalidad. Los datos del alimento siguen siendo visibles dentro de las recetas publicadas que lo contienen.

**Publicar una receta** (decisión 2026-11-05; sustituye al popup que publicaba los ingredientes, de la decisión 2026-09-24).
- Hasta la fase 2 la interfaz no publica ni despublica recetas: ninguna ruta escribe `recipe.is_published`. La columna y las recetas ya publicadas se conservan, y se siguen viendo, usando y copiando.
- En la fase 2, un ingrediente personal seguirá sin publicar y solo será visible dentro de esa receta, con un aviso antes de publicar. Así no llena la búsqueda pública. Queda por decidir qué ocurre con él al copiar la receta (`audit/deuda_pendiente.md`).
- Quien ve una receta publicada ve sus ingredientes.

### 11.5 Unicidad y soft-delete

Toda restricción `UNIQUE` sobre una entidad archivable debe implementarse como índice único parcial:

```sql
CREATE UNIQUE INDEX uq_entity_active_name
ON entity (normalized_name)
WHERE deleted_at IS NULL;
```

Así, una fila archivada no bloquea la creación de una fila activa equivalente. Esta regla se aplica a unicidad simple, compuesta y normalizada por expresiones.

La condición de unicidad debe coincidir con la normalización de Python. Una comprobación previa puede mejorar el mensaje, pero nunca sustituye la constraint ni `ON CONFLICT`.

### 11.6 Constraints de integridad

Las reglas importantes deben reforzarse en PostgreSQL:

- rangos numéricos;
- valores cerrados;
- cantidades positivas;
- relaciones obligatorias;
- exactamente una alternativa no nula;
- coherencia entre columnas;
- unicidad;
- estados válidos.

Los constraints nuevos tienen nombres explícitos y siguen estos patrones:

- `ck_<tabla>_<regla>`;
- `uq_<tabla>_<columnas>`;
- `fk_<tabla>_<columna>_<tabla_referenciada>`;
- `trg_<tabla>_<evento>`.

Ejemplo correcto:

```text
fk_recipe_users_id_users
```

Un constraint debe coincidir con la validación Python.

### 11.7 Índices

Los índices se crean para consultas y relaciones reales:

- las FKs utilizadas en joins frecuentes deben revisarse para indexación;
- los filtros por propietario deben tener índices adecuados;
- los listados activos pueden usar índices parciales;
- los índices de expresión deben coincidir con la normalización de duplicados;
- no se crean índices duplicados sin justificarlo;
- después de una migración se revisan las queries críticas.

Los índices deben seguir `idx_<tabla>_<columnas>` o `uq_<tabla>_<columnas>` y documentar qué consulta soportan cuando no sea evidente.

**Búsqueda difusa** (`_build_fuzzy_search`, decisión 2026-10-09). En PostgreSQL, un `OR` solo usa índices si todas sus ramas pueden usarlos, así que cada rama se escribe sobre una expresión indexada:
- subcadena: `lower(col) ILIKE '%texto%'`;
- similitud trigram: `lower(col) % 'texto'`. No se usa `similarity(...) >= x`, porque no puede usar índice. El umbral es `TRGM_SIMILARITY_THRESHOLD`, que el helper fija en la sesión (`pg_trgm.similarity_threshold`);
- forma colapsada, con las letras repetidas reducidas a una ("coffee" → "cofe"): `fuzzy_compact_sql(col) ILIKE '%texto%'`.

Cada columna buscada tiene dos índices GIN trigram: `idx_<tabla>_<columna>_trgm` sobre `lower(col)` e `idx_<tabla>_<columna>_compact_trgm` sobre `fuzzy_compact_sql(col)`. La expresión del índice y la de la consulta salen de la misma función. La columna se pasa sin envolver: un `COALESCE` o cualquier otra función rompe la coincidencia con el índice. Si la búsqueda se hace sobre una tabla relacionada, sus ids se resuelven aparte, con `= ANY(ARRAY(SELECT ...))` y no con `IN (...)`, porque solo así el `OR` puede combinarse con los demás índices (marca de `catalog`).

**Texto sin acentos** (2026-11-05). `catalog` se busca por `search_name`, una columna generada con el nombre en minúsculas y sin acentos, y el término se normaliza igual, así que "limon" encuentra "Limón". El mapa de caracteres vive en `domain/search_text.py`, que da tanto la expresión SQL de la columna como la normalización del término. No es el antiguo `catalog.slug`, eliminado el 2026-09-25: aquel era un dato aplicado a mano y sin uso, y este lo calcula PostgreSQL y lo usa la búsqueda. `recipe` hace lo mismo desde el 2026-11-05. `tags` y el buscador del pop-up de rescate también ignoran mayúsculas y acentos desde el 2026-11-08, con la expresión de `search_text_sql` sobre la columna, sin columna generada, y tratan `%` y `_` como caracteres (`_escape_like`). Las demás tablas siguen buscando por su columna original.

**Búsqueda de recetas** (2026-11-05). Por `recipe.search_name`, igual que `catalog`, o por el nombre de un ingrediente, con `= ANY(ARRAY(SELECT ...))`: `catalog.search_name` y `manual_intake.name`. Solo filtra recetas que el usuario ya puede ver, así que no revela nada nuevo. Una receta encontrada por un ingrediente queda detrás en la relevancia, que mira solo el nombre. Se puede filtrar por uno o varios tipos de comida, separados por comas en `meal_type`, cada uno validado con `parse_enum`. Una receta aparece si alguno coincide con su tipo principal o con los adicionales. Las favoritas van primero y no hay orden por uso, porque lo consumido no referencia la receta.

**Excepción: `off_product` y `ciqual_food`** (2026-11-05). Las dos tablas comparten `_search_reference_foods` (`queries/crud.py`), con los mismos criterios, y no usan `_build_fuzzy_search`, porque compara el término entero y "hacendado gazpacho" devolvía cualquier producto de Hacendado. Cada palabra debe aparecer en `search_text`, sin acentos: nombre y marca en `off_product`, y nombre en español e inglés en `ciqual_food`. Se ordena primero por los que empiezan por la primera palabra, después por los que tienen una palabra que empieza por ella y, por último, por el desempate de cada tabla: escaneos, nombre y código en `off_product`; crudos, nombre más corto y código en `ciqual_food`, que no tiene escaneos. Solo si ninguna fila de la tabla contiene todas las palabras, aunque ya se le ofrezcan al usuario por otra vía, se busca por similitud, para tolerar erratas, con el mismo desempate. Así todas las páginas de una búsqueda siguen el mismo modo y no salen parecidos de algo que el usuario ya tiene. Cada tabla tiene un único índice GIN trigram sobre `search_text`: `idx_<tabla>_search_text_trgm`.

### 11.8 Claves foráneas

Toda FK documenta su relación y su política de borrado:

- `RESTRICT`: impide borrar datos con dependencias relevantes;
- `CASCADE`: elimina dependencias sin significado independiente;
- `SET NULL`: conserva el registro y elimina una referencia opcional;
- `NO ACTION`: solo se usa con comportamiento diferido deliberadamente elegido.

La política se decide por ciclo de vida, no por comodidad. Para datos históricos o clínicos se prioriza conservar información mediante `RESTRICT` o `SET NULL`; `CASCADE` requiere justificar qué histórico destruye.

### 11.9 SQL seguro e integridad declarativa

- Todo valor dinámico viaja como parámetro; nunca se interpola con f-strings ni concatenación.
- Los nombres dinámicos de tabla o columna usan `psycopg.sql.Identifier` junto con una whitelist central definida en la sección 4.6.
- Los updates dinámicos usan `_build_update_query()` o el helper central que lo sustituya.
- Las queries de lectura con filtros opcionales reutilizan helpers comunes.
- Los listados tienen orden estable, incluyendo el ID como desempate.
- Los límites y offsets se normalizan en un helper común.

Las constraints e índices son parte del contrato de persistencia y deben existir en la base de datos junto con las comprobaciones correspondientes en Python. La clasificación de whitelists internas como enumeraciones técnicas se define en la sección 4.6.

### 11.10 Auditoría de cambios

La auditoría de cambios conserva la historia de modificaciones de datos; no es el logging técnico de la aplicación.

Las tablas o campos que requieran trazabilidad deben especificar:

- entidad y operación;
- actor;
- timestamp UTC;
- motivo si aplica;
- valores anterior y nuevo si se necesita reconstrucción;
- política de retención.

Para datos clínicos, históricos o que alimenten modelos, se debe distinguir entre valor original, valor corregido e información calculada. La auditoría debe incluir `request_id` cuando exista, siguiendo `error_conventions.md`.

La auditoría puede implementarse mediante tabla histórica, trigger o servicio centralizado. La estrategia elegida debe ser única por caso y debe documentar si cubre escrituras realizadas fuera de la aplicación.

**`insulin_injections`** (decisión del usuario del 2026-11-17, auditoría general H-10). Historial simple por trigger:

- Entidad y operación: cada `UPDATE` que cambia algo más que `updated_at` y cada `DELETE` de `insulin_injections` guardan la fila **anterior** entera (`old_row`, JSONB) en `insulin_injection_history`, con `operation` (`update` o `delete`), el id de la inyección (sin FK, porque sobrevive al borrado) y su usuario. El valor nuevo es la fila actual o la entrada siguiente.
- Actor: `changed_by_role`, el rol de base de datos de la sesión: el de la app o el de quien cambió algo a mano. Con un solo usuario, el usuario de la app es el dueño de la fila. No guarda `request_id`: el trigger no lo conoce.
- Timestamp: `changed_at`, UTC.
- Cubre las escrituras hechas fuera de la app: lo escribe el trigger `trg_insulin_injections_history` (`database/bootstrap/insulin.py`), con una función `SECURITY DEFINER` y `search_path` fijo. El rol de la app solo puede leer la tabla.
- Retención: sin límite durante el TFG; se decide con la política de retención de la fase 2.

### 11.11 Borrado físico

El borrado físico solo se permite cuando la entidad está declarada como no archivable y no destruye información histórica necesaria.

Antes de utilizar `DELETE` se revisan FKs, cascadas, favoritos, etiquetas, porciones, snapshots y auditoría. No se utiliza el borrado físico para resolver conflictos de unicidad ni para ocultar un error de ownership.

## 12. Migraciones y evolución del esquema

El esquema debe evolucionar de forma explícita, idempotente y verificable. Un cambio de esquema incluye también los datos, queries, dataclasses, mappers y endpoints que dependan de él.

### 12.1 Fuentes y responsabilidades

- `schema.py` representa la definición declarativa esperada para instalaciones nuevas.
- `db_init.py` puede mantener bootstrap y migraciones pragmáticas durante el TFG. Desde el 2026-11-17 (auditoría general H-11) solo orquesta: crea las tablas de `schema.py`, llama a los pasos `_ensure_*` en su orden y concede los privilegios del rol de la app. Los pasos viven en `database/bootstrap/`, un módulo por área (`users`, `foods`, `meals`, `insulin`, `assistant`) más `helpers` con las consultas al catálogo y los helpers idempotentes.
- Cada migración debe tener una finalidad identificable y no mezclar cambios funcionales no relacionados.
- Un cambio aplicado manualmente a PostgreSQL debe reflejarse en `schema.py` y en el bootstrap/migración.
- La base de datos real debe poder compararse con la definición esperada.
- La migración no se considera completa hasta que el código que la consume también esté actualizado.

Mientras no exista un sistema de migraciones versionadas independiente, las funciones de `database/bootstrap/` deben seguir el patrón `_ensure_<feature>_schema` y ser idempotentes. Si el proyecto requiere despliegues con historial formal, se introducirá una tabla de versiones o herramienta de migraciones como decisión separada.

### 12.2 Idempotencia

Una migración idempotente puede ejecutarse más de una vez sin duplicar objetos, perder datos ni producir un estado diferente.

- Usar `IF NOT EXISTS` o comprobaciones equivalentes cuando sea seguro.
- Comprobar la definición existente antes de modificarla.
- No asumir que la ausencia de una tabla implica que no existen datos relacionados.
- No crear índices duplicados con nombres alternativos para ocultar una migración incompleta.
- No tratar un error de “ya existe” como éxito si la definición puede ser incorrecta.
- Si una migración detecta una definición incompatible, debe fallar y exigir una decisión explícita.

### 12.3 Procedimiento obligatorio

Antes de ejecutar un cambio de esquema:

1. Definir la decisión de modelo, ciclo de vida y compatibilidad.
2. Identificar tablas, columnas, FKs, índices, constraints y triggers afectados.
3. Identificar queries, mappers, dataclasses, endpoints y componentes afectados.
4. Definir cómo se conservan, convierten o eliminan los datos existentes.
5. Definir el comportamiento para `NULL`, valores antiguos e índices únicos.
6. Preparar una migración idempotente.
7. Actualizar `schema.py` y el bootstrap/mecanismo de migración.
8. Actualizar código dependiente.
9. Verificar esquema, constraints, índices y muestras de datos antes y después.
10. Verificar que la aplicación puede arrancar y ejecutar las operaciones afectadas.

### 12.4 Datos y migraciones destructivas

- Una migración destructiva requiere decisión explícita y estrategia de recuperación.
- No eliminar una columna antes de migrar sus consumidores.
- No borrar filas para hacer que una constraint nueva “entre” sin documentar qué se pierde.
- Las conversiones de tipo deben definir la expresión `USING`, precisión, redondeo y tratamiento de valores inválidos.
- Los cambios `REAL` a `NUMERIC` y `TIMESTAMP` a `TIMESTAMPTZ` siguen además la sección 10.5.
- Los datos clínicos, históricos o importados deben conservar su trazabilidad cuando el cambio lo requiera.

### 12.5 Fallos y transacciones de migración

- Las migraciones se ejecutan dentro de la transacción que corresponda al bootstrap.
- Un savepoint solo puede tolerar un fallo si se demuestra que continuar es seguro.
- Una migración obligatoria fallida aborta el arranque o deja el sistema marcado como no actualizado.
- No imprimir un warning y continuar como si el esquema fuese correcto.
- El resultado final debe ser inequívoco: aplicada, omitida de forma segura y documentada, o abortada.
- Las operaciones que PostgreSQL no permita ejecutar de forma transaccional deben documentar su estrategia específica.

### 12.6 Identidad de conexión para bootstrap y migraciones

El bootstrap de esquema (`db_init.py`) ejecuta sentencias DDL: `CREATE TABLE`, `ALTER TABLE`, `ADD CONSTRAINT`, `CREATE INDEX`. Estas operaciones requieren privilegios de propietario sobre el objeto, distintos y más amplios que los privilegios DML (`SELECT`/`INSERT`/`UPDATE`/`DELETE`) que necesita el runtime de la aplicación.

Por eso el bootstrap y el runtime de la aplicación no comparten identidad de conexión:

- `init_db()` se conecta con una identidad de migraciones, propietaria de los objetos de esquema (`MIGRATIONS_DATABASE_URL` o el nombre equivalente que defina `config.py`). Esta identidad no se usa desde `routes/`, `services/` ni `database/queries/`.
- El resto de la aplicación —rutas, servicios, CRUD— se conecta con `DATABASE_URL`, una identidad de mínimo privilegio sin permisos de DDL. Esta identidad nunca debe poder modificar esquema ni constraints, ni siquiera durante el arranque.
- `get_connection()` (o el helper equivalente) no decide qué identidad usar según el contexto de llamada; el bootstrap usa explícitamente su propio helper de conexión de migraciones, distinto del que usan rutas, servicios y CRUD.
- Ambas variables se validan al arrancar según la sección 8.1. Si la identidad de migraciones falta y el bootstrap está activado, el arranque falla con severidad `CRITICAL`, no se omite en silencio.
- Conceder a la identidad de runtime privilegios de propietario o equivalentes a DDL, aunque sea temporalmente, deshace la separación de privilegios y no se considera una solución válida a un fallo de bootstrap.

Un fallo del bootstrap por permisos (`must be owner of table ...`) es una señal de que se ha usado la identidad equivocada, no un problema de la tabla afectada. No se corrige ampliando los privilegios del runtime; se corrige asegurando que `init_db()` use la identidad de migraciones.

Antes de dar por cerrada una tabla en el ciclo de auditoría (sección 13), debe verificarse contra la base de datos real —no solo contra `schema.py`— que el bootstrap se ejecutó efectivamente con la identidad correcta y que el esquema físico coincide con la definición esperada. Un cambio de esquema fusionado en el código y documentado como decisión no se considera aplicado hasta que esa verificación directa contra PostgreSQL lo confirme.

### 12.7 Datos preexistentes ante una regla nueva

Una migración que añade una columna, un `CHECK` o un contrato nuevo (p. ej. "si `insulin_dose` es `TRUE` debe existir una inyección asociada") no puede asumir que las filas ya existentes lo cumplen. Antes de cerrar una tabla se debe comprobar contra la base real cuántas filas violan la regla nueva.

- El criterio por defecto es **no tocar los datos existentes**: se añaden las columnas nuevas con el backfill técnico estrictamente necesario para que la migración sea válida (p. ej. rellenar `created_at` desde una columna de evento ya existente), pero no se corrigen, marcan ni completan datos para que cumplan una regla de negocio nueva que no existía cuando se escribieron.
- Backfillear, marcar como inconsistente o borrar datos preexistentes que incumplen la regla nueva es una decisión de producto explícita, no una consecuencia automática de la migración. Se documenta en `conventions/decisions.md` solo si el usuario decide desviarse del criterio por defecto.
- Cualquier análisis, estadística o modelo que lea esa tabla debe considerar que puede haber filas anteriores a la regla nueva que no la cumplen.
- Esto no exime de aplicar la regla a los datos nuevos desde el momento en que la migración se cierra.

Aplicado sin excepción (criterio por defecto, sin entrada en `decisions.md`) en `intake_event` (hallazgo 17 de `audit/audit_intake_event.md`: 40 filas `consumed` con `insulin_dose = TRUE` sin inyección asociada, 48 de 51 sin métricas de confianza) e `insulin_injections` (9 de 9 filas con `intake_event_id IS NULL`), ambos verificados contra la base real el 2026-09-09.

## 13. Procedimiento obligatorio de auditoría por tabla

Para cada tabla se revisará siempre en este orden:

1. Nombre de tabla, columnas de usuario, timestamps y soft-delete.
2. Dataclasses de lectura y payloads de escritura.
3. Enums y constantes de dominio usados por la tabla.
4. Constraints, índices, unicidad parcial y políticas de FK.
5. Funciones `create`, `get`, `list`, `update`, `archive/delete` y sus contratos.
6. Filtros de propietario, visibilidad y registros archivados dentro de SQL.
7. Uso de parámetros SQL, composición dinámica y mappers.
8. Control de conexiones y transacciones simples y compuestas.
9. Endpoints consumidores, autenticación, códigos HTTP y respuestas HTMX.
10. Formularios, validación cliente/servidor y mensajes de usuario.
11. Concurrencia, idempotencia y conflictos de unicidad.
12. Ciclo de vida declarado: archivable, no archivable, histórico o dependiente.
13. Política `ON DELETE`, impacto sobre históricos y posibilidad de borrado físico.
14. Auditoría requerida, actor, timestamps, valores originales y `request_id`.
15. Coincidencia entre `schema.py`, migraciones/bootstrap y esquema real.

Cada hallazgo se clasifica como una de estas categorías:

- inconsistencia de convención;
- bug funcional o de seguridad;
- decisión pendiente de producto o modelo;
- deuda técnica que puede aplicarse solo a código nuevo.

No se refactoriza una tabla hasta decidir la convención aplicable y el alcance de migración. Las correcciones deben mantener una única fuente de verdad y actualizar código, esquema y documentación cuando corresponda.

Si una tabla revela la necesidad de un patrón que todavía no existe en ningún punto del proyecto (por ejemplo enums centrales, capa `services/`, versionado optimista o adapters de servicios externos), el hallazgo se clasifica como "decisión pendiente de producto o modelo" o "deuda técnica" y se documenta, pero esa infraestructura nueva no se construye dentro de la auditoría de esa tabla salvo que el usuario lo pida explícitamente para ese caso. El objetivo de cada auditoría es dejar la tabla coherente y correcta, no adelantar arquitectura que ninguna otra tabla necesita todavía.
