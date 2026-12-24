# Apple TV (reconnect back-off)

## TL;DR

- **Stops Home Assistant from keeping your Apple TV awake.** The built-in Apple TV integration reconnects as soon as a sleeping Apple TV drops the connection, which wakes it up again, about once a minute, all night, with a log warning each time.
- **This version backs off instead:** it waits longer after each quick drop (up to 5 minutes) and logs the warning only once.
- **Everything else is the built-in integration,** unchanged. The only trade-off: if someone wakes the Apple TV with its own remote, Home Assistant can take up to 5 minutes to notice.
- **Temporary:** remove it once Home Assistant or its Apple TV library handles this itself.

A patched copy of Home Assistant's built-in `apple_tv` integration, from Home
Assistant **2026.12.2**. Installed as a custom integration, it replaces the
built-in one. It changes one thing.

## The problem

An Apple TV in standby that is still reachable on the network accepts a
connection from Home Assistant, announces about 15 seconds later that it is
going to sleep (`TheDeviceIsGoingToSleep`), and stops answering the keep-alive.
pyatv reports the connection lost, and Home Assistant reconnects at once, which
wakes the Apple TV again. The loop runs about once a minute for as long as the
device sleeps:

```
WARNING [homeassistant.components.apple_tv] Connection lost to Apple TV "Home Theater"
WARNING [homeassistant.components.apple_tv] Connection was re-established to device "Home Theater"
```

Home Assistant only backs off after a connection attempt *fails*. Here every
attempt succeeds, so it never backs off. Seen with pyatv 0.18.0; see
[postlund/pyatv#2893](https://github.com/postlund/pyatv/issues/2893).

## The change

A connection lost within 120 seconds of being made counts as short-lived. Each
short-lived connection in a row doubles the wait before the next attempt:
30 s, 60 s, 120 s, 240 s, then 300 s.

- A connection that lasts longer than 120 seconds resets the wait.
- Turning the Apple TV on from Home Assistant reconnects at once.
- Only the first drop is logged as a warning; the repeats go to debug.

**Trade-off:** if somebody wakes a sleeping Apple TV with its own remote, Home
Assistant can take up to five minutes to notice.

Everything is in `custom_components/apple_tv/__init__.py`;
`reconnect-backoff.patch` is the exact difference from Home Assistant's file.

## After a Home Assistant upgrade

This copy does not follow Home Assistant. After an upgrade, merge the upstream
changes into `custom_components/apple_tv` (for each file, a three-way merge of
the last synced core release, the new one and this copy, e.g. `git merge-file`),
then regenerate `reconnect-backoff.patch` against the new core `__init__.py`. Remove
the override once Home Assistant or pyatv handles the sleep announcement.

## Tests

```bash
pip install homeassistant==2026.12.2 pytest-homeassistant==2026.12.2 pyatv==0.18.0
pytest
```
