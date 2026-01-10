from math import radians, sin, cos, sqrt, atan2
from typing import Tuple
from app.core.config import settings

class LocationService:
    @staticmethod
    def calculate_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """
        Calculate distance between two coordinates using Haversine formula.
        Returns distance in meters.
        """
        R = 6371000  # Earth radius in meters
        
        lat1_rad = radians(lat1)
        lat2_rad = radians(lat2)
        delta_lat = radians(lat2 - lat1)
        delta_lon = radians(lon2 - lon1)
        
        a = sin(delta_lat / 2) ** 2 + \
            cos(lat1_rad) * cos(lat2_rad) * sin(delta_lon / 2) ** 2
        c = 2 * atan2(sqrt(a), sqrt(1 - a))
        
        distance = R * c
        return distance
    
    @staticmethod
    def is_within_radius(
        user_lat: float,
        user_lon: float,
        office_lat: float = settings.DEFAULT_OFFICE_LAT,
        office_lon: float = settings.DEFAULT_OFFICE_LON,
        radius: float = settings.ALLOWED_RADIUS_METERS
    ) -> Tuple[bool, float]:
        """
        Check if user is within allowed radius.
        Returns: (is_valid, distance)
        """
        distance = LocationService.calculate_distance(
            user_lat, user_lon, office_lat, office_lon
        )
        is_valid = distance <= radius
        return is_valid, distance
    
    @staticmethod
    def is_within_range(
        user_lat: float,
        user_lon: float,
        office_lat: float,
        office_lon: float,
        radius: float
    ) -> bool:
        """Simple check if user is within range."""
        distance = LocationService.calculate_distance(
            user_lat, user_lon, office_lat, office_lon
        )
        return distance <= radius

location_service = LocationService()

