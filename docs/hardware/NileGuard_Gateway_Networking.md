# NileGuard gateway networking - work record (2026-12-14)

Gateway: Raspberry Pi Zero W (`nileguard-gw`), one 2.4 GHz Wi-Fi radio, Raspberry Pi OS (Trixie), NetworkManager.

## 1. How it works now

1. At boot the Pi waits 90 s for a Wi-Fi it already knows.
2. None found: it scans, then creates `NileGuard-Setup-D9DA` (password `nileguard`).
3. A phone joins it and the setup page opens (also at `http://4.3.2.1`).
4. The user picks a network and types its password. The setup network disappears while the Pi tries it.
5. Wrong password: the setup network comes back with the error. No limit on tries.
6. Unused for 10 minutes: known networks are retried, then setup mode again.
7. Online: `http://nileguard-gw.local` forwards to the dashboard on port 8080.

The setup network is run by our own `wpa_supplicant` + `dnsmasq`, offering **WPA-PSK only**.
LoRa and the local irrigation rule keep running during setup.

## 2. Problems found and fixed

| Problem | Cause | Fix |
|---|---|---|
| Setup network "not showing" | Expected: the Pi was already online | Force it: `sudo touch /run/nileguard-setup-now` |
| Plain link refused | Nothing listened on port 80 while online | Port-80 redirect to 8080 |
| Android could not join (`PSK-MISMATCH`) | Likely: NetworkManager's hotspot also offers WPA-PSK-SHA256 (not proven) | Own access point with WPA-PSK only; the Android then joined |
| Setup page did not pop up | Likely: Samsung skips the popup for private addresses (not proven) | Address changed to 4.3.2.1 |
| After a wrong password the Pi briefly rejoined an old saved network | NetworkManager autoconnect | Disconnect the device after a failed try (not re-checked on the Pi) |
| Setup script left out files | `setup_gateway.sh` copied only two scripts | Now copies all the gateway files (not run on the Pi since) |

Reference for the WPA-PSK fix: https://github.com/ShengKai234/google-calendar-api/pull/20

## 3. Tested

- Laptop: joins, gets the page, puts the Pi online.
- Android (Galaxy S25): joins the WPA-PSK-only network.
- iPhone: page opens by itself and the Pi joins the chosen network.

## 4. Open items

- [ ] Install the latest `wifi_setup.py` (buttons removed from the "Connecting..." page).
- [ ] iPhone: one wrong-password try; does it rejoin by itself?
- [ ] Android: full popup-to-online run with the final code.
- [ ] Reboot and power-cut test.
- [ ] Re-add the `Izzy iphone ;)` hotspot through the setup page (it was deleted for testing; netplan backup in `/root/netplan-backup` on the Pi).
- [ ] Cloud link: no `cloud_config.json` was on the Pi; needs backend address and gateway key.
- [ ] LoRa valve commands are not authenticated.
- [ ] LoRa range test in the field.
- [ ] Update Stage 9e of the bring-up guide (still describes the old hotspot).

## 5. Known limit and possible upgrade

One radio cannot hold the setup network and try another network at once, so the setup page may close on submit.
A USB Wi-Fi dongle (with micro-USB OTG adapter, port marked **USB**) would keep the page open and allow "wrong password, N tries left". Not built.

## 6. Commands

Install the latest code (laptop on the same network as the Pi):

```powershell
cd "Y:\Ainshams\sem7\Graduation Project\Current Graduation Project\Current\gateway"
scp wifi_setup.py nileguard@nileguard-gw.local:nileguard/
ssh -t nileguard@nileguard-gw.local "sudo systemctl restart nileguard-wifi-setup"
```

On the Pi:

```bash
sudo touch /run/nileguard-setup-now          # start setup mode (SSH will freeze)
sudo journalctl -u nileguard-wifi-setup -b --no-pager | grep -E "joining|Could not join|ONLINE|setup network|could not start"
```

While joined to the setup network: `ssh nileguard@4.3.2.1`.

Files: `gateway/wifi_setup.py`, `gateway/nileguard-wifi-setup.service`, `gateway/install_wifi_setup.sh`, `gateway/setup_gateway.sh`, `gateway/psk_test.sh` (one-off join test, not needed to run the gateway).
