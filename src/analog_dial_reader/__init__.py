"""Analog dial reader: read an analog pressure gauge from a V4L2 camera.

Classical computer-vision pipeline: detect the needle, measure its angle, and
map that angle to the gauge's value range.
"""

__version__ = "0.2.0"
