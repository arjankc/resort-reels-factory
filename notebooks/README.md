# Notebooks

## `colab_ollama_tunnel.ipynb`

Runs Ollama on a free Google Colab **T4** GPU and exposes it with a Cloudflare quick tunnel for Resort Reels Factory.

1. Open the notebook in [Google Colab](https://colab.research.google.com/).
2. Runtime → Change runtime type → **T4 GPU**.
3. Run all cells; leave the tunnel cell running.
4. Copy `https://….trycloudflare.com` into your PC `.env` as `OLLAMA_BASE_URL`.
5. Set `AI_PROVIDER=ollama`, restart the API, switch provider in the UI.
