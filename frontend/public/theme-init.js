// Page paint hone se pehle theme lagao, taake light/dark ka flash na aaye.
// Alag file is liye hai ke nginx ka CSP (script-src 'self') inline script nahi chalne deta.
(function () {
  var theme = "light";
  try {
    var saved = localStorage.getItem("aiw-theme");
    theme = saved === "dark" || saved === "light" ? saved : matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  } catch (e) {}
  document.documentElement.dataset.theme = theme;
})();
