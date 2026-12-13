const permisos = leerJson("permisos");
const sucursales = leerJson("sucursales") || [];
let graficoVentas = null;
let graficoPlatos = null;

function llenarSucursales() {
  const select = document.getElementById("filtroSucursal");
  if (!select) return;
  const todas = document.createElement("option");
  todas.value = "";
  todas.textContent = "Todas las sucursales";
  select.appendChild(todas);
  sucursales.forEach((sucursal) => {
    const option = document.createElement("option");
    option.value = String(sucursal.id);
    option.textContent = sucursal.name;
    select.appendChild(option);
  });
}

function tarjeta(titulo, valor) {
  const col = document.createElement("div");
  col.className = "col-6 col-lg-3";
  const card = document.createElement("div");
  card.className = "card border-0 shadow-sm rounded-4 h-100";
  const body = document.createElement("div");
  body.className = "card-body";
  const etiqueta = document.createElement("div");
  etiqueta.className = "small text-secondary";
  etiqueta.textContent = titulo;
  const numero = document.createElement("div");
  numero.className = "h4 mb-0";
  numero.textContent = valor;
  body.appendChild(etiqueta);
  body.appendChild(numero);
  card.appendChild(body);
  col.appendChild(card);
  return col;
}

function tarjetaKpi(titulo, principal, detalle) {
  const col = document.createElement("div");
  col.className = "col-12 col-lg-4";
  const card = document.createElement("div");
  card.className = "card border-0 shadow-sm rounded-4 h-100";
  const body = document.createElement("div");
  body.className = "card-body";
  const etiqueta = document.createElement("div");
  etiqueta.className = "small text-secondary";
  etiqueta.textContent = titulo;
  const grande = document.createElement("div");
  grande.className = "h3 fw-bold mb-1";
  grande.textContent = principal;
  const pie = document.createElement("div");
  pie.className = "small text-secondary";
  pie.textContent = detalle;
  [etiqueta, grande, pie].forEach((nodo) => body.appendChild(nodo));
  card.appendChild(body);
  col.appendChild(card);
  return col;
}

// KPIs que define el enunciado: producto y restaurante con mayor demanda (último mes) y
// proveedor con mejores precios (último año). No dependen del filtro de días del tablero.
function pintarKpisNegocio(k) {
  const contenedor = document.getElementById("kpisNegocio");
  contenedor.innerHTML = "";
  const p = k && k.producto_mayor_demanda_mes;
  const r = k && k.restaurante_mayor_demanda_mes;
  const v = k && k.proveedor_mejores_precios_anio;
  contenedor.appendChild(tarjetaKpi(
    "Producto con mayor demanda · último mes",
    p ? p.producto : "Sin datos",
    p ? p.solicitudes + " solicitudes · " + Number(p.cantidad) + " " + p.unidad : "No hay solicitudes en el último mes",
  ));
  contenedor.appendChild(tarjetaKpi(
    "Restaurante con mayor demanda · último mes",
    r ? r.sucursal : "Sin datos",
    r ? r.solicitudes + " solicitudes · " + r.lineas + " productos pedidos" : "No hay solicitudes en el último mes",
  ));
  contenedor.appendChild(tarjetaKpi(
    "Proveedor con mejores precios · último año",
    v ? v.proveedor : "Sin datos",
    v ? "Índice " + Number(v.indice_precio).toFixed(2) + " (100 = precio del Ministerio) · " + v.lineas + " líneas"
      : "No hay cotizaciones opcionadas validadas en el último año",
  ));
}

function estados(mapa) {
  const pares = Object.entries(mapa || {});
  if (!pares.length) return "—";
  return pares.map(([estado, cantidad]) => estado + ": " + cantidad).join(" · ");
}

async function cargar() {
  const dias = document.getElementById("dias").value || "30";
  const params = new URLSearchParams({ days: dias });
  const sucursal = document.getElementById("filtroSucursal");
  if (sucursal && sucursal.value) params.set("branch_id", sucursal.value);
  const datos = await api("/api/kpi?" + params.toString());
  pintarKpisNegocio(datos.kpis_negocio);
  const tarjetas = document.getElementById("tarjetas");
  tarjetas.innerHTML = "";
  [
    ["Pedidos", String(datos.pedidos)],
    ["Ventas", dinero(datos.ventas_totales)],
    ["Ticket promedio", dinero(datos.ticket_promedio)],
    ["Alertas abiertas", String(datos.alarmas_inventario_abiertas)],
    ["Pedidos sin descontar", String(datos.pedidos_pendientes_de_descuento)],
    ["Órdenes de compra", String(datos.ordenes_compra.cantidad) + " · " + dinero(datos.ordenes_compra.total)],
    ["Solicitudes", estados(datos.solicitudes_por_estado)],
    ["Cotizaciones", estados(datos.cotizaciones_por_estado)],
  ].forEach(([titulo, valor]) => tarjetas.appendChild(tarjeta(titulo, valor)));

  const color = permisos.color || "#7a2433";
  const ventas = datos.ventas_por_dia || [];
  if (graficoVentas) graficoVentas.destroy();
  graficoVentas = new Chart(document.getElementById("graficoVentas"), {
    type: "line",
    data: {
      labels: ventas.map((punto) => punto.fecha),
      datasets: [{ label: "Ventas", data: ventas.map((punto) => Number(punto.ventas)), borderColor: color, tension: 0.2 }],
    },
    options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true } } },
  });
  const platos = datos.platos_mas_vendidos || [];
  if (graficoPlatos) graficoPlatos.destroy();
  graficoPlatos = new Chart(document.getElementById("graficoPlatos"), {
    type: "bar",
    data: {
      labels: platos.map((plato) => plato.plato),
      datasets: [{ label: "Unidades", data: platos.map((plato) => plato.unidades), backgroundColor: color }],
    },
    options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true } } },
  });
}

function lista(id, filas, vacio) {
  const ul = document.getElementById(id);
  ul.innerHTML = "";
  (filas.length ? filas : [vacio]).forEach((texto) => {
    const li = document.createElement("li");
    li.textContent = texto;
    ul.appendChild(li);
  });
}

async function cargarPromociones() {
  const p = await api("/api/promotions/preview");
  lista("promoProductos", p.mas_solicitados.map((x) => x.producto + " · " + x.solicitudes + " solicitudes · " + p.descuento + "% de descuento sugerido"), "Sin solicitudes en el último mes.");
  lista("promoTendencias", p.tendencias.map((t) => t.red + " · " + t.tema + " (" + t.menciones + " menciones): " + t.productos.join(", ")), "Sin tendencias que coincidan con el catálogo.");
  document.getElementById("promoDestinatarios").textContent = p.destinatarios.length
    ? "Destinatarios: " + p.destinatarios.map((d) => d.nombre).join(", ")
    : "No hay jefes de cocina activos para recibir el correo.";
}

document.getElementById("enviarPromociones").addEventListener("click", async () => {
  try {
    const r = await api("/api/promotions/send", { method: "POST" });
    mostrarAviso(r.motivo || ("Correos enviados: " + r.enviados + " de " + r.destinatarios + "."), r.enviados > 0);
  } catch (error) {
    mostrarAviso(error.message, false);
  }
});

llenarSucursales();
cargarPromociones().catch((error) => mostrarAviso(error.message, false));
document.getElementById("filtros").addEventListener("submit", (evento) => {
  evento.preventDefault();
  cargar().catch((error) => mostrarAviso(error.message, false));
});
cargar().catch((error) => mostrarAviso(error.message, false));
