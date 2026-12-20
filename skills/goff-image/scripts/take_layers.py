"""Export a specific native PSD/AI layer or group to PNG from a private copy on macOS."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from PIL import Image
from materials import sha

APPLE='''
on run argv
    set codeString to item 1 of argv
    tell application id "APPID"
        with timeout of 1800 seconds
            return do javascript codeString
        end timeout
    end tell
end run
'''

def export(src,out,path,board=1,embedded=False):
    ext=src.suffix.lower()
    ps=ext in ('.psd','.psb')
    if not (ps or ext=='.ai') or not src.is_file():
        raise ValueError('Use a PSD, PSB or AI working copy')
    if out.suffix.lower()!='.png' or out.exists() or out.is_symlink():
        raise ValueError('Specify a new PNG path')
    if board<1 or (ps and board!=1) or (embedded and not ps):
        raise ValueError('Use --board for Illustrator only and --embedded for Photoshop only')
    if sys.platform!='darwin':
        raise ValueError('This driver requires the native application on macOS')
    out.parent.mkdir(parents=True,exist_ok=True)
    origin=sha(src)
    with tempfile.TemporaryDirectory(dir=out.parent.resolve(),prefix='goff-layer-') as temp:
        tmp=Path(temp)
        work=tmp/('copy'+ext)
        shutil.copyfile(src,work)
        if sha(work)!=origin:
            raise ValueError("Input changed while copying")
        if ps:
            config={'psd':work.name,'shots':[dict(file='take.png',**({'embedded':path} if embedded else {'only':[path]}))]}
            script,app,param='proof_psd.jsx','com.adobe.Photoshop','posterLayerProof'
        else:
            config={'board':board,'path':path}
            script,app,param='take_ai.jsx','com.adobe.illustrator','goffTakeAI'
        cfg=tmp/'read.json'
        cfg.write_text(json.dumps(config,ensure_ascii=False),encoding='utf-8')
        jsx=Path(__file__).resolve().with_name(script)
        code='$.global.'+param+'='+json.dumps(str(cfg))+';var goffLayerResult=$.evalFile(new File('+json.dumps(str(jsx))+'));String(goffLayerResult);'
        proc=subprocess.run(['/usr/bin/osascript','-e',APPLE.replace('APPID',app),code],capture_output=True,text=True)
        png=tmp/'take.png'
        if proc.returncode or not png.is_file() or (not ps and 'GOFF_TAKE_OK' not in proc.stdout):
            raise RuntimeError((proc.stderr+proc.stdout)[:500] or "Export did not produce a PNG")
        with Image.open(png) as im:
            if im.format!='PNG' or not im.convert('RGBA').getchannel('A').getbbox():
                raise ValueError('The requested object is empty on this board')
            size=im.size
        if sha(src)!=origin:
            raise ValueError("Source changed during export")
        with out.open('xb') as dst, png.open('rb') as stream:
            shutil.copyfileobj(stream,dst)
        if sha(png)!=sha(out):
            raise ValueError("Re-read verification failed")
        print(json.dumps(dict(path=path,source_sha256=origin,file=str(out),size=size,sha256=sha(out)),ensure_ascii=False))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--path",required=True,nargs="+",help="Actual names from the root layer down to a group or object")
    parser.add_argument("--board",type=int,default=1)
    parser.add_argument("--embedded",action='store_true')
    a=parser.parse_args()
    try:
        export(a.source,a.out,a.path,a.board,a.embedded)
    except (ValueError,RuntimeError,OSError) as err:
        parser.exit(2,"Failed: "+str(err)+"\n")
