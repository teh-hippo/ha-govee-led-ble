import sys
from pathlib import Path

from tools.site import ROOT, build

build(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".build" / "site")
