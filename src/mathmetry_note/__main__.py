"""서버 켜기: `mathmetry-note` 또는 `python -m mathmetry_note`."""
import sys

from mathmetry_note import __version__


def main() -> int:
    if "--version" in sys.argv[1:]:
        print("mathmetry-note", __version__)
        return 0
    from mathmetry_note import server
    return server.main()


if __name__ == "__main__":
    sys.exit(main())
