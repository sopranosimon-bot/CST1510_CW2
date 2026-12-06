class Earthquake:
    def __init__(
        self, time, place, mag, mag_type, depth_km, significance, tsunami
    ):
        self.time = time
        self.place = place
        self.mag = mag
        self.mag_type = mag_type
        self.depth_km = depth_km
        self.significance = significance
        self.tsunami = tsunami

    def summary(self):
        return f"Magnitude {self.mag} earthquake at {self.place}"

    def meets_magnitude(self, minimum):
        return self.mag >= minimum

    def to_dict(self):
        """Return a new dictionary containing the seven earthquake fields."""
        return {
            "time": self.time,
            "place": self.place,
            "mag": self.mag,
            "mag_type": self.mag_type,
            "depth_km": self.depth_km,
            "significance": self.significance,
            "tsunami": self.tsunami,
        }


if __name__ == "__main__":
    quake = Earthquake(
        time="2026-01-01 12:00:00",
        place="Practice location",
        mag=4.2,
        mag_type="mw",
        depth_km=10.0,
        significance=100,
        tsunami=0,
    )
    print(quake.summary())
    print("At least 4.0:", quake.meets_magnitude(4.0))
    print("At least 4.2:", quake.meets_magnitude(4.2))
    print("At least 5.0:", quake.meets_magnitude(5.0))
