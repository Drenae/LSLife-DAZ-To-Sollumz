#!/usr/bin/env python3
"""Build a Blender-installable ZIP from the addon's source tree."""
import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "lslife_daz_sollumz"

def build(output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", ZIP_DEFLATED) as z:
        for path in sorted(PACKAGE.iterdir()):
            if path.is_file() and path.suffix in {".py", ".md"}:
                z.write(path, path.relative_to(ROOT).as_posix())
    with ZipFile(output) as z:
        if z.testzip() is not None:
            raise RuntimeError("Archive ZIP incorrecte")
    print(output)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / "LSLife_DAZ_to_Sollumz_V5_1_1.zip")
    build(parser.parse_args().output)
