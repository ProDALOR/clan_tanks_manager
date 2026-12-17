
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
    private var rowWidth:Int=408;
    private var wide:Bool=false;
    private static inline var HOVER_ALPHA=0.36;
    private static inline var SELECTED_ALPHA=0.21;
    private var rail=new Sprite();
    private var thumb=new Sprite();
    private var limit=0;
    private var offset=0;
    private var travel=0.0;
    private var grab=0.0;
    private var rows:Array<Dynamic>;
    private var hoverKey="";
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
        resizePanel(400);
        buttons = [];
        list = [];
        button(6,5,97,"level");
        button(108,5,93,"type");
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
            row.addEventListener(MouseEvent.MOUSE_MOVE,hoverCell);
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
        matrix.createGradientBox(408,20,Math.PI/2);
        bg.graphics.beginGradientFill(flash.display.GradientType.LINEAR,
            [0x423e32,0x2b2a25,0x36342b],[1,1,1],[0,105,255],matrix);
        bg.graphics.drawRoundRect(0,0,408,20,3);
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

    private function button(x:Int,y:Int,w:Int,key:String):Sprite {
        var slot = new Sprite();
        slot.x=x; slot.y=y; slot.name=key; slot.buttonMode=true;
        pane.addChild(slot);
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
        if(buttons.length<3 || key=="nation") {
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
        pane.setChildIndex(menu,pane.numChildren-1);
        // Fit all nations (including All and Other) in the same 400px body.
        var step=Std.int(Math.min(26,Math.floor(360/options.length)));
        var h=Std.int(Math.max(bodyHeight,40+options.length*step));
        if(h>bodyHeight) resizePanel(h);
        menu.graphics.beginFill(0,0.28);
        menu.graphics.drawRect(0,34,rowWidth+24,h-34);
        menu.graphics.endFill();
        var shade=new Sprite();
        shade.graphics.beginFill(0,0);
        shade.graphics.drawRect(0,34,rowWidth+24,h-34);
        shade.graphics.endFill();
        shade.addEventListener(MouseEvent.CLICK,function(_){dismiss();});
        menu.addChild(shade);
        var w=slot.name=="level"?110:(slot.name=="nation"?228:172);
        var menuX=Math.max(6,Math.min(slot.x,rowWidth+6-w));
        menu.graphics.beginFill(0x191811,1);
        menu.graphics.drawRect(menuX,34,w,options.length*step+4);
        menu.graphics.endFill();
        for(i in 0...options.length) {
            var item=options[i];
            var row=new Sprite();
            row.buttonMode=true;
            row.mouseChildren=false;
            row.name=item.key;
            row.x=menuX; row.y=36+i*step;
            row.graphics.beginFill(item.selected?0x624625:0x28251e);
            row.graphics.drawRect(0,0,w,step);
            row.graphics.endFill();
            var pad=6;
            if(slot.name=="nation"){
                field(row,4,Std.int((step-16)/2)-2,32,12).htmlText=item.icon;
                pad=38;
            }
            var caption=field(row,pad,1,w-pad-3,14);
            caption.text=item.text;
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
        var key=slot.name;
        if(choices!=null && (key=="level" || key=="nation" || key=="ready")){
            if(menuOwner==slot) dismiss();
            else showMenu(slot,optionsFor(key));
            return;
        }
        dismiss();
        if(key.indexOf("p:")==0 && slot.mouseX>=rowWidth-54) key="tasks:"+key.substr(2);
        if(key.indexOf("p:")==0) report();
        if(key!="") send("click",key);
    }
    private function isTank(key:String):Bool {
        return key.indexOf("v:")==0 || key.indexOf("kit:")==0;
    }

    // Scaleform lacks the global isNaN used by Haxe's Std.parseInt.
    // sizePattern only passes one to three decimal digits.
    private static function pixels(digits:String):Int {
        var value=0;
        for (i in 0...digits.length) value=value*10+digits.charCodeAt(i)-48;
        return value;
    }

    // Keep images out of the text baseline. Reuse the fields when scrolling.
    private function layout(clip:Sprite,r:Dynamic):Void {
        var x=0;
        var count:Int=r.cells.length;
        for (i in 0...count) {
            var f:TextField=i+1<clip.numChildren ? cast clip.getChildAt(i+1) : field(clip,0,0,32,14);
            var width:Int=r.widths[i];
            var html:String=r.cells[i];
            var image=html.indexOf("<img")==0;
            // The field is reused for other rows when scrolling.
            f.alpha=image && r.signal!=0 && i==r.left+1 ? 0.55 : 1;
            f.visible=html!="";
            if(!f.visible){
                x+=width;
                continue;
            }
            f.width=width;
            f.height=r.height+2;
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
            var indent=i==r.left ? 2 : 0;
            if(!image && w>width-indent-4 && f.length>1){
                var original=f.text;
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
            var center:Float=r.height*0.5;
            if(image){
                f.width=w+6;
                f.height=h+6;
                f.x=x+(width-w)*0.5-2;
                f.y=center-h*0.5-2;
            } else {
                var shift=i==r.left ? indent : Math.max(0,(width-w-4)*0.5);
                f.x=x+shift;
                f.width=width-shift;
                // FieldFont has extra space above its visible glyphs. Do
                // not clamp a negative gutter to zero on compact rows.
                if(r.bars.length>0 && !(r.signal!=0 && i==r.left)) center-=1;
                f.y=center-h*0.5-2;
                f.height=h+5;
            }
            x+=width;
        }
        for(i in (count+1)...clip.numChildren) clip.getChildAt(i).visible=false;
    }

    private function entered(e:MouseEvent):Void {
        var row:Sprite=cast e.currentTarget;
        if(row.name=="") return;
        if(list.indexOf(row)>=0) row.getChildAt(0).alpha=HOVER_ALPHA;
        else row.transform.colorTransform=new flash.geom.ColorTransform(1,1,1,1,25,20,10);
        hoverCell(e);
    }
    private function left(e:MouseEvent):Void {
        var row:Sprite=cast e.currentTarget;
        if(list.indexOf(row)>=0){
            var bg=row.getChildAt(0);
            bg.alpha=bg.name=="selected" ? SELECTED_ALPHA : 0;
        } else row.transform.colorTransform=new flash.geom.ColorTransform();
        if(isTank(row.name)){hoverKey="";send("leave",row.name);}
    }
    private function wheel(e:MouseEvent):Void {
        e.stopPropagation();
        if(menu.numChildren>0){dismiss();return;}
        if(!paged) return;
        hoverKey="";
        send("click",e.delta>0?"up":"down");
    }

    // Use the native face bounds, excluding text gutters and arrow overlays.
    private function centerButton(slot:Sprite,axis:Float):Float {
        var face=slot.getChildAt(0).getBounds(slot);
        var middle=face.y+face.height/2;
        slot.y=axis-middle;
        return middle;
    }

    private function hoverCell(e:MouseEvent):Void {
        var row:Sprite=cast e.currentTarget;
        if(!isTank(row.name) || rows==null)return;
        var index=list.indexOf(row);
        if(index<0 || index>=rows.length)return;
        var data=rows[index];
        var key=row.name;
        var x=row.mouseX;
        for(i in 0...data.widths.length){
            x-=data.widths[i];
            if(x<0){
                if(untyped data.tips[""+i]!=null)key+="|"+i;
                break;
            }
        }
        if(key!=hoverKey){
            hoverKey=key;
            send("enter",key);
        }
    }

    private function drawScroll(y:Int,height:Int,visible:Int):Void {
        rail.visible=limit>0;
        if(!rail.visible)return;
        rail.x=rowWidth+8;
        rail.y=y;
        rail.graphics.clear();
        rail.graphics.beginFill(0x040403,0.65);
        rail.graphics.drawRect(0,0,11,height);
        rail.graphics.endFill();
        var size=Math.max(24,Math.round(height*visible/(visible+limit)));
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
        e.stopPropagation();
        grab=e.target==thumb ? thumb.mouseY : thumb.height/2;
        stage.addEventListener(MouseEvent.MOUSE_MOVE,dragScroll);
        stage.addEventListener(MouseEvent.MOUSE_UP,endScroll);
        dragScroll(e);
    }
    private function dragScroll(e:MouseEvent):Void {
        if(limit<=0 || travel<=0)return;
        var next=Math.round(Math.max(0,Math.min(1,(rail.mouseY-grab)/travel))*limit);
        if(next!=offset)send("scroll",""+next);
    }
    private function endScroll(e:MouseEvent):Void {
        if(stage==null)return;
        stage.removeEventListener(MouseEvent.MOUSE_MOVE,dragScroll);
        stage.removeEventListener(MouseEvent.MOUSE_UP,endScroll);
    }

    private function classButtons(options:Array<Dynamic>,start:Int):Void {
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
        if(wide && data.position.length==2){
            window.x=data.position[0];
            window.y=data.position[1];
            keepOnScreen();
        }
        var host=stage;
        host.addEventListener(flash.events.Event.RESIZE,keepOnScreen);
        host.addEventListener(MouseEvent.MOUSE_UP,report);
        addEventListener(flash.events.Event.REMOVED_FROM_STAGE,function(_){
            host.removeEventListener(flash.events.Event.RESIZE,keepOnScreen);
            host.removeEventListener(MouseEvent.MOUSE_UP,report);
            host.removeEventListener(MouseEvent.MOUSE_MOVE,dragScroll);
            host.removeEventListener(MouseEvent.MOUSE_UP,endScroll);
        });
    }

    public function as_setPanel(data:Dynamic):Void {
        if(window!=null) window.title=data.title;
        rows=data.rows;
        var previous=menuOwner==null ? null : optionsFor(menuOwner.name);
        choices=data.choices;
        wide=data.directory==true;
        rowWidth=wide ? 516 : 408;
        limit=data.limit;
        if(offset!=data.offset)hoverKey="";
        offset=data.offset;
        paged=limit>0;
        marker.graphics.clear();
        for(i in 0...buttons.length){
            buttons[i].visible=!wide;
            if(!wide)label(buttons[i],data.labels[i]);
        }
        if(!wide){
            var levels:Array<Dynamic>=choices.level;
            var nations:Array<Dynamic>=choices.nation;
            var kinds:Array<Dynamic>=choices.type;
            nation.visible=nations!=null && nations.length>1;
            buttons[1].visible=false;
            buttons[3].visible=data.reset;
            var count=kinds==null ? 0 : kinds.length;
            var classWidth=count>0 ? 31*count-2 : 0;
            var width=55+3+90+(nation.visible ? 41+3 : 0)
                +(count>0 ? classWidth+3 : 0)+3+57; // Reserve the reset slot even while hidden.
            var x=Math.round((rowWidth+12-width)/2);
            filterButton(buttons[0],x,55,97,levels!=null && levels.length>2);
            x+=58;
            if(nation.visible){
                for(option in nations) if(option.selected) flag.htmlText=option.icon;
                filterButton(nation,x,41,50,nations.length>2);
                flag.x=nations.length>2 ? 0 : 6;
                x+=44;
            }
            classButtons(kinds,x);
            if(count>0) x+=classWidth+3;
            filterButton(buttons[2],x,90,114,choices.ready!=null);
            buttons[3].x=x+93;
            buttons[3].getChildAt(0).width=57;
            centerButton(buttons[3],19);
        }
        var top=wide ? 6 : 38;
        for (i in 0...list.length) {
            var clip=list[i];
            var r:Dynamic=data.rows[i];
            clip.visible = r!=null;
            if (r==null) continue;
            clip.y=top;
            top+=r.height+1;
            if(r.dirty==false)continue;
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
            if(wide && clip.name.indexOf("set:")==0){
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
            if(height==38 && r.cells.length>1){
                clip.graphics.beginFill(0x736144,0.75);
                clip.graphics.drawRect(176,5,1,28);
                clip.graphics.drawRect(303,5,1,28);
                clip.graphics.endFill();
            }
            var bars:Array<Dynamic>=r.bars;
            for(j in 0...bars.length){
                var percent:Int=bars[j];
                var span=r.signal!=0 ? (wide ? 72 : 54) : rowWidth/bars.length;
                var x=j*span+(r.signal!=0 ? (wide ? 177 : 141) : 7);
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
        bodyHeight=data.paired || paged ? 432 : top+6;
        drawScroll(wide?6:38,bodyHeight-(wide?12:44),rows.length);
        if(bodyHeight!=panelHeight || !placed)resizePanel(bodyHeight);
        // Keep the actual row under the mouse alive while previews arrive.
        if(menuOwner!=null){
            var options=optionsFor(menuOwner.name);
            if(!menuOwner.visible || !menuOwner.mouseEnabled || options==null) dismiss();
            else {
                var changed=previous==null || previous.length!=options.length;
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
