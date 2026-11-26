import os
import webbrowser
import threading
from app import create_app

# Silence TensorFlow noise
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

app = create_app()

def open_browser():
    # Wait 1.5 seconds for Flask to fully start before opening the browser
    webbrowser.open_new("http://127.0.0.1:5000")

if __name__ == "__main__":
    # Start the browser in a separate thread so it doesn't block the server
    if not os.environ.get("WERKZEUG_RUN_MAIN"):
        threading.Timer(1.5, open_browser).start()
        
    app.run(host="0.0.0.0", port=5000, debug=True)