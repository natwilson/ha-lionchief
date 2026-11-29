"""Direction of travel."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import LionChiefConfigEntry
from .const import DIRECTION_FORWARD, DIRECTION_REVERSE
from .entity import LionChiefEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LionChiefConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([LionChiefDirection(entry.runtime_data, "direction")])


class LionChiefDirection(LionChiefEntity, SelectEntity):
    _attr_options = [DIRECTION_FORWARD, DIRECTION_REVERSE]
    _attr_assumed_state = False  # the engine reports its direction

    @property
    def current_option(self) -> str | None:
        forward = self.train.state.forward
        if forward is None:
            return None
        return DIRECTION_FORWARD if forward else DIRECTION_REVERSE

    async def async_select_option(self, option: str) -> None:
        forward = option == DIRECTION_FORWARD
        await self.train.async_send(
            lambda: self.train.connection.motor.set_movement_direction(forward),
            lambda state: setattr(state, "forward", forward),
        )
