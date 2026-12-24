"""Okno aplikace (PyQt6 + Qt WebEngine)."""
import os
import sys
import threading
import webbrowser

from . import config, server


def local_thumb(path, size):
    from PyQt6.QtCore import QBuffer, QIODevice, QSize, Qt
    from PyQt6.QtGui import QImageReader
    r = QImageReader(path)
    r.setAutoTransform(True)
    s = r.size()
    if s.isValid() and max(s.width(), s.height()) > size:
        r.setScaledSize(s.scaled(QSize(size, size), Qt.AspectRatioMode.KeepAspectRatio))
    im = r.read()
    if im.isNull():
        return None
    b = QBuffer()
    b.open(QIODevice.OpenModeFlag.WriteOnly)
    im.save(b, "JPG", 84)
    return bytes(b.data())


def main():
    from PyQt6.QtCore import QObject, Qt, QTimer, QUrl, pyqtSignal
    from PyQt6.QtGui import QColor, QIcon, QPalette
    from PyQt6.QtNetwork import QLocalServer, QLocalSocket
    from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    from PyQt6.QtWidgets import QApplication, QFileDialog, QMainWindow

    selftest = "--selftest" in sys.argv
    app = QApplication([sys.argv[0]])
    app.setApplicationName(config.SLUG)
    app.setApplicationDisplayName(config.APP)
    app.setDesktopFileName(config.SLUG)
    icon = QIcon(str(server.WEB / "icon.svg"))
    app.setWindowIcon(icon)

    # druhé spuštění jen zvedne už otevřené okno
    name = f"{config.SLUG}-{os.getuid() if hasattr(os, 'getuid') else os.environ.get('USERNAME', '')}"
    single = QLocalServer()
    if not selftest:
        s = QLocalSocket()
        s.connectToServer(name)
        if s.waitForConnected(300):
            return 0
        QLocalServer.removeServer(name)
        single.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        single.listen(name)

    class Bridge(QObject):
        """Dialogy a prohlížeč se musí otevírat v hlavním vlákně."""
        run = pyqtSignal(object)

        def __init__(self):
            super().__init__()
            self.run.connect(self.go)

        def go(self, f):
            f()

        def ask(self, fn):
            out, ev = [], threading.Event()

            def job():
                try:
                    out.append(fn())
                finally:
                    ev.set()
            self.run.emit(job)
            ev.wait()
            return out[0] if out else None

    bridge, win = Bridge(), QMainWindow()

    def pick(kind, name=""):
        def fn():
            if kind == "files":
                return QFileDialog.getOpenFileNames(win, "Vyberte export polohy", "", "Historie polohy (*.json *.gpx *.db);;Všechny soubory (*)")[0]
            if kind == "folder":
                return QFileDialog.getExistingDirectory(win, "Vyberte složku s fotkami")
            return QFileDialog.getSaveFileName(win, "Uložit", os.path.join(os.path.expanduser("~"), name))[0]
        return bridge.ask(fn)

    core = server.Core(lambda u: bridge.run.emit(lambda: webbrowser.open(u)), pick, local_thumb)
    srv = server.serve(core)
    base = f"http://127.0.0.1:{srv.server_port}/"

    class Page(QWebEnginePage):
        def acceptNavigationRequest(self, url, kind, main_frame):
            return url.toString().startswith(base)

        def javaScriptConsoleMessage(self, level, msg, line, src):
            if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel or selftest:
                print(f"[okno] {msg} ({src.rsplit('/', 1)[-1]}:{line})", file=sys.stderr)

    profile = QWebEngineProfile(config.SLUG, app)
    profile.setPersistentStoragePath(str(config.CACHE / "web"))
    profile.setCachePath(str(config.CACHE / "mapa"))        # dlaždice mapy zůstávají v mezipaměti
    profile.setHttpCacheMaximumSize(300 * 1024 * 1024)
    profile.setHttpUserAgent(profile.httpUserAgent() + " " + config.UA)
    page, view = Page(profile, app), QWebEngineView()
    bg = QColor("#0d1014" if config.load()["theme"] == "dark" else "#f3f5f8")
    page.setBackgroundColor(bg)
    view.setPage(page)
    view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
    pal = win.palette()
    pal.setColor(QPalette.ColorRole.Window, bg)
    win.setPalette(pal)
    win.setWindowTitle(config.APP)
    win.setWindowIcon(icon)
    win.setCentralWidget(view)
    win.setMinimumSize(900, 600)
    win.resize(1280, 820)

    def raise_win():
        win.setWindowState(win.windowState() & ~Qt.WindowState.WindowMinimized)
        win.show()
        win.raise_()
        win.activateWindow()
    single.newConnection.connect(raise_win)
    view.setUrl(QUrl(base + "#" + core.key))
    if selftest:
        def done(ok):
            def check(r):
                print("selftest:", "OK" if ok and r else "CHYBA", r)
                app.exit(0 if ok and r else 1)
            QTimer.singleShot(2500, lambda: page.runJavaScript("window.READY||''", check))
        view.loadFinished.connect(done)
        QTimer.singleShot(60000, lambda: app.exit(2))
    win.show()
    core.autosync(5)
    r = app.exec()
    core.cancel.set()
    from PyQt6 import sip
    sip.delete(view)                     # okno a stránka musí zaniknout dřív než profil
    sip.delete(page)
    return r
