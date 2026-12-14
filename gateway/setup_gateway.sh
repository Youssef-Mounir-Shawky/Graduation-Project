#!/bin/bash
# NileGuard gateway one-time setup. Run ON THE PI (over SSH):
#     bash /boot/firmware/nileguard/setup_gateway.sh
# Needs internet on the Pi (Wi-Fi set in Raspberry Pi Imager).
set -e

SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/nileguard"

echo "== 1/4 enabling SPI"
sudo raspi-config nonint do_spi 0

echo "== 2/4 installing packages (takes a few minutes on a Pi Zero)"
sudo apt-get update
sudo apt-get install -y python3-spidev
sudo apt-get install -y python3-gpiozero python3-lgpio || echo "(gpiozero optional - continuing)"

echo "== 3/4 permissions"
sudo usermod -aG spi,gpio "$USER" || true

echo "== 4/4 copying gateway script to $DEST"
mkdir -p "$DEST"
cp "$SRC/nileguard_gateway.py" "$SRC/cloud_link.py" "$SRC/local_brain.py" "$SRC/local_rules.example.json" \
   "$SRC/wifi_setup.py" "$SRC/install_wifi_setup.sh" "$SRC/nileguard-wifi-setup.service" "$DEST/"
[ -f "$SRC/cloud_config.json" ] && cp "$SRC/cloud_config.json" "$DEST/" && chmod 600 "$DEST/cloud_config.json"
chmod +x "$DEST/nileguard_gateway.py"

echo
echo "Done. Now:"
echo "  1) sudo reboot          (needed once, for SPI + group permissions)"
echo "  2) log back in, then:   python3 ~/nileguard/nileguard_gateway.py --check"
echo "  3) if it says PASS:     python3 ~/nileguard/nileguard_gateway.py"
