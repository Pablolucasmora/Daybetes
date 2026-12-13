# Convenciones de frontend - DayBetes

Este documento define cómo se construye el HTML/CSS de los componentes de DayBetes (FastHTML + Tailwind) para que el criterio de diseño responsive, tamaño de inputs y teclado en móvil sea el mismo en toda la web, en vez de decidirse componente a componente.

Este documento complementa `conventions/code_conventions.md`.

## 1. Breakpoints y mobile-first

- Las clases de Tailwind **sin prefijo** son el diseño para pantallas que no son ni `md` ni `lg` (móvil). No se usa el prefijo `sm:` en ningún componente.
- Las clases con prefijo `md:` y `lg:` son el diseño de ordenador/tablet grande.
- Un componente nuevo se escribe primero para móvil (clases sin prefijo) y luego se le añaden `md:`/`lg:` solo donde el diseño de ordenador deba diferir.
- No se introduce ningún otro prefijo de breakpoint (`sm:`, `xl:`, `2xl:`, valores custom en píxeles) sin acordarlo antes, siguiendo el procedimiento de "Convenciones faltantes" de `CLAUDE.md`.

## 2. Tamaño de los inputs de texto

- Todo `Input` de texto (incluye `type="text"`, `type="number"`, `type="email"`, etc., y los `textarea`) usa `text-sm` como tamaño de fuente. No se reduce a `text-xs` en móvil ni se amplía en `md:`/`lg:` salvo que exista una razón documentada para ese input concreto.
- Esta regla es independiente de los breakpoints de la sección 1: el tamaño de fuente de un input de texto no cambia entre móvil y ordenador.
- La sección 3 documenta la excepción para controles nativos del navegador (`time`, `date`, `number` con spinner), que no siguen esta regla porque su render no depende de `text-sm`.
- **Ningún campo amplía la pantalla al enfocarlo** (decisión 2026-10-10). iOS hace zoom al enfocar un campo con letra menor de 16 px (`text-sm` son 14 px) y no lo deshace. En vez de subir todos los campos a 16 px, `static/js/browser_tweaks.js` añade `maximum-scale=1` al viewport solo en iOS. iOS sigue dejando hacer zoom con dos dedos, porque ignora ese límite para el gesto del usuario. En Android no se añade: allí no hay zoom al enfocar, y el límite sí bloquearía el zoom con dos dedos. Toda página con su propio `<head>` carga ese script, también las de acceso.

## 3. Excepción: controles nativos del navegador (`time`, `date`, `number` con spinner)

Los inputs cuyo control visual lo dibuja el navegador (`type="time"`, `type="date"`, `type="datetime-local"`, `type="number"` con las flechas de incremento) **no** siguen directamente la regla de la sección 2. Su tamaño interno (segmentos de hora, calendario, spinner) lo decide el user-agent, no el `text-sm`/padding que le apliquemos, y por eso se comportan distinto en pantallas estrechas:

- En rejillas o filas donde varios de estos controles comparten ancho (por ejemplo, `start_time`/`end_time` en la misma fila), cada input lleva `min-w-0` y `overflow-hidden`. Sin `overflow-hidden`, el render interno del control puede pintarse fuera de los límites de su caja e invadir visualmente al control vecino cuando el espacio es estrecho — así fue como se detectó esta regla, en `meal_type_schedule_row` (`DayBetes_food/components/settings/settings_main.py`).
- El padding de estos controles puede reducirse en móvil (sin prefijo) respecto al valor de `md:`/`lg:`, siguiendo el mobile-first de la sección 1, en vez de mantener fijo el mismo padding que un input de texto normal.
- Esta excepción no autoriza a saltarse `text-sm` "porque es un input raro": si el control no es nativo (por ejemplo, un `<input type="text">` que solo parece un selector), sigue la regla general de la sección 2.

## 4. Teclado numérico en inputs numéricos

- Todo input que captura un valor numérico (cantidad, dosis, gramos, minutos, etc.) debe abrir el teclado numérico del dispositivo móvil mediante el atributo `inputmode`, aunque el propio `type` ya sea `"number"`.
- El valor de `inputmode` se elige según si el campo admite decimales, no se usa siempre el mismo:
  - `inputmode="decimal"` si el campo admite decimales (típicamente cuando lleva `step` con parte fraccionaria, p. ej. `step="0.1"`).
  - `inputmode="numeric"` si el campo es siempre un entero (p. ej. `step="1"` o sin decimales posibles).
- `inputmode="number"` **no es un valor válido** del atributo (los valores válidos son `none`, `text`, `decimal`, `numeric`, `tel`, `search`, `email`, `url`) y no debe usarse. Un input numérico tampoco debe quedarse con `inputmode="text"`.
- Un input con `inputmode` incorrecto o ausente en un campo numérico se considera un defecto a corregir, no una variación de estilo aceptable.
- **Un campo que admite decimales es `type="text"` con `inputmode="decimal"`, no `type="number"`** (decisión 2026-10-27). En los formularios de Food se construye con `_decimal_input` (`components/food/food_widgets.py`). En un móvil configurado en español, el teclado decimal escribe una coma, y un `type="number"` la rechaza: el valor llega vacío o el navegador no deja enviar el formulario. El servidor acepta tanto `12,5` como `12.5` y comprueba el rango, así que en estos campos no se ponen `step`, `min` ni `max`, porque solo valen para `type="number"`. Los campos enteros (NOVA, Yuka) siguen siendo `type="number"` con `inputmode="numeric"`.
- **Excepción: un campo entero que admite negativos es `type="number"` sin `inputmode`** (decisión del usuario del 2026-11-25, que sustituye a la del 2026-10-27, `inputmode="text"`). El teclado de `inputmode="numeric"` del iPhone no tiene la tecla "−"; el de un `type="number"` a secas abre por los números y los signos, y el de Android también la tiene. Lleva `no_spinner`, que quita las flechas, y `step="any"`, para que un valor no válido lo rechace el servidor con su aviso. El navegador da como vacío lo que no es un número, así que el valor se envía como no válido en ese caso y no como vacío, que borraría el dato. Hoy es el caso del offset del carrito (§7.9).
- **Un campo de hora que se guarda solo lo hace al salir de él** (`hx-trigger="blur"`), no con `change`: un `type="time"` avisa con cada cifra, y guardar repinta la tarjeta mientras se escribe. Si un vacío borra el dato, `blur changed`.

## 5. Posición del scroll al cambiar de página

- **Regla general**: cada vez que se cambia de página, la página nueva debe empezar en su punto más alto (el inicio). El usuario nunca debe aterrizar en una página nueva a media altura y tener que subir para ver la cabecera, el buscador o los filtros.
- La regla aplica a cualquier navegación, aunque no recargue el navegador: en DayBetes la mayoría son swaps de htmx sobre `#main_content` (`hx_get`/`hx_post` + `hx_target="#main_content"`), y htmx **no** reposiciona el scroll por sí solo — conserva el del documento anterior. Si el botón que navega está al final de la página actual, la página nueva aparece desplazada hacia abajo.
- **Cómo se cumple**: el elemento que dispara la navegación lleva el reset explícito de scroll junto a sus atributos de htmx:

  ```python
  **{"hx-on:click": "window.scrollTo({ top: 0, behavior: 'auto' });"},
  ```

  Se usa `behavior: 'auto'` (salto inmediato, sin animación): el scroll se reposiciona antes de que llegue el contenido nuevo, y una animación suave aquí solo se percibe como un rebote.
- **Red común** (decisión del usuario del 2026-12-12, tras ver páginas que llegaban desplazadas): además del reset del botón, `static/js/navigation.js` pone el scroll arriba justo antes de pintar cualquier página nueva en `#main_content` (`htmx:beforeSwap` de un `GET`), venga de un botón, de un `HX-Location`, de `dbBack` o de un script. Así ninguna navegación depende de que su botón lleve el reset. Lo que la página hace al llegar va después y se respeta (DiaBot en su último turno, el carrito desde DiaBot). Las copias que restaura Atrás del navegador no pasan por ahí.
- **Cambiar de día en History cuenta como cambiar de página** (misma decisión): aunque solo se cambia el bloque del día (§9.14), el día nuevo empieza arriba, y otra vez cuando termina de asentarse, por si sus tarjetas crecen al llegar (las comidas probables). Un refresco del mismo día, como el de una importación, no mueve el scroll.
- **Formularios de crear y editar** (decisión del usuario del 2026-11-28). Además del reset del botón, una página de formulario (`_form_page_shell`, que lleva `data-form-page`) se pone arriba en cuanto está en `#main_content`, sea cual sea el camino por el que se llegó: un botón sin su reset, una redirección, DiaBot o Atrás (`static/js/navigation.js`, tras `htmx:afterSettle` y `htmx:historyRestore`). Un refresco parcial dentro del formulario, como el mensaje de un error, no la mueve.
- La regla también cubre los botones de vuelta ("Back", "Back to recipe", "Cancel"), no solo los de ida: volver a una página es cambiar de página.
- **Qué hace un botón de vuelta** (decisión 2026-10-10). "Back" significa "la página de la que vengo", así que **retrocede en el historial** y nunca abre la página como una entrada nueva. Abrir el detalle como entrada nueva desde la edición hacía que las dos páginas se devolvieran la una a la otra (editar → Back → detalle → Back → editar).
  - Todos los botones de vuelta usan `back_js(<página padre>)` (`components/navigation.py`), que llama a `dbBack` (`static/js/navigation.js`). No se escribe `history.back()` ni un `hx_get` con `hx_push_url` en un botón de vuelta.
  - Si no hay una página de la web detrás, `dbBack` abre la **página padre** y sustituye la entrada actual, para que no se pueda volver a ella. Pasa cuando la página se abrió directamente o tras una recarga completa, como el `HX-Redirect` después de guardar. Padres: el detalle de un alimento para su edición, `Food` para el detalle, la creación y el escáner, y `Settings` para sus subpáginas.
  - Para saber si hay página de la web detrás, cada entrada que añade htmx guarda en `history.state` cuántas hay (`dbDepth`). `history.length` no sirve, porque cuenta también otros sitios y las páginas de delante. Cada entrada guarda también de qué página venía (`dbPrev`), para que el gesto de volver pueda enseñar esa página antes de ir (§13).
  - **El historial de htmx, al cambiar de página sin htmx** (decisión del usuario del 2026-11-27). El deslizamiento (§13) pinta páginas sin pasar por una petición de htmx, así que hace lo que htmx haría: guarda la página que se deja con su contenido y su scroll (salvo si lleva `hx-history="false"`), marca su entrada para que htmx la restaure, y le dice a htmx cuál es la página actual. Sin esto, htmx guardaría la siguiente página que se deja con la ruta de la anterior, y Atrás enseñaría una página equivocada. Lo hace `window.dbHistory` (`static/js/navigation.js`), que lee y escribe las claves de `sessionStorage` de htmx: sigue la versión de htmx incluida (2.0.7) y se revisa al actualizarla. `dbBack` también le dice a htmx la página actual cuando abre el padre.
  - `#main_content` lleva `hx-history-elt`. La copia que htmx guarda al salir de una página y la petición que hace si al volver no la encuentra usan ese elemento, así que una página restaurada es el mismo fragmento que devuelven las rutas.
  - `dbBack` también pone el scroll arriba, como pide esta sección.
  - Una página cuya página hija escribe datos que ella pinta no guarda copia: lleva `hx-history="false"`, y al volver se pide de nuevo. Por ahora, solo la ficha de receta, por su buscador de ingredientes (§6, §9.7; decisión 2026-11-06).
  - **El estado de la vista va en la URL** (decisión del usuario, 2026-11-15). Al volver, una página tiene que aparecer como se dejó: en la pestaña y subpestaña en que estaba y con lo que mostraba. La copia de htmx no basta, porque no guarda el valor de los campos (`.value`), y además vuelve a lanzar los `hx-trigger="load"` de la página. Si la copia falta, htmx pide la URL tal cual. Por eso:
    - Cada cambio de vista que no es cambiar de página (una pestaña o un filtro de Food, la conversación de DiaBot) **sustituye** la URL de la entrada actual (`history.replaceState` o la cabecera `HX-Replace-Url`), sin añadir una entrada nueva. La ruta de la página acepta esos parámetros y la pinta directamente en ese estado.
    - Las páginas con ese estado no guardan copia (`hx-history="false"`): al volver se piden de nuevo con su URL, y salen con los datos al día. Hoy son `Food` y DiaBot.
    - **Lo que escribe el usuario no va en la URL** (es dato de salud y quedaría en el historial del navegador). El texto del buscador de Food se guarda en `sessionStorage` junto a la URL a la que pertenece, y solo se recupera al volver a esa entrada con Atrás (`popstate`). Si se abre Food de nuevo (la barra inferior, un botón), empieza vacío.
  - **El carrito tiene Back** (`back_js("/menu")`). Vuelve a la página desde la que se abrió (DiaBot, Food, Menu…) en el estado en que estaba.
- **Excepción**: una navegación concreta puede conservar la posición de scroll (o aterrizar en otro punto) **solo si el usuario lo pide explícitamente para ese caso**. Cuando eso ocurra, se documenta aquí el caso y el motivo, siguiendo el procedimiento de "Convenciones faltantes" de `CLAUDE.md`. No es una excepción que pueda decidirse componente a componente.
  - **Carrito desde DiaBot** (pedido por el usuario, 2026-11-15). Los botones de DiaBot que abren el carrito (el del carrito de la cabecera y `Review`) lo abren con la parte de arriba de la tarjeta de la comida elegida en `Add to` a la vista (la hora y el nombre), justo debajo del logo. Así se ve directamente la comida de la conversación. Con `New meal` o `No meal`, o si la tarjeta no está, se abre arriba (`dbOpenCartFromAssistant`, `static/js/assistant.js`).
- No se consideran cambio de página, y por tanto **no** resetean el scroll, los refrescos parciales que reemplazan solo un bloque de la página actual sin cambiar de pantalla (por ejemplo `hx_target="#food-list"` al escribir en un buscador, o el re-render de una fila tras editarla).

## 6. La interfaz muestra exactamente lo que se guardaría

**Regla general** (decisión 2026-09-18): lo que un control muestra tiene que ser **exactamente** lo que se guardaría en la base de datos si la entidad se confirmara en ese instante. Un control no puede mostrar un valor que la fila no tiene.

Esto extiende `code_conventions.md` §7.14 ("Defaults mostrados en la interfaz", decisión 2026-09-11) de los defaults al estado completo del formulario: §7.14 obliga a que un default visible esté ya persistido; esta sección obliga además a que **ningún** estado visible mienta sobre la fila, tenga o no un default detrás.

Consecuencias:

- **Un campo de tres estados se pinta con un control de tres estados.** Una columna `BOOLEAN` nullable donde `NULL` significa "sin dato" no puede pintarse como un checkbox de dos posiciones: un checkbox vacío se lee como `False`, y `False` ("no estaba pesado") no es lo mismo que "no lo sé". Lo mismo vale para una lista cerrada que admite "no indicado": su `<select>` tiene una opción vacía propia (`- Not given`), distinta de cualquier valor. Hoy no queda ningún campo de tres estados en las porciones: `strictly_weighed` (decisión 2026-09-18) pasó el 2026-11-12 a la lista `amount_method` (U2, `study_conventions.md` §6.3), y `macros_quality` dejó de ser de la porción el 2026-10-09. Desde el 2026-11-28 los usan `High fat` y `High protein` de la comida sin detalle (§9.6). Allí el control es un **selector de tres opciones**, `—` (no indicado), `No` y `Yes`, siempre visibles: tres botones de radio en una caja blanca con el borde `line` de los campos del carrito. La opción elegida se marca con fondo `control`, y `Yes` con el color de su macro (§8). Empieza en `—` (`TriStateSegment`, `components/food/rescue.py`; se mueve a un módulo común cuando lo use otra pantalla). Al ser radios, el formulario envía `""`, `false` o `true` sin script.
- **Un valor que el usuario no ha introducido no se pinta como introducido.** Si no hay valor fiable, el control muestra un estado "sin elegir" explícito (§7.14), no el primer valor del enum ni un cero de relleno.
- **Un cálculo que la interfaz muestra pero no persiste debe decir que no se persiste**, o no mostrarse. Mostrar un número que parece guardado y no lo está es el mismo engaño con otra forma.
- La regla aplica igual al estado que se muestra **después** de una acción: si un refresco parcial (§9.5 de `code_conventions.md`) repinta una tarjeta, lo repintado tiene que ser lo que hay en la fila, no lo que el cliente supone que quedó.

## 7. Platos dentro de un evento (decisión 2026-09-19)

Esta sección describe cómo se presenta en la interfaz la subdivisión de un evento en tandas (platos). El modelo de datos, la herencia del offset y la regla del nombre derivado están en `measurement_conventions.md` §4.6; aquí solo se fija lo visual y el flujo.

Principio rector: **la funcionalidad no debe notarse cuando no se usa**. Una comida de un solo plato tiene que verse y manejarse exactamente igual que antes de existir las tandas, sin un click de más. Excepción: desde el 2026-10-10 la cabecera de tanda se muestra también con un solo plato (§7.2), para que el offset común esté siempre en el mismo sitio.

### 7.1 La sección se llama `Plates`

Dentro de la tarjeta del evento, el bloque que antes se titulaba `Ingredients` pasa a titularse **`Plates`**, y en vez de una lista plana de filas contiene un bloque por tanda. Orden de la tarjeta, de arriba abajo:

```text
EventHeader (nombre + borrar; hora, fecha y tipo de comida en píldoras)
MacrosSummary
Plates
  ┌ cabecera de tanda ──────────────────────────┐
  │ Arroz, Pechuga                            🗑 │
  │ When eaten [ +0 ] min [Apply all]            │
  │   IngredientRow                              │
  │   IngredientRow                              │
  └──────────────────────────────────────────────┘
  ┌──────────────────────────────────────────────┐
  │ Yogur                                     🗑 │
  │ When eaten [ +45 ] min [Apply all]           │
  │   IngredientRow                              │
  └──────────────────────────────────────────────┘
Meal ended [ --:-- ] [Now]   (cada tanda menos la última lleva al pie Plate ended, §7.16)
[ + Add plate ]
Before you confirm: Eating out | Insulin (+ zona) | NotesSection
ConfirmSection (Eaten + Confirm meal)
```

Cada tanda es un bloque visualmente separado, no un simple texto entre filas: al leer la tarjeta tiene que verse de un vistazo dónde empieza y acaba cada plato.

**Orden y fila de ingrediente** (decisión 2026-10-10, rediseño del carrito). La tarjeta se lee de arriba abajo en el orden en que se usa: qué comida es, qué lleva, lo que importa antes de comer y la confirmación. Por eso `Eating out` e `Insulin` bajan de la cabecera a un bloque *Before you confirm*, junto a las notas, y borrar la comida pasa a la cabecera, al lado del nombre.

Cada `IngredientRow` muestra el nombre con su papelera, una línea con la preparación (`raw · fridge · +15 min`, o `Preparation not set` si no hay ninguna), la cantidad con su unidad, los gramos que salen y `Adjust`, y debajo `From` (`Amount from`: cómo se obtuvo la cantidad, U2), que se cambia a menudo y por eso queda a la vista. Su aspecto está en §9.5. Todo lo demás está en el pop-up **`Adjust`** de esa fila (`IngredientSettingsModal`): la preparación (`cooking`, `final_state`, `conservation`), `Weighed cooked`, el offset propio del ingrediente y el selector `Move` (§7.5). El pop-up es el sitio para corregir desde el carrito una preparación mal puesta u olvidada.

**Cambiar el alimento** (decisión del usuario del 2026-11-29). Para cuando DiaBot, o el usuario, eligió un alimento que no era (la lubina al horno en vez de la cruda). Al principio de `Adjust`, una sección plegada `Change food` con un buscador. Con texto, salen los alimentos y platos que el usuario puede ver (como en el rescate, §9.6, sin añadidos rápidos) y, debajo, `From Ciqual` y `From Open Food Facts`.
- Elegir uno de los suyos cambia el alimento de esa fila y conserva lo demás: los gramos, la tanda, la preparación, `Weighed cooked` (solo si el alimento nuevo tiene factor de cocción), la madurez (solo si es fruta), el offset, `From` y la receta base de la que venga (`measurement_conventions.md` §4.7). Si el alimento nuevo ya está en la tanda con la misma clave, se suman (§4.6.4). La tarjeta se repinta.
- Elegir uno de Ciqual u Open Food Facts abre su formulario de alimento precargado; al guardarlo, el alimento se crea y sustituye a la fila, y se vuelve al carrito. Nunca se crea un alimento sin revisarlo.
- El alimento que deja la fila: si era un añadido rápido, se borra, porque solo existe a través de su porción (`code_conventions.md` §11.2.3); si era un alimento o plato provisional (`To review`) y ya no lo usa ninguna comida, receta ni tupper, también se borra, con sus favoritos y etiquetas. Un alimento revisado no se toca.
- Vale en comidas planificadas y en las del histórico (§9.14); en una confirmada se recalculan sus métricas guardadas (`measurement_conventions.md` §6.9.3).

**Preparación por confirmar** (decisión del usuario del 2026-11-24). Para que la preparación se ponga sin abrir `Adjust`, que daba pereza, sin hacer el carrito denso.

- **Cuándo sale.** En una fila de una comida con `cooking` o `conservation` sin dato, debajo de la línea de preparación. Solo salen los campos que faltan: lo puesto en la ficha (§9.4) o por DiaBot no se vuelve a preguntar. La conservación solo sale en los alimentos que la llevan (cereales, tubérculos, legumbres, fruta y platos; `study_conventions.md` §2.1, 2026-12-02); en esos mismos alimentos es el único sitio donde se ofrece, también en `Adjust`, en *Preparation* de la ficha y en los ingredientes de una receta, salvo que la porción ya tenga una, que se puede borrar. La textura final no sale, porque nace con el estado inicial del alimento (`measurement_conventions.md` §6.11), ni tampoco la madurez de la fruta: las dos se cambian en `Adjust`. No sale en un añadido rápido, que no tiene alimento del que sacar opciones.
- **Qué ofrece.** Por campo, una línea con su nombre (`COOKED`, `KEPT`, como en DiaBot, §9.11) y **dos** píldoras con las mismas etiquetas que DiaBot (`Boiled`, `Fridge`…), la más probable primero (orden en el punto siguiente). Si un campo no tiene ninguna opción, no sale; si no sale ninguno, el bloque tampoco.
- **De dónde salen las dos opciones**, de lo más concreto a lo más general, completando hasta dos sin repetir: (1) los valores que más veces ha tenido **ese alimento** en las comidas confirmadas del usuario de los últimos 90 días, el criterio de lo habitual de DiaBot (§9.11); (2) los de los alimentos del usuario con el **mismo subtipo** (`catalog.subtype`, o `manual_intake.subtype` en un plato); (3) en un alimento de `catalog`, los de su **misma categoría**. Un plato sin subtipo se queda en (1). Las empatadas, la más reciente primero.
- **Marcada de antemano.** La primera opción de cada campo sale ya elegida (en tinta, como una píldora elegida de DiaBot) y las demás en `control`. Elegir es local: tocar otra cambia la elegida y tocar la elegida la desmarca, sin enviar nada.
- **El tick.** Debajo de las opciones, un botón con un ✓ (`aria-label` "Confirm preparation"). Es lo único que guarda: escribe a la vez los campos del bloque que tienen una píldora elegida, y uno desmarcado se queda sin dato. Desmarcar un campo y dar al tick quiere decir "ninguna de estas" (decisión del usuario del 2026-11-28): el bloque no vuelve a salir al repintar la tarjeta para preguntar ese campo, igual que tras `Dismiss` y con la misma clave del navegador (`prep_dismissed_{id de la fila}`); si el guardado falla, se olvida y el bloque se queda. Mientras se guarda, el bloque se pliega y se desvanece (§10) y después se repinta la tarjeta, porque guardar puede fusionar la fila con otra igual de la tanda (`measurement_conventions.md` §4.6.4). Lo que se ha guardado se lee en la línea de preparación, y cambiarlo ya es en `Adjust`.
- **Descartar** (decisión del usuario del 2026-11-24, que sustituye a "sin tick, se queda", del mismo día). Arriba a la derecha del bloque, un botón redondo con el icono de descartar (`static/images/content/dismiss.svg`, un aspa en un círculo; `aria-label` "Dismiss…", `title` `Dismiss`) quita el bloque sin guardar nada: los campos siguen sin dato. Se recuerda **en el navegador** (`localStorage`, clave `prep_dismissed_{id de la fila}`), así que el bloque no vuelve al repintar la tarjeta. Es una comodidad de la interfaz, no un dato del estudio, y por eso no va a la base de datos: otro navegador lo vuelve a mostrar, y una fila nueva (también la que sale de una fusión) también. Sin tick ni `Dismiss`, el bloque sigue en la fila como recordatorio hasta que se confirma o se pone la preparación en `Adjust`.
- Lo habitual nunca se guarda solo: marcar de antemano no escribe nada, y la preparación solo se guarda con el toque del usuario en el tick (§9.11, "Lo habitual solo ordena").

- La preparación se guarda con un botón (`Save preparation`), con los tres campos juntos. Un campo en `Not set` se guarda como `NULL` (§6). Los tres son parte de la clave única, así que guardar puede fusionar la fila con otra de la misma tanda (`measurement_conventions.md` §4.6.4), y por eso se repinta la tarjeta entera.
- En una fruta (alimento de `catalog` con categoría `fruits`), el grupo añade `Ripeness` (`unripe`, `ripe`, `overripe` o `Not set`), que se guarda con el mismo botón y también es parte de la clave (decisión del usuario, 2026-11-12; `study_conventions.md` §6.3). La línea de preparación de la fila la muestra, y la marca de diferencias entre dos filas del mismo alimento también.
- Al abrirse, el pop-up pone el foco en su propia tarjeta y no en el primer campo: en el móvil, un selector con el foco abre su lista solo (`components/modal.py`).
- Los demás controles del pop-up se guardan solos al cambiar, como antes. Cuando el cambio repinta la tarjeta, el pop-up se vuelve a abrir (`static/js/cart_units.js`). No se reabre si se estaba cerrando, ni si su fila ha desaparecido por una fusión o un movimiento.

Las tandas se pintan en el orden que fija `measurement_conventions.md` §4.6.1 (`offset_minutes NULLS LAST, id`), no en orden de creación.

### 7.2 Cabecera de tanda: cuándo se muestra

La cabecera se muestra **siempre**, también con una sola tanda sin nombre (decisión 2026-10-10; sustituye al criterio del 2026-09-19). Así el offset común de la tanda y su `Apply all` están siempre en el mismo sitio, y la comida de un solo plato se maneja igual que la de varios.

Hasta el 2026-10-10 la cabecera solo se mostraba con dos o más tandas o con una tanda con nombre propio; con una sola tanda sin nombre se ocultaba y `Apply all` bajaba a cada fila. Se cambió al rediseñar el carrito: tener `Apply all` en dos sitios distintos según el caso confundía más que el espacio que ahorraba.

**Lo que sí se pinta siempre** es el marco de la sección: el título `Plates` y el botón `+ Add plate` (decisión 2026-09-19, confirmada al probarlo). La versión inicial de esta sección decía que con una sola tanda no se pintaría "nada de tandas"; al verlo en uso se prefirió mantener el marco visible, porque deja el acceso a crear una segunda tanda siempre a mano y no estorba. Lo condicional es la cabecera, no la sección.

### 7.3 Contenido de la cabecera

En una línea, el **título** con **`Save as recipe`** (solo si la tanda tiene ingredientes, §7.13) y **borrar tanda** a la derecha; debajo, el **offset de la tanda** y **`Apply all`**.

- El **título** es el nombre de la tanda (propio o derivado, §4.6.3) y se edita igual que el nombre del evento, con el mismo control.
- El **offset de la tanda** es un input numérico editable en la propia cabecera. En pantalla se llama **`When eaten`** (decisión del usuario del 2026-12-12: `Offset` era jerga), igual que el del ingrediente en `Adjust`, en el pliegue de *Before you confirm* (`When eaten · <tanda>`) y en la lista de campos (§9.27); `offset` sigue siendo el nombre interno. Es el valor que heredarán los alimentos que se añadan después a esa tanda. Se puede dejar vacío, igual que el de un ingrediente: significa offset desconocido (`measurement_conventions.md` §4.5). Un offset sin valor se muestra como campo vacío, nunca como `0`.
- **Minutos u hora** (decisión del usuario del 2026-11-15, `measurement_conventions.md` §4.5.1). Junto al offset, un botón pequeño alterna entre minutos y hora: en minutos el campo es el entero de siempre; con hora, un `<input type="time">` con la hora exacta. El botón lleva el nombre de la forma a la que cambia (`Time` o `Min`) y al pulsarlo guarda el cambio: a `min` borra la hora y deja el entero; a `time` guarda como hora `meal_time + offset` (si no hay offset, no hay nada que guardar: el botón solo cambia de campo, en los dos sentidos, y el navegador recuerda que se eligió la hora —`localStorage`, clave `offset_view_{id del control}`, `static/js/cart_offset.js`— para que un repintado o una recarga no la deshagan; decisión del usuario del 2026-11-28). Con hora, al lado se muestra el offset que resulta (`+45 min`, o `out of range`). El pop-up `Adjust` del ingrediente lleva el mismo control.
- **Dónde van los botones.** `Apply all` va justo detrás del offset y de `Time`, a la izquierda, en tinta; guardar como receta y borrar quedan arriba a la derecha, junto al nombre, para no pulsarlos sin querer (decisión del usuario del 2026-11-28).
- **`Apply all`** propaga ese offset a **todas las porciones de la tanda**, en la forma activa: con hora, escribe la hora y su offset en todas. Existe porque cambiar el offset de la tanda no reescribe sus filas (§4.6.2): es la acción explícita para decir "esta tanda entera se comió 15 minutos más tarde". Va destacado con color, junto al input de offset.
- **Borrar tanda** está bloqueado mientras tenga ingredientes (§4.6.5); la interfaz pide moverlos o borrarlos antes, no los arrastra a otra tanda por su cuenta.

### 7.4 `Apply all`

`Apply all` está **solo en la cabecera de la tanda**, junto a su offset, y nunca en las filas: con muchos ingredientes, un botón por fila satura la interfaz haciendo exactamente lo mismo. Como la cabecera se muestra siempre (§7.2), no hay ningún caso en que tenga que bajar a las filas. Cada ingrediente conserva su propio offset en el pop-up `Adjust` (§7.1), sin `Apply all`.

### 7.5 Mover un ingrediente de tanda

Cada `IngredientRow` lleva un control **`Move`** junto a su papelera (decisión del usuario del 2026-11-29; antes estaba en el pop-up `Adjust`): un icono de dos flechas, arriba y abajo, con encima un selector nativo invisible con las tandas del evento más la opción `+ New plate` (`MovePlateIcon`, `components/cart/cart_shared.py`). La ficha de receta usa el mismo icono (§9.7). Al elegir una tanda, la fila se mueve (`UPDATE plate_id`); al elegir `+ New plate`, se crea la tanda y la fila se mueve a ella. Mover no cambia el `offset_minutes` de la fila (§4.6.5).

### 7.6 `+ Add plate`

Botón **debajo de la última tanda y encima del bloque *Before you confirm* (`NotesSection`) y de `Confirm meal`**, a ancho completo, para que se lea como acción del evento y no de una tanda concreta.

### 7.7 Selector de tanda al añadir un alimento

En la pantalla de añadir alimento, **junto al selector de comida (meal selector) va un segundo selector: el de tanda**. Lista las tandas del evento por su nombre más la opción `+ New plate`, que crea la tanda en el momento y la deja seleccionada.

- Viene preseleccionada **la tanda de la última porción añadida al evento**, no la primera: montando el segundo plato se añaden varios alimentos seguidos al mismo. Si ninguna tanda tiene ingredientes todavía, la creada más recientemente.
- **No hay una opción de "tanda por defecto"**: el selector siempre muestra una tanda concreta seleccionada. Una opción genérica obligaría al usuario a adivinar dónde va a caer el alimento, que es justo lo que §6 prohíbe. El criterio de preselección es **el mismo** que aplica `ensure_default_plate` cuando la petición llega sin `plate_id`, de modo que lo mostrado y lo que ocurre coinciden.
- El alimento entra con el `offset_minutes` de esa tanda ya puesto (§4.6.2). En el flujo normal no se toca ningún offset.
- **Se muestra siempre que el evento tenga al menos una tanda**, aunque sea una sola y sin nombre (decisión 2026-09-19, corrige el criterio inicial de ocultarlo en ese caso): con una sola tanda sigue siendo el único sitio desde el que mandar el alimento a una tanda nueva. Solo queda vacío cuando no hay evento del que listar tandas —ninguno seleccionado, `New Meal`, o un evento que ya no está en el carrito—.
- **Se pinta ya en la carga de la página**, con las tandas del evento que el selector de comida muestra seleccionado, y se repinta al cambiar de comida. Si solo se rellenara al cambiar de comida, el selector estaría vacío justo en el caso más común: entrar y añadir un alimento a la comida que ya venía elegida.
- El selector viaja en el `hx-include` de los botones de añadir, junto al de comida: un alimento tiene que saber a qué tanda va, no solo a qué evento. Si no se está mostrando, la petición sale sin `plate_id` y eso significa exactamente "la tanda por defecto".
- **Una comida creada al añadir queda elegida** (2026-11-08). Si se añade algo sin comida elegida, la ruta crea una y responde además con el evento `mealCreated` (`HX-Trigger`, `{"id", "label"}`). `static/js/meal_selector.js` la añade al selector de comida, la deja seleccionada y lanza su `change`, que repinta el selector de tanda. Sin esto, cada añadido seguido sin recargar creaba una comida distinta, y el selector mostraba "sin comida" cuando ya existía una (§6). Lo emiten `/add_food`, `/add_manual_intake`, `/add_recipe` y sacar de la nevera; las rutas que redirigen (`/food/log`, `/food/quick_add`) no lo necesitan, porque la página se vuelve a pintar.

- **Con una receta** (decisión 2026-11-05). Una receta de una tanda se puede añadir a la tanda elegida. Una de varias tandas crea las suyas: en su ficha no se dibuja el selector de tanda y, desde el `+` de la lista de Food, entra como tandas nuevas e ignora la elegida (§9.7).

### 7.8 Agrupación de filas iguales

La agrupación visual de porciones del mismo alimento (`group_portions`) se hace **dentro de cada
tanda** y **por forma de preparación y de pesada**, con la misma clave que la unicidad de §4.6.4
de `measurement_conventions.md` (`cooking`, `conservation`, `final_state`, `is_cooked_weight`):
agrupar ignorándola colapsaría en una fila los 100 g de arroz hervido y los 50 g de arroz frito,
y editar la cantidad los consolidaría en uno solo.
Cuando una tanda tiene **dos o más filas del mismo alimento**, cada una marca en pequeño, junto a
su nombre, **los valores que difieren** de la otra (solo esos, no todos siempre), para que se
entienda por qué están separadas. La diferencia de pesada se marca como `Weighed: raw` /
`Weighed: cooked`. Como la casilla `Cooked weight` es parte de la clave, al pulsarla en el
carrito se repinta la tarjeta entera, no solo el resumen de macros: puede fusionar dos filas o
cambiar las marcas de diferencia.

### 7.9 Ancho en móvil

La tarjeta del evento mide `w-[90vw]` en móvil (~325 px en un teléfono de 360 px, ~350 px en uno de 390 px; antes `w-xs`, 320 px fijos, que dejaba márgenes laterales excesivos y el selector de unidad se salía), así que la cabecera de tanda es el elemento con más riesgo de desbordar. Reglas:

- El **título** es el único elemento elástico: `min-w-0` + `truncate`. Si el nombre derivado es largo, se corta con puntos suspensivos; no empuja a los controles fuera de la tarjeta.
- El grupo **offset + `Apply all`** lleva `shrink-0`, con el input estrecho (signo y tres dígitos bastan por el rango `-300..300`) y el botón compacto.
- Si en el ancho más estrecho aun así no entra, la cabecera **envuelve a dos líneas**: título arriba; offset, `Apply all` y acciones abajo. Nunca scroll horizontal, nunca botones recortados.
- El offset en minutos es un entero que admite negativos: `type="number"` sin `inputmode`, por la excepción de §4. La hora exacta se guarda al salir del campo, como la hora de la comida (§4).

Esto se verifica en el navegador en el ancho real, no por inspección del código.

### 7.10 Dos controles que refrescan la misma tarjeta deben sincronizarse

Cuando un botón y un input **refrescan el mismo target** y pueden dispararse casi a la vez, el botón lleva `hx-sync="#<id del input>:replace"`.

El caso que lo motiva (2026-09-19): escribir en el offset de la cabecera y pulsar `Apply all` sin salir antes del input dispara el `change` del input por el blur **y** el click del botón. Las dos peticiones reemplazan la tarjeta con `outerHTML`; el primer swap borra del DOM el elemento de la segunda, su `htmx:afterRequest` deja de llegar al listener global de `page_loading.js` —que cuenta peticiones pendientes para decidir cuándo ocultar el overlay— y **la capa de carga se queda encendida indefinidamente**. Con `replace`, la petición del botón cancela la del input y solo queda un swap.

La regla es general, no de las tandas: cualquier par de controles que compitan por el mismo `hx-target` con `outerHTML` tiene este fallo latente.

### 7.11 Un refresco parcial no mueve el scroll

Complementa §5 ("la regla no cubre los refrescos parciales"): además de no resetear el scroll al inicio, un refresco parcial debe **conservar** la posición exacta que tenía el usuario.

No basta con no tocarlo desde el código: al reemplazar la tarjeta entera con `outerHTML` desaparece del DOM el nodo que tenía el foco —un botón como `Apply all` no tiene `id` que htmx pueda restaurar— y el navegador puede reposicionar la página por su cuenta. Por eso el carrito guarda `window.scrollY` en `htmx:beforeSwap` y lo restaura en `htmx:afterSwap` y `htmx:afterSettle` para sus targets (`cart_card_event_*`, `cart_events_list`, `cart_body`), en `static/js/cart_units.js`.

Lo mismo vale para una caja con scroll propio dentro de lo que se repinta: la lista de alimentos de la barra de DiaBot conserva su posición y las tandas abiertas al elegir una preparación o al repintarse la barra (`static/js/assistant.js`, 2026-11-25).

### 7.12 Idioma

Toda la interfaz de la web se escribe **en inglés** (`Plates`, `Apply all`, `Move`, `+ Add plate`, `+ New plate`): textos, etiquetas, placeholders, mensajes de validación, mensajes públicos de error (`errors.py`, `error_conventions.md` §2), avisos del cliente (`app_toast.js`) y las páginas de acceso. El atributo `lang` de las páginas es `en`. Lo que introduce el usuario no se traduce: el nombre derivado de una tanda sale de los nombres de los alimentos, que están en el idioma en que se guardaron, y los alias del parser de macros ("hidratos", "azúcar") son datos de entrada, no interfaz (decisión 2026-10-09).

**Palabras llanas, no las internas** (decisión del usuario del 2026-12-12, tras revisar la app con ojos de quien empieza). La interfaz nunca enseña un valor interno ni un identificador: un tipo de comida se escribe con `MEAL_TYPE_LABELS` (`components/meal_types.py`: `Afternoon snack`, nunca `Afternoon_snack`), una comida sin nombre tiene de placeholder `Name this meal` (nunca `Intake event #12`), y un concepto de medida se dice como lo diría quien come: `When eaten` en vez de `Offset`, `On your plate` en vez de `To plate`, `Left over` en vez de `Will be saved`. El nombre interno sigue en el código y en estas convenciones.

Queda **pendiente de decisión** la internacionalización de la web (español/inglés a elección del usuario): no existe convención de i18n, los literales están incrustados en los componentes, y la parte cara no es traducir la interfaz sino decidir qué pasa con el contenido (nombres del catálogo, métodos de cocción, tipos de comida). Escribir los literales nuevos en inglés no cierra ninguna puerta a esa decisión.

### 7.13 Guardar una tanda o una comida como receta

Decisión 2026-11-05; sustituye a la versión provisional del 2026-10-18.

**Dónde está**

- `Save as recipe` en la cabecera de cada tanda con ingredientes (§7.3). Una tanda vacía no tiene nada que guardar.
- `Save meal as recipe` en la cabecera de la comida, como icono de marcador junto a borrar (decisión del usuario del 2026-11-28, §9.5), siempre que alguna tanda tenga ingredientes (decisión del usuario del 2026-11-29, que sustituye a "solo con dos o más"): así se guarda la comida entera como receta compuesta, también con una tanda. En la tanda es el mismo icono, junto a su papelera.
- Los dos abren un pop-up con el nombre editable, ya relleno: el nombre visible de la tanda o, en la comida, el suyo o el de su primera tanda con ingredientes. Si el nombre está repetido, el pop-up se ha cerrado al pulsar y sale el aviso; al reabrirlo conserva lo escrito, para corregirlo.

**Qué se guarda** (`services/recipe.py`), en una transacción

- Una receta personal (`code_conventions.md` §11.4.1) en favoritos, con el `meal_type` del evento. Un rescate lo deja vacío, porque una receta no puede ser de rescate.
- La tanda da una receta de una tanda. La comida da una tanda por cada una con ingredientes, en el orden de `measurement_conventions.md` §4.6.1 y con su nombre, y omite las vacías.
- Cada porción con su cantidad, preparación, `amount_method` e `is_cooked_weight`. El offset y la madurez de una fruta no se copian: una receta no tiene madurez (`study_conventions.md` §6.3). La tanda y la comida no cambian.

**Cuándo no se guarda** (todas con su status por el canal de errores, `error_conventions.md` §7.1)

- Si hay un **añadido rápido**, no se guarda nada (`409`): no se reutiliza ni puede ser ingrediente (`code_conventions.md` §11.2.3).
- Si el usuario ya tiene una **receta personal con ese nombre** (`409`), un nombre vacío o demasiado largo (`422`), si no hay ingredientes (`409`) o si ya no existe (`404`).
- Si la comida ya está confirmada (`409`). El carrito solo muestra comidas `planned`.

**Al repetirlo**: la segunda petición choca con el nombre que tomó la primera y responde `409`.

**Después de guardar** el usuario se queda en el carrito: se cierra el pop-up y sale el aviso `Recipe saved`.

### 7.14 Confirmar: lo comido por tanda y las sobras (decisión 2026-11-07)

- Encima de `Confirm meal` hay un campo `Eaten` **por cada tanda con ingredientes**, con el nombre de la tanda si hay más de una. Vacío significa que se comió entera (`All of it`). Se escribe en **% por defecto** y dos pastillas eligen `%` o `g`; los gramos se comparan con el total de esa tanda (`measurement_conventions.md` §4.4). Al lado, la pastilla `Weighed` (casilla, desmarcada por defecto) dice si lo comido se pesó; desmarcada es a ojo (`eaten_method_<tanda>`, `study_conventions.md` §6.3, decisión 2026-11-21). Viaja con el borrador y con el pop-up de sobras.
- **Lo escrito en `Eaten` es un borrador**: se guarda en el navegador y vuelve tras recargar, hasta que la comida se confirma (`static/js/form_drafts.js`). Como el borrador se guarda por nombre de campo, el valor y la unidad llevan el id de su tanda (`ingested_value_<tanda>`, `ingested_unit_<tanda>`). Confirmado desde el pop-up de sobras, `mealConfirmed` lleva el id de la comida y `static/js/fridge.js` borra ese borrador.
- **Lo servido y lo que se va a comer** (decisión del usuario del 2026-11-21). El resumen `Meal macros` de la tarjeta muestra siempre lo servido (`Served`, cada macro con su total). En cuanto alguna tanda tiene en `Eaten` menos de toda la tanda, aparece además la línea `Eating` con los gramos y kcal que se van a comer, y cada macro pasa a mostrar lo que se va a comer con lo servido debajo (`of …`). Es solo un cálculo de la interfaz (`static/js/cart_eaten.js`) sobre los totales servidos de cada tanda, que el servidor pone en el resumen: no se guarda ni se envía nada. Sirve para pincharse según lo que se va a comer antes de confirmar, por ejemplo al apartar un tupper. Se usa la misma fracción que al confirmar (`measurement_conventions.md` §4.4). Un valor que el confirm rechazaría deja esa tanda entera en el cálculo, y el confirm dice por qué. La cobertura y los colores siguen calculándose sobre lo servido.
- Si todas las tandas se comieron enteras, `Confirm meal` confirma directamente.
- Si alguna no, aparece antes el **pop-up de sobras** (`cart_leftovers_modal`), sin haber escrito nada. Por cada una de esas tandas muestra lo que queda de cada ingrediente y pide, con los mismos controles que `Keep part in fridge` (§7.15): dónde guardarlo (pastillas `Fridge`, por defecto, `Freezer` o `Don't keep`, que llevan el id de la tanda en el nombre), en cuántos tuppers iguales (de 1 a 10; vacío es uno) y con qué nombre (vacío, el derivado de sus ingredientes). Su `Confirm meal` confirma la comida y guarda los tuppers juntos (`measurement_conventions.md` §4.8.5); `Cancel` lo cierra sin confirmar.
- Un error del plan de sobras sale dentro del pop-up; uno de lo comido, en el aviso global (`error_conventions.md` §7.1), y el pop-up sigue abierto.
- **Borradores en general** (`static/js/form_drafts.js`): un formulario con `data-draft-key` guarda lo escrito en el navegador y lo recupera en los campos vacíos. Se descarta al guardar: con un `HX-Redirect` o, en un formulario que se queda en la página, con el evento que nombra `data-draft-done-event`. El token CSRF nunca va en un borrador.

### 7.15 Guardar parte de un ingrediente en la nevera (decisión 2026-11-07)

Para lo que se cocina de golpe (pasta, quinoa): se añade al carrito con lo pesado antes de cocinar y, ya cocinado, se reparte entre el plato y la nevera.

- En el pop-up `Adjust` de cada ingrediente de una comida planificada, la sección `Keep part in fridge`. Lo que se queda en el plato se dice de una de dos formas:
  - `In %`: el porcentaje del ingrediente que va al plato.
  - `Weighed`: el total cocinado (la olla) y lo que se pone en el plato, los dos pesados. La fracción es plato / total, exacta sin factores de cocción.
- La sección está **plegada**: se abre con su título, porque solo hace falta después de cocinar y abierta ocupa el pop-up.
- Debajo, dónde va el resto (`Fridge` por defecto o `Freezer`) y en cuántos tuppers iguales (vacío es uno). `Keep the rest` lo hace: la fila se queda con su parte, el resto va a tuppers nuevos (`measurement_conventions.md` §4.8.5), la tarjeta se repinta y aparece el aviso `Saved to the fridge`. Con `Weighed`, cada tupper lleva su parte del peso real.
- Los campos de `Weighed` solo se ven con esa opción marcada, con CSS (`group-has`), sin script.
- No se guarda como borrador: el reparto se decide en el momento (decisión del usuario, 2026-11-07).
- Es una acción en línea del carrito: un error sale en el aviso global (`code_conventions.md` §9.5).
- Borrar después la comida no deshace el reparto: lo guardado ya está en la nevera.

### 7.16 Hora de fin (decisión del usuario del 2026-11-26)

El dato y sus reglas están en `study_conventions.md` §6.3.

- **Dónde.** Al pie de cada tanda menos la última, `Plate ended`; y debajo de la última tanda, antes de `+ Add plate`, `Meal ended`, que es el fin de la comida y de su última tanda.
- **Cómo.** Una etiqueta, un `<input type="time">` y, justo al lado, un botón `Now` (`EndControl`, `components/cart/cart_components.py`). El campo guarda al salir de él si cambió (`blur changed`, §4), y vaciarlo borra el fin. `Now` guarda el minuto actual de un toque; los dos comparten la cola del contenedor (`hx-sync`, §7.10), así que pulsar `Now` mientras se escribía sustituye a lo escrito.
- **Quitar la hora** (decisión del usuario del 2026-11-28). En el móvil un campo de hora no se puede vaciar a mano, así que, cuando hay fin, a la derecha de `Now` sale un botón redondo con el icono de descartar (`dismiss.svg`, como en la preparación por confirmar; `aria-label` "Clear the … end time", `title` `Clear`) que lo borra. Vale igual en el carrito y en el histórico (§9.14).
- Un error (antes del inicio o en el futuro) sale en el aviso global, como el resto de acciones del carrito.

## 8. Superficies, contraste y colores

Decisión 2026-10-10 (rediseño de la interfaz, rama `feat/ui-refresh`). La web conserva su identidad: tonos cálidos, esquinas redondeadas, el logo y la isla de navegación inferior. Las superficies son de **cristal líquido** (vidrio esmerilado translúcido, como en iOS) sobre un fondo beige muy claro con manchas de color suaves. Todo se define una sola vez en `static/css/input.css`.

**Colores del tema**

| Token | Uso |
|---|---|
| `page` (`#fbf8f3`) | fondo base de la página (beige muy claro) |
| `wash-peach`, `wash-blue`, `wash-green`, `wash-sun` | manchas de color del fondo (`body::before`) |
| `surface` (`#ffffff`) | superficies sólidas: paneles desplegables y modales |
| `control` (`#f7f2ea`) | fondo suave de elementos no acristalados (etiquetas, hover) |
| `line` (`#e9e0d2`) | borde de los campos, filtros y separadores |
| `line-soft` (`#efe8dd`) | borde suave y elemento activo de la navegación |
| `muted` (`#8a7d6b`) | etiquetas de sección (`web_section_label`) |
| `ink` (`#2b2622`) | acción principal (`web_button_primary`) y botón de confirmar de los pop-ups |
| `danger` (`#b91c1c`) | botón de confirmar de los pop-ups que borran o archivan; un boli de insulina caducado (§9.9) |
| `warning` (`#c2410c`) | aviso de algo que está a punto de acabarse: un boli de insulina al que le quedan pocos días o pocas unidades (§9.9). Acordado el 2026-11-08 |
| `ice` (`rgb(176 214 226)`) | `wash-blue` opaco: junta de la tapa de los tuppers de la nevera y su escarcha (§9.8) |
| `ice-deep` (`rgb(140 196 224)`) | azul más frío del congelador: su tapa, su junta y su fondo (§9.8) |
| `macro-carbs` (`#e8a77f`) | hidratos en las gráficas de macros del histórico (§9.14) |
| `macro-proteins` (`#7fb6c9`) | proteína en esas gráficas |
| `macro-fats` (`#e3be6a`) | grasas en esas gráficas |
| `sport` (`#5f9e78`), `sport-deep` (`#3f7d59`), `sport-soft` (`#a3c9b1`) | el deporte (§9.24 y §9.25): su sombra y sus barras, sus iconos y textos, y los ratos activos sin entreno. Acordado el 2026-12-10 con `plan/bocetos/fitness.html` |
| `sleep-deep` (`#4f8aa8`) | el icono del sueño; su sombra usa `ice-deep` (§9.24) |
| `heart` (`#c98d86`) | la línea del pulso de un entreno (§9.25) |
| `lcd` (`#c3ccbe`), `lcd-ink` (`#1d231d`) | su pantalla y sus segmentos |
| `strip-tip` (`#e8b23a`), `blood` (`#c81e1e`) | la tira reactiva: la franja amarilla de la punta y la sangre que la llena |

**Clases**

- `web_glass` (utilidad): fondo blanco translúcido, desenfoque y saturación del fondo (`backdrop-filter`), borde blanco, brillo interior y reflejo diagonal. La usan `web_container` (tarjetas), `web_button` (botones), la barra inferior, el logo, el botón del carrito y la cabecera de Food.
- `web_glass_strong` (utilidad): el mismo cristal, más opaco y con más desenfoque. Es para barras con controles que quedan encima de contenido que se desplaza, como la cabecera de Food, para que lo que pasa por debajo no dificulte la lectura de los campos.
- `web_button_primary`: acción principal, sólida en `ink` y sin cristal. Como mucho hay una por pantalla.
- Los campos de texto (`web_input`) son blancos y sólidos, para que se lean bien. Excepción: en la cabecera, la etiqueta y *More details* de las páginas de crear (§9.1), lo que se rellena va sin caja ni fondo, también mientras se edita, con una línea discontinua debajo.

**Reglas**

- Un componente usa los tokens y las clases, nunca el hexadecimal. Para añadir un color hay que acordarlo antes.
- Los paneles desplegables y los modales son sólidos (`surface`) y no contienen elementos acristalados, porque dentro de un panel blanco el cristal no se distingue. Sus opciones usan `control` con borde `line`.
- **No se usa `filter` (`blur()`, etc.) en ningún elemento** (decisión 2026-10-10). Safari en móvil y en ordenador, y a veces Chrome, pintan costuras de color (una línea fucsia) en los bordes de las capas desenfocadas que están dentro del cristal. Para desenfocar lo que hay detrás de algo abierto se usa **una sola capa fija con `backdrop-filter`** entre el contenido y lo abierto. Por ejemplo, detrás de los menús de la cabecera de Food está `#food_menu_scrim` (`food_main.py`, `food_quick_create.js`). Mientras esa capa está visible, la cabecera desactiva su propio cristal, para que no haya un `backdrop-filter` dentro de otro y para que la capa fija cubra la pantalla y no solo la cabecera. Tampoco se usan trucos de capa (`translateZ(0)`, `backface-visibility`, `isolation`) para tapar costuras: no las arreglan y esconden la causa.
- No se anida cristal dentro de cristal: los botones que van dentro de una superficie acristalada, como los del rayo y el "+" de la cabecera de Food, son sólidos (`surface`). Safari pinta costuras de color con un `backdrop-filter` dentro de otro.
- Cada superficie de cristal crea su propio contexto de apilamiento, así que una lista desplegable dentro de ella queda por debajo de la superficie siguiente aunque tenga un `z-index` alto. Mientras la lista está abierta, `static/js/dropdown_layer.js` sube todos los antepasados que crean contexto de apilamiento. No hace falta marcar nada en el componente. Los que ya tienen un `z-index` propio, como la cabecera fija o la isla de navegación, no se tocan, salvo un `z-index: 0`, que solo encierra la lista y se sube igual. Un panel que contiene listas desplegables (como `Preparation` de una ficha o de un ingrediente de receta) no lleva `z-index` propio.
- **Una sola lista desplegable abierta a la vez** (decisión del usuario del 2026-11-29). Abrir una cierra la que estuviera abierta, y pasar el foco a otro campo también la cierra (`static/js/searchable_autocomplete.js`). No basta con el toque fuera: en el móvil, `inline_fields.js` cancela el toque para enfocar sin desplazar la página, y ese toque no llega como `click`.
- Por el mismo motivo, un elemento `fixed` dentro de una superficie de cristal se coloca respecto a esa superficie y no respecto a la pantalla. Por eso los pop-ups son un `<dialog>` abierto con `showModal()`, que el navegador pinta por encima de toda la página. El fondo oscurecido y desenfocado cubre así la pantalla entera. Se construyen siempre con `ModalLayer` / `ConfirmActionModal` y se abren y cierran con `open_modal_js` / `close_modal_js` desde Python, o con `dbOpenModal` / `dbCloseModal` desde JavaScript (`components/modal.py`, `static/js/modal.js`). Todos los pop-ups tienen el mismo diseño: el mismo fondo oscurecido y desenfocado, la misma tarjeta sólida y los mismos botones. Solo cambia el color del botón de confirmar: `modal_confirm_button(danger=True)` es rojo (`danger`) en los que borran o archivan, y en el resto es `ink`. La acción secundaria (No, Done) es `modal_secondary_button`. No se escriben colores ni clases de botón a mano dentro de un pop-up. **Excepción: el glucómetro, la báscula y el despertador** (§9.19, §9.20 y §9.22; decisiones del usuario del 2026-12-03). Son pop-ups con el mismo fondo (`MODAL_LAYER_CLS`) y se abre y cierra igual, pero sin tarjeta ni botones de pop-up: el aparato dibujado es el pop-up. **Volver atrás con un pop-up abierto** (2026-12-03): la copia que htmx guarda de la página para `Back` se guarda con todos los pop-ups cerrados, y uno restaurado abierto se cierra (`static/js/modal.js`). Si no, un `<dialog>` que se estaba cerrando al cambiar de página volvía invisible y abierto encima de todo y se quedaba los toques.
- Un elemento acristalado no lleva utilidades `shadow-*`, `bg-*` ni `border-*` que pisen el cristal.
- El fondo de color está en una capa fija (`body::before`), no en `background-attachment: fixed`, que Safari de iOS ignora. Por eso `body` es transparente y el color base va en `html`.
- El color de fiabilidad de los macros (`macro_color`, de verde a rojo) es un dato, no decoración, y no se sustituye por los colores de la paleta.
- **Colores de los macros** (decisión del usuario del 2026-11-28). Hidratos, proteína y grasas tienen un color propio en las gráficas: los tonos melocotón, azul y amarillo de las manchas del fondo, opacos y más intensos para que se lean sobre el cristal. Solo identifican el macro: no dicen nada de su fiabilidad, que sigue siendo `macro_color`.
- Rendimiento: el desenfoque es caro. Si una lista larga va lenta en móvil, la primera medida es quitar el cristal de sus tarjetas, no de los elementos flotantes. Aplicado el 2026-11-25: las filas de lista (`food_entry`) llevan el fondo del cristal, algo más blanco, sin `backdrop-filter`, y los botones de dentro no son `web_button`.

## 9. Estructura de las páginas

Decisión 2026-10-10 (rediseño de la interfaz, rama `feat/ui-refresh`). Cómo se montan las páginas, para que todas se lean igual. Los colores y superficies están en §8 y el movimiento en §10.

- **Hueco al final de cada página** (decisión del usuario del 2026-11-30). Lo último de una página tiene que poder subir por encima de la isla y del botón del carrito, no quedarse debajo. Lo da una sola regla para todas, en `input.css`: `#main_content` lleva abajo lo que llega la isla (`--island-reach`, §9.11) más el botón del carrito (5,5 rem en móvil, 7,5 rem desde `md`). Las páginas no ponen su propio margen inferior. El chat es la excepción: su cuadro de mensajes se apoya en la isla.
- **iOS y el teclado** (decisión del usuario del 2026-11-30). Safari puede dejar la vista desplazada al cerrarse el teclado, y entonces la isla y el carrito se quedan a media página y se deslizan con el scroll. `browser_tweaks.js`, solo en iOS, lo recoloca con un desplazamiento de un píxel de ida y vuelta cuando ningún campo tiene ya el foco y la vista sigue movida.

### 9.1 Páginas de crear y editar (alimento, plato, receta, añadido rápido)

Se construyen con los bloques de `components/food/food_widgets.py`, `food_forms.py` y `food_label.py`. No se monta un formulario a mano.

**Alimento, plato, añadido rápido y receta: una etiqueta nutricional** (decisiones del usuario del 2026-11-28). La receta no tiene etiqueta (sus valores salen de los ingredientes, que se añaden después), pero sigue el mismo lenguaje. El objetivo es que los campos no sean todos iguales ni haya una caja por campo.

- **Cabecera** (`FormHead`). A la izquierda, "‹ Back" (§5). A la derecha, qué se hace, como etiqueta de sección (`NEW FOOD`, `NEW DISH`, `QUICK ADD`). En las páginas de crear, a su izquierda, `Clear` (decisión del usuario del 2026-11-29): tras un pop-up de confirmación (`Yes` en rojo, no se puede deshacer) vacía todos los campos y borra el borrador (`dbClearForm`, `static/js/form_drafts.js`). `Caffeine` y `Alcohol` vuelven a `0`, como al abrir el formulario. Las casillas, como `Favorite`, y los campos ocultos que dicen adónde va el formulario (una receta, un chat) no cambian; la marca de un prefill sí se borra. Las páginas de editar no lo tienen. Debajo, el nombre como título (`_name_title_input`) y, bajo él, frases cortas con los datos que dicen qué es y de dónde viene (`HeadLine`), como la marca bajo el nombre de un paquete:
  - Alimento: `by` marca y `a` categoría `·` subtipo.
  - Plato: `from` origen y `a` subtipo.
  - Añadido rápido: `from` origen e `into` comida y tanda.
  - Receta: `for` tipo de comida principal; `also` los otros tipos, como palabras que se activan al tocarlas (`inline_toggle`: en `muted` con línea discontinua, o en `ink` y negrita); y `makes [ ] servings`. Debajo, una tarjeta `Notes` y, si no es un borrador de DiaBot, el aviso de que los ingredientes se añaden en la pantalla siguiente.
  - El origen va siempre aquí, en un sitio principal.
  - La comida y la tanda son los mismos selectores de Food (§7.7), separados, escritos en línea (`form_into`). Siguen fuera del `Form`; el formulario es `display: contents` y sus piezas se colocan con `order`.
- **La etiqueta** (`NutritionLabel`), una tarjeta:
  - Título `Nutrition` y, a su derecha, cómo rellenarla: `Fields | Type it`.
  - Debajo, una frase con a qué se refieren los valores, como el "por 100 g" de un paquete:
    - alimento: `per 100 g · serving [ ] g · package weight ⌄`;
    - plato: `per 100 g ⌄ · serving [ ] g · ⌄`, o `in one serving`;
    - añadido rápido: `in all [ ] g · how measured? ⌄`.
  - Raya gruesa; las filas en el orden de un paquete: `Energy`, raya media, `Carbohydrate` (más grande), `of which sugars` con sangría, `Fibre` como fila propia, fuera de los hidratos, como en las etiquetas europeas (decisión del usuario del 2026-11-29), `Protein`, `Fat` y `of which saturates`; raya media; `Caffeine` (mg) y `Alcohol` (g), a mano para añadirlos rápido, que en un formulario nuevo empiezan en `0` (`measurement_conventions.md` §6.6); raya media; y al pie, `Values from` (U1, study §6.3) y, en el alimento y el plato, `How sure` (`macros_confidence`, measurement §6.10). El añadido rápido no guarda esa confianza.
  - La cafeína y el alcohol son campos propios (`caffeine`, `alcohol`), no parte del texto de smart macros, y se pueden editar en los dos modos. Se refieren a lo mismo que los nutrientes: por 100 g, por ración o el total comido.
  - **Fields**: cada valor en su línea.
  - **Type it**: un campo donde se escribe todo de golpe, como el texto de smart macros. Las líneas de la etiqueta se rellenan solas con lo entendido y quedan solo para leer.
  - Lo único que se envía es el texto de smart macros (`<prefijo>_smart_macros_raw`), que el servidor interpreta como siempre (measurement §5.4). En `Fields`, `static/js/nutrition_label.js` escribe ese texto a partir de los valores; los valores no tienen `name`. Un valor que no es un número se marca y no se escribe.
  - El modo con el que se abre es el del usuario (decisión del usuario del 2026-11-28), guardado en su cuenta como la gráfica del histórico (§9.14): `users.label_mode`, `fields` (por defecto) o `type`. Cambiarlo en una etiqueta lo guarda al momento (`POST /food/label_mode`) y vale para todos los formularios y dispositivos hasta que se vuelva a cambiar. Es el modo que más usa, no un ajuste aparte.
  - En las páginas de editar, cada nutriente se envía con su propio nombre (`calories_100g`…), como los lee su ruta, y el texto de `Type it` solo sirve para rellenarlos. En el plato, al cambiar entre por 100 g y por ración, los valores se convierten en pantalla (`static/js/manual_intake_form.js`).
- **Lo que se rellena no lleva caja** dentro de la cabecera y la etiqueta:
  - Un valor es texto con una línea discontinua `line` debajo (`label_value`). Al pulsarlo se selecciona entero (`this.select()`). Mientras se edita sigue sin caja ni fondo: solo su línea pasa a `ink`. Vacío, muestra `–`.
  - Un texto (marca, categoría, subtipo, origen) es igual, en línea y sin caja (`inline_field`).
  - Una elección es el texto de lo elegido con `⌄` (`InlineSelect`), sobre un `select` nativo invisible, que abre el selector del móvil. Sin elegir, dice en gris qué falta (`not said`, `how measured?`), que es un estado propio (§6).
- **Lo que casi nunca hace falta va plegado** (`_optional_section`, un `<details>`): *More details* (en el añadido rápido, *Notes*), con una línea que resume qué hay dentro. Empieza cerrado. Se abre solo cuando ya trae datos, por ejemplo los que rellena el escáner. Dentro, lo mismo que la etiqueta, sin cajas:
  - Grupos (`DetailGroup`) con un título pequeño en `muted` (`Product`, `Health scores`, `Data quality`…).
  - Cada campo es una fila (`DetailRow`): su nombre a la izquierda y el valor escrito a la derecha (`label_value` o `InlineSelect`), separadas por `line-soft`.
  - Un texto largo (notas, descripción) es una línea que crece al escribir (`InlineNote`, `inline_note`).
- **Al final**, `Favorite` en su propia fila (`_favorite_row`), marcado por defecto en los formularios de alta, y una única acción principal a todo el ancho (`_form_submit`, `web_button_primary`: `Create food`, `Create dish`, `Add to meal`, `Create recipe`).

**Las páginas de editar** (alimento, plato y receta) son la página de crear con sus valores: la cabecera dice `EDIT FOOD`, `EDIT DISH` o `EDIT RECIPE`, no hay `Favorite` (se marca desde la ficha) y al final van `Cancel` y `Save changes`. Un alimento o plato por revisar (§9.3) lleva su aviso encima de la etiqueta.

**Sin saltos al escribir** (decisión del usuario del 2026-11-28). Tocar un campo de estos formularios lo enfoca donde está: la página no se desplaza para subirlo encima del teclado. `static/js/inline_fields.js` (compartido con el carrito, §9.5) cancela el foco del toque y lo da sin desplazar (`focus({ preventScroll: true })`); un arrastre no cuenta como toque. Si el navegador desplaza igualmente al abrirse el teclado, se devuelve la página a donde estaba durante 600 ms. Si el campo queda bajo el teclado, se ve al cerrarlo o desplazando a mano.

En todas:

- Los formularios no llevan etiquetas: se ponen desde la ficha (§9.4.1), también en lo que el usuario no puede editar.
- **Campos con autocompletado** (marca, subtipo, origen…; `static/js/searchable_autocomplete.js`, decisiones del usuario del 2026-11-28):
  - Si lo escrito no coincide con ninguna opción y el campo admite valores nuevos, `Add: '…'` va **el primero** de la lista, encima de las sugerencias.
  - Un valor nuevo cuenta como añadido (`<campo>__added`) si se eligió con `Add` o si lo trajo una precarga (escáner, Ciqual, DiaBot), y lo sigue siendo mientras el texto sea ese, aunque se toque el campo. Viaja con el borrador del formulario.
  - El campo no guarda una copia propia de lo escrito: lo guarda el borrador del formulario (§7.14), que se descarta al guardar. Así el siguiente formulario de alta sale vacío.
  - La lista es un panel sólido (`searchable_suggestions`): superficie `surface`, borde `line`, esquinas redondeadas y sombra suave. Las opciones son filas sin separadores que se marcan en `control`. `Add` lleva un `+` en `ink`, y lo escrito sale en negrita dentro de cada opción que lo contiene.

### 9.2 Inicio

Arriba, el logo en su isla, **en el flujo de la página** (decisión del usuario del 2026-12-12: fijo tapaba lo que pasaba por debajo al hacer scroll), y el saludo con el nombre de usuario (`Hi <usuario>`). Debajo, en este orden: la tarjeta de glucosa del día (§9.24; la primera desde el 2026-12-09, decisión del usuario), la comida en curso (*Current meal*, que abre el carrito) y su aviso de alimentos por revisar, el bloque `My day` de los registros del día (§9.18; arriba desde el 2026-12-03, decisión del usuario, para tenerlo a mano; se llamó `Study` hasta el 2026-12-12), las formas de añadir comida, la inyección y el rescate (`Log rescue` y `Log rough meal`, §9.6). Entre las formas de añadir comida está `From fridge`, que abre Food en la píldora `Fridge` (§9.8), con la comida en curso elegida en *Add to* como siempre.

**En el modo `quick`** (§9.27; decisión del usuario del 2026-12-12) no hay carrito, así que el inicio no ofrece lo que lo llena: en vez de `Add to your meal` va `Log a meal`, con un solo botón, `What did you eat?`, que abre Food. *Current meal* solo sale mientras quede una comida planificada que confirmar o borrar; sin ella no ocupa sitio.

**Alimentos por revisar** (decisión del usuario del 2026-11-21). Si el usuario tiene alimentos o platos provisionales (`code_conventions.md` §8.12, **Alimentos provisionales**), debajo de la comida en curso aparece una fila de aviso: `N foods to review` (`1 food to review` si es uno). Abre Food en la lista `To review`. Sin pendientes, la fila no existe.

**Comidas por confirmar** (decisión del usuario del 2026-12-10). Debajo de ese aviso, y con su mismo estilo, `Meals to confirm` si hay algo que contestar de los últimos 7 días. Abre en History el día más reciente. Sin número y sin notificaciones: desaparece al contestar, al saltar el día o al pasar los 7 días (§9.26). Se pide aparte cuando la página ya está (`MealGuessReminderSlot`, `GET /history/guess/reminder`; decisión del usuario del 2026-12-10): buscar el día repasa una semana entera y no debe retrasar el inicio. Mientras llega, su hueco no ocupa nada; si falla, la página sigue igual.

### 9.3 Food

- La cabecera es fija arriba (`sticky`) y usa `web_glass_strong` (§8). **Compacta** (decisión del usuario del 2026-11-29: con el aviso `To review` ocupaba más de media pantalla del móvil): en una sola fila, el botón del rayo, que abre el pop-up de rescate (§9.6), el buscador con el botón de las cartas (§9.13) y el menú "+" (DiaBot está en la isla, §9.11); debajo, el aviso `To review` en una línea baja, las píldoras, sus pestañas y el selector de comida (*Add to*), todos con poco relleno en móvil. Mientras el menú "+" está abierto, la capa `#food_menu_scrim` desenfoca el resto de la página (§8).
- **Filtros** (decisión 2026-11-06). Se ajustan con un botón negro dentro del buscador, a la derecha, que abre un pop-up (`ModalLayer`, §8, id `food_filters_modal`) con `Cancel` y `Confirm`, y `Reset` arriba a la derecha, que quita todos los filtros. Lo elegido es un borrador, también el `Reset`: solo `Confirm` lo aplica y refresca la lista; `Cancel` o pulsar fuera lo descartan. El botón solo aparece en las listas que tienen algo que filtrar y lleva una marca mientras hay un filtro activo, porque desde fuera del pop-up no se vería. Por ahora, solo `Recipes`, con el tipo de comida: una selección múltiple de píldoras, que busca entre todos los elegidos (`code_conventions.md` §11.7). Un filtro nuevo es un control en el pop-up y un campo oculto que incluyen las peticiones de la lista.
- El `+` de una receta la añade directamente: 1 ración, o entera sin raciones (§9.7).
- **Cinco píldoras**: `Search`, `Food`, `Recipes`, `Favs` y `Fridge` (decisión 2026-11-07: la nevera tiene píldora propia para que se llegue a ella de un toque, §9.8). En móvil van más juntas (`gap-1.5`) para que quepan las cinco. `/food?filter=fridge` abre la página en `Fridge`; otro valor es un `422`.
- **Lista `To review`** (decisiones del usuario del 2026-11-21). No es una píldora: con una sexta no cabían en móvil y sobrecargaba la fila. Mientras haya alimentos o platos provisionales, justo debajo del buscador aparece un aviso con el estilo del de Inicio, siempre en una línea (en móvil el texto baja a `text-xs` y se recorta si hace falta): `N foods to review` en ámbar y `Review ›`. Pulsarlo pone el filtro `review`, deselecciona las píldoras, oculta sus pestañas y marca el aviso con un borde ámbar; pulsar una píldora lo desmarca. La lista muestra los provisionales del usuario, los más recientes primero, con las **mismas tarjetas que el resto de Food** (`FoodCard`: `+`, favorito y pulsación larga), con la etiqueta `To review`, pero tocar una abre directamente su formulario de edición (`return_to=review`), con `Back` para salir sin cambios. Solo `Save` le quita la marca. Al guardar su formulario de edición salen de la lista. `/food?filter=review` abre la página en esa lista. Fuera de ella, un provisional lleva también la etiqueta `To review` en la lista de Food. Mientras haya alguno, el icono de Food de la barra inferior lleva un punto, que la barra pide aparte (`/menu/review_dot`) al cargar y con el evento `dbReviewChanged`, porque `render_page` no lee la base. Guardar el formulario abierto con `return_to=review` vuelve a la lista; abierto desde el chat, a la conversación (`return_to=assistant:<id>`). El aviso del formulario de un provisional ofrece **cambiarlo de tipo** si DiaBot se equivocó: `Make it a dish` en un alimento, y `Make it a food` en un plato, con el campo `Category*` de los formularios de alimento debajo del botón (`code_conventions.md` §8.12). Un error sale en el toast con su texto. Abre el formulario del nuevo, aún por revisar, con el mismo `return_to`. Debajo, `Make it a quick add` (decisión del usuario del 2026-11-22), para lo que no vale la pena guardar: abre un pop-up de confirmación (`ConfirmActionModal`, `Yes` en rojo, porque no se puede deshacer). Al aceptar, el provisional pasa a ser un añadido rápido en cada comida donde estaba y desaparece de Food (`code_conventions.md` §8.12). Sale el aviso `Now a quick add in your meals` y la página vuelve, sin recargar (`HX-Location`), a `return_to` (la lista To review, o el chat). Si no hay `return_to`, vuelve a la lista To review, nunca a las páginas del alimento, que ya no existe. Con `return_to`, `Back` vuelve también allí (la lista o la conversación), no a la página de detalle.
- Cada alimento de la lista es una tarjeta con el nombre, la marca u origen debajo y los carbohidratos por 100 g. Los propios llevan la etiqueta `Mine` y los archivados, `Archived`. Las listas van agrupadas bajo etiquetas de sección (`web_section_label`).
- **La página trae ya la primera página de la lista** (2026-11-25), en una sola petición. `/food/list` sirve lo demás: búsquedas, pestañas, filtros y páginas siguientes. Al volver con Atrás con una búsqueda guardada (§5), `food_view.js` la pide otra vez. El buscador pide al dejar de escribir 300 ms, y una búsqueda nueva cancela la anterior.
- Sin búsqueda, la lista muestra 15 resultados y carga la página siguiente al llegar al final. Con búsqueda muestra 8 y las páginas siguientes, también de 8, se piden con un botón `Load more`, pequeño y centrado, porque debajo está la sección de Open Food Facts (`measurement_conventions.md` §12.2) y la carga automática no dejaría llegar a ella. Debajo van `From Ciqual` y `From Open Food Facts`, con 8 resultados cada una y su propio `Load more` (`/food/list/external`). Los menús del usuario (§9.13), Ciqual y Open Food Facts llegan en una petición aparte (`/food/list/sources`), que lanza la primera página de la búsqueda al pintarse (2026-11-26): así los resultados propios no esperan a las tres búsquedas. Si no hay nada propio ni en las otras fuentes, esa petición es la que dice `No items`.

#### 9.3.1 Menú de acciones de una fila (en prueba)

Decisión 2026-10-27, acordada con el usuario como prueba de diseño.

- **Gesto.** Mantener pulsada una fila de la lista de Food 500 ms sin mover el dedo abre un pop-up de acciones. Si el dedo se mueve más de 10 px, es un scroll y se cancela. En el ordenador, el clic derecho abre el mismo pop-up. Al soltar después de una pulsación larga no se abre el detalle. La estrella y el "+" de la fila mantienen su propio toque. La fila no permite seleccionar texto ni abre el menú nativo de iOS. A partir de 150 ms se hunde un poco (§10) y, al abrirse el pop-up, el móvil vibra brevemente si el navegador tiene la API de vibración (Android). En el iPhone no hay vibración: Safari no tiene esa API, y el truco del interruptor nativo oculto (`<input type="checkbox" switch>`) no da el toque cuando el pop-up se abre desde el temporizador de la pulsación larga (probado en iOS 27.2, 2026-10-27). El gesto está en `static/js/food_actions.js`.
- **Forma.** Es un pop-up (`ModalLayer`, §8, id `food_actions_modal`), no un panel anclado a la fila. Arriba muestra el nombre del alimento y, debajo, la marca, el origen o `Recipe`, con una × para cerrar. Debajo van las opciones como filas `control`. Su contenido se pide al servidor cada vez que se abre, y el pop-up se abre cuando ese contenido llega (como en §9.6). Las vistas interiores (recetas y confirmación de copia) sustituyen el cuerpo del pop-up y llevan "‹" para volver al menú. Al cambiar de vista se anima igual que el pop-up de rescate (§10).
- **Opciones.** Cada una aparece solo si el usuario tiene permiso, con el mismo criterio que el detalle (§9.4):
  - `Edit food` / `Edit manual` / `Edit recipe`: solo si es suyo y está activo. Abre la página de editar.
  - `Make a copy`: siempre, también en lo propio (decisión 2026-10-27, `code_conventions.md` §11.2.2). Pide la misma confirmación que el detalle, usa `POST /food/copy/...` y abre la edición de la copia.
  - `Add to recipe`: solo para alimentos y platos (`catalog`, `manual_intake`), porque una receta no puede ser ingrediente. Lista las recetas propias del usuario. Al elegir una, se añade con la cantidad inicial de siempre (una ración, o 100 g si no tiene) usando la ruta de añadir ingrediente que ya existe, que suma la cantidad solo si el alimento ya estaba en esa tanda con la misma preparación (`measurement_conventions.md` §4.7). Si la receta tiene dos o más tandas, una vista más pregunta a cuál (decisión 2026-11-05). El pop-up se cierra y aparece el aviso `Added to <receta>` (`dbShowAppNotice`).
  - `Save to fridge`: solo para alimentos y platos. Una vista con la cantidad, que empieza en una ración o en 100 g si no tiene, y dos botones, `To fridge` y `To freezer`, que crean un tupper nuevo (`measurement_conventions.md` §4.8.5). El pop-up se cierra y aparece el aviso `Saved to the fridge` o `Saved to the freezer` (decisión 2026-11-07).

**Respuestas HTMX**

| Acción | `hx-target` | `hx-swap` | Éxito | Error |
|---|---|---|---|---|
| `GET /food/actions/{entry_type}/{entry_id}` | `#food_actions_modal_body` | `innerHTML` | el menú | sin sesión: `401`; tipo desconocido: `422` (`code_conventions.md` §7.7); no visible: `404`. Todo por el canal de errores |
| `GET /food/actions/{entry_type}/{entry_id}/recipes` | `#food_actions_modal_body` | `innerHTML` | la lista de recetas propias | igual; `422` también para una receta, que no puede ser ingrediente |
| `GET /food/actions/{entry_type}/{entry_id}/copy` | `#food_actions_modal_body` | `innerHTML` | la confirmación | igual |

Todas exigen el header `HX-Request` (`403` si falta).

#### 9.3.2 Estrella de favorito de una fila

Pulsar la estrella activa el favorito y volver a pulsarla lo desactiva. Cada estrella manda en `hx-vals` el estado que pide (`favorite=true|false`), calculado en el servidor a partir de la fila guardada, así que repetir una petición nunca deshace la anterior. Mientras responde, el botón está deshabilitado. Su texto accesible dice lo que hará: `Add to favorites` o `Remove from favorites`.

Si el favorito es lo único que da acceso a un alimento o plato retenido (`code_conventions.md` §11.2.5), quitarlo pide confirmación en el pop-up de la fila (§9.3.1), y al confirmar se retira la tarjeta. Lo decide el servidor en el momento de la pulsación, no al pintar la lista. Sin esa condición se quita con un solo toque, y la tarjeta se queda con la estrella vacía.

**Respuestas HTMX** de `POST /food/favorite/{entry_type}/{entry_id}`, que exige el header `HX-Request` (`403` si falta):

| Caso | `hx-target` final | `hx-swap` final | Respuesta |
|---|---|---|---|
| Añadir o quitar, y sigue visible | la estrella | `outerHTML` | la estrella con el estado guardado |
| Quitar lo único que da acceso, sin `confirmed=true` | `#food_actions_modal_body` (`HX-Retarget`) | `innerHTML` (`HX-Reswap`) | la confirmación; no cambia nada |
| Quitar, y deja de ser visible | la tarjeta (`HX-Retarget`) | `outerHTML` (`HX-Reswap`) | vacía: la tarjeta desaparece |

Errores, por el canal común: sin sesión, `401`; tipo desconocido, `favorite` ausente, vacío o no válido, y `confirmed` no válido, `422`; añadir algo que no ve, `404`; añadir algo retenido, `409`. Repetir es un no-op: la misma estrella, o la misma respuesta vacía si ya no se ve. No lanza eventos `HX-Trigger` ni navega.

### 9.4 Detalle de un alimento, plato o receta

**Resumen de macros y detalles como la etiqueta de los formularios** (decisión del usuario del 2026-11-28, §9.1). En un alimento, un plato o una receta:

- *Macros Summary* es una etiqueta nutricional de solo lectura (`DetailNutritionLabel`), en una tarjeta con el título `Nutrition`. Tiene dos columnas: `per 100 g`, en `muted`, y la cantidad elegida arriba (`in 125 g`), en negrita. Las filas van en el orden de un paquete, como en los formularios: `Energy`, `Carbohydrate` (más grande), `of which sugars`, `Fibre` (fila propia, sin sangría), `Protein`, `Fat`, `of which saturates` y, en un alimento o un plato, `Caffeine` y `Alcohol`. Llevan las mismas rayas.
  - `static/js/food_detail.js` repinta la segunda columna y su cabecera al cambiar la cantidad. Un valor desconocido es `—` en las dos columnas (`measurement_conventions.md` §2).
  - En una receta, la cantidad es la de toda la receta.
- *Details* es una tarjeta con el título `Details` y una línea por dato: el nombre a la izquierda y el valor a la derecha, como las filas de *More details*. Un valor largo (una descripción) va debajo de su nombre. La cafeína y el alcohol ya no salen aquí, sino en la etiqueta.

**Receta** (decisión 2026-11-05; cantidad del 2026-11-30). De arriba abajo: el nombre, *Add to*, la tarjeta de cantidad con `On your plate` (§9.7), *Macros Summary*, *Details*, los ingredientes y las notas, con sus saltos de línea. Quien no es propietario ve los ingredientes en filas de solo lectura y solo puede copiarla y añadirla. Un macro que ningún ingrediente conoce se pinta `—`, y si solo lo conocen algunos se pinta su suma con una línea que lo dice (`measurement_conventions.md` §6.9.4). Lo que cambia los ingredientes repinta también el resumen (§6).


De arriba abajo: el nombre y sus datos, *Add to*, la cantidad (con *Preparation*, plegado, para la preparación completa —el botón se llamó *Advanced* hasta el 2026-11-24—; en una fruta, también `Ripeness`, que solo se guarda al registrarla en una comida con `Log`, no al guardarla en un tupper), el bloque de **preparación por confirmar** (abajo), `Amount from` (U2: cómo se obtiene la cantidad esta vez, que empieza en el valor por defecto del alimento; §7.1, `measurement_conventions.md` §6.11), *Macros Summary* y *Details*. Debajo, `Log` a todo el ancho y, en alimentos y platos, `Save to fridge` y `Save to freezer`. **Lo que se usa poco va en un menú ⋯** (decisión del usuario del 2026-11-28), arriba a la derecha, en la fila de `Back`: `Edit food` / `Edit manual` / `Edit recipe` (si puede editarlo), `Make a copy` (siempre, decisión 2026-10-27), `Publish` o `Unpublish` (si puede publicarlo) y, en rojo, `Archive food` / `Archive dish` / `Delete recipe` (si puede quitarlo), que sustituye a la antigua papelera junto al nombre. Es un `<details>` con un panel sólido (`surface`, §8) bajo el botón; se cierra al tocar fuera o una opción (`static/js/food_detail.js`). Copiar, archivar y borrar piden la misma confirmación que antes; copiar abre la edición de la copia. Entra bloque a bloque (§10). Debajo del nombre, sus etiquetas (§9.4.1).

En un alimento o un plato, debajo de `Edit` y `Log food`, dos botones visibles, `Save to fridge` y `Save to freezer` (decisión 2026-11-07, que sustituye a ofrecerlos dentro de *Add to*, donde no se encontraban): guardan la cantidad de arriba entera en un tupper nuevo, con su preparación y pesada y sin plato (`measurement_conventions.md` §4.8.5). La página no cambia y aparece el aviso `Saved to the fridge` o `Saved to the freezer`. Una receta, con sus mismos botones (§9.7). Al registrar con `Log food`, si la cantidad cocinada es mayor que la del plato, la línea `Left over: N g` dice lo que se guarda, y se guarda de verdad; sin sobras la línea no sale. Encima, `You eat N of M g` (decisión del usuario del 2026-12-12: sustituye a `To plate`, `Total amount (plate amount)` y `Will be saved`, que no se entendían). Al terminar, `Log food` vuelve a Food con el aviso `Added to the meal` (`error_conventions.md`, tono de éxito). Debajo, `Fridge`/`Freezer` y cuántos tuppers iguales (vacío es uno), como en `Keep part in fridge` (§7.15; decisión del usuario del 2026-11-29).

**Preparación por confirmar en la ficha** (decisión del usuario del 2026-11-24). En un alimento o un plato, a la vista y no dentro de *Preparation*, el mismo bloque que en el carrito (§7.1): las mismas opciones, la primera marcada de antemano, el tick y `Dismiss`. Es un atajo para rellenar *Preparation*, que tiene los cuatro campos con todos sus valores y es lo único que envía el formulario.

- **Tick.** No llama al servidor: copia lo elegido a `Cooking` y `Conservation` de *Preparation*, y el bloque se pliega (§10) y deja en su sitio una línea corta con lo que se va a registrar, como la de una fila del carrito (`boiled-soft · solid · fridge`: cocción, estado final y conservación, lo que tenga valor). La línea sigue a *Preparation*: si después se cambia ahí un campo, la línea cambia con él.
- **A mano.** Si los dos campos se ponen en *Preparation*, el bloque también se pliega y deja la misma línea.
- **`Dismiss`.** Quita el bloque, sin línea, y no se recuerda: la ficha no tiene fila todavía. Los campos se registran como estén y, si van vacíos, el carrito vuelve a pedirlos (decisión del usuario del 2026-11-24).
- Sin tocar nada, los campos se envían como estén (vacíos, salvo que se hayan puesto en *Preparation*) y la comida registrada muestra el bloque en el carrito. Vale igual para `Log` y para `Save to fridge` o `Save to freezer`.

#### 9.4.1 Etiquetas en la ficha (decisión del usuario, 2026-11-08)

Contrato de datos en `code_conventions.md` §11.2.8.

- En la ficha de cualquier alimento, plato o receta que el usuario ve, sea suyo o no, debajo del nombre: sus etiquetas en esa entrada, como píldoras de su color con una × para quitarlas, las de sistema primero.
- Debajo, `+ Tag` abre un `<details>` con el resto de etiquetas que puede usar (las de sistema y las suyas), cada una como píldora `+ Nombre`, y un campo `New tag` con `Add`. Escribir el nombre de una que ya existe, sin distinguir mayúsculas, la reutiliza (una de sistema, por su nombre visible), también si otra petición la acaba de crear; si no, crea una personal con un color sacado del nombre. `Add` se deshabilita mientras se envía.
- El nombre visible de una de sistema sale de `SYSTEM_TAG_LABELS` (`components/food/tags.py`), nunca de la fila (`code_conventions.md` §11.2.8).
- En una receta se ofrecen también las de sistema, pero solo como marca: el pop-up de rescate no ofrece recetas (§9.6), así que una receta `Rescue` o `Exercise` no aparece en sus pestañas (decisión del usuario, 2026-11-12).
- Cada acción repinta el bloque entero desde lo guardado (§6). Al añadir, el panel sigue abierto para poder añadir otra.

| Acción | `hx-target` | `hx-swap` | Éxito | Error |
|---|---|---|---|---|
| `POST /food/tags/{entry_type}/{entry_id}` (`tag_id`, `linked=true\|false`, `open`) | `#entry_tags_{entry_type}_{entry_id}` | `outerHTML` | el bloque | id de la URL mal formado: `400`; `linked` ausente, `tag_id` mal formado o tipo desconocido: `422`; al añadir, entrada o etiqueta no disponibles: `404`. Quitar es un no-op con éxito aunque la entrada ya no exista o no sea visible. Por el canal de errores |
| `POST /food/tags/{entry_type}/{entry_id}/new` (`name`) | `#entry_tags_{entry_type}_{entry_id}` | `outerHTML` | el bloque, con el panel abierto | nombre vacío o largo: `422`; entrada no disponible: `404`. Por el canal de errores |

Las dos exigen el header `HX-Request` (`403` si falta).

### 9.5 Carrito

La página empieza con la etiqueta `CART`, el título *Planned meals* y una línea que explica qué hacer. Cada comida es una tarjeta con la estructura de §7.1.

**Aspecto** (decisión del usuario del 2026-11-28). El mismo lenguaje que los formularios (§9.1): texto con lo que se cambia escrito encima, sin cajas, y rayas gruesas en tinta para separar los bloques.

- **Cabecera.** El nombre grande, que se edita tocándolo, como antes. A su derecha, el marcador de `Save meal as recipe` (§7.13) y la papelera; no hay menú ⋯. Debajo, una frase: `Dinner ⌄ on Sun 15 Nov ⌄ at 12:00 ⌄`. El tipo de comida es un selector nativo invisible bajo su texto; el día y la hora, campos nativos de fecha y hora invisibles bajo el suyo, que abren el selector del móvil.
- **Macros.** Tras una raya gruesa, los hidratos grandes y, a la derecha, las kcal y lo servido. Debajo, en una fila, azúcares, grasas, saturadas, proteínas y fibra. Cada valor lleva un punto de color en lugar del fondo: verde si es fiable, rojo si no, con el mismo cálculo de siempre (cobertura, cantidad y calidad de los macros, `measurement_conventions.md` §6.2); el detalle sale al dejar el puntero encima. Una leyenda `sure · so-so · rough` lo explica, y a su derecha `How sure? ›` (decisión del usuario del 2026-11-29) abre un pop-up con el detalle: los hidratos como rango (los de cada ingrediente más o menos su margen, `carbs_range`), las dos señales comunes a todos los macros con su barra (`Weighed`, la parte pesada; `Published macros`, la parte con macros publicados), cada macro con su punto, su total y en qué parte de la comida se conoce (`Known in`), y cada ingrediente con su cantidad, cómo se midió, de dónde salen sus macros y su margen, del más incierto al menos. `Eating` (§7.14) sigue escalando los mismos números.
- **Tandas.** Una raya de tinta de 2 px separa la cabecera y los macros de las tandas (decisión del usuario del 2026-11-29). Cada una lleva su número en un círculo de tinta y un raíl que baja por sus filas. Cabecera según §7.3. Al pie, su `Plate ended`, o `Meal ended` en la última (§7.16). `+ Add plate` es un botón de borde discontinuo alineado con las filas.
- **Receta base** (decisión del usuario del 2026-11-29; modelo en `measurement_conventions.md` §4.7). Los ingredientes de una tanda con el mismo `recipe_group` se pintan como **una sola fila**, en el sitio del primero: el nombre de la receta con `Base recipe · N ingredients` debajo y la papelera (borra todos sus ingredientes, con confirmación), la cantidad en gramos (al cambiarla, todos los ingredientes cambian en proporción), los hidratos, `From` (cambia el de todos sus ingredientes) y `Adjust`. Su preparación por confirmar no sale en la fila.
  - **`Adjust` de una receta base**: un pop-up con sus ingredientes, cada uno plegado en una línea con su nombre y sus gramos. Al tocarlo se despliega con la misma fila que tendría suelto en el carrito (cantidad, unidad, `From`, su `Adjust` y su preparación por confirmar), sin mover de tanda. Al final, lo de la receta entera: `Timing` (un offset que se aplica a todos sus ingredientes) y `Keep part in fridge` (§7.15, la misma fracción a todos y un tupper con todos ellos por cada uno). Tras un cambio la tarjeta se repinta y el pop-up vuelve a abrirse donde estaba.
- **Filas.** Una tarjeta blanca por ingrediente (§7.1). La cantidad es un número grande sin caja, con una línea discontinua debajo (`quiet_number`). La unidad y `From` son su texto con una flecha pequeña sobre un selector nativo invisible (`quiet_pick`): sin recuadro ni subrayado. La fila dice solo la unidad (`serving`), y al lado, los gramos. `Adjust` es un enlace subrayado a la derecha.
- **Antes de confirmar.** `Eating out` e `Insulin` conservan sus casillas. Con insulina, un panel propio, `Bolus`, con una frase: `4 U in abdomen ⌄ with NovoRapid ⌄` (la zona abre su mapa; en él, tocar la zona marcada la desmarca y `OK` guarda la zona vacía, decisión del usuario del 2026-11-29). Para que no se olvide (decisiones del usuario del 2026-11-28 y 2026-11-29), el panel no es una caja tintada sino una raya a su izquierda, como el raíl de una tanda: `warning` mientras falte la dosis, la zona o el boli, con lo que falta nombrado junto al título (`Missing dose, zone`) y en `warning`; la dosis vacía muestra `0.0` muy tenue y una raya discontinua `warning`. Completo, la raya es de tinta y dice `✓ Done`. Las notas son una línea para escribir. Tras otra raya gruesa, `Eaten` y `Confirm meal`, que no repite los macros.
- El texto de cada selector sigue a su opción elegida con `static/js/inline_fields.js`, compartido con los formularios. Una opción puede llevar un texto más corto para la fila (`data-short-text`).

### 9.6 Rescate

Decisión 2026-10-11. Un rescate es lo que se toma para tratar una hipoglucemia. Se registra desde un pop-up y crea directamente una comida ya consumida. Desde el 2026-11-08 el mismo pop-up sirve de añadido rápido para otros tipos de comida (unas pastillas o un papel de glucosa que no son un rescate): se elige el tipo, con `Rescue` por defecto. Desde el mismo día tiene dos pestañas, `Rescue` (por defecto) y `Exercise`, una por etiqueta de sistema (`study_conventions.md` §N): cada una ofrece sus alimentos y elige su tipo de comida abajo, que se puede cambiar antes de confirmar.

**Dónde está**

- El botón del rayo de la cabecera de Food (§9.3) y el botón `Log rescue` de Inicio (§9.2) abren el mismo pop-up (`ModalLayer`, §8, id `rescue_modal`). No hay panel desplegable.
- En el modo histórico de Food, el rayo añade a la comida fijada en vez de crear otra (§9.14).
- `Log rough meal`, debajo de `Log rescue` en Inicio, abre el mismo pop-up directamente en la pestaña `Rough` (`GET /food/rescue/form?kind=rough`).
- El contenido del pop-up se pide al servidor cada vez que se abre (`GET /food/rescue/form`). Así la fecha y la hora son las de ese momento y el formulario sale vacío. La respuesta trae ya la lista inicial de alimentos, y `static/js/rescue.js` abre el pop-up cuando llega: se pinta completo, con una sola animación de entrada (§10), en vez de abrirse vacío y crecer por partes.

**Qué alimentos se ofrecen**

- Con el buscador vacío salen los alimentos de la pestaña: los que este usuario ha etiquetado con su etiqueta de sistema (`rescue` o `exercise`) y los que ya ha usado en comidas de ese tipo, primero los usados más recientemente. Cambiar de pestaña vuelve a pedir la lista con lo que haya escrito en el buscador.
- Al escribir, los resultados **sustituyen** a los alimentos de la pestaña en el mismo sitio, y al vaciar el buscador vuelven los de la pestaña. La lista declara su propio `hx-target`: sin él heredaría el del formulario (`#rescue_form_error`) y los resultados aparecerían debajo. Enter en el buscador (la tecla Buscar del teclado del móvil) no envía el rescate: solo cierra el teclado.
- La búsqueda abarca todos los alimentos (`catalog`) y platos (`manual_intake`) que el usuario puede ver, con la misma regla de visibilidad que el resto de búsquedas, incluidos los archivados que conserva (`code_conventions.md` §11.2). Ignora mayúsculas y acentos, y `%` y `_` cuentan como caracteres. Los de la pestaña van primero. De las recetas, solo ofrece las **base** con la etiqueta de la pestaña o usadas en ese tipo de comida, buscando también entre las base que el usuario ve (decisión del usuario del 2026-11-30, que sustituye para ellas a la del 2026-11-12; `measurement_conventions.md` §4.7). Debajo del nombre llevan `Recipe`. Las demás recetas no salen: en ellas la etiqueta es solo una marca.
- Cada opción es una fila `control` compacta (§8) con el nombre y, debajo, la marca u origen y los hidratos del alimento (por ración si la tiene, si no por 100 g). La lista tiene una altura máxima con scroll propio. Sin alimentos en la pestaña, una línea explica que basta con buscar cualquiera o etiquetar un alimento o un plato, y que los registrados aparecerán ahí.
- La etiqueta de cada pestaña se identifica por su `system_key` (`SystemTag`), nunca por el nombre (`code_conventions.md` §11.2.8), y el texto de la pestaña sale de `SYSTEM_TAG_LABELS`, el mismo que el de las píldoras. El tipo de comida de cada una sale de `SYSTEM_TAG_MEAL_TYPE` (`domain/tag.py`).

**Líneas**

- Al elegir un alimento se añade su línea (nombre, cantidad, unidad y un botón para quitarla) y el buscador se oculta. `+ Add another food` lo vuelve a mostrar para añadir otra línea. Si se quitan todas, el buscador vuelve a aparecer.
- La línea la pinta el servidor (`GET /food/rescue/line/{entry_type}/{entry_id}`): el nombre con un botón para quitarla y, debajo, la cantidad con botones − y + y la unidad. Los botones − y + solo mueven el número en el navegador (1 ración, 10 g, 1 oz, 0,25 lb) y nunca lo bajan a 0. La unidad es un `<select>` de `AmountInputUnit` sin `%`: `portion` solo aparece si el alimento tiene ración, y entonces la línea nace con `1 portion`. Sin ración, nace en `g` y con la cantidad vacía. En una fruta, la línea añade un `<select>` `Ripeness` con `Not set` elegido (decisión del usuario, 2026-11-12; `study_conventions.md` §6.3).
- Se envían `amount_value`, `amount_unit` y `ripeness` (vacío si no es una fruta o no se indica) por línea. El servidor convierte a gramos con `amount_to_grams` y lee la ración del alimento en la base, nunca de un campo oculto (decisión 2026-09-22, `code_conventions.md` §7.13).
- No hay "% comido" ni "sobrante": no se guardan en ningún sitio (§6).
- **Elegir un alimento que ya está en la lista no añade otra línea: suma a la existente**, como el carrito. Si la línea está en raciones, suma 1 ración; si está en gramos y el alimento tiene ración, suma su peso en gramos. En oz, lb o sin ración no hay una cantidad fiable que sumar, y la línea solo se resalta para que el usuario la ajuste. Al guardar, el servidor fusiona igualmente las porciones repetidas (§4.6.4).
- **Ningún campo se enfoca solo** (ni al elegir un alimento, ni al quitarlo, ni al abrir el pop-up): en el móvil abriría el teclado sin que el usuario lo pida.
- No se guarda estado del pop-up en `localStorage`.

**Diseño**

- Compacto, para que quepa en la pantalla de un móvil: las pestañas `Rescue` / `Exercise` en lugar del título, con una × para cerrar, el buscador, la lista, las líneas, el tipo de comida (un `<select>` de `MealType` con el de la pestaña elegido), la fecha y la hora en una fila sin etiqueta, y *Cancel* / *Log rescue* a todo el ancho. Con otro tipo, el botón dice *Log meal*. Sin textos de ayuda fijos.
- Nada sobresale de la tarjeta en el móvil. Un nombre de alimento largo ocupa como mucho dos líneas y después se corta con "…" (`line-clamp-2`, `break-words` para una palabra sin espacios). La fecha y la hora van en columnas `minmax(0, 1fr)` con `appearance-none` y el texto centrado, porque iOS da a esos controles nativos un ancho propio mayor que la columna (§3).

**Fecha y hora**

- Dos campos, `date` y `time`, rellenos con el momento de abrir el pop-up y editables. Se admite cualquier momento, también futuro, con el mismo criterio que las inyecciones (decisión 2026-09-06).

**Qué se guarda** (`POST /food/rescue/log`)

- Cada envío crea un evento nuevo, aunque haya un rescate reciente: `meal_type` el elegido (`rescue` por defecto; vacío o desconocido es un error de validación), `insulin_dose = FALSE` (lo que se registra aquí no lleva insulina y nunca crea una inyección automática, sea del tipo que sea), una sola tanda con offset 0 y una porción por línea. Si un alimento se repite con la misma preparación, se suman sus cantidades (`measurement_conventions.md` §4.6.4).
- El evento se crea en `planned` y se confirma al 100 % en la misma transacción, con la misma confirmación que usa el carrito (`services/intake_event.py`). Así calcula `ingested_amount` y `amount_confidence` con las mismas reglas que cualquier comida (`measurement_conventions.md` §6.9.1).
- Todo va en una transacción. Si una línea no es válida, no se guarda nada.

**Respuestas HTMX**

| Acción | `hx-target` | `hx-swap` | Éxito | Error |
|---|---|---|---|---|
| `GET /food/rescue/form?kind=&eaten_event_id=&plate_id=` (`rescue` por defecto; `eaten_event_id`, la comida del modo histórico) | `#rescue_modal_body` | `innerHTML` | el formulario, con la lista inicial de alimentos dentro | sin sesión: `401`; `kind` desconocido: `422`. Por el canal de errores |
| `GET /food/rescue/options?q=&kind=` (al escribir en el buscador o cambiar de pestaña) | `#rescue_picker_results` | `innerHTML` | la lista de alimentos | `kind` desconocido: `422` por el canal de errores |
| `GET /food/rescue/line/{entry_type}/{entry_id}` | `#rescue_lines` | `beforeend` | una línea | `404` por el canal de errores (`error_conventions.md` §7.1) |
| `POST /food/rescue/log` | `#rescue_form_error` | `innerHTML` | cuerpo vacío y el evento `rescueRegistered` (`HX-Trigger`, con el `meal_type`, o con `eaten` al añadir a una comida ya comida, que avisa `Added to the meal`). `static/js/rescue.js` cierra el pop-up y muestra el aviso de éxito `Rescue registered`, o `Meal registered` con otro tipo (`dbShowAppNotice`, `error_conventions.md` §7.1) | validación: `200` y el mensaje en `#rescue_form_error` (`code_conventions.md` §9.5). Sesión, alimento inexistente o conflicto: su status por el canal de errores |

Todas exigen el header `HX-Request` (`403` si falta).

**Pestaña `Rough`: comida sin detalle** (decisión del usuario del 2026-11-28, `study_conventions.md` §6.3)

- Tercera pestaña, a la derecha de `Exercise`. Es para lo que se comió y no se registró bien, y tiene que rellenarse en segundos. No es una etiqueta de sistema: no ofrece alimentos.
- Su contenido es otro formulario dentro del mismo pop-up (`rough_form`), que el navegador muestra en lugar del de rescate al elegir la pestaña, sin pedir nada al servidor. Cambiar de pestaña no borra lo escrito en ninguno de los dos.
- Diseño (decisión del usuario del 2026-11-28, con el estilo del resto de la web: tokens de §8, sin colores nuevos). De arriba abajo:
  - **Los hidratos, protagonistas**: un número grande en el centro (`text-5xl`, en `ink`, sin recuadro; vacío muestra `?` en `line`) seguido de `g carbs`, tan ancho como lo escrito para que número y unidad queden centrados. Al tocarlo se selecciona entero, para que lo que se escriba lo sustituya. Es opcional: vacío es "ni idea". Sin texto de ayuda.
  - **Una regla de báscula** debajo (`rough_ruler`, `static/css/input.css`), de 0 a 150 g, con una marca larga cada 50 y una corta cada 10, y una aguja del color de los hidratos (`macro-carbs`). Arrastrarla escribe el número en saltos de 5 g; escribir el número mueve la aguja, que se queda al final por encima de 150 y no sale mientras el campo está vacío. La regla solo escribe el campo: no se envía.
  - `High fat` y `High protein`, una fila cada uno: el punto del color de su macro y el nombre a la izquierda, y el selector `— / No / Yes` a la derecha (§6).
  - **Una barra con la insulina y la hora** (decisión del usuario del 2026-11-28), blanca con borde `line` como los campos del carrito. A la izquierda, `Insulin` con la misma casilla que el carrito (`CHECKBOX_CLS` y su tic, `check_icon`), desmarcada al abrir. A la derecha, la fecha y la hora como texto (`Today, 17:00 ›`; `Yesterday` o una fecha corta en otro día). Cada parte está encima de su control nativo, invisible, así que tocarla abre el selector del móvil.
  - *Cancel* / *Log rough meal*.
- No tiene selector de tipo de comida: lo pone el horario automático.
- `POST /food/rescue/rough`: crea la comida sin detalle ya consumida, en una transacción, y con `Insulin` marcada su inyección automática (`measurement_conventions.md` §8.2). Validación (`200` y el mensaje en `#rough_form_error`): los hidratos, entre 0 y 1000 g; la fecha y la hora, válidas; con insulina, un boli de rápida abierto (`Open a rapid pen first.`). Se admite cualquier momento, como en las otras pestañas. Al guardar, el evento `rescueRegistered` con `rough: true` cierra el pop-up y muestra `Rough meal registered`.

**Marcar un alimento como rescate o ejercicio**

- Con las etiquetas de sistema `Rescue` y `Exercise` desde la ficha (§9.4.1), en cualquier alimento o plato que el usuario vea. En una receta son solo una marca. El botón provisional `Rescue` y `/food/rescue/mark/...` ya no existen (2026-11-08).

### 9.7 Recetas: añadir, tandas e ingredientes

Decisión 2026-11-05. El modelo está en `measurement_conventions.md` §4.7 y el contrato en `code_conventions.md` §11.2.4.

**Añadir a una comida, desde la ficha** (decisión del usuario del 2026-11-30, que sustituye al pop-up `recipe_add_modal` del 2026-11-05)

- La ficha de una receta tiene la misma tarjeta de cantidad que la de un alimento (§9.4), debajo de *Add to*:
  - **La cantidad y su unidad**: `serving` (el total de la receta entre sus `servings`, solo si los tiene), `g`, `lb` u `oz` (`measurement_conventions.md` §4.7). Con raciones nace en 1 ración; sin ellas, en el total de la receta, que es añadirla entera. Los gramos son los de los ingredientes tal como están.
  - **`On your plate`**, en `%` o en `g`, con el mismo botón que un alimento. En `g` aparece además `Cooked total (g)`: en un plato cocinado los gramos del plato no se comparan con los de los ingredientes en crudo. Vacío, el total es la cantidad de arriba, que vale para lo que no se cocina (una bebida). Si sobra algo, `Left over: N g` lo dice y debajo van `Fridge`/`Freezer` y cuántos tuppers (§7.15).
  - Sin `Preparation` ni `Amount from`: los ingredientes entran con los de la receta, y se cambian después en el carrito (`Adjust`).
- `Add to meal` envía la tarjeta con la comida y la tanda de *Add to* a `POST /add_recipe/{id}` (`amount_value`, `amount_unit`, `plate_value`, `plate_unit`, `cooked_total`, `leftover_location`, `leftover_containers`), nunca las cantidades de cada ingrediente. Validación: `200` + el mensaje debajo de la tarjeta. Una comida o tanda que no existe, `404`; una comida ya confirmada o una receta sin ingredientes, `409`. Al terminar, el aviso `Added to the meal` (evento `recipeAdded`). Si ha creado la comida, va también `mealCreated` (§7.7). Repetirlo añade la receta otra vez: es otra ración, no un duplicado (§9.6 de `code_conventions.md`).
- Debajo, `Save to fridge` y `Save to freezer` guardan la cantidad de arriba entera en un tupper nuevo con el nombre de la receta (`measurement_conventions.md` §4.8.5), como en un alimento. La comida y la tanda no se usan.
- **El `+` de la fila de una receta** en Food añade directamente, como el de un alimento: 1 ración, o la receta entera sin raciones, a la comida y la tanda de *Add to*. Un error va por el canal de errores (`error_conventions.md` §7.1).

**Tandas en la ficha**

- **Aspecto** (decisión del usuario del 2026-11-28). Los ingredientes van en una tarjeta como la del carrito, con el título `Ingredients`, y `Details` ocupa el mismo ancho que la etiqueta de macros. `+ Add ingredient` es texto en tinta debajo de las filas; `+ Add plate`, un botón de borde discontinuo justo debajo de la última tanda.
- Con una tanda el concepto no se ve: las filas, `+ Add ingredient` y `+ Add plate` debajo, que no aparece hasta que la receta tiene una tanda. Es distinto del carrito, donde la cabecera sale siempre (§7.2), porque aquí no hay offset común que mostrar.
- Con dos o más, cada tanda es como una del carrito (§9.5): su número en un círculo de tinta y un raíl que baja por sus filas. La cabecera lleva el nombre editable (vacío, el derivado) y, a la derecha, subir, bajar y borrar como iconos (subir apagado en la primera, bajar en la última); debajo, sus filas y su propio `+ Add ingredient`. Cada ingrediente tiene un selector para moverlo de tanda.
- Borrar una tanda con ingredientes responde `409` y pide moverlos o borrarlos.
- Toda acción repinta el bloque `#recipe_ingredients_{id}` y, fuera de banda, el resumen.

**Por ingrediente**: cantidad, preparación y `Weighed cooked`, con el mismo criterio que el carrito (§7.4). `Amount from` se ajusta en el carrito.

**Filas de ingrediente** (decisión del usuario del 2026-11-28). Una tarjeta blanca como las del carrito (§9.5): el nombre con, a su derecha, el icono de mover de tanda (con dos o más, el mismo que el carrito, §7.5) y la papelera, y la preparación debajo; la cantidad sin caja, la unidad como texto con flecha, los gramos y, a la derecha, `Preparation` (decisión del usuario del 2026-11-29), que despliega cocción, estado final y conservación justo debajo de la cantidad, encima de lo demás. Sobre el raíl de una tanda la fila es más estrecha y `Preparation` baja a la línea siguiente. Al final, cuando aplica, `Weighed cooked`. Quien no puede editarla ve la misma tarjeta con el nombre, la preparación y los gramos.

**Preparación por confirmar** en una receta (decisión del usuario del 2026-11-28). Un ingrediente sin cocción o sin conservación muestra el mismo bloque que el carrito (§7.1), con las opciones sacadas igual (`recipe_preparation_to_confirm`, `services/recipe.py`). El tick guarda los campos elegidos (`POST /food/recipe/{id}/ingredient/{portion_id}/preparation/confirm`, que repinta el bloque de ingredientes; un campo vacío se guarda sin dato y uno ausente no cambia). Una vez guardados, ya no faltan y el bloque no vuelve. Si se desmarca un campo y se da al tick, o se descarta, el navegador lo recuerda para ese ingrediente (`prep_dismissed_recipe_{id}`) y no vuelve a salir en esa receta. Solo lo ve quien puede editarla.

**Buscador de ingredientes** (`/food/recipe/{id}/ingredients/form`)

- Es el de Food sin isla, sin menú "+", sin selector de comida y sin menú de pulsación larga. Solo alimentos: nunca ofrece recetas. La isla se oculta con un `Style` dentro de la propia página, que desaparece con ella.
- Filtros `Food` y `Favs`, y la misma paginación de Food por bloques de 8, con `Load more`. Cada `+` añade a la tanda desde la que se entró, o a la última, y muestra `Added to <receta>`.
- Con búsqueda, en `Food`, salen también Ciqual y Open Food Facts (`measurement_conventions.md` §12). Al pulsar uno se abre su formulario precargado: al guardar, el alimento se añade a la receta y se vuelve al buscador. Nunca se crea un alimento sin revisarlo.

**Receta base** (decisión del usuario del 2026-11-29; texto del 2026-11-30). En la cabecera del formulario, una línea más: `One item` con una casilla y `a sauce, a drink…` en gris: sirve para lo que va dentro de un plato y para lo que se toma solo. Marcada, el carrito la muestra como una fila (§9.5). En la ficha, debajo del nombre, `Base recipe` en gris.

**Tipos de comida**: el formulario tiene el tipo principal (`Meal type`) y, en píldoras, los adicionales (`Also for`). El principal es el que toma una comida creada desde la receta; los adicionales solo sirven para encontrarla con el filtro (decisión 2026-11-06). Elegir adicionales sin principal da un error de validación.

**Notas**: texto libre del usuario, con una caja de 8 filas que no selecciona el texto al tocarla y hasta `RECIPE_NOTES_MAX_LENGTH` caracteres. Un borrador se descarta al guardar con éxito, para que no vuelva a rellenar un campo vaciado a propósito (en los tres formularios de alimentos).

### 9.8 Nevera (decisión 2026-11-07)

Píldora `Fridge` de Food (§9.3). Modelo y cantidades en `measurement_conventions.md` §4.8.

- **Arriba**, el selector de comida de la cabecera y, junto a él, el de tanda (§7.7): son el destino del `+` de cada tupper.
- **Dos secciones**, `Fridge` y debajo `Freezer` (`web_section_label`), con todos los tuppers abiertos, sin paginar ni buscador: nunca habrá muchos por usuario, y lo escrito en el buscador de la cabecera no filtra esta pestaña. Dentro de cada sección, por `expires_at`, el que caduca antes primero. Una sección sin tuppers dice `Empty.`.
- **Cada tupper es una tarjeta** con el nombre, su contenido con la cantidad guardada de cada ingrediente (para que se vea lo que queda tras sacar una parte), los días desde que entró y los que le quedan (`3 days in · 7 days left`) y el peso real, si se conoce. A la derecha, un botón que lo mueve al otro sitio, sin confirmación porque se deshace con el mismo botón, y el `+`, que abre el paso de sacar (abajo).
- **Caducado**: lleva la etiqueta `Expired` y la línea de días en `danger`, no un borde rojo, porque la tarjeta es de cristal (§8). Sus botones pasan a ser `Discard` y `Eat`. `Eat` es el `+` con 100 %.
- **Pulsación larga** (§9.3.1), en el mismo pop-up que las filas de alimentos: `Edit` y `Discard`. `Edit` es un formulario con el nombre, la fecha de caducidad y el peso real, que se guardan juntos (`code_conventions.md` §3.4). Un nombre vacío vuelve al derivado y un peso vacío, a sin pesar. Tirar pide confirmación, también desde el `Discard` de un caducado.
- **Sacar.** Una vista del pop-up de acciones: la cantidad en % (100 % por defecto) y, solo si el tupper tiene peso real, gramos (`measurement_conventions.md` §4.8.3). `Add to meal` lo añade a la comida y tanda elegidas en la cabecera, el pop-up se cierra, la lista se repinta y aparece el aviso `Added to your meal`. Si luego se borra la comida o el ingrediente en el carrito, vuelve al tupper (§4.8.6).
- **Vacío**: una línea que explica cómo se guarda un tupper (desde la página de un alimento o un plato).
- **Aspecto de nevera** (decisión 2026-11-07). La pestaña se distingue del resto con muy poco, todo en `static/css/input.css` y sin `filter` (§8):
  - **Escarcha**: una franja muy tenue de `wash-blue` en cada lateral de la pantalla, que se desvanece hacia el centro. Es una capa fija que solo existe mientras la lista de la nevera está en la página (`body:has([data-fridge-list])::after`), por debajo del contenido, como el fondo de color.
  - **Copos**: uno pequeño a cada lado del título `Fridge`, fuera de la columna de tarjetas, y otro delante de `Freezer`. Son SVG con `currentColor` en `ice` o `ice-deep`.
  - **Cada tupper es un tupper de cristal**: la tarjeta de cristal (`web_container`) es el cuerpo. Arriba lleva una tapa, una franja de `wash-blue` con una junta de `ice` debajo, y en el centro una pestaña de cierre translúcida que cae sobre el borde (`.fridge_tupper`, con pseudoelementos). No lleva cierres laterales ni etiqueta.
  - **Congelador**: su sección va dentro de un fondo suave de `ice-deep` con esquinas redondeadas (`.fridge_freezer`), que no es de cristal. Sus tuppers miden lo mismo que los de la nevera y el fondo crece a su alrededor con su margen, así que es algo más ancho que la columna. Sus tuppers usan `ice-deep` en la tapa y la junta.
  - **Píldora `Fridge`** de la cabecera de Food: sin seleccionar, lleva un degradado de blanco a `wash-blue` y el borde en `ice`. Seleccionada, tiene el negro de las demás píldoras y conserva solo el borde `ice` (`.food_filter_fridge`).
  - Un tupper caducado no cambia de forma: se marca solo con la etiqueta `Expired` y la línea de días en `danger` (arriba).

### 9.9 Bolis de insulina (decisión del usuario, 2026-11-08)

Modelo en `measurement_conventions.md` §8.4.

- **Etiqueta de un boli**, igual en todos los selectores: marca, formato y lo que queda (`NovoRapid · Cartridge · 140 U left`, con `≈` si es aproximado). Los selectores listan solo bolis abiertos, el que caduca antes primero, y terminan en la opción `+ New pen`, que no se guarda: abre el pop-up de abrir boli y, al crearlo, el boli nuevo queda elegido en ese selector. No hay opción "sin boli".
- **Pop-up de abrir boli** (`New pen`, en la sección `Insulin` del menú, en los selectores y en ajustes). Marca (las activas del usuario, con su tipo, más `+ New brand`, que despliega sus campos: nombre, tipo, días de uso, 30 por defecto, y unidades por boli, 300 por defecto), formato y fecha en que se saca de la nevera, hoy por defecto. Marca y formato empiezan sin elegir (§6). Al guardar, la caducidad es esa fecha más los días de la marca.
- **Formulario de inyección del menú.** En vez del tipo, el selector de boli, y el tipo sale de su marca. El boli sale elegido de antemano: el de basal mientras falte la basal del día y, si no, el de rápida de siempre (`measurement_conventions.md` §8.4, decisión del usuario del 2026-11-24). La dosis (`Dose (U)`) es obligatoria si el boli es de basal y opcional si es de rápida; el " - optional" del título sigue al boli elegido, también al abrir el pop-up.
- **Comida de la inyección** (`Meal`, decisión del usuario del 2026-12-10; `study_conventions.md` §4.7). En `Log injection` y al editar una inyección del registro, solo con un boli de rápida. Lista las comidas comidas, también las que no tienen detalle, desde 6 h antes de la inyección hasta 1 h después, la última primero (`14:05 · Lunch`, con la fecha si es de otro día), y termina en `No meal · correction`. No salen los rescates, las bebidas ni la comida planificada: esa crea su propia inyección al confirmarse (`measurement_conventions.md` §8.2). Sale elegida la comida más cercana a 60 min o menos; si no hay, `Not sure`, la primera opción (decisión del usuario del 2026-12-12, sin hacer; antes salía `No meal · correction`, y un despiste se guardaba como corrección): el pinchazo queda sin decir y lo resuelven las reglas de `study_conventions.md` §4.7. Solo es corrección si el usuario elige `No meal · correction`. Se pide al abrir el pop-up y otra vez al cambiar la hora, la fecha o el boli, sin perder lo que el usuario ya haya elegido. Al editar sale lo guardado, sin proponer otra cosa.
  - **`+ New meal`** (decisión del usuario del 2026-12-10), solo en `Log injection`. Para una comida que todavía no existe: `OK` guarda el pinchazo y una comida sin detalle a su misma hora, ya unidos, y abre Food en modo histórico con esa comida fija (§9.14). No se pregunta qué tipo de registro será: se decide en Food, con las interfaces de siempre. Si el usuario se va sin añadir nada, la comida queda en el histórico como `≈ ?`.
- **Errores de los formularios de inyección** (menú y edición del registro, 2026-11-08). Los comprueba el servidor, no `alert()`: boli, zona (obligatoria en los dos), fecha y hora, y dosis. Un error de formulario sale dentro del pop-up (`#menu_injection_error`, `#settings_injection_error_{id}`) y el pop-up sigue abierto; el resto, por el aviso global. Solo se cierra al guardar: `injectionLogged` repinta el menú y avisa `Injection logged`, e `injectionUpdated` repinta el registro (también al borrar).
- **Carrito.** Con `Insulin` marcado, debajo de la fila, en una línea: el botón de la zona, el selector de boli (solo de rápida) y la dosis, que se guardan solos al cambiar, como el resto del carrito. El boli viene elegido con el de por defecto; si no hay ninguno, el selector muestra `Choose pen` y confirmar avisa.
- **Ajustes, `Insulin pens`** (2026-11-08). Un menú con el mismo diseño que la página principal de ajustes y dos botones, `Pens` y `Brands`, cada uno con su página (`/settings/insulin/pens` y `/settings/insulin/brands`), que vuelve a ese menú con `Back`.
  - **Pens**: los bolis abiertos, el que caduca antes primero. Cada fila dice marca y formato, los días desde que se abrió y los que le quedan (`3 days in · 27 days left`) y las unidades que quedan. A punto de acabarse, la línea afectada va en `warning`; caducado, lleva `Expired` y la línea de días en `danger`, y el botón `Discard` se ve en la fila sin tener que abrirla. Al tocar una fila: `Edit` (formato, caducidad y capacidad) y `Discard`, que pide confirmación. Abajo, `New pen`.
  - **Brands**: las marcas activas con su tipo, sus días de uso y sus unidades por boli. Al tocar una fila: `Edit` y `Delete`, que pide confirmación (archiva si tiene bolis). El tipo no se puede cambiar si la marca tiene bolis. Abajo, `New brand`.
- **Registro de inyecciones de ajustes.** Cada fila muestra su boli. Al editar una se elige el boli entre los abiertos y el que ya tenía; una inyección anterior a los bolis ofrece además dejarla sin boli.

### 9.10 Ajustes, `Tags` (decisión del usuario, 2026-11-08)

`/settings/tags`, desde el botón `Tags` de ajustes. Contrato de datos en `code_conventions.md` §11.2.8.

- Arriba, `New tag` con `Add`, que crea una etiqueta personal y repinta la lista; `Add` se deshabilita mientras se envía. Debajo, el buscador, que ignora mayúsculas y acentos y trata `%` y `_` como caracteres.
- La lista: primero las de sistema, como píldora con la marca `System` y sin acciones; después las del usuario, con el nombre editable en la propia fila (se guarda al cambiar, no en cada salida del campo), el color (el selector Pickr, con versión fija) y `Delete`, que pide confirmación y avisa de que se quita de todos los alimentos.
- Cada cambio responde con la fila leída de nuevo por su id (§6).

| Acción | `hx-target` | `hx-swap` | Éxito | Error |
|---|---|---|---|---|
| `GET /settings/tags/list?q=` | `#settings-tags-list` | `innerHTML` | la lista | — |
| `POST /settings/tags` (`name`) | `#settings-tags-list` | `innerHTML` | la lista; el campo se vacía | `422` nombre; `409` ya existe o es el nombre visible de una de sistema |
| `POST /settings/tags/{tag_id}/update` (`name`, `color`) | `#tag_row_{tag_id}` | `outerHTML` | la fila | `422` nombre o color; `404` no es suya (también una de sistema); `409` nombre ocupado o de sistema |
| `POST /settings/tags/{tag_id}/delete` | `#tag_row_{tag_id}` | `delete` | cuerpo vacío | `404` no es suya o ya se borró |

Todas exigen el header `HX-Request` (`403` si falta) y los errores van por el canal común (`error_conventions.md` §7.1).

- **Cabecera** (2026-11-21): Tags usa la cabecera de subpágina de Ajustes, igual que la guía (§9.12): barra fija arriba, sin margen, con `Back`, el título y el buscador de etiquetas. El alta de una etiqueta queda debajo, y cada fila ocupa todo el ancho.

### 9.11 Asistente (decisión del usuario, 2026-11-12)

Contrato del servidor en `code_conventions.md` §8.12. Solo existe si el asistente está configurado.

**Dónde está.** Página `/assistant`, con dos accesos (decisión del usuario, 2026-11-12):

- **En la isla, en el centro de sus cinco elementos** (decisiones del usuario del 2026-11-21): Menu, History, DiaBot, Food, Settings. Así se llega desde cualquier página. Es un elemento como los demás, pero bastante más grande, que sobresale un poco por arriba y por abajo de la isla sin hacerla más alta (márgenes verticales negativos; la isla no recorta su contenido), con la cara normal de DiaBot centrada (`static/images/diabot/diabot_island.svg`, recortado a la gota) y `aria-label` `DiaBot`. Lo rodea un círculo (`--bump-d`) del tamaño del elemento en reposo: 88 px en móvil y 112 px en escritorio; elegido, el círculo y la cara se encogen con una animación hasta caber en la isla (`--bump-on`: el alto de la isla menos 10 px en móvil, algo mayor que el indicador de los demás elementos, y menos 18 px en escritorio, igual que ese indicador) mientras llega el indicador, que ocupa todo el círculo; así la isla queda como una píldora lisa y lo que se apoya en ella (el cuadro de mensajes del chat, colocado con `--island-reach`, que mide `island_indicator.js`) tiene un margen uniforme (pegado en móvil, 12 px por encima en escritorio) (decisión del usuario del 2026-11-21, opción D entre cuatro). El elemento conserva en la isla su tamaño de reposo, así que la isla no cambia de ancho (`.island_bump`, propiedades registradas con `@property` para que el tamaño se anime); el indicador apunta directamente al tamaño final, así que el deslizamiento y el cambio de tamaño ocurren a la vez, y la isla y el círculo son **un solo cristal**: una capa con el fondo de `web_glass` recortada con una máscara a la píldora más el círculo (`island_fill`), debajo la sombra de la píldora, encima el círculo **elevado** (decisión del usuario del 2026-11-21, elegida entre siete opciones: más blanco que la isla, con borde blanco y una sombra pequeña propia, como un botón apoyado en ella) y la isla transparente con su borde agujereado donde está el círculo (`input.css`). Dos cristales superpuestos nunca se ven iguales. Como DiaBot es siempre el elemento central, todo se centra solo con CSS; `island_indicator.js` solo da la altura de la isla (`--island-h`), vigilada con `ResizeObserver` porque cambia al cargar las fuentes. La isla queda a 40 px del borde inferior (`bottom-10`). En móvil los demás elementos miden `w-14` y DiaBot no lleva margen lateral, para que la isla quepa en 375 px. En reposo no tiene nada debajo, como el resto; elegido, el indicador se desliza hasta él igual que a cualquier otro elemento. Solo existe si el asistente está configurado. Ya no hay accesos en Inicio ni en la cabecera de Food: su hueco queda libre para otras acciones.

**Página** (rediseño, decisión del usuario del 2026-11-21: "la comida arriba y el chat abajo", elegida entre tres). Una barra fija arriba (`sticky`, `web_glass_strong`, con las esquinas inferiores redondeadas de la barra de Food), para tener la comida a mano aunque la conversación sea larga:

- **Primera fila**: "‹ Back" a la izquierda; en el centro, la píldora del chat, que abre la lista de chats: la comida con el mismo texto que en Food (§7.7), `New meal` o `No meal`, con `▾`; a la derecha, los hidratos de la comida (sin comida, nada) y un botón redondo pequeño con el icono del carrito que abre el carrito. El botón flotante del carrito no se muestra en esta página (`data-hide-cart`), porque taparía el compositor.
- **La comida**: debajo, una fila por alimento de la comida del chat (los mismos que en el carrito), con un punto de confianza, su nombre, sus gramos y sus hidratos, y la etiqueta `To review` si es un provisional sin revisar (`code_conventions.md` §8.12). **Plegado por espacio** (decisión del usuario del 2026-11-22, sustituye a "con más de 3"): con dos alimentos o más, en cuanto la lista ocupa más del 10 % del alto de la pantalla del chat (`MEAL_FOLD_SHARE`), `static/js/assistant.js` la pliega en una línea con un punto de confianza por alimento, `N foods · M estimated` y `Show all ▾`. Pulsarla la despliega con su propio scroll, como mucho el 45 % del alto, para que nunca tape el chat, y `Hide ▴` la vuelve a plegar. Desplegada sigue así tras cada mensaje, hasta que el usuario la pliega o cambia de chat. Sin JS se ve entera (`<details open>`). **Por tandas** (decisión del usuario del 2026-11-22): una comida con varias tandas sigue siendo un solo chat. La lista se agrupa por tanda, con su nombre visible (`measurement_conventions.md` §4.6.3), sus alimentos y sus hidratos. La última, donde añade DiaBot, sale abierta, y las anteriores plegadas en su línea. Para empezar otra tanda basta con decírselo ("ahora otra tanda"): DiaBot la crea con `add_plate`.
- **Hidratos y punto de confianza** (decisión del usuario del 2026-11-22; sin rango desde el 2026-12-12). El total de la barra, el de cada tanda plegada y el de un chat pasado son **un solo número**, la suma de los hidratos de cada alimento (`52 g`): un rango como `11–29 g` asustaba a quien empieza y no decía qué número usar. El rango vive solo en `How sure?` del carrito (§9.5), que lo explica. Para ese rango y para el punto, cada alimento aporta sus hidratos más o menos un margen que suma el de su cantidad y el de sus macros (`domain/portion_detail.py`): cantidad con báscula, de bolsillo o del envase ±5 %, habitual ±15 %, medida casera, a ojo o estimada por la IA ±30 %; macros de etiqueta u oficiales ±5 %, de tabla, de ingredientes u Open Food Facts ±15 %, estimadas ±30 %. Una cantidad sin dato cuenta ±30 %; unos macros sin dato, ±15 %, como los de tabla (decisión del usuario del 2026-11-22: `macros_source` vacío nunca significa "estimado", `measurement_conventions.md` §6.11, y la mayoría del catálogo no lo tiene, así que un alimento pesado salía siempre estimado). En `How sure?`, el extremo bajo nunca baja de 0. El punto es verde (`emerald-600`, medido) si el margen del alimento no pasa del 20 %, y ámbar (`amber-400`, estimado) si pasa; no usa `warning`, que es casi rojo. El pop-up de chats y los chats pasados en solo lectura usan el mismo cálculo. Sin alimentos, o en un chat sin comida, no aparece. Se vuelve a dibujar fuera de banda tras cada mensaje y cada `+1`.

Después, los mensajes de la conversación y, fijo abajo, el compositor: el botón de foto, un `<textarea>` que crece con el texto hasta un máximo y luego hace scroll, y el botón de enviar. Ningún campo se enfoca solo al abrir la página en el móvil (mismo motivo que §9.6).

**Con el teclado del móvil abierto** (decisión del usuario del 2026-11-28). El compositor, con las filas `+1` y `Usual now` que lleva encima, queda justo encima del teclado, a 8 px, para que se vea lo que se escribe; la isla se oculta mientras tanto. En una pantalla táctil la isla se oculta al tocar el campo (clase `composer-focused`), sin esperar a que el teclado termine de subir y se pueda medir, que tarda medio segundo; con ratón no se oculta. Unos navegadores ponen el teclado encima de la página sin encogerla (iOS, también instalada, y Chrome en Android por defecto) y otros la encogen, y entonces la isla subía por encima del teclado. `static/js/assistant.js` lo sigue con `window.visualViewport` y lo compara con el alto completo de la página, medido mientras ningún campo tiene el foco: mientras un campo lo tiene y la vista visible es al menos 120 px más baja que ese alto, pone en `<html>` la clase `keyboard-open` y `--keyboard-inset`, y `input.css` sube el compositor esa distancia. Al perder el foco, compositor e isla vuelven a la vez a su sitio (`--island-reach`) mientras el teclado baja, sin animar la posición (§10). Con la página ampliada con los dedos no se aplica.

**Una conversación por comida** (decisión del usuario, 2026-11-12; lista de chats, 2026-11-21).

- Al abrir la página se abre la conversación de la comida planificada más reciente, como en Food, o una comida nueva si no hay ninguna (decisión del usuario del 2026-11-21: ya no se recuerda la última elección en `sessionStorage`). `?conversation_id=` abre esa conversación; `?intake_event_id=` la de esa comida; `?new_meal=1` una comida nueva; `?intake_event_id=none` el último chat sin comida.
- **Al abrir o recargar una conversación**, la vista aparece directamente en su último turno, sin bajar hasta él con una animación (decisión del usuario del 2026-11-27). Solo un turno nuevo, al enviar o al llegar la respuesta, se desplaza suavemente hasta quedar a la vista.
- **Lista de chats**: la píldora abre un pop-up (§8) con, de arriba abajo:
  - `Planned meals`: una fila por comida planificada, con su texto de §7.7 y sus hidratos; la del chat abierto, marcada. Abre la conversación de esa comida (la última, si tuviera varias), o la vacía con la introducción.
  - `+ New meal`: un chat vacío para una comida nueva.
  - `No meal`: los últimos 5 chats sin comida, cada uno con la primera frase del usuario y su fecha, y `+ New chat`, que empieza uno vacío; los anteriores se conservan. Cada uno lleva a la derecha un botón con una papelera, `Delete` (decisión del usuario del 2026-11-22): lo **oculta** de esta lista al momento, sin preguntar, porque no se pierde nada; sigue en los chats pasados (`code_conventions.md` §11.2.9).
  - `Past chats ›`, que abre los chats pasados.

  Cada fila carga la página con su URL, como un enlace.
- **Cuándo es la comida nueva**: no se pregunta antes (decisión del usuario del 2026-11-21). La primera línea de un chat nuevo lo recuerda: "Say when, or it is for now." Si el mensaje dice cuándo ("mañana para cenar sobre las 9"), el asistente pone la fecha y la hora a la comida; si no, es para ahora.
- El primer mensaje respondido de una comida nueva crea la comida planificada, con el tipo automático (`code_conventions.md` §7.14), aunque el asistente aún no haya añadido nada (decisión del usuario del 2026-11-21: así salir de la página no pierde el chat, por ejemplo al empezar un picoteo). La respuesta trae fuera de banda la barra con la comida ya elegida y la lista de chats, para que el siguiente mensaje siga en ella. Si el primer envío falla, no se crea nada.
- **Chats pasados** (`/assistant/history`, decisión del usuario del 2026-11-21: se pueden ver, pero no salen por defecto). Todos los chats que ya no están en la lista: los de comidas confirmadas y los chats sin comida, también los borrados de la lista (decisión del usuario del 2026-11-22), los más recientes primero, agrupados por día (el de la comida, o el del último mensaje en un chat sin comida). Cada uno con el texto de §7.7, sus hidratos y los nombres de sus alimentos, o con su primera frase y `No meal`; uno borrado de la lista lleva la etiqueta `Deleted` y sale algo atenuado. Abrir una comida confirmada (`/assistant/history/{id}`) la muestra en **solo lectura**: la barra con la comida y la conversación, sin compositor, sin botones `+1` y sin las tarjetas que solo ofrecen una acción. Una comida confirmada se cambia donde siempre, no desde el chat. Un chat sin comida se abre en la página normal y se puede seguir. Arriba, un buscador (el de las subpáginas de Ajustes) filtra mientras se escribe, con un retraso de 300 ms, por el nombre de la comida, la primera frase del chat y los nombres de sus alimentos, sin acentos ni mayúsculas (`code_conventions.md` §11.7); la URL guarda la búsqueda (`?q=`). Sin resultados dice `No chats match "…"`. `Repeat today`, arriba.
- **Dudas sobre la guía** (decisión del usuario del 2026-11-22; `code_conventions.md` §8.12). En cualquier chat se puede preguntar qué significa un valor o cómo registrar algo. La respuesta sale plegada en una línea: un `?`, la pregunta y `GUIDE`; abierta mientras es el último turno, y con `See it in the guide ›`, que abre la guía. Se guarda, pero no se reenvía al modelo.
- `No meal` es un chat solo para crear alimentos y recetas (`code_conventions.md` §8.12, **Conversación sin comida**): nada va al carrito. Viaja como `intake_event_id=none`.
- El id de la conversación viaja en un campo oculto. Vacío empieza una nueva.

**Enviar** (decisión del usuario, 2026-11-12; en segundo plano desde el 2026-11-21, `code_conventions.md` §8.12).

- Envía el botón y, en un ordenador (puntero fino con hover), también Enter; ahí Shift+Enter hace un salto de línea (decisión del usuario del 2026-11-22). En el móvil Enter siempre es un salto de línea, como en los chats del móvil. Con la lista de `/` abierta, Enter elige el alimento. El botón está activo si hay texto, una mención o alguna foto.
- **Al enviar, el mensaje pasa al chat al momento** (decisión del usuario del 2026-11-22): su burbuja aparece a la derecha, subiendo con un fundido corto (sin animación si el sistema pide reducir el movimiento), con la píldora de fotos si las lleva; el texto y las menciones salen del compositor, y la introducción de un chat vacío desaparece. Las fotos siguen en el compositor hasta que llega la respuesta.
- Mientras se sube el mensaje, aparece una burbuja `Sending` y el botón se desactiva. En cuanto el servidor lo acepta (decisión del usuario del 2026-11-21, `code_conventions.md` §8.12, **Turno en segundo plano**), la burbuja provisional pasa a ser el bloque del mensaje con una burbuja `Thinking` y la cara `thinking` de DiaBot con tres puntos que suben uno tras otro (quietos si el sistema pide reducir el movimiento, §10). Ese bloque pregunta cada 2 s si hay respuesta; se puede salir de la página y, al volver, sigue esperando o ya muestra la respuesta.
- Cuando la respuesta está, sustituye a `Thinking` el turno: el mensaje del usuario, a la derecha, con la píldora `Photo` si llevaba una foto, o `N photos` si llevaba varias; las respuestas del asistente, a la izquierda y como texto plano (solo las de un mensaje sin llamadas a herramientas: el texto que el modelo escribe junto a una llamada no es una respuesta); y las tarjetas de lo que hizo. Después se vacía el compositor (texto, menciones y fotos) y se desplaza la vista al turno nuevo.
- Si el envío falla (validación, o el asistente aún responde al anterior), el toast lo explica y el compositor se queda como estaba. Si falla la respuesta, el mensaje queda con el motivo debajo y su texto vuelve al compositor si está vacío; las fotos hay que volver a adjuntarlas.

**Usual now** (decisión del usuario del 2026-11-22). En un chat vacío de una comida, encima del compositor, una fila con la etiqueta `USUAL NOW` y hasta 5 píldoras (`web_button`) con los alimentos que más come el usuario a esta hora: una puntuación por cercanía a la hora del día (decisión del usuario del 2026-11-22, sustituye al ranking de uso filtrado por distancia media): cada comida confirmada de los últimos 60 días suma `exp(−(distancia a ahora / 90 min)²)` a cada alimento que tuvo (1 a esta misma hora, 0,64 a una hora, 0,17 a dos), y salen los de más puntuación, con al menos 0,35 (una comida a hora y media o menos), y con la mediana de lo que se comió de cada uno (`143 g`). Pulsar una no envía nada: escribe `/Nombre 150 g` al final del texto como una mención, así que se pueden juntar varias en un mensaje. Desaparece con el primer envío. Sin alimentos que cumplan, no aparece; en un chat sin comida, tampoco.

**Lo de siempre** (decisión del usuario del 2026-11-22; `code_conventions.md` §8.12). Si el usuario escribe "lo de siempre" o algo parecido, el asistente busca las comidas repetidas a esta hora y las añade, o pregunta cuál con respuestas rápidas.

**Repeat today** (decisión del usuario del 2026-11-22). En un chat pasado de una comida confirmada, junto al título, el botón en tinta `Repeat today` crea una comida planificada para ahora con lo que sirvió aquella (`code_conventions.md` §8.12) y abre su chat.

**Respuestas rápidas** (decisión del usuario del 2026-11-21; `code_conventions.md` §8.12). Cuando el asistente pregunta algo con pocas respuestas probables, debajo de su turno aparecen de 2 a 4 botones redondos (`web_button`) con las respuestas ("Homemade", "Restaurant"). Pulsar uno lo envía como mensaje del usuario, igual que si lo hubiera escrito. Solo los lleva el último turno: cualquier envío los quita.

**Preparación con un toque** (decisiones del usuario del 2026-11-21 y del 2026-11-22; `code_conventions.md` §8.12). En **todos** los alimentos que añade el asistente, por cada uno de los tres campos de preparación que el usuario no dijo (cocción, textura final y conservación), su fila en la barra de la comida lleva una línea con el nombre del campo (`COOKED`, `TEXTURE`, `KEPT`, como etiqueta de sección) y 2 o 3 píldoras con los valores más probables según el contexto, el más probable primero (`Boiled`, `Fried`, `Oven`...; `Solid`, `Mashed`...; `Fresh`, `Fridge`...). Pulsar una pone ese valor al momento, sin el asistente; la elegida queda en tinta y las demás en `control`. **Desmarcar** (decisión del usuario del 2026-11-22): pulsar otra vez la elegida vacía el campo, que queda sin dato como al vaciarlo en el carrito, para deshacer un toque equivocado. **Lo habitual primero** (decisión del usuario del 2026-11-22): el valor que más veces ha tenido ese alimento en las comidas confirmadas del usuario de los últimos 90 días va el primero de su campo, entre las opciones o añadido si DiaBot no lo ofreció, como mucho 3. Lo habitual solo ordena: el campo no se rellena sin que el usuario lo diga o lo toque. La textura final ya nace con el estado inicial del alimento (`measurement_conventions.md` §6.11), así que si ese valor está entre las píldoras sale ya elegido. La barra se vuelve a dibujar con la respuesta. (Pendiente para otro día, idea del usuario del 2026-11-22: reducir en qué alimentos hace falta preguntar los tres campos, según su relevancia y lo que se suele poner por cómo se usa el producto.)

**Avatar de DiaBot** (decisión del usuario, 2026-11-21). Como en las apps de mensajería, la cara de DiaBot (`static/images/diabot/`) va abajo a la izquierda de sus mensajes de cada turno, uno por turno. Mientras responde, la burbuja `Thinking` lleva la cara `thinking`; al llegar la respuesta, el avatar del turno nuevo pasa de `thinking` a `happy`; si falla, la burbuja se queda con la cara `confused` y el texto "Couldn't answer" hasta el siguiente envío. Las conversaciones reabiertas muestran `happy`. Las caras están apiladas y el cambio es un fundido con un pequeño rebote de escala (§10); sin movimiento, cambian sin animación.

**Botones `+1`** (decisión del usuario, 2026-11-21). Para ir añadiendo de uno en uno sin escribir ni esperar al asistente, por ejemplo en un picoteo. No hay un modo especial: están siempre que la comida tenga algo.

- Encima del compositor, una fila de botones con lo que el asistente añadió a la comida de la conversación y sigue en ella (`code_conventions.md` §8.12), lo último añadido primero: `+1 Croqueta`, con el número que lleva (`×3`). Si no caben, la fila se desplaza en horizontal. Con `No meal`, o sin nada en la comida, no aparece.
- Pulsar añade una unidad más al momento (`code_conventions.md` §8.12, **Botones `+1`**), sin llamar al asistente, y el número del botón sube. Si falla, el toast lo explica y el número no cambia.
- Mantener pulsado abre el menú encima del botón sin mover el compositor: el contenedor es `sticky` y ya sitúa el menú, así que el JS no le cambia el `position`. Ni el botón ni el menú toman el foco, para que el teclado del móvil no se cierre a mitad de la pulsación.
- Mantener pulsado (el mismo gesto que una fila de Food, §9.3.1) abre un pequeño menú con `+½`, `+2` y `−1`. `−1` no aparece cuando solo queda una unidad.
- Lo nuevo se sigue contando al asistente: en cuanto lo añade, tiene su botón.
- La fila se vuelve a pedir tras cada mensaje del asistente y tras cada pulsación.

**Fotos** (decisión del usuario, 2026-11-15: hasta 4 por mensaje, con miniaturas). El botón de la cámara adjunta fotos de un plato o de una etiqueta nutricional, por ejemplo la cara delantera y la trasera de un envase.

- Se pueden elegir varias a la vez o añadirlas de una en una, hasta 4. Las que pasan de 4 no se añaden, y un toast lo dice.
- Encima del texto aparece una miniatura de cada una, con una × para quitarla. Mientras una se prepara, su miniatura sale atenuada y el botón de enviar espera.
- Antes de enviarlas, el navegador reduce cada una a 1568 px por el lado mayor y la convierte en JPEG (`code_conventions.md` §8.12, coste).
- Si el navegador no puede, envía la original, y el servidor rechaza el mensaje si lleva más de 4 fotos, o una de más de 3,75 MB o que no sea JPEG, PNG o WebP según sus bytes. Las que acepta las vuelve a codificar sin metadatos antes de enviarlas al modelo (`code_conventions.md` §8.12).
- Se guardan desde el 2026-11-18 (`code_conventions.md` §11.2.10), pero el historial sigue mostrando la píldora `Photo` o `N photos`, sin las imágenes.

**Tarjetas.**

- `Added to the cart`: una línea por alimento, plato, receta o estimación añadidos, con sus gramos, sus hidratos y cómo se obtuvo la cantidad (U2, con las etiquetas de §9.4), y el botón `Review`, que abre el carrito.
- `Changed in the cart`: una línea por cambio en la comida, un plato o un alimento (`code_conventions.md` §8.12, **Edición de la comida**), con lo cambiado y su valor nuevo, y el botón `Review`.
- `Stored in the fridge` / `Stored in the freezer` (`code_conventions.md` §8.12, **Nevera**): una línea por táper guardado, con su nombre, su sitio y sus gramos, y el botón `Fridge`, que abre Food en la nevera. Lo sacado de un táper sale en `Added to the cart`, como `From the fridge`.
- `Remove from the cart?` (`code_conventions.md` §8.12, **Quitar del carrito**): una fila por alimento que DiaBot propone quitar, con su nombre, sus gramos y el botón `Remove` (borde y texto `danger`). Pulsarlo la quita sin pasar por el modelo y la fila pasa a tachada con `Removed`; la barra y los `+1` se vuelven a dibujar. Al reabrir el chat, una fila que ya no está en la comida sale como quitada. En un chat pasado, solo lectura, sin botón.
- `New food to review`: el nombre del alimento propuesto, de dónde sale ("Read from the label", "From the food composition table", "From Open Food Facts" o "Estimated by the assistant") y el botón `Review and save`, que abre el formulario de alta de un alimento precargado con todos los campos del borrador (`code_conventions.md` §8.12, **Alimentos nuevos**). `More details` se abre solo si el borrador rellena algo de dentro.
  - Una etiqueta añade al formulario la nota "Read by the assistant from the label. Check every value before saving."; una estimación, "Estimated by the assistant. Check every value before saving.". `Macros from` empieza en el valor de la tabla de §8.12.
  - Ciqual y OFF usan su precarga de siempre (§9.4), con lo que el asistente añada encima.
  - El borrador del navegador del formulario (§7.14) es propio de cada borrador del asistente: no recupera lo escrito en otro formulario de alta.
  - Guardar vuelve a la conversación (`/assistant?conversation_id=`) en vez de a Food, y allí el usuario le pide que lo añada.
- `New dish to review`: el nombre del plato, "Dish proposed by the assistant" y el botón `Review and save`, que abre `New dish` relleno con el borrador (`code_conventions.md` §8.12, **Platos manuales**), con una nota según su `macros_source` ("Estimated by the assistant. Check every value before saving." y equivalentes). Guardar vuelve a la conversación, como el alta de un alimento.
- `New recipe to review`: el nombre de la receta, el número de ingredientes y el botón `Review and save`, que abre `New recipe` relleno (`code_conventions.md` §8.12, **Recetas**).
  - Debajo de los campos de siempre, una sección `Ingredients` de solo lectura con la nota "Proposed by the assistant. They are added when you save; edit them afterwards in the recipe.". Lista los platos de la receta (solo si hay más de uno) y en cada uno una línea por ingrediente: nombre, gramos y su preparación (`griddle · solid · weighed cooked`). Un plato manual nuevo lleva la etiqueta `New dish` y sus hidratos estimados.
  - Guardar crea todo y abre la receta, como el alta de siempre. Si un ingrediente ya no existe, el formulario lo dice; si la receta o un plato nuevo choca con un nombre que ya tienes, se avisa como en el alta de siempre (`409`). En los dos casos no se crea nada.
- `New food added` y `New dish added` (decisión del usuario del 2026-11-21), con la etiqueta `To review`: un alimento o plato provisional creado y añadido. No se confunden con los borradores (`New food to review`), que aún no existen ni están en la comida. Un resumen de lo que ha rellenado el asistente (nombre, marca u origen, hidratos por 100 g, de dónde salen los datos y los gramos añadidos) y el botón `Review`, que abre su formulario de edición; guardar vuelve a la conversación. Una vez revisado, la tarjeta lo dice en vez de mostrar `Review`.
- Sugerencia de **Repeticiones** (`code_conventions.md` §8.12): el nombre de lo repetido, cuántas veces en 90 días y `Save as dish` (o `Save as recipe`). Al pulsarlo, el botón queda desactivado y la tarjeta enlaza a lo creado.
- Al terminar un turno con provisionales sin revisar en la comida, la respuesta del asistente lo recuerda en una línea.

Las tarjetas se leen de los resultados guardados de las herramientas, así que una conversación reabierta muestra las mismas.

**Cómo escribir** (decisión del usuario, 2026-11-13). Bajo la introducción de una conversación vacía, un `<details>` plegado, `How to write`, con la guía breve en inglés: mencionar con `/` y dar la cantidad; una frase de preparación vale para todos los alimentos que nombra; las palabras de cocción y su valor; decir "weighed cooked" o "raw" en arroces, pastas y legumbres; conservación, textura y madurez; hora y platos; y cómo pedir un alimento nuevo (foto de la etiqueta o "estímalo") o una receta (pegar el texto, y "quick add" o "manual" para los ingredientes que no tienes).

**Mencionar un alimento con `/`.**

- Escribir `/` al principio del texto o después de un espacio o de un salto de línea abre, **encima del compositor**, una lista de sugerencias, como los comandos de Claude. Lo que se escribe después de `/` filtra la lista; admite espacios, porque los nombres los tienen.
- Busca entre lo que el usuario ve en Food: alimentos (`catalog`), platos (`manual_intake`, sin añadidos rápidos) y recetas, con la misma regla de visibilidad y la misma búsqueda sin acentos ni mayúsculas (`code_conventions.md` §11.7). La búsqueda abarca el nombre, y también la marca en los alimentos y el origen en los platos.
- **Orden.** Con texto, primero por cómo encaja el nombre (igual, empieza por, lo contiene, solo se parece) y, dentro de cada grupo, favoritos, después los más comidos en los últimos 60 días, y por último por nombre. Sin texto después de `/`, solo salen los favoritos y los comidos en esos 60 días, en ese orden. Las recetas no tienen uso, porque lo consumido no las referencia (`code_conventions.md` §11.7). Se devuelven como mucho 20.
- Cada fila es una fila `control` compacta (§8): el nombre (dos líneas como mucho, como en §9.6), y debajo el tipo (`Food`, `Dish` o `Recipe`), la marca u origen y, en alimentos y platos, los hidratos (por ración si la tiene, si no por 100 g). Una receta no los muestra: salen de sus ingredientes. Una estrella marca los favoritos. La lista enseña unas 6 filas y el resto con scroll propio.
- **Teclado**: ↑ y ↓ mueven la selección, que empieza en la primera fila; Tab o Enter eligen la seleccionada; Esc cierra la lista sin elegir. Con la lista cerrada, Enter hace un salto de línea y se envía con el botón. **Toque o clic** en una fila la elige.
- Al elegir, el texto `/consulta` se sustituye por `/Nombre del alimento ` y el alimento se añade a las menciones del mensaje, que se muestran como píldoras encima del `<textarea>` con una × para quitarlas. Quitar la píldora borra también su `/Nombre` del texto; borrar el texto quita la mención.
- La lista se cierra sola si se borra el `/`, si el cursor sale de la consulta o si, tras un espacio, la consulta deja de dar resultados (se queda como texto normal, que el asistente interpreta).
- Las menciones se envían como `entry_type` + `entry_id`, nunca como nombre, y el servidor las vuelve a leer (`code_conventions.md` §8.12).

| Acción | `hx-target` | `hx-swap` | Éxito | Error |
|---|---|---|---|---|
| `GET /assistant/mentions?q=` (al escribir tras `/`, con un retraso de 150 ms; una respuesta que llega tarde se descarta) | `#assistant_mentions` | `innerHTML` | las filas, o una línea `No foods match` | sin sesión: `401`, por el canal de errores |

| `GET /assistant/thread?conversation_id=` (tras un envío fallido, para mostrar lo que ya hicieron las rondas anteriores) | `#assistant_thread_box` | `innerHTML` | la conversación, y la barra de la comida fuera de banda | comida confirmada o borrada: `404` por el canal de errores |
| `POST /assistant/history/{id}/repeat` (`Repeat today`) | — | `none` | `HX-Redirect` al chat de la comida nueva | comida que no es del usuario o no confirmada `404`: toast |
| `POST /assistant/conversations/{id}/hide` (papelera de un chat sin comida en la lista) | la fila | `outerHTML` | vacío: la fila desaparece | chat que no es del usuario `404`: toast |
| `POST /assistant/preparation/{portion_id}` (`field`, `value`, `conversation_id`; al pulsar una píldora de preparación) | `#assistant_meal_bar` | `outerHTML` | la barra con el valor elegido | no ofrecido o fila que ya no está `404`, comida confirmada `409`: toast |
| `POST /assistant/remove/{portion_id}` (`conversation_id`; al pulsar `Remove`) | la fila de la tarjeta (`closest [data-removal-row]`) | `outerHTML` | la fila quitada; la barra y los `+1` fuera de banda | no propuesta o ya quitada `404`, comida confirmada `409`: toast |
| `POST /assistant/message` (`multipart/form-data`: `message`, `mentions`, `photo` (repetido, hasta 4), `intake_event_id`, `conversation_id`) | `#assistant_thread` | `beforeend` | el mensaje con `Thinking`, que pregunta por su respuesta | validación `422`, conversación ajena `404`, otro mensaje respondiéndose `409`: status, cuerpo vacío y toast |
| `GET /assistant/turn/{id}` (cada 2 s, desde el bloque `Thinking`) | el propio bloque | `outerHTML` | `204` mientras espera; el turno, con el id de la conversación, la fila `+1` y la barra de la comida fuera de banda y, si creó la comida, la lista de chats; o el bloque de fallo | sin sesión `401` |

Las cuatro exigen el header `HX-Request` (`403` si falta). Repetir un envío es un mensaje nuevo: el asistente puede volver a añadir lo mismo, y la copia se quita en el carrito.

### 9.12 Guía de criterios (decisión del usuario, 2026-11-21)

Para que los campos de calidad del dato se rellenen siempre con el mismo criterio, la web explica qué significa cada valor que hay que elegir, en Ajustes y junto a cada selector.

**De dónde sale el texto**

- La norma son las convenciones: `study_conventions.md` §6.3 (U1, U2, madurez, fracción comida) y `measurement_conventions.md` (§4.4 lo comido, §5.2 el peso en cocido). La guía es su versión corta, en inglés (§7.12): una línea por valor, sin detalle técnico.
- Todo el texto está en un solo sitio, `domain/guide.py` (desde el 2026-11-22, para que también lo lea DiaBot, `code_conventions.md` §8.12), y de ahí salen la página de Ajustes, los pop-ups (`components/guide.py`) y las respuestas del asistente. No se escribe una definición en un componente ni se lee de los `.md`.
- Cada tema recorre su enum, así que un valor nuevo aparece solo. Si no tiene definición, la guía dice `Definition pending.`. Quien añade o cambia un valor (por ejemplo, en U2) escribe su línea de la guía en el mismo cambio.
- Un tema cuyas definiciones aún no están acordadas se marca como pendiente (`Pending`) y lista sus valores sin definición. Hoy lo están `Cooking`, `Conservation` y `Final state` (`study_conventions.md` §6.3, **Preparación de una porción**).

**En Ajustes**

- El botón `Guide` abre `/settings/guide`, con `Back` a Ajustes (§5). Rediseño del 2026-11-21 (decisión del usuario):
  - Arriba, fija y pegada al borde superior (sin margen), la cabecera de subpágina de Ajustes (`components/settings/subpage.py`, la misma que Tags, §9.10): barra de vidrio con `Back`, el título y el buscador. Debajo del buscador, una línea dice cuántos resultados hay y en cuántos apartados.
  - El índice y cada apartado van en su propio contenedor (`web_container`), como el resto de la app.
  - Después, el índice (`Contents`): cada tema numerado (`01`, `02`…) con cuántas opciones tiene. Pulsarlo baja a su apartado dentro de la página, sin cambiar la URL ni añadir entradas al historial.
  - Debajo, un apartado por tema: número, título, qué se elige y una lista de definiciones (opción y significado), separadas por líneas finas, sin tarjetas. Cada apartado acaba en `↑ Contents`, que vuelve al índice.
  - **Buscar** filtra en la página (`static/js/guide.js`), sin distinguir mayúsculas ni acentos: una opción coincide por su nombre, su definición o el título de su tema. Se ocultan los temas sin resultados, y en el índice aparecen bajo cada tema las opciones que coinciden, con enlace a cada una. Con un solo resultado el índice se oculta, y el resultado sigue bajo el título de su tema. Enter lleva al primero.

**Junto a cada selector**

- Un botón `?` pequeño junto a la etiqueta del campo abre el pop-up `guide_modal` con solo ese tema, o con el grupo de preparación (cocción, estado final, conservación y madurez). No se sale de la página.
- El pop-up está una sola vez en toda la web, fuera de `#main_content` (`render_page`, `components/ui.py`), así que un repintado de la página no lo borra. Se construye con `ModalLayer` (§8) y su contenido se pide al servidor cada vez, como el de rescate (§9.6). Al abrirse desde otro pop-up (el `Adjust` del carrito) queda encima, y al cerrarlo se vuelve al de debajo, tal como estaba.
- El botón no envía ningún campo del formulario en el que está (`hx-params="none"`) y no navega.
- En los formularios de alta y edición, el `?` que ya tenía cada campo (§9.1) abre la guía en los campos que tienen tema, en vez de su aviso de texto.
- Dónde está hoy: `Amount from` (carrito, ficha de un alimento) y `Amount usually from` (formularios); `Macros from` (formularios); la preparación (pop-up `Adjust` del carrito, `Preparation` de la ficha, ingredientes de una receta, `Ripeness` de la línea de rescate) e `Initial state` (formularios); `Weighed cooked` (carrito, ficha, receta); `Eaten` (confirmar en el carrito). Un selector nuevo de uno de estos campos lleva su `?`.

| Acción | `hx-target` | `hx-swap` | Éxito | Error |
|---|---|---|---|---|
| `GET /settings/guide/{topic}` | `#guide_modal_body` | `innerHTML` | el tema; al llegar se abre el pop-up | sin sesión: `401`; tema desconocido: `404`. Por el canal de errores |

Exige el header `HX-Request` (`403` si falta).


### 9.13 Cartas guardadas, `Menus` (decisión del usuario, 2026-11-22)

Lo que DiaBot ha guardado de las fotos de cartas de restaurante (`code_conventions.md` §8.12, **Cartas**; tabla `menu_item`, §11.2.12). No es tan importante como Food, así que no ocupa sitio en la cabecera ni en las píldoras.

- **Entrada.** Un botón cuadrado con el icono de una carta abierta, a la derecha del buscador de Food y con su mismo alto (`web_container`, `aria-label` "Restaurant menus"). Sale siempre, aunque no haya cartas; la página explica entonces cómo se guarda una. Abre `/food/menus`.
- **En la búsqueda de Food.** En la pestaña de búsqueda (`all`), con texto, después de los resultados del usuario y antes de Ciqual y Open Food Facts, un bloque `From your menus` con como mucho `MENU_FOOD_SEARCH_ROWS` (3) platos. Usan la misma fila que el resto de resultados: nombre; sitio, sección y precio en gris; y la descripción. Si hay más, `See all in Menus ›` abre Menus con esa búsqueda. Tocar un plato abre su carta con el plato buscado. Así no se acumulan muchas filas de otra fuente.
- **`/food/menus`, una sola página filtrada por su URL**: `q` (búsqueda), `place` (una carta) y `section`, cada uno opcional.
  - **Cabecera:** `‹ Food`, `Menus`, el buscador de platos (nombre, descripción y sitio, sin acentos; reemplaza solo la lista y la URL) y una fila de controles.
  - **Fila de controles:**
    - Un botón con el sitio elegido (`All places ▾`) que abre un pop-up `Places`. Ahí están `All places` y cada sitio con cuántos platos tiene y cuándo se guardó, el elegido en negrita y con ✓. Desde 8 sitios lleva su propio buscador y la lista hace scroll, así que aguanta las cartas que se acumulen. Elegir un sitio conserva la búsqueda y quita la sección.
    - Las secciones, con el estilo de las píldoras de Food (tinta la elegida): `All` y solo las secciones que tienen algún plato, en una fila con scroll lateral.
  - **Lista:**
    - Con un sitio elegido, sus platos por sección, cada uno con su papelera, y al final `Delete this menu` en rojo. Las dos piden confirmación (`ConfirmActionModal`), porque el borrado no se puede deshacer. Borrar el último plato vuelve a la lista sin sitio.
    - Sin sitio elegido, un grupo por sitio. Sin búsqueda ni sección, cada grupo muestra `MENU_PLACE_PREVIEW` (4) platos con su sección y `All N ›` para abrir ese sitio. Con búsqueda o sección, todos los que coinciden. Aquí no se borra.
  - **Sin cartas:** una línea que explica cómo se guardan. **Sin coincidencias:** `No dishes match "…"`.
- **No se editan a mano.** Para cambiar o completar una carta se manda otra foto a DiaBot, que actualiza los platos que ya están. La página lo dice bajo los controles.

| Acción | Destino | Swap | Respuesta | Error |
|---|---|---|---|---|
| `GET /food/menus` (`q`, `place`, `section`) | página; el buscador, `#menus_list` | — / `outerHTML` | la página en ese estado; un sitio que no es del usuario o una sección desconocida se ignoran | — |
| `POST /food/menus/items/{id}/delete` | la fila | `outerHTML` | vacío: la fila desaparece; si era el último de su sitio, `HX-Location` a la lista | plato que no es del usuario `404`: toast |
| `POST /food/menus/delete` (`place`) | — | — | `HX-Location` a la lista, con aviso | sitio sin platos del usuario `404`: toast |

### 9.14 Histórico, `History` (decisiones del usuario del 2026-11-28)

Para repasar un día ya comido y corregir lo que haga falta sin que la página parezca cargada. Sustituye a la antigua página de estadísticas (`Stats`) en la isla, con su mismo icono: su total de hoy y su media quedan dentro de la gráfica del día. Ruta `/history`, con el día en la URL (`?day=AAAA-MM-DD`; sin él, hoy; un día futuro abre hoy y una fecha mal escrita es un `422`).

- **Qué es un día.** El día natural de cada comida en la zona en la que se apuntó (`timezone_at_event`, `measurement_conventions.md` §9.1), de 00:00 a 23:59. Una comida de madrugada cuenta en el día en que cae. La insulina del día se cuenta igual, por la zona de cada inyección; el día de insulina de los bolis (06:30, §8.4) es solo para elegir boli. Solo salen comidas confirmadas y no archivadas.
- **Cabecera.** Una flecha a cada lado (`‹` y `›`, botones redondos) y en el centro la fecha (`sáb 28 nov` en el idioma de la interfaz, `Today` si es hoy) con una línea debajo (`4 meals · 1,840 kcal`). No se avanza más allá de hoy: la flecha de la derecha se apaga. Cambiar de día es cambiar de vista, no de página (§5): sustituye la URL y no añade entrada al historial; la página no guarda copia (`hx-history="false"`).
- **Calendario.** Tocar la fecha abre un pop-up (`ModalLayer`, §8) con el mes: los días con alguna comida llevan un punto, el día abierto va en tinta y los días futuros, apagados y sin acción. `‹` y `›` cambian de mes (no más allá del actual). `Today` lleva a hoy; `Cancel` o tocar fuera, cierran. Tocar un día lo abre y cierra el pop-up. El mes del día abierto llega con la página, así que el pop-up se abre ya completo; al cambiar de mes se pide al servidor (`/history/calendar?month=AAAA-MM`).
- **Glucosa, macros y deporte** (decisiones del usuario del 2026-12-09 y del 2026-12-10). Debajo del peso, una sola tarjeta con tres pestañas arriba (un control segmentado): `Glucose` (por defecto), con la gráfica de glucosa del día y sus cifras (§9.24); `Macros`, con la gráfica de macros de abajo, igual que antes; y `Fitness` (§9.25), que cambia también lo de debajo: en vez de la lista del día salen sus tarjetas y sus entrenos. Cambiar de pestaña es solo de la página (CSS y JS, sin petición) y no se guarda: al volver a entrar está `Glucose`. Mientras se pasa de un día a otro, o se vuelve de una comida o de un entreno, la abierta se mantiene (2026-12-10), para poder repasar varias noches seguidas.
- **Gráfica del día** (pestaña `Macros`). Una tarjeta con una barra por macro (hidratos, proteína y grasas, cada uno con su color, §8): gramos y porcentaje de la energía. El porcentaje es la energía del macro (4 kcal/g los hidratos y la proteína, 9 las grasas) entre la suma de las tres, así que suman 100. Sobre cada barra, una marca en tinta con **la media diaria de los 90 días anteriores** (los días con alguna comida confirmada; el día abierto no cuenta). La barra y la marca comparten escala: la mayor de las dos ocupa el 80 % del ancho. Sin días anteriores no hay marca, y la leyenda lo dice.
- **Elegir la gráfica** (decisión del usuario del 2026-11-28). Arriba a la derecha de la tarjeta, tres píldoras pequeñas, la elegida en tinta (§9.11): `Bars` (la de arriba, por defecto), `Ring` y `Stacked`. Tocar una la guarda al momento en la cuenta (`users.history_chart`, `bars`, `ring` o `stacked`) y repinta solo la tarjeta del día abierto; la elegida se queda en todos los días y en todos los dispositivos hasta que se cambie. Las tres usan los mismos datos, colores y media:
  - `Ring`: un anillo con el porcentaje de energía de cada macro y las kcal en el centro; al lado, cada macro con sus gramos y, debajo en gris, su media (`avg 180 g`).
  - `Stacked`: las kcal grandes con la media al lado (`avg 1,920`), una sola barra partida por el porcentaje de energía y, debajo, los gramos de cada macro con su media.
- **Peso** (decisiones del usuario del 2026-12-03). Entre la cabecera y la gráfica del día, todos los días, una fila con el mismo contenedor que la gráfica (`web_container`, `components/history/weight_trend.py`): `WEIGHT`, el peso de ese día, una línea pequeña en gris de los 30 días hasta él y `›`. Si ese día no hubo peso, el que le corresponde en la línea con `≈` delante (`≈ 73.6 kg`): la interpolación lineal entre el peso anterior y el siguiente o, en los extremos, el más cercano. Sin ningún peso, `—`. Tocarla abre un pop-up (`ModalLayer`, §8) con la gráfica de los pesos hasta ese día: una línea suave en tinta sobre un degradado `ice`, con el último punto marcado, la fecha de inicio, el mínimo y el máximo, y arriba el cambio del rango (`−0.3 kg in 30 days`). Debajo, cuatro píldoras `7D`, `30D` (por defecto), `90D` y `All` (decisión del usuario del 2026-12-10: desde el primer peso, incluidos los importados de Apple Salud; `+4.0 kg since 3 Feb 2025`). Un día con un peso apuntado en la app y otro importado enseña el de la app. Cada punto es el último peso de su día local, colocado por su fecha, así que los huecos se ven. Las tres gráficas llegan con la página y se cambian con CSS, sin petición. **La línea siempre avanza en el tiempo y no se pasa de los pesos** (decisión del usuario del 2026-12-12): es una cúbica monótona (Fritsch-Carlson), porque la curva anterior (Catmull-Rom) se doblaba hacia atrás cuando los días estaban desigualmente separados. **Al tocarla o pasar el dedo** sale, como en la de glucosa, el peso más cercano con su día (`73.4 kg · 3 Dec`) y su punto (`static/js/weight_chart.js`).
- **`More`.** Debajo de la gráfica, un `<details>` plegado (§9.1) con el resto de lo que se guarda del día, en filas de nombre y valor agrupadas: *Nutrients* (azúcares, saturadas, fibra, cafeína en mg y alcohol en g), *Insulin* (rápida: unidades y número de bolos; basal: unidades) y *Log* (rescates: cuántos y sus hidratos; y la parte de lo comido que se pesó con báscula, la media de `amount_confidence` de las comidas ponderada por `ingested_amount`). Un valor sin datos se muestra como `—`, nunca como `0` (§6). Una inyección sin unidades cuenta como bolo pero no suma.
- **Lo del día** (decisión del usuario del 2026-12-09, que sustituye a la lista de solo comidas). Una sola lista en orden de hora con todo lo del día: comidas, inyecciones (§9.24, con las unidades del boli si las hay), lecturas del glucómetro, cambios de sensor y entrenos (§9.25). Va partida por franjas: *Morning* de 06:00 a 13:59, *Afternoon* de 14:00 a 20:59 y *Night* de 21:00 a 05:59, por la hora local de cada cosa. Cada franja es un `<details>` (§9.1) con su etiqueta y un resumen (`2 meals · 3 doses · 1 reading · sensor`); al entrar está abierta solo la de la hora actual, para que no se vea todo seguido. Una franja sin nada no sale. Una inyección del boli dudosa lleva `?`; una posible comprobación (`study_conventions.md` §4.2) lleva la píldora `Real dose?` con `Yes` y `No`, que se responden ahí mismo. Por ahora las filas de inyección, lectura y sensor son solo de lectura; editarlas desde aquí está pendiente (`audit/deuda_pendiente.md`).
- **Comidas por confirmar** (decisión del usuario del 2026-12-10). Justo encima de esa lista, en un día sin comidas anotadas, la tarjeta de §9.26. No sale en la pestaña `Fitness`.
- **Comidas** dentro de esa lista. Cada fila: hora, nombre (el propio; si no, el tipo de comida, `Lunch`; y en un rescate, ejercicio o comida sin tipo, el derivado de sus alimentos), una píldora con el tipo solo si es `rescue` o `exercise` (la de rescate en `warning`) y otra con los hidratos de lo comido. Una comida sin detalle (`study_conventions.md` §6.3) se llama como su tipo o, sin tipo, `Rough meal`; lleva la píldora `Rough` y, en la de hidratos, los aproximados con `≈` (`≈ 40 g`, `≈ ?` sin cifra), que no suman en la gráfica ni en `More`. Su fila abre su propio detalle (**Comida sin detalle**, abajo). Si tiene más de una tanda, cada tanda va debajo en una línea más pequeña: nombre, offset (`+45`) e hidratos. Tocar la fila abre el detalle de la comida; tocar una tanda, el detalle en esa tanda. Sin comidas: `Nothing logged this day`.
- **Los pinchazos, con su comida** (decisión del usuario del 2026-12-10). Cada rápida que pertenece a una comida (`study_conventions.md` §4.7) va dentro de la fila de esa comida y no en la suya: hora, cuándo fue (`with the meal`, `25 min after`, `2 h 18 after · correction`) y unidades. Es una descripción, nunca una valoración. El resumen de la franja las sigue contando. Conservan su fila la basal, las que no son de ninguna comida, las que esperan respuesta (`Real dose?`) y, en la madrugada, las de una comida del día anterior, que dicen `for the meal 3 h 10 earlier`. Las mismas líneas salen en el detalle de la comida, con la zona si se anotó.
- **Detalle de una comida** (`/history/event/{id}`). Se monta con las piezas de la tarjeta del carrito (§7.1): la cabecera con el nombre, la hora, la fecha y el tipo; el resumen de macros; las tandas con sus filas y `Adjust`; y la hora de fin. Lo que cambia es el final: en vez de *Before you confirm* y `Confirm meal`, un bloque *After the meal* con lo comido de cada tanda (solo lectura: se corrige cambiando las cantidades), las inyecciones de la comida y las notas. `Eating out` sigue en el bloque. Arriba, `‹ Back` vuelve al día (§5) y la etiqueta `EATEN MEAL`. Abierto desde una tanda, baja hasta ella.
- **Añadir a una comida ya comida** (decisión del usuario del 2026-11-30). Para lo que se olvidó anotar. El detalle lleva `+ Add food`, que abre Food en **modo histórico** (`/food?eaten_meal=<id>`). El modo se guarda en la cookie `daybetes_eaten_meal` (2 h, solo para este navegador), así que sigue al abrir la ficha de un alimento. Mientras dura:
  - arriba, la barra `Adding to Lunch · 28 Nov (eaten)` con `Done`, que borra la cookie y vuelve al detalle de la comida. Si la comida aún no tiene detalle, debajo va `Only rough carbs ›`, que hace lo mismo y abre así su formulario aproximado;
  - *Add to* lista solo esa comida (y sus tandas con `+ New plate`); su selector se llama `eaten_event_id`, no `intake_event_id`, así que una petición solo añade a una comida ya comida cuando lo dice expresamente, y el servidor comprueba que es del usuario, está consumida y no archivada;
  - añaden el `+` de la lista, `Add to meal` de la ficha (de un alimento, un plato o una receta) y el añadido rápido. No sirven la nevera (ni sacar de un tupper ni guardar lo que sobra) ni DiaBot, que son de ahora;
  - **el rayo añade a esa comida** (decisión del usuario del 2026-12-10). Su pop-up (§9.6) dice arriba `Adding to Lunch · 28 Nov`, no pide tipo de comida ni fecha y hora, porque la comida ya tiene los suyos, y su botón es `Add to meal`. `Rescue` y `Exercise` solo cambian los alimentos que ofrecen: no cambian el tipo de la comida. Va a la tanda elegida en *Add to*, con su tiempo. `Rough` corrige lo aproximado de la comida (la misma acción que su formulario, `POST /history/rough/{id}`), termina el modo y vuelve a ella; con alimentos ya no hay nada aproximado que corregir y la pestaña no sale. El rayo de Inicio y su `Log rough meal` crean siempre una comida propia, también mientras dura el modo, para no meter nada sin querer en una comida que no toca;
  - lo añadido cuenta como comido entero, y en la misma transacción se recalcula lo que se guardó al confirmar (`measurement_conventions.md` §6.9.3).
- **Comida sin detalle** (decisiones del usuario del 2026-11-30 y del 2026-12-10). Primero lo aproximado y después, si se quiere, la comida entera:
  - **Lo aproximado.** Su detalle (`/history/event/{id}`) es el formulario de la pestaña `Rough` (§9.6) relleno, con la cabecera del carrito (§9.5): el nombre grande, la papelera y `Wed 9 Dec at 08:47`, que se corrige tocándolo. Debajo, los hidratos, la grasa y la proteína, sus pinchazos (solo lectura) y `Save`. Guardar sin cambiar la hora conserva el tipo de comida.
  - **La comida entera.** `Edit the whole meal ›` abre la misma comida en la tarjeta del carrito (`/history/event/{id}?full=1`). Mientras no tenga alimentos, en el sitio de los macros va `≈ 45 g` (nunca un `0`) y `+ Add food`, que abre Food en modo histórico. Tampoco salen las tandas: la primera llega con el primer alimento. `‹ Back` vuelve a lo aproximado.
  - **El primer alimento la convierte en comida normal**: deja de ser sin detalle y conserva aparte lo aproximado (`study_conventions.md` §6.3), y desde ahí su detalle es el de cualquier comida.
  - La papelera la archiva, con confirmación, y vuelve al día.
- **Qué se edita de una comida confirmada.** Todo lo de la tarjeta, salvo lo que solo tiene sentido antes de comer: no hay `Keep part in fridge`, `Save as recipe` ni lo comido por tanda. Cada escritura sobre sus porciones recalcula en la misma transacción lo que se guardó al confirmar (`measurement_conventions.md` §6.9.3). Borrar la comida la archiva (`deleted_at`) y vuelve al día. Las inyecciones se ven pero no se cambian aquí, y quitar un ingrediente no lo devuelve a su tupper (`measurement_conventions.md` §4.8.6).

### 9.15 Alimentos sin macros (decisión del usuario del 2026-11-29)

Un alimento o plato con hidratos, grasa y proteína a `0` (`measurement_conventions.md` §6.6, **Alimentos sin macros**), como el agua, solo deja ajustar la cantidad:

- **Ficha**: el nombre y sus datos, *Add to*, la cantidad, `Log` y los botones de la nevera. Sin *Preparation*, preparación por confirmar, `Amount from`, *Macros Summary* ni *Details*. Si tiene cafeína o alcohol, una línea con ellos.
- **Carrito**: la fila con el nombre, la papelera, mover de tanda y la cantidad. Sin la línea de preparación, preparación por confirmar, `From` ni `Adjust`.
- **Receta**: la fila del ingrediente con el nombre, mover de tanda, la papelera y la cantidad, sin `Preparation` ni la preparación por confirmar.

### 9.16 Atajo del iPhone para geles y bebidas (decisión del usuario del 2026-11-29)

Seguridad y rutas en `code_conventions.md` §5.2.1; qué se guarda, en `study_conventions.md` §6 (N).

- **Ajustes, `Shortcuts`.** Un botón más en Ajustes abre la página: los tokens con su nombre, cuándo se crearon y su último uso, cada uno con `Revoke` (pide confirmación, en rojo); un campo de nombre y `New token`, que enseña el token una sola vez con `Copy` y un aviso de que no se volverá a ver; y debajo, los pasos para montar los dos atajos (*Gel* y *Drink*) en la app Atajos, con la URL de la web ya puesta.
- **Revisión.** Las tomas del atajo por revisar entran en el aviso `To review` de Food (§9.3), que suma las dos cosas, y la lista empieza con la sección *From the shortcut*, antes que los alimentos de DiaBot. Cada toma es una tarjeta compacta de una línea: el nombre, la hora y la cantidad en raciones (editable, sin caja, como en el carrito); a la derecha, un botón redondo con ⇄ (`Replace`), uno con ✓ (`Accept`) y la papelera. Debajo, pequeño y en gris, `Add to a meal ›`, que despliega las comidas cercanas (las de 3 horas antes o después de la toma) para pasarla a una de ellas; casi nunca hace falta, así que no destaca.
  - `Accept` la quita de la lista: deja de estar por revisar.
  - `Replace` abre un pop-up con los alimentos de su misma lista primero y un buscador para el resto (sin añadidos rápidos); elegir uno cambia el alimento y conserva la cantidad en gramos, como `Change food` (§7.1). Sigue por revisar. Si la toma o lo elegido es una receta base, la toma se rehace con lo elegido en su ración (100 g en un alimento sin ella).
  - **Una receta base** (decisión del usuario del 2026-11-30) es una tarjeta con su nombre y la cantidad en gramos, el total de sus ingredientes; al cambiarla, cambian todos en proporción (`measurement_conventions.md` §4.7). `Add to a meal` pasa todos sus ingredientes.
  - La papelera la borra entera, con confirmación.
  - `Add to a meal` pasa su porción a la comida elegida, en una tanda propia con su hora como offset, y borra la toma suelta. Queda revisada.
- Fuera de la lista, una toma por revisar se ve en el histórico como cualquier comida.
- El pop-up del rayo (§9.6) gana la pestaña `Drinks`, con su tipo de comida; desde ahí no queda por revisar.


### 9.17 Deshacer (decisiones del usuario del 2026-11-30)

Para rehacer al momento un cambio hecho sin querer en lo que va al estudio. Sustituye al "undo de 15 segundos" de la deuda (2026-09-23).

- **Qué se deshace.** Los borrados: un alimento o una receta base de una comida, una tanda, una comida (planificada o del histórico), una comida sin detalle, una inyección y archivar un alimento o un plato. Y las ediciones de una comida del histórico (también de una sin detalle) y de una inyección. Las ediciones de una comida planificada no: se corrigen en el carrito. También corregir o borrar un registro del estudio (§9.18), como una lectura del glucómetro (decisión del usuario del 2026-12-03); registrar uno nuevo no.
- **Cómo se ve.** Una barra abajo, sobre la barra de navegación, con lo que se hizo y `Undo`: `Deleted Rice · Undo`, `Changed Lunch · Undo`. No caduca mientras sigas en la página.
- **Solo el último cambio.** Uno nuevo sustituye la barra, y el anterior ya no se puede deshacer.
- **Se quita al refrescar o al ir a otra página.** Si es la propia acción la que lleva a otra página (borrar una comida del histórico vuelve al día), la barra sale una vez en la página de llegada.
- **`Undo`** deja lo cambiado como estaba antes y recarga la página. Si desde entonces cambió algo que lo impide, el toast dice `This can no longer be undone.` El contrato del servidor está en `code_conventions.md` §11.2.14.
### 9.18 Registros del estudio, `Log` (decisión del usuario del 2026-12-02)

Lo que la app no saca del sensor ni del reloj (`study_conventions.md` §2.2 K–Q). Contrato del servidor en `code_conventions.md` §11.2.15.

- **Menú** (decisión del usuario del 2026-12-03; `My day` desde el 2026-12-12, para que no suene a estudio clínico). El bloque `My day` va arriba, justo debajo de la comida en curso (§9.2), con cuatro botones en dos columnas: `Glucometer`, que abre el glucómetro (§9.19); `Check-in` (que pasa a `Check-in ✓` y `done today` cuando el de esta mañana ya está); `Weight`, que abre la báscula (§9.20); y `All logs`, que lleva a la página. Debajo, a lo ancho, la fila del sensor con su anillo y `Change`, que abre el aplicador (§9.23).
- **El check-in se abre solo por la mañana** (decisión del usuario del 2026-12-03). El día del estudio empieza a las 6:00 locales (`CHECK_IN_START_HOUR`, `domain/study_log.py`). A partir de esa hora, mientras falte el check-in de hoy, el menú abre su pop-up al cargarse, **una vez al día en ese navegador**: lo recuerda en `localStorage` (clave `check_in_auto_opened`, con la fecha), como otras comodidades de la interfaz, así que cerrarlo basta para seguir usando la app y no vuelve a salir hasta el día siguiente. Rellenarlo después se hace con el botón `Check-in` (`static/js/study_log.js`).
- **El check-in se puede apagar** (decisión del usuario del 2026-12-12). Está encendido para todos, también en `quick` (`users.morning_check_in`, `code_conventions.md` §11.2.22). Se apaga en Settings (la fila `Morning check-in`, debajo de `Meals`, que también lo vuelve a encender) o con `Don't ask me again`, un enlace discreto debajo del despertador nuevo (no al corregir uno). Apagado, el menú no tiene el botón `Check-in` ni su pop-up, y no se abre solo; el glucómetro ocupa su fila entero. El enlace cierra el despertador, avisa `No more check-ins. Settings brings them back.` y repinta el menú. Lo ya registrado no cambia, y desde la página `Log` se puede seguir apuntando uno.
- **Vida del sensor** (decisión del usuario del 2026-12-03). Un sensor dura los días de su marca desde que se pone, o 15 (`SENSOR_LIFE_DAYS`) si no tiene (§9.23). El sensor puesto es el último cambio registrado. Su línea cuenta días naturales locales, como los bolis y los tuppers: `day 2 · 14 days left`; el último día, `ends today at HH:MM` en `warning` (también en `warning` con 1 día); acabado, `ended · log the new one` en `danger`; sin ninguno, `none logged`. La misma línea va en el botón `Sensor change` de la página `Log`.
- **Página `Log`.** `Back`, el título (`All logs`, como el botón que la abre; antes `Study log`) y una rejilla con un botón por tipo (`Glucometer` y, mientras falte, `Morning check-in` en tinta), los **periodos abiertos** (sin fin o con un fin que aún no ha pasado), con el aviso de cerrarlos, y los registros de los últimos 7 días agrupados por día local, el más reciente arriba. Desde el 2026-12-09 (decisión del usuario) la lista no incluye las lecturas del glucómetro, los cambios de sensor ni los pesos, que ya se ven en el histórico; sus botones siguen. Cada fila dice su tipo y una línea con lo registrado.
- **Pop-ups.** Uno por tipo, con la hora y la fecha a la vista (estos registros se escriben a menudo después); el del glucómetro, el del peso y el del registro de la mañana son aparatos dibujados (§9.19, §9.20 y §9.22). Tocar una fila abre el suyo con lo guardado, `Delete` a la izquierda (en el glucómetro, `DELETE` junto a la marca) y la confirmación antes de borrar. Los errores salen dentro del pop-up; al guardar se cierra y repinta la lista que muestra los registros (la que lleva `data-study-log-refresh`, con la URL que la da) o el menú. Un registro nuevo avisa (`Glucometer logged`); corregir o borrar uno no avisa, porque sale la barra de deshacer (§9.17).
- **Escalas 0–4** del registro de la mañana: cinco botones con el número y una palabra; sí/no, dos botones. El estrés de un evento de contexto tiene además `–` (no indicado).
- **Tipo de periodo y de evento de contexto.** Un texto con sugerencias, como el nombre de la medicación (decisión del usuario del 2026-12-03): se elige uno de serie o uno ya usado, o se escribe uno nuevo, que se guarda tal cual y se sugiere la próxima vez (`code_conventions.md` §11.2.15).
- **Periodo.** `Illness` (escrito o elegido) muestra los campos de tipo de enfermedad y fiebre; el resto de tipos los oculta y no los guarda.
- **Medicación.** El nombre sugiere los ya escritos. Una línea recuerda que lo que tiene 1 g de hidratos o más por toma se registra como alimento.
- **Volver a la página.** La página `Log` y la de lecturas del glucómetro llevan `hx-history="false"`: al volver a ellas con `Back` se piden de nuevo, para que la lista ya tenga lo guardado en otra.

### 9.19 Glucómetro (decisiones del usuario del 2026-12-03)

Una lectura de glucemia capilar se escribe en un glucómetro dibujado, que se abre como pop-up desde el menú, la página `Log` o la de lecturas. Es lo que más se registra: como pop-up se abre al instante, sin cambiar de página. El aparato está en `components/glucometer.py` (`GlucometerModal`), el script en `static/js/glucometer.js` y los estilos `.meter*` y `.lcd*` en `input.css`.

- **El aparato.** Decisión del usuario del 2026-12-03: la primera versión, con la marca arriba y dos teclas, se parecía demasiado al Accu-Chek Guide Me, y la variante B (carcasa clara) quedaba plana. Se queda la distribución de B; los materiales, tras probar el negro y plateado de la primera (todavía recordaba al Accu-Chek), son los de la web: carcasa nacarada (`surface` a `control`) con los brillos de `web_glass`, un lavado `wash-peach` de la página, un canto en `line` algo oscurecido que contrasta un poco con la carcasa y su sombra cálida; la cara, hundida en ella (`page` a `control`, sombra interior); y en `ink` solo lo que en un aparato es oscuro: el marco grueso de la pantalla, la tecla (como `web_button_primary`, pero en relieve) y la ranura. Con volumen, no plano: brillos y sombras dibujados, sin `backdrop-filter` dentro del pop-up (§8). Bastante margen entre la pantalla y el borde. Más alto que ancho, estrecho y más redondo abajo, y, de arriba abajo, una pantalla LCD que ocupa casi todo el frente (la lectura queda centrada en el espacio que sobra), una tecla partida y la marca; saliendo por abajo, una tira reactiva con una franja amarilla en la punta. No es de cristal ni una tarjeta (§8): es un objeto dibujado, como los tuppers de la nevera (§9.8), sobre el fondo oscurecido de los pop-ups. Tocar fuera lo cierra. Al abrirse, el foco va al aparato y no a su primer campo, para que el móvil no abra solo el selector de la hora.
- **La marca.** Debajo de la tecla, donde un glucómetro lleva el nombre del fabricante, el logo de DayBetes en blanco y negro. Al corregir una lectura, a su lado, `DELETE` en rojo, con confirmación; el logo se desplaza a la izquierda para que los dos queden centrados.
- **Todo está en la pantalla, que imita la de un glucómetro real.** Arriba, la hora (`9:38`) y la fecha en día-mes (`3-12`); en el centro, la lectura con tres dígitos grandes; abajo, el motivo, `NOTE` y `mg/dL`. Los números son **dígitos de siete segmentos** dibujados en SVG, ligeramente inclinados. Solo se ven los segmentos encendidos: los apagados no dejan rastro, porque dificultaban la lectura. Vacía, la lectura muestra `---`.
- **Escribir y elegir.** Cada parte de la pantalla tiene encima su campo real, transparente:
  - la lectura, un campo de texto (`inputmode="numeric"`, 3 cifras como máximo, solo dígitos) que abre el teclado numérico; tocarla selecciona lo que hay, para escribir encima; lo escrito aparece en los segmentos y `Enter` guarda;
  - la hora y la fecha, campos nativos de hora y fecha, que abren el selector del móvil; la pantalla sigue lo elegido.
  - Mientras algo tiene el foco, la pantalla se ilumina un poco, como un glucómetro encendido.
  - Tocar el motivo lo cambia, en bucle: sin indicar (`WHY?`, tenue), `MORNING`, `CHECK LOW`, `CHECK HIGH` y `OTHER`. Se guarda en un campo oculto.
  - `NOTE +` despliega la nota dentro de la pantalla, bajo esa línea, con la letra de la pantalla, y pasa a `NOTE −`; plegada con texto, `NOTE ·`. Se despliega y se pliega animando su altura (excepción de §10).
- **La tecla** es una sola pastilla negra, como el cuerpo, partida en dos, con los símbolos en blanco dibujados con los mismos segmentos de la pantalla; cada mitad se aclara un poco al pulsarla. **☰** cierra el pop-up y abre la página de lecturas; **✓** guarda.
- **El teclado sale solo** (decisión del usuario del 2026-12-03). Cuando la tira ha terminado de entrar (unos 550 ms), la lectura toma el foco y el móvil saca el teclado numérico, sin cortar la animación. No lo toma si el usuario ya ha tocado otro campo. En iOS el teclado solo sale si el foco viene de un toque, así que allí sigue haciendo falta tocar la lectura.
- **Nueva o corregida.** Una lectura nueva toma la hora actual cada vez que se abre. Al corregir una, la pantalla lleva `EDIT`. Corregirla o borrarla se puede deshacer (§9.17). Un error sale debajo del aparato, que sigue con lo escrito.
- **Página de lecturas** (`/log/glucometer`, tras ☰; en la propia página, ☰ solo cierra el glucómetro, para no meter la misma página dos veces en el historial). Al cargar, `static/js/navigation.js` borra de la copia de htmx para `Back` las páginas que no deben guardarse (`hx-history="false"`) y la antigua página del glucómetro, que si no volvía al ir atrás. `Back`, el título, `Glucometer · new reading` y las lecturas de los últimos 7 días agrupadas por día, como la página `Log`. Tocar una abre el glucómetro con ella cargada.
- **La tira** (movimiento, excepción de §10):
  - al abrir, aparece entera debajo del aparato y luego entra en su ranura (260 ms);
  - al pulsar ✓, la lectura se envía en el acto y, mientras, la sangre llena toda la franja amarilla desde el centro hacia los lados (180 ms);
  - guardada, la pantalla parpadea, la tira sale hasta verse entera y se desvanece, en un solo movimiento; entonces se cierra el pop-up y se repinta la lista o el menú. Si hay un error, la sangre se retira y la tira se queda.
  - con el teclado del móvil abierto, ✓ lo cierra y la tira espera a que haya bajado (como mucho 600 ms), para que la página no se mueva mientras sale.
  - El hueco del pop-up de corregir (`#study_log_modal_slot`) solo abre el pop-up con su propio intercambio, no con el de su error, que también le llega: si no, al guardar se volvía a abrir y la tira volvía a entrar (salía, entraba y volvía a salir). `dbOpenModal` tampoco avisa de que se abre (`dbModalOpened`) un pop-up que ya estaba abierto.
- **Una sola fuente.** El servidor pinta la pantalla ya encendida, así que se lee bien antes de que cargue el script. El mapa de dígitos a segmentos y los textos del motivo están solo en `components/glucometer.py`, y el script los lee del aparato (`data-lcd-digits`, `data-lcd-reasons`).
- **Colores propios** (pedidos por el usuario para que parezca un aparato real): `lcd`, `lcd-ink`, `strip-tip` y `blood`. Solo se usan aquí; la carcasa usa los de la web.

### 9.20 Báscula (decisiones del usuario del 2026-12-03)

El peso se apunta en una báscula de baño dibujada, que se abre como pop-up desde el menú o la página `Log`. Está en `components/scale.py` (`ScaleModal`, `ScaleLayer`), el script en `static/js/scale.js` y los estilos `.scale*` en `input.css`.

- **El aparato.** Una báscula cuadrada de cristal nacarado con los materiales del glucómetro (§9.19): carcasa `surface` a `control` con los brillos de `web_glass`, un lavado `wash-peach`, la sombra cálida y un reflejo de cristal por encima. Encima, un asa de electrodos fina de acero, solo decorativa (hay básculas así). El acero se mezcla de `ink` y blanco: no hay colores nuevos.
- **La pantalla** (variante A, minimalista). Bajo el cristal, sin marco: un tinte oscuro de `ink` translúcido con el borde difuminado y los dígitos de siete segmentos del glucómetro en blanco con un brillo suave; solo se ven los segmentos encendidos. Arriba la hora y la fecha y, en grande, el peso con un decimal y `kg`. Como en el glucómetro, son campos reales transparentes encima: tocar el peso lo selecciona para escribirlo, y la hora o la fecha abren el selector del móvil. Enter guarda. Los helpers de los dígitos son los del glucómetro (`lcd_digits`, `lcd_zone`…) y el script reutiliza su pintado (`window.dbLcd`).
- **Las teclas.** Iconos táctiles grabados en el cristal, abajo: a la izquierda ☰ (`muted`) despliega los últimos pesos; a la derecha ✓ (`ink`) guarda. Entre ellas, la marca: el logo de DayBetes en blanco y negro.
- **El teclado sale solo** (decisión del usuario del 2026-12-03). Al terminar de aparecer el pop-up (260 ms), el peso toma el foco y sale el teclado, con la misma regla que el glucómetro (§9.19).
- **El histórico, en la báscula.** ☰ trae los 10 últimos pesos (`GET /log/weight/history`) y los despliega entre el asa y la báscula: el asa sube y la báscula baja (excepción de altura de §10). Tocar ☰ otra vez lo pliega. Tocar un peso pliega la lista y, cuando ha terminado de plegarse, lo carga en la propia báscula (`GET /log/weight/{id}/scale` sustituye la capa del pop-up, `swap:320ms`): la pantalla muestra `EDIT`, ✓ guarda la corrección y `DELETE` aparece junto a la marca, con la confirmación (que llega a un hueco junto al pop-up, fuera de él). Al cerrar el pop-up con un peso cargado vuelve la báscula nueva (`GET /log/weight/scale`). Corregir o borrar se puede deshacer (§9.17).
- **La gráfica no va en la báscula** (estorbaba y dejaba de parecer una báscula): está en el histórico (§9.14, *Peso*).

### 9.21 Ajustes, `Meals` (decisión del usuario del 2026-12-01)

Los ajustes se agrupan por lo que el usuario está haciendo cuando le importan, no por la tabla donde se guardan. `Meals` reúne lo que decide cómo nace y se rellena una comida; `Injection log` e `Insulin pens` se quedan con las inyecciones y los bolis. Lo que salga del carrito en adelante (por ejemplo, los gramos del "chorro de aceite") va aquí.

`/settings/meals`, desde el botón `Meals` de ajustes, con la cabecera de subpágina (§9.10). De arriba abajo:

- **`How much you log`**: el modo (`Quick` / `With meals`) y, con `With meals`, la lista `What I want to log` con sus tres atajos y los grupos plegados (§9.27). Cada toque se guarda al momento (`POST /settings/meals/logging_mode`, `/logging_preset` y `/logging_field`, este último con el estado pedido, no un "cambiar") y responde con el bloque leído de nuevo, con abierto el grupo que se acaba de tocar; un valor que no es del enum da `422`.
- **`Insulin by default`**: una frase con un número, `Turn insulin on from [10] g of carbs`, y debajo qué hace (`measurement_conventions.md` §8.2, **Valor automático de `insulin_dose`**). Se guarda al cambiar (`POST /settings/meals/insulin_threshold`, `auto_insulin_min_carbs`, entero de 0 a 100) y responde con el bloque leído de nuevo (§6); un valor fuera de rango da `422` por el canal común (`error_conventions.md` §7.1).
- **`Meal type schedule`**: las franjas de cada tipo de comida, que antes tenían su propia página (`/settings/meal_type_schedule`, que ya no existe); sus filas y sus rutas de guardar y restablecer no cambian.

### 9.22 Registro de la mañana: despertador (decisiones del usuario del 2026-12-03)

El registro de la mañana se rellena en un despertador de dos campanas dibujado, que se abre como pop-up desde el menú o la página `Log` (y solo, una vez al día, por la mañana, §9.18). Está en `components/alarm_clock.py` (`AlarmClockModal`), el script en `static/js/alarm_clock.js` y los estilos `.clock*` en `input.css`.

- **El aparato.** Un despertador de dos campanas con asa y patas de acero, en los materiales claros del glucómetro y la báscula (§9.19 y §9.20): carcasa nacarada `surface` a `control` con el lavado `wash-peach`, cara hundida y sombra cálida. El acero se mezcla de `ink` y blanco: no hay colores nuevos.
- **La pantalla**, pequeña y arriba, como la de la báscula: la hora actual (solo de adorno) y, a la derecha, la mañana del registro en día-mes, con el campo de fecha transparente encima, que abre el selector. Al corregir uno, `EDIT` entre ambas.
- **La mesa de mezclas.** Tres deslizadores verticales, `SLEEP`, `STRESS` y `MOOD`, que paran en cinco posiciones (0–4); debajo, la palabra del nivel (`Good`, `Low`…). Son `input type="range"` reales. **Uno sin tocar no tiene respuesta**: espera en el medio, apagado, con `—`, y guardar sin moverlo da el error de esa pregunta. Así no se guarda un 2 que nadie eligió. Tocar el mando de uno ya contestado, sin moverlo, le quita la respuesta (por si se movió sin querer); arrastrarlo o tocar otro punto de la guía contesta. Un registro ya hecho (o el de hoy, abierto desde el menú) llega con sus valores.
- **Abajo**, el interruptor `SYMPTOMS` (apagado, no; encendido, en tinta, sí), `NOTE +`, que despliega la nota sobre las teclas, y ✓, que guarda. Debajo, la marca: el logo en blanco y negro, y `DELETE` a su lado al corregir uno, con confirmación.
- **Suena al abrirse solo**: el despertador tiembla sobre sus patas y las campanas más, y se va calmando, en 1 s (excepción de §10). Solo cuando se abre por sí mismo por la mañana (§9.18), la primera vez que se entra en la app ese día; abierto a mano con `Check-in` o desde `Log`, no suena (decisión del usuario del 2026-12-12).

### 9.23 Cambio de sensor: aplicador (decisiones del usuario del 2026-12-03)

- El pop-up del cambio de sensor es un aparato dibujado, como el glucómetro, la báscula y el despertador (excepción de §8): una bandeja nacarada con el display arriba (hora y día, con inputs nativos encima), las marcas y, justo debajo, un torso visto por detrás.
- **Torso.** Visto de espaldas, como la imagen que pasó el usuario (2026-12-03): cuello, hombros, los brazos hasta el antebrazo y la espalda hasta la cintura, cortado arriba y abajo; sin cabeza ni clavículas, para que no se confunda con la vista de frente. Plano, con la piel y un borde algo más oscuro (los tonos de esa imagen, `#f9cdac` y `#eeb594`, solo en este dibujo), una línea de la columna y los omóplatos apenas marcados. En cada brazo, detrás de la parte de arriba, el sitio del sensor en discontinua. Se elige un brazo tocando su mitad (radio): solo ese lado tiene color y el otro queda gris, con un degradado en el centro de la espalda en vez de un corte. Sin aplicador en el centro.
- **Marcas** (`code_conventions.md` §11.2.16). Chips con nombre y días encima de los brazos; la elegida en `ink`. Un cambio nuevo propone la del sensor puesto. `+` abre un hueco animado, con los campos y botones de los formularios de la web, el de añadir una (nombre y días, `Cancel` y `Add`) y una `×` en cada chip para borrarla. Al añadirla (o con `Cancel`) el hueco se cierra animado, al revés, y la nueva queda elegida. Sin marcas, el sensor cuenta 15 días.
- Al pulsar ✓, el aplicador entra por el lado de fuera del brazo, aprieta, se retira y desaparece, y el sensor se queda en su sitio del brazo, blanco (unos 0,85 s). Después se envía el formulario. Sin brazo elegido o con movimiento reducido (§10), se envía al momento.
- Al corregir un cambio sale `EDIT` en el display y `DELETE` junto a la marca, y el sensor ya está puesto en su brazo.
- **En el menú**, una fila del bloque `My day`, con el mismo fondo que sus botones: un anillo con los días que le quedan (`ink`; `warning` el último día y `danger` acabado), `N days left · left arm`, la marca y cuándo acaba, y `Change`, que abre el aplicador. Tocar la fila abre `Sensor changes`, los últimos 20 cambios (fecha, brazo y marca); uno abre el aplicador con él para corregirlo o borrarlo.

### 9.24 Gráfica de glucosa (decisiones del usuario del 2026-12-09)

La glucosa de un día con lo que la explica. Va en el inicio (§9.2, la tarjeta) y en la pestaña `Glucose` del histórico (§9.14). Boceto de referencia: `plan/bocetos/grafica_glucosa.html` (C2 y P3). Datos: `measurement_conventions.md` §14.3 y §14.4, `study_conventions.md` §4.2; servidor en `code_conventions.md` §11.2.17.

- **Tarjeta del inicio.** `web_container` con la etiqueta `Glucose` y, a la derecha, la píldora pequeña `Import` con una flecha hacia abajo. Debajo, la gráfica de hoy (de 00:00 a 24:00) y, abajo a la izquierda, el último valor grande con la flecha de tendencia y `mg/dL`, y debajo pequeño su hora y hace cuánto (`19:41 · 12 min ago`). Tocar la tarjeta (fuera de `Import`) abre el histórico de hoy. Sin lecturas: `No sensor data yet`.
- **Importar.** `Import` abre el selector de archivos del sistema y lo sube al elegirlo. Vale para los dos archivos, el CSV de LibreView y el del reloj (`.json.gz`, `measurement_conventions.md` §14.5): la app reconoce cuál es. Al acabar, un aviso con lo añadido y la tarjeta se repinta. Volver a importar el mismo archivo no duplica nada.
- **Color del valor** (decisión del usuario del 2026-12-09). Cuatro niveles fuera de rango, más oscuros cuanto más graves pero suaves, sin el rojo de `danger` ni el naranja de `warning` (que la gráfica no culpe): por debajo de 54 en `glucose-very-low` y de 54 a 69 en `glucose-low`, en rojos; de 181 a 250 en `glucose-high` y por encima de 250 en `glucose-very-high` (250 desde el 2026-12-10, antes 240: es el límite del consenso, `study_conventions.md` §4.7), en ámbar dorado y naranja claros y vivos, nunca apagados ni marrones (2026-12-09). En rango, en tinta. La línea de la gráfica, el último punto, el valor grande y la píldora de una lectura del glucómetro cambian de color igual en esos umbrales.
- **Tendencia.** La pendiente entre el último valor y el de unos 15 min antes (el más cercano entre 10 y 20 min): `↑` a 2 mg/dL/min o más, `↗` de 1 a 2, `→` entre −1 y 1, `↘` de −1 a −2 y `↓` a −2 o menos. Sin un valor anterior, sin flecha.
- **La gráfica** (rediseño del usuario del 2026-12-12, que sustituye a las capas de antes; boceto `plan/bocetos/grafica_glucosa_v3.html`). La curva manda y lo demás es contexto en voz baja; el detalle sale al consultarlo. Dentro de la zona de la curva solo van la banda de 70 a 180 en el tono suave de éxito y la línea de las lecturas históricas, cortada en los huecos de más de 20 min (calentamiento, Bluetooth). Ni ventanas de comida, ni líneas de dosis, ni velo sobre lo que queda de día: el último punto ya marca el ahora. Los escaneos no se dibujan: salen en la lectura al deslizar. Un hueco de 2 h 30 min o más entre dos tramos dice `no data` en su centro, para que no parezca un fallo.
- **Escala.** De 40 al pico del día más 20, como mínimo 220 y como mucho 400 (2026-12-12; antes, como mínimo 260): la curva gana alto en un día sin altas. Dos días no se dibujan a la misma escala; las cifras de abajo y los límites marcados sí son comparables.
- **Sin cifras sobre la curva** (decisión del usuario del 2026-12-12, que quita el máximo y el mínimo del día rotulados del mismo día). Ningún valor se escribe en la curva en reposo: el pico de una comida, de un entreno o de una noche sale en el panel del enfoque, escrito, con un punto pequeño sin número en la curva.
- **Glucómetro.** Una gota pequeña en su valor, blanca con el borde del color de ese valor, **sin número**: así no hay textos que se monten. Dos gotas a menos de 8 px se dibujan como una. El valor sale al deslizar (`Glucometer 120 · 03:10`) y en la lista del día.
- **Franja de arriba: sueño y deporte** (2026-12-12; antes, sombras a toda la altura de la curva). Una franja fina sobre la curva, de lado a lado, en tinta muy suave. El sueño es un tramo en `ice-deep`, un entreno en `sport` y un rato activo sin entreno en `sport` más flojo. Encima de cada tramo, centrado, un icono pequeño: una luna o el del deporte; un rato activo no lleva. Si dos iconos se pisan, se dibuja el primero. La hora de acostarse puede ser del día anterior: se ve la parte de cada día. Lo tomado como ejercicio (un gel) es un aro blanco con borde `sport-deep` en la franja, a su hora.
- **Cambio de sensor.** Un disco pequeño en la franja, a su hora, y el calentamiento (desde el cambio hasta la primera lectura, como mucho 2 h) con un rayado muy suave en la curva. Sin texto: al deslizar dentro de él sale `New sensor · warming up`.
- **Fila de eventos: comidas e insulina** (2026-12-12; antes, una fila de comidas y dos de insulina). Una sola fila bajo la curva.
  - **Una comida es una píldora en su hora**: los hidratos sobre el color de los hidratos y, pegadas a su derecha en tinta, las unidades de rápida de esa comida, sumadas (`32g` `3U`; `?` si alguna no tiene unidades). Son de la comida los pinchazos que la regla de `study_conventions.md` §4.7 le une: el bolo y los tardíos, también la corrección tardía. El detalle de cada pinchazo está en la lista del día.
  - **Lo comido en las 2 h siguientes a una comida va en su misma píldora**, con los hidratos sumados (`plan/causas.md` §8: un postre pequeño no es otra comida). Los rescates y lo tomado como ejercicio no cuentan como comida.
  - **Un rescate** es una píldora en `warning` con sus hidratos. **Un pinchazo de rápida sin comida** (corrección, probable comida sin registrar o no se sabe) es una píldora en tinta con sus unidades.
  - **La basal** (decisión del usuario del 2026-12-12, que la devuelve a la gráfica) es una píldora hueca en su hora, blanca con borde y texto en tinta (`16U`), en la misma fila; al apretarse pasa a un aro hueco. La leyenda la nombra (`basal`).
  - **Si una píldora pisaría la anterior**, primero se queda solo con los hidratos y un punto de tinta pegado si lleva insulina; si aún pisa, es un punto del color de su píldora. Ninguna se sale de la tarjeta: se encajan dentro de los bordes. Todo se ve completo al deslizar y en la lista del día.
  - Una posible comprobación sin responder no se dibuja.
- **Día de viaje** (`measurement_conventions.md` §14.6). Debajo de la gráfica del histórico, una línea pequeña: `Time zone changed around 14:15 (London). Times are approximate.` y `Fix`, que abre un pop-up con la hora. Corregida, la línea no sale.
- **Histórico.** La misma gráfica, más alta y con el día abierto, y con lectura al deslizar: el dedo sobre la gráfica muestra `valor · HH:MM` en el punto (dentro de un calentamiento, `New sensor · warming up`) y, si hay a 10 min o menos una inyección, sus unidades y tipo (`2U rapid`), y si hay una lectura del glucómetro, su valor (`Glucometer 120`).
- **Enfoque al tocar** (fase 2, acordada el 2026-12-12). Solo en el histórico; la tarjeta del inicio sigue abriendo el histórico. Se puede tocar cada píldora de la fila (comida, rescate, rápida sin comida, basal), cada tramo de la franja (sueño, entreno, rato activo, gel; zona táctil de unos 24 px de alto; un gel dentro de un entreno lo cuenta el entreno y no se toca aparte) y cada gota del glucómetro. Las subidas y bajadas no se tocan todavía: pelearían con la lectura al deslizar y llegan con "Explica" (`plan/causas.md`, en enero), que entrará en este mismo panel.
  - **En la gráfica.** El tramo enfocado, a toda altura en tinta muy suave: una comida, desde la primera de su píldora hasta el final de la última (estimado si no lo tiene) más 30 min; un rescate o un gel, 1 h desde su hora; una rápida sin comida, 3 h; un entreno, un rato activo o una noche, su duración; una gota, 15 min a cada lado. Dentro, la curva a su color y los escaneos como puntos pequeños; fuera, la curva atenuada. Una línea fina de cada pinchazo enfocado, de la fila a la curva, y un punto pequeño sin número en el pico del tramo. Lo demás de la fila y de la franja, atenuado.
  - **El panel**, bajo la gráfica, **describe sin juzgar**, con un título y unas líneas cortas. Una comida: lo comido con su hora si la píldora junta varias, cada pinchazo con su papel y su distancia a la comida (`12:15 · 3U bolus · 25 min before`; `late` o `correction` para los tardíos, `study_conventions.md` §4.7), y la glucosa al empezar, el pico con su hora y lo que tarda, y el valor al final. Un entreno o un rato activo: duración, distancia, glucosa al empezar y al acabar, el más bajo del tramo y los geles. Una noche: sus horas, el tiempo en rango, el más bajo y el más alto. Un rescate o un gel: la glucosa a su hora y 30 min después. Una rápida sin comida: la glucosa al pincharse y 2 h después, y `logged as a correction` si así se apuntó. La basal: sus unidades y su hora. Una gota: cada lectura del grupo con la del sensor a esa hora.
  - **Salir.** Tocar lo mismo otra vez, o un sitio de la gráfica sin nada que enfocar, vuelve al reposo; tocar otra cosa cambia el enfoque. Deslizar sigue leyendo la curva también con algo enfocado. Al cambiar de día, el día nuevo sale en reposo.
- La gráfica lleva `data-no-swipe` (§13): arrastrar sobre ella la lee y no cambia de página. Debajo, cuatro cifras de las lecturas históricas del día: tiempo en rango (70–180), media, tiempo por debajo de 70 y variabilidad (CV), con una barra partida por debajo, en rango y por encima. Con menos de 24 lecturas en el día, las cifras son `—`.
- **Animación de entrada.** La línea se dibuja de izquierda a derecha (excepción de §10).

### 9.25 Deporte, sueño y cuerpo, `Fitness` (decisiones del usuario del 2026-12-10)

Lo del reloj, leído junto a la glucosa. Boceto de referencia: `plan/bocetos/fitness.html`. Datos: `measurement_conventions.md` §14.5; servidor en `code_conventions.md` §11.2.18; piezas en `components/fitness.py`.

- **Sin nota global.** Cada dato se compara con lo normal en el usuario (`usual_v1`), nunca con un objetivo ni con otros. Fuera de lo normal se dice sin juzgar (`below your usual`), sin rojo ni naranja.
- **Pestaña `Fitness` del histórico**, de arriba abajo:
  - `Last night`: la hora de dormirse y de despertarse, las horas dormidas en grande, lo que dijo en el registro de la mañana (`You said: Good`), una barra con la franja normal y la marca de esa noche, y la glucosa más baja y más alta de la noche. Debajo, si hubo siesta, `Nap · 45 min`.
  - `Your body last night`: pulso y variabilidad mientras dormía (`Heart rate, asleep`, `Heart variability, asleep`), cada uno con su normal.
  - `Movement`: los METs del día por cuartos de hora agrupados en medias horas. Gris quieto, `sport-soft` en un rato activo y `sport` en un entreno. Sin datos no hay barra. Encima, los minutos activos sin entrenar; debajo, los pasos.
  - Los entrenos y los ratos activos del día. Tocar un entreno abre su detalle. Un rato activo pregunta `what was it?`: abre un pop-up para ponerle tipo y nombre, y pasa a ser un entreno.
  - `+ Add a workout`, para uno sin reloj: el mismo pop-up, vacío.
  - `Fitness level · VO2 max`: la línea de los últimos 12 meses hasta ese día, una media por mes, y su último valor. Con su aviso: `The watch is not exact: look at the direction, not the number.`
  - Un día sin importar lo dice (`Not imported yet`), distinto de un día importado sin nada.
- **Fila de un entreno** (en la lista del día y en la pestaña): hora, icono, nombre, una línea pequeña con lo que haya (`10.5 km · 1 gel`, o los minutos) y una píldora con lo que cambió la glucosa (`−54`), sin color: bajar no es bueno ni malo.
- **Iconos.** Cada tipo de entreno tiene el suyo (`_KIND_ICONS`): trazos de 16 × 16 en línea, decorativos (`aria-hidden`), porque el nombre va siempre al lado. El pulso genérico queda solo para `Other` y los ratos activos.
- **Detalle** (`/history/workout/{id}`). `‹ Back`, nombre, fecha y horas. La glucosa y el pulso en **dos gráficas con el mismo reloj, una encima de otra, nunca dos escalas en una**, desde 30 min antes hasta 2 h después, con el entreno sombreado, los valores al empezar y al acabar, y los geles y rescates en su momento. Cuatro cifras: distancia (si la hay), minutos, pulso medio y esfuerzo (`you said /10`; el del reloj solo si no hay otro, `watch says /10`). `Also acting on your glucose`: la rápida con cuánto antes, los hidratos con su minuto y la última comida. `Your last 8 runs`: el cambio de cada una, con un punto lleno si no actuaba nada más y un anillo si sí (§14.5). Al final, la nota y `Hide this workout` (o `Delete` si lo apuntó el usuario), con confirmación.
- **Entreno que siguió en marcha, o con una parada** (decisión del usuario del 2026-12-10, §14.5). **La app pregunta, nunca recorta sola.**
  - En el detalle, bajo el título, una tarjeta por duda: `Looks like you finished at 19:43` con `Trim` y `Keep as it is`; `Looks like you stopped for 44 min` con `Mark as a pause` y `Keep as it is`.
  - En la lista, la línea pequeña de la fila lo avisa: `finished at 19:43?`, `stopped for 44 min?`.
  - `Change end time`, junto a las horas, abre un pop-up con la hora. Uno importado no puede acabar después de lo grabado; uno del usuario, sí.
  - `Your changes`: el fin corregido con el original al lado, las pausas y lo que se dejó como estaba, cada uno con `Undo`. Una pausa se ve más clara en la gráfica.
- **Para más adelante** (decisión del usuario del 2026-12-10): la página de tendencias, la recuperación y el estrés.

### 9.26 Comidas por confirmar (decisión del usuario del 2026-12-10)

En un día sin anotar, la app propone a qué horas se comió y el usuario lo confirma de un toque. Regla: `study_conventions.md` §4.6; servidor: `code_conventions.md` §11.2.19; piezas: `components/history/meal_guess.py`.

- **Cuándo sale.** De ayer a hace 7 días, con 1 comida principal anotada o ninguna y alguna dosis que parezca una comida. Hoy no: todavía se puede anotar.
- **Forma** (rehecha el 2026-12-10 a petición del usuario, con el lenguaje del carrito, §9.5). Una tarjeta con el título grande, `How? ›` a la derecha, una línea de tinta y una fila por dosis, separadas por líneas finas: la hora grande, la comida que sería por sus horarios (`Breakfast?`) y, debajo, unidades y glucosa. A la derecha, × y ✓ en dos botones redondos de 44 px con el mismo aspecto, porque *no* y *sí* pesan igual; su nombre accesible lleva la hora. Al contestar, la fila dice la comida, con `Add detail ›` debajo (toda la fila abre su detalle, §9.14), o `Not a meal`; a la derecha, `Undo`.
- **Acciones**, debajo, como texto subrayado (§9.5): `Another time`, `Unusual day` (marca el día como raro; con ✓ si lo está) y `Skip day` (quita la tarjeta y no se vuelve a preguntar).
- **`Another time`** abre un pop-up (§8) con las **horas sugeridas** que la regla no propuso (`study_conventions.md` §4.6), una por fila y en orden: `14:20 · 1.5 U` si hay una dosis, `17:30 · glucose rose` si la glucosa subió sin nada que lo explique. Un toque añade la comida y cierra el pop-up, con `Undo` en su fila. **No se pregunta por ellas**: no cuentan como pendientes, no salen en el inicio y no hace falta contestarlas. Debajo, una hora y `Add meal`. Si hay una dosis a 30 min o menos, la comida toma la hora de esa dosis y el aviso lo dice.
- **`How? ›`** abre un pop-up con la regla en palabras y sus números. Si se ha ajustado, desde cuándo, con `Go back`.
- **Todo contestado**: se pliega en `Meals confirmed`, que se abre para corregir.
- **Sin culpa.** No cuenta días sin anotar, no los marca en rojo, no insiste y no se acumula. El texto pregunta, no reprocha.

### 9.27 Cuánto apuntar: modo y lista de campos (decisiones del usuario del 2026-12-12)

Cada usuario decide cuánto apunta y la interfaz se adapta. Dónde se guarda: `code_conventions.md` §11.2.21.

**El modo** (`logging_mode`):

- **`quick` (Rápido).** Food sin carrito: la comida sin detalle en grande, el rayito con todos sus tipos y una pestaña con sus alimentos. Elegir un alimento lo guarda al momento. No tiene lista de campos: se ve lo que se ve, sin `More detail`. Cómo es (decisiones del usuario del 2026-12-12):
  - **La página.** `/food` enseña el cuerpo del pop-up del rayito (§9.6) en la propia página, no en un pop-up: las pestañas son `Rough` (primera y abierta al entrar), las de cada etiqueta de sistema y `My foods` (la última). `My foods` ofrece lo que el usuario ha comido en cualquier tipo de comida, lo más reciente primero, y al buscar, todos los alimentos que ve, con el tipo de comida que toca a esa hora. Sin `×` ni `Cancel`: `Clear` vacía las líneas. Al guardar, el cuerpo vuelve vacío en la misma pestaña y sale el aviso de siempre.
  - **Un alimento** se elige como en el rayito: añade su línea con la cantidad y se guarda con `Log meal` (o `Log rescue`), varios a la vez si se quiere.
  - **Lo que se guarda en los 30 minutos siguientes o anteriores a otra comida comida del mismo tipo, con detalle, se añade a esa comida** (a su última tanda), para que History no se llene de comidas de un alimento. Un rescate es siempre su propia comida: cada uno trata una baja. Solo en `quick`.
  - **La biblioteca** (`Manage my foods`, `/food?library=true`) es la página de Food de siempre, para crear y editar alimentos. Una URL con una vista de Food (`filter`, `search_mode`…) también la abre.
  - **El carrito** solo se ve mientras quede alguna comida planificada, para poder confirmarla o borrarla. Cada página lo pregunta al cargarse (`GET /cart/visibility`) y de nuevo al cambiar de modo en Settings.
- **`meals` (Con comidas).** Food con el carrito, que aparece como comida en curso al añadir el primer alimento. Lo que se ve lo decide la lista de abajo.

**La lista "What I want to log"** (solo en `meals`), en Settings. Cada campo tiene una clave, y cada clave pertenece a un grupo. Lo que no está en ningún grupo (`Always`) se ve siempre y no sale en la lista. Vale para la comida (carrito, detalle del histórico, ficha al registrar, líneas del rayito) y para los formularios de alta y edición de alimento, plato y añadido rápido. Las recetas, por ahora, no la usan.

| Grupo | Clave | Campos que controla |
|---|---|---|
| `Always` | — | Alimentos, cantidad y unidad, tipo de comida, día y hora, nombre de la comida, insulina (dosis, boli y zona), lo comido al confirmar; en el formulario: nombre, categoría, nutrientes, ración y `Favorite` |
| `When you ate` | `end_time` | `Meal ended` y `Plate ended` (§7.16) |
| | `offset` | `When eaten` de la tanda con `Apply all`, y el del ingrediente con su hora exacta |
| | `plates` | `+ Add plate`, nombre de la tanda, `Move` y el selector de tanda al añadir (§7.7) |
| `How you measured` | `amount_method` | `From` de la porción, `Amount usually from` del alimento, `how measured?` del añadido rápido y `Weighed` de lo comido (§7.14) |
| | `cooked_weight` | `Weighed cooked` |
| | `serving_method` | `Serving is` |
| `Data quality` | `macros_source` | `Values from` |
| | `macros_confidence` | `How sure` de la etiqueta |
| `Context` | `eating_out` | `Eating out` |
| | `preparation` | Cocción, estado final y conservación, la preparación por confirmar y el estado inicial del alimento |
| | `ripeness` | `Ripeness` |
| | `notes` | Notas de la comida y descripción del plato o del añadido rápido |
| `Extra nutrition` | `caffeine_alcohol` | `Caffeine` y `Alcohol` |
| | `glycemic_index` | Absorción y su `How sure` |
| | `nutriscore`, `nova`, `yuka` | Las tres puntuaciones |
| | `cooking_factor` | `Cooking factor` |
| `Product` | `brand`, `origin`, `subtype`, `barcode` | Marca, origen, subtipo y código de barras |

Las acciones (cambiar el alimento, `Keep part in fridge`, sobras, guardar como receta, borrar) no son campos: siempre están.

**Atajos.** Tres botones marcan la lista de golpe; tocar una casilla la pasa a `Custom`, salvo que la lista quede igual que la de un atajo, que entonces vuelve a marcarse.

- `Minimum`: ninguna clave, solo `Always`.
- `Normal`: `offset`, `plates`, `amount_method`, `cooked_weight`, `macros_source`, `eating_out`, `preparation`, `notes`, `brand`, `origin` y `caffeine_alcohol`.
- `All`: todas, que es la interfaz anterior a esta sección.

El reparto de claves en grupos y atajos vive en un único módulo del dominio (`domain/logging_fields.py`) y la interfaz no lo repite. Lo visible es lo del atajo o la lista, más las claves obligatorias del estudio (`REQUIRED_FIELDS`, vacío hoy), que se ven aunque no estén marcadas.

**Una sola regla para pintar un campo**: se pinta si su clave es visible **o si ya tiene valor**. Lo decide un único helper, nunca cada componente por su cuenta. Así, desmarcar o cambiar de modo no esconde ni borra nada que ya esté apuntado, y al editar algo antiguo se ven sus datos. El valor con el que nace una fila no cuenta como valor: el offset `0` de cada tanda y porción es "con la comida" (`measurement_conventions.md` §4.6.1), no algo que el usuario haya dicho.

**`More detail`.** Cada comida y cada formulario lleva, al final, un `<details>` plegado con los campos ocultos, para una vez suelta. No cambia la lista. Si no queda ningún campo oculto, no aparece. En `quick` no hay `More detail`: los campos ocultos de un formulario siguen en la página, fuera de la vista, para que se envíen y editar no borre nada.

**El selector de tanda** al añadir solo aparece con `plates` visible o si la comida ya tiene más de una tanda. Sin él, el alimento va a la misma tanda que el selector habría elegido (§7.7). Sin `plates` en la lista, ni ese selector ni `Move` ofrecen `+ New plate`: solo se elige entre las tandas que la comida ya tiene (y `Move` no se dibuja si solo hay una). El servidor tampoco crea una tanda nueva para ese usuario aunque una página antigua la pida: el alimento va a la última tanda.

**Qué se guarda** (§6):

- **Un campo oculto se guarda vacío** (`NULL`, "no dicho"), también los que en visible tienen un valor de partida: la cafeína y el alcohol a `0` (`measurement_conventions.md` §6.6), el estado final desde el estado inicial y el método de la cantidad desde el del alimento (§6.11), `eyeball` en el método de lo comido (`study_conventions.md` §6.3) y `Eating out` en "no". **Un campo visible conserva su valor de partida**, como hasta ahora.
- **Al crear**, un campo que no llega en el formulario se guarda vacío y no es un error. **Al editar**, un campo que no llega no se toca.
- **Precargas** (escáner, Open Food Facts, Ciqual, DiaBot): si traen un valor para un campo oculto, el campo se enseña con ese valor, como al editar algo que ya lo tiene. No se guarda nada que el usuario no haya visto.
- **Las ayudas y DiaBot** solo tocan claves visibles: no proponen, rellenan ni preguntan por un campo oculto. A DiaBot se le dice en el bloque de contexto qué no apunta el usuario, y el servidor quita esas claves de sus herramientas antes de ejecutarlas (`code_conventions.md` §8.12). La estimación de un plato entero (`add_estimate`) guarda `ai_estimate` igual: no es un valor de partida, sino cómo salió la cantidad. En `quick`, las ayudas sugieren la comida sin detalle o la opción del rayito habitual a esa hora.
- **Siempre**, en los dos modos, queda cuándo se comió y si hubo hidratos.

History y Menu enseñan lo que haya guardado, sin mirar la lista.

### 9.28 Bienvenida y revisión de alimentos nuevos (decisiones del usuario del 2026-12-12)

Para que el primer contacto no abrume: la app se ajusta a cómo vive el usuario antes de enseñarle nada (`code_conventions.md` §11.2.23).

**Cuándo sale.** Al crear la cuenta se entra directo, sin volver a iniciar sesión, a `/welcome`. El inicio manda ahí a quien todavía no la ha cerrado. Las cuentas que ya existían cuando nació la bienvenida no la ven. Cuando el alta pida verificar el correo, se entrará directo después de verificarlo, no antes.

**La página** (rediseño pedido por el usuario el 2026-12-12: es el primer contacto de alguien que no conoce la web, y tiene que tener su esencia). Es una charla con DiaBot, con el mismo lenguaje que su chat (§9.11): su cara abajo a la izquierda de sus bocadillos de cristal.

- Arriba, el logo. DiaBot saluda por el nombre, dice en una frase qué es DayBetes (lo que comes junto a tu glucosa, para no tener que sacar tú los patrones; sin notas ni regañinas) y que son tres preguntas que se pueden dejar vacías. Debajo, un hueco reservado para un tutorial o un vídeo corto (todavía vacío).
- Cada pregunta es un bocadillo de DiaBot con `1 of 3`… y debajo sus respuestas: tarjetas de cristal con un icono dibujado a línea sobre una mancha de los colores del fondo, título y una línea de qué supone. La elegida lleva un contorno `ink` y un tic (un `outline`, para no pisar el cristal, §8). En el móvil van una debajo de otra; en pantallas anchas, en columnas, con el icono encima.
- **Se puede desmarcar** (decisión del usuario del 2026-12-12, por si se pulsó sin querer): volver a tocar la elegida, o `Clear` bajo la pregunta, la deja vacía. `static/js/welcome.js` lo hace, porque un `radio` del navegador no se desmarca.
- Abajo, DiaBot otra vez: su cara y su frase siguen cuántas preguntas tienen respuesta (`normal` y `Answer what you like, or skip it all.`; `happy`; `celebrating` y `All set. Let's go!`), con el mismo cambio de cara que su chat.
- Mientras está la bienvenida no se ve la isla, para no dejarla a medias (`body:has([data-welcome])`).
- **Se va revelando como una conversación** (decisión del usuario del 2026-12-12). El servidor manda la página entera y `welcome.js` la reproduce paso a paso (`data-step`):
  - cada bocadillo de DiaBot llega después de sus tres puntos de «escribiendo» (los del chat, §9.11) y de una pausa para leer el anterior, proporcional a su largo;
  - las tarjetas de una pregunta salen tras su bocadillo, y la charla espera a que tenga respuesta. Como ninguna es obligatoria, mientras espera hay un `Skip this one` que la deja vacía y sigue;
  - al final, DiaBot y los botones `Start` y `Skip for now`;
  - cada pieza entra subiendo como un mensaje, y la página baja sola hasta lo nuevo;
  - sin el script, con «reducir movimiento» o al volver a la página desde el historial, sale todo de una vez.

Las tres preguntas:

1. **How much do you want to log?** `Quick`, `Meals, basic` o `Meals, full`, cada una con una línea que dice qué supone. Son el modo y la lista de §9.27: `quick` + `minimum`, `meals` + `minimum` y `meals` + `all`.
2. **How do you take insulin?** `Pens`, `Pump` o `No insulin`.
3. **Check new foods before using them?** `Let me check` o `Use it at once`. Como la pregunta puede no entenderse, DiaBot, con su cara de pensar, pone antes un ejemplo: buscar un plátano en una tabla de alimentos y lo que pasa con cada respuesta.

`Start` guarda lo contestado y va al inicio. **Ninguna respuesta es obligatoria**: una vacía se guarda como "no dicho" (`NULL`), salvo el nivel, que no puede quedar vacío y es entonces `Quick`. **`Skip for now`** es lo mismo que no contestar nada.

**Qué cambia cada respuesta.**

- **Nivel**: el modo y la lista de §9.27, como si se eligieran en Settings.
- **Insulina**: con `No insulin`, una comida nunca enciende la insulina por sí sola (`measurement_conventions.md` §8.2). Sin respuesta (saltada) se trata como `Pens`, que es como funcionaba la app. Lo que se pinta sin boli es del hito siguiente.
- **Revisión**: sin respuesta, solo revisa el nivel completo (`meals` con una lista más rica que `minimum`); `Quick` y `Meals, basic` usan los alimentos al momento. Lo que el usuario diga manda sobre el nivel.

**Sin revisión.**

- **Un resultado de Ciqual u Open Food Facts** en el buscador de Food no abre el formulario: un toque crea el alimento con lo que el formulario habría precargado y abre su ficha para apuntarlo, con el aviso `Added to your foods`. Si el producto no trae categoría, sale antes una fila de categorías y un toque basta (`Which group is it?`). Lo demás que le falte (un subtipo, un producto que no carga, un valor que el formulario rechazaría) abre el formulario, como con revisión. El buscador de ingredientes de una receta sigue abriendo el formulario, que es el que lo añade a la receta.
- **DiaBot** crea sus alimentos y platos nuevos sin la marca de "por revisar" (`code_conventions.md` §8.12, **Alimentos provisionales**).

**En Settings > Meals**, debajo de cuánto apuntar, el bloque **How you take insulin**: las tres pastillas y la casilla `Check new foods`, que enseña la regla en vigor. Cada toque guarda al momento y devuelve el bloque leído de nuevo.

## 10. Movimiento

Decisión 2026-10-10. Animaciones pequeñas para que los cambios se perciban continuos y no a saltos. Están todas en `static/css/input.css`, al final.

- Solo se animan `transform` y `opacity`, con duraciones de 150 a 260 ms. Ninguna animación retrasa una acción ni oculta información.
- Todo va dentro de `@media (prefers-reduced-motion: no-preference)`: si el sistema pide reducir movimiento, no hay animaciones.
- **Lo que contiene cristal se mueve, pero no se desvanece** (decisión del usuario del 2026-11-27). Si un elemento tiene opacidad menor que 1, el `backdrop-filter` de los cristales (`web_glass`) que contiene deja de ver el fondo de colores, y esos cristales se ven planos hasta que acaba la animación. Por eso una animación de un contenedor con cristal dentro solo usa `transform`. Un cristal sí puede desvanecerse él mismo, como las tarjetas de Food.
- Una página nueva sube un poco (`#main_content > *`, `db-page-in`), sin desvanecerse. La animación usa `backwards`, así que al acabar no deja ningún `transform` puesto: un `transform` permanente convertiría el elemento en contenedor de sus hijos `fixed` (§8).
- La lista de alimentos entra tarjeta a tarjeta, con un retraso corto y con tope a partir de la sexta.
- La página de detalle de un alimento, un plato o una receta entra bloque a bloque, de arriba abajo, y las tarjetas de macros también (`data-stagger="true"`). Cada bloque se retrasa 40 ms respecto al anterior, con tope a partir del séptimo. El atributo sirve para cualquier página o rejilla que deba entrar así.
- Lo que muestra una sección plegable (`<details>`) aparece al abrirse.
- La tarjeta de un pop-up crece mientras aparece su fondo (`data-modal-card`, `components/modal.py`).
- En el pop-up de rescate (§9.6), al elegir un alimento las opciones se desvanecen y la línea nueva entra cuando ya han desaparecido, para que no se pisen. Al quitar una línea se desvanece, y las opciones y `+ Add another food` aparecen suavemente.
- **Excepción: la altura de la tarjeta del pop-up de rescate** (decisión 2026-10-11, pedida expresamente por el usuario para este caso). Cuando cambia su contenido (al elegir, sumar o quitar un alimento, al pulsar `+ Add another food`, con resultados nuevos de búsqueda o con un error de validación), la tarjeta pasa de su altura anterior a la nueva en 220 ms en vez de saltar (`static/js/rescue.js`, `animateCardHeight`). Mide la altura antes y después del cambio, anima `height` entre las dos y luego la deja libre. Una línea nueva no ocupa espacio hasta que las opciones se han desvanecido, de modo que la tarjeta cambia de tamaño una sola vez y no crece para luego encoger. Animar `height` obliga a recalcular el layout en cada frame, por eso esta excepción no se extiende a otros componentes sin acordarlo.
- **La excepción se extiende al pop-up de acciones de una fila de Food** (§9.3.1; decisión 2026-10-27, pedida expresamente por el usuario). Al pulsar `Add to recipe`, `Make a copy` o "‹", la vista actual se desvanece en 150 ms mientras se pide la siguiente. La vista nueva no se muestra, y la tarjeta conserva su altura, hasta que termina el desvanecimiento. Después la tarjeta pasa a la altura nueva en 220 ms y la vista nueva entra subiendo (`static/js/food_actions.js`). Con movimiento reducido no hay animación ni espera.
- **La excepción se extiende al bloque de preparación por confirmar** (§7.1 y §9.4; decisión del usuario del 2026-11-24, que pidió que desaparezca con una animación fluida). Al pulsar el tick, el bloque se desvanece y su altura baja a 0 en 220 ms. En el carrito, la tarjeta se repinta cuando acaban a la vez la animación y la respuesta, así que el plegado no se ve como un salto ni como el parpadeo de un repintado. Con movimiento reducido no hay animación ni espera.
- **La excepción se extiende a la isla** (decisión del usuario del 2026-11-26). Al cambiar de pestaña, el indicador de la pestaña elegida anima su ancho, su alto y su posición, y el círculo de DiaBot su tamaño (`--bump-d`), en 300 ms (`static/js/island_indicator.js`, `static/css/input.css`). Se acepta porque es un elemento pequeño y solo se anima al cambiar de pestaña; rehacerlo con `transform` obligaría a escalar el indicador, que deforma sus esquinas redondeadas. Como las anteriores, no se extiende a otros componentes sin acordarlo.
- **Excepción: el despertador suena al abrirse** (§9.22; decisión del usuario del 2026-12-03, que pidió una animación corta y realista). Tiembla 1 s, empezando 0,1 s después de abrirse, y solo cuando se abre solo, sin bloquear nada: se puede mover un deslizador mientras. Con movimiento reducido no suena.
- **Excepción: la tira del glucómetro** (§9.19; decisión del usuario del 2026-12-03, que pidió la animación). Al guardar, la tira se retira y el pop-up se cierra unos 0,7 s después de pulsar ✓, más de lo que dura una animación normal. Se acepta porque no retrasa la acción: la lectura se envía al pulsar y lo único que espera es el cierre y el repintado. Si la respuesta tarda más, la animación espera a la respuesta, no al revés. Con movimiento reducido no hay animación ni espera.
- **Excepción: la línea de la gráfica de glucosa se dibuja al entrar** (§9.24; decisión del usuario del 2026-12-09, que la pidió). La línea se descubre con un barrido de izquierda a derecha en unos 1,3 s, a ritmo constante por hora del día, así que el dibujo es **continuo aunque haya huecos**: no se para, no salta ni se reinicia en cada corte (2026-12-09: el trazo con `stroke-dashoffset` se partía en los huecos). Los marcadores aparecen con opacidad cuando el barrido llega a su hora. Las inyecciones entran con él (decisión del usuario del 2026-12-09): la píldora o el punto sube y crece (unos 340 ms), su línea crece desde ella hasta la curva y al final sale el punto blanco sobre la curva. No retrasa nada: la tarjeta se puede tocar mientras. Con movimiento reducido no hay animación.
- **La excepción de la altura se extiende al histórico de la báscula** (§9.20): se despliega entre el asa y la báscula animando `grid-template-rows` y la opacidad en 320 ms.
- **La excepción de la altura se extiende a la nota del glucómetro** (§9.19; decisión del usuario del 2026-12-03, que pidió que no se abriera de golpe). Se despliega y se pliega dentro de la pantalla animando `grid-template-rows` y la opacidad en 220 ms.
- **Excepción: el contenedor del carrito sube desde abajo** (§14; decisión del usuario del 2026-12-12, que pidió la animación; cambiada el 2026-12-13 tras probar que saliera del botón: crecer desde el botón no se veía limpio). Usa una transición de vista (*View Transitions API*): el botón lleva `hx-swap="innerHTML transition:true"` y htmx envuelve el cambio de página en `document.startViewTransition`. En la captura nueva, el contenedor del carrito (`#cart_body`) lleva su propio nombre (`cart-sheet`), así que se anima aparte: sube desde debajo de la pantalla (`translateY(100vh)`) con su tamaño real, con un hueco con la forma de la isla (su píldora y, cuando sobresale, el círculo de DiaBot; `--db-cart-clip`, que calcula `cart_button.js`): así pasa por detrás de ella y se ve por debajo, y la isla queda siempre encima, igual que fuera de la animación (2026-12-13). La isla no lleva nombre propio en la transición porque, capturada aparte, perdería el desenfoque de su cristal; lo que queda justo detrás del cristal aparece al terminar, ya desenfocado. El contenedor se mueve en 480 ms con una salida suave (`cubic-bezier(0.22, 1, 0.36, 1)`), sin rebote (`db-cart-rise`). A la vez, la página que se deja (con el botón) y el fondo del carrito (con la isla, que está en el mismo sitio en las dos) se funden en 220 ms, así que la página de antes no se queda debajo. Se sale de la regla general en una cosa: dura más de 260 ms. Se acepta porque son capturas planas: el cristal ya está dibujado en ellas y no pierde el fondo. No retrasa nada: la página real está puesta desde el primer fotograma, debajo de la animación. Detalles: la subida arriba de §5 se hace dentro de la transición (`dbCartWillGrow`, `navigation.js`), para que la página que se deja no salte antes de cubrirse; la entrada propia de la página (`db-page-in`) se apaga con `data-enter="cart"` en `#main_content`, que se quita al llegar la página siguiente porque quitarlo antes repetiría la entrada; el nombre `cart-sheet` se pone en `#cart_body` dentro del cambio y se quita al acabar (`cart_button.js`), para que no afecte a otras transiciones. **Al salir del carrito, la misma animación al revés** (decisión del usuario del 2026-12-13): el contenedor baja hasta salir por abajo (`db-cart-sink`, 480 ms, `cubic-bezier(0.5, 0, 0.75, 0)`), con el mismo hueco de la isla, y las páginas se funden en los últimos 220 ms. Vale para cualquier salida a otra página: una página pedida al servidor (la isla, un enlace, `Back` sin nada detrás) se cambia dentro de una transición de vista (`htmx:beforeSwap`, `swapOverride`), y la vuelta a una página del historial (`Back`, el atrás del navegador) pide la transición en los avisos que htmx da justo antes de reponerla: `htmx:historyCacheHit` si la tenía guardada y `htmx:historyCacheMissLoad` si la ha pedido porque no se guarda (Food, `hx-history="false"`). Así `Back` anima igual que la isla. El botón del carrito espera oculto mientras el contenedor baja (`data-cart-wait` en `<html>`, 480 ms) y aparece después con un fundido de 220 ms. Darle una capa propia por debajo del contenedor no basta, porque el navegador no siempre respeta ese orden y el botón salía por delante. No se anima al deslizar (§13, que tiene su propio movimiento) ni al repintar el propio carrito. Sin soporte de transiciones de vista, o con movimiento reducido, el carrito entra y sale como cualquier página.
- **Excepción: la bienvenida se revela como una conversación** (§9.28; decisión del usuario del 2026-12-12, que la pidió). Sus piezas tardan en aparecer: unos segundos de puntos de «escribiendo» y de pausa para leer, y cada pregunta espera su respuesta. Se acepta porque es una sola vez y la página es corta; cada animación sigue durando 220 ms. Con movimiento reducido no hay animación ni espera.
- Las utilidades de movimiento de los pop-ups (desvanecer, entrar subiendo, animar la altura de la tarjeta) están una sola vez en `static/js/modal.js` (`window.dbModalMotion`) y las usan el rescate y el menú de acciones. Un pop-up nuevo que se anime las reutiliza en vez de copiarlas.
- **Respuesta al toque** (2026-11-25). Una fila pulsable (`food_entry` con `cursor-pointer`) se hunde y se atenúa al tocarla, salvo que lo tocado sea un control de dentro. El aviso `Loading...` a pantalla completa solo aparece si la respuesta tarda más de 400 ms (`page_loading.js`), y no desenfoca la página. Cuenta cada petición desde que sale (`htmx:beforeSend`) hasta que el navegador la da por acabada (`loadend`, que llega también con un error, una cancelación o un tiempo agotado), no con `htmx:afterRequest`: ese evento no llega si la petición se cancela antes de salir (el deslizamiento que la responde con la página en memoria, §13) ni si el elemento que la pidió ya no está cuando llega la respuesta, y el aviso se quedaba puesto (decisión del 2026-11-27).
- Los botones (`web_button`) se hunden un poco al pulsarlos (`active:scale-95`). En móvil se quita el resaltado azul del toque.
- Los repintados parciales (una tarjeta del carrito tras cambiar un valor) **no** se animan: pasan a cada cambio y un parpadeo ahí molesta más de lo que ayuda.

## 11. App instalable

Decisión del usuario del 2026-11-25. La web se puede instalar en el móvil y se abre a pantalla completa, sin la barra del navegador.

- **Un solo sitio.** El manifest (`/manifest.webmanifest`, ruta pública porque el navegador lo pide sin cookies) y las etiquetas del `<head>` salen de `components/app_head.py`. Las dos plantillas de página (`components/ui.py` y la de acceso, `routes/auth_routes.py`) usan `APP_HEAD_HTML`; una plantilla nueva también.
- **Iconos** `static/images/ui/app_icon_{180,192,512}.png` (decisión del usuario del 2026-11-25, opción C entre cuatro): la gota del favicon sobre las manchas de color del fondo, con el 70 % del alto. `app_icon_maskable_512.png` es el mismo con la gota al 60 %, para que Android pueda recortarlo en círculo. Si cambia el dibujo se regeneran los cuatro y sube el `?v=` de `app_head.py`; el iPhone solo toma el icono nuevo al volver a añadir la app.
- **Color.** `theme_color` y `background_color` son el token `page`, escrito en hexadecimal porque un manifest no puede leer el CSS (excepción a §8).
- **Márgenes seguros.** La página ocupa la pantalla entera (`viewport-fit=cover`), así que un elemento fijo junto a un borde suma el `env(safe-area-inset-*)` de ese borde. La isla conserva sus 40 px mientras sean suficientes.
- **Instalada**, tirar hacia abajo no recarga la página.
- **Service worker** (decisión del usuario del 2026-11-26, que fija lo que antes quedaba por acordar). Hoy no hay ninguno: los estáticos ya se guardan una semana con la versión en la URL. Se añade cuando haga falta para otra cosa, como los avisos con Web Push (`study_conventions.md` §6.5), y entonces:
  - solo guarda archivos de `/static` con versión (`asset_busted`) y el manifest; nunca HTML, fragmentos ni respuestas con datos, porque las páginas llevan datos de salud. Nada se usa sin conexión;
  - al cerrar la sesión borra todas sus cachés;
  - su archivo se sirve desde la raíz y con `Cache-Control: no-cache`, para que una versión nueva llegue en la siguiente visita.

## 12. Precarga y empaquetado del JavaScript

Decisiones del usuario del 2026-11-26.

- **Precarga al tocar, solo en lo marcado.** Una página empieza a pedirse mientras el dedo descansa sobre ella, antes de soltarlo. Solo lo llevan los elementos con `data-preload` y su `hx-get`: los cinco botones de la isla y las filas de Food (`FoodCard`). DiaBot también desde el 2026-11-27 (decisión del usuario): una precarga no escribe `seen_at` (`code_conventions.md` §9.2). Nunca lo lleva un elemento cuyo `GET` escriba algo o no sea una lectura pura. Un elemento nuevo no se precarga si no se marca.
  - **Páginas vecinas en memoria, en el móvil** (decisión del usuario del 2026-11-27, para que deslizar no espere a la red, §13). Cuando llega una página de la isla, 300 ms después se piden sus dos vecinas en la isla (las que lleven `data-preload`), con la misma petición que haría htmx marcada como precarga, y se guardan en la memoria de la pestaña (`static/js/page_cache.js`). Con ellas se preparan las vistas previas del deslizamiento (§13). También se guarda la respuesta de cada página de la isla que llega por htmx, para volver deslizando a la que se acaba de dejar. Solo con pantalla táctil (`pointer: coarse`) y con la pestaña visible.
    - Se guardan 60 s, y nunca después de un guardado: cada página guarda el número de versión de datos con el que se pidió (`window.dbDataVersion`, `preload.js`), y si ese número ha subido, no se usa.
    - Es como mucho dos lecturas más por pestaña visitada. Solo se usan al deslizar; tocar la isla sigue pidiendo la página.
    - **En una subpágina**, la página a la que lleva `Back` (§13): la copia que htmx guardó de ella, si vuelve atrás en el historial y la hay, o si no la página pedida de nuevo, con la misma petición marcada como precarga. Una lectura más como mucho por subpágina visitada.
    - **Los días de al lado en History** (decisión del usuario del 2026-12-12, para que cambiar de día con las flechas no espere a la red). Cuando un día está en la página, 300 ms después se piden el anterior y el siguiente (los de las flechas `‹` y `›`; el siguiente, solo si no es mañana) con la misma petición marcada como precarga, y se guardan en la misma memoria, con las mismas reglas (60 s, nunca tras un guardado). Al tocar una flecha cuyo día está en memoria, se pinta desde ahí en vez de pedirlo (`static/js/history_days.js`): el mismo cambio que haría la petición (solo `#history_day`, la URL reemplazada, arriba, §5) y los mismos eventos, así que la curva de glucosa hace su animación de entrada en cada día. Si no está, se pide como siempre; el calendario no precarga. A diferencia de las vecinas de la isla, también con ratón: son como mucho dos lecturas más por día visto.
  - **Cuándo** lo decide `static/js/preload.js`: con el dedo quieto 60 ms (moverlo más de 10 px lo cancela, así que desplazar una lista no precarga las filas que roza), o al pulsar con el ratón. Un toque en un `label` precarga su control (los de la isla son radios ocultos). Nada dentro de `data-no-open` (la estrella o el `+` de una fila), y cada elemento una vez cada 10 s.
  - **Cómo:** el script lanza el `GET` del elemento con la cabecera `HX-Preloaded: true`, y la extensión `preload` de htmx (`static/js/vendor/htmx-ext-preload-2.1.2.min.js`, en `<body hx-ext="preload">`) lo para antes de pintar nada y deja la respuesta en la caché del navegador. No se usan los disparadores de la extensión: se saltan un control dentro de un `label` y saltan con cualquier toque. `page_loading.js` no muestra `Loading...` por una precarga.
  - **Caché** (decisión del usuario del 2026-11-26). Solo la respuesta a una precarga lleva `Cache-Control: private, max-age=10` (`main.py`); el resto de páginas, ninguna, como hasta ahora. `private` impide que la guarde Cloudflare. Lleva `Vary: HX-Request, X-Data-Version`: lo primero, para que recargar la página no reciba el fragmento; lo segundo es un número que `preload.js` envía en cada petición y sube tras cada guardado correcto (una petición que no es `GET`), de modo que lo precargado antes de un cambio nunca se muestra después. Lo que puede verse viejo es solo lo que cambie por otro lado (otra pestaña, DiaBot) en esos 10 s.
- **Sin paso de build del JavaScript.** Los archivos de `static/js/` se sirven tal cual, cada uno con su versión en la URL, una semana de caché y gzip (`main.py`): solo pesan en la primera carga. No se empaquetan ni se minifican, para no añadir una herramienta más a la imagen. Se reabre si la primera carga se nota lenta o el JavaScript crece mucho.

## 13. Deslizar entre páginas

Decisión del usuario del 2026-11-27. En el móvil (sobre todo en la app instalada, §11) se cambia de página deslizando el dedo a izquierda o derecha. Es un atajo: la isla y los botones `Back` siguen siendo la forma principal y hacen lo mismo. Está en `static/js/swipe_nav.js`, y las páginas en memoria en `static/js/page_cache.js` (§12).

- **Páginas de la isla** (`/menu`, `/history`, `/assistant`, `/food`, `/settings`; `/` cuenta como `/menu`). Deslizar hacia la izquierda abre la pestaña siguiente de la isla y hacia la derecha la anterior, en el orden en que aparecen en la isla (DiaBot solo si está activo). No hay vuelta: desde la última no se pasa a la primera.
- **Subpáginas** (cualquier otra: detalle, edición, carrito, subpáginas de ajustes, chats pasados…). Deslizar hacia la derecha es `Back`: pulsa el botón de vuelta de la página (el que lleva `back_js`, §5), y si la página no tiene uno, llama a `dbBack()`. Deslizar hacia la izquierda no hace nada.
- **Cuándo cuenta como gesto**. Tras 10 px de movimiento se decide si el gesto va de lado (al menos 1,5 veces más en horizontal que en vertical) o es un scroll normal, y ya no cambia. Si para entonces el navegador ya ha empezado a desplazar la página, es un scroll. Un gesto de lado no desplaza la página en vertical (el `touchmove` no es pasivo y cancela el desplazamiento): su inercia seguiría tras el gesto y, en el iPhone, rebotaría contra el principio de la página nueva. Cambia de página si al soltar se ha deslizado al menos 90 px, o 50 px con un gesto rápido (0,35 px/ms o más, medido en los últimos 100 ms). Si no, todo vuelve a su sitio en 200 ms.
- **Entre páginas de la isla, como un carrusel** (decisión del usuario del 2026-11-27, opción B, tras ver en tres vídeos una página vacía, una página congelada y un rebote al soltar). La página de al lado ya está pintada antes de que el dedo se mueva, así que al soltar no queda trabajo pesado por hacer:
  - **Vista previa.** Cuando llega una página de la isla, 300 ms después se prepara una vista previa de cada vecina a partir de la página en memoria (§12): una capa (`.db_swipe_preview`) justo después de `#main_content`, por encima de él y por debajo de la isla y del botón del carrito, oculta (`visibility`) hasta que un gesto la mueve. **Es parte del documento, no una capa fija** (decisión del usuario del 2026-11-27, tras ver en un vídeo que la página se movía unos píxeles al aterrizar en Safari del iPhone): al empezar el gesto se coloca donde está la ventana (`top` igual al scroll) y mide lo que la ventana (`innerHeight`), así que el navegador la dibuja justo donde dibujará la página real. Una capa fija no ocupa la misma zona que el documento en Safari, que sigue la página por detrás de sus barras. En reposo espera arriba del todo del documento, donde nunca lo alarga. Se mueve de lado **dentro de un marco que no se mueve y la recorta** (`.db_swipe_frame`, `overflow: clip`): fuera de la pantalla, ensancharía el documento, y el navegador del móvil alejaría el zoom para que cupiera y lo volvería a acercar al aterrizar, con lo que la página se movía unos píxeles (visto con un diagnóstico de la ventana, decisión del usuario del 2026-11-27). Si cambia el alto de la ventana (las barras de Safari), se vuelve a colocar y sus scripts la ajustan otra vez; si cambia el ancho, se rehace. Lleva la página dentro de un *shadow root* con la hoja de estilos de la web, para que sus `id`, selectores y formularios no existan para el documento: ningún script de la web la encuentra. No lleva `script`, nada en ella se anima solo, es `inert` y está oculta a los lectores de pantalla. Se ve como se verá la página real una vez abierta: arriba, o DiaBot en su último turno y con la lista de alimentos de la comida plegada como la pliega `assistant.js`. **Regla**: un script que cambie el aspecto de una página de la isla al cargarla (plegar, ocultar, desplazar) hace lo mismo en su vista previa, escuchando el evento `db:swipe-preview` (`detail.root`, la raíz de la vista previa, y `detail.scroller`, la capa que hace de ventana). El evento puede llegar más de una vez para la misma vista previa, así que lo que haga ha de dar el mismo resultado si se repite. Si no, la página cambia de golpe al aterrizar. Se rehace al cambiar de página o de ancho, y no se usa si la página en memoria ha caducado o hay un guardado posterior.
  - **Mientras el dedo se desliza**, el contenido de la página (`#main_content`; la isla y el botón del carrito no) y la vista previa lo siguen juntos, siempre bajo el dedo y sin atenuarse (§10), separados por el ancho de la página. Si no hay vista previa por ese lado (es la primera o la última pestaña, o aún no está lista), el contenido se mueve muy poco, como un tope, y si la vecina no está lista se pide en ese momento.
  - **Al soltar**, solo terminan de moverse: la página sale entera por ese lado y la vista previa ocupa su sitio, con animaciones de `transform` que hace el navegador fuera del hilo principal. Duran lo que pide la velocidad del dedo (la curva empieza más o menos a esa velocidad), entre 180 y 320 ms. En ese mismo momento se elige el botón de la isla y se decide el botón del carrito según la página que llega.
  - **Al aterrizar**, con todo ya quieto, se pinta la página real (`dbPageCache.show`: la página que se deja guardada para Atrás, su entrada en el historial, `htmx.swap` y los mismos eventos que una respuesta de htmx) en el mismo fotograma en que se quita la vista previa. Después la ventana toma el scroll de la vista previa (arriba, §5, o DiaBot en su último turno). Como es la misma página en la misma posición, el cambio no se ve. Sus animaciones de entrada se dan por terminadas al instante, porque la llegada ya la hizo la vista previa.
  - **Sin vista previa lista al soltar**, el gesto pulsa el botón de la isla y la página llega como con un toque.
- **Back en una subpágina, también como un carrusel** (decisión del usuario del 2026-11-27). La vista previa es la página a la que lleva `Back` (`window.dbHistory.backTarget`): la anterior del historial si la hay (`dbPrev`), o el padre que se le da al botón (`back_js`). Su contenido es lo que htmx traería: su copia guardada con su scroll, o la página pedida de nuevo (§12).
  - Al soltar, el gesto pulsa el botón `Back` de la página, como siempre, para que haga todo lo que hace (el del escáner apaga la cámara). La navegación que empieza se responde con la vista previa en vez de esperar: la restauración de htmx tras `popstate` (`htmx:historyCacheHit` o `htmx:historyCacheMiss`, que se cancelan) o la petición de `dbBack` al padre (`htmx:beforeRequest`). La página se pinta como la pintaría htmx (`dbPageCache.restore`), con el scroll de la vista previa. Si en 1,5 s no empieza ninguna navegación que responder, la página vuelve.
  - **Sin vista previa lista**, la página sale entera por la derecha siguiendo al dedo y, cuando llega la anterior, entra desde la izquierda (`#main_content[data-swipe="prev"]`). Mientras tanto `#main_content` está oculto (`visibility`, que no afecta al cristal). Si no llega en 3 s, la página vuelve a verse. `data-swipe` se queda mientras esa página se ve: quitarlo antes repetiría su entrada.
- Mientras una página está fuera de la pantalla, el documento no se ensancha ni se desplaza de lado: el contenedor de `#main_content` (`render_page`, `components/ui.py`) y `body` llevan `overflow-x: clip`, que no crea un contenedor de scroll y deja funcionar las barras `sticky`. Lo fijo (la isla, el carrito, los avisos) no se recorta. El `transform` del contenido solo dura el gesto (§10).
- **Dónde no se activa**:
  - si el gesto empieza a menos de 24 px de un borde lateral, que en Android es el gesto de volver del sistema;
  - si empieza dentro de algo que ya se desplaza en horizontal (`overflow-x` con contenido más ancho que el elemento), de un campo de texto, `select`, `range` o un elemento editable, o dentro de un elemento marcado con `data-no-swipe`. Un componente nuevo que use el arrastre horizontal lleva `data-no-swipe`;
  - con un pop-up abierto (un `<dialog>` abierto, que es lo que monta `ModalLayer`) o con texto seleccionado;
  - en los 500 ms siguientes a otro gesto, para que un segundo deslizamiento rápido no salte dos páginas;
  - mientras otro cambio de página por gesto está en marcha. Si durante él llega otra página (un toque en la isla), gana esa.
- **Movimiento reducido**: no hay seguimiento, vistas previas ni animación, pero el gesto funciona (pulsa la isla o el `Back`).

## 14. Botón flotante del carrito

Decisión del usuario del 2026-11-27. El botón flotante del carrito (`#cart_button`, `components/menu/layout.py`) no se muestra en las páginas cuyo contenido lleva `data-hide-cart="true"`: el carrito, DiaBot, el detalle y los formularios de alimentos, el escáner y las subpáginas de ajustes. La comprobación se hace en cada página nueva, por cualquier camino (isla, enlace, Atrás, gesto o recarga), desde `static/js/cart_button.js`, que se carga en todas las páginas. Al soltar un deslizamiento entre páginas de la isla (§13) se decide ya con la vista previa de la página que llega (`dbSyncCartButton`), para que el botón cambie a la vez que la página y no al aterrizar. Una página nueva que no deba mostrar el botón lleva el atributo en su elemento raíz; no se oculta a mano desde un `hx-on`.

**Qué dice** (decisión del usuario del 2026-12-12, opción B entre cuatro). El botón es una píldora con el icono del carrito y una línea de texto, para que un usuario nuevo entienda de primeras para qué sirve sin cargarlo con cifras:

- Sin comidas planificadas: `Cart · empty`, en gris.
- Con una: su tipo y sus filas, `Dinner · 3 items`. Una receta base cuenta como una fila, igual que la pinta el carrito (§9.5); sin tipo, `Meal`; sin alimentos, `Dinner · empty`.
- Con varias: `2 meals`.

No muestra hidratos ni otros macros: un número fijo en todas las pantallas cargaría la vista y podría sentirse como vigilancia. En móvil va pegado a la derecha (`right-4`), encima de la isla; en escritorio, a la derecha del centro, como antes. El texto se corta con puntos suspensivos si no cabe.

El texto se pide aparte (`GET /cart/summary`, `get_cart_summary`), porque la página no lee la base de datos al pintarse (code_conventions.md §1.4), como el punto de revisión de Food. Se vuelve a pedir:

- después de cada guardado: `static/js/preload.js` emite `dbDataChanged` cada vez que sube la versión de los datos (§12), es decir, tras cada petición htmx que no es `GET` y termina bien. Así ninguna ruta que cambie el carrito tiene que acordarse de avisar;
- cada vez que el botón vuelve a mostrarse tras estar oculto (`dbCartShown`, `cart_button.js`), para recoger lo que cambió mientras no se veía, como lo que añade DiaBot.

El texto lleva su propio `hx-target="this"` y `hx-push-url="false"`, porque hereda los atributos htmx del botón.

**El contenedor del carrito sube desde abajo** (decisión del usuario del 2026-12-12, cambiada el 2026-12-13). Al tocar el botón, el contenedor del carrito sube desde la parte inferior de la pantalla, saliendo de detrás de la isla y con su tamaño real, hasta su sitio, mientras la página que se deja se funde con el fondo del carrito. Ver la excepción de §10.

**El texto del botón no parpadea al recargar** (decisión del usuario del 2026-12-13). El texto del botón se pide aparte (`GET /cart/summary`, porque `render_page` no lee la base de datos, `code_conventions.md` §1.4), y al recargar salía `Cart` un instante. Ahora el navegador guarda el último texto que mostró (`localStorage`, clave `db_cart_text`, `cart_button.js`) y un script justo después del botón lo escribe antes del primer pintado; la petición de siempre lo corrige si ha cambiado. Una página sin botón (el login, tras cerrar sesión) lo olvida, para que otra cuenta en el mismo navegador no lo vea.
