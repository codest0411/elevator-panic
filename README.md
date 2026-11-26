<div align="center">

# 🛗 ELEVATOR PANIC

### You run the only elevator in the building. Everyone is in a hurry.

A real-time dispatcher game for your terminal, with a full menu, hints, power-ups, random events and 7 levels.

![Python](https://img.shields.io/badge/python-3.8%2B-blue?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)
![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)

<br>

<img src="assets/gameplay.svg" alt="Elevator Panic gameplay in a terminal" width="720">

<sub>Shift 6, Office Tower: rush hour, a full elevator, and a hint pointing at the next stop.</sub>

</div>

---

## 🚨 The Idea

People appear on floors. Each one wants to go somewhere else, and each one has a **patience bar** that is draining.

You decide where the elevator goes next. Pick people up, drop them off, and don't let anyone give up. Every person who takes the stairs is a **complaint**, and too many complaints get you **fired**.

It sounds easy on floor 4. It does not stay easy.

## ✨ Features

- 🛗 **Real-time dispatching**: queue floors, reorder them, and react as the building fills up
- 🧑‍🤝‍🧑 **4 kinds of passengers**, each with their own patience, points and size
- 🎛️ **Full menu system**: play, level select, how to play, options and high scores
- 💡 **Hint system**: highlights the best next stop (limited per shift)
- ❄️ **Time Freeze power-up**: earn one for every 5 deliveries in a row
- ⚡ **Random events**: rush hours, power flickers, closed floors and surprise VIPs
- ⚙️ **Options that change how it plays**: difficulty, elevator speed, smart stops, hints and sound
- 🏆 **Progress is saved**: unlocked shifts, settings and your top scores
- ⏸️ **Pause** at any time
- 📦 **Zero dependencies**: only Python's standard library

## 📸 Screenshots

<table>
<tr>
<td align="center"><b>Main menu</b><br><img src="assets/menu.svg" alt="Main menu" width="400"></td>
<td align="center"><b>Options</b><br><img src="assets/options.svg" alt="Options screen" width="400"></td>
</tr>
</table>

> The screenshots are rendered by the game's own drawing code (`make_screenshots.py`), so they match the real layout.

## 🚀 Quick Start

### 1. Clone the repo

```bash
git clone https://github.com/<your-username>/elevator-panic.git
cd elevator-panic
```

### 2. Run it

**macOS / Linux**

```bash
python3 elevator.py
```

**Windows**

```bash
pip install windows-curses
python elevator.py
```

> 💡 Use a terminal window of at least **80 × 24**. Taller buildings need a few more rows, and the game will tell you if the window is too small.

## 🕹️ How to Play

Each person on a floor looks like this:

```
N>4 [###]
```

| Part | Meaning |
|---|---|
| `N` | The type of person (see below) |
| `>4` | The floor they want to go to |
| `[###]` | Patience left. It goes `###`, `##-`, `#--`, then they give up |

1. Press a floor number to send the elevator there.
2. When the doors open, people get out, and waiting people get in. Their destination buttons are pressed for you.
3. Deliver everyone before the complaints run out. Deliver them fast for more points.

The elevator holds **4 spots**. People in the waiting area only board if there is space.

## 🧑‍🤝‍🧑 The People

| Symbol | Type | Patience | Points | Notes |
|:---:|---|:---:|:---:|---|
| `N` | Commuter | Long | 1x | Reliable and forgiving |
| `G` | Grump | Short | 1.5x | Will give up quickly |
| `V` | VIP | Medium | 3x | Big points, small window |
| `H` | Gurney | Very long | 2x | Takes **two** spots |

Colors show urgency: **green** is fine, **yellow** is getting worried, **red** is about to leave.

## 🎹 Controls

| Key | Action |
|---|---|
| `1`-`9`, `0` | Send the elevator to that floor (`0` is floor 10) |
| Same floor key again | **Priority**: jumps that floor to the front of the queue |
| `↑` / `↓` | Queue the next floor above or below |
| `X` | Clear your queue (riders' buttons stay lit) |
| `F` | **Freeze**: patience stops for 6 seconds |
| `H` | **Hint**: highlights the best next stop |
| `P` or `Esc` | Pause (press `Q` while paused to quit the shift) |

If the elevator is already on a floor with its doors closed, pressing that floor key opens the doors.

## 🏢 Levels

| # | Shift | Floors | People | What's new |
|---|---|:---:|:---:|---|
| 1 | Lobby Shift | 4 | 6 | Just commuters. Warm up. |
| 2 | Office Park | 5 | 8 | Grumps |
| 3 | Grand Hotel | 6 | 10 | VIPs arrive without warning |
| 4 | Hospital | 7 | 12 | Gurneys and **power flickers** |
| 5 | Shopping Mall | 8 | 14 | **Rush hours** |
| 6 | Office Tower | 9 | 16 | Floors **close** for maintenance |
| 7 | Skyscraper | 10 | 18 | Everything at once |
| ∞ | Endless | 10 | 20+ | It never stops |

Finish a shift with **zero complaints** for a bonus. Shifts you have cleared stay unlocked in **Level Select**.

## ⚡ Events

| Event | What happens |
|---|---|
| **Rush hour** | People arrive twice as fast for 12 seconds |
| **Power flicker** | The elevator stalls for 3 seconds |
| **Floor closed** | The elevator can't stop on that floor for 12 seconds |
| **VIP arrives** | A VIP shows up with a short fuse |

## 🎛️ Options

| Option | Choices | Effect |
|---|---|---|
| **Difficulty** | Chill / Normal / Panic | Rider patience, how fast people arrive, complaints allowed (8 / 5 / 3), hints per shift (5 / 3 / 1) |
| **Elevator speed** | Slow / Normal / Turbo | Seconds per floor (1.2 / 0.9 / 0.6) |
| **Smart stops** | On / Off | On: the elevator stops at queued floors it passes and opens its doors for people already there. Off: pure manual control for experts |
| **Hints** | On / Off | Turns the `H` key on or off |
| **Sound** | On / Off | Terminal beep on complaints and events |

Settings, unlocked shifts and high scores are saved in `~/.elevator_panic.json`.

## 🧠 Tips

- Rider patience drains at half speed. **Waiting people are the urgent ones**, so pick them up first.
- **VIPs** are worth three times as much, but check the bar before you chase one across the building.
- Press a floor twice to jump the queue when someone turns red.
- Save **Freeze** for rush hour, not for the first emergency.
- Most people travel to or from **floor 1**, so a lobby run is rarely wasted.
- In a full elevator, a Gurney needs two free spots. Drop someone off first.
- Stuck? Press `H`. Hints are limited, so use them when you are about to lose someone.

## 🔧 Make It Your Own

Everything is plain data at the top of `elevator.py`.

```python
# name, floors, quota, spawn_secs, max_waiting, kinds, events, blurb
("SHOPPING MALL", 8, 14, 3.2, 6, "NGVH", ["vip", "flicker", "rush"], "Rush hour hits without warning."),
```

| Setting | Meaning |
|---|---|
| `floors` | Height of the building (max 10) |
| `quota` | People who will appear this shift |
| `spawn_secs` | Average seconds between new people (lower is harder) |
| `max_waiting` | Most people waiting at the same time |
| `kinds` | Which passenger types can appear (`N` `G` `V` `H`) |
| `events` | Which random events can happen |

You can also edit `KINDS` to change patience and points, or `CAP` to change the elevator size.

To regenerate the screenshots after you change the layout:

```bash
python3 make_screenshots.py
```

## 🗺️ Roadmap

- [ ] Two elevators to control at once
- [ ] Daily challenge with the same building for everyone
- [ ] Passengers with special rules (a delivery guy who only goes up)
- [ ] Sound effects
- [ ] Two-player mode

## 🤝 Contributing

Ideas and pull requests are welcome. Fork the repo, create a branch, and open a PR. The game logic lives in the `Shift` class and has no curses code in it, so new events and passenger types are easy to add and test.

## 📄 License

Released under the [MIT License](LICENSE).

---

<div align="center">

**Think you can survive the Skyscraper?** ⭐ Star the repo if you did.

</div>
