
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
    private inline function frameWidth():Int return rowWidth+32;
    private static inline var FRAME_PAD=4;
    private inline function windowWidth():Int return frameWidth()+20;
    private static inline var CHROME=42+2*FRAME_PAD;
    private var panelHeight:Int=0;
    private var bodyHeight:Int = 400;
    private var marker:Sprite;
    private var paged:Bool = false;
    private var sizePattern = ~/width="([0-9]{1,3})" height="([0-9]{1,3})"/;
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
            row.x = 6;
            row.y = 38 + i*21;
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
        flag=field(nation,4,2,32,12);
        marker=new Sprite();
        marker.mouseEnabled=false;
        pane.addChild(marker);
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

    private function field(parent:Sprite,x:Int,y:Int,w:Int,size:Int):TextField {
        var f = new TextField();
        f.mouseEnabled = f.selectable = false;
        f.embedFonts = true;
        f.defaultTextFormat = new TextFormat("$FieldFont",size,0xeee9d9);
        f.x=x; f.y=y; f.width=w; f.height=27;
        parent.addChild(f);
        return f;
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
                var text=field(slot,4,0,w-20,13);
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
            field(slot,3,1,w-5,13);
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
        pane.x=pane.y=FRAME_PAD;
        pane.scrollRect=new flash.geom.Rectangle(0,0,rowWidth+24,h);
        pane.graphics.clear();
        // The native window supplies the texture. Transparent fills preserve
        // wheel and row hit targets, including the space between cells.
        pane.graphics.beginFill(0,0);
        pane.graphics.drawRect(0,0,rowWidth+24,h);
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
        menu.graphics.drawRect(0,34,rowWidth+24,h-34);
        menu.graphics.endFill();
        var shade=new Sprite();
        shade.graphics.beginFill(0,0);
        shade.graphics.drawRect(0,34,rowWidth+24,h-34);
        shade.graphics.endFill();
        shade.addEventListener(MouseEvent.CLICK,function(_){dismiss();});
        menu.addChild(shade);
        var w=slot.name=="nation" ? 166 : Std.int(slot.getChildAt(0).width);
        var menuX=Math.max(6,Math.min(slot.x,rowWidth+6-w));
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
                field(row,4,Std.int((step-16)/2)-2,32,12).htmlText=item.icon;
                pad=36;
            }
            var caption=field(row,pad,1,w-pad-6,13);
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
        if(key.indexOf("p:")==0 && slot.mouseX>=174) key="tasks:"+key.substr(2);
        if(key.indexOf("p:")==0) report();
        if(key!="") send("click",key);
    }
    // Scaleform lacks the global isNaN used by Haxe's Std.parseInt.
    // sizePattern only passes one to three decimal digits.
    private static function pixels(digits:String):Int {
        var value=0;
        for (i in 0...digits.length) value=value*10+digits.charCodeAt(i)-48;
        return value;
    }

    // Keep images out of the text baseline. Reuse the fields when scrolling.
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

    private function layout(clip:Sprite,r:Dynamic):Void {
        var x=0;
        var count:Int=r.cells.length;
        for (i in 0...count) {
            var f:TextField=i+1<clip.numChildren ? cast clip.getChildAt(i+1) : field(clip,0,0,32,14);
            var box:Array<Dynamic>=r.rects[i];
            if(box!=null) x=box[0];
            var width:Int=box!=null ? box[2] : r.widths[i];
            var alignLeft=box==null && i==r.left;
            var html:String=r.cells[i];
            var image=html.indexOf("<img")==0;
            // The field is reused for other rows when scrolling.
            f.alpha=image && r.signal!=0 && i==r.left+1 ? 0.55 : 1;
            if(box!=null && box[1]>=42 && box[0]==2){
                var roleIndex=Std.int((box[1]-42)/20);
                f.alpha=r.training[roleIndex]==-2 ? 0.28 : 0.76;
            }
            f.visible=html!="";
            if(!f.visible){
                x+=width;
                continue;
            }
            f.width=width;
            f.height=box==null ? r.height+2 : box[3]+6;
            if(image) f.text="";
            f.htmlText=html;
            // Each image has a dedicated field, including the 2px Flash gutter.
            var w:Float=f.textWidth;
            var h:Float=f.textHeight;
            if(image) {
                if(sizePattern.match(html)){
                    w=pixels(sizePattern.matched(1));
                    h=pixels(sizePattern.matched(2));
                }
            }
            var indent=alignLeft ? 2 : 0;
            if(!image && w>width-indent-4 && f.length>1){
                var original=f.text;
                if(clip.name.indexOf("set:")==0) captions.set(clip,original);
                var format=f.getTextFormat();
                var len=Std.int(Math.max(1,Math.floor(original.length*(width-indent-4)/w)));
                do {
                    f.text=original.substr(0,--len)+"…";
                    f.setTextFormat(format);
                    w=f.textWidth;
                } while(len>0 && w>width-indent-4);
            }
            // Center on the painted row, not the extra 1px between rows.
            // Flash adds a 2px gutter on each side, even to inline images.
            var center:Float=box==null ? r.height*0.5 : box[1]+box[3]*0.5;
            if(image){
                f.width=w+6;
                f.height=h+6;
                f.x=x+(width-w)*0.5-2;
                f.y=center-h*0.5-2;
            } else {
                var shift=alignLeft ? indent : Math.max(0,(width-w-4)*0.5);
                f.x=x+shift;
                f.width=width-shift;
                // FieldFont has extra space above its visible glyphs. Do
                // not clamp a negative gutter to zero on compact rows.
                if(r.bars.length>0 && !(r.signal!=0 && i==r.left)) center-=1;
                f.y=center-h*0.5-2;
                f.height=h+5;
                if(alignLeft && r.own==true){
                    ownName=f;
                    paintName(null);
                    fire.addEventListener(flash.events.TimerEvent.TIMER,paintName);
                    fire.start();
                }
            }
            x+=width;
        }
        for(i in (count+1)...clip.numChildren) clip.getChildAt(i).visible=false;
    }

    // Local, non-interactive hints never open the lobby tooltip layer.
    private var hint:TextField;
    private var captions:Map<Sprite,String> = new Map();
    private function hideHint():Void {
        if(hint!=null)hint.visible=false;
    }
    private function showHint(row:Sprite):Void {
        var text=captions.get(row);
        if(text==null || text=="")return;
        if(hint==null){
            hint=field(pane,0,0,rowWidth,13);
            hint.background=true;
            hint.backgroundColor=0x14130f;
            hint.border=true;
            hint.borderColor=0x655d48;
            hint.multiline=hint.wordWrap=true;
        }
        hint.width=rowWidth;
        hint.text=text;
        hint.width=Math.min(rowWidth,hint.textWidth+12);
        hint.height=hint.textHeight+6;
        hint.x=Math.min(row.x,rowWidth+6-hint.width);
        hint.y=row.y+22+hint.height<bodyHeight ? row.y+22 : row.y-hint.height-1;
        hint.visible=true;
    }
    private function entered(e:MouseEvent):Void {
        showHint(cast e.currentTarget);
        var row:Sprite=cast e.currentTarget;
        if(row.name=="") return;
        if(list.indexOf(row)>=0) row.getChildAt(0).alpha=row.name.indexOf("kit:")==0 ? 0 : HOVER_ALPHA;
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
        rail.x=rowWidth+8;
        rail.y=y;
        rail.graphics.clear();
        rail.graphics.beginFill(0x040403,0.65);
        rail.graphics.drawRect(0,0,11,height);
        rail.graphics.endFill();
        var size=Math.max(24,Math.min(height-1,Math.round(height*height/totalHeight)));
        travel=height-size;
        thumb.y=Math.round(travel*offset/limit);
        var g=thumb.graphics;
        g.clear();
        g.lineStyle(1,0x726952);
        g.beginFill(0x363329);
        g.drawRect(1,0,9,size-1);
        g.endFill();
        g.lineStyle(1,0xada58a);
        for(i in -1...2){
            var mid=Math.round(size/2)+i*3;
            g.moveTo(3,mid);g.lineTo(8,mid);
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
                field(item,-1,2,32,12).htmlText=option.icon;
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
            var middle=centerButton(item,19);
            item.getChildAt(1).y=middle-17/2-2;
            item.mouseEnabled=item.mouseChildren=item.buttonMode=option.available;
            item.alpha=option.available ? 1 : 0.35;
            if(option.selected){
                marker.graphics.beginFill(0xffaa50);
                marker.graphics.drawRect(item.x+2,31,25,2);
                marker.graphics.endFill();
            }
        }
    }

    private function filterButton(slot:Sprite,x:Int,w:Int,original:Int,enabled:Bool):Void {
        slot.x=x;
        slot.getChildAt(0).width=w;
        var middle=centerButton(slot,19);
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
        var pos=PanelPlacement.choose(stage.stageWidth,stage.stageHeight,windowWidth(),
            panelHeight+CHROME,data.anchor,data.rowOffset,data.occupied);
        window.x=pos.x;
        window.y=pos.y;
        if(directory && data.position.length==2){
            window.x=data.position[0];
            window.y=data.position[1];
            keepOnScreen();
        }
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

    private var headers:Array<Sprite> = [];
    // Reuse the game's normal sorting artwork without attaching its list controller.
    private function sortHeaders(data:Dynamic):Void {
        var x=6;
        for(i in 0...6){
            var w=i==0 ? 174 : i==5 ? 54 : 72;
            if(headers.length<=i){
                var slot=new Sprite();
                slot.x=x;
                slot.y=6;
                slot.name="sort:"+i;
                slot.mouseChildren=false;
                slot.addEventListener(MouseEvent.CLICK,clicked);
                slot.addEventListener(MouseEvent.ROLL_OVER,function(e){e.currentTarget.alpha=1;showHint(cast e.currentTarget);});
                slot.addEventListener(MouseEvent.ROLL_OUT,function(e){e.currentTarget.alpha=0.85;hideHint();});
                slot.alpha=0.85;
                slot.graphics.beginFill(0x302d22,0.65);
                slot.graphics.drawRect(0,0,w-1,20);
                slot.graphics.endFill();
                nativeFace(slot,"guiControlsLobby_fla.normalSortBtnBg_53",w-1,20);
                field(slot,0,0,w,12).name="caption";
                slot.addChild(new Sprite()).name="arrow";
                headers.push(slot);
                pane.addChild(slot);
            }
            var h=headers[i];
            var active=data.sortColumn==i;
            var caption:TextField=cast h.getChildByName("caption");
            var title:String=data.labels[i];
            h.visible=title!="" || active;
            h.mouseEnabled=h.buttonMode=h.visible;
            captions.set(h,title);
            caption.textColor=active ? 0xffc167 : 0xddd8c6;
            caption.text=title;
            caption.height=20;
            var available=w-(active ? 18 : 6);
            var n=title.length;
            while(caption.textWidth>available && n>1)caption.text=title.substr(0,--n)+"…";
            caption.width=available+4;
            caption.x=Math.round((available-caption.textWidth)/2);
            caption.y=Math.round((16-caption.textHeight)/2);
            var g=cast(h.getChildByName("arrow"),Sprite).graphics;
            g.clear();
            if(active){
                var dy=data.descending ? 2 : -2;
                g.beginFill(0xffbf62);
                g.moveTo(w-15,10-dy);
                g.lineTo(w-7,10-dy);
                g.lineTo(w-11,10+dy);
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
            var x=Math.round((rowWidth+12-width)/2);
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
            filterButton(buttons[1],x,116,114,choices.ready!=null);
            buttons[2].x=x+119;
            buttons[2].getChildAt(0).width=57;
            centerButton(buttons[2],19);
        }
        if(directory) sortHeaders(data);
        var start=directory ? 27 : 38;
        var top=start;
        for (i in 0...list.length) {
            var clip=list[i];
            var r:Dynamic=data.rows[i];
            if(ownName!=null && ownName.parent==clip && (r==null || r.dirty!=false))stopFire();
            clip.visible = r!=null;
            if (r==null) continue;
            clip.y=top;
            top+=r.height+1;
            if(r.dirty==false)continue;
            captions.remove(clip);
            var bg=clip.getChildAt(0);
            var active=r.marked ? "selected" : "normal";
            if(clip.name!=r.key || bg.name!=active) bg.alpha=r.marked ? SELECTED_ALPHA : 0;
            bg.name=active;
            bg.width=rowWidth;
            bg.height=r.height;
            clip.name=r.key;
            clip.buttonMode=r.key!="";
            clip.graphics.clear();
            clip.graphics.beginFill(0,0);
            var height:Int=r.height;

            clip.graphics.drawRect(0,0,rowWidth,height+1);
            clip.graphics.endFill();
            if(r.reserve==true){
                clip.graphics.beginFill(0x999999,0.12);
                clip.graphics.drawRect(0,0,rowWidth,height);
                clip.graphics.endFill();
            }
            if(directory && clip.name.indexOf("set:")==0){
                var g=clip.graphics;
                g.lineStyle(1.5,0xa6a18b,0.86);
                if(r.opened){
                    g.moveTo(6,8); g.lineTo(10,12); g.lineTo(14,8);
                } else {
                    g.moveTo(8,6); g.lineTo(12,10); g.lineTo(8,14);
                }
                g.lineStyle();
            }
            if(r.chosen){
                clip.graphics.beginFill(0xd7b476);
                clip.graphics.drawRect(0,3,2,height-6);
                clip.graphics.endFill();
            }
            if(r.meter>=0){
                clip.graphics.beginFill(0x403e34);
                clip.graphics.drawRect(rowWidth-50,17,44,3);
                clip.graphics.endFill();
                clip.graphics.beginFill(r.meter>=100 ? 0x89b57d : 0xd7b476);
                clip.graphics.drawRect(rowWidth-50,17,44*r.meter/100,3);
                clip.graphics.endFill();
            }
            if(r.slots.length>0){
                var g=clip.graphics;
                g.beginFill(0x0d0d09,0.6);
                g.drawRect(0,0,rowWidth,height);
                g.endFill();
                for(j in 0...r.slots.length){
                    var slot:Array<Dynamic>=r.slots[j];
                    var sx:Int=slot[0];
                    var sw:Int=slot[1];
                    g.beginFill(0x534d3e,0.48);
                    g.drawRoundRect(sx+1,2,sw-2,38,4);
                    g.endFill();
                    g.beginFill(0x212019,1);
                    g.drawRoundRect(sx+2,3,sw-4,36,3);
                    g.endFill();
                }
                for(j in 0...r.training.length){
                    var progress:Int=r.training[j];
                    var y=42+j*20;
                    g.beginFill(0xa29470,0.09);
                    g.drawRect(5,y,rowWidth-10,1);
                    g.drawRect(44,y+3,1,14);
                    g.endFill();
                    if(progress>=0){
                        g.beginFill(0x403e34);
                        g.drawRect(400,y+9,64,3);
                        g.endFill();
                        g.beginFill(progress==100 ? 0x87b580 : 0xd7ae6a);
                        g.drawRect(400,y+9,64*progress/100,3);
                        g.endFill();
                    }
                }
            }
            if(clip.name.indexOf("v:")==0){
                var g=clip.graphics;
                g.lineStyle(1.3,r.marked ? 0xf1c879 : 0xaaa590,0.9);
                if(r.marked){
                    g.moveTo(5,10);g.lineTo(9,14);g.lineTo(13,10);
                }else{
                    g.moveTo(7,8);g.lineTo(11,12);g.lineTo(7,16);
                }
                g.lineStyle();
            }
            var bars:Array<Dynamic>=r.bars;
            for(j in 0...bars.length){
                var percent:Int=bars[j];
                var span=r.signal!=0 ? 72 : rowWidth/bars.length;
                var x=j*span+(r.signal!=0 ? 177 : 7);
                var width=span-(r.signal!=0 ? 6 : 14);
                clip.graphics.beginFill(percent<0 ? 0x333434 : 0x403e34);
                clip.graphics.drawRect(x,17,width,2);
                clip.graphics.endFill();
                if(percent>0){
                    clip.graphics.beginFill(percent>=100 ? 0x89b57d : 0xd7b476);
                    clip.graphics.drawRect(x,17,Math.max(1,Math.round(width*percent/100)),2);
                    clip.graphics.endFill();
                }
            }
            layout(clip,r);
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
        if(!placed) place(data);
        report();
    }
}
