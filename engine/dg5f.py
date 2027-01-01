"""Tesollo DG-5F-M. The palm faces local +x, the fingers extend along +z."""
HAND = dict(
    file="dg5f/hand.xml", palm=("palm", (0, 0, 0)), pads="_distal",
    opening=(0.060, 0.12), tip=0.013, kp=5, closing=0.23,
    tcp=(0.094, 0.014, 0.173), quat=(0, 1, 0, 1),
    # Thumb against index and middle. Ring and little finger stay clear.
    open=(0, -1.647, 0.09, 1.49,   0.008, 0.420, 0.889, 0.202,   0.016, 0.414, 0.943, 0.239,
          0, 0.35, 0.70, 0.55,     0.04, 0.05, 0.60, 1.0),
    close=(0, -1.647, 0.55, 1.14,  0.010, 0.450, 1.092, 0.325,   0.024, 0.473, 1.123, 0.345,
           0, 0.35, 0.70, 0.55,    0.04, 0.05, 0.60, 1.0),
)


def elbow_up(scene, arm, row, home):
    # The usual UR5e rest angles fold the forearm over this long hand.
    # Start with the palm down and fingers pointing away from the base.
    angles = (1.9134, -2.4499, 2.348, 0.1019, 0.3426, -1.5708)
    home.update(zip((a.target for a in arm.actuators), angles, strict=True))


def register(bodies, models):
    common = dict(gripper="dg5f", hand=HAND,
                  about="Right hand with five fingers. Each joint is limited to its continuous torque. Pad friction is unmeasured.")
    # Use the side of the index to push. Leave space for the wrist when pulling the drawer.
    spots = dict(grip_across_x=True, push_turn=0, push=(0.004, 0.055), hook=(0, (0, 0, 0)))
    bodies["dg5f"] = dict(common, arm="ur5e", name="UR5e with Tesollo DG-5F-M", file="universal_robots_ur5e/ur5e.xml",
                          mount="attachment_site", setup=elbow_up, start=(0.42, 0, 0.28), spots=dict(spots, drawer_x=0.715))
