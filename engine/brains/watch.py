from .base import Scripted


class Watch(Scripted):
    ORDER = 30
    name, about = "Script, live tracking", "A hand-written script. It is told where every object is, 50 times a second, so it follows one that moves. No camera. If it misses, it tries again."
    LIVE = True

    def places(self, now):
        return now.seen
