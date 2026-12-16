"""Build Devil Eyes in a clean checkout. Requires Python 3.10+ and Windows."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess

from src.pack import OUT, package
from src.verify import verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render", action="store_true", help="Replace both source PNGs from the procedural artwork")
    parser.add_argument("--obj", action="store_true", help="Export all panel meshes to build/obj")
    parser.add_argument("--check", type=Path, help="Only verify an existing package and the gallery")
    args = parser.parse_args()
    existing = args.check.resolve() if args.check else None
    os.chdir(Path(__file__).resolve().parent)
    if not existing:
        windows = Path(os.environ.get("WINDIR", "C:/Windows"))
        csc = windows / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        if not csc.exists():
            raise SystemExit("Install the Windows .NET Framework 4.x compiler to build the textures.")
        Path("build").mkdir(exist_ok=True)
        exe = Path("build/Eyes.exe")
        subprocess.run([csc, "/nologo", "/optimize+", f"/out:{exe}",
                        Path("src/Eyes.cs"), Path("src/Preview.cs"),
                        Path("src/Ticker.cs"), Path("src/Bc3.cs")], check=True)
        subprocess.run([exe.resolve()] + (["--render"] if args.render else []), check=True)
        package(args.obj)
    file = existing or OUT
    verify(file)
    print(f"{file.name}  {file.stat().st_size:,} bytes")
    print(f"SHA256  {hashlib.sha256(file.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
