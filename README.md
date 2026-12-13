# ChannelsDB Ontology (`CDBO`)

Formální **OWL 2 DL** ontologie pro popis **biomakromolekulárních prázdných prostorů** — zejména **kanálů (`channel`)**, **tunelů (`tunnel`)**, **pórů (`pore`)**, **dutin (`cavity`)** a **kapes (`pocket`)** — navržená pro **ChannelsDB 2.0 / 3.0**, **MOLE**, **CAVER**, **TmAlphaFold-MOLE**, **AQUA-DUCT**, **TransportTools**, **CaverDockKB** a interoperabilitu v rámci ELIXIR / PDBe-KB / FAIR Linked Data.

## Struktura repozitáře

| Soubor | Účel |
| :--- | :--- |
| [`cdbo.ttl`](cdbo.ttl) | Hlavní autoritativní OWL 2 DL ontologie v Turtle (BFO/RO/IAO/GO/ChEBI/PATO/UO zarovnání, dvojjazyčné EN/CS labely a definice, disjunktnosti, OWL definované třídy, zóny, role a metriky ligandů z Atlasu ligandů v tunelech) |
| [`vocabularies/cdbo-families.ttl`](vocabularies/cdbo-families.ttl) | Modulární rodinové nomenklatury (`CDBO_0001100`–`0001504`): CYP Cojocaru (`1`, `2a`–`2g`, `2ac`, `3`–`5`, `S`, `W`), HLD (`p1`–`p3`), iontové kanály & AQP, MFS/SLC & ABC transportéry, globiny & COX |
| [`cdbo-context.jsonld`](cdbo-context.jsonld) | JSON-LD `@context` pro přímé sémantické anotování ChannelsDB 3.0 API, `.cdb3` RO-Crate balíčků a Atlasu ligandů v tunelech |
| [`SPEC.md`](SPEC.md) | Podrobná specifikace modelu, topologických definic, ortogonálních modulů, mapování na externí OBO ontologie a integrace Atlasu ligandů v tunelech |
| [`shapes/cdbo-shapes.shacl.ttl`](shapes/cdbo-shapes.shacl.ttl) | Spustitelná SHACL validační pravidla (fyzikální rozsahy, topologická disjunktnost tunel vs. pór, ≥ 2 ústí u póru, validace UniProt ID, obsazenost a zóny ligandů v tunelech) |
| [`mappings/channelsdb_mapping.yaml`](mappings/channelsdb_mapping.yaml) | Strojově čitelný crosswalk z ChannelsDB 2.0, ChannelsDB 3.0, `tmalphafold_mole`, TCDB, `tunnel_nomenclature` a Atlasu ligandů v tunelech (`ligand_tunnel_db`) na CDBO IRI |
| [`mappings/cdbo_bio_crosswalk.sssom.tsv`](mappings/cdbo_bio_crosswalk.sssom.tsv) | Standardizovaný SSSOM crosswalk na biologické ontologie (GO, ChEBI, PATO, SO, CHEMINF, EDAM, UO, BFO/RO/IAO) s kontrolou proti záměně prázdných prostorů za celé proteinové komplexy |
| [`examples/golden_examples.ttl`](examples/golden_examples.ttl) | Referenční RDF znalostní graf pokrývající 14 archetypálních a databázových systémů (CYP3A4, LinB MD + AQUA-DUCT + TransportTools, KcsA, AQP1, OR7A10, TrpS, ribozom, GroEL, GLUT1, ABCB1/P-gp a 4 experimentální systémy z Atlasu ligandů v tunelech: `2V0M` Ketokonazol, `2J0D` Erythromycin A, `3NXU` Ritonavir/DMSO, `2Z71` Penicilin V) |
| [`queries/competency_questions.sparql`](queries/competency_questions.sparql) | 14 spustitelných SPARQL kompetenčních dotazů (`CQ1`–`CQ14`) ověřujících biologické, rodinové, ligand-in-tunnel a anti-conflation scénáře |
| [`scripts/validate_ontology.py`](scripts/validate_ontology.py) | Automatizovaná validační sada (syntaxe, audit OBO ID a EN/CS labelů, křížová kontrola IRI, anti-conflation audit & SSSOM kontrola, pozitivní i negativní SHACL testy, SPARQL dotazy, JSON-LD round-trip, volitelný export `cdbo.owl`, `cdbo-families.owl`, `cdbo-full.owl`) |
| [`scripts/build_viewer.py`](scripts/build_viewer.py) | Generátor samostatného offline interaktivního HTML/SVG prohlížeče ontologie (vzor IDSM / MolMeDB) |
| [`viewer/index.html`](viewer/index.html) | Interaktivní RDF/OWL prohlížeč (`Schema Graph`, `Instance RDF Graph`, `SPARQL Explorer`, strom tříd, rodinové slovníky, CS/EN) |

## Interaktivní prohlížeč & Rychlé ověření

- **GitHub Pages (živý interaktivní prohlížeč):** [https://karelberka.github.io/channels-ontology/](https://karelberka.github.io/channels-ontology/) (přímý vstup: [`viewer/`](https://karelberka.github.io/channels-ontology/viewer/))
- **Přímé strojové soubory přes HTTPS:** [`cdbo.ttl`](https://karelberka.github.io/channels-ontology/cdbo.ttl), [`cdbo-full.owl`](https://karelberka.github.io/channels-ontology/cdbo-full.owl), [`cdbo-context.jsonld`](https://karelberka.github.io/channels-ontology/cdbo-context.jsonld), [`mappings/cdbo_bio_crosswalk.sssom.tsv`](https://karelberka.github.io/channels-ontology/mappings/cdbo_bio_crosswalk.sssom.tsv)

```bash
# Otevření interaktivního RDF/OWL prohlížeče přímo v prohlížeči (file:///.../viewer/index.html)
# nebo přes lokální HTTP server (ideální i pro GitHub Pages):
python -m http.server 8080 -d viewer

# Přegenerování prohlížeče po úpravě ontologie či příkladů:
python scripts/build_viewer.py

# Spuštění kompletní validace (OWL audit, IRI integrita, anti-conflation & SSSOM, SHACL +/-, SPARQL CQ1-CQ14, JSON-LD)
python scripts/validate_ontology.py

# Validace + export RDF/XML pro Protégé / ROBOT / OLS
python scripts/validate_ontology.py --export-owl
```

## Základní pojmové rozlišení

- **Kanál (`CDBO:0000010`)** — zastřešující pojem pro protáhlou prázdnou transportní cestu v biomakromolekule (zahrnuje tunely i póry; jde o nehmotný prostor `BFO:0000029`, nikoli o samotný proteinový komplex).
- **Tunel (`CDBO:0000011`)** — kanál propojující vnitřní oblast/dutinu (aktivní místo, kofaktor) s vnějším povrchem (vodná fáze nebo membrána), případně dvě oddělená vnitřní aktivní místa (substrate channeling).
- **Pór (`CDBO:0000030`)** — kanál procházející zcela skrz biomakromolekulu mezi dvěma vnějšími povrchy (≥ 2 vnější ústí; transmembránové póry i rozpustné prstencové póry).
- **Dutina (`CDBO:0000002`)** a **Kapsa / Štěrbina (`CDBO:0000007` / `CDBO:0000008`)** — sousední třídy prázdných prostorů odlišené nulovým počtem ústí nebo absencí protáhlého uzavřeného kanálu.
