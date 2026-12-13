const permisos = leerJson("permisos");

async function cargarOpciones() {
  const select = document.getElementById("cotizacion");
  if (!select) return;
  const [cotizaciones, ordenes] = await Promise.all([
    api("/api/quotations?status=OPCIONADA"),
    api("/api/purchase-orders"),
  ]);
  const usadas = new Set(ordenes.map((orden) => orden.quotation_id));
  select.innerHTML = "";
  cotizaciones.filter((cotizacion) => !usadas.has(cotizacion.id)).forEach((cotizacion) => {
    const option = document.createElement("option");
    option.value = String(cotizacion.id);
    option.textContent = "Cotización " + cotizacion.id + " · " + cotizacion.supplier;
    select.appendChild(option);
  });
  if (!select.options.length) {
    const vacio = document.createElement("option");
    vacio.value = "";
    vacio.textContent = "No hay cotizaciones opcionadas disponibles";
    select.appendChild(vacio);
  }
}

async function cargarOrdenes() {
  const tabla = document.getElementById("tablaOrdenes");
  const ordenes = await api("/api/purchase-orders");
  if (!ordenes.length) {
    filaVacia(tabla, 5, "Todavía no hay órdenes de compra.");
    return;
  }
  tabla.innerHTML = "";
  ordenes.forEach((orden) => {
    const fila = document.createElement("tr");
    celda(fila, orden.id);
    celda(fila, orden.quotation_id);
    celda(fila, fecha(orden.created_at));
    celda(fila, dinero(orden.total));
    celda(fila, orden.status);
    tabla.appendChild(fila);
  });
}

async function iniciar() {
  if (permisos.emitir) {
    await cargarOpciones();
    document.getElementById("formOrden").addEventListener("submit", async (evento) => {
      evento.preventDefault();
      const id = document.getElementById("cotizacion").value;
      if (!id) {
        mostrarAviso("No hay una cotización opcionada para emitir.", false);
        return;
      }
      try {
        await api("/api/purchase-orders", { method: "POST", body: JSON.stringify({ quotation_id: Number(id) }) });
        mostrarAviso("Orden de compra emitida.");
        await cargarOpciones();
        await cargarOrdenes();
      } catch (error) {
        mostrarAviso(error.message, false);
      }
    });
  }
  try {
    await cargarOrdenes();
  } catch (error) {
    mostrarAviso(error.message, false);
  }
}

iniciar();
