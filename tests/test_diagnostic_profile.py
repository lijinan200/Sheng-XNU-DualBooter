import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import diagnostic_profile as diag

ARGS = ["data-persist=2", "aks-data-identity=1", "aks-keybag=1", "native-ufs-root=1"]
BOARD = f'''
["payload"]
size_mib = 256
["payload"."install"]
confirm_args = ["data-reset=1"]
{diag.TARGET}
"timeout" = 1
"kernel_args" = {ARGS}
["os_overrides"."{diag.OS}"."payload"."install"]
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


class DiagnosticTests(unittest.TestCase):
    def test_upgrade(self):
        result = diag.profile(BOARD)
        self.assertNotIn("data-reset", result)
        spec = tomllib.loads(result)["os_overrides"][diag.OS]["payload"]
        self.assertEqual(spec["timeout"], 30)
        self.assertEqual(spec["kernel_args"], ARGS + ["cam=1"])
        diag.check_menu(MENU, spec["kernel_args"])

    def test_optimized_diagnostics(self):
        symbols = b"_native_aks_load_phase\0_native_aks_read_errno\0_native_aks_load_rc\0"
        unlock = b"shengMacUnlockInputV1"
        verify = b"shengMacVerifyInputV1"
        self.assertTrue(diag.diagnostics_linked(symbols + unlock + verify))
        self.assertFalse(diag.diagnostics_linked(symbols))
        self.assertFalse(diag.diagnostics_linked(symbols + unlock))
        self.assertFalse(diag.diagnostics_linked(symbols + verify))
        self.assertFalse(diag.diagnostics_linked(symbols[:-1] + unlock + verify))
        self.assertFalse(diag.diagnostics_linked(b"bag_phase= read_errno= load_rc="))

    def test_wrong_profile(self):
        for value in ("data-reset=1", "passcode-reset=1", "aks-data-identity=2",
                      "cam=0", "data-persist=0", "x" * 1001):
            with self.subTest(value=value), self.assertRaises(ValueError):
                diag.profile(BOARD.replace(str(ARGS), str(ARGS + [value])))

    def test_wrong_menu(self):
        for bad in (MENU.replace("cam=1", "cam=1 data-reset=1"),
                    MENU.replace("xnu", "install"), MENU.replace("30", "1"),
                    MENU.replace("data-identity=1", "data-identity=2"),
                    MENU + '[[entry]]\nid = "install"\n'):
            with self.assertRaises(ValueError):
                diag.check_menu(bad, ARGS + ["cam=1"])
