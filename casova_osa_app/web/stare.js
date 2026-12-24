/* Jen pro velmi starou webovou komponentu, která zbytek kódu neumí spustit. Proto postaru. */
(function () {
  if (typeof String.prototype.replaceAll === "function") return;
  var android = /Android/.test(navigator.userAgent), d = document.createElement("div");
  d.setAttribute("style", "position:fixed;inset:0;top:0;left:0;right:0;bottom:0;z-index:9999;background:#0d1014;color:#e8ebf0;padding:30vh 28px 0;font:17px sans-serif;text-align:center");
  d.appendChild(document.createTextNode(android ? "Časová osa potřebuje novější webovou komponentu. V Obchodě Play aktualizujte „Android System WebView“ a „Chrome“ a pak aplikaci spusťte znovu." : "Časová osa potřebuje novější Qt WebEngine. Aktualizujte systém."));
  document.body.appendChild(d);
})();
