#!/usr/bin/env python3
"""Migra fotos y vídeos desde una instancia de PhotoPrism a Google Photos.

Por cada elemento:
  1. Obtiene de PhotoPrism la fecha de captura, coordenadas GPS, título,
     descripción y los álbumes a los que pertenece.
  2. Descarga el archivo original.
  3. Incrusta esos metadatos en el archivo (EXIF/XMP) para que Google
     Photos los reconozca al importarlo.
  4. Sube el archivo a Google Photos y lo añade a los álbumes
     correspondientes (creándolos si no existen).

Permite reanudar si se interrumpe (guarda el progreso en un archivo de
estado) y un modo --dry-run para probar sin subir nada.
"""

import argparse
import json
import logging
import os
from datetime import datetime

import yaml
from tqdm import tqdm

from google_photos_client import GooglePhotosClient
from metadata_utils import apply_metadata
from photoprism_client import PhotoPrismClient
from takeout_sidecar import build_sidecar_index, find_sidecar

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("migrate")

MEDIA_TYPES = {"image", "video", "raw", "live", "animated"}


def load_config(path):
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_json(path, default):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def parse_taken_at(value):
    if not value:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def build_album_membership(pp_client, albums):
    """Devuelve {photo_uid: [titulo_album, ...]} consultando cada álbum."""
    membership = {}
    for album in albums:
        if album.get("Type") != "album":
            continue
        uid = album["UID"]
        title = album.get("Title", uid)
        offset = 0
        while True:
            photos = pp_client.get_photos(count=500, offset=offset, album=uid)
            if not photos:
                break
            for p in photos:
                membership.setdefault(p["UID"], []).append(title)
            if len(photos) < 500:
                break
            offset += 500
    return membership


def merge_sidecar_metadata(uid, base_name, original_name, taken_at, lat, lng, description,
                            album_membership, sidecar_index, prefer_sidecar):
    """Completa (o, si prefer_sidecar=True, sobrescribe) los metadatos de
    PhotoPrism con los de un sidecar JSON de Google Takeout, si existe."""
    sidecar = find_sidecar(base_name, sidecar_index) or find_sidecar(original_name, sidecar_index)
    if not sidecar:
        return taken_at, lat, lng, description

    if sidecar.get("taken_at") and (prefer_sidecar or not taken_at):
        taken_at = sidecar["taken_at"]

    if sidecar.get("lat") is not None and (prefer_sidecar or not (lat or lng)):
        lat, lng = sidecar["lat"], sidecar["lng"]

    if sidecar.get("description") and (prefer_sidecar or not description):
        description = sidecar["description"]

    if sidecar.get("people"):
        people_str = "Personas: " + ", ".join(sidecar["people"])
        description = f"{description}\n{people_str}" if description else people_str

    if sidecar.get("favorite"):
        favorites = album_membership.setdefault(uid, [])
        if "Favoritos" not in favorites:
            favorites.append("Favoritos")

    return taken_at, lat, lng, description


def process_photo(photo, pp_client, gp_client, album_membership, album_cache,
                   album_cache_file, download_dir, dry_run, sidecar_index, prefer_sidecar):
    uid = photo["UID"]

    try:
        details = pp_client.get_photo_details(uid)
    except Exception as e:
        logger.warning("No se pudo obtener detalle de %s: %s", uid, e)
        details = photo

    file_hash = photo.get("Hash")
    file_name = photo.get("FileName") or uid
    base_name = os.path.basename(file_name) or f"{uid}.jpg"
    original_name = photo.get("OriginalName")

    taken_at = parse_taken_at(photo.get("TakenAtLocal") or photo.get("TakenAt"))
    lat = photo.get("Lat")
    lng = photo.get("Lng")
    title = photo.get("Title", "")
    description = (details.get("Details") or {}).get("Description") or title

    if sidecar_index:
        taken_at, lat, lng, description = merge_sidecar_metadata(
            uid, base_name, original_name, taken_at, lat, lng, description,
            album_membership, sidecar_index, prefer_sidecar,
        )

    local_path = os.path.join(download_dir, f"{uid}_{base_name}")

    if not file_hash:
        logger.warning("Foto %s sin hash de archivo, se omite", uid)
        return False

    pp_client.download_file(file_hash, local_path)
    apply_metadata(local_path, taken_at=taken_at, lat=lat, lng=lng, description=description)

    if dry_run:
        logger.info(
            "[DRY-RUN] %s -> %s (fecha=%s, gps=%s,%s, albumes=%s)",
            base_name, local_path, taken_at, lat, lng, album_membership.get(uid),
        )
        os.remove(local_path)
        return True

    try:
        upload_token = gp_client.upload_bytes(local_path, base_name)
        result = gp_client.create_media_items(
            [{"description": description, "fileName": base_name, "uploadToken": upload_token}]
        )

        media_item_id = None
        for item_result in result.get("newMediaItemResults", []):
            status = item_result.get("status", {})
            if status.get("code") and status.get("code") != 0:
                logger.warning("Fallo subiendo %s: %s", base_name, status)
            else:
                media_item_id = item_result["mediaItem"]["id"]

        if media_item_id:
            for album_title in album_membership.get(uid, []):
                album_id = album_cache.get(album_title)
                if not album_id:
                    album_id = gp_client.create_album(album_title)
                    album_cache[album_title] = album_id
                    save_json(album_cache_file, album_cache)
                gp_client.add_to_album(album_id, [media_item_id])
    finally:
        os.remove(local_path)

    return True


def main():
    parser = argparse.ArgumentParser(description="Migra fotos de PhotoPrism a Google Photos")
    parser.add_argument("--config", default="config.yaml", help="Ruta al archivo de configuración")
    parser.add_argument("--limit", type=int, default=None, help="Límite de elementos a procesar (para pruebas)")
    parser.add_argument("--dry-run", action="store_true", help="No sube nada, solo simula")
    args = parser.parse_args()

    config = load_config(args.config)
    pp_cfg = config["photoprism"]
    g_cfg = config["google"]
    m_cfg = config.get("migration", {})

    download_dir = m_cfg.get("download_dir", "./downloads")
    state_file = m_cfg.get("state_file", "./migration_state.json")
    album_cache_file = m_cfg.get("album_cache_file", "./album_cache.json")
    page_size = m_cfg.get("page_size", 200)
    sync_albums = m_cfg.get("sync_albums", True)
    dry_run = args.dry_run or m_cfg.get("dry_run", False)
    takeout_sidecar_dirs = m_cfg.get("takeout_sidecar_dirs") or []
    prefer_sidecar = m_cfg.get("prefer_sidecar_metadata", False)

    os.makedirs(download_dir, exist_ok=True)

    state = load_json(state_file, {"done": []})
    album_cache = load_json(album_cache_file, {})
    done_set = set(state["done"])

    logger.info("Conectando a PhotoPrism en %s ...", pp_cfg["url"])
    pp_client = PhotoPrismClient(
        base_url=pp_cfg["url"],
        username=pp_cfg.get("username"),
        password=pp_cfg.get("password"),
        app_password=pp_cfg.get("app_password"),
        verify_ssl=pp_cfg.get("verify_ssl", True),
    )

    album_membership = {}
    if sync_albums:
        logger.info("Recolectando álbumes de PhotoPrism...")
        albums = pp_client.get_albums()
        album_membership = build_album_membership(pp_client, albums)
        total_in_albums = sum(len(v) for v in album_membership.values())
        logger.info("%d fotos pertenecen a algún álbum.", total_in_albums)

    sidecar_index = {}
    if takeout_sidecar_dirs:
        logger.info("Indexando sidecars de Google Takeout en %s ...", takeout_sidecar_dirs)
        sidecar_index = build_sidecar_index(takeout_sidecar_dirs)

    gp_client = None
    if not dry_run:
        logger.info("Autenticando con Google Photos (se abrirá el navegador la primera vez)...")
        gp_client = GooglePhotosClient(g_cfg["client_secret_file"], g_cfg.get("token_file", "token.json"))

    processed = 0
    offset = 0

    while True:
        photos = pp_client.get_photos(count=page_size, offset=offset)
        if not photos:
            break

        for photo in tqdm(photos, desc=f"Procesando desde offset {offset}"):
            uid = photo["UID"]
            if uid in done_set:
                continue
            if photo.get("Type") not in MEDIA_TYPES:
                continue

            try:
                ok = process_photo(
                    photo, pp_client, gp_client, album_membership,
                    album_cache, album_cache_file, download_dir, dry_run,
                    sidecar_index, prefer_sidecar,
                )
            except Exception as e:
                logger.error("Error procesando %s (%s): %s", uid, photo.get("FileName"), e)
                continue

            if not ok:
                continue

            done_set.add(uid)
            processed += 1
            state["done"] = list(done_set)
            save_json(state_file, state)

            if args.limit and processed >= args.limit:
                logger.info("Límite de %d elementos alcanzado.", args.limit)
                return

        if len(photos) < page_size:
            break
        offset += page_size

    logger.info("Migración completada. Elementos procesados en esta ejecución: %d", processed)


if __name__ == "__main__":
    main()
