# Convers+ protocol reference

How to make the Convers+ instrument cluster (Ford Mondeo Mk4, S-Max Mk1, and Galaxy Mk2) show radio, CD, iPod, USB, Bluetooth audio, phone, voice control and navigation when the factory radio is gone. Every message below was read from a real car or tried on a real cluster.

The short version:

- Everything the audio side shows comes over **MM-CAN, 125 kbit/s**. The cluster draws the screens itself. You send status frames and short text messages, and answer its list requests.
- **The Phone menu** stays grey until the phone's function list arrives on `4B0` and `4B1`.
- **Navigation arrows** go to `4C0`, not `4C1`. They also work with a Sony radio type, through one bit in `4DB`.
- **The car configuration (CCC)** is learned from the `400` broadcast and applied at the *next* start.
- **Start your sender before the ignition.** Otherwise the CD list can hang on "Loading data".

## Contents

- [What was tested](#what-was-tested)
- [Before you connect anything](#before-you-connect-anything)
- [Buses and hardware](#buses-and-hardware)
- [Waking the cluster on the bench](#waking-the-cluster-on-the-bench)
- [Car configuration (CCC)](#car-configuration-ccc)
- [Who sends what](#who-sends-what)
- [Text channels](#text-channels)
- [Radio type](#radio-type)
- [Sources](#sources)
- [Radio](#radio)
- [Volume pop-ups](#volume-pop-ups)
- [CD](#cd)
- [iPod, USB and Bluetooth audio](#ipod-usb-and-bluetooth-audio)
- [Phone](#phone)
- [Voice control](#voice-control)
- [Navigation](#navigation)
- [Climate](#climate)
- [Character set](#character-set)
- [Limits at a glance](#limits-at-a-glance)
- [Going into a car](#going-into-a-car)
- [Still open](#still-open)
- [Credits](#credits)

## What was tested

| | Bench cluster | Car |
|---|---|---|
| Cluster | Pre-facelift Convers+, assembly 8M2T-10849-TE, software AM2T-14C026-CF, modified with ConversMod | Facelift Convers+, also with ConversMod |
| Radio and phone | Simulated in Python, with the scripts in [simulator](../simulator) | Factory Sony 6-CD radio and Bluetooth module |
| Method | Sent frames, watched the screen | Listened only |

How sure each statement is:

- **No mark:** seen on the bench cluster's screen, or in its answers on the bus.
- **(car):** seen in recordings from the car, not tried by sending it.
- **(inferred):** an interpretation of the data. It fits, but isn't proven.

Every section says how a message is built and what the cluster answers. To try them, see [Using the simulator](simulator.md).

Sending has only been tested on the pre-facelift bench cluster. The facelift cluster uses the same messages in the car recordings, with small differences noted below. The smallest set of frames that is enough is not known: the simulator always sent the full set.

The car was a Mondeo Mk4. No S-Max or Galaxy has been recorded or tested.

CAN IDs, data bytes and factors in message layouts are hexadecimal, so `list × 20` means 32 decimal. Seconds, frequencies, character counts and CCC parameter numbers are decimal. Bytes are counted from 0, so `b3` is the fourth byte. `\0` is a zero byte that ends a text.

## Before you connect anything

- **Work on a bench cluster first.** In a car you share the bus with working modules.
- **Listen before you send.** If an ID is already on the bus, another module owns it. Two senders on one ID cause errors.
- **The factory Bluetooth module keeps talking after the radio is removed.** In the test car, 21 of the IDs described here were still on the bus with no radio fitted. They are listed under [Going into a car](#going-into-a-car).
- **Never send the cluster's own IDs.** They are listed under [Who sends what](#who-sends-what).
- **Be careful with diagnostic adapters.** A cloned one caused cluster dropouts in the test car.
- **Clean your logs before sharing them.** `400`, `405` and `4F3` carry the VIN. `4B0`, `4C3` and `4C6` carry phone names, contacts and numbers.

## Buses and hardware

| Bus | Speed | OBD pins | What it carries |
|---|---|---|---|
| MM-CAN | 125 kbit/s | 1 / 8 | Radio, Bluetooth module, cluster menus, now-playing text, phone, arrows |
| MS-CAN | 125 kbit/s | 3 / 11 | Body module, ignition state, car configuration, climate |
| HS-CAN | 500 kbit/s | 6 / 14 | Engine and brakes. Not needed here |

A bench needs the cluster, 12 V and two CAN adapters: one on MS-CAN to play the car, one on MM-CAN to play the radio and Bluetooth module. Two candleLight-type USB adapters were used here.

Timing matters. When the PC was overloaded, 100 ms frames arrived 260–350 ms apart and the cluster behaved as if MS-CAN was lost.

## Waking the cluster on the bench

The cleanest method is to replay your own car's MS-CAN recording of one ignition cycle, leaving out the IDs the cluster sends itself (`018 030 060 067 230 270 511`).

Without a recording, send these ten frames on MS-CAN every 100 ms. They come from beeline09's article, with speed and engine revs set to zero:

```text
222  00 00 2C 00 00 00 BA 66
040  FF FF FF FF FF FF FF FF
050  01 06 1B 46 01 01 11 00
078  00 40 09 78 20 00 00 00
084  03 00 00 80 00 00 00 00
048  1F FF 78 09 27 00 E0 A0
08B  00 00 00 30 00 1D 1E FF
120  00 00 00 02 01 00 00 00
220  FF 00 FF FF 00 00 00 00
06B  43 D2 FF FF FF FF FF 00
```

`048` b4 is the key position: `26` ignition on, `25` stopping, `21` off, `20` asleep. Step down through these when you switch off.

The cluster reports the ignition on MM-CAN in `285` b0: `00` off, `20` on (bench) or `60` on (car).

**Order:** start the radio side first, then the ignition. When the simulated radio started about 7 seconds after the ignition, the CD track list never loaded. With the radio already running it loaded at once, both times this was tried.

## Car configuration (CCC)

The body module broadcasts the car configuration on `400`: 252 bytes in 36 blocks, each frame being `<block 1–36>` plus 7 bytes.

Parameter N (decimal) is in block `N / 7 + 1`, at frame byte `N mod 7 + 1`.

**The cluster stores what it hears and applies it at its next start.** A changed broadcast shows nothing until you cycle the ignition. In a car this also means the body module decides: a value written only to the cluster should be replaced by the broadcast (inferred).

| Goal | Param 111, entertainment | Param 156, Bluetooth |
|---|---|---|
| Sony 6-CD without navigation (the test car) | `05` | `05` |
| Sony with navigation arrows from the Bluetooth module | `05` | `06` |
| Navigation radio, with a Navigation menu | `07` | `0A` |

Parameter 111 is in block 16, b7. Parameter 156 is in block 23, b3.

With 156 = `05` the cluster also accepted the arrow messages, but that was not checked on the screen. If it holds, arrows need no configuration change.

## Who sends what

**The cluster's own IDs on MM-CAN. Don't send these:**

```text
024 080 1EF 1F0 1F1 1F2 1F3 1F6 1F8 1F9 1FB 1FC 1FE 201 285 287 289 295 2A5
400 405 420 433 4B8 4B9 4C8 4C9 4CA 4CB 4CC 4CD 4CE 4CF 4D7 4D9 4F3 511
```

**The radio's and Bluetooth module's frames.** Periods are measured in the car. "BT module" means the ID stayed on the bus with no radio fitted.

| ID | Period | Sender | Purpose |
|---|---|---|---|
| `131` | 100 ms | BT module | Constant `00 02 00 00 00 00 00 00`, meaning unknown |
| `1D2` `1D5` `1E7` `1E8` | on events | both | Handing the audio from one module to the other |
| `1E6` | 1 s | radio | Current source, plus source changes |
| `1E9` | on change | radio | Station name, 8 characters |
| `2D0` | 1 s | BT module | Phone and call state |
| `2D1` | 1 s | BT module | Voice control state |
| `2D2` | 1 s | BT module | Constant `01 41 FF FF 20 00 0F FF` |
| `2D5` | 1 s | radio | Band, preset, frequency |
| `2D8` | 1 s | radio | Main volume, tuner flags |
| `2D9` | 1 s | radio | Navigation, traffic, phone and voice volume |
| `2DA` `2DB` `2DC` | 1 s | radio | CD: discs, times and tracks, drive state |
| `2DE` | 1 s | radio | Band and RDS PI code |
| `2E0` | 1 s | BT module | Call timer |
| `2E3` | 1 s | radio | `02` radio on, `01` off, `0A` navigation radio |
| `2E5` | 1 s | BT module | What is plugged into USB |
| `2E7` `2E8` `2E9` | 1 s | BT module | Playing time, USB track, iPod position |
| `2EA` | 1 s | BT module | Bluetooth audio player state |
| `2EB` | 1 s | BT module | Constant `00 00 00 00 03 FF FF FF` |
| `2EC` | 1 s | BT module | Bluetooth audio track time |
| `2EE` | 1 s | BT module | Constant `FF FE 3F F8 00 00 00 00` |
| `2FA` | 1 s | BT module | Constant `01 0E F0 FF 00 00 00 00` |
| `4B0` `4B1` | on events | BT module | Phone functions, phone name |
| `4D0` | 1 s | radio | Radio type |
| `4D4` | 1 s | BT module | Constant `12 00 00 01 00 00 00 00` |
| `4DB` | 1 s | BT module | `18 05 00…`. Bit `20` of b0 = navigation available |
| `4DC` | 1 s | BT module | Constant `78 07 00 00 00 00 00 00` |
| `50C` | 300 ms | BT module | `0F 12 00` on radio and CD, `0F 02 88` on iPod, `0F 02 08` on USB and Bluetooth audio |
| `50F` | 300 ms | BT module | `11 12 00 31 00 04 01 42`, meaning unknown |

"Constant" means it did not change in the stretches that were measured. The simulator sends those frames as recorded.

Idle values for the rest of the Bluetooth module, with no phone and nothing plugged in:

```text
2D0  00 00 18 C8 00 00 00 00
2D1  00 00 00 05 02 20 10 00
2E0  FF FF 00 02 00 00 00 00
2E5  24 24 00 00 01 00 00 00
2E7  FF FF FF FF 00 00 00 00
2E8  00 00 00 00 00 00 00 00
2E9  00 00 00 00 7C 00 00 00
2EA  00 00 00 00 FF F4 04 04
2EC  FF FF 00 00 00 00 00 00
4DB  18 05 00 00 00 00 00 00
```

## Text channels

Longer messages use ISO-TP: a first frame, the cluster's flow control, then the rest. Pad the frames to 8 bytes.

| You send on | Cluster answers on | Used for |
|---|---|---|
| `4B0` / `4B1` | nothing / `4B9` | Phone functions |
| `4C0` | `4C8` | Navigation: arrows and destination lists |
| `4C1` | `4C9` | Radio: preset lists, CD text and CD lists |
| `4C2` | nothing on the bench | Copy of the iPod and USB messages |
| `4C3` | `4CB`, facelift only | Copy of the phone messages |
| `4C6` | `4CE` | Phone: call names, contacts, call lists |
| `4C7` | `4CF` | iPod and USB: text and lists |

Where the bench cluster gives no flow control (`4B0`, `4C2`), send the frames without waiting, about 40 ms apart. When the cluster sends *you* a long request, answer with flow control `30 00 28 00 00 00 00 00`, as the real Bluetooth module does.

## Radio type

`4D0` tells the cluster which radio is fitted. It changes the menus at once, without a restart.

| `4D0` | Radio |
|---|---|
| `22 D3 4C 20` | Sony 6-CD |
| `22 94 4C 20` | Sony single CD |
| `62 94 CC 20` | Navigation radio, single CD |
| `52 94 4A 20` | Navigation radio, value from the Russian forum |

- The first digit of b0 sets the band list. `2x` gives FM, FM-AST, AM, AM-AST. `5x` and `6x` give FM1, FM2, FM3, FM-AST, MW, LW. `1x` gives FM, FM-AST, AM. The other values did nothing.
- b1 sets the CD player: `94` single, `D3` six discs.
- Only types `5x` and `6x` can have the Navigation menu.

## Sources

`1E6` announces the current source every second: `80 0C E8 <source> 00`.

| Source | Code | The cluster asks for it with `1F2` |
|---|---|---|
| Radio | `07` | `20 07` |
| Single CD | `18` | `21 08` |
| CD changer | `38` | `23 08` |
| Voice control | `44` | – |
| Phone call | `61` | – |
| Line in | `9B` | `29 0B` |
| Navigation voice prompt | `AC` | – |
| Bluetooth audio | `DB` | `2D 0B` |
| USB | `EB` | `2E 0B` (inferred) |
| iPod | `FB` | `2F 0B` |

The code is the low digit of `1F2` b0 followed by the low digit of b1.

**Radio to CD, as the Sony does it:** `24 03 80 CE 00` (`24 01 80 CE 00` for a single CD, `24 00 70 CE 00` for the radio), then `80 0C E4 <new> 00`, `80 0C E6 <old> 00`, `80 0C E2 <old> 00` and finally `80 0C E8 <new> 00`, all within 0.2 s.

**To a source on the Bluetooth module (iPod shown):**

| Time | ID | Data |
|---|---|---|
| 0.00 s | `1D2` | `0C 00` |
| 0.04 s | `1D2` | `00 00` |
| 0.06 s | `1E6` | `24 0F B0 CE 00` (`0D` Bluetooth audio, `0E` USB) |
| 0.08 s | `1E7` | `00 00 00 60` (`40` Bluetooth audio, `50` USB) |
| 0.42 s | `1D2` | `08 60` |
| 0.42 s | `1E7` | `00 00 00 00` |
| 0.45 s | `1D2` | `00 00` |

Send a source change only once. If the `E4`/`E6`/`E2` announcement repeats, the now-playing screen pops up again each time.

**No active source:** announce source `38` while `4D0` says single CD. The radio counts as on, nothing is highlighted and everything can still be chosen.

**To line in:** `1D5` `29 B0 …`, then `09 B0 …`, with `1E6` `24 09 B0 CE 00`. Then `1E6` `80 0C E4 9B 00` with `1E7` `00 00 00 70`, zeros on `1E7`, and `1E6` `80 0C E8 9B 00`.

**Traffic announcement:** source `03` shows the radio screen with "Traffic" above the station name.

## Radio

| ID | Layout | Example: FM, preset 1, 100.0 MHz |
|---|---|---|
| `2D5` | `<band> <2 × preset, +1 on AM> <PI 2 bytes> <C0 + high bits> <low byte> 48` | `01 02 12 34 C1 E0 48` |
| `2DE` | `<band> <PI 2 bytes> 00 80 00 00 00` on FM, `<band>` and zeros on AM | `01 12 34 00 80 00 00 00` |
| `2DC` | low digit of b0 = preset, high digit = CD state | `01 00 00 00 00 00 00 00` |
| `1E9` | 8 characters, filled with spaces | `RADIO 1 ` |
| `2D8` | `<flags> <volume> <status>` | `C8 22 17` |

- Frequency on FM: (MHz − 76) / 0.05. On AM: kHz − 153. Both decimal, then converted to hexadecimal.
- Band codes: `01` FM, `02` FM2, `03` FM-AST, `04` AM, `05` AM-AST, `06` FM3.
- `2D8` b0: bit `80` = the tuner is on FM, whatever source is playing. Keep this right, or a preset picked from another source lands on the wrong band. Bit `40` = station name received, only while the radio plays.
- `2D8` b2, high digit: `1` normal, `2` "Seek…", `8` "Scan".

**Preset lists.** The cluster asks on `1F1`: `00 00 <list × 20 + rows> <first row>`. It wants rows 1–6 together (`26 01` for FM), then 7 to 10 one by one (`21 07` … `21 0A`).

Reply on `4C1`: `0A <list × 20 + 0A> {<row> <8 characters>}`. The second byte means "this list, 10 rows in total".

Lists: 1 FM, 2 FM2, 3 FM3, 4 FM-AST, 5 AM, 6 AM-AST. For AM, write the frequency as text, 5 characters and `kHz`, such as ` 1000kHz`.

**The two AM lists cross over in the request.** For the AM list the cluster asks for 6 (`C6 01`) and expects number 5 in the reply (`0A AA`). For AM-AST it asks for 5 (`A6 01`) and expects 6 (`0A CA`). Answer with the number it asked for and the two lists show up under each other's name. Presets and band codes don't cross over.

**Choosing a preset:** `1F1` b0 = `<list × 20 + preset>`, so `21` is FM preset 1 and `A2` is AM preset 2. Coming from another source, `1F2 20 07` comes first and `1F1` follows. The facelift cluster sent it 94 ms later, the bench cluster after about a second.

**Radio off with the ignition on:** stop `1E6`, `1E7`, `1E9` and `1D2`, and send these. With a navigation radio type, also send `2E4 00 00 00`. Only Trip computer and Settings then stay available.

```text
2D0  00 00 29 07 00 00 00 00
2D5  00 01 FF FF 07 FF 48
2D8  00 04 0F
2D9  00 FF FF 00 00 00 00 00
2DC  00 00 00 00 00 00 00 00
2DE  00 00 00 00 00 00 00 00
2E3  01
2EA  00 00 00 00 FF F4 04 00
```

## Volume pop-ups

The cluster shows a pop-up whenever a level changes. Levels run from 0 to 30 and are sent as `level × 8`.

- Main volume: `2D8` b1. Add `02` when discs are loaded or `04` when there are none.
- `2D9`: `04 77 77 02 <navigation> <traffic> <phone> <voice>`.

Send the frame at every step rather than waiting for the next 1 s slot, so the pop-up follows the knob.

## CD

**Drive state**, high digit of `2DC` b0. The low digit stays the radio preset.

| Value | 6-CD changer | Single CD |
|---|---|---|
| `0x` | Load pressed, mechanism moving | Reading CD |
| `8x` | Insert CD | Insert CD |
| `4x` | Disc going in | Loading CD |
| `2x` | Reading CD | Reading CD |
| `6x` | Playing | Playing |
| `Cx` | Ejecting CD | Remove CD |
| `Ax` | – | Ejecting CD |
| `Ex` | Remove CD | Remove CD |

**Discs**, `2DA`:

- 6-CD: `<7F ready / 3F loading or empty> <20 empty / 40 on CD / 60 other source> <slots> 04 <disc × 20>`. In `<slots>`, `02` is always set and disc n adds bit n+1, so `0E` means discs 1 and 2.
- Single CD: `40 2A 00 22 00` playing, `C0 2A 00 21 00` loading, `00 2A 00 27 00` no disc. Using the changer's layout here shows "Scan".
- The top two bits of b0 are the disc type. `80 2A 00 22 00` (or `BF …` on the changer) draws the **MP3** symbol.

**Times and tracks**, `2DB`: `<disc length + 100> <elapsed + 100> <track> <number of tracks>`, two bytes each. The times are in seconds, and the 100 is decimal.

**Text** on `4C1`, one message each, `<code> text\0`: `0C` title, `27` title, `28` artist, `08` (empty), `0B` artist and album. First send every code empty (`0C 00`, `27 00`, `28 00`, `08 00`, `0B 00`), then the text. Finish with `29 00` for a new track. After a new disc, send `29 00` *before* the text: that makes the cluster ask for the track list. A disc without text shows "Track n".

**Track list request**, `1F3`: `28 00 <rows × 8 + 1> 00 <first row × 40 + 4, two bytes> 03 00`. Rows count from 0.

**Reply** on `4C1`: `37 00 <tracks × 20 + rows, two bytes>`, then per row `<row, two bytes> name\0 01 00 00 00 <track>`.

**Choosing**, `1F0`: `<disc × 10> 00 00 07 00 00 <track> 00`. Disc 0 = current disc, track 0 = the first.

Three rules that are easy to miss:

- Always go through "Reading CD" when the disc changes, with the number of tracks at 0. An instant switch leaves the old list on screen.
- Keep list names to **19 characters**. With a 28-character name the row couldn't be played.
- The cluster only asks for the list of the *current* disc. While another disc is browsed it shows what it already has.

## iPod, USB and Bluetooth audio

**What is plugged in**, `2E5`: b0 is the USB stick, b1 the iPod.

| | None | Mounting | Ready | Playing |
|---|---|---|---|---|
| USB stick (b0) | `24` | `28`, `30`, `2C` | `2D` | `4D` |
| iPod (b1) | `24` | `28`, `30`, `2C` | `6C` | `4C` |

With an iPod, b2–b4 are `05 01 41`. With a USB stick they are `20 10 11`.

**Now-playing text** on `4C7`: `<code> <device> 01 01 text\0`. Device `14` = iPod, `13` = USB. Codes: `46` title, `42` artist, `3F` album, `45` genre, `43` file name, `44` folder.

For each new track, first clear the old text with `46 14 11`, `42 14 11`, `3F 14 11` and `45 14 11` on both `4C7` and `4C2`. Then send the text, and send it once more about 1.4 s later. Without this the title and artist didn't show.

**Playing time:** iPod `2E7` = `<seconds + 100> FF FF`. USB `2E7` = `FF FF <seconds + 100>`, and `2E8` b2–b3 = track number. Bluetooth audio `2EC` = `<seconds + 100>`, or `FF FF` when unused. All are two bytes, and the 100 is decimal. A time that jumps back makes the screen pop up again.

### iPod lists

The cluster asks on `1FC`. b4 bits 2–6 give the category: 0 top menu, 1 playlists, 2 artists, 3 albums, 4 genres, 5 songs. Bit `80` of b4 means one row only. b6–b7 is the first row. The other bytes hold the rows already chosen.

Reply on `4C7`: first `51 14 30`, then:

```text
51 14 01 01 <1FC b0–b3> 00 <category> <total, two bytes> <rows> <kind> {<row, two bytes> name\0}
```

The top menu is `… 00 00 00 05 05 00` followed by the five names. `<kind>` was `85` for tracks, `23` for playlists and albums, `42` for artists and `64` for genres in the simulator, following the car.

The chosen row arrives on `1FB`, in the same layout. Repeat that frame in `2E9` as the current position.

**Rows of up to 21 characters worked. With 24 or more the cluster refused the whole page and kept asking.** The car never sent more than 19.

### USB lists

The cluster asks on `1F9` (reply on `4C7`): `26 <rows × 4> 00 00 00 <first row> 60 00`, followed by `80 03 FF FF FF FF`.

Reply: `3D 13 30`, then `3D 13 01 01 <total, four bytes> <rows>` and per row `<row, two bytes> name\0 01 00 00 00 <row + 1>`.

Play request, `1F8`: `06 03 FF FF 00 00 00 <track>`.

### Unplugging

Set the `2E5` byte to `2C`, then `24`, send empty text on all codes and hand the audio back to the radio. The cluster shows "Read error" and then the radio. If the source stays on the iPod page, it shows "Disconnected".

### Line in and the iPod

While an iPod is plugged in, the cluster greys out Line in. This was seen in the car with the factory Sony radio, and on the bench with the simulated iPod. With the simulated iPod gone and a USB stick plugged in, Line in could be chosen again.

### Bluetooth audio

`2EA` = `00 00 00 00 FF F4 0C 04` with `2EC` = `FF FF 00…` shows "No active player". On other sources use `… FF F4 04 04`.

## Phone

### Lighting up the Phone menu

This was the hardest part to find. Changing `2EA`, `4DB`, the network name or the car configuration made no difference. The menu lights up when the phone's function list arrives on `4B0` and `4B1`:

| Time | Message on `4B0` and `4B1` | Meaning (inferred) |
|---|---|---|
| 0 s | `5B 01 01 01 0D 01 02 03 06 07 08 0B 0C 0D 0E 0F 11 13` | The 13 functions this phone supports |
| 0 s | `55 01 01 01 01 13` | Available now: one |
| 0.05 s | `55 01 01 01 04 06 07 08 13` | Available now: four |
| 0.2 s | `4A 01 01 01 01 name\0` | Name of the phone |
| 1.5 s, 10 s | `55 01 01 01 0D 01 02 03 06 07 08 0B 0C 0D 0E 0F 11 13` | All 13 available |

Meanwhile `2D0` steps through the connection. The first three bytes go `00 00 18` → `00 01 58` → `00 02 58` → `24 02 58` (`34 02 58` with audio on the Bluetooth module), with b3 ending in 8 for no phone and 1 for connected.

The causes were separated on film: no list means grey, only a `1E8` pulse means grey, and the list alone lit the menu after about 2.5 seconds. The list was always tested together with the `2D0` steps. Once lit, it stays lit.

Send `55 10` when the phone disconnects. Going back to `2D0` `00 00 18 C7` greys the menu at once.

### Phone book

The cluster asks on `4CE`: `58 <10> 00 <index> 00 <count> <way> …`. Way `01` = from the start, `05` = after this index, `08` = before it.

Reply on `4C6`: `48 30`, then `48 01 01 <rows>` and per row:

```text
<1k> 00 <index> <symbol> name\0 number\0
```

`k` numbers the several numbers of one contact (car); `10` is fine for all. The longest page in the car was 198 bytes.

| Symbol | Drawn before the name |
|---|---|
| `01` | Keypad dots, no type |
| `02` | House |
| `03` | Office building |
| `04` | Mobile phone |
| `05` | Fax, by its look |
| `06` | Keypad dots |

**Keep numbers to 11 characters.** With 12, such as a full international number, pressing OK did not dial. The cluster sent `58 …` with way `06` and `0C` at the end instead, probably asking for the rest of the number. No working reply was found.

### Call lists

The cluster asks for one entry at a time: `0E <4 × entry + list>`. List 1 = received, 2 = dialled, 3 = missed. Entries count from 0.

Reply: `5A 30`, then `5A 01 01 <8 × entry + list − 1> 01 number\0 name\0`. Here the number comes *before* the name. The cluster asks again each time a list is opened, so changes appear by themselves.

### Calls

| Direction | Message | Meaning |
|---|---|---|
| Cluster → you, `4CE` | `0D 01 number\0` | Dial |
| Cluster → you, `4CE` | `0D 03` | Redial |
| You → cluster, `4C6` | `4F 30`, once a second | Dialling |
| You → cluster, `4C6` | `4F 01` | Connected |
| You → cluster, `4C6` | `50 01 01 01 <00 incoming / 02 outgoing> number\0 name\0` | Who is calling or being called |
| You → cluster, `4C6` | `47 01 01 name\0` | Network name, optional |

| State | `2D0` |
|---|---|
| Idle, phone connected | `34 02 58 81 00 00 00 00` |
| Dialling | `34 22 58 42 00 00 00 00` |
| Ringing | `34 22 58 46 00 00 00 00` |
| Connected | `34 22 58 43 00 00 00 00` |
| Just ended | `34 22 58 41 00 00 00 00` |

The first digit of b3 follows the source while idle: `8` Bluetooth audio, `A` USB, `E` line in, `C` anything else. b0 is `24` on radio and CD, `26` on line in and `34` on the other sources of the Bluetooth module.

`2E0` is the call timer: `<seconds, two bytes> 00 02 00 00 00 00`, or `FF FF 00 02 …` with no call.

The call screen also needs the audio handover. This is the start of a call while Bluetooth audio was playing:

| Time | ID | Data |
|---|---|---|
| 0.00 s | `1D5` | `26 10 00 00 00 00 00 00` |
| 0.02 s | `1E8` | `00 00 00 40 00 00` |
| 0.04 s | `1D5` | `06 10 00 00 00 00 00 00` |
| 0.04 s | `1E6` | `24 06 10 CE 00` |
| 0.04 s | `1E8` | `00 00 00 00 00 00` |
| 0.06 s | `1E6` | `80 0C E4 61 00` |
| 0.06 s | `1E7` | `02 00 00 20` |
| 0.09 s | `1E6` | `80 0C E6 DB 00` |
| 0.17 s | `1D2` | `00 60` |
| 0.17 s | `1E7` | `00 00 00 00` |
| 0.23 s | `1D2` | `00 00` |

At the end, `1D5` is `46 10` then `06 10`, `1E6` is `28 06 10 CE 00`, and the old source is announced again with `E4`, `E2 61`, `E8`.

### Buttons, `287`

| Byte | Bit | Button |
|---|---|---|
| b0 | `04` | OK in the call screen: ends the call |
| b0 | `10` | Voice, on the steering column |
| b0 | `20` | Answer, on the steering column |
| b0 | `40` | Hang up, on the steering column |
| b2 | `40` | Accept in the incoming-call pop-up |
| b2 | `80` | Reject in the incoming-call pop-up |

A bit stays set while the button is held. b0 is normally `03`.

## Voice control

No prompt text is sent. The cluster draws "Please speak" when the source changes to `44`:

1. `1D5` `24 40 …`, then `04 40 …`.
2. `1E6` `24 04 40 CE 00`, then `80 0C E4 44 00`, `80 0C E6 <old> 00` and `80 0C E8 44 00`.
3. `1E7` `01 00 00 10`, then zeros.
4. `2D1` b3 changes from `05` (idle) to `09` (active). `11` shows "Not allowed".

During the session the one-second `1E6` alternates between `E6 <old>` and `E8 44`. To end it, send `1D5` `44 40`, `1E6` `28 04 40 CE 00`, then announce the old source.

A number being dictated is shown with `50 01 01 01 02 <digits>\0\0` on `4C6`.

## Navigation

### Two ways to get arrows

| | Navigation radio | Sony radio with Bluetooth navigation |
|---|---|---|
| Car configuration | 111 = `07`, 156 = `0A` | 111 = `05`, 156 = `06` |
| `4D0` | `62 94 CC 20` | `22 94 4C 20` or `22 D3 4C 20` |
| Extra | The frames below, every second | `4DB` b0 = `38` instead of `18` |
| Navigation menu | Yes, with destination lists | No |
| Radio bands | FM1–FM3, FM-AST, MW, LW | FM, FM-AST, AM, AM-AST |

The second way looks like how "Ford Mobile Navigation" worked, with the route coming from the phone (inferred). The panel stays beside the radio, CD and Bluetooth audio screens.

Frames of the navigation radio:

```text
2E3  0A
2E4  C0 22 A5          40 22 A5 while guiding: enables "Cancel guidan."
2E6  00 00 00 00
2ED  00 00 00 00 00 00 00 00
2FB  00 0F FF FF 00 00 00 00
480  07 58 D3 01 BF 0D A3
481  11 05 13 05 1F 00 00
482  00 00 00 2A 02
4D2  11 00 00 00 00 00 00 00
```

Which of these are essential is not known.

### The arrow message

Send this on `4C0` every 300 ms. It works without waiting for flow control:

```text
22 <unit> <distance low> <distance high> <bar> <items> {<direction> <type>}
```

- **Unit:** `00` = 10 m, `01` = 100 m, `02` = 1/100 mile, `03` = 1/10 mile. Units `01` and `03` show no bar.
- **Bar:** `00` empty to `FF` full, drawn as 10 segments. It empties from the bottom.
- **Items:** normally `01`.

Example, right turn in 500 m with a half-full bar:

```text
4C0  10 08 22 00 32 00 80 01
4C0  21 C0 03 00 00 00 00 00
```

The cluster picks the display unit: kilometres from 0.6 km up, metres from 500 m down. Distance 0 hides both distance and bar.

It answers on `4C8`: `23 01` or `23 02` = accepted, `0B 02 22` = navigation not available, `0B 03 22` = unknown symbol. That makes `4C8` a quick test even without looking at the screen.

### Symbols

The cluster accepts exactly 23 types: `03`–`13` and `20`–`25`. All 256 were tried.

| Type | Symbol | Type | Symbol |
|---|---|---|---|
| `03` | Turn | `0C` | Roundabout, anticlockwise |
| `04` / `05` | U-turn left / right | `0D` | Roundabout, clockwise (left-hand traffic) |
| `06`, `12` | Change lane | `0E` / `0F` | Square roundabout, anticlockwise / clockwise |
| `07`, `08` | Keep left or right | `10` | Compass |
| `09` | Fork | `13` | Finish flag |
| `0A` | Bend | `20`, `21`, `22`, `24` | Heading arrow |
| `0B`, `11` | Straight on | `23`, `25` | Hourglass |

**Direction** is one of 16 sectors, counted *anticlockwise* from straight on. Safe values are `00`, `10` … `F0`: `00` straight, `40` left, `80` back, `C0` right.

Some directions are accepted but draw nothing:

- Types `03`, `06`–`09` and `12`: `80`. Use `04` or `05` for a U-turn.
- Type `0D`: `30`, `70`, `B0`, `F0`.
- Type `0C`: `10`, `50`, `90`, `D0`.

The flag, compass, heading arrows and hourglass show no distance and no bar.

![All navigation symbols of the Convers+ by type and direction](images/navigation-symbols.jpg)

**Side roads:** an item of type `01` before the main symbol draws a dim side road. A right turn with the road going on straight ahead is `22 00 32 00 80 02 00 01 C0 03`. Several work at once. If a message holds two real symbols, only the first is drawn. These messages are longer than 8 bytes, so wait for the flow control on `4C8`.

![Side roads and combined symbols](images/side-roads.jpg)

**TMC label:** `1E6` b4 = `20` writes "TMC" under the distance.

### Destination lists

Navigation radio type only. The cluster asks on `1F1`: `00 00 00 00 <list × 20 + longest name> <rows> <entry> <40 from this entry / 80 after it>`.

Lists: 2 Destination memory, 3 Destinations A–Z, 4 Last destinations.

Reply on `4C0`: `35 <total> <list> <rows> {<entry> name\0}`. Keep it under about 50 bytes. `35 00` shows "No entry". The cluster repeats its request after 0.23 s, so don't answer the repeat while the first answer is still going out: the second copy is taken as the answer to the next request.

OK in the menu arrives on `1F2`: `0C 0E 00 FF FF <kind × 20> <entry>`. Kind 0 = cancel guidance, 1 = Home, 2–4 = an entry of that list.

## Climate

> **This section is unfinished.** It only covers what was seen in the car recordings. Nothing here has been sent to a cluster, and controlling the climate has not been tested.

**The Convers+ does not display any climate information.** The goal of this section is a different one: to show the climate on an aftermarket radio, and possibly control it from there.

The cluster repeats the climate status from MS-CAN on MM-CAN in `295`, where such a radio could read it. This whole section is (car).

| Byte | Meaning |
|---|---|
| b0 | `04` AUTO, `00` manual |
| b1 | `04` dual zone, `08` feet, `10` face, `20` screen, `40` recirculation |
| b2, b3 | Driver and passenger temperature: `1F` LO, `20` = 16 °C, +1 per 0.5 °C, `39` HI |
| b4 | Fan: `18`–`78` steps 1–7, `F8` auto, `F1` off |

`00 00 FF FF F1 03 FF 00` = climate off. Air conditioning and heated seats changed nothing on MM-CAN.

Voice control sets the climate through `1D4`, sent once and then zeroed: b0 `C0` = AUTO, `30` = defrost on, `10` = defrost off; b2 = fan step × 4; b3 = temperature, as in `295`. **This was only recorded, never sent.**

## Character set

The cluster uses its own one-byte character set. `20`–`7A` is ASCII, except `5E` (`ň`) and `60` (`Ŕ`). Letters with their own code:

| | x0 | x1 | x2 | x3 | x4 | x5 | x6 | x7 | x8 | x9 | xA | xB | xC | xD | xE | xF |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **0x** |  | ÿ | Ă | ă | Ą | ą | Ć | ć | Č | č |  | Ď | ď |  | đ | Ę |
| **1x** | ę | Ě | ě | Ğ | ğ | İ | ı | Ĺ | ĺ | Ľ | ľ | Ł | ł | Ń | ń | Ň |
| **5x** |  |  |  |  |  |  |  |  |  |  |  |  |  |  | ň |  |
| **6x** | Ŕ |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| **7x** |  |  |  |  |  |  |  |  |  |  |  | ŕ | Ř | ř |  | Ś |
| **8x** | ś | Ş/Ș | ş/ș | Ţ/Ț | ţ/ț | Ť | ť | Ů | ů | ź | ż | Б | Г | Д | Ж | И |
| **9x** | К | Л | П | У | Ф | Ц | Ч | Ш | Щ | Э | Ю | Я | б | в | г | д |
| **Ax** | ж | ¡ | з | и | й | к | Š | л | š | м | н | « | п | т | ф | ц |
| **Bx** | ° | ч | ш | щ | Ž | ъ | ы | · | ž | ь | э | » | Œ | œ | Ÿ | ¿ |
| **Cx** | À | Á | Â | Ã | Ä | Å | Æ | Ç | È | É | Ê | Ë | Ì | Í | Î | Ï |
| **Dx** | Ð/Đ | Ñ | Ò | Ó | Ô | Õ | Ö | ю | Ø | Ù | Ú | Û | Ü | Ý | Þ | ß |
| **Ex** | à | á | â | ã | ä | å | æ | ç | è | é | ê | ë | ì | í | î | ï |
| **Fx** | ð | ñ | ò | ó | ô | õ | ö | я | ø | ù | ú | û | ü | ý | þ |  |

- Russian letters missing here use their Latin twin: А, В, Е, М, Н, О, Р, С, Т, Х and а, е, о, р, с, у, х. For З use the digit `3`.
- The capitals Й, Ъ, Ы and Ь have no code, so use the small letters.
- `Ź` and `Ż` have no code either. Use `Z`.
- `Đ` shares `D0` with `Ð`.

The table is based on beeline09's. Accented and Russian letters were confirmed on screen, but not every code. `07`, `15`, `18`, `A1` and `C0`–`CA` are filled in by the order of the letters (inferred).

## Limits at a glance

| Item | Limit |
|---|---|
| iPod list row | 21 characters worked, 24 refused |
| CD list name | 19 characters |
| Phone number in the phone book | 11 characters |
| Destination list page | about 50 bytes |
| Phone book page | 198 bytes was the longest in the car |
| Station name, preset name | 8 characters |

## Going into a car

These IDs stayed on the test car's MM-CAN with no radio fitted:

```text
131 2D0 2D1 2D2 2E0 2E5 2E7 2E8 2E9 2EA 2EB 2EC 2EE 2FA 4B0 4B1 4D4 4DB 4DC 50C 50F
```

They are probably the Bluetooth module's. That module would also answer the cluster's phone and iPod requests. So to replace the phone or iPod side, it has to be off the bus, or your device must leave all of this to it. A radio adapter may use IDs of its own, so record the bus with your radio fitted first.

**Only one short test has been done in a car.** An early script, not the simulator in this repository, sent on the MM-CAN of a Ford Mondeo Mk4 with a facelift cluster. The cluster showed the audio menu, and the CD/MP3 screen with text and a track number. Scrolling a list only gave "Loading data". Everything else here was sent on the bench only.

## Still open

- **DAB.** No band code, source code or list was found that shows DAB on the pre-facelift software. A factory Sony DAB radio exists, so a setting is probably missing. A configuration file or recording from such a car would help.
- **Climate:** the section above is unfinished. Showing and controlling it through an aftermarket radio still has to be tested.
- **S-Max and Galaxy:** recordings from these cars, to confirm that they use the same messages.
- **Facelift cluster:** arrows, the Phone menu and destination lists, driven by your own sender.
- **Phone numbers of 12 or more characters:** the right reply to way `06`.
- **The function numbers** in the `5B` and `55` lists: what each one means.
- **The smallest set of frames** that still works.

## Credits

- **beeline09**: the drive2.ru articles on Chinese head units and the Convers+ ([part 1](https://www.drive2.ru/l/556840243257409560/), [2](https://www.drive2.ru/l/557300388873634902/), [3](https://www.drive2.ru/l/559123104274580854/), [4](https://www.drive2.ru/l/568693253482742792/)), with the bench ignition frames, the first arrow codes and the character table.
- **yra99** and others in the [mondeoclub.ru thread](http://mondeoclub.ru/forum/topic/70962/): single-CD frames, volume and early navigation work.
- **marcinkolos**, [convers-emu](https://github.com/marcinkolos/convers-emu): the destination list format, the guidance flags, the MP3 disc type and the TMC label.
- **andrzejogh**: [convers-bt-audio](https://github.com/andrzejogh/convers-bt-audio) and [convers-gauge-sweep](https://github.com/andrzejogh/convers-gauge-sweep).
- **Go4IT** and **DGAlexandru** on the [MicroHacker forum](https://microhacker.denkdose.de/): the CAN database, with the navigation radio's frames, and bench work.
- **Go4IT** also runs the **[MK4-Wiki](https://mk4-wiki.denkdose.de/artikel/start)**: car configuration parameters and radio variants.

This project was heavily assisted by AI (Claude Code). It was used to analyse the CAN recordings and to write the scripts and the documentation. The recordings, the bench work and the checks on the cluster's screen were done by a person. Mistakes are still possible, so check anything important before relying on it.

This is a hobby project, not connected with Ford. Use it at your own risk.
