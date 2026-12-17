class PanelPlacementTest {
    static function main(){
        for(scale in [1.0,1.25,1.5,2.0]){
            var x=PanelPlacement.launcherLeft(0,148/scale,140/scale,298/scale,440/scale);
            if(Math.abs(x*scale-448)>scale/2) throw "launcher spacing at scale "+scale;
        }
        if(PanelPlacement.launcherLeft(13,126,106,238,344)!=351) throw "native button gap";
        if(PanelPlacement.launcherLeft(0,50,50,100,150)!=150) throw "extra launcher padding";
        if(PanelPlacement.launcherLeft(0,54,50,-1,-1)!=162) throw "missing chat anchor";
        if(PanelPlacement.contentHeight(false,true,false,38+25)!=69) throw "single tank height";
        if(PanelPlacement.contentHeight(false,true,true,38+375)!=432) throw "full page height";
        if(PanelPlacement.contentHeight(false,true,false,38+2*(25+143))!=380) throw "two expanded tanks";
        // The same 148-tank garage at two scroll positions. The next kit
        // cannot fit after a four-person and a three-person crew.
        var players=PanelPlacement.contentHeight(true,true,false,27);
        for(bottom in [38+148+128,38+128+10*25,38+375]){
            if(PanelPlacement.contentHeight(false,true,true,bottom)!=players) throw "garage height changed on scroll";
        }
        var left=PanelPlacement.choose(1920,1080,568,508,[1300,100,508,568],42,[]);
        if(left.x!=728 || left.y!=176) throw "left placement";
        var right=PanelPlacement.choose(1920,1080,568,508,[20,400,508,568],315,[]);
        if(right.x!=592 || right.y!=572) throw "right placement and bottom edge";
        var second=PanelPlacement.choose(1920,1080,568,508,[600,20,508,568],21,[[1172,54,508,568]]);
        if(second.x!=28 || second.y!=75) throw "free side";
        var small=PanelPlacement.choose(980,540,568,508,[424,0,508,568],300,[]);
        if(small.x!=0 || small.y!=32) throw "narrow screen";
    }
}
