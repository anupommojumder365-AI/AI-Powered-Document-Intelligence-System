"""Stage committed application files into isolated Vercel service roots."""
import argparse
import json
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    destination = args.destination.resolve()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root).decode().strip()
    files = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", commit], cwd=root).decode().splitlines()
    for name in files:
        if name in {".vercelignore", "vercel.json"}:
            staged = name
        elif name.startswith("web/") and name not in {"web/Dockerfile", "web/.dockerignore"}:
            staged = name
        elif name.startswith("engine/") or name in {"requirements.txt", "Dockerfile.vercel"}:
            staged = "backend/" + ("Dockerfile" if name == "Dockerfile.vercel" else name)
        else:
            continue
        data = subprocess.check_output(["git", "show", f"{commit}:{name}"], cwd=root)
        out = destination / staged
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists():
            raise FileExistsError(out)
        out.write_bytes(data)
    config = json.loads((destination / "vercel.json").read_text())
    assert all((destination / s["root"]).is_dir() for s in (*config["services"].values(), *config["daemons"].values()))
    print(commit)


if __name__ == "__main__":
    main()
