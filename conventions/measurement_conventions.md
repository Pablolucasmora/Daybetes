# Convenciones de datos y unidades - DayBetes

Este documento define cómo se recogen, convierten, almacenan, calculan y muestran las cantidades y mediciones de DayBetes.

Su objetivo es que los datos recogidos durante la fase personal puedan compararse y analizarse posteriormente sin confundir unidades, precisión, valores desconocidos o datos estimados.

Este documento complementa `conventions/code_conventions.md`:

- `code_conventions.md` define cómo se construye el software.
- Este documento define qué significa cada dato y cómo se representa.

La unidad almacenada debe ser única para cada concepto, aunque la interfaz permita al usuario introducir o visualizar otra unidad.

## 1. Principios generales

- Cada campo cuantitativo tiene una unidad canónica documentada.
- La conversión a la unidad canónica ocurre antes de guardar el dato.
- Los cálculos internos utilizan las unidades canónicas, nunca unidades de presentación.
- La interfaz puede mostrar una unidad alternativa, pero no cambia la unidad almacenada.
- Toda conversión usa un helper central y una constante documentada.
- No se repiten fórmulas de conversión en componentes, rutas y JavaScript.
- El valor original introducido por el usuario no se sobreescribe cuando sea necesario conservarlo para trazabilidad.
- Todo valor debe distinguir entre medido, estimado, calculado, importado y desconocido cuando esa diferencia afecte al análisis.
- Los redondeos se realizan en un punto definido y no accidentalmente en cada capa.
- Las unidades forman parte del contrato del campo, no son únicamente una etiqueta visual.

## 2. Tipos de valor

Cada medición o cantidad puede tener estos estados:

- **Valor válido**: existe una cantidad interpretada en la unidad canónica.
- **Cero**: se conoce que la cantidad es exactamente cero.
- **Desconocido (`NULL`)**: no se conoce o no se ha registrado.
- **No aplicable**: el concepto no corresponde a ese registro.
- **Estimado**: existe un valor, pero no se ha medido directamente.
- **Calculado**: el valor ha sido derivado por DayBetes.
- **Importado**: procede de una fuente externa.
- **Borrado explícito (`CLEAR`)**: se ha solicitado eliminar un valor previamente almacenado.

No se debe utilizar `0` para representar “desconocido”, ni `NULL` para representar automáticamente “cero”.

Cuando `NULL` y “no aplicable” deban distinguirse para el análisis, se añadirá un campo de estado o de disponibilidad. No se inventarán valores numéricos especiales como `-1`, `9999` o `0.0` para representar ausencia.

## 3. Precisión y redondeo

Cada campo cuantitativo debe definir:

- precisión de entrada;
- precisión de almacenamiento;
- precisión de cálculo;
- precisión de presentación;
- regla de redondeo;
    - tolerancia permitida en comparaciones.

La interfaz puede mostrar menos decimales que los almacenados. La presentación no debe alterar el valor usado en cálculos posteriores.

Reglas generales:

- No redondear cada ingrediente antes de calcular el total salvo que el dominio lo exija.
- Calcular primero con la máxima precisión disponible y redondear el resultado final.
- No comparar valores de coma flotante mediante igualdad exacta.
- Usar una tolerancia explícita en comparaciones de `REAL`/`float`.
- Usar `NUMERIC`/`Decimal` para campos que participen directamente en dosis, snapshots clínicos o decisiones terapéuticas.
- Mantener `REAL` temporalmente para los campos nutricionales existentes que solo se utilicen en registro o análisis exploratorio.

## 4. Masa y cantidades de alimentos

### 4.1 Unidad canónica

La unidad canónica de masa para alimentos es el **gramo (`g`)**.

Se aplica a:

- `portion_detail.amount`;
- `manual_intake.default_portion` (antes `amount_g`; decisión 2026-10-09, §5.4);
- `ingested_amount`;
- cantidades disponibles en nevera;
- peso de tuppers;
- cantidades de porciones;
- cantidades restantes.

Los nombres de campos que representen masa deben terminar preferiblemente en `_g` cuando la unidad no sea obvia.

`portion_detail.amount` es una excepción consciente a esa preferencia (decisión 2026-09-18): la columna sirve a los tres destinos de la tabla (`intake_event`, `recipe`, `fridge`) y su unidad no es ambigua, porque es la canónica de esta sección y está fijada en §4.4.

`total_amount` (suma de `amount` de las porciones de un evento) no es una columna almacenada: se calcula en vivo, en cualquier estado del evento, cuando haga falta (decisión 2026-09-10, ver §4.4 y §6.9).

### 4.2 Unidades de entrada permitidas

La interfaz puede admitir:

- gramos (`g`);
- porciones (`portion`);
- porcentaje (`%`) cuando se aplique sobre una cantidad total;
- libras (`lb`);
- onzas (`oz`).

Todas se convierten a gramos antes de persistir.

Conversiones:

```text
1 lb = 453.59237 g
1 oz = 28.349523125 g
```

Las constantes deben definirse en un único helper. No redondear la conversión intermedia a un número entero.

### 4.3 Porciones

Una porción no es una unidad física universal. Su equivalencia depende del alimento.

Si un alimento tiene `default_portion = 120 g`:

```text
1 portion = 120 g
2 portions = 240 g
```

La equivalencia debe obtenerse del registro del alimento, nunca de una constante global.

No almacenar “1 porción” como si fuera `1 g`. El valor persistido siempre debe ser la masa convertida.

### 4.4 Cantidad de una porción, cantidad servida y cantidad ingerida

`portion_detail` tiene **una sola columna de cantidad: `amount`** (decisión 2026-09-18, que sustituye el criterio de dos columnas vigente hasta entonces). Es la cantidad de ese ingrediente en su destino, sea un evento, una receta o un tupper de nevera, y por eso el nombre no menciona el plato.

- `amount` (`portion_detail`): cantidad servida o puesta en el plato **mientras el evento está `planned`**. En el instante de `confirm` (transición `planned -> consumed`), se sobrescribe **una única vez** por la cantidad realmente consumida de ese ingrediente (ver fórmula abajo). Desde ese momento, para un evento `consumed`, `amount` deja de significar "lo servido" y pasa a significar "lo consumido". Las porciones de un evento confirmado siguen siendo editables (§6.9.3); lo que esa edición obliga a recalcular está descrito allí.
- **cantidad cocinada**: no es una columna. Es un campo del formulario (`total_amount_g`) que solo existe en el instante de emplatar, para calcular el sobrante que se guarda en `fridge`. `portion_detail` nunca la persiste (decisión 2026-09-18).
- `total_amount`: suma de `amount` de las porciones de un evento, calculada siempre en vivo (§4.1), nunca almacenada. Antes de confirmar es la cantidad servida total. El total de una tanda es la misma suma sobre sus porciones; en el instante de confirmar es el denominador usado para interpretar `ingested_value` de esa tanda cuando se introduce en gramos.
- `ingested_amount` (`intake_event`): único campo persistido a nivel de evento con el total realmente consumido. Es un snapshot (§6.9) calculado en el propio `confirm` como la suma, tanda a tanda, de `total de la tanda * fracción de la tanda`.
- `fracción`: número en `(0, 10]` que representa la proporción **de una tanda** que se ha consumido. **Pasa de 1 cuando se repite un plato**, hasta el 1000 % (decisión del usuario del 2026-12-13, holgado a propósito; antes, `(0, 1]`): lo servido sigue siendo `amount / eaten_fraction`, la ración con la que se decidió la dosis, y lo comido, `amount * fracción`. Ni una porción ni la comida pueden pasar de 100000 g al multiplicarse (§6.9.2): si pasa, `422`. Desde el 2026-11-17 se guarda al confirmar en `intake_plate.eaten_fraction` (`study_conventions.md` §6.3), así que lo servido de una tanda confirmada se recupera como `amount / eaten_fraction` (**por tanda** desde la decisión 2026-11-07: de una se puede dejar un 25 % y de otra comérsela entera). Se obtiene de los campos `ingested_value`/`ingested_unit` de esa tanda en el formulario de confirmación: si `ingested_unit = "%"`, `fracción = ingested_value / 100`; si es gramos, `fracción = ingested_value_g / total de la tanda`. Si el usuario no rellena `ingested_value`, `fracción = 1.0` (se asume que se ha comido toda la tanda). La interfaz ofrece % por defecto. Una tanda que el formulario no menciona se ha comido entera; una que no es de esa comida, o repetida, es `422`. Un valor fuera de `(0, 1]` se rechaza como `validation_error` (`422`), no se recorta silenciosamente. **`0` no es un valor admisible** (decisión 2026-09-22): si no se ha comido nada del evento, el evento se borra, no se confirma.
- cantidad sobrante por ingrediente: `amount_original - amount_final` (equivalente a `amount_original * (1 - fracción de su tanda)`). Se calcula en el propio instante de `confirm`, antes de sobrescribir la fila; después se puede reconstruir con `intake_plate.eaten_fraction`, salvo en las comidas confirmadas antes del 2026-11-17, que no la guardaron. Si el usuario lo pide en el pop-up de sobras, se guarda en tuppers nuevos en esa misma transacción (§4.8.5); si no, se pierde.

Excepción documentada a la regla general de §1 ("el valor original introducido por el usuario no se sobreescribe cuando sea necesario conservarlo para trazabilidad"): esta sobreescritura de `amount` en `confirm` es la única excepción admitida, limitada a esta tabla y a esta transición de estado (decisión 2026-09-10). Ningún otro campo ni tabla puede apoyarse en este precedente sin una decisión propia.

Reglas:

```text
0 < amount <= 100000        # cota de cordura superior, la misma de §6.9.2
amount finito               # NaN e Infinity se rechazan con 422 y con CHECK
0 < fracción de cada tanda <= 10   # más de 1: un plato repetido (2026-12-13)
ingested_amount = Σ (total de la tanda * fracción de la tanda), en el instante de confirmar
```

La cota inferior es **`> 0`** (decisión 2026-09-22): una porción de cantidad `0` no describe
nada. Si un ingrediente o una tanda no se ha consumido, se borra —el borrado tiene ruta propia
desde esa misma decisión—, no se deja a cero. Constraint:
`ck_portion_detail_amount_range CHECK (amount > 0 AND amount <= 100000)`.

### 4.5 Offset de una porción respecto al evento (decisión 2026-09-18)

`portion_detail.offset_minutes` es el momento en que ese ingrediente se consume menos el `meal_time` del evento, en minutos, **guardado como entero literal** y fijado al crear la porción. Es positivo si el ingrediente se come después de `meal_time` y negativo si se come antes.

- **No se recalcula nunca** cuando cambia el `meal_time` del evento, salvo en una porción con hora exacta (§4.5.1). El offset es un dato propio de la porción, no una función del `meal_time`: el análisis obtiene la hora real sumándolo al `meal_time` vigente en ese momento (`meal_time + offset_minutes`), de modo que si la hora del evento cambia, el resultado se mueve con ella. Hasta el 2026-10-25 este párrafo decía "restándolo", con el signo contrario al del código (`routes/food_routes.py`, `_event_auto_offset_minutes`).
- Admite valores negativos y positivos. Rango: `-300 <= offset_minutes <= 300`, con `CHECK`. Es una cota de cordura para que un valor corrupto no pase por plausible, no una frontera de negocio.
- **Admite `NULL`, que significa desconocido** (decisión 2026-11-05). El análisis no lo trata como `0`. El usuario puede vaciar en el carrito el offset de una tanda o de un ingrediente, y `Apply all` con el campo vacío vacía los de toda la tanda.
- **Offset automático fuera de rango** (decisión 2026-11-05). Si la diferencia entre `meal_time` y el instante de añadir queda fuera de `-300..300`, en cualquiera de los dos sentidos, la tanda nace con `NULL`, sin recortarlo ni rechazar la petición: no se sabe cuándo se come, y `±300` sería un dato inventado. Se calcula en un solo sitio, `auto_offset_minutes` (`domain/intake_plate.py`). Dentro del rango se sigue guardando, también si es negativo, como una comida planificada para más tarde.
- El valor de cada porción **se hereda de la tanda** a la que se añade (§4.6.2), pero una vez escrito es independiente de ella: `intake_plate.offset_minutes` es una plantilla, no un dato clínico.

#### 4.5.1 Hora exacta (decisión del usuario del 2026-11-15)

El caso que lo motiva: un aperitivo a las 13:30 antes de una comida cuya hora todavía no se sabe. En minutos no se puede escribir, porque depende de un `meal_time` desconocido, y cuando se sabe ya no se recuerda la hora del aperitivo.

- El offset de una tanda o de un ingrediente se escribe **en minutos o como hora exacta**, y el usuario alterna entre las dos formas en la cabecera de la tanda y en el pop-up `Adjust` del ingrediente (`frontend_conventions.md` §7).
- La hora se guarda en `eaten_at` (`TIMESTAMPTZ`, `NULL` = el offset se escribió en minutos), en `portion_detail` y como plantilla en `intake_plate`. Solo existe en porciones de una comida, como el offset.
- Con hora, `offset_minutes` se guarda **también**, calculado como `eaten_at − meal_time` en minutos enteros, con `meal_time` truncado al minuto (la hora se escribe sin segundos) y redondeo hacia abajo, como `auto_offset_minutes`. El análisis sigue leyendo solo `offset_minutes` (§4.6.2).
- **Excepción a "no se recalcula nunca":** cuando cambia el `meal_time` de la comida, cada porción y tanda con hora conserva su hora local (`HH:MM`), se vuelve a situar en el día más cercano al nuevo `meal_time` (regla de abajo) y su offset se recalcula. Así, el aperitivo de las 13:30 sigue a las 13:30 si la comida pasa de las 00:44 a las 14:00, en vez de quedarse en el día anterior. La hora es el dato; el entero se deriva de ella. Las porciones sin hora no cambian.
- **Fuera de rango:** si la diferencia queda fuera de `-300..300`, `offset_minutes` es `NULL` y la hora se conserva. Si después cambia `meal_time` y entra en el rango, el offset se rellena.
- La hora se escribe como `HH:MM` en la zona de la comida (`timezone_at_event`) y se resuelve al instante con esa hora **más cercano a `meal_time`** (el mismo día, el anterior o el siguiente), para que una cena a las 00:30 y un aperitivo a las 23:45 queden en días distintos.
- **Alternar:** pasar a minutos borra la hora y deja el entero vigente, que vuelve a ser literal. Pasar a hora propone `meal_time + offset_minutes` como hora inicial y la guarda; sin offset, el campo empieza vacío.
- **Herencia y `Apply all`:** una porción nueva hereda la hora de su tanda junto con el offset, y `Apply all` escribe los dos en todas las porciones de la tanda. Una porción que nace de otra (la nevera, §4.6.4) copia los dos.

### 4.6 Tandas (platos) dentro de un evento (decisión 2026-09-19)

Un `intake_event` es **una sola unidad glucémica**: un tipo de comida, un `meal_time`, normalmente un bolo. Cuando esa comida se come en varios momentos —primer plato, segundo, postre media hora después— **no se parte en varios eventos**: se subdivide en **tandas** (platos) dentro del mismo evento, para que todos los offsets sigan midiéndose contra el mismo `meal_time`.

#### 4.6.1 Modelo

```text
intake_plate
  id
  intake_event_id  -> intake_event  ON DELETE CASCADE
  name             VARCHAR(255)   -- NULL = nombre derivado (4.6.3)
  offset_minutes   INTEGER        -- plantilla heredada por las filas nuevas (4.6.2)
  eaten_at         TIMESTAMPTZ    -- plantilla de hora exacta; NULL = offset en minutos (4.5.1)
  ended_at         TIMESTAMPTZ    -- fin de la tanda; NULL = no registrado (study_conventions.md 6.3)
  created_at / updated_at

portion_detail
  plate_id         -> intake_plate  ON DELETE RESTRICT
                      NOT NULL cuando intake_event_id NOT NULL
                      NULL para los destinos fridge y recipe
```

Una tanda pertenece a un evento y solo existe dentro de él. Un evento sin alimentos no tiene ninguna tanda: la primera se crea implícitamente al añadir el primer alimento.

La tabla **no tiene columna de posición**. El orden de las tandas dentro de un evento es `ORDER BY offset_minutes NULLS LAST, id`: la de offset menor primero, y a igualdad de offset la creada antes. El orden es por tanto **cronológico real y derivado del dato**, no una etiqueta manual que pueda contradecirlo; reordenar las tandas se hace cambiando el offset, no arrastrándolas.

#### 4.6.2 Qué offset es el válido

`portion_detail.offset_minutes` (§4.5) sigue siendo **el único valor autoritativo**: es el que describe cuándo se comió ese alimento concreto y el que usa el análisis. Conserva la semántica de la decisión del 2026-09-18 — entero literal, fijado al insertar, nunca recalculado, rango `-300..300` —, salvo en las porciones con hora exacta, donde se deriva de ella (§4.5.1).

`intake_plate.offset_minutes` **no es un dato clínico**, es una plantilla:

- Al insertar una porción en una tanda, la porción **hereda** el offset de la tanda. Ese es el mecanismo que elimina la fricción original: se fija el offset una vez por tanda y los ingredientes entran ya con el valor correcto, en vez de corregirlos uno a uno.
- Después de heredarlo, **fila y tanda son independientes**. Editar el offset de una porción concreta no toca la tanda (caso legítimo: un ingrediente del plato comido antes o después que el resto), y editar el offset de la tanda **no** reescribe sus filas.
- La propagación a las filas existentes es una acción **explícita** del usuario (`Apply all`, `frontend_conventions.md` §7): fija el offset de la tanda y lo escribe en todas sus porciones.
- Si se borrase `intake_plate.offset_minutes`, no se perdería ningún dato del estudio, solo la comodidad. Esa es la prueba de que no es un dato de la comida.

La tanda creada implícitamente con el primer alimento nace con el offset autocalculado de ese alimento (diferencia entre `meal_time` y el instante de añadirlo, §4.5), o con `NULL` si queda fuera de rango. Sus porciones lo heredan igual.

#### 4.6.3 Nombre de la tanda

`name` nulo significa **nombre derivado**, calculado en el render a partir de los ingredientes de la tanda por orden de inserción:

| Ingredientes en la tanda | Nombre mostrado |
|---|---|
| 0 | `Empty plate` |
| 1 | la primera palabra de su nombre (`Arroz`) |
| 2 o más | la primera palabra de los dos primeros, separadas por coma (`Arroz, Pechuga`) |

Se toma la **primera palabra** de cada nombre, no el nombre completo: `Arroz basmati Hacendado` aporta `Arroz`. Sin la puntuación que la cierre (2026-12-12): los nombres de Ciqual llevan comas, y `Plátano, pulpa, cruda` aporta `Plátano`, no `Plátano,`. El objetivo es un título corto y reconocible al releer el histórico, que es también la razón de preferir esto a un ordinal puro (`First`, `Second`): describe qué se comió, no en qué posición estaba.

Por el mismo motivo, la tanda vacía **no se llama `First`** (corrige la primera redacción de esta sección, 2026-09-19): una tanda sin ingredientes puede ser la segunda o la tercera del evento, así que un ordinal sería falso. `Empty plate` describe lo único que se sabe de ella.

El único literal del nombre derivado —el de la tanda vacía— va **en inglés**, como el resto de la interfaz (`frontend_conventions.md` §7.12). Los otros dos casos no son literales: salen del nombre del alimento, en el idioma en que se guardó.

El nombre derivado **no se guarda** y se recalcula solo: cambia al añadir, borrar o mover ingredientes. En cuanto el usuario escribe un nombre, `name` deja de ser nulo y el nombre queda congelado; borrarlo devuelve la tanda al nombre derivado.

#### 4.6.4 Unicidad de un ingrediente dentro de una tanda

La clave única de la decisión del 2026-09-18 pasa de `(intake_event_id, origen, origen_id, cooking, conservation, final_state)` a:

```text
UNIQUE NULLS NOT DISTINCT (plate_id, catalog_id, manual_intake_id, cooking, conservation, final_state)
WHERE plate_id IS NOT NULL
```

`plate_id` sustituye a `intake_event_id` porque la tanda ya determina el evento. Sin este cambio, el mismo pan en el primer plato y en el segundo se fusionaría en una sola fila. El resto de la regla se mantiene: añadir un alimento que ya está **en esa tanda** con los tres atributos de preparación iguales suma las cantidades en la fila existente; si alguno difiere, se crea una fila aparte.

**`is_cooked_weight` forma parte de la clave** (2026-09-23; modifica la regla de fusión de la decisión 2026-09-19). El índice queda así:

```text
UNIQUE NULLS NOT DISTINCT (plate_id, catalog_id, manual_intake_id, cooking, conservation, final_state, is_cooked_weight)
WHERE plate_id IS NOT NULL
```

`amount` guarda lo que el usuario pesó (§5.2), y 100 g pesados en crudo y 100 g pesados en cocido son cantidades de alimento distintas: sumarlas en una fila con un único valor de la casilla convertiría mal una de las dos. Por eso la misma comida pesada en crudo y en cocido son dos filas aparte, y solo se suman cuando la casilla coincide.

**`source_fridge_id` forma parte de la clave** (2026-11-07). El índice es `uq_portion_detail_plate_origin_preparation_source`:

```text
UNIQUE NULLS NOT DISTINCT (plate_id, catalog_id, manual_intake_id, cooking, conservation, final_state, is_cooked_weight, source_fridge_id)
WHERE plate_id IS NOT NULL
```

Lo sacado de un tupper vuelve a él si se borra la comida (§4.8.6), así que no se suma con el mismo alimento añadido de otra forma ni con lo sacado de otro tupper. Dos veces del mismo tupper en la misma tanda sí se suman. La clave de las tandas de receta (§4.7) no cambia: una receta no tiene porciones sacadas de un tupper.

**`ripeness` forma parte de la clave** (2026-11-12, decisión del usuario; campo en `study_conventions.md` §6.3). El índice es `uq_portion_detail_plate_origin_preparation_ripeness`, que sustituye al anterior:

```text
UNIQUE NULLS NOT DISTINCT (plate_id, catalog_id, manual_intake_id, cooking, conservation, final_state, is_cooked_weight, source_fridge_id, ripeness)
WHERE plate_id IS NOT NULL
```

Comparar la respuesta a una misma fruta según su madurez es la finalidad del campo, así que un plátano verde y uno muy maduro en la misma tanda son dos filas. Sin indicar es un valor más: solo se suman dos porciones si las dos están sin indicar o con la misma madurez. Al añadir, cambiar la preparación o mover de tanda se aplica la misma regla de fusión. La clave de las tandas de receta (§4.7) no cambia: una receta no tiene madurez.

**Es un índice único parcial, no un constraint de tabla, y el `WHERE` no es opcional.** `plate_id` es nulo en las porciones con destino `recipe` y `fridge`, y con `NULLS NOT DISTINCT` esos nulos se consideran iguales entre sí: sin el filtro, el mismo alimento con la misma preparación en **dos recetas distintas** chocaría como si fuera un duplicado. La unicidad es dentro de la tanda y solo aplica a las porciones que tienen tanda.

**La fusión es real en la base, no solo visual** (decisión 2026-09-19). Antes de esta regla, añadir dos veces el mismo alimento insertaba dos filas y `group_portions` las sumaba solo al pintar; la fusión física ocurría únicamente si el usuario editaba la cantidad desde el carrito. A partir de aquí, la inserción fusiona en la propia tabla, para que el análisis no tenga que deduplicar.

**Qué ocurre con los campos que no están en la clave al fusionar** (decisión 2026-09-19, cierra el punto que el 2026-09-18 dejaba abierto):

- `amount` **se suma**: es el sentido mismo de la fusión.
- `amount_method` (antes `strictly_weighed`, U2 desde el 2026-11-12) **conserva el valor de la fila existente**. Gana lo que ya estaba: la fila lleva ahí desde la primera adición y su calidad de dato ya está afirmada; una adición posterior no sabe más sobre ella. (El origen de los macros estaba en esta regla hasta el 2026-10-09; desde entonces es un dato del alimento, §6.11, y la porción no lo guarda.) `is_cooked_weight` ya no entra en esta regla: desde el 2026-09-23 es parte de la clave, así que dos filas que se fusionan lo tienen igual.
- `offset_minutes` no necesita regla: dentro de una misma tanda el offset heredado ya coincide.

La misma regla se aplicó retroactivamente al histórico en la migración (§4.6.6).

**La fusión también ocurre al editar la preparación** (decisión 2026-09-20). `cooking`,
`conservation` y `final_state` forman parte de la clave, así que cambiarlos o vaciarlos puede
hacer que la fila coincida con otra hermana de la misma tanda. En ese caso **se suma `amount` en
la fila existente y se elimina la editada**, en la misma transacción: mismo criterio que al añadir
y que al mover entre tandas, y nunca un error de integridad devuelto como `500`. Lo mismo vale para
`is_cooked_weight` (2026-09-23): marcar o desmarcar la casilla en el carrito puede igualar la fila
con otra de la misma tanda, y entonces se fusionan con esta misma regla.

#### 4.6.5 Ciclo de vida

- **Borrar el evento** borra sus tandas (`ON DELETE CASCADE`) y, por la cascada ya existente de `portion_detail.intake_event_id`, sus porciones.
- **Borrar una tanda con porciones** (decisión del usuario del 2026-11-30; sustituye al bloqueo de 2026-09-19). Tras el pop-up de confirmación, se borran sus porciones, una a una y con la regla de siempre (en una comida planificada, lo que salió de un tupper vuelve a él, §4.8.6), y después la tanda, todo en una transacción. Con la confirmación y `Undo` (`frontend_conventions.md` §9.17), un borrado sin querer ya no se pierde. La FK sigue `ON DELETE RESTRICT`: la base nunca borra porciones sola, las borra el servicio. En una comida consumida se recalcula lo guardado al confirmar (§6.9.3). Las tandas de una receta siguen bloqueadas mientras tengan ingredientes.
- **Mover un ingrediente de tanda** es un `UPDATE` de `plate_id`. No modifica su `offset_minutes`: el offset heredado en su día sigue siendo lo que se comió, y si debe cambiar, se cambia explícitamente.
- **Añadir una receta a un evento** (decisión 2026-11-05; sustituye a "crea siempre una tanda nueva"). Una receta de una tanda entra en la tanda elegida o, sin elegir, en una tanda nueva con el nombre de la receta. Una receta de varias tandas crea siempre una tanda por cada una con ingredientes, en su orden y con sus nombres, y no se puede añadir a una tanda concreta. Se detalla en §4.7.

#### 4.6.6 Migración de los datos existentes

Cada evento existente pasa a tener **una sola tanda**, con `name` nulo (para que el nombre derivado se calcule solo desde sus ingredientes) y `offset_minutes` igual al **menor** de los offsets de sus porciones. Todas sus filas de `portion_detail` reciben ese `plate_id`. No afirma nada nuevo sobre el histórico: agrupa en una tanda lo que hoy ya es un único bloque de ingredientes.

La columna `portion_detail.split_group_id` se elimina en la misma migración (`DROP COLUMN`, hallazgo 16 de `audit/audit_portion_detail.md`): era DDL aplicado a mano, sin ningún valor guardado y sin relación con este diseño.

**Consolidación de los duplicados históricos.** La clave única de §4.6.4 no puede crearse sobre datos que ya la violan (§12.7 de `code_conventions.md`). Verificado el 2026-09-19 sobre la base real: 11 grupos, 24 filas, todos dentro de un mismo evento y clones exactos entre sí —misma cantidad, mismo offset, mismos tres booleanos, `plate_amount` nulo en todas—, producto de añadir el mismo alimento dos o tres veces sin editar después la cantidad. Se consolidan con la misma regla de fusión de §4.6.4: una fila por grupo, con la suma de las cantidades y el resto de campos de la **fila más antigua**. El total de cada comida no cambia, de modo que `ingested_amount`, los macros y las confianzas de los eventos ya confirmados siguen siendo válidos sin recalcularlos.

`plate_amount` se trata aparte porque en el histórico es nulo y la lectura viva usa `COALESCE(plate_amount, amount_g)`: si todas las filas del grupo lo tienen nulo, la fila consolidada lo conserva nulo; si alguna tiene valor, se guarda la suma de `COALESCE(plate_amount, amount_g)`. En los dos casos la cantidad que el código calcula hoy es idéntica antes y después.

### 4.7 Tandas y raciones de una receta (decisión 2026-11-05)

Una receta tiene una o más tandas, en `recipe_plate`. No hay dos tipos de receta.

```text
recipe_plate
  id
  recipe_id   -> recipe  ON DELETE CASCADE
  position    INTEGER >= 1, único por receta (DEFERRABLE, para intercambiar en una sentencia)
  name        VARCHAR(255)  -- NULL = nombre derivado (4.6.3)
  created_at / updated_at

portion_detail
  recipe_plate_id, con FK compuesta (recipe_id, recipe_plate_id) -> recipe_plate (recipe_id, id)
                   ON DELETE RESTRICT; obligatorio si y solo si tiene recipe_id
```

- **La FK compuesta** garantiza en la base que la tanda es de esa misma receta.
- **Sin offset.** Nace cuando la receta entra en un evento (§4.5). Por eso una tanda de receta tiene `position`: el orden es manual, con subir y bajar, en vez de derivarse del offset (§4.6.1).
- **Una receta nueva no tiene tandas.** La primera nace con el primer ingrediente, como en un evento. Si el usuario vacía una tanda, se conserva vacía hasta que la borre, también si es la única. Añadir, copiar y guardar omiten las tandas vacías. La migración creó una tanda por cada receta con ingredientes.
- **Borrar una tanda con ingredientes está bloqueado** (§4.6.5).
- **Unicidad.** La de §4.6.4 sobre `recipe_plate_id`, con el índice `uq_portion_detail_recipe_plate_origin_preparation_cooked` y la misma regla de fusión: al añadir, editar la preparación o la pesada, o mover de tanda, las filas con la misma clave suman sus cantidades. Si la suma pasa de 100000 g (§4.4), no se guarda y el usuario recibe un `422` con el motivo.

**Raciones.** `recipe.servings` es opcional, un entero de 1 a 100, y son las raciones que salen de la receta entera. La ración es el total de la receta entre `servings`, con las proporciones de cada ingrediente.

**Añadir una receta a una comida.** Lo hace un solo servicio, `add_recipe_to_meal`, en una transacción, desde la ficha de la receta (`frontend_conventions.md` §9.7):

- Con `servings`, se eligen las raciones, decimales de 0,01 a 100, con `1` por defecto: `amount = amount_receta * raciones / servings`. El servidor lo calcula con los datos de la receta (`code_conventions.md` §7.13). Sin `servings`, se añade la receta entera.
- **O en gramos** (decisión del usuario del 2026-11-30). En vez de raciones se pueden dar los gramos que se comen, entre 0 y 100000 g, también en una receta sin `servings`: `amount = amount_receta * gramos / total`, donde `total` es la suma de los gramos de sus ingredientes **tal como están en la receta**. Vale para lo que no se cocina (una bebida, un batido, una ensalada); en un guiso el peso cocinado no es esa suma, y para eso está *To plate*. Con raciones o gramos el reparto es el mismo: cada ingrediente en su proporción.
- La preparación es la de la receta (decisión del usuario del 2026-11-30); para esa comida se cambia después en el carrito, sin tocar la receta.
- `amount_method` e `is_cooked_weight` se copian de la porción de la receta (§6.11). No hay un método por defecto: venir de una receta no demuestra cómo se ha obtenido hoy la cantidad. `Weighed cooked` se ajusta en la receta y `Amount from` en el carrito.
- Sin evento elegido se crea uno, con el nombre de la receta y su tipo de comida o, si no tiene, el de la franja horaria (§7.14 de `code_conventions.md`).
- El offset de cada tanda nueva es el automático (§4.5). Lo demás (offset, hora, inyección) se ajusta en el carrito, donde se pueden añadir más alimentos.

**Receta base** (decisión del usuario del 2026-11-29). Una salsa, una masa o un rebozado: una receta que se come como un todo, dentro de un plato. Se marca con `recipe.is_base` y por lo demás es una receta como las demás: se crea, se edita, se copia y se añade igual.

- Al añadirla a una comida, cada ingrediente se guarda como siempre, uno a uno, para que el análisis conserve el detalle, y lleva además `portion_detail.recipe_group`: **el nombre de la receta copiado** en ese momento. No es una referencia a la receta, que no es histórico (`code_conventions.md` §11.2.4): renombrarla o borrarla no toca las comidas. Solo lo tienen las porciones de una comida (`ck_portion_detail_recipe_group_only_for_event`); un tupper o una receta no lo guardan, y lo que se guarda en la nevera o como receta sale como ingredientes sueltos.
- **`recipe_group` forma parte de la clave de §4.6.4**, con la misma regla de fusión: añadir dos veces la misma receta base a una tanda suma sus ingredientes, y la leche de la bechamel no se suma con la leche añadida aparte. El índice es `uq_portion_detail_plate_origin_preparation_group`.
- **Cantidad del grupo.** Cambiar los gramos de la receta base en el carrito multiplica cada ingrediente por `nuevo total / total actual`, en una transacción. Si alguno se sale de los límites (§4.4), no se guarda nada.
- **Raciones en el carrito** (decisión del usuario del 2026-12-13). Con el nombre se copian también los gramos de una ración, `portion_detail.recipe_group_serving_g` (`REAL`, `> 0` y `<= 100000`, solo con `recipe_group`): el total de la receta entre sus `servings` en el momento de añadirla. Así la cantidad del grupo se escribe también en raciones (`nuevo total = raciones * ración`) sin referenciar la receta. Una receta sin `servings` deja `NULL` y sigue en gramos, igual que las recetas base añadidas antes de esa fecha. Si dos adiciones de la misma receta tenían raciones distintas, vale la primera que se encuentre.
- **Como un alimento más** (decisión del usuario del 2026-11-30; sustituye, solo para las recetas base, a "en una receta es solo una marca" del 2026-11-12, `frontend_conventions.md` §9.6). Una bebida que se mezcla (ron con cola) o un batido es una receta base que se toma sola. Con la etiqueta de sistema `Rescue`, `Exercise` o `Drinks`, una receta base sale en esa pestaña del pop-up del rayo y en el atajo del iPhone (`code_conventions.md` §5.2.1), junto a los alimentos. Su **ración** es `total / servings`, o la receta entera si no tiene `servings`. Registrarla desde ahí la añade como al añadirla a una comida, en la tanda de la toma y con su `recipe_group`, con la preparación de la receta. Cuenta como usada en un tipo de comida cuando una porción de ese tipo lleva su nombre en `recipe_group`. Sus ingredientes no cuentan como usados sueltos: lo que se tomó fue la receta. Una receta que no es base no sale: no es una sola cosa.
- **To plate** (decisión del usuario del 2026-11-29; en `%` desde el 2026-11-30). Al añadir cualquier receta se puede decir qué parte va al plato: un `%`, o lo que pesa el plato y el total cocinado (vacío, el total es la cantidad elegida). Lo que entra en la comida es esa fracción (`plato / total`; `split_method = weighed` si se pesó) de cada ingrediente, y el resto va a tuppers nuevos con la misma regla que *Keep part in fridge* (§4.8.5): cuántos tuppers iguales y si van a la nevera o al congelador. Vacío, se añade todo.

### 4.8 Nevera y congelador (decisión 2026-11-07)

Un tupper (`fridge`) guarda comida ya hecha en la nevera o en el congelador. Ciclo de vida y propiedad en `code_conventions.md` §11.2.6.

#### 4.8.1 Modelo

```text
fridge
  id
  users_id        -> users  ON DELETE CASCADE, NOT NULL
  name            VARCHAR(255)  -- NULL = nombre derivado de los ingredientes (4.6.3)
  location        StorageLocation: 'fridge' | 'freezer'
  stored_at       TIMESTAMPTZ   -- cuándo entró
  expires_at      TIMESTAMPTZ   -- editable
  content_weight  REAL NULL     -- peso real del contenido, en gramos (4.8.3)
  closed_at       TIMESTAMPTZ NULL
  closed_reason   FridgeCloseReason: 'emptied' | 'discarded', NULL si y solo si está abierto
  created_at / updated_at

fridge_move
  id
  fridge_id       -> fridge  ON DELETE CASCADE
  from_location, to_location   StorageLocation, distintos
  moved_at        TIMESTAMPTZ

portion_detail
  fridge_id          destino: la porción es contenido del tupper (sin tanda ni offset)
  source_fridge_id   -> fridge  ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED
                     (code_conventions.md §11.2.6), NULL salvo en porciones de un
                     intake_event sacadas de un tupper
```

- `is_compound` y `total_tupper_weight` desaparecen: lo primero se deduce del número de porciones y lo segundo lo sustituye `content_weight`.
- Las porciones de un tupper no entran en el índice de unicidad de §4.6.4 ni se fusionan, igual que hoy.
- `StorageLocation` es una whitelist técnica de `domain/` (§4.6 de `code_conventions.md`). No es `ConservationMethod`: esta describe una porción y aquella un tupper.

#### 4.8.2 Caducidad

`expires_at` se calcula al guardar y al cambiar de sitio, sumando al momento del cambio la duración de su nuevo sitio: **10 días en la nevera y 90 en el congelador**, con margen a propósito. Las dos duraciones son constantes de `domain/` declaradas una vez. El usuario puede cambiar la fecha a mano: elige un día y el tupper vale hasta el final de ese día en hora local, que se guarda en UTC (§9). No puede ser anterior al día en que entró (`ck_fridge_expires_after_stored`). Caducar no tiene efecto en los datos: solo cambia cómo se pinta (`frontend_conventions.md` §9.8).

#### 4.8.3 Cantidades

- Las porciones del tupper guardan `amount` con el mismo significado que en una receta: la cantidad del ingrediente tal como se registró, cruda o cocida según `is_cooked_weight` (§5.2). Por eso su suma no es el peso real del tupper.
- `content_weight` es el **peso real del contenido**, pesado por el usuario. Es opcional: se puede rellenar al guardar o después. Nunca se deduce de las porciones.
- **Sacar de un tupper** se expresa con una fracción en `(0, 1]`, **en % y con 100 % por defecto**. En gramos solo se admite si el tupper tiene `content_weight`: `fracción = gramos / content_weight`. Sin él, el selector de gramos no se ofrece y el servidor rechaza los gramos como cualquier error del formulario: `200` con el mensaje dentro del pop-up (`code_conventions.md` §9.5). La fracción se calcula con el peso del tupper ya bloqueado (`code_conventions.md` §6.8), no con uno leído antes: dos tomas en gramos a la vez convertirían con un peso que ya no es el real.
- Las porciones creadas en la comida son las del tupper multiplicadas por la fracción y conservan `is_cooked_weight`, `amount_method` y la preparación. Lo sacado y lo que queda en el tupper llevan además el método del reparto (`split_method`, `study_conventions.md` §6.3, decisión 2026-11-21): en gramos `weighed`, en % `eyeball`. Se descuenta **al añadirlo a la comida** (§4.8.6), en la misma transacción: las del tupper se reducen por `1 - fracción` y `content_weight`, si existe, en la misma proporción.
- Con fracción `1` el tupper se cierra como vaciado (`closed_reason = 'emptied'`) y **conserva su contenido y su peso tal como estaban**, para poder volver (§4.8.6). Ese contenido no se lista.

#### 4.8.4 Conservación de las porciones sacadas

Cada porción creada lleva `source_fridge_id` y una `conservation` (`fridge` o `freezer`) copiada del tupper: **el sitio donde ha pasado más tiempo** desde `stored_at` hasta que se saca, contado con `fridge_move`. Si empatan, `freezer`. Así unas lentejas que pasaron meses congeladas y dos días descongelándose cuentan como congeladas. La regla se puede revisar; el historial completo queda en `fridge_move` para el análisis.

#### 4.8.5 Cómo entra un tupper

- **A mano**, desde la ficha de un alimento o de un plato, con `Save to fridge` o `Save to freezer`, o desde el pop-up de acciones de su fila (`frontend_conventions.md` §9.3.1, §9.4). Crea un tupper nuevo con la cantidad indicada.
- **Después de cocinar, desde el carrito**, para lo que se cocina de golpe y se reparte ya cocinado (decisión 2026-11-07, `frontend_conventions.md` §7.15): de un ingrediente de una comida `planned` se dice qué parte se queda en el plato, en % o pesando el total cocinado y lo emplatado (`fracción = emplatado / total`). La porción se queda con `amount * fracción` y el resto, `amount * (1 - fracción)`, va a uno o más tuppers iguales, con su preparación y pesada. Pesado, cada tupper recibe además su parte del peso real (`total - emplatado`). Se hace en una transacción, y borrar después la comida no lo deshace.
- **Al emplatar** desde la ficha de un alimento: si la cantidad total cocinada es mayor que la puesta en el plato (más allá del redondeo de la pantalla), la diferencia se guarda **en ese momento** en tuppers nuevos de ese alimento, con su misma preparación y pesada; el usuario elige cuántos tuppers iguales y si van a la nevera (por defecto) o al congelador (decisión del usuario del 2026-11-29; antes era siempre uno, en la nevera). Va en la misma transacción que la porción del plato. Lo mismo vale para la ficha de una receta (§4.7, **To plate**). Se crea aunque luego se borre la comida, porque el tupper existe igual.
- **Al confirmar una comida** en la que alguna tanda no se comió entera (§6.9.1): antes de confirmar aparece el pop-up de sobras (`frontend_conventions.md` §7.14). Por cada una de esas tandas, el usuario elige dónde guardarla (nevera por defecto, congelador o no guardarla), en cuántos tuppers iguales (de 1 a 10) y con qué nombre (vacío, el derivado). Cada tupper recibe `amount * (1 - fracción) / tuppers` de cada ingrediente, con su preparación y pesada, sin `conservation`. Sus porciones llevan como `split_method` el método marcado en lo comido de su tanda (`study_conventions.md` §6.3). Se confirma y se guarda en la misma transacción. Lo sacado de un tupper que sobre va a uno nuevo, no vuelve al suyo.
- **Desde una receta**, en su ficha, con la cantidad elegida y la preparación de la receta: un tupper con el nombre de la receta y sus tandas unidas, sumando el mismo ingrediente.

#### 4.8.6 Sacar y devolver (decisión 2026-11-07)

- **Lo sacado se descuenta al añadirlo a una comida `planned`**, como al sacarlo de la nevera de verdad.
- **Si se borra esa comida o ese ingrediente antes de confirmar, vuelve al tupper**, para poder sacarlo otra vez. Vuelve lo que la comida tiene de ese tupper en ese momento, también si se cambió la cantidad en el carrito: cada ingrediente se suma al mismo del tupper (origen, preparación y pesada) o se añade.
- **El peso real** vuelve con el mismo peso por gramo que tenía el contenido del tupper, que sacar en proporción no cambia. Sin peso real, sigue sin él.
- **Un tupper vaciado se reabre** con lo devuelto: su contenido anterior, que solo servía para calcular ese peso por gramo, se sustituye. **Un tupper tirado** (`closed_reason = 'discarded'`) no recibe nada: lo devuelto se pierde con la comida.
- **Una comida confirmada no devuelve nada**: lo sacado ya se comió, y archivarla no lo cambia.
- Varios tuppers se bloquean siempre en el mismo orden (`code_conventions.md` §6.8).

## 5. Información nutricional

### 5.1 Unidad canónica por 100 gramos

Los nutrientes del catálogo y de las comidas manuales se almacenan por **100 g de alimento**.

| Campo | Unidad canónica | Tipo de magnitud |
|---|---|---|
| `calories_100g` | kcal/100 g | energía |
| `carbs_100g` | g/100 g | masa |
| `sugars_100g` | g/100 g | masa |
| `fats_100g` | g/100 g | masa |
| `saturated_100g` | g/100 g | masa |
| `proteins_100g` | g/100 g | masa |
| `fiber_100g` | g/100 g | masa |
| `caffeine` | mg/100 g | masa |
| `alcohol` | g/100 g | masa |

Los campos `caffeine` y `alcohol` deben confirmarse con la fuente de datos antes de importar valores. No se debe asumir que un proveedor externo usa la misma unidad solo porque el nombre del campo coincida.

Open Food Facts (decisión 2026-09-25). El adaptador (`integrations/open_food_facts.py`) convierte según la unidad que declara cada campo (`<campo>_unit`) y nunca según el nombre:
- cafeína en `g` → mg (× 1000);
- alcohol en `% vol` → g/100 g multiplicando por la densidad del etanol, `ETHANOL_DENSITY_G_PER_ML = 0.789` (`domain/nutrition.py`). Supone que la bebida tiene densidad ≈ 1, así que la interfaz muestra junto al campo el valor original ("OFF: 6.6 % vol") para que el usuario lo corrija;
- una unidad desconocida o ausente no se precarga;
- una ración en `ml` no se precarga como gramos.

### 5.2 Cálculo para una cantidad concreta

Para obtener un nutriente correspondiente a una cantidad de alimento:

```text
nutriente_total = nutriente_100g * cantidad_g / 100
```

En un `intake_event`, `cantidad_g` es `portion_detail.amount` (§4.4), que es la única columna de cantidad de la tabla.

**Peso pesado en cocido** (decisión 2026-09-18): si la porción tiene `is_cooked_weight = TRUE`, la cantidad se convierte a peso en crudo **solo dentro de este cálculo**, aplicando el `cooking_factor` del alimento de `catalog`; `amount` sigue guardando lo que el usuario pesó y nunca se sobrescribe con el resultado de la conversión. La conversión se aplica **solo a ingredientes de `catalog`** (en `manual_intake` este campo no se usa ni se muestra) y **solo a alimentos con `cooking_factor`** (decisión 2026-09-24, que modifica la de 2026-09-18): si el factor es `NULL`, no se ofrece pesar en cocido y el servidor rechaza `is_cooked_weight = TRUE` con `422`. Una porción heredada con `TRUE` cuyo alimento se ha quedado sin factor se calcula con factor neutro (`1`) y conserva el control para poder desmarcarlo. Los macros de `catalog` están expresados en crudo, salvo en productos precocinados que ya traen sus valores cocinados.

El `422` aplica cuando el usuario marca la casilla. Una porción que se crea copiando otra (importar una receta a un evento, copiar una receta) hereda el valor de la de origen como caso heredado, con el mismo tratamiento (decisión 2026-09-25).

El cálculo debe utilizar el valor almacenado sin redondear previamente.

Ejemplo:

```text
carbs_100g = 20.4 g/100 g
amount = 75 g
total = 20.4 * 75 / 100 = 15.3 g
```

### 5.3 Límites

Los valores nutricionales deben validarse contra rangos físicos razonables:

- nutrientes de masa: normalmente `>= 0`;
- nutrientes expresados por 100 g: no deben superar límites definidos por campo;
- grasas saturadas: no deben superar grasas totales;
- azúcares: no deben superar hidratos si el contrato del dato lo exige;
- calorías: no deben ser negativas;
- cafeína y alcohol: no deben ser negativos.

Los límites deben documentarse junto con el campo y no repetirse de forma diferente en cada endpoint.

**Límites vigentes** (decisión 2026-09-25). Se declaran una sola vez en `DayBetes_food/domain/nutrition.py` (`NUTRIENT_LIMITS`), los comparten `catalog` y `manual_intake`, y los CHECK con nombre de las dos tablas se generan desde ahí:

| Campo | Rango | Motivo del máximo |
|---|---|---|
| `calories_100g` | 0–900 | grasa pura, 9 kcal/g |
| `carbs_100g`, `sugars_100g`, `fats_100g`, `saturated_100g`, `proteins_100g`, `fiber_100g` | 0–100 | g por 100 g |
| `caffeine` | 0–100000 | mg por 100 g (cafeína pura) |
| `alcohol` | 0–100 | g por 100 g (etanol puro) |

- Relaciones cruzadas: `sugars_100g ≤ carbs_100g` y `saturated_100g ≤ fats_100g` cuando existen los dos valores.
- Son techos de cordura, no límites clínicos: existen para que un valor corrupto no se guarde como plausible.
- Todos admiten `NULL` ("sin dato").
- Texto no numérico, `NaN` e `Infinity` se rechazan con `validation_error` y nunca se convierten en `NULL`.
- Campos propios de `catalog` (`domain/catalog.py`): `default_portion` en `(0, 3000]` (es una ración, no un límite físico) y `cooking_factor` en `(0, 10]`.
- `manual_intake.default_portion` usa el mismo rango `(0, 3000]` y el mismo significado que en `catalog` (`NULL` = sin ración), con una sola constante compartida por las dos tablas (decisión 2026-10-09).
- En `manual_intake`, `carbs_100g` es obligatorio (`NOT NULL`, `code_conventions.md` §11.2.3). Los demás nutrientes siguen admitiendo `NULL`.

### 5.4 Entrada de nutrientes por 100 g o del total de una porción (`manual_intake`)

Decisión 2026-10-09. Lo que se guarda es siempre por 100 g (§5.1). Lo que cambia es cómo los introduce el usuario.

- El formulario de plato reutilizable tiene un selector con dos modos:
  - **Por 100 g**: los valores se guardan tal cual y el peso (`default_portion`) es opcional.
  - **Total de la porción**: el peso es obligatorio. El servidor convierte cada nutriente con `nutriente_100g = total * 100 / peso`, sin redondear (§3), y guarda el peso como `default_portion`.
- El añadido rápido usa siempre el modo "total de la porción", con el peso obligatorio (`code_conventions.md` §11.2.3). También la cafeína (mg en total) y el alcohol (g de etanol en total), que se convierten igual (decisión del usuario del 2026-11-28).
- La conversión la hace el servidor, que es la autoridad. El JavaScript solo puede mostrar una vista previa (`code_conventions.md` §7.13 y §7.15).
- Los límites de §5.3 se comprueban sobre el valor ya convertido. Si se sale del rango (por ejemplo, 80 g de hidratos en 60 g de peso dan 133 g por 100 g), se rechaza con `validation_error` (`422`). Nunca se recorta.
- No se guardan ni el modo de entrada ni los totales originales, igual que el texto de las smart macros.
- Por eso el formulario de edición se abre en el modo "por 100 g", con los valores guardados, igual que el de `catalog`. El usuario puede cambiar al modo "total de la porción" y el servidor convierte igual que en el alta.
- Por ahora solo se aplica a `manual_intake`. Los formularios de `catalog` siguen pidiendo los valores por 100 g.

### 5.5 Índice glucémico declarado (`manual_intake.glycemic_index`)

Decisión 2026-10-09. No es un índice glucémico medido. Es la **velocidad de absorción** que el usuario atribuye al plato. Es un conjunto cerrado (`code_conventions.md` §4.1) con el enum `GlycemicIndex` en `domain/constants.py` y un `CHECK` generado desde él:

| Código | Significado |
|---|---|
| `none` | sin absorción (sin hidratos) |
| `low` | absorción lenta |
| `medium` | absorción media |
| `high` | absorción rápida |

- `NULL` significa "no declarado".
- Los códigos `low`, `medium` y `high` son los que ya había en la base, así que los datos existentes no cambian. Solo se añade `none`.
- Su fiabilidad se declara en `ig_confidence` (§6.10). En una fase posterior, el valor de un plato que se repite podrá ajustarse a partir de la respuesta glucémica real. Hasta entonces lo actualiza el usuario a mano.
- `catalog` no tiene este campo (`audit/deuda_pendiente.md`, sección `manual_intake`).

### 5.6 Estimaciones de la IA (decisión del usuario del 2026-11-30)

- **Una estimación es un dato.** Lo que estima la IA es un valor **estimado** (§2), no desconocido. Cuando los valores de un alimento los pone el modelo (`macros_source = ai_estimate`), van **todos**: hidratos, azúcares, grasa, saturadas, proteína, fibra, cafeína y alcohol. Un `0` estimado es conocido, como cualquier `0` (§6.6). La fiabilidad de ese dato la dice `macros_source`, y en los añadidos rápidos también `estimate_basis` (`study_conventions.md` §6.3), no que el campo esté vacío.
- **Solo en estimaciones enteras.** Si los valores salen de otra fuente (etiqueta, carta, Ciqual, OFF), lo que esa fuente no trae sigue `NULL`: la IA no lo completa, porque `macros_source` es uno por alimento y mezclar fuentes en la misma fila lo haría falso.
- **Energía calculada.** En una estimación de la IA, las kcal no las da el modelo: las calcula el servidor con los factores del Reglamento (UE) 1169/2011, anexo XIV: `4 × hidratos + 9 × grasa + 4 × proteína + 2 × fibra + 7 × alcohol` (por 100 g, con alcohol en gramos de etanol). Así siempre cuadran con los macros. Se redondean a 0,1 kcal al guardarse, en `domain/nutrition.py` (`estimated_kcal_100g`).
- **Coherencia.** Además de las relaciones de siempre (azúcares ≤ hidratos, saturadas ≤ grasa), en una estimación hidratos, grasa, proteína, fibra y alcohol no pueden sumar más de 100 g por 100 g. Si no cuadra, se devuelve el error al modelo (`complete_ai_estimate`).
- **Por ingredientes.** El valor por 100 g de un plato estimado por ingredientes es la media de los valores por 100 g de cada ingrediente, ponderada por su porcentaje del peso del plato (normalizado a 100). Los valores salen de Ciqual, de la entrada como está en el plato; lo que Ciqual no tiene, del modelo (`code_conventions.md` §8.12, **Referencias de estimación**).
- Las comidas anteriores al 2026-11-30 no se tocan: sus vacíos siguen siendo desconocidos.

## 6. Confianza y cobertura

### 6.1 Valores entre cero y uno

Las métricas de confianza y cobertura usan una escala normalizada entre `0` y `1`, y todas van en el mismo sentido:

```text
0.0 = nada del peso servido cumple la condición (peor caso)
1.0 = todo el peso servido la cumple (mejor caso)
```

Esto aplica a:

- `amount_confidence`;
- `quality_confidence`;
- `carbs_coverage`;
- `sugars_coverage`;
- `fats_coverage`;
- `saturated_coverage`;
- `proteins_coverage`;
- `fiber_coverage`.

Hasta el 2026-10-24 la cobertura se expresaba al revés, como `*_uncertainty` (proporción **sin** el nutriente, `= 1 - *_coverage`). Se invirtió para que las ocho métricas se lean igual: más alto es mejor. Las columnas `*_uncertainty` que se borraron de `intake_event` el 2026-10-09 (§6.9.4) conservan su nombre antiguo en la migración y en el CSV de respaldo.

No aplica a las confianzas que declara el usuario (`macros_confidence`, `ig_confidence`). Esas usan una escala ordinal propia (§6.10).

La interfaz puede mostrar estos valores como porcentaje:

```text
0.75 -> 75 %
```

El porcentaje es solo una unidad de presentación. El valor almacenado sigue siendo un decimal entre `0` y `1`.

### 6.2 Significado

La confianza expresa fiabilidad del dato y la cobertura, que el dato existe. Ninguna de las métricas de §6.1 expresa falta de fiabilidad. Si una fórmula necesita la magnitud inversa (riesgo, incertidumbre), la deriva y lo documenta:

```text
riesgo = 1 - métrica
```

Si una fórmula utiliza una de las dos magnitudes, debe indicarlo explícitamente.

### 6.3 Peso utilizado para los cálculos del evento

Las métricas de confianza y cobertura de un `intake_event` se ponderan por el peso que se ha servido o se ha previsto ingerir, no por la cantidad total utilizada para preparar el ingrediente.

El peso canónico es `portion_detail.amount`.

```text
event_intake_weight = suma de amount de sus porciones
```

El fallback de compatibilidad que permitía usar `amount_g` cuando `plate_amount` era nulo **ya no existe**: la decisión 2026-09-18 unificó las dos columnas en `amount` con el backfill `COALESCE(plate_amount, amount_g)`, de modo que no quedan filas sin cantidad y no hay nada que suplir.

`ingested_amount` representa lo que finalmente se consumió y se utiliza para cálculos específicos de consumo real. No sustituye automáticamente a `amount` en las métricas de composición del plato planificado.

### 6.4 `amount_confidence`

`amount_confidence` indica qué proporción del peso servido tiene una cantidad medida: su `amount_method` (U2, `study_conventions.md` §6.3) es `kitchen_scale`, `pocket_scale` o `package` (`WEIGHED_AMOUNT_METHODS`). Los demás métodos y el vacío ("no indicado") cuentan como no medidos. Hasta el 2026-11-12 era la proporción con `strictly_weighed = true`.

```text
amount_confidence =
    suma de amount de porciones con amount_method medido
    ---------------------------------------------------------------
    suma de amount de todas las porciones
```

Ejemplo:

| Porción | `amount` | `amount_method` |
|---|---:|---|
| Arroz | 100 g | `kitchen_scale` |
| Salsa | 50 g | `eyeball` |

```text
amount_confidence = 100 / 150 = 0.6667
```

El valor no indica si la información nutricional es correcta. Solo indica la confianza en la cantidad servida.

### 6.5 `quality_confidence`

`quality_confidence` indica qué proporción del peso servido tiene macros publicados por quien hace o vende el alimento: su `macros_source` (U1, `study_conventions.md` §6.3) es `label`, `official` u `open_food_facts` (`PUBLISHED_MACROS_SOURCES`). Es un dato del alimento de cada porción, leído en vivo (§6.11). Hasta el 2026-11-12 era la proporción con `macros_quality = true`.

```text
quality_confidence =
    suma de amount de porciones cuyo alimento tiene macros_source publicado
    ------------------------------------------------------------
    suma de amount de todas las porciones
```

Este indicador representa la calidad declarada del origen nutricional, no una probabilidad estadística. Un valor puede existir y seguir siendo estimado o poco fiable.

### 6.6 Cobertura por nutriente

Cada campo `*_coverage` se calcula de forma independiente para cada nutriente:

```text
nutrient_coverage =
    suma de amount de porciones con valor para ese nutriente
    ---------------------------------------------------------------
    suma de amount de todas las porciones
```

Ejemplo:

| Porción | Peso servido | Hidratos |
|---|---:|---|
| Arroz | 100 g | conocido |
| Plato manual | 50 g | `NULL` |
| Aceite | 10 g | `NULL` |

```text
total = 160 g
known_carbs = 100 g
carbs_coverage = 100 / 160 = 0.625
```

El resultado significa que el `62.5 %` del peso servido tiene un valor de hidratos registrado y el `37.5 %` no. No significa que el total de hidratos tenga un `37.5 %` de error.

Un nutriente con valor `0` se considera conocido. Solo se considera desconocido cuando el valor es `NULL` o no existe en la fuente aplicable.

**Alimentos sin macros** (decisión del usuario del 2026-11-29). Un alimento o plato con hidratos, grasa y proteína **a `0`** (los tres conocidos, ninguno `NULL`), como el agua, no aporta nada que la preparación o la precisión puedan cambiar. No se le pide cocinado, conservación ni estado, ni la preparación por confirmar, y su fila del carrito, su línea de receta y su ficha solo dejan la cantidad (`frontend_conventions.md` §9.15). Si alguno de los tres es desconocido, es un alimento normal. La cafeína y el alcohol no cuentan para esto, pero si los tiene se siguen mostrando. Sus porciones siguen contando en las métricas de §6 como las demás. Sal y especias no se añaden como alimentos: van en las notas de la receta.

**Cocción vacía según el alimento** (decisión del usuario del 2026-12-12). Solo los alimentos con almidón piden la cocción (`study_conventions.md` §2.1, "Qué se pide en cada alimento"). En un alimento sin preparación o con preparación opcional, una cocción `NULL` es lo esperado, no un dato que falta, y el análisis no la usa como variable. No cambia el modelo: la columna y su lista no varían, y las porciones antiguas conservan lo que tengan. Un alimento sin preparación nunca recibe cocción ni conservación nuevas, por ningún camino (carrito, ficha, receta, DiaBot).

**Cafeína y alcohol en los formularios nuevos** (decisión del usuario del 2026-11-29). Al crear un alimento, un plato o un añadido rápido, `Caffeine` y `Alcohol` empiezan en `0`, porque casi ningún alimento los tiene y el usuario los dejaba vacíos sin querer decir "desconocido". Lo que trae el prefill (escáner, Ciqual, DiaBot) se respeta; si no los trae, también empiezan en `0`, y en un café o una bebida alcohólica los cambia el usuario. En la edición se muestra lo guardado: un `NULL` antiguo sigue siendo desconocido. Las demás reglas de esta sección no cambian. Si el usuario tiene `caffeine_alcohol` oculto, no empiezan en `0`: se guardan vacíos (`frontend_conventions.md` §9.27, decisión del usuario del 2026-12-12).

### 6.7 Diferencia entre confianza, calidad y cobertura

Las métricas tienen significados distintos:

| Campo | Qué mide |
|---|---|
| `amount_confidence` | proporción pesada estrictamente |
| `quality_confidence` | proporción con macros marcados como fiables |
| `carbs_coverage` | proporción con hidratos registrados |
| `sugars_coverage` | proporción con azúcares registrados |
| `fats_coverage` | proporción con grasas registradas |
| `saturated_coverage` | proporción con grasas saturadas registradas |
| `proteins_coverage` | proporción con proteínas registradas |
| `fiber_coverage` | proporción con fibra registrada |

No se debe asumir automáticamente que:

```text
quality_confidence = nutrient_coverage
```

Una porción puede tener un valor nutricional estimado: en ese caso puede reducir `quality_confidence` sin reducir `*_coverage`, porque el valor existe. Del mismo modo, un nutriente puede estar ausente únicamente en una parte de la comida.

Estas métricas no son todavía intervalos estadísticos, desviaciones estándar ni márgenes de error clínicos. Son indicadores de completitud y calidad del registro para ayudar al análisis posterior.

### 6.8 Eventos sin peso calculable

Si un evento no tiene ninguna porción con `amount` válido, sus proporciones no pueden calcularse matemáticamente.

De las dos alternativas que esta sección dejaba abiertas —impedir la
confirmación o almacenar `NULL`— se eligió la primera: **un evento sin
porciones no puede confirmarse**. `POST /cart/event/{id}/confirm` responde
`409` (transición de estado no permitida, `error_conventions.md` §3.6) y no
escribe nada, así que a partir de ahora ningún evento `consumed` nace sin peso
calculable. Decisión 2026-09-10 (hallazgo 34 de
`audit/audit_intake_event.md`).

La comprobación es una regla dependiente del estado de la base, así que ocurre
dentro de la misma transacción que confirma el evento, no antes de abrirla:
leerla fuera dejaba una ventana en la que otra petición podía añadir una
porción que se escalaría sin haber contado en `total_amount` (hallazgo 46).

**Excepción: la comida sin detalle** (`is_rough = TRUE`, decisión del usuario
del 2026-11-28, `study_conventions.md` §6.3). Nace ya `consumed`, sin tandas
ni porciones, con un solo `INSERT` y sin pasar por `confirm`. Su
`ingested_amount` y su `amount_confidence` quedan `NULL`: no hay peso, y no se
inventa. La base lo garantiza con dos `CHECK`: una comida sin detalle está
siempre `consumed`, y sus campos `rough_*` son `NULL` en cualquier otra comida.
Que no tenga porciones lo garantiza el código: ninguna ruta añade porciones a
una comida sin detalle. Toda lectura que sume nutrientes de comidas lo hace
desde sus porciones, así que sus hidratos aproximados no entran nunca en los
totales.

Un `0.0` en las métricas de un evento **histórico** sigue significando "no
calculable", no "confianza cero" ni "cobertura cero": son las filas
anteriores a esta decisión (40 eventos `consumed` con `amount_confidence = 0`),
que se conservan como daño consumado y no se reinterpretan. Cualquier lectura
que compare confianzas debe consultar también si el evento tiene peso válido
antes de tratar un `0.0` como una medida.

### 6.9 Momento del cálculo

Las métricas se calculan a partir de las porciones actuales del evento. Solo `amount_confidence` se almacena como snapshot en `intake_event`, al confirmar, junto con `ingested_amount` (§4.4). `quality_confidence` y los seis `*_coverage` no se almacenan: se calculan siempre en vivo (§6.9.4).

Si las porciones cambian antes de confirmar o si una operación posterior modifica el peso servido, las métricas deben recalcularse en la misma unidad de trabajo. No se deben mantener valores derivados antiguos después de cambiar sus datos de origen.

El cálculo de los nutrientes totales del evento utiliza igualmente `amount`:

```text
nutriente_total_evento =
    suma de (nutriente_100g * amount / 100)
```

El redondeo se realiza únicamente en la presentación según las reglas de este documento.

Mientras el evento está `planned`, nada de esto se persiste: la interfaz del carrito lee `portion_detail` en cada petición y recalcula en memoria (`total_amount`, macros, `amount_confidence`, `quality_confidence`, `*_coverage`). No existe ninguna escritura en `intake_event` por cada alta, baja o edición de un ingrediente del carrito.

### 6.9.1 Flujo de `confirm` (decisión 2026-09-10)

El único punto donde se persiste algo es la transición `planned -> consumed`, dentro de una sola transacción:

1. Se leen las porciones actuales del evento (`portion_detail`, todavía sin tocar).
2. `total_amount = SUM(amount)` de esas porciones, calculado en vivo (§4.4).
3. Se obtiene la `fracción` de cada tanda (`(0, 10]`, §4.4) a partir de sus `ingested_value`/`ingested_unit`, según la fórmula de §4.4. Fuera de rango es `422`.
4. `amount_confidence` (§6.3-§6.4) se calcula sobre las porciones **ya multiplicadas por la fracción de su tanda**, en memoria. Hasta el 2026-11-07 se calculaba antes de escalar, porque con una sola fracción daba igual; con una por tanda, escalar cambia la proporción. `quality_confidence` y `*_coverage` no se guardan (§6.9.4).
5. Si una tanda no se comió entera y el usuario eligió guardar lo que quedó, se crean sus tuppers con `amount * (1 - fracción)` (§4.8.5). Después, `UPDATE portion_detail SET amount = amount * fracción WHERE plate_id = ...`: una sola sentencia SQL por cada tanda no comida entera, no un recálculo recursivo en Python.
6. `intake_event.ingested_amount = Σ (total de la tanda * fracción de la tanda)`, junto con `amount_confidence` (paso 4) y la transición de `state`. La fracción de cada tanda con ingredientes se guarda en `intake_plate.eaten_fraction` en la misma transacción (`1` si se comió entera).

No hay ninguna otra columna de cantidad que tocar: desde la decisión 2026-09-18 `portion_detail` solo tiene `amount`. El mecanismo de guardar en la nevera la diferencia entre lo cocinado y lo servido sigue ocurriendo antes, en el momento de emplatar, y no lee ni escribe ninguna columna de esta tabla: la cantidad cocinada solo existe como campo del formulario (§4.4).

El sobrante por ingrediente (`amount_original - amount_final`, calculable solo antes del paso 5) se escribe en la misma transacción del `confirm`, si el usuario lo pide en el pop-up de sobras, que solo aparece cuando alguna tanda tiene `fracción < 1` (decisión 2026-11-07, que sustituye a la nota pendiente de la decisión 2026-09-10; la caducidad es la de §4.8.2).

### 6.9.2 Límite de masa de `intake_event.ingested_amount` (decisión 2026-09-10)

`ingested_amount` es la única masa que `intake_event` sigue persistiendo (§6.9.1; `total_amount` ya no es columna, se calcula en vivo). Como toda cantidad en gramos, debe validarse antes de guardarse:

- **No finitos**: `NaN` e `Infinity` se rechazan con `422` en el boundary (`math.isfinite`), nunca se guardan. Un valor no finito no es "sin dato" (eso es `NULL`); es una entrada corrupta.
- **Límite inferior**: `>= 0`. El `CHECK` no cambia, porque hay eventos históricos con `ingested_amount = 0` y §12.7 los protege, pero `0` pasa a ser un valor **histórico, no producible**: desde la decisión 2026-09-22 la fracción de ingesta está en `(0, 1]` y ningún confirm nuevo puede escribir un `0`. Sigue sin confundirse con "sin dato" (`NULL`).
- **Límite superior**: `100000` (100 kg). No es una cota clínica ni nutricional, es una cota de cordura: ninguna comida humana real la alcanza; su único propósito es que un valor corrupto o manipulado no se guarde como si fuera un dato plausible.

Constraint: `ck_intake_event_ingested_amount CHECK (ingested_amount IS NULL OR (ingested_amount >= 0 AND ingested_amount <= 100000))`, con el mismo nombre canónico (§11.6 de `code_conventions.md`) que el resto de columnas de la tabla.

Esta misma cota aplica al `total_amount` calculado en vivo (§6.9.1 paso 2) y a la `fracción` derivada de él, aunque no exista columna que la persista: un `total_amount` fuera de rango no debe usarse para calcular `ingested_amount` ni para escalar `portion_detail.amount`.

### 6.9.3 Edición de las porciones de un evento ya `consumed` (decisión 2026-09-10)

Las porciones de un evento confirmado **son editables**, y desde el 2026-11-30 también se le pueden **añadir** alimentos desde el modo histórico de Food (`frontend_conventions.md` §9.14): lo añadido cuenta como comido entero. Un evento `consumed`
ya era editable en todos sus campos (decisión 2026-09-08) y lo mismo vale para
su `portion_detail`: una comida se corrige después de haberla registrado
(faltaba un ingrediente, el peso no era el que se anotó, la calidad de los
macros era otra). La interfaz que exponga esas ediciones sobre un evento
consumido está pendiente; la regla se fija ahora porque hay rutas que ya las
aceptan.

Consecuencia obligatoria: el snapshot de `intake_event` deja de corresponder a
sus porciones en cuanto estas cambian, así que **toda escritura sobre las
porciones de un evento `consumed` recalcula y reescribe los campos derivados,
en la misma transacción que la escritura**:

- `amount_confidence` (§6.3-§6.4), siempre;
- `ingested_amount` (§6.9.1 paso 6), además, si la escritura cambia algún
  `amount`.

No se admite dejar el snapshot antiguo ni recalcularlo "más tarde": es la misma
regla de §6.9 ("no se deben mantener valores derivados antiguos después de
cambiar sus datos de origen"), aplicada al estado en el que sí hay valores
persistidos.

Mientras el evento está `planned` no hay snapshot que reescribir: las métricas
se recalculan en memoria en cada petición (§6.9).

**Qué está abierto hoy y qué no** (2026-09-22): las rutas del carrito de cantidad, offset, alta y
baja de ingrediente, y las de tandas, exigen `state = planned` y responden `409` sobre un evento
confirmado. Eso es una **limitación de interfaz, no la regla**: la regla es que las porciones de un
evento `consumed` son editables. El día que se construya la interfaz del histórico, cada ruta que
se abra a `consumed` deberá recalcular el snapshot en la misma transacción —`amount_confidence` siempre, e
`ingested_amount` si toca `amount`—, exactamente como ya hacen las tres rutas de flags. Queda
anotado en `audit/deuda_pendiente.md` decidir entonces qué operaciones se abren.

**Qué se abre con el histórico** (decisión del usuario del 2026-11-28, que sustituye a la limitación
anterior; interfaz en `frontend_conventions.md` §9.14). Sobre un evento `consumed` se abren la
cantidad, el offset, la preparación, borrar y mover un ingrediente, y crear, renombrar, ajustar y
borrar tandas, además de la hora, el tipo, el nombre, las notas y `Eating out` del evento. Cada
escritura sobre las porciones recalcula en su misma transacción `amount_confidence` y, si cambia
algún `amount`, `ingested_amount`. Siguen cerradas sobre un evento `consumed`: guardar parte en la
nevera, guardar como receta y lo comido por tanda (`eaten_fraction`), que solo se escribe al
confirmar. Un `amount` editado en un evento `consumed` es ya lo comido (§4.4): no se reescala.

### 6.9.4 Métricas que dependen del alimento: siempre en vivo (decisión 2026-10-09)

`quality_confidence` (§6.5) y los seis `*_coverage` (§6.6) dependen de datos del alimento, no de la porción: su `macros_source` y qué macros tiene registrados. Esos datos se leen en vivo, igual que los macros, así que estas métricas también se calculan en vivo, en cualquier estado del evento, a partir de las porciones actuales y de los valores actuales de cada alimento. `intake_event` no tiene columnas para ellas.

- Si cambia la calidad o un macro de un alimento, cambian las métricas de todas las comidas que lo usan, también las confirmadas. Es lo buscado: el histórico refleja lo que hoy se sabe del alimento. Cuando exista el versionado (`portion_detail` H1), se leerán de la versión que use cada porción y cambiarán al editar esa versión.
- No hay nada que propagar ni que recalcular al editar un alimento o una porción, porque no hay ningún valor guardado que pueda quedarse antiguo (§6.9).
- `amount_confidence` sí se guarda (§6.9.1 y §6.9.3). Depende solo de las porciones: el `amount_method` que el usuario fija en el carrito es el dato definitivo, y el `default_amount_method` del alimento (§6.11) solo es el valor con el que nace la porción.
- Las columnas `quality_confidence`, `carbs_uncertainty`, `sugars_uncertainty`, `fats_uncertainty`, `saturated_uncertainty`, `proteins_uncertainty` y `fiber_uncertainty` (hoy `*_coverage` invertido, §6.1) de `intake_event` se eliminaron el 2026-10-09 (migración destructiva aprobada, `code_conventions.md` §12.4). Sus valores locales se exportaron antes a `audit/backups/intake_event_live_metrics_2026-10-09.csv`. Los de producción están en las copias nocturnas (`infra_conventions.md`).
- Un análisis que necesite estas métricas las calcula desde `portion_detail` y el alimento, con las mismas fórmulas de §6.5 y §6.6.

### 6.10 Confianza declarada por el usuario (escala ordinal 0–2)

Decisión 2026-10-09. `manual_intake.macros_confidence` y `manual_intake.ig_confidence` expresan **con qué seguridad introdujo el usuario el dato**. No son una proporción calculada. Por eso no siguen la escala `0–1` de §6.1, que reservamos para métricas que DayBetes calcula de forma mecánica a partir de las porciones.

| Valor | Significado |
|---|---|
| `0` | nada seguro |
| `1` | más o menos; creo que está bien |
| `2` | bastante seguro |
| `NULL` | no declarado |

- Son enteros con `CHECK` de rango `0–2`, declarado una sola vez como constante de dominio.
- `ig_confidence` solo puede tener valor si `glycemic_index` lo tiene: no se declara la seguridad de un dato que no existe. En la base es `ck_manual_intake_ig_confidence_requires_glycemic_index` (`ig_confidence IS NULL OR glycemic_index IS NOT NULL`). La validación de Python lo comprueba antes y rechaza con `validation_error` (`422`). Nunca se vacía `ig_confidence` sin avisar (`code_conventions.md` §7.2), tampoco al editar si se vacía el índice glucémico.
- Pertenecen al plato, no a cada vez que se come. El usuario las actualiza cuando cambia su seguridad; por ejemplo, ajusta `ig_confidence` según cómo le afecta el plato a la glucosa.
- No se promedian con las métricas de §6.1, no se muestran como porcentaje y no se convierten a `0–1` sin una fórmula documentada (§6.2).
- No sustituyen a `macros_source` (§6.5). Un plato puede tener macros de la carta (`macros_source = official`) y una confianza baja si el usuario duda de que la ración se parezca a la de la carta.
- Migración de `ig_confidence`, que antes usaba `1–5`: `1` y `2` → `0`; `3` → `1`; `4` y `5` → `2`. Es una corrección de datos aprobada por el usuario (`code_conventions.md` §12.7). Si algún valor queda mal, lo corrige él a mano.
- `macros_confidence` existe en `manual_intake` y en `catalog` (decisión 2026-10-09, extensión a `catalog`), con el mismo significado y la misma constante de rango. `ig_confidence` solo existe en `manual_intake`.

### 6.11 Origen de los macros y método de la cantidad por defecto del alimento

Decisiones 2026-10-09: el origen de los macros es un dato del alimento y el pesaje tiene un valor por defecto que se copia a la porción. Desde el 2026-11-12 los dos campos son listas cerradas, U1 y U2 (`study_conventions.md` §6.3), que sustituyen a los sí/no `macros_quality`, `default_strictly_weighed` y `strictly_weighed`. La definición campo a campo (valores, vacío, migración) está allí.

**Origen de los macros (`macros_source`, U1): dato del alimento.**

- `catalog.macros_source` y `manual_intake.macros_source`, lista cerrada `MacrosSource` con `ck_<tabla>_macros_source`. `NULL` = "no indicado", nunca "estimado".
- Describe de dónde salen los macros del alimento, no el acto de comer, así que no se ajusta por porción. Si es distinto otro día, es otro alimento u otra versión.
- La porción **no guarda copia**: el carrito y `quality_confidence` (§6.5) lo leen en vivo del alimento, como los macros. Esto vale también para las comidas confirmadas: `quality_confidence` no se guarda en el evento y su valor sigue al origen actual del alimento (§6.9.4).
- Se precarga según la vía de alta y el usuario lo revisa antes de guardar: `open_food_facts` al venir de OFF y `reference_db` al venir de Ciqual (`PREFILL_MACROS_SOURCE`). El añadido rápido lo ofrece vacío.
- Es un campo versionable: cuando exista el versionado (`portion_detail` H1), la porción lo leerá de la versión que use.
- `portion_detail.macros_quality` se conserva sin uso (ni se lee ni se escribe) con los valores que tenía el 2026-10-09; se borrará con el versionado (`audit/deuda_pendiente.md`).

**Método de la cantidad por defecto (`default_amount_method`, U2): se copia a la porción.**

- `catalog.default_amount_method` y `manual_intake.default_amount_method`, lista cerrada `AmountMethod` con `ck_<tabla>_default_amount_method`, igual que `portion_detail.amount_method` (`ck_portion_detail_amount_method`). `NULL` = "no indicado".
- `package` encaja con alimentos cuyo peso es siempre el del envase (una lata de atún de 60 g). El añadido rápido guarda el que elija el usuario, o ninguno.
- Al crear una porción del alimento, por cualquier camino (carrito, añadido rápido, ingrediente de receta, rescate), se copia a `portion_detail.amount_method`. Si el usuario tiene `amount_method` oculto, no se copia y la porción nace en `NULL` (`frontend_conventions.md` §9.27, decisión del usuario del 2026-12-12). Se escribe en el momento de crear la porción, no en el render (`code_conventions.md` §7.14). Si es `NULL`, la porción nace en `NULL`.
- **Excepción: el `+` de la fila de un alimento con ración** (decisión del usuario del 2026-11-21). El `+` añade una ración sin pesar, así que la porción nace con lo que el alimento dice que es su ración (`serving_method`, `package` o `usual_amount`; vacío = `usual_amount`), no con `default_amount_method`. Vale para el `+` hacia una comida y hacia una receta. Sin ración, el `+` añade 100 g y se aplica la regla general. El formulario del alimento y del plato pide `Serving is` junto a la ración.
- **Excepción: un botón de chorro del carrito** (decisión del usuario del 2026-12-12; `code_conventions.md` §11.2.24, `frontend_conventions.md` §9.5). El botón añade los gramos que el usuario guardó para ese aceite o aliño, una medida casera que no se pesa, así que la porción nace con `household`, no con `default_amount_method`. Con `amount_method` oculto nace en `NULL`, como en la regla general. Si se fusiona con una fila que ya existía, se queda el valor de esa fila (§4.6.4). El estado final sí sigue la regla general.
- En la ficha del alimento, el usuario puede cambiarlo antes de añadirlo (decisión 2026-10-10): el selector `Amount from` de encima de *Macros Summary* empieza en el valor por defecto del alimento, y la porción nace con lo que marque. Si la petición no trae el campo, se usa el valor por defecto, como en los demás caminos. Si la porción se fusiona con una fila que ya existía, se queda el valor de esa fila (§4.6.4).
- Una vez creada, la porción es independiente: cómo se obtuvo la cantidad es un dato de cada vez que se come, y el usuario lo cambia en el carrito. Cambiar el valor por defecto del alimento no reescribe las porciones existentes.
- Una porción que se crea copiando otra (importar o copiar una receta, sacar de un tupper) conserva el `amount_method` de la porción de origen.

**Estado final por defecto (`final_state`): el estado inicial del alimento** (decisión del usuario del 2026-11-13).

- Una porción nueva de un alimento del catálogo, por cualquier camino (ficha, carrito, ingrediente de receta, rescate, nevera, escáner o asistente), nace con `final_state` = `catalog.initial_state` si el usuario no elige otro. Con `preparation` oculto, nace en `NULL` (`frontend_conventions.md` §9.27). Un plato manual no tiene estado inicial, así que su porción nace en `NULL`.
- Donde hay un control de `Final state` al crear la porción (la ficha del alimento), el control aparece ya con ese valor y lo que envía es lo que se guarda: vaciarlo es "no indicado". Donde no lo hay, lo pone el servidor al crear la porción, como `amount_method` (`code_conventions.md` §7.14).
- Una porción que se crea copiando otra (importar o copiar una receta, sacar de un tupper, añadir una receta a una comida) conserva el `final_state` de la porción de origen, aunque esté vacío.
- No reescribe las porciones que ya existen.

## 7. Factor de cocinado

`cooking_factor` es una magnitud sin unidad. Representa una relación entre masa cruda y masa cocinada según la fórmula definida por el dominio.

La fórmula debe fijarse antes de utilizarlo en cálculos. La convención recomendada es:

```text
cooking_factor = masa_cocinada / masa_cruda
```

Con esa convención:

```text
masa_cocinada = masa_cruda * cooking_factor
masa_cruda = masa_cocinada / cooking_factor
```

Reglas:

- `cooking_factor` debe ser mayor que cero.
- `NULL` significa "sin factor conocido" y es la única representación de ese estado. `1.0` no se usa como valor por defecto ni se fuerza al guardar (decisión 2026-09-24).
- No puede interpretarse como porcentaje.
- No puede cambiar de significado entre catálogo, porción y receta.
- La unidad de las masas relacionadas sigue siendo gramos.
- Si una fuente externa usa otra definición, debe transformarse antes de guardar.

## 8. Insulina

### 8.1 Dosis

La dosis de insulina se expresa en **unidades de insulina (`U`)**.

La columna que almacena la dosis en `insulin_injections` se llama `units` (se llamaba `basal_units` hasta la decisión del 2026-09-06 registrada en `decisions.md`). Representa una cantidad de unidades de insulina, no gramos ni mililitros, y su nombre es deliberadamente neutro respecto al tipo: la misma columna sirve para basal y para rápida.

Reglas actuales:

- `units` es obligatorio y positivo para insulina **basal**;
- `units` es opcional para insulina **rápida** (caso de uso: una pluma que no registra la dosis por sí sola). Desde el 2026-11-08 el formulario de inyección del menú, el de edición de ajustes y el carrito la capturan para los dos tipos, con el mismo campo `Dose (U)`, marcado como opcional con rápida; vacío se guarda `NULL`;
- `NULL` significa "dosis no registrada", nunca cero (§2);
- la dosis debe ser positiva;
- el incremento permitido debe estar definido por el formulario y el servidor, y reforzarse además en PostgreSQL con un `CHECK` coherente con esa validación (`code_conventions.md` §11.6);
- la dosis registrada se diferencia de una dosis calculada por el sistema;
- la fecha y hora de la inyección (`shot_time`) se almacenan separadas del momento de creación del registro (`created_at`).

Mientras las dosis se introduzcan manualmente y no se calculen automáticamente, se puede mantener el tipo actual con validación estricta. Si DayBetes calcula dosis o recomendaciones, la dosis y todos sus operandos clínicamente relevantes usarán `NUMERIC`/`Decimal`.

### 8.2 Indicador de insulina en eventos

El campo `insulin_dose` del evento es actualmente un **indicador booleano** de si el evento requiere o contempla insulina. No representa una cantidad de unidades.

No se debe confundir:

```text
insulin_dose = True       -> indicador
units = 8.5               -> cantidad de insulina
```

Si en el futuro se necesita almacenar una dosis asociada al evento, debe crearse un campo con nombre y unidad explícitos, no reutilizar el booleano.

Relación entre `insulin_dose` e `insulin_injections` (decisiones del 2026-09-06):

- Confirmar un `intake_event` con `insulin_dose = TRUE` registra **siempre** una fila en `insulin_injections` asociada a ese evento. Confirmar sin registrar la inyección no es un resultado válido.
- Si el usuario no ha seleccionado zona, la fila se guarda con `injection_zone = NULL`, que significa "zona no registrada" y no "no hubo inyección". Por eso `injection_zone` es nullable. Una zona presente pero fuera del enum es un error de validación explícito, nunca un `NULL` silencioso.
- Un `intake_event` puede tener **varias** inyecciones asociadas (comida larga partida en dos, corrección post-comida). No existe unicidad por evento: la confirmación crea una única inyección automática, y su no duplicación se apoya en que la transición `planned -> consumed` es condicional.
- Una comida sin detalle (`study_conventions.md` §6.3) con `insulin_dose = TRUE` crea su inyección automática al crearse, no al confirmar, con el mismo contrato: rápida, con el boli de rápida de siempre (§8.4), sin dosis ni zona. Sin boli de rápida abierto no se puede guardar (`422`).
- **Una comida que nace de un pinchazo** (`+ New meal` en el modo `meals`, decisión del usuario del 2026-12-15) es una comida `planned` a la hora del pinchazo, con su boli, sus unidades y su zona en el borrador del carrito y `insulin_dose = TRUE` puesto por el usuario. No tiene fila en `insulin_injections` hasta que se confirma, como cualquier otra: así solo hay una. Su `meal_time` es la hora del pinchazo.
- Si esa comida se registra sin detalle desde `Rough`, pasa de `planned` a consumida y sin detalle en un solo paso, con la inyección de su borrador a su hora.
- Borrar una comida `planned` puede conservar la inyección de su borrador (`frontend_conventions.md` §9.5): se crea con las reglas del confirm y, al borrarse la comida, queda sin evento. Sin boli es un error de validación.
- Una comida confirmada desde su dosis (`code_conventions.md` §11.2.19) no crea otra inyección si esa dosis ya estaba en la app sin comida: enlaza la que hay.
- `intake_event_id` es opcional en la inyección: una inyección sin evento es un registro manual válido (en una rápida, una corrección: `study_conventions.md` §4.7), y borrar el evento no elimina la inyección (`ON DELETE SET NULL`).
- `intake_event.injection_zone` solo tiene significado mientras el evento está en `planned`: guarda la zona elegida en el carrito hasta que exista la inyección. Al confirmar, su valor se copia a la inyección automática y a partir de ahí la única fuente de verdad de la zona es `insulin_injections.injection_zone`. En eventos `consumed` la columna no se limpia, pero ningún código debe leerla ni mostrarla: puede no coincidir con la inyección (si se editó después) y no puede representar varias inyecciones con zonas distintas.

**Valor automático de `insulin_dose`** (decisión del usuario del 2026-12-01). Es una ayuda para no confirmar por descuido un bolo que no hubo (una merienda casi sin hidratos), no una regla de dosis:

- Mientras el usuario no toque la insulina de una comida `planned`, `insulin_dose` se recalcula cada vez que entra o sale un alimento o cambia su cantidad (también al guardar parte en la nevera): `TRUE` si los hidratos **servidos** de la comida llegan al umbral del usuario, `FALSE` si no. Cuentan los servidos y no los de `Eating`, que solo se conocen al confirmar, porque el bolo va antes de comer.
- Un alimento con los hidratos desconocidos (`NULL`, no `0`) enciende la insulina: no se sabe que la comida esté por debajo.
- El umbral es `users.auto_insulin_min_carbs`, en gramos enteros de `0` a `100` y `10` por defecto (`frontend_conventions.md` §9.21). Con `0` toda comida lleva insulina, como antes de esta regla.
- Con `users.insulin_method = 'none'` (el usuario dijo que no se pone insulina, decisión del usuario del 2026-12-12) ninguna comida la enciende por sí sola, sea cual sea el umbral (`frontend_conventions.md` §9.28).
- **En cuanto el usuario toca por primera vez cualquier campo de la insulina** —la casilla, el boli, la dosis o la zona, en el carrito o pidiéndoselo a DiaBot— `intake_event.insulin_dose_by_user` pasa a `TRUE` y el valor se queda como lo dejó. También lo fijan los flujos que deciden la insulina a propósito: rescate, atajo del iPhone y comida sin detalle.
- Al encenderse sola, la comida recibe el boli por defecto como al marcar la casilla (§8.4).
- No se recalcula al cambiar el umbral, ni en comidas `consumed`, ni al cambiar los macros de un alimento ya añadido: solo al cambiar los alimentos de la comida.
- Las comidas que ya existían antes de la regla se migraron con `insulin_dose_by_user = TRUE`, para no cambiarlas.

### 8.3 Fecha de inyección

`shot_time` representa el momento en que se administró la inyección, almacenado en UTC. La interfaz puede introducirlo en la zona horaria local del usuario.

`shot_time` no se sustituye por `created_at` ni al revés: son campos distintos según §9.3. Una inyección puede registrarse horas o días después de haberse administrado.

### 8.4 Bolis de insulina y marcas (decisión del usuario, 2026-11-08)

Cada inyección nueva sale de **un boli concreto**, y así se sabe cuánto le queda y cuándo caduca. Ciclo de vida y propiedad en `code_conventions.md` §11.2.7; interfaz en `frontend_conventions.md` §9.9.

- **Marca** (`insulin_brand`): una insulina tal como la usa el usuario, con su nombre (`NovoRapid`), su tipo (`rapid` o `basal`, el mismo `InsulinType` de §8.1), los **días de uso** una vez abierta (30 por defecto) y las **unidades por boli** (300 por defecto: 3 ml de U-100). Cada usuario tiene las suyas.
- **Boli** (`insulin_pen`): un boli o un cartucho sacado de la nevera. Guarda su marca, su formato (`prefilled_pen` o `cartridge`, `PenFormat`), cuándo se abrió (`opened_at`), su caducidad (`expires_at`) y su capacidad (`capacity_units`). La caducidad y la capacidad se copian de la marca al abrirlo (`opened_at` + días de uso) y después se editan en el boli: cambiar la marca no cambia los bolis ya abiertos.
- **Lo que queda** = `capacity_units` − Σ (dosis + **1 U de purga**) de las inyecciones del boli. La purga es fija, `PEN_PRIMING_UNITS = 1`, porque el usuario purga siempre antes de pinchar. Solo cuenta para el boli: `insulin_injections.units` sigue siendo la dosis administrada, sin la purga. Se calcula en vivo, nunca se guarda (§6.9). Una inyección sin dosis (`units` nulo, §8.1) resta solo la purga, y entonces lo que queda se muestra como aproximado (`≈`).
- **El tipo de la inyección es el de la marca de su boli.** El formulario no lo pregunta. Una marca con bolis no puede cambiar de tipo (`409`), porque dejaría inyecciones con un tipo distinto al de su boli.
- **No hay inyección nueva sin boli.** El formulario del menú y el carrito lo exigen, y el boli tiene que estar abierto. Las inyecciones anteriores al 2026-11-08 tienen `insulin_pen_id` nulo y se quedan así (§12.7 de `code_conventions.md`); al editarlas se puede dejar sin boli o asignarles uno.
- **Bolo de una comida.** Mientras la comida está `planned`, `intake_event.insulin_pen_id` e `intake_event.insulin_units` guardan el boli y la dosis elegidos en el carrito, como `injection_zone` (§8.2). Al confirmar se copian a la inyección automática, y desde ahí la fuente de verdad es la inyección. Confirmar una comida con `insulin_dose = TRUE` sin boli abierto es un `422` ("Choose the pen you injected with").
- **Boli por defecto de una comida**: el boli abierto de insulina **rápida** usado más recientemente (la inyección con `shot_time` más reciente); si ninguno se ha usado, el abierto más recientemente. Se escribe al crear la comida y al marcar `insulin_dose`, nunca al pintar (§7.14 de `code_conventions.md`). Si el boli de una comida `planned` se cierra o se borra, la comida pasa al nuevo boli por defecto en la misma transacción.
- **Boli elegido de antemano en el pop-up de inyección del menú** (decisión del usuario del 2026-11-24). El usuario se pone la basal una vez al día, la primera inyección de su día, así que:
  - El **día de la insulina** empieza a las 06:30 locales (`INSULIN_DAY_START`), no a medianoche: una basal a la 01:00 tras acostarse tarde cuenta para el día anterior. Antes de las 06:30, el día empezó a las 06:30 de ayer.
  - Si desde ese inicio no hay ninguna inyección `basal`, sale elegido el boli de basal abierto usado más recientemente; si no se ha usado ninguno, el abierto más recientemente (la misma regla que el de rápida).
  - Si la basal ya está, o no hay boli de basal abierto, sale el **boli por defecto de una comida** (el de rápida del punto anterior). Sin bolis abiertos, `Choose pen`.
  - Se calcula al pintar el menú, que se repinta tras registrar una inyección. Es solo el valor inicial del selector: no escribe nada.
- **Avisos**: un boli abierto está **a punto de acabarse** si le quedan 3 días o menos para caducar (`PEN_WARNING_DAYS`) o 30 U o menos (`PEN_WARNING_UNITS`), y **caducado** si ya pasó `expires_at`. Caducar no lo cierra: se marca hasta que el usuario lo descarta.
- **Cerrar un boli** guarda el motivo, que se deduce en el momento: `expired` si ya caducó, `empty` si no le quedan unidades y `discarded` en otro caso.

## 9. Tiempo y fechas

### 9.1 Almacenamiento

Todos los instantes se almacenan como `TIMESTAMPTZ` y representan UTC. La aplicación no debe depender de la zona horaria del sistema operativo o de la sesión de PostgreSQL.

Los eventos relevantes para análisis histórico conservan además la zona IANA aplicable en el momento del evento mediante un campo `timezone_at_event`, por ejemplo `Europe/Madrid`. `TIMESTAMPTZ` conserva el instante universal, pero no el nombre de la zona original.

**De dónde sale la zona** (decisión del usuario del 2026-11-17, auditoría general H-10; hasta entonces era siempre `Europe/Madrid`). Es la del navegador: `static/js/timezone.js` guarda en la cookie `daybetes_tz` el nombre IANA que da `Intl`, y el middleware lo comprueba contra la lista de zonas conocidas y lo fija para la petición. Sin cookie, o con un nombre que no es una zona IANA, se usa `Europe/Madrid`. Con esa zona se interpretan las horas que escribe el usuario, se muestran todas las horas y se guarda `timezone_at_event` al crear un evento o cambiar su hora. Un evento creado antes de un viaje conserva la zona en la que se registró. La cookie se actualiza en la primera página que se abre tras cambiar de zona, así que la primera petición tras el cambio todavía usa la anterior. Un mensaje a DiaBot se responde en un hilo, fuera de la petición: usa la zona de la petición que lo envió.

Las comparaciones de intervalos, retrasos y orden temporal se realizan sobre el instante UTC. Los análisis de hora local convierten cada instante usando su `timezone_at_event`, no la zona actual del usuario ni una zona fija de presentación.

El offset numérico no sustituye a la zona IANA. Puede conservarse adicionalmente cuando sea necesario reproducir exactamente la representación original, pero la zona IANA es el dato canónico para resolver cambios históricos y horario de verano.

### 9.2 Conversión

- Formularios: reciben fecha/hora local del usuario.
- Boundary HTTP: convierte la entrada local a UTC.
- Base de datos: almacena UTC.
- Componentes: convierten UTC a zona local para mostrar.
- Exportaciones: declaran explícitamente la zona horaria utilizada.

### 9.3 Significado de los timestamps

| Campo | Significado |
|---|---|
| `created_at` | momento en que se creó el registro |
| `updated_at` | última modificación del registro |
| `deleted_at` | momento de archivado lógico |
| `meal_time` | hora planificada o asociada al evento |
| `shot_time` | hora de administración de insulina |
| `expires_at` | momento en que deja de ser válida una sesión |

No utilizar `created_at` como sustituto de `meal_time`, ni `meal_time` como sustituto de la hora real de consumo. La hora real de consumo de cada porción es `meal_time + offset_minutes` (§4.5).

**Qué instante es `meal_time` en un `intake_event`** (2026-10-25). Es el instante de referencia del evento, y depende de si la comida lleva insulina rápida:

- **Con bolo** (`insulin_dose = TRUE`): la hora del **primer bolo** de esa comida.
- **Sin bolo** (`insulin_dose = FALSE`): la hora del **primer bocado**.

Consecuencias:

- El primer bocado es `meal_time` más el menor `offset_minutes` de las porciones del evento.
- En un evento con bolo, ese menor offset es el tiempo entre el bolo y el primer bocado. No se guarda en otra columna: se deriva de las porciones.
- Si se come algo antes de pincharse, esa porción tiene offset negativo.
- La inyección que se crea al confirmar un evento con bolo toma `shot_time = meal_time` (§8.2). Es coherente con esta regla: las dos horas son la del primer bolo.
- Un bolo posterior de la misma comida (por ejemplo, uno tardío por grasas) es otra fila de `insulin_injections` asociada al evento, con su propio `shot_time`. No cambia `meal_time`.

## 10. Porcentajes, ratios y escalas

- Los porcentajes introducidos por el usuario se reciben en escala `0-100`.
- Los porcentajes almacenados para cálculos de confianza se representan en escala `0-1`.
- Un campo debe indicar claramente qué escala utiliza.
- No guardar `75` en un campo que espera `0.75`.
- No mostrar `0.75 %` cuando el valor significa `75 %`.
- Los ratios sin unidad deben documentar numerador y denominador.

Ejemplo:

```text
amount_confidence = 0.75
presentación = 75 %
```

## 11. Unidades de interfaz

La interfaz puede ofrecer unidades alternativas, pero cada selector debe indicar:

- código interno;
- etiqueta visible;
- factor de conversión a la unidad canónica;
- unidad canónica de destino;
- precisión de entrada;
- precisión de presentación.

Ejemplo:

```text
Código: oz
Etiqueta: oz
Unidad canónica: g
Factor: 28.349523125
```

El código interno de una unidad cerrada debe formar parte del enum central de unidades. Las unidades no se introducen como texto libre.

Ese enum central es `AmountInputUnit` (`DayBetes_food/domain/constants.py`). Contiene `g`, `%`,
`portion`, `lb` y `oz` (decisión 2026-09-22): `lb` y `oz` llevan en el propio enum su factor
exacto a gramos (`453.59237`, `28.349523125`), y son la **única** fuente de ese número — los
`data_factor` del HTML se generan desde ahí, nunca se escriben a mano en una plantilla.
`portion` no tiene factor constante: su factor es el `unit_g` del alimento y se resuelve en
tiempo de ejecución contra la fila de origen, no contra un campo oculto del formulario (§7.13
de `code_conventions.md`).

**La conversión a la unidad canónica ocurre en el servidor.** Un boundary que acepte una unidad
alternativa recibe valor + unidad (`amount_value`/`amount_unit`, `ingested_value`/
`ingested_unit`), convierte la unidad con el enum, calcula los gramos y valida el resultado ya
convertido. El JavaScript puede repintar el número al cambiar de unidad, pero no decide lo que se
persiste.

El boundary que recibe una unidad la convierte con ese enum y rechaza con `422` cualquier valor que no pertenezca al subconjunto que acepta —nunca la interpreta como la unidad canónica por defecto, porque eso guarda una cantidad falsa en vez de rechazar la entrada (decisión 2026-09-10, hallazgo 47 de `audit/audit_intake_event.md`).

## 12. Fuentes y calidad del dato

Cada dato relevante debería poder clasificarse por fuente:

```text
measured    = medido directamente
label       = procedente de etiqueta
estimated   = estimado por el usuario
calculated  = calculado por DayBetes
imported    = importado de una fuente externa
unknown     = origen desconocido
```

La fuente no sustituye al valor. Un dato puede ser `estimated` y tener igualmente un valor numérico válido.

Cuando una fuente externa proporcione una unidad distinta, se conserva la fuente original en metadatos si es necesario y se guarda el valor convertido en la unidad canónica.

### 12.1 Contrato de importación

Cuando un valor proceda de Open Food Facts, LibreView, Apple Health u otra fuente externa, se debe conservar, cuando el modelo lo permita:

```text
source = imported
source_name = nombre del proveedor
source_field = campo original
source_unit = unidad original
canonical_unit = unidad DayBetes
conversion_version = versión de la conversión
measured_at = momento de medición
imported_at = momento de importación
```

Reglas:

- La unidad original se identifica antes de convertir.
- Si la unidad no puede identificarse con seguridad, el dato no se persiste como válido.
- La conversión se realiza una sola vez en el adapter de integración.
- El resto del sistema trabaja únicamente con la unidad canónica.
- `source_unit` no sustituye a `canonical_unit`.
- El valor convertido no se presenta como si hubiera sido medido directamente por DayBetes.
- Si el proveedor cambia el significado o la unidad de un campo, se incrementa `conversion_version`.
- `measured_at` y `imported_at` son momentos distintos y no deben intercambiarse.
- La procedencia debe conservarse aunque el dato se transforme o se utilice en un cálculo derivado.

`source`, `measured_at`, `imported_at` y `request_id` pertenecen a la trazabilidad de mediciones, datos clínicos importados o transformaciones relevantes. No son campos obligatorios de las cuentas de usuario ni deben añadirse a `users` por defecto.

**Caso en que el modelo no lo permite: `catalog`** (decisión 2026-09-25). Open Food Facts solo precarga el formulario de alta; el usuario revisa y corrige los valores antes de guardar, así que el valor guardado es suyo y no se marca como `imported`. No es un hallazgo de auditoría mientras la importación siga siendo una precarga revisada y no una escritura directa.

Desde el 2026-11-05, `catalog.prefill_source` y `catalog.prefill_source_id` (opcionales, los dos o ninguno) indican de dónde salió la precarga, no de dónde salen los valores guardados, que siguen siendo del usuario. Sirven para no volver a ofrecer lo que ya se copió y para separar esas filas si la ODbL obliga a compartirlas (§12.2). Una copia de un alimento y los alimentos anteriores a esa fecha los tienen vacíos.

### 12.2 Open Food Facts: copia local y licencia

Decisión 2026-11-05. Open Food Facts (OFF) es la fuente de los productos envasados con los que se ayuda a recoger datos. DayBetes trabaja con una copia local limpia, generada desde una exportación de OFF y cargada en la base de datos del VPS. La exportación completa no se versiona ni se sube al servidor: solo se carga el resultado de la limpieza.

**Lo que la licencia permite.** La base de datos está bajo la [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/) (ODbL 1.0), que incluye expresamente el uso comercial y las copias permanentes. Sus contenidos individuales están bajo la Database Contents License y las fotos bajo CC BY-SA. La referencia son las [condiciones de OFF](https://world.openfoodfacts.org/terms-of-use), cuya versión francesa prevalece; la etiqueta `agpl-3.0` de la página del conjunto de datos en Hugging Face no las sustituye.

**Obligaciones.**

- **Atribución.** La interfaz muestra "Contains data from Open Food Facts, available under the Open Database License", con enlaces a OFF y a la licencia, mediante `off_attribution()` (`components/data_sources.py`). Aparece en el escáner, en Ajustes y en el formulario precargado desde OFF; allí enlaza a la página del producto. Cualquier pantalla nueva que muestre datos de OFF hace lo mismo. Los enlaces abren una pestaña nueva para no perder el borrador del formulario.
- **Compartir la copia adaptada.** La copia local cuenta como base derivada (ODbL §4.4). Mientras solo la use el autor no es uso público. Antes de abrir la app a otras personas hay que ofrecer gratis, bajo ODbL, la base derivada o un archivo o método que describa sus cambios (ODbL §4.6). Por eso la limpieza se hace con un script reproducible, y se registra la fecha de la exportación usada.
- **Sin mezclar fuentes.** Los datos de OFF van en su propia tabla, sin filas de otras fuentes cuya licencia no permita redistribuirlas bajo ODbL (ODbL §4.4 d). Las fuentes se combinan al buscar, no al guardar.
- **Datos personales fuera.** Lo que se comparta bajo ODbL nunca incluye diarios, dosis, glucosa ni datos de cuentas.

**Advertencia de uso.** Las condiciones de OFF, que también se aplican a quien reutiliza los datos, dicen que son orientativos, que pueden contener errores y que no deben usarse con fines médicos. No está aclarado cómo afecta a recomendaciones de insulina o avisos de glucosa de la fase 2: hay que preguntarlo a `reuse@openfoodfacts.org` antes de construirlos.

**Campos de la copia.** La conversión sigue dependiendo de la unidad declarada (§5.1). Las exportaciones no tienen la misma forma que la API que usa el adaptador:

- En Parquet, `nutriments` es una lista con `name`, `value`, `100g` y `unit`, y `product_name` es una lista con `lang` y `text`. `unit` y `value` son los del contribuidor, mientras que `100g` ya está normalizado: en la exportación del 2026-11-05, la cafeína con `unit = mg` tiene `value = 32` y `100g = 0.032`. Por eso se lee `100g`, y `unit` solo sirve para descartar valores con una unidad imposible para ese nutriente.
- En CSV no hay columnas `<campo>_unit`. Según [`data-fields.txt`](https://static.openfoodfacts.org/data/data-fields.txt), los `_100g` van en gramos (kJ en energía), por 100 g o 100 ml, y `alcohol_100g` en `% vol`.

Antes de cada carga se comprueban las unidades reales de la exportación usada. El script descarta el valor con una unidad imposible o fuera de rango y, antes de escribir el archivo, se detiene si alguna fila incumple estos límites.

| Campo de DayBetes | Origen en la exportación | Regla |
|---|---|---|
| `barcode` | `code` | Pasa por `parse_barcode`; si no es válido, no se carga la fila |
| `name` | `product_name` | Mismo orden que el adaptador: español, principal, inglés |
| marca | `brands` | La primera de la lista |
| `calories_100g` | `energy-kcal` | Solo en kcal |
| `carbs_100g`, `sugars_100g`, `fats_100g`, `saturated_100g`, `proteins_100g`, `fiber_100g` | `carbohydrates`, `sugars`, `fat`, `saturated-fat`, `proteins`, `fiber` | En g; fuera de rango (§5.3) no se carga el valor |
| `caffeine` | `caffeine` | `100g` está en g → mg (× 1000), también cuando `unit` es `mg` |
| `alcohol` | `alcohol` | `% vol` → g/100 g con `ETHANOL_DENSITY_G_PER_ML`, conservando el valor original |
| `default_portion` | `serving_quantity` | Solo si consta que está en g |
| `nutriscore`, `nova` | `nutriscore_grade`, `nova_group` | Fuera de la lista cerrada no se carga el valor |

Un valor que falta queda vacío; nunca se convierte en cero. Las fotos no forman parte de la copia.

**Categoría sugerida.** OFF no usa las categorías de DayBetes, así que el adaptador las sugiere y el usuario las revisa. Recorre las etiquetas de la más específica a la más general, comparando palabras completas, y decide la primera que diga algo: si señala dos categorías, el campo queda vacío, porque no se adivina (decisión 2026-09-25). Se saltan las etiquetas que engañan, como las de sustitutos vegetales o platos completos, y unas pocas etiquetas exactas tienen categoría propia (`vegetable oils`). Las etiquetas en otros idiomas no dan categoría. Una sugerencia con IA queda para el futuro (`study_conventions.md` §6.5).

**Productos que se cargan** (aprobado el 2026-11-05):

- Etiqueta `en:spain` o código de 13 dígitos con prefijo 84, porque hay productos españoles sin esa etiqueta.
- Código de 8 a 48 dígitos y nombre no vacío, sin caracteres de control. Un código repetido conserva su fila modificada más recientemente.
- Hidratos, grasa y proteína obligatorios: en gramos, entre 0 y 100 y con suma de hasta 105. Se descartan los productos con azúcares mayores que los hidratos o saturadas mayores que la grasa.
- Las kcal se conservan solo si están entre 0 y 900 y difieren de `4 × hidratos + 9 × grasa + 4 × proteína + 2 × fibra` como máximo en el mayor de estos dos márgenes: 25 % o 20 kcal. Si no, las kcal quedan vacías y el producto se conserva.
- Un producto cuyo nombre es exactamente una marca con al menos 1.000 productos en la copia, como "hacendado", es un error del contribuidor. Se conserva, para que se encuentre por código, pero queda fuera de la búsqueda por texto (`name_is_store_brand`). Los nombres que coinciden con una marca más pequeña, como "Coca-Cola" o "Nesquik", suelen ser correctos y no se marcan.

**Tabla.** La copia vive en `off_product`, con las mismas columnas y unidades que `catalog`, salvo el alcohol: se guarda en `% vol` (`alcohol_vol`) y se convierte al precargar, con el mismo adaptador que una respuesta de la API (`prefill_from_off_product`). Sin datos cargados, el escáner usa la API y el buscador solo muestra los alimentos del usuario.

**Escáner.** El código se busca primero en la copia local; un código de 12 dígitos se busca también con un cero delante, porque OFF guarda así los UPC-A (y al revés). Si no está, se consulta la API de OFF para ese código, porque la copia es de una fecha concreta y puede no incluir productos nuevos o de otros países. Si tampoco aparece, el formulario se abre vacío, con el código y el aviso "Product not found".

**Buscador.** Con al menos 3 caracteres, debajo de los alimentos del usuario aparece la sección "From Open Food Facts", con 8 productos por página, su propio `Load more`, su atribución y sin los códigos que el usuario ya ve en `catalog`. Al pulsar uno se abre el formulario precargado, que se revisa antes de guardar; si el usuario no revisa los alimentos nuevos, se crea al momento con esos mismos valores (`frontend_conventions.md` §9.28). Una marca o un subtipo nuevos que traiga la precarga cuentan como añadidos, sin tener que pulsar `Add`.

**Búsqueda por código.** Un término de solo dígitos, de 8 a 48, se busca también como código de barras: en `catalog`, además de por nombre y marca, y en `off_product`, solo por código. Hay que escribir el código completo. Si un código tiene 12 dígitos, o 13 con un cero inicial, se busca también en la otra forma (UPC-A). El buscador no llama a la API de OFF; para eso está el escáner, que también admite escribir el código a mano.

**Carga.** No forma parte del despliegue, se hace solo al actualizar los datos. `scripts/off/clean_off.py` genera en el ordenador del desarrollador un CSV comprimido con los filtros anteriores, con su propio `requirements.txt` porque DuckDB no entra en la imagen de la app. `scripts/off/load_off.sh` lo carga en el servidor, reemplazando la tabla en una transacción. La tabla no entra con filas en la copia de seguridad (`infra_conventions.md` §12).

### 12.3 Ciqual: alimentos genéricos

Decisión del usuario del 2026-11-05, tras comparar con USDA y BLS 4.0. Ciqual 2025 es la fuente de alimentos genéricos, en la tabla `ciqual_food`, separada de `off_product`. Licencia abierta: se cita "Anses. 2025. Ciqual French food composition table" en los resultados, en el formulario y en Ajustes.

- **Qué se carga.** Los alimentos con hidratos, grasa y proteína, sin el grupo de alimentación infantil. Un valor fuera de su rango físico detiene el script, porque indica que la fuente ha cambiado. `scripts/ciqual/clean_ciqual.py` genera el archivo y `load_ciqual.sh` lo carga. La tabla no entra con filas en la copia de seguridad.
- **Nombres en español.** Los genera el script: primero nombres completos de `overrides_es.csv` y después frases y palabras de `glossary_es.csv`, con el nombre delante y los adjetivos concordados. Es una traducción aproximada, sin revisión experta; una palabra sin traducir queda en inglés y su tramo conserva el orden original. No se usa traducción automática: en la prueba con Argos cambiaba el alimento sin que se notara (`date` como «fecha», `pollock` como «pollo»). Se corrige añadiendo el nombre a `overrides_es.csv`. La búsqueda mira también el nombre en inglés.
- **Valores `traces` y `< x`.** `traces` significa que el constituyente se detecta sin poder cuantificarse, o que se estima muy bajo sin ser nulo, y `< x` es un valor máximo: el real está entre 0 y `x`. Se sustituyen como hace [Anses](https://www.anses.fr/fr/system/files/NUT2014sa0117Ra.pdf): `traces` por 0 y `< x` por `x/2`. En cualquier nutriente, `value_notes` guarda el original y el formulario lo muestra. No son valores que faltan. Un valor que falta (`-`) queda vacío o, si es hidratos, grasa o proteína, descarta el alimento.
- **Fiabilidad.** El formulario muestra las notas A–D de Ciqual. No rellenan `macros_confidence`, que declara el usuario.
- **Peso.** Los valores son por 100 g de parte comestible: se pesa lo que se come. Con una entrada cocida no se marca peso en cocido, para no convertir dos veces. Arroz, pasta y legumbres se pesan preferiblemente en crudo, porque es donde más discrepan las tablas.
- **Categoría sugerida.** Sale de una tabla cerrada, revisada a mano, de subgrupo de Ciqual a categoría (`integrations/ciqual.py`). Los subgrupos que mezclan categorías, como `dishes` o `soups`, dejan el campo vacío.
- **Procedencia.** `prefill_source = ciqual` y su código (§12.1). Lo ya copiado no se vuelve a ofrecer.

## 13. Datos originales y derivados

Cuando un dato derivado sea importante para análisis futuro, se deben distinguir:

- entrada original del usuario;
- valor normalizado;
- valor convertido;
- valor calculado;
- fórmula y versión utilizada.

No se deben mezclar datos introducidos por el usuario con datos calculados como si tuvieran la misma fiabilidad.

Ejemplo:

```text
Entrada: 1.5 porciones
Equivalencia: 150 g
Hidratos calculados: 32.4 g
Fuente: estimated
```

Si el sistema modifica una fórmula de cálculo, debe poder distinguir los resultados generados con la fórmula antigua de los nuevos cuando eso afecte a la reproducibilidad del análisis.

## 14. Datos futuros de glucosa y actividad

Cuando se incorporen datos de glucosa, deberán definirse antes de integrar una fuente externa:

- unidad canónica de glucosa;
- unidad original de cada proveedor;
- timestamp de medición;
- zona horaria;
- tipo de medición;
- fuente;
- precisión declarada;
- valores faltantes;
- lecturas duplicadas;
- lecturas fuera de rango;
- diferencia entre lectura puntual y sensor continuo.

### 14.1 Glucemia capilar del glucómetro (decisión del usuario del 2026-12-02)

La primera glucosa que guarda DayBetes: las mediciones del glucómetro, escritas a mano (`glucometer_reading`, `study_conventions.md` §6.3). La del sensor entra en la app desde el 2026-12-09 importando el CSV de LibreView (§14.3).

- **Unidad canónica:** mg/dL, número entero (`glucose_mg_dl SMALLINT`). Es la del glucómetro del usuario; no se acepta ni se convierte mmol/L.
- **Rango:** 10–600 mg/dL, el que muestra el glucómetro; fuera de él es `422` y `CHECK`.
- **Instante:** `measured_at TIMESTAMPTZ`, la hora de la medición escrita por el usuario, con la zona en `timezone_at_event` (§9). Puede escribirse después; el retraso sale de `created_at`.
- **Tipo y fuente:** lectura puntual capilar, a mano. No es una lectura del sensor continuo y no se mezcla con ellas: el análisis las compara.
- **Motivo:** opcional (`GlucometerReason`: comprobación de la mañana, de una hipo, de una hiper, otro); vacío es "no indicado".
- **Faltantes y duplicados:** no hay lecturas faltantes que tratar (cada fila es una medición hecha); dos lecturas seguidas son dos filas, como en el glucómetro.

### 14.2 Dosis del boli en la exportación de LibreView (acordado el 2026-12-09)

Cómo llegan las dosis del NovoPen Echo Plus en el CSV de LibreView. Se comprobó con el histórico del 17-10-2025 al 02-12-2026 (`audit/exploracion_libreview.ipynb`).

- **Registro:** `Record Type` 4, con las unidades en `Rapid-Acting Insulin (units)`. Cada fila es lo que marcó el boli, con las purgas incluidas y sin distinguirlas.
- **Unidad:** U (§8), con un paso de 0,5 U en todos los registros.
- **Hora:** `Device Timestamp`, hora local sin zona y sin segundos (resolución de 1 min).
- **Orden:** dentro del mismo minuto, el orden del archivo es el real (purga y luego dosis). Al importar se ordena de forma estable para no perderlo.
- **Duplicados:** en el boli, dos filas idénticas **no** son un duplicado. Una purga de 1 U y una dosis de 1 U en el mismo minuto dan la misma fila. No se quitan filas por igualdad.
- **Purga o dosis:** se decide con las reglas de `study_conventions.md` §4.2.
- **Dónde se guarda:** cada fila tal cual en `pen_record` y, recalculado en cada importación, lo que de verdad se pinchó en `pen_injection` (`code_conventions.md` §11.2.17).

### 14.3 Glucosa del sensor (decisión del usuario del 2026-12-09)

Las lecturas del sensor continuo llegan importando el CSV de LibreView desde la app (decisión D1 de `plan/replanteamiento.md`). Se comprobó con el histórico del usuario (75.592 lecturas, de 40 a 341 mg/dL, todas enteras).

- **Qué se guarda:** las lecturas históricas (`Record Type` 0, cada 15 min) y los escaneos (`Record Type` 1) en `cgm_reading`, con su tipo (`CgmReadingKind`: `historic` o `scan`). Las notas, los hidratos y el resto de columnas no se importan.
- **Unidad canónica:** mg/dL, entero (`glucose_mg_dl SMALLINT`), como el glucómetro (§14.1). Una exportación en mmol/L no se convierte: se rechaza entera con un mensaje.
- **Rango:** el mismo `GLUCOSE_MG_DL_RANGE` (10–600). Una fila fuera de rango o con un valor no numérico se salta y se cuenta en el resumen de la importación.
- **Instante:** `Device Timestamp` es hora local sin zona. Se interpreta en **la zona en la que estaba el usuario ese día** (§14.6; hasta el 2026-12-10, en la de la petición que importa), que se guarda en `timezone_at_event` (§9), y se guarda como `TIMESTAMPTZ`. **La hora repetida al atrasar el reloj en octubre se descarta** (es ambigua: no se sabe a qué pasada pertenece cada fila); una hora que no existe, al adelantarlo, también. Igual con la hora que se repite o se salta al cambiar de zona en un viaje.
- **Duplicados:** únicos por usuario, tipo e instante (`uq_cgm_reading_users_id_kind_measured_at`). Volver a importar un archivo que se solapa con otro no duplica: lo ya guardado se queda como estaba (`ON CONFLICT DO NOTHING`), porque es un dato original (§13). Lo único que puede cambiar es su instante, al conocer la zona de ese día (§14.6): la hora escrita en el archivo es la misma.
- **Faltantes:** no se rellenan. Un hueco (calentamiento de un sensor nuevo, pérdida de conexión) es un hueco: la gráfica corta la línea cuando entre dos lecturas históricas seguidas pasan más de `CGM_GAP_MINUTES` (20 min).
- **Sensor y glucómetro no se mezclan:** el glucómetro sigue en `glucometer_reading` y la gráfica los dibuja aparte.

### 14.4 Ventana de una comida (derivado, decisión del usuario del 2026-12-24; sustituye a la del 2026-12-09)

El tramo de una comida en la gráfica de glucosa es **lo que tarda en afectar a la glucosa**, no lo que se tarda en comerla. Empieza en `meal_time`, se calcula al dibujar y no se guarda (§13: se puede recalcular). `ended_at` no lo cambia.

- **Duración:** 3 h (`MEAL_WINDOW`), o 6 h (`MEAL_WINDOW_LONG`) si la comida llega a 35 g de grasa **o** a 35 g de proteína (`MEAL_WINDOW_LONG_GRAMS`). Una comida sin detalle dura 6 h si se marcó `High fat` o `High protein`. Si no se sabe la grasa ni la proteína, 3 h.
- **La siguiente comida la corta**, dure 3 o 6 h. Un rescate, un gel, un snack o una bebida (`SMALL_TAKES`) no la cortan.
- **El umbral es preliminar.** Sale de las cantidades que probó un estudio de 2013 en jóvenes con diabetes tipo 1 (35 g de grasa, 40 g de proteína; doi 10.2337/dc13-1195), redondeadas por el usuario; no es un límite demostrado. Se revisa con los datos del estudio propio.
- **Versión de la fórmula:** `meal_window_v2`. Es una ayuda visual, no entra en el análisis: para él la grasa y la proteína siguen siendo continuas, sin umbral (`study_conventions.md` §2.2).

### 14.5 Datos del reloj (decisión del usuario del 2026-12-10)

Llegan de la exportación de Apple Salud. Un script en el ordenador del usuario (`scripts/health/clean_health.py`) la reduce a un archivo pequeño (`daybetes_health_AAAA-MM-DD.json.gz`), que se sube con el mismo `Import` que el CSV de LibreView. Se comprobó con la exportación del usuario (`audit/exploracion_apple_health.ipynb`). **El archivo de Apple es el original** y se guarda en su ordenador: lo que se deja fuera (fases del sueño, calorías, oxígeno, ruido, minutos de mindfulness) se puede sacar de ahí después.

**Unidades y rangos.** Lo que se sale de rango se salta y se cuenta en el resumen de la importación.

| Dato | Unidad y tipo | Rango |
|---|---|---|
| Pulso, de un minuto, de 15 min, en reposo o dormido | lpm, entero | 20–250 |
| Intensidad (METs) | kcal/(kg·h), dos decimales | 0–30 |
| Pasos | entero | 0–10.000 en 15 min |
| Minutos con datos de un intervalo | min, entero | 0–15 |
| Duración de un entreno | min, un decimal: los activos, sin las pausas | más de 0, hasta 1.440 |
| Distancia | m, entero | 1–1.000.000 |
| Esfuerzo percibido, y el que estima el reloj | escala de 1 a 10, entero; en columnas separadas | 1–10 |
| Tiempo dormido | min, entero | 1–1.440 |
| Variabilidad nocturna, RMSSD y SDNN en columnas separadas | ms, entero | 1–500 |
| Peso | kg, dos decimales (las libras se convierten) | 20–300 |
| VO2 máx. | mL/(kg·min), un decimal. Solo como tendencia | 10–100 |

**Reglas de limpieza** (versión `apple_health_v3`, que se guarda en cada importación; si cambia una, sube la versión y se vuelve a importar):

- **Fuente:** solo el reloj del usuario, el que tiene más pulso desde el 2026-01-01 (o el que diga con `--watch`); la exportación trae registros antiguos de relojes de otras personas. Los entrenos, además, de Bevel.
- **Desde** el 2026-01-01.
- **Entreno repetido:** con el mismo inicio se queda el más corto (el otro se quedó abierto). Si dos se pisan más de la mitad del más corto, el que tiene pulso. Si al que queda le falta el nombre o la distancia, los toma del otro.
- **Entreno corto:** menos de 10 min no entra; su esfuerzo queda en los intervalos de 15 min.
- **Sueño:** solo lo dormido según el reloj. Tramos separados por menos de 90 min son el mismo. Menos de 15 min dormidos no cuenta. Es **noche** si empieza entre las 20:00 y las 10:00, y va al día en que se levanta; si un día tiene dos, la más larga es la noche. Lo demás es **siesta**.
- **Intervalos de 15 min:** pulso medio; METs medios ponderados por tiempo; pasos del reloj, y los del móvil solo si en ese cuarto de hora no hay pulso (nunca se suman, cuentan los mismos); y los minutos con datos, para distinguir estar quieto de no llevar el reloj.
- **Pulso y variabilidad, dormido** (decisión del usuario del 2026-12-10; v2). Son los que se enseñan. Solo cuentan los minutos dormidos de la noche, y van al día en que se levanta: el pulso es la mediana de sus minutos (con 30 o más) y la variabilidad, la mediana de las lecturas (con 3 o más). La variabilidad que se enseña es el **RMSSD**, calculado con los latidos que guarda Apple en cada lectura (lo que cambia el intervalo entre un latido y el siguiente; un latido perdido se salta). La v1 usaba el SDNN de 00:00 a 07:00, que mezclaba ratos despierto y otra fórmula.
- **Guardados para el estudio, sin enseñarlos:** el **pulso en reposo** de Apple, uno al día, que se mide despierto y sale más alto, y el **SDNN** dormido. RMSSD y SDNN no se comparan entre sí.
- **Entreno que siguió en marcha, o con una parada dentro** (decisión del usuario del 2026-12-10; v3). El script solo lo **propone** (`stops` en el archivo) y el usuario decide en la app: nunca se recorta solo. Los tiempos pueden fallar por unos minutos, y no se sabe dónde estaba el usuario.
  - **Paseo:** 7 min seguidos o más con menos del 60 % de su propio ritmo de pasos y menos de 4 METs (con más es probable que fuera en bici). Si llega al final, se olvidó de pararlo; si luego sigue andando, es una parada. Un principio lento no cuenta. **Los 7 min son un valor inicial**, ajustado solo con los paseos de 2026 del usuario: con 5 saltan semáforos y charlas cortas (`STOP_SLOW_MINUTES`).
  - **Fuerza:** en la segunda mitad, 8 min seguidos andando son la salida del gimnasio.
  - **Todo menos los paseos:** el pulso baja al final y se queda a menos del 60 % de la distancia entre el pulso dormido y el del entreno.
  - En estas dos últimas tienen que sobrar 10 min o más; si saltan las dos, vale la primera hora.
- **VO2 máx.:** mediana del día.
- **Peso** (decisión del usuario del 2026-12-10): de cualquier app y de cualquier fecha, también antes de 2026. Pasa a ser un registro de peso normal, que se corrige y se borra en la app. **Cada peso entra una sola vez:** si el usuario lo corrige o lo borra aquí, la siguiente importación no lo cambia ni lo devuelve; si lo corrige en Apple Salud y aquí seguía igual, se corrige. **Un día con un peso apuntado en DayBetes se queda con ese:** el de Salud no entra y, si el de la app se apunta después, es el que se enseña.
- **Un dato que falta queda vacío, nunca a cero.**

**Derivados, que se calculan al leer y no se guardan** (§13):

- **Fin y minutos corregidos de un entreno** (decisión del usuario del 2026-12-10): el fin es el que dio el usuario, si dio uno; el original se conserva. Los minutos activos son los del reloj, con un tope: lo que dura hasta ese fin menos las pausas aceptadas. Así una pausa que el reloj ya había quitado no se quita dos veces. La distancia no se toca.
- **Pulso medio de un entreno:** la media de sus minutos hasta el fin corregido, sin los de las pausas aceptadas.
- **Rato activo:** 30 min seguidos o más a 2,5 METs o más, sin entreno en medio (`ACTIVE_METS`, `ACTIVE_MIN_MINUTES`). Es una ayuda visual, `active_stretch_v1`.
- **Cambio de glucosa de un entreno:** el valor de la curva del sensor al acabar menos el de al empezar, interpolado entre las dos lecturas vecinas. Sin lecturas a los dos lados (un hueco de más de `CGM_GAP_MINUTES`), no hay cambio. Descriptivo: no dice qué lo causó.
- **Lo que también actuaba:** la rápida de las 3 h anteriores al entreno y la de durante, los hidratos tomados durante (geles) y la última comida antes. Las veces con algo más actuando no se mezclan con las demás: en fuerza, con rápida o comida en las 3 h anteriores o durante; en el resto, con hidratos durante el entreno.
- **Lo normal en ti** (`usual_v1`): del percentil 10 al 90 de los 30 días anteriores, sin contar el propio día, con al menos 10 valores; con menos, no se compara. **Valor inicial: pendiente de que el usuario lo confirme.**

### 14.6 Zona horaria de cada día (decisión del usuario del 2026-12-10)

LibreView escribe la hora del móvil sin decir la zona, así que en un viaje la curva salía corrida. El reloj apunta la zona en cada noche y en cada entreno.

- **Cambios de zona** (`timezone_change`): desde cuándo y qué zona. El primero es el del principio del periodo importado.
- **Hora del cambio:** se sabe que está entre lo último apuntado en una zona y lo primero en la siguiente. Se toma **la mitad de ese rato** y se guardan los dos extremos. Ese día se marca como aproximado en la gráfica y el usuario puede corregir la hora, dentro de esos extremos; la que corrige no la cambia otra importación.
- **Qué zona se usa:** la de ese momento. Antes del primer cambio conocido, la primera; después de lo que cubre la última importación del reloj, la de la petición, hasta que llegue la siguiente.
- **Lo ya guardado se recoloca** cada vez que cambian las zonas: las lecturas del sensor y los registros del boli. La hora del archivo se recupera siempre (`measured_at` en su `timezone_at_event`). La hora que se repite al cambiar de zona se descarta; como el CSV trae el historial entero, si se corrige la hora del viaje se recupera al volver a importarlo.
- **Lo contestado viaja con su dosis** (`code_conventions.md` §11.2.19): la respuesta sobre una comida probable, la comida que creó y su inyección se mueven con ella, salvo que el usuario ya les hubiera cambiado la hora.
- **El día que se mira** va de 00:00 a 24:00 en la zona que tenía el usuario ese mediodía.

## 15. Cambios de unidad y migraciones

Cambiar la unidad canónica de un campo es una migración de datos, no un simple cambio de etiqueta.

Antes de cambiarla se debe:

1. documentar la unidad actual y la nueva;
2. definir la fórmula de conversión;
3. identificar todas las tablas y campos afectados;
4. convertir los datos existentes;
5. actualizar constraints y validaciones;
6. actualizar dataclasses y mappers;
7. actualizar componentes y formularios;
8. revisar cálculos derivados;
9. verificar muestras antes y después.

Nunca cambiar únicamente el texto de una etiqueta si el valor almacenado sigue estando en la unidad anterior.

## 16. Checklist de auditoría de unidades

Para cada campo cuantitativo se debe comprobar:

- ¿Cuál es su unidad canónica?
- ¿Está reflejada en el nombre o en la documentación?
- ¿Qué unidades acepta la interfaz?
- ¿Dónde se realiza la conversión?
- ¿Se almacena ya convertido?
- ¿Qué precisión de entrada y almacenamiento tiene?
- ¿Dónde se redondea?
- ¿Qué significa `NULL`?
- ¿Cómo se representa cero?
- ¿El valor es medido, estimado, calculado o importado?
- ¿Tiene rangos y constraints?
- ¿Se utiliza en cálculos clínicos o solo descriptivos?
- ¿Se distingue de los valores derivados?
- ¿Hay fórmulas duplicadas en Python, SQL o JavaScript?

Un campo no se considera listo para análisis hasta que estas preguntas tengan respuestas documentadas.
