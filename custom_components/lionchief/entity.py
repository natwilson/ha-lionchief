"""Base entity shared by all LionChief platforms."""
from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, MANUFACTURER, MODEL
from .train import LionChiefTrain


class LionChiefEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    # Nothing is read back from the train; states are what HA last sent.
    _attr_assumed_state = True

    def __init__(self, train: LionChiefTrain, key: str) -> None:
        self.train = train
        self._attr_translation_key = key
        self._attr_unique_id = f"{train.address}_{key}"
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, train.address)},
            identifiers={(DOMAIN, train.address)},
            manufacturer=MANUFACTURER,
            model=MODEL,
            name=train.name,
        )

    @property
    def available(self) -> bool:
        return self.train.available

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.train.async_add_listener(self.async_write_ha_state))
