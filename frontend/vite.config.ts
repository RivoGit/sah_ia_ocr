import { fileURLToPath, URL } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import type { Plugin } from "vite";

/** Politique de sécurité du contenu (CSP) : scripts uniquement depuis le site, pas de script inline.
 *  Reprise à l'identique dans security-headers.conf (en-têtes HTTP du serveur web en production). */
const CSP =
  "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'";

/** En production (build) : CSP ajoutée en balise meta (frame-ancestors n'y est pas pris en compte : voir l'en-tête HTTP). */
function cspMeta(): Plugin {
  return {
    name: "sahia-csp",
    apply: "build",
    transformIndexHtml: (html) =>
      html.replace("<head>", `<head>\n    <meta http-equiv="Content-Security-Policy" content="${CSP.replace(/; frame-ancestors 'none'/, "")}" />`),
  };
}

// En-têtes de sécurité du serveur de développement et de « vite preview »
const SECURITY_HEADERS = {
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "strict-origin-when-cross-origin",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
};

export default defineConfig({
  plugins: [react(), cspMeta()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  server: {
    port: 5173,
    host: "localhost", // serveur de développement jamais exposé sur le réseau
    headers: SECURITY_HEADERS,
    proxy: {
      "/api": { target: "http://localhost:8000", changeOrigin: true },
    },
  },
  preview: {
    headers: { ...SECURITY_HEADERS, "Content-Security-Policy": CSP },
  },
});
