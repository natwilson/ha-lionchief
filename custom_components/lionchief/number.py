"""Speed and volumes."""
from __future__ import annotations

from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

from lionchief import MAX_MASTER_VOLUME, MAX_SOUND_VOLUME, MAX_SPEED, LionChiefConnection, SoundSource

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import LionChiefConfigEntry
from .entity import LionChiefEntity
from .train import LionChiefTrain, TrainState


@dataclass(frozen=True, kw_only=True)
class LionChiefNumberDescription(NumberEntityDescription):
    get_fn: Callable[[TrainState], int | None]
    set_fn: Callable[[LionChiefConnection, int], Coroutine[Any, Any, None]]
    store_fn: Callable[[TrainState, int], None]
    assumed: bool = True


def _sound(source: SoundSource) -> dict[str, Any]:
    def store(state: TrainState, value: int) -> None:
        state.sound_volumes[source] = value

    return {
        "native_max_value": MAX_SOUND_VOLUME,
        "entity_category": EntityCategory.CONFIG,
        "get_fn": lambda s: s.sound_volumes.get(source),
        "set_fn": lambda c, v: c.sound.set_sound_volume(source, v),
        "store_fn": store,
    }


def _store_speed(state: TrainState, value: int) -> None:
    state.speed = value


def _store_master(state: TrainState, value: int) -> None:
    state.master_volume = value


NUMBERS = (
    LionChiefNumberDescription(
        key="speed",
        native_max_value=MAX_SPEED,
        get_fn=lambda s: s.speed,
        set_fn=lambda c, v: c.motor.set_speed(v),
        store_fn=_store_speed,
        assumed=False,  # the engine reports its speed
    ),
    LionChiefNumberDescription(
        key="master_volume",
        native_max_value=MAX_MASTER_VOLUME,
        entity_category=EntityCategory.CONFIG,
        get_fn=lambda s: s.master_volume,
        set_fn=lambda c, v: c.sound.set_master_volume(v),
        store_fn=_store_master,
    ),
    LionChiefNumberDescription(key="engine_volume", **_sound(SoundSource.ENGINE)),
    LionChiefNumberDescription(key="horn_volume", **_sound(SoundSource.HORN)),
    LionChiefNumberDescription(key="bell_volume", **_sound(SoundSource.BELL)),
    LionChiefNumberDescription(key="speech_volume", **_sound(SoundSource.SPEECH)),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LionChiefConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(LionChiefNumber(entry.runtime_data, d) for d in NUMBERS)


class LionChiefNumber(LionChiefEntity, NumberEntity):
    entity_description: LionChiefNumberDescription
    _attr_native_min_value = 0
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    def __init__(self, train: LionChiefTrain, description: LionChiefNumberDescription) -> None:
        super().__init__(train, description.key)
        self.entity_description = description
        self._attr_assumed_state = description.assumed

    @property
    def native_value(self) -> int | None:
        return self.entity_description.get_fn(self.train.state)

    async def async_set_native_value(self, value: float) -> None:
        number = round(value)
        description = self.entity_description
        await self.train.async_send(
            lambda: description.set_fn(self.train.connection, number),
            lambda state: description.store_fn(state, number),
        )
