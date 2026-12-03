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

## Dungeon-Innenleben (`Dungeon/`)

Alles für das Innere der Dungeons, abgeleitet aus dem Dungeon-Kapitel der Weltbibel.

![Gangansichten](Dungeon/_Gangansichten.png)

| Ordner | Inhalt |
| --- | --- |
| `Texturen/` | 10 Flächen mit je 6–8 kombinierbaren Varianten: Dungeonwand, Höhlenwand, Bodenplatten, Erdboden, Decke (je Physisch + Blut), Dornwand, Fleischwand, Erinnerung Holz/Marmor, Völlerei-Schlund. `_Vergleich_*.png` zeigt gemischt gegen wiederholt. |
| `Modelle/Baukasten/` | Gang gerade, Kurve, Kreuzung, Sackgasse, Raum 8×8, Bossarena (4-m-Raster, Materialplätze Wand/Boden/Decke) |
| `Modelle/…` | 33 Meshy-Modelle: Grundbaukasten, Physisch, Dorn, Blut, Erinnerung, Fallen, Rast, Ende, Beute |
| `Effekte/` | Flipbooks: Fackelfeuer, Bodennebel, Staub, Giftgas, Sporen, Erinnerungsfetzen, Fliegen, Wassertropfen, Kern zerspringt, Eingang schließt sich |
| `Decals/` | Blutlachen, Blutspritzer, Kratzspuren, Spinnweben, Rätselsymbole, Inschriften, Strichliste des Fristhalters, Schutzrune, Dorn-Warnmarkierung |
| `Bildschirm/` | Overlays: Erschöpfung, Störenfried-Bruch, Erinnerungsschleier |
| `Farbstimmung/` | LUTs je Dungeon-Typ für das Post Process Volume |
| `Werkzeuge/` | Generatoren, um weitere Varianten zu erzeugen |

**Varianten mischen:** Alle Varianten einer Fläche teilen sich den Randstreifen. Man kann sie beliebig neben- und übereinander legen, ohne Naht. Ruhige Varianten (ohne Löcher oder Adern) zwischen auffälligen sorgen dafür, dass kein Muster entsteht.

**Import:** `Dungeon/velmora_dungeon_import.py` in Unreal ausführen (Tools > Execute Python Script). Es legt Materialien, Instanzen je Variante und Zustand, Effekt- und Decal-Materialien an.

**Regler (im Spiel per Blueprint einstellbar):**

| Material | Regler | Wirkung |
| --- | --- | --- |
| `M_Dungeon_Blutmond` (Instanzen `MI_…_Dynamisch`) | BlutmondStaerke 0–1 | Physischer Dungeon kippt stufenlos zum Blut-Dungeon |
| `M_Erinnerung_Epochen` | Epoche 0–2, Flackern 0–1 | Wand wechselt zwischen Stein, Holz und Marmor, auf Wunsch flackernd |
| `M_Erinnerung_Epochen` | Blutbad 0–1 | Aktive Erinnerungsschleife: Szene füllt sich nach und nach mit Blut |
| `M_Portal_Fristring` (Decal) | Frist 1–0 | Mana-Ring am Portal zeigt die Restzeit bis zum Ausbruch, Cyan → Bernstein → Rot |
| `MI_FX_Blutmond_Lichtstrahl` + `SM_Lichtstrahl` | – | Roter Lichtstrahl durch einen Deckenriss, z. B. durch die Kuppelöffnung der Bossarena |

![Regler](Dungeon/_Vorschau_Regler.png)

**Monsterkerne in Rangfarben:** `SM_Monsterkern` ist bewusst blassgrau, damit man ihn per Material einfärben kann (Vorschlag: D grau, C grün, B blau, A violett, S gold, SS blutrot).

## Monster (`Monster/`)

21 Monster aus dem Bestiarium, mit Schwerpunkt auf Rang D bis B. Alle Zweibeiner haben ein Knochengerüst und Bewegungen. Der Graswolf ist ein Vierbeiner und deshalb ein Modell ohne Gerüst, weil Meshys automatisches Gerüst nur Zweibeiner kann.

![Monster](Monster/_Uebersicht_Monster.png)

| Rang | Monster |
| --- | --- |
| D | Goblin, Kobold, Skelettkrieger, Moderleiche, Rotkappe, Graswolf |
| C | Hobgoblin, Ghul, Echsenkrieger, Gnoll, Skelettritter, Dornranken-Wächter |
| B | Oger, Troll, Minotaurus, Dämonensoldat, Grauer Ritter |
| A | Lich, Todesritter, Blutfürst, Dornentitan |

Pro Monster: `SK_<Name>.fbx` (Figur mit Gerüst, ca. 60.000 Dreiecke, Rang A ca. 90.000) und Bewegungen `A_<Name>_…fbx`: immer Idle, Gehen, Rennen, Treffer, Tod, dazu je nach Monster Angriff, Schwerthieb, Zauber, Schrei, Schlurfen, Sprungangriff oder Bodenschlag.

**Import:** `Monster/velmora_monster_import.py` in Unreal ausführen. Es legt pro Monster Skelett-Mesh, Skelett und alle Animationen auf diesem Skelett an.

**Waffen:** Die Monster stehen für das Gerüst in A-Haltung und halten darum keine Waffen in der Hand. Waffen kommen als eigene Modelle an einen Hand-Sockel im Skelett.

## Hinweis zum Herunterladen

Die GLB-Dateien liegen in Git LFS. Zum Klonen vorher `git lfs install` ausführen.
