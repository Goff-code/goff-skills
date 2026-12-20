"""Check aligned and independently placed sources, then pack reusable PNGs. Requires Pillow."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import NamedTuple, Optional
import unicodedata
import zipfile

try:
    from PIL import Image
except ImportError:
    sys.exit("This script requires Python with Pillow. Select an interpreter with PIL installed.")


class Asset(NamedTuple):
    path: Path
    archive_name: str
    mask: Optional[Path]
    complete: Optional[Path]
    kind: str
    blend: str
    standalone: bool


def ordered_leaves(layers, prefix=""):
    """Keep the manifest's bottom-to-top order, including nested groups."""
    if not isinstance(layers, list) or not layers:
        raise ValueError(f"{prefix or 'manifest'} must have a nonempty layers array")
    names = set()
    for index, layer in enumerate(layers, 1):
        if not isinstance(layer, dict):
            raise ValueError(f"Invalid layer at {prefix}{index}")
        name = layer.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"Missing layer name at {prefix}{index}")
        normalized = unicodedata.normalize("NFC", name.strip()).casefold()
        if normalized in names:
            raise ValueError(f"Duplicate sibling name at {prefix}{name}")
        names.add(normalized)
        safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name.strip()).rstrip(". ")
        entry = f"{prefix}{index:02d} {safe_name or 'layer'}"
        kind = layer.get("type")
        for field in ("mask", "completeFile", "blend", "standalone", "smart", "place"):
            if field in layer and kind != "raster":
                raise ValueError(f"{entry}: {field} is supported only on a raster layer")
        if layer.get("blend", "normal") not in ("normal", "multiply"):
            raise ValueError(f"{entry}: blend must be normal or multiply")
        if "standalone" in layer and type(layer["standalone"]) is not bool:
            raise ValueError(f"{entry}: standalone must be true or false")
        if type(layer.get("smart", False)) is not bool:
            raise ValueError(f"{entry}: smart must be true or false")
        if "place" in layer:
            box = layer["place"]
            if not (layer.get("smart") and isinstance(box, list) and len(box) == 4 and
                    all(type(i) is int for i in box) and box[2] > 0 and box[3] > 0):
                raise ValueError(f"{entry}: place needs smart:true and integer [left,top,width,height]")
        if kind == "curves":
            points = layer.get("points")
            if ("file" in layer or type(layer.get("clip", False)) is not bool or
                    not isinstance(points, list) or not 2 <= len(points) <= 16 or
                    not all(isinstance(pair, list) and len(pair) == 2 and
                            all(type(x) is int and 0 <= x <= 255 for x in pair) for pair in points) or
                    any(a[0] >= b[0] for a, b in zip(points, points[1:]))):
                raise ValueError(f"{entry}: expected ordered RGB curve points and optional clip boolean")
            yield layer, entry
        elif kind == "group":
            yield from ordered_leaves(layer.get("layers"), entry + "/")
        elif kind in ("raster", "text"):
            yield layer, entry + ".png"
        else:
            raise ValueError(f"{entry} has an unknown layer type: {kind!r}")


def alpha_extrema(image):
    if "A" in image.getbands():
        return image.getchannel("A").getextrema()
    if "transparency" in image.info:
        return image.convert("RGBA").getchannel("A").getextrema()
    return 255, 255


def image_alpha(path, canvas=None):
    # verify() checks the PNG chunks. Reopen to decode pixels and measure alpha.
    with Image.open(path) as image:
        if image.format != "PNG" or getattr(image, "n_frames", 1) != 1:
            raise ValueError(f"{path}: expected a single-frame PNG")
        if canvas is not None and image.size != canvas:
            raise ValueError(f"{path}: {image.size} differs from the canvas {canvas}")
        image.verify()
    with Image.open(path) as image:
        image.load()
        return alpha_extrema(image)


def input_path(directory, value, label):
    if (not isinstance(value, str) or re.search(r"^/|[\\:]|(?:^|/)\.\.(?:/|$)|%[0-9a-fA-F]{2}", value)
            or Path(value).suffix.lower() != ".png"):
        raise ValueError(f"{label}: use a relative .png path under the manifest directory with / separators")
    return (directory / value).resolve()


def check_mask(mask_path, canvas):
    # PNG IHDR encodes bit depth and color type at bytes 24 and 25.
    with mask_path.open("rb") as data:
        header = data.read(26)
    with Image.open(mask_path) as mask:
        if (mask.format != "PNG" or mask.mode != "L" or header[24:26] != bytes((8, 0))
                or "transparency" in mask.info or getattr(mask, "n_frames", 1) != 1 or mask.size != canvas):
            raise ValueError(f"{mask_path}: mask must be a full-canvas, opaque, 8-bit grayscale PNG")
        mask.verify()


def masked_image(path, mask_path, canvas):
    check_mask(mask_path, canvas)
    with Image.open(mask_path) as mask, Image.open(path) as raw:
        image = raw.convert("RGBA")
        effective = Image.composite(image.getchannel("A"), Image.new("L", canvas, 0), mask)
        image.putalpha(effective)
        return image


def check_source(path, canvas):
    with Image.open(path) as source:
        size = source.size
        if source.getexif().get(274, 1) in (5, 6, 7, 8):
            size = size[::-1]
        if source.format not in ("JPEG", "PNG") or size != canvas:
            raise ValueError(f"Source {source.format} {size} must be a JPG/PNG matching {canvas}")
        return source.format == "PNG" and alpha_extrema(source)[0] < 255


def check_layers(manifest, source, require_text, *, no_masks=False, standalone_only=False):
    doc = json.loads(manifest.read_text(encoding="utf-8-sig"))
    if not isinstance(doc, dict):
        raise ValueError("Expected a JSON object")
    canvas = doc.get("width"), doc.get("height")
    if any(type(side) is not int or side < 1 for side in canvas):
        raise ValueError("width and height must be positive integers")
    source_transparent = check_source(source, canvas) if source else False
    transparent = doc.get("transparentBackground", source_transparent)
    if type(transparent) is not bool:
        raise ValueError("transparentBackground must be true or false")
    entries = []
    used_files = {}
    leaves = list(ordered_leaves(doc.get("layers")))
    if not transparent and leaves[0][0].get("role") != "background":
        raise ValueError("The bottom raster of an opaque scene must have role 'background'")
    for index, (layer, archive_path) in enumerate(leaves):
        background = layer.get("role") == "background"
        if background and (index != 0 or layer["type"] != "raster"):
            raise ValueError(f"{archive_path}: the background must be the first raster at the bottom")
        if layer["type"] == "curves":
            print(f"{archive_path}: native curves adjustment")
            continue
        file = layer.get("file")
        if file is None and layer["type"] == "text" and not require_text:
            print(f"{archive_path}: editable text; render PNG needed for --zip")
            continue
        if not isinstance(file, str) or not file.strip():
            raise ValueError(f"{archive_path}: missing PNG file (render text before packing)")
        path = input_path(manifest.parent, file, archive_path)
        if path in used_files and not ("place" in layer and used_files[path] and layer.get("standalone") is False):
            raise ValueError(f"{archive_path}: repeated PNG (use a separate placement and standalone:false for instances): {path}")
        used_files[path] = "place" in layer
        if layer["type"] == "text" and not path.exists() and not require_text:
            print(f"{archive_path}: 待 PSD 导出文字 PNG ({file})")
            continue
        placed = "place" in layer
        if placed:
            x, y, w, h = layer["place"]
            if x >= canvas[0] or y >= canvas[1] or x + w <= 0 or y + h <= 0:
                raise ValueError(f"{archive_path}: placement outside canvas")
            if background and not transparent and (x > 0 or y > 0 or x+w < canvas[0] or y+h < canvas[1]):
                raise ValueError(f"{archive_path}: background does not cover canvas")
        low, high = image_alpha(path, None if placed else canvas)
        raw_low = low
        if high == 0:
            raise ValueError(f"{archive_path}: empty layer, all alpha values are zero")
        mask_path = None
        if "mask" in layer:
            if no_masks:
                raise ValueError(f"{archive_path}: remove mask from the no-mask manifest and supply a PNG with final alpha")
            mask_path = input_path(manifest.parent, layer["mask"], archive_path + " mask")
            if mask_path == path:
                raise ValueError(f"{archive_path}: use separate artwork and mask files")
            if placed:
                # Photoshop performs the transform. Test the mask separately, then verify the actual solo.
                check_mask(mask_path, canvas)
                with Image.open(mask_path) as mask:
                    low, high = mask.getextrema()
            else:
                with masked_image(path, mask_path, canvas) as rendered:
                    low, high = alpha_extrema(rendered)
            if high == 0:
                raise ValueError(f"{archive_path}: native mask fully hides the recoverable source")
        if background and not transparent and low != 255:
            raise ValueError(f"{archive_path}: incomplete background, minimum alpha is {low}")
        # A tightly cropped, originally translucent subject can cover every pixel.
        single_raster = transparent and len(leaves) == 1 and layer["type"] == "raster"
        overlay = layer.get("role") == "overlay" and layer["type"] == "raster"
        full_canvas_alpha = low < 255 and (single_raster or overlay)
        surface = layer.get("role") == "surface" and layer["type"] == "raster"
        if surface and not mask_path and not placed and low == 255:
            raise ValueError(f"{archive_path}: a full opaque surface needs a real mask or placement")
        if not background and not surface and low != 0 and not full_canvas_alpha:
            raise ValueError(f"{archive_path}: no fully transparent exterior (minimum alpha {low})")
        complete_path = None
        if "completeFile" in layer:
            complete_path = input_path(manifest.parent, layer["completeFile"], archive_path + " completeFile")
            full_low, full_high = image_alpha(complete_path)
            if full_high == 0 or (not background and not surface and not overlay and full_low != 0):
                raise ValueError(f"{archive_path}: complete standalone asset needs visible pixels and a transparent exterior")
        standalone = layer.get("standalone", True)
        if (standalone_only and standalone and mask_path and complete_path is None and not background and not surface
                and raw_low != 0 and not ((overlay or single_raster) and raw_low < 255)):
            raise ValueError(f"{archive_path}: original has no transparent exterior; supply a clean completeFile")
        print(f"{archive_path}: {layer.get('place', canvas)}, alpha {low}..{high}")
        entries.append(Asset(path, archive_path, mask_path, complete_path, layer["type"],
                             layer.get("blend", "normal"), standalone))
    return entries


def stream_digest(stream):
    check = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        check.update(block)
    return check.hexdigest()


def pack(entries, destination, standalone_only=False):
    if destination.suffix.lower() != ".zip":
        raise ValueError("The archive destination must end in .zip")
    if standalone_only:
        entries = [asset for asset in entries if asset.kind == "raster" and asset.standalone]
        if not entries:
            raise ValueError("No complete raster assets were selected for the customer package")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as temp:
        temporary = Path(temp.name)
    try:
        expected = []
        originals = {}
        placement = []
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_STORED) as archive:
            def include_original(path, member):
                archive.write(path, member)
                expected.append(member)
                originals[member] = path

            with Image.open(entries[0].path) as first:
                canvas = first.size
            for asset in entries:
                if standalone_only:
                    include_original(asset.complete or asset.path, asset.archive_name)
                    continue
                layer = {"file": asset.archive_name, "type": asset.kind, "blend": asset.blend}
                placement.append(layer)
                if asset.mask is None:
                    include_original(asset.path, asset.archive_name)
                else:
                    with masked_image(asset.path, asset.mask, canvas) as rendered, archive.open(
                            asset.archive_name, "w", force_zip64=True) as out:
                        rendered.save(out, "PNG")
                    expected.append(asset.archive_name)
                    folder = "蒙版源件/" + asset.archive_name[:-4] + "/"
                    include_original(asset.path, folder + "完整原件.png")
                    include_original(asset.mask, folder + "显示蒙版.png")
                if asset.complete is not None:
                    member = "完整独立素材/" + asset.archive_name
                    include_original(asset.complete, member)
                    layer["completeFile"] = member
            if not standalone_only:
                metadata = "复装清单.json"
                archive.writestr(metadata, json.dumps({
                    "width": canvas[0], "height": canvas[1], "layerOrder": "bottom-to-top", "layers": placement,
                }, ensure_ascii=False, indent=2) + "\n")
                expected.append(metadata)
        with zipfile.ZipFile(temporary) as archive:
            if archive.namelist() != expected or archive.testzip() is not None:
                raise ValueError("ZIP order or integrity check failed")
            for member, original in originals.items():
                with archive.open(member) as packed, original.open("rb") as source:
                    if stream_digest(packed) != stream_digest(source):
                        raise ValueError(f"ZIP member differs from its source: {member}")
        # Reserve the name exclusively; another run may have finished this ZIP.
        with destination.open("xb"):
            pass
        try:
            os.replace(temporary, destination)
        except OSError:
            destination.unlink()
            raise
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--source", type=Path, help="Also check the original JPG/PNG display dimensions")
    parser.add_argument("--no-masks", action="store_true", help="Require final alpha in the PNGs and reject PSD mask entries")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--standalone-zip", type=Path, help="Write complete standalone PNG assets only, without PSD masks")
    output.add_argument("--zip", type=Path, help="Write the layer replay bundle, including optional masks and text renders")
    args = parser.parse_args()
    destination = args.standalone_zip or args.zip
    try:
        if args.zip:
            doc = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
            if any(layer.get("smart") or layer["type"] == "curves" for layer, _ in ordered_leaves(doc["layers"])):
                raise ValueError("For native smart objects or curves retain the PSD and manifest. Use --standalone-zip for independent PNGs.")
        entries = check_layers(args.manifest, args.source, bool(args.zip), no_masks=args.no_masks,
                               standalone_only=bool(args.standalone_zip))
        if destination:
            pack(entries, destination, standalone_only=bool(args.standalone_zip))
        print(f"OK: {len(entries)} layer PNGs checked" + (f", archive: {destination}" if destination else ""))
    except (ValueError, OSError, SyntaxError, zipfile.BadZipFile) as error:
        parser.exit(1, f"Asset check failed: {error}\n")


if __name__ == "__main__":
    main()
