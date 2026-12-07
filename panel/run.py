# panel/run.py
# Lanzador del panel local para GEMINITRADINGBOT (puerto 8001)

import os
import threading
import webbrowser
import uvicorn

if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    url = "http://127.0.0.1:8001"
    print(f"Iniciando GEMINITRADINGBOT en {url}...")
    threading.Timer(2.0, lambda: webbrowser.open(url)).start()
    uvicorn.run("backend:app", host="127.0.0.1", port=8001, reload=False)
