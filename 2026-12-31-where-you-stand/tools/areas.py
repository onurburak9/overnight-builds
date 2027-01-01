"""The areas. Centres are the middle of a 5 km playing square (WGS84/NAD83 degrees)."""
AREAS = [
 # id, name, lat, lon, quad names used for water
 ("reyes",   "Point Reyes",        38.030, -122.845),
 ("diablo",  "Mount Diablo",       37.880, -121.915),
 ("ohlone",  "Ohlone Wilderness",  37.515, -121.735),
 ("coe",     "Henry Coe",          37.190, -121.520),
 ("ventana", "Ventana Wilderness", 36.300, -121.710),
 ("pinnacles","Pinnacles",         36.480, -121.190),
 ("desolation","Desolation Wilderness", 38.870, -120.130),
 ("tuolumne","Tuolumne Meadows",   37.850, -119.400),
 ("emigrant","Carson-Iceberg",     38.500, -119.760),
 ("lassen",  "Lassen Peak",        40.480, -121.480),
 ("trinity", "Trinity Alps",       41.000, -123.030),
 ("ansel",   "Thousand Island Lake", 37.722, -119.180),
]
SEA = {"reyes"}  # areas with open sea in the square
