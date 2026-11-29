"""One LionChief locomotive: its BLE connection, last known state and availability."""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from bleak.exc import BleakError
from lionchief import LionChiefConnection, SoundSource, TrainStatus

from homeassistant.components import bluetooth
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

_LOGGER = logging.getLogger(__name__)

# After a failed automatic connection, wait this long before trying again.
AUTO_CONNECT_RETRY = 30.0


@dataclass
class TrainState:
    """Last known state: what we last sent, corrected by the engine's
    occasional status frames (speed, direction). The engine doesn't
    acknowledge commands. None until known."""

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
        self._stopping = False
        self._connect_task: asyncio.Task | None = None
        self._last_attempt: float | None = None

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
        self._maybe_connect()

    async def async_stop(self) -> None:
        """Stop the train if it is (or may be) moving, then drop the link."""
        self._stopping = True
        while self._unsubs:
            self._unsubs.pop()()
        if self._connect_task is not None and not self._connect_task.done():
            self._connect_task.cancel()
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
        self._maybe_connect()

    @callback
    def _on_unavailable(self, service_info: bluetooth.BluetoothServiceInfoBleak) -> None:
        self._seen = False
        self._notify()

    @callback
    def _maybe_connect(self) -> None:
        """Connect in the background when the train is advertising.

        A powered engine with no controller connected beeps until one connects
        and sends a command. It advertises only while nothing is connected, so
        an advertisement means it is waiting (after a power-up, a derailment,
        or a dropped link).
        """
        if self._stopping or self.connection.is_connected:
            return
        if self._connect_task is not None and not self._connect_task.done():
            return
        now = time.monotonic()
        if self._last_attempt is not None and now - self._last_attempt < AUTO_CONNECT_RETRY:
            return
        self._last_attempt = now
        self._connect_task = self.hass.async_create_background_task(
            self._async_auto_connect(), f"lionchief auto-connect {self.address}"
        )

    async def _async_auto_connect(self) -> None:
        """Connect and send speed 0, which stops the waiting beeps.

        The link was down, so whatever speed the train had is no longer
        controlled; stopping it is the safe state to come back to.
        """
        try:
            await self.connection.connect()
            await self.connection.motor.stop()
        except (BleakError, TimeoutError) as err:
            _LOGGER.debug("Could not connect to %s automatically: %s", self.name, err)
            return
        self._last_attempt = None
        self.state.speed = 0
        self._notify()

    def _on_disconnected(self, _connection: LionChiefConnection) -> None:
        _LOGGER.debug("%s disconnected", self.name)
        self.hass.loop.call_soon_threadsafe(self._notify)

    def _on_notification(self, status: TrainStatus) -> None:
        self.hass.loop.call_soon_threadsafe(self._apply_status, status)

    @callback
    def _apply_status(self, status: TrainStatus) -> None:
        self.state.speed, self.state.forward = status.speed, status.forward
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
