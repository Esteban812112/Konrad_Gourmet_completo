async function cargar() {
  const tabla = document.getElementById("tablaParametros");
  const parametros = await api("/api/admin/parameters");
  tabla.innerHTML = "";
  parametros.forEach((parametro) => {
    const fila = document.createElement("tr");
    celda(fila, parametro.key);
    celda(fila, parametro.description);
    const td = document.createElement("td");
    const input = document.createElement("input");
    input.className = "form-control form-control-sm";
    input.value = parametro.value;
    input.setAttribute("aria-label", "Valor de " + parametro.key);
    if (parametro.key === "color_primario" || parametro.key === "color_secundario") input.type = "color";
    if (parametro.key === "logo_url") input.placeholder = "https://… o /static/img/logo.png (vacío = logo por defecto)";
    if (parametro.key === "eslogan") input.maxLength = 120;
    td.appendChild(input);
    fila.appendChild(td);
    const acciones = document.createElement("td");
    const boton = document.createElement("button");
    boton.className = "btn btn-kg btn-sm";
    boton.type = "button";
    boton.textContent = "Guardar";
    boton.addEventListener("click", async () => {
      try {
        await api("/api/admin/parameters/" + encodeURIComponent(parametro.key), {
          method: "PUT",
          body: JSON.stringify({ value: input.value }),
        });
        mostrarAviso("Parámetro actualizado. Recarga la página para ver los cambios de marca, colores, logo o eslogan.");
      } catch (error) {
        mostrarAviso(error.message, false);
      }
    });
    acciones.appendChild(boton);
    fila.appendChild(acciones);
    tabla.appendChild(fila);
  });
}

cargar().catch((error) => mostrarAviso(error.message, false));
