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
    private var anchor:DisplayObject;
    private var skin:Dynamic;
    private var icon:TextField;
    private static inline var ICON="img://gui/maps/ctm/tankSand.png";

    // Reserve a fourth cell after the game's own three buttons.
    private var shifts:Array<Dynamic>=[];
    private var check=new flash.utils.Timer(500);
    private var anchorX:Float;
    private var anchorY:Float;
    private var anchorWidth:Float;
    private var anchorHeight:Float;

    // Scaleform can relayout the chat after the stage resize event.
    // Only reflow if a native control actually moved.
    private function checkBar(e:Event):Void {
        if(anchor==null || anchor.parent==null || !anchor.parent.visible) return;
        var bar=anchor.parent;
        if(button.parent!=bar || anchor.x!=anchorX || anchor.y!=anchorY ||
            anchor.width!=anchorWidth || anchor.height!=anchorHeight){
            schedule(null);
            return;
        }
        for(name in ["fakeChnlBtn","channelCarousel"]){
            var tab=bar.getChildByName(name);
            if(tab!=null && tab.visible && tab.x<button.x+button.width && tab.x>=anchor.x){
                schedule(null);
                return;
            }
        }
    }
    private function restoreTabs():Void {
        for(saved in shifts){
            var tab:DisplayObject=saved.tab;
            if(tab.parent==null) continue;
            if(Math.abs(tab.x-saved.newX)<0.6) tab.x=saved.x;
            if(saved.resized && Math.abs(tab.width-saved.newWidth)<0.6) tab.width=saved.width;
        }
        shifts=[];
    }

    private function reserveTabs(bar:DisplayObjectContainer,right:Float):Void {
        var edge=right;
        var tabs=["fakeChnlBtn","channelCarousel"];
        var dx=0;
        for(name in tabs){
            var item=bar.getChildByName(name);
            if(item!=null && item.visible && item.x>=anchor.x-1)
                dx=Std.int(Math.max(dx,Math.ceil(edge-item.x)));
        }
        if(dx<=0) return;
        for(name in tabs){
            var tab=bar.getChildByName(name);
            if(tab==null) continue;
            if(tab.x<anchor.x-1) continue;
            var originalX=tab.x;
            var originalWidth=tab.width;
            var resize=name=="channelCarousel" && originalWidth>dx+120;
            tab.x+=dx;
            if(resize) tab.width=originalWidth-dx;
            shifts.push({tab:tab,x:originalX,width:originalWidth,newX:tab.x,newWidth:tab.width,resized:resize});
        }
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
        addEventListener(Event.REMOVED_FROM_STAGE,dispose);
        schedule(null);
    }

    private function detachButton():Void {
        check.stop();
        restoreTabs();
        if(anchor!=null) anchor.removeEventListener(Event.REMOVED_FROM_STAGE,lostAnchor);
        anchor=null;
        if(button.parent!=null) button.parent.removeChild(button);
    }

    private function dispose(e:Event):Void {
        removeEventListener(Event.REMOVED_FROM_STAGE,dispose);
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
        restoreTabs();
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
            try {
                var domain=anchor.loaderInfo.applicationDomain;
                var cls:Class<Dynamic>=cast domain.getDefinition("BlinkingButton_UI");
                var instance:Dynamic=Type.createInstance(cls,[]);
                if(Reflect.hasField(instance,"iconSource")) instance.iconSource="";
                button.addChild(instance);
                skin=instance;
            } catch (_:Dynamic) {
                try {
                    var normal:Class<Dynamic>=cast flash.system.ApplicationDomain.currentDomain.getDefinition("ButtonNormal");
                    skin=Type.createInstance(normal,[]);
                    button.addChild(skin);
                    skin.label="";
                } catch (_:Dynamic) {
                    skin=new Sprite();
                    skin.graphics.beginFill(0x28251e,0.96);
                    skin.graphics.drawRect(0,0,w,h);
                    button.addChild(skin);
                }
            }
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
        button.y=Math.round(rect.top);
        if(button.parent!=bar) bar.addChild(button);
        reserveTabs(bar,button.x+w+5);
        if(!check.running) check.start();
    }
}
