/* ============================================================
   ESTADO GLOBAL
   ============================================================ */
let estado = { mesas: [], meseros: [], cola_espera: [], candidatos_balcon: [], mesas_unidas: [], minutos_alerta_mesa: 60 };
let mesaSeleccionada = null;     // mesa actualmente abierta en el sheet
let ofertaBalconPendiente = null; // {mesaOrigenId, mesaBalconId} mientras se confirma
let siguienteMesero = null;      // dato REAL del servidor (no aproximado), ver refrescarSiguienteMesero()
let catalogoMeseros = [];        // catálogo permanente completo, se carga al abrir el panel de meseros
let sheetMeserosAbierto = false; // true mientras el panel de gestión de meseros está visible

const COLORES_ESTADO = {
  libre:     { cuerpo: "var(--bg-elevado)", borde: "var(--libre)" },
  ocupada:   { cuerpo: "var(--ocupada-fondo)", borde: "var(--ocupada)" },
  reservada: { cuerpo: "var(--reservada-fondo)", borde: "var(--reservada)" },
};

const NS_SVG = "http://www.w3.org/2000/svg";

/* ============================================================
   CONEXIÓN SOCKET.IO
   ============================================================ */
const socket = io();

socket.on("connect", () => marcarConexion(true));
socket.on("disconnect", () => marcarConexion(false));
socket.on("estado_actualizado", (nuevoEstado) => {
  estado = nuevoEstado;
  renderTodo();
  refrescarSiguienteMesero();
});

function marcarConexion(conectado) {
  document.getElementById("punto-conexion").classList.toggle("conectado", conectado);
  document.getElementById("texto-conexion").textContent = conectado ? "en vivo" : "reconectando…";
}

/* Carga inicial por HTTP, en caso de que el socket tarde en conectar
   (ej. primera carga de la página). El evento 'connect' del socket
   también manda el snapshot, así que esto es solo para no mostrar
   un croquis vacío en lo que el socket abre. */
async function cargaInicial() {
  try {
    const resp = await fetch("/api/estado");
    estado = await resp.json();
    renderTodo();
    refrescarSiguienteMesero();
  } catch (e) {
    console.error("No se pudo cargar el estado inicial:", e);
  }
}

/* El servidor calcula esto contra el puntero REAL del ciclo FIFO
   (TurnoActual.mesero_index) — antes el frontend lo aproximaba
   tomando el primer mesero activo por orden_turno, así que siempre
   decía "le toca a Ana" sin importar a quién le tocara en realidad.
   Se llama después de cualquier cambio de estado (asignar mesa,
   inactivar mesero, etc.) para que la franja superior quede
   sincronizada con el servidor. */
async function refrescarSiguienteMesero() {
  try {
    const resp = await fetch("/api/meseros/siguiente");
    siguienteMesero = await resp.json();
    renderFranjaInfo();
  } catch (e) {
    console.error("No se pudo obtener el siguiente mesero:", e);
  }
}

/* ============================================================
   RENDER PRINCIPAL
   ============================================================ */
function renderTodo() {
  // Si una mesa seleccionada para unir dejó de estar libre por un
  // cambio hecho desde otro dispositivo, la sacamos de la selección.
  if (seleccionUnionActiva) {
    mesasSeleccionadasParaUnir = mesasSeleccionadasParaUnir.filter(id => {
      const m = estado.mesas.find(mm => mm.id === id);
      return m && m.estado === "libre";
    });
  }

  renderCroquis();
  renderFranjaInfo();
  renderPanelEspera();
  renderPanelBalcon();
  renderBarraUnionFlotante();
  // Si hay un sheet de mesa abierto, refresca su contenido con datos frescos
  if (mesaSeleccionada !== null) {
    const mesaFresca = estado.mesas.find(m => m.id === mesaSeleccionada);
    if (mesaFresca) renderSheetMesa(mesaFresca);
    else cerrarSheet(); // la mesa ya no existe (no debería pasar, pero por seguridad)
  }
  // Igual si el panel de meseros está abierto (ej. otro dispositivo activó a alguien)
  if (sheetMeserosAbierto) renderSheetMeseros();
}

function mesaPorId(id) {
  return estado.mesas.find(m => m.id === id) || null;
}

function grupoDeUnion(mesaId) {
  // Devuelve el objeto de grupo completo si esta mesa pertenece a una
  // unión activa (puede ser de 2 o más mesas), o null si no está unida.
  return estado.mesas_unidas.find(g => g.mesa_ids.includes(mesaId)) || null;
}

function idsDeOtrasMesasDelGrupo(mesaId) {
  const grupo = grupoDeUnion(mesaId);
  if (!grupo) return [];
  return grupo.mesa_ids.filter(id => id !== mesaId);
}

function esMesaCandidata(mesaId) {
  return estado.candidatos_balcon.some(c => c.mesa_id === mesaId);
}

/* Calcula los minutos transcurridos EN VIVO, en el navegador, a partir
   de hora_ocupacion (timestamp absoluto). No usamos el campo
   minutos_transcurridos que manda el servidor a secas, porque ese
   número queda congelado hasta el próximo evento de SocketIO — con
   esto el contador avanza solo aunque no pase nada más en el turno
   (ver el setInterval de refrescarTimers más abajo). */
function minutosTranscurridosDe(mesa) {
  if (!mesa.hora_ocupacion) return null;
  const inicio = new Date(mesa.hora_ocupacion + "Z"); // el backend manda UTC naive
  const ahoraMs = Date.now();
  const diffMin = Math.floor((ahoraMs - inicio.getTime()) / 60000);
  return diffMin >= 0 ? diffMin : 0;
}

/* ---- Croquis SVG ---- */
function renderCroquis() {
  const svg = document.getElementById("svg-croquis");
  svg.innerHTML = "";

  const RADIO = 36;

  // Primero las líneas de unión, para que queden DEBAJO de las mesas.
  // Cada grupo puede tener 2+ mesas: se conecta cada mesa con la
  // siguiente más cercana dentro del mismo grupo (árbol de distancia
  // mínima), en vez de todas-con-todas, para que no se vea una maraña
  // de líneas cruzadas cuando un grupo tiene 3+ mesas.
  estado.mesas_unidas.forEach(grupo => {
    const mesasDelGrupo = grupo.mesa_ids.map(mesaPorId).filter(Boolean);
    if (mesasDelGrupo.length < 2) return;
    conectarGrupoConArbolMinimo(mesasDelGrupo).forEach(([m1, m2]) => {
      svg.appendChild(crearLineaUnion(m1, m2, RADIO));
    });
  });

  estado.mesas.forEach(mesa => {
    svg.appendChild(crearGrupoMesa(mesa, RADIO));
  });
}

/* Árbol de expansión mínima simple (Prim) sobre las mesas de un
   grupo: conecta todas las mesas entre sí con el menor número de
   líneas posible, prefiriendo siempre la conexión más corta. Evita
   una maraña de líneas cruzadas cuando se unen 3+ mesas. */
function conectarGrupoConArbolMinimo(mesas) {
  const conectadas = [mesas[0]];
  const pendientes = mesas.slice(1);
  const aristas = [];

  while (pendientes.length > 0) {
    let mejorDist = Infinity, mejorI = -1, mejorJ = -1;
    conectadas.forEach((a, i) => {
      pendientes.forEach((b, j) => {
        const d = Math.hypot(a.pos_x - b.pos_x, a.pos_y - b.pos_y);
        if (d < mejorDist) { mejorDist = d; mejorI = i; mejorJ = j; }
      });
    });
    const nueva = pendientes.splice(mejorJ, 1)[0];
    aristas.push([conectadas[mejorI], nueva]);
    conectadas.push(nueva);
  }
  return aristas;
}

/* La línea se recorta para empezar y terminar en el BORDE del
   círculo de cada mesa (no en su centro), y lleva un halo oscuro
   debajo del trazo punteado claro — así sigue siendo visible aunque
   dos mesas unidas queden muy cerca una de otra. */
function crearLineaUnion(m1, m2, radio) {
  const dx = m2.pos_x - m1.pos_x, dy = m2.pos_y - m1.pos_y;
  const dist = Math.hypot(dx, dy) || 1;
  const ux = dx / dist, uy = dy / dist;
  const x1 = m1.pos_x + ux * (radio + 4), y1 = m1.pos_y + uy * (radio + 4);
  const x2 = m2.pos_x - ux * (radio + 4), y2 = m2.pos_y - uy * (radio + 4);

  const g = document.createElementNS(NS_SVG, "g");
  g.setAttribute("class", "grupo-linea-union");

  const halo = document.createElementNS(NS_SVG, "line");
  halo.setAttribute("x1", x1); halo.setAttribute("y1", y1);
  halo.setAttribute("x2", x2); halo.setAttribute("y2", y2);
  halo.setAttribute("class", "linea-union-halo");
  g.appendChild(halo);

  const linea = document.createElementNS(NS_SVG, "line");
  linea.setAttribute("x1", x1); linea.setAttribute("y1", y1);
  linea.setAttribute("x2", x2); linea.setAttribute("y2", y2);
  linea.setAttribute("class", "linea-union");
  g.appendChild(linea);

  return g;
}

function crearGrupoMesa(mesa, radio) {
  const g = document.createElementNS(NS_SVG, "g");
  const candidata = esMesaCandidata(mesa.id);
  const minutosTranscurridos = minutosTranscurridosDe(mesa);
  const tiempoExcedido = mesa.estado === "ocupada"
    && minutosTranscurridos != null
    && minutosTranscurridos >= estado.minutos_alerta_mesa;
  const seleccionadaParaUnir = seleccionUnionActiva && mesasSeleccionadasParaUnir.includes(mesa.id);
  const noElegibleParaUnir = seleccionUnionActiva && !seleccionadaParaUnir && mesa.estado !== "libre";
  const estaUnida = grupoDeUnion(mesa.id) !== null;

  g.setAttribute("class", `mesa-grupo ${mesa.es_balcon ? "es-balcon" : ""} ${candidata ? "candidata" : ""} ${tiempoExcedido ? "tiempo-excedido" : ""} ${seleccionadaParaUnir ? "seleccionando-union" : ""} ${noElegibleParaUnir ? "no-elegible" : ""}`);
  g.setAttribute("transform", `translate(${mesa.pos_x}, ${mesa.pos_y})`);
  g.setAttribute("tabindex", "0");
  g.setAttribute("role", "button");
  g.setAttribute("aria-label", `Mesa ${mesa.numero}, ${mesa.estado}${tiempoExcedido ? ", lleva mucho tiempo ocupada" : ""}`);
  g.addEventListener("click", () => abrirSheetMesa(mesa.id));
  g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") abrirSheetMesa(mesa.id); });

  const colores = COLORES_ESTADO[mesa.estado] || COLORES_ESTADO.libre;

  // Anillo punteado si es mesa de balcón (independiente del estado)
  if (mesa.es_balcon) {
    const anillo = document.createElementNS(NS_SVG, "circle");
    anillo.setAttribute("r", radio + 6);
    anillo.setAttribute("class", "anillo-balcon");
    g.appendChild(anillo);
  }

  const cuerpo = document.createElementNS(NS_SVG, "circle");
  cuerpo.setAttribute("r", radio);
  cuerpo.setAttribute("class", "cuerpo");
  cuerpo.style.fill = colores.cuerpo.startsWith("var") ? getCssVar(colores.cuerpo) : colores.cuerpo;
  cuerpo.style.stroke = colores.borde.startsWith("var") ? getCssVar(colores.borde) : colores.borde;
  g.appendChild(cuerpo);

  const numero = document.createElementNS(NS_SVG, "text");
  numero.setAttribute("class", "numero");
  numero.setAttribute("y", mesa.estado === "libre" ? "0" : "-6");
  numero.setAttribute("font-size", "20");
  numero.textContent = mesa.numero;
  g.appendChild(numero);

  if (mesa.estado !== "libre") {
    const sub = document.createElementNS(NS_SVG, "text");
    sub.setAttribute("class", "subtexto");
    sub.setAttribute("y", "13");
    sub.setAttribute("font-size", "10.5");
    const texto = mesa.estado === "reservada"
      ? "reservada"
      : `${minutosTranscurridos != null ? minutosTranscurridos + "′" : ""}`;
    sub.textContent = texto;
    g.appendChild(sub);
  }

  // Marca pequeña si está en la fila de candidatos a cambio de balcón
  if (candidata) {
    const marca = document.createElementNS(NS_SVG, "circle");
    marca.setAttribute("cx", radio - 6);
    marca.setAttribute("cy", -(radio - 6));
    marca.setAttribute("r", 6);
    marca.setAttribute("class", "marca-candidata");
    g.appendChild(marca);
  }

  // Marca pequeña (eslabón) si esta mesa está unida a otra(s)
  if (estaUnida) {
    const marcaUnion = document.createElementNS(NS_SVG, "circle");
    marcaUnion.setAttribute("cx", -(radio - 6));
    marcaUnion.setAttribute("cy", -(radio - 6));
    marcaUnion.setAttribute("r", 6);
    marcaUnion.setAttribute("class", "marca-union");
    g.appendChild(marcaUnion);
  }

  // Número de orden dentro de la selección actual (1, 2, 3...) para
  // que la host vea en qué orden va marcando el grupo
  if (seleccionadaParaUnir) {
    const orden = mesasSeleccionadasParaUnir.indexOf(mesa.id) + 1;
    const badge = document.createElementNS(NS_SVG, "text");
    badge.setAttribute("class", "badge-orden-union");
    badge.setAttribute("y", String(radio + 18));
    badge.setAttribute("font-size", "13");
    badge.textContent = `#${orden}`;
    g.appendChild(badge);
  }

  return g;
}

function getCssVar(expr) {
  // expr viene como "var(--algo)" — extrae el valor real ya calculado
  const nombre = expr.slice(4, -1);
  return getComputedStyle(document.documentElement).getPropertyValue(nombre).trim();
}

/* ---- Franja superior de info rápida ---- */
function renderFranjaInfo() {
  const cont = document.getElementById("franja-info");
  cont.innerHTML = "";

  if (esperaASentar) {
    const chip = crearChip(
      `Sentando a <strong>${escapeHtml(esperaASentar.nombre_grupo)}</strong> — toca una mesa libre (o cancela)`,
      "alerta",
      () => { esperaASentar = null; renderFranjaInfo(); }
    );
    cont.appendChild(chip);
    return; // mientras esto está activo, no distraer con el resto de chips
  }

  if (siguienteMesero) {
    cont.appendChild(crearChip(`Le toca a <strong>${escapeHtml(siguienteMesero.nombre)}</strong>`, null));
  }

  const meserosInactivos = estado.meseros.filter(m => !m.activo);
  if (meserosInactivos.length > 0) {
    const nombres = meserosInactivos.map(m => m.nombre).join(", ");
    cont.appendChild(crearChip(`Ausentes: ${escapeHtml(nombres)}`, "alerta"));
  }

  cont.appendChild(crearChip(`<span class="num-badge">${estado.cola_espera.length}</span> en espera`, null, () => activarTab("espera")));
  cont.appendChild(crearChip(`<span class="num-badge">${estado.candidatos_balcon.length}</span> candidatos a balcón`, null, () => activarTab("balcon")));
}

function crearChip(htmlInterno, variante, onClick) {
  const chip = document.createElement("div");
  chip.className = "chip" + (variante === "alerta" ? " con-alerta" : "");
  chip.innerHTML = htmlInterno;
  if (onClick) chip.addEventListener("click", onClick);
  return chip;
}

function activarTab(nombre) {
  document.querySelectorAll(".tab").forEach(t => t.classList.toggle("activo", t.dataset.tab === nombre));
  document.querySelectorAll(".tab-panel").forEach(p => p.classList.toggle("activo", p.id === `panel-${nombre}`));
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
}

/* ============================================================
   ARRANQUE — tabs y carga inicial (se ejecuta al final, una vez
   que todas las funciones del archivo ya están definidas/hoisteadas)
   ============================================================ */
/* ============================================================
   PANEL: COLA DE ESPERA
   ============================================================ */
function renderPanelEspera() {
  document.getElementById("contador-espera").textContent = estado.cola_espera.length;
  const cont = document.getElementById("panel-espera");
  cont.innerHTML = "";

  if (estado.cola_espera.length === 0) {
    cont.innerHTML = `<div class="vacio">Nadie esperando mesa por ahora.</div>`;
    return;
  }

  estado.cola_espera.forEach((grupo, i) => {
    const ticket = document.createElement("div");
    ticket.className = "ticket" + (i === 0 ? " primero" : "");
    ticket.innerHTML = `
      <div class="ticket-num">${i + 1}</div>
      <div class="ticket-info">
        <div class="ticket-nombre">${escapeHtml(grupo.nombre_grupo)}</div>
        <div class="ticket-detalle">${grupo.num_personas} personas · esperando ${grupo.minutos_esperando}′</div>
      </div>
      <div class="ticket-acciones">
        <button class="btn btn-primario btn-sm" data-accion="sentar-espera" data-id="${grupo.id}">Sentar</button>
        <button class="btn btn-fantasma btn-sm" data-accion="quitar-espera" data-id="${grupo.id}">Se fue</button>
      </div>
    `;
    cont.appendChild(ticket);
  });

  cont.querySelectorAll('[data-accion="sentar-espera"]').forEach(btn => {
    btn.addEventListener("click", () => iniciarSentarDesdeEspera(btn.dataset.id));
  });
  cont.querySelectorAll('[data-accion="quitar-espera"]').forEach(btn => {
    btn.addEventListener("click", () => quitarDeEspera(btn.dataset.id));
  });
}

/* Flujo "Sentar" desde la cola de espera: en vez de capturar el
   nombre/personas otra vez en la mesa, se guarda qué grupo de espera
   se está sentando y se le pide a la host tocar la mesa libre donde
   va. El sheet de esa mesa libre detecta este modo y precarga los
   datos automáticamente (ver sheetMesaLibre). */
let esperaASentar = null; // {id, nombre_grupo, num_personas}
let seleccionUnionActiva = false; // true mientras se eligen mesas para unir
let mesasSeleccionadasParaUnir = []; // ids de mesa elegidas en este modo

function iniciarSentarDesdeEspera(esperaId) {
  const grupo = estado.cola_espera.find(e => String(e.id) === String(esperaId));
  if (!grupo) return;
  esperaASentar = grupo;
  mostrarToast(`Toca la mesa donde se sienta ${grupo.nombre_grupo}`, 4000);
}

async function quitarDeEspera(esperaId) {
  if (!confirm("¿Sacar a este grupo de la espera? (se fueron sin mesa)")) return;
  await post(`/api/espera/${esperaId}/atendido`);
  mostrarToast("Grupo retirado de la espera");
}

/* ============================================================
   PANEL: CANDIDATOS A CAMBIO DE BALCÓN
   ============================================================ */
function renderPanelBalcon() {
  document.getElementById("contador-balcon").textContent = estado.candidatos_balcon.length;
  const cont = document.getElementById("panel-balcon");
  cont.innerHTML = "";

  if (estado.candidatos_balcon.length === 0) {
    cont.innerHTML = `<div class="vacio">Nadie en fila para cambiarse a balcón.</div>`;
    return;
  }

  estado.candidatos_balcon.forEach((cand, i) => {
    const ticket = document.createElement("div");
    ticket.className = "ticket" + (i === 0 ? " primero" : "");
    ticket.innerHTML = `
      <div class="ticket-num">${i + 1}</div>
      <div class="ticket-info">
        <div class="ticket-nombre">Mesa ${escapeHtml(String(cand.mesa_numero))} — ${escapeHtml(cand.cliente_nombre || "")}</div>
        <div class="ticket-detalle">${cand.num_personas} personas</div>
      </div>
      <div class="ticket-acciones">
        <button class="btn btn-fantasma btn-sm" data-accion="rechazar-balcon" data-id="${cand.id}">Quitar</button>
      </div>
    `;
    cont.appendChild(ticket);
  });

  cont.querySelectorAll('[data-accion="rechazar-balcon"]').forEach(btn => {
    btn.addEventListener("click", () => rechazarCandidatoBalcon(btn.dataset.id));
  });
}

async function rechazarCandidatoBalcon(candidatoId) {
  await post(`/api/candidatos-balcon/${candidatoId}/rechazar`);
  mostrarToast("Se quitó de la fila de balcón");
}

/* ============================================================
   FORMULARIO: agregar grupo a la espera (botón flotante +)
   ============================================================ */
document.getElementById("btn-fab").addEventListener("click", abrirSheetNuevaEspera);

function abrirSheetNuevaEspera() {
  esperaASentar = null;
  mesaSeleccionada = null;
  const cont = document.getElementById("sheet-contenido");
  cont.innerHTML = `
    <h2>Agregar a la espera</h2>
    <div class="sheet-sub">Grupo sin mesa todavía</div>
    <div class="campo">
      <label for="campo-nombre-espera">Nombre del grupo</label>
      <input id="campo-nombre-espera" type="text" placeholder="Ej. Familia García" autocomplete="off">
    </div>
    <div class="campo">
      <label for="campo-personas-espera">Número de personas</label>
      <input id="campo-personas-espera" type="number" min="1" inputmode="numeric" placeholder="Ej. 4">
    </div>
    <div class="acciones-sheet">
      <button class="btn btn-primario" id="btn-confirmar-espera">Agregar a la fila</button>
      <button class="btn btn-fantasma" id="btn-cancelar-espera">Cancelar</button>
    </div>
  `;
  document.getElementById("btn-cancelar-espera").addEventListener("click", cerrarSheet);
  document.getElementById("btn-confirmar-espera").addEventListener("click", async () => {
    const nombre = document.getElementById("campo-nombre-espera").value.trim();
    const personas = parseInt(document.getElementById("campo-personas-espera").value, 10);
    if (!nombre || !personas || personas < 1) {
      mostrarToast("Falta el nombre o el número de personas");
      return;
    }
    await post("/api/espera", { nombre_grupo: nombre, num_personas: personas });
    cerrarSheet();
    mostrarToast(`${nombre} agregado a la espera`);
  });
  abrirSheet();
}
/* ============================================================
   SHEET: GESTIÓN DE MESEROS (catálogo + turno de hoy)
   ============================================================ */
document.getElementById("btn-meseros").addEventListener("click", abrirSheetMeseros);

async function abrirSheetMeseros() {
  esperaASentar = null;
  mesaSeleccionada = null;
  sheetMeserosAbierto = true;
  try {
    const resp = await fetch("/api/meseros/catalogo");
    catalogoMeseros = await resp.json();
  } catch (e) {
    mostrarToast("No se pudo cargar el catálogo de meseros");
    catalogoMeseros = [];
  }
  renderSheetMeseros();
  abrirSheet();
}

function renderSheetMeseros() {
  const cont = document.getElementById("sheet-contenido");
  const activosHoy = estado.meseros; // ya viene del estado global (MeseroTurno de hoy)
  const idsActivosHoy = new Set(activosHoy.map(m => m.mesero_id));
  const disponiblesParaActivar = catalogoMeseros.filter(m => !idsActivosHoy.has(m.id));

  cont.innerHTML = `
    <h2>Meseros</h2>
    <div class="sheet-sub">Turno de hoy — en el orden en que llegaron</div>

    <div class="lista-meseros" id="lista-meseros-hoy">
      ${activosHoy.length === 0
        ? `<div class="vacio">Nadie activado todavía hoy. Elige de abajo.</div>`
        : activosHoy.map(m => `
            <div class="fila-mesero ${m.activo ? "activo" : "inactivo"}">
              <div class="orden-badge">${m.orden_turno}</div>
              <div class="nombre-mesero">${escapeHtml(m.nombre)}</div>
              ${m.activo
                ? `<button class="btn btn-fantasma btn-sm" data-accion="desactivar-mesero" data-id="${m.mesero_id}">Se fue</button>`
                : `<button class="btn btn-exito btn-sm" data-accion="activar-mesero" data-id="${m.mesero_id}">Reactivar</button>`}
            </div>
          `).join("")}
    </div>

    <div class="subtitulo-seccion">Activar del catálogo</div>
    ${disponiblesParaActivar.length === 0
      ? `<div class="vacio">No hay más meseros guardados para activar.</div>`
      : `<div class="contenedor-chips-catalogo">
          ${disponiblesParaActivar.map(m => `
            <div class="chip-catalogo" data-accion="activar-mesero" data-id="${m.id}">+ ${escapeHtml(m.nombre)}</div>
          `).join("")}
        </div>`}

    <div class="subtitulo-seccion">Agregar mesero nuevo</div>
    <div class="campo">
      <label for="campo-nombre-mesero-nuevo">No está en la lista</label>
      <input id="campo-nombre-mesero-nuevo" type="text" placeholder="Nombre del mesero" autocomplete="off">
    </div>
    <button class="btn btn-primario" id="btn-agregar-mesero-nuevo" style="width:100%;">Agregar y activar</button>

    <button class="btn btn-fantasma" id="btn-cerrar-sheet" style="width:100%; margin-top:16px;">Cerrar</button>
  `;

  cablearSheetMeseros();
}

function cablearSheetMeseros() {
  document.getElementById("btn-cerrar-sheet").addEventListener("click", cerrarSheet);

  document.querySelectorAll('[data-accion="activar-mesero"]').forEach(el => {
    el.addEventListener("click", async () => {
      const ok = await post("/api/meseros/turno/activar", { mesero_id: parseInt(el.dataset.id, 10) });
      if (ok) { mostrarToast("Mesero activado"); reabrirSheetMeserosConDatosFrescos(); }
    });
  });

  document.querySelectorAll('[data-accion="desactivar-mesero"]').forEach(el => {
    el.addEventListener("click", async () => {
      const ok = await post(`/api/meseros/turno/${el.dataset.id}/desactivar`, {});
      if (ok) { mostrarToast("Mesero marcado como ausente"); reabrirSheetMeserosConDatosFrescos(); }
    });
  });

  document.getElementById("btn-agregar-mesero-nuevo").addEventListener("click", async () => {
    const input = document.getElementById("campo-nombre-mesero-nuevo");
    const nombre = input.value.trim();
    if (!nombre) { mostrarToast("Escribe el nombre del mesero"); return; }
    const ok = await post("/api/meseros/turno/agregar", { nombre });
    if (ok) {
      mostrarToast(`${nombre} agregado y activado`);
      reabrirSheetMeserosConDatosFrescos();
    }
  });
}

/* Tras activar/desactivar/agregar, el evento de SocketIO ya actualizó
   estado.meseros; solo falta refrescar el catálogo (por si se agregó
   alguien nuevo) y volver a pintar el sheet sin cerrarlo, para que la
   host pueda seguir activando a varios de corrido sin reabrir cada vez. */
async function reabrirSheetMeserosConDatosFrescos() {
  try {
    const resp = await fetch("/api/meseros/catalogo");
    catalogoMeseros = await resp.json();
  } catch (e) { /* deja el catálogo previo si falla */ }
  renderSheetMeseros();
}

/* ============================================================
   MENÚ DESPLEGABLE (⋮) — reportes y cerrar turno
   ============================================================ */
document.getElementById("btn-menu").addEventListener("click", (e) => {
  e.stopPropagation();
  document.getElementById("menu-desplegable").classList.toggle("visible");
});
document.addEventListener("click", () => {
  document.getElementById("menu-desplegable").classList.remove("visible");
});
document.getElementById("menu-item-reportes").addEventListener("click", () => {
  document.getElementById("menu-desplegable").classList.remove("visible");
  abrirSheetReportes();
});
document.getElementById("menu-item-cerrar-turno").addEventListener("click", () => {
  document.getElementById("menu-desplegable").classList.remove("visible");
  abrirSheetCerrarTurno();
});

/* ============================================================
   SHEET: REPORTES
   ============================================================ */
async function abrirSheetReportes() {
  esperaASentar = null;
  mesaSeleccionada = null;
  sheetMeserosAbierto = false;

  const cont = document.getElementById("sheet-contenido");
  cont.innerHTML = `<h2>Reportes</h2><div class="vacio">Cargando…</div>`;
  abrirSheet();

  let reporte;
  try {
    const resp = await fetch("/api/reportes/completo");
    reporte = await resp.json();
  } catch (e) {
    cont.innerHTML = `<h2>Reportes</h2><div class="vacio">No se pudo cargar el reporte.</div>
      <button class="btn btn-fantasma" id="btn-cerrar-sheet" style="width:100%; margin-top:16px;">Cerrar</button>`;
    document.getElementById("btn-cerrar-sheet").addEventListener("click", cerrarSheet);
    return;
  }

  renderSheetReportes(reporte);
}

function renderSheetReportes(reporte) {
  const cont = document.getElementById("sheet-contenido");
  const r = reporte.resumen;

  cont.innerHTML = `
    <h2>Reportes</h2>
    <div class="sheet-sub">Acumulado de todo el historial guardado</div>

    <div class="grid-metricas">
      <div class="metrica"><div class="metrica-valor">${r.total_servicios}</div><div class="metrica-label">Servicios</div></div>
      <div class="metrica"><div class="metrica-valor">${r.total_personas_atendidas}</div><div class="metrica-label">Personas</div></div>
      <div class="metrica"><div class="metrica-valor">${r.duracion_promedio_minutos ?? "—"}</div><div class="metrica-label">Min. promedio / mesa</div></div>
      <div class="metrica"><div class="metrica-valor">${r.tiempo_espera_promedio_minutos ?? "—"}</div><div class="metrica-label">Min. espera promedio</div></div>
    </div>

    <div class="subtitulo-seccion">Meseros</div>
    ${reporte.ranking_meseros.length === 0
      ? `<div class="vacio">Sin servicios registrados todavía.</div>`
      : `<div class="lista-meseros">
          ${reporte.ranking_meseros.map(m => `
            <div class="fila-mesero">
              <div class="nombre-mesero">${escapeHtml(m.nombre)}</div>
              <div class="fila-info" style="border:none; padding:0;">
                <span>${m.total_servicios} mesas</span>
                <span>${m.duracion_promedio_minutos ?? "—"} min prom.</span>
              </div>
            </div>
          `).join("")}
        </div>`}

    <div class="subtitulo-seccion">Mesas más usadas</div>
    ${reporte.ranking_mesas.length === 0
      ? `<div class="vacio">Sin servicios registrados todavía.</div>`
      : `<div class="lista-meseros">
          ${reporte.ranking_mesas.slice(0, 8).map(m => `
            <div class="fila-mesero">
              <div class="orden-badge">${m.mesa_numero}</div>
              <div class="fila-info" style="border:none; padding:0; flex:1;">
                <span>${m.total_servicios} servicios</span>
                <span>${m.duracion_promedio_minutos ?? "—"} min prom.</span>
              </div>
            </div>
          `).join("")}
        </div>`}

    <button class="btn btn-fantasma" id="btn-cerrar-sheet" style="width:100%; margin-top:16px;">Cerrar</button>
  `;

  document.getElementById("btn-cerrar-sheet").addEventListener("click", cerrarSheet);
}

/* ============================================================
   SHEET: CERRAR TURNO
   ============================================================ */
function abrirSheetCerrarTurno() {
  esperaASentar = null;
  mesaSeleccionada = null;
  sheetMeserosAbierto = false;

  const cont = document.getElementById("sheet-contenido");
  cont.innerHTML = `
    <h2>Cerrar turno</h2>
    <div class="sheet-sub">Esto vacía la lista de meseros activos de hoy y libera mesas reservadas sin confirmar. Las mesas con clientes sentados se revisan antes de cerrar.</div>
    <button class="btn btn-peligro" id="btn-confirmar-cierre" style="width:100%; margin-top:8px;">Cerrar turno de hoy</button>
    <button class="btn btn-fantasma" id="btn-cerrar-sheet" style="width:100%; margin-top:10px;">Cancelar</button>
  `;
  document.getElementById("btn-cerrar-sheet").addEventListener("click", cerrarSheet);
  document.getElementById("btn-confirmar-cierre").addEventListener("click", () => intentarCerrarTurno(false));
  abrirSheet();
}

async function intentarCerrarTurno(forzar) {
  const resp = await postConRespuesta("/api/turno/cerrar", { forzar });

  if (resp === null) return; // postConRespuesta ya mostró el toast de error genérico

  if (resp.mesas_ocupadas) {
    // 409: hay mesas ocupadas, mostramos cuáles y dejamos forzar
    renderSheetMesasOcupadasAlCerrar(resp.mesas_ocupadas);
    return;
  }

  mostrarToast("Turno cerrado. Listo para el día siguiente.");
  cerrarSheet();
}

function renderSheetMesasOcupadasAlCerrar(mesasOcupadas) {
  const cont = document.getElementById("sheet-contenido");
  cont.innerHTML = `
    <h2>Hay mesas ocupadas</h2>
    <div class="sheet-sub">Estas mesas todavía tienen clientes. Puedes liberarlas primero desde el croquis, o cerrar el turno igual (se guardará su tiempo hasta ahora en el historial).</div>
    <div class="lista-meseros">
      ${mesasOcupadas.map(m => `
        <div class="fila-mesero">
          <div class="orden-badge">${m.mesa_numero}</div>
          <div class="nombre-mesero">${escapeHtml(m.cliente_nombre || "—")}</div>
          <div class="fila-info" style="border:none; padding:0;"><span>${m.minutos_transcurridos ?? "—"} min</span></div>
        </div>
      `).join("")}
    </div>
    <button class="btn btn-peligro" id="btn-forzar-cierre" style="width:100%; margin-top:14px;">Cerrar de todos modos</button>
    <button class="btn btn-fantasma" id="btn-cerrar-sheet" style="width:100%; margin-top:10px;">Cancelar</button>
  `;
  document.getElementById("btn-cerrar-sheet").addEventListener("click", cerrarSheet);
  document.getElementById("btn-forzar-cierre").addEventListener("click", () => intentarCerrarTurno(true));
}

/* ============================================================
   SHEET / OVERLAY — mecánica genérica de abrir y cerrar
   ============================================================ */
function abrirSheet() {
  document.getElementById("sheet-overlay").classList.add("visible");
  document.getElementById("sheet").classList.add("visible");
}

function cerrarSheet() {
  document.getElementById("sheet-overlay").classList.remove("visible");
  document.getElementById("sheet").classList.remove("visible");
  mesaSeleccionada = null;
  ofertaBalconPendiente = null;
  sheetMeserosAbierto = false;
}

document.getElementById("sheet-overlay").addEventListener("click", cerrarSheet);

/* ============================================================
   SHEET DE MESA — contenido según su estado actual
   ============================================================ */
function abrirSheetMesa(mesaId) {
  const mesa = mesaPorId(mesaId);
  if (!mesa) return;

  // Modo "uniendo mesas": cada tap en una mesa libre la agrega/quita
  // de la selección en vez de abrir su sheet normal.
  if (seleccionUnionActiva) {
    alternarSeleccionParaUnir(mesa);
    return;
  }

  // Si la host venía de tocar "Sentar" en un grupo de la espera y
  // esta mesa está libre, se salta el formulario y sienta directo,
  // sin volver a pedir nombre/personas (ya se capturaron al agregar
  // a la espera).
  if (esperaASentar && mesa.estado === "libre") {
    sentarGrupoDeEsperaEnMesa(mesa, esperaASentar);
    return;
  }

  mesaSeleccionada = mesaId;
  renderSheetMesa(mesa);
  abrirSheet();
}

async function sentarGrupoDeEsperaEnMesa(mesa, grupo) {
  const ok = await post(`/api/mesa/${mesa.id}/ocupar`, {
    cliente_nombre: grupo.nombre_grupo,
    num_personas: grupo.num_personas,
    espera_id: grupo.id,
  });
  esperaASentar = null;
  if (ok) mostrarToast(`${grupo.nombre_grupo} sentado en mesa ${mesa.numero}`);
}

/* ============================================================
   MODO "UNIR MESAS" — selección múltiple directo sobre el croquis.
   Se eligió este flujo (en vez de un <select> de una sola mesa)
   porque unir 3+ mesas a la vez con un dropdown sería tedioso: aquí
   la host simplemente toca todas las mesas del grupo en el mapa.
   ============================================================ */
function iniciarSeleccionParaUnir(mesaInicial) {
  cerrarSheet();
  seleccionUnionActiva = true;
  mesasSeleccionadasParaUnir = [mesaInicial.id];
  renderCroquis();
  renderBarraUnionFlotante();
}

function alternarSeleccionParaUnir(mesa) {
  if (mesa.estado !== "libre") {
    mostrarToast("Solo se pueden unir mesas libres");
    return;
  }
  const idx = mesasSeleccionadasParaUnir.indexOf(mesa.id);
  if (idx === -1) {
    mesasSeleccionadasParaUnir.push(mesa.id);
  } else if (mesasSeleccionadasParaUnir.length > 1) {
    mesasSeleccionadasParaUnir.splice(idx, 1);
  } else {
    mostrarToast("Necesitas al menos 2 mesas para unir");
    return;
  }
  renderCroquis();
  renderBarraUnionFlotante();
}

function cancelarSeleccionParaUnir() {
  seleccionUnionActiva = false;
  mesasSeleccionadasParaUnir = [];
  renderCroquis();
  renderBarraUnionFlotante();
}

async function confirmarUnionSeleccionada() {
  if (mesasSeleccionadasParaUnir.length < 2) {
    mostrarToast("Selecciona al menos 2 mesas");
    return;
  }
  const ok = await post("/api/mesas-unidas/unir", { mesa_ids: mesasSeleccionadasParaUnir });
  const cantidad = mesasSeleccionadasParaUnir.length;
  seleccionUnionActiva = false;
  mesasSeleccionadasParaUnir = [];
  renderCroquis();
  renderBarraUnionFlotante();
  if (ok) mostrarToast(`${cantidad} mesas unidas`);
}

function renderBarraUnionFlotante() {
  let barra = document.getElementById("barra-union-flotante");
  if (!seleccionUnionActiva) {
    if (barra) barra.remove();
    return;
  }
  if (!barra) {
    barra = document.createElement("div");
    barra.id = "barra-union-flotante";
    barra.className = "barra-union-flotante";
    document.getElementById("app").appendChild(barra);
  }
  const n = mesasSeleccionadasParaUnir.length;
  const numeros = mesasSeleccionadasParaUnir
    .map(id => mesaPorId(id)?.numero)
    .filter(Boolean)
    .join(" + ");
  barra.innerHTML = `
    <span class="barra-union-texto">Uniendo: <strong>${numeros || "—"}</strong></span>
    <div class="barra-union-botones">
      <button class="btn btn-fantasma btn-sm" id="btn-cancelar-union">Cancelar</button>
      <button class="btn btn-primario btn-sm" id="btn-confirmar-union" ${n < 2 ? "disabled" : ""}>Unir ${n >= 2 ? `(${n})` : ""}</button>
    </div>
  `;
  document.getElementById("btn-cancelar-union").addEventListener("click", cancelarSeleccionParaUnir);
  document.getElementById("btn-confirmar-union").addEventListener("click", confirmarUnionSeleccionada);
}

function renderSheetMesa(mesa) {
  const cont = document.getElementById("sheet-contenido");

  if (mesa.estado === "libre") {
    cont.innerHTML = sheetMesaLibre(mesa);
    cablearSheetLibre(mesa);
  } else if (mesa.estado === "ocupada") {
    cont.innerHTML = sheetMesaOcupada(mesa);
    cablearSheetOcupada(mesa);
  } else if (mesa.estado === "reservada") {
    cont.innerHTML = sheetMesaReservada(mesa);
    cablearSheetReservada(mesa);
  }
}

/* ---- Mesa LIBRE: ocupar, reservar, unir ---- */
function sheetMesaLibre(mesa) {
  const grupoUnion = grupoDeUnion(mesa.id);
  const hayOtrasLibres = estado.mesas.some(m => m.id !== mesa.id && m.estado === "libre");
  return `
    <h2>Mesa ${mesa.numero}${mesa.es_balcon ? " · balcón" : ""}</h2>
    <div class="sheet-sub">Libre</div>

    <div class="campo">
      <label for="campo-nombre-ocupar">Nombre del cliente</label>
      <input id="campo-nombre-ocupar" type="text" placeholder="Ej. Familia Pérez" autocomplete="off">
    </div>
    <div class="campo">
      <label for="campo-personas-ocupar">Número de personas</label>
      <input id="campo-personas-ocupar" type="number" min="1" inputmode="numeric">
    </div>

    <div class="acciones-sheet">
      <button class="btn btn-exito" id="btn-ocupar">Sentar grupo</button>
      <button class="btn btn-fantasma" id="btn-reservar-toggle">Reservar para más tarde</button>
    </div>

    <div id="bloque-reservar" style="display:none; margin-top:14px;">
      <div class="campo">
        <label for="campo-nombre-reservar">Nombre de la reserva</label>
        <input id="campo-nombre-reservar" type="text" placeholder="Ej. Sr. Gómez" autocomplete="off">
      </div>
      <div class="campo">
        <label for="campo-personas-reservar">Número de personas</label>
        <input id="campo-personas-reservar" type="number" min="1" inputmode="numeric">
      </div>
      <button class="btn btn-primario" id="btn-confirmar-reservar" style="width:100%;">Confirmar reserva</button>
    </div>

    <hr style="border:none; border-top:1px solid var(--borde-suave); margin:16px 0;">

    ${grupoUnion
      ? `<div class="fila-info"><span>Unida con</span><span>${grupoUnion.mesa_ids.filter(id => id !== mesa.id).map(id => "Mesa " + (mesaPorId(id)?.numero ?? "?")).join(", ")}</span></div>
         <button class="btn btn-fantasma" id="btn-separar" style="width:100%; margin-top:10px;">Separar esta mesa del grupo</button>`
      : (hayOtrasLibres
          ? `<button class="btn btn-fantasma" id="btn-iniciar-union" style="width:100%;">Unir con otra(s) mesa(s)</button>`
          : "")
    }

    <button class="btn btn-fantasma" id="btn-cerrar-sheet" style="width:100%; margin-top:14px;">Cerrar</button>
  `;
}

function cablearSheetLibre(mesa) {
  document.getElementById("btn-cerrar-sheet").addEventListener("click", cerrarSheet);

  document.getElementById("btn-ocupar").addEventListener("click", async () => {
    const nombre = document.getElementById("campo-nombre-ocupar").value.trim();
    const personas = parseInt(document.getElementById("campo-personas-ocupar").value, 10);
    if (!nombre || !personas || personas < 1) {
      mostrarToast("Falta el nombre o el número de personas");
      return;
    }
    const ok = await post(`/api/mesa/${mesa.id}/ocupar`, { cliente_nombre: nombre, num_personas: personas });
    if (ok) { cerrarSheet(); mostrarToast(`Mesa ${mesa.numero} ocupada`); }
  });

  document.getElementById("btn-reservar-toggle").addEventListener("click", () => {
    document.getElementById("bloque-reservar").style.display = "block";
  });

  document.getElementById("btn-confirmar-reservar").addEventListener("click", async () => {
    const nombre = document.getElementById("campo-nombre-reservar").value.trim();
    const personas = parseInt(document.getElementById("campo-personas-reservar").value, 10);
    if (!nombre || !personas || personas < 1) {
      mostrarToast("Falta el nombre o el número de personas");
      return;
    }
    const ok = await post(`/api/mesa/${mesa.id}/reservar`, { cliente_nombre: nombre, num_personas: personas });
    if (ok) { cerrarSheet(); mostrarToast(`Mesa ${mesa.numero} reservada`); }
  });

  const btnIniciarUnion = document.getElementById("btn-iniciar-union");
  if (btnIniciarUnion) {
    btnIniciarUnion.addEventListener("click", () => {
      iniciarSeleccionParaUnir(mesa);
      mostrarToast("Toca las demás mesas libres que se unen, luego confirma");
    });
  }

  const btnSeparar = document.getElementById("btn-separar");
  if (btnSeparar) {
    btnSeparar.addEventListener("click", async () => {
      const ok = await post("/api/mesas-unidas/separar", { mesa_id: mesa.id });
      if (ok) { cerrarSheet(); mostrarToast("Mesa separada del grupo"); }
    });
  }
}

/* ---- Mesa OCUPADA: liberar (con sugerencia), cambiar a balcón ---- */
function sheetMesaOcupada(mesa) {
  const minutos = minutosTranscurridosDe(mesa) != null ? `${minutosTranscurridosDe(mesa)} min` : "—";
  const esCandidata = esMesaCandidata(mesa.id);
  const balconesLibres = estado.mesas.filter(m => m.es_balcon && m.estado === "libre");

  return `
    <h2>Mesa ${mesa.numero}${mesa.es_balcon ? " · balcón" : ""}</h2>
    <div class="sheet-sub">Ocupada</div>

    <div class="fila-info"><span>Cliente</span><span>${escapeHtml(mesa.cliente_nombre || "—")}</span></div>
    <div class="fila-info"><span>Personas</span><span>${mesa.num_personas ?? "—"}</span></div>
    <div class="fila-info"><span>Mesero</span><span>${escapeHtml(mesa.mesero_nombre || "—")}</span></div>
    <div class="fila-info"><span>Tiempo</span><span>${minutos}</span></div>

    ${esCandidata && !mesa.es_balcon && balconesLibres.length > 0 ? `
      <div class="campo" style="margin-top:14px;">
        <label for="campo-cambiar-balcon">Cambiar a mesa de balcón libre</label>
        <select id="campo-cambiar-balcon">
          <option value="">Selecciona balcón…</option>
          ${balconesLibres.map(m => `<option value="${m.id}">Mesa ${m.numero}</option>`).join("")}
        </select>
      </div>
      <button class="btn btn-primario" id="btn-cambiar-balcon" style="width:100%;">Confirmar cambio a balcón</button>
    ` : ""}

    ${esCandidata && !mesa.es_balcon ? `<div class="sheet-sub" style="margin-top:8px;">En fila de candidatos a balcón</div>` : ""}

    <div class="acciones-sheet" style="margin-top:16px;">
      <button class="btn btn-peligro" id="btn-liberar">Liberar mesa</button>
      <button class="btn btn-fantasma" id="btn-cerrar-sheet">Cerrar</button>
    </div>
  `;
}

function cablearSheetOcupada(mesa) {
  document.getElementById("btn-cerrar-sheet").addEventListener("click", cerrarSheet);

  document.getElementById("btn-liberar").addEventListener("click", async () => {
    const resp = await postConRespuesta(`/api/mesa/${mesa.id}/liberar`, {});
    if (!resp) return;
    cerrarSheet();
    mostrarToast(`Mesa ${mesa.numero} liberada`);
    if (resp.sugerencia && resp.sugerencia.fuente) {
      mostrarBandaSugerenciaComoToastLargo(resp.sugerencia);
    }
  });

  const btnCambiar = document.getElementById("btn-cambiar-balcon");
  if (btnCambiar) {
    btnCambiar.addEventListener("click", async () => {
      const balconId = document.getElementById("campo-cambiar-balcon").value;
      if (!balconId) { mostrarToast("Selecciona una mesa de balcón"); return; }
      const ok = await post(`/api/mesa/${mesa.id}/cambiar-a-balcon`, { mesa_balcon_id: parseInt(balconId, 10) });
      if (ok) { cerrarSheet(); mostrarToast("Grupo cambiado a balcón"); }
    });
  }
}

/* Tras liberar, si hay alguien a quien ofrecerle la mesa, se lo
   decimos a la host de forma clara (no se sienta a nadie solo) */
function mostrarBandaSugerenciaComoToastLargo(sugerencia) {
  const datos = sugerencia.sugerencia;
  let texto;
  if (sugerencia.fuente === "candidato_balcon") {
    texto = `Ofrece el balcón a Mesa ${datos.mesa_numero} (${datos.cliente_nombre || "—"})`;
  } else {
    texto = `Ofrece la mesa a ${datos.nombre_grupo} (en espera)`;
  }
  mostrarToast(texto, 4500);
}

/* ---- Mesa RESERVADA: ocupar (llegó), cancelar reserva ---- */
function sheetMesaReservada(mesa) {
  return `
    <h2>Mesa ${mesa.numero}${mesa.es_balcon ? " · balcón" : ""}</h2>
    <div class="sheet-sub">Reservada</div>

    <div class="fila-info"><span>Cliente</span><span>${escapeHtml(mesa.cliente_nombre || "—")}</span></div>
    <div class="fila-info"><span>Personas</span><span>${mesa.num_personas ?? "—"}</span></div>

    <div class="acciones-sheet" style="margin-top:16px;">
      <button class="btn btn-exito" id="btn-llego">Llegó — sentar ahora</button>
      <button class="btn btn-fantasma" id="btn-cancelar-reserva">Cancelar reserva</button>
      <button class="btn btn-fantasma" id="btn-cerrar-sheet">Cerrar</button>
    </div>
  `;
}

function cablearSheetReservada(mesa) {
  document.getElementById("btn-cerrar-sheet").addEventListener("click", cerrarSheet);

  document.getElementById("btn-cancelar-reserva").addEventListener("click", async () => {
    const ok = await post(`/api/mesa/${mesa.id}/cancelar-reserva`);
    if (ok) { cerrarSheet(); mostrarToast(`Reserva de mesa ${mesa.numero} cancelada`); }
  });

  document.getElementById("btn-llego").addEventListener("click", async () => {
    const ok = await post(`/api/mesa/${mesa.id}/confirmar-llegada`, {});
    if (ok) { cerrarSheet(); mostrarToast(`Mesa ${mesa.numero} ocupada`); }
  });
}

/* ============================================================
   HELPERS DE RED + TOAST
   ============================================================ */
async function post(url, body) {
  const resp = await postConRespuesta(url, body);
  return resp !== null;
}

async function postConRespuesta(url, body) {
  try {
    const resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    const data = await resp.json();
    if (!resp.ok) {
      mostrarToast(data.error || "Ocurrió un error", 4000);
      return null;
    }
    return data;
  } catch (e) {
    mostrarToast("Sin conexión con el servidor");
    return null;
  }
}

let toastTimeout = null;
function mostrarToast(mensaje, duracionMs) {
  const toast = document.getElementById("toast");
  toast.textContent = mensaje;
  toast.classList.add("visible");
  clearTimeout(toastTimeout);
  toastTimeout = setTimeout(() => toast.classList.remove("visible"), duracionMs || 2600);
}

document.querySelectorAll(".tab").forEach(tab => {
  tab.addEventListener("click", () => activarTab(tab.dataset.tab));
});

cargaInicial();

/* Refresca el croquis (y el sheet de mesa si está abierto) cada 30s,
   SOLO para que los contadores de "minutos transcurridos" y la
   alerta de tiempo excedido avancen en vivo, sin esperar a que algo
   más cambie en el turno. No pide nada al servidor — usa los mismos
   datos ya cargados en `estado`, solo recalcula el tiempo con
   minutosTranscurridosDe() contra la hora actual del navegador. */
setInterval(() => {
  renderCroquis();
  if (mesaSeleccionada !== null) {
    const mesaFresca = estado.mesas.find(m => m.id === mesaSeleccionada);
    if (mesaFresca) renderSheetMesa(mesaFresca);
  }
}, 30000);
