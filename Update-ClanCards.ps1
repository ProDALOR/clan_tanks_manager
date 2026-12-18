param([string]$GameDir)
$ErrorActionPreference='Stop'

function Get-CtmGameVersion([string]$Root) {
    foreach ($name in 'paths.xml','version.xml') {
        $path=Join-Path $Root $name
        if (!(Test-Path -LiteralPath $path -PathType Leaf)) {continue}
        $xml=New-Object System.Xml.XmlDocument
        $xml.XmlResolver=$null
        try {$xml.Load($path)} catch [System.Xml.XmlException] {continue}
        if ($name -eq 'paths.xml') {
            $versions=@(foreach ($node in $xml.SelectNodes('//Paths/Path')) {
                if ($node.InnerText.Trim().Replace('\','/') -match '^(?:\./)?mods/([0-9]+(?:\.[0-9]+){2,3})/?$') {$Matches[1]}
            })
            $versions=@($versions | Select-Object -Unique)
            if ($versions.Count -eq 1) {return $versions[0]}
        } else {
            $node=$xml.SelectSingleNode('//version')
            if ($node -and $node.InnerText.Trim() -match '^(?:v\.?\s*)?([0-9]+(?:\.[0-9]+){2,3})(?=\s|#|$)') {return $Matches[1]}
        }
    }
    $base=Join-Path $Root 'mods'
    if (Test-Path -LiteralPath $base -PathType Container) {
        $dirs=@(Get-ChildItem -LiteralPath $base -Directory | Where-Object {$_.Name -match '^[0-9]+(?:\.[0-9]+){2,3}$'})
        if ($dirs.Count -eq 1) {return $dirs[0].Name}
    }
    throw 'Cannot determine game version. Check paths.xml or version.xml in the game root.'
}

if (!$GameDir) {$GameDir=(Read-Host 'Game folder').Trim().Trim('"')}
$GameDir=(Get-Item -LiteralPath $GameDir).FullName
$gameDirs=@($GameDir,(Join-Path $GameDir 'win64'),(Join-Path $GameDir 'win32'))
$game=Get-Process | Where-Object {$_.Id -ne $PID -and $_.MainWindowHandle -and $_.Path -and ($gameDirs -contains [IO.Path]::GetDirectoryName($_.Path))}
if ($game) {Write-Output 'Waiting for game to close'; Wait-Process -InputObject $game}
$version=Get-CtmGameVersion $GameDir
$mods=Join-Path $GameDir "mods\$version"
$source=$null
foreach ($dir in $PSScriptRoot,(Join-Path $PSScriptRoot 'dist'),(Join-Path $PSScriptRoot 'server\dist')) {
    if (!(Test-Path -LiteralPath $dir -PathType Container)) {continue}
    $file=Get-ChildItem -LiteralPath $dir -File -Filter 'clan.cards_*.mtmod' |
        Where-Object {$_.Name -match '^clan\.cards_\d+\.\d+\.\d+\.mtmod$'} |
        Sort-Object {[version]($_.BaseName.Substring(11))} -Descending | Select-Object -First 1
    if ($file) {$source=$file.FullName; break}
}
if (!$source) {throw 'No CTM package found'}
$package=$file.Name
$modVersion=[version]($file.BaseName.Substring(11))
$hash=(Get-FileHash -LiteralPath $source).Hash
$dest=Join-Path $mods $package
[IO.Directory]::CreateDirectory($mods) | Out-Null
$previous=@(Get-ChildItem -LiteralPath $mods -File -Filter 'clan.cards_*.mtmod' | Where-Object {$_.Name -match '^clan[.]cards_[0-9]+[.][0-9]+[.][0-9]+[.]mtmod$' -and [version]($_.BaseName.Substring(11)) -lt $modVersion})
if (Test-Path -LiteralPath $dest) {
    if ((Get-FileHash -LiteralPath $dest).Hash -ne $hash) {throw 'Different package already installed'}
}
$config='mods\configs\clan_cards.json'
$settings=Join-Path $PSScriptRoot $config
$target=Join-Path $GameDir $config
if ((Test-Path -LiteralPath $settings) -and !(Test-Path -LiteralPath $target)) {
    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target)) | Out-Null
    [IO.File]::Copy($settings,$target,$false)
}
$backups=@()
try {
    foreach ($item in $previous) {
        $backup=$item.Name+'.bak'
        if (Test-Path -LiteralPath (Join-Path $mods $backup)) {$backup=$item.Name+'.'+[guid]::NewGuid().ToString('N')+'.bak'}
        Rename-Item -LiteralPath $item.FullName -NewName $backup
        $backups+=@{Original=$item.Name; Backup=(Join-Path $mods $backup)}
    }
    if (!(Test-Path -LiteralPath $dest)) {
        $temp=$dest+'.'+[guid]::NewGuid().ToString('N')+'.tmp'
        [System.IO.File]::Copy($source,$temp,$false)
        if ((Get-FileHash -LiteralPath $temp).Hash -ne $hash) {throw 'Copy verification failed'}
        Rename-Item -LiteralPath $temp -NewName $package
    }
} catch {
    foreach ($item in $backups) {Rename-Item -LiteralPath $item.Backup -NewName $item.Original}
    throw
}
# Keep the latest prior working package only after the new copy is verified.
if ((Get-FileHash -LiteralPath $dest).Hash -ne $hash) {throw 'Installed package verification failed'}
$copies = Get-ChildItem -LiteralPath $mods -File -Filter 'clan.cards_*.bak' |
    Where-Object { $_.Name -match '^clan[.]cards_[0-9]+[.][0-9]+[.][0-9]+[.]mtmod([.](?:[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}))?[.]bak$' } |
    Sort-Object -Property @{Expression={[version]($_.Name.Substring(11) -replace '[.]mtmod.*$','')};Descending=$true}, @{Expression={$_.Name -like '*.mtmod.bak'};Descending=$true}, @{Expression='LastWriteTime';Descending=$true}
$archive = Join-Path (Resolve-Path -LiteralPath $GameDir).Path 'CTM-backups'
foreach ($copy in ($copies | Select-Object -Skip 1)) {
    try {
        if (!(Test-Path -LiteralPath $archive)) {New-Item -Path $archive -ItemType Directory | Out-Null}
        if ((Get-Item -LiteralPath $archive).Attributes -band [IO.FileAttributes]::ReparsePoint) {throw 'Unexpected backup link'}
        Move-Item -LiteralPath $copy.FullName -Destination $archive
    } catch {Write-Warning $_.Exception.Message}
}
Write-Output "Clan Tanks Manager $modVersion installed and verified in $mods"
