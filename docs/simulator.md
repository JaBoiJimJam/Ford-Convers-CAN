# Using the simulator

The scripts play the car and the factory radio to a Convers+ cluster on the bench. All content is made up, and no real call is ever made.

They are a cleaned-up version of the scripts behind the [protocol reference](protocol.md). The original ran on a real bench cluster. This version was compared with it offline, using the same scripted inputs, and sends the same frames apart from a few small timing and spacing details. It then ran on the bench cluster: CD, FM, AM and both AST lists, iPod, USB, Bluetooth audio, line in, phone calls (dial, accept, reject), volume and a navigation arrow all worked there. Voice control and the CCC steps were only run with the original scripts.

## What you need

- A Convers+ cluster and a 12 V supply
- Two USB-CAN adapters with candleLight (gs_usb) firmware. Tested with the DSD TECH SH-C31G
- Python 3.11 or newer. Only tested on Windows

For another kind of adapter, write a class like the one in [candle.py](../simulator/candle.py). Its first lines say which methods it needs.

## Wiring

| Adapter | Bus | OBD pins in the car | Script |
|---|---|---|---|
| First | MS-CAN, 125 kbit/s | 3 / 11 | `ignition.py` |
| Second | MM-CAN, 125 kbit/s | 1 / 8 | `radio_sim.py` |

Switch on the 120 Ω resistor in both adapters on the bench. Leave it off when you record in a car.

## First start

1. Install the packages: `pip install -r requirements.txt`
2. Go to the scripts: `cd simulator`
3. Find the serial numbers of your adapters: `python candle.py`
4. In one window, start the radio side: `python radio_sim.py MM_SERIAL --phone`
5. In a second window, turn on the ignition: `python ignition.py MS_SERIAL`
6. To stop, press Ctrl+C in the ignition window first, then type `quit` in the other.

Keep that order. If the radio side starts after the ignition, the CD track list can hang on "Loading data".

Don't run heavy programs meanwhile. Late frames make the cluster behave as if the bus is lost.

## Options of `radio_sim.py`

| Option | Effect |
|---|---|
| none | Single-CD Sony on FM, navigation arrows through the Bluetooth module |
| `--nav` | Navigation radio, with the Navigation menu and destination lists |
| `--sony` | Sony without navigation arrows |
| `--phone` | Starts with the phone connected |
| `--full` | Phone, 6-CD changer with three discs, iPod and a Bluetooth player |
| `--log FILE` | Saves everything the cluster sends |

## Commands

Type these in the window of `radio_sim.py`:

| Command | Effect |
|---|---|
| `phone on`, `phone off` | Connect or disconnect the phone |
| `ring Clark`, `ring 5550199` | Incoming call |
| `answer`, `hangup` | Same as the buttons on the steering column |
| `radio`, `cd`, `bt`, `line`, `none` | Switch the source. `none` = radio on, no active source |
| `radio off`, `radio on` | Switch the radio off and on |
| `usb`, `ipod`, `unplug` | Plug in a USB stick or an iPod, or pull it out |
| `player on`, `player off` | A Bluetooth audio player is there or not |
| `cd load 1`, `cd eject`, `cd take` | Load slot 1–4, eject the disc, take it out |
| `cd play 1 5` | Play disc 1, track 5 |
| `cd single`, `cd six` | Radio with a single CD or a 6-CD changer |
| `cd mp3`, `cd audio` | With or without the MP3 symbol |
| `vol 12`, `vol phone 20` | Volume 0–30: `main`, `nav`, `ta`, `phone`, `voice` |
| `voice`, `voice no`, `voice dial 123` | Voice session, "Not allowed", dictated number |
| `nav C003 0.8` | Arrow: direction and type, distance. Then the bar (0–255) and the unit (0–3) |
| `nav home`, `nav stop` | Start or stop a pretend drive |
| `nav raw 2200320080020001C003` | Any message on `4C0` |
| `frame 4D0 22D34C20`, `frame 4D0` | Send other data in place of one of the simulator's frames, or go back |
| `send 2E4 4022A5` | Send one frame |
| `quit` | Stop |

The cluster's own menus work too: choose stations, tracks, contacts or destinations there.

## Car configuration

Some screens depend on the car configuration (CCC) that the cluster has learned:

| You want | Param 111 | Param 156 |
|---|---|---|
| Arrows with a Sony radio | `05` | `06` |
| Navigation menu, with `--nav` | `07` | `0A` |

`ignition.py` can broadcast a changed configuration, but only while replaying a recording of your own car:

1. In the car, start `python record.py 60 ignition MS_SERIAL:ms` with the ignition off. Turn the ignition on for at least 20 seconds, then off again. This only listens.
2. On the bench, start `python radio_sim.py MM_SERIAL` as usual.
3. Run `python ignition.py MS_SERIAL --replay ../path/to/recording.log --ccc 111=05,156=06` for about 20 seconds, then stop it.
4. Run the same command again. The cluster applies the change at this second start.

The recording holds your VIN. Keep it to yourself.

## Tests

The tests use a pretend cluster and need no hardware. Run them from the top folder:

```shell
python -m unittest discover tests
```
