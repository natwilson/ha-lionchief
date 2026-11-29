"""One LionChief locomotive: its BLE connection, last known state and availability."""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from bleak.exc import BleakError
from lionchief import (
    CommandEcho,
    Direction,
    LionChiefBluetoothCommands as Cmd,
    LionChiefConnection,
    SoundSource,
    TrainStatus,
)

from homeassistant.components import bluetooth
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

_LOGGER = logging.getLogger(__name__)


@dataclass
class TrainState:
    """Last known state: from the engine's status frames and command echoes,
    or what we sent. None until known."""

    speed: int | None = None
    forward: bool | None = None
    lights: bool | None = None
    horn: bool | None = None
    bell: bool | None = None
    master_volume: int | None = None
    sound_volumes: dict[SoundSource, int] = field(default_factory=dict)


class LionChiefTrain:
    def __init__(self, hass: HomeAssistant, address: str, name: str, ble_device) -> None:
        self.hass = hass
        self.address = address
        self.name = name
        self.state = TrainState()
        self.connection = LionChiefConnection(
            ble_device,
            disconnected_callback=self._on_disconnected,
            notification_callback=self._on_notification,
        )
        self._seen = True
        self._listeners: list[CALLBACK_TYPE] = []
        self._unsubs: list[CALLBACK_TYPE] = []

    @property
    def available(self) -> bool:
        # A connected train stops advertising, so "not seen" alone is not
        # "unavailable".
        return self._seen or self.connection.is_connected

    @callback
    def async_start(self) -> None:
        self._unsubs.append(
            bluetooth.async_register_callback(
                self.hass,
                self._on_advertisement,
                bluetooth.BluetoothCallbackMatcher(address=self.address, connectable=True),
                bluetooth.BluetoothScanningMode.PASSIVE,
            )
        )
        self._unsubs.append(
            bluetooth.async_track_unavailable(
                self.hass, self._on_unavailable, self.address, connectable=True
            )
        )

    async def async_stop(self) -> None:
        """Stop the train if it is (or may be) moving, then drop the link."""
        while self._unsubs:
            self._unsubs.pop()()
        if self.connection.is_connected and self.state.speed != 0:
            try:
                await self.connection.motor.stop()
            except BleakError:
                _LOGGER.debug("Could not stop %s before disconnecting", self.name, exc_info=True)
        await self.connection.disconnect()

    @callback
    def async_add_listener(self, update: CALLBACK_TYPE) -> CALLBACK_TYPE:
        self._listeners.append(update)
        return lambda: self._listeners.remove(update)

    @callback
    def _notify(self) -> None:
        for update in list(self._listeners):
            update()

    @callback
    def _on_advertisement(
        self,
        service_info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        # The best path may change between the local adapter and a proxy.
        self.connection.set_ble_device(service_info.device, service_info.advertisement)
        if not self._seen:
            self._seen = True
            self._notify()

    @callback
    def _on_unavailable(self, service_info: bluetooth.BluetoothServiceInfoBleak) -> None:
        self._seen = False
        self._notify()

    def _on_disconnected(self, _connection: LionChiefConnection) -> None:
        _LOGGER.debug("%s disconnected", self.name)
        self.hass.loop.call_soon_threadsafe(self._notify)

    def _on_notification(self, message: TrainStatus | CommandEcho) -> None:
        self.hass.loop.call_soon_threadsafe(self._apply_notification, message)

    @callback
    def _apply_notification(self, message: TrainStatus | CommandEcho) -> None:
        state = self.state
        if isinstance(message, TrainStatus):
            state.speed, state.forward = message.speed, message.forward
        else:
            cmd, values = message.command_id, message.values
            if not values:
                return
            first = values[0]
            if cmd == Cmd.SetSpeed:
                state.speed = first
            elif cmd == Cmd.SetMovementDirection and first in (Direction.Forward, Direction.Reverse):
                state.forward = first == Direction.Forward
            elif cmd == Cmd.SetLightsState:
                state.lights = bool(first)
            elif cmd == Cmd.SetHornState:
                state.horn = bool(first)
            elif cmd == Cmd.SetBellState:
                state.bell = bool(first)
            elif cmd == Cmd.SetMasterVolume:
                state.master_volume = first
            elif cmd == Cmd.SetSoundVolume and len(values) >= 2 and first in iter(SoundSource):
                state.sound_volumes[SoundSource(first)] = values[1]
            else:
                return
        self._notify()

    async def async_send(
        self, command: Callable[[], Awaitable[Any]], update: Callable[[TrainState], None] | None = None
    ) -> None:
        """Run a library command, then record the new state."""
        try:
            await command()
        except (BleakError, TimeoutError) as err:
            raise HomeAssistantError(f"Could not reach {self.name}: {err}") from err
        if update is not None:
            update(self.state)
        self._notify()
