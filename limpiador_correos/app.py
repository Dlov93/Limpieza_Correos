
import base64
from pathlib import Path
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.cleaner import (
    ErrorValidacionExcel,
    cargar_configuracion,
    guardar_configuracion,
    obtener_columnas_excel,
    procesar_excel,
)

BASE_DIR = Path(__file__).resolve().parent
RUTA_JSON = BASE_DIR / "data" / "dominios.json"
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="Limpiador y Validador de Correos")

# Servir archivos estáticos (CSS, JS, imágenes)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class NuevoDominioRequest(BaseModel):
    dominio: str


class NuevaCorreccionRequest(BaseModel):
    typo: str
    dominio_correcto: str


@app.get("/")
def servir_inicio():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/configuracion")
def obtener_config():
    try:
        return cargar_configuracion(RUTA_JSON)
    except ErrorValidacionExcel as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/dominios")
def agregar_dominio(datos: NuevoDominioRequest):
    dominio = datos.dominio.strip().lower()
    if not dominio or "." not in dominio or "@" in dominio:
        raise HTTPException(
            status_code=400,
            detail="Ingresa un dominio válido sin '@' (ej. empresa.com.co)."
        )

    try:
        config = cargar_configuracion(RUTA_JSON)
        if dominio not in config["dominios_validos"]:
            config["dominios_validos"].append(dominio)
            config["dominios_validos"].sort()
            guardar_configuracion(RUTA_JSON, config)
        return {"mensaje": f"Dominio '{dominio}' agregado.", "config": config}
    except ErrorValidacionExcel as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/correcciones")
def agregar_correccion(datos: NuevaCorreccionRequest):
    typo = datos.typo.strip().lower()
    correcto = datos.dominio_correcto.strip().lower()

    if not typo or not correcto or "@" in typo or "@" in correcto:
        raise HTTPException(
            status_code=400,
            detail="Escribe ambos dominios sin '@' (ej. gamil.com -> gmail.com)."
        )

    try:
        config = cargar_configuracion(RUTA_JSON)
        config["correcciones"][typo] = correcto
        if correcto not in config["dominios_validos"]:
            config["dominios_validos"].append(correcto)
            config["dominios_validos"].sort()
        guardar_configuracion(RUTA_JSON, config)
        return {"mensaje": f"Regla '{typo} -> {correcto}' guardada.", "config": config}
    except ErrorValidacionExcel as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/columnas")
async def leer_columnas(archivo: UploadFile = File(...)):
    if not archivo.filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(
            status_code=400,
            detail="Formato incorrecto: solo se permiten archivos Excel (.xlsx o .xls)."
        )
    contenido = await archivo.read()
    try:
        columnas = obtener_columnas_excel(contenido)
        return {"columnas": columnas}
    except ErrorValidacionExcel as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        raise HTTPException(status_code=500, detail="Ocurrió un error inesperado al leer el archivo.")


@app.post("/api/procesar")
async def procesar_archivo(
    archivo: UploadFile = File(...),
    columna_correo: str = Form("")
):
    if not archivo.filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(
            status_code=400,
            detail="Formato incorrecto: solo se permiten archivos Excel (.xlsx o .xls)."
        )
    contenido = await archivo.read()
    try:
        buf_validos, buf_invalidos, resumen = procesar_excel(
            contenido, columna_correo, RUTA_JSON
        )
    except ErrorValidacionExcel as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        raise HTTPException(status_code=500, detail="Error interno al procesar los datos del Excel.")

    return {
        "resumen": resumen,
        "archivo_validos": base64.b64encode(buf_validos.getvalue()).decode("utf-8"),
        "archivo_invalidos": base64.b64encode(buf_invalidos.getvalue()).decode("utf-8"),
    }