# AAPI LoRa link: rover (Pi + ESP32) to base station (ESP32 + laptop)

```
ROVER                                                BASE STATION
rover_node -> /rover/outbox -> lora_bridge_node      base_bridge_node -> /farm/upload -> base_station_node (CSV + RViz)
                 | UART (Tx/Rx)                              ^ USB serial
   Raspberry Pi ---> ESP32 (C/C++) )))  LoRa  ((( ESP32 (C/C++) ---> Laptop
                     sends, waits for ACK, retries            receives, ACKs, forwards (+RSSI/SNR)
```

The rover keeps its records until the base ACKs them. If the radio link fails it
retries instead of recharging and forgetting the data.

## What is in this folder

| Path | Goes on | Purpose |
|---|---|---|
| `firmware/lora_modem/` (`lora_modem.ino`, `config.h`) | both ESP32s | LoRa modem firmware, one sketch, two roles |
| `ros_pkg/farm_rover_sim/farm_rover_sim/lora_proto.py` | Pi + laptop | packet format, CRC, serial framing |
| `.../lora_link.py` | Pi + laptop | send/receive logic (ROS-free) |
| `.../lora_bridge_node.py` | Pi | ROS node: `/rover/outbox` -> ESP32 |
| `.../base_bridge_node.py` | laptop | ROS node: ESP32 -> `/farm/upload` |
| `.../rover_node.py` | Pi (replaces yours) | adds the `UPLOADING` state and the `use_lora` parameter |
| `ros_pkg/farm_rover_sim/launch/` | Pi / laptop | `rover_lora.launch.py`, `base_lora.launch.py` |
| `tools/` | either | tests, fake modem, ROS-free send/listen scripts |

## 0. Test the Python side first (no hardware, no ROS)

```bash
python3 tools/test_link.py        # should end with: ALL TESTS PASSED
```

## 1. Flash the two ESP32s (Arduino IDE)

1. Install **ESP32 boards** support, then Library Manager -> install **RadioLib** (6.0 or newer).
2. Open `firmware/lora_modem/lora_modem.ino`.
3. In `config.h` pick your **BOARD** (generic SX1276 wired to an ESP32, or Heltec/TTGO) and check the pins against your board's pinout.
4. **Rover ESP32:** keep `#define ROLE_ROVER`, upload.
5. **Base ESP32:** comment that out, enable `#define ROLE_BASE`, upload to the other board.
6. Radio settings (frequency, SF, bandwidth, sync word) must be identical on both. They are, as long as you don't edit one build only.

If the LED blinks fast, the radio wasn't found: recheck wiring and pins.

## 2. Wiring

**Rover: Pi to ESP32** (both 3.3 V logic, power each board separately):

| Raspberry Pi | ESP32 |
|---|---|
| GPIO14 TXD (pin 8) | GPIO16 (RX2) |
| GPIO15 RXD (pin 10) | GPIO17 (TX2) |
| GND (pin 6) | GND |

**Base:** USB cable from the base ESP32 to the laptop.

Fit an antenna on both radios before powering up.

## 3. Raspberry Pi setup (rover)

```bash
sudo raspi-config     # Interface Options -> Serial Port: login shell = NO, serial hardware = YES; reboot
sudo usermod -aG dialout $USER   # log out/in afterwards
sudo apt install -y python3-serial
```

## 4. Install the ROS files (Pi AND laptop)

From this folder, copy into your existing package:

```bash
PKG=~/AAPI/farm_simulation/farm_ws/src/farm_rover_sim
cp ros_pkg/farm_rover_sim/farm_rover_sim/*.py $PKG/farm_rover_sim/      # includes the new rover_node.py
mkdir -p $PKG/launch && cp ros_pkg/farm_rover_sim/launch/*.py $PKG/launch/
```

Back up your current `rover_node.py` first if you want to keep it. Then follow `ros_pkg/farm_rover_sim/setup_py_additions.txt` (add two entry points to `setup.py`). On the laptop also run `sudo apt install -y python3-serial`.

Build (on each machine):

```bash
cd ~/AAPI/farm_simulation/farm_ws
source /opt/ros/humble/setup.bash
colcon build --symlink-install
source install/setup.bash
```

## 5. Bring up the radio link before ROS

Plug the base ESP32 into the laptop and find its port (`ls /dev/ttyUSB* /dev/ttyACM*`, or Device Manager on Windows).

```bash
# Laptop:
python3 tools/listen_test.py --port /dev/ttyUSB0

# Pi:
python3 tools/send_test.py --port /dev/serial0     # prints SUCCESS or FAILED
```

The laptop should print 3 records plus RSSI and SNR. Once that works, move to ROS.

## 6. Run the whole system

**Laptop (base):**
```bash
ros2 launch farm_rover_sim base_lora.launch.py port:=/dev/ttyUSB0
```
(Windows port example: `port:=COM3`. Pass `rviz_config:=/path/to/farm_view.rviz` if RViz doesn't find your config.)

**Pi (rover):**
```bash
ros2 launch farm_rover_sim rover_lora.launch.py
```

When the rover returns to (0,0) it sends its batch. The laptop logs `LoRa rx ... RSSI ...`, `base_station_node` appends to `~/AAPI/farm_simulation/soil_probe_log.csv`, and the rover logs `Base station ACKed the upload.` before recharging.

Run the old all-in-one simulation any time with `ros2 run farm_rover_sim rover_node --ros-args -p use_lora:=false`.

## 7. Full-chain test with no radios

```bash
sudo apt install -y socat python3-serial
./tools/loopback_test.sh 0.3      # 30% packet loss per leg; then follow the printed instructions
```

## How reliability works

- Each LoRa packet has a sequence number. The base ESP32 echoes it back as the ACK.
- The rover ESP32 retries up to 5 times with random backoff, then reports ok or fail to the Pi.
- On failure the rover keeps its data and retries the same batch with the same sequence numbers. The laptop remembers recent sequence numbers, so a batch that arrived but whose ACK was lost is stored once.
- LoRa CRC and a second CRC-16 on the serial frames reject corrupted data.

## Settings you may want to change

- `config.h`: `LORA_SF` (7 is fast and short-range; 9 to 10 gives more range but is slower; keep packets short in the US 915 MHz band), `LORA_POWER_DBM`, `LORA_FREQ_MHZ` (match your module and local rules).
- `lora_proto.py`: `MAX_PER_PKT` (default 12 records, 100 bytes).
- Rover Pi serial device: `port:=/dev/serial0` (try `/dev/ttyAMA0` if that fails).

## Honest limitations

- The firmware has not been compiled or run on hardware by me. The Python protocol, link logic, retry/dedupe behaviour and fake modem are tested (`tools/test_link.py`). Expect to adjust pins in `config.h`.
- Only the SX127x radio family is supported as written (SX1276/78, Heltec V2, TTGO). SX1262 boards need a small change.
- The laptop only sees data when the rover uploads at the base. Live rover position and battery in RViz would need periodic telemetry packets (a good next step).
- The rover is still a simulation: position, battery drain and sensor values are simulated. Replace those with odometry, a fuel gauge and real sensors when you move to the physical rover.
