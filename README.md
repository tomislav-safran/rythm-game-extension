# Rhythm Overlay

A Chrome extension that turns YouTube videos into a three-lane rhythm game. Hit the falling notes with **A**, **S**, and **D**.

It works and is still a work in progress. I haven't gotten around to deploying it, but you can install it manually and run it locally.

![Rhythm Overlay showing three lanes of falling notes over a YouTube video](docs/gameplay-preview.png)

## Run locally

You'll need Chrome 116+ and Docker. Clone this repo and run these commands from its root.

```sh
docker build -f compact/Dockerfile -t rhythm-backend:compact .
docker run --rm -p 127.0.0.1:8080:8080 rhythm-backend:compact
```

1. Open `chrome://extensions`, turn on **Developer mode**, and click **Load unpacked**.
2. Select the `extension` folder from this repo.
3. Open a YouTube video, click the **Rhythm Overlay** toolbar icon, choose a difficulty, and click **Play**.

See the [extension guide](extension/README.md) for more controls and the [Song focus notes](docs/song-focus.md) for the beatmap experiments.
