class PanelPlacementTest {
    static function main(){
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
        if(PanelPlacement.contentHeight(false,38+25)!=69) throw "single tank height";
        if(PanelPlacement.contentHeight(true,38+375)!=432) throw "full page height";
        if(PanelPlacement.contentHeight(false,38+2*(25+143))!=380) throw "two expanded tanks";
        // The same 148-tank garage at two scroll positions. The next kit
        // cannot fit after a four-person and a three-person crew.
        if(PanelPlacement.contentHeight(false,6+4*21)!=96) throw "compact roster";
        for(bottom in [38+148+128,38+128+10*25,38+375]){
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
