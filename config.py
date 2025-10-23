import os

# Directorio base del proyecto
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Rutas locales y portables dentro de la carpeta del proyecto
RUTA_ARCHIVO_ENLACES = os.path.join(BASE_DIR, "enlaces.txt")
RUTA_CARPETA_GUARDAR_MUSICA = os.path.join(BASE_DIR, "DESCARGADO")
RUTA_ARCHIVO_LOG = os.path.join(BASE_DIR, "downloader.log")

CARACTERES_NO_SOPORTADOS_EN_NOMBRES_DE_ARCHIVO = [
    "<", ">", ":", "\"", "/", "\\", "|", "?", "*",
]

# (Opcional) Ruta directa a ffmpeg.exe si no está en PATH
# Déjala en None si ya agregaste ffmpeg al PATH del sistema.
FFMPEG_PATH = r"C:\\ffmpeg-2025-10-19-git-dc39a576ad-essentials_build\\bin\\ffmpeg.exe"

# API remota (licenciamiento online)
API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000")

# Opciones de rendimiento (yt-dlp / FFmpeg)
AUDIO_FORMAT = os.environ.get("AUDIO_FORMAT", "mp3")  # mp3|m4a
AUDIO_QUALITY = os.environ.get("AUDIO_QUALITY", "192")  # kbps: 128|192|320
FFMPEG_THREADS = int(os.environ.get("FFMPEG_THREADS", "2"))  # hilos de FFmpeg

# Descarga optimizada
YTDLP_CONCURRENT_FRAGMENTS = int(os.environ.get("YTDLP_CONCURRENT_FRAGMENTS", "5"))
YTDLP_RETRIES = int(os.environ.get("YTDLP_RETRIES", "10"))
YTDLP_SOCKET_TIMEOUT = int(os.environ.get("YTDLP_SOCKET_TIMEOUT", "10"))
YTDLP_HTTP_CHUNK_SIZE = os.environ.get("YTDLP_HTTP_CHUNK_SIZE", "16M")

# Descargador externo (opcional) - aria2c acelera pero requiere instalarlo
YTDLP_USE_ARIA2C = os.environ.get("YTDLP_USE_ARIA2C", "0") in ("1", "true", "True")
ARIA2C_PATH = os.environ.get("ARIA2C_PATH", r"C:\\Program Files\\aria2\\aria2c.exe")

# Límite de equipos por cuenta (servidor lo leerá desde aquí si no hay variable de entorno)
DEVICE_LIMIT = int(os.environ.get("DEVICE_LIMIT", "1"))
