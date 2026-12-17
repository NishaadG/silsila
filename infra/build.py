"""Puts the backend and its Linux packages in .build/ and the website in .site/, ready for `sam deploy`."""

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / ".build"
SKIP = ("__pycache__", "tests", "*.pyi")  # nothing here is used at run time

shutil.rmtree(OUT, ignore_errors=True)
needs = subprocess.run(
    ["uv", "export", "--frozen", "--no-dev", "--no-emit-project", "--no-hashes", "--quiet"],
    cwd=ROOT / "backend", check=True, capture_output=True, text=True,
).stdout
wanted = OUT.with_suffix(".txt")
wanted.write_text(needs, encoding="utf-8")
subprocess.run(
    ["uv", "pip", "install", "--quiet", "--target", str(OUT), "--python-platform", "aarch64-manylinux_2_28",
     "--python-version", "3.13", "--only-binary", ":all:", "-r", str(wanted)],
    check=True,
)
wanted.unlink()
shutil.copytree(ROOT / "backend/src/silsila", OUT / "silsila", ignore=shutil.ignore_patterns(*SKIP))
for pattern in ("__pycache__", "bin", "tests"):
    for found in list(OUT.glob(f"**/{pattern}")):
        shutil.rmtree(found, ignore_errors=True)
size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file()) / 1e6
print(f"{size:.0f} MB (the limit is 250)")

site = ROOT / ".site"
shutil.rmtree(site, ignore_errors=True)
# The website and the API share an address, so the build needs no API setting.
subprocess.run([shutil.which("npm"), "run", "build"], cwd=ROOT / "web", check=True)
shutil.copytree(ROOT / "web/dist", site / "dist")
shutil.copy(ROOT / "infra/site/pages.py", site)
