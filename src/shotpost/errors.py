"""What stops a command, said in one line."""

import sys


class Problem(Exception):
    """Something the person has to fix, with a message that says what. Other code can catch it."""


def missing(what, extra):
    """The Problem for a feature whose optional packages aren't installed."""
    return Problem(f'{what} needs more packages. Install shotpost again, with the extra "{extra}" or "all"')


def one_line(main):
    """Run main() and show a Problem as one line instead of a traceback."""
    try:
        main()
    except Problem as e:
        sys.exit(str(e))
