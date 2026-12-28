# sheng diagnostic branch: existing installations only

This branch's package workflow is not a first-install workflow. It targets
macOS 27.3, 16K, 12GB RAM, with an existing 96 GiB unixnu partition and a
76 GiB Data volume. It does not change the partition table or flash hardware.

- The workflow checks out UniXNU-sheng v1.0.2 and its pinned companions.
- The board patch records only load phase, file error and loader return code.
  The separate driver patch handles macOS 27.3 scalar unlock (9) and counted
  verification (42) inputs. It uses the same password validation, v1 engine,
  failure counters, lock policy, device identity and persistence as before.
- The workflow requires an exact cache hit and validates the original Data seed.
  There is no initialization fallback or cache write. The default boot entry
  adds cam=1, waits 30 seconds, and offers no install/reset-Data choice.
- Only an age-encrypted dual-boot archive is published. The recipient file is
  public. The matching private identity must stay local and out of Git.
- Before any device trial, verify the actual image against the known working
  dual-boot image: geometry, stock kernel, DTB, selector, embedded seed,
  effective menu and arguments. Inspect the kernel for the telemetry symbols.
  Do not use an image from the first-install branch.

Read the first line of `sysctl -n kern.unixnu_aks_diag` after a temporary boot.
No bag_phase field means no load attempt was observed or the probe is not
linked. 1 = started, 2 = allocation failed, 3 = file error (see read_errno),
4 = loader returned (see read_errno and load_rc). An absent file can still
reach phase 4. Do not treat a zero return as proof of user login or key access.

## macOS input compatibility, v1 only

The build checks the actual AppleKeyStoreState submodule at
`2051df32d057e101848fee7ed94020df1ddce129`. It applies only
`patches/aks-macos-input-v1.patch`. The ABI reference is the upstream
[input handling in 9f47c66](https://github.com/UniXNU/AppleKeyStoreState/commit/9f47c66f7d0e5c93b0e2172a3f4869ee98fc8003).
This is not an upgrade to that branch: no other engine, slot format, per-user
migration, biometric path, failure-policy change or password-derived diagnostics.
The patch keeps the declared password bytes intact. A standalone ACM handle is
not a password. A successful verification does not itself unlock the bag.

Run `python3 test_closed_boundary.py` and `python3 test_keybag_crypto.py` in the
patched component on macOS. The new test reloads synthetic v1 slots, checks
first unlock and relock, reads an item created before reload, and compares
both slots before and after clean authentication. It also tests wrong inputs,
opaque handles, malformed frames, and copy failures. The kernel readback must
include both ABI helpers as well as the three load probes. An older diagnostic
image is not a valid candidate.

The host tests exercise synthetic inputs. They do not validate real device I/O.
Use only temporary boot on the existing installation after offline validation.
Normal OS login may update v1 counters. Do not reset anything after errors,
or retry a password during backoff. Check a manual password unlock, the next
bookmark-service retry, desktop widgets, Photos, Photo Booth and a relock.
Keep the working on-disk boot image until the hardware checks pass.

## 中文说明

仅修正 macOS 27.3 两种输入格式，沿用原密码校验、失败计数和 v1 数据格式。
模拟冷启动测试覆盖首次解锁、原条目读取、重新上锁、错误输入和槽位比对。
测试通过不等于实机已修复。完成离线回读后仅临时引导，保留原双启动镜像。
正常登录仍可能更新原有失败计数。若出现等待提示，停止尝试，不重置钥匙串。
