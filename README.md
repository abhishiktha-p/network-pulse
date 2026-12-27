# Network Bandwidth Monitor

A desktop network bandwidth and throughput monitor built with Python, `tkinter`, `psutil`, and `matplotlib`. It tracks live download, upload, and combined rates across all interfaces or a single network adapter, complete with rolling charts, threshold alerts, and CSV/PNG exports.

<img width="1920" height="1020" alt="img" src="https://github.com/user-attachments/assets/ac3edc6f-ab22-4a6d-bcd0-497a3106b67a" />

## Features

- **Live Telemetry Cards:** Real-time readouts for current download/upload rates (with session averages), peak total throughput (and timestamp), and cumulative session data.
- **Interactive Rolling Chart:** Matplotlib time-series graph with glow/fill styling, auto-scaled or `Mbit/s` units, toggleable lines (`Download`, `Upload`, `Total`), a `15–300 s` window slider, and hover crosshair tooltips.
- **Interface & Sampling Controls:** Switch between all interfaces or a specific NIC, adjust polling intervals (`0.5 s`, `1 s`, `2 s`, `5 s`), and pause/resume with the button or `Space`.
- **Bandwidth Threshold Alerts:** Set a total throughput alert threshold in `MB/s` (`0` to disable) to highlight cards and switch the status badge to `OVER LIMIT`.
- **Exports & Reset:** Save sampled telemetry to CSV (`bandwidth_YYYYMMDD_HHMMSS.csv`), export the chart as a PNG, or reset session counters cleanly.

## Tech Stack

- **Language:** Python 3
- **GUI:** `tkinter` / `ttk`
- **System Metrics:** `psutil`
- **Plotting:** `matplotlib` (`FigureCanvasTkAgg`)

## Prerequisites & Installation

Install the third-party dependencies:

```bash
pip install psutil matplotlib
```

*(On Linux, `tkinter` may need to be installed via your system package manager if it isn't bundled with Python.)*

## Usage

```bash
python network_pulse.py
```

*(Replace `network_pulse.py` with your actual filename if different.)*

## Project Structure

```text
network-pulse/
├── network_pulse.py    # Complete Tkinter + Matplotlib monitoring application
└── README.md           # Project documentation
```

## Notes & Limitations

- Delta calculations guard against counter resets and skip paused gaps on resume so brief idle periods do not create false spikes.
- Interface names and permissions vary across operating systems; some virtual or restricted adapters may report zero counters.
