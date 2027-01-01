from .base import Scripted


class Glance(Scripted):
    ORDER = 20
    ONCE = True
    name, about = "Script, one look", "The same script, told where every object is once, before it starts. It doesn't notice what moves after that."

    def places(self, now):
        return self.first
