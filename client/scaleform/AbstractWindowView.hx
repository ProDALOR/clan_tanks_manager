// Interface supplied by the Scaleform lobby at runtime.
@:native("net.wg.infrastructure.base.AbstractWindowView")
extern class AbstractWindowView extends flash.display.MovieClip {
    public function new():Void;
    public function setSize(w:Float, h:Float):Void;
    public var window(default,never):Dynamic;
}
