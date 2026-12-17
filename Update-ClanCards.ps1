param([string]$GameDir='C:\Games\Tanki')
$ErrorActionPreference='Stop'
$mods = Join-Path $GameDir 'mods\1.47.0.0'
if (!(Test-Path -LiteralPath $mods -PathType Container)) {throw 'Expected Tanki 1.47.0.0'}
$package='clan.cards_0.6.64.mtmod'
$source=Join-Path $PSScriptRoot "dist\$package"
if (!(Test-Path -LiteralPath $source)) {$source=Join-Path $PSScriptRoot $package}
if (!(Test-Path -LiteralPath $source)) {$source=Join-Path $PSScriptRoot "mods\1.47.0.0\$package"}
$hash=(Get-FileHash -LiteralPath $source).Hash
$dest=Join-Path $mods $package
$game=Get-Process -Name Tanki -ErrorAction SilentlyContinue | Where-Object {$_.Path -like "$GameDir\*"}
if ($game) {Write-Output 'Waiting for Tanki to close'; Wait-Process -InputObject $game}
$previous=@(Get-ChildItem -LiteralPath $mods -File -Filter 'clan.cards_*.mtmod' | Where-Object {$_.Name -match '^clan[.]cards_0[.][0-6][.][0-9]+[.]mtmod$' -and [version]($_.BaseName.Substring(11)) -lt [version]'0.6.64'})
if (Test-Path -LiteralPath $dest) {
    if ((Get-FileHash -LiteralPath $dest).Hash -ne $hash) {throw 'Different package already installed'}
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
    Where-Object { $_.Name -match '^clan[.]cards_0[.]6[.][0-9]+[.]mtmod([.](?:[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}))?[.]bak$' } |
    Sort-Object -Property @{Expression={[version]($_.Name.Substring(11) -replace '[.]mtmod.*$','')};Descending=$true}, @{Expression={$_.Name -like '*.mtmod.bak'};Descending=$true}, @{Expression='LastWriteTime';Descending=$true}
$archive = Join-Path (Resolve-Path -LiteralPath $GameDir).Path 'CTM-backups'
foreach ($copy in ($copies | Select-Object -Skip 1)) {
    try {
        if (!(Test-Path -LiteralPath $archive)) {New-Item -Path $archive -ItemType Directory | Out-Null}
        if ((Get-Item -LiteralPath $archive).Attributes -band [IO.FileAttributes]::ReparsePoint) {throw 'Unexpected backup link'}
        Move-Item -LiteralPath $copy.FullName -Destination $archive
    } catch {Write-Warning $_.Exception.Message}
}
Write-Output 'Clan Tanks Manager 0.6.64 installed and verified'
