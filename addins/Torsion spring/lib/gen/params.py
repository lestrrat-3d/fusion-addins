"""Gallery torsion spring inputs and derived dimensions, in millimetres and degrees."""

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Params:
    wire_diameter: float = 1.0
    outer_diameter: float = 10.0
    body_turns: int = 6
    lower_leg_length: float = 28.0
    upper_leg_length: float = 28.0
    leg_angle_degrees: float = 150.0
    left_hand: bool = True

    def validate(self):
        for name in ("wire_diameter", "outer_diameter", "lower_leg_length", "upper_leg_length", "leg_angle_degrees"):
            value = getattr(self, name)
            if not math.isfinite(value):
                raise ValueError(f"{name} must be finite; got {value}")
        if not 0.01 <= self.wire_diameter <= 3:
            raise ValueError(f"wire_diameter {self.wire_diameter} must be in [0.01, 3] mm")
        if self.outer_diameter > 100:
            raise ValueError(f"outer_diameter {self.outer_diameter} exceeds 100 mm")
        if not 4 * self.wire_diameter <= self.outer_diameter <= math.nextafter(120 * self.wire_diameter, math.inf):
            raise ValueError(f"outer_diameter {self.outer_diameter} and wire_diameter {self.wire_diameter} give "
                             f"ratio {self.outer_diameter / self.wire_diameter}, outside [4, 120]")
        if isinstance(self.body_turns, bool) or not isinstance(self.body_turns, int) or not 1 <= self.body_turns <= 10:
            raise ValueError(f"body_turns {self.body_turns} must be a whole number in [1, 10]")
        for name in ("lower_leg_length", "upper_leg_length"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} {getattr(self, name)} must be positive")
        if not 0 <= self.leg_angle_degrees <= 180:
            raise ValueError(f"leg_angle_degrees {self.leg_angle_degrees} must be in [0, 180]")
        if not isinstance(self.left_hand, bool):
            raise ValueError("left_hand must be boolean")
        if not math.isfinite(self.pitch) or self.pitch <= 0:
            raise ValueError("derived pitch must be finite and positive")

    @property
    def radius(self):
        return (self.outer_diameter - self.wire_diameter) / 2

    @property
    def pitch(self):
        ratio = 1 / math.sqrt(1 - (math.asin(self.wire_diameter / (2 * self.radius)) / math.pi) ** 2)
        return self.wire_diameter * (math.floor(ratio * 1000) + 1) / 1000

    @property
    def turns(self):
        return self.body_turns + (180 - self.leg_angle_degrees) / 360
