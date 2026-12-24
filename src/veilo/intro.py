"""What people see when they type `veilo` on its own."""

from rich.console import Group, RenderableType
from rich.table import Table
from rich.text import Text

from veilo import __version__

LOGO = r"""
__     __   _ _
\ \   / /__(_) | ___
 \ \ / / _ \ | |/ _ \
  \ V /  __/ | | (_) |
   \_/ \___|_|_|\___/"""

START = (
    ("veilo demo", "See it work on made-up data"),
    ("veilo scan .", "Check the files in this folder"),
    ("veilo logs app.log", "Check a log file of any size"),
    ("veilo redact data -m mask -o new", "Make a copy with values hidden"),
    ("veilo init", "Create settings files here"),
    ("veilo --help", "See every command"),
)


def intro() -> RenderableType:
    commands = Table.grid(padding=(0, 3))
    for command, meaning in START:
        commands.add_row(Text(f"  {command}", style="cyan"), meaning)
    return Group(
        Text(LOGO, style="bold green"),
        Text(f"\nFinds Indian personal data before it leaks.  Version {__version__}\n"),
        "It looks for Aadhaar, PAN, GSTIN, UPI, IFSC, mobile numbers and pincodes",
        "in code, logs and databases. Everything runs on this computer, and found",
        "values are always masked.\n",
        Text("Start here", style="bold"),
        commands,
        Text("\nAn engineering aid, not legal advice.", style="dim"),
    )
