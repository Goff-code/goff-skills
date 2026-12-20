#target illustrator
(function(){
    #include "read_json.jsxinc"
    var input=$.global.goffTakeAI;delete $.global.goffTakeAI;
    if(!input) throw Error("请使用 take_layers.py");
    var cfg=new File(input),spec=posterLayerReadJSON(cfg),root=cfg.parent;
    var before=app.documents.length, old=before?app.activeDocument:null, ui=app.userInteractionLevel, doc;
    function direct(parent){
        var result=[], n;
        if(parent.typename!=="GroupItem") for(n=0;n<parent.layers.length;n++)result.push(parent.layers[n]);
        if(parent.typename!=="Document") for(n=0;n<parent.pageItems.length;n++)result.push(parent.pageItems[n]);
        return result;
    }
    function show(p,on){
        p.locked=false;
        if(p.typename==="Layer")p.visible=on;else p.hidden=!on;
    }
    try{
        app.userInteractionLevel=UserInteractionLevel.DONTDISPLAYALERTS;
        var src=new File(root.fsName+"/copy.ai"),dest=new File(root.fsName+"/take.png");
        if(dest.exists||!src.exists) throw Error("请使用全新的工作副本");
        var opened=app.open(src);
        if(app.documents.length!==before+1) throw Error("不能独立打开工作副本");
        doc=opened;
        if(doc.placedItems.length) throw Error("含外链，先在工作副本中核实并嵌入素材，避免导出缺图");
        if(spec.board>doc.artboards.length) throw Error("画板不存在");
        doc.artboards.setActiveArtboardIndex(spec.board-1);
        var parent=doc, i,k,n,next,arr;
        for(i=0;i<spec.path.length;i++){
            n=spec.path[i];next=null;arr=direct(parent);
            for(k=0;k<arr.length;k++){
                var p=arr[k];
                if(p.name===n){
                    if(next)throw Error("同名节点不唯一 "+n);
                    next=p;show(p,true);
                }else if(parent.typename==="GroupItem" && parent.clipped && p.typename==="PathItem" && p.clipping)show(p,true);
                else show(p,false);
            }
            if(!next)throw Error("找不到 "+n);
            parent=next;
        }
        var opt=new ExportOptionsPNG24();
        opt.artBoardClipping=true; opt.antiAliasing=true;opt.transparency=true;opt.matte=false;
        opt.horizontalScale=100;opt.verticalScale=100;
        app.redraw();doc.exportFile(dest,ExportType.PNG24,opt);
        if(!dest.exists||!dest.length)throw Error("未生成图层 PNG");
        return "GOFF_TAKE_OK";
    } catch(e){return "GOFF_TAKE_FAIL "+e.line+" "+String(e);}
    finally{
        if(doc) doc.close(SaveOptions.DONOTSAVECHANGES);
        app.userInteractionLevel=ui;
        if(old)try{old.activate();}catch(ignored){}
    }
})();
