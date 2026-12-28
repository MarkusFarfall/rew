"""Local Studio preview probe. Never sends user data to a network service."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import time
import threading
from concurrent.futures import Future

ROOT = Path(os.environ["LOCALAPPDATA"]) / "Bridge Studio" / "Preview"


def request(record, op):
    response = Future()

    def worker():
        try:
            response.set_result(_read(record, op))
        except Exception as exc:
            response.set_exception(exc)

    threading.Thread(target=worker, daemon=True).start()
    try:
        return response.result(timeout=8)
    except TimeoutError:
        raise RuntimeError("Editor did not respond within 8 seconds") from None


def _read(record, op):
    if not re.fullmatch("[0-9a-f]{48}", record.stem):
        raise ValueError("Invalid connector id")
    pipe = r"\\.\pipe\studio-preview-" + record.stem
    with open(pipe, "r+b", buffering=0) as stream:
        stream.write((op + "\n").encode())
        data = bytearray()
        while not data.endswith(b"\n"):
            part = stream.read(65536)
            if not part or len(data) > 20_000_000:
                raise IOError("Incomplete or oversized response")
            data.extend(part)
    response = json.loads(data)
    if "error" in response:
        raise RuntimeError(response["error"])
    return response["result"]


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("op", choices=["status", "capture", "meshes"])
    cli.add_argument("--scene", help="Exact scene path from status")
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    records = []
    for record in ROOT.glob("*.json"):
        try:
            info = request(record, "status")
        except FileNotFoundError:
            continue
        except (OSError, ValueError, RuntimeError) as exc:
            print("Unavailable:", exc.strerror if isinstance(exc,OSError) else str(exc))
            continue
        if args.scene is None or info.get("scene") == args.scene:
            records.append((record, info))
            print(json.dumps(info, ensure_ascii=False))
    if args.op == "status":
        return
    if len(records) != 1:
        cli.error("Select exactly one open scene with --scene")
    if args.op == "capture" and not args.out:
        cli.error("Specify --out FILE.png")
    deadline = time.monotonic() + 15
    while True:
        try:
            result = request(records[0][0], args.op)
            break
        except RuntimeError as exc:
            if str(exc) != "Need a ready WebGL scene with an active camera" or time.monotonic() >= deadline:
                cli.error(str(exc))
            time.sleep(0.5)
    if args.op == "capture":
        if result.get("scene") != records[0][1].get("scene"):
            cli.error("Scene changed")
        data = base64.b64decode(result.pop("png"), validate=True)
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            cli.error("Invalid PNG")
        with args.out.open("xb") as f:
            f.write(data)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
