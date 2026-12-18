# Regenerate the fixed-size Scaleform label textures on Windows.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$dir = Join-Path $PSScriptRoot '../client/tooltip'
[void][IO.Directory]::CreateDirectory($dir)

function New-TooltipLabel($key, $text, $size, $color) {
    $bmp = [Drawing.Bitmap]::new(68, 84)
    $g = [Drawing.Graphics]::FromImage($bmp)
    $g.ScaleTransform(2,2)
    $g.TextRenderingHint = 'AntiAliasGridFit'
    $font = [Drawing.Font]::new('Arial', $size, 'Bold', 'Pixel')
    $brush = [Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml($color))
    $fmt = [Drawing.StringFormat]::new()
    $fmt.LineAlignment = 'Center'
    $fmt.FormatFlags = 'NoWrap, NoClip'
    $fmt.Alignment = 'Center'
    $g.FillRectangle($brush, 0, 10, 34, 22)
    $brush.Color = [Drawing.ColorTranslator]::FromHtml('#14141A')
    $g.DrawString($text, $font, $brush, [Drawing.RectangleF]::new(0,0,34,42), $fmt)
    $bmp.Save((Join-Path $dir "$key.png"), [Drawing.Imaging.ImageFormat]::Png)
    foreach ($item in @($fmt,$brush,$font,$g,$bmp)) { $item.Dispose() }
}

New-TooltipLabel bond 'БОН' 11 '#BE8CFF'
New-TooltipLabel trophy 'ТР' 13 '#FFA3CE'
New-TooltipLabel trophyUp 'ТР+' 12 '#FF79C1'
foreach ($i in 1..3) { New-TooltipLabel "exp$i" "Т$i" 14 '#FFCD53' }
