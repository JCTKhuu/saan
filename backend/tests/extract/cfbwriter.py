"""Minimal CFB (OLE) v3 writer for building invented .msg test fixtures."""

import struct

SECT = 512
MINI = 64
CUTOFF = 4096
END, FREE, FATSECT = 0xFFFFFFFE, 0xFFFFFFFF, 0xFFFFFFFD


def _pad(b: bytes, n: int) -> bytes:
    return b + b"\x00" * (-len(b) % n)


def build_cfb(streams: dict[str, bytes]) -> bytes:
    """streams: 'dir/sub/name' -> bytes. Storages are implied by the paths."""
    # directory entries: 0 = root
    entries: list[dict] = [{"name": "Root Entry", "type": 5, "children": [], "data": b""}]
    index: dict[str, int] = {"": 0}

    def ensure_storage(path: str) -> int:
        if path in index:
            return index[path]
        parent, _, name = path.rpartition("/")
        pid = ensure_storage(parent)
        entries.append({"name": name, "type": 1, "children": [], "data": b""})
        index[path] = len(entries) - 1
        entries[pid]["children"].append(index[path])
        return index[path]

    for path, data in streams.items():
        parent, _, name = path.rpartition("/")
        pid = ensure_storage(parent)
        entries.append({"name": name, "type": 2, "children": [], "data": data})
        entries[pid]["children"].append(len(entries) - 1)

    # mini stream
    ministream = b""
    minifat: list[int] = []
    for e in entries:
        if e["type"] == 2 and len(e["data"]) < CUTOFF:
            e["start"] = len(minifat) if e["data"] else END
            n = -(-len(e["data"]) // MINI)
            minifat += [len(minifat) + i + 1 for i in range(n - 1)] + ([END] if n else [])
            ministream += _pad(e["data"], MINI)

    # regular sectors: dir, minifat, ministream, big streams
    n_dir = -(-len(entries) // 4)
    minifat_bytes = _pad(b"".join(struct.pack("<I", x) for x in minifat), SECT)
    n_minifat = len(minifat_bytes) // SECT
    ms_bytes = _pad(ministream, SECT)
    n_ms = len(ms_bytes) // SECT
    big = [e for e in entries if e["type"] == 2 and len(e["data"]) >= CUTOFF]
    data_sectors = n_dir + n_minifat + n_ms + sum(-(-len(e["data"]) // SECT) for e in big)
    n_fat = 1
    while n_fat * 128 < data_sectors + n_fat:
        n_fat += 1
    fat = [FREE] * (n_fat * 128)
    cursor = 0

    def chain(n: int) -> int:
        nonlocal cursor
        start = cursor
        for i in range(n):
            fat[cursor + i] = cursor + i + 1 if i < n - 1 else END
        cursor += n
        return start

    dir_start = chain(n_dir)
    minifat_start = chain(n_minifat) if n_minifat else END
    ms_start = chain(n_ms) if n_ms else END
    big_bytes = b""
    for e in big:
        n = -(-len(e["data"]) // SECT)
        e["start"] = chain(n)
        big_bytes += _pad(e["data"], SECT)
    fat_start = cursor
    for i in range(n_fat):
        fat[cursor + i] = FATSECT
    cursor += n_fat

    # directory: each storage's children chained via right siblings (valid for readers)
    def ent(e: dict, left: int, right: int, child: int) -> bytes:
        name = e["name"].encode("utf-16-le") + b"\x00\x00"
        if e["type"] == 5:
            start, size = ms_start, len(ministream)
        elif e["type"] == 2:
            start, size = e["start"], len(e["data"])
        else:
            start, size = 0, 0
        return struct.pack(
            "<64sHBBIII16sIQQIQ", name, len(name), e["type"], 1, left, right, child,
            b"\x00" * 16, 0, 0, 0, start, size,
        )  # fmt: skip

    raw = b""
    for i, e in enumerate(entries):
        kids = e["children"]
        child = kids[0] if kids else FREE
        right = FREE
        for parent in entries:
            if i in parent["children"]:
                pos = parent["children"].index(i)
                right = parent["children"][pos + 1] if pos + 1 < len(parent["children"]) else FREE
        raw += ent(e, FREE, right, child)
    empty = struct.pack(
        "<64sHBBIII16sIQQIQ", b"", 0, 0, 0, FREE, FREE, FREE, b"\x00" * 16, 0, 0, 0, 0, 0
    )
    raw += empty * (n_dir * 4 - len(entries))

    difat = [fat_start + i for i in range(n_fat)] + [FREE] * (109 - n_fat)
    header = struct.pack(
        "<8s16sHHHHH6sIIIIIIIII",
        bytes.fromhex("D0CF11E0A1B11AE1"), b"\x00" * 16, 0x3E, 3, 0xFFFE, 9, 6, b"\x00" * 6,
        0, n_fat, dir_start, 0, CUTOFF, minifat_start, n_minifat, END, 0,
    )  # fmt: skip
    header += struct.pack("<109I", *difat)
    fat_bytes = b"".join(struct.pack("<I", x) for x in fat)
    return header + raw + minifat_bytes + ms_bytes + big_bytes + fat_bytes


def utf16(s: str) -> bytes:
    return s.encode("utf-16-le")


def build_msg(
    subject: str,
    body: str,
    sender: str,
    attachments: list[tuple[str, bytes]],
    sent_filetime: int | None = None,
) -> bytes:
    s: dict[str, bytes] = {
        "__substg1.0_0037001F": utf16(subject),
        "__substg1.0_1000001F": utf16(body),
        "__substg1.0_5D01001F": utf16(sender),
    }
    if sent_filetime is not None:
        props = b"\x00" * 32 + struct.pack("<IIQ", 0x00390040, 0, sent_filetime)
        s["__properties_version1.0"] = props
    for i, (name, data) in enumerate(attachments):
        base = f"__attach_version1.0_#{i:08X}/"
        s[base + "__substg1.0_3707001F"] = utf16(name)
        s[base + "__substg1.0_37010102"] = data
    return build_cfb(s)
