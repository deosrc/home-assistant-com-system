"""Tests for Android Auto vehicle receivers."""

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.com_system.android_auto import (
    connected_phones,
    detect_vehicles,
)
from custom_components.com_system.const import (
    CONF_ENTRY_TYPE,
    CONF_NAME,
    CONF_RECEIVER_TYPE,
    CONF_SOURCE_ID,
    DOMAIN,
    ENTRY_TYPE_HUB,
    ENTRY_TYPE_RECEIVER,
    RECEIVER_TYPE_ANDROID_AUTO,
)
from custom_components.com_system.receiver_type import ReceiverSkipped
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

CAR = "android_auto_7f2b"


async def _setup_hub(hass: HomeAssistant) -> None:
    MockConfigEntry(domain=DOMAIN, data={CONF_ENTRY_TYPE: ENTRY_TYPE_HUB}).add_to_hass(
        hass
    )
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()


def _phone(
    hass: HomeAssistant,
    device_id: str = "abc",
    name: str = "Pixel",
    *,
    connected: bool = True,
    ssid: str | None = "Android-Auto-7F2B",
    car_name: str | None = None,
    connection_type: str = "Wireless",
) -> MockConfigEntry:
    """An Android phone with its Android Auto, Wi-Fi and car name sensors."""
    source = MockConfigEntry(
        domain="mobile_app",
        title=name,
        data={"device_id": device_id, "device_name": name, "os_name": "Android"},
    )
    source.add_to_hass(hass)
    dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id,
        identifiers={("mobile_app", device_id)},
        name=name,
    )
    registry = er.async_get(hass)
    device = dr.async_get(hass).async_get_device_by_identifier(
        ("mobile_app", device_id), source.entry_id
    )
    slug = name.lower()

    def sensor(domain: str, suffix: str, state: str | None, attrs: dict | None = None):
        entry = registry.async_get_or_create(
            domain,
            "mobile_app",
            f"hash{device_id}{suffix}",
            suggested_object_id=f"{slug}{suffix}",
            config_entry=source,
            device_id=device.id,
        )
        if state is not None:
            hass.states.async_set(entry.entity_id, state, attrs or {})

    sensor(
        "binary_sensor",
        "_android_auto",
        "on" if connected else "off",
        {"connection_type": connection_type if connected else "Disconnected"},
    )
    sensor("sensor", "_wifi_connection", ssid)
    sensor("sensor", "_car_name", car_name)
    return source


async def _vehicle(hass: HomeAssistant, source_id: str = CAR) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Car",
        data={
            CONF_ENTRY_TYPE: ENTRY_TYPE_RECEIVER,
            CONF_RECEIVER_TYPE: RECEIVER_TYPE_ANDROID_AUTO,
            CONF_SOURCE_ID: source_id,
            CONF_NAME: "Car",
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_vehicle_from_wifi_ssid(hass: HomeAssistant) -> None:
    """Without a car name the SSID identifies the vehicle."""
    _phone(hass)
    assert connected_phones(hass) == {"abc": "Android-Auto-7F2B"}
    candidates = detect_vehicles(hass)
    assert [(c.source_id, c.name) for c in candidates] == [(CAR, "Android-Auto-7F2B")]


async def test_car_name_takes_precedence(hass: HomeAssistant) -> None:
    """A car name beats the SSID."""
    _phone(hass, car_name="Dale's Car")
    assert connected_phones(hass) == {"abc": "Dale's Car"}


async def test_unusable_values_are_ignored(hass: HomeAssistant) -> None:
    """Unavailable name falls back to the SSID; no SSID means no vehicle."""
    _phone(hass, car_name="unavailable")
    assert connected_phones(hass) == {"abc": "Android-Auto-7F2B"}
    _phone(hass, "def", "Other", ssid="<not connected>")
    _phone(hass, "ghi", "Third", ssid="<unknown ssid>")
    assert detect_vehicles(hass)[0].source_id == CAR
    assert "def" not in connected_phones(hass)
    assert "ghi" not in connected_phones(hass)


async def test_wired_connection_does_not_use_ssid(hass: HomeAssistant) -> None:
    """On a wired connection the Wi-Fi is the phone's usual one."""
    _phone(hass, ssid="Home", connection_type="Wired")
    assert detect_vehicles(hass) == []


async def test_not_connected_is_not_detected(hass: HomeAssistant) -> None:
    """A phone not on Android Auto has no vehicle."""
    _phone(hass, connected=False)
    assert detect_vehicles(hass) == []


async def test_two_phones_share_a_vehicle(hass: HomeAssistant) -> None:
    """Phones in the same vehicle give one candidate."""
    _phone(hass)
    _phone(hass, "def", "Galaxy")
    assert len(detect_vehicles(hass)) == 1


async def test_delivers_to_connected_phone_only(hass: HomeAssistant) -> None:
    """Only the phone connected to the vehicle is notified, with car_ui."""
    await _setup_hub(hass)
    _phone(hass)
    _phone(hass, "def", "Galaxy", connected=False)
    pixel: list[ServiceCall] = []
    galaxy: list[ServiceCall] = []
    hass.services.async_register("notify", "mobile_app_pixel", pixel.append)
    hass.services.async_register("notify", "mobile_app_galaxy", galaxy.append)
    entry = await _vehicle(hass)
    receiver = hass.data[DOMAIN]["registry"].get(entry.entry_id)
    vehicle_type = hass.data[DOMAIN]["registry"].type_of(receiver)
    await vehicle_type.async_deliver(hass, receiver, {"message": "Hi"})
    assert pixel[0].data == {"message": "Hi", "data": {"car_ui": True}}
    assert galaxy == []


async def test_skipped_when_nobody_connected(hass: HomeAssistant) -> None:
    """No connected phone is a skip, not a failure."""
    await _setup_hub(hass)
    _phone(hass, connected=False)
    entry = await _vehicle(hass)
    receiver = hass.data[DOMAIN]["registry"].get(entry.entry_id)
    vehicle_type = hass.data[DOMAIN]["registry"].type_of(receiver)
    with pytest.raises(ReceiverSkipped):
        await vehicle_type.async_deliver(hass, receiver, {"message": "Hi"})


async def test_other_vehicle_is_not_delivered_to(hass: HomeAssistant) -> None:
    """A phone in another vehicle is skipped for this receiver."""
    await _setup_hub(hass)
    _phone(hass, ssid="Android-Auto-AAAA")
    entry = await _vehicle(hass)
    receiver = hass.data[DOMAIN]["registry"].get(entry.entry_id)
    vehicle_type = hass.data[DOMAIN]["registry"].type_of(receiver)
    with pytest.raises(ReceiverSkipped):
        await vehicle_type.async_deliver(hass, receiver, {"message": "Hi"})
