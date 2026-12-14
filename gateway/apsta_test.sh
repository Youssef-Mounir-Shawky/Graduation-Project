#!/bin/bash
# AP+STA feasibility test with automatic rollback. Log: /tmp/apsta_test2.log
exec >/tmp/apsta_test2.log 2>&1
set -x
CH=$(/usr/sbin/iw dev wlan0 info | awk '/channel/{print $2}')
MAC=$(cat /sys/class/net/wlan0/address)
UMAC=$(printf '%02x' $(( 0x${MAC:0:2} | 0x02 )))${MAC:2}
rollback() {
  nmcli con down NG-Mgmt-Test2; nmcli con delete NG-Mgmt-Test2
  /usr/sbin/iw dev uap0 del
  nmcli dev connect wlan0
  echo "ROLLBACK DONE: $1"
}
/usr/sbin/iw dev wlan0 interface add uap0 type __ap || { echo "FAIL: cannot create uap0"; exit 1; }
# (no MAC change: brcmfmac firmware keeps its own)
sleep 3
nmcli dev set uap0 managed yes
sleep 2
nmcli con add type wifi ifname uap0 con-name NG-Mgmt-Test2 autoconnect no ssid NileGuard-D9DA \
  802-11-wireless.mode ap 802-11-wireless.band bg 802-11-wireless.channel "$CH" \
  ipv4.method shared ipv4.addresses 10.42.0.1/24 ipv6.method disabled \
  wifi-sec.key-mgmt wpa-psk wifi-sec.psk nileguard wifi-sec.proto rsn \
  wifi-sec.pairwise ccmp wifi-sec.group ccmp wifi-sec.pmf disable
nmcli con up NG-Mgmt-Test2 || { rollback "AP did not start"; exit 1; }
for i in $(seq 1 12); do
  sleep 5
  nmcli -t -f DEVICE,STATE,CONNECTION dev
  if ! nmcli -t -f DEVICE,STATE dev | grep -q '^wlan0:connected'; then rollback "wlan0 lost its connection"; exit 1; fi
done
echo "STABLE 60 s: AP + internet together on channel $CH"
sleep 840
rollback "15 min test window over"
