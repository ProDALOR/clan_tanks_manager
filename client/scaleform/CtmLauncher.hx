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
    private var previewMode:String="";
    private var hovered:DisplayObject;
    private var account:String;
    private var slotRow:Bool=false;
    private var button:Sprite;

    // Read only the active room's native rows. Wulf reports its own hover lifecycle.
    public function as_previewMode(mode:String):Void {
        previewMode=mode;
        if(host==null)return;
        host.removeEventListener(MouseEvent.MOUSE_MOVE,enterMember,true);
        host.removeEventListener(MouseEvent.MOUSE_OVER,enterMember,true);
        leaveMember(null);
        if(mode=="special" || mode=="train" || mode=="fort"){
            host.addEventListener(MouseEvent.MOUSE_OVER,enterMember,true);
            host.addEventListener(MouseEvent.MOUSE_MOVE,enterMember,true);
        }
    }

    private function memberRow(name:String):Bool {
        var sep=name.lastIndexOf("::");
        if(sep>=0)name=name.substr(sep+2);
        return switch(previewMode){
            case "special": name=="TeamMemberRendererUI" || name=="TeamMemberRenderer";
            case "train": name=="DragPlayerRenderer" || name=="EpicBattleTrainingPlayerItemRenderer" ||
                name=="EpicBattleTrainingPlayerItemRendererOther" || name=="TrainingPlayerItemRenderer";
            case "fort": name=="ClanBattleSortieSlotUI" || name=="SortieSimpleSlotUI" ||
                name=="SlotRendererUI" || name=="CandidateListItemRendererUI" || name=="LegionariesCandidateItemRndUI" ||
                name=="CandidateItemRenderer" || name=="LegionariesCandidateItemRenderer";
            default: false;
        }
    }

    private function enterMember(e:MouseEvent):Void {
        if(host==null || previewMode=="")return;
        host.removeEventListener(MouseEvent.MOUSE_MOVE,enterMember,true);
        try {
            var row:DisplayObject=cast e.target;
            var name:String="";
            while(row!=null && row!=host){
                if(row==hovered)return;
                name=untyped __global__["flash.utils.getQualifiedClassName"](row);
                if(memberRow(name))break;
                row=row.parent;
            }
            if(row==null || row==host)return;
            leaveMember(e);
            slotRow=previewMode=="fort" && name.indexOf("Candidate")<0;
            hovered=row;
            row.addEventListener(MouseEvent.ROLL_OUT,leaveMember);
            row.addEventListener(Event.REMOVED_FROM_STAGE,leaveMember);
            // Let the game finish its own tooltip first.
            addEventListener(Event.ENTER_FRAME,requestMember);
        }catch(_:Dynamic){}
    }

    private function memberId():String {
        if(hovered==null || hovered.stage==null)return "";
        var data:Dynamic;
        if(slotRow){
            var slot:Dynamic=untyped hovered.slotData;
            data=slot==null ? null : slot.player;
        }else data=untyped hovered.data;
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
        clearPreview();
        if(hovered==null)return;
        removeEventListener(Event.ENTER_FRAME,requestMember);
        hovered.removeEventListener(MouseEvent.ROLL_OUT,leaveMember);
        hovered.removeEventListener(Event.REMOVED_FROM_STAGE,leaveMember);
        hovered=null;
        account=null;
        if(e!=null && ctmHover!=null)try {ctmHover("");}catch(_:Dynamic){}
    }

    private var preview:Sprite;
    private var previewHeight:Int;
    private static inline var PREVIEW_WIDTH=532;

    private function placePreview():Void {
        if(preview==null || host==null)return;
        var sw:Float=host.stageWidth;
        var sh:Float=host.stageHeight;
        // Some client builds expose a smaller logical viewport at high UI scale.
        try {
            var app:Dynamic=untyped __global__["App"];
            if(app.appWidth>10 && app.appWidth<sw)sw=app.appWidth;
            if(app.appHeight>10 && app.appHeight<sh)sh=app.appHeight;
        }catch(_:Dynamic){}
        if(sw<=10 || sh<=10)return;
        var b=hovered==null ? new flash.geom.Rectangle(host.mouseX,host.mouseY-6,1,16) : hovered.getBounds(host);
        var pos=PanelPlacement.preview(sw,sh,PREVIEW_WIDTH,previewHeight,host.mouseX,b.top,b.bottom);
        preview.scaleX=preview.scaleY=pos.scale;
        preview.x=pos.x;
        preview.y=pos.y;
    }


    private function clearPreview():Void {
        if(preview!=null && preview.parent!=null)preview.parent.removeChild(preview);
        preview=null;
    }

    public function as_preview(pid:String,html:String,kit:Dynamic):Void {
        if(host==null || previewMode=="")return;
        try {
            var wulf=previewMode=="squad" || previewMode=="comp7";
            if(!wulf && (pid!=account || pid!=memberId()))return;
            clearPreview();
            if(html=="")return;
            var tip=new Sprite();
            tip.mouseEnabled=tip.mouseChildren=false;
            var lines=html.split("\n");
            RosterCells.field(tip,8,4,516,14).htmlText=lines[0];
            var h=30;
            if(lines.length>1){
                RosterCells.field(tip,8,27,516,13).htmlText=lines[1];
                h+=20;
            }
            if(kit!=null){
                var body=new Sprite();
                body.mouseEnabled=body.mouseChildren=false;
                body.addChild(new Sprite());
                body.x=8;
                body.y=h;
                tip.addChild(body);
                RosterCells.layout(body,kit);
                h+=Std.int(kit.height)+6;
            }
            tip.graphics.lineStyle(1,0x514b38);
            tip.graphics.beginFill(0x0d0c08,0.98);
            tip.graphics.drawRect(0,0,PREVIEW_WIDTH,h);
            tip.graphics.endFill();
            preview=tip;
            previewHeight=h;
            placePreview();
            if(!wulf)untyped __global__["App"].toolTipMgr.hide();
            host.addChild(tip);
        }catch(_:Dynamic){clearPreview();}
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
    private var skin:DisplayObject;
    private var clanIcon:TextField;
    private var tankIcon:TextField;

    // Reserve a fourth cell after the game's own three buttons.
    private var targetAlpha:Float=0.8;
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

    // Take only the decorative layer of a fresh referral button. The live
    // button and its input, counters and notification logic stay untouched.
    private function createSkin():DisplayObject {
        try {
            var template:MovieClip=cast Type.createInstance(Type.getClass(anchor),[]);
            template.stop();
            var bg=template.getChildByName("bgMc");
            if(bg!=null && bg.width>0 && bg.height>0)
                return template.removeChild(bg);
        }catch(_:Dynamic){}
        // Keep the launcher usable if the game replaces the messenger skin.
        var base=new Sprite();
        base.graphics.beginFill(0x393932);
        base.graphics.drawRoundRect(0,0,50,30,3,3);
        base.graphics.endFill();
        return base;
    }

    // MessengerBar's up, over and down frames use 80%, 100% and 60%.
    private function state(label:String):Void {
        targetAlpha=label=="down" ? 0.6 : label=="over" ? 1 : 0.8;
        button.addEventListener(Event.ENTER_FRAME,fadeSkin);
    }

    private function fadeSkin(_:Event):Void {
        var delta=targetAlpha-skin.alpha;
        if(Math.abs(delta)<0.015){
            skin.alpha=targetAlpha;
            button.removeEventListener(Event.ENTER_FRAME,fadeSkin);
        }else skin.alpha+=delta*0.4;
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
        if(clanIcon==null) return;
        clanIcon.text=tankIcon.text="";
        clanIcon.htmlText='<img src="img://gui/maps/icons/buttons/clan_list.png" width="23" height="18"/>';
        tankIcon.htmlText='<img src="img://gui/maps/icons/library/tank.png" width="34" height="20"/>';
    }

    private function attach(e:Event):Void {
        if(host!=null || stage==null) return;
        host=stage;
        if(previewMode!="")as_previewMode(previewMode);
        check.addEventListener(flash.events.TimerEvent.TIMER,checkBar);
        host.addEventListener(Event.RESIZE,schedule);
        addEventListener(Event.REMOVED_FROM_STAGE,detachStage);
        schedule(null);
    }

    private function detachButton():Void {
        check.stop();
        button.removeEventListener(Event.ENTER_FRAME,fadeSkin);
        if(skin!=null)skin.alpha=0.8;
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
        var resume=previewMode;
        as_previewMode("");
        previewMode=resume;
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
        if(preview!=null)try {placePreview();}catch(_:Dynamic){clearPreview();}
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
            skin.alpha=0.8;
            button.addChild(skin);
            clanIcon=RosterCells.field(button,0,0,29,11);
            tankIcon=RosterCells.field(button,0,0,40,11);
        }
        if(button.parent!=bar) as_reloadIcon();
        cellWidth=w;
        skin.width=w;
        skin.height=h;
        var bounds=skin.getBounds(button);
        skin.x-=bounds.left;
        skin.y-=bounds.top;
        button.scrollRect=new flash.geom.Rectangle(0,0,w,h);
        // Overlap only the transparent margins. Each field has a 2px gutter.
        var cx=Math.round(w/2), cy=Math.round(h/2);
        clanIcon.x=cx-27;
        clanIcon.y=cy-11;
        tankIcon.x=cx-10;
        tankIcon.y=cy-12;
        button.x=left;
        button.y=Math.round(rect.top);
        if(button.parent!=bar) bar.addChild(button);
        fitBar(bar);
        if(!check.running) check.start();
    }
}
