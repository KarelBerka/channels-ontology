#!/usr/bin/env python3
"""Automated validation suite for the ChannelsDB Ontology (CDBO).

Checks:
  1. RDF/Turtle parsing of cdbo.ttl, vocabularies/cdbo-families.ttl, SHACL shapes, and golden examples.
  2. Ontology hygiene (OBO IDs, bilingual EN/CS labels, no duplicate IDs, family SKOS scheme & subClassOf Channel check).
  3. Cross-file IRI integrity across cdbo-context.jsonld, channelsdb_mapping.yaml,
     SHACL shapes, golden_examples.ttl, and competency_questions.sparql.
  4. Positive SHACL validation (RDFS-inferred) on examples/golden_examples.ttl.
  5. Negative SHACL validation (5 synthetic invalid cases must be rejected).
  6. Executable SPARQL competency questions (CQ1-CQ10).
  7. JSON-LD @context round-trip parsing + SHACL validation.
  8. Optional RDF/XML export (`--export-owl`) for Protege / ROBOT / OLS (cdbo.owl, cdbo-families.owl, cdbo-full.owl).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pyshacl
import rdflib
import yaml
from rdflib import Graph, Namespace, RDF, RDFS, OWL
from rdflib.namespace import SKOS

CDBO_NS = "https://w3id.org/channelsdb/ontology/"
CDBO = Namespace(CDBO_NS)
OBO_IN_OWL = Namespace("http://www.geneontology.org/formats/oboInOwl#")


def load_graph(path: Path) -> Graph:
    g = Graph()
    g.parse(str(path), format="turtle")
    return g


def merge_graphs(*graphs: Graph) -> Graph:
    merged = Graph()
    for g in graphs:
        for prefix, ns in g.namespace_manager.namespaces():
            merged.namespace_manager.bind(prefix, ns, override=False)
        for triple in g:
            merged.add(triple)
    return merged


def audit_ontology(ont_merged: Graph, ont_families: Graph) -> list[str]:
    errors: list[str] = []
    classes = sorted(
        s for s in ont_merged.subjects(RDF.type, OWL.Class) if str(s).startswith(CDBO_NS)
    )
    obj_props = sorted(
        s for s in ont_merged.subjects(RDF.type, OWL.ObjectProperty) if str(s).startswith(CDBO_NS)
    )
    data_props = sorted(
        s for s in ont_merged.subjects(RDF.type, OWL.DatatypeProperty) if str(s).startswith(CDBO_NS)
    )

    all_terms = classes + obj_props + data_props
    seen_obo_ids: dict[str, str] = {}

    missing_cs: list[str] = []
    for term in all_terms:
        obo_ids = list(ont_merged.objects(term, OBO_IN_OWL.id))
        if len(obo_ids) != 1:
            errors.append(f"{term}: expected exactly 1 oboInOwl:id, found {len(obo_ids)}")
        else:
            oid = str(obo_ids[0])
            if oid in seen_obo_ids:
                errors.append(f"Duplicate oboInOwl:id {oid}: {seen_obo_ids[oid]} and {term}")
            seen_obo_ids[oid] = str(term)

        labels_en = [l for l in ont_merged.objects(term, RDFS.label) if getattr(l, "language", None) == "en"]
        labels_cs = [l for l in ont_merged.objects(term, RDFS.label) if getattr(l, "language", None) == "cs"]
        if not labels_en:
            errors.append(f"{term}: missing @en rdfs:label")
        if not labels_cs:
            missing_cs.append(str(term))

    if missing_cs:
        errors.append(f"Terms missing @cs rdfs:label ({len(missing_cs)}): {missing_cs[:5]}")

    # Family nomenclature checks
    schemes = sorted(ont_merged.subjects(RDF.type, CDBO.CDBO_0000701))
    for sc in schemes:
        sc_en = [l for l in ont_merged.objects(sc, RDFS.label) if getattr(l, "language", None) == "en"]
        sc_cs = [l for l in ont_merged.objects(sc, RDFS.label) if getattr(l, "language", None) == "cs"]
        if not sc_en or not sc_cs:
            errors.append(f"Scheme {sc}: missing bilingual @en/@cs rdfs:label")

    family_classes = sorted(
        s for s in ont_families.subjects(RDF.type, OWL.Class) if str(s).startswith(CDBO_NS)
    )
    for fc in family_classes:
        if not list(ont_families.objects(fc, SKOS.inScheme)):
            errors.append(f"Family class {fc}: missing skos:inScheme")
        if not list(ont_families.objects(fc, SKOS.notation)):
            errors.append(f"Family class {fc}: missing skos:notation")

    # Verify every family class inherits from BiomacromolecularChannel (CDBO_0000010)
    non_channel_fam = list(
        ont_merged.query(
            """
            PREFIX cdbo: <https://w3id.org/channelsdb/ontology/>
            PREFIX owl:  <http://www.w3.org/2002/07/owl#>
            PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
            PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
            SELECT ?fc WHERE {
              ?fc a owl:Class ; skos:inScheme ?s .
              FILTER NOT EXISTS { ?fc rdfs:subClassOf+ cdbo:CDBO_0000010 . }
            }
            """
        )
    )
    for (fc,) in non_channel_fam:
        errors.append(f"Family class {fc}: does not inherit from cdbo:CDBO_0000010 (Channel)")

    disjoint_axioms = list(ont_merged.subjects(RDF.type, OWL.AllDisjointClasses))
    equiv_axioms = list(ont_merged.triples((None, OWL.equivalentClass, None)))

    print(
        f"[OK] Ontology audit: {len(classes)} CDBO classes ({len(classes) - len(family_classes)} core + {len(family_classes)} family), "
        f"{len(obj_props)} object properties, {len(data_props)} datatype properties, "
        f"{len(schemes)} nomenclature schemes, {len(disjoint_axioms)} AllDisjointClasses axioms, {len(equiv_axioms)} OWL defined classes."
    )
    return errors


def check_cross_file_iris(ont: Graph, ont_dir: Path) -> list[str]:
    errors: list[str] = []
    declared = {
        str(s)
        for t in (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty)
        for s in ont.subjects(RDF.type, t)
        if str(s).startswith(CDBO_NS)
    }

    # 1. JSON-LD context
    ctx_path = ont_dir / "cdbo-context.jsonld"
    ctx_data = json.loads(ctx_path.read_text(encoding="utf-8"))["@context"]
    for k, v in ctx_data.items():
        if k.startswith("@"):
            continue
        target = v["@id"] if isinstance(v, dict) and "@id" in v else (v if isinstance(v, str) else None)
        if target and target.startswith("cdbo:CDBO_"):
            iri = CDBO_NS + target.split(":", 1)[1]
            if iri not in declared:
                errors.append(f"cdbo-context.jsonld key '{k}' references undeclared IRI {iri}")

    # 2. YAML crosswalk mapping
    map_path = ont_dir / "mappings" / "channelsdb_mapping.yaml"
    map_text = map_path.read_text(encoding="utf-8")
    yaml.safe_load(map_text)  # ensure valid YAML
    for curie in sorted(set(re.findall(r"cdbo:CDBO_\d{7}", map_text))):
        iri = CDBO_NS + curie.split(":", 1)[1]
        if iri not in declared:
            errors.append(f"channelsdb_mapping.yaml references undeclared IRI {iri}")

    # 3. SHACL shapes, golden examples & SPARQL competency questions
    for rel in (
        "shapes/cdbo-shapes.shacl.ttl",
        "examples/golden_examples.ttl",
        "queries/competency_questions.sparql",
    ):
        txt = (ont_dir / rel).read_text(encoding="utf-8")
        for curie in sorted(set(re.findall(r"cdbo:CDBO_\d{7}", txt))):
            iri = CDBO_NS + curie.split(":", 1)[1]
            if iri not in declared:
                errors.append(f"{rel} references undeclared IRI {iri}")

    if not errors:
        print("[OK] Cross-file IRI integrity verified (JSON-LD context, YAML crosswalk, SHACL, examples, SPARQL).")
    return errors


def run_shacl_positive(data: Graph, shapes: Graph, ont: Graph) -> list[str]:
    conforms, _, report_text = pyshacl.validate(
        data,
        shacl_graph=shapes,
        ont_graph=ont,
        inference="rdfs",
        abort_on_first=False,
        allow_warnings=True,
    )
    if not conforms:
        return [f"Positive SHACL validation FAILED:\n{report_text}"]
    print("[OK] Positive SHACL validation passed (examples/golden_examples.ttl conforms).")
    return []


def run_shacl_negative(shapes: Graph, ont: Graph) -> list[str]:
    errors: list[str] = []
    prefix = """
@prefix cdbo: <https://w3id.org/channelsdb/ontology/> .
@prefix bad:  <https://w3id.org/channelsdb/bad/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .
bad:struct a cdbo:CDBO_0000761 ; rdfs:label "Test struct"@en .
bad:orig   a cdbo:CDBO_0000101 ; rdfs:label "Origin"@en .
bad:m1     a cdbo:CDBO_0000102 ; rdfs:label "Mouth 1"@en .
bad:m2     a cdbo:CDBO_0000102 ; rdfs:label "Mouth 2"@en .
bad:role   a cdbo:CDBO_0000211 .
bad:meth   a cdbo:CDBO_0000723 .
"""
    cases = {
        "tunnel_and_pore_disjointness": prefix
        + """
bad:ch a cdbo:CDBO_0000011 , cdbo:CDBO_0000030 ;
    rdfs:label "Illegal hybrid"@en ;
    cdbo:CDBO_1000001 bad:struct ;
    cdbo:CDBO_1000004 bad:orig ;
    cdbo:CDBO_1000005 bad:m1 , bad:m2 .
""",
        "pore_with_single_mouth": prefix
        + """
bad:pore a cdbo:CDBO_0000030 ;
    rdfs:label "One-mouth pore"@en ;
    cdbo:CDBO_1000001 bad:struct ;
    cdbo:CDBO_1000005 bad:m1 .
""",
        "invalid_curvature_below_one": prefix
        + """
bad:tun a cdbo:CDBO_0000011 ;
    rdfs:label "Impossible curvature"@en ;
    cdbo:CDBO_1000001 bad:struct ;
    cdbo:CDBO_1000004 bad:orig ;
    cdbo:CDBO_2000007 "0.75"^^xsd:float .
""",
        "invalid_open_probability_above_one": prefix
        + """
bad:tun a cdbo:CDBO_0000011 ;
    rdfs:label "Valid tunnel"@en ;
    cdbo:CDBO_1000001 bad:struct ;
    cdbo:CDBO_1000004 bad:orig .
bad:mdrec a cdbo:CDBO_0000713 ;
    cdbo:CDBO_2000073 "c1"^^xsd:string ;
    cdbo:CDBO_1000022 bad:tun ;
    cdbo:CDBO_1000023 bad:struct ;
    cdbo:CDBO_1000024 bad:meth ;
    cdbo:CDBO_2000030 "1.35"^^xsd:float ;
    cdbo:CDBO_2000031 100 ;
    cdbo:CDBO_2000032 135 ;
    cdbo:CDBO_2000033 "0.9"^^xsd:float .
""",
        "invalid_uniprot_accession": prefix
        + """
bad:res a cdbo:CDBO_0000202 ;
    cdbo:CDBO_2000060 "INVALID_ACC"^^xsd:string ;
    cdbo:CDBO_2000063 "A"^^xsd:string ;
    cdbo:CDBO_2000064 42 ;
    cdbo:CDBO_2000065 "PHE"^^xsd:string ;
    cdbo:CDBO_1000014 bad:role .
""",
    }

    for name, ttl in cases.items():
        g = Graph()
        g.parse(data=ttl, format="turtle")
        conforms, _, _ = pyshacl.validate(
            g, shacl_graph=shapes, ont_graph=ont, inference="rdfs", allow_warnings=True
        )
        if conforms:
            errors.append(f"Negative SHACL test '{name}' UNEXPECTEDLY CONFORMED (should have failed)!")
    if not errors:
        print(f"[OK] Negative SHACL tests passed ({len(cases)}/{len(cases)} invalid graphs rejected).")
    return errors


def run_sparql_competency_questions(ont: Graph, data: Graph, sparql_path: Path) -> list[str]:
    errors: list[str] = []
    combined = Graph()
    for t in ont:
        combined.add(t)
    for t in data:
        combined.add(t)

    text = sparql_path.read_text(encoding="utf-8")
    blocks = re.split(r"(?m)^# --- QUERY:\s*", text)
    executed = 0
    for block in blocks[1:]:
        header, _, query_body = block.partition("\n")
        qid = header.split("|")[0].strip()
        title = header.split("|")[1].strip(" -") if "|" in header else qid
        rows = list(combined.query(query_body))
        executed += 1
        if len(rows) == 0:
            errors.append(f"SPARQL competency query {qid} ({title}) returned 0 rows!")
        else:
            print(f"  [CQ] {qid}: {len(rows)} row(s) — {title}")

    if not errors:
        print(f"[OK] All {executed} SPARQL competency questions returned verified results.")
    return errors


def run_jsonld_roundtrip(ont_dir: Path, shapes: Graph, ont: Graph) -> list[str]:
    ctx = json.loads((ont_dir / "cdbo-context.jsonld").read_text(encoding="utf-8"))["@context"]
    sample_doc = {
        "@context": ctx,
        "@graph": [
            {
                "@id": "https://w3id.org/channelsdb/examples/jsonld_struct",
                "@type": "cdbo:CDBO_0000764",
                "rdfs:label": {"@value": "JSON-LD test TmAlphaFold GPCR", "@language": "en"},
                "uniprotAccession": "O76100",
                "zHalfThicknessAngstrom": 15.0,
            },
            {
                "@id": "https://w3id.org/channelsdb/examples/jsonld_orig",
                "@type": "ChannelOrigin",
                "rdfs:label": {"@value": "Binding pocket origin", "@language": "en"},
            },
            {
                "@id": "https://w3id.org/channelsdb/examples/jsonld_zone",
                "@type": "MembraneHydrocarbonCoreZone",
                "rdfs:label": {"@value": "Hydrocarbon core", "@language": "en"},
            },
            {
                "@id": "https://w3id.org/channelsdb/examples/jsonld_tunnel",
                "@type": "MembraneCoreTunnel",
                "rdfs:label": {"@value": "JSON-LD Membrane-Core Tunnel", "@language": "en"},
                "hostedIn": "https://w3id.org/channelsdb/examples/jsonld_struct",
                "hasOrigin": "https://w3id.org/channelsdb/examples/jsonld_orig",
                "opensToZone": "https://w3id.org/channelsdb/examples/jsonld_zone",
                "lengthAngstrom": 14.2,
                "bottleneckRadiusAngstrom": 2.4,
                "curvature": 1.15,
                "hydropathy": 1.12,
            },
        ],
    }
    g = Graph()
    g.parse(data=json.dumps(sample_doc), format="json-ld")
    conforms, _, report = pyshacl.validate(
        g, shacl_graph=shapes, ont_graph=ont, inference="rdfs", allow_warnings=True
    )
    if not conforms:
        return [f"JSON-LD round-trip SHACL validation FAILED:\n{report}"]
    print(f"[OK] JSON-LD @context round-trip parsed ({len(g)} triples) and passed SHACL validation.")
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate ChannelsDB Ontology (CDBO).")
    parser.add_argument(
        "--export-owl",
        action="store_true",
        help="Also export RDF/XML serialization to ontology/cdbo.owl",
    )
    args = parser.parse_args()

    ont_dir = Path(__file__).resolve().parent.parent
    ont_core = load_graph(ont_dir / "cdbo.ttl")
    ont_families = load_graph(ont_dir / "vocabularies" / "cdbo-families.ttl")
    ont_merged = merge_graphs(ont_core, ont_families)
    shapes = load_graph(ont_dir / "shapes" / "cdbo-shapes.shacl.ttl")
    examples = load_graph(ont_dir / "examples" / "golden_examples.ttl")

    all_errors: list[str] = []
    all_errors.extend(audit_ontology(ont_merged, ont_families))
    all_errors.extend(check_cross_file_iris(ont_merged, ont_dir))
    all_errors.extend(run_shacl_positive(examples, shapes, ont_merged))
    all_errors.extend(run_shacl_negative(shapes, ont_merged))
    all_errors.extend(
        run_sparql_competency_questions(
            ont_merged, examples, ont_dir / "queries" / "competency_questions.sparql"
        )
    )
    all_errors.extend(run_jsonld_roundtrip(ont_dir, shapes, ont_merged))

    if args.export_owl and not all_errors:
        owl_core_out = ont_dir / "cdbo.owl"
        owl_fam_out = ont_dir / "vocabularies" / "cdbo-families.owl"
        owl_full_out = ont_dir / "cdbo-full.owl"
        ont_core.serialize(destination=str(owl_core_out), format="xml")
        ont_families.serialize(destination=str(owl_fam_out), format="xml")
        ont_merged.serialize(destination=str(owl_full_out), format="xml")
        print(f"[OK] Exported RDF/XML ontologies to {owl_core_out}, {owl_fam_out}, and {owl_full_out}")

    if all_errors:
        print("\nVALIDATION FAILED:", file=sys.stderr)
        for err in all_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("\nALL CDBO ONTOLOGY CHECKS PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
