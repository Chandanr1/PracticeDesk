"""Install pinned binary assets at setup time. No runtime downloads."""
import hashlib
import os
import sys
from pathlib import Path
from urllib.request import urlopen

MODEL_URL = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/eng.traineddata"
MODEL_HASH = "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"


def download(path, url, digest):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        with path.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() == digest:
                return
    with urlopen(url, timeout=90) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != digest:
        raise RuntimeError(f"Integrity check failed for {path.name}")
    temp = path.with_suffix(".partial")
    temp.write_bytes(data)
    os.replace(temp, path)


def model(directory):
    download(directory / "eng.traineddata", MODEL_URL, MODEL_HASH)
    base = ("https://huggingface.co/PaddlePaddle/en_PP-OCRv5_mobile_rec_onnx/resolve/"
            "3fafbc3b5dcf93dd72add9f48368be8a3a2cd33b/inference.")
    download(directory / "ink.onnx", base + "onnx",
             "b5f833dfc5d0eb71da397b4efa06ebeee9b431b690a47d6af40d77d8eabc557f")
    download(directory / "ink.yml", base + "yml",
             "27e91d0582f40168aa218303c76e184bc78fa7a5d105aad0cfbad8458b441067")


if __name__ == "__main__":
    model(Path(sys.argv[1]))
