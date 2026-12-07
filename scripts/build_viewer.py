#!/usr/bin/env python3
"""Build a self-contained, offline-ready, IDSM-inspired interactive RDF/OWL viewer
for the ChannelsDB Ontology (CDBO) at ontology/viewer/index.html.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

import rdflib
import yaml
from rdflib import BNode, Graph, Literal, Namespace, OWL, RDF, RDFS, URIRef, XSD
from rdflib.collection import Collection
from rdflib.namespace import DC, DCTERMS, SKOS

CDBO_NS = "https://w3id.org/channelsdb/ontology/"
EX_NS = "https://w3id.org/channelsdb/examples/"
OBO_NS = "http://purl.obolibrary.org/obo/"
EDAM_NS = "http://edamontology.org/"
OBO_IN_OWL = Namespace("http://www.geneontology.org/formats/oboInOwl#")
CDBO = Namespace(CDBO_NS)


MODULES: list[dict[str, str]] = [
    {"id": "void", "labelEn": "Void Spaces & Channels", "labelCs": "Prázdné prostory & kanály", "color": "#0284c7", "bg": "#e0f2fe", "border": "#7dd3fc"},
    {"id": "anatomy", "labelEn": "Anatomical Parts", "labelCs": "Anatomické části", "color": "#0d9488", "bg": "#ccfbf1", "border": "#5eead4"},
    {"id": "material", "labelEn": "Structures & Residue Roles", "labelCs": "Struktury & role reziduí", "color": "#7c3aed", "bg": "#ede9fe", "border": "#c4b5fd"},
    {"id": "membrane", "labelEn": "Membrane & Fold Context", "labelCs": "Membrána & architektura", "color": "#d97706", "bg": "#fef3c7", "border": "#fcd34d"},
    {"id": "gating", "labelEn": "States & Validation", "labelCs": "Stavy & validace", "color": "#dc2626", "bg": "#fee2e2", "border": "#fca5a5"},
    {"id": "metrics", "labelEn": "Measurements", "labelCs": "Metriky", "color": "#4f46e5", "bg": "#e0e7ff", "border": "#a5b4fc"},
    {"id": "process", "labelEn": "Transport Processes", "labelCs": "Transportní procesy", "color": "#16a34a", "bg": "#dcfce7", "border": "#86efac"},
    {"id": "provenance", "labelEn": "Identity, Records & Methods", "labelCs": "Identita, záznamy & metody", "color": "#be185d", "bg": "#fce7f3", "border": "#f9a8d4"},
    {"id": "family", "labelEn": "Family Nomenclatures", "labelCs": "Rodinové nomenklatury", "color": "#0f766e", "bg": "#d1fae5", "border": "#6ee7b7"},
    {"id": "external", "labelEn": "External OBO (BFO/GO/ChEBI/PATO)", "labelCs": "Externí OBO (BFO/GO/ChEBI/PATO)", "color": "#475569", "bg": "#f1f5f9", "border": "#cbd5e1"},
]


def short_id(uri: URIRef | str) -> str:
    s = str(uri)
    if s.startswith(CDBO_NS):
        return s[len(CDBO_NS):]
    if s.startswith(EX_NS):
        return "ex:" + s[len(EX_NS):]
    if s.startswith(OBO_NS):
        return s[len(OBO_NS):]
    if "#" in s:
        return s.rsplit("#", 1)[1]
    return s.rstrip("/").rsplit("/", 1)[-1]


def to_curie(uri: URIRef | str) -> str:
    s = str(uri)
    if s.startswith(CDBO_NS):
        return "cdbo:" + s[len(CDBO_NS):]
    if s.startswith(EX_NS):
        return "ex:" + s[len(EX_NS):]
    if s.startswith(OBO_NS):
        tail = s[len(OBO_NS):]
        if "_" in tail:
            return tail.replace("_", ":", 1)
        return "obo:" + tail
    if s.startswith(EDAM_NS):
        return "EDAM:" + s[len(EDAM_NS):]
    if s.startswith(str(XSD)):
        return "xsd:" + s[len(str(XSD)):]
    if s.startswith(str(RDF)):
        return "rdf:" + s[len(str(RDF)):]
    if s.startswith(str(RDFS)):
        return "rdfs:" + s[len(str(RDFS)):]
    if s.startswith(str(OWL)):
        return "owl:" + s[len(str(OWL)):]
    if s.startswith(str(SKOS)):
        return "skos:" + s[len(str(SKOS)):]
    return s


def classify_module(uri: str) -> str:
    if not uri.startswith(CDBO_NS):
        return "external"
    local = uri[len(CDBO_NS):]
    m = re.match(r"CDBO_(\d{7})$", local)
    if not m:
        return "provenance"
    num = int(m.group(1))
    if 1 <= num <= 49:
        return "void"
    if 100 <= num <= 119:
        return "anatomy"
    if 200 <= num <= 229:
        return "material"
    if 300 <= num <= 319:
        return "membrane"
    if 400 <= num <= 419:
        return "gating"
    if 500 <= num <= 539:
        return "metrics"
    if 600 <= num <= 630:
        return "process"
    if 700 <= num <= 779:
        return "provenance"
    if 1000 <= num <= 1999:
        return "family"
    return "provenance"


def get_lang_texts(g: Graph, subj: Any, pred: URIRef) -> tuple[str, str]:
    en_vals: list[str] = []
    cs_vals: list[str] = []
    plain_vals: list[str] = []
    for obj in g.objects(subj, pred):
        if isinstance(obj, Literal):
            if obj.language == "en":
                en_vals.append(str(obj))
            elif obj.language == "cs":
                cs_vals.append(str(obj))
            elif obj.language is None:
                plain_vals.append(str(obj))
    en = en_vals[0] if en_vals else (plain_vals[0] if plain_vals else "")
    cs = cs_vals[0] if cs_vals else en
    return en, cs


def term_display_name(g: Graph, uri: URIRef) -> str:
    en, _ = get_lang_texts(g, uri, RDFS.label)
    return en or short_id(uri)


def cbd_turtle(g: Graph, subj: URIRef) -> str:
    sub = Graph()
    for p, ns in g.namespace_manager.namespaces():
        sub.namespace_manager.bind(p, ns, override=False)

    queue: deque[Any] = deque([subj])
    visited: set[Any] = set()
    while queue:
        node = queue.popleft()
        if node in visited:
            continue
        visited.add(node)
        for p, o in g.predicate_objects(node):
            sub.add((node, p, o))
            if isinstance(o, BNode) and o not in visited:
                queue.append(o)

    ttl = sub.serialize(format="turtle")
    lines = [ln for ln in ttl.splitlines() if not ln.startswith("@prefix ")]
    return "\n".join(lines).strip()


def format_class_expr(g: Graph, node: Any) -> str:
    if isinstance(node, URIRef):
        return term_display_name(g, node)
    if isinstance(node, BNode):
        if (node, RDF.type, OWL.Restriction) in g or any(g.objects(node, OWL.onProperty)):
            prop = next(g.objects(node, OWL.onProperty), None)
            prop_name = term_display_name(g, prop) if isinstance(prop, URIRef) else "?"
            some_v = next(g.objects(node, OWL.someValuesFrom), None)
            if some_v is not None:
                return f"∃ {prop_name} . {format_class_expr(g, some_v)}"
            all_v = next(g.objects(node, OWL.allValuesFrom), None)
            if all_v is not None:
                return f"∀ {prop_name} . {format_class_expr(g, all_v)}"
            min_q = next(g.objects(node, OWL.minQualifiedCardinality), None)
            on_cls = next(g.objects(node, OWL.onClass), None)
            if min_q is not None and on_cls is not None:
                return f"≥ {min_q} {prop_name} . {format_class_expr(g, on_cls)}"
            min_c = next(g.objects(node, OWL.minCardinality), None)
            if min_c is not None:
                return f"≥ {min_c} {prop_name}"
            return f"Restriction({prop_name})"
        inter = next(g.objects(node, OWL.intersectionOf), None)
        if inter is not None:
            items = list(Collection(g, inter))
            return " ⊓ ".join(format_class_expr(g, x) for x in items)
        union = next(g.objects(node, OWL.unionOf), None)
        if union is not None:
            items = list(Collection(g, union))
            return " ⊔ ".join(format_class_expr(g, x) for x in items)
    return str(node)


def extract_restriction_targets(g: Graph, node: Any) -> list[tuple[str, str]]:
    """Returns list of (prop_id, target_class_id) from restriction or intersectionOf."""
    out: list[tuple[str, str]] = []
    if isinstance(node, BNode):
        prop = next(g.objects(node, OWL.onProperty), None)
        if isinstance(prop, URIRef):
            for pred in (OWL.someValuesFrom, OWL.allValuesFrom, OWL.onClass):
                tgt = next(g.objects(node, pred), None)
                if isinstance(tgt, URIRef):
                    out.append((short_id(prop), short_id(tgt)))
        for lst_pred in (OWL.intersectionOf, OWL.unionOf):
            head = next(g.objects(node, lst_pred), None)
            if head is not None:
                for item in Collection(g, head):
                    out.extend(extract_restriction_targets(g, item))
    return out


def extract_ontology_data(ont_dir: Path) -> dict[str, Any]:
    g_core = Graph().parse(str(ont_dir / "cdbo.ttl"), format="turtle")
    g_fam = Graph().parse(str(ont_dir / "vocabularies" / "cdbo-families.ttl"), format="turtle")
    g_ex = Graph().parse(str(ont_dir / "examples" / "golden_examples.ttl"), format="turtle")

    g_ont = Graph()
    for g in (g_core, g_fam):
        for p, ns in g.namespace_manager.namespaces():
            g_ont.namespace_manager.bind(p, ns, override=False)
        for tr in g:
            g_ont.add(tr)

    g_all = Graph()
    for g in (g_ont, g_ex):
        for p, ns in g.namespace_manager.namespaces():
            g_all.namespace_manager.bind(p, ns, override=False)
        for tr in g:
            g_all.add(tr)

    # Disjointness map
    disjoint_map: dict[str, set[str]] = defaultdict(set)
    for disj in g_ont.subjects(RDF.type, OWL.AllDisjointClasses):
        head = next(g_ont.objects(disj, OWL.members), None)
        if head is not None:
            members = [short_id(m) for m in Collection(g_ont, head) if isinstance(m, URIRef)]
            for m in members:
                for other in members:
                    if other != m:
                        disjoint_map[m].add(other)

    # Gather all owl:Class URIs (CDBO + declared external OBO classes)
    class_uris = sorted(
        {
            s
            for s in g_ont.subjects(RDF.type, OWL.Class)
            if isinstance(s, URIRef) and (str(s).startswith(CDBO_NS) or str(s).startswith(OBO_NS))
        },
        key=lambda u: (0 if str(u).startswith(CDBO_NS) else 1, short_id(u)),
    )

    classes: dict[str, dict[str, Any]] = {}
    children_map: dict[str, list[str]] = defaultdict(list)

    for cls_uri in class_uris:
        cid = short_id(cls_uri)
        is_ext = not str(cls_uri).startswith(CDBO_NS)
        label_en, label_cs = get_lang_texts(g_ont, cls_uri, RDFS.label)
        def_en, def_cs = get_lang_texts(g_ont, cls_uri, SKOS.definition)
        if not def_en and is_ext:
            def_en = f"External OBO Foundry / upper-ontology term ({to_curie(cls_uri)})."
            def_cs = f"Externí termín z OBO Foundry / horní ontologie ({to_curie(cls_uri)})."
        scope_en, scope_cs = get_lang_texts(g_ont, cls_uri, SKOS.scopeNote)
        alt_labels = sorted({str(x) for x in g_ont.objects(cls_uri, SKOS.altLabel)})
        obo_id = next((str(x) for x in g_ont.objects(cls_uri, OBO_IN_OWL.id)), to_curie(cls_uri))

        parents: list[str] = []
        restrictions: list[str] = []
        restriction_edges: list[tuple[str, str]] = []
        for sup in g_ont.objects(cls_uri, RDFS.subClassOf):
            if isinstance(sup, URIRef):
                sid = short_id(sup)
                # Keep named class parents that exist in class_uris or CDBO/OBO
                if sid != cid:
                    parents.append(sid)
                    children_map[sid].append(cid)
            elif isinstance(sup, BNode):
                restrictions.append(format_class_expr(g_ont, sup))
                restriction_edges.extend(extract_restriction_targets(g_ont, sup))

        equiv_exprs: list[str] = []
        for eq in g_ont.objects(cls_uri, OWL.equivalentClass):
            equiv_exprs.append(format_class_expr(g_ont, eq))
            restriction_edges.extend(extract_restriction_targets(g_ont, eq))

        scheme_uri = next(g_ont.objects(cls_uri, SKOS.inScheme), None)
        scheme_id = short_id(scheme_uri) if isinstance(scheme_uri, URIRef) else ""
        notation = next((str(x) for x in g_ont.objects(cls_uri, SKOS.notation)), "")
        pfam = next((str(x) for x in g_ont.objects(cls_uri, CDBO.CDBO_2000083)), "")
        tcdb = next((str(x) for x in g_ont.objects(cls_uri, CDBO.CDBO_2000084)), "")
        sse = next((str(x) for x in g_ont.objects(cls_uri, CDBO.CDBO_2000085)), "")
        doi = next((str(x) for x in g_ont.objects(cls_uri, CDBO.CDBO_2000086)), "")

        ext_matches: list[dict[str, str]] = []
        for rel_name, pred in (
            ("skos:relatedMatch", SKOS.relatedMatch),
            ("skos:broadMatch", SKOS.broadMatch),
            ("skos:closeMatch", SKOS.closeMatch),
            ("skos:exactMatch", SKOS.exactMatch),
        ):
            for tgt in g_ont.objects(cls_uri, pred):
                if isinstance(tgt, URIRef):
                    curie = to_curie(tgt)
                    ext_matches.append(
                        {
                            "relation": rel_name,
                            "curie": curie,
                            "iri": str(tgt),
                            "label": term_display_name(g_ont, tgt),
                            "olsUrl": f"https://www.ebi.ac.uk/ols4/search?q={curie}",
                        }
                    )

        classes[cid] = {
            "id": cid,
            "oboId": obo_id,
            "iri": str(cls_uri),
            "module": classify_module(str(cls_uri)),
            "isExternal": is_ext,
            "labelEn": label_en or cid,
            "labelCs": label_cs or label_en or cid,
            "defEn": def_en,
            "defCs": def_cs or def_en,
            "scopeNoteEn": scope_en,
            "scopeNoteCs": scope_cs or scope_en,
            "altLabels": alt_labels,
            "parents": sorted(set(parents)),
            "children": [],
            "disjointWith": sorted(disjoint_map.get(cid, set())),
            "equivalentAxiom": " ; ".join(equiv_exprs),
            "restrictions": restrictions,
            "restrictionEdges": [
                {"propId": p, "targetId": t} for p, t in sorted(set(restriction_edges))
            ],
            "scheme": scheme_id,
            "notation": notation,
            "pfam": pfam,
            "tcdb": tcdb,
            "sse": sse,
            "doi": doi,
            "externalMatches": ext_matches,
            "turtle": cbd_turtle(g_ont, cls_uri),
        }

    for cid, cdata in classes.items():
        cdata["children"] = sorted(set(children_map.get(cid, [])))

    # Object Properties
    object_properties: dict[str, dict[str, Any]] = {}
    for prop_uri in sorted(
        (s for s in g_ont.subjects(RDF.type, OWL.ObjectProperty) if isinstance(s, URIRef) and str(s).startswith(CDBO_NS)),
        key=short_id,
    ):
        pid = short_id(prop_uri)
        label_en, label_cs = get_lang_texts(g_ont, prop_uri, RDFS.label)
        def_en, def_cs = get_lang_texts(g_ont, prop_uri, SKOS.definition)
        obo_id = next((str(x) for x in g_ont.objects(prop_uri, OBO_IN_OWL.id)), to_curie(prop_uri))
        dom = next((short_id(x) for x in g_ont.objects(prop_uri, RDFS.domain) if isinstance(x, URIRef)), "")
        rng = next((short_id(x) for x in g_ont.objects(prop_uri, RDFS.range) if isinstance(x, URIRef)), "")
        sub_p = [to_curie(x) for x in g_ont.objects(prop_uri, RDFS.subPropertyOf) if isinstance(x, URIRef)]
        inv_p = [short_id(x) for x in g_ont.objects(prop_uri, OWL.inverseOf) if isinstance(x, URIRef)]
        is_sym = (prop_uri, RDF.type, OWL.SymmetricProperty) in g_ont
        object_properties[pid] = {
            "id": pid,
            "oboId": obo_id,
            "iri": str(prop_uri),
            "labelEn": label_en or pid,
            "labelCs": label_cs or label_en or pid,
            "defEn": def_en,
            "defCs": def_cs or def_en,
            "domain": dom,
            "range": rng,
            "subPropertyOf": sub_p,
            "inverseOf": inv_p,
            "isSymmetric": is_sym,
            "turtle": cbd_turtle(g_ont, prop_uri),
        }

    # Datatype Properties
    datatype_properties: dict[str, dict[str, Any]] = {}
    for prop_uri in sorted(
        (s for s in g_ont.subjects(RDF.type, OWL.DatatypeProperty) if isinstance(s, URIRef) and str(s).startswith(CDBO_NS)),
        key=short_id,
    ):
        pid = short_id(prop_uri)
        label_en, label_cs = get_lang_texts(g_ont, prop_uri, RDFS.label)
        def_en, def_cs = get_lang_texts(g_ont, prop_uri, SKOS.definition)
        obo_id = next((str(x) for x in g_ont.objects(prop_uri, OBO_IN_OWL.id)), to_curie(prop_uri))
        dom = next((short_id(x) for x in g_ont.objects(prop_uri, RDFS.domain) if isinstance(x, URIRef)), "")
        rng = next((to_curie(x) for x in g_ont.objects(prop_uri, RDFS.range) if isinstance(x, URIRef)), "")
        ext_matches_p: list[dict[str, str]] = []
        for rel_name, pred in (
            ("skos:relatedMatch", SKOS.relatedMatch),
            ("skos:broadMatch", SKOS.broadMatch),
            ("skos:closeMatch", SKOS.closeMatch),
            ("skos:exactMatch", SKOS.exactMatch),
        ):
            for tgt in g_ont.objects(prop_uri, pred):
                if isinstance(tgt, URIRef):
                    curie = to_curie(tgt)
                    ext_matches_p.append(
                        {
                            "relation": rel_name,
                            "curie": curie,
                            "iri": str(tgt),
                            "label": term_display_name(g_ont, tgt),
                            "olsUrl": f"https://www.ebi.ac.uk/ols4/search?q={curie}",
                        }
                    )
        datatype_properties[pid] = {
            "id": pid,
            "oboId": obo_id,
            "iri": str(prop_uri),
            "labelEn": label_en or pid,
            "labelCs": label_cs or label_en or pid,
            "defEn": def_en,
            "defCs": def_cs or def_en,
            "domain": dom,
            "range": rng,
            "externalMatches": ext_matches_p,
            "turtle": cbd_turtle(g_ont, prop_uri),
        }

    # Family Nomenclature Schemes
    schemes: list[dict[str, Any]] = []
    for sc_uri in sorted(g_ont.subjects(RDF.type, CDBO.CDBO_0000701), key=short_id):
        if not isinstance(sc_uri, URIRef):
            continue
        sc_id = short_id(sc_uri)
        label_en, label_cs = get_lang_texts(g_ont, sc_uri, RDFS.label)
        def_en, def_cs = get_lang_texts(g_ont, sc_uri, SKOS.definition)
        pfam = next((str(x) for x in g_ont.objects(sc_uri, CDBO.CDBO_2000083)), "")
        tcdb = next((str(x) for x in g_ont.objects(sc_uri, CDBO.CDBO_2000084)), "")
        doi = next((str(x) for x in g_ont.objects(sc_uri, CDBO.CDBO_2000086)), "")
        members = sorted(
            (cid for cid, c in classes.items() if c["scheme"] == sc_id),
            key=lambda x: x,
        )
        schemes.append(
            {
                "id": sc_id,
                "iri": str(sc_uri),
                "labelEn": label_en or sc_id,
                "labelCs": label_cs or label_en or sc_id,
                "defEn": def_en,
                "defCs": def_cs or def_en,
                "pfam": pfam,
                "tcdb": tcdb,
                "doi": doi,
                "members": members,
            }
        )

    # Schema Edges (subClassOf + ObjectProperty domain->range + OWL restriction edges)
    schema_edges: list[dict[str, str]] = []
    seen_edges: set[tuple[str, str, str, str]] = set()
    for cid, cdata in classes.items():
        for p in cdata["parents"]:
            if p in classes:
                key = (cid, p, "subClassOf", "subClassOf")
                if key not in seen_edges:
                    seen_edges.add(key)
                    schema_edges.append(
                        {
                            "source": cid,
                            "target": p,
                            "kind": "subClassOf",
                            "propId": "rdfs:subClassOf",
                            "labelEn": "subClassOf",
                            "labelCs": "podtřída",
                        }
                    )
        for re_edge in cdata["restrictionEdges"]:
            pid = re_edge["propId"]
            tgt = re_edge["targetId"]
            if tgt in classes and pid in object_properties:
                pinfo = object_properties[pid]
                key = (cid, tgt, "restriction", pid)
                if key not in seen_edges:
                    seen_edges.add(key)
                    schema_edges.append(
                        {
                            "source": cid,
                            "target": tgt,
                            "kind": "objectProperty",
                            "propId": pid,
                            "labelEn": pinfo["labelEn"],
                            "labelCs": pinfo["labelCs"],
                        }
                    )

    for pid, pinfo in object_properties.items():
        dom = pinfo["domain"]
        rng = pinfo["range"]
        if dom in classes and rng in classes:
            key = (dom, rng, "objectProperty", pid)
            if key not in seen_edges:
                seen_edges.add(key)
                schema_edges.append(
                    {
                        "source": dom,
                        "target": rng,
                        "kind": "objectProperty",
                        "propId": pid,
                        "labelEn": pinfo["labelEn"],
                        "labelCs": pinfo["labelCs"],
                    }
                )

    # Golden Benchmark Instance RDF Systems
    examples = extract_golden_examples(g_ex, g_ont, classes, object_properties, datatype_properties)

    # Executable SPARQL Competency Questions (CQ1-CQ10)
    queries = execute_competency_questions(
        g_all, ont_dir / "queries" / "competency_questions.sparql"
    )

    # Crosswalk summary
    mapping_yaml = yaml.safe_load((ont_dir / "mappings" / "channelsdb_mapping.yaml").read_text(encoding="utf-8"))

    cdbo_class_count = sum(1 for c in classes.values() if not c["isExternal"])
    ont_title_en, ont_title_cs = get_lang_texts(g_core, URIRef("https://w3id.org/channelsdb/ontology"), DCTERMS.title)
    ont_ver = next((str(x) for x in g_core.objects(URIRef("https://w3id.org/channelsdb/ontology"), OWL.versionInfo)), "0.1.0-draft")

    return {
        "meta": {
            "titleEn": ont_title_en or "ChannelsDB Ontology (CDBO)",
            "titleCs": ont_title_cs or "Ontologie ChannelsDB (CDBO)",
            "version": ont_ver,
            "baseIri": CDBO_NS,
            "generatedAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "counts": {
                "cdboClasses": cdbo_class_count,
                "totalClasses": len(classes),
                "objectProperties": len(object_properties),
                "datatypeProperties": len(datatype_properties),
                "schemes": len(schemes),
                "examples": len(examples),
                "queries": len(queries),
            },
        },
        "modules": MODULES,
        "classes": classes,
        "objectProperties": object_properties,
        "datatypeProperties": datatype_properties,
        "schemes": schemes,
        "schemaEdges": schema_edges,
        "examples": examples,
        "queries": queries,
        "mappingSummary": {
            "v2GroupsCount": len(mapping_yaml.get("channelsdb_v2_groups", {})),
            "tcdbCount": len(mapping_yaml.get("tcdb_family_pathways", {})),
            "canonicalCount": len(mapping_yaml.get("tunnel_nomenclature_canonical_classes", {})),
        },
    }


def instance_category(types: list[str], classes: dict[str, dict[str, Any]]) -> str:
    for t in types:
        if t in classes:
            mod = classes[t]["module"]
            if mod in ("void", "family"):
                return "void"
            if mod == "provenance":
                return "provenance"
            if mod == "anatomy":
                return "anatomy"
            if mod == "material":
                return "material"
            if mod == "membrane":
                return "membrane"
            if mod == "gating":
                return "gating"
    return "provenance"


def extract_golden_examples(
    g_ex: Graph,
    g_ont: Graph,
    classes: dict[str, dict[str, Any]],
    obj_props: dict[str, dict[str, Any]],
    data_props: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    # Identify each system root struct_* in golden_examples.ttl
    struct_roots = sorted(
        (s for s in g_ex.subjects(RDF.type, None) if isinstance(s, URIRef) and short_id(s).startswith("ex:struct_")),
        key=short_id,
    )

    # Identify shared vocabulary/reference nodes (methods, origins, zones, states, verdicts, roles, arch, folds)
    shared_prefixes = (
        "ex:method_", "ex:orig_", "ex:zone_", "ex:state_", "ex:verdict_",
        "ex:role_", "ex:arch_", "ex:fold_", "ex:lzone_", "ex:crole_",
        "ex:frame_", "ex:dataset_",
    )

    system_meta = {
        "ex:struct_1tqn": ("CYP3A4 (1TQN)", "P450 + CaverDockKB + Sítě"),
        "ex:struct_linb_md": ("LinB (D4Z2G1)", "MD + AQUA-DUCT + TransportTools"),
        "ex:struct_1bl8": ("KcsA (1BL8)", "4× Axiální draslíkový pór"),
        "ex:struct_tmaf_aqp1": ("AQP1 (P29972)", "TmAlphaFold monomerní vodní pór"),
        "ex:struct_tmaf_or7a10": ("OR7A10 (O76100)", "GPCR laterální membránový tunel"),
        "ex:struct_trps": ("TrpS (1KFK)", "Mezimístní indolový tunel"),
        "ex:struct_ribosome": ("50S Ribosome (4V9D)", "Ribozomální výstupní tunel"),
        "ex:struct_groel": ("GroEL (1SS8)", "Rozpustný nemembránový pór"),
        "ex:struct_4pyp": ("GLUT1 (4PYP)", "MFS rocker-switch transportér"),
        "ex:struct_6qex": ("ABCB1 / P-gp (6QEX)", "ABC pór + laterální portál"),
        "ex:struct_2v0m": ("CYP3A4 + Ketoconazole (2V0M)", "Ligands in Tunnels (2× KLN + HEM)"),
        "ex:struct_2j0d": ("CYP3A4 + Erythromycin (2J0D)", "Macrocyclic Drug Spanning Bottleneck"),
        "ex:struct_3nxu": ("CYP3A4 + Ritonavir & DMSO (3NXU)", "Drug vs. Crystallization Artifact"),
        "ex:struct_2z71": ("Penicillin Acylase + PenV (2Z71)", "Approved Drug in Bottleneck Zone"),
    }

    examples: list[dict[str, Any]] = []
    for root in struct_roots:
        root_id = short_id(root)
        # BFS outward/inward from root without expanding through shared nodes
        nodes_set: set[URIRef] = {root}
        queue: deque[URIRef] = deque([root])
        while queue:
            curr = queue.popleft()
            neighbors: list[URIRef] = []
            for p, o in g_ex.predicate_objects(curr):
                if p != RDF.type and isinstance(o, URIRef):
                    neighbors.append(o)
            for s, p in g_ex.subject_predicates(curr):
                if p != RDF.type and isinstance(s, URIRef):
                    neighbors.append(s)
            for nb in neighbors:
                if nb not in nodes_set:
                    nodes_set.add(nb)
                    nb_id = short_id(nb)
                    if not nb_id.startswith(shared_prefixes):
                        queue.append(nb)

        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, str]] = []
        for n in sorted(nodes_set, key=short_id):
            nid = short_id(n)
            types = [short_id(t) for t in g_ex.objects(n, RDF.type) if isinstance(t, URIRef)]
            type_labels = [
                {
                    "id": tid,
                    "labelEn": classes[tid]["labelEn"] if tid in classes else tid,
                    "labelCs": classes[tid]["labelCs"] if tid in classes else tid,
                }
                for tid in types
            ]
            lbl = next((str(x) for x in g_ex.objects(n, RDFS.label)), "")
            if not lbl:
                res_name = next((str(x) for x in g_ex.objects(n, CDBO.CDBO_2000065)), "")
                pos = next((str(x) for x in g_ex.objects(n, CDBO.CDBO_2000064)), "")
                ch = next((str(x) for x in g_ex.objects(n, CDBO.CDBO_2000063)), "")
                lbl = f"{res_name}{pos} ({ch})" if res_name else nid

            literals: list[dict[str, str]] = []
            for p, o in g_ex.predicate_objects(n):
                if p in (RDF.type, RDFS.label):
                    continue
                if isinstance(o, Literal):
                    pid = short_id(p)
                    pinfo = data_props.get(pid)
                    literals.append(
                        {
                            "propId": pid,
                            "labelEn": pinfo["labelEn"] if pinfo else pid,
                            "labelCs": pinfo["labelCs"] if pinfo else pid,
                            "value": str(o),
                        }
                    )
                elif isinstance(o, URIRef) and o in nodes_set:
                    pid = short_id(p)
                    pinfo = obj_props.get(pid)
                    plabel_en = pinfo["labelEn"] if pinfo else ("has part" if pid == "BFO_0000051" else pid)
                    plabel_cs = pinfo["labelCs"] if pinfo else ("obsahuje část" if pid == "BFO_0000051" else pid)
                    edges.append(
                        {
                            "source": nid,
                            "target": short_id(o),
                            "propId": pid,
                            "labelEn": plabel_en,
                            "labelCs": plabel_cs,
                        }
                    )

            nodes.append(
                {
                    "id": nid,
                    "iri": str(n),
                    "label": lbl,
                    "category": instance_category(types, classes),
                    "types": type_labels,
                    "literals": literals,
                    "isShared": nid.startswith(shared_prefixes),
                }
            )

        title, subtitle = system_meta.get(root_id, (root_id, "RDF Example"))
        examples.append(
            {
                "id": root_id,
                "title": title,
                "subtitle": subtitle,
                "rootId": root_id,
                "nodes": nodes,
                "edges": edges,
            }
        )

    return examples


def execute_competency_questions(g_all: Graph, sparql_path: Path) -> list[dict[str, Any]]:
    text = sparql_path.read_text(encoding="utf-8")
    blocks = re.split(r"(?m)^# --- QUERY:\s*", text)
    results: list[dict[str, Any]] = []
    for block in blocks[1:]:
        header, _, query_body = block.partition("\n")
        qid = header.split("|")[0].strip()
        title = header.split("|")[1].strip(" -") if "|" in header else qid
        qres = g_all.query(query_body.strip())
        cols = [str(v) for v in qres.vars] if qres.vars else []
        rows = []
        for row in qres:
            rows.append([short_id(val) if isinstance(val, URIRef) else (str(val) if val is not None else "") for val in row])
        results.append(
            {
                "id": qid,
                "title": title,
                "sparql": query_body.strip(),
                "columns": cols,
                "rows": rows,
            }
        )
    return results


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="cs">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>ChannelsDB Ontology (CDBO) — Interactive RDF/OWL Browser</title>
<style>
  :root {
    --bg: #f8fafc;
    --surface: #ffffff;
    --surface-alt: #f1f5f9;
    --border: #e2e8f0;
    --border-strong: #cbd5e1;
    --text: #0f172a;
    --text-muted: #475569;
    --text-soft: #64748b;
    --accent: #0284c7;
    --accent-soft: #e0f2fe;
    --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    --sans: system-ui, -apple-system, "Segoe UI", Roboto, Ubuntu, Cantarell, sans-serif;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; height: 100%; font-family: var(--sans); color: var(--text); background: var(--bg); font-size: 13px; }
  body { display: flex; flex-direction: column; overflow: hidden; }

  /* Header */
  header {
    height: 54px; flex: 0 0 54px;
    background: #0f172a; color: #f8fafc;
    display: flex; align-items: center; justify-content: space-between;
    padding: 0 16px; gap: 12px; border-bottom: 1px solid #1e293b;
  }
  .brand { display: flex; align-items: center; gap: 10px; min-width: 0; }
  .brand-badge {
    background: linear-gradient(135deg, #0284c7, #0d9488);
    color: #fff; font-weight: 700; font-size: 12px; padding: 4px 9px; border-radius: 6px; letter-spacing: 0.4px;
  }
  .brand-title { font-weight: 600; font-size: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .brand-sub { font-size: 11px; color: #94a3b8; white-space: nowrap; }

  .top-tabs { display: flex; gap: 4px; background: #1e293b; padding: 3px; border-radius: 8px; }
  .top-tab {
    border: none; background: transparent; color: #cbd5e1; padding: 6px 12px;
    border-radius: 6px; font-size: 12px; font-weight: 600; cursor: pointer; transition: 0.15s;
  }
  .top-tab:hover { color: #fff; background: rgba(255,255,255,0.08); }
  .top-tab.active { background: #0284c7; color: #fff; }

  .header-right { display: flex; align-items: center; gap: 10px; }
  .stats-pill { font-size: 11px; color: #cbd5e1; background: #1e293b; padding: 4px 10px; border-radius: 999px; white-space: nowrap; }
  .lang-switch { display: flex; background: #1e293b; border-radius: 6px; padding: 2px; }
  .lang-btn {
    border: none; background: transparent; color: #94a3b8; font-size: 11px; font-weight: 700;
    padding: 4px 8px; border-radius: 4px; cursor: pointer;
  }
  .lang-btn.active { background: #f8fafc; color: #0f172a; }

  /* Workspace 3-column layout */
  .workspace { flex: 1 1 auto; display: flex; min-height: 0; overflow: hidden; }

  /* Left Sidebar */
  aside.sidebar {
    width: 310px; flex: 0 0 310px; background: var(--surface); border-right: 1px solid var(--border);
    display: flex; flex-direction: column; min-height: 0;
  }
  .search-box { padding: 10px; border-bottom: 1px solid var(--border); }
  .search-box input {
    width: 100%; padding: 7px 10px; border: 1px solid var(--border-strong); border-radius: 6px;
    font-size: 12px; outline: none; background: var(--bg);
  }
  .search-box input:focus { border-color: var(--accent); background: #fff; }
  .side-tabs { display: flex; border-bottom: 1px solid var(--border); background: var(--surface-alt); }
  .side-tab {
    flex: 1; border: none; background: transparent; padding: 8px 6px; font-size: 11px; font-weight: 600;
    color: var(--text-muted); cursor: pointer; border-bottom: 2px solid transparent;
  }
  .side-tab.active { color: var(--accent); border-bottom-color: var(--accent); background: var(--surface); }
  .side-content { flex: 1 1 auto; overflow-y: auto; padding: 8px; }

  /* Tree & Lists */
  .tree-node { margin-left: 12px; }
  .tree-root { margin-left: 0; }
  .tree-row {
    display: flex; align-items: center; gap: 5px; padding: 3px 6px; border-radius: 5px; cursor: pointer;
    user-select: none; line-height: 1.35;
  }
  .tree-row:hover { background: var(--surface-alt); }
  .tree-row.selected { background: var(--accent-soft); color: #0369a1; font-weight: 600; }
  .twisty {
    width: 14px; height: 14px; display: inline-flex; align-items: center; justify-content: center;
    font-size: 10px; color: var(--text-soft); flex-shrink: 0;
  }
  .mod-dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
  .tree-lbl { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .badge-mini {
    font-size: 10px; font-family: var(--mono); background: var(--surface-alt); color: var(--text-soft);
    padding: 1px 5px; border-radius: 4px; flex-shrink: 0;
  }
  .scheme-group { margin-bottom: 12px; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }
  .scheme-hdr {
    background: var(--surface-alt); padding: 7px 10px; font-weight: 600; font-size: 12px;
    border-bottom: 1px solid var(--border); cursor: pointer; display: flex; justify-content: space-between; align-items: center;
  }
  .fam-item {
    display: flex; align-items: center; gap: 6px; padding: 5px 10px; cursor: pointer; border-bottom: 1px solid #f1f5f9;
  }
  .fam-item:last-child { border-bottom: none; }
  .fam-item:hover { background: #f8fafc; }
  .fam-item.selected { background: var(--accent-soft); }
  .notation-pill {
    font-family: var(--mono); font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 4px;
    background: #d1fae5; color: #065f46; flex-shrink: 0;
  }

  /* Center Viewport */
  main.viewport { flex: 1 1 auto; display: flex; flex-direction: column; min-width: 0; min-height: 0; position: relative; }
  .toolbar {
    background: var(--surface); border-bottom: 1px solid var(--border);
    padding: 8px 12px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px;
  }
  .preset-bar { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; }
  .preset-btn {
    border: 1px solid var(--border-strong); background: var(--surface); color: var(--text-muted);
    padding: 4px 9px; border-radius: 999px; font-size: 11px; font-weight: 600; cursor: pointer;
  }
  .preset-btn:hover { border-color: var(--accent); color: var(--accent); }
  .preset-btn.active { background: var(--accent); border-color: var(--accent); color: #fff; }

  .controls-bar { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .chk-pill {
    display: inline-flex; align-items: center; gap: 4px; font-size: 11px; color: var(--text-muted);
    background: var(--surface-alt); padding: 3px 8px; border-radius: 6px; cursor: pointer; user-select: none;
  }
  .tool-btn {
    border: 1px solid var(--border-strong); background: var(--surface); color: var(--text);
    padding: 4px 8px; border-radius: 5px; font-size: 11px; font-weight: 600; cursor: pointer;
  }
  .tool-btn:hover { background: var(--surface-alt); }

  .canvas-wrap {
    flex: 1 1 auto; position: relative; overflow: hidden;
    background-color: #fbfdff;
    background-image: radial-gradient(#cbd5e1 1px, transparent 1px);
    background-size: 20px 20px;
  }
  svg#graph-svg { width: 100%; height: 100%; display: block; cursor: grab; user-select: none; }
  svg#graph-svg.dragging { cursor: grabbing; }

  .graph-legend {
    position: absolute; bottom: 10px; left: 10px; background: rgba(255,255,255,0.92);
    border: 1px solid var(--border); border-radius: 8px; padding: 6px 10px;
    display: flex; flex-wrap: wrap; gap: 8px; max-width: calc(100% - 20px); font-size: 10.5px; pointer-events: none;
  }
  .legend-item { display: inline-flex; align-items: center; gap: 4px; color: var(--text-muted); }
  .graph-hint {
    position: absolute; top: 10px; right: 10px; background: rgba(255,255,255,0.9);
    border: 1px solid var(--border); border-radius: 6px; padding: 4px 8px; font-size: 10.5px; color: var(--text-soft);
    pointer-events: none;
  }

  /* SPARQL Explorer View */
  .sparql-view { flex: 1 1 auto; display: none; flex-direction: row; min-height: 0; overflow: hidden; background: var(--bg); }
  .sparql-list { width: 280px; flex: 0 0 280px; border-right: 1px solid var(--border); background: var(--surface); overflow-y: auto; padding: 8px; }
  .cq-card {
    padding: 8px 10px; border: 1px solid var(--border); border-radius: 7px; margin-bottom: 6px; cursor: pointer;
  }
  .cq-card:hover { background: var(--surface-alt); }
  .cq-card.active { border-color: var(--accent); background: var(--accent-soft); }
  .sparql-main { flex: 1 1 auto; display: flex; flex-direction: column; overflow-y: auto; padding: 14px; gap: 12px; }
  pre.code-block {
    margin: 0; background: #0f172a; color: #e2e8f0; padding: 12px; border-radius: 8px;
    font-family: var(--mono); font-size: 11.5px; overflow-x: auto; line-height: 1.45;
  }
  table.res-table { width: 100%; border-collapse: collapse; background: var(--surface); border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }
  table.res-table th, table.res-table td { padding: 7px 10px; text-align: left; border-bottom: 1px solid var(--border); font-size: 12px; }
  table.res-table th { background: var(--surface-alt); font-weight: 600; color: var(--text-muted); }
  table.res-table tr:hover td { background: #f8fafc; }

  /* Right Inspector Panel */
  aside.inspector {
    width: 390px; flex: 0 0 390px; background: var(--surface); border-left: 1px solid var(--border);
    overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 12px;
  }
  .insp-header { border-bottom: 1px solid var(--border); padding-bottom: 10px; }
  .insp-badges { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-bottom: 6px; }
  .mod-badge { font-size: 10.5px; font-weight: 700; padding: 2px 8px; border-radius: 999px; border: 1px solid transparent; }
  .id-badge { font-family: var(--mono); font-size: 11px; background: var(--surface-alt); padding: 2px 7px; border-radius: 5px; color: var(--text-muted); }
  .insp-title { font-size: 16px; font-weight: 700; margin: 4px 0 2px; }
  .insp-alt-title { font-size: 12px; color: var(--text-soft); margin-bottom: 6px; }
  .iri-row { font-family: var(--mono); font-size: 10.5px; color: var(--text-soft); word-break: break-all; display: flex; align-items: center; gap: 6px; }
  .insp-actions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .btn-primary {
    background: var(--accent); color: #fff; border: none; border-radius: 6px; padding: 5px 10px;
    font-size: 11.5px; font-weight: 600; cursor: pointer;
  }
  .btn-primary:hover { background: #0369a1; }
  .btn-secondary {
    background: var(--surface-alt); color: var(--text); border: 1px solid var(--border-strong); border-radius: 6px;
    padding: 5px 10px; font-size: 11.5px; font-weight: 600; cursor: pointer;
  }
  .btn-secondary:hover { background: #e2e8f0; }

  .insp-section { border: 1px solid var(--border); border-radius: 8px; padding: 10px; background: #fcfcfd; }
  .insp-sec-title { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px; color: var(--text-soft); margin-bottom: 6px; }
  .def-box { font-size: 12.5px; line-height: 1.5; color: var(--text); }
  .chip-list { display: flex; flex-wrap: wrap; gap: 5px; }
  .chip {
    display: inline-flex; align-items: center; gap: 4px; padding: 3px 8px; border-radius: 999px;
    font-size: 11px; background: var(--surface); border: 1px solid var(--border-strong); cursor: pointer; color: var(--text);
    text-decoration: none;
  }
  .chip:hover { border-color: var(--accent); color: var(--accent); background: var(--accent-soft); }
  .rel-item { font-size: 12px; padding: 4px 0; border-bottom: 1px dashed #e2e8f0; display: flex; flex-wrap: wrap; gap: 4px; align-items: center; }
  .rel-item:last-child { border-bottom: none; }
  .rel-pred { font-family: var(--mono); font-size: 11px; color: #0f766e; font-weight: 600; }
  .dl-box { font-family: var(--mono); font-size: 11.5px; background: #f8fafc; border-left: 3px solid var(--accent); padding: 6px 8px; border-radius: 4px; margin-top: 4px; }
  details summary { cursor: pointer; font-weight: 600; font-size: 11.5px; color: var(--text-muted); }

  /* Toast */
  #toast {
    position: fixed; bottom: 16px; right: 16px; background: #0f172a; color: #fff;
    padding: 8px 14px; border-radius: 8px; font-size: 12px; opacity: 0; pointer-events: none;
    transition: opacity 0.2s; z-index: 999;
  }
  #toast.show { opacity: 1; }
  @media (max-width: 1100px) {
    aside.sidebar { width: 250px; flex: 0 0 250px; }
    aside.inspector { width: 320px; flex: 0 0 320px; }
  }
</style>
</head>
<body>

<header>
  <div class="brand">
    <span class="brand-badge">CDBO</span>
    <div>
      <div class="brand-title" id="hdr-title">ChannelsDB Ontology (CDBO)</div>
      <div class="brand-sub" id="hdr-sub">IDSM-style Interactive RDF/OWL Schema &amp; Instance Explorer</div>
    </div>
  </div>
  <div class="top-tabs">
    <button class="top-tab active" data-view="schema" id="tab-schema">Schema Graph</button>
    <button class="top-tab" data-view="instances" id="tab-instances">Instance RDF Graph</button>
    <button class="top-tab" data-view="sparql" id="tab-sparql">SPARQL Explorer</button>
  </div>
  <div class="header-right">
    <span class="stats-pill" id="hdr-stats"></span>
    <div class="lang-switch">
      <button class="lang-btn active" data-lang="cs">CS</button>
      <button class="lang-btn" data-lang="en">EN</button>
    </div>
  </div>
</header>

<div class="workspace">
  <!-- LEFT SIDEBAR -->
  <aside class="sidebar">
    <div class="search-box">
      <input type="text" id="search-input" placeholder="Hledat třídu, CDBO ID, 2a, p1, Pfam, TCDB..." />
    </div>
    <div class="side-tabs">
      <button class="side-tab active" data-sidetab="tree" id="st-tree">Strom tříd</button>
      <button class="side-tab" data-sidetab="families" id="st-families">Rodiny</button>
      <button class="side-tab" data-sidetab="props" id="st-props">Vlastnosti</button>
    </div>
    <div class="side-content" id="side-content"></div>
  </aside>

  <!-- CENTER VIEWPORT -->
  <main class="viewport">
    <div class="toolbar" id="graph-toolbar">
      <div class="preset-bar" id="preset-bar"></div>
      <div class="controls-bar" id="schema-controls">
        <label class="chk-pill"><input type="checkbox" id="chk-subclass" checked /> subClassOf</label>
        <label class="chk-pill"><input type="checkbox" id="chk-objprop" checked /> Object Properties</label>
        <label class="chk-pill"><input type="checkbox" id="chk-ext" /> External OBO</label>
        <button class="tool-btn" id="btn-zoom-in" title="Zoom in">+</button>
        <button class="tool-btn" id="btn-zoom-out" title="Zoom out">&minus;</button>
        <button class="tool-btn" id="btn-fit">Fit</button>
        <button class="tool-btn" id="btn-relayout">Relayout</button>
      </div>
    </div>

    <div class="canvas-wrap" id="canvas-wrap">
      <svg id="graph-svg" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <marker id="arrow-sub" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b" />
          </marker>
          <marker id="arrow-prop" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#0284c7" />
          </marker>
          <marker id="arrow-inst" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#0f766e" />
          </marker>
        </defs>
        <g id="svg-viewport">
          <g id="svg-edges"></g>
          <g id="svg-nodes"></g>
        </g>
      </svg>
      <div class="graph-hint" id="graph-hint">Kolečko: zoom · Tažení pozadí: posun · Tažení uzlu: přesun · Dvojklik: 1-hop okolí</div>
      <div class="graph-legend" id="graph-legend"></div>
    </div>

    <!-- SPARQL EXPLORER VIEW -->
    <div class="sparql-view" id="sparql-view">
      <div class="sparql-list" id="sparql-list"></div>
      <div class="sparql-main" id="sparql-main"></div>
    </div>
  </main>

  <!-- RIGHT INSPECTOR -->
  <aside class="inspector" id="inspector"></aside>
</div>

<div id="toast"></div>

<script id="cdbo-data" type="application/json">__JSON_DATA__</script>
<script>
(function() {
  "use strict";
  const DATA = JSON.parse(document.getElementById("cdbo-data").textContent);

  const state = {
    lang: "cs",
    view: "schema",      // "schema" | "instances" | "sparql"
    sideTab: "tree",     // "tree" | "families" | "props"
    search: "",
    selectedKind: "class", // "class" | "objProp" | "dataProp" | "instance"
    selectedId: "CDBO_0000010",
    preset: "core",
    showSubClass: true,
    showObjProp: true,
    showExternal: false,
    selectedExampleId: DATA.examples[0] ? DATA.examples[0].id : "",
    selectedInstanceId: "",
    selectedQueryId: DATA.queries[0] ? DATA.queries[0].id : "",
    expandedTree: new Set(["BFO_0000029", "CDBO_0000001", "CDBO_0000010", "CDBO_0000011", "CDBO_0000030", "CDBO_0000700", "CDBO_0000710", "IAO_0000030"]),
    pan: { x: 40, y: 40, scale: 1.0 },
    graphNodes: [],
    graphEdges: [],
    nodeById: new Map(),
  };

  const MOD_MAP = Object.fromEntries(DATA.modules.map(m => [m.id, m]));

  const PRESETS = [
    { id: "core", labelEn: "Core Overview", labelCs: "Přehled jádra", nodes: [
      "CDBO_0000001", "CDBO_0000002", "CDBO_0000007", "CDBO_0000010", "CDBO_0000011", "CDBO_0000030", "CDBO_0000040",
      "CDBO_0000101", "CDBO_0000102", "CDBO_0000105", "CDBO_0000200", "CDBO_0000202", "CDBO_0000210",
      "CDBO_0000300", "CDBO_0000400", "CDBO_0000410", "CDBO_0000600", "CDBO_0000700", "CDBO_0000710", "CDBO_0000750", "CDBO_0000760"
    ]},
    { id: "taxonomy", labelEn: "Void / Tunnel / Pore", labelCs: "Taxonomie cest", nodes: [
      "CDBO_0000001", "CDBO_0000002", "CDBO_0000003", "CDBO_0000004", "CDBO_0000006", "CDBO_0000007", "CDBO_0000008",
      "CDBO_0000010", "CDBO_0000011", "CDBO_0000012", "CDBO_0000013", "CDBO_0000014", "CDBO_0000015", "CDBO_0000016",
      "CDBO_0000017", "CDBO_0000018", "CDBO_0000019", "CDBO_0000020", "CDBO_0000024",
      "CDBO_0000030", "CDBO_0000031", "CDBO_0000032", "CDBO_0000033", "CDBO_0000034", "CDBO_0000035", "CDBO_0000036", "CDBO_0000038", "CDBO_0000040"
    ]},
    { id: "membrane", labelEn: "Membrane & Gating", labelCs: "Membrána & brány", nodes: [
      "CDBO_0000011", "CDBO_0000020", "CDBO_0000021", "CDBO_0000022", "CDBO_0000023", "CDBO_0000024", "CDBO_0000025", "CDBO_0000026",
      "CDBO_0000030", "CDBO_0000031", "CDBO_0000300", "CDBO_0000301", "CDBO_0000302", "CDBO_0000303", "CDBO_0000304",
      "CDBO_0000310", "CDBO_0000311", "CDBO_0000312", "CDBO_0000313",
      "CDBO_0000400", "CDBO_0000401", "CDBO_0000402", "CDBO_0000403", "CDBO_0000404", "CDBO_0000405", "CDBO_0000406", "CDBO_0000410", "CDBO_0000411", "CDBO_0000412"
    ]},
    { id: "dynamics", labelEn: "MD & Ligand Transport", labelCs: "MD & transport ligandů", nodes: [
      "CDBO_0000010", "CDBO_0000200", "CDBO_0000202", "CDBO_0000600", "CDBO_0000601", "CDBO_0000602", "CDBO_0000604", "CDBO_0000605",
      "CDBO_0000700", "CDBO_0000710", "CDBO_0000711", "CDBO_0000712", "CDBO_0000713", "CDBO_0000714", "CDBO_0000715", "CDBO_0000716",
      "CDBO_0000730", "CDBO_0000750", "CDBO_0000751", "CDBO_0000760", "CDBO_0000765"
    ]},
    { id: "ligands", labelEn: "Ligands in Tunnels", labelCs: "Ligandy v tunelech", nodes: [
      "CDBO_0000010", "CDBO_0000011", "CDBO_0000113", "CDBO_0000114", "CDBO_0000115", "CDBO_0000116", "CDBO_0000117", "CDBO_0000118",
      "CDBO_0000202", "CDBO_0000218", "CDBO_0000505", "CDBO_0000506", "CDBO_0000610", "CDBO_0000611", "CDBO_0000612", "CDBO_0000613",
      "CDBO_0000614", "CDBO_0000615", "CDBO_0000616", "CDBO_0000617", "CDBO_0000618", "CDBO_0000710", "CDBO_0000729", "CDBO_0000750",
      "CDBO_0000752", "CDBO_0000753", "CDBO_0000754", "CDBO_0000755", "CDBO_0000756", "CDBO_0000757", "CDBO_0000760", "CDBO_0000768", "CDBO_0000771"
    ]},
    { id: "cyp", labelEn: "CYP Cojocaru", labelCs: "CYP Cojocaru", schemeId: "scheme_cyp_cojocaru" },
    { id: "hld", labelEn: "HLD Tunnels", labelCs: "HLD tunely", schemeId: "scheme_hld_loschmidt" },
    { id: "ion", labelEn: "Ion & AQP", labelCs: "Ionty & AQP", schemeId: "scheme_ion_water_channels" },
    { id: "transp", labelEn: "MFS & ABC", labelCs: "MFS & ABC", schemeId: "scheme_mfs_abc_transporters" },
    { id: "hop1", labelEn: "Selected 1-hop", labelCs: "Okolí (1-hop)" },
    { id: "hop2", labelEn: "Selected 2-hop", labelCs: "Okolí (2-hop)" },
  ];

  function t(en, cs) { return state.lang === "cs" ? (cs || en) : (en || cs); }
  function labelOf(obj) { return t(obj.labelEn, obj.labelCs); }
  function defOf(obj) { return t(obj.defEn, obj.defCs); }
  function toast(msg) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(toast._t);
    toast._t = setTimeout(() => el.classList.remove("show"), 1800);
  }
  function copyText(txt, msg) {
    if (navigator.clipboard) {
      navigator.clipboard.writeText(txt).then(() => toast(msg || "Copied!")).catch(() => toast(txt));
    } else {
      toast(txt);
    }
  }
  function escHtml(s) {
    return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function updateHeader() {
    const c = DATA.meta.counts;
    document.getElementById("hdr-title").textContent = t(DATA.meta.titleEn, DATA.meta.titleCs);
    document.getElementById("hdr-sub").textContent = t(
      "IDSM-style Interactive RDF/OWL Schema, Family Nomenclatures & Instance Explorer",
      "Interaktivní prohlížeč RDF/OWL ontologie, rodinových nomenklatur a příkladů (vzor IDSM / MolMeDB)"
    );
    document.getElementById("hdr-stats").textContent =
      `${c.cdboClasses} ${t("classes", "tříd")} · ${c.objectProperties + c.datatypeProperties} ${t("properties", "vlastností")} · ${c.schemes} ${t("schemes", "schémat")}`;
    document.getElementById("tab-schema").textContent = t("Schema Graph", "Schéma ontologie");
    document.getElementById("tab-instances").textContent = t("Instance RDF Graph", "RDF graf instancí");
    document.getElementById("tab-sparql").textContent = t(`SPARQL Explorer (${c.queries})`, `SPARQL dotazy (${c.queries})`);
    document.getElementById("st-tree").textContent = t("Class Tree", "Strom tříd");
    document.getElementById("st-families").textContent = t("Families", "Rodiny");
    document.getElementById("st-props").textContent = t("Properties", "Vlastnosti");
    document.getElementById("search-input").placeholder = t(
      "Search class, CDBO ID, 2a, p1, Pfam, TCDB...",
      "Hledat třídu, CDBO ID, 2a, p1, Pfam, TCDB..."
    );
    document.getElementById("graph-hint").textContent = t(
      "Wheel: zoom · Drag background: pan · Drag node: move · Double-click: 1-hop neighborhood",
      "Kolečko: zoom · Tažení pozadí: posun · Tažení uzlu: přesun · Dvojklik: 1-hop okolí"
    );
  }

  // ---- SIDEBAR RENDERING ----
  function matchesSearch(cls) {
    const q = state.search.trim().toLowerCase();
    if (!q) return true;
    return [cls.id, cls.oboId, cls.labelEn, cls.labelCs, cls.notation, cls.pfam, cls.tcdb, cls.sse, ...(cls.altLabels || [])]
      .some(v => v && v.toLowerCase().includes(q));
  }

  function renderSidebar() {
    const box = document.getElementById("side-content");
    box.innerHTML = "";

    if (state.sideTab === "tree") {
      if (state.search.trim()) {
        const hits = Object.values(DATA.classes)
          .filter(c => (!c.isExternal || state.showExternal) && matchesSearch(c))
          .slice(0, 120);
        if (!hits.length) {
          box.innerHTML = `<div style="padding:12px;color:var(--text-soft)">${t("No matching classes.", "Žádné odpovídající třídy.")}</div>`;
          return;
        }
        hits.forEach(c => box.appendChild(makeClassRow(c, false, 0)));
        return;
      }

      // Build root nodes: top BFO/IAO/GO/ChEBI roots or CDBO classes without visible parent
      const roots = Object.values(DATA.classes)
        .filter(c => {
          const visParents = c.parents.filter(p => DATA.classes[p] && (!DATA.classes[p].isExternal || state.showExternal));
          if (c.isExternal && !state.showExternal) {
            return c.children.some(ch => DATA.classes[ch] && !DATA.classes[ch].isExternal);
          }
          return visParents.length === 0;
        })
        .sort((a, b) => (a.isExternal === b.isExternal ? a.id.localeCompare(b.id) : (a.isExternal ? 1 : -1)));

      const seen = new Set();
      roots.forEach(r => renderTreeRecursive(box, r, 0, seen));
    } else if (state.sideTab === "families") {
      DATA.schemes.forEach(sc => {
        const members = sc.members.map(id => DATA.classes[id]).filter(c => c && matchesSearch(c));
        if (state.search.trim() && members.length === 0) return;
        const grp = document.createElement("div");
        grp.className = "scheme-group";
        const hdr = document.createElement("div");
        hdr.className = "scheme-hdr";
        hdr.innerHTML = `<span>${escHtml(labelOf(sc))}</span><span class="badge-mini">${members.length}</span>`;
        hdr.onclick = () => {
          state.view = "schema";
          const presetMatch = PRESETS.find(p => p.schemeId === sc.id);
          if (presetMatch) state.preset = presetMatch.id;
          syncTopTabs();
          renderToolbar();
          buildAndRenderGraph();
        };
        grp.appendChild(hdr);
        members.forEach(c => {
          const item = document.createElement("div");
          item.className = "fam-item" + (state.selectedKind === "class" && state.selectedId === c.id ? " selected" : "");
          item.innerHTML = `<span class="notation-pill">${escHtml(c.notation || c.id)}</span><span class="tree-lbl">${escHtml(labelOf(c))}</span>`;
          item.onclick = () => selectClass(c.id, true);
          grp.appendChild(item);
        });
        box.appendChild(grp);
      });
    } else {
      const q = state.search.trim().toLowerCase();
      const renderPropSection = (title, dict, kind) => {
        const list = Object.values(dict).filter(p =>
          !q || [p.id, p.oboId, p.labelEn, p.labelCs].some(v => v && v.toLowerCase().includes(q))
        );
        if (!list.length) return;
        const sec = document.createElement("div");
        sec.className = "scheme-group";
        sec.innerHTML = `<div class="scheme-hdr"><span>${title}</span><span class="badge-mini">${list.length}</span></div>`;
        list.forEach(p => {
          const row = document.createElement("div");
          row.className = "fam-item" + (state.selectedKind === kind && state.selectedId === p.id ? " selected" : "");
          row.innerHTML = `<span class="badge-mini">${escHtml(p.oboId)}</span><span class="tree-lbl">${escHtml(labelOf(p))}</span>`;
          row.onclick = () => {
            state.selectedKind = kind;
            state.selectedId = p.id;
            renderSidebar();
            renderInspector();
            if (state.view === "schema" && kind === "objProp" && p.domain && p.range) {
              state.preset = "hop1";
              state.selectedId = p.id;
              renderSchemaGraph();
            }
          };
          sec.appendChild(row);
        });
        box.appendChild(sec);
      };
      renderPropSection(t("Object Properties", "Objektové vlastnosti"), DATA.objectProperties, "objProp");
      renderPropSection(t("Datatype Properties", "Datové vlastnosti"), DATA.datatypeProperties, "dataProp");
    }
  }

  function makeClassRow(cls, hasKids, depth) {
    const row = document.createElement("div");
    row.className = "tree-row" + (state.selectedKind === "class" && state.selectedId === cls.id ? " selected" : "");
    row.style.paddingLeft = (6 + depth * 12) + "px";

    const tw = document.createElement("span");
    tw.className = "twisty";
    if (hasKids) {
      tw.textContent = state.expandedTree.has(cls.id) ? "▾" : "▸";
      tw.onclick = (e) => {
        e.stopPropagation();
        if (state.expandedTree.has(cls.id)) state.expandedTree.delete(cls.id);
        else state.expandedTree.add(cls.id);
        renderSidebar();
      };
    }

    const mod = MOD_MAP[cls.module] || MOD_MAP.external;
    const dot = document.createElement("span");
    dot.className = "mod-dot";
    dot.style.background = mod.color;

    const lbl = document.createElement("span");
    lbl.className = "tree-lbl";
    lbl.textContent = (cls.notation ? `[${cls.notation}] ` : "") + labelOf(cls);
    lbl.title = `${cls.oboId} — ${labelOf(cls)}`;

    const badge = document.createElement("span");
    badge.className = "badge-mini";
    badge.textContent = cls.id.replace("CDBO_", "");

    row.append(tw, dot, lbl, badge);
    row.onclick = () => selectClass(cls.id, false);
    row.ondblclick = () => focusNeighborhood(cls.id, 1);
    return row;
  }

  function renderTreeRecursive(container, cls, depth, pathSeen) {
    if (pathSeen.has(cls.id)) return;
    const visChildren = cls.children
      .map(id => DATA.classes[id])
      .filter(ch => ch && (!ch.isExternal || state.showExternal));

    container.appendChild(makeClassRow(cls, visChildren.length > 0, depth));
    if (visChildren.length > 0 && state.expandedTree.has(cls.id)) {
      const nextSeen = new Set(pathSeen);
      nextSeen.add(cls.id);
      visChildren.forEach(ch => renderTreeRecursive(container, ch, depth + 1, nextSeen));
    }
  }

  // ---- TOOLBAR & VIEWS ----
  function syncTopTabs() {
    document.querySelectorAll(".top-tab").forEach(btn => {
      btn.classList.toggle("active", btn.dataset.view === state.view);
    });
    const isSparql = state.view === "sparql";
    document.getElementById("graph-toolbar").style.display = isSparql ? "none" : "flex";
    document.getElementById("canvas-wrap").style.display = isSparql ? "none" : "block";
    document.getElementById("sparql-view").style.display = isSparql ? "flex" : "none";
    document.getElementById("schema-controls").style.display = state.view === "schema" ? "flex" : "none";
  }

  function renderToolbar() {
    const bar = document.getElementById("preset-bar");
    bar.innerHTML = "";
    if (state.view === "schema") {
      PRESETS.forEach(p => {
        const btn = document.createElement("button");
        btn.className = "preset-btn" + (state.preset === p.id ? " active" : "");
        btn.textContent = t(p.labelEn, p.labelCs);
        btn.onclick = () => {
          state.preset = p.id;
          renderToolbar();
          buildAndRenderGraph();
        };
        bar.appendChild(btn);
      });
    } else if (state.view === "instances") {
      DATA.examples.forEach(ex => {
        const btn = document.createElement("button");
        btn.className = "preset-btn" + (state.selectedExampleId === ex.id ? " active" : "");
        btn.textContent = ex.title;
        btn.title = ex.subtitle;
        btn.onclick = () => {
          state.selectedExampleId = ex.id;
          state.selectedInstanceId = ex.rootId;
          state.selectedKind = "instance";
          state.selectedId = ex.rootId;
          renderToolbar();
          buildAndRenderGraph();
          renderInspector();
        };
        bar.appendChild(btn);
      });
    }
  }

  // ---- GRAPH SELECTION & DETERMINISTIC LAYERED LAYOUT ----
  function getNeighborhood(centerId, hops) {
    const nodes = new Set([centerId]);
    let frontier = new Set([centerId]);
    for (let h = 0; h < hops; h++) {
      const next = new Set();
      DATA.schemaEdges.forEach(e => {
        if (e.kind === "subClassOf" && !state.showSubClass) return;
        if (e.kind === "objectProperty" && !state.showObjProp) return;
        if (frontier.has(e.source)) {
          const tgt = DATA.classes[e.target];
          if (tgt && (!tgt.isExternal || state.showExternal)) next.add(e.target);
        }
        if (frontier.has(e.target)) {
          const src = DATA.classes[e.source];
          if (src && (!src.isExternal || state.showExternal)) next.add(e.source);
        }
      });
      next.forEach(id => nodes.add(id));
      frontier = next;
    }
    return [...nodes];
  }

  function layoutGraph(nodes, edges, topDown) {
    // Topological layering using subClassOf / parent-child, then spread horizontally
    const idToNode = new Map(nodes.map(n => [n.id, n]));
    const adjOut = new Map(nodes.map(n => [n.id, []]));
    const indeg = new Map(nodes.map(n => [n.id, 0]));

    edges.forEach(e => {
      if (!idToNode.has(e.source) || !idToNode.has(e.target) || e.source === e.target) return;
      // For subClassOf: parent on top (target -> source)
      const u = e.kind === "subClassOf" ? e.target : e.source;
      const v = e.kind === "subClassOf" ? e.source : e.target;
      adjOut.get(u).push(v);
      indeg.set(v, (indeg.get(v) || 0) + 1);
    });

    const layer = new Map();
    const q = [];
    nodes.forEach(n => { if ((indeg.get(n.id) || 0) === 0) { q.push(n.id); layer.set(n.id, 0); } });

    let head = 0;
    while (head < q.length) {
      const u = q[head++];
      const lu = layer.get(u) || 0;
      for (const v of adjOut.get(u) || []) {
        layer.set(v, Math.max(layer.get(v) || 0, lu + 1));
        indeg.set(v, (indeg.get(v) || 1) - 1);
        if (indeg.get(v) <= 0) q.push(v);
      }
    }
    nodes.forEach(n => { if (!layer.has(n.id)) layer.set(n.id, 0); });

    const byLayer = new Map();
    nodes.forEach(n => {
      const l = layer.get(n.id) || 0;
      if (!byLayer.has(l)) byLayer.set(l, []);
      byLayer.get(l).push(n);
    });

    const sortedLayers = [...byLayer.keys()].sort((a, b) => a - b);
    const maxCols = 6;
    let curY = 50;
    const xGap = 225;
    const yGap = 105;

    sortedLayers.forEach(l => {
      const list = byLayer.get(l);
      list.sort((a, b) => a.id.localeCompare(b.id));
      for (let i = 0; i < list.length; i += maxCols) {
        const row = list.slice(i, i + maxCols);
        const totalW = (row.length - 1) * xGap;
        const startX = Math.max(120, 520 - totalW / 2);
        row.forEach((n, idx) => {
          n.x = startX + idx * xGap;
          n.y = curY;
        });
        curY += yGap;
      }
    });
  }

  function buildAndRenderGraph() {
    if (state.view === "schema") {
      renderSchemaGraph();
    } else if (state.view === "instances") {
      renderInstanceGraph();
    }
  }

  function renderSchemaGraph() {
    const presetObj = PRESETS.find(p => p.id === state.preset) || PRESETS[0];
    let nodeIds = [];

    if (presetObj.schemeId) {
      const sc = DATA.schemes.find(s => s.id === presetObj.schemeId);
      const set = new Set(sc ? sc.members : []);
      // Include immediate core parent of top scheme concept
      [...set].forEach(id => {
        (DATA.classes[id]?.parents || []).forEach(p => { if (DATA.classes[p] && !DATA.classes[p].isExternal) set.add(p); });
      });
      nodeIds = [...set];
    } else if (presetObj.id === "hop1" || presetObj.id === "hop2") {
      const hops = presetObj.id === "hop1" ? 1 : 2;
      if (state.selectedKind === "objProp" && DATA.objectProperties[state.selectedId]) {
        const p = DATA.objectProperties[state.selectedId];
        const set = new Set();
        if (p.domain && DATA.classes[p.domain]) getNeighborhood(p.domain, 1).forEach(x => set.add(x));
        if (p.range && DATA.classes[p.range]) getNeighborhood(p.range, 1).forEach(x => set.add(x));
        nodeIds = [...set];
      } else {
        const cid = DATA.classes[state.selectedId] ? state.selectedId : "CDBO_0000010";
        nodeIds = getNeighborhood(cid, hops);
      }
    } else {
      nodeIds = (presetObj.nodes || []).slice();
    }

    const nodeSet = new Set(
      nodeIds.filter(id => DATA.classes[id] && (!DATA.classes[id].isExternal || state.showExternal))
    );

    const nodes = [...nodeSet].map(id => {
      const c = DATA.classes[id];
      const mod = MOD_MAP[c.module] || MOD_MAP.external;
      const lbl = (c.notation ? `[${c.notation}] ` : "") + labelOf(c);
      return {
        id: c.id,
        label: lbl,
        subLabel: c.oboId,
        color: mod.color,
        bg: mod.bg,
        border: mod.border,
        module: c.module,
        w: Math.min(200, Math.max(120, lbl.length * 6.8 + 24)),
        h: 44,
        x: 0,
        y: 0,
      };
    });

    const edges = DATA.schemaEdges
      .filter(e => {
        if (!nodeSet.has(e.source) || !nodeSet.has(e.target)) return false;
        if (e.kind === "subClassOf" && !state.showSubClass) return false;
        if (e.kind === "objectProperty" && !state.showObjProp) return false;
        return true;
      })
      .map(e => ({ ...e, label: t(e.labelEn, e.labelCs) }));

    layoutGraph(nodes, edges, true);
    state.graphNodes = nodes;
    state.graphEdges = edges;
    state.nodeById = new Map(nodes.map(n => [n.id, n]));
    drawSvgGraph("schema");
    fitGraphView();
  }

  function renderInstanceGraph() {
    const ex = DATA.examples.find(e => e.id === state.selectedExampleId) || DATA.examples[0];
    if (!ex) return;

    const nodes = ex.nodes.map(n => {
      const mod = MOD_MAP[n.category] || MOD_MAP.provenance;
      const t0 = n.types[0] ? t(n.types[0].labelEn, n.types[0].labelCs) : "Instance";
      return {
        id: n.id,
        label: n.label,
        subLabel: t0,
        color: mod.color,
        bg: mod.bg,
        border: mod.border,
        module: n.category,
        w: Math.min(215, Math.max(130, Math.max(n.label.length, t0.length) * 6.2 + 24)),
        h: 46,
        x: 0,
        y: 0,
      };
    });

    const edges = ex.edges.map(e => ({
      ...e,
      kind: "instance",
      label: t(e.labelEn, e.labelCs),
    }));

    layoutGraph(nodes, edges, true);
    state.graphNodes = nodes;
    state.graphEdges = edges;
    state.nodeById = new Map(nodes.map(n => [n.id, n]));
    drawSvgGraph("instances");
    fitGraphView();
  }

  function drawSvgGraph(mode) {
    const edgesG = document.getElementById("svg-edges");
    const nodesG = document.getElementById("svg-nodes");
    edgesG.innerHTML = "";
    nodesG.innerHTML = "";

    // Group parallel edges between same pair for slight curve offset
    const pairCounts = new Map();
    state.graphEdges.forEach(e => {
      const k = [e.source, e.target].sort().join("|");
      pairCounts.set(k, (pairCounts.get(k) || 0) + 1);
    });
    const pairIdx = new Map();

    state.graphEdges.forEach((e, idx) => {
      const s = state.nodeById.get(e.source);
      const tgt = state.nodeById.get(e.target);
      if (!s || !tgt) return;

      const k = [e.source, e.target].sort().join("|");
      const total = pairCounts.get(k) || 1;
      const cur = pairIdx.get(k) || 0;
      pairIdx.set(k, cur + 1);
      const offset = total > 1 ? (cur - (total - 1) / 2) * 28 : 0;

      const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
      g.dataset.edgeIdx = idx;

      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      const isSub = e.kind === "subClassOf";
      const isInst = e.kind === "instance";
      path.setAttribute("fill", "none");
      path.setAttribute("stroke", isSub ? "#94a3b8" : (isInst ? "#0f766e" : "#0284c7"));
      path.setAttribute("stroke-width", isSub ? "1.4" : "1.8");
      if (isSub) path.setAttribute("stroke-dasharray", "4 3");
      path.setAttribute("marker-end", isSub ? "url(#arrow-sub)" : (isInst ? "url(#arrow-inst)" : "url(#arrow-prop)"));

      const lblBg = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      lblBg.setAttribute("rx", "4");
      lblBg.setAttribute("fill", "rgba(255,255,255,0.88)");

      const lbl = document.createElementNS("http://www.w3.org/2000/svg", "text");
      lbl.setAttribute("font-size", "10");
      lbl.setAttribute("font-family", "system-ui, sans-serif");
      lbl.setAttribute("text-anchor", "middle");
      lbl.setAttribute("fill", isSub ? "#64748b" : (isInst ? "#0f766e" : "#0369a1"));
      lbl.textContent = e.label;

      g.append(path, lblBg, lbl);
      edgesG.appendChild(g);
      e._el = { path, lbl, lblBg, offset };
    });

    state.graphNodes.forEach(n => {
      const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
      g.style.cursor = "pointer";

      const isSel = n.id === state.selectedId;
      const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      rect.setAttribute("x", -n.w / 2);
      rect.setAttribute("y", -n.h / 2);
      rect.setAttribute("width", n.w);
      rect.setAttribute("height", n.h);
      rect.setAttribute("rx", "9");
      rect.setAttribute("fill", n.bg);
      rect.setAttribute("stroke", isSel ? "#0f172a" : n.color);
      rect.setAttribute("stroke-width", isSel ? "2.6" : "1.5");

      const t1 = document.createElementNS("http://www.w3.org/2000/svg", "text");
      t1.setAttribute("y", "-3");
      t1.setAttribute("text-anchor", "middle");
      t1.setAttribute("font-size", "11.5");
      t1.setAttribute("font-weight", "600");
      t1.setAttribute("fill", "#0f172a");
      t1.textContent = n.label.length > 27 ? n.label.slice(0, 26) + "…" : n.label;

      const t2 = document.createElementNS("http://www.w3.org/2000/svg", "text");
      t2.setAttribute("y", "13");
      t2.setAttribute("text-anchor", "middle");
      t2.setAttribute("font-size", "9.5");
      t2.setAttribute("font-family", "ui-monospace, monospace");
      t2.setAttribute("fill", n.color);
      t2.textContent = n.subLabel.length > 28 ? n.subLabel.slice(0, 27) + "…" : n.subLabel;

      const titleEl = document.createElementNS("http://www.w3.org/2000/svg", "title");
      titleEl.textContent = `${n.label} (${n.subLabel})`;

      g.append(rect, t1, t2, titleEl);
      nodesG.appendChild(g);
      n._el = g;
      n._rect = rect;

      // Drag & click handling
      g.addEventListener("mousedown", (ev) => {
        ev.stopPropagation();
        const startX = ev.clientX, startY = ev.clientY;
        const origX = n.x, origY = n.y;
        let moved = false;

        const onMove = (mv) => {
          const dx = (mv.clientX - startX) / state.pan.scale;
          const dy = (mv.clientY - startY) / state.pan.scale;
          if (Math.abs(dx) > 3 || Math.abs(dy) > 3) moved = true;
          n.x = origX + dx;
          n.y = origY + dy;
          updatePositions();
        };
        const onUp = () => {
          window.removeEventListener("mousemove", onMove);
          window.removeEventListener("mouseup", onUp);
          if (!moved) {
            if (mode === "schema") selectClass(n.id, false);
            else selectInstance(n.id);
          }
        };
        window.addEventListener("mousemove", onMove);
        window.addEventListener("mouseup", onUp);
      });

      g.addEventListener("dblclick", (ev) => {
        ev.stopPropagation();
        if (mode === "schema") focusNeighborhood(n.id, 1);
      });
    });

    updatePositions();
    renderLegend(mode);
  }

  function updatePositions() {
    state.graphNodes.forEach(n => {
      if (n._el) n._el.setAttribute("transform", `translate(${n.x}, ${n.y})`);
    });
    state.graphEdges.forEach(e => {
      if (!e._el) return;
      const s = state.nodeById.get(e.source);
      const tgt = state.nodeById.get(e.target);
      if (!s || !tgt) return;

      const dx = tgt.x - s.x;
      const dy = tgt.y - s.y;
      const dist = Math.hypot(dx, dy) || 1;
      const ux = dx / dist, uy = dy / dist;

      // Clip to node box perimeter
      const padS = Math.min((s.w / 2) / Math.max(0.01, Math.abs(ux)), (s.h / 2) / Math.max(0.01, Math.abs(uy)));
      const padT = Math.min((tgt.w / 2) / Math.max(0.01, Math.abs(ux)), (tgt.h / 2) / Math.max(0.01, Math.abs(uy))) + 4;
      const x1 = s.x + ux * padS, y1 = s.y + uy * padS;
      const x2 = tgt.x - ux * padT, y2 = tgt.y - uy * padT;

      const nx = -uy, ny = ux;
      const cx = (x1 + x2) / 2 + nx * e._el.offset;
      const cy = (y1 + y2) / 2 + ny * e._el.offset;

      e._el.path.setAttribute("d", `M ${x1.toFixed(1)} ${y1.toFixed(1)} Q ${cx.toFixed(1)} ${cy.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}`);

      const mx = 0.25 * x1 + 0.5 * cx + 0.25 * x2;
      const my = 0.25 * y1 + 0.5 * cy + 0.25 * y2;
      e._el.lbl.setAttribute("x", mx.toFixed(1));
      e._el.lbl.setAttribute("y", (my + 3).toFixed(1));
      const bw = Math.max(30, e.label.length * 5.6 + 8);
      e._el.lblBg.setAttribute("x", (mx - bw / 2).toFixed(1));
      e._el.lblBg.setAttribute("y", (my - 7).toFixed(1));
      e._el.lblBg.setAttribute("width", bw.toFixed(1));
      e._el.lblBg.setAttribute("height", "13");
    });
  }

  function applyPanTransform() {
    document.getElementById("svg-viewport").setAttribute(
      "transform", `translate(${state.pan.x}, ${state.pan.y}) scale(${state.pan.scale})`
    );
  }

  function fitGraphView() {
    const wrap = document.getElementById("canvas-wrap");
    if (!state.graphNodes.length || !wrap.clientWidth) return;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    state.graphNodes.forEach(n => {
      minX = Math.min(minX, n.x - n.w / 2);
      maxX = Math.max(maxX, n.x + n.w / 2);
      minY = Math.min(minY, n.y - n.h / 2);
      maxY = Math.max(maxY, n.y + n.h / 2);
    });
    const gw = Math.max(100, maxX - minX + 80);
    const gh = Math.max(100, maxY - minY + 80);
    const scale = Math.min(1.15, Math.min(wrap.clientWidth / gw, wrap.clientHeight / gh));
    state.pan.scale = scale;
    state.pan.x = (wrap.clientWidth - (maxX + minX) * scale) / 2;
    state.pan.y = (wrap.clientHeight - (maxY + minY) * scale) / 2;
    applyPanTransform();
  }

  function renderLegend(mode) {
    const usedMods = new Set(state.graphNodes.map(n => n.module));
    const el = document.getElementById("graph-legend");
    el.innerHTML = DATA.modules
      .filter(m => usedMods.has(m.id))
      .map(m => `<span class="legend-item"><span class="mod-dot" style="background:${m.color}"></span>${escHtml(labelOf(m))}</span>`)
      .join("");
  }

  // ---- SELECTION HANDLERS ----
  function selectClass(cid, switchToSchema) {
    state.selectedKind = "class";
    state.selectedId = cid;
    if (switchToSchema && state.view !== "schema") {
      state.view = "schema";
      syncTopTabs();
      renderToolbar();
    }
    // If selected class is not in current schema graph, switch to 1-hop neighborhood automatically
    if (state.view === "schema") {
      if (!state.nodeById.has(cid)) {
        state.preset = "hop1";
        renderToolbar();
        renderSchemaGraph();
      } else {
        state.graphNodes.forEach(n => {
          if (n._rect) {
            const isSel = n.id === cid;
            n._rect.setAttribute("stroke", isSel ? "#0f172a" : n.color);
            n._rect.setAttribute("stroke-width", isSel ? "2.6" : "1.5");
          }
        });
      }
    }
    renderSidebar();
    renderInspector();
  }

  function focusNeighborhood(cid, hops) {
    state.selectedKind = "class";
    state.selectedId = cid;
    state.view = "schema";
    state.preset = hops === 2 ? "hop2" : "hop1";
    syncTopTabs();
    renderToolbar();
    renderSidebar();
    renderSchemaGraph();
    renderInspector();
  }

  function selectInstance(instId) {
    state.selectedKind = "instance";
    state.selectedId = instId;
    state.selectedInstanceId = instId;
    state.graphNodes.forEach(n => {
      if (n._rect) {
        const isSel = n.id === instId;
        n._rect.setAttribute("stroke", isSel ? "#0f172a" : n.color);
        n._rect.setAttribute("stroke-width", isSel ? "2.6" : "1.5");
      }
    });
    renderInspector();
  }

  // ---- INSPECTOR RENDERING ----
  function renderInspector() {
    const box = document.getElementById("inspector");
    if (state.selectedKind === "class") {
      const c = DATA.classes[state.selectedId] || DATA.classes["CDBO_0000010"];
      const mod = MOD_MAP[c.module] || MOD_MAP.external;
      const outEdges = DATA.schemaEdges.filter(e => e.kind === "objectProperty" && e.source === c.id);
      const inEdges = DATA.schemaEdges.filter(e => e.kind === "objectProperty" && e.target === c.id);
      const sparqlSnippet = `PREFIX cdbo: <https://w3id.org/channelsdb/ontology/>\nPREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\nSELECT ?item ?label WHERE {\n  ?item a/rdfs:subClassOf* cdbo:${c.id} ;\n        rdfs:label ?label .\n}`;

      box.innerHTML = `
        <div class="insp-header">
          <div class="insp-badges">
            <span class="mod-badge" style="background:${mod.bg};color:${mod.color};border-color:${mod.border}">${escHtml(labelOf(mod))}</span>
            <span class="id-badge">${escHtml(c.oboId)}</span>
            ${c.notation ? `<span class="notation-pill">${escHtml(c.notation)}</span>` : ""}
          </div>
          <div class="insp-title">${escHtml(labelOf(c))}</div>
          <div class="insp-alt-title">${escHtml(state.lang === "cs" ? c.labelEn : c.labelCs)}</div>
          <div class="iri-row">
            <span>${escHtml(c.iri)}</span>
            <button class="tool-btn" id="btn-copy-iri">Copy IRI</button>
          </div>
          <div class="insp-actions">
            <button class="btn-primary" id="btn-focus-1hop">${t("Focus 1-hop in Graph", "Zaměřit 1-hop v grafu")}</button>
            <button class="btn-secondary" id="btn-focus-2hop">2-hop</button>
            <button class="btn-secondary" id="btn-copy-sparql">Copy SPARQL</button>
          </div>
        </div>

        <div class="insp-section">
          <div class="insp-sec-title">${t("Definition", "Definice")}</div>
          <div class="def-box">${escHtml(defOf(c) || t("No definition provided.", "Bez definice."))}</div>
          ${c.scopeNoteEn ? `<div class="dl-box">${escHtml(t(c.scopeNoteEn, c.scopeNoteCs))}</div>` : ""}
          ${c.altLabels.length ? `<div style="margin-top:6px;font-size:11px;color:var(--text-soft)"><b>Synonyms:</b> ${escHtml(c.altLabels.join(", "))}</div>` : ""}
        </div>

        ${(c.scheme || c.pfam || c.tcdb || c.sse || c.doi) ? `
        <div class="insp-section">
          <div class="insp-sec-title">${t("Family Nomenclature & Landmarks", "Rodinová nomenklatura & SSE")}</div>
          ${c.sse ? `<div style="margin-bottom:6px"><b>SSE:</b> ${escHtml(c.sse)}</div>` : ""}
          <div class="chip-list">
            ${c.pfam ? `<a class="chip" target="_blank" rel="noopener" href="https://www.ebi.ac.uk/interpro/entry/pfam/${encodeURIComponent(c.pfam)}/">Pfam: ${escHtml(c.pfam)} ↗</a>` : ""}
            ${c.tcdb ? `<a class="chip" target="_blank" rel="noopener" href="https://www.tcdb.org/search/result.php?tc=${encodeURIComponent(c.tcdb)}">TCDB: ${escHtml(c.tcdb)} ↗</a>` : ""}
            ${c.doi ? `<a class="chip" target="_blank" rel="noopener" href="https://doi.org/${encodeURIComponent(c.doi)}">DOI: ${escHtml(c.doi)} ↗</a>` : ""}
          </div>
        </div>` : ""}

        <div class="insp-section">
          <div class="insp-sec-title">${t("OWL Hierarchy & Axioms", "OWL hierarchie & axiomy")}</div>
          ${c.parents.length ? `<div style="margin-bottom:6px"><b>${t("Parents", "Nadtřídy")}:</b><div class="chip-list" style="margin-top:4px">${c.parents.map(p => DATA.classes[p] ? `<span class="chip nav-cls" data-id="${p}">${escHtml(labelOf(DATA.classes[p]))}</span>` : `<span class="chip">${escHtml(p)}</span>`).join("")}</div></div>` : ""}
          ${c.children.length ? `<div style="margin-bottom:6px"><b>${t("Subclasses", "Podtřídy")} (${c.children.length}):</b><div class="chip-list" style="margin-top:4px">${c.children.map(ch => DATA.classes[ch] ? `<span class="chip nav-cls" data-id="${ch}">${escHtml(labelOf(DATA.classes[ch]))}</span>` : "").join("")}</div></div>` : ""}
          ${c.disjointWith.length ? `<div style="margin-bottom:6px"><b>Disjoint with:</b><div class="chip-list" style="margin-top:4px">${c.disjointWith.map(d => DATA.classes[d] ? `<span class="chip nav-cls" data-id="${d}">${escHtml(labelOf(DATA.classes[d]))}</span>` : "").join("")}</div></div>` : ""}
          ${c.equivalentAxiom ? `<div><b>owl:equivalentClass:</b><div class="dl-box">${escHtml(c.equivalentAxiom)}</div></div>` : ""}
          ${c.restrictions.length ? `<div style="margin-top:6px"><b>OWL Restrictions:</b>${c.restrictions.map(r => `<div class="dl-box">${escHtml(r)}</div>`).join("")}</div>` : ""}
        </div>

        ${(outEdges.length || inEdges.length) ? `
        <div class="insp-section">
          <div class="insp-sec-title">${t("Object Property Relations", "Objektové relace")}</div>
          ${outEdges.map(e => `<div class="rel-item"><span>→</span><span class="rel-pred">${escHtml(t(e.labelEn, e.labelCs))}</span><span class="chip nav-cls" data-id="${e.target}">${escHtml(labelOf(DATA.classes[e.target]))}</span></div>`).join("")}
          ${inEdges.map(e => `<div class="rel-item"><span>←</span><span class="chip nav-cls" data-id="${e.source}">${escHtml(labelOf(DATA.classes[e.source]))}</span><span class="rel-pred">${escHtml(t(e.labelEn, e.labelCs))}</span></div>`).join("")}
        </div>` : ""}

        ${c.externalMatches.length ? `
        <div class="insp-section">
          <div class="insp-sec-title">${t("External OBO Cross-References", "Externí OBO mapování")}</div>
          <div class="chip-list">
            ${c.externalMatches.map(m => `<a class="chip" target="_blank" rel="noopener" href="${escHtml(m.olsUrl)}">${escHtml(m.relation)}: ${escHtml(m.curie)} (${escHtml(m.label)}) ↗</a>`).join("")}
          </div>
        </div>` : ""}

        <div class="insp-section">
          <details>
            <summary>${t("Turtle (.ttl) Source", "Zdrojový kód Turtle (.ttl)")}</summary>
            <pre class="code-block" style="margin-top:8px">${escHtml(c.turtle)}</pre>
          </details>
        </div>
      `;

      box.querySelector("#btn-copy-iri").onclick = () => copyText(c.iri, "IRI copied!");
      box.querySelector("#btn-focus-1hop").onclick = () => focusNeighborhood(c.id, 1);
      box.querySelector("#btn-focus-2hop").onclick = () => focusNeighborhood(c.id, 2);
      box.querySelector("#btn-copy-sparql").onclick = () => copyText(sparqlSnippet, "SPARQL snippet copied!");
      box.querySelectorAll(".nav-cls").forEach(el => {
        el.onclick = () => selectClass(el.dataset.id, true);
      });
    } else if (state.selectedKind === "objProp" || state.selectedKind === "dataProp") {
      const isObj = state.selectedKind === "objProp";
      const p = isObj ? DATA.objectProperties[state.selectedId] : DATA.datatypeProperties[state.selectedId];
      if (!p) return;
      box.innerHTML = `
        <div class="insp-header">
          <div class="insp-badges">
            <span class="mod-badge" style="background:#e0f2fe;color:#0369a1">${isObj ? "owl:ObjectProperty" : "owl:DatatypeProperty"}</span>
            <span class="id-badge">${escHtml(p.oboId)}</span>
          </div>
          <div class="insp-title">${escHtml(labelOf(p))}</div>
          <div class="insp-alt-title">${escHtml(state.lang === "cs" ? p.labelEn : p.labelCs)}</div>
          <div class="iri-row"><span>${escHtml(p.iri)}</span><button class="tool-btn" id="btn-copy-piri">Copy IRI</button></div>
        </div>
        <div class="insp-section">
          <div class="insp-sec-title">${t("Definition & Signature", "Definice & signatura")}</div>
          <div class="def-box">${escHtml(defOf(p) || t("No definition provided.", "Bez definice."))}</div>
          <div style="margin-top:8px;display:flex;flex-direction:column;gap:6px">
            <div><b>Domain:</b> ${p.domain && DATA.classes[p.domain] ? `<span class="chip nav-cls" data-id="${p.domain}">${escHtml(labelOf(DATA.classes[p.domain]))}</span>` : `<span class="badge-mini">${escHtml(p.domain || "owl:Thing")}</span>`}</div>
            <div><b>Range:</b> ${p.range && DATA.classes[p.range] ? `<span class="chip nav-cls" data-id="${p.range}">${escHtml(labelOf(DATA.classes[p.range]))}</span>` : `<span class="badge-mini">${escHtml(p.range || "rdfs:Resource")}</span>`}</div>
            ${p.subPropertyOf?.length ? `<div><b>subPropertyOf:</b> ${escHtml(p.subPropertyOf.join(", "))}</div>` : ""}
            ${p.isSymmetric ? `<div><span class="badge-mini">owl:SymmetricProperty</span></div>` : ""}
          </div>
        </div>
        ${p.externalMatches?.length ? `<div class="insp-section">
          <div class="insp-sec-title">${t("External Biological Ontology Mappings", "Mapování na externí biologické ontologie")}</div>
          <div class="chip-list">
            ${p.externalMatches.map(m => `<a class="chip" target="_blank" rel="noopener" href="${escHtml(m.olsUrl)}">${escHtml(m.relation)}: ${escHtml(m.curie)} (${escHtml(m.label)}) ↗</a>`).join("")}
          </div>
        </div>` : ""}
        <div class="insp-section">
          <details open>
            <summary>${t("Turtle (.ttl) Source", "Zdrojový kód Turtle (.ttl)")}</summary>
            <pre class="code-block" style="margin-top:8px">${escHtml(p.turtle)}</pre>
          </details>
        </div>
      `;
      box.querySelector("#btn-copy-piri").onclick = () => copyText(p.iri, "Property IRI copied!");
      box.querySelectorAll(".nav-cls").forEach(el => {
        el.onclick = () => selectClass(el.dataset.id, true);
      });
    } else if (state.selectedKind === "instance") {
      const ex = DATA.examples.find(e => e.id === state.selectedExampleId) || DATA.examples[0];
      const inst = ex?.nodes.find(n => n.id === state.selectedId) || ex?.nodes[0];
      if (!inst) return;
      const outRels = ex.edges.filter(e => e.source === inst.id);
      const inRels = ex.edges.filter(e => e.target === inst.id);
      const nodeMap = new Map(ex.nodes.map(n => [n.id, n]));

      box.innerHTML = `
        <div class="insp-header">
          <div class="insp-badges">
            <span class="mod-badge" style="background:#ccfbf1;color:#0f766e">RDF Instance</span>
            <span class="id-badge">${escHtml(inst.id)}</span>
          </div>
          <div class="insp-title">${escHtml(inst.label)}</div>
          <div class="iri-row"><span>${escHtml(inst.iri)}</span><button class="tool-btn" id="btn-copy-iiri">Copy URI</button></div>
        </div>
        <div class="insp-section">
          <div class="insp-sec-title">rdf:type (${t("Click to inspect in Schema", "Klikni pro přechod do schématu")})</div>
          <div class="chip-list">
            ${inst.types.map(tp => `<span class="chip nav-cls" data-id="${tp.id}">${escHtml(t(tp.labelEn, tp.labelCs))} (${escHtml(tp.id)})</span>`).join("")}
          </div>
        </div>
        ${inst.literals.length ? `
        <div class="insp-section">
          <div class="insp-sec-title">${t("Data Properties", "Datové hodnoty")}</div>
          ${inst.literals.map(lit => `<div class="rel-item"><span class="rel-pred">${escHtml(t(lit.labelEn, lit.labelCs))}:</span> <span>${escHtml(lit.value)}</span></div>`).join("")}
        </div>` : ""}
        <div class="insp-section">
          <div class="insp-sec-title">${t("RDF Links", "RDF vazby")}</div>
          ${outRels.map(e => `<div class="rel-item"><span>→</span><span class="rel-pred">${escHtml(t(e.labelEn, e.labelCs))}</span><span class="chip nav-inst" data-id="${e.target}">${escHtml(nodeMap.get(e.target)?.label || e.target)}</span></div>`).join("")}
          ${inRels.map(e => `<div class="rel-item"><span>←</span><span class="chip nav-inst" data-id="${e.source}">${escHtml(nodeMap.get(e.source)?.label || e.source)}</span><span class="rel-pred">${escHtml(t(e.labelEn, e.labelCs))}</span></div>`).join("")}
        </div>
      `;
      box.querySelector("#btn-copy-iiri").onclick = () => copyText(inst.iri, "Instance URI copied!");
      box.querySelectorAll(".nav-cls").forEach(el => {
        el.onclick = () => selectClass(el.dataset.id, true);
      });
      box.querySelectorAll(".nav-inst").forEach(el => {
        el.onclick = () => selectInstance(el.dataset.id);
      });
    }
  }

  // ---- SPARQL EXPLORER ----
  function renderSparqlExplorer() {
    const list = document.getElementById("sparql-list");
    const main = document.getElementById("sparql-main");
    list.innerHTML = "";
    DATA.queries.forEach(q => {
      const card = document.createElement("div");
      card.className = "cq-card" + (q.id === state.selectedQueryId ? " active" : "");
      card.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center"><span class="id-badge">${escHtml(q.id)}</span><span class="badge-mini">${q.rows.length} rows</span></div><div style="margin-top:4px;font-weight:600;font-size:12px">${escHtml(q.title)}</div>`;
      card.onclick = () => {
        state.selectedQueryId = q.id;
        renderSparqlExplorer();
      };
      list.appendChild(card);
    });

    const cur = DATA.queries.find(q => q.id === state.selectedQueryId) || DATA.queries[0];
    if (!cur) return;
    main.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:10px">
        <div>
          <span class="id-badge">${escHtml(cur.id)}</span>
          <span style="font-size:15px;font-weight:700;margin-left:6px">${escHtml(cur.title)}</span>
        </div>
        <button class="btn-primary" id="btn-copy-cq">Copy SPARQL</button>
      </div>
      <pre class="code-block">${escHtml(cur.sparql)}</pre>
      <div style="font-weight:600;font-size:12px;color:var(--text-muted)">${t("Pre-executed Results on Golden Benchmark Graph", "Výsledky nad referenčním znalostním grafem")} (${cur.rows.length}):</div>
      <div style="overflow-x:auto">
        <table class="res-table">
          <thead><tr>${cur.columns.map(c => `<th>?${escHtml(c)}</th>`).join("")}</tr></thead>
          <tbody>${cur.rows.map(r => `<tr>${r.map(v => `<td>${escHtml(v)}</td>`).join("")}</tr>`).join("")}</tbody>
        </table>
      </div>
    `;
    main.querySelector("#btn-copy-cq").onclick = () => copyText(cur.sparql, "SPARQL copied!");
  }

  // ---- CANVAS PAN & ZOOM ----
  const svg = document.getElementById("graph-svg");
  svg.addEventListener("wheel", (ev) => {
    ev.preventDefault();
    const rect = svg.getBoundingClientRect();
    const mx = ev.clientX - rect.left;
    const my = ev.clientY - rect.top;
    const factor = ev.deltaY < 0 ? 1.12 : 0.89;
    const newScale = Math.min(2.6, Math.max(0.25, state.pan.scale * factor));
    state.pan.x = mx - ((mx - state.pan.x) / state.pan.scale) * newScale;
    state.pan.y = my - ((my - state.pan.y) / state.pan.scale) * newScale;
    state.pan.scale = newScale;
    applyPanTransform();
  }, { passive: false });

  svg.addEventListener("mousedown", (ev) => {
    svg.classList.add("dragging");
    const sx = ev.clientX, sy = ev.clientY;
    const ox = state.pan.x, oy = state.pan.y;
    const onMove = (mv) => {
      state.pan.x = ox + (mv.clientX - sx);
      state.pan.y = oy + (mv.clientY - sy);
      applyPanTransform();
    };
    const onUp = () => {
      svg.classList.remove("dragging");
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  });

  // ---- EVENT BINDINGS ----
  document.querySelectorAll(".top-tab").forEach(btn => {
    btn.onclick = () => {
      state.view = btn.dataset.view;
      syncTopTabs();
      renderToolbar();
      if (state.view === "instances") {
        const ex = DATA.examples.find(e => e.id === state.selectedExampleId) || DATA.examples[0];
        if (ex) {
          state.selectedKind = "instance";
          state.selectedId = ex.rootId;
        }
        buildAndRenderGraph();
        renderInspector();
      } else if (state.view === "schema") {
        if (state.selectedKind === "instance") {
          state.selectedKind = "class";
          state.selectedId = "CDBO_0000010";
        }
        buildAndRenderGraph();
        renderInspector();
      } else {
        renderSparqlExplorer();
      }
    };
  });

  document.querySelectorAll(".side-tab").forEach(btn => {
    btn.onclick = () => {
      state.sideTab = btn.dataset.sidetab;
      document.querySelectorAll(".side-tab").forEach(b => b.classList.toggle("active", b === btn));
      renderSidebar();
    };
  });

  document.querySelectorAll(".lang-btn").forEach(btn => {
    btn.onclick = () => {
      state.lang = btn.dataset.lang;
      document.querySelectorAll(".lang-btn").forEach(b => b.classList.toggle("active", b === btn));
      updateHeader();
      renderToolbar();
      renderSidebar();
      buildAndRenderGraph();
      renderInspector();
      if (state.view === "sparql") renderSparqlExplorer();
    };
  });

  document.getElementById("search-input").addEventListener("input", (ev) => {
    state.search = ev.target.value;
    renderSidebar();
  });
  document.getElementById("chk-subclass").onchange = (ev) => { state.showSubClass = ev.target.checked; buildAndRenderGraph(); };
  document.getElementById("chk-objprop").onchange = (ev) => { state.showObjProp = ev.target.checked; buildAndRenderGraph(); };
  document.getElementById("chk-ext").onchange = (ev) => { state.showExternal = ev.target.checked; renderSidebar(); buildAndRenderGraph(); };
  document.getElementById("btn-zoom-in").onclick = () => { state.pan.scale = Math.min(2.6, state.pan.scale * 1.18); applyPanTransform(); };
  document.getElementById("btn-zoom-out").onclick = () => { state.pan.scale = Math.max(0.25, state.pan.scale * 0.85); applyPanTransform(); };
  document.getElementById("btn-fit").onclick = () => fitGraphView();
  document.getElementById("btn-relayout").onclick = () => buildAndRenderGraph();

  // ---- INIT ----
  updateHeader();
  syncTopTabs();
  renderToolbar();
  renderSidebar();
  buildAndRenderGraph();
  renderInspector();
})();
</script>
</body>
</html>
"""


def main() -> int:
    ont_dir = Path(__file__).resolve().parent.parent
    data = extract_ontology_data(ont_dir)
    json_payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = HTML_TEMPLATE.replace("__JSON_DATA__", json_payload)

    out_path = ont_dir / "viewer" / "index.html"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")

    c = data["meta"]["counts"]
    print(
        f"[OK] Built {out_path} ({out_path.stat().st_size:,} bytes): "
        f"{c['cdboClasses']} CDBO classes (+{c['totalClasses'] - c['cdboClasses']} external), "
        f"{c['objectProperties']} object props, {c['datatypeProperties']} datatype props, "
        f"{c['schemes']} schemes, {c['examples']} instance graphs, {c['queries']} SPARQL CQs."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
