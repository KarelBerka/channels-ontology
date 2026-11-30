# ChannelsDB Ontology (`CDBO`)

Formální **OWL 2 DL** ontologie pro popis **biomakromolekulárních prázdných prostorů** — zejména **kanálů (`channel`)**, **tunelů (`tunnel`)**, **pórů (`pore`)**, **dutin (`cavity`)** a **kapes (`pocket`)** — navržená pro **ChannelsDB 2.0 / 3.0**, **MOLE**, **CAVER**, **TmAlphaFold-MOLE**, **AQUA-DUCT**, **TransportTools**, **CaverDockKB** a interoperabilitu v rámci ELIXIR / PDBe-KB / FAIR Linked Data.

## Struktura adresáře `ontology/`

| Soubor | Účel |
| :--- | :--- |
| [`cdbo.ttl`](cdbo.ttl) | Hlavní autoritativní OWL 2 DL ontologie v Turtle (BFO/RO/IAO/GO/ChEBI/PATO/UO zarovnání, dvojjazyčné EN/CS labely a definice, disjunktnosti, OWL definované třídy) |
| [`vocabularies/cdbo-families.ttl`](vocabularies/cdbo-families.ttl) | Modulární rodinové nomenklatury (`CDBO_0001100`–`0001504`): CYP Cojocaru (`1`, `2a`–`2g`, `2ac`, `3`–`5`, `S`, `W`), HLD (`p1`–`p3`), iontové kanály & AQP, MFS/SLC & ABC transportéry, globiny & COX |
| [`cdbo-context.jsonld`](cdbo-context.jsonld) | JSON-LD `@context` pro přímé sémantické anotování ChannelsDB 3.0 API a `.cdb3` RO-Crate balíčků |
| [`SPEC.md`](SPEC.md) | Podrobná specifikace modelu, topologických definic, ortogonálních modulů a mapování na externí OBO ontologie |
| [`shapes/cdbo-shapes.shacl.ttl`](shapes/cdbo-shapes.shacl.ttl) | Spustitelná SHACL validační pravidla (fyzikální rozsahy, topologická disjunktnost tunel vs. pór, ≥ 2 ústí u póru, validace UniProt ID) |
| [`mappings/channelsdb_mapping.yaml`](mappings/channelsdb_mapping.yaml) | Strojově čitelný crosswalk z ChannelsDB 2.0, ChannelsDB 3.0, `tmalphafold_mole`, TCDB a `tunnel_nomenclature` na CDBO IRI |
| [`examples/golden_examples.ttl`](examples/golden_examples.ttl) | Referenční RDF znalostní graf pokrývající 9 archetypálních systémů (CYP3A4, LinB MD + AQUA-DUCT + TransportTools, KcsA 4x pór, AQP1 TmAlphaFold pór, OR7A10 laterální membránový tunel, tryptofansyntáza, ribozomální tunel & GroEL rozpustný pór, GLUT1 MFS rocker-switch, ABCB1/P-gp pór + laterální portál) |
| [`queries/competency_questions.sparql`](queries/competency_questions.sparql) | 10 spustitelných SPARQL kompetenčních dotazů (`CQ1`–`CQ10`) ověřujících biologické, rodinové a databázové scénáře |
| [`scripts/validate_ontology.py`](scripts/validate_ontology.py) | Automatizovaná validační sada (syntaxe, audit OBO ID a EN/CS labelů, křížová kontrola IRI, pozitivní i negativní SHACL testy, SPARQL dotazy, JSON-LD round-trip, volitelný export `cdbo.owl`, `cdbo-families.owl`, `cdbo-full.owl`) |
| [`scripts/build_viewer.py`](scripts/build_viewer.py) | Generátor samostatného offline interaktivního HTML/SVG prohlížeče ontologie (vzor IDSM / MolMeDB) |
| [`viewer/index.html`](viewer/index.html) | Interaktivní RDF/OWL prohlížeč (`Schema Graph`, `Instance RDF Graph`, `SPARQL Explorer`, strom tříd, rodinové slovníky, CS/EN) |

## Interaktivní prohlížeč & Rychlé ověření

```bash
# Otevření interaktivního RDF/OWL prohlížeče přímo v prohlížeči (file:///.../ontology/viewer/index.html)
# nebo přes lokální HTTP server (ideální i pro GitHub Pages):
python -m http.server 8080 -d ontology/viewer

# Přegenerování prohlížeče po úpravě ontologie či příkladů:
python ontology/scripts/build_viewer.py

# Spuštění kompletní validace (OWL audit, IRI integrita, SHACL +/-, SPARQL CQ1-CQ10, JSON-LD)
python ontology/scripts/validate_ontology.py

# Validace + export RDF/XML pro Protégé / ROBOT / OLS
python ontology/scripts/validate_ontology.py --export-owl
```

## Základní pojmové rozlišení

- **Kanál (`CDBO:0000010`)** — zastřešující pojem pro protáhlou prázdnou transportní cestu v biomakromolekule (zahrnuje tunely i póry; jde o nehmotný prostor `BFO:0000029`, nikoli o samotný proteinový komplex).
- **Tunel (`CDBO:0000011`)** — kanál propojující vnitřní oblast/dutinu (aktivní místo, kofaktor) s vnějším povrchem (vodná fáze nebo membrána), případně dvě oddělená vnitřní aktivní místa (substrate channeling).
- **Pór (`CDBO:0000030`)** — kanál procházející zcela skrz biomakromolekulu mezi dvěma vnějšími povrchy (≥ 2 vnější ústí; transmembránové póry i rozpustné prstencové póry).
- **Dutina (`CDBO:0000002`)** a **Kapsa / Štěrbina (`CDBO:0000007` / `CDBO:0000008`)** — sousední třídy prázdných prostorů odlišené nulovým počtem ústí nebo absencí protáhlého uzavřeného kanálu.
