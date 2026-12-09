"""kiwi-hotspot — a Wi-Fi hotspot whose devices go through one kiwi-proxy exit.

This package is the user part: the command and the window. The root part is
daemon/kiwi-hotspotd, which they ask over the system bus.
"""

from pathlib import Path

from .kit import AppInfo

__version__ = "0.1.5"
APP = "kiwi-hotspot"
# The GTK application's id. The desktop entry and the icon are named after it,
# which is how GNOME on Wayland connects the window to its entry.
APP_ID = "eu.kiwinetwork.KiwiHotspot"
NAME = "Kiwi Hotspot"
HOMEPAGE = "https://github.com/derlocke-ng/kiwi-hotspot"

# install.sh puts data/ next to the package; in a checkout it is two levels up.
_HERE = Path(__file__).resolve().parent
_DATA = next(
    (d for d in (_HERE.parent / "data", _HERE.parent.parent / "data") if d.is_dir()), _HERE
)

INFO = AppInfo(
    app=APP,
    app_id=APP_ID,
    name=NAME,
    version=__version__,
    description="Wi-Fi hotspot whose devices go through one kiwi-proxy exit",
    homepage=HOMEPAGE,
    docs=f"{HOMEPAGE}/blob/main/docs/README.md",
    glyph="network",
    stock_colorway="kiwi",
    stock_icon=_DATA / f"{APP_ID}.svg",
)
