"""Fetch Tesollo's DG-5F-M right hand from its own repository and fit it for Jig (engine/get_models.py)."""
from urllib.request import urlopen
import xml.etree.ElementTree as ET

REV = "2ce9aca00945af09bb1ad038f3f509824167119e"
BASE = f"https://raw.githubusercontent.com/tesollodelto/tesollo_model/{REV}/"
RATED = "0.4"  # N m, DG-5F-M hardware manual v2.0 p.12


def prepare(root, robot):
    world = root.find("worldbody")
    # The maker fixes these three shapes to the world. Give them their URDF
    # inertias so they move with the wrist. Coordinates here are flange relative.
    palm = ET.Element("body", name="palm")
    for name, geom in zip(("link_mount", "link_base", "link_palm"), world.findall("geom"), strict=True):
        inertial = robot.find(f"link[@name='{name}']/inertial")
        inertia = inertial.find("inertia")
        target = palm if name == "link_palm" else ET.SubElement(palm, "body", name=name)
        offset = float(geom.get("pos", "0 0 0").split()[2])
        x, y, z = map(float, inertial.find("origin").get("xyz").split())
        ET.SubElement(target, "inertial", pos=f"{x} {y} {z+offset}", mass=inertial.find("mass").get("value"),
                      fullinertia=" ".join(inertia.get(k) for k in "ixx iyy izz ixy ixz iyz".split()))
        world.remove(geom)
        target.append(geom)
    for body in list(world):
        world.remove(body)
        palm.append(body)
    world.append(palm)
    contact = ET.SubElement(root, "contact")
    # The palm's convex hull fills the recesses where the knuckles are seated.
    for finger in range(1, 6):
        ET.SubElement(contact, "exclude", body1="palm", body2=f"link_{finger}_2")
    for geom in world.iter("geom"):
        name = geom.get("mesh")
        color = "0.19 0.22 0.25" if name in ("link_mount", "link_base") else "0.88 0.90 0.91"
        if name.endswith("_tip"):
            color = "0.35 0.40 0.43"
        geom.set("rgba", color + " 1")
    drives = ET.SubElement(root, "actuator")
    for body in world.iter("body"):
        joint = body.find("joint")
        if joint is None:
            continue
        name = joint.get("name")
        if name.endswith("_4"):
            body.set("name", body.get("name") + "_distal")
        limit = robot.find(f"joint[@name='{name}']/limit")
        for bound, coord in zip(("lower", "upper"), joint.get("range").split()):
            if abs(float(limit.get(bound)) - float(coord)) > 1e-5:
                raise ValueError(f"Different URDF and XML limits for {name}")
        # Limit the net motor torque, including the velocity feedback.
        cap = f"-{RATED} {RATED}"
        joint.attrib.update(actuatorfrcrange=cap, armature="0.00015")
        ET.SubElement(drives, "position", name=name, joint=name, kp="5", kv="0.065",
                      ctrlrange=joint.get("range"), forcerange=cap)
    ET.indent(root)
    return ET.tostring(root, encoding="unicode")


def install(folder):
    def get(remote, local):
        path = folder / local
        path.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(BASE + remote, timeout=60) as reply:
            path.write_bytes(reply.read())
        return path

    get("LICENSE", "LICENSE")
    (folder / "SOURCE").write_text(f"Tesollo DG-5F-M right hand, BSD-3-Clause, see LICENSE\n{BASE}dg5f/\n"
                                   "hand.xml adapted for Jig by engine/get_tesollo.py\n")
    root = ET.parse(get("dg5f/dg5f_right.xml", "dg5f_right.xml")).getroot()
    robot = ET.parse(get("dg5f/dg5f_right.urdf", "right.urdf")).getroot()
    xml = prepare(root, robot)
    for mesh in root.find("asset").iter("mesh"):
        rel = "meshes/" + mesh.get("file")
        get("dg5f/" + rel, rel)
    (folder / "hand.xml").write_text(xml)

