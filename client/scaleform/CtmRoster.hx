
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
    private var info:TextField;
    private var menu:Sprite;
    private var choices:Dynamic;
    private var detail:TextField;
    private var back:Sprite;
    private var sizePattern = ~/width="([0-9]{1,3})" height="([0-9]{1,3})"/;
    private var placed:Bool = false;

    public function new() {
        super();
        pane = new Sprite();
        addChild(pane);
        pane.graphics.beginFill(0x12110d,0.94);
        pane.graphics.drawRect(0,0,420,400);
        pane.graphics.endFill();
        setSize(420,400);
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
        info = field(pane,54,367,313,13);
        info.defaultTextFormat = new TextFormat("$TextFont",13,0xbab59f,null,null,null,null,null,flash.text.TextFormatAlign.CENTER);
        back = button(6,5,96,"back",false);
        detail = field(pane,8,36,404,14);
        detail.height=320;
        detail.multiline=detail.wordWrap=true;
        detail.visible=back.visible=false;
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

    private function button(x:Int,y:Int,w:Int,key:String,normal:Bool=true):Sprite {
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
        if(normal && buttons.length<3) {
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
        if(normal) buttons.push(slot);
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

    private function dismiss():Void {
        while(menu.numChildren>0) menu.removeChildAt(0);
        menu.graphics.clear();
    }

    private function showMenu(slot:Sprite, options:Array<Dynamic>):Void {
        dismiss();
        menu.graphics.beginFill(0,0.28);
        menu.graphics.drawRect(0,0,420,400);
        menu.graphics.endFill();
        var shade=new Sprite();
        shade.graphics.beginFill(0,0);
        shade.graphics.drawRect(0,0,420,400);
        shade.graphics.endFill();
        shade.addEventListener(MouseEvent.CLICK,function(_){dismiss();});
        menu.addChild(shade);
        var w=slot.name=="level"?100:145;
        menu.graphics.beginFill(0x191811,1);
        menu.graphics.drawRect(slot.x,31,w,options.length*26+4);
        menu.graphics.endFill();
        for(i in 0...options.length) {
            var item=options[i];
            var row=new Sprite();
            row.buttonMode=true;
            row.mouseChildren=false;
            row.name=item.key;
            row.x=slot.x; row.y=33+i*26;
            row.graphics.beginFill(item.selected?0x624625:0x28251e);
            row.graphics.drawRect(0,0,w,25);
            row.graphics.endFill();
            field(row,6,1,w-9,14).text=item.text;
            row.addEventListener(MouseEvent.CLICK,clicked);
            row.addEventListener(MouseEvent.ROLL_OVER,entered);
            row.addEventListener(MouseEvent.ROLL_OUT,left);
            menu.addChild(row);
        }
    }

    private function clicked(e:MouseEvent):Void {
        var slot:Sprite=cast e.currentTarget;
        var key=slot.name;
        if(choices!=null && (key=="level" || key=="type" || key=="ready")){
            showMenu(slot,Reflect.field(choices,key));
            return;
        }
        dismiss();
        if(detail.visible && (key=="prev" || key=="next")){
            detail.scrollV+=key=="prev"?-5:5;
            return;
        }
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
            f.x=x+Math.max(0,Math.round((width-w-4)/2));
            var innerHeight = r.bars.length>0 ? 17 : r.height;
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
        if(detail.visible){detail.scrollV+=e.delta>0?-2:2;return;}
        send("click",e.delta>0?"up":"down");
    }

    public function as_setPanel(data:Dynamic):Void {
        if (window != null) {
            window.title=data.title;
            if (!placed && stage!=null) {
                placed=true;
                var slot:Int=data.slot;
                var columns=1;
                while ((columns+1)*440+20<=stage.stageWidth) columns++;
                var row=Std.int(slot/columns);
                var y=Math.min(104,stage.stageHeight-480)+row*456;
                if(y>stage.stageHeight-466) y=40+(row*46)%Std.int(Math.max(1,stage.stageHeight-500));
                window.x=Math.max(0,stage.stageWidth-460-(slot%columns)*440);
                window.y=Math.max(0,y);
            }
        }
        info.text=data.info;
        choices=data.choices;
        var opened=data.detail!=null && data.detail!="";
        if(opened || detail.visible || menu.numChildren>0) dismiss();
        if(opened) {
            if(!detail.visible) detail.scrollV=1;
            if(detail.htmlText!=data.detail) detail.htmlText=data.detail;
            label(back,"Назад");
        }
        detail.visible=back.visible=opened;
        for (i in 0...buttons.length) {
            buttons[i].visible=!opened || i>=4;
            label(buttons[i],data.labels[i]);
        }
        var top=38;
        for (i in 0...list.length) {
            var clip=list[i];
            var r:Dynamic=data.rows[i];
            clip.visible = !opened && r!=null;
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
            if(height==38 && r.cells.length>1){
                clip.graphics.beginFill(0x736144,0.75);
                clip.graphics.drawRect(176,5,1,28);
                clip.graphics.drawRect(303,5,1,28);
                clip.graphics.endFill();
            }
            var bars:Array<Dynamic>=r.bars;
            for(j in 0...bars.length){
                var percent:Int=bars[j];
                var span=408/bars.length;
                var x=j*span+7;
                var width=span-14;
                clip.graphics.beginFill(percent<0 ? 0x333434 : 0x505054);
                clip.graphics.drawRect(x,17,width,3);
                clip.graphics.endFill();
                if(percent>0){
                    clip.graphics.beginFill(percent>=100 ? 0x65D9A5 : 0xFFAF52);
                    clip.graphics.drawRect(x,17,Math.max(1,Math.round(width*percent/100)),3);
                    clip.graphics.endFill();
                }
            }
            layout(clip,r);
        }
    }
}
