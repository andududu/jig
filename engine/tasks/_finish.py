def left(task, m, ready):
    """Count a finished job only once the robot is clear of all the parts."""
    if not ready:
        return 0
    for a, b, _ in task.sim.contacts():
        if m.geom("table").id in (a, b):
            continue
        robot_a = m.body(m.geom_bodyid[a]).name.startswith("r_")
        robot_b = m.body(m.geom_bodyid[b]).name.startswith("r_")
        if robot_a != robot_b:
            return 0
    return 1
