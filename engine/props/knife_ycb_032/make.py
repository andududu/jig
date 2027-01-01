"""python -m engine.props.knife_ycb_032.make /path/to/032_knife/google_16k/textured.obj"""
from pathlib import Path
import sys

from .._cutlery import build

if __name__ == "__main__":
    build(Path(__file__).parent, sys.argv[1],
          rotation=[[-0.9989969881984311, -1e-15, -0.044777422552749004],
                    [-0.007180045786884, -0.987060270293696, 0.16018885651076598],
                    [-0.044198014807972, 0.160349689141356, 0.986070237193734]],
          offset=[15.041394305649, -30.663387931045, -0.587519516491])
