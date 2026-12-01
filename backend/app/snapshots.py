from pathlib import Path
from uuid import uuid4


def save_screenshot(png: bytes, data_dir: str) -> str:
    path = Path(data_dir) / "snapshots" / f"{uuid4().hex}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)
    return path.as_posix()
