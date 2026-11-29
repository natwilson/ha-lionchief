# Lionel LionChief (Bluetooth) for Home Assistant

Control Lionel LionChief Bluetooth locomotives from Home Assistant, through the
host's Bluetooth adapter or an ESPHome Bluetooth proxy. Uses the
[lionchief-ble](https://github.com/natwilson/lionchief-ble) library.

## Entities

| Entity | Type | Notes |
|---|---|---|
| Speed | number (slider) | 0 (stopped) to 31; the engine reports it back |
| Direction | select | Forward / Reverse; the engine reports it back |
| Stop | button | Speed 0 |
| Lights | switch | |
| Horn | switch | Sounds until turned off |
| Bell | switch | Rings until turned off |
| Announcement: … | button | Random, Ready to Roll, Hey There, Squeaky, Water and Fire, Fastest Freight, Penna Flyer |
| Master volume | number (config) | 0 to 7 |
| Engine sound / Horn / Bell / Announcement volume | number (config) | 0 to 7; engine sound 0 silences the idle rumble |

The integration listens to the engine's notifications. Speed and direction
come from its status reports, and every other entity updates from the echo
the engine sends when it receives a command. After a restart, or after the
engine is power-cycled, entities show *unknown* until they are set or the
engine reports them. Volumes, lights, horn and bell are marked
`assumed_state`.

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

## License

MIT
