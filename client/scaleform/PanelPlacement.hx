// Coordinates are in the lobby's logical pixels, before interface scaling.
class PanelPlacement {
    public static inline function contentHeight(directory:Bool,paired:Bool,paged:Bool,bottom:Int):Int {
        // A whole kit can move to the next page. Keep the viewport and
        // scrollbar anchored even when the remaining space cannot fit it.
        return paged || (directory && paired) ? 432 : bottom+6;
    }

    public static inline function launcherLeft(first:Float,referral:Float,w:Float,
                                               chatLeft:Float,chatRight:Float):Int {
        var pitch=referral-first;
        if(pitch<w-3 || pitch>w+14) pitch=w+4;
        var gap=Math.max(0,pitch-w);
        // Reserve the chat slot until its bounds are available.
        var left=referral+2*(w+gap);
        if(chatRight>chatLeft && chatLeft>=referral+w-2 && chatLeft<left+w+gap)
            left=chatRight+gap;
        return Math.round(left);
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
        var best=1e20;
        var result={x:0,y:y};
        for(raw in xs){
            var x=Std.int(Math.max(0,Math.min(maxX,raw)));
            var cover=Math.max(0,Math.min(x+w,right)-Math.max(x,left));
            var area=0.0;
            for(other in others){
                var dx=Math.max(0,Math.min(x+w,other[0]+other[3])-Math.max(x,other[0]));
                var dy=Math.max(0,Math.min(y+h,other[1]+other[2])-Math.max(y,other[1]));
                area+=dx*dy;
            }
            // Keep the roster accessible first, then avoid other garages.
            var gap=Math.min(Math.abs(x-right-4),Math.abs(x+w+4-left));
            var score=cover*1e9+area*10+gap;
            if(score<best){
                best=score;
                result.x=x;
            }
        }
        return result;
    }
}
