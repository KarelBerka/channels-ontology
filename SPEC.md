# ChannelsDB Ontology (CDBO) — Formální specifikace a návrh modelu

> **Verze:** `0.2.0-draft` (větev `ontology`)  
> **Namespace IRI:** `https://w3id.org/channelsdb/ontology/` (prefix `cdbo:`, OBO CURIE `CDBO:XXXXXXX`)  
> **Jazyk:** OWL 2 DL (Turtle [`cdbo.ttl`](cdbo.ttl), JSON-LD [`cdbo-context.jsonld`](cdbo-context.jsonld)) + SHACL ([`shapes/cdbo-shapes.shacl.ttl`](shapes/cdbo-shapes.shacl.ttl))  
> **Zarovnání (Upper/Domain Ontologies):** BFO, RO, IAO, GO, ChEBI, PATO, UO (všechna externí IRI ověřena proti EMBL-EBI OLS v4)

---

## 1. Motivace: Proč potřebuje ChannelsDB formální ontologii?

Při vyhledávání přes EMBL-EBI Ontology Lookup Service (250+ biomedicínských ontologií) dnes **neexistuje žádná OBO Foundry / OWL ontologie** systematicky popisující prázdné prostory biomakromolekul (*tunnels*, *pores*, *channels*, *cavities*, *pockets*) odděleně od samotných proteinových komplexů. Současný ekosystém trpí třemi nejednoznačnostmi:

1. **Záměna nehmotné cesty a hmotného proteinu:** Elektrofyziologie a Gene Ontology (`GO:0034702` *monoatomic ion channel complex*) označují slovem *channel* hmotný proteinový komplex, zatímco strukturní bioinformatika (ChannelsDB, MOLE, CAVER) jím označuje **prázdný prostor (void pathway)** uvnitř proteinu.
2. **Nekonzistentní používání pojmů *channel*, *tunnel* a *pore*:** V literatuře se pojmy často překrývají. V tradici ChannelsDB / MOLE (Pravda et al., *BMC Bioinformatics* 2014; *NAR* 2018; Špačková et al., *NAR* 2024) je **kanál (`channel`)** zastřešující nadřazený pojem zahrnující **tunely (`tunnel`)** i **póry (`pore`)**.
3. **Směšování ortogonálních os v plochých klíčích:** Např. v ChannelsDB 2.0 klíč `CofactorTunnels_MOLE` nebo `AlphaFillTunnels_Caver` spojuje do jediného řetězce typ prázdného prostoru, strategii startovacího bodu, detekční algoritmus i zdroj struktury.

**CDBO** tyto problémy řeší formální **BFO-zarovnanou** architekturou, která čistě odděluje:
- **Nehmotné prostorové oblasti (`BFO:0000029` *site*)**: dutiny, kapsy, štěrbiny, kanály, tunely, póry a jejich anatomické části (počátek, ústí, bottleneck, vestibul, selektivitní filtr, brána).
- **Hmotné makromolekulární entity (`BFO:0000040` *material entity*)**: hostitelské struktury (PDB, AlphaFold, TmAlphaFold, MD soubory) a stěny kanálu.
- **Role a vlastnosti (`BFO:0000023` *role*, `BFO:0000019` *quality*)**: role lemujících/bottleneck/gating/bariérových reziduí, oligomerní stechiometrie (`1x`, `4x`, `Hetero-2x`), konformační stavy (otevřený, přiškrcený smyčkou, uzavřený/okludovaný).
- **Procesy (`BFO:0000015` *process*, `GO:0006810` *transport*)**: influx, egres, obousměrný transport, permeace, substrate channeling, vrátkování a výpočetní detekční algoritmy.
- **Informační artefakty (`IAO:0000030` *information content entity*)**: kanonické identity tunelů (`tunnel_nomenclature`), výpočetní záznamy (statický tunel, MD klastr, AQUA-DUCT klastr, TransportTools superklastr, PLM predikce), energetické události (CaverDockKB) a balíčky `.cdb3`.

---

## 2. Topologické vymezení: Dutina vs. Kapsa vs. Kanál vs. Tunel vs. Pór

| Třída CDBO | OBO ID | BFO nadtřída | Počet vnějších ústí | Topologická charakteristika | Příklady |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Internal Cavity** (*vnitřní dutina*) | `CDBO:0000002` | `BFO:0000029` | **0** | Zcela uzavřený vnitřní prostor při daném poloměru sondy | Zanořené aktivní místo (hem v CYP), sbalovací dutina, reakční komora |
| **Pocket** (*kapsa*) | `CDBO:0000007` | `BFO:0000029` | **1** (široké) | Konkávní povrchová prohlubeň bez protáhlého uzavřeného krčku | Ortosterická/alosterická vazebná kapsa |
| **Cleft / Groove** (*štěrbina / žlábek*) | `CDBO:0000008` | `BFO:0000029` | podél délky | Mělká rýha otevřená po celé délce na povrchu | DNA/peptid-vazebný žlábek |
| **Biomacromolecular Channel** (*kanál*) | `CDBO:0000010` | `BFO:0000029` | **≥ 0** (protáhlá osa) | **Zastřešující pojem**: radiálně ohraničená protáhlá transportní cesta s osou, profilem poloměrů a bottleneckem | Nadřazená třída pro všechny tunely, póry a složené systémy |
| **Tunnel** (*tunel*) | `CDBO:0000011` | `CDBO:0000010` | **1** (nebo **0** mezi 2 dutinami) | Propojuje **vnitřní oblast/dutinu ↔ vnější povrch** (rozpouštědlo nebo membrána) NEBO **dvě vnitřní aktivní místa** | CYP3A4 `2a`/`S`, LinB `p1`, OR7A10 laterální tunel, tryptofansyntáza (indol), ribozomální výstupní tunel |
| **Pore** (*pór*) | `CDBO:0000030` | `CDBO:0000010` | **≥ 2** | Prochází **zcela skrz** makromolekulu mezi dvěma oddělenými vnějšími povrchy | Transmembránové póry (KcsA, AQP1, OmpF, SLC/MFS, SecYEG) i rozpustné prstencové póry (GroEL, proteazom) |
| **Composite Channel System** (*složený kanálový systém*) | `CDBO:0000040` | `CDBO:0000010` | **≥ 2** (větvící se) | Propojená síť ≥ 2 kanálů (tunelů a/nebo pórů) sdílejících vnitřní křižovatku či dutinu | Síť tunelů CYP3A4, iontový pór + laterální fenestrace Nav/Cav |

> **Formální disjunktnost v OWL 2 DL:**  
> `InternalCavity`, `SurfaceDepression` a `BiomacromolecularChannel` jsou vzájemně disjunktní (`owl:AllDisjointClasses`).  
> Stejně tak `Tunnel`, `Pore` a `CompositeChannelSystem` jsou vzájemně disjunktní — konkrétní cesta nemůže být současně jednoduchým tunelem i jednoduchým pórem (ověřováno jak OWL axiomem, tak SHACL pravidly `TunnelShape` / `PoreShape`). Větvené struktury spojující pór s laterálními tunely se modelují jako `CompositeChannelSystem` obsahující jednotlivé části přes `BFO:0000051` (`has part`).

---

## 3. Hierarchie tříd CDBO (Přehled 8 modulů)

```mermaid
flowchart TD
    SITE["BFO:0000029 site"] --> VOID["CDBO:0000001 Biomacromolecular Void Space"]
    VOID --> CAV["CDBO:0000002 Internal Cavity"]
    VOID --> DEP["CDBO:0000006 Surface Depression\n(Pocket, Cleft)"]
    VOID --> CH["CDBO:0000010 Biomacromolecular Channel\n(Zastřešující pojem)"]

    CH --> TUN["CDBO:0000011 Tunnel"]
    CH --> PORE["CDBO:0000030 Pore"]
    CH --> SYS["CDBO:0000040 Composite Channel System"]

    TUN --> ENZ["CDBO:0000012 Enzyme Access Tunnel\n(Substrate, Product, Solvent, Gas, Proton)"]
    TUN --> IAS["CDBO:0000018 Inter-Active-Site Tunnel"]
    TUN --> RIBO["CDBO:0000019 Ribosomal Exit Tunnel"]
    TUN --> MEMT["CDBO:0000020 Membrane-Oriented Tunnel\n(Membrane-Core, Interface, Lateral Fenestration)"]
    TUN --> AQT["CDBO:0000024 Aqueous-Facing Tunnel\n(Extracellular, Intracellular)"]

    PORE --> TMP["CDBO:0000031 Transmembrane Pore\n(Ion, Water/Solute, Porin, Transporter, Translocon, Toxin)"]
    PORE --> SOLP["CDBO:0000038 Soluble Non-Membrane Pore\n(GroEL, Proteasome, Capsid)"]

    SITE --> PART["CDBO:0000100 Channel Anatomical Part\n(Origin, Mouth, Bottleneck, Vestibule,\nSelectivity Filter, Gate, Layer, Centerline)"]
    SITE --> ZONE["CDBO:0000300 Membrane Environment Zone\n(Extracellular, Intracellular, Core, Interface)"]
```

---

## 4. Ortogonální osy a OWL 2 DL definované třídy

Namísto kombinatorické exploze podtříd (např. *OpenMonomericMembraneCoreCaverMDSubstrateTunnel*) používá CDBO **ortogonální relace** a **automaticky klasifikovatelné OWL definované třídy (`owl:equivalentClass`)**:

- `MembraneCoreTunnel ≡ Tunnel ⊓ ∃opensToZone.MembraneHydrocarbonCoreZone` (`CDBO:0000021`)
- `MembraneInterfaceTunnel ≡ Tunnel ⊓ ∃opensToZone.MembraneInterfaceZone` (`CDBO:0000022`)
- `ExtracellularFacingTunnel ≡ Tunnel ⊓ ∃opensToZone.ExtracellularAqueousZone` (`CDBO:0000025`)
- `IntracellularFacingTunnel ≡ Tunnel ⊓ ∃opensToZone.IntracellularAqueousZone` (`CDBO:0000026`)

### 8 ortogonálních modulů a rezervované rozsahy ID

| Modul | Rozsah ID | Obsah |
| :--- | :--- | :--- |
| **1. Void Spaces** | `CDBO_0000001`–`0000049` | Dutiny, kapsy, štěrbiny, kanály, tunely, póry, složené systémy |
| **2. Anatomical Parts** | `CDBO_0000100`–`0000119` | Počátek, ústí (inlet/outlet), bottleneck, vestibul, selektivitní filtr, brána, vrstva, osa, křižovatka a 5 axiálních zón obsazení ligandem (`active_site_origin`, `spanning`, `bottleneck`, `mid_tunnel`, `tunnel_mouth`) |
| **3. Material & Roles** | `CDBO_0000200`–`0000229` | Hostitelská struktura, stěna, kontakty reziduí (UniProt + author), 8 rolí reziduí (včetně kontaktů s ligandem v tunelu), 5 podjednotkových stechiometrií (`1x`, `4x`, `Hetero-2x`) |
| **4. Membrane Context** | `CDBO_0000300`–`0000319` | Zóny membrány (TMDET/CCTOP), sekundární architektura pórů ($\alpha$-svazek, $\beta$-barel, re-entrantní smyčky) |
| **5. Gating & Validation** | `CDBO_0000400`–`0000419` | Konformační stavy (open, tight/loop-pinched, closed/occluded, inward/outward, transient/permanent) a fyzikální validační verdikty |
| **6. Measurements** | `CDBO_0000500`–`0000539` | Geometrické, fyzikálně-chemické, MD dynamické, transportně-energetické a ligand-sterické / RDKit deskriptorové metriky |
| **7. Transport Processes** | `CDBO_0000600`–`0000630` | Influx, egres, obousměrný transport, permeace, substrate channeling, vrátkování a 8 disjunktních/hierarchických rolí transportovaného nákladu (`drug_like`, schválené léčivo, kognátní ligand, kofaktor, kovový iont, plyn/sonda, kovalentní glykan, krystalizační artefakt) |
| **8. Information & Provenance** | `CDBO_0000700`–`0000779` | Kanonické identity (`tunnel_nomenclature`), schémata rodinových nomenklatur (`CDBO_0000701`), výpočetní modality, detekční metody (MOLE, CAVER, TmAlphaFold-MOLE, AQUA-DUCT, TransportTools, PLM, 3D překryv ligandů), strategie počátku, transportní metody (CaverDockKB, MD), záznamy pozorovaného obsazení ligandem (`CDBO_0000752`–`753`), stavy souřadnicového rámce (`BA1`/`AU`/`MISMATCH`), `.cdb3` balíček a datová sada Atlasu ligandů v tunelech |
| **9. Family Nomenclatures** | `CDBO_0001000`–`0001999` | Modulární slovník [`vocabularies/cdbo-families.ttl`](vocabularies/cdbo-families.ttl) (`owl:Class` + `skos:Concept`): CYP Cojocaru (`1`, `2a`–`2g`, `2ac`, `3`–`5`, `S`, `W`), HLD (`p1`–`p3`), iontové kanály & AQP, MFS/SLC & ABC transportéry, globiny & COX |
| **Object Properties** | `CDBO_1000001`–`1000099` | Vztahy mapované na RO/BFO/IAO/SKOS (`hostedIn`, `boundedBy`, `hasOrigin`, `hasMouth`, `hasBottleneck`, `opensToZone`, `hasCanonicalIdentity`, `belongsToNomenclatureScheme`, `representsChannel`, `hasObservedLigandOccupancy`, `observesLigandInstance`, `occupiesChannelZone`, ...) |
| **Datatype Properties** | `CDBO_2000001`–`2000199` | Numerické a identifikační vlastnosti sladěné s ChannelsDB 2.0/3.0 a Atlasem ligandů v tunelech (`lengthAngstrom`, `bottleneckRadiusAngstrom`, `openProbability`, `eABindKcalMol`, `molecularWeightDa`, `cLogP`, `tpsaAngstrom2`, `qedScore`, `fracAtomsStrict`, `relPosMean`, `stericRatioBottleneck`, ...) |

---

## 5. Ověřené mapování na externí OBO/W3C ontologie

Všechna externí IRI byla ověřena proti **EMBL-EBI OLS v4**:

| Externí ontologie | Ověřené termíny použité v `cdbo.ttl` | Účel v CDBO |
| :--- | :--- | :--- |
| **BFO** | `BFO:0000029` (site), `BFO:0000141` (immaterial entity), `BFO:0000040` (material entity), `BFO:0000015` (process), `BFO:0000019` (quality), `BFO:0000023` (role), `BFO:0000050`/`051` (part of / has part) | Horní ontologická kostra a striktní oddělení prázdného prostoru od hmotné stěny |
| **RO** | `RO:0001025` (located in), `RO:0000086` (has quality), `RO:0000087` (has role), `RO:0000057` (has participant), `RO:0002220` (adjacent to), `RO:0002000` (2D boundary of) | Standardní relační nadtřídy pro CDBO object properties |
| **IAO** | `IAO:0000030` (information content entity), `IAO:0000109` (measurement datum), `IAO:0000136` (is about) | Oddělení výpočetních záznamů a kanonických identit od fyzikálních kanálů |
| **GO** | `GO:0005576` (extracellular region), `GO:0005622` (intracellular anatomical structure), `GO:0016020` (membrane), `GO:0006810` (transport), `GO:0015267` (channel activity), `GO:0022857` (transmembrane transporter activity), `GO:0032991` (protein-containing complex), `GO:0034702` (monoatomic ion channel complex) | Biologický a buněčně-kompartmentový kontext |
| **ChEBI** | `CHEBI:24431` (chemical entity), `CHEBI:33694` (biomacromolecule), `CHEBI:36080` (protein), `CHEBI:15377` (water) | Chemická identita biomakromolekul, vody a transportovaných ligandů |
| **PATO** | `PATO:0000122` (length), `PATO:0002390` (radius), `PATO:0001591` (curvature), `PATO:0001884` (hydrophobicity), `PATO:0002193` (electric charge), `PATO:0000610` (open), `PATO:0000608` (closed) | Fyzikální a konformační kvality |
| **UO** | `UO:0000019` (angstrom), `UO:0000150` (nanosecond) | Jednotky geometrických a dynamických měření |

---

## 6. Propojení na ChannelsDB 2.0, ChannelsDB 3.0 a OBO Foundry / OLS

- **ChannelsDB 2.0 → CDBO:** Kompletní dekompozice 12 legacy skupin (např. `CSATunnels_MOLE`, `TransmembranePores_MOLE`, `AlphaFillTunnels_Caver`) na 5 ortogonálních CDBO tříd je uložena ve strojově čitelném crosswalku [`mappings/channelsdb_mapping.yaml`](mappings/channelsdb_mapping.yaml).
- **ChannelsDB 3.0 (`.cdb3` & REST API v3) → CDBO:** Všechny enumy a metriky z `channelsdb3/schema_draft.sql` (`pathway_modality`, `computation_method`, `structure_kind`, `residue_role`, `transport_method`) mají 1:1 mapování v `channelsdb_mapping.yaml` a JSON-LD `@context` v [`cdbo-context.jsonld`](cdbo-context.jsonld) umožňuje přímý sémantický export z API a RO-Crate manifestů.
- **Rodinové nomenklatury (`vocabularies/cdbo-families.ttl`):** 5 SKOS `ConceptScheme` schémat (`CDBO:0000701`) a 48 OWL/SKOS tříd (`CDBO_0001100`–`0001504`) s SSE orientačními body, Pfam/TCDB kódy a DOI referencemi, ověřitelné přes `CQ9` a `CQ10` v [`queries/competency_questions.sparql`](queries/competency_questions.sparql).
- **Atlas ligandů v tunelech (`ligand_tunnel_db` → CDBO):** Integrace experimentálně pozorovaných krystalografických ligandů v tunelech (`CDBO_0000752`–`753`, `CDBO_0000768`, `CDBO_0000771`), 5 disjunktních axiálních zón (`CDBO_0000114`–`118`), 8 rolí chemického nákladu (`CDBO_0000611`–`618`), PCA/VdW sterického zapadnutí (`CDBO_2000115`–`134`) a RDKit/DrugBank/ChEMBL deskriptorů (`CDBO_2000090`–`107`), včetně reálných benchmarků `2V0M`, `2J0D`, `3NXU` a `2Z71` ověřitelných dotazy `CQ11`–`CQ13`.
- **Další kroky pro publikaci a OBO Foundry / OLS registraci:**
  1. Nasadit **ODK (Ontology Development Kit)** + **ROBOT** pipeline (HermiT/ELK OWL 2 DL reasoner, generování `cdbo.obo`, `cdbo-base.owl`, `cdbo-full.owl`, GitHub Actions CI).
  2. Zaregistrovat persistentní namespace `https://w3id.org/channelsdb/ontology/` (W3ID) a požádat o zařazení do **EMBL-EBI OLS / FAIRsharing / OBO Foundry**.
