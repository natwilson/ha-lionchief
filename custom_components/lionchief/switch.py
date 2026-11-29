"""Lights, horn and bell."""
from __future__ import annotations

from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

from lionchief import LionChiefConnection

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import LionChiefConfigEntry
from .entity import LionChiefEntity
from .train import LionChiefTrain


@dataclass(frozen=True, kw_only=True)
class LionChiefSwitchDescription(SwitchEntityDescription):
    set_fn: Callable[[LionChiefConnection, bool], Coroutine[Any, Any, None]]


SWITCHES = (
    LionChiefSwitchDescription(key="lights", set_fn=lambda c, on: c.lighting.set_lights(on)),
    LionChiefSwitchDescription(key="horn", set_fn=lambda c, on: c.sound.set_horn(on)),
    LionChiefSwitchDescription(key="bell", set_fn=lambda c, on: c.sound.set_bell(on)),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LionChiefConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(LionChiefSwitch(entry.runtime_data, d) for d in SWITCHES)


class LionChiefSwitch(LionChiefEntity, SwitchEntity):
    entity_description: LionChiefSwitchDescription

    def __init__(self, train: LionChiefTrain, description: LionChiefSwitchDescription) -> None:
        super().__init__(train, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        return getattr(self.train.state, self.entity_description.key)

    async def _set(self, on: bool) -> None:
        key = self.entity_description.key
        await self.train.async_send(
            lambda: self.entity_description.set_fn(self.train.connection, on),
            lambda state: setattr(state, key, on),
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
