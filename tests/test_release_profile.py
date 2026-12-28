import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import release_profile as release

ARGS = ["data-persist=2", "aks-data-identity=1", "aks-keybag=1", "native-ufs-root=1"]
BOARD = f'''
["payload"]
size_mib = 256
["payload"."install"]
confirm_args = ["data-reset=1"]
{release.TARGET}
"timeout" = 1
"kernel_args" = {ARGS}
["os_overrides"."{release.OS}"."payload"."install"]
confirm_args = ["data-reset=1 aks-data-identity=2"]
'''
MENU = f'''
[boot]
timeout = 30
default = "xnu"
[[entry]]
id = "xnu"
type = "xnu"
path = "Payloads/kernel.macho"
initrd = "Payloads/scratch-data.img"
args = '{" ".join(ARGS)} cam=1'
[[entry]]
id = "reset"
type = "action"
action = "reset"
[[entry]]
id = "shutdown"
type = "action"
action = "shutdown"
'''


class ReleaseTests(unittest.TestCase):
    def test_only_expected_root_partition_change(self):
        baseline = 'static const char wanted[] = "userdata";\n'
        patched = baseline.replace('"userdata"', '"unixnu"')
        release.check_ufs_layout(baseline, patched)
        for wrong in (baseline, patched + "extra\n", patched.replace("unixnu", "system")):
            with self.assertRaises(ValueError):
                release.check_ufs_layout(baseline, wrong)
        with self.assertRaises(ValueError):
            release.check_ufs_layout(patched, patched)

    def test_upgrade(self):
        result = release.profile(BOARD)
        self.assertNotIn("data-reset", result)
        spec = tomllib.loads(result)["os_overrides"][release.OS]["payload"]
        self.assertEqual(spec["timeout"], 30)
        self.assertEqual(spec["kernel_args"], ARGS + ["cam=1"])
        release.check_menu(MENU, spec["kernel_args"])

    def test_stock_kernel(self):
        kernel = bytes.fromhex("cffaedfe0c00000102000000") + b"AppleKeyStoreUserClient"
        self.assertTrue(release.is_release_kernel(kernel))
        self.assertFalse(release.is_release_kernel(kernel[4:]))
        self.assertFalse(release.is_release_kernel(kernel[:12]))
        for token in (b"_native_aks_load_phase", b"_native_aks_read_errno", b"_native_aks_load_rc",
                      b"shengMacUnlockInputV1", b"shengMacVerifyInputV1"):
            with self.subTest(marker=token):
                self.assertFalse(release.is_release_kernel(kernel + token))

    def test_wrong_profile(self):
        for value in ("data-reset=1", "passcode-reset=1", "aks-data-identity=2",
                      "cam=0", "data-persist=0", "x" * 1001):
            with self.subTest(value=value), self.assertRaises(ValueError):
                release.profile(BOARD.replace(str(ARGS), str(ARGS + [value])))

    def test_wrong_menu(self):
        for bad in (MENU.replace("cam=1", "cam=1 data-reset=1"),
                    MENU.replace("xnu", "install"), MENU.replace("30", "1"),
                    MENU.replace("data-identity=1", "data-identity=2"),
                    MENU + '[[entry]]\nid = "install"\n'):
            with self.assertRaises(ValueError):
                release.check_menu(bad, ARGS + ["cam=1"])
