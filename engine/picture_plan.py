"""One request per look for policies whose only memory is a queue of hand commands.

Set ENGINE_XVLA_PLAN=1 or ENGINE_SMOLVLA_PLAN=1 on the client. Both ends need
this protocol. Keep the usual single-command reply for other clients and for
models that take in observations while playing their plan, such as Diffusion.
"""
import os

KINDS = ("xvla", "smolvla")
MAX_COMMANDS = 16  # stay within the HTTP client's 4096-byte reply limit


def enabled(kind):
    return kind in KINDS and os.getenv(f"ENGINE_{kind.upper()}_PLAN") == "1"


def planned(policy, attempt, first, t, start):
    """Drain only the commands already predicted. Never sample from a repeated frame."""
    queues = policy.attempts[attempt]._queues
    count = policy.how["look_every"]
    if not 1 <= count <= MAX_COMMANDS or set(queues) != {"action"} or len(queues["action"]) != count - 1:
        raise ValueError("Expected one fresh, short action queue")
    actions = queues["action"]
    commands = [policy.command(first, attempt, t, start)]
    while actions and not commands[-1]["done"]:
        tick = round(t * 10) + len(commands)
        commands.append(policy.command(actions.popleft(), attempt, tick / 10, start))
    return commands


def decode(data):
    from .brains.remote import command

    if not isinstance(data, list) or not 1 <= len(data) <= MAX_COMMANDS:
        raise ValueError("Expected a short list of commands")
    replies = [command(item) for item in data]
    if any(done or notes for _, done, notes in replies[:-1]):
        raise ValueError("Unexpected end or notes inside a plan")
    return replies
