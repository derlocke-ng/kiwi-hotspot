# Development

## Layout

| Path | What it is |
|---|---|
| `daemon/kiwi-hotspotd` | the root service: Python standard library and PyGObject only |
| `src/kiwi_hotspot/core/` | the user part's logic: exits, the D-Bus client, starting |
| `src/kiwi_hotspot/cli.py`, `ui/` | the command and the window |
| `src/kiwi_hotspot/kit/` | the code all Kiwi apps share, copied from kiwi-template; do not edit it here |
| `data/` | desktop entry, icon, D-Bus policy, systemd unit, the tunnel program's checksums |
| `tests/unit/` | unit tests |
| `tests/tunnel.sh` | the test of a device's path, in two containers |

## Run and test

```bash
make setup     # once: a venv with pytest and ruff; GTK comes from the system
```

```bash
make gui       # the window, from the checkout
```

```bash
make check     # the kit check, the version check and the unit tests
```

```bash
make lint
```

```bash
make tunnel    # needs podman, or docker with ENGINE=docker, and the network
```

The unit tests need no display and no root. They cover what the root
service accepts, the three files it writes, and how exits are read.

`tests/tunnel.sh` starts two containers on a network of their own. The
*router* loads the root service's own firewall rules and tunnel config and
runs the tunnel program against a small SOCKS5 server that logs what it is
asked for. The *phone* uses the router as its gateway. The test checks that
names and pages reach the SOCKS5 server as names, that the router itself is
closed to the phone, that nothing goes around the SOCKS5 server, and that
the phone gets nothing after the tunnel stops. It makes no access point and
changes nothing on your machine's network.

On a processor with Intel AMX the tunnel program does not start (see
[Security](security.md#known-gaps)). The test prints `SKIPPED` there and
ends with success, because nothing can be tested.

CI (`.github/workflows/ci.yml`, Ubuntu 24.04) runs ruff, shellcheck, the
kit check, the version check, the unit tests, an import of the window's
modules, an install and uninstall of the user part, and the tunnel test
with docker.

Do not run the root part's installer on your own machine to try a change.
Use a virtual machine.

## The kit

`src/kiwi_hotspot/kit` comes from
[kiwi-template](https://github.com/derlocke-ng/kiwi-template).
`tools/kit-check.sh` fails if a file in it was changed here.
`tools/kit-update.sh` copies a newer kit from a kiwi-template checkout.

## The tunnel program's version

`data/tunnel.sha256` names the hev-socks5-tunnel version and the SHA-256 of
its binary for each processor. To move to a newer version, download the new
binaries, check them, and change the version and both checksums in one
commit. The installer and the tunnel test read the same file.

## Versions

The version is written in `kiwi.manifest`, `pyproject.toml` and
`src/kiwi_hotspot/__init__.py`. `tools/check-version.sh` fails when they
differ.

## Releasing

A release is a signed version tag; kiwi installs the newest one.

1. Date the entry in `CHANGELOG.md`.
2. `make check`, commit, push, wait for CI.
3. Tag and push with kiwi-updater's `kiwi-release tag --push`. It signs the
   tag with the release key and refuses a tree with changes or a version
   that does not match.

`.github/workflows/release.yml` then checks the tag's signature against
`.github/allowed_signers` and publishes the release. Signing is described
in kiwi-updater's
[Signed releases](https://kiwi-network.eu/docs/desktop/kiwi-updater/signing/).
