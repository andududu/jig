"""Read the simulated hand in the same terms as a hand command: its turn, and how far shut the gripper is."""
import numpy as np


class Hand:
    def __init__(self, m, d, info):
        self.data, self.names = d, list(info["joints"])
        self.site = m.site(info["site"]).id
        self.flip = np.pi if d.site_xmat[self.site, 0] < 0 else 0.0
        # Convert the gripper drive's measured position to the servo's open/shut scale.
        grip, self.open, self.close = info["grip"], info["open"], info["close"]
        if isinstance(grip, list):      # a hand with several finger drives: read the one that travels furthest, as the arm does
            i = int(np.argmax(abs(self.close - self.open)))
            grip, self.open, self.close = grip[i], self.open[i], self.close[i]
        g = m.actuator(grip).id
        self.scale = -m.actuator_gainprm[g, 0] / m.actuator_biasprm[g, 1]

    def read(self, fingers):
        """The hand's turn in radians and the gripper's closure from 0 open to 1 shut, both measured."""
        rotation = self.data.site_xmat[self.site]
        yaw = (np.arctan2(rotation[3], rotation[0]) - self.flip + np.pi) % (2 * np.pi) - np.pi
        grip = (fingers / self.scale - self.open) / (self.close - self.open)
        return float(yaw), float(np.clip(grip, 0, 1))
