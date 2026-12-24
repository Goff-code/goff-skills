#target photoshop

// Choose a proof JSON, or supply its path as $.global.posterLayerProof.
// All PSD layer paths are arrays of names, starting at the document root.
(function () {
    var argument = $.global.posterLayerProof;
    delete $.global.posterLayerProof;
    var configFile = argument ? new File(argument) : File.openDialog("选择开关核验的 proof.json");
    if (!configFile) return "Cancelled";
    #include "read_json.jsxinc"
    var config = posterLayerReadJSON(configFile);
    if (config.requireNoMasks !== undefined && typeof config.requireNoMasks !== "boolean")
        throw Error("requireNoMasks must be true or false");
    if (config.requiredMasks !== undefined && (!(config.requiredMasks instanceof Array) ||
        !config.requiredMasks.length || config.requireNoMasks))
        throw Error("requiredMasks needs one or more layer paths and cannot be combined with requireNoMasks");
    var parent = configFile.parent;
    var original = relativeFile(config.psd);
    if (!original.exists || !/\.(psd|psb)$/i.test(original.name)) throw Error("PSD/PSB file missing: " + original);
    if (!(config.shots instanceof Array) || !config.shots.length) throw Error("shots must be a non-empty array");

    var files = [], seen = {}, i;
    for (i = 0; i < config.shots.length; i++) {
        var shot = config.shots[i];
        if (!shot || typeof shot !== "object") throw Error("Invalid shot at index " + i);
        for (var field in shot) {
            if (shot.hasOwnProperty(field) && !/^(file|hide|only|text|contents|unmask|move|quality|embedded|roundtrip)$/.test(field)) throw Error("Unknown shot field: " + field);
        }
        var output = relativeFile(shot.file), key = "$" + output.fsName.toLowerCase();
        if (!/\.(png|jpg)$/i.test(shot.file)) throw Error("Output must end in .png or .jpg: " + output);
        if (shot.quality !== undefined && (!/\.jpg$/i.test(shot.file) ||
            typeof shot.quality !== "number" || shot.quality !== Math.floor(shot.quality) ||
            shot.quality < 0 || shot.quality > 12)) throw Error("JPEG quality must be an integer from 0 to 12");
        if (seen[key] || output.exists || new Folder(output.fsName).exists) throw Error("Output already exists or is repeated: " + output);
        seen[key] = true;
        files.push(output);
    }

    var dialogs = app.displayDialogs, prior = app.documents.length ? app.activeDocument : null;
    var base = null, copy = null, diskCopy = null, staged = [], published = [];
    var runId = new Date().getTime() + "-" + Math.floor(Math.random() * 1000000000);
    try {
        app.displayDialogs = DialogModes.NO;
        var count = app.documents.length, opened = app.open(original);
        if (app.documents.length > count) {
            base = opened;
        } else {
            // The user's open document may have unsaved edits. Read the actual saved bytes.
            diskCopy = new File(Folder.temp.fsName + "/poster-proof-" + new Date().getTime() +
                "-" + Math.floor(Math.random() * 1000000000) + (/\.psb$/i.test(original.name) ? ".psb" : ".psd"));
            if (diskCopy.exists) { diskCopy = null; throw Error("Temporary filename collision. Retry."); }
            if (!original.copy(diskCopy.fsName)) throw Error("Could not copy saved PSD to a temporary file");
            base = app.open(diskCopy);
        }
        var report = [Math.round(base.width.as("px")) + " x " + Math.round(base.height.as("px"))];
        if (config.requireNoMasks) {
            verifyNoMasks(base, "");
            report.push("Verified 0 masks in reopened PSD");
        }
        if (config.requiredMasks) {
            for (i = 0; i < config.requiredMasks.length; i++) {
                var expectedPath = config.requiredMasks[i];
                var mask = executeActionGet(maskLayerRef(findLayer(base, expectedPath)));
                var has = stringIDToTypeID("hasUserMask"), enabled = stringIDToTypeID("userMaskEnabled");
                if (!mask.hasKey(has) || !mask.getBoolean(has) || !mask.hasKey(enabled) || !mask.getBoolean(enabled))
                    throw Error("Missing or disabled pixel mask in reopened PSD: " + expectedPath.join(" > "));
            }
            report.push("Verified " + config.requiredMasks.length + " enabled masks in reopened PSD");
        }
        var hasRoundTrip = false;
        for (i = 0; i < config.shots.length; i++) {
            validateShot(base, config.shots[i]);
            if (config.shots[i].roundtrip) hasRoundTrip = true;
        }
        if (hasRoundTrip) verifyCoverage(base, []);
        for (i = 0; i < config.shots.length; i++) {
            shot = config.shots[i];
            copy = base.duplicate("Poster layer proof");
            if (shot.roundtrip) toggleBack(copy);
            if (shot.hide) {
                for (var j = 0; j < shot.hide.length; j++) findLayer(copy, shot.hide[j]).visible = false;
            } else if (shot.only || shot.text) {
                isolate(copy, shot.only || [shot.text], 0);
            }
            if (shot.unmask) {
                for (var u = 0; u < shot.unmask.length; u++) disableMask(findLayer(copy, shot.unmask[u]));
            }
            if (shot.move) {
                var moving = findLayer(copy, shot.move.layer);
                moving.translate(UnitValue(shot.move.dx, "px"), UnitValue(shot.move.dy, "px"));
            }
            if (!makeFolder(files[i].parent)) throw Error("Cannot create output folder: " + files[i].parent);
            if (files[i].exists) throw Error("Refusing to overwrite: " + files[i]);
            var options;
            if (/\.png$/i.test(shot.file)) {
                options = new PNGSaveOptions();
                options.compression = 5;
            } else {
                options = new JPEGSaveOptions();
                options.quality = shot.quality === undefined ? 11 : shot.quality;
                options.embedColorProfile = true;
            }
            var ext = /\.png$/i.test(shot.file) ? ".png" : ".jpg";
            var temp = new File(files[i].parent.fsName + "/poster-proof-tmp-" + runId + "-" + i + ext);
            if (temp.exists || new Folder(temp.fsName).exists) throw Error("Temporary filename collision. Retry.");
            staged.push(temp);
            if (shot.embedded) exportEmbedded(copy, shot.embedded, temp, options);
            else copy.saveAs(temp, options, true, Extension.LOWERCASE);
            if (!temp.exists || temp.length === 0) throw Error("Output was not written: " + files[i]);
            report.push(shot.file);
            copy.close(SaveOptions.DONOTSAVECHANGES);
            copy = null;
        }
        // Publish only after every view was exported. Never replace a previous run.
        for (i = 0; i < files.length; i++) {
            if (files[i].exists || new Folder(files[i].fsName).exists) throw Error("Refusing to overwrite: " + files[i]);
            if (!staged[i].rename(File.decode(files[i].name))) throw Error("Could not publish: " + files[i]);
            staged[i] = null;
            published.push(files[i]);
        }
        return report.join("\n");
    } catch (error) {
        var remaining = [], ownFiles = staged.concat(published);
        for (i = 0; i < ownFiles.length; i++) {
            var owned = ownFiles[i];
            if (owned && owned.exists && !owned.remove()) remaining.push(owned.fsName);
        }
        if (remaining.length) throw Error(String(error) + "\nCould not clean up: " + remaining.join(", "));
        throw error;
    } finally {
        try {
            if (copy) copy.close(SaveOptions.DONOTSAVECHANGES);
        } finally {
            try {
                if (base) base.close(SaveOptions.DONOTSAVECHANGES);
            } finally {
                if (diskCopy && diskCopy.exists) diskCopy.remove();
                app.displayDialogs = dialogs;
                if (prior) { try { app.activeDocument = prior; } catch (ignored) {} }
            }
        }
    }

    function relativeFile(value) {
        if (typeof value !== "string" || !value || /(^[~\/]|[\\:*?"<>|\x00-\x1F%])/.test(value))
            throw Error("Expected a relative path with / separators: " + value);
        var parts = value.split("/");
        for (var k = 0; k < parts.length; k++) {
            if (!parts[k] || /[. ]$/.test(parts[k])) throw Error("Invalid path component in " + value);
        }
        return new File(parent.fsName + "/" + value);
    }
    function makeFolder(folder) {
        return folder.exists || (folder.parent && makeFolder(folder.parent) && folder.create());
    }
    function findLayer(root, path) {
        if (!(path instanceof Array) || !path.length) throw Error("Expected non-empty layer name path");
        var cur = root;
        for (var depth = 0; depth < path.length; depth++) {
            var match = null;
            if (typeof path[depth] !== "string" || !path[depth]) throw Error("Layer names must be non-empty strings");
            if (!cur.layers) throw Error("Path descends through a non-group: " + path.join(" > "));
            for (var k = 0; k < cur.layers.length; k++) {
                var child = cur.layers[k];
                if (child.name !== path[depth]) continue;
                if (match) throw Error("Ambiguous layer: " + path.join(" > "));
                match = child;
            }
            if (!match) throw Error("Missing layer: " + path.join(" > "));
            cur = match;
        }
        return cur;
    }
    function maskLayerRef(layer) {
        var ref = new ActionReference();
        ref.putIdentifier(charIDToTypeID("Lyr "), layer.id);
        return ref;
    }
    function verifyNoMasks(node, prefix) {
        var keys = ["hasUserMask", "hasVectorMask", "hasFilterMask"];
        for (var i = 0; i < node.layers.length; i++) {
            var layer = node.layers[i];
            var path = prefix + layer.name;
            var desc = executeActionGet(maskLayerRef(layer));
            for (var j = 0; j < keys.length; j++) {
                var key = stringIDToTypeID(keys[j]);
                if (desc.hasKey(key) && desc.getBoolean(key)) throw Error("Unexpected mask in reopened PSD: " + path);
            }
            if (layer.typename === "LayerSet") verifyNoMasks(layer, path + " > ");
        }
    }
    function disableMask(layer) {
        var desc = new ActionDescriptor(), props = new ActionDescriptor();
        desc.putReference(charIDToTypeID("null"), maskLayerRef(layer));
        props.putBoolean(stringIDToTypeID("userMaskEnabled"), false);
        desc.putObject(charIDToTypeID("T   "), charIDToTypeID("Lyr "), props);
        executeAction(charIDToTypeID("setd"), desc, DialogModes.NO);
    }
    function exportEmbedded(doc, path, output, options) {
        var layer = findLayer(doc, path), sid = stringIDToTypeID;
        var descriptor = executeActionGet(maskLayerRef(layer)).getObjectValue(sid("smartObject"));
        if (descriptor.hasKey(sid("linked")) && descriptor.getBoolean(sid("linked")))
            throw Error("Linked object cannot prove an embedded source: " + path.join(" > "));
        doc.activeLayer = layer;
        if (layer.allLocked) layer.allLocked = false;
        if (layer.positionLocked) layer.positionLocked = false;
        var count = app.documents.length;
        executeAction(sid("placedLayerEditContents"), new ActionDescriptor(), DialogModes.NO);
        if (app.documents.length !== count + 1 || app.activeDocument === doc)
            throw Error("Expected newly opened embedded Photoshop document");
        var inner = app.activeDocument;
        try { inner.saveAs(output, options, true, Extension.LOWERCASE); }
        finally { inner.close(SaveOptions.DONOTSAVECHANGES); app.activeDocument = doc; }
    }
    // Resolve every actual path, including layers accidentally omitted from the manifest.
    function verifyCoverage(node, parentPath) {
        for (var i = 0; i < node.layers.length; i++) {
            var l = node.layers[i], path = parentPath.concat([l.name]), found = false;
            for (var k = 0; k < config.shots.length; k++) {
                var s = config.shots[k];
                if (!s.hide || s.hide.length !== 1 || s.move || s.unmask ||
                    !/\.png$/i.test(s.file) || s.hide[0].length !== path.length) continue;
                var j = 0;
                while (j < path.length && s.hide[0][j] === path[j]) j++;
                if (j === path.length) { found = true; break; }
            }
            if (!found) throw Error("Missing single-hide proof for actual PSD layer: " + path.join(" > "));
            if (l.typename === "LayerSet") verifyCoverage(l, path);
        }
    }
    function toggleBack(node) {
        for (var i = 0; i < node.layers.length; i++) {
            var layer = node.layers[i], wasVisible = layer.visible;
            layer.visible = !wasVisible;
            layer.visible = wasVisible;
            if (layer.visible !== wasVisible) throw Error("Visibility not restored: " + layer.name);
            if (layer.typename === "LayerSet") toggleBack(layer);
        }
    }
    function validateShot(doc, shot) {
        if (shot.roundtrip !== undefined && (shot.roundtrip !== true || !/\.png$/i.test(shot.file) ||
            shot.only || shot.hide || shot.text || shot.move || shot.unmask || shot.embedded))
            throw Error("roundtrip needs a dedicated PNG");
        if (shot.embedded !== undefined) {
            var obj = findLayer(doc, shot.embedded);
            if (obj.typename !== "ArtLayer" || obj.kind !== LayerKind.SMARTOBJECT ||
                !/\.png$/i.test(shot.file) || shot.only || shot.hide || shot.text || shot.move || shot.unmask)
                throw Error("embedded requires one smart object and its own PNG output");
        }
        if (shot.move !== undefined) {
            var mv = shot.move;
            if (!mv || typeof mv.dx !== "number" || typeof mv.dy !== "number" ||
                !isFinite(mv.dx) || !isFinite(mv.dy) || mv.dx !== Math.round(mv.dx) ||
                mv.dy !== Math.round(mv.dy) || (!mv.dx && !mv.dy) || shot.text)
                throw Error("Move proof requires a layer path and a nonzero integer displacement");
            findLayer(doc, mv.layer);
        }
        if (shot.unmask !== undefined) {
            if (!(shot.unmask instanceof Array) || !shot.unmask.length) throw Error("unmask requires a non-empty list of layer paths");
            for (var u = 0; u < shot.unmask.length; u++) {
                var masked = findLayer(doc, shot.unmask[u]), desc = executeActionGet(maskLayerRef(masked));
                if (!desc.hasKey(stringIDToTypeID("hasUserMask")) || !desc.getBoolean(stringIDToTypeID("hasUserMask")))
                    throw Error("Layer has no pixel mask: " + shot.unmask[u].join(" > "));
            }
        }
        var modes = Number(shot.hide !== undefined) + Number(shot.only !== undefined) + Number(shot.text !== undefined);
        if (modes > 1) throw Error("Choose one of hide, only or text: " + shot.file);
        if (shot.contents !== undefined && shot.text === undefined) throw Error("contents requires a text path: " + shot.file);
        if (shot.text !== undefined) {
            var textLayer = findLayer(doc, shot.text);
            if (!/\.png$/i.test(shot.file) || textLayer.typename !== "ArtLayer" || textLayer.kind !== LayerKind.TEXT)
                throw Error("text requires a Photoshop text layer and a .png output: " + shot.file);
            if (shot.contents !== undefined && (typeof shot.contents !== "string" ||
                textLayer.textItem.contents !== shot.contents.replace(/\r\n|\r|\n/g, "\r")))
                throw Error("Saved text differs from expected contents: " + shot.text.join(" > "));
        } else if (modes) {
            var paths = shot.hide !== undefined ? shot.hide : shot.only;
            if (!(paths instanceof Array) || !paths.length) throw Error("Expected a non-empty list of layer paths");
            for (var k = 0; k < paths.length; k++) findLayer(doc, paths[k]);
        }
    }
    function isolate(node, paths, depth) {
        for (var k = 0; k < node.layers.length; k++) {
            var layer = node.layers[k], whole = false, nested = [];
            for (var n = 0; n < paths.length; n++) {
                if (paths[n][depth] !== layer.name) continue;
                if (paths[n].length === depth + 1) whole = true;
                else nested.push(paths[n]);
            }
            layer.visible = whole || nested.length > 0;
            // An explicitly selected group retains its children's saved visibility.
            if (!whole && nested.length) isolate(layer, nested, depth + 1);
        }
    }
}());
