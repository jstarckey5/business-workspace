"""The /dev/tty challenge: show what is about to be recorded, ask for a typed code, compare exactly.

Two handles, one to read and one to write (ADR 0005 bug 1): on the pinned Python 3.13 / macOS,
`open("/dev/tty", "r+")` raises `io.UnsupportedOperation: File or stream is not seekable` even WITH a controlling
terminal (and `io.UnsupportedOperation` is an `OSError`, so a caller catching `OSError` reported "no terminal" to
a person who had one). The opener is a parameter so tests inject files; there is no environment switch.

A typed challenge is a friendly prompt and accident protection: whoever owns the pty can answer it. The control is
the OS write-deny (DESIGN 2.6).
"""
TTY_PATH = "/dev/tty"
NEXT_TERMINAL = "Next: run this yourself in a terminal window, not through an agent or a pipe."


class TerminalError(Exception):
    pass


class Tty:
    def __init__(self, rd, wr):
        self.rd, self.wr = rd, wr

    def say(self, text):
        self.wr.write(text if text.endswith("\n") else text + "\n")
        self.wr.flush()

    def ask(self, text):
        self.wr.write(text)
        self.wr.flush()
        line = self.rd.readline()
        if line == "":
            raise TerminalError("the terminal ended before an answer was typed. " + NEXT_TERMINAL)
        return line.strip()

    def close(self):
        for h in (self.rd, self.wr):
            try:
                h.close()
            except OSError:
                pass


def open_tty(opener=open):
    """A Tty on the controlling terminal, or TerminalError (with `Next:`) when there is none."""
    rd = None
    try:
        rd = opener(TTY_PATH, "r")
        wr = opener(TTY_PATH, "w")
    except OSError:  # includes io.UnsupportedOperation
        if rd is not None:
            try:
                rd.close()
            except OSError:
                pass
        raise TerminalError("there is no controlling terminal to ask on. " + NEXT_TERMINAL) from None
    return Tty(rd, wr)


def challenge(tty, summary_lines, expected, question):
    """Show the summary, ask `question`, and return True only if the typed line equals `expected` exactly. One try."""
    for line in summary_lines:
        tty.say(line)
    return tty.ask(question) == expected
