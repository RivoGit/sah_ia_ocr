// Mode clair par défaut sur tous les navigateurs, quel que soit le thème de l'appareil. Le mode sombre
// n'est appliqué que si l'utilisateur l'a choisi avec le bouton (fichier séparé : compatible CSP stricte).
try {
  // Ancienne clé : elle était remplie d'office avec le thème de l'appareil, sans choix de l'utilisateur.
  localStorage.removeItem("sahia-theme");
  if (localStorage.getItem("sahia-theme-choice") === "dark") document.documentElement.classList.add("dark");
} catch (e) {}
