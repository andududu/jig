"""Information to keep when taking simulated runs out of Jig."""
import json

from . import objects, props

BASIS = ("Readings and checks are measured in simulation. Settings are inputs, not measurements "
         "of the robot. Object sources describe the listed values. Variations and overrides are "
         "test inputs. Treat unsourced physical properties as assumptions. Causes are inferred.")
SUMMARY = ("made_with", "products", "own", "unused_settings", "unused_cameras")


def sources(config):
    """Snapshot the input reference once. Never reconstruct it from today's library on download."""
    name = config.get("object")
    if not name:
        return {}
    key = objects.find(name)
    match = objects.thing(key) if key else next((t for t in objects.saved() if t["name"].lower() == name.lower()), None)
    if not match or match.get("scan") != config.get("scan"):
        return {}
    return {"object_sources": match["fields"]}


def dimensions(config):
    """Part.__init__ uses zero to mean the same as the width."""
    s = config.get("settings", {})
    if "shape" not in s or "size" not in s:
        return {}
    width = s["size"]
    return dict(width_mm=width, depth_mm=width if s["shape"] else s.get("depth") or width,
                height_mm=s.get("height") or width)


def products(run):
    """The real products a run was made with: whose they are, where to look them up, and the licence and credit that have to go along."""
    known = [n for n in run.get("products") or [] if (props.HERE / n / "product.toml").exists()]
    return [{k: v for k, v in props.card(n).items() if k in ("name", "thing", "maker", "product", "part_number", "page", "built", "licence", "credit")} for n in known]


def describe(run):
    """Keep the original keys."""
    c = run["config"]
    out = dict(run, simulated=True, simulator=c.get("sim", "mujoco"), basis=BASIS)
    if size := dimensions(c):
        out["dimensions"] = size
    if real := products(run):
        out["real_products"] = real
    return out


def readings(run, table):
    """Append to the original table. Preserve even the two height_mm columns for positional readers."""
    config = run["config"]
    made = run.get("made_with", {})
    sim = config.get("sim", "mujoco")
    header, *rows = table
    first_reading = len(header) - len(run["columns"])
    aliases = {("setting_" if i < first_reading else "measured_") + h: i
               for i, h in enumerate(header) if header.count(h) > 1}

    def packed(value):
        return json.dumps(value, separators=(",", ":"), ensure_ascii=False) if value is not None else ""

    extra = dict(simulated=True, jig_version=made.get("jig", "not recorded"),
                 simulator_version=made.get(sim, "not recorded"), object_name=config.get("object"),
                 scan=config.get("scan"), sensors=",".join(config.get("sensors", [])),
                 cause=run.get("cause"), reason=run.get("why"), config_json=packed(config),
                 rules_json=packed(run.get("own")), checks_json=packed(run.get("checks")),
                 object_sources_json=packed(run.get("object_sources")), basis=BASIS)
    extra.update({"part_" + k: v for k, v in dimensions(config).items()})
    extra["real_products_json"] = packed(products(run) or None)      # the last column, so that nobody's script finds another one in its place
    # Keep filtering columns on every line. The longer record is constant for the file.
    later = ["" if k.endswith("_json") or k == "basis" else v for k, v in extra.items()]
    return [[*header, *aliases, *extra], *[
        [*row, *(row[i] for i in aliases.values()), *(later if n else extra.values())]
        for n, row in enumerate(rows)
    ]]
