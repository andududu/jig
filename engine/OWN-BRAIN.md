# Your own brain

## What Jig sends

Jig asks your program where to move the hand **10 times per simulated second**. It sends an HTTP POST with `Content-Type: application/json` and waits for your reply. Here’s the first request from a Franka Panda run.

```json
{
  "t": 0.0,
  "hand": [0.4200142321917853, -1.5147214416642811e-05, 0.2800152727781551],
  "seen": {
    "block": [0.48, -0.12, 0.02],
    "tray": [0.48, 0.2, 0.004]
  },
  "grip": 1.0,
  "yaw": 7.497761014718662e-06,
  "joints": [
    -0.22708701943398427, -0.3333767799506401, 0.2233451327076781,
    -2.549960448540993, 0.09128423110452158, 2.222264144984901,
    0.7142767189953665
  ],
  "joint_names": [
    "r_joint1", "r_joint2", "r_joint3", "r_joint4",
    "r_joint5", "r_joint6", "r_joint7"
  ],
  "fingers": 0.0,
  "touch": 0,
  "body": "panda",
  "task": "tray",
  "job": {
    "name": "Put the block in the tray",
    "about": "Pick up the block, carry it over and let go of it inside the tray."
  }
}
```

Positions are **[x, y, z] in metres**. On the Panda, the origin is the robot’s base. Positive x points forward, y left and z up. The tabletop is at z = 0.

| Field | What it tells you |
| --- | --- |
| `t` | Simulated seconds since the start, rounded to the nearest millisecond. |
| `hand` | Position of the point between the fingers. |
| `seen` | Position of each object by name. Here you get the centre of the block and the centre of the tray floor. Camera error and shake affect x and y. |
| `grip` | How far the gripper has closed, on a scale from 0 (open) to 1 (shut). |
| `yaw` | Hand rotation about the vertical axis in radians, from −π up to but excluding π. |
| `joints`, `joint_names` | Joint angles in radians from base to wrist. Each name matches the angle at the same place in the list. |
| `fingers` | Gripper drive position in the model’s own units. On the Panda it’s the average distance each finger has opened in metres. |
| `touch` | Number of contact points between the robot and job objects. The table doesn’t count. |
| `body`, `task` | Short names for the robot and job. |
| `job.name`, `job.about` | Job title and instructions in words. |
| `png` | Only present if you enter `top`, `front` or `both` in **Optional photos**. Each view (`png.top` or `png.front`) is a 320 × 240 colour PNG encoded as a string starting with `data:image/png;base64,`. |

On a robot with two hands, `hand` starts with the first hand and follows the last one you commanded. Joint angles, yaw and gripper readings stay with the first arm.

## What to send back

This first reply asks the hand to open and move 20 cm above the table, directly over the block.

```json
{"pos": [0.48, -0.12, 0.2], "grip": 0, "done": false}
```

Return **HTTP 200** with one JSON object of at most **4096 bytes**. Only `pos` is required. Jig uses your command for five steps, then asks again. Omitted fields take their defaults each time.

| Field | Default | What to send |
| --- | --- | --- |
| `pos` | Required | Target [x, y, z] in metres from the same origin. Each number can be −100 to 100. Keep the target within reach. |
| `yaw` | 0 | Target turn around the vertical axis, −100 to 100 radians. |
| `grip` | 0 | How far to close, from 0 (open) to 1 (shut). |
| `speed` | 0.35 | Maximum speed of the target, 0 to 100 m/s. At 0 the target stays put. |
| `tilt` | 0 | Lean from straight down. HTTP accepts only 0 radians. |
| `hand` | 0 | Integer 0 for the first hand or 1 for the second. The Panda has only hand 0. |
| `done` | `false` | Use `false` to continue or `true` on the last move. Jig stops asking and keeps that command while the scene settles. |
| `notes` | `[]` | Up to 12 `[title, text]` pairs. Both values must be strings. The text can’t start with `data:image/`. Jig shows the last nonempty list with the result. |

Jig rejects extra fields. Send finite numbers without quotes. Both ends of each range count. Without a finish signal, Jig runs for up to 40 simulated seconds.

## Try it with the Panda

Save this as `brain.py` on the computer running Jig, which may be different from the one running your browser. It needs only Python 3 and its standard library.

```python
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

def act(now):
    t = now["t"]
    x, y, _ = now["seen"]["block" if t < 3 else "tray"]
    z = 0.20
    if 1 <= t < 2.4:
        z = 0.022  # Lower the fingers around the block.
    if 4.5 <= t < 5.7:
        z = 0.05   # Lower the block into the tray.
    return dict(pos=[x, y, z], grip=int(1.8 <= t < 5.2), done=t >= 6.5)

class Brain(BaseHTTPRequestHandler):
    def do_POST(self):
        now = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(act(now)).encode())

port = int(sys.argv[1]) if len(sys.argv) > 1 else 0
with HTTPServer(("127.0.0.1", port), Brain) as server:
    print(f"http://127.0.0.1:{server.server_port}/act", flush=True)
    server.serve_forever()
```

1. Run `python3 brain.py` in the folder where you saved it. Copy the address it prints. Leave the program running.
2. In Jig choose **Franka Panda**, **Put the block in the tray**, **MuJoCo** and **Your own brain**. Press **Reset** for the default settings.
3. Paste the address into **Brain address**, leave **Optional photos** blank and press **Run**. Each box takes up to 300 characters.

Watch the Panda pick up the block, lower it into the tray and pull its hand clear. Jig should show **Passed**. To try your own program, replace `act` and restart the script. Copy the new address into Jig.

## If the run stops

- **Address** — Use `http://host:port/path` with a port from 1 to 65535. Leave out logins, queries and fragments.
- **Wrong path** — Jig posts to `/` if you omit the path. Use only letters, digits, dots, underscores, slashes and hyphens. Jig follows no redirects.
- **Another computer** — Jig only reaches addresses on its own computer. To let it reach another one, start Jig with the environment variable `ENGINE_BRAIN_HOSTS`, for example `ENGINE_BRAIN_HOSTS=192.168.1.20:8000`. Separate several with commas. It takes effect when Jig starts. Both `localhost` and `127.0.0.1` mean Jig’s computer.
- **Firewall** — Check that the program is listening and the firewall lets Jig reach its port.
- **Too slow** — Jig waits up to 2 real seconds per reply and 15 real seconds in total per run, whichever runs out first.
- **Invalid JSON** — Return one JSON object, even on the last move. If the reply starts with `<`, Jig says `The reply was not valid JSON at line 1, column 1. Found '<'. Send a JSON object with a pos field.`
- **Out of range** — Check the field Jig names, for example `grip was 1.4. It must be a number between 0 and 1.`

For developers, [engine/README.md](README.md#plug-in-your-own-brain) explains how to start Jig and load a Python file.
