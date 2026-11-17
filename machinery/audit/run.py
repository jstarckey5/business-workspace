"""The weekly audit without the `eng` wrapper: `python3 -I machinery/audit/run.py [--budgets | --no-record]`.

Same behaviour as `eng audit` (spec 03). Useful before a control-plane change merges and on a machine where `setup.sh`
has not written the wrapper yet.
"""
import pathlib
import sys

sys.dont_write_bytecode = True
_lib = pathlib.Path(__file__).resolve().parents[1] / "lib"
sys.path[:0] = [str(_lib), str(_lib.parent / "vendor")]

from bwlib import cli  # noqa: E402

if __name__ == "__main__":
    sys.exit(cli.main(["audit", *sys.argv[1:]]))
