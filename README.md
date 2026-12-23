# 📧 Depurador y Validador de Correos Electrónicos

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Pandas](https://img.shields.io/badge/Pandas-150458?style=for-the-badge&logo=pandas&logoColor=white)
![Bootstrap](https://img.shields.io/badge/Bootstrap_5-7952B3?style=for-the-badge&logo=bootstrap&logoColor=white)
![Render](https://img.shields.io/badge/Deploy-Render-46E3B7?style=for-the-badge&logo=render&logoColor=black)

Aplicación web diseñada para **limpiar, normalizar y validar bases de datos de correos electrónicos en Excel (`.xlsx` / `.xls`)**, reduciendo errores de digitación (typos) y rebotes en comunicaciones masivas.

Nació de una necesidad real al gestionar inscripciones a cursos, talleres y actividades: un correo mal escrito (`@gamil.com`, espacios, tildes o dominios inválidos) deja a las personas por fuera de información clave.

---

## 🌐 Demo en Vivo

* **Aplicación Web:** [https://limpieza-correos.onrender.com](https://limpieza-correos.onrender.com)
* **Documentación Interactiva (Swagger UI):** [https://limpieza-correos.onrender.com/docs](https://limpieza-correos.onrender.com/docs)

---

## ✨ Características Principales

* **Detección automática de columnas:** Carga cualquier archivo Excel y selecciona la columna que contiene los correos.
* **Archivo de prueba integrado:** Incluye un botón para descargar un Excel de ejemplo (`Base_Correos_Prueba.xlsx`) y probar la herramienta al instante.
* **Motor configurable de reglas:**
  * **Dominios autorizados:** Activa, desactiva o agrega nuevos dominios permitidos (ej. `unad.edu.co`, `empresa.com`).
  * **Corrección automática de errores (typos):** Corrige fallos tipográficos frecuentes como `gamil.com` → `gmail.com`, `hotmal.com` → `hotmail.com`, `outlook.con` → `outlook.com`.
* **Reportes descargables en Excel:** Entrega por separado:
  1. `Correos_Validos_Limpios.xlsx` — Registros listos para usar.
  2. `Correos_Invalidos_Vacios.xlsx` — Registros rechazados con el motivo exacto del error.
* **Resumen de métricas:** Muestra el total de registros, válidos, inválidos y corregidos/normalizados.
* **Privacidad y seguridad:** Todo el procesamiento de los archivos Excel se realiza **en memoria (`BytesIO`)**. La aplicación **no almacena, no guarda ni comparte** los datos de los archivos subidos.
* **Conteo de uso anónimo:** Registra visitantes únicos y eventos de procesamiento mediante hashing SHA-256 (`IP + User-Agent`) sin exponer datos personales.

---

## 📖 Documentación de la API (Swagger UI)

La API RESTful construida con **FastAPI** genera documentación interactiva automática con **Swagger UI / OpenAPI**, desde la cual puedes explorar y probar cada endpoint directamente en el navegador:

* **Swagger UI:** `/docs` → [`https://limpieza-correos.onrender.com/docs`](https://limpieza-correos.onrender.com/docs)
* **ReDoc:** `/redoc` → [`https://limpieza-correos.onrender.com/redoc`](https://limpieza-correos.onrender.com/redoc)

### Endpoints Principales

| Método | Ruta | Descripción |
| :--- | :--- | :--- |
| `GET` | `/` | Sirve la interfaz web principal. |
| `GET` | `/api/configuracion` | Obtiene la lista de dominios y reglas de corrección. |
| `GET` | `/api/ejemplo-excel` | Descarga un archivo Excel de prueba. |
| `POST` | `/api/dominios` | Agrega un nuevo dominio autorizado. |
| `DELETE` | `/api/dominios/{dominio}` | Elimina un dominio personalizado (no básico). |
| `POST` | `/api/correcciones` | Agrega una nueva regla de corrección (`typo` → `correcto`). |
| `DELETE` | `/api/correcciones/{typo}` | Elimina una regla de corrección personalizada. |
| `POST` | `/api/columnas` | Lee y devuelve los nombres de las columnas de un Excel. |
| `POST` | `/api/procesar` | Limpia, valida y devuelve los Excel resultantes en Base64 + métricas. |
| `GET` | `/api/visitas` | Consulta el total de usuarios únicos y eventos registrados. |
| `POST` | `/api/visitas/registrar` | Registra una visita anónima. |

---

## 🛠️ Stack Tecnológico

* **Backend:** Python, FastAPI, Uvicorn, Pydantic
* **Procesamiento de Datos:** pandas, openpyxl
* **Frontend:** HTML5, CSS3, Bootstrap 5, JavaScript (Fetch API)
* **Control de Versiones & Despliegue:** Git, GitHub, Render

---

## 📂 Estructura del Proyecto

```text
Back/
├── .gitignore
└── limpiador_correos/
    ├── app.py                  # Servidor FastAPI y endpoints REST
    ├── requirements.txt        # Dependencias del proyecto
    ├── core/
    │   └── cleaner.py          # Lógica de normalización y validación con pandas
    ├── data/
    │   ├── dominios.json       # Catálogo de dominios y reglas de corrección
    │   └── uso_historico.json  # Métricas anónimas de uso (generado en ejecución)
    └── static/
        ├── index.html          # Interfaz principal
        ├── css/                # Estilos personalizados
        └── js/
            └── app.js          # Lógica del cliente y consumo de la API
