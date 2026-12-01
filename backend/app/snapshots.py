from pathlib import Path
from uuid import uuid4


def save_screenshot(image: bytes, data_dir: str, suffix: str = ".png") -> str:
    path = Path(data_dir) / "snapshots" / f"{uuid4().hex}{suffix}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(image)
    return path.as_posix()
