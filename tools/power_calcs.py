"""NileGuard field node - power design calculations (2026-11-28).

Every number the bring-up guide's Stage 10 prints comes from here, so the
guide and the maths can't drift apart. Run on its own to print the report:

    python tools/power_calcs.py

Sources (D = datasheet value read directly, A = assumption / estimate,
M = our own bench measurement). Datasheets were read on 2026-11-28:
  [ESP32]   Espressif ESP32 Series Datasheet v5.3, Table 4-2 (power modes)
  [WROOM]   Espressif ESP32-WROOM-32 Datasheet v3.8, Tables 12-14
  [DEVKIT]  Espressif ESP32-DevKitC V4 schematic + user guide
  [AMS]     Advanced Monolithic Systems AMS1117 datasheet (1 A version)
  [SX]      Semtech SX1276/77/78/79 datasheet Rev 7, Table 6 + Section 5.4.3
  [SRD]     Songle SRD series relay datasheet, coil data chart
  [MP]      Monolithic Power MP1584 product page / distributor specs
"""
import math

# ------------------------------------------------------------------ inputs
SPEC = {
    # ESP32 (module) -----------------------------------------------------
    "esp_vdd_min": 3.0, "esp_vdd_max": 3.6,         # D [WROOM] Table 13 recommended
    "esp_vdd_absmax": 3.6,                          # D [WROOM] Table 12
    "esp_supply_min_A": 0.5,                        # D [WROOM] Table 13 "current delivered by external supply"
    "esp_run_mA_typ": 30, "esp_run_mA_max": 68,     # D [ESP32] Table 4-2, modem-sleep, 240 MHz dual-core (RF off)
    "esp_gpio_source_mA": 40,                       # D [WROOM] Table 14 IOH (max drive strength)
    "esp_bod_V": 2.43,                              # D ESP-IDF Kconfig brownout level 0 (default), +/-0.05 V
    # AMS1117-3.3 (the regulator ON the DevKit) ----------------------------
    "ams_dropout_typ": 1.1, "ams_dropout_max": 1.3,  # D [AMS] at 1 A; "decreasing at lower load currents"
    "ams_vin_absmax": 15.0,                         # D [AMS] absolute max input
    "ams_iq_mA_max": 10,                            # D [AMS] quiescent current 5 typ / 10 max
    "ams_cout_uF": 22,                              # D [AMS] 22 uF tantalum on output for stability (DevKit has it)
    "sot223_theta_ja": 90,                          # A typical SOT-223 on a small copper pad, C/W
    # SX1278 LoRa ---------------------------------------------------------
    "sx_vdd_min": 1.8, "sx_vdd_max": 3.7, "sx_vdd_absmax": 3.9,   # D [SX] Tables 3-4
    "sx_rx_mA": 11.5,                               # D [SX] Table 6, IDDR
    "sx_tx20_mA": 120, "sx_tx17_mA": 87,            # D [SX] Table 6, IDDT on PA_BOOST
    "sx_tx13_mA": 29, "sx_tx7_mA": 20,              # D [SX] Table 6, IDDT on RFO pin
    "sx_20dbm_duty_max": 0.01,                      # D [SX] 5.4.3: +20 dBm limited to 1 % duty, VSWR <= 3:1
    # Sensors (small) -----------------------------------------------------
    "dht_mA": 1.5,                                  # A Aosong AM2302 typical while measuring (not re-read here)
    "soil_mA": 10,                                  # A resistive module (LM393 + 2 LEDs + probe), worst case
    "led_mA": 3,                                    # A DevKit power LED + blue LED
    # Relay module (Songle SRD-05VDC-SL-C, active-low opto module) -----------
    "relay_coil_mA_036W": 71.4, "relay_coil_ohm_036W": 70,   # D [SRD] 0.36 W coil
    "relay_coil_mA_045W": 89.3, "relay_coil_ohm_045W": 55,   # D [SRD] 0.45 W coil
    "relay_pickup_frac": 0.75, "relay_dropout_frac": 0.10, "relay_vmax_frac": 1.30,  # D [SRD]
    "relay_operate_ms": 10,                         # D [SRD]
    "relay_module_extra_mA": 6,                     # A module LED + optocoupler
    "relay_in_series_ohm": 1000,                    # A typical module input resistor (opto LED), measure yours
    "opto_led_vf": 1.2, "npn_vbe": 0.7, "npn_vce_sat": 0.2,  # A typical small-signal values
    # Buck + battery -------------------------------------------------------
    "buck_vout": 5.0,                               # design choice: stays at 5.0 V (NOT raised)
    "buck_vin_min": 4.5, "buck_vin_max": 28, "buck_iout_max": 3.0,  # D [MP]
    "buck_eff": 0.85,                               # A conservative for 5 V / 0.1-0.3 A
    "cell_v_min": 3.0, "cell_v_nom": 3.7, "cell_v_max": 4.2,  # A standard Li-ion 18650
    "cell_mAh": 2500,                               # A - read the capacity printed on YOUR cells
    # Our bench measurements ----------------------------------------------
    "meas_buck_open_V": 5.10,                       # M buck output, node not running (2026-11-28)
    "meas_vin_running_V": 4.81,                     # M ESP32 VIN-GND with the node running (2026-11-28)
    "meas_idle_mA": 80,                             # A node current at that moment (ESP32+RX+sensors+Iq), not measured
    # Firmware / radio -----------------------------------------------------
    "lora_sf": 7, "lora_bw": 125e3, "lora_cr": 1, "lora_preamble": 8, "lora_crc": 1, "lora_explicit": 1,
    "packet_bytes": len("node_id=1,zone=A,moisture=4095,moist_pct=100,temp=25.20,humidity=58.70,"
                        "valve=0,seq=123,boots=14,rst=TASK_WDT,up=1234,bo=0,wdt=0"),
    "send_interval_s": 10,
    # Capacitor sizing assumptions -----------------------------------------
    "reg_response_s": 50e-6,                        # A time for buck/LDO loop to catch a load step
    "allowed_dip_33_V": 0.05, "allowed_dip_5_V": 0.10,
    "en_r_ohm": 10e3, "en_c_board_uF": 0.1,         # D [DEVKIT] schematic: 10k pull-up + 0.1 uF on EN
    "en_c_recommended_uF": 1.0,                     # D Espressif HW design guidelines: R=10k, C=1uF
}


def lora_time_on_air(s=SPEC, pl=None):
    """Semtech AN1200.13 / SX127x datasheet formula. Returns seconds."""
    pl = s["packet_bytes"] if pl is None else pl
    sf, bw, cr = s["lora_sf"], s["lora_bw"], s["lora_cr"]
    de = 1 if (2 ** sf / bw) > 16e-3 else 0          # low-data-rate optimise only for Ts > 16 ms
    h = 0 if s["lora_explicit"] else 1
    ts = 2 ** sf / bw
    n_pay = 8 + max(math.ceil((8 * pl - 4 * sf + 28 + 16 * s["lora_crc"] - 20 * h) /
                              (4 * (sf - 2 * de))) * (cr + 4), 0)
    return (s["lora_preamble"] + 4.25) * ts + n_pay * ts


def compute(s=SPEC):
    r = {}
    r["toa_s"] = lora_time_on_air(s)

    # ---- current budget (mA) ----
    r["i33_idle"] = s["esp_run_mA_max"] + s["sx_rx_mA"] + s["dht_mA"] + s["soil_mA"] + s["led_mA"]
    r["i33_tx17"] = r["i33_idle"] - s["sx_rx_mA"] + s["sx_tx17_mA"]
    r["i33_tx20"] = r["i33_idle"] - s["sx_rx_mA"] + s["sx_tx20_mA"]
    r["i_relay"] = s["relay_coil_mA_045W"] + s["relay_module_extra_mA"]          # use the bigger coil
    r["i5_peak17"] = r["i33_tx17"] + s["ams_iq_mA_max"] + r["i_relay"]
    r["i5_peak20"] = r["i33_tx20"] + s["ams_iq_mA_max"] + r["i_relay"]

    # ---- regulator headroom ----
    r["vin_min_guaranteed"] = 3.3 + s["ams_dropout_max"]
    r["vin_min_typical"] = 3.3 + s["ams_dropout_typ"]
    r["drop_budget_V"] = s["buck_vout"] - r["vin_min_guaranteed"]
    r["r_path_max_ohm"] = r["drop_budget_V"] / (r["i5_peak17"] / 1000)

    # ---- what our measurement implies ----
    r["r_meas_ohm"] = (s["meas_buck_open_V"] - s["meas_vin_running_V"]) / (s["meas_idle_mA"] / 1000)
    r["vin_pred_peak"] = s["meas_buck_open_V"] - r["r_meas_ohm"] * r["i5_peak17"] / 1000
    r["v33_pred_peak"] = min(3.3, r["vin_pred_peak"] - s["ams_dropout_typ"])
    r["i_tx10_first"] = r["i33_idle"] - s["sx_rx_mA"] + 45 + s["ams_iq_mA_max"]  # A ~45 mA at 10 dBm (not in datasheet)
    r["vin_pred_tx10"] = s["meas_buck_open_V"] - r["r_meas_ohm"] * r["i_tx10_first"] / 1000

    # ---- target wiring ----
    r["r_target_ohm"] = 0.3
    r["vin_target_peak"] = s["buck_vout"] - r["r_target_ohm"] * r["i5_peak17"] / 1000
    r["margin_target_V"] = r["vin_target_peak"] - r["vin_min_guaranteed"]

    # ---- AMS1117 heat ----
    r["ams_p_W"] = (s["buck_vout"] - 3.3) * r["i33_tx17"] / 1000
    r["ams_dT"] = r["ams_p_W"] * s["sot223_theta_ja"]

    # ---- capacitors ----
    r["c_holdup_whole_burst_uF"] = s["sx_tx17_mA"] / 1000 * r["toa_s"] / 0.2 * 1e6
    r["c_lora_step_uF"] = s["sx_tx17_mA"] / 1000 * s["reg_response_s"] / s["allowed_dip_33_V"] * 1e6
    r["c_vin_step_uF"] = (s["sx_tx17_mA"] + r["i_relay"]) / 1000 * (2 * s["reg_response_s"]) / s["allowed_dip_5_V"] * 1e6
    r["en_tau_board_ms"] = s["en_r_ohm"] * s["en_c_board_uF"] * 1e-6 * 1e3
    r["en_tau_new_ms"] = s["en_r_ohm"] * (s["en_c_board_uF"] + s["en_c_recommended_uF"]) * 1e-6 * 1e3
    r["en_release_new_ms"] = r["en_tau_new_ms"] * math.log(1 / (1 - 0.75))   # EN must reach 0.75*VDD

    # ---- relay driver ----
    r["ib_mA"] = (3.3 - s["npn_vbe"]) / 1.0 - s["npn_vbe"] / 10.0              # 1k base, 10k pull-down (k-ohm -> mA)
    r["ic_opto_mA"] = (s["buck_vout"] - s["opto_led_vf"] - s["npn_vce_sat"]) / (s["relay_in_series_ohm"] / 1000)
    r["beta_forced_opto"] = r["ic_opto_mA"] / r["ib_mA"]
    r["beta_forced_coil"] = s["relay_coil_mA_045W"] / r["ib_mA"]
    r["gpio_pct"] = r["ib_mA"] / s["esp_gpio_source_mA"] * 100
    r["relay_pickup_V"] = s["relay_pickup_frac"] * 5
    r["relay_vmax_V"] = s["relay_vmax_frac"] * 5

    # ---- battery ----
    r["pack_v_min"] = 2 * s["cell_v_min"]; r["pack_v_nom"] = 2 * s["cell_v_nom"]; r["pack_v_max"] = 2 * s["cell_v_max"]
    r["pack_Wh"] = r["pack_v_nom"] * s["cell_mAh"] / 1000
    tx_avg = s["sx_tx17_mA"] * r["toa_s"] / s["send_interval_s"]
    r["i5_avg"] = (s["esp_run_mA_typ"] + 20) + s["sx_rx_mA"] + 5 + s["ams_iq_mA_max"] / 2 + tx_avg + 0.1 * r["i_relay"]
    r["p_batt_avg_W"] = s["buck_vout"] * r["i5_avg"] / 1000 / s["buck_eff"]
    r["runtime_h"] = 0.8 * r["pack_Wh"] / r["p_batt_avg_W"]
    r["i_batt_peak_A"] = s["buck_vout"] * r["i5_peak17"] / 1000 / s["buck_eff"] / r["pack_v_min"]
    r["buck_util_pct"] = r["i5_peak17"] / 1000 / s["buck_iout_max"] * 100
    return r


def report():
    s, r = SPEC, compute()
    print(f"packet {s['packet_bytes']} B -> LoRa time on air {r['toa_s'] * 1000:.0f} ms")
    print(f"3.3V rail: idle {r['i33_idle']:.0f} mA, TX17 {r['i33_tx17']:.0f} mA, TX20 {r['i33_tx20']:.0f} mA")
    print(f"relay branch {r['i_relay']:.0f} mA; 5V peak {r['i5_peak17']:.0f} mA (17 dBm) / {r['i5_peak20']:.0f} mA (20 dBm)")
    print(f"VIN needed: {r['vin_min_guaranteed']:.2f} V guaranteed / {r['vin_min_typical']:.2f} V typical")
    print(f"drop budget from 5.0 V: {r['drop_budget_V']:.2f} V -> path resistance must be <= {r['r_path_max_ohm']:.2f} ohm")
    print(f"measured path resistance ~{r['r_meas_ohm']:.1f} ohm -> VIN at peak {r['vin_pred_peak']:.2f} V, "
          f"3V3 ~{r['v33_pred_peak']:.2f} V; at first TX(10 dBm) VIN {r['vin_pred_tx10']:.2f} V")
    print(f"target 0.3 ohm -> VIN at peak {r['vin_target_peak']:.2f} V, margin {r['margin_target_V']:.2f} V")
    print(f"AMS1117 {r['ams_p_W']:.2f} W -> +{r['ams_dT']:.0f} C")
    print(f"caps: whole-burst hold-up would need {r['c_holdup_whole_burst_uF']:,.0f} uF (impossible); "
          f"LoRa step {r['c_lora_step_uF']:.0f} uF -> use 100 uF; VIN step {r['c_vin_step_uF']:.0f} uF -> use 470 uF")
    print(f"EN tau {r['en_tau_board_ms']:.1f} ms -> {r['en_tau_new_ms']:.1f} ms, reset released ~{r['en_release_new_ms']:.0f} ms")
    print(f"relay: Ib {r['ib_mA']:.2f} mA ({r['gpio_pct']:.0f}% of GPIO), Ic(opto) {r['ic_opto_mA']:.1f} mA, "
          f"forced beta {r['beta_forced_opto']:.1f} (opto) / {r['beta_forced_coil']:.0f} (bare coil); "
          f"pick-up {r['relay_pickup_V']:.2f} V, max {r['relay_vmax_V']:.1f} V")
    print(f"battery {r['pack_v_min']:.1f}-{r['pack_v_max']:.1f} V, {r['pack_Wh']:.1f} Wh; avg 5V {r['i5_avg']:.0f} mA -> "
          f"{r['p_batt_avg_W']:.2f} W -> ~{r['runtime_h']:.0f} h; peak batt {r['i_batt_peak_A']:.2f} A; buck {r['buck_util_pct']:.0f}% used")


if __name__ == "__main__":
    report()
