"""Lädt die MediaPipe-Posen-Modelle beim Bauen des Images herunter."""
import os
import urllib.request

URL = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
       "pose_landmarker_{v}/float16/latest/pose_landmarker_{v}.task")
target = os.environ["BIKEFIT_MODELS_DIR"]
os.makedirs(target, exist_ok=True)
for variant in ("lite", "full", "heavy"):
    path = os.path.join(target, f"pose_landmarker_{variant}.task")
    urllib.request.urlretrieve(URL.format(v=variant), path)
    print(f"{variant}: {os.path.getsize(path) // 1024} KB")
