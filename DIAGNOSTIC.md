# sheng diagnostic branch: existing installations only

This branch's package workflow is not a first-install workflow. It targets
macOS 27.3, 16K, 12GB RAM, with an existing 96 GiB unixnu partition and a
76 GiB Data volume. It does not change the partition table or flash hardware.

- The workflow checks out UniXNU-sheng v1.0.2 and its pinned companions.
- The AKS patch records only a load phase, a file error number and a loader
  return code. Authentication, persistence, lock policy and identity are unchanged.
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

The host tests exercise synthetic inputs. They do not validate real device I/O.
