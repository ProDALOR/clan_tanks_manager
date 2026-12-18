
import flash.display.Sprite;
import flash.events.MouseEvent;
import flash.text.TextField;
import flash.text.TextFormat;


// The game supplies the window, font library, buttons and img:// resolver.
// At most twenty row clips are alive regardless of the size of the garage.
@:keep
class CtmRoster extends AbstractWindowView {
    public var ctmAction:haxe.Constraints.Function;
    private var pane:Sprite;
    private var list:Array<Sprite>;
    private var collapse=new Sprite();
    private var toggles:Array<Sprite> = [];
    private var taskHints:Array<Dynamic> = [];

    private var buttons:Array<Sprite>;
    private var nation:Sprite;
    private var classes:Array<Sprite> = [];
    private var flag:TextField;
    private static inline var rowWidth:Int=516;
    private var directory:Bool=false;
    private static inline var HOVER_ALPHA=0.36;
    private static inline var SELECTED_ALPHA=0.21;
    private var rail=new Sprite();
    private var thumb=new Sprite();
    private var limit=0;
    private var offset=0;
    private var travel=0.0;
    private var grab=0.0;
    private var menu:Sprite;
    private var choices:Dynamic;
    private var menuOwner:Sprite;
    private static inline var FRAME_PAD=1;
    private static inline var SIDE_PAD=PanelPlacement.SIDE_PAD;
    private inline function frameWidth():Int return rowWidth+2*(FRAME_PAD+SIDE_PAD);
    private inline function windowWidth():Int return frameWidth()+20;
    private static inline var CHROME=42+2*FRAME_PAD;
    private var panelHeight:Int=0;
    private var bodyHeight:Int = 400;
    private var marker:Sprite;
    private var paged:Bool = false;
    private var placed:Bool = false;

    public function new() {
        super();
        pane = new Sprite();
        addChild(pane);
        // Keep platoon tooltips behind this window from opening through it.
        pane.addEventListener(MouseEvent.ROLL_OVER,function(_){send("pointer","in");});
        pane.addEventListener(MouseEvent.ROLL_OUT,function(_){send("pointer","out");});
        resizePanel(400);
        buttons = [];
        list = [];
        button(6,5,97,"level");
        button(206,5,114,"ready");
        button(325,5,89,"reset");
        for (i in 0...20) {
            var row = new Sprite();
            row.addChild(contactBackground());
            row.x = SIDE_PAD;
            row.y = 36 + i*21;
            row.mouseChildren = false;
            row.buttonMode = true;
            pane.addChild(row);
            row.addEventListener(MouseEvent.CLICK, clicked);
            row.addEventListener(MouseEvent.ROLL_OVER, entered);
            row.addEventListener(MouseEvent.ROLL_OUT, left);
            list.push(row);
        }
        pane.addChild(rail);
        rail.addChild(thumb);
        thumb.buttonMode=true;
        rail.addEventListener(MouseEvent.MOUSE_DOWN,beginScroll);
        nation=button(83,5,50,"nation");
        buttons.pop();
        nation.visible=false;
        flag=RosterCells.field(nation,4,2,32,12);
        marker=new Sprite();
        marker.mouseEnabled=false;
        pane.addChild(marker);
        collapse.name="collapse";
        collapse.mouseChildren=false;
        collapse.buttonMode=true;
        collapse.visible=false;
        collapse.graphics.beginFill(0x463c2b,0.65);
        collapse.graphics.drawRoundRect(0,0,TASK_TOGGLE,20,3);
        collapse.graphics.endFill();
        collapse.graphics.lineStyle(1.3,0xe5c188);
        for(y in [8,12]){
            collapse.graphics.moveTo(6,y+2);
            collapse.graphics.lineTo(10,y-2);
            collapse.graphics.lineTo(14,y+2);
        }
        collapse.graphics.lineStyle();
        collapse.addEventListener(MouseEvent.CLICK,clicked);
        collapse.addEventListener(MouseEvent.ROLL_OVER,function(_){collapse.alpha=1;displayHint(collapse,"Свернуть все");});
        collapse.addEventListener(MouseEvent.ROLL_OUT,function(_){collapse.alpha=0.8;hideHint();});
        collapse.alpha=0.8;
        pane.addChild(collapse);
        menu=new Sprite();
        pane.addChild(menu);
        pane.addEventListener(MouseEvent.MOUSE_WHEEL,wheel);
    }

    // Only borrow the contact row skin. Its data provider and friend
    // actions stay attached to the game's own ContactsTreeComponent.
    private var contactSkin:Class<Dynamic>;
    private var checkedSkin=false;
    private function contactBackground():Sprite {
        var bg=new Sprite();
        bg.mouseEnabled=bg.mouseChildren=false;
        if(!checkedSkin){
            var domain=flash.system.ApplicationDomain.currentDomain;
            if(domain.hasDefinition("ContactsRendererBackgroundUI"))
                contactSkin=cast domain.getDefinition("ContactsRendererBackgroundUI");
            checkedSkin=true;
        }
        if(contactSkin!=null){
            try {
                var asset:flash.display.DisplayObject=Type.createInstance(contactSkin,[]);
                if(asset.width>0 && asset.height>0){
                    bg.addChild(asset);
                    var rect=asset.getBounds(bg);
                    asset.x-=rect.x; asset.y-=rect.y;
                    return bg;
                }
            } catch(_:Dynamic) { contactSkin=null; }
        }
        var matrix=new flash.geom.Matrix();
        matrix.createGradientBox(rowWidth,20,Math.PI/2);
        bg.graphics.beginGradientFill(flash.display.GradientType.LINEAR,
            [0x423e32,0x2b2a25,0x36342b],[1,1,1],[0,105,255],matrix);
        bg.graphics.drawRoundRect(0,0,rowWidth,20,3);
        bg.graphics.endFill();
        return bg;
    }

    // Use the lobby's exported CLIK artwork. Keep input on the wrapper so
    // CLIK never creates a second popup outside this Scaleform window.
    private function nativeFace(parent:Sprite,symbol:String,w:Int,h:Int):flash.display.MovieClip {
        var face:flash.display.MovieClip=null;
        try {
            var domain=flash.system.ApplicationDomain.currentDomain;
            if(!domain.hasDefinition(symbol))return null;
            var cls:Class<Dynamic>=cast domain.getDefinition(symbol);
            face=cast Type.createInstance(cls,[]);
            face.mouseEnabled=face.mouseChildren=false;
            parent.addChild(face);
            face.width=w;
            face.height=h;
            face.stop();
            return face;
        }catch(_:Dynamic){
            if(face!=null && face.parent==parent)parent.removeChild(face);
            return null;
        }
    }

    private function menuState(row:Sprite,over:Bool):Void {
        var face=row.getChildByName("face");
        var selected=row.getChildByName("selection")!=null;
        if(face!=null){
            try {
                var clip:flash.display.MovieClip=cast face;
                clip.gotoAndStop((selected?"selected_":"")+(over?"over":"up"));
            } catch(_:Dynamic) {}
        }
        var highlight=row.getChildByName("hover");
        if(highlight!=null)highlight.visible=over;
    }

    private function button(x:Int,y:Int,w:Int,key:String):Sprite {
        var slot = new Sprite();
        slot.x=x; slot.y=y; slot.name=key; slot.buttonMode=true;
        pane.addChild(slot);
        var dropdown=key=="level" || key=="ready" || key=="nation";
        if(dropdown){
            // The dropdown has transparent margins. Its painted face occupies
            // about 70% of the symbol, matching the 21px class buttons at 30px.
            var face=nativeFace(slot,"DropdownMenuUI",w,30);
            if(face!=null){
                face.name="face";
                var text=RosterCells.field(slot,4,0,w-20,13);
                text.name="caption";
                slot.mouseChildren=false;
                slot.addEventListener(MouseEvent.ROLL_OVER,entered);
                slot.addEventListener(MouseEvent.ROLL_OUT,left);
                slot.addEventListener(MouseEvent.CLICK,clicked);
                buttons.push(slot);
                return slot;
            }
        }
        try {
            var cls:Class<Dynamic> = cast flash.system.ApplicationDomain.currentDomain.getDefinition("ButtonNormal");
            var skin:Dynamic = Type.createInstance(cls,[]);
            skin.width=w;
            slot.addChild(skin);
        } catch (_:Dynamic) {
            slot.graphics.beginFill(0x443d30);
            slot.graphics.drawRect(0,0,w,25);
            slot.graphics.endFill();
            RosterCells.field(slot,3,1,w-5,13);
        }
        if(dropdown) {
            var arrow=new Sprite();
            arrow.mouseEnabled=false;
            arrow.graphics.beginFill(0xc9bea5);
            arrow.graphics.moveTo(w-15,11);
            arrow.graphics.lineTo(w-7,11);
            arrow.graphics.lineTo(w-11,15);
            arrow.graphics.endFill();
            slot.addChild(arrow);
        }
        slot.addEventListener(MouseEvent.CLICK,clicked);
        buttons.push(slot);
        return slot;
    }

    private function send(kind:String,key:String):Void {
        if (ctmAction != null) ctmAction(kind,key);
    }
    private function label(slot:Sprite,text:String):Void {
        var caption:TextField=cast slot.getChildByName("caption");
        if(caption!=null){
            caption.text=text;
            return;
        }
        var child:Dynamic=slot.getChildAt(0);
        if(Std.isOfType(child,TextField)) child.text=text;
        else child.label=text;
    }

    private function resizePanel(h:Int):Void {
        // The native frame overlaps the outer edge. Keep even scaled skins
        // and Flash image gutters inside the content area.
        pane.x=FRAME_PAD;
        pane.y=FRAME_PAD;
        pane.scrollRect=new flash.geom.Rectangle(0,0,frameWidth()-2*Std.int(pane.x),h);
        pane.graphics.clear();
        // The native window supplies the texture. Transparent fills preserve
        // wheel and row hit targets, including the space between cells.
        pane.graphics.beginFill(0,0);
        pane.graphics.drawRect(0,0,frameWidth()-2*Std.int(pane.x),h);
        pane.graphics.endFill();
        var changed=panelHeight!=h;
        panelHeight=h;
        setSize(frameWidth(),h+2*FRAME_PAD);
        if(placed && changed && window!=null && window.updateSize!=null){
            // IWindow.updateSize defaults to outer dimensions. Passing true
            // converts content size using this skin's horizontal/vertical padding.
            window.updateSize(frameWidth(),h+2*FRAME_PAD,true);
        }
        if(placed) keepOnScreen();
    }

    private function dismiss():Void {
        if(menuOwner!=null)menuState(menuOwner,false);
        menuOwner=null;
        if(panelHeight!=bodyHeight) resizePanel(bodyHeight);
        while(menu.numChildren>0) menu.removeChildAt(0);
        menu.graphics.clear();
    }

    // Scaleform cannot resolve Reflect.field in the shared application domain.
    private function optionsFor(key:String):Array<Dynamic> {
        if(choices==null) return null;
        return switch(key) {
            case "level": choices.level;
            case "nation": choices.nation;
            case "ready": choices.ready;
            default: null;
        };
    }

    private function showMenu(slot:Sprite, options:Array<Dynamic>):Void {
        dismiss();
        if(options==null || options.length<2) return;
        menuOwner=slot;
        menuState(slot,true);
        pane.setChildIndex(menu,pane.numChildren-1);
        // Fit all nations (including All and Other) in the same 400px body.
        var step=Std.int(Math.min(22,Math.floor(360/options.length)));
        var h=Std.int(Math.max(bodyHeight,40+options.length*step));
        if(h>bodyHeight) resizePanel(h);
        menu.graphics.beginFill(0,0.08);
        menu.graphics.drawRect(0,34,frameWidth()-2*Std.int(pane.x),h-34);
        menu.graphics.endFill();
        var shade=new Sprite();
        shade.graphics.beginFill(0,0);
        shade.graphics.drawRect(0,34,frameWidth()-2*Std.int(pane.x),h-34);
        shade.graphics.endFill();
        shade.addEventListener(MouseEvent.CLICK,function(_){dismiss();});
        menu.addChild(shade);
        var w=slot.name=="nation" ? 166 : Std.int(slot.getChildAt(0).width);
        var menuX=Math.max(SIDE_PAD,Math.min(slot.x,rowWidth+SIDE_PAD-w));
        var listHeight=options.length*step+4;
        menu.graphics.beginFill(0x12110d,1);
        menu.graphics.drawRect(menuX,32,w,listHeight);
        menu.graphics.endFill();
        var border=nativeFace(menu,"DropdownMenuBorderUI",w,listHeight);
        if(border!=null){
            border.x=menuX; border.y=32;
        }else{
            menu.graphics.lineStyle(1,0x645d49);
            menu.graphics.drawRect(menuX,32,w,listHeight);
            menu.graphics.lineStyle();
        }
        for(i in 0...options.length) {
            var item=options[i];
            var row=new Sprite();
            row.buttonMode=true;
            row.mouseChildren=false;
            row.name=item.key;
            row.x=menuX+2; row.y=34+i*step;
            row.graphics.beginFill(item.selected?0x493622:0x171610);
            row.graphics.drawRect(0,0,w-4,step);
            row.graphics.endFill();
            var face=nativeFace(row,"DropDownListItemRendererSound",w-4,step);
            if(face!=null)face.name="face";
            if(item.selected){
                var mark=new Sprite();
                mark.name="selection";
                mark.graphics.beginFill(0xf8a043);
                mark.graphics.drawRect(0,2,2,step-4);
                row.addChild(mark);
            }
            var hover=new Sprite();
            hover.name="hover";
            hover.graphics.beginFill(0xe4cc99,0.13);
            hover.graphics.drawRect(0,0,w-4,step);
            row.addChild(hover);
            menuState(row,false);
            var pad=6;
            if(slot.name=="nation"){
                RosterCells.field(row,4,Std.int((step-16)/2)-2,32,12).htmlText=item.icon;
                pad=36;
            }
            var caption=RosterCells.field(row,pad,1,w-pad-6,13);
            caption.text=item.text;
            caption.textColor=item.selected?0xffc686:0xe9e2bf;
            caption.y=(step-caption.textHeight)/2-2;
            caption.height=caption.textHeight+5;
            row.addEventListener(MouseEvent.CLICK,clicked);
            row.addEventListener(MouseEvent.ROLL_OVER,entered);
            row.addEventListener(MouseEvent.ROLL_OUT,left);
            menu.addChild(row);
        }
    }

    private function clicked(e:MouseEvent):Void {
        var slot:Sprite=cast e.currentTarget;
        hideHint();
        var key=slot.name;
        if(choices!=null && (key=="level" || key=="nation" || key=="ready")){
            if(menuOwner==slot) dismiss();
            else showMenu(slot,optionsFor(key));
            return;
        }
        dismiss();
        if(key.indexOf("event:")==0 || (key.indexOf("sort:")==0 && !slot.buttonMode))return;
        if(key.indexOf("p:")==0) report();
        if(key!="") send("click",key);
    }
    // Only the visible local nickname animates. No panel refresh or Python tick.
    private var ownName:TextField;
    private var fire=new flash.utils.Timer(80);
    private var tint=new TextFormat();

    private function stopFire():Void {
        fire.stop();
        fire.removeEventListener(flash.events.TimerEvent.TIMER,paintName);
        ownName=null;
    }

    private function paintName(e:flash.events.TimerEvent):Void {
        if(ownName==null || (e!=null && ownName.stage==null)){
            stopFire();
            return;
        }
        var phase=flash.Lib.getTimer()*0.0024;
        for(i in 0...ownName.length){
            var v=0.5+0.5*Math.sin(i*0.68-phase);
            tint.color=0xff0000 | (Std.int(97+139*v)<<8) | Std.int(33+118*v*v);
            ownName.setTextFormat(tint,i,i+1);
        }
    }

    // Local, non-interactive hints never open the lobby tooltip layer.
    private var hint:TextField;
    // Match the fixed row pool. No Dictionary keys or deletes on GFx display objects.
    private var rowHints:Array<String>=[];
    private static function chevron(g:flash.display.Graphics,x:Float,y:Float,open:Bool,color:UInt):Void {
        g.lineStyle(1.4,color);
        if(open){
            g.moveTo(x-4,y-2);g.lineTo(x,y+2);g.lineTo(x+4,y-2);
        }else{
            g.moveTo(x-2,y-4);g.lineTo(x+2,y);g.lineTo(x-2,y+4);
        }
        g.lineStyle();
    }

    private function toggleButton(i:Int,row:Sprite,r:Dynamic):Void {
        var b=toggles[i];
        if(b==null){
            b=new Sprite();
            toggles[i]=b;
            pane.addChild(b);
            b.mouseChildren=false;
            b.buttonMode=true;
            b.addEventListener(MouseEvent.CLICK,clicked);
            b.addEventListener(MouseEvent.ROLL_OVER,function(e){e.currentTarget.alpha=1;});
            b.addEventListener(MouseEvent.ROLL_OUT,function(e){e.currentTarget.alpha=0.65;});
            b.alpha=0.65;
            b.x=SIDE_PAD+rowWidth-TASK_TOGGLE;
        }
        b.visible=true;
        b.y=row.y;
        b.name="tasks:"+row.name.substr(2);
        var g=b.graphics;
        g.clear();
        g.beginFill(0,0);
        g.drawRect(0,0,20,20);
        g.endFill();
        chevron(g,10,10,r.opened,0xffcb81);
    }

    private function detailBackground(row:Sprite,r:Dynamic):Void {
        var g=row.graphics;
        g.beginFill(0x080704,0.54);
        g.drawRect(0,0,rowWidth,21);
        g.endFill();
        g.beginFill(0xb69b66,0.25);
        if(r.detail.header==true)g.drawRect(4,0,rowWidth-8,1);
        if(r.detail.bottom==true)g.drawRect(4,20,rowWidth-8,1);
        g.endFill();
    }

    private function taskMove(e:MouseEvent):Void {
        var row:Sprite=cast e.currentTarget;
        var index=list.indexOf(row);
        var hints:Array<Dynamic>=taskHints[index];
        if(hints==null)return;
        if(row.name.indexOf("v:")==0 && row.mouseX<rowWidth-82){
            rowHints[index]="";
            hideHint();
            return;
        }
        var text:String=hints[hints.length==2 && row.mouseX>=rowWidth/2 ? 1 : 0];
        if(rowHints[index]==text && hint!=null && hint.visible)return;
        rowHints[index]=text;
        displayHint(row,text);
    }

    private function hideHint():Void {
        if(hint!=null)hint.visible=false;
    }
    private function displayHint(row:Sprite,text:String,header:Bool=false):Void {
        if(text==null || text=="")return;
        if(hint==null){
            hint=RosterCells.field(pane,0,0,rowWidth,13);
            hint.background=true;
            hint.backgroundColor=0x14130f;
            hint.border=true;
            hint.borderColor=0x655d48;
            hint.multiline=hint.wordWrap=true;
        }
        var fmt=hint.defaultTextFormat;
        fmt.size=header ? columns.headerSize : 13;
        fmt.color=header ? columns.colors.header : 0xeee9d9;
        hint.defaultTextFormat=fmt;
        hint.width=rowWidth;
        hint.text=text;
        hint.width=Math.min(rowWidth,hint.textWidth+12);
        hint.height=hint.textHeight+6;
        hint.x=Math.min(row.x,rowWidth+SIDE_PAD-hint.width);
        var below=row.y+(row.numChildren>0 ? row.getChildAt(0).height : 20)+2;
        hint.y=below+hint.height<bodyHeight ? below : row.y-hint.height-1;
        pane.setChildIndex(hint,pane.numChildren-1);
        hint.visible=true;
    }
    private function entered(e:MouseEvent):Void {
        var row:Sprite=cast e.currentTarget;
        var index=list.indexOf(row);
        if(index>=0){
            if(taskHints[index]!=null)taskMove(e); else displayHint(row,rowHints[index]);
        }
        if(row.name=="" || row.name.indexOf("event:")==0) return;
        if(index>=0) row.getChildAt(0).alpha=row.name.indexOf("kit:")==0 ? 0 : HOVER_ALPHA;
        else menuState(row,true);
    }
    private function left(e:MouseEvent):Void {
        hideHint();
        var row:Sprite=cast e.currentTarget;
        if(list.indexOf(row)>=0){
            var bg=row.getChildAt(0);
            bg.alpha=bg.name=="selected" ? SELECTED_ALPHA : 0;
        } else if(row!=menuOwner)menuState(row,false);
    }
    private function wheel(e:MouseEvent):Void {
        e.stopPropagation();
        if(menu.numChildren>0){dismiss();return;}
        if(!paged) return;
        send("click",e.delta>0?"up":"down");
    }

    // Use the native face bounds, excluding text gutters and arrow overlays.
    private function centerButton(slot:Sprite,axis:Float):Float {
        var face=slot.getChildAt(0).getBounds(slot);
        var middle=face.y+face.height/2;
        slot.y=axis-middle;
        return middle;
    }

    private function drawScroll(y:Int,height:Int,totalHeight:Int):Void {
        rail.visible=limit>0;
        if(!rail.visible)return;
        rail.x=SIDE_PAD+rowWidth+2;
        rail.y=y;
        rail.graphics.clear();
        rail.graphics.beginFill(0x040403,0.65);
        var width=PanelPlacement.TRACK;
        rail.graphics.drawRect(0,0,width,height);
        rail.graphics.endFill();
        var size=Math.max(24,Math.min(height-1,Math.round(height*height/totalHeight)));
        travel=height-size;
        thumb.y=Math.round(travel*offset/limit);
        var g=thumb.graphics;
        g.clear();
        g.lineStyle(1,0x726952);
        g.beginFill(0x363329);
        g.drawRect(1,0,width-2,size-1);
        g.endFill();
        g.lineStyle(1,0xada58a);
        for(i in -1...2){
            var mid=Math.round(size/2)+i*3;
            g.moveTo(2,mid);g.lineTo(width-2,mid);
        }
    }
    private function beginScroll(e:MouseEvent):Void {
        if(stage==null || travel<=0 || limit<=0) return;
        e.stopPropagation();
        grab=e.target==thumb ? thumb.mouseY : thumb.height/2;
        stage.addEventListener(MouseEvent.MOUSE_MOVE,dragScroll);
        stage.addEventListener(MouseEvent.MOUSE_UP,endScroll);
        dragScroll(e);
    }
    private function dragScroll(e:MouseEvent):Void {
        if(stage==null || limit<=0 || travel<=0)return;
        var next=Math.round(Math.max(0,Math.min(1,(rail.mouseY-grab)/travel))*limit);
        if(next!=offset)send("scroll",""+next);
    }
    private function endScroll(e:MouseEvent):Void {
        if(stage==null)return;
        stage.removeEventListener(MouseEvent.MOUSE_MOVE,dragScroll);
        stage.removeEventListener(MouseEvent.MOUSE_UP,endScroll);
    }

    private function classButtons(options:Array<Dynamic>,start:Int,reload:Bool):Void {
        for(i in 0...classes.length) classes[i].visible=options!=null && i<options.length;
        if(options==null) return;
        for(i in 0...options.length){
            var option=options[i];
            if(i==classes.length){
                var item=button(start+i*31,5,29,option.key);
                buttons.pop();
                label(item,"");
                RosterCells.field(item,-1,2,32,12).htmlText=option.icon;
                pane.setChildIndex(item,pane.getChildIndex(menu));
                classes.push(item);
            }
            var item=classes[i];
            if(reload){
                var picture:TextField=cast item.getChildAt(1);
                picture.text="";
                picture.htmlText=option.icon;
            }
            item.x=start+i*31;
            var middle=centerButton(item,18);
            item.getChildAt(1).y=middle-17/2-2;
            item.mouseEnabled=item.mouseChildren=item.buttonMode=option.available;
            item.alpha=option.available ? 1 : 0.35;
            if(option.selected){
                marker.graphics.beginFill(0xffaa50);
                marker.graphics.drawRect(item.x+2,30,25,2);
                marker.graphics.endFill();
            }
        }
    }

    private function filterButton(slot:Sprite,x:Int,w:Int,original:Int,enabled:Bool):Void {
        slot.x=x;
        slot.getChildAt(0).width=w;
        var middle=centerButton(slot,18);
        var caption:TextField=cast slot.getChildByName("caption");
        if(caption!=null){
            caption.width=w-20;
            caption.x=2+Math.max(0,(w-18-caption.textWidth-4)/2);
            caption.y=middle-caption.textHeight/2-3.5;
            if(slot==nation)flag.y=middle-11;
            slot.mouseEnabled=slot.buttonMode=enabled;
            slot.alpha=enabled ? 1 : 0.75;
            return;
        }
        slot.getChildAt(1).x=w-original;
        slot.getChildAt(1).y=middle-13;
        if(slot==nation) flag.y=middle-16/2-2;
        slot.getChildAt(1).visible=enabled;
        slot.mouseEnabled=slot.mouseChildren=slot.buttonMode=enabled;
    }

    private function keepOnScreen(?e:flash.events.Event):Void {
        if(window==null || stage==null) return;
        window.x=Math.max(0,Math.min(window.x,stage.stageWidth-windowWidth()));
        window.y=Math.max(0,Math.min(window.y,stage.stageHeight-panelHeight-CHROME));
        report();
    }

    private var lastBounds:String="";
    private function report(?e:MouseEvent):Void {
        if(window==null) return;
        var bounds=Std.int(window.x)+","+Std.int(window.y)+","+(panelHeight+CHROME)+","+windowWidth();
        if(lastBounds!=bounds){
            lastBounds=bounds;
            send("place",bounds);
        }
    }

    private function place(data:Dynamic):Void {
        if(window==null || stage==null) return;
        placed=true;
        if(directory && data.position.length==2){
            window.x=data.position[0];
            window.y=data.position[1];
        }else{
            try {
                var pos=PanelPlacement.choose(stage.stageWidth,stage.stageHeight,windowWidth(),
                    panelHeight+CHROME,data.anchor,data.rowOffset,data.occupied);
                window.x=pos.x;
                window.y=pos.y;
            }catch(_:Dynamic){
                // A failed placement must not abort window creation and disposal.
                window.x=(stage.stageWidth-windowWidth())/2;
                window.y=(stage.stageHeight-panelHeight-CHROME)/2;
            }
        }
        keepOnScreen();
        var host=stage;
        host.addEventListener(flash.events.Event.RESIZE,keepOnScreen);
        host.addEventListener(MouseEvent.MOUSE_UP,report);
        function detachStage(e:flash.events.Event):Void {
            if(e.target!=this) return;
            removeEventListener(flash.events.Event.REMOVED_FROM_STAGE,detachStage);
            stopFire();
            host.removeEventListener(flash.events.Event.RESIZE,keepOnScreen);
            host.removeEventListener(MouseEvent.MOUSE_UP,report);
            host.removeEventListener(MouseEvent.MOUSE_MOVE,dragScroll);
            host.removeEventListener(MouseEvent.MOUSE_UP,endScroll);
        }
        addEventListener(flash.events.Event.REMOVED_FROM_STAGE,detachStage);
    }

    private static inline var TASK_TOGGLE=20;
    private var columns:Dynamic;
    private var headerOrder:Int=-2;
    private var descending:Bool;
    private var headerLabels:Array<Dynamic>;
    private var headers:Array<Sprite> = [];
    // Use the lobby skins without attaching the native table controller.
    private function sortSkin(slot:Sprite,symbol:String,w:Int):Void {
        var face=nativeFace(slot,"guiControlsLobby_fla."+symbol,w-1,20);
        if(face==null)return;
        var bounds=face.getBounds(slot);
        face.x-=bounds.x;
        face.y-=bounds.y;
    }

    private function sortHeaders(data:Dynamic):Void {
        if(data.labels==null && headerOrder==data.sortColumn && descending==data.descending)return;
        headerOrder=data.sortColumn;
        descending=data.descending;
        if(data.labels!=null)headerLabels=data.labels;
        var x=SIDE_PAD;
        var widths:Array<Dynamic>=columns.widths;
        for(i in 0...widths.length){
            var w:Int=widths[i];
            if(headers.length<=i){
                var slot=new Sprite();
                slot.x=x;
                slot.y=6;
                slot.name="sort:"+i;
                slot.mouseChildren=false;
                slot.addEventListener(MouseEvent.CLICK,clicked);
                slot.addEventListener(MouseEvent.ROLL_OVER,function(e){
                    var target:Sprite=cast e.currentTarget;
                    target.getChildByName("hover").visible=true;
                    var index=headers.indexOf(target);
                    if(index<0)return;
                    var direction=index==headerOrder ? (descending ? " · по убыванию" : " · по возрастанию") : "";
                    displayHint(target,headerLabels[index]+direction,true);
                });
                slot.addEventListener(MouseEvent.ROLL_OUT,function(e){
                    var target:Sprite=cast e.currentTarget;
                    target.getChildByName("hover").visible=false;
                    hideHint();
                });
                slot.graphics.beginFill(0x302d22,0.42);
                slot.graphics.drawRect(0,0,w,20);
                slot.graphics.endFill();
                sortSkin(slot,"normalSortBtnBg_53",w);
                var pressed=new Sprite();
                pressed.name="pressed";
                slot.addChild(pressed);
                sortSkin(pressed,"normalSortBtnPressed_58",w);
                pressed.graphics.beginFill(0xffb454,0.13);
                pressed.graphics.drawRect(0,0,w-1,20);
                pressed.graphics.endFill();
                var hover=new Sprite();
                hover.name="hover";
                hover.visible=false;
                hover.graphics.beginFill(0xffedc4,0.10);
                hover.graphics.drawRect(0,0,w-1,20);
                hover.graphics.endFill();
                slot.addChild(hover);
                RosterCells.field(slot,0,0,26,11).name="symbol";
                slot.addChild(new Sprite()).name="arrow";
                headers.push(slot);
                pane.addChild(slot);
            }
            var h=headers[i];
            var active=data.sortColumn==i;
            h.buttonMode=columns.sortable[i];
            h.getChildByName("pressed").visible=active;
            var compact=w<42;
            if(data.headerIcons!=null){
                var icon:String=data.headerIcons[i];
                var symbol:TextField=cast h.getChildByName("symbol");
                var size=i==0 ? 20 : icon.indexOf('height="14"')>=0 ? 14 : 16;
                symbol.x=Math.round((w-size)/2)-2;
                symbol.y=(20-size)/2-2;
                symbol.text="";
                symbol.htmlText=icon;
            }
            var glyph=h.getChildByName("symbol");
            glyph.transform.colorTransform=active ?
                new flash.geom.ColorTransform(1,0.81,0.46,1,55,26,0) : new flash.geom.ColorTransform();
            var g=cast(h.getChildByName("arrow"),Sprite).graphics;
            g.clear();
            if(active){
                var dy=data.descending ? 2 : -2;
                var ax=compact ? w-5 : w-8;
                var ay=10;
                var half=compact ? 3 : 4;
                g.beginFill(columns.colors.selected);
                g.moveTo(ax-half,ay-dy);
                g.lineTo(ax+half,ay-dy);
                g.lineTo(ax,ay+dy);
                g.endFill();
            }
            x+=w;
        }
    }

    public function as_setPanel(data:Dynamic):Void {
        hideHint();
        if(window!=null) window.title=data.title;
        var previous=menuOwner==null ? null : optionsFor(menuOwner.name);
        choices=data.choices;
        directory=data.directory==true;
        if(directory && data.columns!=null){
            for(slot in headers) pane.removeChild(slot);
            headers=[];
            columns=data.columns;
        }
        limit=data.limit;
        offset=data.offset;
        paged=limit>0;
        marker.graphics.clear();
        for(i in 0...buttons.length){
            buttons[i].visible=!directory;
            if(!directory)label(buttons[i],data.labels[i]);
        }
        if(!directory){
            var levels:Array<Dynamic>=choices.level;
            var nations:Array<Dynamic>=choices.nation;
            var kinds:Array<Dynamic>=choices.type;
            nation.visible=nations!=null && nations.length>1;
            buttons[2].visible=data.reset;
            var count=kinds==null ? 0 : kinds.length;
            var classWidth=count>0 ? 31*count-2 : 0;
            var width=82+3+116+(nation.visible ? 49+3 : 0)
                +(count>0 ? classWidth+3 : 0)+3+57; // Reserve the reset slot even while hidden.
            var x=Math.round((rowWidth+2*SIDE_PAD-width)/2);
            filterButton(buttons[0],x,82,97,levels!=null && levels.length>2);
            x+=85;
            if(nation.visible){
                if(data.reloadIcons==true) flag.text="";
                for(option in nations) if(option.selected) flag.htmlText=option.icon;
                filterButton(nation,x,49,50,nations.length>2);
                flag.x=nations.length>2 ? 0 : 6;
                x+=52;
            }
            classButtons(kinds,x,data.reloadIcons==true);
            if(count>0) x+=classWidth+3;
            filterButton(buttons[1],x,116,114,choices.ready!=null && choices.ready.length>1);
            buttons[2].x=x+119;
            buttons[2].getChildAt(0).width=57;
            centerButton(buttons[2],18);
        }
        var start=directory ? 27 : 36;
        var top=start;
        for (i in 0...list.length) {
            var clip=list[i];
            var r:Dynamic=data.rows[i];
            // Only a compact position update can skip painting the row.
            var retained=r!=null && r.cells==null;
            if(ownName!=null && ownName.parent==clip && !retained)stopFire();
            clip.visible = r!=null;
            if(!retained){
                if(toggles[i]!=null)toggles[i].visible=false;
                if(taskHints[i]!=null)clip.removeEventListener(MouseEvent.MOUSE_MOVE,taskMove);
                taskHints[i]=null;
            }
            if (r==null) continue;
            clip.y=top;
            top+=r.height+1;
            if(retained){
                if(toggles[i]!=null && toggles[i].visible)toggles[i].y=clip.y;
                continue;
            }
            var bg=clip.getChildAt(0);
            var active=r.marked ? "selected" : "normal";
            if(clip.name!=r.key || bg.name!=active) bg.alpha=r.marked ? SELECTED_ALPHA : 0;
            bg.name=active;
            bg.width=rowWidth;
            bg.height=r.height;
            clip.name=r.key;
            clip.buttonMode=r.key!="" && r.detail==null;
            clip.graphics.clear();
            clip.graphics.beginFill(0,0);
            var height:Int=r.height;

            clip.graphics.drawRect(0,0,rowWidth,height+1);
            clip.graphics.endFill();
            if(r.toggle==true)toggleButton(i,clip,r);
            if(r.detail!=null){
                detailBackground(clip,r);
            }
            if(r.reason!=null || (r.detail!=null && r.detail.hints!=null)){
                taskHints[i]=r.reason!=null ? [r.reason] : r.detail.hints;
                clip.addEventListener(MouseEvent.MOUSE_MOVE,taskMove);
            }
            if(r.reserve==true){
                clip.graphics.beginFill(0x999999,0.12);
                clip.graphics.drawRect(0,0,rowWidth,height);
                clip.graphics.endFill();
            }
            if(directory && clip.name.indexOf("set:")==0){
                var g=clip.graphics;
                if(r.hint!=null){
                    g.beginFill(0x958358,0.12);
                    g.drawRect(0,0,rowWidth,height);
                    g.endFill();
                    g.beginFill(0xd1bb89,0.22);
                    if(height>20)g.drawRect(173,3,1,height-6);
                    g.endFill();
                }
                chevron(g,10,10,r.opened,0xa6a18b);
            }
            if(r.chosen){
                clip.graphics.beginFill(0xd7b476);
                clip.graphics.drawRect(0,3,2,height-6);
                clip.graphics.endFill();
            }
            if(clip.name.indexOf("v:")==0){
                var g=clip.graphics;
                chevron(g,9,12,r.marked,r.marked ? 0xf1c879 : 0xaaa590);
            }
            var bars:Array<Dynamic>=r.bars;
            var barX:Float=r.signal!=0 ? columns.widths[0]+3 : 7;
            if(bars!=null)for(j in 0...bars.length){
                var percent:Int=bars[j];
                var span:Float=r.signal!=0 ? columns.widths[j+1] : rowWidth/bars.length;
                var x=barX;
                barX+=span;
                if(percent<0 || (r.signal!=0 && !columns.bars[j]))continue;
                var width=span-(r.signal!=0 ? 6 : 14);
                if(r.detail!=null){
                    var g=clip.graphics;
                    var mark=x+span-134;
                    if(percent>=100){
                        g.beginFill(0x93c681);
                        g.moveTo(mark,8);g.lineTo(mark+3,11);g.lineTo(mark+9,5);
                        g.lineTo(mark+8,4);g.lineTo(mark+3,9);g.lineTo(mark+1,7);
                        g.endFill();
                    }
                    if(r.detail.repeats[j]){
                        // Closed shapes keep Scaleform from joining open strokes.
                        var a=mark+15;
                        g.beginFill(0xcab98d);
                        for(d in [-1,1]){
                            g.moveTo(a-5*d,9-d);
                            g.curveTo(a-4*d,9-6*d,a+2*d,9-5*d);
                            g.lineTo(a+2*d,9-7*d);g.lineTo(a+5*d,9-4*d);
                            g.lineTo(a+2*d,9-d);g.lineTo(a+2*d,9-3*d);
                            g.curveTo(a-3*d,9-4*d,a-5*d,9-d);
                        }
                        g.endFill();
                    }
                }
                clip.graphics.beginFill(columns.colors.track);
                clip.graphics.drawRect(x,17,width,2);
                clip.graphics.endFill();
                if(percent>0){
                    if(r.detail!=null){
                        var matrix=new flash.geom.Matrix();
                        matrix.createGradientBox(width,2,0,x,17);
                        var colors:Array<UInt>=percent>=100 ? [0x668d62,0xa7cd8b] : [0xb98948,0xf2cf87];
                        clip.graphics.beginGradientFill(flash.display.GradientType.LINEAR,colors,[1,1],[0,255],matrix);
                    }else clip.graphics.beginFill(percent>=100 ? columns.colors.barComplete : columns.colors.bar);
                    clip.graphics.drawRect(x,17,Math.max(1,Math.round(width*percent/100)),2);
                    clip.graphics.endFill();
                }
            }
            try {
                var truncated=RosterCells.layout(clip,r,directory ? columns.auto : null);
                rowHints[i]=r.hint!=null ? r.hint : truncated;
            } catch(_:Dynamic){
                // Keep the row clickable even when GFx cannot render an inline asset.
                rowHints[i]="";
                for(j in 1...clip.numChildren)clip.getChildAt(j).visible=false;
                var text:TextField=clip.numChildren>1 ? cast clip.getChildAt(1) : RosterCells.field(clip,22,0,rowWidth-24,14);
                text.visible=true;
                text.alpha=1;
                text.x=22;
                text.y=0;
                text.width=rowWidth-24;
                text.height=height+4;
                var labels:Array<String>=[];
                for(j in 0...r.cells.length){
                    var cell:String=r.cells[j];
                    if(cell!=null && cell!="" && cell.indexOf("<img")<0)labels.push(cell);
                }
                text.htmlText=labels.join("   ");
                continue;
            }
            if(r.own==true && r.left>=0 && r.left+1<clip.numChildren){
                ownName=cast clip.getChildAt(r.left+1);
                paintName(null);
                fire.addEventListener(flash.events.TimerEvent.TIMER,paintName);
                fire.start();
            }
        }
        var oldHeight=bodyHeight;
        bodyHeight=PanelPlacement.contentHeight(paged,top);
        drawScroll(start,bodyHeight-start-6,data.totalHeight);
        if(!placed || (menuOwner==null && bodyHeight!=panelHeight))resizePanel(bodyHeight);
        // Keep the actual row under the mouse alive while previews arrive.
        if(menuOwner!=null){
            var options=optionsFor(menuOwner.name);
            if(!menuOwner.visible || !menuOwner.mouseEnabled || options==null) dismiss();
            else {
                var changed=oldHeight!=bodyHeight || previous==null || previous.length!=options.length;
                if(!changed) for(i in 0...options.length){
                    if(previous[i].key!=options[i].key || previous[i].text!=options[i].text ||
                       previous[i].selected!=options[i].selected){changed=true;break;}
                }
                if(changed) showMenu(menuOwner,options);
            }
        }
        if(directory) sortHeaders(data);
        collapse.visible=data.collapse==true;
        if(collapse.visible){
            collapse.x=SIDE_PAD+rowWidth-TASK_TOGGLE;
            collapse.y=directory ? 6 : 8;
            pane.setChildIndex(collapse,pane.numChildren-1);
        }
        if(!placed) place(data);
        report();
    }
}
