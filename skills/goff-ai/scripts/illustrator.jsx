#target illustrator
// Native RGB artboards. All drawing data is JSON, never executable code.
(function () {
    #include "read_json.jsxinc"
    var arg = $.global.goffAIPayload;
    delete $.global.goffAIPayload;
    if (!arg) throw Error("请通过 run_illustrator.py 运行");
    var cfg = new File(arg), job = posterLayerReadJSON(cfg), root = cfg.parent;
    var prev = app.documents.length ? app.activeDocument : null, doc = null;
    var oldUI = app.userInteractionLevel, oldCoords = app.coordinateSystem, originalCount = app.documents.length;
    var report = {version:String(app.version), boards:[], initialDocuments:originalCount};
    var origin = [], index, first, all, g, i, j, k, current, key, lastAction = "";
    function check(ok,msg){ if(!ok) throw Error(msg); }
    function file(name) {
        check(/^[A-Za-z0-9._-]+$/.test(name),"文件名无效");
        return new File(root.fsName+"/"+name);
    }
    function json(v) {
        if (v===null || typeof v==="undefined") return "null";
        if (typeof v==="string") return '"' + v.replace(/["\\\u0000-\u001f]/g,function(c){
            return "\\u"+("000"+c.charCodeAt(0).toString(16)).slice(-4);
        }) + '"';
        if (typeof v==="number") return isFinite(v)?String(v):"null";
        if (typeof v==="boolean") return String(v);
        var a=[], z;
        if (v instanceof Array) {
            for (z=0;z<v.length;z++) a.push(json(v[z]));
            return "["+a.join(",")+"]";
        }
        for(z in v) if(v.hasOwnProperty(z)) a.push(json(String(z))+":"+json(v[z]));
        return "{"+a.join(",")+"}";
    }
    function write(name,value) {
        var f=file(name); f.encoding="UTF-8";
        check(!f.exists && f.open("w"), "写入失败 "+name);
        try { f.write(json(value)); } finally { f.close(); }
    }
    function xy(x,y) {return [origin[0]+x,origin[1]-y];}
    function xywh(item) {
        var b=item.geometricBounds;
        function clean(z){return Math.round(z*1000)/1000;}
        return [clean(b[0]-origin[0]),clean(origin[1]-b[1]),clean(b[2]-b[0]),clean(b[1]-b[3])];
    }
    function rgb(val) {
        var c=new RGBColor();
        c.red=parseInt(val.substr(1,2),16); c.green=parseInt(val.substr(3,2),16);c.blue=parseInt(val.substr(5,2),16);
        return c;
    }
    function paint(fill,b) {
        if (typeof fill==="string") return rgb(fill);
        var grad=doc.gradients.add(),s,v, col=new GradientColor();
        grad.type=fill.radial ? GradientType.RADIAL : GradientType.LINEAR;
        for(s=0;s<fill.stops.length;s++) {
            v=s<2?grad.gradientStops[s]:grad.gradientStops.add();
            v.color=rgb(fill.stops[s][1]); v.rampPoint=fill.stops[s][0];
        }
        col.gradient=grad;
        col.origin=xy(fill.from[0],fill.from[1]);
        col.length=fill.length;
        return col;
    }
    function style(p,n) {
        p.filled=!!n.fill; p.stroked=!!n.stroke;
        if(n.fill) p.fillColor=paint(n.fill,n.box);
        if(n.stroke) {p.strokeColor=rgb(n.stroke);p.strokeWidth=n.strokeWidth;}
    }
    function shape(parent,n) {
        var s=n.box,p,t,q,arr,u;
        if(n.type==="ellipse") p=parent.pathItems.ellipse(origin[1]-s[1],origin[0]+s[0],s[2],s[3]);
        else if(n.type==="rect" && n.radius) p=parent.pathItems.roundedRectangle(origin[1]-s[1],origin[0]+s[0],s[2],s[3],n.radius,n.radius);
        else if(n.type==="rect") p=parent.pathItems.rectangle(origin[1]-s[1],origin[0]+s[0],s[2],s[3]);
        else {
            p=parent.pathItems.add(); arr=[];
            for(t=0;t<n.points.length;t++) arr.push(xy(n.points[t][0],n.points[t][1]));
            p.setEntirePath(arr);
            p.closed=n.closed!==false;
            for(t=0;t<n.points.length;t++){
                q=n.points[t];
                if(q.length===6) {
                    u=p.pathPoints[t];u.pointType=PointType.CORNER;
                    u.leftDirection=xy(q[2],q[3]); u.rightDirection=xy(q[4],q[5]);
                }
            }
        }
        style(p,n); return p;
    }
    function raster(parent,n) {
        var f=new File(n.source),b=n.box,p=doc.placedItems.add(),r;
        check(f.exists,"像素源件不存在");
        p.file=f;
        p.move(parent,ElementPlacement.PLACEATBEGINNING);
        p.width=b[2];p.height=b[3];p.position=xy(b[0],b[1]);
        p.embed();
        r=parent.pageItems[0];
        check(r.typename==="RasterItem" && r.embedded, "嵌入后未得到单个独立像素对象 "+r.typename);
        return r;
    }
    function draw(parent,n) {
        var p,h,attr,s,F;
        lastAction="绘制 "+n.name;
        if(n.type==="group"){
            p=parent.groupItems.add();
            for(h=0;h<n.items.length;h++) draw(p,n.items[h]);
            if(n.clip) {
                var mask=shape(p,n.clip);mask.name=n.clip.name;
                mask.clipping=true;p.clipped=true;
            }
        } else if(n.type==="text"){
            F=app.textFonts.getByName(n.font);
            check(F.name===n.font,"字体缺失 "+n.font);
            p=parent.textFrames.pointText(xy(n.x,n.y));
            p.contents=n.text.replace(/\r\n|\n/g,"\r");
            attr=p.textRange.characterAttributes;
            attr.textFont=F;attr.size=n.size;attr.fillColor=rgb(n.fill);
            if(n.tracking!==undefined) attr.tracking=n.tracking;
            if(n.leading!==undefined) {attr.autoLeading=false;attr.leading=n.leading;}
        } else if(n.type==="bitmap") p=raster(parent,n);
        else p=shape(parent,n);
        p.name=n.name;
        if(n.opacity!==undefined) p.opacity=n.opacity;
        if(n.multiply) p.blendingMode=BlendModes.MULTIPLY;
        return p;
    }
    function exportBoard(name,b) {
        doc.artboards.setActiveArtboardIndex(b);
        var opt=new ExportOptionsPNG24(),dest=file(name+".png");
        opt.artBoardClipping=true;opt.antiAliasing=true;opt.transparency=true;opt.matte=false;
        opt.horizontalScale=100; opt.verticalScale=100;
        check(!dest.exists,"拒绝覆盖 "+dest.fsName);
        app.redraw(); doc.exportFile(dest,ExportType.PNG24,opt);
        check(dest.exists && dest.length>0,"导出失败 "+dest.fsName);
    }
    function layerName(b,n){return job.boards.length>1?job.boards[b].name+" · "+n.name:n.name;}
    function layerAt(b,n) {
        var ly=doc.layers.getByName(layerName(b,n));
        check(!ly.locked && ly.visible, "图层不可编辑 "+ly.name);
        return ly;
    }
    function examine(p,n,path,out) {
        var list=path.concat([String(p.name)]),type=p.typename,h,count,rank;
        lastAction="核对 "+list.join("/");
        check(p.name===n.name && !p.locked && !p.hidden && p.editable!==false,"对象名称、顺序或状态不符 "+p.name+" / "+n.name);
        var row={path:list,type:type,box:xywh(p),opacity:p.opacity};
        if(n.type==="group"){
            check(type==="GroupItem" && (!!n.clip===!!p.clipped),"分组或剪切关系改变");
            count=n.items.length+(n.clip?1:0);
            check(p.pageItems.length===count,"组内数量不符 "+p.pageItems.length+" / "+count);
            out.groups++;
            if(n.clip){
                check(p.pageItems[0].clipping,"缺少剪切路径");
                examine(p.pageItems[0],n.clip,list,out);
            }
            for(h=0;h<n.items.length;h++) examine(p.pageItems[count-h-1],n.items[h],list,out);
        } else if(n.type==="text"){
            check(type==="TextFrame","文字已丢失");
            row.font=p.textRange.characterAttributes.textFont.name;row.text=p.contents;
            check(row.font===n.font && row.text===n.text.replace(/\r\n|\n/g,"\r"),"字体或文案已改变");
            out.texts++;
            if(!first.text) first.text=p;
        } else if(n.type==="bitmap"){
            check(type==="RasterItem" && p.embedded,"像素素材不是内嵌对象");
            for(h=0;h<4;h++)check(Math.abs(row.box[h]-n.box[h])<0.1,"图片边界改变 "+row.box.join(","));
            row.embedded=true;row.reason=n.reason;row.source=n.asset;row.sourceSize=n.sourceSize;row.sourceHash=n.sourceHash;
            out.rasters++;
            if(!first.images) first.images=[];
            first.images.push({ref:p,node:n});
        } else {
            check(type==="PathItem" && p.pathPoints.length>1,"路径失效");
            row.points=p.pathPoints.length;
            row.clipping=!!p.clipping;
            if(n.type==="path") check(row.points===n.points.length,"路径锚点数已改变");
            out.paths++;
            if(!first.shape && !row.clipping && (n.fill||n.stroke)) first.shape=p;
        }
        out.inventory.push(row);
    }
    function inspectBoard(b) {
        current=job.boards[b];origin=doc.artboards[b].artboardRect;
        var o={name:doc.artboards[b].name,paths:0,texts:0,rasters:0,groups:0,inventory:[],layers:[]},ly,ls,y,z,seen=0;
        first={};
        check(current.name===o.name && Math.abs(origin[2]-origin[0]-current.width)<0.01 && Math.abs(origin[1]-origin[3]-current.height)<0.01,"画板名称或大小改变");
        for(y=0;y<current.layers.length;y++) {
            ls=current.layers[y];ly=layerAt(b,ls);o.layers.push(ly.name);
            check(ly.layers.length===0 && ly.pageItems.length===ls.items.length,"图层顶级对象数不同 "+ly.name+" "+ly.pageItems.length+" / "+ls.items.length);
            for(z=0;z<ls.items.length;z++) examine(ly.pageItems[ls.items.length-1-z],ls.items[z],[ls.name],o);
        }
        return o;
    }
    function editTests(b,o) {
        var path=current.probe, p=doc.layers.getByName(layerName(b,{name:path[0]})),s,c,swapped,q,old;
        for(s=1;s<path.length;s++) p=p.pageItems.getByName(path[s]);
        p.hidden=true; exportBoard("hidden-"+(b+1),b); p.hidden=false;
        var dx=Math.max(1,Math.round(current.width/20));
        p.translate(dx,0); exportBoard("moved-"+(b+1),b);p.translate(-dx,0);
        var tests={probe:path,moveX:dx,replacements:0};
        if(first.text) {
            old=first.text.contents;first.text.contents=old+"A";check(first.text.contents!==old,"无法改字");tests.text=true;
        }
        if(first.shape) {
            c=first.shape;
            if(c.filled) c.fillColor=rgb("#12CD88"); else c.strokeColor=rgb("#12CD88");
            tests.colour=true;
        }
        if(first.images) {
            for(s=0;s<first.images.length;s++) {
                q=first.images[s];
                swapped=raster(q.ref.parent,q.node);
                swapped.translate(0,-11);
                q.ref.remove();
                check(swapped.embedded,"替换失败");
                tests.replacements++;
            }
        }
        exportBoard("edit-"+(b+1),b);
        o.edits=tests;
    }
    function closeOwn(){if(doc) {doc.close(SaveOptions.DONOTSAVECHANGES);doc=null;}}
    function openNew(f){
        var n=app.documents.length;var d=app.open(f);
        check(app.documents.length===n+1,"未能独立打开测试副本");
        return d;
    }
    function main() {
        var art=file("native.ai"), copy=file("edit-copy.ai"), a, x=0,ly, ls, names=[];
        check(!art.exists && !copy.exists,"输出目录必须为空");
        app.coordinateSystem=CoordinateSystem.DOCUMENTCOORDINATESYSTEM;
        app.userInteractionLevel=UserInteractionLevel.DONTDISPLAYALERTS;
        var initial=job.boards[0];
        doc=app.documents.add(DocumentColorSpace.RGB,initial.width,initial.height);
        var start=doc.artboards[0].artboardRect;
        for(i=0;i<job.boards.length;i++){
            current=job.boards[i];
            a=i?doc.artboards.add([start[0]+x,start[1],start[0]+x+current.width,start[1]-current.height]):doc.artboards[0];
            a.name=current.name;origin=a.artboardRect;
            for(j=0;j<current.layers.length;j++){
                ls=current.layers[j];
                ly=(!i && !j)?doc.layers[0]:doc.layers.add();
                ly.name=layerName(i,ls); names.push(ly.name);
                for(k=0;k<ls.items.length;k++)draw(ly,ls.items[k]);
            }
            x+=current.width+64;
        }
        lastAction="保存前导出";
        for(i=0;i<job.boards.length;i++) exportBoard("before-"+(i+1),i);
        var options=new IllustratorSaveOptions();
        options.pdfCompatible=true; options.compressed=true; options.embedICCProfile=true;
        lastAction="保存";doc.saveAs(art,options);
        check(doc.saved && art.exists && art.length>0,"未正确保存 AI");
        report.saved=true; closeOwn();
        lastAction="从磁盘复开";doc=openNew(art);
        check(doc.saved && doc.artboards.length===job.boards.length && doc.layers.length===names.length,"复开状态异常");
        for(i=0;i<names.length;i++)check(doc.layers[names.length-i-1].name===names[i],"根图层顺序改变");
        report.reopened=true;report.savedBytes=art.length;
        report.counts={placed:doc.placedItems.length,rasters:doc.rasterItems.length,
            paths:doc.pathItems.length,texts:doc.textFrames.length,groups:doc.groupItems.length,
            symbols:doc.symbolItems.length,plugins:doc.pluginItems.length,mesh:doc.meshItems.length};
        for(i=0;i<job.boards.length;i++){
            report.boards.push(inspectBoard(i));
            exportBoard("proof-"+(i+1),i);
        }
        closeOwn();
        check(art.copy(copy.fsName),"无法建立测试副本");
        try {
            doc=openNew(copy);
            for(i=0;i<job.boards.length;i++) { inspectBoard(i);editTests(i,report.boards[i]); }
            closeOwn();
        } finally {closeOwn(); if(copy.exists) copy.remove();}
        report.finalDocuments=app.documents.length;
        check(report.finalDocuments===originalCount,"文档数量发生变化，请检查");
        write("native.json",report);
        return "GOFF_AI_OK";
    }
    try { return main(); }
    catch(err) {
        var msg=lastAction+" / line "+err.line+" / "+String(err);
        write("error.json",{message:msg});return "GOFF_AI_FAILED "+msg;
    }
    finally {
        closeOwn();
        app.coordinateSystem=oldCoords;
        app.userInteractionLevel=oldUI;
        if(prev) {try {prev.activate();} catch(restoreError) {}}
    }
})();
