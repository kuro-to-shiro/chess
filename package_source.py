"""Package corresponding sources and original third-party distributions."""
from pathlib import Path
import shutil
import zipfile

root = Path(__file__).resolve().parent
output = root / "dist"
output.mkdir(exist_ok=True)
with zipfile.ZipFile(output / "ChessDesk-Source.zip", "w", compression=zipfile.ZIP_DEFLATED) as bundle:
    for name in ["app.py", "desktop_ui.py", "board_ui.py", "replay.py", "replay_ui.py", "endgame.py", "endgame_ui.py", "generate_icons.py", "game.py", "engine_service.py", "training.py", "brilliant.py", "README.md", "requirements.txt",
                 "build.ps1", "package_source.py", "LICENSE", "THIRD_PARTY_NOTICES.txt", "assets/chess.ico",
                 "music.py", "desk_theme.py", "guide_ui.py", "assets/desk.png"]:
        bundle.write(root / name, name)
    for directory in ("tests", "licenses", "player"):
        for path in (root / directory).rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                bundle.write(path, path.relative_to(root))
    for path in (root / "assets" / "icons").glob("*.png"):
        bundle.write(path, path.relative_to(root))
    for name in ("stockfish-sf19.zip", "chess-1.11.2.tar.gz"):
        bundle.write(root / "vendor" / name, "vendor/" + name, compress_type=zipfile.ZIP_STORED)
shutil.copytree(root / "licenses", output / "licenses", dirs_exist_ok=True)
print(output / "ChessDesk-Source.zip")
