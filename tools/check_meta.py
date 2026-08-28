"""Verify all branding PNGs are metadata-clean (no AIGC cert / EXIF / text chunks)."""
import struct
from pathlib import Path

META = {"tEXt", "iTXt", "zTXt", "eXIf", "AIGC"}
dirty = False
for f in sorted(Path(__file__).parent.glob("*.png")):
    data = f.read_bytes()
    found, pos = [], 8
    ok = data[:8] == b"\x89PNG\r\n\x1a\n"
    while ok and pos < len(data) - 8:
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        ctype = data[pos + 4:pos + 8].decode("latin1")
        found.append(ctype)
        pos += 12 + ln
    meta = sorted(set(found) & META)
    if meta or not ok:
        dirty = True
    print(f"{f.name}: valid_png={ok} metadata_chunks={meta if meta else 'NONE'}")
print("VERDICT:", "STRIP NEEDED" if dirty else "all clean")
