"""Project Zohar-compatible DDS texture export and header validation.

Matches `base/render/services/zr_dds.cpp` in Project Zohar v0.5.0+:
- 2D DDS textures only (no cubemaps, 3D volumes, texture arrays, or premultiplied alpha).
- Supported colour codecs: BC7 (recommended), BC3, BC1 (never on console_alpha / full-alpha UI),
  and uncompressed DX10 RGBA8 (pure-Python built-in writer).
- External GPU block compression auto-detects `texconv`, `compressonatorcli`, `cuttlefish`, or `nvcompress`.
"""

from __future__ import annotations

import shutil
import struct
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

DDS_MAGIC = b"DDS "
DDS_HEADER_SIZE = 124
DDS_PIXELFORMAT_SIZE = 32
DDS_DX10_SIZE = 20

DDSD_CAPS = 0x1
DDSD_HEIGHT = 0x2
DDSD_WIDTH = 0x4
DDSD_PITCH = 0x8
DDSD_PIXELFORMAT = 0x1000
DDSD_MIPMAPCOUNT = 0x20000
DDSD_DEPTH = 0x800000

DDPF_FOURCC = 0x4
DDSCAPS_TEXTURE = 0x1000
DDSCAPS2_CUBEMAP = 0x200
DDSCAPS2_VOLUME = 0x200000

D3D10_RESOURCE_DIMENSION_TEXTURE2D = 3
D3D10_RESOURCE_MISC_TEXTURECUBE = 0x4
DDS_ALPHA_MODE_STRAIGHT = 1
DDS_ALPHA_MODE_PREMULTIPLIED = 2
DDS_ALPHA_MODE_MASK = 0x7

FOURCC_DX10 = b"DX10"
FOURCC_LEGACY_MAP: dict[bytes, str] = {
    b"DXT1": "BC1",
    b"DXT3": "BC2",
    b"DXT5": "BC3",
}

DXGI_FORMAT_R8G8B8A8_UNORM = 28
DXGI_FORMAT_R8G8B8A8_UNORM_SRGB = 29
DXGI_FORMAT_BC1_UNORM = 71
DXGI_FORMAT_BC1_UNORM_SRGB = 72
DXGI_FORMAT_BC2_UNORM = 74
DXGI_FORMAT_BC2_UNORM_SRGB = 75
DXGI_FORMAT_BC3_UNORM = 77
DXGI_FORMAT_BC3_UNORM_SRGB = 78
DXGI_FORMAT_B8G8R8A8_UNORM = 87
DXGI_FORMAT_B8G8R8X8_UNORM = 88
DXGI_FORMAT_B8G8R8A8_UNORM_SRGB = 91
DXGI_FORMAT_B8G8R8X8_UNORM_SRGB = 93
DXGI_FORMAT_BC7_UNORM = 98
DXGI_FORMAT_BC7_UNORM_SRGB = 99

DXGI_COLOR_FORMATS: dict[int, tuple[str, bool]] = {
    DXGI_FORMAT_R8G8B8A8_UNORM: ("RGBA8", False),
    DXGI_FORMAT_R8G8B8A8_UNORM_SRGB: ("RGBA8", True),
    DXGI_FORMAT_BC1_UNORM: ("BC1", False),
    DXGI_FORMAT_BC1_UNORM_SRGB: ("BC1", True),
    DXGI_FORMAT_BC2_UNORM: ("BC2", False),
    DXGI_FORMAT_BC2_UNORM_SRGB: ("BC2", True),
    DXGI_FORMAT_BC3_UNORM: ("BC3", False),
    DXGI_FORMAT_BC3_UNORM_SRGB: ("BC3", True),
    DXGI_FORMAT_B8G8R8A8_UNORM: ("BGRA8", False),
    DXGI_FORMAT_B8G8R8X8_UNORM: ("BGRX8", False),
    DXGI_FORMAT_B8G8R8A8_UNORM_SRGB: ("BGRA8", True),
    DXGI_FORMAT_B8G8R8X8_UNORM_SRGB: ("BGRX8", True),
    DXGI_FORMAT_BC7_UNORM: ("BC7", False),
    DXGI_FORMAT_BC7_UNORM_SRGB: ("BC7", True),
}

SUPPORTED_CODECS = ("bc7", "bc3", "bc1", "rgba8")


@dataclass(frozen=True)
class DdsEncoder:
    """Discovered external GPU block compressor."""

    kind: str  # "texconv" | "compressonatorcli" | "cuttlefish" | "nvcompress"
    executable: Path


@dataclass(frozen=True)
class DdsInfo:
    """Parsed DDS header summary validated against Project Zohar zr_dds.cpp."""

    width: int
    height: int
    codec: str
    srgb: bool
    mip_count: int
    dx10: bool
    data_bytes: int


def detect_dds_encoder(explicit_path: Path | None = None) -> DdsEncoder | None:
    """Find a supported external DDS BC7/BC3 encoder on PATH or at an explicit path."""
    candidates = ("texconv", "compressonatorcli", "cuttlefish", "nvcompress")
    if explicit_path is not None:
        p = Path(explicit_path)
        if not p.exists():
            raise FileNotFoundError(f"Explicit DDS encoder not found: {p}")
        stem = p.stem.lower()
        for kind in candidates:
            if kind in stem:
                return DdsEncoder(kind=kind, executable=p)
        raise ValueError(f"Unrecognized DDS encoder binary name: {p.name}")

    for kind in candidates:
        found = shutil.which(kind)
        if found:
            return DdsEncoder(kind=kind, executable=Path(found))
    return None


def write_rgba8_dds(image: Image.Image, out_path: Path) -> Path:
    """Write a Project Zohar-compatible uncompressed DX10 RGBA8 DDS (straight alpha, 1 mip)."""
    rgba = image.convert("RGBA") if image.mode != "RGBA" else image
    w, h = rgba.size
    if w <= 0 or h <= 0:
        raise ValueError(f"Invalid image dimensions for DDS: {w}x{h}")
    pitch = w * 4
    flags = DDSD_CAPS | DDSD_HEIGHT | DDSD_WIDTH | DDSD_PITCH | DDSD_PIXELFORMAT | DDSD_MIPMAPCOUNT

    header = bytearray(DDS_HEADER_SIZE)
    struct.pack_into("<IIIIIII", header, 0, DDS_HEADER_SIZE, flags, h, w, pitch, 1, 1)
    # DDS_PIXELFORMAT at offset 72
    struct.pack_into("<II4sIIIII", header, 72, DDS_PIXELFORMAT_SIZE, DDPF_FOURCC, FOURCC_DX10, 0, 0, 0, 0, 0)
    # dwCaps at offset 104
    struct.pack_into("<I", header, 104, DDSCAPS_TEXTURE)

    dx10 = struct.pack(
        "<IIIII",
        DXGI_FORMAT_R8G8B8A8_UNORM,
        D3D10_RESOURCE_DIMENSION_TEXTURE2D,
        0,
        1,
        DDS_ALPHA_MODE_STRAIGHT,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("wb") as fh:
        fh.write(DDS_MAGIC)
        fh.write(header)
        fh.write(dx10)
        fh.write(rgba.tobytes("raw", "RGBA"))
    return out_path


def inspect_dds(path: Path, max_side: int = 8192) -> DdsInfo:
    """Parse and validate a DDS file against Project Zohar's zr_dds.cpp color picture rules."""
    raw = path.read_bytes()
    if len(raw) < 4 + DDS_HEADER_SIZE or raw[:4] != DDS_MAGIC:
        raise ValueError(f"{path}: not a valid DDS file")

    hdr = raw[4 : 4 + DDS_HEADER_SIZE]
    hdr_size, flags, height, width, _pitch, depth, raw_mips = struct.unpack_from("<IIIIIII", hdr, 0)
    pf_size, pf_flags, fourcc = struct.unpack_from("<II4s", hdr, 72)
    caps2 = struct.unpack_from("<I", hdr, 108)[0]

    if hdr_size != DDS_HEADER_SIZE or pf_size != DDS_PIXELFORMAT_SIZE:
        raise ValueError(f"{path}: invalid DDS header sizes")
    if caps2 & DDSCAPS2_CUBEMAP:
        raise ValueError(f"{path}: DDS cubemaps are not supported by Project Zohar")
    if (caps2 & DDSCAPS2_VOLUME) or ((flags & DDSD_DEPTH) and depth > 1):
        raise ValueError(f"{path}: 3D volume DDS textures are not supported by Project Zohar")
    if width == 0 or height == 0 or width > max_side or height > max_side:
        raise ValueError(f"{path}: invalid DDS dimensions {width}x{height} (max {max_side})")

    offset = 4 + DDS_HEADER_SIZE
    mip_count = max(1, raw_mips) if (flags & DDSD_MIPMAPCOUNT) else 1

    if not (pf_flags & DDPF_FOURCC):
        raise ValueError(f"{path}: legacy non-FourCC DDS is discouraged; use DX10 DDS")

    if fourcc == FOURCC_DX10:
        if len(raw) < offset + DDS_DX10_SIZE:
            raise ValueError(f"{path}: truncated DX10 header")
        dxgi, dim, misc, array_size, misc2 = struct.unpack_from("<IIIII", raw, offset)
        offset += DDS_DX10_SIZE
        if dim != D3D10_RESOURCE_DIMENSION_TEXTURE2D:
            raise ValueError(f"{path}: only 2D DDS textures are supported")
        if misc & D3D10_RESOURCE_MISC_TEXTURECUBE:
            raise ValueError(f"{path}: DDS cubemaps are not supported")
        if array_size != 1:
            raise ValueError(f"{path}: DDS texture arrays are not supported")
        if (misc2 & DDS_ALPHA_MODE_MASK) == DDS_ALPHA_MODE_PREMULTIPLIED:
            raise ValueError(f"{path}: premultiplied alpha DDS is refused by Project Zohar")
        if dxgi not in DXGI_COLOR_FORMATS:
            raise ValueError(f"{path}: unsupported DXGI_FORMAT ({dxgi}) for color texture")
        codec, srgb = DXGI_COLOR_FORMATS[dxgi]
        dx10 = True
    elif fourcc in FOURCC_LEGACY_MAP:
        codec, srgb, dx10 = FOURCC_LEGACY_MAP[fourcc], False, False
    else:
        raise ValueError(f"{path}: unsupported DDS FourCC {fourcc!r}")

    data_bytes = len(raw) - offset
    if data_bytes <= 0:
        raise ValueError(f"{path}: DDS payload is empty")

    return DdsInfo(
        width=width,
        height=height,
        codec=codec,
        srgb=srgb,
        mip_count=mip_count,
        dx10=dx10,
        data_bytes=data_bytes,
    )


def export_dds(
    image: Image.Image,
    out_path: Path,
    *,
    codec: str = "bc7",
    console_alpha: bool = False,
    mips: int = 1,
    encoder: DdsEncoder | None = None,
) -> Path:
    """Export an 8-bit RGBA Pillow Image to a Project Zohar-compatible DDS texture."""
    norm_codec = codec.lower()
    if norm_codec not in SUPPORTED_CODECS:
        raise ValueError(f"Unsupported DDS codec {codec!r}: expected one of {SUPPORTED_CODECS}")

    rgba = image.convert("RGBA") if image.mode != "RGBA" else image
    w, h = rgba.size

    if console_alpha and norm_codec == "bc1":
        raise ValueError(
            f"Refusing BC1 for console-alpha (128 opaque) texture {out_path.name}; use BC7, BC3, or RGBA8"
        )

    if norm_codec == "rgba8":
        write_rgba8_dds(rgba, out_path)
        inspect_dds(out_path)
        return out_path

    if w % 4 != 0 or h % 4 != 0:
        raise ValueError(
            f"Block-compressed DDS ({norm_codec.upper()}) requires dimensions divisible by 4, got {w}x{h}"
        )

    enc = encoder or detect_dds_encoder()
    if enc is None:
        raise RuntimeError(
            f"Requested DDS codec '{norm_codec}' but no external BC7/BC3 encoder "
            "(texconv, compressonatorcli, cuttlefish, nvcompress) was found on PATH. "
            "Install DirectXTex `texconv`, pass `--dds-encoder <path>`, or use `--format png` / `--dds-codec rgba8`."
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="xmui_dds_") as tmp:
        tmp_dir = Path(tmp)
        src_png = tmp_dir / f"{out_path.stem}.png"
        rgba.save(src_png, format="PNG")

        if enc.kind == "texconv":
            fmt_flag = {"bc7": "BC7_UNORM", "bc3": "BC3_UNORM", "bc1": "BC1_UNORM"}[norm_codec]
            cmd = [
                str(enc.executable),
                "-f",
                fmt_flag,
                "-dx10",
                "-m",
                str(max(1, mips)),
                "-nologo",
                "-y",
                "-o",
                str(tmp_dir),
                str(src_png),
            ]
            produced = tmp_dir / f"{out_path.stem}.dds"
        elif enc.kind == "compressonatorcli":
            fmt_flag = {"bc7": "BC7", "bc3": "BC3", "bc1": "BC1"}[norm_codec]
            produced = tmp_dir / f"{out_path.stem}.dds"
            cmd = [
                str(enc.executable),
                "-fd",
                fmt_flag,
                "-miplevels",
                str(max(1, mips)),
                str(src_png),
                str(produced),
            ]
        elif enc.kind == "cuttlefish":
            fmt_flag = {"bc7": "BC7", "bc3": "BC3", "bc1": "BC1"}[norm_codec]
            produced = tmp_dir / f"{out_path.stem}.dds"
            cmd = [
                str(enc.executable),
                "-i",
                str(src_png),
                "-o",
                str(produced),
                "-f",
                fmt_flag,
                "-t",
                "u8",
            ]
            if mips <= 1:
                cmd.extend(["-m", "1"])
        else:  # nvcompress
            if norm_codec == "bc7":
                fmt_flag = "-bc7"
            elif norm_codec == "bc3":
                fmt_flag = "-bc3"
            else:
                fmt_flag = "-bc1"
            produced = tmp_dir / f"{out_path.stem}.dds"
            cmd = [str(enc.executable), fmt_flag]
            if mips <= 1:
                cmd.append("-nomips")
            cmd.extend([str(src_png), str(produced)])

        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0 or not produced.exists():
            raise RuntimeError(
                f"{enc.kind} failed (exit {proc.returncode}) encoding {out_path.name}:\n"
                f"{proc.stdout}\n{proc.stderr}".strip()
            )
        shutil.copy2(produced, out_path)

    inspect_dds(out_path)
    return out_path
