"""Prepare/test a pinned, existing 96 GiB sheng installation. No device I/O."""
import argparse
import hashlib
import subprocess
import json
from pathlib import Path
import tomllib

OS = "macos-27.3-26C5035r"
GEOMETRY = dict(partition_gib=96, data_gib=76, lba_bytes=4096,
                unixnu_first_lba=38841088, unixnu_last_lba=64006911,
                new_userdata_end_lba=38841087)
DEVICE = Path("device")
TARGET = '["os_overrides"."macos-27.3-26C5035r"."payload"]'
INSTALL = {'["payload"."install"]', TARGET[:-1] + '."install"]'}


def check_args(args):
    """Require the persistent profile; never rewrite a reset argument as an upgrade."""
    fields = {}
    for token in args:
        key, _, value = token.partition("=")
        if key in fields or not key or any(c.isspace() for c in token):
            raise ValueError(f"invalid or duplicate argument: {key}")
        if key in {"data-reset", "passcode-reset", "autoreset"}:
            raise ValueError(f"forbidden argument: {key}")
        fields[key] = value
    for key, value in {"data-persist": "2", "aks-data-identity": "1", "aks-keybag": "1",
                       "native-ufs-root": "1", "cam": "1"}.items():
        if fields.get(key) != value:
            raise ValueError(f"wrong or missing argument: {key}")
    if len(" ".join(args).encode()) > 1000:
        raise ValueError("kernel command line too long")


def profile(text):
    """Drop both install templates so the base one cannot be inherited on macOS."""
    source = tomllib.loads(text)
    args = source["os_overrides"][OS]["payload"]["kernel_args"] + ["cam=1"]
    check_args(args)
    lines = []
    section = None
    removed = []
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped
            if section in INSTALL:
                removed.append(section)
        if section in INSTALL:
            continue
        if section == TARGET:
            if stripped.startswith('"timeout" ='):
                line = '"timeout" = 30\n'
            elif stripped.startswith('"kernel_args" ='):
                line = '"kernel_args" = ' + json.dumps(args) + '\n'
        lines.append(line)
    output = "".join(lines)
    if sorted(removed) != sorted(INSTALL):
        raise ValueError("unexpected install templates")
    # Compare the entire board definition except for these exact changes.
    del source["payload"]["install"]
    mac = source["os_overrides"][OS]["payload"]
    del mac["install"]
    mac.update(kernel_args=args, timeout=30)
    if tomllib.loads(output) != source:
        raise ValueError("unexpected board changes")
    return output


def check_menu(text, args):
    check_args(args)
    menu = tomllib.loads(text)
    entries = menu["entry"]
    if (menu["boot"] != {"timeout": 30, "default": "xnu"}
            or [e["id"] for e in entries] != ["xnu", "reset", "shutdown"]
            or entries[0].get("type") != "xnu"
            or entries[0].get("path") != "Payloads/kernel.macho"
            or entries[0].get("initrd") != "Payloads/scratch-data.img"
            or entries[0]["args"].split() != args
            or any(e.get("type") != "action" or e.get("action") != e["id"]
                   for e in entries[1:])
            or any(word in text for word in ("data-reset", "passcode-reset", "aks-data-identity=2", "confirm_args"))):
        raise ValueError("unsafe or unexpected boot menu")


def diagnostics_linked(kernel):
    # clang -O2 can scalarize every character of a short formatting literal.
    # Require all three diagnostic globals in this unstripped XNU build instead.
    probes = all(b"_native_aks_" + field + b"\0" in kernel
                 for field in (b"load_phase", b"read_errno", b"load_rc"))
    # An older diagnostic kernel contains the probes but neither input helper.
    return probes and all(name in kernel for name in
                          (b"shengMacUnlockInputV1", b"shengMacVerifyInputV1"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", type=Path, help="partition report")
    parser.add_argument("--verify", type=Path, help="UniXNU work directory")
    opts = parser.parse_args()
    board = DEVICE / "board.toml"
    if opts.prepare:
        report = json.loads(opts.prepare.read_text())
        if not GEOMETRY.items() <= report.items():
            raise ValueError("installation geometry mismatch")
        board.write_text(profile(board.read_text()))
        print("Checked 96/76 GiB layout, preserved boot arguments and removed initialization entries")
    if opts.verify:
        image = opts.verify / "payload/payload.img"

        def read(name):
            return subprocess.check_output(["mcopy", "-i", image, "::/EFI/UniXNU/" + name, "-"])

        spec = tomllib.loads(board.read_text())["os_overrides"][OS]["payload"]
        check_menu(read("unixnu.toml").decode(), spec["kernel_args"])
        digest = hashlib.sha256(read("Payloads/scratch-data.img")).hexdigest()
        if digest != hashlib.sha256((opts.verify / "runtime/data.dbr").read_bytes()).hexdigest():
            raise ValueError("unexpected seed")
        kernel = read("Payloads/kernel.macho")
        # MH_MAGIC_64, CPU_TYPE_ARM64, CPU_SUBTYPE_ARM64E (ignore ABI flags).
        if kernel[:8] != bytes.fromhex("cffaedfe0c000001") or kernel[8:11] != b"\x02\x00\x00":
            raise ValueError("expected a thin arm64e kernel, independent of host CPU")
        if not diagnostics_linked(kernel):
            raise ValueError("missing AKS load diagnostics or macOS v1 input helpers")
        print("Checked FAT kernel, both AKS input helpers, boot menu and original seed")


if __name__ == "__main__":
    main()
