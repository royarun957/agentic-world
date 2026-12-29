# Render app gateway

This Caddy service gives apps in this repo paths on a single public Render hostname.
It forwards `/twin/` and its subpaths to the existing Twin web service. Gemini,
Pushover, and LangSmith settings stay on the Twin service.

## Deploy

1. In Render, create a **Web Service** from this repository. Set **Root Directory**
   to `gateway`, **Runtime** to **Docker**, and **Health Check Path** to `/healthz`.
   Leave the Docker command at its default.
2. Add `TWIN_UPSTREAM` to the gateway's environment. Set it to the existing
   **Twin service URL**, for example `https://your-twin.onrender.com` with no
   path. Do not use the gateway URL here.
3. Deploy the gateway. In the **Twin service's** environment, set
   `GRADIO_ROOT_PATH` to the gateway's actual public URL plus `/twin`, for
   example `https://your-apps.onrender.com/twin`, then **Save and deploy**.
   The full URL keeps Gradio's assets and chat requests on the public gateway.
4. Open `/twin/` on the gateway URL and send a chat message to confirm that the
   page and the queued reply both work. Share the gateway URL for Twin.

`/healthz` checks the gateway without calling Twin. To roll back, remove
`GRADIO_ROOT_PATH` from Twin and redeploy it to use its original URL again.

## Add another app

Deploy it as a separate Render service with the appropriate root directory. Add
its upstream URL and another `handle_path` block to `Caddyfile`, and configure
that app to generate links and requests under its public path. No code change
to Twin is needed.
