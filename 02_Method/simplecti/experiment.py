"""Integrate the research routines independently of batch storage.

The researcher supplies the inference client through the session argument.
The profiles share the inventory, and each profile runs in its own context.
"""
from copy import deepcopy
from hashlib import sha256
from importlib import import_module, util
from pathlib import Path
import json

from . import (
    claims, retrieval, lexical_channel, verbatim_quotation, quotations,
    coverage_review, comparison, eligibility, evidence, expressions,
    index, inference, isolation, normalization, evidence_normalization,
    references, rubric, segmentation, session as progress,
)

ROOT = Path(__file__).resolve().parent
INPUTS = ROOT.parents[1] / "01_Inputs" / "Glossary"
PARAMETERS = json.loads((ROOT.parent / "Parameters.json").read_bytes())
PROFILES = {"strategic": "strategic_profile_r58", "operational": "operational_profile",
          "tactical": "tactical_profile", "technical": "technical_profile"}


def _load_isolated(name):
    """Each profile has a separate namespace and its own criteria."""
    spec = util.spec_from_file_location(__package__ + "." + name, ROOT / (name + ".py"))
    module = util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _engine():
    e = _load_isolated("inventory")
    e.E06 = vars(inference)
    e.GRADE = vars(rubric)
    for field in ("LANG", "MODEL", "DIGEST", "OPTIONS", "BASE", "K", "BATCH",
                  "COMPLETE", "FAILED", "validate_references"):
        setattr(e, field, getattr(inference, field))
    return e


class _Context:
    private_inputs = staticmethod(isolation.private_inputs)

    @staticmethod
    def runtime(root, pins):
        return _engine(), verbatim_quotation

    @staticmethod
    def load(path, label):
        return import_module("." + path.stem, __package__)


def _build_inventory(e, client, shared):
    source = shared["source"]
    payload = {"original": source, "profiles": list(lexical_channel.PROFILES)}
    start = len(shared["generation_log"])
    def parse_inventory(obj):
        return e.validate_inventory(obj, source)
    try:
        return e.call(client, shared, "semantic_inventory", e.INVENTORY_SYSTEM,
                      payload, e.INVENTORY_SCHEMA, parse_inventory)
    except ValueError as error:
        if str(error) != coverage_review.ERROR:
            raise
        records = shared["generation_log"][start:]
        obj = coverage_review.pairs_checked(e, records, e.INVENTORY_SYSTEM, payload,
                                      e.INVENTORY_SCHEMA)
        if obj is None:
            raise
        return coverage_review.review(e, client, shared, obj, payload, e.INVENTORY_SCHEMA,
                                parse_inventory, {}, lambda: None)


def prepare(case_id, source, session):
    """Build the inventory and concept set for an English source message."""
    e = _engine()
    r = index.Retriever(INPUTS)
    methods = {"e01": vars(retrieval), "e03": vars(expressions),
               "e04r2": vars(evidence), "e05": vars(references)}
    row = {"source": source, "source_sha256": sha256(source.encode("utf-8")).hexdigest(),
             "article_reference": None}
    client = progress.ProgressSession(session, case_id)
    data = e.rag_case(client, methods, r, vars(segmentation), {}, case_id,
                       row, "strategic", False, {"version": PARAMETERS["ollama"]},
                       deepcopy(PARAMETERS))
    if data["status"] != e.COMPLETE:
        raise RuntimeError(data["errors"])
    keys = json.loads((INPUTS / "lexical_keys.json").read_bytes())
    before = list(data["supported_concept_ids"])
    data["experiment"] = lexical_channel.VERSION
    additions = lexical_channel.append_key_channel(e, methods, r, data, keys,
                                               normalization.normalize, client)
    for cid, rec in data["concepts"].items():
        rec.pop("guidance", None)
        rec["guidance_by_profile"] = r.original[cid]["records"][e.LANG]["guidance"]
    data["current_stage"] = "semantic_inventory"
    data["semantic_inventory"] = _build_inventory(e, client, data)
    deliveries = {p: e.knowledge(data, r, p) for p in PROFILES}
    data["current_stage"] = "finished"
    return {"hybrid_common": data, "confirmed_glossary_delivery": deliveries,
            "augmentation": additions, "comparison": {"live_baseline_supported": before,
            "hybrid_supported": data["supported_concept_ids"]}}


def generate(preparation, profile, session):
    """Generate, assess, and select a message for one of the four audiences."""
    if profile not in PROFILES:
        raise ValueError("Unknown profile")
    shared = preparation["hybrid_common"]
    reference = {k: shared[k] for k in ("cve_id", "source", "source_sha256", "configuration")}
    rules = _load_isolated("preservation")
    grounding = _load_isolated("grounding")
    rules.PROFILE = grounding.PROFILE = profile
    workflow = import_module(".generation_" + profile, __package__)
    code = import_module("." + PROFILES[profile], __package__)
    context = {"r4": vars(rules), "r33": vars(grounding), "r32": vars(claims),
                "r2": dict(vars(eligibility)), "dispatcher": _Context(),
                "runner": vars(progress), "h": vars(lexical_channel)}
    if profile != "strategic":
        workflow.configure_profile(context)
    components = {"ctx": context, "root": ROOT, "code": vars(code),
                   "r1": vars(evidence_normalization), "r2": vars(comparison),
                   "rev": vars(quotations), "resources": (index.Retriever(INPUTS),)}
    return getattr(workflow, profile)(components, preparation, reference, session, None)
