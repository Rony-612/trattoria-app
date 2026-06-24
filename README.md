# Restaurante App — Fase 1: Esqueleto de datos

Este es el esqueleto de modelos (sin rutas HTTP todavía). Sirve para
validar el esquema de base de datos antes de construir la lógica de
negocio (Fase 2) y la API (Fase 3).

## Estructura

```
app/
  __init__.py        -> factory create_app()
  config.py           -> configuración (ruta de la BD, secret key, etc.)
  extensions.py        -> instancia compartida de SQLAlchemy
  utils.py             -> helper ahora_utc()
  models/
    mesero.py          -> Mesero (FIFO de meseros)
    mesa.py             -> Mesa (física) + MesaEstado (estado vivo)
    mesa_unida.py       -> relación simple entre mesas unidas
    espera.py           -> cola de espera FIFO
    turno_actual.py     -> puntero del ciclo FIFO de meseros (singleton)
    historial.py        -> historial para reportes/análisis
scripts/
  seed.py              -> crea tablas + carga datos de ejemplo (EDITABLE)
  validar_fase1.py     -> script de prueba manual de los modelos
instance/
  restaurante.db        -> se genera al correr el seed (no se sube a git)
```

## Cómo correrlo

```bash
pip install -r requirements.txt

# Crear la base de datos y cargar datos de ejemplo:
python scripts/seed.py --reset

# Validar que todo funciona:
python scripts/validar_fase1.py
```

## Editar tus datos reales

Abre `scripts/seed.py` y edita las listas `MESEROS` y `MESAS` al inicio
del archivo. Cuando tengas la imagen real del croquis, solo necesitas
ajustar `pos_x`, `pos_y` y `es_balcon` de cada mesa — el resto de la
estructura no cambia.

Después de editar, vuelve a correr:

```bash
python scripts/seed.py --reset
```

## Siguiente paso (Fase 2)

Funciones puras de lógica de negocio (sin Flask todavía):
- `asignar_siguiente_mesero()`
- `liberar_mesa(mesa_id)`
- `procesar_mesa_liberada(mesa)` (lógica de balcón + cola de espera)
- `unir_mesas()` / `separar_mesas()`

Probadas con pytest antes de exponerlas como endpoints.

---

## Fase 2: Lógica de negocio (completada y corregida)

Se agregó `app/services/` con la lógica de negocio pura, y `tests/`
con 40 tests de pytest que la validan.

### ⚠️ Cómo funciona realmente el balcón (importante)

El balcón NO funciona por "petición" del cliente. Funciona así:

1. La host asigna mesas manualmente (no hay asignación automática de
   mesas, solo de meseros).
2. Cuando la host sienta a un grupo en una mesa **normal** con
   `num_personas <= 5`, ese grupo entra **automáticamente** a una fila
   de "candidatos a cambio de balcón" (tabla `CandidatoBalcon`). Si
   el grupo tiene más de 5 personas, nunca calificaría, así que no
   se registra.
3. El orden de esa fila es el **orden en que se sentaron**, no tiene
   relación con la cola de espera de gente sin mesa.
4. Cuando se libera una mesa de **balcón**, se ofrece primero al
   primero de esa fila. Si acepta, se usa `cambiar_a_balcon()` (mueve
   todos los datos del grupo a la mesa de balcón, libera la mesa de
   origen sin contarla como servicio terminado en el historial). Si
   rechaza, sale de la fila (se queda en su mesa) y se ofrece al
   siguiente.
5. Solo si la fila de candidatos está **vacía**, la mesa de balcón se
   ofrece a la cola de espera general (gente sin mesa).
6. Al liberar una mesa **normal** (no balcón), el balcón nunca
   participa: se ofrece directo a la cola de espera general.

```
app/services/
  mesero_service.py          -> ciclo FIFO circular de meseros (salta inactivos)
  espera_service.py           -> cola de espera FIFO (gente SIN mesa)
  candidato_balcon_service.py -> fila de candidatos a cambio de balcón (gente YA sentada)
  mesa_service.py             -> ocupar/liberar/reservar/cambiar_a_balcon (orquesta todo)
  mesa_unida_service.py       -> unir/separar mesas, detección de grupos
tests/
  conftest.py
  test_mesero_service.py
  test_espera_service.py
  test_candidato_balcon_service.py
  test_mesa_service.py
  test_mesa_unida_service.py
```

### Cómo correr los tests

```bash
pip install pytest
python -m pytest tests/ -v
```

### Funciones clave y su contrato

**`mesero_service.asignar_siguiente_mesero()`**
Devuelve el siguiente mesero del ciclo FIFO y avanza el puntero. Salta
automáticamente a los marcados `activo=False`.

**`mesa_service.ocupar_mesa(mesa_id, cliente_nombre, num_personas, ...)`**
Ocupa una mesa libre, asigna mesero del FIFO automáticamente (a menos
que se pase `mesero_id`). Si la mesa es normal y `num_personas <= 5`,
registra al grupo en la fila de candidatos a balcón automáticamente.

**`mesa_service.liberar_mesa(mesa_id)`**
Libera la mesa, guarda historial, y devuelve `{"fuente": ..., "sugerencia": ...}`.
`fuente` es `"candidato_balcon"`, `"espera"`, o `None`. La host decide
si confirma la sugerencia o no — esta función nunca sienta a nadie
automáticamente.

**`mesa_service.cambiar_a_balcon(mesa_origen_id, mesa_balcon_id)`**
Confirma que un candidato aceptó el cambio: mueve los datos del grupo
(incluyendo `hora_ocupacion` original, el tiempo de servicio no se
reinicia) a la mesa de balcón, libera la mesa de origen sin contarlo
como servicio terminado, y saca al grupo de la fila.

**`candidato_balcon_service.rechazar_oferta_balcon(candidato_id)`**
El grupo rechaza el cambio: se queda en su mesa actual, sale de la
fila, y devuelve el siguiente candidato (si hay) para ofrecerle a él.

**`mesa_unida_service.unir_mesas()` / `separar_mesas()`**
Relación simple entre dos mesas (no se borra al separar, se desactiva,
para conservar historial).

### Siguiente paso (Fase 5)

Sala de espera y refinamiento:
- Reportes desde `HistorialServicio` (tiempo promedio, mesero con más servicios).
- Botón de "cerrar turno" (resetea `MesaEstado` y `TurnoActual` sin perder el historial).
- Indicador visual de mesas con mucho tiempo ocupadas (ej. >90 min, ámbar/rojo intensificado).
- Timers visuales más prominentes en el panel de espera.

---

## Fase 4: Croquis interactivo — frontend (completada)

Página servida en `/` (blueprint `vistas_bp`, separado de `api_bp` que
vive en `/api`). Un solo archivo HTML (`app/templates/croquis.html`)
+ un solo archivo JS (`app/static/croquis.js`), sin build step —
mobile-first, pensado para usarse con el pulgar durante un turno real.

### Decisiones de diseño

- **Es una herramienta operativa, no una página de marketing.** El
  diseño se mantiene disciplinado a propósito: colores de estado
  claros y legibles bajo luz de restaurante, áreas de toque grandes,
  cero animación decorativa que distraiga a la host a media carrera.
- **Paleta**: fondo carbón (`#1C1B1A`, no negro puro) + tres colores
  de estado (verde=libre, rojo=ocupado, ámbar=reservada) + un acento
  azul (`#3B82C4`) reservado para balcón y elementos interactivos.
- **Tipografía**: *Archivo Narrow* para números de mesa (legible de
  un vistazo, como una comanda) + *Inter* para nombres y texto.
- **El elemento con personalidad**: los "ticket-stubs" de las listas
  de espera y candidatos a balcón, que imitan visualmente una
  papeleta de host en papel — todo lo demás es disciplinado y neutro.
- **Interacción**: tocar una mesa abre un *bottom sheet* (modal desde
  abajo, alcanzable con el pulgar) con las acciones según su estado
  actual. No hay páginas separadas ni navegación — todo ocurre sobre
  el croquis.

### Cómo está armado

```
app/
  views.py                  -> blueprint vistas_bp, GET "/" sirve croquis.html
  templates/croquis.html     -> estructura + CSS embebido (tokens de diseño)
  static/croquis.js           -> toda la lógica: render SVG, sockets, sheets
```

`croquis.js` está dividido internamente en 3 bloques (separados por
comentarios `====`):
1. **Estado + render SVG**: pinta las 22 mesas según `pos_x`/`pos_y`
   reales, colores por estado, anillo punteado para balcón, marca de
   "candidata a balcón", líneas punteadas para mesas unidas.
2. **Paneles inferiores**: cola de espera y fila de candidatos a
   balcón, como listas de tickets con tabs.
3. **Bottom sheet de mesa**: contenido distinto según el estado de la
   mesa (libre → ocupar/reservar/unir; ocupada → liberar/cambiar a
   balcón; reservada → confirmar llegada/cancelar), más el formulario
   de agregar a la espera (botón en la barra superior).

### Cómo se mantiene sincronizado

- Carga inicial por `fetch("/api/estado")`, por si el socket tarda en
  conectar.
- Después, todo llega por el evento `estado_actualizado` de
  Socket.IO — el frontend nunca hace polling. Cada vez que llega un
  snapshot nuevo, se re-renderiza todo (croquis, paneles, y el sheet
  abierto si hay uno), así cualquier cambio hecho desde OTRO celular
  conectado se refleja sin que la host tenga que refrescar.
- Al liberar una mesa, la sugerencia de a quién ofrecerla (candidato
  de balcón o cola de espera) se muestra como un toast — la API
  nunca sienta a nadie automáticamente, la host decide.

### Cómo verlo

```bash
python run.py
# abre http://localhost:5000 en el celular (misma red Wi-Fi que la compu)
```

No hay tests automatizados de la Fase 4 (es solo HTML/CSS/JS sin
framework ni build step); se valida manualmente en el navegador.

### Ajustes posteriores a la Fase 4 (corrección de bugs reportados en uso real)

- **Numeración de mesas**: la zona de "sillones" es 10-15, no 9-14
  (corregido en `scripts/seed.py`; vuelve a correr `--reset` si ya
  habías sembrado con la numeración vieja).
- **Mesas unidas se ocupan/liberan juntas**: `ocupar_mesa()` y
  `liberar_mesa()` ahora usan `mesa_unida_service.grupo_de_mesa()`
  para propagar el cambio a la mesa pareja (antes solo afectaban la
  mesa que se tocaba directamente).
- **Confirmar llegada de una reserva**: nuevo endpoint
  `POST /api/mesa/<id>/confirmar-llegada` y nueva función de servicio
  `confirmar_llegada_reserva()`. Antes el botón "llegó" llamaba a
  `/ocupar`, que exige que la mesa esté `libre` — fallaba siempre
  porque una reserva está en estado `reservada`.
- **"Le toca a [mesero]" desincronizado**: el frontend calculaba esto
  localmente con una aproximación (primer mesero activo por
  `orden_turno`), ignorando el puntero real del ciclo
  (`TurnoActual.mesero_index`). Ahora se consulta
  `GET /api/meseros/siguiente` después de cada cambio de estado.
- **Sentar a alguien de la espera sin volver a capturar datos**: cada
  ticket de la cola de espera tiene un botón "Sentar" que activa un
  modo de selección — la host toca la mesa libre donde se sienta el
  grupo y la app la ocupa directamente con el nombre/personas ya
  capturados, marcando ese registro de espera como atendido. Un chip
  en la franja superior muestra el modo activo y permite cancelarlo.
- **Botón de agregar a la espera**: se movió de un FAB flotante sobre
  el croquis (tapaba mesas) a la barra superior.
- Se quitó la mención de "capacidad" del sheet de mesa libre.

### Siguiente paso (Fase 5)

---

## Ajuste posterior: catálogo de meseros + activación por turno

Cambio de modelo reportado en uso real: los meseros NO tienen un
orden fijo para siempre. Un día pueden llegar 3, otro día 5 o 6, en
órdenes distintos, y a veces llega alguien que no había trabajado
antes. El diseño viejo (`Mesero.orden_turno` único y fijo) no podía
representar esto.

### Modelo nuevo

- **`Mesero`** = catálogo permanente. Solo `nombre`. Nunca se vacía
  solo; un mesero que trabajó una vez queda disponible para siempre.
- **`MeseroTurno`** = quién está activo EN EL TURNO DE HOY y en qué
  orden llegó. Se vacía por completo al iniciar un turno/día nuevo
  (`POST /api/meseros/turno/reiniciar`). `orden_turno` se asigna
  automáticamente como "el siguiente número disponible hoy", según
  el orden en que la host va activando — no se escribe a mano.
- El ciclo FIFO de asignación de mesas sigue funcionando exactamente
  igual que antes, solo que ahora opera sobre `MeseroTurno` en vez de
  sobre el catálogo directamente.

### Flujo real de la host al iniciar el día

1. Abre el panel de meseros (botón "👤 Meseros" en la barra superior).
2. Ve la lista de hoy (vacía al inicio) y, abajo, chips con todos los
   nombres del catálogo que aún no están activos.
3. Toca cada nombre en el orden en que van llegando los meseros ese
   día → cada toque llama a `POST /api/meseros/turno/activar` y le
   asigna el siguiente número de orden automáticamente.
4. Si llega alguien que nunca había trabajado, lo escribe en el campo
   de texto y toca "Agregar y activar" → crea el mesero en el
   catálogo (para futuros turnos) y lo activa de inmediato hoy.
5. Si alguien se va a media turno, toca "Se fue" en su fila → sale
   del ciclo FIFO sin afectar el orden de los demás. Puede
   reactivarse después con "Reactivar" y conserva su mismo lugar en
   el orden de hoy (no se va al final).

### Endpoints nuevos/cambiados

| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/api/meseros/catalogo` | Todos los meseros que han trabajado alguna vez |
| GET | `/api/meseros/turno` | Lista de hoy (activos e inactivos), en orden de llegada |
| POST | `/api/meseros/turno/activar` `{mesero_id}` | Activa a alguien del catálogo para hoy |
| POST | `/api/meseros/turno/agregar` `{nombre}` | Crea en catálogo + activa de inmediato |
| POST | `/api/meseros/turno/<mesero_id>/desactivar` | Se va a media turno |
| POST | `/api/meseros/turno/reiniciar` | Vacía la lista de hoy (no toca el catálogo) |
| GET | `/api/meseros/siguiente` | (sin cambios) vista previa del ciclo FIFO |

Los endpoints viejos `GET /api/meseros`, `POST /api/meseros/<id>/inactivar`
y `POST /api/meseros/<id>/activar` **ya no existen** — se reemplazaron
por los de arriba.

### Por qué `liberar_mesa()`, `mesa_service.py`, etc. no cambiaron

`MesaEstado.mesero_id` sigue apuntando al catálogo (`Mesero`), no a
`MeseroTurno`. Eso es correcto a propósito: cuando una mesa tiene un
mesero asignado, el dato relevante para el historial y los reportes
es "qué mesero del catálogo la atendió", sin importar si era su
primer o quinto turno trabajando ahí.

### Frontend

Nuevo botón "👤 Meseros" en la barra superior, abre un sheet con:
catálogo disponible para activar (chips), lista de hoy con orden y
botón activar/desactivar por cada uno, y un campo para agregar
mesero nuevo. Se actualiza en vivo si otro dispositivo conectado
activa/desactiva a alguien (igual que el resto del croquis).

### Migración de datos si ya tenías una BD con el modelo viejo

El modelo viejo (`Mesero.orden_turno`, `Mesero.activo`) ya no es
compatible. Hay que correr `python scripts/seed.py --reset` (borra y
vuelve a crear todas las tablas desde cero). Si ya tenías un turno en
curso con datos reales que no quieres perder, avisa antes de resetear
— se puede escribir un script de migración puntual en vez de un
reset completo.

## Fase 3: API Flask + tiempo real (completada)

Se agregó `app/routes/` (blueprint `api_bp`, montado en `/api`),
`app/serializers.py` (snapshot consistente del turno) y `app/sockets.py`
+ `app/socket_handlers.py` para tiempo real con **Flask-SocketIO**
(se eligió sobre polling porque ya estaba en `requirements.txt` y da
mejor experiencia en un turno real desde celular).

### Cómo corre el tiempo real

- El único camino de **escritura** es HTTP (`app/routes/`). No hay
  mutaciones por evento de socket — así la validación de negocio vive
  en un solo lugar (los `services/`), no duplicada en dos protocolos.
- Cada ruta que cambia algo visible termina llamando
  `emitir_y_responder()`, que:
  1. Reemite el snapshot **completo** del turno (`estado_completo()`)
     a todos los clientes conectados vía el evento `estado_actualizado`.
  2. Devuelve la respuesta normal HTTP al que hizo la petición.
- Al conectarse, cada cliente recibe automáticamente el snapshot
  completo (evento `connect` en `socket_handlers.py`), así no necesita
  esperar a que alguien más haga un cambio para ver algo en pantalla.
- Se manda el estado completo (no un diff) a propósito: con ~22 mesas
  el payload es pequeño, y así el frontend nunca puede desincronizarse
  por perderse un evento puntual.

### Estructura nueva

```
app/
  serializers.py        -> mesa_a_dict(), estado_completo() (snapshot consistente)
  sockets.py             -> instancia de SocketIO + emitir_estado_actualizado()
  socket_handlers.py     -> evento 'connect' -> manda snapshot inicial
  routes/
    __init__.py          -> blueprint api_bp, importa los submódulos de rutas
    _helpers.py           -> manejar_errores_negocio, emitir_y_responder, cuerpo_json_requerido
    estado.py             -> GET /api/estado
    mesas.py               -> ocupar / liberar / reservar / cancelar-reserva / cambiar-a-balcon
    espera.py              -> GET/POST /api/espera, /api/espera/<id>/atendido
    balcon.py               -> GET /api/candidatos-balcon[/siguiente], rechazar
    meseros.py              -> GET /api/meseros[/siguiente], activar/inactivar
    mesas_unidas.py          -> unir / separar mesas
run.py                  -> punto de entrada (usa socketio.run, no app.run)
```

### Endpoints

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/api/estado` | Snapshot completo: mesas, meseros, espera, candidatos a balcón, mesas unidas |
| POST | `/api/mesa/<id>/ocupar` | `{cliente_nombre, num_personas, mesero_id?, espera_id?}` |
| POST | `/api/mesa/<id>/liberar` | `{descartar_historial?}` → devuelve `sugerencia` (candidato_balcon / espera / null) |
| POST | `/api/mesa/<id>/reservar` | `{cliente_nombre, num_personas}` |
| POST | `/api/mesa/<id>/cancelar-reserva` | — |
| POST | `/api/mesa/<id>/confirmar-llegada` | `{mesero_id?}` — pasa una mesa RESERVADA a ocupada sin volver a pedir nombre/personas |
| POST | `/api/mesa/<id>/cambiar-a-balcon` | `{mesa_balcon_id}` — `<id>` es la mesa de ORIGEN |
| GET/POST | `/api/espera` | listar / agregar a la cola de espera |
| POST | `/api/espera/<id>/atendido` | sacar de la cola sin sentar (ej. se fueron) |
| GET | `/api/candidatos-balcon` | fila completa |
| GET | `/api/candidatos-balcon/siguiente` | el primero, sin sacarlo de la fila |
| POST | `/api/candidatos-balcon/<id>/rechazar` | sale de la fila, devuelve el siguiente candidato |
| GET | `/api/meseros` | todos, en orden del ciclo |
| GET | `/api/meseros/siguiente` | a quién le toca, SIN avanzar el puntero |
| POST | `/api/meseros/<id>/inactivar` / `/activar` | — |
| GET | `/api/mesas-unidas` | uniones activas |
| POST | `/api/mesas-unidas/unir` / `/separar` | `{mesa_id_1, mesa_id_2}` |

Errores de negocio se devuelven como `{"error": "..."}` con código
HTTP: `404` (no existe), `409` (conflicto de estado, ej. mesa ya
ocupada), `400` (entrada inválida).

### Cómo correrlo

```bash
pip install -r requirements.txt
python scripts/seed.py --reset
python run.py
# -> http://localhost:5000  (o la IP local de tu compu desde el celular)
```

### Cómo escuchar el socket desde el frontend (Fase 4)

```html
<script src="https://cdnjs.cloudflare.com/ajax/libs/socket.io/4.7.5/socket.io.min.js"></script>
<script>
  const socket = io();  // mismo origen que sirve la página
  socket.on("estado_actualizado", (estado) => {
    // estado = { mesas, meseros, cola_espera, candidatos_balcon, mesas_unidas }
    repintarCroquis(estado);
  });
</script>
```

### Cómo correr los tests

```bash
python -m pytest tests/ -v
```

Se agregaron `tests/test_api_mesas.py` y
`tests/test_api_estado_espera_balcon.py`, que usan el `test_client` de
Flask contra los endpoints reales (no llaman a los servicios
directamente), para validar también los códigos HTTP y el formato
JSON de las respuestas.

### Siguiente paso (Fase 4)

---

## Fase 5: Reportes, tiempo en vivo y cierre de turno (completada)

### Lo que ya existía y NO necesitó cambios
- **Sentar desde la cola de espera**: ya estaba construido (botón "Sentar" en cada grupo de la cola → toca una mesa libre para confirmar).
- **Número de minutos transcurridos por mesa**: ya se mostraba.

### Lo que se agregó/corrigió en esta fase

**1. Captura real del tiempo de espera (corrección de deuda técnica)**
Antes, `HistorialServicio.venia_de_espera` siempre se guardaba en
`False` y `tiempo_espera_minutos` nunca se llenaba, sin importar si el
grupo venía de la cola o no. Se agregaron dos columnas transitorias en
`MesaEstado` (`venia_de_espera`, `tiempo_espera_minutos_origen`) que se
capturan al ocupar la mesa (si trae `espera_id`) y se usan al liberar
para guardar el dato real en el historial. Esto también se propaga
correctamente al cambiar de mesa a balcón y al ocupar/liberar mesas
unidas en grupo.

**2. Alerta visual de tiempo excedido**
Cada mesa ocupada que supera `MINUTOS_ALERTA_MESA` (configurable en
`app/config.py`, default 60 min) se marca con un anillo ámbar que
parpadea suavemente (respeta `prefers-reduced-motion`). El umbral se
expone en `GET /api/estado` como `minutos_alerta_mesa`, así que
cambiarlo en el backend no requiere tocar el frontend.

**3. Timer en vivo de verdad**
Antes, el contador de minutos por mesa quedaba congelado hasta el
próximo evento de SocketIO (si nadie ocupaba/liberaba otra mesa, el
número no avanzaba aunque pasara una hora real). Ahora el frontend
calcula los minutos transcurridos en el navegador a partir de
`hora_ocupacion` (timestamp absoluto), y un `setInterval` cada 30s
repinta el croquis solo para refrescar esos contadores — sin pedir
nada al servidor.

**4. Reportes (`app/services/reporte_service.py`)**
- `GET /api/reportes/resumen` — total de servicios, duración promedio,
  tiempo de espera promedio, % que venía de la cola, personas atendidas.
- `GET /api/reportes/meseros` — ranking de meseros por servicios completados.
- `GET /api/reportes/mesas` — ranking de mesas por veces ocupada.
- `GET /api/reportes/completo` — los tres juntos, usado por el sheet de Reportes.
- Todos aceptan `?desde=` y `?hasta=` en formato ISO para filtrar por fecha; sin filtro, usan todo el historial acumulado.
- Excluyen automáticamente los registros marcados `descartado=True`.

**5. Cierre de turno (`app/services/turno_service.py`)**
`POST /api/turno/cerrar` — un solo botón que:
- Resetea mesas **reservadas** a libres sin preguntar (no llegó nadie, no hay servicio que registrar).
- Si hay mesas **ocupadas**, se **niega por defecto** y responde 409 con el detalle de cuáles son (mesa, cliente, minutos), para que la host decida liberarlas primero o forzar el cierre.
- Con `{"forzar": true}`, libera esas mesas igual, registrando su historial con la hora de cierre como fin del servicio (no se pierde el dato).
- Vacía la lista de meseros activos de hoy y resetea el ciclo FIFO (reutiliza `mesero_service.iniciar_turno_nuevo()`).
- NO toca la cola de espera ni la fila de candidatos a balcón — si quedó gente esperando, es información que la host probablemente quiera revisar, no borrar en silencio.

### Frontend
Nuevo botón de menú (⋮) en el header, junto a "Meseros" y "+ Espera",
con dos opciones:
- **📊 Reportes** — sheet con métricas (servicios, personas, duración
  promedio, espera promedio) y rankings de meseros/mesas.
- **🔒 Cerrar turno** — sheet de confirmación; si hay mesas ocupadas,
  muestra cuáles son con un botón de "Cerrar de todos modos".

### Corrección importante sobre el seed

`scripts/seed.py` tenía `ACTIVAR_EN_SEED = True`, lo que activaba a
los meseros del catálogo automáticamente en el turno "de hoy" cada
vez que se corría `--reset` — por eso podía parecer que el orden de
meseros estaba "fijo" entre corridas. **Se cambió el default a
`False`**: el seed ahora solo crea el catálogo de nombres; el turno de
cada día se arma siempre desde cero, eligiendo del catálogo en el
panel de gestión de meseros (o agregando uno nuevo). El seed solo se
corre una vez al principio (o si se quiere resetear todo desde cero);
para el día a día normal, nunca se vuelve a tocar — se usa
"🔒 Cerrar turno" en la app.

### Cómo correr los tests

```bash
python -m pytest tests/ -v
```

Se agregaron `tests/test_reporte_service.py`,
`tests/test_turno_service.py` y `tests/test_api_reportes_turno.py`
(20 tests nuevos, 95 en total).

---

## Ajustes posteriores a la Fase 5 (croquis real, mesas unidas en grupo, diseño)

### Croquis actualizado a las coordenadas reales

`scripts/seed.py` se reescribió con las posiciones (`pos_x`/`pos_y`)
tomadas directamente del croquis físico de la Trattoria (las 22
mesas, sin cambios de numeración). Las mesas quedaron con más espacio
entre sí a propósito: la separación insuficiente era la causa de que
las líneas de unión no se vieran (quedaban tapadas por los círculos
de las mesas). **Hay que volver a correr `python scripts/seed.py
--reset` para que las coordenadas nuevas se reflejen.**

### Mesas unidas: ahora son grupos de 2 o más, no solo pares

Antes: `MesaUnida` era un par fijo (`mesa_id_1`, `mesa_id_2`), así que
unir 3 mesas (ej. 31+32+33) requería pedirle a la host que las uniera
de dos en dos y dependía de una búsqueda transitiva implícita para
saber que formaban un solo grupo.

Ahora: `GrupoMesasUnidas` + `MesaEnGrupo` (tabla puente) representan
el grupo directamente. Cambios:

- **Modelo**: `app/models/mesa_unida.py` reescrito por completo.
- **Servicio**: `app/services/mesa_unida_service.py` reescrito.
  `unir_mesas(mesa_ids: list[int])` acepta 2+ mesas en una sola
  llamada; si alguna ya está en un grupo activo, ese grupo se
  EXTIENDE (no se duplica). `separar_mesa(mesa_id)` saca una sola
  mesa del grupo (si quedan menos de 2, el grupo se disuelve).
  `grupo_de_mesa(mesa_id)` se conserva con la misma firma — por eso
  `mesa_service.ocupar_mesa()`/`liberar_mesa()` no necesitaron tocarse.
- **API**: `POST /api/mesas-unidas/unir` ahora recibe
  `{"mesa_ids": [31, 32, 33]}` en vez de `mesa_id_1`/`mesa_id_2`.
  `POST /api/mesas-unidas/separar` recibe `{"mesa_id": 31}` (una sola
  mesa, no un par). Nuevo: `POST /api/mesas-unidas/<id>/disolver`
  para deshacer un grupo completo de una vez.
- **Pueden coexistir varios grupos a la vez** (ej. 31+32+33 unidas, y
  por separado 20+21 unidas), siempre que ninguna mesa esté en dos
  grupos activos al mismo tiempo.
- **Frontend**: nuevo flujo de selección múltiple directo en el
  croquis — "Unir con otra(s) mesa(s)" activa un modo donde cada tap
  en una mesa libre la suma a la selección (se marca en lila con un
  número de orden), con una barra flotante para confirmar o cancelar.
  Mucho más rápido que un `<select>` para grupos de 3+.

⚠️ Como el modelo de base de datos cambió de tabla, hace falta correr
`python scripts/seed.py --reset` después de actualizar el código.

### Líneas de unión más visibles

- Se recorta el trazo para que empiece y termine en el BORDE del
  círculo de cada mesa (no en su centro), con un halo oscuro debajo
  del trazo punteado lila — se nota aunque dos mesas queden cerca.
- Con 3+ mesas en un grupo, se conectan con un árbol de distancia
  mínima (cada mesa con su vecina más cercana del grupo) en vez de
  todas-con-todas, para que no se vea una maraña de líneas cruzadas.
- Cada mesa unida ahora lleva una marca lila pequeña (como la marca
  ámbar de "candidata a balcón") para identificarla de un vistazo
  incluso si la línea queda fuera del encuadre visible.

### Refresh de diseño visual

Sin tocar la filosofía de "herramienta operativa, no decorativa":

- Paleta más rica con gradientes sutiles en botones primarios
  (verde/rojo/azul con un degradado diagonal en vez de color plano).
- Nuevo color `--union` (lila) dedicado exclusivamente a la relación
  física de mesas unidas, para no confundirlo con los 3 colores de
  estado (verde/rojo/ámbar) ni con el acento de balcón (azul).
- Sombras más marcadas en mesas, tickets y tarjetas de métricas para
  dar sensación de profundidad sin saturar.
- Tabs, chips y botones con transiciones más suaves y mejor feedback
  táctil (`:active` con scale + sombra reducida).
- El overlay del bottom sheet ahora lleva un leve `backdrop-filter:
  blur()` para separar mejor el modal del contenido de fondo.
- `viewBox` del SVG ajustado a las coordenadas reales del nuevo croquis.

### Cómo aplicar estos cambios

```bash
python scripts/seed.py --reset   # obligatorio: cambió el esquema y las coordenadas
python run.py
```

### Cómo correr los tests

```bash
python -m pytest tests/ -v
```

Se reescribió `tests/test_mesa_unida_service.py` por completo para el
modelo de grupos (incluye casos de 3+ mesas, extender un grupo
existente, separar una sola mesa, y el conflicto de unir mesas que
ya están en grupos distintos). Se agregaron 2 tests nuevos a
`tests/test_api_mesas.py` para el flujo de grupo vía API.


