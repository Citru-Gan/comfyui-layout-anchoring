"""Image-level accounting; paired estimates on D; conservative bounds on fixed V."""
from itertools import product


def summarize(rows):
    if len({(r["run_id"], r["data_kind"], r["source"], r["source_id"], r["protocol_version"]) for r in rows}) > 1:
        raise ValueError("MIXED_RUN_OR_SOURCE")
    if len({r["image_id"] for r in rows}) != len(rows):
        raise ValueError("DUPLICATE_IMAGE_ID")
    summaries, bounds = [], []
    for condition in sorted({r["condition"] for r in rows}):
        rr = [r for r in rows if r["condition"] == condition]
        v = [r for r in rr if r["in_V"]]
        d = [r for r in rr if r["in_D"]]
        N, V, D = len(rr), len(v), len(d)
        pending = any(r["record_status"] in {"parse_error", "schema_error", "needs_review"} or
                      r["transport_status"] == "not_attempted" for r in rr)
        base = {"data_kind": rr[0]["data_kind"], "source": rr[0]["source"], "source_id": rr[0]["source_id"],
                "protocol_version": rr[0]["protocol_version"], "run_id": rr[0]["run_id"], "condition": condition,
                "publication_status": "provisional" if pending else ("synthetic_complete" if rr[0]["data_kind"] == "SYNTHETIC" else "evaluation_complete_not_human_validated"),
                "V": V, "D": D}
        s = dict(base, N_total=N, N_attempted_images=sum(r["transport_status"] != "not_attempted" for r in rr),
                 N_returned_images=sum(r["transport_status"] == "returned" for r in rr),
                 N_usable=sum(r["record_status"] == "usable" for r in rr),
                 D_over_V=D/V if V else None, D_over_N_total=D/N,
                 N_usable_over_N_total=sum(r["record_status"] == "usable" for r in rr)/N)
        for status in ("not_attempted", "refused", "timeout", "transport_error", "image_unavailable"):
            s["N_" + status] = sum(r["transport_status"] == status for r in rr)
        for status in ("parse_error", "schema_error", "needs_review"):
            s["N_" + status] = sum(r["record_status"] == status for r in rr)
        for status in ("valid", "invalid", "uncertain", "unavailable", "needs_review"):
            s["N_composition_" + status] = sum(r["composition_status"] == status for r in rr)
        for name, key in (("A", "attribute"), ("S", "spatial")):
            for status in ("success", "failure", "uncertain"):
                s[f"N_{name}_{status}_V"] = sum(r[key + "_endpoint_status"] == status for r in v)
        cells = [sum((r["attribute_endpoint_value"], r["spatial_endpoint_value"]) == (a, t) for r in d)
                 for a, t in ((1, 1), (1, 0), (0, 1), (0, 0))]
        s.update(attribute_success_rate_D=(cells[0]+cells[1])/D if D else None,
                 spatial_success_rate_D=(cells[0]+cells[2])/D if D else None,
                 difference_pp_D=100*(cells[1]-cells[2])/D if D else None)
        reasons = (["V=0: fixed-V bounds unavailable"] if not V else []) + (["D=0: paired estimates unavailable"] if not D else [])
        s["not_computable_reason"] = "; ".join(reasons) or None
        b = dict(base, **dict(zip(("n11", "n10", "n01", "n00"), cells)),
                 difference_pp_D=s["difference_pp_D"], not_computable_reason=s["not_computable_reason"],
                 bounds_scope="fixed known-valid V; uncertain endpoints only; sensitivity bounds, not confidence intervals")
        for label, name in (("attribute", "A"), ("spatial", "S")):
            b[label + "_lower_rate_V"] = s[f"N_{name}_success_V"]/V if V else None
            b[label + "_upper_rate_V"] = (s[f"N_{name}_success_V"]+s[f"N_{name}_uncertain_V"])/V if V else None
        differences = []
        for r in v:
            a, t = r["attribute_endpoint_value"], r["spatial_endpoint_value"]
            vals = [x-y for x, y in product([0, 1] if a is None else [a], [0, 1] if t is None else [t])]
            differences.append((min(vals), max(vals)))
        b["difference_lower_pp_V"] = 100*sum(x[0] for x in differences)/V if V else None
        b["difference_upper_pp_V"] = 100*sum(x[1] for x in differences)/V if V else None
        # Mutually exclusive accounting partition (returned is an enclosing count).
        partition = sum(s["N_" + x] for x in ("not_attempted", "refused", "timeout", "transport_error", "image_unavailable",
                        "parse_error", "schema_error", "needs_review", "usable"))
        if partition != N or sum(cells) != D:
            raise AssertionError("IMAGE_ACCOUNTING_FAILURE")
        summaries.append(s)
        bounds.append(b)
    return summaries, bounds
