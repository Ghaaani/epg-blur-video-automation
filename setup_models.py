"""Install only the two OCR dictionaries used by the original Windows edition."""

import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

DATA = Path(__file__).resolve().parent / "data"
BASE = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/"
DIGESTS = {
    "eng": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
    "fra": "ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca",
}


def install(language, directory=DATA):
    target = directory / (language + ".traineddata")
    expected = DIGESTS[language]
    if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == expected:
        return
    print("Installation OCR", language)
    with urlopen(BASE + target.name, timeout=60) as response:
        content = response.read(6_000_000)
    if hashlib.sha256(content).hexdigest() != expected:
        raise ValueError(
            f"Dictionnaire OCR {language} inattendu. Le fichier existant est conservé."
        )
    temporary = None
    try:
        with NamedTemporaryFile(dir=directory, delete=False) as output:
            temporary = Path(output.name)
            output.write(content)
        temporary.replace(target)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    for code in DIGESTS:
        install(code)
