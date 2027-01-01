from .base import Scripted


class Routine(Scripted):
    ORDER = 10
    name, about = "Script, blind", "The same script, told nothing. It goes to where the objects usually are."

    def places(self, now):
        return self.usual
