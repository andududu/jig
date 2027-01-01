"""python -m engine.props.fork_ycb_030.make /path/to/030_fork/google_16k/textured.obj"""
from pathlib import Path
import sys

from .._cutlery import build

if __name__ == "__main__":
    build(Path(__file__).parent, sys.argv[1],
          rotation=[[-0.999999621401955, -2e-15, 0.000870170066249],
                    [7.5242740522e-05, -0.99625454128586, 0.086468973081903],
                    [0.0008669108801910001, 0.086469005818905, 0.996254164105835]],
          offset=[-0.004066415526, -22.440129252689, -4.673125569348])
