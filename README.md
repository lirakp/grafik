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

## Dungeon-Portale (`Portale/`)

Realistische 3D-Version des Pixel-Portals aus dem Repository `aniamtion`, in drei Dungeon-Arten:

| Portal | Farbe | Rahmen |
| --- | --- | --- |
| Physischer Dungeon | Kaltes Cyan | Verwitterter Granit mit Runensteinen |
| Dorn-Dungeon | Giftgrün | Stein, von schwarzen Dornenranken überwuchert |
| Blut-Dungeon | Blutrot, zähflüssiger Wirbel | Roter Stein, Blutadern, Schädel am Sockel |

![Portale](Portale/_Uebersicht_Portale.png)

- `Rahmen/` – Steinrahmen als GLB (Nanite beim Import aktivieren)
- `Wirbel/` – Wirbel als nahtlos loopendes Flipbook (8 × 8 Bilder à 256 px, mit Transparenz), dazu Vorschau-GIFs
- `velmora_portale_import.py` – importiert alles, baut das Material `M_Portal_Wirbel` mit den Reglern
  Oeffnung (0 = zu, 1 = offen), Durchgang (Aufleuchten), Tempo, Leuchtstaerke und stellt die drei Portale
  zum Ansehen ins offene Level
- `portal_wirbel.py` – Generator für die Wirbel (Farben und Wirbelform anpassbar)

**Öffnen und Schließen im Spiel** (wie `oeffnen`, `offen`, `durchgang`, `schliessen` im Pixel-Original):
eine Timeline im Blueprint, die den Regler `Oeffnung` in 0,7 s von 0 auf 1 fährt (Schließen rückwärts),
und beim Betreten `Durchgang` kurz auf 1 und zurück.

## Hinweis zum Herunterladen

Die GLB-Dateien liegen in Git LFS. Zum Klonen vorher `git lfs install` ausführen.
