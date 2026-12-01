"""Download the PKDD'99 Czech bank dataset into data/raw/.

Source: the original PKDD'99 Discovery Challenge file, kept by the Internet Archive.
The data files are NOT uploaded to GitHub (see .gitignore) - anyone can run this script instead.
"""

import hashlib
import urllib.request
import zipfile
from pathlib import Path

# Where the original challenge file lives (Internet Archive copy).
DATA_URL = (
    "https://web.archive.org/web/20070214120527id_/"
    "http://lisp.vse.cz/pkdd99/DATA/data_berka.zip"
)

# The file's fingerprint. If even one byte is different, the fingerprint changes.
EXPECTED_SHA256 = "affa4477572e9d8f2de6beff8a525d37c056d5d8e4a9670dd8c7636208c002ce"

# Folder paths, worked out from where this script lives.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
ZIP_PATH = RAW_DIR / "data_berka.zip"


def fingerprint(path):
    """Return the SHA-256 fingerprint of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def download():
    """Download the zip, unless a correct copy is already there."""
    if ZIP_PATH.exists() and fingerprint(ZIP_PATH) == EXPECTED_SHA256:
        print("Zip already downloaded - skipping download.")
        return
    print("Downloading about 18 MB, please wait...")
    request = urllib.request.Request(DATA_URL, headers={"User-Agent": "ledgermind-download"})
    with urllib.request.urlopen(request, timeout=120) as response:
        ZIP_PATH.write_bytes(response.read())
    print("Download finished.")


def verify():
    """Stop with an error if the zip is not the original file."""
    actual = fingerprint(ZIP_PATH)
    if actual != EXPECTED_SHA256:
        ZIP_PATH.unlink()
        raise SystemExit(f"Fingerprint mismatch (got {actual}). Bad file deleted - please run again.")
    print("Fingerprint OK - this is the original file.")


def extract():
    """Unzip the 8 data files into data/raw/."""
    with zipfile.ZipFile(ZIP_PATH) as zf:
        zf.extractall(RAW_DIR)
    print(f"Extracted into {RAW_DIR}")


def summary():
    """Print each file with its number of rows (not counting the header line)."""
    print()
    print("File               Rows")
    for path in sorted(RAW_DIR.glob("*.asc")):
        with open(path, "rb") as f:
            rows = sum(1 for _ in f) - 1
        print(f"{path.name:<14} {rows:>9,}")


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    download()
    verify()
    extract()
    summary()


if __name__ == "__main__":
    main()