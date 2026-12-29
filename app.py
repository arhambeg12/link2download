from flask import Flask, render_template, request, send_file, after_this_request
import yt_dlp
import imageio_ffmpeg
import os
import uuid

app = Flask(__name__)
DOWNLOAD_FOLDER = "downloads"
os.makedirs(DOWNLOAD_FOLDER, exist_ok=True)


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/download", methods=["POST"])
def download():
    url = request.form.get("url", "").strip()
    format_type = request.form.get("format", "mp4")

    if not url or not url.startswith(("http://", "https://")):
        return render_template(
            "index.html",
            error="Please paste a valid link starting with http:// or https://",
        )

    unique_id = str(uuid.uuid4())[:8]
    output_template = os.path.join(DOWNLOAD_FOLDER, f"{unique_id}_%(title).60s.%(ext)s")

    ydl_opts = {
        "outtmpl": output_template,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "ffmpeg_location": imageio_ffmpeg.get_ffmpeg_exe(),
    }

    if format_type == "mp3":
        ydl_opts.update({
            "format": "ba/b",
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }],
        })
    else:
        ydl_opts.update({
            "format": "bv*+ba/b",
            "merge_output_format": "mp4",
        })

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filename = ydl.prepare_filename(info)
            if format_type == "mp3":
                filename = os.path.splitext(filename)[0] + ".mp3"
            else:
                filename = os.path.splitext(filename)[0] + ".mp4"

        if not os.path.exists(filename):
            return render_template(
                "index.html",
                error="Could not process the file. Please try another link or format.",
            )

        @after_this_request
        def remove_file(response):
            try:
                os.remove(filename)
            except OSError:
                pass
            return response

        return send_file(filename, as_attachment=True)

    except yt_dlp.utils.DownloadError:
        return render_template(
            "index.html",
            error="Unable to download this video. The link may be private, deleted, or temporarily restricted.",
        )
    except Exception:
        return render_template(
            "index.html",
            error="Something went wrong while processing your request. Please try again.",
        )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
