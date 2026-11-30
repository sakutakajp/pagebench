"""Verify the exact change to the launcher bytes before entering the service."""
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREVIOUS = "a82ce2eff45b89a40d75dac6be637bc57e3b254aedc3e19e26d55628145f1c79"
ORIGINAL_END = b'"--disable-component-extensions-with-background-pages",NULL};'
FEATURE_END = b'"--disable-component-extensions-with-background-pages","--disable-features=InitialWebUI",NULL};'


def valid(previous, candidate):
    return (sha256(previous).hexdigest() == PREVIOUS and previous.count(ORIGINAL_END) == 1
            and candidate == previous.replace(ORIGINAL_END, FEATURE_END))


def main():
    previous = (HERE.parent / "component-group" / "inside.c").read_bytes()
    candidate = (HERE / "inside.c").read_bytes()
    passed = valid(previous, candidate) and all(
        not valid(previous, other) for other in (
            previous, candidate.replace(b"InitialWebUI", b"Webium"),
            candidate.replace(b"InitialWebUI", b"InitialWebUI,ServiceWorker"),
            candidate.replace(b"InitialWebUI", b"InitialWebUI,Prefetch"),
            candidate.replace(b"--headless=new", b"--no-sandbox"),
            candidate.replace(b"inner_boundary();", b""),
            candidate.replace(b'"PATH=/nonexistent"', b'"PATH=/usr/bin"')))
    print(json.dumps({"exact_single_feature_argument": passed, "negative_controls": 7}))
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
