import flash.display.Sprite;
import flash.events.Event;
import flash.events.MouseEvent;
import flash.text.TextField;
import flash.display.DisplayObjectContainer;
import flash.display.DisplayObject;

@:native("net.wg.infrastructure.base.AbstractView")
extern class LobbyView extends flash.display.MovieClip {
    public function new():Void;
}

// The view owns the Python bridge only. The messenger bar owns the visible button.
@:keep
class CtmLauncher extends LobbyView {
    public var ctmOpen:haxe.Constraints.Function;
    private var button:Sprite;

    public function new() {
        super();
        mouseEnabled=mouseChildren=false;
        button=new Sprite();
        button.mouseChildren=false;
        button.buttonMode=true;
        button.name="ctmPlayersBtn";
        button.addEventListener(MouseEvent.ROLL_OVER,function(_){
            button.transform.colorTransform=new flash.geom.ColorTransform(1,1,1,1,20,17,10);
        });
        button.addEventListener(MouseEvent.ROLL_OUT,function(_){
            button.transform.colorTransform=new flash.geom.ColorTransform();
        });
        button.addEventListener(MouseEvent.CLICK,function(e:MouseEvent){
            e.stopPropagation();
            if(ctmOpen!=null) ctmOpen();
        });
        addEventListener(Event.ADDED_TO_STAGE,attach);
        if(stage!=null) attach(null);
    }
    public function as_acceptKeys():Bool {
        if(stage==null) return false;
        var field=Std.downcast(stage.focus,TextField);
        return field==null || field.type!=flash.text.TextFieldType.INPUT;
    }

    private var anchor:DisplayObject;
    private var skin:Sprite;
    private var icon:TextField;
    private static inline var ICON="img://gui/maps/ctm/tankSand.png";

    // Reserve a fourth cell after the game's own three buttons.
    private var baseY:Float;
    private var check=new flash.utils.Timer(500);
    private var anchorX:Float;
    private var anchorY:Float;
    private var anchorWidth:Float;
    private var anchorHeight:Float;

    // Scaleform can relayout the chat after the stage resize event.
    // Only reflow if a native control actually moved.
    private function checkBar(e:Event):Void {
        if(host==null || anchor==null || anchor.parent==null || !anchor.parent.visible) return;
        var bar=anchor.parent;
        if(button.parent!=bar || anchor.x!=anchorX || anchor.y!=anchorY ||
            anchor.width!=anchorWidth || anchor.height!=anchorHeight){
            schedule(null);
            return;
        }
        fitBar(bar);
    }

    // Only move our own button. Never resize or reposition the native chat tabs.
    private function fitBar(bar:DisplayObjectContainer):Void {
        var top=baseY;
        for(name in ["fakeChnlBtn","channelCarousel"]){
            var tab=bar.getChildByName(name);
            if(tab!=null && tab.visible && tab.x<button.x+button.width && tab.x+tab.width>button.x){
                top=baseY-button.height-3;
                break;
            }
        }
        if(button.y!=top) button.y=top;
    }

    private function schedule(e:Event):Void {
        addEventListener(Event.ENTER_FRAME,positionButton);
    }

    private function locate(node:DisplayObjectContainer,depth:Int):DisplayObject {
        if(node==this || depth>12) return null;
        if(node.getChildByName("contactsListBtn")!=null && node.getChildByName("referralBtn")!=null)
            return node.getChildByName("referralBtn");
        for(i in 0...node.numChildren){
            var child=node.getChildAt(i);
            if(Std.isOfType(child,DisplayObjectContainer)){
                var match=locate(cast child,depth+1);
                if(match!=null) return match;
            }
        }
        return null;
    }

    private var host:flash.display.Stage;

    private function attach(e:Event):Void {
        if(host!=null || stage==null) return;
        host=stage;
        check.addEventListener(flash.events.TimerEvent.TIMER,checkBar);
        host.addEventListener(Event.RESIZE,schedule);
        addEventListener(Event.REMOVED_FROM_STAGE,detachStage);
        schedule(null);
    }

    private function detachButton():Void {
        check.stop();
        if(anchor!=null) anchor.removeEventListener(Event.REMOVED_FROM_STAGE,lostAnchor);
        anchor=null;
        if(button.parent!=null) button.parent.removeChild(button);
    }

    private function detachStage(e:Event):Void {
        if(host==null || e.target!=this) return;
        removeEventListener(Event.REMOVED_FROM_STAGE,detachStage);
        removeEventListener(Event.ENTER_FRAME,positionButton);
        host.removeEventListener(Event.RESIZE,schedule);
        host.removeEventListener(Event.ADDED_TO_STAGE,findBar,true);
        check.removeEventListener(flash.events.TimerEvent.TIMER,checkBar);
        host=null;
        detachButton();
    }

    private function lostAnchor(e:Event):Void {
        detachButton();
        if(host!=null) schedule(null);
    }

    private function findBar(e:Event):Void {
        var item:DisplayObject=cast e.target;
        if(item.name=="contactsListBtn" || item.name=="referralBtn") schedule(null);
    }

    private function positionButton(e:Event):Void {
        removeEventListener(Event.ENTER_FRAME,positionButton);
        if(host==null) return;
        if(anchor==null || anchor.stage!=host){
            detachButton();
            try { anchor=locate(host,0); } catch (_:Dynamic) {anchor=null;}
        }
        if(anchor==null || anchor.parent==null){
            host.addEventListener(Event.ADDED_TO_STAGE,findBar,true);
            return;
        }
        host.removeEventListener(Event.ADDED_TO_STAGE,findBar,true);
        anchor.addEventListener(Event.REMOVED_FROM_STAGE,lostAnchor);
        var bar=anchor.parent;
        var contacts=bar.getChildByName("contactsListBtn");
        if(contacts==null) return;
        var rect=anchor.getBounds(bar);
        var w=rect.width, h=rect.height;
        if(w<28 || w>100) w=46;
        if(h<20 || h>60) h=32;
        var first=contacts.getBounds(bar);
        var channel=bar.getChildByName("channelButton");
        var chat=channel!=null && channel.visible ? channel.getBounds(bar) : null;
        var left=PanelPlacement.launcherLeft(first.left,rect.left,w,
            chat==null ? -1 : chat.left,chat==null ? -1 : chat.right);
        anchorX=anchor.x; anchorY=anchor.y;
        anchorWidth=anchor.width; anchorHeight=anchor.height;
        if(skin==null){
            // Plain artwork has no CLIK lifecycle or native component registrations.
            skin=new Sprite();
            button.addChild(skin);
            var g=skin.graphics;
            g.beginFill(0x0b0b09,0.96);
            g.drawRoundRect(0,0,50,30,3,3);
            g.endFill();
            var matrix=new flash.geom.Matrix();
            matrix.createGradientBox(48,28,Math.PI/2,1,1);
            g.beginGradientFill(flash.display.GradientType.LINEAR,[0x565341,0x353327,0x1e1d17],[1,1,1],[0,85,255],matrix);
            g.drawRoundRect(1,1,48,28,2,2);
            g.endFill();
            g.beginFill(0xffedbb,0.22);
            g.drawRect(2,1,46,1);
            g.endFill();
            icon=new TextField();
            icon.mouseEnabled=icon.selectable=false;
            // Preserve the artwork's sand tones and leave room for the native bevel.
            icon.htmlText='<img src="'+ICON+'" width="34" height="20"/>';
            icon.width=40; icon.height=26;
            button.addChild(icon);
        }
        skin.width=w;
        skin.height=h;
        button.scrollRect=new flash.geom.Rectangle(0,0,w,h);
        icon.x=Math.round((w-38)/2);
        icon.y=Math.round((h-24)/2);
        button.x=left;
        baseY=Math.round(rect.top);
        if(button.parent!=bar) bar.addChild(button);
        fitBar(bar);
        if(!check.running) check.start();
    }
}
