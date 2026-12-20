"""Build live, layered Illustrator artwork, reopen, test edits, compare independent targets.
Use Pillow + LittleCMS. Use --check for offline planning. No JS from the user's data is executed.
"""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys

from PIL import Image
from check_fidelity import load_rgba, ensure_same_encoding, region_stats

APPLE = '''
on run argv
  set jsxSource to item 1 of argv
  tell application id "com.adobe.illustrator"
    with timeout of 1800 seconds
      return do javascript jsxSource
    end timeout
  end tell
end run
'''


def require(flag, msg):
    if not flag:
        raise ValueError(msg)


def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def put(p, data):
    with p.open('x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write('\n')


def number(n):
    return type(n) in (int,float) and math.isfinite(n)


def named(value):
    return isinstance(value,str) and value.strip()==value and value and not re.search(r"[/\\\x00-\x1f]",value)


def color(val):
    return isinstance(val,str) and re.fullmatch("#[0-9a-fA-F]{6}",val)


def siblings(rows):
    require(isinstance(rows,list) and len(rows)>0,"Empty list of named objects")
    names=[row["name"] for row in rows]
    require(all(named(n) for n in names) and len(names)==len(set(names)),"Use unique sibling names, without slashes or control characters")
    return rows


def box(b):
    require(len(b)==4 and all(number(x) for x in b) and min(b[2:])>0,"Expected valid [x,y,w,h]")


def validate_fields(node, allowed, label):
    unknown = set(node) - set(allowed.split())
    require(not unknown, label+" 有未识别字段 "+str(sorted(unknown))+"。请先核实，再用原生操作补足。")


def plan(file):
    src=file.resolve(strict=True)
    obj=read(src)
    validate_fields(obj,"name boards","作业")
    require(named(obj["name"]) and not re.search('[*:?"<>|%]',obj["name"]) and not obj["name"].endswith("."),"Unsafe project name")
    def local(value):
        result=(src.parent/value).resolve(strict=True)
        require(src.parent in result.parents and result.is_file(),"Keep working copies under the job folder")
        return result
    fallbacks={}
    refs=[]
    seen_layers=set()
    total_width=0
    for bi,board in enumerate(siblings(obj["boards"])):
        validate_fields(board,"name width height kind reference layers probe","画板")
        w,h=board["width"],board["height"]
        require(all(type(n) is int and 1<=n<=16383 for n in (w,h)),"Board dimensions must be integer px in range 1..16383")
        total_width+=w+64
        require(total_width-64<=16383,"Split very wide jobs into smaller native files")
        kind=board["kind"]
        require(kind in ("original","approved","save"),"kind must be original, approved or save")
        ref=None
        if kind!="save":
            path=local(board["reference"])
            target,meta=load_rgba(path)
            require(target.size==(w,h) and target.getchannel("A").getbbox(),"Reference size or transparency disagrees with artboard")
            require(meta["encoding"]=="srgb","This native builder expects an sRGB proof")
            ref={"path":path,"sha256":sha(path),"kind":kind}
        else:
            require(not board.get("reference"),"Do not supply an external reference for a save-only test")
        refs.append(ref)
        nodes={}
        def check(n,path,clip=False,ancestor=False):
            name=n["name"]
            require(named(name),"Invalid name")
            path=path+(name,)
            nodes[path]=n
            typ=n["type"]
            require(typ in ("group","rect","ellipse","path","text"),"Draw the vector first; unrecognized type: "+typ)
            fields={"text":"text font size fill x y tracking leading","path":"points closed fill stroke strokeWidth",
                    "rect":"box radius fill stroke strokeWidth","ellipse":"box fill stroke strokeWidth","group":"items clip"}
            validate_fields(n,"name type fallback opacity multiply "+fields[typ],name)
            if clip:
                require(typ in ("rect","ellipse","path") and not n.get("fallback"),"Clipping requires a native path")
            require(number(n.get("opacity",100)) and 0<n.get("opacity",100)<=100,"Invalid opacity")
            require(type(n.get("multiply",False)) is bool,"multiply must be boolean")
            fb=n.get("fallback")
            if typ=="group":
                for child in siblings(n["items"]):
                    check(child,path,ancestor=ancestor or bool(fb))
                if "clip" in n:
                    require(n['clip']['name'] not in [i['name'] for i in n['items']],"Duplicate clipping name")
                    check(n["clip"],path,True)
            elif typ=="text":
                require(all(number(n[k]) for k in ("x","y","size")) and n["size"]>0 and color(n["fill"]) and
                        n["font"].strip() and n["text"].strip() and not fb and not ancestor,"Use live, named text with valid font and size; no bitmap substitution")
                require(all(number(n.get(k,0)) for k in ("tracking","leading")),"Invalid type spacing")
            else:
                if typ=="path":
                    pts=n["points"]
                    require(len(pts)>=2 and all(len(p) in (2,6) and all(number(v) for v in p) for p in pts),"Invalid bezier path")
                    require(type(n.get("closed",True)) is bool,"closed must be boolean")
                else:
                    box(n["box"])
                    if 'radius' in n:
                        require(typ=='rect' and number(n['radius']) and 0<=n['radius']<=min(n['box'][2:])/2,"Bad corner radius")
                fill=n.get("fill")
                require(fill or n.get("stroke") or clip,"No visible vector paint")
                if "stroke" in n:
                    require(color(n["stroke"]) and number(n["strokeWidth"]) and n["strokeWidth"]>0,"Stroke needs hex color and positive width")
                if isinstance(fill,dict):
                    validate_fields(fill,"from length radial stops","渐变")
                    stops=fill["stops"]
                    require(len(stops)>=2 and all(number(a) and 0<=a<=100 and color(c) for a,c in stops)
                        and all(a[0]<b[0] for a,b in zip(stops,stops[1:])) and len(fill["from"])==2
                        and all(number(v) for v in fill["from"]) and number(fill["length"]) and fill["length"]>0,"Invalid gradient")
                elif fill:
                    require(color(fill),"Expected #RRGGBB")
            if fb:
                validate_fields(fb,"file box reason critical","高清像素图")
                require(not ancestor and typ!="text","Do not nest bitmap candidates")
                box(fb["box"])
                x,y,sw,sh=fb["box"]
                require(0<=x<w and 0<=y<h and x+sw<=w and y+sh<=h and sw*sh<w*h,
                        "Use a single complete object inside the board; never the entire plate")
                require(fb["reason"].strip(),"Describe the specific detail a path cannot preserve")
                require(type(fb.get('critical',False)) is bool, "critical must be boolean")
                if ref is None:
                    return
                p=local(fb["file"])
                im,desc=load_rgba(p)
                require(desc["encoding"]=="srgb" and im.size[0]>=sw and im.size[1]>=sh and im.getchannel("A").getbbox(),
                        "Use a visible sRGB source at least as large as the intended display size")
                require(abs(im.width*sh-im.height*sw)<=max(im.width,im.height),"The replacement would be distorted")
                require(not p.samefile(ref["path"]) and sha(p)!=ref["sha256"],"Refusing the target as embedded artwork")
                if im.size==target.size:
                    require(not region_stats(target,im,(0,0,w,h),99)["meets_threshold"],"Embedded near-copy of complete target")
                require(all(type(i) is int for i in fb["box"]),"Bitmap placement uses integer pixel boundaries")
                if typ in ("rect","ellipse"):
                    a,b,c,e=n["box"]
                    require(x<=a+c and a<=x+sw and y<=b+e and b<=y+sh,"Substitute must overlap the source vector")
                key=(bi,)+path
                fallbacks[key]=dict(name=name,type="bitmap",source=str(p),sourceHash=sha(p),sourceSize=list(im.size),
                    critical=fb.get("critical",False),asset=fb["file"],reason=fb["reason"],box=fb["box"],multiply=n.get("multiply",False),opacity=n.get("opacity",100))
        for layer in siblings(board['layers']):
            validate_fields(layer,"name items","图层")
            lname=board["name"]+" · "+layer["name"] if len(obj['boards'])>1 else layer['name']
            require(lname not in seen_layers,"Conflicting root layer names")
            seen_layers.add(lname)
            for n in siblings(layer['items']):
                check(n,(layer['name'],))
        probe=tuple(board["probe"])
        require(probe in nodes and len(probe)>1,"probe should name a real visible object inside a layer")
        require(not any(k[0]==bi and probe[:len(k)-1]==k[1:] and len(probe)>len(k)-1 for k in fallbacks),
                "Probe the replaceable object or an enclosing group")
    return obj,refs,fallbacks


def job_with(base, fallback, use):
    job=copy.deepcopy(base)
    def adjust(n,path):
        path=path+(n["name"],)
        n.pop("fallback",None)
        if path in use:
            return fallback[path]
        if n["type"]=="group":
            n["items"]=[adjust(child,path) for child in n["items"]]
        return n
    for i,board in enumerate(job["boards"]):
        for layer in board['layers']:
            layer["items"]=[adjust(n,(i,layer['name'])) for n in layer["items"]]
    return job


def invoke(work,job):
    work.mkdir()
    cfg=work/'job.json'
    put(cfg,job)
    jsx=Path(__file__).with_name("illustrator.jsx").resolve()
    script="$.global.goffAIPayload="+json.dumps(str(cfg))+"; var goffReturn=$.evalFile(new File("+json.dumps(str(jsx))+")); String(goffReturn);"
    proc=subprocess.run(['/usr/bin/osascript','-e',APPLE,script],capture_output=True,text=True)
    (work/'native.log').write_text(proc.stdout+proc.stderr)
    if (work/'error.json').exists():
        raise RuntimeError(read(work/'error.json')['message'])
    require(proc.returncode==0 and (work/'native.json').is_file(),"Illustrator 未完成: "+(proc.stdout+proc.stderr)[:500])
    return read(work/'native.json')


def error_count(stats):
    v=stats["visible_union"]
    return v["pixels"]-v["exact_pixels"]


def compare(ref,actual,diff=None,roi=None):
    a,ma=load_rgba(ref)
    b,mb=load_rgba(actual,require_png=True)
    require(a.size==b.size,"Artboard export did not preserve size")
    ensure_same_encoding(ma,mb)
    vis=Image.new("RGB",a.size) if diff else None
    stats=region_stats(a,b,roi or (0,0,*a.size),99,vis)
    if diff:
        vis.save(diff)
    return stats


def validate(work,native,job,refs):
    source=work/"native.ai"
    require(native['saved'] and native['reopened'] and native['savedBytes']==source.stat().st_size and
        native['initialDocuments']==native['finalDocuments'] and len(native["boards"])==len(job["boards"]),
        "Native save/reopen or document check failed")
    with source.open("rb") as f:
        require(f.read(5)==b"%PDF-","Missing PDF-compatible Illustrator header")
    counts=native["counts"]
    require(not any(counts[k] for k in ("placed","symbols","plugins","mesh")),"Unverified object type or unresolved link")
    for name in ("paths","rasters","texts","groups"):
        require(counts[name]==sum(b[name] for b in native["boards"]),"Unexplained "+name+" objects")
    results=[]
    for i,(board,audit,ref) in enumerate(zip(job["boards"],native["boards"],refs),1):
        proof=work/f"proof-{i}.png"
        before=work/f"before-{i}.png"
        save=compare(before,proof)
        require(error_count(save)==0,"Rendering changed across save and reopen")
        if ref:
            require(sha(ref["path"])==ref["sha256"] and not ref["path"].samefile(proof),"Target changed or reused")
        target=ref["path"] if ref else before
        stats=compare(target,proof,work/f"diff-{i}.png")
        changed={state:error_count(compare(proof,work/f"{state}-{i}.png")) for state in ("hidden","moved","edit")}
        require(all(changed.values()),"No visible change during hide, move or edit: "+str(changed))
        require(len(audit["layers"])==len(board["layers"]) and audit["name"]==board["name"],"Wrong artboard")
        require(audit["edits"]["replacements"]==audit["rasters"],"Mismatch in replacement test")
        if audit["texts"]:
            require(audit["edits"].get("text"),"Missing live type proof")
        if audit["paths"]:
            require(audit["edits"].get("colour"),"Missing path edit proof")
        imgs=[r for r in audit["inventory"] if r["type"]=="RasterItem"]
        require(len(imgs)==audit["rasters"],"Raster inventory mismatch")
        results.append(dict(board=board["name"],size=[board["width"],board["height"]],kind=board["kind"],
          target=str(target),target_sha256=sha(target),proof_sha256=sha(proof),measurement=stats,
          target_pass=stats["meets_threshold"] if ref else None,save_exact=save["canvas"]["exact_pct"],
          paths=audit["paths"],text_frames=audit["texts"],images=imgs,edit_deltas=changed))
    return results


def run(manifest,out):
    manifest_digest=sha(manifest)
    doc,refs,fb=plan(manifest)
    out=out.resolve()
    require(sys.platform=="darwin","Native driver needs macOS and Illustrator")
    out.mkdir(parents=True,exist_ok=False)
    history=[]
    def trial(use):
        for key in use:
            require(sha(Path(fb[key]["source"]))==fb[key]["sourceHash"],"Replacement changed during validation")
        job=job_with(doc,fb,use)
        work=out/("trial-%02d"%len(history))
        print(work.name, "先绘矢量" if not use else "局部使用高清原件 "+str([x[1:] for x in use]),flush=True)
        native=invoke(work,job)
        rows=validate(work,native,job,refs)
        for key,node in fb.items():
            if node['critical']:
                bi=key[0]
                x,y,w,h=node['box']
                cm=compare(refs[bi]["path"],work/f"proof-{bi+1}.png",roi=(x,y,x+w,y+h))
                rows[bi].setdefault("critical",[]).append(dict(path=key[1:],measurement=cm))
                if not cm["meets_threshold"]:
                    rows[bi]['target_pass']=False
        item=dict(trial=work.name,used=[list(k) for k in use],boards=rows,sha256=sha(work/"native.ai"))
        put(work/'audit.json',item)
        history.append(item)
        return item
    use=[]
    best=trial(use)
    remaining=list(fb)
    while remaining:
        candidates=[]
        for k in remaining:
            row=best['boards'][k[0]]
            if row['measurement']['meets_threshold'] and not fb[k]['critical']:
                continue
            x,y,w,h=fb[k]["box"]
            area=(x,y,x+w,y+h)
            s=compare(refs[k[0]]["path"],out/best["trial"]/("proof-%d.png"%(k[0]+1)),roi=area)
            if error_count(s)>0 and not s["meets_threshold"]:
                candidates.append((error_count(s),k,area))
        if not candidates:
            break
        _,key,area=max(candidates)
        remaining.remove(key)
        candidate=trial(use+[key])
        i=key[0]
        old=best["boards"][i]
        new=candidate["boards"][i]
        local=[error_count(compare(refs[i]["path"],out/r["trial"]/("proof-%d.png"%(i+1)),roi=area)) for r in (best,candidate)]
        # Only replace a complete object if it improves both the affected area and the whole board.
        if local[1]<local[0] and error_count(new['measurement'])<error_count(old['measurement']) and all(
            a['proof_sha256']==b['proof_sha256'] or error_count(compare(out/best['trial']/f"proof-{j+1}.png",out/candidate['trial']/f"proof-{j+1}.png"))==0
            for j,(a,b) in enumerate(zip(best['boards'],candidate['boards'])) if i!=j):
            use.append(key)
            best=candidate
    require(sha(manifest)==manifest_digest and all(not ref or sha(ref["path"])==ref["sha256"] for ref in refs),"Inputs changed during run")
    statuses=[row["target_pass"] for row in best["boards"]]
    status="待修" if False in statuses else ("目标未验证" if None in statuses else "自动检查通过")
    chosen=out/best['trial']
    bundle=out/status
    bundle.mkdir()
    path=bundle/(doc['name']+'.ai')
    shutil.copyfile(chosen/'native.ai',path)
    require(sha(path)==best['sha256'],"Final copy changed")
    lines=["# "+doc["name"]+" · Illustrator 复查", "", "本次"+status+"。还需目检细节、字体、外观、独显与遮挡。", ""]
    for i,r in enumerate(best["boards"],1):
        shutil.copyfile(chosen/f'proof-{i}.png',bundle/f"{doc['name']}-{i}.png")
        require(sha(bundle/f"{doc['name']}-{i}.png")==r["proof_sha256"],"Proof copy changed")
        m=r["measurement"]
        def pct(s):
            if not s["pixels"]:
                return "无可见像素"
            return "%.6f%%（%d / %d）"%(s["exact_pct"],s["exact_pixels"],s["pixels"])
        lines+=["## 画板 %d · %s"%(i,r["board"]),"",
          "对照为"+({"original":"原始成图","approved":"独立确认稿","save":"保存前导出，仅验证存盘复现"})[r["kind"]]+"。",
          "全画布 "+pct(m['canvas'])+"，可见区域 "+pct(m["visible_union"])+"。","",
          "已复开核实 %d 条路径、%d 个可编辑文字对象。"%(r["paths"],r["text_frames"]),""]
        for location in r.get("critical",[]):
            loc=location["measurement"]
            lines+=["重点复查“"+" / ".join(location["path"])+"”的可见区域 "+(pct(loc["visible_union"]) if loc["visible_union"]["pixels"] else "为空")+"。"]
        for image in r['images']:
            x,y,w,h=image['box'];cx=(x+w/2)/r["size"][0];cy=(y+h/2)/r["size"][1]
            where=(("左上方","上方","右上方"),("左侧","正中","右侧"),("左下方","下方","右下方"))[int(cy>.4)+int(cy>.6)][int(cx>.4)+int(cx>.6)]
            lines+=["- 高清像素图位于%s，图层“%s”。以画板左上角为原点，图片左上角在 (%g, %g)，宽高 %g × %g px。源件 %s（%d × %d px），已嵌入，可移动、替换。%s"%
               (where," / ".join(image['path']),x,y,w,h,image['source'],*image["sourceSize"],image["reason"])]
        if not r["images"]:
            lines+=["未导入像素图。"+("图形均为矢量路径。" if r["paths"] else "")]
        elif r["paths"]:
            lines+=["","其余图形均为矢量路径。"]
        lines+=["","隐藏、移动和编辑校样分别有 %d、%d、%d 个像素变化。"%tuple(r["edit_deltas"].values()),""]
        print(r["board"],status,pct(m["visible_union"]),len(r["images"]),"张像素图")
    lines+=["## 复查过程",""]
    for record in history:
        lines+=["- "+record["trial"]+"　"+"，".join(r["board"]+" "+pct(r["measurement"]["visible_union"]) for r in record["boards"])]
    lines+=["","选用 "+best["trial"]+"。判定使用原始计数，未对百分比取整。"]
    put(out/"report.json",dict(status=status,manifest_sha256=sha(manifest),file=str(path.relative_to(out)),chosen=best,history=history))
    (out/"验收报告.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    return 1 if False in statuses else (3 if None in statuses else 0)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest",type=Path)
    parser.add_argument("out",type=Path,nargs="?")
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    try:
        if args.check:
            doc,refs,fb=plan(args.manifest)
            print("Preflight OK:",len(refs),"artboards,",len(fb),"optional bitmap candidates")
        elif args.out:
            sys.exit(run(args.manifest,args.out))
        else:
            parser.error("Use --check or provide a new output directory")
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,IndexError,AttributeError) as exc:
        parser.exit(2,"Illustrator 任务未通过: "+str(exc)+"\n")
