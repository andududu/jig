from examples.serve import serve

def act(now):
    t = now["t"]
    xy = now["seen"]["block" if t < 3 else "tray"][:2]
    z = 0.022 if 1 <= t < 2.4 else 0.05 if 4.5 <= t < 5.7 else 0.20
    return dict(pos=[*xy, z], yaw=0, grip=int(1.8 <= t < 5.2), speed=0.35, done=t >= 6.5)

if __name__ == "__main__":
    serve(act)
