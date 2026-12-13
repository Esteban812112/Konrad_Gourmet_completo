const permisos = leerJson("permisos");
const sucursales = leerJson("sucursales") || [];
// Catálogo para las listas desplegables: categoría → producto (dependiente) y marca (opcional).
const catalogo = { categorias: [], productos: [], marcas: [] };

function opcion(valor, texto) {
  const option = document.createElement("option");
  option.value = String(valor);
  option.textContent = texto;
  return option;
}

function llenarSucursales(select, incluirTodas) {
  if (!select) return;
  select.innerHTML = "";
  if (incluirTodas) select.appendChild(opcion("", "Todas las sucursales"));
  sucursales.forEach((sucursal) => select.appendChild(opcion(sucursal.id, sucursal.name)));
}

function llenarProductos(select, categoriaId) {
  const actual = select.value;
  select.innerHTML = "";
  catalogo.productos
    .filter((p) => !categoriaId || String(p.category_id) === String(categoriaId))
    .forEach((p) => select.appendChild(opcion(p.id, p.name + " (" + p.unit + ")")));
  if (actual && Array.from(select.options).some((o) => o.value === actual)) select.value = actual;
}

function llenarMarcas(select, textoVacio) {
  select.innerHTML = "";
  select.appendChild(opcion("", textoVacio));
  catalogo.marcas.forEach((m) => select.appendChild(opcion(m.id, m.name)));
}

function lineaSolicitud() {
  const fila = document.createElement("div");
  fila.className = "border rounded-3 p-2 d-flex flex-column gap-2";

  const categoria = document.createElement("select");
  categoria.className = "form-select form-select-sm categoria";
  categoria.setAttribute("aria-label", "Categoría");
  categoria.appendChild(opcion("", "Todas las categorías"));
  catalogo.categorias.forEach((c) => categoria.appendChild(opcion(c.id, c.name)));

  const producto = document.createElement("select");
  producto.className = "form-select form-select-sm producto";
  producto.required = true;
  producto.setAttribute("aria-label", "Producto");
  llenarProductos(producto, "");
  categoria.addEventListener("change", () => llenarProductos(producto, categoria.value));

  const marca = document.createElement("select");
  marca.className = "form-select form-select-sm marca";
  marca.setAttribute("aria-label", "Marca (opcional)");
  llenarMarcas(marca, "Sin marca (opcional)");

  const cantidad = document.createElement("input");
  cantidad.className = "form-control form-control-sm cantidad";
  cantidad.type = "number";
  cantidad.min = "0.001";
  cantidad.step = "0.001";
  cantidad.value = "1";
  cantidad.required = true;
  cantidad.setAttribute("aria-label", "Cantidad");

  // Unidad: solo las compatibles con la base del producto elegido (lista dependiente del producto).
  const unidad = document.createElement("select");
  unidad.className = "form-select form-select-sm unidad";
  unidad.setAttribute("aria-label", "Unidad");
  const refrescarUnidades = () => llenarSelectUnidades(
    unidad, catalogo.productos.find((p) => String(p.id) === String(producto.value)));
  categoria.addEventListener("change", refrescarUnidades);
  producto.addEventListener("change", refrescarUnidades);
  refrescarUnidades();

  const medida = document.createElement("div");
  medida.className = "d-flex gap-2";
  cantidad.classList.add("flex-grow-1");
  medida.appendChild(cantidad);
  medida.appendChild(unidad);

  [categoria, producto, marca, medida].forEach((nodo) => fila.appendChild(nodo));
  return fila;
}

async function cargarCatalogo() {
  const [categorias, productos, marcas] = await Promise.all([
    api("/api/catalog/categories"),
    api("/api/catalog/ingredients"),
    api("/api/catalog/brands"),
  ]);
  catalogo.categorias = categorias;
  catalogo.productos = productos;
  catalogo.marcas = marcas;
}

function parametrosConsulta() {
  const params = new URLSearchParams();
  [
    ["filtroSucursal", "branch_id"], ["filtroEstado", "status"], ["filtroDesde", "date_from"],
    ["filtroHasta", "date_to"], ["filtroProducto", "ingredient_id"], ["filtroMarca", "brand_id"],
  ].forEach(([id, nombre]) => {
    const nodo = document.getElementById(id);
    if (nodo && nodo.value) params.set(nombre, nodo.value);
  });
  return params;
}

function filaDetalle(solicitud) {
  const tr = document.createElement("tr");
  tr.className = "detalle-solicitud";
  const td = document.createElement("td");
  td.colSpan = 7;
  td.className = "bg-body-tertiary small";
  const datos = [
    ["Solicitud", "N.º " + solicitud.id],
    ["Sucursal", solicitud.branch],
    ["Solicitante", solicitud.requested_by],
    ["Fecha", fecha(solicitud.created_at)],
    ["Estado", solicitud.status],
    ["Notas", solicitud.notes],
  ];
  const lista = document.createElement("p");
  lista.className = "mb-2";
  datos.forEach(([titulo, valor]) => {
    const b = document.createElement("strong");
    b.textContent = titulo + ": ";
    lista.appendChild(b);
    lista.appendChild(document.createTextNode((valor == null || valor === "" ? "—" : valor) + "   "));
  });
  td.appendChild(lista);
  const productos = document.createElement("ul");
  productos.className = "mb-0";
  (solicitud.items || []).forEach((item) => {
    const li = document.createElement("li");
    li.textContent = item.quantity + " " + item.unit + " de " + item.ingredient + (item.brand ? " · marca " + item.brand : "");
    productos.appendChild(li);
  });
  td.appendChild(productos);
  tr.appendChild(td);
  return tr;
}

async function alternarDetalle(boton, filaBase, solicitudId) {
  const siguiente = filaBase.nextElementSibling;
  if (siguiente && siguiente.classList.contains("detalle-solicitud") && siguiente.dataset.id === String(solicitudId)) {
    siguiente.remove();
    boton.textContent = "Ver detalle";
    return;
  }
  try {
    const solicitud = await api("/api/requests/" + solicitudId);
    const detalle = filaDetalle(solicitud);
    detalle.dataset.id = String(solicitudId);
    filaBase.after(detalle);
    boton.textContent = "Ocultar";
  } catch (error) {
    mostrarAviso(error.message, false);
  }
}

// Una fila por producto solicitado: Fecha, Producto, Cantidad, Marca, Estado (+ detalle).
async function cargarSolicitudes() {
  const tabla = document.getElementById("tablaSolicitudes");
  const query = parametrosConsulta().toString();
  const solicitudes = await api("/api/requests" + (query ? "?" + query : ""));
  const productoFiltro = (document.getElementById("filtroProducto") || {}).value || "";
  const marcaFiltro = (document.getElementById("filtroMarca") || {}).value || "";
  tabla.innerHTML = "";
  let filas = 0;
  solicitudes.forEach((solicitud) => {
    (solicitud.items || [])
      .filter((item) => (!productoFiltro || String(item.ingredient_id) === productoFiltro)
        && (!marcaFiltro || String(item.brand_id) === marcaFiltro))
      .forEach((item, indice) => {
        const fila = document.createElement("tr");
        celda(fila, indice === 0 ? "N.º " + solicitud.id : "");
        celda(fila, indice === 0 ? fecha(solicitud.created_at) : "");
        celda(fila, item.ingredient);
        celda(fila, item.quantity + " " + item.unit);
        celda(fila, item.brand);
        celda(fila, indice === 0 ? solicitud.status : "");
        const accion = document.createElement("td");
        if (indice === 0) {
          const boton = document.createElement("button");
          boton.type = "button";
          boton.className = "btn btn-outline-secondary btn-sm";
          boton.textContent = "Ver detalle";
          boton.addEventListener("click", () => alternarDetalle(boton, fila, solicitud.id));
          accion.appendChild(boton);
        }
        fila.appendChild(accion);
        tabla.appendChild(fila);
        filas += 1;
      });
  });
  if (!filas) filaVacia(tabla, 7, "No hay solicitudes con ese filtro.");
}

function recargar() {
  cargarSolicitudes().catch((error) => mostrarAviso(error.message, false));
}

async function iniciar() {
  llenarSucursales(document.getElementById("sucursal"), false);
  llenarSucursales(document.getElementById("filtroSucursal"), true);
  try {
    await cargarCatalogo();
  } catch (error) {
    mostrarAviso(error.message, false);
  }
  // Filtros de la consulta: producto y marca salen del catálogo.
  const filtroProducto = document.getElementById("filtroProducto");
  if (filtroProducto) {
    filtroProducto.appendChild(opcion("", "Todos los productos"));
    catalogo.productos.forEach((p) => filtroProducto.appendChild(opcion(p.id, p.name)));
  }
  const filtroMarca = document.getElementById("filtroMarca");
  if (filtroMarca) llenarMarcas(filtroMarca, "Todas las marcas");
  ["filtroSucursal", "filtroEstado", "filtroDesde", "filtroHasta", "filtroProducto", "filtroMarca"].forEach((id) => {
    const nodo = document.getElementById(id);
    if (nodo) nodo.addEventListener("change", recargar);
  });
  const limpiar = document.getElementById("limpiarFiltros");
  if (limpiar) {
    limpiar.addEventListener("click", () => {
      ["filtroSucursal", "filtroEstado", "filtroDesde", "filtroHasta", "filtroProducto", "filtroMarca"].forEach((id) => {
        const nodo = document.getElementById(id);
        if (nodo) nodo.value = "";
      });
      recargar();
    });
  }

  if (permisos.crear) {
    document.getElementById("lineas").appendChild(lineaSolicitud());
    document.getElementById("agregarLinea").addEventListener("click", () => {
      document.getElementById("lineas").appendChild(lineaSolicitud());
    });
    document.getElementById("formSolicitud").addEventListener("submit", async (evento) => {
      evento.preventDefault();
      const items = Array.from(document.querySelectorAll("#lineas > div")).map((fila) => ({
        ingredient_id: Number(fila.querySelector(".producto").value),
        quantity: fila.querySelector(".cantidad").value,
        brand_id: fila.querySelector(".marca").value ? Number(fila.querySelector(".marca").value) : null,
        unit: fila.querySelector(".unidad").value || null,
      }));
      const cuerpo = { items: items, notes: document.getElementById("notas").value || null };
      const sucursal = document.getElementById("sucursal");
      if (sucursal) cuerpo.branch_id = Number(sucursal.value);
      try {
        const creada = await api("/api/requests", { method: "POST", body: JSON.stringify(cuerpo) });
        mostrarAviso("Solicitud N.º " + creada.id + " registrada en estado " + creada.status + ".");
        document.getElementById("notas").value = "";
        await cargarSolicitudes();
      } catch (error) {
        mostrarAviso(error.message, false);
      }
    });
  }
  try {
    await cargarSolicitudes();
  } catch (error) {
    mostrarAviso(error.message, false);
  }
}

iniciar();
