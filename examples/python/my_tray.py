from engine.brains import Brain, Move

class MyTray(Brain):
    name, about = "Python tray example", "Use the block and tray positions and a timer."
    def act(self, now):
        t = now.t
        xy = now.seen.get("block" if t < 3 else "tray", now.hand)[:2]
        z = 0.022 if 1 <= t < 2.4 else 0.05 if 4.5 <= t < 5.7 else 0.20
        self.done = t >= 6.5
        return Move([*xy, z], grip=int(1.8 <= t < 5.2))
