"""Write the README banner, app icon, and refreshed brand stills."""

from __future__ import annotations

from pathlib import Path

from freefall.visuals import make_banner, make_icon


def main() -> None:
    assets = Path("assets")
    assets.mkdir(exist_ok=True)
    banner = make_banner()
    banner.save(assets / "banner.jpg", quality=88, optimize=True)
    icon = make_icon(256)
    icon.save(assets / "icon.png")
    icon.save(assets / "icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
    print("wrote assets/banner.jpg, assets/icon.png, assets/icon.ico")


if __name__ == "__main__":
    main()
