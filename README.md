# grafik – Velmora

Grafik für das Open-World-Spiel in Velmora (Unreal Engine 5, Elden-Ring-Look).
Stil, Zustände und Prompts stehen in der [Architektur-Bibel](https://claude.ai/artifact/5PaAYu54LwV6hZ6kiimDW5).

![Übersicht der Häuser](Haeuser/_Uebersicht_Haeuser.png)

## Häuser (`Haeuser/`)

25 Gebäude als GLB mit 4K-PBR-Texturen, erzeugt mit Meshy. Sehr detailliert (0,6 bis 7,9 Mio. Dreiecke), darum in Unreal beim Import **Nanite** aktivieren.

| Volk | Häuser |
| --- | --- |
| Menschen | Bürgerhaus, Gildenhaus, Taverne, Kaldrion-Steinhaus, Rabenmark-Fischerhütte, Rotsand-Lehmhaus, Veyrath-Kaufmannshaus |
| Zwerge | Schmiede, Felsenwohnung, Ratshalle |
| Elfen | Baumhaus, Plattformhaus, Mondsteinpavillon |
| Dunkelelfen | Tiefenturm, Höhlenwohnung, Nebelversteck |
| Tiermenschen | Froschmenschen-Pfahlbau, Hyänen-Lagerhütte, Hasen-Hügelhaus, Wolfs-Langhaus, Katzen-Turmhaus, Echsen-Steinhaus |
| Dämonen | Wachturm, Kaserne, Kommandantenhaus |

## Texturen (`Texturen/`)

15 nahtlose Kacheltexturen in je 4 Zuständen: Intakt, Verfallen, Blutmond, Erstarrt (1024 px).
Pro Set: BaseColor, Normal (DirectX), ORM (AO/Roughness/Metallic), Height (16 bit), bei Blutmond zusätzlich Emissive.

- `velmora_unreal_import.py` – importiert alles nach Unreal und baut das Master-Material mit Blutmond-Regler
  (Unreal: Python Editor Script Plugin aktivieren, dann Tools > Execute Python Script)
- `velmora_textures.py` – Generator, erzeugt die Texturen neu (`python3 velmora_textures.py AUSGABE 2048` für 2K)

## Hinweis zum Herunterladen

Die GLB-Dateien liegen in Git LFS. Zum Klonen vorher `git lfs install` ausführen.
