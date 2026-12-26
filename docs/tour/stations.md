---
description: The two HMI panels on the plant floor, how they sign in as the operator by themselves, and how to tell whether a station is signed in.
tags:
  - role:operator
  - component:fuxa
  - zone:hmi
---

# Operator stations

This page applies to `lite` and `full`.

`hmi-brewhouse` and `hmi-packaging` are the panels on the plant floor. Each one is a desktop
that opens one FUXA view on the full screen. To see a station, click the screenshot of its VM
in the phenix page.

![The brewhouse operator station showing the Brewhouse screen, signed in as operator](../examples/hmi-brewhouse-station.png)

A station signs in as `operator` by itself, about a minute after scada-fuxa is up. So you can
write values and press buttons there with no login. A station renews the sign-in about every 8
hours, and the view reloads when it does.

- **To see if a station is signed in, look at the account icon at the top right.** The icon is
  orange, with `operator` beside it, when the station is signed in. The icon is white with no
  name when it isn't. On the console of the station, `cat /run/cm-kiosk/status` says
  `state=operator`, or `state=guest` with the reason.
- **A station is always the operator.** If you sign in there with a different account, the
  station signs in as `operator` again in a few seconds. Use your own browser to work as
  `admin`.

A panel that anyone on the floor can walk up to and operate, with no login, is how plenty of
real plants work. It's also exactly what it sounds like from a security point of view.

Next: [Engineering workstation](ews.md).
