class PanelPlacementTest {
    static function main(){
        var left=PanelPlacement.choose(1920,1080,448,508,[1300,100,508,556],42,[]);
        if(left.x!=848 || left.y!=176) throw "left placement";
        var right=PanelPlacement.choose(1920,1080,448,508,[20,400,508,556],315,[]);
        if(right.x!=580 || right.y!=572) throw "right placement and bottom edge";
        var second=PanelPlacement.choose(1920,1080,448,508,[600,20,508,556],21,[[1160,54,508,448]]);
        if(second.x!=148 || second.y!=75) throw "free side";
        var small=PanelPlacement.choose(980,540,448,508,[424,0,508,556],300,[]);
        if(small.x!=0 || small.y!=32) throw "narrow screen";
    }
}
