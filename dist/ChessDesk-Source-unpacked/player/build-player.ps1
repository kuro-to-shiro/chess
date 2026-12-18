$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$package = Join-Path $projectRoot 'build/webview2.nupkg'
$output = Join-Path $projectRoot 'build/music'
$page = Join-Path $output 'page'
New-Item -ItemType Directory -Path $page -Force | Out-Null
if (-not (Test-Path -LiteralPath $package)) {
    $url = 'https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.4402.50/microsoft.web.webview2.1.0.4402.50.nupkg'
    Invoke-WebRequest -Uri $url -OutFile $package
}
if ((Get-FileHash -LiteralPath $package).Hash -ne 'CE932A5FC2E49A050839434EEC3D31F8FF0B7CB8E2FFCC79CB541B256F4B1F2B') {
    throw 'WebView2 SDK checksum mismatch.'
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [System.IO.Compression.ZipFile]::OpenRead($package)
try {
    foreach ($path in 'lib/net462/Microsoft.Web.WebView2.Core.dll', 'runtimes/win-x64/native/WebView2Loader.dll') {
        $entry = $archive.GetEntry($path)
        [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, (Join-Path $output $entry.Name), $true)
    }
} finally {
    $archive.Dispose()
}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'index.html') -Destination $page
$compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
& $compiler /nologo /target:winexe /platform:x64 /optimize+ "/out:$output/Player.exe" `
    "/reference:$output/Microsoft.Web.WebView2.Core.dll" `
    /reference:System.Windows.Forms.dll /reference:System.Drawing.dll (Join-Path $PSScriptRoot 'Player.cs')
if ($LASTEXITCODE -ne 0) { throw 'Could not build the music player.' }
