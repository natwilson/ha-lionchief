from unittest.mock import patch

import pytest
from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from lionchief import LIONCHIEF_SERVICE_UUID

ADDRESS = "AA:BB:CC:DD:EE:FF"
NAME = "LC010A00"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture(autouse=True)
def no_bluetooth_dependencies():
    """Skip setting up bluetooth_adapters; tests patch the bluetooth calls instead."""
    with patch("homeassistant.components.bluetooth_adapters.async_setup", return_value=True), patch(
        "homeassistant.loader.Integration.dependencies", new_callable=lambda: property(lambda s: [])
    ):
        yield


def service_info(address: str = ADDRESS, name: str = NAME, uuids=None) -> BluetoothServiceInfoBleak:
    uuids = [LIONCHIEF_SERVICE_UUID] if uuids is None else uuids
    device = BLEDevice(address, name, details=None)
    adv = AdvertisementData(
        local_name=name,
        manufacturer_data={},
        service_data={},
        service_uuids=uuids,
        tx_power=None,
        rssi=-60,
        platform_data=(),
    )
    return BluetoothServiceInfoBleak(
        name=name,
        address=address,
        rssi=-60,
        manufacturer_data={},
        service_data={},
        service_uuids=uuids,
        source="local",
        device=device,
        advertisement=adv,
        connectable=True,
        time=0,
        tx_power=None,
    )
