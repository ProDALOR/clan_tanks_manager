class PanelPlacementTest {
    static function main(){
        for(sw in [420,947,1366,1920])for(sh in [220,696,1080]){
            for(x in 0...sw+1)for(y in [0,Std.int(sh/2),sh-20]){
                var p=PanelPlacement.preview(sw,sh,532,296,x,y,y+20);
                if(p.scale<=0 || p.scale>1 || p.x<5 || p.y<5 ||
                   p.x+532*p.scale>sw-4.99 || p.y+296*p.scale>sh-4.99)
                    throw "preview outside viewport";
            }
        }
        // Prefer the right even if both sides have room. Switch only at the edge.
        for(screen in [947,1366,1920]){
            var lastRight=screen-532-12-5;
            if(PanelPlacement.preview(screen,696,532,158,lastRight,447,467).x!=lastRight+12)
                throw "right cursor gap";
            var x=screen-25;
            var tip=PanelPlacement.preview(screen,696,532,158,x,447,467);
            if(tip.x+532!=x-12 || tip.y<467)throw "left cursor gap";
            if(PanelPlacement.preview(screen,696,532,260,x,447,467).y+260>=447)
                throw "tall preview must open above row";
        }
        if(PanelPlacement.preview(947,696,532,158,430,447,467).x!=410 ||
           PanelPlacement.preview(947,696,532,158,500,447,467).x!=5)
            throw "clamp on the roomier side when neither side fits";
        for(scale in [1.0,1.25,1.5,2.0]){
            var x=PanelPlacement.launcherLeft(0,148/scale,140/scale,298/scale,440/scale);
            if(Math.abs(x*scale-448)>scale/2) throw "launcher spacing at scale "+scale;
        }
        for(scale in [1.0,1.25,1.5,2.0]){
            var w=105/scale;
            var gap=PanelPlacement.launcherGap(14/scale,126/scale,w);
            var x=PanelPlacement.launcherLeft(14/scale,126/scale,w,238/scale,343/scale);
            var tab=350/scale;
            var moved=tab+PanelPlacement.tabOffset(tab,x,w,gap);
            if(Math.abs(moved*scale-462)>scale)throw "chat spacing";
            if(PanelPlacement.tabOffset(moved,x,w,gap)!=0)throw "chat offset accumulated";
            if(PanelPlacement.tabOffset(600/scale,x,w,gap)!=0)throw "free space shifted";
        }
        if(PanelPlacement.launcherLeft(13,126,106,238,344)!=351) throw "native button gap";
        if(PanelPlacement.launcherLeft(0,50,50,100,150)!=150) throw "extra launcher padding";
        if(PanelPlacement.launcherLeft(0,54,50,-1,-1)!=162) throw "missing chat anchor";
        if(PanelPlacement.TRACK+2>PanelPlacement.SIDE_PAD) throw "scroll gutter";
        if(36+15*26!=27+19*21) throw "list bottoms";
        if(PanelPlacement.contentHeight(false,36+26)!=68) throw "single tank height";
        if(PanelPlacement.contentHeight(true,36+15*26)!=432) throw "full page height";
        if(PanelPlacement.contentHeight(false,36+2*(26+143))!=380) throw "two expanded tanks";
        // The same 148-tank garage at two scroll positions. The next kit
        // cannot fit after a four-person and a three-person crew.
        if(PanelPlacement.contentHeight(false,6+4*21)!=96) throw "compact roster";
        for(bottom in [38+148+128,38+128+10*25,36+15*26]){
            if(PanelPlacement.contentHeight(true,bottom)!=432) throw "garage height changed on scroll";
        }
        var left=PanelPlacement.choose(1920,1080,568,508,[1300,100,508,568],42,[]);
        if(left.x!=728 || left.y!=176) throw "left placement";
        var right=PanelPlacement.choose(1920,1080,568,508,[20,400,508,568],315,[]);
        if(right.x!=592 || right.y!=572) throw "right placement and bottom edge";
        var second=PanelPlacement.choose(1920,1080,568,508,[600,20,508,568],21,[[1172,54,508,568]]);
        if(second.x!=28 || second.y!=75) throw "free side";
        var below=PanelPlacement.choose(1085,540,568,144,[522,12,146,568],21,[]);
        if(below.y!=162 || below.x!=517) throw "garage should clear compact roster";
        var above=PanelPlacement.choose(1085,540,568,144,[522,360,146,568],21,[]);
        if(above.y!=212 || above.x!=517) throw "garage above roster";
        var small=PanelPlacement.choose(980,540,568,508,[424,0,508,568],300,[]);
        if(small.x!=0 || small.y!=32) throw "narrow screen";
    }
}
