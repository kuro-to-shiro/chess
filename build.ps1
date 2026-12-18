$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
& .\player\build-player.ps1
& .\.venv\Scripts\python.exe generate_icons.py
if ($LASTEXITCODE -ne 0) { throw 'Icon generation failed.' }
if (-not (Test-Path -LiteralPath 'assets/stockfish.exe')) {
    $stockfishArchive = 'vendor/stockfish-sf19.zip'
    if (-not (Test-Path -LiteralPath $stockfishArchive)) {
        throw 'Missing assets/stockfish.exe. See README.md for the verified official download.'
    }
    $archiveHash = (Get-FileHash -LiteralPath $stockfishArchive -Algorithm SHA256).Hash.ToLower()
    if ($archiveHash -ne '3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7') {
        throw 'Stockfish checksum mismatch.'
    }
    Expand-Archive -LiteralPath $stockfishArchive -DestinationPath vendor/sf19 -Force
    Copy-Item -LiteralPath 'vendor/sf19/stockfish/stockfish-windows-x86-64-universal.exe' -Destination assets/stockfish.exe
}
$pythonBase = & .\.venv\Scripts\python.exe -c 'import sys; print(sys.base_prefix)'
if ($LASTEXITCODE -ne 0) { throw 'Could not locate the base Python installation.' }
$pythonLibraryBin = Join-Path $pythonBase 'Library/bin'
$originalPath = $env:PATH
try {
    # Conda stores Tk and Python extension dependencies outside its DLLs directory.
    if (Test-Path -LiteralPath $pythonLibraryBin -PathType Container) {
        $env:PATH = "$pythonLibraryBin;$originalPath"
    }
    & .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name ChessDesk --icon assets/chess.ico --add-binary 'assets/stockfish.exe;assets' --add-data 'assets/chess.ico;assets' --add-data 'assets/desk.png;assets' --add-data 'assets/icons;assets/icons' --add-data 'build/music;music' --add-data 'licenses;licenses' --add-data 'LICENSE;.' --add-data 'THIRD_PARTY_NOTICES.txt;.' --collect-all chess app.py
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed.' }
} finally {
    $env:PATH = $originalPath
}
Copy-Item -LiteralPath README.md -Destination dist/README.md
Copy-Item -LiteralPath THIRD_PARTY_NOTICES.txt -Destination dist/THIRD_PARTY_NOTICES.txt
Copy-Item -LiteralPath LICENSE -Destination dist/LICENSE.txt
Write-Output 'Built dist/ChessDesk.exe'
