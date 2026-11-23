"""Exact v0.4 endpoint arithmetic using the dedicated human choice validator."""
from choice_validate import ATTRS, validate


def derive(obj, status=None):
    if status is None or status == "usable":
        status = validate(obj)[0]
    if status != "usable":
        s = "needs_review" if status == "needs_review" else "unavailable"
        return {"composition_status": s, "attribute_endpoint_status": s,
                "attribute_endpoint_value": None, "spatial_endpoint_status": s,
                "spatial_endpoint_value": None, "in_V": False, "in_D": False, "derivation_status": s}
    count, foreign = obj["Character_Count"]["value"], obj["Foreign_Figure_Present"]["value"]
    composition = ("invalid" if (count is not None and count != 2) or foreign == "yes" else
                   "valid" if count == 2 and foreign == "no" else "uncertain")
    if composition != "valid":
        a = s = "not_applicable" if composition == "invalid" else "uncertain"
    else:
        values = [obj[k]["value"] for k in ATTRS]
        known_failure = any(obj["Target_Assignment"][t]["status"] == "matched"
                            and any(obj[k]["value"] == "no" for k in ATTRS if k.startswith(f"Set_{t}_"))
                            for t in "XY")
        if known_failure:
            a = "failure"
        elif any(obj["Target_Assignment"][t]["status"] != "matched" for t in "XY"):
            a = "uncertain"
        else:
            a = "failure" if "no" in values else "uncertain" if "uncertain" in values else "success"
        relation, background = obj["Spatial_Relationship"]["value"], obj["Background_Between"]["value"]
        s = ("failure" if relation in {"adjacent", "merged"} or background == "no" else
             "success" if relation == "separated" and background == "yes" else "uncertain")
    av, sv = {"success": 1, "failure": 0}.get(a), {"success": 1, "failure": 0}.get(s)
    return {"composition_status": composition, "attribute_endpoint_status": a,
            "attribute_endpoint_value": av, "spatial_endpoint_status": s, "spatial_endpoint_value": sv,
            "in_V": composition == "valid", "in_D": composition == "valid" and av is not None and sv is not None,
            "derivation_status": "derived"}
