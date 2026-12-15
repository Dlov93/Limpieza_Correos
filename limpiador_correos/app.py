
import base64
from pathlib import Path
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import io
import pandas as pd
from fastapi.responses import FileResponse, StreamingResponse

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

STATS_PATH = BASE_DIR / "data" / "stats.json"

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

@app.get("/api/ejemplo-excel")
def descargar_excel_ejemplo():
    datos_prueba = [
        {"Nombre_Completo": "Camila Andrea Gómez", "Documento": "1094882110", "Correo_Electronico": "CAMILA.GOMEZ@GAMIL.COM", "Ciudad": "Palmira"},
        {"Nombre_Completo": "Julián David Martínez", "Documento": "1112459081", "Correo_Electronico": "  julian.martinez@hotmal.com  ", "Ciudad": "Cali"},
        {"Nombre_Completo": "Sofía Valentina Ríos", "Documento": "1005892341", "Correo_Electronico": "sofía.ríos@outlook.con", "Ciudad": "Bogotá"},
        {"Nombre_Completo": "Andrés Felipe Torres", "Documento": "1144098123", "Correo_Electronico": "andres.torres@gmail.com", "Ciudad": "Medellín"},
        {"Nombre_Completo": "Laura María Castillo", "Documento": "1088345120", "Correo_Electronico": "laura.castillo@yaho.com", "Ciudad": "Pereira"},
        {"Nombre_Completo": "Carlos Eduardo Pérez", "Documento": "1006123987", "Correo_Electronico": "carlos.perezsinarroba.com", "Ciudad": "Barranquilla"},
        {"Nombre_Completo": "Natalia Jiménez", "Documento": "1113678902", "Correo_Electronico": "", "Ciudad": "Palmira"},
        {"Nombre_Completo": "Mateo Vargas", "Documento": "1098765432", "Correo_Electronico": "mateo.vargas@dominioinventado123.xyz", "Ciudad": "Bucaramanga"},
        {"Nombre_Completo": "Valentina Castro", "Documento": "1102345678", "Correo_Electronico": "valen castro@gmail.com", "Ciudad": "Cartagena"},
        {"Nombre_Completo": "Daniela Morales", "Documento": "1007654321", "Correo_Electronico": "daniela.morales@outlook.es", "Ciudad": "Manizales"},
    ]

    df_ejemplo = pd.DataFrame(datos_prueba)
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df_ejemplo.to_excel(writer, index=False, sheet_name="Base_Prueba")
    buffer.seek(0)

    headers = {
        "Content-Disposition": 'attachment; filename="Base_Correos_Prueba.xlsx"'
    }
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=headers,
    )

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
def leer_contador() -> int:
    if not STATS_PATH.exists():
        STATS_PATH.write_text('{"usuarios": 1}', encoding="utf-8")
        return 1
    try:
        data = json.loads(STATS_PATH.read_text(encoding="utf-8"))
        return int(data.get("usuarios", 1))
    except Exception:
        return 1

@app.get("/api/visitas")
def obtener_visitas():
    return {"usuarios": leer_contador()}

@app.post("/api/visitas/registrar")
def registrar_visita():
    total = leer_contador() + 1
    STATS_PATH.write_text(json.dumps({"usuarios": total}, indent=2), encoding="utf-8")
    return {"usuarios": total}