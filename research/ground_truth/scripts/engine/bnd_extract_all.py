"""Extract every file whose name ends with a suffix from a DCX-compressed BND4 into a folder, reading the archive once.

Usage: python -I bnd_extract_all.py <file.anibnd.dcx> <name_suffix> <out_dir>
The files keep their own names (the last part of the path inside the archive). The output is game data: keep it outside
the repository.
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bnd_names import read_dcx  # noqa: E402


def main():
    b = read_dcx(sys.argv[1])
    out = Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    count = struct.unpack_from("<I", b, 0x0C)[0]
    entry_size = struct.unpack_from("<Q", b, 0x20)[0]
    n = 0
    for i in range(count):
        off = 0x40 + i * entry_size
        size = struct.unpack_from("<Q", b, off + 0x08)[0]
        data_off = struct.unpack_from("<I", b, off + 0x18)[0]
        name_off = struct.unpack_from("<I", b, off + 0x20)[0]
        end = name_off
        while b[end:end + 2] != b"\x00\x00":
            end += 2
        name = b[name_off:end].decode("utf-16-le")
        if name.endswith(sys.argv[2]):
            (out / name.replace("\\", "/").split("/")[-1]).write_bytes(b[data_off:data_off + size])
            n += 1
    print(n, "files to", out)


if __name__ == "__main__":
    main()
