import flash.display.Sprite;
import flash.text.TextField;
import flash.text.TextFormat;

// Both the roster and hover preview keep child 0 for their background.
#if ctm_launcher
@:native("CtmBarCells")
#else
@:native("CtmListCells")
#end
class RosterCells {
    public static function field(parent:Sprite,x:Int,y:Int,w:Int,size:Int):TextField {
        var f = new TextField();
        f.mouseEnabled = f.selectable = false;
        f.embedFonts = true;
        f.defaultTextFormat = new TextFormat("$FieldFont",size,0xeee9d9);
        f.x=x; f.y=y; f.width=w; f.height=27;
        parent.addChild(f);
        return f;
    }

    // Read the integer dimensions emitted by game_image without a static RegExp.
    private static function dimension(html:String,key:String,fallback:Float):Float {
        var at=html.indexOf(key);
        if(at<0)return fallback;
        at+=key.length;
        var value=0;
        for(i in at...Std.int(Math.min(at+3,html.length))){
            var digit=html.charCodeAt(i)-48;
            if(digit<0 || digit>9)break;
            value=value*10+digit;
        }
        return value>0 ? value : fallback;
    }

    // Measure the embedded font at its rendered size. Only resize overflowing fields.
    public static function fitText(f:TextField,available:Int,minSize:Int):Void {
        var fmt=f.getTextFormat();
        var size=Std.int(fmt.size);
        while(size>minSize && f.textWidth>available){
            fmt.size=--size;
            f.setTextFormat(fmt);
        }
    }

    // Keep images out of the text baseline. Reuse the fields when scrolling.
    public static function layout(clip:Sprite,r:Dynamic,?modes:Array<Dynamic>):String {
        var hint="";
        if(r.slots!=null && r.slots.length>0){
            var g=clip.graphics;
            g.beginFill(0x0d0d09,0.6);
            g.drawRect(0,0,516,r.height);
            g.endFill();
            for(j in 0...r.slots.length){
                var slot:Array<Dynamic>=r.slots[j];
                var sx:Int=slot[0];
                var sw:Int=slot[1];
                g.beginFill(0x534d3e,0.48);
                g.drawRoundRect(sx+1,2,sw-2,38,4);
                g.endFill();
                g.beginFill(0x212019,1);
                g.drawRoundRect(sx+2,3,sw-4,36,3);
                g.endFill();
            }
            if(r.filled!=null)for(j in 0...r.filled.length){
                var y=42+j*20;
                g.beginFill(0xa29470,0.09);
                g.drawRect(5,y,516-10,1);
                g.drawRect(44,y+3,1,14);
                g.endFill();
            }
        }
        var x=0;
        var count:Int=r.cells.length;
        var player=clip.name!=null && clip.name.indexOf("p:")==0;
        for (i in 0...count) {
            var f:TextField=i+1<clip.numChildren ? cast clip.getChildAt(i+1) : field(clip,0,0,32,14);
            var box:Array<Dynamic>=r.rects!=null && i<r.rects.length ? r.rects[i] : null;
            if(box!=null) x=box[0];
            var width:Int=box!=null ? box[2] : r.widths[i];
            var alignLeft=box==null ? i==r.left : r.hint!=null && i<2;
            var nextX=x+width;
            var alignRight=false;
            if(r.detail!=null){
                if(r.detail.header==true){
                    alignLeft=true;
                    x+=8;
                    width-=8;
                }else if(i%3==1){
                    alignLeft=true;
                    width-=18;
                }else if(i%3==2){
                    alignRight=true;
                    width-=7;
                }
            }
            var html:String=r.cells[i];
            if(html==null || html==""){
                f.visible=false;
                x=nextX;
                continue;
            }
            f.visible=true;
            var image=html.indexOf("<img")==0;
            // The field is reused for other rows when scrolling.
            f.alpha=1;
            if(box!=null && box[1]>=42 && box[0]==2){
                var roleIndex=Std.int((box[1]-42)/20);
                f.alpha=r.filled!=null && roleIndex<r.filled.length && !r.filled[roleIndex] ? 0.28 : 0.76;
            }
            f.width=width;
            f.height=box==null ? r.height+2 : box[3]+6;
            if(image) f.text="";
            f.htmlText=html;
            // Each image has a dedicated field, including the 2px Flash gutter.
            var w:Float=f.textWidth;
            var h:Float=f.textHeight;
            if(image) {
                w=dimension(html,'width="',w);
                h=dimension(html,'height="',h);
            }
            var indent=alignLeft ? 2 : 0;
            if(player && !image && w>width-4 && i>=2){
                fitText(f,width-4,10);
                var task=i-2;
                var pct:Int=task<r.bars.length ? r.bars[task] : -1;
                if(f.textWidth>width-4 && pct>=0 && modes!=null && modes[task]){
                    var style=f.getTextFormat();
                    f.text=pct+"%";
                    f.setTextFormat(style);
                }
                w=f.textWidth;
                h=f.textHeight;
            }
            if(!image && w>width-indent-4 && f.length>1){
                var original=f.text;
                if(clip.name!=null && clip.name.indexOf("set:")==0) hint=original;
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
            var center:Float=box==null ? r.height*0.5 : box[1]+box[3]*0.5;
            if(image){
                f.width=w+6;
                f.height=h+6;
                f.x=x+(width-w)*0.5-2;
                f.y=center-h*0.5-2;
            } else {
                var shift=alignLeft ? indent : Math.max(0,(width-w-4)*(alignRight ? 1 : 0.5));
                f.x=x+shift;
                f.width=width-shift;
                // FieldFont has extra space above its visible glyphs. Do
                // not clamp a negative gutter to zero on compact rows.
                if(r.bars!=null && r.bars.length>0 && !(r.signal!=0 && i==r.left)) center-=1;
                f.y=center-h*0.5-2;
                f.height=h+5;
            }
            x=nextX;
        }
        for(i in (count+1)...clip.numChildren) clip.getChildAt(i).visible=false;
        return hint;
    }
}
