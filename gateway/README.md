# NileGuard LoRa gateway (Raspberry Pi Zero W)

Receives the ESP32 field nodes over LoRa 433 MHz, logs to CSV, serves a small local web page,
and (when `cloud_config.json` exists) uploads readings and syncs valve state with the backend.

How it talks to the backend: [docs/gateway-contract.md](../docs/gateway-contract.md).

```bash
python3 nileguard_gateway.py              # on the Pi, real radio
python3 nileguard_gateway.py --fake 3     # any laptop: 3 simulated nodes, no hardware
```

Cloud config (copy `cloud_config.example.json` to `cloud_config.json`, never commit it):

```json
{ "cloud_url": "https://YOUR-API.onrender.com", "api_key": "<GATEWAY_API_KEY>" }
```

Python 3 standard library only (plus `python3-spidev` on the Pi for the real radio).
