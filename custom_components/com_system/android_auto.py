"""Vehicle receivers: notifications to whichever phone is in a vehicle.

A vehicle is not a device in Home Assistant, so it is identified from the
sensors of the companion app on Android phones. While a phone is connected to
Android Auto its vehicle is, in order of precedence:

1. the value of the phone's "Car name" sensor, then
2. the Wi-Fi network (SSID) the phone is on, which is the car's own hotspot
   with wireless Android Auto.

When neither gives a usable value the connection is ignored, so nothing is
discovered. Phones in the same vehicle share one receiver, and delivery goes
to every phone currently connected to the vehicle, whatever the phone.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import slugify

from .mobile_app import MOBILE_APP_DOMAIN, android_entries, async_deliver_mobile_app
from .receiver import Receiver
from .receiver_type import DiscoveryCandidate, ReceiverSkipped

# Unique id suffixes of the companion app's sensors.
ANDROID_AUTO_SUFFIX = "_android_auto"
CAR_NAME_SUFFIX = "_car_name"
WIFI_SUFFIX = "_wifi_connection"

REASON_NO_CAR_UI = "Only notifications with Car UI are sent to a vehicle"

# States that carry no value. Android reports ``<unknown ssid>`` when the app
# lacks the location permission that reading the Wi-Fi name needs.
_NO_VALUE = {
    "",
    "unknown",
    "unavailable",
    "none",
    "<not connected>",
    "<unknown ssid>",
}
# ``connection_type`` values of a wired connection. The phone is then on its
# usual Wi-Fi, so the SSID says nothing about the vehicle.
_WIRED_HINTS = ("wired", "usb")


def _usable(state: State | None) -> str | None:
    """Return a state's value, or None if it has none."""
    if state is None or state.state.strip().lower() in _NO_VALUE:
        return None
    return state.state.strip()


def _phone_device(hass: HomeAssistant, entry: ConfigEntry) -> dr.DeviceEntry | None:
    """Return the device of a mobile app registration."""
    return dr.async_get(hass).async_get_device_by_identifier(
        (MOBILE_APP_DOMAIN, entry.data.get("device_id", "")), entry.entry_id
    )


def phone_sensor(hass: HomeAssistant, device_id: str, suffix: str) -> State | None:
    """Return the state of a phone's companion app sensor by unique id suffix.

    Found through the entity registry because entity ids depend on the
    device's name.
    """
    entry = next(
        (e for e in android_entries(hass) if e.data.get("device_id") == device_id),
        None,
    )
    device = _phone_device(hass, entry) if entry else None
    if device is None:
        return None
    for entity in er.async_entries_for_device(er.async_get(hass), device.id):
        if (
            entity.platform == MOBILE_APP_DOMAIN
            and entity.disabled_by is None
            and entity.unique_id.endswith(suffix)
        ):
            return hass.states.get(entity.entity_id)
    return None


def android_auto_sensor_ids(hass: HomeAssistant) -> list[str]:
    """Return the entity ids of the Android Auto sensors of Android phones."""
    registry = er.async_get(hass)
    entity_ids = []
    for entry in android_entries(hass):
        device = _phone_device(hass, entry)
        if device is None:
            continue
        entity_ids.extend(
            entity.entity_id
            for entity in er.async_entries_for_device(registry, device.id)
            if entity.platform == MOBILE_APP_DOMAIN
            and entity.unique_id.endswith(ANDROID_AUTO_SUFFIX)
        )
    return entity_ids


def vehicle_of(hass: HomeAssistant, device_id: str) -> str | None:
    """Return the vehicle a phone is connected to, or None.

    None when the phone is not connected to Android Auto or the vehicle
    cannot be told (see the module docstring for the order).
    """
    connection = phone_sensor(hass, device_id, ANDROID_AUTO_SUFFIX)
    if connection is None or connection.state != "on":
        return None
    if name := _usable(phone_sensor(hass, device_id, CAR_NAME_SUFFIX)):
        return name
    connection_type = str(connection.attributes.get("connection_type", "")).lower()
    if any(hint in connection_type for hint in _WIRED_HINTS):
        return None
    return _usable(phone_sensor(hass, device_id, WIFI_SUFFIX))


def connected_phones(hass: HomeAssistant) -> dict[str, str]:
    """Return ``{device id: vehicle}`` for each phone with a known vehicle."""
    phones = {}
    for entry in android_entries(hass):
        device_id = entry.data.get("device_id")
        if device_id and (vehicle := vehicle_of(hass, device_id)):
            phones[device_id] = vehicle
    return phones


def detect_vehicles(hass: HomeAssistant) -> list[DiscoveryCandidate]:
    """Return a candidate for each vehicle a phone is connected to now."""
    candidates: dict[str, DiscoveryCandidate] = {}
    for vehicle in connected_phones(hass).values():
        if source_id := slugify(vehicle):
            candidates.setdefault(source_id, DiscoveryCandidate(source_id, vehicle))
    return list(candidates.values())


def has_android_phone(hass: HomeAssistant) -> bool:
    """Return whether any Android phone is registered (the vehicle's source)."""
    return bool(android_entries(hass))


def phones_in_vehicle(hass: HomeAssistant, receiver: Receiver) -> list[str]:
    """Return the device ids of the phones connected to the receiver's vehicle."""
    return [
        device_id
        for device_id, vehicle in connected_phones(hass).items()
        if slugify(vehicle) == receiver.source_id
    ]


def android_auto_skip_reason(
    hass: HomeAssistant, receiver: Receiver, notification: Mapping[str, Any]
) -> str | None:
    """Return why a notification does not apply to the vehicle, or None.

    A vehicle only takes notifications for Android Auto (``car_ui``), and only
    while a phone is connected to it.
    """
    if notification.get("car_ui") is not True:
        return REASON_NO_CAR_UI
    if not phones_in_vehicle(hass, receiver):
        return f"No phone is connected to {receiver.name}"
    return None


async def async_deliver_android_auto(
    hass: HomeAssistant, receiver: Receiver, notification: Mapping[str, Any]
) -> list[str]:
    """Send the notification to each phone connected to the vehicle.

    Delivery is the mobile app's, with the phone as the source. The
    notification has ``car_ui`` (see ``android_auto_skip_reason``).
    """
    phones = phones_in_vehicle(hass, receiver)
    if not phones:
        raise ReceiverSkipped(f"No phone is connected to {receiver.name}")
    warnings: list[str] = []
    errors: list[str] = []
    for device_id in sorted(phones):
        try:
            warnings += await async_deliver_mobile_app(
                hass, dataclasses.replace(receiver, source_id=device_id), notification
            )
        except HomeAssistantError as err:
            errors.append(str(err))
    if errors and len(errors) == len(phones):
        raise HomeAssistantError("; ".join(errors))
    return warnings + [f"Delivery to a phone failed: {e}" for e in errors]
