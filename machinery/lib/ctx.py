"""Entry point behind the generated `ctx` wrapper (python -I: no script dir on sys.path). The dedicated context-shop binary
(spec 05a): it imports `bwlib.ctxmain` and nothing else of `eng`, so no other `eng` form is reachable through it."""
import pathlib
import sys

sys.dont_write_bytecode = True  # keep the control plane free of generated files

_lib = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(_lib), str(_lib.parent / "vendor")]

from bwlib.ctxmain import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
