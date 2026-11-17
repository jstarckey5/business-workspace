"""Entry point behind the generated `eng` wrapper (python -I: no script dir on sys.path)."""
import pathlib
import sys

_lib = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_lib), str(_lib.parent / "vendor")]

from bwlib.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
