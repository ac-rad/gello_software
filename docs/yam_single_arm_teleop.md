# Single-arm YAM teleop with a GELLO

How to set up, calibrate, test in simulation, and run single-arm teleoperation of an I2RT YAM
arm from a Dynamixel GELLO, using the ac-rad fork of `gello_software`
(`github.com/ac-rad/gello_software`).

The **GELLO is the leader** (you move it by hand) and the **YAM is the follower** (it tracks the
GELLO). The values below are for the rig this was written on, a **YAM Ultra** with a
**`linear_4310`** gripper. Anything specific to that rig is marked so you can adapt it.

---

## 1. Hardware

| Part | Connection | Notes for this rig |
|---|---|---|
| GELLO: 7 Dynamixel XL330 servos (IDs 1–6 for the arm, 7 for the trigger) | U2D2 (FTDI FT232H) over USB | Appears as `/dev/serial/by-id/usb-FTDI_USB__-__Serial_Converter_FTBEO9QV-if00-port0`. Servos are set to **4 Mbaud**. |
| YAM arm with gripper | CANable 2 (gs_usb) over USB | Appears as `can0` at 1 Mbit/s, set up by i2rt's udev rule `devices/rules/90-can-yam.rules`. |

## 2. Prerequisites

- **uv**: `curl -LsSf https://astral.sh/uv/install.sh | sh`
- **Serial access**: your user must be in the `dialout` group (`groups | grep dialout`). If it
  isn't, run `sudo usermod -aG dialout $USER`, then log out and back in.
- **SSH access to `github.com/ac-rad/i2rt`**: gello installs i2rt from that fork, pinned in
  `uv.lock`.
- **CAN interface up at 1 Mbit/s**. With the udev rule installed this happens automatically
  when the adapter is plugged in. Otherwise:
  ```bash
  sudo ip link set can0 up type can bitrate 1000000
  ```

## 3. Install

```bash
git clone --recurse-submodules git@github.com:ac-rad/gello_software.git
cd gello_software
git submodule update --init      # the Dynamixel SDK installs from third_party/
uv sync --python 3.11            # runtime deps + i2rt (the default `yam` group) + dev tools
```

Run everything below either with `uv run ...` or after `source .venv/bin/activate`.

**Updating i2rt.** Gello takes i2rt from the git pin in `uv.lock`, not from a local clone. After
pushing i2rt changes to the fork, update the pin:
```bash
uv lock --upgrade-package i2rt && uv sync
```

## 4. Check the devices

```bash
ip -br link show can0                # should show UP
ls -l /dev/serial/by-id/             # the GELLO's FTDI adapter
```

If you don't know the GELLO's baud rate or servo IDs, scan for them:
```bash
uv run python -c "
from dynamixel_sdk import PortHandler, PacketHandler
p = PortHandler('/dev/ttyUSB0'); p.openPort(); ph = PacketHandler(2.0)
for b in [57600, 1000000, 2000000, 3000000, 4000000]:
    p.setBaudRate(b); p.setPacketTimeoutMillis(20)
    print(b, [i for i in range(21) if ph.ping(p, i)[1] == 0])
p.closePort()"
```
You should see IDs 1–7 at exactly one baud rate. Use that rate as `--baudrate` below.

## 5. Calibrate the GELLO

Calibration finds each GELLO joint's offset, so that the GELLO reads zero in the YAM's home pose.

1. Put the GELLO in the YAM home pose (`imgs/yam_default.JPG`): arm folded, all joints at
   zero, **trigger released**.
2. Run the generator and press Enter when prompted:
   ```bash
   uv run python scripts/generate_yam_config.py \
     --port /dev/serial/by-id/usb-FTDI_USB__-__Serial_Converter_FTBEO9QV-if00-port0 \
     --baudrate 4000000 \
     --channel can0 --arm-type yam_ultra --gripper-type linear_4310 \
     --joint-signs 1 1 -1 -1 1 1
   ```
   It writes `configs/yam_auto_generated.yaml` (hardware) and
   `configs/yam_auto_generated_sim.yaml` (simulation).

**Joint signs depend on the arm.** The script's default `1 -1 -1 -1 1 1` is for the plain YAM.
The YAM Ultra's model reverses joint 2 (`yam_ultra.xml` has its axis as `0 -1 0`, `yam.xml` as
`0 1 0`), so it needs `1 1 -1 -1 1 1`. With the wrong sign, lifting the GELLO's shoulder commands
the YAM below its joint-2 limit, and the joint never moves.

## 6. Test in simulation

```bash
uv run python experiments/launch_yaml.py --left-config-path configs/yam_auto_generated_sim.yaml
```
A MuJoCo viewer opens with a simulated YAM that follows the GELLO. Before using the real arm:

- **Move each GELLO joint on its own** and check that the matching sim joint turns the same way.
  If one goes the wrong way or doesn't move at all, flip its sign in `joint_signs` in both configs.
- **Squeeze the trigger**: the sim gripper should close in proportion, and open again on release.
- **Move quickly**: the sim arm trails the GELLO at up to 1 rad/s per joint (`max_joint_vel`).

The sim uses MuJoCo Menagerie's plain YAM model, not the YAM Ultra. It is right for checking
joint directions and the gripper, but it isn't your arm's exact geometry.

## 7. Run on the real arm

**Before launching:**
- `can0` is up, and nothing else is using it or the GELLO's serial port (e.g. a sim run left open).
- The YAM is at rest and supported, not drifting, with clear space around it.
- The GELLO is in a comfortable pose. In relative mode, wherever it is at launch becomes its zero.
- Your trigger hand knows the gripper will snap to the trigger's state at start (released = open).

**Launch:**
```bash
uv run python experiments/launch_yaml.py --left-config-path configs/yam_auto_generated.yaml
```

**What happens at start-up:**
1. i2rt checks every motor's type and its key registers. On a mismatch (e.g. `arm_type` doesn't
   match the arm on `can0`), it refuses to start before anything moves.
2. The YAM powers up floating in gravity compensation.
3. Relative teleop takes the YAM's and the GELLO's current poses as their zeros, and commands the
   YAM to hold exactly where it is. The arm doesn't jump.
4. From then on, the YAM follows the GELLO's motion since start, joint by joint. The gripper
   follows the trigger directly.

**Stopping:** press Ctrl-C. If commands stop arriving for 400 ms (the factory timeout), the
motors drop into damping mode, so the arm settles under damping rather than holding. Support it
if it's raised.

### Relative vs absolute mode

| | Relative (default) | Absolute (`--no-relative`) |
|---|---|---|
| Mapping | `follower_start + (leader_now − leader_start)` | follower = leader |
| Start-up | no motion | the YAM moves to `start_joints` (home) over up to ~3.3 s, then jumps to the GELLO's pose with no ramp, so hold the GELLO at home when launching |
| Poses match? | no, only motion carries over | yes |
| Gripper | absolute | absolute |

In relative mode the two arms' poses differ, so the YAM can reach a joint limit before the GELLO
does. It stops at the limit; nothing faults.

## 8. Safety limits

**What exists:**
- **Joint position limits.** i2rt clips every command to the model's joint limits. Note that
  `get_yam_robot` widens each limit by 0.15 rad (`get_robot.py`, "safety buffer"). If a measured
  joint goes 0.1 rad beyond even that, i2rt stops its control thread and raises an error.
- **Speed cap.** Each arm joint's commanded position moves at most `max_joint_vel` (1 rad/s).
  It catches fast GELLO motion and sudden jumps. It caps the command, not the measured speed, so
  the arm's position control can briefly overshoot it.
- **Gripper.** A force limiter (`limit_gripper_force=50`) and a clip to the calibrated range. The
  ac-rad i2rt fork also lowers the `linear_4310` gains (`motor_kp: 0.5`).
- **Motor command timeout.** The motors drop to damping after 400 ms without a command.
- **Startup motor checks.** Wrong motor types or scaling registers refuse the launch.

**What doesn't exist:**
- No torque limit beyond each motor's own maximum (`clip_motor_torque` is unset, and would only
  clip the gravity-comp feedforward anyway).
- No acceleration limit, workspace limits, or self-collision checking.
- No stop if the gello loop stalls while i2rt's control thread keeps running: the YAM holds its
  last target. A GELLO that drops off the serial bus is the same: gello keeps its last reading
  and the YAM holds.

## 9. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `warning, comm failed: -3001` now and then | A GELLO read timed out (about 1% of reads at 4 Mbaud). Gello skips it and keeps the previous reading. Harmless. To reduce it, set the servos to 1 Mbaud in Dynamixel Wizard and use `baudrate: 1000000`. |
| `-3001` continuously / `Failed to initialize Dynamixel driver` | Wrong `baudrate`, GELLO unpowered or unplugged, or another process holds the port. Re-run the scan in section 4. |
| A joint doesn't move (or only one way) | Its sign is wrong, so its motion is commanded past a joint limit and clipped. Flip it in `joint_signs`. |
| Gripper doesn't move or doesn't fully close | The closed end of `gripper_config` (`[id, closed deg, open deg]`) is past what a full squeeze reaches; set it to just short of the full-squeeze angle. In sim, check `scale_gripper_to_ctrlrange: true`. |
| Startup refuses with a motor type / register error | `arm_type`/`gripper_type` don't match the hardware on `channel`. Don't override it: fix the config. |
| `fail to communicate with motor` / nothing on CAN | `can0` is down (`ip -br link show can0`), or the arm is unpowered. |
| `ModuleNotFoundError: i2rt` | The venv was synced with `--no-group yam`. Run `uv sync`. |
