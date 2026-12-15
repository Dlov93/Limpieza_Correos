let archivoValidosBase64 = null;
let archivoInvalidosBase64 = null;

// --- 1. SISTEMA DE ALERTAS VISUALES ---
function mostrarAlerta(mensaje, tipo = "danger") {
  const iconos = {
    danger: "❌",
    warning: "⚠️",
    success: "✅",
  };

  const contenedor = document.getElementById("contenedor-alertas");
  const alerta = document.createElement("div");
  alerta.className = `alert alert-${tipo} alert-dismissible fade show shadow border-0`;
  alerta.role = "alert";
  alerta.innerHTML = `
    <div class="d-flex align-items-center">
      <span class="me-2 fs-5">${iconos[tipo] || "ℹ️"}</span>
      <div>${mensaje}</div>
    </div>
    <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Cerrar"></button>
  `;

  contenedor.appendChild(alerta);

  setTimeout(() => {
    alerta.classList.remove("show");
    setTimeout(() => alerta.remove(), 300);
  }, 6000);
}

// --- 2. CARGAR Y RENDERIZAR DOMINIOS Y REGLAS DESDE PYTHON ---
async function cargarConfiguracion() {
  try {
    const res = await fetch("/api/configuracion");
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Error al cargar la configuración.");
    renderizarConfiguracion(data);
  } catch (error) {
    mostrarAlerta(error.message, "danger");
  }
}

function renderizarConfiguracion(config) {
  // Pintar badges de dominios válidos
  const listaDominios = document.getElementById("listaDominios");
  listaDominios.innerHTML = "";
  config.dominios_validos.forEach((dom) => {
    const badge = document.createElement("span");
    badge.className = "badge bg-white text-dark border shadow-sm badge-dominio";
    badge.textContent = dom;
    listaDominios.appendChild(badge);
  });

  // Pintar tabla de correcciones frecuentes
  const tablaCorrecciones = document.getElementById("tablaCorrecciones");
  tablaCorrecciones.innerHTML = "";
  Object.entries(config.correcciones).forEach(([typo, correcto]) => {
    const fila = document.createElement("tr");
    fila.innerHTML = `
      <td class="text-danger">${typo}</td>
      <td class="text-success fw-semibold">${correcto}</td>
    `;
    tablaCorrecciones.appendChild(fila);
  });
}

// --- 3. AGREGAR NUEVO DOMINIO VÁLIDO ---
document.getElementById("formNuevoDominio").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = document.getElementById("inputNuevoDominio");
  const dominio = input.value.trim();

  try {
    const res = await fetch("/api/dominios", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ dominio }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "No se pudo agregar el dominio.");

    input.value = "";
    renderizarConfiguracion(data.config);
    mostrarAlerta(data.mensaje, "success");
  } catch (error) {
    mostrarAlerta(error.message, "danger");
  }
});

// --- 4. AGREGAR NUEVA CORRECCIÓN DE TYPO ---
document.getElementById("formNuevaCorreccion").addEventListener("submit", async (e) => {
  e.preventDefault();
  const inputTypo = document.getElementById("inputTypo");
  const inputCorrecto = document.getElementById("inputCorrecto");

  try {
    const res = await fetch("/api/correcciones", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        typo: inputTypo.value.trim(),
        dominio_correcto: inputCorrecto.value.trim(),
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "No se pudo guardar la corrección.");

    inputTypo.value = "";
    inputCorrecto.value = "";
    renderizarConfiguracion(data.config);
    mostrarAlerta(data.mensaje, "success");
  } catch (error) {
    mostrarAlerta(error.message, "danger");
  }
});

// --- 5. DETECTAR COLUMNAS AL SELECCIONAR EL EXCEL ---
document.getElementById("inputExcel").addEventListener("change", async (e) => {
  const archivo = e.target.files[0];
  const selectColumna = document.getElementById("selectColumna");
  document.getElementById("seccionResultados").classList.add("d-none");

  if (!archivo) {
    selectColumna.disabled = true;
    selectColumna.innerHTML = '<option value="">Primero selecciona un archivo Excel...</option>';
    return;
  }

  selectColumna.disabled = true;
  selectColumna.innerHTML = '<option value="">Leyendo columnas del archivo...</option>';

  try {
    const formData = new FormData();
    formData.append("archivo", archivo);

    const res = await fetch("/api/columnas", {
      method: "POST",
      body: formData,
    });
    const data = await res.json();

    if (!res.ok) {
      throw new Error(data.detail || "No se pudieron leer las columnas del Excel.");
    }

    selectColumna.innerHTML = '<option value="">-- Elige la columna de correos --</option>';
    let columnaSugerida = "";

    data.columnas.forEach((col) => {
      const option = document.createElement("option");
      option.value = col;
      option.textContent = col;
      selectColumna.appendChild(option);

      // Preseleccionar automáticamente si encuentra palabras clave
      const lower = col.toLowerCase();
      if (!columnaSugerida && (lower.includes("correo") || lower.includes("mail"))) {
        columnaSugerida = col;
      }
    });

    if (columnaSugerida) {
      selectColumna.value = columnaSugerida;
    }

    selectColumna.disabled = false;
  } catch (error) {
    selectColumna.innerHTML = '<option value="">Error al leer columnas</option>';
    mostrarAlerta(error.message, "danger");
  }
});

// --- 6. PROCESAR Y LIMPIAR EL EXCEL ---
document.getElementById("formProcesar").addEventListener("submit", async (e) => {
  e.preventDefault();

  const inputArchivo = document.getElementById("inputExcel");
  const selectColumna = document.getElementById("selectColumna");
  const btnProcesar = document.getElementById("btnProcesar");
  const spinner = document.getElementById("spinnerProcesar");

  try {
    if (!inputArchivo.files.length) {
      throw new Error("Por favor selecciona un archivo Excel antes de continuar.");
    }
    if (!selectColumna.value.trim()) {
      throw new Error("Debes elegir la columna donde están los correos electrónicos.");
    }

    btnProcesar.disabled = true;
    spinner.classList.remove("d-none");

    const formData = new FormData();
    formData.append("archivo", inputArchivo.files[0]);
    formData.append("columna_correo", selectColumna.value);

    const res = await fetch("/api/procesar", {
      method: "POST",
      body: formData,
    });
    const data = await res.json();

    if (!res.ok) {
      throw new Error(data.detail || "Ocurrió un error al procesar el archivo.");
    }

    // Guardar archivos en memoria para descarga
    archivoValidosBase64 = data.archivo_validos;
    archivoInvalidosBase64 = data.archivo_invalidos;

    // Actualizar estadísticas
    document.getElementById("statTotal").textContent = data.resumen.total_registros;
    document.getElementById("statValidos").textContent = data.resumen.validos;
    document.getElementById("statInvalidos").textContent = data.resumen.invalidos;
    document.getElementById("statCorregidos").textContent = data.resumen.corregidos_o_normalizados;

    document.getElementById("seccionResultados").classList.remove("d-none");
    mostrarAlerta("¡Limpieza completada! Ya puedes descargar los dos archivos Excel.", "success");
  } catch (error) {
    mostrarAlerta(error.message, "danger");
  } finally {
    btnProcesar.disabled = false;
    spinner.classList.add("d-none");
  }
});

// --- 7. DESCARGAR ARCHIVOS EXCEL DESDE BASE64 ---
function descargarExcel(base64Data, nombreArchivo) {
  if (!base64Data) {
    mostrarAlerta("No hay datos disponibles para descargar.", "warning");
    return;
  }
  const byteCharacters = atob(base64Data);
  const byteNumbers = new Array(byteCharacters.length);
  for (let i = 0; i < byteCharacters.length; i++) {
    byteNumbers[i] = byteCharacters.charCodeAt(i);
  }
  const byteArray = new Uint8Array(byteNumbers);
  const blob = new Blob([byteArray], {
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