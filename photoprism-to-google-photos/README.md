# Migración de PhotoPrism a Google Photos

Script en Python para copiar tus fotos y vídeos desde una instancia de
PhotoPrism a Google Photos, **recolectando toda la información disponible**
(fecha de captura, ubicación GPS, título/descripción y álbumes) y
**escribiéndola en el propio archivo** (EXIF/metadatos), para que Google
Photos la detecte automáticamente al importar.

## ¿Por qué se reescriben los metadatos del archivo?

La API de subida de Google Photos **no permite** indicar la fecha, la
ubicación ni el álbum directamente vía parámetros: Google Photos extrae esa
información del propio archivo (EXIF para fotos, metadatos del contenedor
para vídeos). Por eso el script:

1. Lee de PhotoPrism: `TakenAt`/`TakenAtLocal`, `Lat`/`Lng`, `Title` y
   `Details.Description`, además de los álbumes a los que pertenece cada
   foto.
2. Descarga el archivo original.
3. Incrusta esos datos como EXIF (fecha de captura, GPS, descripción) usando
   `piexif` (JPEG) o `exiftool` si está instalado (soporta más formatos:
   PNG, HEIC, MP4, MOV, etc.).
4. Sube el archivo a Google Photos y la descripción/título queda como pie de
   foto. Los álbumes de PhotoPrism se recrean en Google Photos.

## Requisitos

```bash
cd photoprism-to-google-photos
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Opcional pero muy recomendado, instala `exiftool` para que también funcione
con vídeos, HEIC, PNG, etc.:

```bash
# Debian/Ubuntu
sudo apt install libimage-exiftool-perl
# macOS
brew install exiftool
```

## 1. Configura el acceso a PhotoPrism

Genera una **contraseña de aplicación** en
`PhotoPrism > Ajustes > Cuenta > Contraseñas de aplicación` (recomendado), o
usa tu usuario/contraseña normal.

## 2. Configura el acceso a Google Photos

1. Ve a [Google Cloud Console](https://console.cloud.google.com/) y crea (o
   reutiliza) un proyecto.
2. Habilita la **Photos Library API**.
3. En "Pantalla de consentimiento OAuth", añade tu cuenta de Google como
   usuario de prueba (modo "Testing").
4. En "Credenciales", crea credenciales de tipo **OAuth client ID** ->
   **Aplicación de escritorio**.
5. Descarga el JSON y guárdalo como `client_secret.json` dentro de
   `photoprism-to-google-photos/`.

> **Nota importante sobre la API de Google Photos:** desde marzo de 2025
> Google restringió varios permisos de la Photos Library API (lectura
> general de la biblioteca, álbumes compartidos, etc.). El permiso usado
> aquí, `photoslibrary.appendonly`, sigue vigente para **subir contenido
> nuevo y crear álbumes/elementos gestionados por tu propia app**, que es
> justo lo que necesita esta migración. Si Google realiza más cambios,
> revisa la [documentación oficial](https://developers.google.com/photos/library/guides/overview)
> y ajusta el alcance (`SCOPES`) en `google_photos_client.py`.

## 3. Configura la migración

```bash
cp config.example.yaml config.yaml
```

Edita `config.yaml` con la URL de tu PhotoPrism y tus credenciales.

## 4. Ejecuta una prueba (sin subir nada)

```bash
python migrate.py --config config.yaml --dry-run --limit 10
```

Esto descarga 10 elementos, escribe los metadatos y muestra qué haría, sin
tocar Google Photos. Revisa la carpeta `downloads/` (se borra después de
cada elemento) y los logs para confirmar que la fecha/GPS/álbumes son
correctos.

## 5. Ejecuta la migración real

```bash
python migrate.py --config config.yaml
```

La primera vez se abrirá el navegador para autorizar el acceso a tu cuenta
de Google Photos (se guarda en `token.json` para no repetirlo).

El progreso se guarda en `migration_state.json`: si el proceso se
interrumpe, puedes volver a ejecutar el mismo comando y continuará donde se
quedó (no vuelve a subir lo ya procesado).

## Archivos generados

- `downloads/` — carpeta temporal (los archivos se borran tras subirse).
- `migration_state.json` — UIDs de PhotoPrism ya migrados.
- `album_cache.json` — relación entre álbumes de PhotoPrism y los IDs de
  álbum creados en Google Photos.
- `token.json` — credenciales OAuth de Google (no la compartas ni la subas
  a un repositorio).

## Completar metadatos con JSON de Google Takeout

Si tienes archivos JSON de una exportación previa de Google Takeout
(`IMG_1234.jpg.json`, `IMG_1234.jpg.supplemental-metadata.json`, etc.)
repartidos en varias carpetas, el script puede usarlos para completar
información que falte en PhotoPrism: fecha exacta, coordenadas GPS,
descripción, personas etiquetadas y favoritos.

En `config.yaml`, dentro de `migration`, añade las rutas donde están esos
JSON:

```yaml
migration:
  takeout_sidecar_dirs:
    - "/ruta/a/Takeout/Google Fotos"
    - "/otra/carpeta/con/jsons"
  prefer_sidecar_metadata: false
```

Al iniciar, el script recorre esas carpetas, indexa todos los `.json`
(usando tanto el nombre del archivo como el campo `title` interno, para
sobrevivir a los nombres truncados de Takeout) y, para cada foto de
PhotoPrism, busca un sidecar que coincida por nombre de archivo.

- Con `prefer_sidecar_metadata: false` (por defecto), el JSON solo **rellena
  huecos**: si PhotoPrism ya tiene fecha/GPS/descripción, se respetan esos
  valores.
- Con `prefer_sidecar_metadata: true`, los datos del JSON de Takeout
  **sobrescriben** a los de PhotoPrism cuando ambos existen.
- Si el JSON marca la foto como favorita (`favorited: true`), se añade
  además al álbum "Favoritos" en Google Photos.
- Las personas etiquetadas en Takeout (`people`) se añaden como una línea
  extra en la descripción ("Personas: Juan, Ana").

## Limitaciones conocidas

- La descripción que ves en Google Photos proviene del campo `description`
  del elemento subido (título/descripción de PhotoPrism).
- Las palabras clave/etiquetas de PhotoPrism no tienen un equivalente directo
  en Google Photos y no se migran (Google Photos las genera con su propio
  reconocimiento automático).
- Los archivos RAW se suben tal cual; Google Photos los procesará según sus
  propias reglas para ese formato.
