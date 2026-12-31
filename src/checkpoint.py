"""Подготовка и проверка весов TabPFN при сборке Docker-образа."""

import hashlib
import time
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
RESOURCES = ROOT / "resources"
WEIGHTS = RESOURCES / "tabpfn-v2-regressor-v2_default.ckpt"
REVISION = "02a44705ff7790b50cded404bc59adb94da456a1"
MODEL_SHA = "2ab5a07d5c41dfe6db9aa7ae106fc6de898326c2765be66505a07e2868c10736"
MODEL_BYTES = 44_390_977
URL = f"https://huggingface.co/Prior-Labs/TabPFN-v2-reg/resolve/{REVISION}/{WEIGHTS.name}"


def verify(path: Path, expected: str) -> Path:
    with path.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    if digest != expected:
        raise ValueError(f"Контрольная сумма {path.name} не совпадает с эталоном.")
    return path


def download_part(start: int) -> bytes:
    """При обрыве повторяем только текущую часть файла."""
    end = min(start + 4 * 1024 * 1024, MODEL_BYTES) - 1
    headers = {"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"}
    for attempt in range(3):
        try:
            with urlopen(Request(URL, headers=headers), timeout=120) as response:
                if response.status == 200 and start == 0:
                    size = MODEL_BYTES
                elif response.headers.get("Content-Range") == f"bytes {start}-{end}/{MODEL_BYTES}":
                    size = end - start + 1
                else:
                    raise OSError("Сервер вернул другой диапазон байтов.")
                data = response.read(size + 1)
                if len(data) != size:
                    raise OSError(f"Получено {len(data)} байт из {size}.")
                return data
        except (OSError, HTTPException) as exc:
            if attempt == 2:
                raise RuntimeError(f"Не удалось скачать веса TabPFN с байта {start}.") from exc
            time.sleep(2 ** attempt)


def prepare():
    if WEIGHTS.is_file():
        verify(WEIGHTS, MODEL_SHA)
        return
    with NamedTemporaryFile(dir=WEIGHTS.parent, delete=False) as file:
        tmp = Path(file.name)
        try:
            while file.tell() < MODEL_BYTES:
                file.write(download_part(file.tell()))
                print(f"TabPFN — загружено {file.tell()} из {MODEL_BYTES} байт")
            file.flush()
            verify(tmp, MODEL_SHA)
            tmp.chmod(0o644)
            tmp.replace(WEIGHTS)
        finally:
            tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    prepare()
