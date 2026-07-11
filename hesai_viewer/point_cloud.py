from dataclasses import dataclass

import numpy as np


@dataclass
class PointCloud:
    points: np.ndarray
