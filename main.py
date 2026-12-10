# main.py — в корне проекта, рядом с папкой app/
from app.app import app

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)