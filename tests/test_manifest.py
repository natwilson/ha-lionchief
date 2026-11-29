"""Checks that HA itself applies to the manifest, so a bad matcher can't break Bluetooth."""
import json
from pathlib import Path

from homeassistant.components.bluetooth.match import BluetoothMatcherIndex
from homeassistant.loader import BluetoothMatcher

MANIFEST = Path(__file__).parents[1] / "custom_components" / "lionchief" / "manifest.json"


def test_bluetooth_matchers_are_accepted_by_home_assistant():
    # A local_name such as "LC*" raises here, and at runtime that error makes
    # the bluetooth integration (and everything depending on it) fail to load.
    manifest = json.loads(MANIFEST.read_text())
    index = BluetoothMatcherIndex()
    for matcher in manifest["bluetooth"]:
        index.add(BluetoothMatcher(domain=manifest["domain"], **matcher))


def test_requirements_pin_the_library():
    manifest = json.loads(MANIFEST.read_text())
    assert manifest["requirements"] == ["lionchief-ble==2.0.1"]
