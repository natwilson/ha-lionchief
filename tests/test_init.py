from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bleak.exc import BleakError
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.lionchief.const import CONF_ADDRESS, DOMAIN

from .conftest import ADDRESS, NAME, service_info

BT = "custom_components.lionchief.train.bluetooth"
TRAIN = "custom_components.lionchief.train"
# What an automatic connect sends: speed 0, horn off, bell off.
STOP = "004500bb"
RECONNECT = [STOP, "004800b8", "004700b9"]


@pytest.fixture(autouse=True)
def no_auto_connect(request):
    """Most tests check frames sent by entities, so skip the automatic
    connect-and-stop unless a test is marked auto_connect."""
    if request.node.get_closest_marker("auto_connect"):
        yield
        return
    with patch(f"{TRAIN}.LionChiefTrain._maybe_connect"):
        yield


@pytest.fixture
def client():
    """The BleakClient that bleak-retry-connector would return."""
    c = MagicMock()
    c.is_connected = True
    c.write_gatt_char = AsyncMock()
    c.start_notify = AsyncMock()
    c.disconnect = AsyncMock()
    return c


@pytest.fixture
def bluetooth_mocks(client):
    callbacks = {}

    def register(hass, cb, matcher, mode):
        callbacks["adv"] = cb
        return lambda: None

    def track(hass, cb, address, connectable):
        callbacks["gone"] = cb
        return lambda: None

    with patch(
        "custom_components.lionchief.bluetooth.async_ble_device_from_address",
        return_value=service_info().device,
    ), patch(f"{BT}.async_register_callback", side_effect=register), patch(
        f"{BT}.async_address_present", return_value=True
    ), patch(
        f"{BT}.async_track_unavailable", side_effect=track
    ), patch(
        "lionchief.connection.establish_connection", AsyncMock(return_value=client)
    ):
        yield callbacks


def frames(client):
    return [c.args[1].hex() for c in client.write_gatt_char.await_args_list]


async def setup_entry(hass) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, title=NAME, unique_id=ADDRESS, data={CONF_ADDRESS: ADDRESS})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry


def entity_id(hass, platform, key):
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{ADDRESS}_{key}")


async def test_not_ready_when_out_of_range(hass):
    entry = MockConfigEntry(domain=DOMAIN, title=NAME, unique_id=ADDRESS, data={CONF_ADDRESS: ADDRESS})
    entry.add_to_hass(hass)
    with patch("custom_components.lionchief.bluetooth.async_ble_device_from_address", return_value=None):
        await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_entities_created_unknown_and_assumed(hass, bluetooth_mocks):
    await setup_entry(hass)
    for platform, key, assumed in [
        ("number", "speed", True), ("number", "master_volume", True),
        ("number", "engine_volume", True), ("number", "horn_volume", True),
        ("number", "bell_volume", True), ("number", "speech_volume", True),
        ("select", "direction", True),
        ("switch", "lights", True), ("switch", "horn", True), ("switch", "bell", True),
        ("button", "stop", False), ("button", "announcement_ready_to_roll", False),
        ("button", "announcement_penna_flyer", False), ("button", "announcement_random", False),
    ]:
        state = hass.states.get(entity_id(hass, platform, key))
        assert state is not None, key
        assert state.state == STATE_UNKNOWN, key
        assert state.attributes.get("assumed_state", False) is assumed, key
    assert hass.states.get(entity_id(hass, "number", "speed")).attributes["max"] == 31
    assert len(er.async_entries_for_config_entry(er.async_get(hass), hass.config_entries.async_entries(DOMAIN)[0].entry_id)) == 18


async def test_controls_send_frames_and_update_state(hass, bluetooth_mocks, client):
    await setup_entry(hass)
    speed = entity_id(hass, "number", "speed")
    await hass.services.async_call("number", "set_value", {"entity_id": speed, "value": 31}, blocking=True)
    await hass.services.async_call(
        "select", "select_option",
        {"entity_id": entity_id(hass, "select", "direction"), "option": "reverse"}, blocking=True,
    )
    for key in ("lights", "horn", "bell"):
        await hass.services.async_call("switch", "turn_on", {"entity_id": entity_id(hass, "switch", key)}, blocking=True)
    await hass.services.async_call("switch", "turn_off", {"entity_id": entity_id(hass, "switch", "horn")}, blocking=True)
    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id(hass, "number", "master_volume"), "value": 7}, blocking=True
    )
    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id(hass, "number", "engine_volume"), "value": 0}, blocking=True
    )
    await hass.services.async_call(
        "button", "press", {"entity_id": entity_id(hass, "button", "announcement_ready_to_roll")}, blocking=True
    )
    await hass.services.async_call("button", "press", {"entity_id": entity_id(hass, "button", "stop")}, blocking=True)

    # Without the checksum byte, these are the frames the real engine obeyed.
    assert [f[:-2] for f in frames(client)] == [
        "00451f", "004602", "005101", "004801", "004701", "004800", "004c07",
        "00440400", "004d0100", "004500",
    ]
    assert hass.states.get(entity_id(hass, "number", "engine_volume")).state == "0"
    assert hass.states.get(speed).state == "0"
    assert hass.states.get(entity_id(hass, "select", "direction")).state == "reverse"
    assert hass.states.get(entity_id(hass, "switch", "lights")).state == STATE_ON
    assert hass.states.get(entity_id(hass, "switch", "horn")).state == "off"


async def test_failed_write_raises_and_keeps_state(hass, bluetooth_mocks, client):
    await setup_entry(hass)
    client.write_gatt_char.side_effect = BleakError("out of range")
    lights = entity_id(hass, "switch", "lights")
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("switch", "turn_on", {"entity_id": lights}, blocking=True)
    assert hass.states.get(lights).state == STATE_UNKNOWN


async def test_unavailable_until_seen_again(hass, bluetooth_mocks, client):
    await setup_entry(hass)
    lights = entity_id(hass, "switch", "lights")
    bluetooth_mocks["gone"](service_info())
    await hass.async_block_till_done()
    assert hass.states.get(lights).state == STATE_UNAVAILABLE

    bluetooth_mocks["adv"](service_info(), None)
    await hass.async_block_till_done()
    assert hass.states.get(lights).state == STATE_UNKNOWN


async def test_connected_train_stays_available_when_not_advertising(hass, bluetooth_mocks, client):
    await setup_entry(hass)
    lights = entity_id(hass, "switch", "lights")
    await hass.services.async_call("switch", "turn_on", {"entity_id": lights}, blocking=True)
    bluetooth_mocks["gone"](service_info())
    await hass.async_block_till_done()
    assert hass.states.get(lights).state == STATE_ON


async def test_unload_stops_moving_train_and_disconnects(hass, bluetooth_mocks, client):
    entry = await setup_entry(hass)
    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id(hass, "number", "speed"), "value": 10}, blocking=True
    )
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert frames(client)[-1] == STOP
    client.disconnect.assert_awaited_once()


async def test_engine_notifications_update_state(hass, bluetooth_mocks, client):
    await setup_entry(hass)
    lights = entity_id(hass, "switch", "lights")
    await hass.services.async_call("switch", "turn_on", {"entity_id": lights}, blocking=True)
    handler = client.start_notify.await_args.args[1]

    handler(None, bytearray.fromhex("008102060200cc0d"))  # status: speed 6, reverse
    handler(None, bytearray.fromhex("005100"))            # not a status frame: ignored
    await hass.async_block_till_done()

    assert hass.states.get(entity_id(hass, "number", "speed")).state == "6"
    assert hass.states.get(entity_id(hass, "select", "direction")).state == "reverse"
    assert hass.states.get(lights).state == "on"


async def test_unload_stops_train_with_unknown_speed(hass, bluetooth_mocks, client):
    entry = await setup_entry(hass)
    await hass.services.async_call("switch", "turn_on", {"entity_id": entity_id(hass, "switch", "lights")}, blocking=True)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert frames(client)[-1] == STOP


@pytest.mark.auto_connect
async def test_auto_connects_and_stops_when_advertising(hass, bluetooth_mocks, client):
    await setup_entry(hass)
    await hass.async_block_till_done()
    # Speed 0 stops the engine's waiting beeps.
    assert frames(client) == RECONNECT
    assert hass.states.get(entity_id(hass, "number", "speed")).state == "0"

    # Advertisements while connected don't reconnect.
    bluetooth_mocks["adv"](service_info(), None)
    await hass.async_block_till_done()
    assert frames(client) == RECONNECT


@pytest.mark.auto_connect
async def test_auto_reconnects_after_link_drops(hass, bluetooth_mocks, client):
    with patch("lionchief.connection.establish_connection", AsyncMock(return_value=client)) as connect:
        await setup_entry(hass)
        await hass.async_block_till_done()
        assert connect.await_count == 1

        # e.g. derailed: the engine drops the link and advertises again, with
        # the same data, so HA reports no new advertisement.
        client.is_connected = False
        connect.await_args.kwargs["disconnected_callback"](client)
        await hass.async_block_till_done()
        assert connect.await_count == 1  # waits RECONNECT_DELAY first

        def reconnect(*args, **kwargs):
            client.is_connected = True
            return client

        connect.side_effect = reconnect

        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=3))
        await hass.async_block_till_done()
        assert connect.await_count == 2
    assert frames(client) == RECONNECT * 2


@pytest.mark.auto_connect
async def test_auto_connect_failure_retries_later(hass, bluetooth_mocks, client):
    connect = AsyncMock(side_effect=BleakError("busy"))
    with patch("lionchief.connection.establish_connection", connect):
        await setup_entry(hass)
        await hass.async_block_till_done()
        assert connect.await_count == 1

        bluetooth_mocks["adv"](service_info(), None)  # retry pending: no extra attempt
        await hass.async_block_till_done()
        assert connect.await_count == 1

        connect.side_effect = None
        connect.return_value = client
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
        await hass.async_block_till_done()
        assert connect.await_count == 2
    assert frames(client) == RECONNECT


@pytest.mark.auto_connect
async def test_no_auto_connect_when_out_of_range(hass, bluetooth_mocks, client):
    with patch(f"{BT}.async_address_present", return_value=False), patch(
        "lionchief.connection.establish_connection", AsyncMock(return_value=client)
    ) as connect:
        await setup_entry(hass)
        await hass.async_block_till_done()
    connect.assert_not_awaited()


@pytest.mark.auto_connect
async def test_unload_cancels_pending_reconnect(hass, bluetooth_mocks, client):
    with patch("lionchief.connection.establish_connection", AsyncMock(return_value=client)) as connect:
        entry = await setup_entry(hass)
        await hass.async_block_till_done()
        client.is_connected = False
        connect.await_args.kwargs["disconnected_callback"](client)
        await hass.async_block_till_done()
        assert await hass.config_entries.async_unload(entry.entry_id)
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=60))
        await hass.async_block_till_done()
        assert connect.await_count == 1


@pytest.mark.auto_connect
async def test_reconnect_restores_volumes_and_clears_sounds(hass, bluetooth_mocks, client):
    with patch("lionchief.connection.establish_connection", AsyncMock(return_value=client)) as connect:
        await setup_entry(hass)
        await hass.async_block_till_done()
        for key, value in (("master_volume", 5), ("engine_volume", 0)):
            await hass.services.async_call(
                "number", "set_value", {"entity_id": entity_id(hass, "number", key), "value": value}, blocking=True
            )
        for key in ("lights", "horn"):
            await hass.services.async_call("switch", "turn_on", {"entity_id": entity_id(hass, "switch", key)}, blocking=True)
        client.write_gatt_char.reset_mock()

        # Power lost (e.g. derailed) and back.
        client.is_connected = False
        connect.await_args.kwargs["disconnected_callback"](client)
        await hass.async_block_till_done()

        def reconnect(*args, **kwargs):
            client.is_connected = True
            return client

        connect.side_effect = reconnect
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=3))
        await hass.async_block_till_done()

    assert [f[:-2] for f in frames(client)] == ["004500", "004c05", "00440400", "004800", "004700"]
    assert hass.states.get(entity_id(hass, "number", "master_volume")).state == "5"
    assert hass.states.get(entity_id(hass, "number", "engine_volume")).state == "0"
    assert hass.states.get(entity_id(hass, "switch", "horn")).state == "off"
    assert hass.states.get(entity_id(hass, "switch", "lights")).state == STATE_UNKNOWN
