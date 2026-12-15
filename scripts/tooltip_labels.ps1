# Regenerate the fixed-size Scaleform label textures on Windows.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$dir = Join-Path $PSScriptRoot '../client/tooltip'
[void][IO.Directory]::CreateDirectory($dir)

function New-TooltipLabel($key, $text, $width, $height, $size, $color, $badge=$false) {
    $bmp = [Drawing.Bitmap]::new(2*$width, 2*$height)
    $g = [Drawing.Graphics]::FromImage($bmp)
    $g.ScaleTransform(2,2)
    $g.TextRenderingHint = 'AntiAliasGridFit'
    $font = [Drawing.Font]::new('Arial', $size, $(if ($badge) {'Bold'} else {'Regular'}), 'Pixel')
    $brush = [Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml($color))
    $fmt = [Drawing.StringFormat]::new()
    $fmt.LineAlignment = 'Center'
    if ($key -like 'digit*') { $fmt.Alignment = 'Center' }
    $fmt.FormatFlags = 'NoWrap, NoClip'
    if ($badge) {
        $fmt.Alignment = 'Center'
        $g.FillRectangle($brush, 0, 10, $width, 22)
        $brush.Color = [Drawing.ColorTranslator]::FromHtml('#14141A')
    }
    $g.DrawString($text, $font, $brush, [Drawing.RectangleF]::new(0,0,$width,$height), $fmt)
    $bmp.Save((Join-Path $dir "$key.png"), [Drawing.Imaging.ImageFormat]::Png)
    foreach ($item in @($fmt,$brush,$font,$g,$bmp)) { $item.Dispose() }
}

@{optDevices='Оборудование'; consumables='Снаряжение'; shells='Боекомплект'; battleBoosters='Инструкция'}.GetEnumerator() | ForEach-Object {
    New-TooltipLabel $_.Key $_.Value 116 42 14 '#C0C9D8'
}
@{commander='Командир';gunner='Наводчик';driver='Механик-водитель';radioman='Радист';loader='Заряжающий'}.GetEnumerator() | ForEach-Object {
    New-TooltipLabel $_.Key $_.Value 116 28 12 '#EDF1F7'
}
New-TooltipLabel blank '' 4 4 10 '#FFFFFF'
New-TooltipLabel bond 'БОН' 34 42 11 '#BE8CFF' $true
New-TooltipLabel trophy 'ТР' 34 42 13 '#FFA3CE' $true
New-TooltipLabel trophyUp 'ТР+' 34 42 12 '#FF79C1' $true
foreach ($i in 1..3) { New-TooltipLabel "exp$i" "Т$i" 34 42 14 '#FFCD53' $true }
foreach ($i in 0..9) { New-TooltipLabel "digit$i" "$i" 14 42 14 '#F3F5F8' }
