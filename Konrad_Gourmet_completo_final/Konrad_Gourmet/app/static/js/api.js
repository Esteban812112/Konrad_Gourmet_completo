async function api(url, options) {
  const opts = options || {};
  const headers = Object.assign({ Accept: "application/json" }, opts.headers || {});
  if (opts.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(url, Object.assign({}, opts, { headers: headers }));
  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch (error) {
      data = { detail: text };
    }
  }
  if (!response.ok) {
    const detail = data && data.detail;
    throw new Error(typeof detail === "string" ? detail : "No se pudo completar la operación.");
  }
  return data;
}

function mostrarAviso(mensaje, ok) {
  const toast = document.getElementById("aviso");
  const texto = document.getElementById("avisoTexto");
  if (!toast || !texto || !window.bootstrap) {
    window.alert(mensaje);
    return;
  }
  texto.textContent = mensaje;
  toast.classList.remove("text-bg-success", "text-bg-danger");
  toast.classList.add(ok === false ? "text-bg-danger" : "text-bg-success");
  window.bootstrap.Toast.getOrCreateInstance(toast, { delay: 4000 }).show();
}

function dinero(valor) {
  const numero = Number(valor || 0);
  return new Intl.NumberFormat("es-CO", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(numero);
}

function fecha(iso) {
  if (!iso) return "—";
  return String(iso).replace("T", " ").slice(0, 19);
}

function celda(fila, texto) {
  const td = document.createElement("td");
  td.textContent = texto == null || texto === "" ? "—" : String(texto);
  fila.appendChild(td);
  return td;
}

function filaVacia(tabla, columnas, texto) {
  tabla.innerHTML = "";
  const tr = document.createElement("tr");
  const td = document.createElement("td");
  td.colSpan = columnas;
  td.className = "text-secondary";
  td.textContent = texto;
  tr.appendChild(td);
  tabla.appendChild(tr);
}

function leerJson(id) {
  const nodo = document.getElementById(id);
  if (!nodo) return null;
  return JSON.parse(nodo.textContent);
}
