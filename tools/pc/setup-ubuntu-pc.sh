#!/bin/bash
# One-time setup for running BeoSound 5c on an Ubuntu PC (not a Pi).
# Run with:  sudo tools/pc/setup-ubuntu-pc.sh
#
# Each step is reversible (see bottom), and running it again is safe:
#   1. udev rule so your user can open the BS5 controls (USB 0cd4:1112) and
#      the PC2/MasterLink box (0cd4:0101). Unlike the Pi installer, it does
#      NOT make every /dev/tty* world-writable — a desktop doesn't need that.
#   2. Lets unprivileged processes bind port 80. The UI only leaves demo mode
#      when served from port 80, like on a real device.
#   3. Creates /etc/beosound5c (owned by you) seeded from config/default.json,
#      which is where the /config setup page saves settings.
#   4. Opens the firewall to the LAN for the setup page, Spotify login and
#      pairing (only if ufw is active).
#   5. A self-signed certificate for the Spotify login page: Spotify only
#      accepts an HTTPS redirect address on a LAN IP. PC_IP=... overrides the
#      address it is made for.
#   6. zram: compressed swap in RAM (ZRAM=0 skips it). Without it a PC with
#      8 GB came under memory pressure running Firefox, Spotify and VacuumTube.
#
# Full guide: docs/ubuntu-pc.md
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "Run with sudo: sudo $0" >&2
  exit 1
fi
USER_NAME="${SUDO_USER:?run via sudo from your normal account}"
REPO="$(cd "$(dirname "$0")/../.." && pwd)"

cat > /etc/udev/rules.d/99-bs5.rules <<'EOF'
# BeoSound 5 controls (rotary encoder, laser, buttons) — hidraw + libusb backends
KERNEL=="hidraw*", SUBSYSTEM=="hidraw", ATTRS{idVendor}=="0cd4", ATTRS{idProduct}=="1112", MODE="0666"
SUBSYSTEM=="usb", ATTR{idVendor}=="0cd4", ATTR{idProduct}=="1112", MODE="0666"
# BeoSound 5 PC2 / MasterLink interface
SUBSYSTEM=="usb", ATTR{idVendor}=="0cd4", ATTR{idProduct}=="0101", MODE="0666"
EOF
udevadm control --reload-rules
udevadm trigger
echo "✓ udev rule installed (/etc/udev/rules.d/99-bs5.rules)"

echo "net.ipv4.ip_unprivileged_port_start=80" > /etc/sysctl.d/60-beosound5c-port80.conf
sysctl -q -p /etc/sysctl.d/60-beosound5c-port80.conf
echo "✓ port 80 bindable without root (/etc/sysctl.d/60-beosound5c-port80.conf)"

install -d -o "$USER_NAME" -g "$USER_NAME" /etc/beosound5c
if [ ! -f /etc/beosound5c/config.json ]; then
  install -o "$USER_NAME" -g "$USER_NAME" -m 0644 "$REPO/config/default.json" /etc/beosound5c/config.json
fi
if [ ! -f /etc/beosound5c/secrets.env ]; then
  install -o "$USER_NAME" -g "$USER_NAME" -m 0600 /dev/null /etc/beosound5c/secrets.env
fi
echo "✓ /etc/beosound5c ready (owned by $USER_NAME)"

# 4. Firewall: let phones on the LAN reach the setup page (80), the Spotify
#    login callback (8772) and Spotify Connect pairing (37373 + mDNS 5353/udp).
if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  LAN="${LAN:-$(ip -4 route | awk '/proto kernel/ && !/docker|virbr|lxd/ {print $1; exit}')}"
  for rule in "80 proto tcp" "8772 proto tcp" "37373 proto tcp" "5353 proto udp"; do
    ufw allow from "$LAN" to any port $rule comment beosound5c >/dev/null
  done
  echo "✓ ufw: ports 80, 8772, 37373/tcp and 5353/udp open to $LAN"
fi

# 5. Certificate for the Spotify login callback (https://<PC IP>:8772/callback)
PC_IP="${PC_IP:-$(hostname -I | awk '{print $1}')}"
if [ ! -f /etc/beosound5c/ssl/cert.pem ] && [ -n "$PC_IP" ]; then
  install -d -o "$USER_NAME" -g "$USER_NAME" /etc/beosound5c/ssl
  openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -subj "/CN=$(hostname)" \
    -addext "subjectAltName=IP:$PC_IP,DNS:$(hostname).local" \
    -keyout /etc/beosound5c/ssl/key.pem -out /etc/beosound5c/ssl/cert.pem 2>/dev/null
  chown "$USER_NAME:$USER_NAME" /etc/beosound5c/ssl/key.pem /etc/beosound5c/ssl/cert.pem
  chmod 0600 /etc/beosound5c/ssl/key.pem
  echo "✓ certificate for $PC_IP and $(hostname).local (/etc/beosound5c/ssl/)"
  echo "  Spotify redirect URI: https://$PC_IP:8772/callback (reserve this IP in your router)"
fi

# 6. zram: compressed swap in RAM, used before any swap file
if [ "${ZRAM:-1}" = 1 ]; then
  dpkg -s systemd-zram-generator >/dev/null 2>&1 || apt-get install -y -q systemd-zram-generator >/dev/null
  if [ ! -f /etc/systemd/zram-generator.conf ]; then
    printf '[zram0]\nzram-size = ram / 2\ncompression-algorithm = zstd\nswap-priority = 100\n' \
      > /etc/systemd/zram-generator.conf
  fi
  systemctl daemon-reload
  systemctl start systemd-zram-setup@zram0.service 2>/dev/null || true
  echo "✓ zram swap (/etc/systemd/zram-generator.conf; its settings apply fully after a reboot)"
fi

echo
echo "Done. Unplug/replug the BS5 USB lead if the controls still aren't detected."
echo "Then run (no sudo):  $REPO/tools/pc/run-on-pc.sh"
echo
echo "To undo: sudo rm /etc/udev/rules.d/99-bs5.rules /etc/sysctl.d/60-beosound5c-port80.conf"
echo "         sudo sysctl net.ipv4.ip_unprivileged_port_start=1024; sudo rm -r /etc/beosound5c  (config, certificate)"
echo "         sudo ufw status numbered, then sudo ufw delete <n> for each beosound5c rule"
echo "         sudo apt remove systemd-zram-generator; sudo rm /etc/systemd/zram-generator.conf; reboot"
