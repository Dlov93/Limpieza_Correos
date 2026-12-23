import base64
import json
import re
from pathlib import Path
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import io
import pandas as pd
from fastapi.responses import FileResponse, StreamingResponse
import hashlib
from datetime import datetime, timezone
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile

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
# Reglas de validación anti-basura
REGEX_DOMINIO = re.compile(
    r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,12}$"
)
REGEX_TYPO = re.compile(
    r"^[a-z0-9][a-z0-9.-]{1,80}[a-z0-9]$"
)
LIMITE_DOMINIOS = 200
LIMITE_CORRECCIONES = 300

app = FastAPI(title="Limpiador y Validador de Correos")

# Servir archivos estáticos (CSS, JS, imágenes)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class NuevoDominioRequest(BaseModel):
    dominio: str


class NuevaCorreccionRequest(BaseModel):
    typo: str
    dominio_correcto: str


def limpiar_y_validar_dominio(valor: str, es_typo: bool = False) -> str:
    if not valor or not isinstance(valor, str):
        raise ValueError("El campo no puede estar vacío.")

    limpio = valor.strip().lower()

    if "@" in limpio or "/" in limpio or " " in limpio or ".." in limpio:
        raise ValueError("Ingresa solo el dominio sin '@', espacios ni rutas (ej. gmail.com).")

    if len(limpio) > 100:
        raise ValueError("El dominio es demasiado largo (máximo 100 caracteres).")

    if es_typo:
        if "." not in limpio or not REGEX_TYPO.match(limpio):
            raise ValueError("El dominio mal escrito no tiene un formato válido (ej. gamil.com).")
    else:
        if not REGEX_DOMINIO.match(limpio):
            raise ValueError("Dominio inválido. Usa un formato real como 'empresa.com' o 'unad.edu.co'.")

    return limpio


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
def agregar_dominio(item: NuevoDominioRequest):
    try:
        dominio = limpiar_y_validar_dominio(item.dominio, es_typo=False)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    config = cargar_configuracion(RUTA_JSON)
    lista_actual = config.get("dominios", [])
    lista_correcciones = config.get("correcciones", [])

    if len(lista_actual) >= LIMITE_DOMINIOS:
        raise HTTPException(status_code=400, detail="Se alcanzó el límite máximo de dominios en el catálogo.")

    if any(d["dominio"] == dominio for d in lista_actual):
        raise HTTPException(status_code=400, detail=f"El dominio '{dominio}' ya existe en la lista.")

    regla_existente = next((c for c in lista_correcciones if c["typo"] == dominio), None)
    if regla_existente:
        raise HTTPException(
            status_code=400,
            detail=f"'{dominio}' está registrado como error tipográfico hacia '{regla_existente['correcto']}'."
        )

    # Se guarda como NO básico (desmarcado por defecto para otros usuarios)
    lista_actual.append({"dominio": dominio, "basico": False})
    lista_actual.sort(key=lambda x: (not x["basico"], x["dominio"]))
    config["dominios"] = lista_actual

    guardar_configuracion(RUTA_JSON, config)
    return {
        "mensaje": f"Dominio '{dominio}' agregado y chuleado para tu sesión.",
        "dominio_agregado": dominio,
        "config": config,
    }


@app.delete("/api/dominios/{dominio}")
def eliminar_dominio(dominio: str):
    dom_limpio = dominio.strip().lower()
    config = cargar_configuracion(RUTA_JSON)
    lista_actual = config.get("dominios", [])

    encontrado = next((d for d in lista_actual if d["dominio"] == dom_limpio), None)
    if not encontrado:
        raise HTTPException(status_code=404, detail="Dominio no encontrado.")

    if encontrado.get("basico"):
        raise HTTPException(status_code=403, detail="Los dominios básicos del sistema no se pueden eliminar.")

    config["dominios"] = [d for d in lista_actual if d["dominio"] != dom_limpio]
    guardar_configuracion(RUTA_JSON, config)
    return {"mensaje": f"Dominio '{dom_limpio}' eliminado.", "config": config}


@app.post("/api/correcciones")
def agregar_correccion(item: NuevaCorreccionRequest):
    try:
        typo = limpiar_y_validar_dominio(item.typo, es_typo=True)
        correcto = limpiar_y_validar_dominio(item.dominio_correcto, es_typo=False)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if typo == correcto:
        raise HTTPException(status_code=400, detail="El dominio mal escrito y el correcto no pueden ser iguales.")

    config = cargar_configuracion(RUTA_JSON)
    lista_dominios = config.get("dominios", [])
    lista_correcciones = config.get("correcciones", [])

    if len(lista_correcciones) >= LIMITE_CORRECCIONES:
        raise HTTPException(status_code=400, detail="Se alcanzó el límite máximo de reglas de corrección.")

    if any(d["dominio"] == typo for d in lista_dominios):
        raise HTTPException(
            status_code=400,
            detail=f"No se puede redirigir '{typo}' porque ya está registrado como dominio autorizado."
        )

    if any(c["typo"] == typo for c in lista_correcciones):
        raise HTTPException(status_code=400, detail=f"La regla para '{typo}' ya existe en el listado.")

    # Se guarda como NO básico (desmarcado por defecto para otros usuarios)
    lista_correcciones.append({
        "typo": typo,
        "correcto": correcto,
        "basico": False,
    })
    lista_correcciones.sort(key=lambda x: (not x["basico"], x["typo"]))
    config["correcciones"] = lista_correcciones

    guardar_configuracion(RUTA_JSON, config)
    return {
        "mensaje": f"Regla '{typo} -> {correcto}' agregada y activada para tu sesión.",
        "typo_agregado": typo,
        "config": config,
    }


@app.delete("/api/correcciones/{typo}")
def eliminar_correccion(typo: str):
    typo_limpio = typo.strip().lower()
    config = cargar_configuracion(RUTA_JSON)
    lista_correcciones = config.get("correcciones", [])

    encontrada = next((c for c in lista_correcciones if c["typo"] == typo_limpio), None)
    if not encontrada:
        raise HTTPException(status_code=404, detail="Regla de corrección no encontrada.")

    if encontrada.get("basico"):
        raise HTTPException(status_code=403, detail="Las reglas básicas del sistema no se pueden eliminar.")

    config["correcciones"] = [c for c in lista_correcciones if c["typo"] != typo_limpio]
    guardar_configuracion(RUTA_JSON, config)
    return {"mensaje": f"Regla '{typo_limpio}' eliminada.", "config": config}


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
    request: Request,
    archivo: UploadFile = File(...),
    columna_correo: str = Form(""),
    dominios_seleccionados: str = Form("[]"),
    correcciones_seleccionadas: str = Form("{}"),
):
    if not archivo.filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(
            status_code=400,
            detail="Formato incorrecto: solo se permiten archivos Excel (.xlsx o .xls)."
        )

    try:
        lista_dominios = json.loads(dominios_seleccionados)
        mapa_correcciones = json.loads(correcciones_seleccionadas)
        if not isinstance(lista_dominios, list) or not isinstance(mapa_correcciones, dict):
            raise ValueError()
    except Exception:
        raise HTTPException(status_code=400, detail="Configuración de reglas seleccionada inválida.")

    if not lista_dominios:
        raise HTTPException(status_code=400, detail="Marca al menos un dominio en la sección de Personalización.")

    contenido = await archivo.read()
    try:
        buf_validos, buf_invalidos, resumen = procesar_excel(
            contenido,
            columna_correo,
            RUTA_JSON,
            dominios_activos=lista_dominios,
            correcciones_activas=mapa_correcciones,
        )
    except ErrorValidacionExcel as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        raise HTTPException(status_code=500, detail="Error interno al procesar los datos del Excel.")

    registrar_uso(request, "procesar_excel")
    
    total_filas = resumen.get("total", None) if isinstance(resumen, dict) else None 
    registrar_uso(request, "procesar_excel", total_filas=total_filas)
    
    return {
        "resumen": resumen,
        "archivo_validos": base64.b64encode(buf_validos.getvalue()).decode("utf-8"),
        "archivo_invalidos": base64.b64encode(buf_invalidos.getvalue()).decode("utf-8"),
        
    }
HISTORICO_PATH = BASE_DIR / "data" / "uso_historico.json"

def _hash_visitante(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        ip = forwarded.split(",")[0].strip()
    else:
        ip = request.client.host if request.client else ""
    ua = request.headers.get("user-agent", "")
    raw = f"{ip}|{ua}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def _cargar_historico() -> dict:
    HISTORICO_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not HISTORICO_PATH.exists():
        data = {"usuarios_unicos": [], "eventos": []}
        HISTORICO_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return data
    try:
        data = json.loads(HISTORICO_PATH.read_text(encoding="utf-8"))
        if "usuarios_unicos" not in data:
            data["usuarios_unicos"] = []
        if "eventos" not in data:
            data["eventos"] = []
        return data
    except Exception:
        return {"usuarios_unicos": [], "eventos": []}


def registrar_uso(request: Request, evento: str, total_filas: int | None = None) -> int:
    data = _cargar_historico()
    vh = _hash_visitante(request)
    if vh not in data["usuarios_unicos"]:
        data["usuarios_unicos"].append(vh)

    registro = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "evento": evento,
        "visitor": vh,
    }
    if total_filas is not None:
        registro["total_filas"] = total_filas

    data["eventos"].append(registro)
    HISTORICO_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(data["usuarios_unicos"])


@app.get("/api/visitas")
def obtener_visitas():
    data = _cargar_historico()
    return {
        "usuarios": len(data["usuarios_unicos"]),
        "total_eventos": len(data["eventos"]),
    }


@app.post("/api/visitas/registrar")
def registrar_visita(request: Request):
    total = registrar_uso(request, "visita")
    return {"usuarios": total}