async function cargarAuditoria() {
  const tabla = document.getElementById("tablaAuditoria");
  if (!tabla) return;
  const filas = await api("/api/admin/audit?limit=200");
  if (!filas.length) {
    filaVacia(tabla, 5, "Sin movimientos registrados.");
    return;
  }
  tabla.innerHTML = "";
  filas.forEach((filaLog) => {
    const fila = document.createElement("tr");
    celda(fila, fecha(filaLog.created_at));
    celda(fila, filaLog.user_id == null ? "Sistema" : filaLog.user_id);
    celda(fila, filaLog.action);
    celda(fila, filaLog.entity);
    celda(fila, filaLog.detail);
    tabla.appendChild(fila);
  });
}

async function cargarErrores() {
  const listado = document.getElementById("listadoErrores");
  if (!listado) return;
  const filas = await api("/api/admin/errors?limit=200");
  listado.innerHTML = "";
  if (!filas.length) {
    const vacio = document.createElement("p");
    vacio.className = "text-secondary mb-0";
    vacio.textContent = "No hay errores registrados.";
    listado.appendChild(vacio);
    return;
  }
  filas.forEach((errorLog) => {
    const bloque = document.createElement("article");
    bloque.className = "border-bottom py-3";
    const titulo = document.createElement("div");
    titulo.className = "fw-semibold";
    titulo.textContent = errorLog.origin + " · " + fecha(errorLog.created_at);
    const mensaje = document.createElement("p");
    mensaje.className = "mb-2";
    mensaje.textContent = errorLog.message;
    const traza = document.createElement("pre");
    traza.className = "small bg-light rounded p-2 mb-0";
    traza.textContent = errorLog.traceback || "";
    bloque.appendChild(titulo);
    bloque.appendChild(mensaje);
    if (errorLog.traceback) bloque.appendChild(traza);
    listado.appendChild(bloque);
  });
}

cargarAuditoria().catch((error) => mostrarAviso(error.message, false));
cargarErrores().catch((error) => mostrarAviso(error.message, false));
