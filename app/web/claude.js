/* Claude Actions: el orquestador reparte cada mensaje y Claude lo hace. Solo dibuja lo que le da Python. */
"use strict";

const Flujo = (() => {
  const CATEGORIAS = ["Leer", "Buscar", "Escribir", "Comandos", "Internet", "Pantalla", "Agentes", "Otros"];
  const ESTADOS = {
    "trabajando": "Trabajando", "pensando": "Pensando", "esperando": "Esperando a un agente", "reposo": "En reposo",
    "sin registros": "Sin actividad en este proyecto",
  };
  const AZUL = [61, 155, 255], VERDE = [22, 199, 132], ROJO = [234, 57, 67], AGENTE = [154, 134, 255], HIELO = [170, 222, 255], AMBAR = [245, 176, 65];
  const MAX_AGENTES = 3, MAX_PULSOS = 40, DURACION = 0.95;
  const $ = id => document.getElementById(id);
  const zona = $("flujo"), cables = $("cables"), ritmo = $("ritmo"), lista = $("acciones");
  const nodos = {}, filas = new Map(), pulsos = [], destellos = {}, grupos = {};
  let datos = null, filtro = null, recibido = 0;

  // NODOS

  function crear(id, clase, x, y, icono, etiqueta = "div") {
    const nodo = document.createElement(etiqueta), svg = icono2svg(icono);
    nodo.className = `nodo ${clase}`;
    Object.assign(nodo.style, { left: `${x * 100}%`, top: `${y * 100}%` });
    zona.append(nodo);
    return nodos[id] = { nodo, x, y, svg };
  }
  function icono2svg(nombre) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"), uso = document.createElementNS("http://www.w3.org/2000/svg", "use");
    svg.setAttribute("viewBox", "0 0 24 24"); uso.setAttribute("href", `#i-${nombre}`); svg.append(uso);
    return svg;
  }
  function caja(id, clase, x, y, icono, titulo) {
    const creado = crear(id, `caja ${clase}`, x, y, icono), cuerpo = document.createElement("div");
    creado.titulo = document.createElement("b"); creado.texto = document.createElement("small");
    creado.titulo.textContent = titulo;
    cuerpo.append(creado.titulo, creado.texto); creado.nodo.append(creado.svg, cuerpo);
    return creado;
  }
  function util(id, x, y, nombre) {
    const creado = crear(id, "util", x, y, id, "button"), disco = document.createElement("div"), texto = document.createElement("span");
    disco.className = "disco"; disco.append(creado.svg);
    creado.cuenta = document.createElement("em");
    texto.append(nombre, creado.cuenta); creado.nodo.append(disco, texto);
    creado.disco = disco;
    return creado;
  }
  const poner = (elemento, texto) => { if (elemento.textContent !== texto) elemento.textContent = texto; };

  // Arriba, quién manda: tu mensaje llega al orquestador. En medio, quién trabaja. Abajo, con qué.
  const COLUMNA = [0.14, 0.475, 0.845], FILA = { manda: 0.15, trabaja: 0.465, util: 0.81 };
  caja("tu", "extremo", COLUMNA[0], FILA.manda, "tu", "Tu mensaje");
  caja("orquestador", "mando reparte", COLUMNA[1], FILA.manda, "orquestador", "Orquestador");
  caja("claude", "mando", COLUMNA[1], FILA.trabaja, "claude", "Claude");
  caja("respuesta", "extremo", COLUMNA[2], FILA.trabaja, "respuesta", "Respuesta");
  const reloj = document.createElement("time"), gasto = document.createElement("small"), cuando = document.createElement("small");
  gasto.className = cuando.className = "dato";
  nodos.claude.texto.after(gasto); nodos.claude.nodo.append(reloj); nodos.orquestador.texto.after(cuando);
  const notas = document.createElement("div"), pautas = document.createElement("ul"), rotulo = document.createElement("b");
  notas.className = "notas"; rotulo.textContent = "Lo que le pide a Claude"; notas.append(rotulo, pautas); zona.append(notas);
  for (const [id, titulo] of [["asignadas", "Asignadas a esta tarea"], ["reserva", "En reserva: solo si hacen falta"]]) {
    const grupo = grupos[id] = document.createElement("div");
    grupo.className = `grupo ${id}`; grupo.append(document.createElement("span")); grupo.firstChild.textContent = titulo;
    zona.prepend(grupo);  // Detrás de los cables.
  }
  CATEGORIAS.forEach((nombre, i) => {
    const creado = util(nombre, 0.08 + i * 0.12, FILA.util, nombre);
    creado.nodo.setAttribute("aria-pressed", "false");
    creado.nodo.title = `Ver solo «${nombre}» en la lista`;
    creado.nodo.addEventListener("click", () => filtrar(filtro === nombre ? null : nombre));
  });

  // CABLES

  // Centro de un lado de un nodo, en píxeles. `ajuste` desplaza el punto de salida.
  function puerto(id, lado, ajuste = 0) {
    const { nodo, disco, x, y } = nodos[id], caja = disco || nodo;
    const cx = x * zona.clientWidth, cy = y * zona.clientHeight - (disco ? (nodo.offsetHeight - disco.offsetHeight) / 2 : 0);
    const mx = caja.offsetWidth / 2, my = caja.offsetHeight / 2;
    return { derecha: [cx + mx, cy], izquierda: [cx - mx, cy], arriba: [cx + ajuste, cy - my], abajo: [cx + ajuste, cy + my] }[lado];
  }
  function curva(de, a) {
    const lados = nodos[a].agente ? ["izquierda", "derecha"] : de === "tu" || a === "respuesta" ? ["derecha", "izquierda"] : ["abajo", "arriba"];
    const [p, q] = [puerto(de, lados[0]), puerto(a, lados[1])];
    if (lados[0] !== "abajo") {
      const medio = (q[0] - p[0]) * 0.5;
      return [p, [p[0] + medio, p[1]], [q[0] - medio, q[1]], q];
    }
    const alto = (q[1] - p[1]) * 0.6;
    return [p, [p[0], p[1] + alto], [q[0], q[1] - alto], q];
  }
  const punto = ([a, b, c, d], t) => {
    const u = 1 - t;
    return [0, 1].map(i => u * u * u * a[i] + 3 * u * u * t * b[i] + 3 * u * t * t * c[i] + t * t * t * d[i]);
  };
  const color = (rgb, alfa) => `rgba(${rgb.join(",")},${alfa})`;

  function cable(ctx, de, a, rgb, activo, continuo, ahora) {
    const [p, b, c, q] = curva(de, a);
    ctx.beginPath(); ctx.moveTo(...p); ctx.bezierCurveTo(...b, ...c, ...q);
    if (activo) { ctx.setLineDash([]); ctx.strokeStyle = color(rgb, 0.16); ctx.lineWidth = 8; ctx.stroke(); }
    ctx.setLineDash(continuo ? [] : [7, 7]); ctx.lineDashOffset = activo ? -ahora * 46 : 0;
    ctx.strokeStyle = activo ? color(rgb, 0.95) : "rgba(120,185,255,0.22)"; ctx.lineWidth = activo ? 2 : 1.3;
    ctx.stroke(); ctx.setLineDash([]);
    if (activo) {  // Destellos que recorren el cable mientras dura la acción.
      for (let n = 0; n < 3; n++) {
        const t = (ahora * 0.42 + n / 3) % 1, [x, y] = punto([p, b, c, q], t), luz = Math.sin(t * Math.PI);
        ctx.fillStyle = color(rgb, 0.28 * luz); ctx.beginPath(); ctx.arc(x, y, 6, 0, 7); ctx.fill();
        ctx.fillStyle = `rgba(255,255,255,${0.9 * luz})`; ctx.beginPath(); ctx.arc(x, y, 1.9, 0, 7); ctx.fill();
      }
    }
    for (const [x, y] of [p, q]) {
      ctx.fillStyle = activo ? color(rgb, 1) : "#35507a";
      ctx.save(); ctx.translate(x, y); ctx.rotate(Math.PI / 4); ctx.fillRect(-3.4, -3.4, 6.8, 6.8); ctx.restore();
    }
  }

  function dibujar(ahora, dt) {
    if (document.body.dataset.vista !== "claude" || !datos) return;
    for (const nodo of Object.values(nodos)) {  // Las herramientas se cambian de grupo con cada encargo.
      if (nodo.meta === undefined || Math.abs(nodo.meta - nodo.x) < 0.0005) continue;
      nodo.x += (nodo.meta - nodo.x) * Math.min(1, dt * 5);
      nodo.nodo.style.left = `${nodo.x * 100}%`;
    }
    const ctx = Mercado.ajustar(cables), ancho = zona.clientWidth, alto = zona.clientHeight;
    ctx.fillStyle = "rgba(120,185,255,0.11)";  // La trama de puntos de un editor de flujos.
    const trama = Math.max(22, ancho / 48);
    for (let x = trama / 2; x < ancho; x += trama) for (let y = trama / 2; y < alto; y += trama) ctx.fillRect(x, y, 1.4, 1.4);

    const trabajando = !["reposo", "sin registros"].includes(datos.estado);
    cable(ctx, "tu", "orquestador", HIELO, trabajando, true, ahora);
    cable(ctx, "orquestador", "claude", HIELO, trabajando && !!datos.encargo, true, ahora);
    cable(ctx, "claude", "respuesta", VERDE, datos.estado === "reposo", true, ahora);
    const propias = new Set(datos.en_curso.filter(a => a.agente === "principal").map(a => a.categoria));
    if (datos.agentes.length) propias.add("Agentes");
    for (const nombre of CATEGORIAS) {  // Lo que está en reserva no tiene cable, salvo que se use.
      if (asignada(nombre) || propias.has(nombre)) cable(ctx, "claude", nombre, asignada(nombre) ? AZUL : AMBAR, propias.has(nombre), false, ahora);
    }
    for (const { id } of datos.agentes) if (nodos[id]) cable(ctx, "claude", id, AGENTE, true, true, ahora);
    for (const accion of datos.en_curso) if (nodos[accion.agente]?.agente) cable(ctx, accion.agente, accion.categoria, AGENTE, true, false, ahora);

    for (let i = pulsos.length - 1; i >= 0; i--) {
      const pulso = pulsos[i], avance = (ahora - (pulso.inicio ??= ahora + pulso.retraso)) / DURACION;
      if (avance > 1.25 || !nodos[pulso.de] || !nodos[pulso.a]) { pulsos.splice(i, 1); continue; }
      if (avance < 0) continue;
      const camino = curva(pulso.de, pulso.a);
      for (let n = 13; n >= 0; n--) {  // Un cometa: la cabeza blanca y la cola de su color.
        let t = avance - n * 0.019;
        if (t <= 0 || t >= 1) continue;
        t = t * t * (3 - 2 * t);
        const [x, y] = punto(camino, pulso.vuelve ? 1 - t : t), fuerza = 1 - n / 14;
        ctx.fillStyle = color(pulso.rgb, 0.2 * fuerza); ctx.beginPath(); ctx.arc(x, y, 9 * fuerza, 0, 7); ctx.fill();
        ctx.fillStyle = n ? color(pulso.rgb, 0.9 * fuerza) : "#fff"; ctx.beginPath(); ctx.arc(x, y, 3.6 * fuerza, 0, 7); ctx.fill();
      }
    }
    dibujarRitmo();
  }

  function dibujarRitmo() {
    const ctx = Mercado.ajustar(ritmo), ancho = ritmo.clientWidth, alto = ritmo.clientHeight;
    const letra = parseFloat(getComputedStyle(document.documentElement).fontSize) * 0.72, pie = letra * 1.5;
    const maximo = Math.max(4, ...datos.minutos.map(([usos]) => usos)), paso = ancho / datos.minutos.length;
    datos.minutos.forEach(([usos, fallos], i) => {
      const altura = usos / maximo * (alto - pie - letra * 0.4), x = i * paso + paso * 0.18, grosor = paso * 0.64;
      ctx.fillStyle = "rgba(120,185,255,0.13)"; ctx.fillRect(x, alto - pie - 2, grosor, 2);
      if (!usos) return;
      const tono = ctx.createLinearGradient(0, alto - pie - altura, 0, alto - pie);
      tono.addColorStop(0, "#aadeff"); tono.addColorStop(1, "rgba(61,155,255,0.35)");
      ctx.fillStyle = tono; ctx.beginPath(); ctx.roundRect(x, alto - pie - altura, grosor, altura, Math.min(4, grosor / 2)); ctx.fill();
      if (fallos) { ctx.fillStyle = "#ea3943"; ctx.fillRect(x, alto - pie - altura * fallos / usos, grosor, altura * fallos / usos); }
    });
    ctx.font = `${letra}px "Segoe UI"`; ctx.fillStyle = "#5b7392"; ctx.textBaseline = "bottom";
    ctx.textAlign = "left"; ctx.fillText("hace 30 min", 0, alto);
    ctx.textAlign = "right"; ctx.fillText("ahora", ancho, alto);
    poner($("ritmo-maximo"), `máx. ${Math.max(...datos.minutos.map(([usos]) => usos))}`);
  }

  // DATOS

  const numero = valor => valor >= 1e6 ? `${(valor / 1e6).toFixed(2).replace(".", ",")} M` : valor >= 1e4 ? `${Math.round(valor / 1e3)} mil` : valor.toLocaleString("es-ES");
  function duracion(segundos) {
    if (segundos < 10) return `${segundos.toFixed(1).replace(".", ",")} s`;
    if (segundos < 60) return `${Math.round(segundos)} s`;
    const minutos = Math.floor(segundos / 60);
    return minutos < 60 ? `${minutos} min ${Math.floor(segundos % 60)} s` : `${Math.floor(minutos / 60)} h ${minutos % 60} min`;
  }

  function filtrar(nombre) {
    filtro = nombre;
    for (const categoria of CATEGORIAS) nodos[categoria].nodo.setAttribute("aria-pressed", String(categoria === nombre));
    poner($("acciones-titulo"), nombre ? `Últimas: ${nombre}` : "Últimas acciones");
    $("quitar-filtro").hidden = !nombre;
    filas.clear(); lista.replaceChildren();
    if (datos) pintarLista(false);
  }

  function pintarLista(animar) {
    const visibles = datos.recientes.filter(accion => !filtro || accion.categoria === filtro), ids = new Set(visibles.map(a => a.id));
    for (const [id, fila] of filas) if (!ids.has(id)) { fila.li.remove(); filas.delete(id); }
    for (const accion of [...visibles].reverse()) {
      let fila = filas.get(accion.id);
      if (!fila) {
        const li = document.createElement("li"), texto = document.createElement("span"), tiempo = document.createElement("time"), extra = document.createElement("small");
        texto.textContent = accion.texto;
        const [suma, resta] = accion.lineas, nombre = datos.agentes.find(a => a.id === accion.agente)?.nombre;
        extra.textContent = [accion.agente !== "principal" && (nombre || "agente"), suma || resta ? `+${suma} −${resta} líneas` : ""].filter(Boolean).join(" · ");
        li.append(icono2svg(accion.categoria), texto, tiempo);
        if (extra.textContent) li.append(extra);
        li.classList.toggle("ajena", accion.agente !== "principal");
        li.classList.toggle("nueva", animar);
        lista.prepend(li);
        filas.set(accion.id, fila = { li, tiempo });
      }
      fila.li.dataset.estado = accion.estado;
      fila.segundos = accion.segundos; fila.viva = accion.estado === "en curso";
      poner(fila.tiempo, accion.estado === "sin final" ? "—" : duracion(accion.segundos));
    }
    if (!visibles.length && !lista.children.length) {
      const vacio = document.createElement("li"); vacio.className = "vacio"; vacio.style.display = "block";
      vacio.textContent = filtro ? "No hay acciones recientes de este tipo." : "Todavía no hay acciones.";
      lista.append(vacio);
    } else if (visibles.length) lista.querySelector(".vacio")?.remove();
  }

  const asignada = nombre => !datos.encargo || datos.encargo.usa.includes(nombre);

  // Cada herramienta, a su grupo: las de la tarea, grandes y con cable; las demás, apartadas.
  function repartir() {
    const dentro = CATEGORIAS.filter(asignada), fuera = CATEGORIAS.filter(nombre => !asignada(nombre));
    const MENOR = 0.84, HUECO = 0.35, MARGEN = 0.014, ancho = (1 - 2 * MARGEN) / (dentro.length + fuera.length * MENOR + (fuera.length ? HUECO : 0));
    const colocar = (nombres, x, paso, grupo) => {
      grupo.hidden = !nombres.length;
      Object.assign(grupo.style, { left: `${x * 100}%`, width: `${nombres.length * paso * 100}%` });
      nombres.forEach((nombre, i) => { nodos[nombre].meta = x + (i + 0.5) * paso; });
    };
    colocar(dentro, MARGEN, ancho, grupos.asignadas);
    colocar(fuera, MARGEN + (dentro.length + HUECO) * ancho, ancho * MENOR, grupos.reserva);
  }

  function pintarEncargo(anterior) {
    const encargo = datos.encargo, { nodo, texto } = nodos.orquestador;
    poner(texto, encargo ? encargo.tareas.join(" + ") : "Sin encargo en esta conversación");
    poner(cuando, encargo ? `${encargo.sigue ? "Sigue el encargo anterior" : "Encargo"} · ${new Date(encargo.momento).toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" })} · ${encargo.usa.length} de ${CATEGORIAS.length} herramientas`
      : "Empieza con tu próximo mensaje a Claude");
    poner(grupos.asignadas.firstChild, encargo ? "Asignadas a esta tarea" : "Herramientas");
    notas.hidden = !encargo;
    const escritas = [...pautas.children].map(li => li.textContent).join("\n");
    if (encargo && escritas !== encargo.guia.join("\n")) pautas.replaceChildren(...encargo.guia.map(linea => {
      const li = document.createElement("li"); li.textContent = linea; return li;
    }));
    repartir();
    const nuevo = encargo && anterior && anterior.encargo?.momento !== encargo.momento;
    if (!nuevo) return;
    nodo.classList.add("activo"); setTimeout(() => nodo.classList.remove("activo"), 2600);
    pulsar("tu", "orquestador", HIELO); pulsar("orquestador", "claude", HIELO, false, 0.8);
    encargo.usa.forEach((nombre, i) => pulsar("claude", nombre, AZUL, false, 1.6 + i * 0.08));
  }

  function pintarAgentes() {
    const activos = datos.agentes.slice(-MAX_AGENTES), ids = new Set(activos.map(a => a.id));
    for (const [id, nodo] of Object.entries(nodos)) if (nodo.agente && !ids.has(id)) { nodo.nodo.remove(); delete nodos[id]; }
    activos.forEach((agente, i) => {
      const nodo = nodos[agente.id] || Object.assign(caja(agente.id, "agente", COLUMNA[0], FILA.trabaja, "Agentes", agente.nombre), { agente: true });
      nodo.y = FILA.trabaja + (i - (activos.length - 1) / 2) * 0.135;
      nodo.nodo.style.top = `${nodo.y * 100}%`;
      poner(nodo.texto, agente.accion || agente.tarea);
      nodo.nodo.title = `${agente.tarea} · ${agente.acciones} acciones`;
    });
  }

  function destello(categoria, mal) {
    const { nodo } = nodos[categoria];
    nodo.classList.remove("bien", "mal"); nodo.classList.add(mal ? "mal" : "bien");
    clearTimeout(destellos[categoria]);
    destellos[categoria] = setTimeout(() => nodo.classList.remove("bien", "mal"), 900);
  }

  function pulsar(de, a, rgb, vuelve = false, retraso = 0) {
    if (pulsos.length < MAX_PULSOS) pulsos.push({ de, a, rgb, vuelve, retraso });
  }

  function recibir(nuevos) {
    const anterior = datos, antes = datos?.estado;
    datos = nuevos; recibido = performance.now();
    const activo = !["reposo", "sin registros"].includes(datos.estado);
    $("aviso-claude").classList.toggle("activo", activo);
    $("claude-estado").classList.toggle("activa", activo);
    poner($("claude-estado").lastElementChild, ESTADOS[datos.estado]);

    const claude = nodos.claude;
    claude.nodo.classList.toggle("activo", activo); claude.nodo.classList.toggle("pensando", datos.estado === "pensando");
    poner(claude.texto, datos.accion?.texto || (datos.estado === "pensando" ? "Pensando el siguiente paso" : ESTADOS[datos.estado]));
    claude.nodo.title = claude.texto.textContent;
    poner(nodos.tu.texto, datos.turno ? (activo ? "En marcha" : "Atendido") : "Ninguno todavía");
    nodos.respuesta.nodo.classList.toggle("entregada", datos.estado === "reposo");
    poner(nodos.respuesta.texto, datos.estado === "reposo" ? "Entregada" : activo ? "En preparación" : "—");
    poner(gasto, [datos.modelo.replace(/^claude-/, ""), datos.contexto && `${numero(datos.contexto)} tokens de contexto`].filter(Boolean).join(" · "));
    pintarEncargo(anterior);

    const ocupadas = new Map(datos.en_curso.map(accion => [accion.categoria, accion.agente]));
    if (datos.agentes.length && !ocupadas.has("Agentes")) ocupadas.set("Agentes", "agente");
    for (const { nombre, usos } of datos.categorias) {
      const { nodo, cuenta } = nodos[nombre], encargo = datos.encargo, suya = asignada(nombre), veces = encargo ? encargo.usos[nombre] || 0 : usos;
      nodo.classList.toggle("apartada", !suya); nodo.classList.toggle("fuera", !suya && veces > 0);
      nodo.classList.toggle("usado", suya && (!!encargo || usos > 0)); nodo.classList.toggle("activo", ocupadas.has(nombre));
      nodo.classList.toggle("ajeno", ocupadas.has(nombre) && ocupadas.get(nombre) !== "principal");
      poner(cuenta, !suya ? (veces ? `${numero(veces)} sin asignar` : "sin usar") : veces ? numero(veces) : encargo ? "lista" : "sin uso");
    }
    pintarAgentes(); pintarLista(antes !== undefined);

    if (antes && antes !== datos.estado) {
      if (!["reposo", "sin registros"].includes(antes) && datos.estado === "reposo") pulsar("claude", "respuesta", VERDE);
    }
    datos.novedades.forEach(({ fase, agente, categoria, error }, i) => {
      const origen = nodos[agente]?.agente ? agente : "claude", fin = fase === "fin";
      pulsar(origen, categoria, fin ? (error ? ROJO : VERDE) : origen !== "claude" ? AGENTE : asignada(categoria) ? AZUL : AMBAR, fin, i * 0.12);
      if (fin) destello(categoria, error);
    });

    const actual = datos.plan.findIndex(paso => paso.estado === "in_progress");
    const hechos = datos.plan.filter(paso => paso.estado === "completed").length;
    poner($("plan-titulo"), datos.plan.length ? `Lista de tareas · ${hechos} de ${datos.plan.length}` : "Lista de tareas");
    poner($("plan-texto"), actual >= 0 ? datos.plan[actual].texto : datos.plan.length ? (hechos === datos.plan.length ? "Todo terminado." : "Ningún paso en marcha.") : "Claude no ha escrito ninguna lista en esta conversación.");
    const pasos = $("plan-pasos");
    while (pasos.children.length > datos.plan.length) pasos.lastChild.remove();
    datos.plan.forEach((paso, i) => {
      const barra = pasos.children[i] || pasos.appendChild(document.createElement("i"));
      barra.className = paso.estado; barra.title = `${i + 1}. ${paso.texto}`;
    });
    poner($("c-encargo"), datos.encargo ? `${numero(datos.encargo.dentro)} de ${numero(datos.encargo.dentro + datos.encargo.fuera)}` : "—");
    poner($("c-acciones"), numero(datos.totales.acciones)); poner($("c-errores"), numero(datos.totales.errores)); poner($("c-tokens"), numero(datos.totales.tokens));
  }

  // Los relojes avanzan entre consulta y consulta.
  function relojes() {
    if (!datos || Mercado.pausado || document.body.dataset.vista !== "claude") return;
    const extra = (performance.now() - recibido) / 1000, activo = !["reposo", "sin registros"].includes(datos.estado);
    for (const fila of filas.values()) if (fila.viva) poner(fila.tiempo, duracion(fila.segundos + extra));
    poner(reloj, datos.accion ? duracion(datos.accion.segundos + extra) : "");
    poner($("claude-turno"), datos.turno ? `${activo ? "Este turno" : "Último turno"}: ${duracion(datos.turno.segundos + (activo ? extra : 0))} · ${datos.turno.acciones} ${datos.turno.acciones === 1 ? "acción" : "acciones"}` : "");
  }
  setInterval(relojes, 100);
  $("quitar-filtro").addEventListener("click", () => filtrar(null));
  Mercado.cadaCuadro(dibujar);
  return { recibir, duracion };
})();
