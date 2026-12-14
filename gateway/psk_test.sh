#!/bin/bash
# One test: can a phone join when the setup network offers ONLY plain WPA-PSK?
# (NetworkManager's hotspot also offers WPA-PSK-SHA256, which some phones fail on.)
# Runs 8 minutes, then puts everything back. A reboot also puts everything back.
# Start detached, because SSH drops when wlan0 leaves the hotspot:
#   sudo systemd-run --collect --unit=ng-psk-test /bin/bash /home/nileguard/nileguard/psk_test.sh
exec >/home/nileguard/nileguard/psk_test.log 2>&1
set -x
IP=10.42.0.1
RUN=/run/ng-psk-test
WPA_PID= DNS_PID=

restore() {
  trap - EXIT INT TERM
  [ -n "$DNS_PID" ] && kill "$DNS_PID"
  [ -n "$WPA_PID" ] && kill "$WPA_PID" && wait "$WPA_PID"
  ip addr flush dev wlan0
  systemctl start wpa_supplicant.service
  nmcli device set wlan0 managed yes
  sleep 10
  nmcli device connect wlan0
  systemctl start nileguard-wifi-setup
  echo "RESTORED"
}
trap restore EXIT INT TERM

sleep 5                                   # let the SSH command return first
systemctl stop nileguard-wifi-setup
nmcli device set wlan0 managed no
systemctl stop wpa_supplicant.service
rfkill unblock wifi
ip link set wlan0 up
ip addr flush dev wlan0
ip addr add $IP/24 dev wlan0

mkdir -p $RUN
cat >$RUN/wpa.conf <<EOF
country=EG
network={
    ssid="NileGuard-Setup-D9DA"
    mode=2
    frequency=2412
    key_mgmt=WPA-PSK
    proto=RSN
    pairwise=CCMP
    group=CCMP
    ieee80211w=0
    psk="nileguard"
}
EOF
wpa_supplicant -t -i wlan0 -D nl80211 -c $RUN/wpa.conf &
WPA_PID=$!
sleep 5

dnsmasq --keep-in-foreground --conf-file=/dev/null --no-resolv --interface=wlan0 --bind-interfaces \
  --except-interface=lo --dhcp-range=10.42.0.10,10.42.0.254,1h --dhcp-authoritative \
  --dhcp-leasefile=$RUN/leases --address=/#/$IP --log-dhcp --log-facility=- &
DNS_PID=$!
sleep 2
kill -0 $WPA_PID && kill -0 $DNS_PID || { echo "FAIL: access point or DHCP did not stay up"; exit 1; }
/usr/sbin/iw dev wlan0 info
echo "READY"
sleep 480
