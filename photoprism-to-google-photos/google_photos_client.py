"""Cliente mínimo para la API de Google Photos Library.

Implementa el flujo OAuth de escritorio, la subida de bytes ("upload
token"), la creación de elementos multimedia y la gestión básica de
álbumes (creación y añadido de elementos).
"""

import logging
import os

import requests
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

logger = logging.getLogger(__name__)

# El permiso "appendonly" permite subir contenido nuevo y crear/gestionar
# álbumes y elementos creados por esta misma aplicación.
SCOPES = ["https://www.googleapis.com/auth/photoslibrary.appendonly"]
API_BASE = "https://photoslibrary.googleapis.com/v1"


class GooglePhotosClient:
    def __init__(self, client_secret_file, token_file="token.json"):
        self.token_file = token_file
        self.creds = self._authenticate(client_secret_file, token_file)
        self.session = requests.Session()
        self._update_auth_header()

    def _update_auth_header(self):
        self.session.headers.update({"Authorization": f"Bearer {self.creds.token}"})

    def _authenticate(self, client_secret_file, token_file):
        creds = None
        if os.path.exists(token_file):
            creds = Credentials.from_authorized_user_file(token_file, SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(client_secret_file, SCOPES)
                creds = flow.run_local_server(port=0)
            with open(token_file, "w", encoding="utf-8") as f:
                f.write(creds.to_json())

        return creds

    def _refresh_if_needed(self):
        if self.creds.expired and self.creds.refresh_token:
            self.creds.refresh(Request())
            self._update_auth_header()
            with open(self.token_file, "w", encoding="utf-8") as f:
                f.write(self.creds.to_json())

    def upload_bytes(self, file_path, file_name):
        """Sube los bytes de un archivo y devuelve un upload token."""
        self._refresh_if_needed()
        with open(file_path, "rb") as f:
            data = f.read()

        headers = {
            "Content-type": "application/octet-stream",
            "X-Goog-Upload-Content-Type": "application/octet-stream",
            "X-Goog-Upload-Protocol": "raw",
            "X-Goog-Upload-File-Name": file_name,
        }
        resp = self.session.post(f"{API_BASE}/uploads", data=data, headers=headers)
        resp.raise_for_status()
        return resp.text

    def create_media_items(self, items, album_id=None):
        """items: lista de dicts {description, fileName, uploadToken}."""
        self._refresh_if_needed()
        body = {
            "newMediaItems": [
                {
                    "description": (item.get("description") or "")[:1000],
                    "simpleMediaItem": {
                        "fileName": item["fileName"],
                        "uploadToken": item["uploadToken"],
                    },
                }
                for item in items
            ]
        }
        if album_id:
            body["albumId"] = album_id

        resp = self.session.post(f"{API_BASE}/mediaItems:batchCreate", json=body)
        resp.raise_for_status()
        return resp.json()

    def create_album(self, title):
        self._refresh_if_needed()
        resp = self.session.post(f"{API_BASE}/albums", json={"album": {"title": title}})
        resp.raise_for_status()
        return resp.json()["id"]

    def add_to_album(self, album_id, media_item_ids):
        self._refresh_if_needed()
        for i in range(0, len(media_item_ids), 50):
            chunk = media_item_ids[i:i + 50]
            resp = self.session.post(
                f"{API_BASE}/albums/{album_id}:batchAddMediaItems",
                json={"mediaItemIds": chunk},
            )
            if resp.status_code >= 400:
                logger.warning("No se pudo añadir al álbum %s: %s", album_id, resp.text)
