"""Indexa y lee los archivos JSON "sidecar" de Google Takeout
(p. ej. 'IMG_1234.jpg.json' o 'IMG_1234.jpg.supplemental-metadata.json')
para completar metadatos que PhotoPrism no tenga (fecha, GPS, descripción,
personas etiquetadas, favoritos).

Estos archivos pueden estar repartidos en varias carpetas (cada carpeta de
un álbum exportado por Takeout suele traer sus propios .json), por eso el
índice se construye recorriendo recursivamente una lista de directorios.
"""

import json
import logging
import os
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

_SIDECAR_SUFFIXES = (".supplemental-metadata", ".suppl")


def _normalize(name):
    return os.path.basename(name).strip().lower()


def _strip_edited_suffix(name):
    base, ext = os.path.splitext(name)
    if base.endswith("-edited"):
        return base[: -len("-edited")] + ext
    return name


def build_sidecar_index(root_dirs):
    """Recorre root_dirs buscando JSON de Google Takeout.

    Devuelve un dict {nombre_archivo_normalizado: ruta_al_json} que permite
    encontrar el sidecar correspondiente a una foto a partir de su nombre de
    archivo original.
    """
    index = {}
    total_json = 0

    for root_dir in root_dirs:
        if not os.path.isdir(root_dir):
            logger.warning("Directorio de sidecars no encontrado: %s", root_dir)
            continue

        for dirpath, _dirnames, filenames in os.walk(root_dir):
            for fname in filenames:
                if not fname.lower().endswith(".json"):
                    continue
                json_path = os.path.join(dirpath, fname)
                total_json += 1

                stem = fname[: -len(".json")]
                for suffix in _SIDECAR_SUFFIXES:
                    if stem.lower().endswith(suffix):
                        stem = stem[: -len(suffix)]
                        break

                keys = {_normalize(stem), _normalize(_strip_edited_suffix(stem))}

                # El campo "title" del JSON suele conservar el nombre
                # original completo, incluso cuando Takeout truncó el
                # nombre del propio archivo .json.
                title = _read_title(json_path)
                if title:
                    keys.add(_normalize(title))
                    keys.add(_normalize(_strip_edited_suffix(title)))

                for key in keys:
                    if key and key not in index:
                        index[key] = json_path

    logger.info(
        "Sidecars de Takeout: %d archivos .json encontrados, %d nombres indexados",
        total_json, len(index),
    )
    return index


def _read_title(json_path):
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        logger.debug("No se pudo leer %s: %s", json_path, e)
        return None
    return data.get("title")


def find_sidecar(filename, index):
    """Busca en el índice el sidecar correspondiente a 'filename' y devuelve
    sus metadatos ya parseados, o None si no hay coincidencia."""
    if not filename or not index:
        return None

    for candidate in (_normalize(filename), _normalize(_strip_edited_suffix(filename))):
        json_path = index.get(candidate)
        if json_path:
            return parse_sidecar(json_path)

    return None


def parse_sidecar(json_path):
    """Extrae fecha de captura, GPS, descripción, personas y favorito de un
    JSON de Google Takeout."""
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        logger.debug("No se pudo leer %s: %s", json_path, e)
        return None

    result = {}

    taken = data.get("photoTakenTime") or data.get("creationTime")
    if taken and taken.get("timestamp"):
        try:
            result["taken_at"] = datetime.fromtimestamp(int(taken["timestamp"]), tz=timezone.utc)
        except (ValueError, TypeError, OSError):
            pass

    geo = data.get("geoDataExif") or data.get("geoData")
    if geo:
        lat, lng = geo.get("latitude"), geo.get("longitude")
        if lat or lng:
            result["lat"] = lat
            result["lng"] = lng

    description = data.get("description")
    if description:
        result["description"] = description.strip()

    people = [p.get("name") for p in data.get("people", []) if p.get("name")]
    if people:
        result["people"] = people

    if "favorited" in data:
        result["favorite"] = bool(data["favorited"])

    return result
