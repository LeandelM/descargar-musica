import json
import os

SETTINGS_FILE = os.path.join(os.path.dirname(__file__), "settings.json")

DEFAULTS = {
    "audio_quality": "192",  # 128 | 192 | 320
    "ffmpeg_threads": "2",    # 1 | 2 | 3 | 4
    "video_quality": "best",  # best | 1080p | 720p | 480p | 360p
}


def load_settings() -> dict:
    try:
        if os.path.exists(SETTINGS_FILE):
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                out = dict(DEFAULTS)
                out.update({k: str(v) for k, v in data.items() if k in DEFAULTS})
                return out
    except Exception:
        pass
    return dict(DEFAULTS)


def save_settings(data: dict) -> None:
    try:
        to_save = {k: str(data.get(k, DEFAULTS[k])) for k in DEFAULTS}
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(to_save, f, indent=2, ensure_ascii=False)
    except Exception:
        # no-op if cannot save
        pass

