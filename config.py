"""Central configuration for the IGN pool-detection pipeline."""

# --- APIs (official French open-data services only) ---
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
IGN_WMTS_URL = "https://data.geopf.fr/wmts"
BAN_REVERSE_URL = "https://api-adresse.data.gouv.fr/reverse/"

# Nominatim usage policy requires an identifying User-Agent.
USER_AGENT = "ign-pool-detector/1.0 (GIS research pipeline)"

# --- IGN WMTS layer parameters ---
IGN_LAYER = "ORTHOIMAGERY.ORTHOPHOTOS"
IGN_STYLE = "normal"
IGN_TILEMATRIXSET = "PM"  # PseudoMercator / WebMercator (EPSG:3857)
IGN_FORMAT = "image/jpeg"

# --- Grid ---
ZOOM = 19          # ~30 cm/px at French latitudes
TILE_SIZE = 256    # pixels per WMTS tile edge

# --- Rate limiting (be polite, avoid IP bans) ---
TILE_DOWNLOAD_DELAY = 0.2   # seconds between tile downloads, per worker
DOWNLOAD_WORKERS = 6        # concurrent download threads (aggregate rate
                            # bounded by workers/delay ≈ 20-30 req/s)
BAN_REQUEST_DELAY = 0.2     # seconds between reverse-geocoding calls
NOMINATIM_DELAY = 1.0       # Nominatim policy: max 1 req/s
HTTP_TIMEOUT = 30
MAX_RETRIES = 3

# Detections closer than this are considered the same pool (a pool on a
# tile boundary is detected in both tiles).
DEDUP_RADIUS_M = 15

# --- Detection ---
MODEL_PATH = "models/best.pt"   # custom fine-tuned YOLOv8 pool model
# 0.45 keeps the high-precision detections while dropping the noisy tail;
# validated on Sainte-Hélène where 0.7 discarded ~60% of real pools.
CONFIDENCE_THRESHOLD = 0.45
POOL_CLASS_NAMES = {"pool", "swimming-pool", "swimming_pool", "piscine"}

# --- Output ---
TILES_DIR = "output/tiles"
ANNOTATED_DIR = "output/annotated"
CSV_PATH = "output/detections.csv"
HTML_PATH = "output/report.html"
MAP_PATH = "output/map.html"
