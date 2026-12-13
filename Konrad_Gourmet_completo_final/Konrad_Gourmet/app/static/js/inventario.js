const permisos = leerJson("permisos");
const sucursales = leerJson("sucursales") || [];

function llenarSucursales(select, incluirTodas) {
  if (!select) return;
  select.innerHTML = "";
  if (incluirTodas) {
    const todas = document.createElement("option");
    todas.value = "";
    todas.textContent = "Todas las sucursales";
    select.appendChild(todas);
  }
  sucursales.forEach((sucursal) => {
    const option = document.createElement("option");
    option.value = String(sucursal.id);
    option.textContent = sucursal.name;
    select.appendChild(option);
  });
}

function querySucursal() {
  const filtro = document.getElementById("filtroSucursal");
  return filtro && filtro.value ? "branch_id=" + encodeURIComponent(filtro.value) : "";
}

async function cargarStock() {
  const tabla = document.getElementById("tablaStock");
  const query = querySucursal();
  const items = await api("/api/inventory" + (query ? "?" + query : ""));
  if (!items.length) {
    filaVacia(tabla, 4, "No hay inventario registrado.");
    return;
  }
  tabla.innerHTML = "";
  items.forEach((item) => {
    const fila = document.createElement("tr");
    const referencia = Number(item.reference_qty);
    const actual = Number(item.current_qty);
    const porcentaje = referencia > 0 ? (actual / referencia) * 100 : null;
    celda(fila, item.ingredient + " (" + item.unit + ")");
    celda(fila, item.current_qty);
    celda(fila, item.reference_qty);
    const celdaPct = celda(fila, porcentaje == null ? "—" : porcentaje.toFixed(1) + "%");
    if (porcentaje != null && porcentaje <= Number(permisos.umbral)) {
      celdaPct.classList.add("text-danger", "fw-semibold");
    }
    tabla.appendChild(fila);
  });
}

async function cargarAlertas() {
  const tabla = document.getElementById("tablaAlertas");
  const params = new URLSearchParams();
  const sucursal = querySucursal();
  if (sucursal) params.set("branch_id", document.getElementById("filtroSucursal").value);
  params.set("only_open", document.getElementById("soloAbiertas").checked ? "true" : "false");
  const alertas = await api("/api/inventory/alarms?" + params.toString());
  if (!alertas.length) {
    filaVacia(tabla, 4, "No hay alertas.");
    return;
  }
  tabla.innerHTML = "";
  alertas.forEach((alarma) => {
    const fila = document.createElement("tr");
    celda(fila, fecha(alarma.created_at));
    celda(fila, alarma.ingredient);
    celda(fila, alarma.message);
    celda(fila, alarma.is_resolved ? "Resuelta" : "Abierta");
    tabla.appendChild(fila);
  });
}

async function recargar() {
  await cargarStock();
  await cargarAlertas();
}

async function iniciar() {
  llenarSucursales(document.getElementById("sucursal"), false);
  llenarSucursales(document.getElementById("filtroSucursal"), true);
  const filtro = document.getElementById("filtroSucursal");
  if (filtro) filtro.addEventListener("change", () => recargar().catch((error) => mostrarAviso(error.message, false)));
  document.getElementById("soloAbiertas").addEventListener("change", () => {
    cargarAlertas().catch((error) => mostrarAviso(error.message, false));
  });
  if (permisos.editar) {
    const productos = await api("/menu/api/ingredients");
    const select = document.getElementById("ingrediente");
    productos.filter((producto) => producto.is_active).forEach((producto) => {
      const option = document.createElement("option");
      option.value = String(producto.id);
      option.textContent = producto.name + " (" + producto.unit + ")";
      select.appendChild(option);
    });
    document.getElementById("formStock").addEventListener("submit", async (evento) => {
      evento.preventDefault();
      const cuerpo = {
        ingredient_id: Number(document.getElementById("ingrediente").value),
        current_qty: document.getElementById("actual").value,
      };
      const referencia = document.getElementById("referencia").value;
      if (referencia) cuerpo.reference_qty = referencia;
      const sucursal = document.getElementById("sucursal");
      if (sucursal) cuerpo.branch_id = Number(sucursal.value);
      try {
        await api("/api/inventory", { method: "PUT", body: JSON.stringify(cuerpo) });
        mostrarAviso("Stock actualizado.");
        await recargar();
      } catch (error) {
        mostrarAviso(error.message, false);
      }
    });
  }
  const descontar = document.getElementById("descontar");
  if (descontar) {
    descontar.addEventListener("click", async () => {
      if (!window.confirm("¿Ejecutar ahora el descuento diario de inventario?")) return;
      try {
        const resumen = await api("/api/inventory/run-daily-discount", { method: "POST" });
        mostrarAviso(
          "Pedidos procesados: " + resumen.pedidos_procesados +
          ". Alertas nuevas: " + resumen.alarmas_nuevas + "."
        );
        await recargar();
      } catch (error) {
        mostrarAviso(error.message, false);
      }
    });
  }
  try {
    await recargar();
  } catch (error) {
    mostrarAviso(error.message, false);
  }
}

iniciar();
