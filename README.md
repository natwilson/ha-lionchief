# Lionel LionChief (Bluetooth) for Home Assistant

Control Lionel LionChief Bluetooth locomotives from Home Assistant, through the
host's Bluetooth adapter or an ESPHome Bluetooth proxy. Uses the
[lionchief-ble](https://github.com/natwilson/lionchief-ble) library.

## Tested hardware

Developed and tested with the **Lionel Peppermint Railroad** ready-to-run
O-gauge set (**2523120**), whose engine advertises over Bluetooth as
`LC010A00`. Its LionChief remote is labelled **2524**.

| Set box | LionChief remote |
|---|---|
| <img src="images/peppermint-railroad-2523120-box.jpg" alt="Lionel Peppermint Railroad set 2523120 box" width="360"> | <img src="images/lionchief-remote-2524.jpg" alt="LionChief remote 2524" width="360"> |

The remote's controls map to this integration: the throttle knob (forward /
reverse) to **Speed** and **Direction**, and the whistle, voice and bell
buttons to **Horn**, the **Announcement** buttons and **Bell**. The engine
takes one Bluetooth connection at a time, so close the Lionel app before Home
Assistant connects. Whether the remote can be used while Home Assistant is
connected hasn't been tested yet.

Other LionChief Bluetooth engines use the same protocol and should work.
Reports of other models are welcome.

## Entities

| Entity | Type | Notes |
|---|---|---|
| Speed | number (slider) | 0 (stopped) to 31 |
| Direction | select | Forward / Reverse |
| Stop | button | Speed 0 |
| Lights | switch | |
| Horn | switch | Sounds until turned off |
| Bell | switch | Rings until turned off |
| Announcement: … | button | Random, Ready to Roll, Hey There, Squeaky, Water and Fire, Fastest Freight, Penna Flyer |
| Master volume | number (config) | 0 to 7 |
| Engine sound / Horn / Bell / Announcement volume | number (config) | 0 to 7; engine sound 0 silences the idle rumble |

The engine doesn't acknowledge commands, so entities show what Home Assistant
last sent and are marked `assumed_state`. The engine sometimes sends a status
report, and Speed and Direction are corrected from it when it does. After a
restart, or after the engine is power-cycled, entities show *unknown* until
they are set.

A powered engine with nothing connected beeps until a controller connects
and sends a command. So whenever the engine advertises (after it is powered
on, re-railed after a derailment, or after the link drops), Home Assistant
connects and sends speed 0, which stops the beeping. Losing the link usually
means the engine lost power and reset, so Home Assistant also re-sends the
volumes it last set (an engine sound of 0 stays off), turns the horn and bell
off, and shows the lights as unknown. Home Assistant then
holds the engine's only Bluetooth connection, so the Lionel app can't connect
while this integration is loaded; disable the config entry to use the app.

When the integration is unloaded or Home Assistant stops, the engine is sent
speed 0 (unless it is known to be stopped) before disconnecting.

Tested on an LC010A00 engine. At speed 3 it did not move; it needed about 6.

## Install

1. In HACS, add this repository as a custom repository (category *Integration*)
   and install **Lionel LionChief (Bluetooth)**. Restart Home Assistant.
2. Put the locomotive on powered track. Close the LionChief app: the
   locomotive accepts one Bluetooth connection at a time and stops advertising
   while connected.
3. It's discovered automatically under **Settings → Devices & services**, or
   add it with **Add integration → Lionel LionChief**. Discovery needs both
   the LionChief service UUID and a name starting with `LC`. The UUID alone is
   shared with Apple's widely copied Bluetooth sample code.

An ESPHome Bluetooth proxy must have `bluetooth_proxy: active: true` to make
connections.

## Protocol

See the [lionchief-ble README](https://github.com/natwilson/lionchief-ble#protocol).

## Development

```
pip install -r requirements_test.txt
pytest
```

## Disclaimer

This is an independent, community project. It is not affiliated with,
endorsed by, or supported by Lionel, LLC. "Lionel" and "LionChief" are
trademarks of Lionel, LLC, used here only to describe compatibility.
Use it at your own risk.

## License

MIT
