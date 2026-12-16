
import flash.display.Sprite;
import flash.events.MouseEvent;
import flash.text.TextField;
import flash.text.TextFormat;


// The game supplies the window, font library, buttons and img:// resolver.
// Only ten row clips are alive regardless of the size of the garage.
@:keep
class CtmRoster extends AbstractWindowView {
    public var ctmAction:haxe.Constraints.Function;
    private var pane:Sprite;
    private var list:Array<Sprite>;
    private var buttons:Array<Sprite>;
    private var info:TextField;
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
        for (i in 0...10) {
            var row = new Sprite();
            row.x = 6;
            row.y = 37 + i*32;
            row.mouseChildren = false;
            row.buttonMode = true;
            pane.addChild(row);
            field(row,3,4,177,14);
            field(row,181,4,151,14);
            field(row,332,5,74,13);
            row.addEventListener(MouseEvent.CLICK, clicked);
            row.addEventListener(MouseEvent.ROLL_OVER, entered);
            row.addEventListener(MouseEvent.ROLL_OUT, left);
            list.push(row);
        }
        button(6,365,45,"prev");
        button(369,365,45,"next");
        info = field(pane,54,367,313,13);
        info.defaultTextFormat = new TextFormat("$TextFont",13,0xbab59f,null,null,null,null,null,flash.text.TextFormatAlign.CENTER);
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

    private function button(x:Int,y:Int,w:Int,key:String):Void {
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
        slot.addEventListener(MouseEvent.CLICK,clicked);
        buttons.push(slot);
    }

    private function send(kind:String,key:String):Void {
        if (ctmAction != null) ctmAction(kind,key);
    }
    private function clicked(e:MouseEvent):Void send("click",e.currentTarget.name);
    private function entered(e:MouseEvent):Void {
        var row:Sprite=cast e.currentTarget;
        if(row.name=="") return;
        row.transform.colorTransform=new flash.geom.ColorTransform(1,1,1,1,25,20,10);
        send("enter",row.name);
    }
    private function left(e:MouseEvent):Void {
        var row:Sprite=cast e.currentTarget;
        row.transform.colorTransform=new flash.geom.ColorTransform();
        send("leave",row.name);
    }
    private function wheel(e:MouseEvent):Void {
        e.stopPropagation();
        send("click",e.delta>0?"up":"down");
    }

    public function as_setPanel(data:Dynamic):Void {
        if (window != null) {
            window.title=data.title;
            if (!placed && stage!=null) {
                placed=true;
                window.x=Math.max(0,stage.stageWidth-460);
                window.y=Math.max(0,Math.min(104,stage.stageHeight-480));
            }
        }
        info.text=data.info;
        for (i in 0...buttons.length) {
            var child:Dynamic=buttons[i].getChildAt(0);
            if (Std.isOfType(child,TextField)) child.text=data.labels[i];
            else child.label=data.labels[i];
        }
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
            clip.graphics.drawRect(0,0,408,31);
            clip.graphics.endFill();
            for(j in 0...3) {
                var cell:TextField=cast clip.getChildAt(j);
                cell.htmlText=r.cells[j];
            }
        }
    }
}
