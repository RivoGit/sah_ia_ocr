// Thème clair / sombre appliqué avant l'affichage (fichier séparé : aucun script inline, compatible CSP stricte)
try {
  var t = localStorage.getItem("sahia-theme");
  if (t === "dark" || (!t && matchMedia("(prefers-color-scheme: dark)").matches))
    document.documentElement.classList.add("dark");
} catch (e) {}
