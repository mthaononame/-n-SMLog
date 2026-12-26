"""Complete a PyInstaller Windows bundle built from a Conda-based virtualenv.

Conda puts the Python runtime DLLs in <base>/Library/bin. PyInstaller
can miss these when sys.prefix is a venv and Conda is not activated.
"""
import shutil
import sys
from pathlib import Path

# Limit the search to standard-library extension modules in this bundle.
MODULES = ("_bz2", "_ctypes", "_decimal", "_hashlib", "_sqlite3", "_ssl", "pyexpat")


def complete(bundle: Path, base: Path) -> None:
    if not bundle.is_dir():
        raise FileNotFoundError(bundle)
    library = base / "Library" / "bin"
    if not library.is_dir():
        return

    import pefile  # Windows dependency of PyInstaller.

    pending = [bundle / f"{name}.pyd" for name in MODULES]
    seen = set()
    while pending:
        binary = pending.pop()
        if not binary.is_file() or binary in seen:
            continue
        seen.add(binary)
        with pefile.PE(str(binary), fast_load=True) as pe:
            pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
            imports = [entry.dll.decode("ascii") for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", [])]
        for name in imports:
            if Path(name).name != name or not name.lower().endswith(".dll"):
                continue
            src, target = library / name, bundle / name
            if not src.is_file() or target.exists():
                continue
            shutil.copy2(src, target)
            print(f"Bundled {name} for {binary.name}")
            pending.append(target)


if __name__ == "__main__":
    complete(Path(__file__).resolve().parents[1] / "dist" / "SmartLogisticsApp" / "_internal",
             Path(sys.base_prefix))
