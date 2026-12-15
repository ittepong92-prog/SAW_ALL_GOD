"""Owner-invoked, local-only installer for a reviewed SAW_ALL_GOD wheel."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import venv


def install(wheel: Path, digest: str, dest: Path, *, approved: bool = False) -> None:
    if sys.version_info < (3, 11):
        raise ValueError('Python 3.11 or newer is required')
    wheel = wheel.resolve(strict=True)
    if not wheel.is_file() or not wheel.name.startswith('saw_all_god-') or wheel.suffix != '.whl':
        raise ValueError('Select a reviewed local SAW_ALL_GOD wheel')
    with wheel.open('rb') as source:
        actual = hashlib.file_digest(source, 'sha256').hexdigest()
    if actual != digest.lower():
        raise ValueError('Wheel SHA-256 does not match the trusted expected digest')
    if dest.exists() or dest.is_symlink():
        raise ValueError('Destination already exists; use a fresh environment')
    if not approved:
        print(f'Plan only: install {wheel.name} into {dest}. No files created.')
        return
    venv.EnvBuilder(with_pip=True).create(dest)
    python = dest / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    subprocess.run([str(python.absolute()), '-I', '-m', 'pip', '--isolated',
                    '--disable-pip-version-check', 'install', '--no-index',
                    '--no-deps', str(wheel)], check=True)
    print('Local installation complete. Start the application manually.')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wheel', type=Path, help='Reviewed local wheel file')
    parser.add_argument('--sha256', required=True, help='Expected digest from a trusted source')
    parser.add_argument('--install', action='store_true', help='Explicitly approve local installation')
    args = parser.parse_args()
    try:
        install(args.wheel, args.sha256, Path.cwd() / '.god-venv', approved=args.install)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'Installation stopped: {exc}\n')


if __name__ == '__main__':
    main()
