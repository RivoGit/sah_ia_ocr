# Vidéo promotionnelle SAH-IA OCR

Livrables :

- `SAH-IA_OCR_promo.mp4` : 1920×1080, 25 i/s, environ 2 min, fond clair, voix off et musique, sans sous-titres.

## Fichiers

| Fichier | Rôle |
|---|---|
| `script.json` | Texte de la voix off scène par scène, voix, débit et hauteur |
| `make_voice.py` | Génère la voix off (`audio/*.mp3`) et les repères mot à mot (`audio/*.json`) avec edge-tts |
| `promo.html` | Les 9 scènes animées, aux couleurs et avec le logo Sahaza Group |
| `render.py` | Rend les images avec Chrome, mixe la voix et la musique, et assemble le MP4 avec ffmpeg |
| `assets/` | Logos officiels Sahaza Group |

Les animations sont calées sur les mots prononcés. Par exemple, `data-at="@Excel"` fait apparaître le bouton Excel quand la voix dit « Excel ».
Si tu modifies le texte, les animations suivent donc automatiquement.

## Régénérer

Prérequis : Python avec `playwright` et `edge-tts`, Google Chrome et ffmpeg.

```powershell
cd "D:\IA\OCR\SAH-IA OCR\marketing\video"
python make_voice.py                  # après modification de script.json
python render.py --stills 10,40,100   # images de contrôle dans out/
python render.py                      # vidéo complète (5 à 10 minutes)
```

- **Voix** : `fr-FR-YvesNeural`, débit +9 %, hauteur −8 Hz, réglables dans `script.json`. Le texte est écrit pour la prononciation : « Sa-IA » pour SAH-IA, « jizone » pour JSON. La synthèse passe par le service en ligne de Microsoft (edge-tts).
- **Musique** : nappe et pulsation générées par `render.py`, donc sans droits à gérer. Elle baisse automatiquement sous la voix.
