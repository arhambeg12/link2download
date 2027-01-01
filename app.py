from flask import Flask, Response, render_template, request, send_file
import yt_dlp
import os
import uuid
import threading
import time

app = Flask(__name__)
DOWNLOAD_DIR = "downloads"
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# Quality options the website is allowed to ask for.
VIDEO_QUALITIES = {"best", "1080", "720", "480", "360"}
AUDIO_QUALITIES = {"128", "192", "320"}


def ffmpeg_path():
    """Return the ffmpeg bundled with imageio-ffmpeg, if it is installed."""
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def cleanup(path):
    time.sleep(300)
    try:
        os.remove(path)
    except Exception:
        pass


@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/robots.txt")
def robots():
    return Response(
        "User-agent: *\nAllow: /\n",
        mimetype="text/plain",
    )


@app.route("/sitemap.xml")
def sitemap():
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<url><loc>https://link2download-9gwv.onrender.com/</loc></url>"
        "</urlset>"
    )
    return Response(xml, mimetype="application/xml")


@app.route("/download", methods=["POST"])
def download():
    url = request.form.get("url", "").strip()
    fmt = request.form.get("format", "mp4")
    quality = request.form.get("quality", "best")

    if not url or not url.startswith(("http://", "https://")):
        return render_template("index.html", error="Please paste a valid link.")

    if fmt not in ("mp4", "mp3"):
        fmt = "mp4"

    file_id = str(uuid.uuid4())
    out_template = os.path.join(DOWNLOAD_DIR, file_id + ".%(ext)s")

    ydl_opts = {
        "outtmpl": out_template,
        "quiet": True,
        "noplaylist": True,
    }
    ffmpeg = ffmpeg_path()
    if ffmpeg:
        ydl_opts["ffmpeg_location"] = ffmpeg

    # YouTube cookies (Render Secret File). Sirf tab lagegi jab file mojood ho.
    for cookie_path in ("/etc/secrets/cookies.txt", "cookies.txt"):
        if os.path.exists(cookie_path):
            ydl_opts["cookiefile"] = cookie_path
            break

    if fmt == "mp3":
        if quality not in AUDIO_QUALITIES:
            quality = "192"
        ydl_opts["format"] = "bestaudio/best"
        ydl_opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": quality,
        }]
        ext = "mp3"
    else:
        if quality not in VIDEO_QUALITIES:
            quality = "best"
        if quality == "best":
            ydl_opts["format"] = ("bv*[vcodec^=avc1][ext=mp4]+ba[acodec^=mp4a]/"
                "b[vcodec^=avc1][ext=mp4]/bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b[ext=mp4]/b")
        else:
            ydl_opts["format"] = (
                "bv*[height<=" + quality + "][vcodec^=avc1][ext=mp4]+ba[acodec^=mp4a]/"
                "b[height<=" + quality + "][vcodec^=avc1][ext=mp4]/"
                "bv*[height<=" + quality + "][ext=mp4]+ba[ext=m4a]/"
                "bv*[height<=" + quality + "]+ba/"
                "b[height<=" + quality + "][ext=mp4]/"
                "b[height<=" + quality + "]/b"
            )
        ydl_opts["merge_output_format"] = "mp4"
        # Har video ko aam MP4 (H.264 + AAC) mein badal do,
        # taake iPhone, Android aur laptop sab par chale.
        ydl_opts["postprocessors"] = [{
            "key": "FFmpegVideoConvertor",
            "preferedformat": "mp4",
        }]
        ydl_opts["postprocessor_args"] = {
            "videoconvertor": [
                "-c:v", "libx264",
                "-preset", "veryfast",
                "-crf", "23",
                "-c:a", "aac",
                "-b:a", "128k",
                "-movflags", "+faststart",
            ]
        }
        ext = "mp4"

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            title = info.get("title", "download")

        file_path = os.path.join(DOWNLOAD_DIR, file_id + "." + ext)

        if not os.path.exists(file_path):
            for f in os.listdir(DOWNLOAD_DIR):
                if f.startswith(file_id):
                    file_path = os.path.join(DOWNLOAD_DIR, f)
                    ext = f.rsplit(".", 1)[-1]
                    break

        if not os.path.exists(file_path):
            return render_template(
                "index.html",
                error="Download failed. This link may not be supported.",
            )

        safe_title = "".join(
            c for c in title if c.isalnum() or c in " -_"
        ).strip()[:60] or "download"
        download_name = safe_title + "." + ext

        threading.Thread(target=cleanup, args=(file_path,), daemon=True).start()

        return send_file(file_path, as_attachment=True, download_name=download_name)

    except Exception as e:
        print("ERROR:", e)
        return render_template(
            "index.html",
            error="Could not download from this link. It may be private, unsupported, or blocked.",
        )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
