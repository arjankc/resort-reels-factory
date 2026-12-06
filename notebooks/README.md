# Notebooks

## `colab_ollama_tunnel.ipynb`

Runs Ollama on a free Google Colab **T4** GPU and exposes it with a Cloudflare quick tunnel for Resort Reels Factory.

1. Open the notebook in [Google Colab](https://colab.research.google.com/).
2. Runtime → Change runtime type → **T4 GPU**.
3. Run all cells; leave the tunnel + monitor cells running.
4. Pull every pass model you configured in `.env` (`OLLAMA_VISION_MODEL`, `OLLAMA_TEXT_MODEL`). Disk can hold several; the Studio loads **one at a time** and unloads between analyze and EDL passes.
5. Copy `https://….trycloudflare.com` into your PC `.env` as `OLLAMA_BASE_URL`.
6. Set `AI_PROVIDER=ollama`, restart the API, switch provider in the UI.
