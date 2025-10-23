from colorist import BgColor, Color
import os
from typing import Optional, Callable
from urllib.parse import urlparse, parse_qs
from config import (
    RUTA_CARPETA_GUARDAR_MUSICA,
    RUTA_ARCHIVO_LOG,
    FFMPEG_PATH,
    AUDIO_FORMAT,
    AUDIO_QUALITY,
    FFMPEG_THREADS,
    YTDLP_CONCURRENT_FRAGMENTS,
    YTDLP_RETRIES,
    YTDLP_SOCKET_TIMEOUT,
    YTDLP_HTTP_CHUNK_SIZE,
    YTDLP_USE_ARIA2C,
    ARIA2C_PATH,
)
import yt_dlp


# Asegurar carpetas necesarias
os.makedirs(RUTA_CARPETA_GUARDAR_MUSICA, exist_ok=True)
_log_dir = os.path.dirname(RUTA_ARCHIVO_LOG) or "."
os.makedirs(_log_dir, exist_ok=True)


def _normalizar_url(url: str) -> str:
    try:
        # Sanear espacios y comillas comunes (simples, dobles y tipográficas)
        url = (url or "").strip()
        url = url.strip("'\"“”‘’")

        p = urlparse(url)
        if p.netloc in {"youtu.be", "www.youtu.be"}:
            vid = p.path.strip("/")
            if vid:
                return f"https://www.youtube.com/watch?v={vid}"
        if "youtube.com" in p.netloc or "m.youtube.com" in p.netloc:
            qs = parse_qs(p.query)
            v = qs.get("v", [None])[0]
            if v:
                return f"https://www.youtube.com/watch?v={v}"
        # Fallback: si no hay esquema pero parece YouTube, anteponer https
        if url.startswith(("www.youtube.com/", "youtube.com/", "m.youtube.com/")):
            return f"https://{url}"
        return url
    except Exception:
        return url


def _parse_size_bytes(val):
    """Convert human size strings like '16M', '10MiB', '1024k' to int bytes.
    Returns int on success, or None if cannot parse.
    """
    try:
        if val is None:
            return None
        if isinstance(val, (int, float)):
            return int(val)
        s = str(val).strip()
        # Extract numeric part and suffix
        num = ""
        suf = ""
        for ch in s:
            if (ch.isdigit() or ch == ".") and suf == "":
                num += ch
            else:
                suf += ch
        if not num:
            return None
        base = float(num)
        suf = suf.strip().lower()
        mul = 1
        if suf in ("k", "kb", "kib"):
            mul = 1024
        elif suf in ("m", "mb", "mib"):
            mul = 1024 ** 2
        elif suf in ("g", "gb", "gib"):
            mul = 1024 ** 3
        elif suf in ("", "b"):
            mul = 1
        else:
            # Unknown suffix
            return None
        return int(base * mul)
    except Exception:
        return None


def descargar_y_convertir_musica(
    enlace: str,
    on_progress: Optional[Callable[[float], None]] = None,
    on_complete: Optional[Callable[[str], None]] = None,
    mode: str = "audio",  # "audio" | "video"
    audio_format_override: Optional[str] = None,  # ej.: "mp3"
    audio_quality_override: Optional[str] = None,  # ej.: "192"
    video_quality_override: Optional[str] = None,  # ej.: "1080p"|"720p"|"best"
):
    try:
        enlace = _normalizar_url(enlace)
        outtmpl = os.path.join(RUTA_CARPETA_GUARDAR_MUSICA, '%(title)s.%(ext)s')
        ffmpeg_loc = None
        if FFMPEG_PATH and os.path.exists(FFMPEG_PATH):
            ffmpeg_loc = os.path.dirname(FFMPEG_PATH)

        def hook(d):
            status = d.get('status')
            if status == 'downloading':
                total = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
                downloaded = d.get('downloaded_bytes') or 0
                if total and on_progress:
                    frac = max(0.0, min(1.0, downloaded / total))
                    try:
                        on_progress(frac)
                    except Exception:
                        pass
            elif status == 'finished':
                if on_progress:
                    try:
                        on_progress(0.99)
                    except Exception:
                        pass
            elif status == 'postprocessing':
                if on_progress:
                    try:
                        on_progress(1.0)
                    except Exception:
                        pass

        # Configuración por modo (audio/video)
        mode = (mode or "audio").lower()
        effective_audio_fmt = (audio_format_override or AUDIO_FORMAT or "mp3").lower()
        effective_audio_q = str(audio_quality_override or AUDIO_QUALITY or "192")

        postprocessors = []
        pp_args = [f'-threads={int(FFMPEG_THREADS or 2)}']  # controlar uso CPU

        if mode == "video":
            vq = (video_quality_override or "best").lower()
            if vq == "best":
                # Preferir códecs compatibles con MP4 (AVC1 + MP4A), con fallback a mp4 progresivo y luego cualquiera
                fmt_selector = (
                    'bestvideo[vcodec^=avc1]+bestaudio[acodec^=mp4a]/'
                    'best[ext=mp4]/'
                    'bv*+ba/b'
                )
            else:
                try:
                    h = int(vq.replace('p', '').strip())
                except Exception:
                    h = 1080
                fmt_selector = (
                    f"bestvideo[vcodec^=avc1][height<={h}]+bestaudio[acodec^=mp4a]/"
                    f"b[ext=mp4][height<={h}]/"
                    f"bv*[height<={h}]+ba/b[height<={h}]"
                )
        else:
            # audio
            fmt_selector = 'bestaudio[ext=m4a]/bestaudio/best'
            if effective_audio_fmt == 'mp3':
                postprocessors = [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': effective_audio_q,
                }]

        class _QuietLogger:
            def debug(self, msg):
                return
            def warning(self, msg):
                return
            def error(self, msg):
                return

        ydl_opts = {
            'format': fmt_selector,
            'outtmpl': outtmpl,
            'noplaylist': False,
            'progress_hooks': [hook],
            'quiet': True,
            'no_warnings': True,
            'logger': _QuietLogger(),
            'retries': YTDLP_RETRIES,
            'fragment_retries': YTDLP_RETRIES,
            'socket_timeout': YTDLP_SOCKET_TIMEOUT,
            'concurrent_fragment_downloads': max(1, int(YTDLP_CONCURRENT_FRAGMENTS or 3)),
            # Workaround SABR experiment: usar cliente Android para enlaces directos
            'extractor_args': {
                'youtube': {
                    'player_client': ['android'],
                }
            },
        }
        # Asegurar tipo correcto para http_chunk_size
        _chunk = _parse_size_bytes(YTDLP_HTTP_CHUNK_SIZE)
        if _chunk:
            ydl_opts['http_chunk_size'] = _chunk
        if postprocessors:
            ydl_opts['postprocessors'] = postprocessors
            ydl_opts['postprocessor_args'] = pp_args
        if mode == "video":
            # Intentar siempre remux a MP4
            ydl_opts['merge_output_format'] = 'mp4'
            # Asegurar extensión mp4 si ya está en contenedor mp4
            ydl_opts.setdefault('postprocessors', [])
            ydl_opts['postprocessors'].append({'key': 'FFmpegVideoRemuxer', 'preferedformat': 'mp4'})
        if ffmpeg_loc:
            ydl_opts['ffmpeg_location'] = ffmpeg_loc

        # Descargador externo (aria2c) opcional
        if YTDLP_USE_ARIA2C and os.path.exists(ARIA2C_PATH):
            ydl_opts['external_downloader'] = 'aria2c'
            ydl_opts['external_downloader_args'] = [
                'aria2c',
                f'--max-connection-per-server=16',
                f'--min-split-size=1M',
                f'--split=16',
                f'--summary-interval=0'
            ]

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(enlace, download=True)
            # Si es playlist, no hay un solo archivo de salida
            if isinstance(info, dict) and info.get('_type') == 'playlist':
                ptitle = info.get('title') or 'playlist'
                entries = info.get('entries') or []
                print(f"{BgColor.GREEN}Descargada playlist: {ptitle} ({len(entries)} elementos){Color.OFF}")
                out_file = RUTA_CARPETA_GUARDAR_MUSICA
            else:
                title = (info or {}).get('title') or 'audio'
                if mode == 'video':
                    ext = 'mp4'
                else:
                    ext = 'mp3' if effective_audio_fmt == 'mp3' else ((info or {}).get('ext') or 'm4a')
                out_file = os.path.join(RUTA_CARPETA_GUARDAR_MUSICA, f"{title}.{ext}")
                print(f"{BgColor.GREEN}Descargada: {title}{Color.OFF}")
            if on_complete:
                try:
                    on_complete(out_file)
                except Exception:
                    pass
    except Exception as e:
        with open(RUTA_ARCHIVO_LOG, "a", encoding="utf-8") as log:
            log.writelines([
                "No se ha podido descargar:".center(40, "-"),
                f"\nEnlace: {enlace}",
                f"\nError: {str(e)}",
                "\n\n",
            ])
        print(f"{BgColor.RED}Ha ocurrido un error{Color.OFF}")
        # Re-lanzar para que la GUI capture y muestre el error al usuario
        raise
