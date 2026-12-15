let archivoValidosBase64 = null;
let archivoInvalidosBase64 = null;

// Conjuntos de reglas marcadas en la sesión actual
let dominiosChuleados = new Set();
let correccionesChuleadas = new Map(); // Guarda typo -> correcto
let configuracionInicialCargada = false;

// Expresiones regulares para validar dominios y evitar basura
const REGEX_DOMINIO_FRONTEND = /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,12}$/;
const REGEX_TYPO_FRONTEND = /^[a-z0-9][a-z0-9.-]{1,80}[a-z0-9]$/;

function diagnosticarDominio(texto, esTypo = false) {
  const limpio = texto.trim().toLowerCase();

  if (!limpio) {
    return { valido: false, error: "El campo está vacío. Escribe un dominio (ej. gmail.com)." };
  }
  if (/\s/.test(limpio)) {
    return { valido: false, error: "No se permiten espacios en blanco dentro del dominio." };
  }
  if (limpio.includes("@")) {
    return { valido: false, error: "No escribas el correo completo ni '@', ingresa solo el dominio (ej. gmail.com)." };
  }
  if (limpio.includes("http://") || limpio.includes("https://") || limpio.includes("/")) {
    return { valido: false, error: "No incluyas 'http://' ni barras '/', escribe solo el dominio." };
  }
  if (/[ñÑ]/.test(limpio) || /[áéíóúüÁÉÍÓÚÜ]/.test(limpio)) {
    return { valido: false, error: "No se permite la letra 'ñ' ni vocales con tilde en el dominio." };
  }
  if (/[^a-z0-9.-]/.test(limpio)) {
    const simbolos = [...new Set(limpio.match(/[^a-z0-9.-]/g))].join(" ");
    return { valido: false, error: `Símbolos no permitidos detectados: (${simbolos}). Usa solo letras, números, puntos y guiones.` };
  }
  if (limpio.includes("..")) {
    return { valido: false, error: "El dominio no puede contener dos puntos seguidos ('..')." };
  }
  if (!limpio.includes(".") || limpio.startsWith(".") || limpio.endsWith(".")) {
    return { valido: false, error: "Falta una extensión válida después del punto (ej. .com, .edu.co)." };
  }
  if (limpio.startsWith("-") || limpio.endsWith("-") || limpio.includes(".-") || limpio.includes("-.")) {
    return { valido: false, error: "Los guiones no pueden ir al inicio, al final ni pegados a un punto." };
  }

  const regex = esTypo ? REGEX_TYPO_FRONTEND : REGEX_DOMINIO_FRONTEND;
  if (!regex.test(limpio)) {
    return {
      valido: false,
      error: esTypo
        ? "Formato de dominio mal escrito inválido (ej. gamil.com)."
        : "Extensión inválida: después del último punto debe haber entre 2 y 12 letras (ej. .com, .co)."
    };
  }

  return { valido: true, valor: limpio };
}

function mostrarErrorInline(idContenedor, mensaje) {
  const el = document.getElementById(idContenedor);
  if (!el) return;
  if (mensaje) {
    el.textContent = mensaje;
    el.classList.remove("d-none");
  } else {
    el.textContent = "";
    el.classList.add("d-none");
  }
}

function extraerMensajeError(data, mensajePorDefecto) {
  if (!data || !data.detail) return mensajePorDefecto;
  if (Array.isArray(data.detail)) {
    return data.detail.map((err) => `${err.loc.slice(-1)}: ${err.msg}`).join(", ");
  }
  return data.detail;
}

// --- 1. PANEL DE ESTADO DEL PROCESO ---
function actualizarEstado(mensaje, tipo = "info", cargando = false) {
  const panel = document.getElementById("panelEstado");
  const texto = document.getElementById("mensajeEstado");
  const spinner = document.getElementById("spinnerEstado");

  panel.className = "estado-box d-flex align-items-center justify-content-between gap-2";

  const clases = {
    info: "",
    exito: "estado-exito",
    alerta: "estado-alerta",
    error: "estado-error",
  };

  if (clases[tipo]) {
    panel.classList.add(clases[tipo]);
  }

  texto.textContent = mensaje;

  if (cargando) {
    spinner.classList.remove("d-none");
  } else {
    spinner.classList.add("d-none");
  }
}

// --- 2. CARGAR Y RENDERIZAR CONFIGURACIÓN (CHECKLIST DE DOMINIOS + CORRECCIONES) ---
async function cargarConfiguracion() {
  try {
    const res = await fetch("/api/configuracion");
    const data = await res.json();
    if (!res.ok) throw new Error(extraerMensajeError(data, "No se pudo cargar la configuración."));
    renderizarConfiguracion(data);
  } catch (error) {
    actualizarEstado(error.message, "error");
  }
}

function renderizarConfiguracion(config) {
  const listaDominios = document.getElementById("listaDominios");
  listaDominios.innerHTML = "";

  const itemsDominios = config.dominios || [];
  const itemsCorrecciones = config.correcciones || [];

  if (!configuracionInicialCargada) {
    itemsDominios.forEach((item) => {
      if (item.basico) dominiosChuleados.add(item.dominio);
    });
    itemsCorrecciones.forEach((item) => {
      if (item.basico) correccionesChuleadas.set(item.typo, item.correcto);
    });
    configuracionInicialCargada = true;
  }

  // 1. Renderizar checklist de dominios
  itemsDominios.forEach((item) => {
    const label = document.createElement("label");
    label.className = "check-dominio-label";

    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.className = "check-dominio-input";
    checkbox.value = item.dominio;
    checkbox.checked = dominiosChuleados.has(item.dominio);

    checkbox.addEventListener("change", () => {
      if (checkbox.checked) {
        dominiosChuleados.add(item.dominio);
      } else {
        dominiosChuleados.delete(item.dominio);
      }
    });

    const texto = document.createElement("span");
    texto.textContent = item.dominio;

    label.appendChild(checkbox);
    label.appendChild(texto);

    if (!item.basico) {
      const btnBorrar = document.createElement("button");
      btnBorrar.type = "button";
      btnBorrar.className = "btn-eliminar-capsula";
      btnBorrar.title = "Eliminar dominio personalizado";
      btnBorrar.textContent = "×";
      btnBorrar.addEventListener("click", (e) => {
        e.preventDefault();
        eliminarDominio(item.dominio);
      });
      label.appendChild(btnBorrar);
    }

    listaDominios.appendChild(label);
  });

  // 2. Renderizar checklist de correcciones en pareja
  const listaCorrecciones = document.getElementById("listaCorrecciones");
  listaCorrecciones.innerHTML = "";

  itemsCorrecciones.forEach((item) => {
    const label = document.createElement("label");
    label.className = "capsula-pareja";

    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.className = "check-dominio-input";
    checkbox.checked = correccionesChuleadas.has(item.typo);

    checkbox.addEventListener("change", () => {
      if (checkbox.checked) {
        correccionesChuleadas.set(item.typo, item.correcto);
      } else {
        correccionesChuleadas.delete(item.typo);
      }
    });

    const contenido = document.createElement("span");
    contenido.className = "d-inline-flex align-items-center gap-1";
    contenido.innerHTML = `
      <span class="capsula-typo">${item.typo}</span>
      <span class="capsula-flecha">→</span>
      <span class="capsula-correcto">${item.correcto}</span>
    `;

    label.appendChild(checkbox);
    label.appendChild(contenido);

    if (!item.basico) {
      const btnBorrar = document.createElement("button");
      btnBorrar.type = "button";
      btnBorrar.className = "btn-eliminar-capsula";
      btnBorrar.title = "Eliminar regla personalizada";
      btnBorrar.textContent = "×";
      btnBorrar.addEventListener("click", (e) => {
        e.preventDefault();
        eliminarCorreccion(item.typo);
      });
      label.appendChild(btnBorrar);
    }

    listaCorrecciones.appendChild(label);
  });
}

async function eliminarDominio(dominio) {
  try {
    actualizarEstado(`Eliminando '${dominio}'...`, "info", true);
    const res = await fetch(`/api/dominios/${encodeURIComponent(dominio)}`, {
      method: "DELETE",
    });
    const data = await res.json();
    if (!res.ok) throw new Error(extraerMensajeError(data, "No se pudo eliminar el dominio."));

    dominiosChuleados.delete(dominio);
    renderizarConfiguracion(data.config);
    actualizarEstado(data.mensaje, "exito");
  } catch (error) {
    actualizarEstado(error.message, "error");
  }
}

async function eliminarCorreccion(typo) {
  try {
    actualizarEstado(`Eliminando regla '${typo}'...`, "info", true);
    const res = await fetch(`/api/correcciones/${encodeURIComponent(typo)}`, {
      method: "DELETE",
    });
    const data = await res.json();
    if (!res.ok) throw new Error(extraerMensajeError(data, "No se pudo eliminar la regla."));

    correccionesChuleadas.delete(typo);
    renderizarConfiguracion(data.config);
    actualizarEstado(data.mensaje, "exito");
  } catch (error) {
    actualizarEstado(error.message, "error");
  }
}

// --- 3. AGREGAR NUEVO DOMINIO VÁLIDO ---
document.getElementById("formNuevoDominio").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = document.getElementById("inputNuevoDominio");
  const analisis = diagnosticarDominio(input.value, false);

  if (!analisis.valido) {
    input.classList.add("is-invalid");
    mostrarErrorInline("errorNuevoDominio", analisis.error);
    actualizarEstado(analisis.error, "alerta");
    input.focus();
    return;
  }

  input.classList.remove("is-invalid");
  mostrarErrorInline("errorNuevoDominio", "");

  try {
    actualizarEstado("Guardando dominio...", "info", true);
    const res = await fetch("/api/dominios", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ dominio: analisis.valor }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(extraerMensajeError(data, "No se pudo agregar el dominio."));

    input.value = "";
    if (data.dominio_agregado) {
      dominiosChuleados.add(data.dominio_agregado);
    }
    renderizarConfiguracion(data.config);
    actualizarEstado(data.mensaje, "exito");
  } catch (error) {
    input.classList.add("is-invalid");
    mostrarErrorInline("errorNuevoDominio", error.message);
    actualizarEstado(error.message, "error");
  }
});

// --- 4. AGREGAR NUEVA CORRECCIÓN DE TYPO ---
document.getElementById("formNuevaCorreccion").addEventListener("submit", async (e) => {
  e.preventDefault();
  const inputTypo = document.getElementById("inputTypo");
  const inputCorrecto = document.getElementById("inputCorrecto");

  inputTypo.classList.remove("is-invalid");
  inputCorrecto.classList.remove("is-invalid");
  mostrarErrorInline("errorNuevaCorreccion", "");

  const analisisTypo = diagnosticarDominio(inputTypo.value, true);
  if (!analisisTypo.valido) {
    inputTypo.classList.add("is-invalid");
    const msg = `Campo "Mal": ${analisisTypo.error}`;
    mostrarErrorInline("errorNuevaCorreccion", msg);
    actualizarEstado(msg, "alerta");
    inputTypo.focus();
    return;
  }

  const analisisCorrecto = diagnosticarDominio(inputCorrecto.value, false);
  if (!analisisCorrecto.valido) {
    inputCorrecto.classList.add("is-invalid");
    const msg = `Campo "Bien": ${analisisCorrecto.error}`;
    mostrarErrorInline("errorNuevaCorreccion", msg);
    actualizarEstado(msg, "alerta");
    inputCorrecto.focus();
    return;
  }

  if (analisisTypo.valor === analisisCorrecto.valor) {
    inputTypo.classList.add("is-invalid");
    inputCorrecto.classList.add("is-invalid");
    const msg = "El dominio mal escrito y el dominio correcto no pueden ser iguales.";
    mostrarErrorInline("errorNuevaCorreccion", msg);
    actualizarEstado(msg, "alerta");
    return;
  }

  try {
    actualizarEstado("Guardando regla de corrección...", "info", true);
    const res = await fetch("/api/correcciones", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        typo: analisisTypo.valor,
        dominio_correcto: analisisCorrecto.valor,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(extraerMensajeError(data, "No se pudo guardar la regla de corrección."));

    inputTypo.value = "";
    inputCorrecto.value = "";
    if (data.typo_agregado) {
      correccionesChuleadas.set(data.typo_agregado, analisisCorrecto.valor);
    }
    renderizarConfiguracion(data.config);
    actualizarEstado(data.mensaje, "exito");
  } catch (error) {
    mostrarErrorInline("errorNuevaCorreccion", error.message);
    actualizarEstado(error.message, "error");
  }
});

// --- 5. DETECTAR COLUMNAS AL SELECCIONAR EL EXCEL ---
document.getElementById("inputExcel").addEventListener("change", async (e) => {
  const input = e.target;
  const archivo = input.files[0];
  const selectColumna = document.getElementById("selectColumna");

  input.classList.remove("is-invalid", "is-valid");
  selectColumna.classList.remove("is-invalid", "is-valid");
  document.getElementById("seccionResultados").classList.add("d-none");

  if (!archivo) {
    selectColumna.disabled = true;
    selectColumna.innerHTML = '<option value="">Selecciona primero un archivo...</option>';
    actualizarEstado("Esperando archivo. Carga un Excel para iniciar.", "info");
    return;
  }

  selectColumna.disabled = true;
  selectColumna.innerHTML = '<option value="">Leyendo columnas del archivo...</option>';
  actualizarEstado(`Analizando estructura de "${archivo.name}"...`, "info", true);

  try {
    const formData = new FormData();
    formData.append("archivo", archivo);

    const res = await fetch("/api/columnas", {
      method: "POST",
      body: formData,
    });
    const data = await res.json();

    if (!res.ok) throw new Error(extraerMensajeError(data, "No se pudieron leer las columnas del Excel."));

    selectColumna.innerHTML = '<option value="">-- Elige la columna de correos --</option>';
    let columnaSugerida = "";

    data.columnas.forEach((col) => {
      const option = document.createElement("option");
      option.value = col;
      option.textContent = col;
      selectColumna.appendChild(option);

      const lower = col.toLowerCase();
      if (!columnaSugerida && (lower.includes("correo") || lower.includes("mail"))) {
        columnaSugerida = col;
      }
    });

    if (columnaSugerida) {
      selectColumna.value = columnaSugerida;
      selectColumna.classList.add("is-valid");
    }

    input.classList.add("is-valid");
    selectColumna.disabled = false;
    actualizarEstado(
      `Archivo cargado (${data.columnas.length} columnas detectadas). Verifica la columna y presiona Limpiar.`,
      "alerta"
    );
  } catch (error) {
    input.classList.add("is-invalid");
    selectColumna.innerHTML = '<option value="">Archivo no válido</option>';
    actualizarEstado(error.message, "error");
  }
});

// --- 6. PROCESAR Y LIMPIAR EL EXCEL ---
document.getElementById("formProcesar").addEventListener("submit", async (e) => {
  e.preventDefault();

  const inputArchivo = document.getElementById("inputExcel");
  const selectColumna = document.getElementById("selectColumna");
  const btnProcesar = document.getElementById("btnProcesar");

  inputArchivo.classList.remove("is-invalid");
  selectColumna.classList.remove("is-invalid");

  try {
    if (!inputArchivo.files.length) {
      inputArchivo.classList.add("is-invalid");
      throw new Error("Selecciona un archivo Excel antes de continuar.");
    }
    if (!selectColumna.value.trim()) {
      selectColumna.classList.add("is-invalid");
      throw new Error("Elige la columna donde están los correos electrónicos.");
    }
    if (dominiosChuleados.size === 0) {
      throw new Error("Marca al menos un dominio permitido antes de limpiar el archivo.");
    }

    btnProcesar.disabled = true;
    actualizarEstado("Limpiando, normalizando y validando registros...", "info", true);

    const formData = new FormData();
    formData.append("archivo", inputArchivo.files[0]);
    formData.append("columna_correo", selectColumna.value);
    formData.append("dominios_seleccionados", JSON.stringify(Array.from(dominiosChuleados)));
    formData.append("correcciones_seleccionadas", JSON.stringify(Object.fromEntries(correccionesChuleadas)));

    const res = await fetch("/api/procesar", {
      method: "POST",
      body: formData,
    });
    const data = await res.json();

    if (!res.ok) throw new Error(extraerMensajeError(data, "Ocurrió un error al procesar el archivo."));

    archivoValidosBase64 = data.archivo_validos;
    archivoInvalidosBase64 = data.archivo_invalidos;

    document.getElementById("statTotal").textContent = data.resumen.total_registros;
    document.getElementById("statValidos").textContent = data.resumen.validos;
    document.getElementById("statInvalidos").textContent = data.resumen.invalidos;
    document.getElementById("statCorregidos").textContent = data.resumen.corregidos_o_normalizados;

    document.getElementById("seccionResultados").classList.remove("d-none");
    actualizarEstado(
      `Proceso finalizado: ${data.resumen.validos} válidos y ${data.resumen.invalidos} inválidos listos para descargar.`,
      "exito"
    );
  } catch (error) {
    actualizarEstado(error.message, "error");
  } finally {
    btnProcesar.disabled = false;
  }
});

// --- 7. DESCARGAR ARCHIVOS EXCEL DESDE BASE64 ---
function descargarExcel(base64Data, nombreArchivo) {
  if (!base64Data) {
    actualizarEstado("No hay archivo generado para descargar.", "alerta");
    return;
  }
  const byteCharacters = atob(base64Data);
  const byteNumbers = new Array(byteCharacters.length);
  for (let i = 0; i < byteCharacters.length; i++) {
    byteNumbers[i] = byteCharacters.charCodeAt(i);
  }
  const blob = new Blob([new Uint8Array(byteNumbers)], {
    type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  });

  const url = URL.createObjectURL(blob);
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = nombreArchivo;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  URL.revokeObjectURL(url);
}

document.getElementById("btnDescargarValidos").addEventListener("click", () => {
  descargarExcel(archivoValidosBase64, "Correos_Validos_Limpios.xlsx");
});

document.getElementById("btnDescargarInvalidos").addEventListener("click", () => {
  descargarExcel(archivoInvalidosBase64, "Correos_Invalidos_Vacios.xlsx");
});

// Inicializar datos al abrir la página
// Inicializar datos al abrir la página
document.addEventListener("DOMContentLoaded", () => {
  cargarConfiguracion();
  inicializarContadorUsuarios();
});

function renderizarConfiguracion(config) {
  // 1. Cápsulas individuales de dominios válidos (columnas de máximo 10)
  const listaDominios = document.getElementById("listaDominios");
  listaDominios.innerHTML = "";
  config.dominios_validos.forEach((dom) => {
    const badge = document.createElement("span");
    badge.className = "badge-dominio";
    badge.textContent = dom;
    listaDominios.appendChild(badge);
    
  });

  // 2. Cápsulas en pareja para correcciones frecuentes (columnas de máximo 10)
  const listaCorrecciones = document.getElementById("listaCorrecciones");
  listaCorrecciones.innerHTML = "";
  Object.entries(config.correcciones).forEach(([typo, correcto]) => {
    const capsula = document.createElement("div");
    capsula.className = "capsula-pareja";
    capsula.innerHTML = `
      <span class="capsula-typo">${typo}</span>
      <span class="capsula-flecha">→</span>
      <span class="capsula-correcto">${correcto}</span>
    `;
    listaCorrecciones.appendChild(capsula);
  });
}
function formatearCompacto(numero) {
  if (numero < 1000) return String(numero);
  const miles = numero / 1000;
  // Si es exacto (ej. 1000 -> 1k, 2000 -> 2k) quita el .0; si no, deja un decimal (ej. 1.2k)
  const texto = miles % 1 === 0 ? miles.toFixed(0) : miles.toFixed(1).replace(/\.0$/, "");
  return `${texto}k`;
}

async function inicializarContadorUsuarios() {
  const elemento = document.getElementById("contadorUsuarios");
  if (!elemento) return;

  const claveVisita = "jspy_dlov_usuario_registrado_v1";
  const yaRegistrado = localStorage.getItem(claveVisita);

  try {
    let respuesta;
    if (!yaRegistrado) {
      respuesta = await fetch("/api/visitas/registrar", { method: "POST" });
      if (respuesta.ok) {
        localStorage.setItem(claveVisita, "true");
      }
    } else {
      respuesta = await fetch("/api/visitas");
    }

    if (respuesta && respuesta.ok) {
      const data = await respuesta.json();
      elemento.textContent = formatearCompacto(data.usuarios || 1);
    }
  } catch (error) {
    console.warn("No se pudo actualizar el contador de usuarios:", error);
  }
}
