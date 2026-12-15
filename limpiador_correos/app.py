
import base64
import re
import json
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

@app.post("/api/dominios")
def agregar_dominio(item: NuevoDominioRequest):
    try:
        dominio = limpiar_y_validar_dominio(item.dominio, es_typo=False)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    config = cargar_configuracion(RUTA_JSON)
    lista_actual = config.get("dominios", [])

    if len(lista_actual) >= LIMITE_DOMINIOS:
        raise HTTPException(status_code=400, detail="Se alcanzó el límite máximo de dominios en el catálogo.")

    if any(d["dominio"] == dominio for d in lista_actual):
        raise HTTPException(status_code=400, detail=f"El dominio '{dominio}' ya existe en la lista.")

    if dominio in config.get("correcciones", {}):
        raise HTTPException(
            status_code=400,
            detail=f"'{dominio}' está registrado como error tipográfico hacia '{config['correcciones'][dominio]}'."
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

    if len(config["correcciones"]) >= LIMITE_CORRECCIONES:
        raise HTTPException(status_code=400, detail="Se alcanzó el límite máximo de reglas de corrección.")

    if typo in config["dominios_validos"]:
        raise HTTPException(
            status_code=400,
            detail=f"No se puede redirigir '{typo}' porque ya es un dominio autorizado."
        )

    config["correcciones"][typo] = correcto
    guardar_configuracion(RUTA_JSON, config)

    return {"mensaje": f"Regla '{typo} -> {correcto}' guardada.", "config": config}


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


@app.post("/api/procesar")
async def procesar_archivo(
    archivo: UploadFile = File(...),
    columna_correo: str = Form(""),
    dominios_seleccionados: str = Form("[]"),
):
    if not archivo.filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(
            status_code=400,
            detail="Formato incorrecto: solo se permiten archivos Excel (.xlsx o .xls)."
        )

    try:
        lista_dominios = json.loads(dominios_seleccionados)
        if not isinstance(lista_dominios, list):
            raise ValueError()
    except Exception:
        raise HTTPException(status_code=400, detail="Lista de dominios seleccionados inválida.")

    if not lista_dominios:
        raise HTTPException(status_code=400, detail="Marca al menos un dominio en la sección de Personalización.")

    contenido = await archivo.read()
    try:
        buf_validos, buf_invalidos, resumen = procesar_excel(
            contenido, columna_correo, RUTA_JSON, dominios_activos=lista_dominios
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