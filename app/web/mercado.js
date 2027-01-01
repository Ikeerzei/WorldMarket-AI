/* Fondo de la aplicación: un mercado de velas con su red y, en Inicio, un globo con las grandes
   plazas financieras. Es decorativo: los movimientos son aleatorios y no muestran precios reales. */
"use strict";

const Mercado = (() => {
  const AZUL = "70,160,255", HIELO = "170,222,255", SUBE = "22,199,132", BAJA = "234,57,67";
  const fondo = document.getElementById("mercado"), esfera = document.getElementById("globo");
  const reducido = matchMedia("(prefers-reduced-motion: reduce)");
  let vida = 0.25, objetivo = 0.25;  // Brillo del conjunto: sube cuando el bot está encendido.

  // El lienzo usa los píxeles reales de la pantalla: así es nítido en 4K o con escala de Windows.
  function ajustar(lienzo) {
    const escala = devicePixelRatio || 1;
    const ancho = Math.round(lienzo.clientWidth * escala), alto = Math.round(lienzo.clientHeight * escala);
    if (lienzo.width !== ancho || lienzo.height !== alto) { lienzo.width = ancho; lienzo.height = alto; }
    const ctx = lienzo.getContext("2d");
    ctx.setTransform(escala, 0, 0, escala, 0, 0);
    ctx.clearRect(0, 0, lienzo.clientWidth, lienzo.clientHeight);
    return ctx;
  }

  // VELAS

  const velas = [];
  let precio = 0, impulso = 0, recorrido = 0, centro = 0, altura = 0;
  function nuevaVela() {
    impulso = impulso * 0.55 + (Math.random() - 0.5) * 0.62 - precio * 0.02;
    const abre = precio;
    precio += impulso;
    return {
      abre, cierra: precio, volumen: 0.25 + Math.abs(impulso) * 1.5 + Math.random() * 0.35,
      alta: Math.max(abre, precio) + Math.random() * 0.22, baja: Math.min(abre, precio) - Math.random() * 0.22,
    };
  }

  function pintarVelas(ancho, alto, ahora, dt) {
    const ctx = ajustar(fondo), paso = Math.max(20, ancho / 62);
    const cuantas = Math.ceil(ancho / paso) + 3;
    recorrido += dt * paso * 0.32;
    while (recorrido > paso) { recorrido -= paso; velas.push(nuevaVela()); }
    while (velas.length < cuantas) velas.push(nuevaVela());
    velas.splice(0, velas.length - cuantas);

    // Cuadrícula de un gráfico de mercado.
    ctx.lineWidth = 1;
    for (let y = alto * 0.12; y < alto; y += alto * 0.11) {
      ctx.strokeStyle = `rgba(${AZUL},0.055)`;
      ctx.beginPath(); ctx.moveTo(0, Math.round(y) + 0.5); ctx.lineTo(ancho, Math.round(y) + 0.5); ctx.stroke();
    }
    for (let i = 0; i < cuantas; i += 6) {
      const x = Math.round(i * paso - recorrido) + 0.5;
      ctx.strokeStyle = `rgba(${AZUL},0.04)`;
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, alto); ctx.stroke();
    }

    // Como en un gráfico real, la escala se adapta a lo que se ve: las velas nunca se salen.
    const techo = Math.max(...velas.map(vela => vela.alta)), suelo = Math.min(...velas.map(vela => vela.baja));
    const suave = altura ? Math.min(1, dt * 1.5) : 1;
    centro += ((techo + suelo) / 2 - centro) * suave; altura += (Math.max(1.5, techo - suelo) - altura) * suave;
    const medio = alto * 0.53, zona = alto * 0.5 / altura;
    const y = valor => medio - (valor - centro) * zona, x = i => i * paso - recorrido - paso;
    const brillo = 0.45 + 0.55 * vida;

    // Sombra azul bajo la media, como el relleno de un gráfico de área.
    const media = velas.map((_, i) => {
      const tramo = velas.slice(Math.max(0, i - 6), i + 1);
      return tramo.reduce((suma, vela) => suma + vela.cierra, 0) / tramo.length;
    });
    const trazar = () => {  // Curva que pasa por los puntos medios: sin quiebros.
      ctx.beginPath(); ctx.moveTo(x(0), y(media[0]));
      for (let i = 1; i < media.length - 1; i++) {
        ctx.quadraticCurveTo(x(i), y(media[i]), (x(i) + x(i + 1)) / 2, (y(media[i]) + y(media[i + 1])) / 2);
      }
      ctx.lineTo(x(cuantas - 1), y(media.at(-1)));
    };
    trazar();
    ctx.lineTo(x(cuantas - 1), alto); ctx.lineTo(x(0), alto); ctx.closePath();
    const relleno = ctx.createLinearGradient(0, medio - alto * 0.2, 0, alto);
    relleno.addColorStop(0, `rgba(${AZUL},${0.11 * brillo})`); relleno.addColorStop(1, `rgba(${AZUL},0)`);
    ctx.fillStyle = relleno; ctx.fill();

    velas.forEach((vela, i) => {
      const sube = vela.cierra >= vela.abre, color = sube ? SUBE : BAJA, cx = x(i);
      const borde = Math.min(1, cx / (ancho * 0.12), (ancho - cx) / (ancho * 0.12));
      if (borde <= 0) return;
      const alfa = borde * brillo, arriba = y(Math.max(vela.abre, vela.cierra));
      const cuerpo = Math.max(2, Math.abs(y(vela.abre) - y(vela.cierra))), grosor = paso * 0.5;
      ctx.fillStyle = `rgba(${color},${0.09 * alfa})`;
      ctx.fillRect(cx - grosor, arriba - 5, grosor * 2, cuerpo + 10);
      ctx.fillStyle = `rgba(${color},${0.55 * alfa})`;
      ctx.fillRect(cx - 0.75, y(vela.alta), 1.5, y(vela.baja) - y(vela.alta));
      ctx.fillStyle = `rgba(${color},${0.8 * alfa})`;
      ctx.fillRect(cx - grosor / 2, arriba, grosor, cuerpo);
      const volumen = Math.min(1, vela.volumen) * alto * 0.13;
      const barra = ctx.createLinearGradient(0, alto - volumen, 0, alto);
      barra.addColorStop(0, `rgba(${color},${0.42 * alfa})`); barra.addColorStop(1, `rgba(${color},${0.06 * alfa})`);
      ctx.fillStyle = barra; ctx.fillRect(cx - grosor / 2, alto - volumen, grosor, volumen);
      ctx.fillStyle = `rgba(255,255,255,${0.16 * alfa})`;
      ctx.fillRect(cx - grosor / 2, arriba, grosor, 1);
    });

    trazar();
    ctx.strokeStyle = `rgba(${AZUL},${0.18 * brillo})`; ctx.lineWidth = 7; ctx.stroke();
    ctx.strokeStyle = `rgba(${HIELO},${0.8 * brillo})`; ctx.lineWidth = 1.6; ctx.stroke();

    // La red: nodos que flotan sobre el gráfico y se unen con los cierres cercanos.
    const nodos = [];
    for (let i = 2; i < cuantas; i += 4) nodos.push([x(i), y(velas[i].alta) - alto * (0.07 + 0.05 * Math.sin(i * 1.7 + ahora * 0.35))]);
    for (let i = 0; i < 16; i++) {
      nodos.push([
        ancho * ((i * 0.618 + 0.05) % 1) + Math.sin(ahora * 0.16 + i * 2.1) * 26,
        alto * (0.1 + 0.28 * ((i * 0.381) % 1)) + Math.cos(ahora * 0.2 + i) * 18,
      ]);
    }
    const alcance = ancho * 0.13;
    ctx.lineWidth = 1;
    for (let a = 0; a < nodos.length; a++) for (let b = a + 1; b < nodos.length; b++) {
      const distancia = Math.hypot(nodos[a][0] - nodos[b][0], nodos[a][1] - nodos[b][1]);
      if (distancia > alcance) continue;
      ctx.strokeStyle = `rgba(${AZUL},${0.24 * (1 - distancia / alcance) * brillo})`;
      ctx.beginPath(); ctx.moveTo(...nodos[a]); ctx.lineTo(...nodos[b]); ctx.stroke();
    }
    nodos.forEach(([nx, ny], i) => {
      const pulso = 0.5 + 0.5 * Math.sin(ahora * 1.4 + i * 1.3);
      ctx.fillStyle = `rgba(${AZUL},${0.14 * pulso * brillo})`;
      ctx.beginPath(); ctx.arc(nx, ny, 6, 0, 7); ctx.fill();
      ctx.fillStyle = `rgba(${HIELO},${(0.35 + 0.45 * pulso) * brillo})`;
      ctx.beginPath(); ctx.arc(nx, ny, 1.6, 0, 7); ctx.fill();
    });
  }

  // GLOBO

  // Contornos muy simplificados [longitud, latitud]: solo deciden qué puntos del globo son tierra.
  const TIERRAS = [
    [-168,66,-156,71,-128,70,-110,68,-95,72,-82,73,-78,62,-94,59,-88,56,-80,52,-78,58,-70,61,-64,59,-56,52,-66,49,-64,45,-70,42,-74,40,-76,35,-81,31,-80,25,-83,30,-90,29,-97,27,-97,21,-91,18,-87,21,-88,16,-83,14,-83,10,-78,8,-82,8,-92,14,-105,20,-112,30,-117,33,-124,40,-124,48,-135,57,-150,60,-162,56,-158,59,-165,61],
    [-55,60,-43,60,-22,70,-18,80,-35,83,-60,81,-70,77,-54,70],
    [-78,8,-72,12,-62,10,-51,4,-44,-2,-35,-6,-39,-14,-41,-22,-48,-27,-54,-34,-58,-38,-63,-42,-66,-47,-69,-53,-74,-52,-74,-42,-71,-30,-70,-18,-77,-12,-81,-5,-79,1],
    [-6,36,10,37,11,33,20,31,32,31,35,27,38,18,43,12,51,12,47,4,40,-4,40,-15,35,-22,32,-28,27,-34,18,-34,14,-22,12,-16,13,-6,9,1,8,4,-4,5,-8,4,-15,11,-17,15,-16,23,-10,30],
    [44,-25,47,-25,50,-15,49,-12,44,-17],
    [-9,37,-9,43,-2,44,-1,46,-5,48,2,51,8,54,8,57,11,57,11,54,20,55,24,59,30,60,22,60,22,63,25,65,21,65,17,61,18,59,13,55,8,58,5,60,10,64,18,70,28,71,41,67,44,68,60,69,70,73,80,73,104,78,113,74,140,73,160,70,180,69,178,62,163,60,162,53,157,51,156,58,143,59,135,54,141,52,135,43,129,41,129,35,126,35,125,40,118,39,122,37,119,35,122,30,118,24,110,21,108,21,109,12,105,9,100,13,104,1,100,6,98,16,94,17,90,22,80,15,77,8,73,19,67,25,57,26,50,30,56,26,60,22,52,16,43,13,35,28,34,31,36,36,27,37,26,40,23,37,19,42,13,45,18,40,16,38,12,42,8,44,3,42,0,39,-2,37],
    [-5,50,1,51,0,54,-3,58,-6,57,-3,54], [-10,52,-6,52,-6,55,-9,55], [-24,65,-14,65,-16,66.5,-22,66],
    [130,31,135,34,140,35,142,40,145,43,141,45,140,41,137,37,131,34],
    [95,5,106,-6,104,-6,98,1], [109,1,115,7,119,5,116,-4,110,-3], [105,-7,115,-8,114,-9,106,-8], [119,-5,121,-1,125,1,122,-4],
    [131,-1,141,-3,150,-10,143,-9,138,-8], [120,18,122,18,126,7,122,7],
    [114,-22,122,-18,129,-15,136,-12,142,-11,146,-19,153,-26,150,-37,140,-38,131,-32,118,-35,115,-34],
    [173,-35,178,-38,174,-42,167,-46,172,-41],
  ];
  const PLAZAS = [  // Ciudad: longitud y latitud.
    [-74, 40.7], [-0.1, 51.5], [139.7, 35.7], [114.2, 22.3], [8.7, 50.1], [103.8, 1.3], [151.2, -33.9], [-46.6, -23.5],
    [72.9, 19.1], [-79.4, 43.7], [-3.7, 40.4], [121.5, 31.2], [28, -26.2],
  ];
  const RUTAS = [[0,1],[0,9],[1,4],[1,10],[0,7],[4,8],[8,5],[5,3],[3,11],[11,2],[5,6],[2,0],[1,12],[10,7]];
  const GRADO = Math.PI / 180;

  function esTierra(lon, lat) {
    if (lat < -72) return true;
    return TIERRAS.some(puntos => {
      let dentro = false;
      for (let i = 0, j = puntos.length - 2; i < puntos.length; j = i, i += 2) {
        const [xi, yi, xj, yj] = [puntos[i], puntos[i + 1], puntos[j], puntos[j + 1]];
        if ((yi > lat) !== (yj > lat) && lon < (xj - xi) * (lat - yi) / (yj - yi) + xi) dentro = !dentro;
      }
      return dentro;
    });
  }
  const vector = (lon, lat) => {
    const c = Math.cos(lat * GRADO);
    return [c * Math.sin(lon * GRADO), Math.sin(lat * GRADO), c * Math.cos(lon * GRADO)];
  };
  const PUNTOS = [];
  for (let i = 0, total = 11000; i < total; i++) {  // Reparto uniforme sobre la esfera.
    const lat = Math.asin(1 - 2 * (i + 0.5) / total) / GRADO, lon = (i * 137.50776) % 360 - 180;
    if (esTierra(lon, lat)) PUNTOS.push(vector(lon, lat));
  }
  const plazas = PLAZAS.map(([lon, lat]) => vector(lon, lat));
  const arcos = RUTAS.map(([a, b], n) => {
    const [p, q] = [plazas[a], plazas[b]];
    const angulo = Math.acos(Math.min(1, p[0] * q[0] + p[1] * q[1] + p[2] * q[2])), puntos = [];
    for (let i = 0; i <= 48; i++) {
      const t = i / 48, u = Math.sin((1 - t) * angulo) / Math.sin(angulo), v = Math.sin(t * angulo) / Math.sin(angulo);
      const altura = 1 + Math.sin(t * Math.PI) * angulo * 0.17;
      puntos.push(p.map((valor, eje) => (valor * u + q[eje] * v) * altura));
    }
    return { puntos, fase: n * 0.37 };
  });

  function pintarGlobo(ahora) {
    const ancho = esfera.clientWidth, alto = esfera.clientHeight;
    const ctx = ajustar(esfera), radio = Math.min(ancho, alto) * 0.39, cx = ancho / 2, cy = alto / 2;
    const giro = ahora * 0.075 + 0.4, inclina = 0.36;
    const [cg, sg, ci, si] = [Math.cos(giro), Math.sin(giro), Math.cos(inclina), Math.sin(inclina)];
    const proyectar = ([x, y, z]) => {
      const gx = x * cg + z * sg, gz = z * cg - x * sg;
      return [cx + gx * radio, cy - (y * ci - gz * si) * radio, gz * ci + y * si];
    };
    const circulo = (r, estilo) => { ctx.fillStyle = estilo; ctx.beginPath(); ctx.arc(cx, cy, r, 0, 7); ctx.fill(); };

    const halo = ctx.createRadialGradient(cx, cy, radio * 0.9, cx, cy, radio * 1.27);
    halo.addColorStop(0, `rgba(${AZUL},${0.42 * vida})`); halo.addColorStop(0.35, `rgba(${AZUL},${0.12 * vida})`); halo.addColorStop(1, `rgba(${AZUL},0)`);
    circulo(radio * 1.27, halo);
    const cristal = ctx.createRadialGradient(cx - radio * 0.35, cy - radio * 0.45, radio * 0.05, cx, cy, radio);
    cristal.addColorStop(0, `rgba(36,86,160,${0.5 + 0.35 * vida})`); cristal.addColorStop(0.5, "rgba(8,24,54,.93)"); cristal.addColorStop(1, "rgba(2,7,18,.97)");
    circulo(radio, cristal);

    // Meridianos y paralelos.
    ctx.strokeStyle = `rgba(${AZUL},${0.1 + 0.08 * vida})`; ctx.lineWidth = 1; ctx.beginPath();
    const linea = puntos => {
      let sigue = false;
      for (const punto of puntos) {
        const [x, y, z] = proyectar(punto);
        if (z > 0) { sigue ? ctx.lineTo(x, y) : ctx.moveTo(x, y); sigue = true; } else sigue = false;
      }
    };
    for (let lon = -180; lon < 180; lon += 30) linea(Array.from({ length: 31 }, (_, i) => vector(lon, -90 + i * 6)));
    for (let lat = -60; lat <= 60; lat += 30) linea(Array.from({ length: 61 }, (_, i) => vector(-180 + i * 6, lat)));
    ctx.stroke();

    const tam = Math.max(1.1, radio / 210), capas = [[], [], []];
    for (const punto of PUNTOS) {
      const p = proyectar(punto);
      if (p[2] > 0) capas[p[2] > 0.66 ? 2 : p[2] > 0.33 ? 1 : 0].push(p);
    }
    capas.forEach((capa, n) => {
      ctx.fillStyle = `rgba(${n === 2 ? HIELO : AZUL},${[0.3, 0.55, 0.85][n] * (0.4 + 0.6 * vida)})`;
      const lado = tam * [1, 1.3, 1.6][n];
      for (const [x, y] of capa) ctx.fillRect(x - lado / 2, y - lado / 2, lado, lado);
    });

    // Borde de cristal: más luz arriba a la izquierda.
    const borde = ctx.createLinearGradient(cx - radio, cy - radio, cx + radio, cy + radio);
    borde.addColorStop(0, `rgba(225,244,255,${0.35 + 0.6 * vida})`); borde.addColorStop(0.45, `rgba(${AZUL},${0.15 + 0.4 * vida})`); borde.addColorStop(1, `rgba(${AZUL},0.12)`);
    ctx.strokeStyle = borde; ctx.lineWidth = Math.max(1.4, radio / 150);
    ctx.beginPath(); ctx.arc(cx, cy, radio, 0, 7); ctx.stroke();

    arcos.forEach(({ puntos, fase }) => {
      const vistos = puntos.map(proyectar), cabeza = ((ahora * 0.22 + fase) % 1.5) * 48;
      for (let i = 1; i < vistos.length; i++) {
        const [a, b] = [vistos[i - 1], vistos[i]];
        if (b[2] < 0 && Math.hypot(b[0] - cx, b[1] - cy) < radio) continue;  // Lo tapa el globo.
        const cola = cabeza - i, luz = cola >= 0 && cola < 14 ? (1 - cola / 14) * vida : 0;
        ctx.strokeStyle = luz > 0 ? `rgba(${HIELO},${0.18 + 0.8 * luz})` : `rgba(${AZUL},${0.14 + 0.2 * vida})`;
        ctx.lineWidth = 1.1 + luz * 1.6;
        ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
      }
    });
    plazas.forEach((punto, n) => {
      const [x, y, z] = proyectar(punto);
      if (z < 0.05) return;
      const onda = (ahora * 0.55 + n * 0.29) % 1;
      ctx.strokeStyle = `rgba(${HIELO},${(1 - onda) * 0.7 * vida * z})`; ctx.lineWidth = 1.2;
      ctx.beginPath(); ctx.arc(x, y, 2 + onda * radio * 0.07, 0, 7); ctx.stroke();
      ctx.fillStyle = `rgba(255,255,255,${0.35 + 0.65 * vida})`;
      ctx.beginPath(); ctx.arc(x, y, Math.max(1.8, radio / 130), 0, 7); ctx.fill();
    });
  }

  // BUCLE: a pleno ritmo con la ventana delante; si no, menos cuadros para no quitar gráfica a otros programas.

  const tareas = new Set();
  let anterior = 0, pausado = false;
  function cuadro(instante) {
    requestAnimationFrame(cuadro);
    const espera = document.hasFocus() ? 9 : 48;  // Unos 100 o 20 cuadros por segundo, como mucho.
    if (pausado || document.hidden || instante - anterior < espera) return;
    const dt = Math.min(0.1, (instante - anterior) / 1000), ahora = instante / 1000;
    anterior = instante;
    vida += (objetivo - vida) * Math.min(1, dt * 2.2);
    const quieto = reducido.matches ? 0 : 1;
    pintarVelas(fondo.clientWidth, fondo.clientHeight, ahora * quieto, dt * quieto);
    if (document.body.dataset.vista === "inicio") pintarGlobo(ahora * quieto);
    for (const tarea of tareas) tarea(ahora, dt);
  }
  requestAnimationFrame(cuadro);

  return {
    ajustar,
    cadaCuadro: tarea => tareas.add(tarea),
    brillo: valor => { objetivo = valor; },
    pausar: valor => { pausado = valor; },  // Minimizada, la ventana no dibuja nada.
    get pausado() { return pausado; },
  };
})();
