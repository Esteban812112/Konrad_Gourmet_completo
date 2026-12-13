const permisos = leerJson("permisos") || {};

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
  const destinatarios = document.getElementById("promoDestinatarios");
  if (destinatarios) {
    destinatarios.textContent = p.destinatarios.length
      ? "Destinatarios: " + p.destinatarios.map((d) => d.nombre).join(", ")
      : "No hay jefes de cocina activos para recibir el correo.";
  }
}

const botonEnviar = document.getElementById("enviarPromociones");
if (permisos.enviar && botonEnviar) {
  botonEnviar.addEventListener("click", async () => {
    try {
      const r = await api("/api/promotions/send", { method: "POST" });
      mostrarAviso(r.motivo || ("Correos enviados: " + r.enviados + " de " + r.destinatarios + "."), r.enviados > 0);
    } catch (error) {
      mostrarAviso(error.message, false);
    }
  });
}

cargarPromociones().catch((error) => mostrarAviso(error.message, false));
