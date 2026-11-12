#!/usr/bin/env python3
import subprocess
import sys
from pathlib import Path


# Omarchy installs the agent CLIs at their latest release and updates them every
# four hours, so CI checks the config against the latest release too.
for tool in sys.argv[1:]:
    subprocess.run(["mise", "install", f"{tool}@latest"], stdout=sys.stderr, check=True)
    binary = subprocess.run(["mise", "which", "--tool", f"{tool}@latest", tool],
                            capture_output=True, text=True, check=True).stdout.strip()
    print(Path(binary).parent)
