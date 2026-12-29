# Driving the Ford Convers+ cluster over CAN

![Navigation symbols drawn by a Convers+ cluster](docs/images/banner.png)

The Convers+ is the colour instrument cluster of the Ford Mondeo Mk4, S-Max Mk1, and Galaxy Mk2. When the factory radio is replaced, its audio, phone and navigation screens stay empty. This repository documents the CAN messages behind those screens, and has a simulator that plays the factory radio and Bluetooth module on a bench cluster.

## What works on the bench

| Area | What the cluster shows |
|---|---|
| Radio | Stations, preset lists, all bands, radio off |
| CD | Single CD and 6-CD changer, track lists, loading and ejecting, MP3 symbol |
| iPod and USB | Playing screen and lists |
| Bluetooth audio | Playing screen, "No active player" |
| Phone | Phone menu, phone book with symbols, call lists, dialling, redial, accept, reject and end |
| Voice control | "Please speak", "Not allowed", number dictation |
| Navigation | All 23 symbol types, side roads, distance, destination lists |
| Volume | Pop-ups for all five levels |

**Not solved:** DAB. **Unfinished:** climate. The cluster does not display any climate information; the goal is to show it on an aftermarket radio, and possibly control it from there. So far it has only been recorded. **Barely tried in a car:** one short test with an early script showed the audio menu and the CD screen on a facelift cluster. The simulator here has only run on the bench. See [Still open](docs/protocol.md#still-open).

## Documentation

- [Protocol reference](docs/protocol.md): every message, with what is proven and what is inferred
- [Using the simulator](docs/simulator.md): wiring, first start, commands

## Quick start

You need a Convers+ cluster on the bench, 12 V, two USB-CAN adapters with candleLight firmware, and Python 3.11 or newer.

```shell
pip install -r requirements.txt
cd simulator
python candle.py                      # lists your adapters and their serial numbers
python radio_sim.py MM_SERIAL --phone # first window: the radio side, on MM-CAN
python ignition.py MS_SERIAL          # second window: the ignition, on MS-CAN
```

Start the radio side first. In its window, type `help` for the commands.

> [!WARNING]
> The simulator is for the bench only. In a car, the factory modules use the same CAN IDs. Both sending scripts listen first and stop if they hear a car, but don't rely on that.

## Files

```text
docs/
  protocol.md        protocol reference
  simulator.md       how to use the scripts
  images/            symbol charts, filmed from a real cluster
simulator/
  radio_sim.py       the factory radio and Bluetooth module, on MM-CAN
  ignition.py        the car's ignition, on MS-CAN
  record.py          records buses, listen-only
  candle.py          access to the USB-CAN adapter
  isotp.py           long messages (ISO-TP)
  frames.py          the frames themselves
  cd_changer.py      CD player states, text and lists
  usb_stick.py       USB stick lists and text
  letters.py         the cluster's character set
  samples.py         made-up stations, contacts, songs and destinations
tests/               run without any hardware
```

## Contributing

Corrections and additions are welcome, above all on the [open questions](docs/protocol.md#still-open). Please say which cluster and software version you used, and whether you saw it on the screen or only on the bus.

**Don't attach raw recordings.** IDs `400`, `405` and `4F3` carry the VIN. `4B0`, `4C3` and `4C6` carry phone names, contacts and numbers.

## AI disclosure

This project was heavily assisted by AI (Claude Code). It was used to analyse the CAN recordings and to write the scripts and the documentation. The recordings, the bench work and the checks on the cluster's screen were done by a person. Mistakes are still possible, so check anything important before relying on it.

## Credits

This builds on work by beeline09, yra99, marcinkolos, andrzejogh, DGAlexandru and Go4IT, who also runs the MK4-Wiki. Details and links are in the [protocol reference](docs/protocol.md#credits).

## Licence

[MIT](LICENSE). A hobby project, not connected with Ford. Use it at your own risk.
