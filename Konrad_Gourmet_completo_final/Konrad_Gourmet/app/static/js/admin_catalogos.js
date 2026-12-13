// Pantalla de catálogos del administrador. Cada sección = formulario de alta + tabla de consulta.
const UNIDADES_COMUNES = ["kg", "g", "lb", "l", "ml", "unidad", "paquete", "caja"];

const SECCIONES = [
  {
    id: "categorias", titulo: "Categorías", listar: "/menu/api/categories", crear: "/menu/api/categories",
    campos: [
      { nombre: "name", etiqueta: "Nombre", requerido: true },
      { nombre: "description", etiqueta: "Descripción" },
    ],
    columnas: [["Nombre", (x) => x.name], ["Descripción", (x) => x.description]],
  },
  {
    id: "productos", titulo: "Productos y unidades de medida", listar: "/menu/api/ingredients", crear: "/menu/api/ingredients",
    campos: [
      { nombre: "name", etiqueta: "Nombre", requerido: true },
      { nombre: "unit", etiqueta: "Unidad de medida", requerido: true, sugerencias: UNIDADES_COMUNES },
      { nombre: "category_id", etiqueta: "Categoría", tipo: "categoria", numero: true },
    ],
    columnas: [["Producto", (x) => x.name], ["Unidad", (x) => x.unit], ["Categoría", (x) => x.category]],
  },
  {
    id: "marcas", titulo: "Marcas", listar: "/menu/api/brands", crear: "/menu/api/brands",
    campos: [{ nombre: "name", etiqueta: "Nombre", requerido: true }],
    columnas: [["Marca", (x) => x.name]],
  },
  {
    id: "proveedores", titulo: "Proveedores", listar: "/api/suppliers", crear: "/api/suppliers",
    campos: [
      { nombre: "name", etiqueta: "Nombre", requerido: true },
      { nombre: "email", etiqueta: "Correo", requerido: true, tipo: "email" },
    ],
    columnas: [["Proveedor", (x) => x.name], ["Correo", (x) => x.email], ["Estado", (x) => (x.is_active ? "Activo" : "Inactivo")]],
  },
  {
    id: "sucursales", titulo: "Sucursales", listar: "/api/admin/branches", crear: "/api/admin/branches",
    campos: [
      { nombre: "name", etiqueta: "Nombre", requerido: true },
      { nombre: "address", etiqueta: "Dirección" },
    ],
    columnas: [["Sucursal", (x) => x.name], ["Dirección", (x) => x.address], ["Estado", (x) => (x.is_active ? "Activa" : "Inactiva")]],
  },
];

let categorias = [];

function crearCampo(campo) {
  const grupo = document.createElement("div");
  grupo.className = "mb-2";
  const etiqueta = document.createElement("label");
  etiqueta.className = "form-label small mb-1";
  etiqueta.textContent = campo.etiqueta;
  grupo.appendChild(etiqueta);
  let entrada;
  if (campo.tipo === "categoria") {
    entrada = document.createElement("select");
    entrada.className = "form-select form-select-sm";
    const vacio = document.createElement("option");
    vacio.value = "";
    vacio.textContent = "Sin categoría";
    entrada.appendChild(vacio);
    categorias.forEach((c) => {
      const option = document.createElement("option");
      option.value = String(c.id);
      option.textContent = c.name;
      entrada.appendChild(option);
    });
  } else {
    entrada = document.createElement("input");
    entrada.className = "form-control form-control-sm";
    entrada.type = campo.tipo || "text";
    entrada.required = !!campo.requerido;
    if (campo.sugerencias) {
      const lista = document.createElement("datalist");
      lista.id = "sug-" + campo.nombre;
      campo.sugerencias.forEach((valor) => {
        const o = document.createElement("option");
        o.value = valor;
        lista.appendChild(o);
      });
      grupo.appendChild(lista);
      entrada.setAttribute("list", lista.id);
    }
  }
  entrada.name = campo.nombre;
  entrada.setAttribute("aria-label", campo.etiqueta);
  grupo.appendChild(entrada);
  return grupo;
}

async function cargarTabla(seccion, tbody) {
  const filas = await api(seccion.listar);
  tbody.innerHTML = "";
  if (!filas.length) {
    filaVacia(tbody, seccion.columnas.length, "Todavía no hay registros.");
    return;
  }
  filas.forEach((item) => {
    const tr = document.createElement("tr");
    seccion.columnas.forEach(([, valor]) => celda(tr, valor(item)));
    tbody.appendChild(tr);
  });
}

function construirSeccion(seccion) {
  const col = document.createElement("section");
  col.className = "col-12 col-xl-6";
  const card = document.createElement("div");
  card.className = "card border-0 shadow-sm rounded-4 h-100";
  const cuerpo = document.createElement("div");
  cuerpo.className = "card-body p-4";
  const h = document.createElement("h2");
  h.className = "h5";
  h.textContent = seccion.titulo;
  cuerpo.appendChild(h);

  const form = document.createElement("form");
  form.className = "mb-3";
  seccion.campos.forEach((campo) => form.appendChild(crearCampo(campo)));
  const boton = document.createElement("button");
  boton.className = "btn btn-kg btn-sm";
  boton.type = "submit";
  boton.textContent = "Agregar";
  form.appendChild(boton);
  cuerpo.appendChild(form);

  const envoltorio = document.createElement("div");
  envoltorio.className = "table-responsive";
  const tabla = document.createElement("table");
  tabla.className = "table table-sm";
  const thead = document.createElement("thead");
  const trh = document.createElement("tr");
  seccion.columnas.forEach(([titulo]) => {
    const th = document.createElement("th");
    th.textContent = titulo;
    trh.appendChild(th);
  });
  thead.appendChild(trh);
  const tbody = document.createElement("tbody");
  tabla.appendChild(thead);
  tabla.appendChild(tbody);
  envoltorio.appendChild(tabla);
  cuerpo.appendChild(envoltorio);
  card.appendChild(cuerpo);
  col.appendChild(card);

  form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const datos = {};
    seccion.campos.forEach((campo) => {
      const valor = form.elements[campo.nombre].value.trim();
      if (valor === "") return;
      datos[campo.nombre] = campo.numero ? Number(valor) : valor;
    });
    try {
      await api(seccion.crear, { method: "POST", body: JSON.stringify(datos) });
      mostrarAviso(seccion.titulo + ": registro creado.");
      form.reset();
      await cargarTabla(seccion, tbody);
    } catch (error) {
      mostrarAviso(error.message, false);
    }
  });

  cargarTabla(seccion, tbody).catch((error) => mostrarAviso(error.message, false));
  return col;
}

(async () => {
  try {
    categorias = await api("/menu/api/categories");
  } catch (error) {
    mostrarAviso(error.message, false);
  }
  const contenedor = document.getElementById("catalogos");
  SECCIONES.forEach((seccion) => contenedor.appendChild(construirSeccion(seccion)));
})();
