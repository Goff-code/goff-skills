"""Create independent, reusable PNGs from verified source pieces. Never infer occlusions."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata
from PIL import Image, ImageChops, ImageOps
from check_assets import Asset, check_mask, pack
from check_fidelity import load_rgba


def sha(file):
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else hashlib.sha256(f.read()).hexdigest()


def materialize(plan, out, only=None, bundle=False):
    plan = plan.resolve(strict=True)
    spec = json.loads(plan.read_text(encoding="utf-8-sig"))
    root = plan.parent

    def source(key):
        path = (root / key).resolve(strict=True)
        if root not in path.parents or not path.is_file():
            raise ValueError("Use a regular working copy under the manifest directory")
        return path

    canvas = spec["width"], spec["height"]
    if any(type(x) is not int or x < 1 for x in canvas) or not spec["version"].strip():
        raise ValueError("Specify the actual version and positive integer canvas dimensions")
    names = set()
    rows = []
    for node in spec["assets"]:
        name = node["name"]
        key = unicodedata.normalize("NFC",name).casefold()
        if (not name.strip(" .") or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or key in names
                or name != name.strip(" .") or len(name.encode()) > 180):
            raise ValueError("Unsafe or duplicate asset name: " + name)
        names.add(key)
        if only and name not in only:
            continue
        if not node["origin"].strip():
            raise ValueError(name + ": record actual origin")
        rows.append(node)
    if not rows or (only and set(only) - {r["name"] for r in rows}):
        raise ValueError("Missing requested object(s)")
    out.mkdir(parents=True, exist_ok=False)
    pieces = out/"素材"
    proof = out/"校样"
    pieces.mkdir()
    proof.mkdir()
    entries = []
    records = []
    seen = {}
    for node in rows:
        src = source(node["file"])
        name = node["name"]
        kind = node.get("kind","object")
        if kind not in ("object","surface","background","overlay"):
            raise ValueError(name + ": unknown kind")
        image, meta = load_rgba(src)
        with Image.open(src) as decoded:
            profile = decoded.info.get("icc_profile")
        if meta["encoding"] != "srgb" and not profile:
            raise ValueError("Convert working copy to managed 8-bit RGB first")
        mask = None
        if node.get("mask"):
            mask = source(node["mask"])
            check_mask(mask, image.size)
            with Image.open(mask) as m:
                image.putalpha(ImageChops.multiply(image.getchannel("A"),m))
        alpha = image.getchannel("A")
        bbox = alpha.getbbox()
        if not bbox or (kind == "object" and alpha.getextrema()[0] != 0):
            raise ValueError(name + ": need a visible subject and a clear outside edge")
        if kind == "background" and alpha.getextrema()[0] != 255:
            raise ValueError(name + ": incomplete background")
        x,y,r,b = bbox
        place = node.get("place")
        if place is None:
            if image.size != canvas:
                raise ValueError(name + ": specify visible placement for independent sources")
            place = [x,y,r-x,b-y]
        if (not isinstance(place,list) or len(place)!=4 or not all(type(i) is int for i in place)
            or min(place[2:])<=0):
            raise ValueError(name + ": invalid place [left,top,width,height]")
        pad = node.get("padding")
        if pad is not None:
            if type(pad) is not int or not 0 <= pad <= 4096 or kind != "object":
                raise ValueError(name + ": padding applies to individual objects only")
            image = ImageOps.expand(image.crop(bbox),pad,fill=(0,0,0,0))
            if image.getchannel("A").getextrema()[0] != 0:
                raise ValueError(name + ": leave some transparent margin")
        file = pieces/(name+".png")
        image.save(file,icc_profile=profile)
        checksum = sha(file)
        if checksum in seen:
            raise ValueError(name + ": same file as " + seen[checksum] + ", keep a single asset")
        seen[checksum] = name
        with Image.open(file) as test:
            if test.size!=image.size or test.convert("RGBA").tobytes()!=image.tobytes():
                raise ValueError(name + ": saved pixels changed")
        for label,color in (("浅底",249),("深底",27)):
            plate = Image.new("RGB",image.size,(color,)*3)
            plate.paste(image,mask=image.getchannel("A"))
            plate.save(proof/(name+"-"+label+".png"),icc_profile=profile)
        entries.append(Asset(file,file.name,None,None,"raster","normal",True))
        records.append({"name":name,"kind":kind,"file":"素材/"+file.name,"sha256":checksum,
            "source":node["file"],"source_sha256":sha(src),"mask_sha256":sha(mask) if mask else None,
            "origin":node["origin"],"completion":node.get("completion","未声明，需核对"),
            "occludes":node.get("occludes",[]),"place":place,"size":list(image.size),
            "visibleBox":image.getchannel("A").getbbox(),"originalBox":bbox})
    if bundle:
        pack(entries,out/"独立素材.zip",standalone_only=True)
    result = {"version":spec["version"],"width":canvas[0],"height":canvas[1],
            "plan_sha256":sha(plan),"assets":records,"typeNotes":spec.get("typeNotes",[])}
    (out/"素材清单.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--only",action="append",help="Exact object name, repeat for several")
    parser.add_argument("--zip",action="store_true")
    args=parser.parse_args()
    try:
        made=materialize(args.plan,args.out,args.only,args.zip)
        print("已复读校验",len(made["assets"]),"件。请核对深浅底校样和遮挡补全。")
    except (OSError,TypeError,ValueError,KeyError,AttributeError) as exc:
        sys.exit("素材准备失败，部分结果不可交付: "+str(exc))
