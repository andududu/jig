"""Record an attempt as examples: what the brain was shown and what it answered, 50 times a second.

    from engine.record import episode
    e = episode(dict(body="panda", brain="watch", task="tray", settings=dict(shift=35)), cameras=("top",))
"""
import numpy as np

from .run import run

COMMAND = ("to_x", "to_y", "to_z", "yaw", "grip", "speed")      # metres, radians, 0 open to 1 shut, m/s


def episode(config, cameras=(), photo_every=5, record=False):
    """One attempt. Returns one row per reading: t, hand (N, 3), seen (N, objects, 3), command (N, 6),
    done (N), tilt (N, how far it asked the hand to lean, radians), which (N, the hand it moved, 0 or 1), the objects' names, photos {camera: (M, rows, columns, 3)} taken at rows photo_at, and the verdict."""
    t, hand, seen, command, done, names, at, tilt, which = [], [], [], [], [], [], [], [], []
    yaw, grip, joints, fingers, joint_names = [], [], [], [], []
    photos = {c: [] for c in cameras}

    def watch(now, answer, finished):
        if not names:
            names.extend(now.seen)
            joint_names.extend(now.joint_names)
        if cameras and len(t) % photo_every == 0:
            at.append(len(t))
            for c in cameras:
                photos[c].append(now.photo(c))
        t.append(now.t)
        hand.append(now.hand)
        yaw.append(now.yaw)
        grip.append(now.grip)
        joints.append(now.joints)
        fingers.append(now.fingers)
        seen.append([now.seen[n] for n in names])
        command.append([*answer.pos, answer.yaw, answer.grip, answer.speed])
        done.append(finished)
        tilt.append(answer.tilt)
        which.append(answer.hand)

    result = run(config, record, watch)      # record: the verdict also carries the run's whole table (a job file's own lines are read off it)
    return dict(t=np.array(t), hand=np.array(hand), seen=np.array(seen), command=np.array(command, float), done=np.array(done), tilt=np.array(tilt, float), which=np.array(which),
                yaw=np.array(yaw), grip=np.array(grip), joints=np.array(joints), joint_names=joint_names,
                fingers=np.array(fingers), names=names, photos={c: np.stack(v) for c, v in photos.items()}, photo_at=np.array(at), result=result)
