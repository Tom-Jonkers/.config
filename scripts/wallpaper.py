import sys
import subprocess
from pathlib import Path
from colorthief import ColorThief

imagePath = sys.argv[1]
configPath = Path(imagePath + ".config")

# GENERATING CONFIG

if not configPath.exists():
    print("File does not exist, generating config")

    ct = ColorThief(imagePath)
    # Get 16 colors for plenty of raw material
    raw_palette = ct.get_palette(color_count=16, quality=1)
    print(raw_palette)

# APPLY CONFIG


subprocess.Popen("ls", shell=True)

