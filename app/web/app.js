/* Pestañas, Inicio, Registro y conversación con Python. Los textos externos entran siempre como
   texto (textContent): un mensaje del registro nunca puede ejecutarse. */
"use strict";

(() => {
  const $ = id => document.getElementById(id), cuerpo = document.body;
  const NOMBRES = {
    encendido: "Encendido", conectado: "Conectado con Discord", desconectado: "Sin conexión con Discord", apagado: "Apagado",
    forzado: "Apagado a la fuerza", fallo: "Se cerró por un fallo", cierre: "Se cerró sin avisar",
  };
  const CORTOS = {
    encendido: "Encendido", conectado: "Conectado", desconectado: "Sin conexión", apagado: "Apagado", forzado: "Apagado",
    fallo: "Fallo", cierre: "Cierre sin avisar",
  };
  const ACCIONES = { encender: "Encender", apagar: "Apagar" };
  const poner = (elemento, texto) => { if (elemento.textContent !== texto) elemento.textContent = texto; };
  const api = () => window.pywebview.api;
  let inicio = null, huella = "", nivel = "", mensajes = [], encendidos = [];

  const hora = fecha => fecha.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
  function dia(fecha) {
    const hoy = new Date(), ayer = new Date(); ayer.setDate(hoy.getDate() - 1);
    if (fecha.toDateString() === hoy.toDateString()) return "Hoy";
    if (fecha.toDateString() === ayer.toDateString()) return "Ayer";
    return fecha.toLocaleDateString("es-ES", { day: "numeric", month: "long", year: fecha.getFullYear() === hoy.getFullYear() ? undefined : "numeric" });
  }
  function tiempo(segundos, exacto) {
    const s = Math.max(0, Math.floor(segundos)), d = Math.floor(s / 86400), h = Math.floor(s / 3600) % 24, m = Math.floor(s / 60) % 60;
    if (exacto) return `${d ? `${d} d ` : ""}${[h, m, s % 60].map(n => String(n).padStart(2, "0")).join(":")}`;
    return d ? `${d} d ${h} h` : h ? `${h} h ${m} min` : m ? `${m} min` : `${s} s`;
  }

  // PESTAÑAS

  function ir(vista) {
    cuerpo.dataset.vista = vista;
    for (const seccion of document.querySelectorAll(".vista")) seccion.hidden = seccion.id !== vista;
    for (const boton of document.querySelectorAll("[data-ir]")) boton.dataset.ir === vista ? boton.setAttribute("aria-current", "page") : boton.removeAttribute("aria-current");
    consultar();
  }
  for (const boton of document.querySelectorAll("[data-ir]")) boton.addEventListener("click", () => ir(boton.dataset.ir));
  addEventListener("keydown", evento => {
    const vista = evento.ctrlKey && { 1: "inicio", 2: "claude", 3: "registro" }[evento.key];
    if (vista) { evento.preventDefault(); ir(vista); }
  });

  // INICIO

  function pintarInicio(datos) {
    inicio = datos;
    cuerpo.dataset.bot = datos.estado;
    Mercado.brillo({ encendido: 1, apagado: 0.22, fallo: 0.22 }[datos.estado] ?? 0.6);
    poner($("version"), `${datos.version} · en desarrollo`);
    poner($("bot-titulo"), datos.titulo); poner($("bot-detalle"), datos.detalle); poner($("bot-cuenta"), datos.usuario || "—");
    const boton = $("interruptor");
    boton.disabled = !datos.accion;
    if (datos.accion) { boton.dataset.accion = datos.accion; poner(boton.lastElementChild, datos.estado === "fallo" ? "Reintentar" : ACCIONES[datos.accion]); }
  }
  $("interruptor").addEventListener("click", async () => {
    $("interruptor").disabled = true;
    await intentar(async () => pintarInicio(await api().pulsar($("interruptor").dataset.accion)), "No se ha podido cambiar el estado del bot.");
  });
  setInterval(() => {
    const desde = inicio?.desde && new Date(inicio.desde);
    poner($("bot-tiempo"), desde ? tiempo((Date.now() - desde) / 1000, true) : "—");
  }, 250);

  // Las cifras van como en los informes de Discord: coma decimal y el signo menos de verdad.
  const numero = (valor, minimo, maximo, signo = "auto") => valor.toLocaleString("es-ES", {
    minimumFractionDigits: minimo, maximumFractionDigits: maximo, signDisplay: signo,
  }).replace("-", "−");
  const fecha = iso => iso.split("-").reverse().join("/");
  function pintarFondo(fondo) {
    const diaria = fondo?.diaria, cambio = diaria ? Math.round(diaria.variacion * 100) : 0;
    $("fondo").dataset.signo = cambio > 0 ? "sube" : cambio < 0 ? "baja" : "";
    poner($("fondo-valor"), fondo ? `${numero(fondo.valor, 2, 4)} €` : "—");
    poner($("fondo-cambio"), diaria ? `${numero(diaria.variacion, 2, 2, "exceptZero")} % desde el ${fecha(diaria.fecha_base).slice(0, 5)}` : "");
    poner($("fondo-fecha"), fondo ? `Valor del ${fecha(fondo.fecha)} · Fuente: ${fondo.fuente}` : "No hay ningún valor guardado que se pueda leer.");
    const aviso = fondo ? fondo.aviso : "Se guarda al usar !act en Discord.";
    $("fondo-aviso").hidden = !aviso; poner($("fondo-aviso"), aviso);
  }
  function pintarBolsas(bolsas) {
    const hoy = new Date(), manana = new Date(); manana.setDate(hoy.getDate() + 1);
    $("bolsas").replaceChildren(...bolsas.map(({ nombre, abierta, hasta }) => {
      const li = document.createElement("li"), punto = document.createElement("i"), titulo = document.createElement("b");
      const estado = document.createElement("span"), cambia = document.createElement("small"), cuando = new Date(hasta);
      const que = cuando.toDateString() === hoy.toDateString() ? "hoy" : cuando.toDateString() === manana.toDateString() ? "mañana"
        : cuando.toLocaleDateString("es-ES", { weekday: "short", day: "numeric", month: "short" }).replace(",", "");
      li.dataset.abierta = abierta; punto.className = "punto"; titulo.textContent = nombre;
      estado.textContent = abierta ? "Abierta" : "Cerrada"; cambia.textContent = `${abierta ? "Cierra" : "Abre"} ${que}, ${hora(cuando)}`;
      li.append(punto, titulo, estado, cambia);
      return li;
    }));
  }

  // REGISTRO

  function pintarEncendidos() {
    $("encendidos").replaceChildren(...encendidos.map(({ inicio: empieza, fin, final, eventos }, i) => {
      const li = document.createElement("li"), titulo = document.createElement("b"), dura = document.createElement("span");
      const desde = new Date(empieza), sigue = !final && i === 0;
      li.dataset.final = sigue ? "ahora" : final || "cierre";
      titulo.append(`${dia(desde)}, ${hora(desde)}`, dura);
      dura.textContent = sigue ? "En marcha" : fin ? tiempo((new Date(fin) - desde) / 1000) : "Duración desconocida";
      li.append(titulo, ...eventos.map(evento => {
        const p = document.createElement("p"), cuando = document.createElement("time"), que = document.createElement("span");
        cuando.textContent = evento.evento === "cierre" ? "—" : hora(new Date(evento.momento));
        que.textContent = [NOMBRES[evento.evento] || evento.evento, evento.detalle].filter(Boolean).join(" · ");
        p.append(cuando, que);
        return p;
      }));
      return li;
    }));
    if (!encendidos.length) vacio($("encendidos"), "El historial empieza con el próximo encendido.");
  }
  function vacio(lista, texto) {
    const p = document.createElement("p"); p.className = "vacio"; p.textContent = texto; lista.replaceChildren(p);
  }
  function pintarLineas() {
    const lista = $("lineas"), busca = $("buscar").value.trim().toLocaleLowerCase("es"), alFinal = lista.scrollHeight - lista.scrollTop - lista.clientHeight < 40;
    const graves = ["ERROR", "CRITICAL"], tecnico = nivel === "tecnico", escrito = m => tecnico ? m.texto : m.claro;
    const sirve = {
      "": m => !m.tecnico, tecnico: () => true, WARNING: m => m.nivel === "WARNING" || graves.includes(m.nivel), ERROR: m => graves.includes(m.nivel),
    }[nivel];
    const visibles = mensajes.filter(m => sirve(m) && (!busca || escrito(m).toLocaleLowerCase("es").includes(busca)));
    lista.replaceChildren(...visibles.map(mensaje => {
      const li = document.createElement("li"), cuando = document.createElement("time"), texto = document.createElement("span");
      li.dataset.nivel = mensaje.nivel; cuando.textContent = mensaje.hora; texto.textContent = escrito(mensaje);
      li.append(cuando, texto);
      return li;
    }));
    if (!visibles.length) vacio(lista, mensajes.length ? (busca && !tecnico ? "Ningún mensaje coincide. Prueba en «Técnico»." : "Ningún mensaje de este tipo.") : "Aparece al encender el bot desde esta aplicación. Si lo enciendes en la terminal, el detalle se ve allí.");
    if (alFinal) lista.scrollTop = lista.scrollHeight;
  }
  async function registro() {
    const datos = await api().registro(huella);
    if (!datos) return;  // Nada nuevo desde la última vez.
    huella = datos.huella;
    const ultimo = datos.encendidos[0]?.eventos.at(-1);
    poner($("bot-cambio"), !ultimo ? "—" : ultimo.evento === "cierre" ? CORTOS.cierre
      : `${CORTOS[ultimo.evento] || ultimo.evento} · ${dia(new Date(ultimo.momento)).toLowerCase()}, ${hora(new Date(ultimo.momento))}`);
    ({ encendidos, detalle: mensajes } = datos);
    poner($("registro-resumen"), datos.total ? `${datos.total} ${datos.total === 1 ? "encendido anotado" : "encendidos anotados"}` : "");
    pintarEncendidos(); pintarLineas();
  }
  $("buscar").addEventListener("input", pintarLineas);
  for (const boton of $("niveles").children) boton.addEventListener("click", () => {
    nivel = boton.dataset.nivel;
    for (const otro of $("niveles").children) otro.setAttribute("aria-pressed", String(otro === boton));
    pintarLineas();
  });

  // VENTANA

  // Mover y el doble clic en la cabecera los hace Windows, gracias a `app-region` en el estilo.
  for (const [boton, accion] of [["minimizar", "minimizar"], ["maximizar", "maximizar"], ["cerrar", "cerrar"]]) {
    $(boton).addEventListener("click", () => api()[accion]());
  }
  addEventListener("keydown", async evento => {
    if (evento.key === "F11" || (evento.key === "Escape" && cuerpo.dataset.modo === "completa")) {
      evento.preventDefault();
      if (!evento.repeat) api().pantalla_completa();
    }
  });
  for (const borde of $("bordes").children) borde.addEventListener("pointerdown", evento => { if (!evento.button) api().estirar(borde.dataset.zona); });
  let cambio;
  async function verModo() {
    if (!window.pywebview?.api) return;
    const modo = cuerpo.dataset.modo = await api().modo();
    $("maximizar").title = { maximizada: "Restaurar", completa: "Salir de pantalla completa" }[modo] || "Maximizar";
    $("maximizar").setAttribute("aria-label", $("maximizar").title);
  }
  addEventListener("resize", () => { clearTimeout(cambio); cambio = setTimeout(verModo, 120); });

  // CONSULTAS: solo lee archivos de este equipo. Más despacio si no se está mirando.

  // Un fallo en una parte se muestra y no detiene las demás. Sin respuesta, no se espera para siempre.
  const avisos = new Set();
  async function intentar(tarea, aviso) {
    let reloj;
    const limite = new Promise((_, rechazar) => { reloj = setTimeout(rechazar, 15000, new Error("sin respuesta")); });
    try { await Promise.race([tarea(), limite]); avisos.delete(aviso); } catch { avisos.add(aviso); } finally { clearTimeout(reloj); }
    $("aviso").hidden = !avisos.size;
    poner($("aviso"), [...avisos].join(" "));
  }
  let ocupado = false;
  async function consultar() {
    if (ocupado || !window.pywebview?.api) return;
    ocupado = true;
    try {
      await intentar(async () => pintarInicio(await api().inicio()), "No se puede leer el estado del bot.");
      if (cuerpo.dataset.vista !== "claude") await intentar(registro, "No se puede leer el registro.");
      await intentar(async () => Flujo.recibir(await api().claude()), "No se puede leer la actividad de Claude.");
    } finally { ocupado = false; }
  }
  // Aparte de las demás: la primera vez, el horario de las bolsas tarda un par de segundos en cargarse.
  let mirando = false;
  async function consultarMercado() {
    if (mirando || !window.pywebview?.api) return;
    mirando = true;
    try {
      await intentar(async () => pintarFondo(await api().fondo()), "No se puede leer el valor del fondo.");
      await intentar(async () => pintarBolsas(await api().bolsas()), "No se puede consultar el horario de las bolsas.");
    } finally { mirando = false; }
  }
  let turno = 0;
  setInterval(() => {
    turno++;
    const parada = document.hidden || Mercado.pausado, cada = parada ? 20 : cuerpo.dataset.vista === "claude" ? 1 : 3;
    if (turno % cada === 0) consultar();
    if (turno % (parada ? 50 : 12) === 0) consultarMercado();
  }, 400);
  const empezar = () => { verModo(); consultar(); consultarMercado(); };
  window.pywebview?.api ? empezar() : addEventListener("pywebviewready", empezar);
})();
