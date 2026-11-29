"""Stop and conductor announcements."""
from __future__ import annotations

from lionchief import Announcement

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import LionChiefConfigEntry
from .entity import LionChiefEntity
from .train import LionChiefTrain


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LionChiefConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    train = entry.runtime_data
    async_add_entities(
        [LionChiefStop(train, "stop")]
        + [LionChiefAnnouncement(train, a) for a in Announcement]
    )


class LionChiefStop(LionChiefEntity, ButtonEntity):
    _attr_assumed_state = False

    async def async_press(self) -> None:
        await self.train.async_send(
            self.train.connection.motor.stop, lambda state: setattr(state, "speed", 0)
        )


class LionChiefAnnouncement(LionChiefEntity, ButtonEntity):
    _attr_assumed_state = False

    def __init__(self, train: LionChiefTrain, announcement: Announcement) -> None:
        super().__init__(train, f"announcement_{announcement.name.lower()}")
        self._announcement = announcement

    async def async_press(self) -> None:
        await self.train.async_send(
            lambda: self.train.connection.sound.play_announcement(self._announcement)
        )
