# Ritar UPS Monitoring for Zabbix

Monitor **Ritar RT-3KSLI-LCD** online UPS units in **Zabbix 7.0** via **Network UPS Tools (NUT)**. A single Zabbix host can discover multiple UPS units, collect their metrics, and display power and battery events on a shared dashboard.

[Installation](#installation) · [Battery voltage](#battery-voltage) · [Alerts](#alerts) · [Troubleshooting](#troubleshooting) · [MIT License](LICENSE)

## What it monitors

- UPS status, AC power state, and communication with NUT
- Input and output voltage, input frequency, UPS load, and temperature
- Battery voltage and charge, when exposed by the NUT driver
- Power loss, prolonged battery operation, bypass, and low battery

The template discovers UPS units by their NUT names and polls each unit every 15 seconds. The reference setup uses two Ritar RT-3KSLI-LCD units connected to a Linux host over USB-to-serial, with the `nutdrv_qx` driver and the `megatec` protocol.

## Repository files

| File | Purpose |
| --- | --- |
| [Zabbix template](mg_ups_ritar_rt_3ksli_nut_lld.yaml) | Importable YAML with discovery, items, triggers, and a dashboard |
| [nut_ritar.py](nut_ritar.py) | Python collector that reads UPS names and metrics through `upsc` |
| [ritar-nut.conf](ritar-nut.conf) | Zabbix Agent 2 user parameters for discovery and polling |
| [examples/ups.conf](examples/ups.conf) | NUT configuration example for two UPS units |

## Installation

### 1. Connect the UPS to NUT

Use the UPS monitoring cable to connect the device to the Linux host running NUT. If NUT runs inside a VM or container, make the serial device available to that guest. If NUT already polls the UPS, continue with the `upsc` checks below.

On Debian, add the relevant sections from [examples/ups.conf](examples/ups.conf) to `/etc/nut/ups.conf`. The example contains the serial paths from the reference host. Find the actual paths on your host and update each `port` as needed.

```sh
ls -l /dev/serial/by-path/
```

If the paths are hard to distinguish, connect the monitoring cables one at a time and compare the output. A `by-path` symlink can change when the cable moves to another USB port. Include one section per attached UPS.

For a new local NUT deployment, set `MODE=standalone` in `/etc/nut/nut.conf` and start the driver and `upsd` using your distribution's service manager. The optional battery estimation settings in the example are commented out. Enable them only after verifying the battery configuration and voltage readings for your UPS. [NUT configuration guide](https://networkupstools.org/docs/user-manual.chunked/Configuration_notes.html)

Check that `upsd` lists the device and returns its status and metrics. Replace `ritar1` with your NUT device name and repeat the checks for each UPS.

```sh
upsc -l 127.0.0.1:3493
upsc ritar1@127.0.0.1:3493 ups.status
upsc ritar1@127.0.0.1:3493
```

### 2. Install the collector and configure Zabbix Agent 2

Install Python 3, the NUT client (`/usr/bin/upsc`), and Zabbix Agent 2 on the host running `upsd`. The collector reads metrics from `127.0.0.1:3493`.

Run the following as root from the repository directory. If the agent uses a different `Include` directory, install the configuration there. When upgrading, replace the existing Ritar user-parameter file so each key is defined once.

```sh
install -d -m 0755 /usr/local/lib/zabbix
install -m 0644 nut_ritar.py /usr/local/lib/zabbix/
install -m 0644 ritar-nut.conf /etc/zabbix/zabbix_agent2.d/
runuser -u zabbix -- zabbix_agent2 -t nut.discovery
runuser -u zabbix -- zabbix_agent2 -t 'nut.snapshot[ritar1]'
systemctl restart zabbix-agent2
```

Both tests should return JSON containing `"ok": 1`. Use a UPS name listed by `upsc -l` for the snapshot test. If the driver reports `WAIT`, let it finish initializing and repeat the test.

### 3. Import the Zabbix template

1. Open **Data collection → Templates → Import** and select the [template YAML](mg_ups_ritar_rt_3ksli_nut_lld.yaml). When upgrading, enable creation and updates for template objects.
2. Link **mg: UPS Ritar RT-3KSLI NUT LLD** to the Linux host. Configure its passive Zabbix agent interface and allow the polling server or proxy in the agent's `Server` setting.
3. The default discovery filter matches names such as `ritar1` and `ritar2`. For other names, set `{$UPS.DISCOVERY.MATCHES}` on the host. Review the voltage, frequency, load, and temperature threshold macros for your installation.
4. Wait for discovery or run **Execute now** on **NUT: discovery snapshot**. Check **Monitoring → Latest data** and open the host dashboard **Ritar: Электропитание**.

## Battery voltage

Inspect the values published by NUT before setting a multiplier. Adjust the UPS names in this example to match your setup.

```sh
for ups in ritar1 ritar2; do
    printf '\n=== %s ===\n' "$ups"
    upsc "$ups@127.0.0.1:3493" |
        grep -E '^(battery\.(voltage(\.(nominal|low|high))?|packs|charge)|ups\.status):'
done
```

| Zabbix item | What it shows |
| --- | --- |
| **Battery voltage raw** | The value of `battery.voltage` returned by NUT |
| **Battery voltage real** | The raw value multiplied by `{$UPS.BATTERY.MULTIPLIER}` |
| **Battery charge (NUT estimate)** | The value of `battery.charge` published by the NUT driver |

Both UPS units in the reference setup reported `2.35`. With the template's default multiplier of `36`, Zabbix shows a calculated pack voltage of `84.6 V`. Compare that result with the pack voltage shown by the UPS, if available. If NUT already reports the full pack voltage, set the multiplier to `1` on the host. The driver may estimate charge from the battery parameters when the UPS does not supply it. [NUT nutdrv_qx documentation](https://networkupstools.org/docs/man/nutdrv_qx.html)

### Optional voltage alert

The built-in **Low battery** trigger uses the NUT `LB` status flag. For a separate voltage alert, define `{$UPS.BATTERY.VOLTAGE.MIN}` using the specifications of your battery pack, then add a trigger prototype with the expression below. It requires at least three readings within one minute, all below the threshold, and recent successful communication.

```text
last(/mg UPS Ritar RT-3KSLI NUT LLD/nut.communication[{#UPS.NAME}])=1
and nodata(/mg UPS Ritar RT-3KSLI NUT LLD/nut.communication[{#UPS.NAME}],1m)=0
and count(/mg UPS Ritar RT-3KSLI NUT LLD/nut.battery.voltage.real[{#UPS.NAME}],1m)>=3
and max(/mg UPS Ritar RT-3KSLI NUT LLD/nut.battery.voltage.real[{#UPS.NAME}],1m)<{$UPS.BATTERY.VOLTAGE.MIN}
```

The `62.4 V` value in the NUT example is specific to the reference installation.

## Alerts

| Event | Severity | Condition |
| --- | --- | --- |
| AC power lost | Information | NUT reports `OB` (on battery). |
| AC power lost for five minutes | Disaster | Regular readings confirm at least five minutes of battery operation. |
| UPS in bypass mode | Warning | The driver reports the `BYPASS` token, including in `OL BYPASS`. |

Both power-loss events recover when NUT confirms that line power has returned. The bypass event recovers when a valid status no longer includes `BYPASS`. A communication failure or `WAIT` status is handled by the communication trigger. [NUT status flags](https://networkupstools.org/historic/v2.8.1/docs/developer-guide.chunked/new-drivers.html) · [Zabbix trigger expressions](https://www.zabbix.com/documentation/7.0/en/manual/config/triggers/expression)

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `upsc -l` does not list the UPS | Verify the serial path, the NUT driver's access to the device, and the `upsd` service. |
| The agent reports `Unknown metric` | Check that the agent's `Include` directive loads `ritar-nut.conf`, then rerun the agent test. |
| NUT lists the UPS, but Zabbix does not discover it | Check `nut.discovery`, the discovery filter macro, and connectivity to the passive agent. |
| Battery voltage is too high on the dashboard | Compare **Battery voltage raw** with `upsc` and check the multiplier configured on the host. |
| The UPS display shows bypass, but Zabbix has no event | Query `ups.status` with `upsc` and check that the driver publishes the `BYPASS` token. |

## License

Released under the [MIT License](LICENSE).
