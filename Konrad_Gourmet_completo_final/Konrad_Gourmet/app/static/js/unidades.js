// Unidades por familia (misma regla que app/core/units.py): una cantidad puede expresarse en otra unidad
// de la MISMA familia que la unidad base del producto; el servidor valida y convierte.
const FAMILIAS_UNIDAD = [
  ["g", "kg", "mg", "lb"],
  ["ml", "l"],
  ["unidad", "docena"],
];
const ALIAS_UNIDAD = {
  gr: "g", gramo: "g", gramos: "g", kilo: "kg", kilos: "kg", kilogramo: "kg", kilogramos: "kg",
  miligramo: "mg", miligramos: "mg", libra: "lb", libras: "lb",
  mililitro: "ml", mililitros: "ml", cc: "ml", lt: "l", litro: "l", litros: "l",
  u: "unidad", un: "unidad", und: "unidad", unidades: "unidad", docenas: "docena",
};

function normalizarUnidad(unidad) {
  const limpia = String(unidad || "").trim().toLowerCase().replace(/\.$/, "");
  return ALIAS_UNIDAD[limpia] || limpia;
}

function unidadesCompatibles(unidadBase) {
  const base = normalizarUnidad(unidadBase);
  const familia = FAMILIAS_UNIDAD.find((f) => f.includes(base));
  return familia ? familia : [base];   // unidad desconocida: solo ella misma
}

// Llena el <select> con las unidades válidas para `ingrediente` (objeto del catálogo) y deja la base elegida.
function llenarSelectUnidades(select, ingrediente) {
  select.innerHTML = "";
  if (!ingrediente) {
    const vacio = document.createElement("option");
    vacio.value = "";
    vacio.textContent = "Unidad";
    select.appendChild(vacio);
    select.disabled = true;
    return;
  }
  unidadesCompatibles(ingrediente.unit).forEach((u) => {
    const option = document.createElement("option");
    option.value = u;
    option.textContent = u;
    select.appendChild(option);
  });
  select.value = normalizarUnidad(ingrediente.unit);
  select.disabled = false;
}
