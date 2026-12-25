"""Jeden skutečný dotaz na Wikipedii a OpenStreetMap. Není součástí běžných zkoušek, výpadek cizí služby nic neshodí."""
import os
import sys
import tempfile
from pathlib import Path

os.environ["CASOVA_OSA_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from casova_osa_app import server  # noqa: E402

c = server.Core()
print("Wikipedie:", c.do_wiki({"key": "L", "la": 48.8018, "lo": 16.8053}))
for u in list(server.OVERPASS):
    server.OVERPASS[:] = [u]
    try:
        n = c.do_near({"la": 49.1951, "lo": 16.6083})
        print("Overpass:", u, len(n), n[:2])
    except Exception as e:  # noqa: BLE001
        print("Overpass:", u, repr(e), repr(e.__cause__))
print("OpenStreetMap:", c.do_address({"key": "L", "la": 48.8018, "lo": 16.8053}))
