# The Luanti world: set up the server and join it

This guide tells you how to start the CherryMountain world on the phenix host,
and how coworkers join it from their own computers. You do not have to know
Luanti or Minecraft. [README.md](README.md) has the technical details for
developers.

Do not give the join password to trainees. The world shows the ground truth of
the plant: what really occurs, not what the operators see. Give the password
only to the white cell (the team that runs the exercise) and to guests.

## What Luanti is

[Luanti](https://www.luanti.org/) is a free, open-source game. Its old name is
Minetest. Like Minecraft, it shows a world made of blocks. You see the world
through the eyes of your character, and you walk or fly through it. Luanti
needs no account, and it costs nothing.

The CherryMountain world is a copy of the brewery that changes as the
simulation of the range changes. It shows the cellar, the fermenters, the power
of the plant, and the network. A console in the world sends events to the
simulation, for example "turn on the purge fans".

These words have one meaning in this guide:

| Word | Meaning |
|---|---|
| Server | The program that holds the world. It runs in Docker on the phenix host |
| Client | The Luanti program on the computer of each player |
| Operator | The person who starts the server on the phenix host |
| Player | A person who joins the world with a client |
| Name | The name of a player in the world. Each player picks a name |
| Join password | The password that every player uses the first time |
| Admin | One player name that can do everything on the server |
| Console | A row of buttons in the world that sends events to the simulation |
| Card | The join instructions that the server prints for the players |

## How the parts connect

The server runs on the phenix host, next to phenix. It reads the plant from
cm-viz on the `sim-ctl` VM, two times each second. phenix tells the server
which ports on the host lead to `sim-ctl`. The console sends each event to the
event API on `sim-ctl`. The clients connect to the server over UDP port 30000.

```text
  sim-ctl VM (cm-viz, event API)
          |  phenix tunnels
  phenix host: Luanti server (Docker), UDP port 30000
          |  your network
  computers of the players: Luanti client
```

## Part 1: Set up the server

The operator does this part one time for each exercise. It takes about 5
minutes after the range runs.

### What you need

- The phenix host of [Get started](../docs/get-started/index.md), with the code in
  `/phenix/brew`. Use the phenix version of that page (branch `brew`).
  Other versions do not tell the server where the simulation is.
- A `lite` or `full` experiment that runs. The `ci` variant has no cm-viz and
  no event API, so the world cannot show it.
- A current `cm-sim` image. If you downloaded the images of the range before this
  guide was on the `main` branch, download `cm-sim` again. With an older image, the
  buttons for the fans and the pressure valve give an error.
- Docker, `curl`, and `python3` on the phenix host. Docker is already there,
  because phenix runs in Docker. Ubuntu 24.04 has `curl` and `python3`.
- A user on the phenix host that can run `docker` commands.
- Internet access to `ghcr.io` the first time, to download the server. In the
  air gap, use [Start the server in the air gap](#start-the-server-in-the-air-gap).
- A network path from the computers of the players to the phenix host, on UDP
  port 30000.

### Step 1. Make sure that Docker works

On the phenix host, run:

```shell
docker ps
```

If the command shows a list of containers, Docker works. If it says
`permission denied`, add your user to the `docker` group. Then log out and log
in again:

```shell
sudo usermod -aG docker "$USER"
```

The Docker documentation tells more about this step:
[Linux post-installation steps](https://docs.docker.com/engine/install/linux-postinstall/).
If Docker is not installed, follow
[Install Docker Engine](https://docs.docker.com/engine/install/).

Run all commands of this part as the same user. The server saves the join
password in the home folder of the user that starts it. If you use `sudo` for
one command, the next command without `sudo` cannot find the password.

### Step 2. Make sure that the range runs

The server finds the experiment through phenix. Start `lite` or `full` as the
[start page](../docs/get-started/start.md) tells you. Then make sure that it runs:

```shell
docker exec phenix phenix experiment list
```

The list must show `cherrymountain-lite` or `cherrymountain-brewery` with a time
in the column `STARTED`. If the simulation started only a short time ago, wait
about 5 minutes. cm-viz and the event API start after the `sim-ctl` VM boots.

### Step 3. Start the server

On the phenix host, run:

```shell
cd /phenix/brew
luanti/cm-luanti.sh up
```

The command does these things:

1. It finds the experiment that runs, and the ports of `sim-ctl`.
2. It makes a join password of 10 letters and digits, and saves it.
3. It downloads the server image and starts the container `cm-luanti`.
4. It waits until the world receives the plant from cm-viz.
5. It prints the card for the players.

The output ends like this. Your address and password are different:

```text
cm-luanti: the world is live: frames arrive from cm-viz

  CherryMountain Brewery is open in Luanti. To join from your own computer:

    1. Install Luanti (free, no account): https://www.luanti.org/downloads/
       Windows, macOS, Linux (Flatpak, or your distribution's package), Android.
    2. Open Luanti and pick the Join Game tab.
    3. Address: 10.0.0.5    Port: 30000
    4. Name: any name you like.   Password: k7rmd3xq2p
    5. Press Login. Inside: press K to fly, J to go fast; /cmcam cellar,
       fermenters, controls, power or topology jumps to a view.
    6. To keep your name, change its password: Esc, Change Password.
       Until then, anyone with this password can log in as you.
```

If the output says `warning: no live data from cm-viz`, the server runs but
the simulation is not ready. Wait some minutes, then run
`luanti/cm-luanti.sh status`. The line that starts with `feed:` must say `live`.

The server restarts when the phenix host restarts. The next `up` uses the same
password, port, address, admin, and console lock, so the players do not need a new
card. The server finds the simulation again when you restart the experiment. If you
change from `lite` to `full`, run `up` again.

### Step 4. Open the port in the firewall

If the host has a firewall that can block the port, the card shows a line that
starts with `The firewall`. If your user is not root, the line also shows when the
port is already open. Run the command on that line, or use the commands for your
firewall:

```shell
# ufw (the usual firewall on Ubuntu)
sudo ufw allow 30000/udp

# firewalld
sudo firewall-cmd --permanent --add-port=30000/udp
sudo firewall-cmd --reload
```

Luanti uses UDP only. A rule for TCP port 30000 does not help. If the players
are on a different network, ask your network team to let UDP port 30000 through
to the phenix host.

### Step 5. Give the card to the players

Copy the card to the players, for example in a chat message. To print the card
again, run:

```shell
luanti/cm-luanti.sh join
```

The card shows up to three IPv4 addresses of the host. Some players connect through a
different address, for example a VPN address or a host name. In that case,
start the server with that address:

```shell
luanti/cm-luanti.sh up --address brewery-range.example.org
```

### Options of the start command

You can give options to `up`. Each option has an environment variable with the
same effect. The server keeps `--port`, `--address`, `--control`, and `--admin`
for the next `up`. To go back to an open console, use `--control everyone`.

| Option | Environment variable | What it does |
|---|---|---|
| `--experiment NAME` | `CM_EXPERIMENT` | Uses this experiment. Without it, the server finds `cherrymountain-brewery` or `cherrymountain-lite` |
| `--password WORD` | `CM_PASSWORD` | Uses this join password. Without it, the server uses the saved password or makes a new one |
| `--port N` | `CM_PORT` | Uses this UDP port. The default is 30000 |
| `--address HOST` | `CM_ADDRESS` | Shows this address on the card |
| `--control WHO` | `CM_CONTROL` | `everyone` (the default) lets each player use the console. `privileged` locks the console |
| `--admin NAME` | `CM_ADMIN` | Makes this name the admin, with its own password. `--admin none` removes the admin |
| `--vm NAME` | `CM_SIMCTL_VM` | The name of the `sim-ctl` VM. Use it only for a site of the fleet, for example `ep-sim-ctl` |
| `--phenix URL` | `CM_PHENIX_URL` | The address of phenix. The default is `http://127.0.0.1:3000` |
| `--image REF` | `CM_IMAGE` | Uses this server image |
| `--no-pull` | | Uses the image that is already on the host |

If phenix asks for a login, set `CM_PHENIX_TOKEN` to an API token of phenix
before you run `up`.

A new join password is only for new names. A player who joined before keeps the old
password. If a trainee gets the password, run `luanti/cm-luanti.sh reset`, then
`up`. This deletes all names, and each player joins again with the new card.

### Add an admin and lock the console

By default, each player can use the console. That is right for a demo. For an
exercise, always lock the console and make one admin:

```shell
luanti/cm-luanti.sh up --admin whitecell --control privileged
```

Above the card, the command prints two secrets. They are for you, not for the
card:

- The admin password: the password of the name `whitecell`. Log in with this
  name and password to be the admin.
- The console word: a player types `/cmunlock <word>` in the world to use the
  console.

The server saves the secrets in `~/.config/cm-luanti/admin-password` and
`~/.config/cm-luanti/control-password`. Give the console word only to the white
cell. The console stays unlocked for a player until that player leaves the
world. After a wrong word, the player waits 5 seconds, and the server log
records the attempt.

The admin can do these things in the world:

| Command | What it does |
|---|---|
| `/grant <name> cm_control` | Unlocks the console for a player until that player leaves |
| `/setpassword <name> <password>` | Gives a player a new password, for example when the player forgot it |
| `/kick <name>` | Removes a player from the world |

### Day-to-day commands

Run these commands in `/phenix/brew` on the phenix host:

| Command | What it does |
|---|---|
| `luanti/cm-luanti.sh up` | Starts or restarts the server, and prints the card |
| `luanti/cm-luanti.sh join` | Prints the card again |
| `luanti/cm-luanti.sh status` | Shows the container, if the data is live, the number of players, and recent joins and console actions |
| `luanti/cm-luanti.sh logs` | Shows the server log as it grows. Press Ctrl+C to stop |
| `luanti/cm-luanti.sh down` | Stops the server. The names, passwords, and console log stay |
| `luanti/cm-luanti.sh reset` | Stops the server and deletes all names, all passwords, and the saved options |

Each console press goes into a log file. To read it, run:

```shell
docker exec cm-luanti cat /data/world/cm_world_controls.log
```

### Start the server in the air gap

The phenix host of an air gap cannot download the image. Copy the image on a
USB drive or a similar medium.

1. On a computer with internet access and Docker, download and save the image:

   ```shell
   docker pull ghcr.io/ghostofgoes/brew/cm-luanti:latest
   docker save ghcr.io/ghostofgoes/brew/cm-luanti:latest | gzip > cm-luanti.tar.gz
   ```

2. Copy `cm-luanti.tar.gz` to the phenix host.
3. On the phenix host, load the image and start the server without a download:

   ```shell
   gunzip -c cm-luanti.tar.gz | docker load
   cd /phenix/brew
   luanti/cm-luanti.sh up --no-pull
   ```

The server needs no internet access when it runs. The players also need the
Luanti client. For players in the air gap, download the files for Windows, macOS,
or Android of [Part 2](#step-1-install-luanti) on a computer with internet access,
and copy them. The Linux steps of Part 2 need internet access.

### If the server does not work

| What you see | What to do |
|---|---|
| `phenix does not answer at http://127.0.0.1:3000` | Make sure that phenix runs (`docker ps`). If phenix is at a different address, use `--phenix`. If phenix asks for a login, set `CM_PHENIX_TOKEN` |
| `no running cherrymountain-brewery or cherrymountain-lite in phenix` | Start `lite` or `full`. If the experiment has a different name, use `--experiment`. For a site of the fleet, also use `--vm` |
| `could not pull ghcr.io/...` | The host cannot reach `ghcr.io`. Use the [air gap steps](#start-the-server-in-the-air-gap) |
| `warning: sim-ctl has no open tunnel to port 8090 yet` | The simulation is not ready. Wait 5 minutes and run `luanti/cm-luanti.sh status`. If the warning stays, make sure that the phenix version is the one of the user guide |
| `the server did not start` | Read the log lines above the message. If they say that the port is in use, use `--port` with a different number |
| The players see `Connection timed out.` | See [If you cannot join](#if-you-cannot-join) |

## Part 2: Join the world

Each player does this part on their own computer. The player needs the card
from the operator.

### Step 1. Install Luanti

Get Luanti from the [downloads page](https://www.luanti.org/downloads/).
Install the newest version. On 2026-12-28, it is 5.18.1. The server runs
5.18.0. Clients and servers of all 5.x versions work together. We tested the
clients 5.6.1 and 5.10.0 on Linux.

#### Windows

Luanti works on Windows 8, 8.1, 10, and 11.

1. Download the [installer for 64-bit Windows](https://github.com/luanti-org/luanti/releases/download/5.18.1/luanti-5.18.1.exe).
2. Open the downloaded file, and follow the steps of the installer.
3. Start Luanti.

If you cannot install programs on your computer, use the portable version:

1. Download the [64-bit zip file](https://github.com/luanti-org/luanti/releases/download/5.18.1/luanti-5.18.1-win64.zip).
2. Extract the whole folder to your user folder or your desktop.
3. Open the `bin` folder, and run `luanti.exe`.

#### macOS

Luanti needs macOS 12.3 or later.

1. Find the chip of your Mac. Open the Apple menu, and select About This Mac.
   If it shows "Chip" with an Apple M name, your Mac has Apple silicon. If it
   shows "Processor" with an Intel name, your Mac has an Intel processor.
2. Download the zip file for your Mac:
   - [Apple silicon](https://github.com/luanti-org/luanti/releases/download/5.18.1/luanti_5.18.1_macos12.3_arm64.zip)
   - [Intel](https://github.com/luanti-org/luanti/releases/download/5.18.1/luanti_5.18.1_macos12.3_x86_64.zip)
3. Open the zip file. Move the Luanti app to the Applications folder.
4. Open Luanti from the Applications folder.

If you use [Homebrew](https://brew.sh/), you can install Luanti with
`brew install --cask luanti`.

#### Linux

Flatpak works on all distributions. Debian has old packages, so use Flatpak on
Debian.

1. If Flatpak is not set up, follow the [Flathub setup guide](https://flathub.org/setup)
   for your distribution.
2. Install Luanti from [Flathub](https://flathub.org/apps/org.luanti.luanti):

   ```shell
   flatpak install flathub org.luanti.luanti
   ```

3. Start Luanti from the menu of your desktop, or run
   `flatpak run org.luanti.luanti`.

Other ways to install:

- Snap: `sudo snap install luanti` ([Snapcraft page](https://snapcraft.io/luanti)).
- Ubuntu: the [Luanti PPA](https://launchpad.net/~minetestdevs/+archive/ubuntu/stable).
  Run `sudo add-apt-repository ppa:minetestdevs/stable`, then
  `sudo apt update`, then `sudo apt install minetest`.
- Arch, Fedora, openSUSE, and other distributions have packages. The
  [downloads page](https://www.luanti.org/downloads/) lists them.

#### Android

Luanti works on Android 6 or later. Install it from
[Google Play](https://play.google.com/store/apps/details?id=net.minetest.minetest)
or [F-Droid](https://f-droid.org/packages/net.minetest.minetest). Other apps
on Google Play with similar names are not from the Luanti team. On a phone,
Luanti shows buttons on the screen in place of the keys of this guide.

Luanti has no version for iPhone or iPad.

### Step 2. Join the server

1. Start Luanti.
2. Select the Join Game tab at the top of the window.
3. In Address, type the address from the card. In Port, type the port from the
   card (usually 30000).
4. In Name, type a name for yourself. Use letters, digits, `-`, and `_`, with
   no spaces. Other players see this name.
5. In Password, type the password from the card.
6. Click Login. Do not click Register.

Luanti downloads the world from the server, and you appear in the cellar. The
chat area at the top left shows a welcome message.

Luanti saves the server in its list of favorites. The next time, select the
server in the list, type your password, and click Login.

### Step 3. Change your password

Each new name starts with the join password, and keeps it until you change it.
Until you change it, any person with the card can log in with your name. Change
your password before you do anything else:

1. Press Esc. The game menu opens.
2. Click Change Password.
3. In Old Password, type the password from the card.
4. In New Password and Confirm Password, type a new password.
5. Click Change.

From now on, use your new password with your name. If you forget it, ask the
admin for a new one.

### Move around

Luanti uses the mouse and the keyboard. These are the default keys:

| Key | What it does |
|---|---|
| Mouse | Look around |
| W, A, S, D | Walk forward, left, back, right |
| Space | When you fly, go up |
| Shift | When you fly, go down |
| K | Turn flying on or off |
| J | Turn fast movement on or off |
| H | Turn noclip on or off. Noclip lets you fly through walls |
| T | Open the chat. Type a message and press Enter |
| / | Open the chat for a command |
| Esc | Open the game menu. Close the chat |
| F1 | Hide or show the screen text |
| F12 | Take a screenshot |

There is no gravity in this world, so you do not fall and you cannot jump. To go
up or down, press K to fly. Nobody can dig or build. To leave the world, press Esc and
click Exit to Menu.

### Go to a part of the plant

Type a command in the chat to jump to a view. Press `/`, type the rest, and
press Enter:

| Command | Where you go |
|---|---|
| `/cmcam cellar` | The cellar, with the CO₂ sensors and the purge fans |
| `/cmcam fermenters` | The fermenters |
| `/cmcam controls` | The console, next to the cellar |
| `/cmcam power` | The power of the plant, as a diagram that you can walk on |
| `/cmcam topology` | The network, as a city with one terrace for each network level |

### What you see

The world changes two times each second, as the simulation changes.

- The cellar shows the CO₂ gas as a see-through layer of colored blocks. The
  height comes from the CO₂ level, and the color shows the alarm level.
- Lamps show each CO₂ sensor and each purge fan. The blades of a fan turn only
  when the fan really runs.
- Each fermenter is a glass tank. The color of its fill shows the temperature.
  Lamps show the valves, and plumes show leaks.
- In the power diagram, a line turns grey when it has no power. Arrows move in
  the direction of the power flow.
- The text at the top right shows the time in the simulation. If it is grey, the
  world is old. "NO NEW DATA" means that the simulation stopped. "NO DATA" means
  that the server cannot reach the simulation. It finds it again without help.
- In the network, `(full only)` marks a host that is not in a `lite` experiment.

### Use the console

Go to the console with `/cmcam controls`. Each button sends one event to the
simulation. To press a button, left-click it (in Luanti, this is to "punch"
it) or right-click it.

| Button | What it does in the plant |
|---|---|
| `fans-on`, `fans-auto`, `fans-off` | Sets the switch of the purge fans to on, automatic, or off |
| `co2-release` | Starts a CO₂ leak at fermenter FV-102 for 30 minutes. You cannot stop it or start a second one |
| `spunding-fault`, `spunding-clear` | Makes the pressure valve of FV-102 stick at 30 psig, then clears it |
| `utility-open`, `utility-close` | Opens or closes the main breaker from the utility |
| `View` | Switches between the truth and the operator view (not in the range yet) |

You can also type `/cm <button>` in the chat, for example `/cm fans-on`. After
a press, you must wait 3 seconds before the same button works again.

The operator view shows what the HMI (the screen of the operators) shows, not the
truth. The range does not send the values of the HMI yet. Until it does, the button
gives a message, and the world stays on the truth.

If the chat says `you need the cm_control privilege`, the console is locked.
Ask the white cell for the console word, and type `/cmunlock <word>`. The
console stays unlocked until you leave the world.

### If you cannot join

| What you see | What to do |
|---|---|
| `Connection timed out.` | Make sure that the address and the port match the card. Your computer cannot reach UDP port 30000 on the phenix host. Ask the operator to look at the firewall (Part 1, step 4) |
| `Access denied. Reason: Invalid password` | Type the password again. If you changed your password before, use your new password. If another person already uses your name, pick a different name |
| A message about protocol versions | Your Luanti is too old. Install the newest version |
| The world is empty or grey | Wait some seconds. The world loads in parts |

## Links

- [Luanti downloads](https://www.luanti.org/downloads/)
- [Luanti documentation for players](https://docs.luanti.org/)
- [Luanti releases on GitHub](https://github.com/luanti-org/luanti/releases), for older versions
- [Install Docker Engine](https://docs.docker.com/engine/install/)
- [README.md](README.md): how the world works, for developers
- [The documentation of the range](https://ghostofgoes.github.io/brew/)
