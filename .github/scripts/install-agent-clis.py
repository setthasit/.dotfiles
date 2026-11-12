#!/usr/bin/env python3
import subprocess
import sys
from pathlib import Path

from ci_common import mise_pin


for tool in sys.argv[1:]:
    pinned = f"{tool}@{mise_pin(tool)}"
    subprocess.run(["mise", "install", pinned], stdout=sys.stderr, check=True)
    binary = subprocess.run(["mise", "which", "--tool", pinned, tool],
                            capture_output=True, text=True, check=True).stdout.strip()
    print(Path(binary).parent)
