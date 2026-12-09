import json
import re
import unicodedata
from difflib import get_close_matches
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile
import pandas as pd

EMAIL_REGEX = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$")


class ErrorValidacionExcel(Exception):
    """Excepción personalizada para errores controlados de cara al usuario."""
    pass


def cargar_configuracion(ruta_json: Path) -> dict:
    try:
        with open(ruta_json, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        raise ErrorValidacionExcel(
            "No se encontró el archivo de configuración 'dominios.json'. Verifica la carpeta 'data'."
        )
    except json.JSONDecodeError:
        raise ErrorValidacionExcel(
            "El archivo 'dominios.json' tiene un formato inválido. Revisa que no falten comas o llaves."
        )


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


def procesar_excel(
    archivo_bytes: bytes,
    columna_correo: str,
    ruta_json: Path
) -> tuple[BytesIO, BytesIO, dict]:
    # 1. Validar que haya seleccionado o escrito un nombre de columna
    if not columna_correo or not columna_correo.strip():
        raise ErrorValidacionExcel("Debes seleccionar o escribir el nombre de la columna de correos.")

    # 2. Validar el archivo
    if not archivo_bytes:
        raise ErrorValidacionExcel("El archivo Excel está vacío.")

    config = cargar_configuracion(ruta_json)
    dominios_validos = set(config["dominios_validos"])
    correcciones = config["correcciones"]

    try:
        df = pd.read_excel(BytesIO(archivo_bytes), dtype=str)
    except (ValueError, BadZipFile, Exception):
        raise ErrorValidacionExcel(
            "No se pudo abrir el archivo. Asegúrate de que sea un Excel real (.xlsx o .xls) y no esté abierto o dañado."
        )

    if df.empty:
        raise ErrorValidacionExcel("El archivo Excel tiene encabezados, pero no contiene ninguna fila con datos.")

    # Normalizar encabezados igual que en obtener_columnas_excel
    columnas_normalizadas = []
    for idx, col in enumerate(df.columns, start=1):
        nombre = str(col).strip()
        if not nombre or nombre.startswith("Unnamed:"):
            columnas_normalizadas.append(f"Columna {idx} (Sin nombre)")
        else:
            columnas_normalizadas.append(nombre)
    df.columns = columnas_normalizadas

    columna_objetivo = columna_correo.strip()

    # 3. Validar que la columna exista
    if columna_objetivo not in df.columns:
        raise ErrorValidacionExcel(
            f"No se encontró la columna '{columna_objetivo}'. "
            f"Revisa que el nombre coincida exactamente con alguna de estas: {', '.join(df.columns)}"
        )

    filas_validas = []
    filas_invalidas = []
    corregidos_count = 0

    for _, fila in df.iterrows():
        fila_dict = fila.to_dict()
        correo_original = fila_dict.get(columna_objetivo, "")
        correo_limpio = normalizar_texto(correo_original)

        if not correo_limpio:
            fila_dict["Motivo_Invalidez"] = "Correo vacío"
            filas_invalidas.append(fila_dict)
            continue

        if correo_limpio.count("@") != 1:
            fila_dict["Motivo_Invalidez"] = "Formato sin @ o con múltiples @"
            filas_invalidas.append(fila_dict)
            continue

        usuario, dominio = correo_limpio.split("@")
        dominio_corregido = corregir_dominio(dominio, list(dominios_validos), correcciones)
        correo_final = f"{usuario}@{dominio_corregido}"

        if not EMAIL_REGEX.match(correo_final):
            fila_dict["Motivo_Invalidez"] = "Caracteres o estructura inválida"
            filas_invalidas.append(fila_dict)
            continue

        if dominio_corregido not in dominios_validos:
            fila_dict["Motivo_Invalidez"] = f"Dominio no autorizado ({dominio_corregido})"
            filas_invalidas.append(fila_dict)
            continue

        if correo_final != str(correo_original).strip():
            corregidos_count += 1

        fila_dict[columna_objetivo] = correo_final
        filas_validas.append(fila_dict)

    df_validos = pd.DataFrame(filas_validas, columns=df.columns)
    df_invalidos = pd.DataFrame(
        filas_invalidas,
        columns=list(df.columns) + ["Motivo_Invalidez"]
    )

    buffer_validos = BytesIO()
    with pd.ExcelWriter(buffer_validos, engine="openpyxl") as writer:
        df_validos.to_excel(writer, index=False, sheet_name="Correos_Validos")
    buffer_validos.seek(0)

    buffer_invalidos = BytesIO()
    with pd.ExcelWriter(buffer_invalidos, engine="openpyxl") as writer:
        df_invalidos.to_excel(writer, index=False, sheet_name="Correos_Invalidos")
    buffer_invalidos.seek(0)

    resumen = {
        "total_registros": len(df),
        "validos": len(df_validos),
        "invalidos": len(df_invalidos),
        "corregidos_o_normalizados": corregidos_count,
    }

    return buffer_validos, buffer_invalidos, resumen