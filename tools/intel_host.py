"""Provision CI-only host tools from locked releases, never package these programs."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tarfile
import time
import urllib.request

MANIFEST = Path(__file__).with_name("intel-host.lock.json")
CHANNEL = "https://conda.anaconda.org/conda-forge/"


def load_manifest():
    items = json.loads(MANIFEST.read_text())
    if len(items) != 28 or len({url for url, _, _ in items}) != len(items):
        raise ValueError("unexpected manifest size or repeated URL")
    for url, sha, size in items:
        if not re.fullmatch("[a-f0-9]{64}", sha) or not 0 < size < 50000000:
            raise ValueError("expected SHA256 and size")
        if not url.startswith((CHANNEL+"osx-64/", CHANNEL+"noarch/",
                               "https://github.com/mamba-org/micromamba-releases/releases/download/",
                               "https://github.com/FiloSottile/age/releases/download/",
                               "https://github.com/blacktop/ipsw/releases/download/",
                               "https://github.com/KhronosGroup/glslang/releases/download/")):
            raise ValueError("unexpected release location")
        if not re.fullmatch(r"[\w.+-]+", Path(url).name) or ".." in url:
            raise ValueError("invalid filename")
    return items


def fetch(folder, entry):
    url, sha, size = entry
    dest = folder / Path(url).name
    for i in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                if not response.url.startswith("https://") or response.status != 200:
                    raise ValueError("bad response")
                data = response.read(size+1)
            if len(data) != size or hashlib.sha256(data).hexdigest() != sha:
                raise ValueError("host tool digest mismatch: " + dest.name)
            with dest.open("xb") as f:
                f.write(data)
            return dest
        except OSError:
            if i == 2 or dest.exists():
                raise
            time.sleep(3+i*5)


def extract_program(path, dest, names):
    with tarfile.open(path, "r:gz") as archive:
        choices = [x for x in archive if x.isfile() and Path(x.name).name in names]
        if not choices or choices[0].size > 250000000:
            raise ValueError("expected program missing in " + path.name)
        item = min(choices, key=lambda x: names.index(Path(x.name).name))
        with archive.extractfile(item) as src, dest.open("xb") as out:
            shutil.copyfileobj(src, out)
        dest.chmod(0o755)


def main():
    if platform.system() != "Darwin" or platform.machine() != "x86_64":
        raise RuntimeError("dedicated Intel Mac job only")
    folder = Path(os.environ["RUNNER_TEMP"]) / "sheng-host"
    folder.mkdir(mode=0o700)
    prefix, tools = folder / "compiler", folder / "tools"
    tools.mkdir()
    items = load_manifest()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        files = list(executor.map(lambda row: fetch(folder, row), items))
    print("Verified 28 host archives before install", flush=True)
    spec = folder / "packages.txt"
    urls = [p.as_uri() for p, (url, _, _) in zip(files, items) if url.startswith(CHANNEL)]
    if len(urls) != 24:
        raise ValueError("unexpected solver input")
    spec.write_text("@EXPLICIT\n" + "\n".join(urls) + "\n")
    mm = folder / "micromamba-osx-64"
    mm.chmod(0o755)
    subprocess.run([mm, "create", "-y", "--offline", "--no-rc", "--no-env",
                    "--root-prefix", folder / "mamba", "--prefix", prefix, "--file", spec], check=True)
    for package, name, candidates in [("age-", "age", ("age",)), ("ipsw_", "ipsw", ("ipsw",)),
                                       ("glslang-", "glslang", ("glslang", "glslangValidator"))]:
        path, = [x for x in files if x.name.startswith(package) and x.name.endswith(".tar.gz")]
        extract_program(path, tools / name, candidates)
    (tools / "glslangValidator").symlink_to("glslang")
    binaries = prefix / "bin"
    if not (binaries / "clang").exists():
        (binaries / "clang").symlink_to("clang-23")
    # Do not put the conda compilers or linkers on PATH in front of Xcode.
    for cmd in ("llvm-nm", "llvm-lib", "llvm-objdump", "llvm-rc", "llvm-objcopy", "llvm-ar",
                "llvm-ranlib", "llvm-readobj", "lld-link", "bison", "flex", "m4", "pkg-config",
                "unifdef", "dtc", "fdtget", "fdtput", "zstd"):
        if not os.access(binaries / cmd, os.X_OK):
            raise RuntimeError("missing host executable: " + cmd)
        (tools / cmd).symlink_to(binaries / cmd)
    for tool in ("clang", "lld-link"):
        version = subprocess.check_output([binaries / tool, "--version"], text=True)
        if "23.1.7" not in version:
            raise RuntimeError("unexpected compiler version: " + version)
        print(version.splitlines()[0])
    for cmd in (["dtc", "-v"], ["age", "--version"], ["ipsw", "--help"], ["glslang", "--version"]):
        subprocess.run([tools / cmd[0], *cmd[1:]], check=True, stdout=subprocess.DEVNULL)
    with Path(os.environ["GITHUB_PATH"]).open("a") as path:
        print(tools, file=path)
    with Path(os.environ["GITHUB_ENV"]).open("a") as env:
        print(f"SHENG_HOST_LLVM={binaries}", file=env)


if __name__ == "__main__":
    main()
