# Android Auto vehicle receiver

A vehicle receiver sends a notification to whichever phone is connected to
Android Auto in that vehicle, so you can address the vehicle rather than a
phone. It does not use another integration: it builds on the
[mobile app](mobile-app.md) receivers of Android phones.

## Setup

In the Home Assistant companion app on each Android phone, enable these
sensors (**Settings > Companion app > Manage sensors**). They are off by
default:

| Sensor | Needed | Why |
| --- | --- | --- |
| **Android Auto** | Always | Tells Com System when the phone is connected to a vehicle |
| **Car name** | If your car reports one | Names the vehicle. Many cars do not report it |
| **Wi-Fi connection** | If there is no car name | Its network name names the vehicle (wireless Android Auto) |

The **Wi-Fi connection** sensor can only read the network name when the app
has the location permission. In Android's settings for the app, set
**Location** to **Allow all the time** and allow **Precise location**.
Without it the sensor reads `<unknown ssid>`, which is ignored, so no vehicle
is found.

Com System offers a receiver for a vehicle when a phone connects to Android
Auto, and it can tell which vehicle it is, in this order:

1. The value of the phone's **Car name** sensor.
2. The name of the Wi-Fi network the phone is on. With wireless Android Auto
   this is the car's own network (for example `Android-Auto-7F2B`).

If neither gives a value, no receiver is offered. A wired connection does not
use the Wi-Fi name, because the phone is then on its usual network. Choose
**Add** on the discovery under **Settings > Devices & services**.
Phones connected to the same vehicle share one receiver. Connect a phone
to the vehicle once to have it offered; the receiver is kept afterwards.

A vehicle is shared, so it has no person: **Configure** has no people option
and person targets never reach it. Assign an area to the receiver's entity or
device to use area targets. See [Receivers](README.md#people-and-areas) and
[Targets](../targets.md).

## Supported content

The same as [mobile app](mobile-app.md#supported-content) receivers.
The `data` block is keyed `android_auto`.

A vehicle only takes notifications meant for Android Auto: set `car_ui` to
true. Without it the notification is skipped for the vehicle, with the
reason in the result. The [Test](../ui.md#test) preview shows this too, but
it does not apply a channel's defaults, so a channel that sets `car_ui` shows
the vehicle as skipped there even though a real send reaches it.

## Behaviour

Delivery goes to every Android phone connected to Android Auto in the
vehicle, through that phone's `notify.mobile_app_*` action. If no phone is
connected, the delivery is skipped, with the reason in the result. If it
fails for some phones but not all, the failures are reported as warnings.

The sensors are read when a notification is sent, so the receiver always
uses the phone that is connected at that moment.
