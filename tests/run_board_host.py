"""Link the upstream host-only test with the two new XNU-only references.

The pinned upstream harness has a stub for proc_selfpid but not these two
imports. This runs on Linux only, in a separate job from the macOS build.
Unexpected calls abort the test rather than pretending to be a kernel.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main(board):
    if sys.platform != "linux":
        raise RuntimeError("Only for the Linux unit-test job")
    cxx = shutil.which("clang++")
    if not cxx:
        raise RuntimeError("clang++ is required")
    with tempfile.TemporaryDirectory(prefix="sheng-host-only-") as tmp:
        stub = Path(tmp) / "host.cpp"
        stub.write_text('''#if !defined(__linux__) || defined(KERNEL)
#error Host tests only
#endif
#include <cstdlib>
extern "C" unsigned kauth_getuid(void) { std::abort(); }
extern "C" void proc_selfname(char *, int) { std::abort(); }
''')
        wrapper = Path(tmp) / "clang++"
        wrapper.write_text('#!/bin/sh\nexec "$UPSTREAM_CXX" "$@" "$HOST_ONLY_STUB"\n')
        wrapper.chmod(0o700)
        env = dict(os.environ, UPSTREAM_CXX=cxx, HOST_ONLY_STUB=str(stub),
                   PATH=tmp + os.pathsep + os.environ["PATH"])
        subprocess.run([sys.executable, str(board / "scripts/check-aks-diag-export-host.py")],
                       check=True, env=env)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
