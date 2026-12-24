"""Verify full-resolution reconstruction and object-toggle evidence for goff-psd."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

from PIL import Image, ImageCms
from check_assets import masked_image, ordered_leaves, input_path
from check_fidelity import ensure_same_encoding, load_rgba, region_stats, roi_box
from check_reveal import measure


def digest(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def layer_path(value):
    if not isinstance(value, list) or not value or not all(isinstance(s, str) and s for s in value):
        raise ValueError(f"Expected a nonempty layer-name path: {value!r}")
    return tuple(value)


def layer_map(layers, parent=()):
    for item in layers:
        path = parent + (item["name"],)
        if item["type"] == "group":
            yield from layer_map(item["layers"], path)
        else:
            yield path, item


def state(only=(), hide=(), unmask=()):
    return tuple(frozenset(paths) for paths in (only, hide, unmask))


def changes(a, b):
    stats = region_stats(a, b, (0, 0, *a.size), 100)
    return stats["canvas"]["pixels"] - stats["canvas"]["exact_pixels"]


def audit(original, manifest, proof, plan):
    doc, spec, rubric = (read_json(p) for p in (manifest, proof, plan))
    reference = rubric.get("referenceKind", "original")
    if reference not in ("original", "approved", "save"):
        raise ValueError("Use original, approved or save as referenceKind")
    if reference == "save" and not doc.get("beforeSave"):
        raise ValueError("A save check needs an independently rendered beforeSave PNG")
    if doc.get("beforeSave") and (reference == "save") != original.samefile(manifest.parent / doc["beforeSave"]):
        raise ValueError("The beforeSave image can measure only save/reopen consistency")
    original_image, meta = load_rgba(original)
    canvas = original_image.size
    if tuple(doc[k] for k in ("width", "height")) != canvas:
        raise ValueError("Manifest and oriented source dimensions differ")
    psd = (manifest.parent / doc["output"]).resolve()
    if not psd.samefile(proof.parent / spec["psd"]):
        raise ValueError("Manifest and native proof reference different PSDs")
    with Image.open(psd) as im:
        if im.format != "PSD" or im.size != canvas:
            raise ValueError("Expected a PSD of the same dimensions")
        recorded_layers = im.n_frames
    list(ordered_leaves(doc["layers"]))
    leaves = dict(layer_map(doc["layers"]))
    objects = [layer_path(p) for p in rubric["objects"]]
    support = {layer_path(p) for p in rubric.get("support", [])}
    bg = {p for p, layer in leaves.items() if layer.get("role") == "background"}
    if not objects or len(set(objects)) != len(objects) or support.intersection(objects):
        raise ValueError("Declare each editable object once, separate from support layers")
    if bg & (support | set(objects)) or set(objects) | support | bg != set(leaves):
        raise ValueError("Declare every leaf as an editable object, a background or a support layer")

    def load(path):
        image, info = load_rgba(path, require_png=True)
        ensure_same_encoding(meta, info)
        if image.size != canvas:
            raise ValueError(f"Wrong canvas: {path}")
        return image

    index = {}
    restored = None
    files = set()
    embedded = {}
    moves = ([rubric["move"]] if "move" in rubric else []) + rubric.get("moves", [])
    moved = []
    for shot in spec["shots"]:
        path = (proof.parent / shot["file"]).resolve()
        if path.suffix.lower() != ".png":
            continue
        if path in files:
            raise ValueError(f"Proof file reused across states: {path}")
        files.add(path)
        if "roundtrip" in shot:
            if restored is not None or shot["roundtrip"] is not True or set(shot) != {"file", "roundtrip"}:
                raise ValueError("Expected one dedicated native roundtrip PNG")
            restored = path
            continue
        if "embedded" in shot:
            obj = layer_path(shot["embedded"])
            if obj in embedded or not leaves[obj].get("smart"):
                raise ValueError("Unexpected or duplicate embedded proof")
            embedded[obj] = path
            continue
        if "move" in shot:
            if not any(k in shot for k in ("only", "hide", "unmask", "text")):
                moved.append((shot["move"], path))
            continue
        sel = shot.get("only", [])
        if "text" in shot:
            sel = [shot["text"]]
        key = state(*[[layer_path(p) for p in a] for a in (sel, shot.get("hide", []), shot.get("unmask", []))])
        index.setdefault(key, path)

    def shot(key):
        if key not in index:
            raise ValueError(f"Missing native PNG proof for state {key}")
        return load(index[key])

    if original.samefile(index[state()]):
        raise ValueError("Full PSD proof and original must be distinct files")
    full = shot(state())
    fidelity = region_stats(original_image, full, (0, 0, *canvas), 99)
    visible = fidelity["visible_union"]
    total = visible["pixels"]
    if not total:
        raise ValueError("No visible source or output pixels to measure")
    exact = visible["exact_pixels"]
    delta = total - exact
    matches = fidelity["meets_threshold"]
    failures = []
    report = {"psd_file": doc["output"], "source_sha256": digest(original), "psd_sha256": digest(psd), "full_png_sha256": digest(index[state()]),
              "size": canvas, "encoding": meta["encoding"], "pixels": canvas[0] * canvas[1],
              "visible_pixels": total, "excluded_transparent_pixels": canvas[0] * canvas[1] - total,
              "exact_pixels": exact, "different_pixels": delta, "exact_percent": 100 * exact / total,
              "reference_kind": reference, "pixel_pass": matches, "required_percent": 99,
              "canvas_exact_percent": fidelity["canvas"]["exact_pct"], "embedded": [], "moves": [], "objects": [], "reveal": [], "failures": failures}
    if restored is None:
        raise ValueError("Missing native visibility roundtrip. Regenerate the proof plan.")
    report["roundtrip_changed_pixels"] = changes(full, load(restored))
    if report["roundtrip_changed_pixels"]:
        failures.append("Restoring visibility changed the saved composition")
    toggles = {}
    report["toggles"] = []
    for p in dict.fromkeys(p[:n] for p in leaves for n in range(1, len(p) + 1)):
        key = state(hide=[p])
        if key not in index:
            raise ValueError(f"Missing single-hide PNG for {p}. Group and child checks are separate.")
        toggles[p] = changes(full, shot(key))
        row = {"path": p, "kind": leaves[p]["type"] if p in leaves else "group",
               "off": str(index[key].relative_to(proof.parent.resolve())),
               "changed_pixels": toggles[p], "review": "pending" if toggles[p] else "inspect_occlusion"}
        if p in leaves and row["kind"] != "curves":
            solo_key = state(only=[p])
            if solo_key not in index:
                raise ValueError(f"Missing solo PNG for {p}")
            if p in support and not leaves[p].get("mask"):
                shot(solo_key)
            row["solo"] = str(index[solo_key].relative_to(proof.parent.resolve()))
        report["toggles"].append(row)
    if len(leaves) > 1 and recorded_layers < 2:
        failures.append("PSD contains no editable layer stack for the declared multi-layer manifest")
    if not doc.get("transparentBackground", not bg and original_image.getchannel("A").getextrema()[0] < 255) and full.getchannel("A").getextrema()[0] != 255:
        failures.append("Unintended transparency in opaque output. Check placement and resampled edges.")
    if full.getchannel("A").getextrema() == (255, 255):
        with Image.open(psd) as im:
            if changes(im.convert("RGBA"), full):
                failures.append("PSD merged pixels differ from the declared native full export")
    for move in moves:
        at = layer_path(move["layer"])
        if not any(p[:len(at)] == at for p in objects):
            raise ValueError("Move must affect a declared object")
        path = next((p for spec_move, p in moved if spec_move == move), None)
        changed = changes(full, load(path)) if path else 0
        report["moves"].append({"layer": move["layer"], "changed_pixels": changed})
        if not changed:
            failures.append(f"Missing visible move: {move['layer']}")


    if "baseSource" in rubric and (len(bg) != 1 or not leaves[next(iter(bg))].get("smart")):
        raise ValueError("baseSource requires exactly one embedded bottom background")
    if not moves and len(leaves) > 1:
        failures.append("Missing move proof for a principal object")
    for p, layer in leaves.items():
        if layer["type"] == "curves":
            if p not in support:
                raise ValueError("Declare curve adjustments as support")
            if not changes(full, shot(state(hide=[p]))):
                failures.append(f"No visible curve effect: {p}")
            continue
        asset = input_path(manifest.parent, layer["file"], "artwork")
        raw_art, art_meta = load_rgba(asset, require_png=True)
        ensure_same_encoding(meta, art_meta)
        if "place" not in layer and raw_art.size != canvas:
            raise ValueError(f"Unexpected asset dimensions: {p}")
        if layer.get("smart"):
            if p not in embedded or embedded[p].samefile(asset):
                raise ValueError(f"Missing independent embedded proof: {p}")
            inner, inner_meta = load_rgba(embedded[p], require_png=True)
            ensure_same_encoding(art_meta, inner_meta)
            # Photoshop's Convert to Smart Object trims only the outer, fully transparent
            # rows/columns of a cutout. Never excuse a crop of the original photograph.
            expected_inner = raw_art
            trim = None
            if inner.size != raw_art.size and p not in bg:
                trim = raw_art.getchannel("A").getbbox()
                if trim:
                    expected_inner = raw_art.crop(trim)
            if inner.size != expected_inner.size or changes(inner, expected_inner):
                failures.append(f"Embedded content differs from asset: {p}")
            report["embedded"].append({"layer": p, "size": inner.size, "trim_box": trim, "asset_sha256": digest(asset)})
            if p in bg and "baseSource" in rubric:
                base_path = input_path(manifest.parent, rubric["baseSource"], "baseSource")
                base_photo, base_meta = load_rgba(base_path, require_png=True)
                ensure_same_encoding(base_meta, inner_meta)
                if base_path.samefile(embedded[p]):
                    raise ValueError("Use a separate customer source for baseSource")
                count = changes(inner, base_photo) if inner.size == base_photo.size else None
                report["base_changed_pixels"] = count
                if count != 0:
                    failures.append("Embedded background differs from the customer original")
        # The incoming base photo can be a complete original, never the composite target.
        single = len(leaves) == 1 and raw_art.getchannel("A").getextrema()[0] == 0
        def check_plate(image):
            if single or image.size != canvas:
                return
            if not changes(original_image, image) or not changes(full, image):
                failures.append(f"Complete target used as layer: {p}")
            elif p not in bg and image.getchannel("A").getextrema()[0] == 255:
                if region_stats(original_image, image, (0, 0, *canvas), 99)["meets_threshold"]:
                    failures.append(f"Near-identical opaque target used as an asset: {p}")
        check_plate(raw_art)
        if "completeFile" in layer:
            check_plate(load_rgba(input_path(manifest.parent, layer["completeFile"], "completeFile"))[0])
        if p in bg and len(leaves) > 1:
            base_solo = shot(state(only=[p]))
            if not changes(base_solo, full) or not changes(shot(state(hide=[p])),full):
                failures.append("Base already contains the whole result or is fully covered")
            if "place" not in layer and "mask" not in layer and changes(base_solo,raw_art):
                failures.append("The visible background differs from its declared source")
        if p not in objects and not layer.get("mask"):
            continue
        mask = layer.get("mask")
        solo = shot(state(only=[p]))
        raw = shot(state(only=[p], unmask=[p])) if mask else solo
        if "place" in layer:
            check_plate(raw)
        if "place" not in layer and changes(raw, raw_art):
            failures.append(f"Native object differs from unmasked source: {p}")
        if mask:
            if not changes(solo, raw):
                failures.append(f"Mask has no visible effect: {p}")
            if "place" in layer:
                # Use the unmasked Photoshop render, including its native interpolation.
                path = index[state(only=[p], unmask=[p])]
            else:
                path = asset
            expected = masked_image(path, manifest.parent / mask, canvas)
            if changes(solo, expected):
                failures.append(f"Solo export differs from masked asset: {p}")
        if not solo.getchannel("A").getbbox():
            failures.append(f"Empty object: {p}")
        if p not in objects:
            continue
        # Require the physical item. Its group may own a corresponding shadow.
        hide_at = next((p[:n] for n in range(len(p), 0, -1) if state(hide=[p[:n]]) in index), None)
        if hide_at is None:
            raise ValueError(f"Missing hide proof: {p}")
        # A broad parent that also removes a different editable object cannot establish independence.
        if any(q != p and q[:len(hide_at)] == hide_at for q in objects):
            raise ValueError(f"Hide proof for {p} removes another declared object")
        modified = toggles[hide_at]
        report["objects"].append({"layer": p, "hide": hide_at, "changed_pixels": modified})
    # A fully occluded object's contribution may only appear after the foreground is removed.
    revealed = set()
    for test in rubric["reveal"]:
        front = {layer_path(p) for p in test["hide"]}
        rear = layer_path(test["rear"])
        if not front or not any(p[:len(rear)] == rear for p in set(objects) | bg) or any(
                rear[:len(p)] == p or p[:len(rear)] == rear for p in front):
            raise ValueError("Reveal needs disjoint, separately controllable foreground and rear objects")
        area, bounds = roi_box(test["roi"], canvas)
        minimum = float(test["min_percent"])
        threshold = test.get("min_delta", 8)
        if not math.isfinite(minimum) or not 0 < minimum <= 100 or type(threshold) != int or not 1 <= threshold <= 255:
            raise ValueError("Invalid reveal thresholds")
        on = shot(state(hide=front))
        off = shot(state(hide=front | {rear}))
        metrics = measure(on, off, bounds, threshold, minimum)
        # Both directions matter: the ROI must have been visibly covered in the full image.
        occlusion = measure(full, on, bounds, threshold, minimum)
        report["reveal"].append({"roi": area, "revealed": metrics, "original_occlusion": occlusion})
        if not metrics["passed"] or not occlusion["passed"]:
            failures.append(f"Missing visible overlap or missing rear object: {area}")
        else:
            revealed.add(rear)
    for obj in report["objects"]:
        if not obj["changed_pixels"] and obj["hide"] not in revealed and obj["layer"] not in revealed:
            failures.append(f"Object has no visible contribution in tested states: {obj['layer']}")
    if not rubric["reveal"] and not str(rubric.get("no_overlap_reason", "")).strip():
        raise ValueError("Provide overlap evidence or describe why this design has no overlapping objects")
    report["structure_pass"] = not failures
    if not matches:
        failures.append(f"Below 99 percent: {exact} of {total} visible pixels match exactly")
    report["automated_pass"] = not failures
    report["cleanliness"] = "requires_visual_review"
    report["target_pixel_pass"] = matches if reference != "save" else None
    report["manual_review"] = "Review every layer and group at 100%, fine edges at 200-400%, including solo, hide, exposed background, dependencies, moves and nested content. No automatic cleanliness pass."
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "manifest", "proof", "audit"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--json", type=Path, help="Save the report to a new JSON file")
    args = parser.parse_args()
    try:
        result = audit(args.original, args.manifest, args.proof, args.audit)
        output = json.dumps(result, ensure_ascii=False, indent=2)
        if args.json:
            if args.json.suffix.lower() != ".json":
                raise ValueError("Output report must use a new .json path")
            with args.json.open("x", encoding="utf-8") as stream:
                stream.write(output + "\n")
        print(output)
        return 0 if result["automated_pass"] else 1
    except (OSError, ValueError, TypeError, KeyError, ImageCms.PyCMSError) as exc:
        parser.exit(2, f"Release audit could not run: {exc}\n")


if __name__ == "__main__":
    sys.exit(main())
