---
description: Reach the range's web pages from your own computer with phenix-tunneler, and the local port, variant, and sign-in for each page.
tags:
  - role:range-builder
  - role:operator
  - component:phenix
---

# Connect from your own computer

The VMs are on closed networks. phenix forwards a list of their web pages for you, and a small
program on your computer, `phenix-tunneler`, makes each page available on a fixed local port.
Your computer only needs to reach the phenix web page.

1. Download the tunneler. Open `http://<host>:3000`, click the **Tunneler** tab, and download
   the file for your system. Or get it straight from
   `http://<host>:3000/downloads/tunneler/phenix-tunneler-linux-amd64`. The other names end in
   `-darwin-arm64`, `-darwin-amd64`, and `-windows-amd64.exe`.
2. Run it and keep it running. Don't put a slash at the end of the address.

    ```shell
    chmod +x phenix-tunneler-linux-amd64
    ./phenix-tunneler-linux-amd64 serve http://<host>:3000
    ```

    It prints `activated local listener on port ...` for each forward.

3. Open the pages in your browser.

| Open this on your computer | What it is | Variant | Sign in |
|---|---|---|---|
| `http://localhost:11881` | scada-fuxa: process SCADA and HMI | all | None to look. `operator` to operate. `admin` to edit |
| `http://localhost:11882` | bas-fuxa: building automation front end | lite, full | The same as scada-fuxa |
| `http://localhost:13000` | historian: Grafana with process trends | lite, full | None to look. `admin` to edit |
| `http://localhost:18090` | cm-viz: the 3D view of what really happens | lite, full | None |
| `http://localhost:18080/api/v1/health` | event API: drive the plant | lite, full | None |
| `http://localhost:13001` | ground-truth Grafana on sim-ctl | lite, full | None to look. `admin` to edit |
| `http://localhost:19200` | ground-truth OpenSearch | lite, full | None |
| `https://localhost:18443` | Malcolm: network security monitoring | full | `malcolm` |
| `https://localhost:18444` | Wazuh: SIEM | full | `admin` |

The passwords are in [Passwords](../reference/passwords.md). Malcolm and Wazuh use self-signed
certificates, so your browser shows a warning once.

The screens of the brewery show its mark, a phoenix over a summit, and its dark and ember
colors: FUXA, the Guacamole sign-in, the Grafana logo, and the wallpaper of the desktops.
Malcolm and Wazuh keep their own look.

## More about the tunneler and the phenix page

- `phenix-tunneler list` (in a second terminal) shows the ports. `phenix-tunneler move <id> <port>`
  moves a port that something on your computer already uses.
- phenix keeps the forwards of the table open while the experiment runs. It opens a forward
  when its VM runs and the agent in the VM answers, and opens it again after the VM or phenix
  itself restarts. This command shows the forwards of a VM and their status, here for
  scada-fuxa:

    ```shell
    docker exec phenix phenix vm forward list cherrymountain-ci scada-fuxa
    ```

    `active` means the forward is open. `waiting` means the VM or its agent isn't ready.
    `retrying` means phenix couldn't open the forward, or the agent of a running VM didn't
    answer for five minutes. phenix tries again after some seconds, and later after two minutes
    at most. Add `-o json` to see the error.

- If you turned the phenix login on, add `--username <you>` to `serve`. Then run
  `phenix-tunneler activate <id>` once for each forward in `list`.
- To reach a different port of a VM, click the name of the VM in the table of the phenix page.
  Then click **Port forward** under **More actions**. The button works only while the VM runs
  and its agent answers. In the dialog, **Source Port** is the port on your computer,
  **Destination Host** is `127.0.0.1` (the VM itself), and **Destination Port** is the port of
  the VM. The tunneler picks up the new forward immediately. This is how you'd point an RDP
  client at the engineering workstation (`ews`, port 3389). phenix opens this forward again
  after a restart of the VM, but not after a restart of phenix itself. Then add it again.
- To use the screen and keyboard of a VM, click the screenshot of the VM in the phenix page.
  This is how you reach the desktops, the HMI kiosks, and a shell on a VM.

## Console logins

Every Linux VM built from the images of the range logs in as `root` with no password on its
console. These VMs are different:

- On `ews`, the password of root is locked. Its desktop logs in as `root` automatically, but a
  text console doesn't.
- `soc-purple` is the upstream Kali Purple image. The range doesn't set its console login.
- **The routers run VyOS.** Log in as `vyos` with the password `vyos`. That's the default of
  VyOS, and the range doesn't change it. `sudo` asks for no password. Nobody has tried this
  login on the published image yet.

## Without the tunneler

Each open forward is also on a random port of the phenix host. The column `LISTENS ON` of the
same command shows the host and the port. The port stays the same until the experiment stops:

```shell
docker exec phenix phenix vm forward list cherrymountain-ci scada-fuxa    # then open http://<host>:<port>
```

cm-viz answers only to the names `localhost` and `127.0.0.1`, so it works through the tunneler
or `ssh -L`, and not through the address of the host.

Next: take the [tour](../tour/index.md).
