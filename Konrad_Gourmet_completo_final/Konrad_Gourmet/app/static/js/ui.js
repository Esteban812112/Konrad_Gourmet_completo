/* Konrad Gourmet · detalles de interfaz (saludo, fecha, estados, contraseña, barra superior). */
(function () {
  "use strict";

  function saludo() {
    var h = new Date().getHours();
    if (h < 12) return "Buenos días";
    if (h < 19) return "Buenas tardes";
    return "Buenas noches";
  }

  function texto() {
    document.querySelectorAll("[data-kg-saludo]").forEach(function (el) { el.textContent = saludo(); });
    var ahora = new Date().toLocaleDateString("es-CO", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
    document.querySelectorAll("[data-kg-fecha]").forEach(function (el) { el.textContent = ahora; });
  }

  /* Estados → píldoras de color. Solo cambia la presentación; el texto se conserva. */
  var ESTADOS = {
    ok: ["ACTIVO", "ACTIVA", "DISPONIBLE", "VENDIDO", "PREPARADO", "OPCIONADA", "EMITIDA", "ENVIADO", "CERRADA", "RESUELTA", "CERRADO"],
    warn: ["PENDIENTE", "EN_TRAMITE", "ENVIADA", "REGISTRADO", "ABIERTA", "ABIERTO", "ALERTA"],
    bad: ["RECHAZADA", "SOSPECHOSA", "CANCELADO", "CANCELADA", "FALLIDO"],
    off: ["INACTIVO", "INACTIVA", "NO_DISPONIBLE"]
  };
  var INDICE = {};
  Object.keys(ESTADOS).forEach(function (tipo) {
    ESTADOS[tipo].forEach(function (clave) { INDICE[clave] = tipo; });
  });

  function normalizar(texto) {
    return texto.split("·")[0].trim().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
      .toUpperCase().replace(/\s+/g, "_");
  }

  function decorar(nodo) {
    if (nodo.dataset.kg === "1" || nodo.children.length) return;
    var original = (nodo.textContent || "").trim();
    if (!original || original.length > 40) return;
    var tipo = INDICE[normalizar(original)];
    if (!tipo) return;
    nodo.dataset.kg = "1";
    if (nodo.tagName === "TD") {
      var pill = document.createElement("span");
      pill.className = "kg-pill kg-pill--" + tipo;
      pill.textContent = original;
      nodo.textContent = "";
      nodo.appendChild(pill);
    } else {
      nodo.classList.add("kg-pill", "kg-pill--" + tipo);
    }
  }

  function escanear(raiz) {
    if (!raiz || raiz.nodeType !== 1) return;
    if (raiz.matches && raiz.matches("td, .badge.text-bg-light")) decorar(raiz);
    if (raiz.querySelectorAll) raiz.querySelectorAll("td, .badge.text-bg-light").forEach(decorar);
  }

  function observar() {
    escanear(document.body);
    new MutationObserver(function (cambios) {
      cambios.forEach(function (c) { c.addedNodes.forEach(escanear); });
    }).observe(document.body, { childList: true, subtree: true });
  }

  function contrasenas() {
    document.querySelectorAll("[data-kg-eye]").forEach(function (boton) {
      boton.addEventListener("click", function () {
        var campo = document.getElementById(boton.getAttribute("data-kg-eye"));
        if (!campo) return;
        var visible = campo.type === "text";
        campo.type = visible ? "password" : "text";
        var icono = boton.querySelector("i");
        if (icono) icono.className = visible ? "bi bi-eye" : "bi bi-eye-slash";
        boton.setAttribute("aria-label", visible ? "Mostrar contraseña" : "Ocultar contraseña");
      });
    });
  }

  function barra() {
    var top = document.querySelector(".kg-topbar");
    if (!top) return;
    function ajustar() { top.classList.toggle("is-scrolled", window.scrollY > 6); }
    ajustar();
    window.addEventListener("scroll", ajustar, { passive: true });
  }

  document.addEventListener("DOMContentLoaded", function () {
    texto(); contrasenas(); barra(); observar();
  });
})();
