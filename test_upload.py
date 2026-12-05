import httpx
import os

base_url = "http://127.0.0.1:8000/api"
p = "data/library/resources/images/1.png"
with open(p, "rb") as f:
    files = [("files", (os.path.basename(p), f))]
    resp = httpx.post(f"{base_url}/upload/clips", files=files)
    print(resp.json())
