
import flash.display.Sprite;
import flash.events.MouseEvent;
import flash.text.TextField;
import flash.text.TextFormat;


// The game supplies the window, font library, buttons and img:// resolver.
// Only fifteen row clips are alive regardless of the size of the garage.
@:keep
class CtmRoster extends AbstractWindowView {
    public var ctmAction:haxe.Constraints.Function;
    private var pane:Sprite;
    private var list:Array<Sprite>;
    private var buttons:Array<Sprite>;
    private var nation:Sprite;
    private var classes:Array<Sprite> = [];
    private var flag:TextField;
    private var info:TextField;
    private var menu:Sprite;
    private var choices:Dynamic;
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
        for (i in 0...15) {
            var row = new Sprite();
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
        button(6,365,45,"prev");
        button(369,365,45,"next");
        nation=button(83,5,50,"nation");
        buttons.pop();
        nation.visible=false;
        flag=field(nation,4,2,32,12);
        info = field(pane,54,367,313,13);
        info.defaultTextFormat = new TextFormat("$TextFont",13,0xbab59f,null,null,null,null,null,flash.text.TextFormatAlign.CENTER);
        marker=new Sprite();
        marker.mouseEnabled=false;
        pane.addChild(marker);
        menu=new Sprite();
        pane.addChild(menu);
        pane.addEventListener(MouseEvent.MOUSE_WHEEL,wheel);
    }

    private function field(parent:Sprite,x:Int,y:Int,w:Int,size:Int):TextField {
        var f = new TextField();
        f.mouseEnabled = f.selectable = false;
        f.embedFonts = true;
        f.defaultTextFormat = new TextFormat("$TextFont",size,0xeee9d9);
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
        pane.graphics.clear();
        pane.graphics.beginFill(0x12110d,0.94);
        pane.graphics.drawRect(0,0,420,h);
        pane.graphics.endFill();
        setSize(420,h);
    }

    private function dismiss():Void {
        if(menu.numChildren>0) resizePanel(bodyHeight);
        while(menu.numChildren>0) menu.removeChildAt(0);
        menu.graphics.clear();
    }

    private function showMenu(slot:Sprite, options:Array<Dynamic>):Void {
        dismiss();
        if(options==null || options.length<2) return;
        var h=Std.int(Math.max(bodyHeight,40+options.length*26));
        if(h>bodyHeight) resizePanel(h);
        menu.graphics.beginFill(0,0.28);
        menu.graphics.drawRect(0,0,420,h);
        menu.graphics.endFill();
        var shade=new Sprite();
        shade.graphics.beginFill(0,0);
        shade.graphics.drawRect(0,0,420,h);
        shade.graphics.endFill();
        shade.addEventListener(MouseEvent.CLICK,function(_){dismiss();});
        menu.addChild(shade);
        var w=slot.name=="level"?110:(slot.name=="nation"?228:172);
        var menuX=Math.min(slot.x,414-w);
        menu.graphics.beginFill(0x191811,1);
        menu.graphics.drawRect(menuX,31,w,options.length*26+4);
        menu.graphics.endFill();
        for(i in 0...options.length) {
            var item=options[i];
            var row=new Sprite();
            row.buttonMode=true;
            row.mouseChildren=false;
            row.name=item.key;
            row.x=menuX; row.y=33+i*26;
            row.graphics.beginFill(item.selected?0x624625:0x28251e);
            row.graphics.drawRect(0,0,w,25);
            row.graphics.endFill();
            var pad=6;
            if(slot.name=="nation"){
                field(row,4,2,32,12).htmlText=item.icon;
                pad=38;
            }
            field(row,pad,1,w-pad-3,14).text=item.text;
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
            showMenu(slot,Reflect.field(choices,key));
            return;
        }
        dismiss();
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
            var f:TextField=i<clip.numChildren ? cast clip.getChildAt(i) : field(clip,0,0,32,14);
            var width:Int=r.widths[i];
            var html:String=r.cells[i];
            var image=html.indexOf("<img")==0;
            f.visible=html!="";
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
            f.x=i==r.left ? x+2 : x+Math.max(0,Math.round((width-w-4)/2));
            var innerHeight = r.bars.length>0 ? 16 : r.height;
            f.y=Math.max(0,Math.round((innerHeight-h-4)/2));
            x+=width;
        }
        for(i in count...clip.numChildren) clip.getChildAt(i).visible=false;
    }

    private function entered(e:MouseEvent):Void {
        var row:Sprite=cast e.currentTarget;
        if(row.name=="") return;
        row.transform.colorTransform=new flash.geom.ColorTransform(1,1,1,1,25,20,10);
        if(isTank(row.name)) send("enter",row.name);
    }
    private function left(e:MouseEvent):Void {
        var row:Sprite=cast e.currentTarget;
        row.transform.colorTransform=new flash.geom.ColorTransform();
        if(isTank(row.name)) send("leave",row.name);
    }
    private function wheel(e:MouseEvent):Void {
        e.stopPropagation();
        if(menu.numChildren>0){dismiss();return;}
        if(!paged) return;
        send("click",e.delta>0?"up":"down");
    }

    private function classButtons(options:Array<Dynamic>):Void {
        if(options==null) return;
        for(i in 0...options.length){
            var option=options[i];
            if(i==classes.length){
                var item=button(108+i*31,5,29,option.key);
                buttons.pop();
                label(item,"");
                field(item,-1,2,32,12).htmlText=option.icon;
                pane.setChildIndex(item,pane.getChildIndex(menu));
                classes.push(item);
            }
            var item=classes[i];
            item.mouseEnabled=item.mouseChildren=item.buttonMode=option.available;
            item.alpha=option.available ? 1 : 0.35;
            if(option.selected){
                marker.graphics.beginFill(0xffaa50);
                marker.graphics.drawRect(item.x+2,29,25,2);
                marker.graphics.endFill();
            }
        }
    }

    private function filterButton(slot:Sprite,x:Int,w:Int,original:Int,enabled:Bool):Void {
        slot.x=x;
        slot.getChildAt(0).width=w;
        slot.getChildAt(1).x=w-original;
        slot.getChildAt(1).visible=enabled;
        slot.mouseEnabled=slot.mouseChildren=slot.buttonMode=enabled;
    }

    private var lastBounds:String="";
    private function report(?e:MouseEvent):Void {
        if(window==null) return;
        var bounds=Std.int(window.x)+","+Std.int(window.y)+","+(bodyHeight+42);
        if(lastBounds!=bounds){
            lastBounds=bounds;
            send("place",bounds);
        }
    }

    private function place(data:Dynamic):Void {
        if(window==null || stage==null) return;
        placed=true;
        var occupied:Array<Dynamic>=data.occupied;
        var h=data.slot==0 ? bodyHeight+42 : 440;
        var maxX=Std.int(Math.max(0,stage.stageWidth-440));
        var maxY=Std.int(Math.max(0,stage.stageHeight-h));
        var best:Float=1e12;
        var ys=[Std.int(Math.min(104,maxY)),0,maxY];
        for(other in occupied){
            var below=Std.int(other[1]+other[2]+6);
            if(below>=0 && below<=maxY) ys.push(below);
        }
        var x:Int=Std.int(Math.max(0,maxX-20));
        while(true){
            for(y in ys){
                var area:Float=0;
                for(other in occupied){
                    var dx=Math.max(0,440-Math.abs(x-other[0]));
                    var dy=Math.max(0,Math.min(y+h,other[1]+other[2])-Math.max(y,other[1]));
                    area+=dx*dy;
                }
                if(area<best){
                    best=area;
                    window.x=x;
                    window.y=y;
                }
            }
            if(x==0 || best==0) break;
            x=Std.int(Math.max(0,x-440));
        }
        if(best>0) window.y=(data.slot*36)%(maxY+1);
        var host=stage;
        host.addEventListener(MouseEvent.MOUSE_UP,report);
        addEventListener(flash.events.Event.REMOVED_FROM_STAGE,function(_){
            host.removeEventListener(MouseEvent.MOUSE_UP,report);
        });
    }

    public function as_setPanel(data:Dynamic):Void {
        if(window!=null) window.title=data.title;
        info.text=data.info;
        choices=data.choices;
        if(menu.numChildren>0) dismiss();
        var roster=data.slot==0;
        var tabs=!roster || (data.enabled[1] && data.enabled[2]) || (data.enabled[3] && (data.enabled[1] || data.enabled[2]));
        marker.graphics.clear();
        paged=data.info!="";
        info.visible=paged;
        for (i in 0...buttons.length) {
            var b=buttons[i];
            b.visible=i<4 ? tabs : paged;
            label(b,data.labels[i]);
            if(i>=4) continue;
            var enabled:Bool=roster ? data.enabled[i] : true;
            if(roster) b.name="group:"+i;
            if(i<3) b.getChildAt(1).visible=!roster;
            b.mouseEnabled=b.mouseChildren=b.buttonMode=enabled;
            b.alpha=enabled ? 1 : 0.38;
        }
        if(!roster){
            var levels:Array<Dynamic>=choices.level;
            var nations:Array<Dynamic>=choices.nation;
            var kinds:Array<Dynamic>=choices.type;
            filterButton(buttons[0],6,55,97,levels!=null && levels.length>2);
            nation.visible=nations!=null && nations.length>1;
            if(nation.visible){
                for(option in nations) if(option.selected) flag.htmlText=option.icon;
                filterButton(nation,64,41,50,nations.length>2);
                flag.x=nations.length>2 ? 0 : 6;
            }
            buttons[1].visible=false;
            classButtons(kinds);
            filterButton(buttons[2],264,90,114,choices.ready!=null);
            buttons[3].visible=data.reset;
            buttons[3].x=357;
            buttons[3].getChildAt(0).width=57;
        }
        if(roster && tabs){
            var active:Int=data.group;
            marker.graphics.beginFill(0xffaa50);
            marker.graphics.drawRect(buttons[active].x+5,29,[87,83,104,79][active],2);
            marker.graphics.endFill();
        }
        var top=tabs ? 38 : 6;
        for (i in 0...list.length) {
            var clip=list[i];
            var r:Dynamic=data.rows[i];
            clip.visible = r!=null;
            if (r==null) continue;
            if (clip.name!=r.key) clip.transform.colorTransform=new flash.geom.ColorTransform();
            clip.name=r.key;
            clip.buttonMode=r.key!="";
            clip.graphics.clear();
            clip.graphics.beginFill(r.color,0.82);
            var height:Int=r.height;
            clip.y=top;
            top+=height+1;
            clip.graphics.drawRect(0,0,408,height);
            clip.graphics.endFill();
            if(r.marked){
                clip.graphics.beginFill(0xffaa50);
                clip.graphics.drawRect(0,0,3,height);
                clip.graphics.endFill();
            }
            if(r.signal!=0){
                clip.graphics.beginFill(r.signal);
                clip.graphics.drawCircle(24,10,3);
                clip.graphics.endFill();
            }
            if(r.meter>=0){
                clip.graphics.beginFill(0x505054);
                clip.graphics.drawRect(358,17,44,3);
                clip.graphics.endFill();
                clip.graphics.beginFill(r.meter>=100 ? 0x65d9a5 : 0xffaf52);
                clip.graphics.drawRect(358,17,44*r.meter/100,3);
                clip.graphics.endFill();
            }
            if(r.readyDot){
                clip.graphics.beginFill(0x65d9a5);
                clip.graphics.drawCircle(371,12,4);
                clip.graphics.endFill();
            }
            var empty:Array<Dynamic>=r.empty;
            for(x in empty){
                var size=height==38 ? 32 : 18;
                clip.graphics.beginFill(0xb24b40,0.22);
                clip.graphics.drawRect(x,3,size,size);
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
                var span=roster ? 54 : 408/bars.length;
                var x=j*span+(roster ? 141 : 7);
                var width=span-(roster ? 6 : 14);
                clip.graphics.beginFill(percent<0 ? 0x333434 : 0x505054);
                clip.graphics.drawRect(x,16,width,4);
                clip.graphics.endFill();
                if(percent>0){
                    clip.graphics.beginFill(percent>=100 ? 0x65D9A5 : 0xFFAF52);
                    clip.graphics.drawRect(x,16,Math.max(1,Math.round(width*percent/100)),4);
                    clip.graphics.endFill();
                }
            }
            layout(clip,r);
        }
        buttons[4].y=buttons[5].y=top+5;
        info.y=top+7;
        bodyHeight=top+(paged ? 38 : 6);
        resizePanel(bodyHeight);
        if(!placed) place(data);
        report();
    }
}
