"""Utilidades para incrustar metadatos (fecha, GPS, descripción) en los
archivos descargados de PhotoPrism, de modo que Google Photos pueda leerlos
correctamente al importarlos (la API de subida de Google Photos no permite
fijar la fecha de captura ni la ubicación: las toma del propio archivo).
"""

import logging
import os
import shutil
import subprocess

logger = logging.getLogger(__name__)

EXIFTOOL_AVAILABLE = shutil.which("exiftool") is not None

try:
    import piexif
except ImportError:  # pragma: no cover - piexif es una dependencia declarada
    piexif = None


def _deg_to_dms_rational(deg_float):
    deg_float = abs(deg_float)
    degrees = int(deg_float)
    minutes_float = (deg_float - degrees) * 60
    minutes = int(minutes_float)
    seconds = round((minutes_float - minutes) * 60 * 100)
    return [(degrees, 1), (minutes, 1), (seconds, 100)]


def _apply_with_piexif(file_path, taken_at, lat, lng, description):
    if piexif is None:
        return False
    try:
        exif_dict = piexif.load(file_path)
    except Exception:
        exif_dict = {"0th": {}, "Exif": {}, "GPS": {}, "1st": {}, "thumbnail": None}

    if taken_at:
        dt_str = taken_at.strftime("%Y:%m:%d %H:%M:%S")
        exif_dict["Exif"][piexif.ExifIFD.DateTimeOriginal] = dt_str
        exif_dict["Exif"][piexif.ExifIFD.DateTimeDigitized] = dt_str
        exif_dict["0th"][piexif.ImageIFD.DateTime] = dt_str

    if lat is not None and lng is not None and (lat != 0 or lng != 0):
        exif_dict["GPS"][piexif.GPSIFD.GPSLatitudeRef] = "N" if lat >= 0 else "S"
        exif_dict["GPS"][piexif.GPSIFD.GPSLatitude] = _deg_to_dms_rational(lat)
        exif_dict["GPS"][piexif.GPSIFD.GPSLongitudeRef] = "E" if lng >= 0 else "W"
        exif_dict["GPS"][piexif.GPSIFD.GPSLongitude] = _deg_to_dms_rational(lng)

    if description:
        exif_dict["0th"][piexif.ImageIFD.ImageDescription] = description.encode("utf-8")[:1000]

    try:
        exif_bytes = piexif.dump(exif_dict)
        piexif.insert(exif_bytes, file_path)
        return True
    except Exception as e:
        logger.debug("piexif no pudo escribir metadatos en %s: %s", file_path, e)
        return False


def _apply_with_exiftool(file_path, taken_at, lat, lng, description):
    if not EXIFTOOL_AVAILABLE:
        return False

    args = ["exiftool", "-overwrite_original", "-q", "-q"]

    if taken_at:
        dt_str = taken_at.strftime("%Y:%m:%d %H:%M:%S")
        args += [f"-AllDates={dt_str}", f"-CreateDate={dt_str}", f"-ModifyDate={dt_str}"]

    if lat is not None and lng is not None and (lat != 0 or lng != 0):
        args += [
            f"-GPSLatitude={lat}",
            f"-GPSLatitudeRef={'N' if lat >= 0 else 'S'}",
            f"-GPSLongitude={lng}",
            f"-GPSLongitudeRef={'E' if lng >= 0 else 'W'}",
        ]

    if description:
        args += [f"-Description={description}", f"-Caption-Abstract={description}"]

    args.append(file_path)
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode != 0:
        logger.debug("exiftool fallo en %s: %s", file_path, result.stderr.strip())
        return False
    return True


def apply_metadata(file_path, taken_at=None, lat=None, lng=None, description=None):
    """Incrusta fecha de captura, coordenadas GPS y descripción en el archivo.

    Devuelve True si se pudo escribir algún metadato.
    """
    ext = os.path.splitext(file_path)[1].lower()
    applied = False

    if ext in (".jpg", ".jpeg"):
        applied = _apply_with_piexif(file_path, taken_at, lat, lng, description)

    if not applied:
        applied = _apply_with_exiftool(file_path, taken_at, lat, lng, description)

    # Como respaldo, ajustamos también la fecha de modificación del archivo.
    if taken_at:
        try:
            ts = taken_at.timestamp()
            os.utime(file_path, (ts, ts))
        except Exception:
            pass

    if not applied:
        logger.debug(
            "No se pudieron escribir metadatos EXIF en %s. "
            "Instala 'exiftool' para soportar más formatos (png, heic, mp4, mov).",
            file_path,
        )

    return applied
