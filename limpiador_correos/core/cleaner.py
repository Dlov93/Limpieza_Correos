import io
import json
import re
import unicodedata
from difflib import get_close_matches
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile
import pandas as pd

EMAIL_REGEX = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$")
REGEX_CORREO_FINAL = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,12}$")


class ErrorValidacionExcel(Exception):
    """Excepción personalizada para errores controlados de cara al usuario."""
    pass


def cargar_configuracion(ruta_json: Path) -> dict:
    if not ruta_json.exists():
        raise ErrorValidacionExcel(f"No se encontró el archivo de configuración en {ruta_json}")
    with open(ruta_json, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 1. Compatibilidad si dominios aún está en formato lista vieja (dominios_validos)
    if "dominios" not in data and "dominios_validos" in data:
        basicos_defecto = {
            "gmail.com", "hotmail.com", "hotmail.es", "outlook.com",
            "outlook.es", "yahoo.com", "yahoo.es", "icloud.com", "live.com"
        }
        data["dominios"] = [
            {"dominio": d, "basico": d in basicos_defecto}
            for d in data["dominios_validos"]
        ]

    # 2. Compatibilidad si correcciones aún está en formato diccionario viejo
    if isinstance(data.get("correcciones"), dict):
        data["correcciones"] = [
            {"typo": k, "correcto": v, "basico": True}
            for k, v in data["correcciones"].items()
        ]
    return data


def guardar_configuracion(ruta_json: Path, data: dict) -> None:
    try:
        with open(ruta_json, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        raise ErrorValidacionExcel(f"No se pudieron guardar los cambios en dominios.json: {str(e)}")


def obtener_columnas_excel(archivo_bytes: bytes) -> list[str]:
    """Lee los encabezados del Excel y detecta archivos corruptos o sin columnas."""
    if not archivo_bytes:
        raise ErrorValidacionExcel("El archivo seleccionado está completamente vacío (0 bytes).")

    try:
        df_headers = pd.read_excel(BytesIO(archivo_bytes), nrows=0)
    except (ValueError, BadZipFile, Exception):
        raise ErrorValidacionExcel(
            "El archivo no es un Excel válido (.xlsx o .xls) o está dañado/protegido con contraseña."
        )

    if len(df_headers.columns) == 0:
        raise ErrorValidacionExcel("La primera hoja del archivo Excel está vacía y no tiene columnas.")

    # Limpiamos espacios y etiquetamos columnas que venían sin título en el Excel
    columnas_limpias = []
    for idx, col in enumerate(df_headers.columns, start=1):
        nombre = str(col).strip()
        if not nombre or nombre.startswith("Unnamed:"):
            columnas_limpias.append(f"Columna {idx} (Sin nombre)")
        else:
            columnas_limpias.append(nombre)

    return columnas_limpias


def normalizar_texto(valor) -> str:
    if pd.isna(valor):
        return ""
    texto = str(valor).strip().lower()
    texto = re.sub(r"\s+", "", texto)
    texto = "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )
    texto = texto.strip(".,;:")
    return texto


def corregir_dominio(dominio: str, dominios_validos: list, correcciones: dict) -> str:
    if dominio in dominios_validos:
        return dominio
    if dominio in correcciones:
        return correcciones[dominio]
    coincidencias = get_close_matches(dominio, dominios_validos, n=1, cutoff=0.82)
    if coincidencias:
        return coincidencias[0]
    return dominio


def _extraer_mapa_correcciones(raw_correcciones) -> dict[str, str]:
    mapa: dict[str, str] = {}
    if isinstance(raw_correcciones, dict):
        for k, v in raw_correcciones.items():
            if isinstance(k, str) and isinstance(v, str) and k.strip() and v.strip():
                mapa[k.strip().lower()] = v.strip().lower()
    elif isinstance(raw_correcciones, list):
        for item in raw_correcciones:
            if isinstance(item, dict):
                typo = str(item.get("typo", "")).strip().lower()
                correcto = str(item.get("correcto", "")).strip().lower()
                if typo and correcto:
                    mapa[typo] = correcto
    return mapa


def limpiar_correo_individual(valor_crudo, correcciones: dict, dominios_permitidos: set) -> tuple[str, bool, bool, str]:
    """
    Limpia, normaliza y valida un correo individual.
    Retorna: (correo_final, es_valido, fue_modificado, motivo_rechazo)
    """
    if pd.isna(valor_crudo):
        return "", False, False, "Celda vacía"

    original = str(valor_crudo).strip()
    if not original or original.lower() in {"nan", "none", "null", "n/a", "-"}:
        return "", False, False, "Celda vacía o sin dato"

    # 1. Minúsculas, quitar espacios internos y tildes/diacríticos
    limpio = original.lower().replace(" ", "")
    limpio = "".join(
        c for c in unicodedata.normalize("NFD", limpio)
        if unicodedata.category(c) != "Mn"
    )
    # Quitar comas o puntos sobrantes al inicio/final
    limpio = limpio.strip(".,;:")

    if "@" not in limpio or limpio.count("@") != 1:
        return limpio, False, limpio != original, "Formato sin '@' único"

    usuario, dominio = limpio.split("@", 1)

    if not usuario or not dominio:
        return limpio, False, limpio != original, "Usuario o dominio vacío"

    # 2. Aplicar regla de corrección de dominio si existe
    if dominio in correcciones:
        dominio = correcciones[dominio]

    correo_final = f"{usuario}@{dominio}"
    fue_modificado = correo_final != original

    # 3. Validar sintaxis general
    if not REGEX_CORREO_FINAL.match(correo_final):
        return correo_final, False, fue_modificado, "Sintaxis de correo inválida"

    # 4. Validar que el dominio esté dentro de los chuleados por el usuario
    if dominio not in dominios_permitidos:
        return correo_final, False, fue_modificado, f"Dominio no autorizado ({dominio})"

    return correo_final, True, fue_modificado, ""


def procesar_excel(
    contenido_bytes: bytes,
    columna_correo: str,
    ruta_json: Path,
    dominios_activos: list[str] | None = None,
    correcciones_activas: dict[str, str] | None = None,
):
    config = cargar_configuracion(ruta_json)

    # Dominios permitidos: los seleccionados en el frontend o, en su defecto, los básicos
    if dominios_activos is not None:
        dominios_permitidos = {str(d).strip().lower() for d in dominios_activos if str(d).strip()}
    else:
        dominios_permitidos = {
            str(item["dominio"]).strip().lower()
            for item in config.get("dominios", [])
            if item.get("basico") and item.get("dominio")
        }

    if not dominios_permitidos:
        raise ErrorValidacionExcel("Debes seleccionar al menos un dominio permitido antes de procesar.")

    # Correcciones activas: las seleccionadas en el frontend o, en su defecto, las básicas/configuradas
    if correcciones_activas is not None:
        correcciones = _extraer_mapa_correcciones(correcciones_activas)
    else:
        raw_corr = config.get("correcciones", [])
        if isinstance(raw_corr, list):
            basicas = [c for c in raw_corr if isinstance(c, dict) and c.get("basico")]
            correcciones = _extraer_mapa_correcciones(basicas if basicas else raw_corr)
        else:
            correcciones = _extraer_mapa_correcciones(raw_corr)

    # Leer el archivo Excel desde bytes
    try:
        df = pd.read_excel(io.BytesIO(contenido_bytes), dtype=str)
    except Exception as e:
        raise ErrorValidacionExcel(f"No se pudo leer el archivo Excel: {e}")

    if df.empty:
        raise ErrorValidacionExcel("El archivo Excel está vacío.")

    if columna_correo not in df.columns:
        raise ErrorValidacionExcel(f"La columna '{columna_correo}' no existe en el archivo.")

    filas_validas = []
    filas_invalidas = []
    total_corregidos = 0

    for _, fila in df.iterrows():
        fila_dict = fila.to_dict()
        correo_limpio, es_valido, fue_modificado, motivo = limpiar_correo_individual(
            fila_dict.get(columna_correo),
            correcciones,
            dominios_permitidos
        )

        if fue_modificado and es_valido:
            total_corregidos += 1

        if es_valido:
            fila_dict[columna_correo] = correo_limpio
            filas_validas.append(fila_dict)
        else:
            fila_dict["Motivo_Rechazo"] = motivo
            filas_invalidas.append(fila_dict)

    df_validos = pd.DataFrame(filas_validas, columns=df.columns)
    columnas_invalidos = list(df.columns) + ["Motivo_Rechazo"]
    df_invalidos = pd.DataFrame(filas_invalidas, columns=columnas_invalidos)

    # Exportar ambos DataFrames a buffers de memoria en formato .xlsx
    buf_validos = io.BytesIO()
    with pd.ExcelWriter(buf_validos, engine="openpyxl") as writer:
        df_validos.to_excel(writer, index=False, sheet_name="Validos")
    buf_validos.seek(0)

    buf_invalidos = io.BytesIO()
    with pd.ExcelWriter(buf_invalidos, engine="openpyxl") as writer:
        df_invalidos.to_excel(writer, index=False, sheet_name="Invalidos")
    buf_invalidos.seek(0)

    resumen = {
        "total_registros": len(df),
        "validos": len(df_validos),
        "invalidos": len(df_invalidos),
        "corregidos_o_normalizados": total_corregidos,
    }

    return buf_validos, buf_invalidos, resumen