"""Only translates explicit human menu choices; never fills blanks or repairs answers."""
from copy import deepcopy
from .common import SPEC, read_json


def to_observation(answers):
    mapping = read_json(SPEC / "human/field_mapping_v0.4.json")
    if not isinstance(answers, dict):
        raise ValueError("HUMAN_OBJECT_REQUIRED")
    obj = deepcopy(answers)
    if set(obj) != set(mapping["fields"]):
        raise ValueError("HUMAN_FIELDS_INCOMPLETE_OR_EXTRA")
    for field, rule in mapping["fields"].items():
        if rule["options"] is not None:
            if not isinstance(obj[field], dict) or obj[field].get("value") not in rule["options"]:
                raise ValueError("HUMAN_UNANSWERED_OR_INVALID: " + field)
            obj[field]["value"] = rule["options"][obj[field]["value"]]
    if not isinstance(obj["Target_Assignment"], dict) or set(obj["Target_Assignment"]) != {"X", "Y"}:
        raise ValueError("HUMAN_IDENTITY_INCOMPLETE")
    for target in "XY":
        item = obj["Target_Assignment"][target]
        if not isinstance(item, dict) or item.get("status") not in mapping["assignment_options"]:
            raise ValueError("HUMAN_IDENTITY_UNANSWERED")
        item["status"] = mapping["assignment_options"][item["status"]]
    if not isinstance(obj["Character_Count"],dict):
        raise ValueError("HUMAN_COUNT_INCOMPLETE")
    if obj["Character_Count"].get("value") == "无法确定":
        obj["Character_Count"]["value"] = None
    elif type(obj["Character_Count"].get("value")) is not int or obj["Character_Count"]["value"] < 0:
        raise ValueError("HUMAN_COUNT_UNANSWERED_OR_INVALID")
    return obj
