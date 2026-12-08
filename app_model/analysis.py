"""Filtering and statistics for a collection of Earthquake objects."""

from statistics import median


class EarthquakeAnalysis:
    def __init__(self, earthquakes):
        # Copy the collection, while keeping the supplied Earthquake objects.
        self.earthquakes = list(earthquakes)

    def filter_magnitude(self, minimum):
        """Return a new analysis, including events exactly at the minimum."""
        return EarthquakeAnalysis([
            quake for quake in self.earthquakes if quake.meets_magnitude(minimum)
        ])

    def to_records(self):
        """Export each event's seven fields in the collection's current order."""
        return [quake.to_dict() for quake in self.earthquakes]

    def statistics(self):
        """Return count, maximum magnitude and median depth; None means absent."""
        if not self.earthquakes:
            return {"count": 0, "max_magnitude": None, "median_depth_km": None}
        return {
            "count": len(self.earthquakes),
            "max_magnitude": max(quake.mag for quake in self.earthquakes),
            "median_depth_km": median(quake.depth_km for quake in self.earthquakes),
        }
