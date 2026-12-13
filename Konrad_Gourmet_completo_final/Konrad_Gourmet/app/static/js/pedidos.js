const permisos = leerJson("permisos") || {};
const sucursales = leerJson("sucursales") || [];

// Función auxiliar para crear celdas de tabla aceptando texto o elementos del DOM (divs, botones, etc.)
function celda(fila, contenido) {
  const td = document.createElement("td");

  if (contenido instanceof Node) {
    td.appendChild(contenido);
  } else {
    td.textContent = contenido !== undefined && contenido !== null ? String(contenido) : "";
  }

  fila.appendChild(td);
  return td;
}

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

function lineaPedido() {
  const fila = document.createElement("div");
  fila.className = "d-flex gap-2";

  const plato = document.createElement("select");
  plato.className = "form-select plato";
  plato.required = true;

  document.querySelectorAll("#plantillaPlato option").forEach((opcion) => {
    plato.appendChild(opcion.cloneNode(true));
  });

  const cantidad = document.createElement("input");
  cantidad.className = "form-control cantidad";
  cantidad.type = "number";
  cantidad.min = "1";
  cantidad.step = "1";
  cantidad.value = "1";
  cantidad.required = true;
  cantidad.style.maxWidth = "6rem";
  cantidad.setAttribute("aria-label", "Cantidad");

  fila.appendChild(plato);
  fila.appendChild(cantidad);

  return fila;
}

async function cargarPlatos() {
  const sucursal = document.getElementById("sucursal");

  const query = sucursal && sucursal.value
    ? "?branch_id=" + encodeURIComponent(sucursal.value)
    : "";

  const platos = await api("/menu/api/dishes" + query);

  const anterior = document.getElementById("plantillaPlato");
  if (anterior) anterior.remove();

  document.getElementById("lineas").innerHTML = "";

  const plantilla = document.createElement("select");
  plantilla.id = "plantillaPlato";
  plantilla.hidden = true;

  const activos = platos.filter((plato) => plato.is_active);

  if (!activos.length) {
    const vacio = document.createElement("option");
    vacio.value = "";
    vacio.textContent = "No hay platos activos";
    plantilla.appendChild(vacio);
  }

  activos.forEach((plato) => {
    const option = document.createElement("option");
    option.value = String(plato.id);
    option.textContent =
      plato.name + " ($ " + dinero(plato.price) + ")";

    plantilla.appendChild(option);
  });

  document.body.appendChild(plantilla);
  document.getElementById("lineas").appendChild(lineaPedido());
}

function agregarBoton(contenedor, texto, estado, clase) {
  const boton = document.createElement("button");

  boton.type = "button";
  boton.className = "btn btn-sm " + clase;
  boton.textContent = texto;

  boton.addEventListener("click", async () => {
    boton.disabled = true;

    try {
      await api(`/api/orders/${contenedor.dataset.id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: estado }),
      });

      mostrarAviso(`Pedido actualizado a ${estado}.`);
      await cargarPedidos();

    } catch (error) {
      mostrarAviso(error.message, false);
      boton.disabled = false;
    }
  });

  contenedor.appendChild(boton);
}

function mostrarAcciones(fila, pedido) {
  const contenedor = document.createElement("div");

  contenedor.className = "d-flex flex-wrap gap-1";
  contenedor.dataset.id = pedido.id;

  if (pedido.status === "REGISTRADO") {
    if (permisos.preparar) {
      agregarBoton(
        contenedor,
        "Preparar",
        "PREPARADO",
        "btn-outline-success"
      );
    }

    if (permisos.venderCancelar) {
      agregarBoton(
        contenedor,
        "Vender",
        "VENDIDO",
        "btn-outline-primary"
      );

      agregarBoton(
        contenedor,
        "Cancelar",
        "CANCELADO",
        "btn-outline-danger"
      );
    }
  }

  if (pedido.status === "PREPARADO" && permisos.venderCancelar) {
    agregarBoton(
      contenedor,
      "Vender",
      "VENDIDO",
      "btn-outline-primary"
    );
  }

  if (!contenedor.children.length) {
    const texto = document.createElement("span");
    texto.className = "text-secondary small";
    texto.textContent = "Sin acciones disponibles";
    contenedor.appendChild(texto);
  }

  celda(fila, contenedor);
}

async function cargarPedidos() {
  const tabla = document.getElementById("tablaPedidos");
  const filtro = document.getElementById("filtroSucursal");

  const query = filtro && filtro.value
    ? "?branch_id=" + encodeURIComponent(filtro.value)
    : "";

  const pedidos = await api("/api/orders" + query);

  if (!pedidos.length) {
    filaVacia(tabla, 7, "Todavía no hay pedidos.");
    return;
  }

  tabla.innerHTML = "";

  pedidos.forEach((pedido) => {
    const fila = document.createElement("tr");

    celda(fila, pedido.id);
    celda(fila, fecha(pedido.created_at));
    celda(fila, pedido.table_label);

    const detalle = (pedido.items || [])
      .map((item) => `${item.quantity} × ${item.dish}`)
      .join(", ");

    celda(fila, detalle);
    celda(fila, dinero(pedido.total));

    const estado = document.createElement("span");

    const colores = {
      REGISTRADO: "bg-secondary",
      PREPARADO: "bg-success",
      VENDIDO: "bg-primary",
      CANCELADO: "bg-danger",
    };

    estado.className =
      "badge " + (colores[pedido.status] || "bg-secondary");

    estado.textContent = pedido.status;

    const inventario = document.createElement("div");
    inventario.appendChild(estado);

    if (pedido.descontado_en_inventario) {
      const nota = document.createElement("small");
      nota.className = "d-block text-success mt-1";
      nota.textContent = "Descontado";
      inventario.appendChild(nota);
    }

    celda(fila, inventario);

    mostrarAcciones(fila, pedido);

    tabla.appendChild(fila);
  });
}

async function iniciar() {
  llenarSucursales(
    document.getElementById("sucursal"),
    false
  );

  llenarSucursales(
    document.getElementById("filtroSucursal"),
    true
  );

  const filtro = document.getElementById("filtroSucursal");

  if (filtro) {
    filtro.addEventListener("change", () => {
      cargarPedidos().catch((error) =>
        mostrarAviso(error.message, false)
      );
    });
  }

  if (permisos.crear) {
    await cargarPlatos();

    const selectSucursal = document.getElementById("sucursal");

    if (selectSucursal) {
      selectSucursal.addEventListener("change", () => {
        cargarPlatos().catch((error) =>
          mostrarAviso(error.message, false)
        );
      });
    }

    document.getElementById("agregarLinea")
      .addEventListener("click", () => {
        document.getElementById("lineas")
          .appendChild(lineaPedido());
      });

    document.getElementById("formPedido")
      .addEventListener("submit", async (evento) => {
        evento.preventDefault();

        const filas = Array.from(
          document.querySelectorAll("#lineas > div")
        );

        const items = filas.map((fila) => ({
          dish_id: Number(fila.querySelector(".plato").value),
          quantity: Number(fila.querySelector(".cantidad").value),
        }));

        if (
          !items.length ||
          items.some((item) =>
            !Number.isInteger(item.dish_id) ||
            item.dish_id <= 0 ||
            !Number.isInteger(item.quantity) ||
            item.quantity <= 0
          )
        ) {
          mostrarAviso(
            "Selecciona platos y cantidades válidas.",
            false
          );
          return;
        }

        const cuerpo = {
          items,
          table_label: document.getElementById("mesa").value.trim(),
        };

        const sucursal = document.getElementById("sucursal");

        if (sucursal) {
          cuerpo.branch_id = Number(sucursal.value);
        }

        try {
          await api("/api/orders", {
            method: "POST",
            body: JSON.stringify(cuerpo),
          });

          mostrarAviso("Pedido registrado.");

          document.getElementById("formPedido").reset();

          await cargarPlatos();
          await cargarPedidos();

        } catch (error) {
          mostrarAviso(error.message, false);
        }
      });
  }

  try {
    await cargarPedidos();
  } catch (error) {
    mostrarAviso(error.message, false);
  }
}

iniciar();