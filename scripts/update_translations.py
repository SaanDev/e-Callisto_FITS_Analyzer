"""
Collects the text of the windows and compiles the translations.

    python scripts/update_translations.py            after changing text or a translation
    python scripts/update_translations.py --missing  also list what is not translated yet

New text appears in ``assets/translations/app_<language>.ts`` marked
"unfinished". Fill it in (Qt Linguist, ``pyside6-linguist``, opens these files)
and run this script again. Commit both the ``.ts`` and the ``.qm`` files: the
packaged apps read the ``.qm`` files.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRANSLATIONS = ROOT / "assets" / "translations"
LANGUAGES = ("es", "de")


def _tool(name: str) -> str:
    """Path of a PySide6 command, preferring the one of this Python."""
    for folder in (Path(sys.executable).parent, Path(sys.executable).parent / "Scripts"):
        found = shutil.which(name, path=str(folder))
        if found:
            return found
    found = shutil.which(name)
    if found:
        return found
    raise SystemExit(f"{name} was not found. Install the packages in requirements/ first.")


def source_files() -> list[Path]:
    return [ROOT / "src" / "main.py", *sorted((ROOT / "src" / "ui").rglob("*.py"))]


def collect(targets: list[Path]) -> None:
    with tempfile.TemporaryDirectory() as folder:
        # A list file: the names together are too long for one Windows command.
        listing = Path(folder) / "sources.lst"
        listing.write_text("\n".join(path.as_posix() for path in source_files()), encoding="utf-8")
        for target in targets:
            subprocess.run(
                [
                    _tool("pyside6-lupdate"), "-silent", "-no-obsolete", "-locations", "none",
                    "-source-language", "en", "-target-language", target.stem.removeprefix("app_"),
                    f"@{listing}", "-ts", str(target),
                ],
                check=True, cwd=ROOT,
            )


def compile_translations(targets: list[Path]) -> None:
    for target in targets:
        subprocess.run(
            [_tool("pyside6-lrelease"), "-silent", str(target), "-qm", str(target.with_suffix(".qm"))],
            check=True, cwd=ROOT,
        )


def missing_texts(target: Path) -> list[str]:
    missing = []
    for message in ET.parse(target).getroot().iter("message"):
        translation = message.find("translation")
        if translation is None or translation.get("type") == "unfinished" or not (translation.text or "").strip():
            missing.append(message.findtext("source") or "")
    return missing


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--missing", action="store_true", help="list the text that has no translation yet")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    TRANSLATIONS.mkdir(parents=True, exist_ok=True)
    targets = [TRANSLATIONS / f"app_{code}.ts" for code in LANGUAGES]
    collect(targets)
    compile_translations(targets)
    for target in targets:
        total = sum(1 for _ in ET.parse(target).getroot().iter("message"))
        missing = missing_texts(target)
        print(f"{target.name}: {total - len(missing)} of {total} translated")
        if args.missing:
            for text in missing:
                print(f"  {text!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
