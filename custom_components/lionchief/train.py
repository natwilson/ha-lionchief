"""One LionChief locomotive: its BLE connection, last known state and availability."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from bleak.exc import BleakError
from lionchief import LionChiefConnection, SoundSource, TrainStatus

from homeassistant.components import bluetooth
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later

_LOGGER = logging.getLogger(__name__)

# After the link drops, wait this long before reconnecting.
RECONNECT_DELAY = 2.0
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
        self._retry_unsub: CALLBACK_TYPE | None = None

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
        if self._retry_unsub is not None:
            self._retry_unsub()
            self._retry_unsub = None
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
        """Connect in the background if the train is in range and not connected.

        A powered engine with no controller connected beeps until one connects
        and sends a command: after a power-up, a derailment, or a dropped link.
        """
        if self._stopping or self.connection.is_connected or self._retry_unsub is not None:
            return
        if self._connect_task is not None and not self._connect_task.done():
            return
        if not bluetooth.async_address_present(self.hass, self.address, connectable=True):
            # Out of range or unpowered. HA forgets it after a while, and its
            # next advertisement then calls _on_advertisement.
            return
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
            self.state.speed = 0
            await self._async_restore_settings()
        except (BleakError, TimeoutError) as err:
            _LOGGER.debug("Could not connect to %s automatically: %s", self.name, err)
            self._schedule_retry(AUTO_CONNECT_RETRY)
            self._notify()
            return
        _LOGGER.debug("Connected to %s automatically, sent stop and restored settings", self.name)
        self._notify()

    async def _async_restore_settings(self) -> None:
        """Bring a reset engine back in line with what HA last set.

        The link is usually lost because the engine lost power (switched off
        or derailed), which resets it, so its volumes and lights may no longer
        match what HA shows. Re-send the volumes set from HA (re-sending is
        harmless if nothing changed), make sure the horn and bell are off, and
        forget the lights.
        """
        state = self.state
        sound = self.connection.sound
        if state.master_volume is not None:
            await sound.set_master_volume(state.master_volume)
        for source, volume in list(state.sound_volumes.items()):
            await sound.set_sound_volume(source, volume)
        await sound.set_horn(False)
        state.horn = False
        await sound.set_bell(False)
        state.bell = False
        state.lights = None

    @callback
    def _schedule_retry(self, delay: float) -> None:
        if self._stopping or self._retry_unsub is not None:
            return

        @callback
        def _retry(_now) -> None:
            self._retry_unsub = None
            self._maybe_connect()

        self._retry_unsub = async_call_later(self.hass, delay, _retry)

    def _on_disconnected(self, _connection: LionChiefConnection) -> None:
        self.hass.loop.call_soon_threadsafe(self._on_link_lost)

    @callback
    def _on_link_lost(self) -> None:
        _LOGGER.debug("%s disconnected", self.name)
        self._notify()
        # The engine goes back to advertising exactly as before, and HA only
        # reports advertisements that change, so don't wait for one.
        self._schedule_retry(RECONNECT_DELAY)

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
