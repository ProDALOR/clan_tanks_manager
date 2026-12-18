import flash.display.Sprite;
import flash.display.MovieClip;
import flash.events.Event;
import flash.events.MouseEvent;
import flash.text.TextField;
import flash.display.DisplayObjectContainer;
import flash.display.DisplayObject;

private typedef ChatSlot = {
    var tab:DisplayObject;
    var x:Float;
    var width:Float;
    var placedX:Float;
    var placedWidth:Float;
    var resized:Bool;
}

@:native("net.wg.infrastructure.base.AbstractView")
extern class LobbyView extends flash.display.MovieClip {
    public function new():Void;
}

// The view owns the Python bridge only. The messenger bar owns the visible button.
@:keep
class CtmLauncher extends LobbyView {
    public var ctmOpen:haxe.Constraints.Function;
    public var ctmHover:haxe.Constraints.Function;
    private var specialEnabled:Bool=false;
    private var hovered:DisplayObject;
    private var account:String;
    private var button:Sprite;

    // BattleSession uses TeamMemberRenderer.showToolTips, which never reads fullName.
    // Observe only its own roll events. Never change the native row or consume input.
    public function as_specialEnabled(enabled:Bool):Void {
        specialEnabled=enabled;
        if(host==null)return;
        if(enabled){
            host.addEventListener(MouseEvent.MOUSE_OVER,enterMember,true);
            // The pointer may already be inside a row when the launcher attaches.
            host.addEventListener(MouseEvent.MOUSE_MOVE,enterMember,true);
        }else {
            host.removeEventListener(MouseEvent.MOUSE_MOVE,enterMember,true);
            host.removeEventListener(MouseEvent.MOUSE_OVER,enterMember,true);
            leaveMember(null);
        }
    }

    private function enterMember(e:MouseEvent):Void {
        if(host==null || !specialEnabled)return;
        host.removeEventListener(MouseEvent.MOUSE_MOVE,enterMember,true);
        try {
            var row:DisplayObject=cast e.target;
            while(row!=null && row!=host){
                if(row==hovered)return;
                var name:String=untyped __global__["flash.utils.getQualifiedClassName"](row);
                if(name=="TeamMemberRendererUI" || name=="net.wg.gui.prebattle.controls::TeamMemberRenderer")break;
                row=row.parent;
            }
            if(row==null || row==host)return;
            leaveMember(null);
            hovered=row;
            row.addEventListener(MouseEvent.ROLL_OUT,leaveMember);
            row.addEventListener(Event.REMOVED_FROM_STAGE,leaveMember);
            // Let the game finish its own tooltip first.
            addEventListener(Event.ENTER_FRAME,requestMember);
        }catch(_:Dynamic){}
    }

    private function memberId():String {
        if(hovered==null || hovered.stage==null)return "";
        var data:Dynamic=untyped hovered.data;
        return data==null || data.dbID==null ? "" : Std.string(data.dbID);
    }

    private function requestMember(e:Event):Void {
        removeEventListener(Event.ENTER_FRAME,requestMember);
        try {
            account=memberId();
            if(account!="" && ctmHover!=null)ctmHover(account);
        }catch(_:Dynamic){}
    }

    private function leaveMember(e:Event):Void {
        if(hovered==null)return;
        removeEventListener(Event.ENTER_FRAME,requestMember);
        hovered.removeEventListener(MouseEvent.ROLL_OUT,leaveMember);
        hovered.removeEventListener(Event.REMOVED_FROM_STAGE,leaveMember);
        hovered=null;
        account=null;
        if(e!=null && ctmHover!=null)try {ctmHover("");}catch(_:Dynamic){}
    }

    public function as_specialTip(pid:String,html:String):Void {
        try {
            if(pid!=account || pid!=memberId())return;
            var app:Dynamic=untyped __global__["App"];
            if(html=="")app.toolTipMgr.hide();
            else app.toolTipMgr.show(html);
        }catch(_:Dynamic){}
    }

    public function new() {
        super();
        mouseEnabled=mouseChildren=false;
        button=new Sprite();
        button.mouseChildren=false;
        button.buttonMode=true;
        button.name="ctmPlayersBtn";
        button.addEventListener(MouseEvent.ROLL_OVER,function(e:MouseEvent) state(e.buttonDown?"down":"over"));
        button.addEventListener(MouseEvent.ROLL_OUT,function(_) state("up"));
        button.addEventListener(MouseEvent.MOUSE_DOWN,function(_) state("down"));
        button.addEventListener(MouseEvent.MOUSE_UP,function(_) state("over"));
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
    private var face:MovieClip;
    private var gap:Float;
    private var cellWidth:Float;
    private var slots:Array<ChatSlot>=[];
    private static var tabNames=["fakeChnlBtn","channelCarousel"];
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

    // The standalone heavy skin lacks the messenger bar's muted backing.
    private function createSkin():Sprite {
        var base=new Sprite();
        var g=base.graphics;
        g.beginFill(0x232423);
        g.drawRoundRect(0,0,50,30,3,3);
        g.endFill();
        var gradient=new flash.geom.Matrix();
        gradient.createGradientBox(48,28,Math.PI/2,1,1);
        g.beginGradientFill(flash.display.GradientType.LINEAR,
            [0x555650,0x30322e,0x33342e,0x272925,0x383935],
            [1,1,1,1,1],[0,20,104,240,255],gradient);
        g.drawRoundRect(1,1,48,28,2,2);
        g.endFill();
        try {
            var domain=flash.system.ApplicationDomain.currentDomain;
            var cls:Class<Dynamic>=cast domain.getDefinition("UniHeavyBlackStatesUI");
            face=cast Type.createInstance(cls,[]);
            face.mouseEnabled=face.mouseChildren=false;
            face.gotoAndStop("up");
            face.width=50;
            face.y=0.5;
            face.height=29;
            face.alpha=0.32;
            base.addChild(face);
        }catch(_:Dynamic){face=null;}
        return base;
    }

    private function state(label:String):Void {
        if(face!=null){
            try {
                face.alpha=label=="up"?0.32:1;
                face.gotoAndStop(label);
            }catch(_:Dynamic){}
        }else if(skin!=null)skin.alpha=label=="up"?1:0.8;
    }

    // Undo only properties that still carry our values. A game relayout wins.
    private function restore(slot:ChatSlot):Void {
        var tab=slot.tab;
        if(tab.parent==null)return;
        if(tab.x==slot.placedX)tab.x=slot.x;
        if(slot.resized && tab.width==slot.placedWidth)tab.width=slot.width;
    }

    private function restoreBar():Void {
        for(slot in slots)restore(slot);
        slots=[];
    }

    private function fitBar(bar:DisplayObjectContainer):Void {
        var i=slots.length;
        while(i>0){
            var s=slots[--i];
            if(s.tab.parent!=bar || !s.tab.visible || s.tab.x!=s.placedX ||
                (s.resized && s.tab.width!=s.placedWidth)){
                if(s.tab.parent==bar)restore(s);
                slots.splice(i,1);
            }
        }
        for(name in tabNames){
            var tab=bar.getChildByName(name);
            if(tab==null || !tab.visible || tab.x<anchor.x-1)continue;
            var placed=false;
            for(s in slots)if(s.tab==tab)placed=true;
            if(placed || tab.x>=button.x+cellWidth+gap)continue;
            var x=tab.x, w=tab.width;
            // The chat frame may start inside its container.
            var inset=Math.max(0,Math.min(gap,tab.getBounds(bar).left-x));
            var dx=PanelPlacement.tabOffset(x,button.x,cellWidth,gap-inset);
            if(dx<=0 || w<=0)continue;
            var resize=name=="channelCarousel" && w>dx+120;
            tab.x=x+dx;
            if(resize)tab.width=w-dx;
            slots.push({tab:tab,x:x,width:w,placedX:tab.x,placedWidth:tab.width,resized:resize});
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

    public function as_reloadIcon():Void {
        if(icon!=null){
            icon.text="";
            // Preserve the artwork's sand tones and leave room for the native bevel.
            icon.htmlText='<img src="'+ICON+'" width="34" height="20"/>';
        }
    }

    private function attach(e:Event):Void {
        if(host!=null || stage==null) return;
        host=stage;
        if(specialEnabled)as_specialEnabled(true);
        check.addEventListener(flash.events.TimerEvent.TIMER,checkBar);
        host.addEventListener(Event.RESIZE,schedule);
        addEventListener(Event.REMOVED_FROM_STAGE,detachStage);
        schedule(null);
    }

    private function detachButton():Void {
        check.stop();
        restoreBar();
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
        var resume=specialEnabled;
        as_specialEnabled(false);
        specialEnabled=resume;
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
        restoreBar();
        var first=contacts.getBounds(bar);
        gap=PanelPlacement.launcherGap(first.left,rect.left,w);
        var channel=bar.getChildByName("channelButton");
        var chat=channel!=null && channel.visible ? channel.getBounds(bar) : null;
        var left=PanelPlacement.launcherLeft(first.left,rect.left,w,
            chat==null ? -1 : chat.left,chat==null ? -1 : chat.right);
        anchorX=anchor.x; anchorY=anchor.y;
        anchorWidth=anchor.width; anchorHeight=anchor.height;
        if(skin==null){
            skin=createSkin();
            button.addChild(skin);
            icon=new TextField();
            icon.mouseEnabled=icon.selectable=false;
            icon.width=40; icon.height=26;
            button.addChild(icon);
        }
        if(button.parent!=bar) as_reloadIcon();
        cellWidth=w;
        skin.width=w;
        skin.height=h;
        button.scrollRect=new flash.geom.Rectangle(0,0,w,h);
        icon.x=Math.round((w-38)/2);
        icon.y=Math.round((h-24)/2);
        button.x=left;
        button.y=Math.round(rect.top);
        if(button.parent!=bar) bar.addChild(button);
        fitBar(bar);
        if(!check.running) check.start();
    }
}
