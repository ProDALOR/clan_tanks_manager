// Coordinates are in the lobby's logical pixels, before interface scaling.
// Scaleform shares class names across movies, but full DCE keeps different methods.
#if ctm_launcher
@:native("CtmBarPlacement")
#else
@:native("CtmListPlacement")
#end
class PanelPlacement {
    // Reserve the scroll track within a fixed margin on both sides.
    public static inline var TRACK=8;
    public static inline var SIDE_PAD=TRACK+2;

    public static inline function contentHeight(paged:Bool,bottom:Int):Int {
        // A whole kit can move to the next page. Keep the viewport and
        // scrollbar anchored even when the remaining space cannot fit it.
        return paged ? 432 : bottom+6;
    }

    public static inline function launcherGap(first:Float,referral:Float,w:Float):Float {
        var gap=referral-first-w;
        return gap < -3 || gap > 14 ? 4 : Math.max(0,gap);
    }

    public static inline function launcherLeft(first:Float,referral:Float,w:Float,
                                               chatLeft:Float,chatRight:Float):Int {
        var gap=launcherGap(first,referral,w);
        var left=referral+2*(w+gap);
        if(chatRight>chatLeft && chatLeft>=referral+w-2 && chatLeft<left+w+gap)
            left=chatRight+gap;
        return Math.round(left);
    }

    public static inline function tabOffset(tabX:Float,buttonX:Float,w:Float,gap:Float):Float {
        return Math.max(0,Math.round(buttonX+w+gap)-tabX);
    }

    public static function preview(sw:Float,sh:Float,w:Float,h:Float,
                                   mouseX:Float,top:Float,bottom:Float) {
        var gap=5;
        var scale=Math.min(1,Math.min((sw-2*gap)/w,(sh-2*gap)/h));
        w*=scale;
        h*=scale;
        var cursorGap=12;
        var fitsRight=sw-mouseX>=w+cursorGap+gap;
        var fitsLeft=mouseX>=w+cursorGap+gap;
        var useRight=fitsRight || (!fitsLeft && sw-mouseX>=mouseX);
        var x=useRight ? mouseX+cursorGap : mouseX-cursorGap-w;
        var below=sh-bottom;
        var y=bottom+gap;
        if(below<h+2*gap && top>below)y=top-gap-h;
        return {x:Math.max(gap,Math.min(x,sw-w-gap)),
                y:Math.max(gap,Math.min(y,sh-h-gap)),scale:scale};
    }

    public static function choose(sw:Int,sh:Int,w:Int,h:Int,anchor:Array<Dynamic>,
                                  rowOffset:Int,others:Array<Dynamic>):{x:Int,y:Int} {
        var maxX=Std.int(Math.max(0,sw-w));
        var maxY=Std.int(Math.max(0,sh-h));
        if(anchor.length<4)
            return {x:Std.int(Math.max(0,maxX-20)),y:Std.int(Math.min(104,maxY))};

        var left:Int=anchor[0];
        var right:Int=left+anchor[3];
        // Center the title bar on the clicked row, including group headers.
        var y=Std.int(Math.max(0,Math.min(maxY,anchor[1]+rowOffset+34)));
        var xs=[right+4,left-w-4,0,maxX];
        for(other in others){
            xs.push(Std.int(other[0]+other[3]+4));
            xs.push(Std.int(other[0]-w-4));
        }
        var top:Int=anchor[1];
        var bottom:Int=top+anchor[2];
        var ys=[y];
        // Prefer a side. When both sides are occupied, try a separate row.
        if(bottom+4<=maxY)ys.push(bottom+4);
        if(top>=h+4)ys.push(top-h-4);
        xs.push(left);
        var best=1e20;
        var result={x:0,y:y};
        for(py in ys)for(raw in xs){
            var x=Std.int(Math.max(0,Math.min(maxX,raw)));
            var cover=Math.max(0,Math.min(x+w,right)-Math.max(x,left));
            var dy=Math.max(0,Math.min(py+h,bottom)-Math.max(py,top));
            var area=0.0;
            for(other in others){
                var dx=Math.max(0,Math.min(x+w,other[0]+other[3])-Math.max(x,other[0]));
                var overlap=Math.max(0,Math.min(py+h,other[1]+other[2])-Math.max(py,other[1]));
                area+=dx*overlap;
            }
            var gap=py==y ? Math.min(Math.abs(x-right-4),Math.abs(x+w+4-left))
                         : sw+Math.abs(x-left)+Math.abs(py-y);
            var score=cover*dy*1e6+area*10+gap;
            if(score<best){
                best=score;
                result.x=x;
                result.y=py;
            }
        }
        return result;
    }
}
