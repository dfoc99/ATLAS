"""Download one arXiv PDF into the project's pdfs directory."""

import argparse
from pathlib import Path
from urllib.request import Request, urlopen


DEFAULT_URL = "https://arxiv.org/pdf/2501.02842v1"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", default=DEFAULT_URL)
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()

    arxiv_id = args.url.rstrip("/").split("/")[-1].removesuffix(".pdf")
    output = args.output or Path(__file__).parent / "pdfs" / f"{arxiv_id}.pdf"
    output.parent.mkdir(parents=True, exist_ok=True)

    # if output.exists() and output.stat().st_size > 0:
    #     print(f"Already exists: {output}")
    #     return

    request = Request(args.url, headers={"User-Agent": "ATLAS arXiv downloader"})
    with urlopen(request, timeout=60) as response:
        print(response)
        output.write_bytes(response.read())

    print(f"Downloaded: {output}")


if __name__ == "__main__":
    main()