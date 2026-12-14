#!/bin/bash
# Installs the Wi-Fi setup mode service on the gateway Pi. Run on the Pi:
#   bash ~/nileguard/install_wifi_setup.sh
# Safe to run while online: setup mode only starts when no known Wi-Fi is reachable.
set -e
cd "$(dirname "$0")"
python3 -m py_compile wifi_setup.py
sudo install -m 644 -o root -g root nileguard-wifi-setup.service /etc/systemd/system/nileguard-wifi-setup.service
sudo systemctl daemon-reload
sudo systemctl enable --now nileguard-wifi-setup
sleep 3
systemctl is-active nileguard-wifi-setup
echo "Installed. Watch it with:  sudo journalctl -u nileguard-wifi-setup -f"
