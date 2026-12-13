const permisos = leerJson("permisos");

function etiquetaEstado(estado) {
  return estado || "—";
}

async function cargarProveedores() {
  const select = document.getElementById("proveedor");
  if (!select) return;
  const proveedores = await api("/api/suppliers");
  select.innerHTML = "";
  proveedores.filter((proveedor) => proveedor.is_active).forEach((proveedor) => {
    const option = document.createElement("option");
    option.value = String(proveedor.id);
    option.textContent = proveedor.name + " · " + proveedor.email;
    select.appendChild(option);
  });
  if (!select.options.length) {
    const vacio = document.createElement("option");
    vacio.value = "";
    vacio.textContent = "Registra un proveedor primero";
    select.appendChild(vacio);
  }
}

async function cargarPendientes() {
  const contenedor = document.getElementById("solicitudesPendientes");
  if (!contenedor) return;
  const solicitudes = await api("/api/requests?status=PENDIENTE");
  contenedor.innerHTML = "";
  if (!solicitudes.length) {
    const aviso = document.createElement("p");
    aviso.className = "text-secondary small mb-0";
    aviso.textContent = "No hay solicitudes pendientes.";
    contenedor.appendChild(aviso);
    return;
  }
  solicitudes.forEach((solicitud) => {
    const etiqueta = document.createElement("label");
    etiqueta.className = "form-check";
    const input = document.createElement("input");
    input.className = "form-check-input";
    input.type = "checkbox";
    input.value = String(solicitud.id);
    const texto = document.createElement("span");
    texto.className = "form-check-label";
    const detalle = (solicitud.items || []).map((item) => item.ingredient + (item.brand ? " (" + item.brand + ")" : "")).join(", ");
    texto.textContent = "Solicitud " + solicitud.id + " · " + detalle;
    etiqueta.appendChild(input);
    etiqueta.appendChild(texto);
    contenedor.appendChild(etiqueta);
  });
}

function bloqueCotizacion(cotizacion) {
  const card = document.createElement("article");
  card.className = "border rounded-3 p-3";
  const titulo = document.createElement("div");
  titulo.className = "d-flex justify-content-between gap-2";
  const h = document.createElement("h3");
  h.className = "h6 mb-1";
  h.textContent = "Cotización " + cotizacion.id + " · " + cotizacion.supplier;
  const badge = document.createElement("span");
  badge.className = "badge text-bg-light";
  badge.textContent = etiquetaEstado(cotizacion.status);
  titulo.appendChild(h);
  titulo.appendChild(badge);
  card.appendChild(titulo);
  const meta = document.createElement("p");
  meta.className = "small text-secondary mb-2";
  meta.textContent = fecha(cotizacion.created_at)
    + (cotizacion.deadline ? " · plazo hasta " + cotizacion.deadline : "")
    + (cotizacion.email_status === "ENVIADO" ? " · correo enviado" : cotizacion.email_status === "FALLIDO" ? " · correo con error de entrega" : " · correo pendiente");
  card.appendChild(meta);
  if (cotizacion.pdf_path) {
    const enlace = document.createElement("a");
    enlace.className = "small d-inline-block mb-2";
    enlace.href = "/api/quotations/" + cotizacion.id + "/pdf";
    enlace.target = "_blank";
    enlace.rel = "noopener";
    enlace.textContent = "Abrir PDF";
    card.appendChild(enlace);
  }

  const tabla = document.createElement("table");
  tabla.className = "table table-sm mb-2";
  const thead = document.createElement("thead");
  thead.innerHTML = "<tr><th>Producto</th><th>Cantidad</th><th>Ministerio</th><th>Ofrecido</th><th>Estado</th></tr>";
  tabla.appendChild(thead);
  const tbody = document.createElement("tbody");
  (cotizacion.items || []).forEach((item) => {
    const fila = document.createElement("tr");
    celda(fila, item.ingredient + " (" + item.unit + ")");
    celda(fila, item.quantity);
    celda(fila, item.standard_unit_price == null ? "—" : dinero(item.standard_unit_price));
    if (permisos.validar && cotizacion.status === "ENVIADA") {
      const td = document.createElement("td");
      const input = document.createElement("input");
      input.className = "form-control form-control-sm precio";
      input.type = "number";
      input.min = "0.01";
      input.step = "0.01";
      input.required = true;
      input.dataset.itemId = String(item.item_id);
      input.setAttribute("aria-label", "Precio ofrecido de " + item.ingredient);
      td.appendChild(input);
      fila.appendChild(td);
    } else {
      celda(fila, item.offered_unit_price == null ? "—" : dinero(item.offered_unit_price));
    }
    celda(fila, item.status);
    tbody.appendChild(fila);
  });
  tabla.appendChild(tbody);
  card.appendChild(tabla);

  if (permisos.validar && cotizacion.status === "ENVIADA") {
    const boton = document.createElement("button");
    boton.className = "btn btn-kg btn-sm";
    boton.type = "button";
    boton.textContent = "Validar cotización";
    boton.addEventListener("click", async () => {
      const prices = Array.from(card.querySelectorAll(".precio")).map((input) => ({
        item_id: Number(input.dataset.itemId),
        offered_unit_price: input.value,
      }));
      try {
        await api("/api/quotations/" + cotizacion.id + "/validate", {
          method: "POST",
          body: JSON.stringify({ prices: prices }),
        });
        mostrarAviso("Cotización validada.");
        await cargarCotizaciones();
      } catch (error) {
        mostrarAviso(error.message, false);
      }
    });
    card.appendChild(boton);
  }
  return card;
}

async function cargarCotizaciones() {
  const filtro = document.getElementById("filtroEstado").value;
  const cotizaciones = await api("/api/quotations" + (filtro ? "?status=" + encodeURIComponent(filtro) : ""));
  const listado = document.getElementById("listado");
  listado.innerHTML = "";
  if (!cotizaciones.length) {
    const vacio = document.createElement("p");
    vacio.className = "text-secondary mb-0";
    vacio.textContent = "No hay cotizaciones.";
    listado.appendChild(vacio);
    return;
  }
  cotizaciones.forEach((cotizacion) => listado.appendChild(bloqueCotizacion(cotizacion)));
}

function fechaLocal(desplazamientoDias) {
  const d = new Date();
  d.setDate(d.getDate() + desplazamientoDias);
  const dos = (n) => String(n).padStart(2, "0");
  return d.getFullYear() + "-" + dos(d.getMonth() + 1) + "-" + dos(d.getDate());
}

async function iniciar() {
  if (permisos.crear) {
    const plazo = document.getElementById("plazo");
    plazo.min = fechaLocal(0);
    plazo.value = fechaLocal(7);   // sugerido: una semana; el auxiliar lo ajusta
    await cargarProveedores();
    await cargarPendientes();
    document.getElementById("formCotizacion").addEventListener("submit", async (evento) => {
      evento.preventDefault();
      const ids = Array.from(document.querySelectorAll("#solicitudesPendientes input:checked")).map((input) => Number(input.value));
      if (!ids.length) {
        mostrarAviso("Selecciona al menos una solicitud pendiente.", false);
        return;
      }
      try {
        await api("/api/quotations", {
          method: "POST",
          body: JSON.stringify({
            request_ids: ids,
            supplier_id: Number(document.getElementById("proveedor").value),
            deadline: document.getElementById("plazo").value,
          }),
        });
        mostrarAviso("Cotización generada.");
        await cargarPendientes();
        await cargarCotizaciones();
      } catch (error) {
        mostrarAviso(error.message, false);
      }
    });
  }
  const formProveedor = document.getElementById("formProveedor");
  if (formProveedor) {
    formProveedor.addEventListener("submit", async (evento) => {
      evento.preventDefault();
      try {
        await api("/api/suppliers", {
          method: "POST",
          body: JSON.stringify({
            name: document.getElementById("nombreProveedor").value,
            email: document.getElementById("correoProveedor").value,
          }),
        });
        mostrarAviso("Proveedor registrado.");
        formProveedor.reset();
        await cargarProveedores();
      } catch (error) {
        mostrarAviso(error.message, false);
      }
    });
  }
  document.getElementById("filtroEstado").addEventListener("change", () => {
    cargarCotizaciones().catch((error) => mostrarAviso(error.message, false));
  });
  try {
    await cargarCotizaciones();
  } catch (error) {
    mostrarAviso(error.message, false);
  }
}

iniciar();
