"""Package the current build for Mac without including local state."""
import argparse
from pathlib import Path
import shutil
import stat
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
LAUNCHERS = ('scripts/Open Folio.command', 'scripts/open_folio_mac.py')
STAGE = ROOT / 'src-tauri' / 'folio-monitor'


def monitor_files():
    dist = ROOT / 'dist'
    if not (dist / 'index.html').is_file() or not any((dist / 'assets').glob('*.js')):
        raise SystemExit('Run the Folio production build before packaging.')
    yield from (ROOT / name for name in LAUNCHERS)
    yield from sorted((ROOT / 'backend').rglob('*.py'))
    yield from sorted(path for path in dist.rglob('*')
                      if path.is_file() and path.suffix in {'.html', '.js', '.css', '.svg', '.png', '.ico', '.json', '.webmanifest', '.woff', '.woff2', '.txt'})


def stage_monitor(files):
    # Replace only the generated folder inside this checkout.
    if STAGE.resolve() != STAGE:
        raise SystemExit('Refusing to replace a redirected build folder.')
    if STAGE.exists():
        shutil.rmtree(STAGE)
    for source in files:
        target = STAGE / source.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    runtime = ROOT / 'src-tauri' / 'python-runtime'  # from scripts/bundle-python.mjs, when it was run
    if runtime.is_dir():
        shutil.copytree(runtime, STAGE / 'python')


def write_portable_zip(target, files):
    docs = [ROOT / name for name in ('START-MAC.md', 'requirements.txt', 'THIRD-PARTY-NOTICES.md')]
    with ZipFile(target, 'x') as archive:
        for path in sorted([*files, *docs]):
            relative = path.relative_to(ROOT)
            executable = relative.as_posix() == LAUNCHERS[0]
            archive_path = Path(relative.name) if executable else relative
            entry = ZipInfo((Path('Folio') / archive_path).as_posix())
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | (0o755 if executable else 0o644)) << 16
            content = path.read_bytes()
            if executable:
                content = content.replace(b'\r\n', b'\n')
            archive.writestr(entry, content, compress_type=ZIP_DEFLATED)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--stage-monitor', action='store_true')
    action.add_argument('--portable-zip', type=Path)
    args = parser.parse_args()
    files = list(monitor_files())
    if args.stage_monitor:
        stage_monitor(files)
    else:
        write_portable_zip(args.portable_zip, files)


if __name__ == '__main__':
    main()
