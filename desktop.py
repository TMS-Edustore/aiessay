import threading
import webview
from aiessay import app

def start_flask():
    app.run(port=5000, debug=False, use_reloader=False)

if __name__ == "__main__":
    t = threading.Thread(target=start_flask)
    t.daemon = True
    t.start()

    webview.create_window(
        "LETS Mark",
        "http://127.0.0.1:5000",
        width=1000,
        height=700,
        resizable=True
    )

    webview.start()