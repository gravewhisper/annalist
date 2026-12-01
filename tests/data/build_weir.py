import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_ladder import read_chapters, write_epub

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "weir-src"
EPUB = ROOT / "weir.epub"
TITLE = "The Weir Lamps"
BOOK_ID = "urn:uuid:6e2d9a41-7b3c-4f80-a1d5-c94e2b7f0a63"


def main():
    chapters = read_chapters(SRC)
    write_epub(chapters, EPUB, TITLE, BOOK_ID)
    print(f"wrote {EPUB.name} for {len(chapters)} chapters")


if __name__ == "__main__":
    main()
