"""Field-value and endpoint comparisons. Person IDs are local, not cross-rater IDs."""
from collections import Counter
from .analysis import analyze
from .validate import ATTRS


def compare(vlm_dataset, human_dataset):
    if vlm_dataset.get("source") != "VLM" or human_dataset.get("source") != "HUMAN":
        raise ValueError("VLM_AND_HUMAN_REQUIRED")
    if vlm_dataset.get("data_kind") != human_dataset.get("data_kind"):
        raise ValueError("CANNOT_MIX_REAL_SYNTHETIC")
    v, h = analyze(vlm_dataset), analyze(human_dataset)
    vr, hr = ({r["image_id"]:r for r in result["rows"]} for result in (v,h))
    vo, ho = ({r["image_id"]:r["observation"] for r in result["observations"]} for result in (v,h))
    ids = sorted(set(vr) & set(hr))
    for image_id in ids:
        if vr[image_id]["image_sha256"].upper() != hr[image_id]["image_sha256"].upper():
            raise ValueError("PAIRED_IMAGE_HASH_MISMATCH: " + image_id)
        if vr[image_id]["condition"] != hr[image_id]["condition"]:
            raise ValueError("PAIRED_CONDITION_MISMATCH: " + image_id)
    fields = [*ATTRS,"Character_Count","Foreign_Figure_Present","Spatial_Relationship","Background_Between","Target_Assignment.X","Target_Assignment.Y"]
    result={"data_kind":vlm_dataset["data_kind"], "protocol_version":vlm_dataset["protocol_version"],
            "paired_images":len(ids), "vlm_only_ids":sorted(set(vr)-set(hr)), "human_only_ids":sorted(set(hr)-set(vr)),
            "by_condition":[], "scope":"observed field-value agreement; not independent accuracy certification; local person IDs are not compared"}
    for condition in sorted({vr[i]["condition"] for i in ids}):
        group=[i for i in ids if vr[i]["condition"]==condition]
        usable=[i for i in group if vr[i]["record_status"]==hr[i]["record_status"]=="usable"]
        field_results=[]
        for field in fields:
            def value(obj):
                if field.startswith("Target_Assignment."):
                    return obj["Target_Assignment"][field[-1]]["status"]
                x=obj[field]["value"]
                return "uncertain" if x is None else str(x)
            pairs=Counter((value(vo[i]),value(ho[i])) for i in usable)
            n=sum(pairs.values());agreement=sum(count for (a,b),count in pairs.items() if a==b)
            binary=sum(count for (a,b),count in pairs.items() if a in {"yes","no"} and b in {"yes","no"})
            binary_same=sum(count for (a,b),count in pairs.items() if a==b and a in {"yes","no"})
            field_results.append({"field":field, "n_paired_usable":n, "n_agree":agreement,
                "agreement_rate":agreement/n if n else None, "n_yes_no_pair":binary,
                "yes_no_agreement_rate":binary_same/binary if binary else None,
                "n_vlm_uncertain":sum(c for (a,b),c in pairs.items() if a=="uncertain"),
                "n_human_uncertain":sum(c for (a,b),c in pairs.items() if b=="uncertain"),
                "n_vlm_na":sum(c for (a,b),c in pairs.items() if a=="not_applicable"),
                "n_human_na":sum(c for (a,b),c in pairs.items() if b=="not_applicable"),
                "confusion":[{"vlm":a,"human":b,"n":c} for (a,b),c in sorted(pairs.items())]})
        endpoints={}
        for name in ("attribute","spatial"):
            key=name+"_endpoint_value"
            eligible=[i for i in group if vr[i][key] is not None and hr[i][key] is not None]
            cells=Counter((vr[i][key],hr[i][key]) for i in eligible)
            endpoints[name]={"n_paired_binary":len(eligible), "n_agree":sum(c for (a,b),c in cells.items() if a==b),
                "confusion":[{"vlm":a,"human":b,"n":cells[a,b]} for a,b in ((1,1),(1,0),(0,1),(0,0))],
                "excluded":[{"image_id":i,"vlm_status":vr[i][name+"_endpoint_status"],"human_status":hr[i][name+"_endpoint_status"]} for i in group if i not in eligible]}
        result["by_condition"].append({"condition":condition,"n_paired":len(group),"n_both_usable":len(usable),
            "n_both_in_D":sum(vr[i]["in_D"] and hr[i]["in_D"] for i in group),
            "field_record_exclusions":[{"image_id":i,"vlm_record_status":vr[i]["record_status"],"human_record_status":hr[i]["record_status"]} for i in group if i not in usable],
            "fields":field_results,"endpoints":endpoints})
    return result
