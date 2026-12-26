# Video decoding on a GeForce GT 710 (Ubuntu PC)

How the PC's GT 710 was made to decode YouTube's H.264, so that it can be done
again after a new installation or a kernel update. Done on 26 December 2026:
Ubuntu 26.04, kernel 7.0.0-56, Mesa 26.2.8, VacuumTube 2.1.1.

- **What it gives:** 1080p H.264 with almost no processor work. The card can't do
  VP9 or AV1, so YouTube stays at 1080p.
- **Without it** everything still works: `start-vacuumtube.sh` runs the VacuumTube
  Flatpak, which decodes on the processor, and says so on the desktop.
- Our own files are in [tools/pc/gt710](../tools/pc/gt710). The working folder is
  `~/gt710-firmware`. **Never commit that folder:** it holds Nvidia's firmware.

## Before you start: a way back

A faulty graphics driver can leave all screens dark.

1. Have two kernels installed and patch only the newer one.
2. In `/etc/default/grub` set `GRUB_TIMEOUT_STYLE=menu` and `GRUB_TIMEOUT=5`, then
   `sudo update-grub`.
3. Restart and check that the older kernel starts, from **Advanced options for
   Ubuntu**. Keep a keyboard plugged in.

Build tools:

```text
sudo apt install --no-install-recommends gcc g++ make pahole libelf-dev meson \
  ninja-build bison flex pkg-config glslang-tools python3-mako python3-yaml \
  python3-packaging libdrm-dev libva-dev libwayland-dev \
  libwayland-egl-backend-dev wayland-protocols libexpat1-dev zlib1g-dev libzstd-dev
```

## 1. The card's firmware

From Nvidia's driver 325.15, with envytools' extractor:

```text
mkdir -p ~/gt710-firmware/{files,test,vacuumtube,build/kernel,build/mesa} ~/gt710-firmware/nvidia
cd ~/gt710-firmware/nvidia
curl -fLO https://us.download.nvidia.com/XFree86/Linux-x86/325.15/NVIDIA-Linux-x86-325.15.run
curl -fLO https://raw.githubusercontent.com/envytools/firmware/master/extract_firmware.py
sh NVIDIA-Linux-x86-325.15.run --extract-only
python3 extract_firmware.py
for f in nv106_fuc084 nv106_fuc085 nv106_fuc086 vuc-h264-0 vuc-mpeg12-0 \
  vuc-mpeg4-0 vuc-mpeg4-1 vuc-vc1-0 vuc-vc1-1 vuc-vc1-2; do cp -L $f ../files/; done
cd ../files && sha256sum * > ../SHA256SUMS
cp ~/beosound5c/tools/pc/gt710/install-firmware.sh ../install.sh
sudo bash ../install.sh            # --remove undoes it
```

The sums should be:

```text
68501f94e0d66244a85789979288e3b2974ea8c2a95fe1e9b5c821c3c17905f9  nv106_fuc084
66c2e12418554d136dae6a73005aa1faeddcea5c4818c2fab64f29fa5bc1b851  nv106_fuc085
765163c6055d618983b114eb4474099baf190bd9dc2dcf00a36c0af0dcf764be  nv106_fuc086
e985011e1e54004f8d0d8dd916d8a39e8a8b225b222288a208d78ca048cb1a06  vuc-h264-0
fe39c10f1ce607a1e1abb15f49c31c477d7f2496a9e754ebed51be74cd984c1d  vuc-mpeg12-0
6d89cb8c6fc7462810245fbe7eae36e3e35f7cf532bccdf3f6bee60e4f03d554  vuc-mpeg4-0
7ba9d3c53665afeab320537298f910ff58a7b4be5cd64d238e9f08fc7e2fcf7b  vuc-mpeg4-1
5202ed6155356b8ab10ef7d8470e301155e341e3f0eb940ed25756be3ce5e03a  vuc-vc1-0
0baa76f23a69247dcb3870a423c7654a926ccd966330e7165b23ec23432acf97  vuc-vc1-1
ff7abb492b60063ffdb796e8dddbcd9b016ed5c21190584000ca4ae0fcd34cf7  vuc-vc1-2
```

## 2. The nouveau driver

Ubuntu's driver crashes as soon as the card decodes (`MSVLD ... PRIV_VIOLATION` in
the kernel log). Two patches by Risto Pajula cure it:
<https://lore.kernel.org/nouveau/20260913201225.5975-1-or.pajula@gmail.com/>.
**First check whether your kernel has them already** (`args.priv = 0` in
`nvkm/engine/fifo/gk104.c`); then skip this step, but `start-vacuumtube.sh` must
then no longer ask for a patched driver (`problem()`).

Save them as `fix1.patch` and `fix2.patch` in `build/kernel`. With `56` for your
kernel's number, and that kernel running:

```text
cd ~/gt710-firmware/build/kernel
apt-get download linux-source-7.0.0=7.0.0-56.56
mkdir -p x56 src56 && dpkg-deb -x linux-source-7.0.0_7.0.0-56.56_all.deb x56
tar -xf "$(find x56 -name 'linux-source*.tar.*' -type f)" -C src56 \
  --strip-components=1 --wildcards '*/drivers/gpu/drm/nouveau'
patch -d src56 -p1 < fix1.patch && patch -d src56 -p1 < fix2.patch
make -j3 -C /lib/modules/7.0.0-56-generic/build \
  M=$PWD/src56/drivers/gpu/drm/nouveau modules
cp src56/drivers/gpu/drm/nouveau/nouveau.ko . && strip --strip-debug nouveau.ko
```

Install it next to Ubuntu's, then restart:

```text
sudo install -D -m 644 nouveau.ko /lib/modules/7.0.0-56-generic/updates/nouveau.ko
sudo depmod 7.0.0-56-generic
sudo update-initramfs -u -k 7.0.0-56-generic
modinfo -k 7.0.0-56-generic -n nouveau      # must show /updates/nouveau.ko
```

**To undo it**, from the older kernel if the screens are dark: remove that
`updates/nouveau.ko`, repeat the `depmod` and `update-initramfs` lines, restart.

**After an Ubuntu kernel update** the new kernel has Ubuntu's own driver again.
Repeat this step for it, or pick the patched kernel in the menu.

## 3. The video library (Mesa)

A private copy, for VacuumTube only. It needs the patches from
<https://github.com/francesco-stimola/mesa-nouveau-fixes> (commit `0ec568e7`) and
two of ours:

- `bs5-gbm-linear.patch`: GNOME draws on the Intel graphics and can't read the
  card's own memory layout, so windows use a plain one (`BS5_GBM_LINEAR=1`).
- `bs5-va-prime.patch`: Chromium always asks the first graphics card for video;
  this sends it to the GT 710 (`BS5_VA_PRIME=1`).

```text
cd ~/gt710-firmware/build
git clone https://github.com/francesco-stimola/mesa-nouveau-fixes.git fixes
git -C fixes checkout 0ec568e75b4efb91996c7c3a7114de289e0abcda
cd mesa && curl -fLO https://archive.mesa3d.org/mesa-26.2.8.tar.xz
tar -xf mesa-26.2.8.tar.xz
for p in ../fixes/patches/mesa-26.2.8/*.patch ~/beosound5c/tools/pc/gt710/bs5-*.patch; do
  patch -d mesa-26.2.8 -p1 < "$p" || echo "FAILED $p"; done
meson setup outgl mesa-26.2.8 --prefix=$HOME/gt710-firmware/out/mesa --libdir=lib \
  -Dbuildtype=release -Db_ndebug=true -Dplatforms=wayland \
  -Dgallium-drivers=nouveau -Dvulkan-drivers=[] -Dopengl=true -Dglx=disabled \
  -Degl=enabled -Dgbm=enabled -Dgles1=disabled -Dgles2=enabled -Dglvnd=disabled \
  -Dgallium-va=enabled -Dvideo-codecs=all -Dllvm=disabled -Dvalgrind=disabled \
  -Dlibunwind=disabled -Dtools=[] -Dbuild-tests=false
ninja -j2 -C outgl install
mkdir -p ../../out/va && cp -L ../../out/mesa/lib/dri/nouveau_drv_video.so ../../out/va/
```

**Test it before going on.** Put a 1080p H.264 file at
`~/gt710-firmware/test/clip.mp4`, copy `test-decoder.sh` to
`~/gt710-firmware/test.sh` and run it. It compares every frame with the
processor's: you want **SAME PICTURES**.

## 4. VacuumTube

The Flatpak can't see the firmware, so this uses the `x64` tar.gz of release 2.1.1
from <https://github.com/shy1132/VacuumTube/releases>, unpacked in
`~/gt710-firmware/vacuumtube` (which gives `VacuumTube-x64/`).

- Copy `vacuumtube-gt710.sh` there. It has all the options, and the card's address
  (`pci-0000:01:00.0`; check with `ls /dev/dri/by-path`).
- **`no-syncobj-uname.so`:** without it the window freezes after three frames, a
  [Chromium bug](https://issues.chromium.org/issues/582204270). The source, by
  kushc451, is in
  [issue 1](https://github.com/francesco-stimola/mesa-nouveau-fixes/issues/1): it
  reports kernel 6.10 to the program `vacuumtube` alone. Build it with
  `gcc -shared -fPIC -o no-syncobj-uname.so no-syncobj-uname.c -ldl`.
- **Ubuntu must allow its sandbox.** With your own home folder in the path:

  ```text
  sudo tee /etc/apparmor.d/vacuumtube-gt710 >/dev/null <<'EOF'
  abi <abi/5.0>,
  include <tunables/global>

  profile vacuumtube-gt710 /home/YOU/gt710-firmware/vacuumtube/VacuumTube-x64/vacuumtube flags=(unconfined) {
    userns,
    @{exec_path} mr,
  }
  EOF
  sudo apparmor_parser -r /etc/apparmor.d/vacuumtube-gt710
  ```

- In VacuumTube's settings turn on **h264ify**, with WebM, VP8, VP9 and AV1 off,
  and hardware decoding. It has its own sign-in, in `~/.config/VacuumTube`.

`tools/pc/start-vacuumtube.sh` finds all this by itself at the next login.

**Is the card really decoding?** Start it with `--remote-debugging-port=9333`, play
a video and run `check.py` with the repository's `.venv/bin/python`. It should say
`VaapiVideoDecoder`. Look at the screen too: decoded frames aren't always shown.

## 5. Settings outside this repository

- **GNOME must draw on the Intel graphics**, or the PC can hang after suspend.
  `/etc/udev/rules.d/61-mutter-intel-primary.rules`:

  ```text
  ACTION!="remove", SUBSYSTEM=="drm", ENV{DEVTYPE}=="drm_minor", KERNEL=="card[0-9]*", DRIVERS=="i915", TAG+="mutter-device-preferred-primary"
  ```

- **Start at login.** `~/.config/systemd/user/beosound5c.service`, then
  `systemctl --user enable beosound5c`:

  ```text
  [Unit]
  Description=BeoSound 5c (kiosk and services) on this PC
  PartOf=graphical-session.target
  After=graphical-session.target

  [Service]
  ExecStart=%h/beosound5c/tools/pc/run-on-pc.sh
  KillMode=mixed
  TimeoutStopSec=40

  [Install]
  WantedBy=graphical-session.target
  ```

- **The TV:** the `youtube` section of `config.json`; see
  [YouTube on a TV](ubuntu-pc.md#youtube-on-a-tv).

## Not tested, or not known

- Suspend with the patched driver.
- Once, at a login, the decoder didn't start (`vaInitialize failed`). The cause is
  unknown; the error did not come back after the next login.
- The card runs below its full speed: 72 frames a second in the test. Someone else
  got 115 after raising its clock (`nouveau.config=NvClkMode=0xf`, untried here).
