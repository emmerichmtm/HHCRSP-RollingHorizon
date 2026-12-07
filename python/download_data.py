"""Download authentic benchmark inputs and verify the chapter's SHA256 manifest."""
from pathlib import Path
from urllib.request import urlopen, Request
from zipfile import ZipFile
from io import BytesIO
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
URL = 'https://wcms.itz.uni-halle.de/download.php?down=38055&elem=2882666'

def main():
    manifest = json.loads((ROOT / 'data/SHA256.json').read_text())
    missing = []
    for relative, expected in manifest.items():
        path = ROOT / relative
        if path.exists():
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError(f'Existing input differs from recorded benchmark: {relative}')
        else:
            missing.append(relative)
    if not missing:
        print(f'All {len(manifest)} original inputs already present and verified.')
        return
    print('Downloading original Mankowska--Meisel--Bierwirth benchmark archive.')
    with urlopen(Request(URL, headers={'User-Agent':'HHCRSP-research-reproduction/0.1'}), timeout=90) as response:
        archive = ZipFile(BytesIO(response.read()))
    for relative in missing:
        matches = [n for n in archive.namelist() if Path(n).name == Path(relative).name]
        if len(matches) != 1:
            raise ValueError(f'Expected one archive member for {relative}, found {len(matches)}')
        content = archive.read(matches[0])
        if hashlib.sha256(content).hexdigest() != manifest[relative]:
            raise ValueError(f'Downloaded input has changed: {relative}')
        path = ROOT / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    print(f'Verified {len(manifest)} original inputs. Cite DOI 10.1007/s10729-013-9243-1.')

if __name__ == '__main__':
    main()
