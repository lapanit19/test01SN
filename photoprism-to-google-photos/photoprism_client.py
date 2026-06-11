"""Cliente mínimo para la API de PhotoPrism.

Soporta autenticación con contraseña de aplicación (recomendado) o con
usuario/contraseña, y ofrece los métodos necesarios para listar fotos,
álbumes, obtener detalles (descripción, palabras clave, ubicación, etc.)
y descargar los archivos originales.
"""

import logging

import requests

logger = logging.getLogger(__name__)


class PhotoPrismClient:
    def __init__(self, base_url, username=None, password=None, app_password=None, verify_ssl=True):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.verify = verify_ssl
        self.download_token = None

        if app_password:
            self._login_app_password(app_password)
        elif username and password:
            self._login_user_password(username, password)
        else:
            raise ValueError("Debes indicar 'app_password' o 'username'/'password'")

    def _login_app_password(self, app_password):
        self.session.headers.update({"Authorization": f"Bearer {app_password}"})
        resp = self.session.get(f"{self.base_url}/api/v1/config")
        resp.raise_for_status()
        self.download_token = resp.json().get("downloadToken")

    def _login_user_password(self, username, password):
        resp = self.session.post(
            f"{self.base_url}/api/v1/session",
            json={"username": username, "password": password},
        )
        resp.raise_for_status()
        data = resp.json()
        session_id = data.get("id") or resp.headers.get("X-Session-ID")
        if not session_id:
            raise RuntimeError("No se pudo obtener el ID de sesión de PhotoPrism")
        self.session.headers.update({"X-Session-ID": session_id})
        self.download_token = (data.get("config") or {}).get("downloadToken")

    def get_albums(self):
        resp = self.session.get(f"{self.base_url}/api/v1/albums", params={"count": 100000})
        resp.raise_for_status()
        return resp.json()

    def get_photos(self, count=200, offset=0, album=None, order="added"):
        params = {"count": count, "offset": offset, "order": order, "merged": "true"}
        if album:
            params["album"] = album
        resp = self.session.get(f"{self.base_url}/api/v1/photos", params=params)
        resp.raise_for_status()
        return resp.json()

    def get_photo_details(self, uid):
        resp = self.session.get(f"{self.base_url}/api/v1/photos/{uid}")
        resp.raise_for_status()
        return resp.json()

    def download_url(self, file_hash):
        return f"{self.base_url}/api/v1/dl/{file_hash}?t={self.download_token}"

    def download_file(self, file_hash, dest_path):
        url = self.download_url(file_hash)
        with self.session.get(url, stream=True) as resp:
            resp.raise_for_status()
            with open(dest_path, "wb") as f:
                for chunk in resp.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        f.write(chunk)
        return dest_path
