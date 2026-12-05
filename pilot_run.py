import httpx
import time
import sys
import os

base_url = "http://127.0.0.1:8000/api"

audio_path = "data/library/resources/music/DILRUBA DILNASHEEN - Dilfek - Rito Riba Siddhant Kaushal Arjun & Zahabiya Anshul Garg.mp3"
with open(audio_path, "rb") as f:
    files = [("file", (os.path.basename(audio_path), f))]
    resp = httpx.post(f"{base_url}/upload/audio", files=files, timeout=60.0)
    audio_data = resp.json()
    audio_hash = audio_data.get("beat_map", {}).get("audio_hash")

clip_hashes = []
files_to_upload = [
    "data/library/resources/images/1.png",
    "data/library/resources/images/2.png",
    "data/library/resources/images/3.png",
    "data/library/resources/videos/202608051220 (1).mp4",
    "data/library/resources/videos/202608051220 (11).mp4",
    "data/library/resources/videos/202608051220 (12).mp4",
    "data/library/resources/videos/202608051220 (15).mp4",
    "data/library/resources/videos/202608051220 (16).mp4",
]

for p in files_to_upload:
    with open(p, "rb") as f:
        files = [("files", (os.path.basename(p), f))]
        resp = httpx.post(f"{base_url}/upload/clips", files=files, timeout=120.0)
        res_json = resp.json()
        if "items" in res_json:
            for c in res_json["items"]:
                clip_hashes.append(c["manifest"]["clip_hash"])

payload = {
    "clip_hashes": list(set(clip_hashes)),
    "audio_hash": audio_hash,
    "vibe": "Fast Beat-Drop Montage", 
    "target_duration": 15
}
print("Generating EDL...")
resp = httpx.post(f"{base_url}/generate-edl", json=payload, timeout=300.0)
edl_data = resp.json()
edl_id = edl_data.get("edl_id")
print("EDL Generated ID:", edl_id)
if not edl_id:
    print("Failed to generate EDL:", edl_data)
    sys.exit(1)

print("Starting render...")
resp = httpx.post(f"{base_url}/render", json=edl_data, timeout=60.0)
job_data = resp.json()
job_id = job_data.get("job_id")
print("Render Job ID:", job_id)

while True:
    st_resp = httpx.get(f"{base_url}/jobs/{job_id}").json()
    status = st_resp.get("status")
    print("Job status:", status, st_resp.get("progress", 0))
    if status in ["completed", "failed"]:
        print("Final job data:", st_resp)
        break
    time.sleep(3)
