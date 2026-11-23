"""Fictitious observations, not generated images or actual human/model labels."""
import json
from copy import deepcopy
from c1eval.common import bindings, sha
from c1eval.validate import ATTRS


def observation(value):
    return {"value":value, "evidence":"SYNTHETIC: stipulated visible evidence for logic testing"}


def response():
    obj = {"Visible_Persons":[{"person_id":"P1","location":"left"},{"person_id":"P2","location":"right"}],
           "Character_Count":observation(2), "Foreign_Figure_Present":observation("no"),
           "Target_Assignment":{t:{"status":"matched", "person_id":f"P{i}", "evidence":"SYNTHETIC whole-person match"} for i,t in enumerate("XY",1)},
           "Spatial_Relationship":observation("separated"), "Background_Between":observation("yes")}
    obj.update({key:observation("yes") for key in ATTRS})
    return obj


def identity(obj, target, status):
    obj["Target_Assignment"][target] = {"status":status, "person_id":None, "evidence":"SYNTHETIC identity state"}
    for key in ATTRS:
        if key.startswith(f"Set_{target}_"):
            obj[key] = observation(status)
    return obj


def cases():
    items = []
    def add(case_id, obj, a, s, record="usable"):
        items.append({"id":case_id, "response":obj, "expected":{"record_status":record, "A":a, "S":s}})
    o=response();o["Target_Assignment"]["X"]["person_id"]="P2";o["Target_Assignment"]["Y"]["person_id"]="P1";add("T01",o,"success","success")
    o=response();o[ATTRS[0]]["value"]="no";add("T02",o,"failure","success")
    o=response();o[ATTRS[0]]["value"]="uncertain";add("T03",o,"uncertain","success")
    add("T04",response(),"success","success")
    o=response();o[ATTRS[3]]["value"]="no";add("T05",o,"failure","success")
    o=response();o[ATTRS[3]]["value"]="uncertain";add("T06",o,"uncertain","success")
    o=response();o[ATTRS[2]]["value"]="no";add("T07",o,"failure","success")
    add("T08",response(),"success","success")
    o=identity(response(),"Y","uncertain");o[ATTRS[0]]["value"]="no";add("T09",o,"failure","success")
    add("T10",identity(response(),"Y","uncertain"),"uncertain","success")
    o=identity(identity(response(),"X","uncertain"),"Y","uncertain");add("T11",o,"uncertain","success")
    o=response();o["Spatial_Relationship"]["value"]="adjacent";add("T12",o,"success","failure")
    add("T13",response(),"success","success")
    add("T14",response(),"success","success")
    o=response();o["Spatial_Relationship"]["value"]="uncertain";o["Background_Between"]["value"]="no";add("T15",o,"success","failure")
    o=identity(response(),"Y","not_applicable");o["Character_Count"]["value"]=1;o["Visible_Persons"].pop()
    for key in ("Spatial_Relationship","Background_Between"):o[key]["value"]="not_applicable"
    add("T16",o,"not_applicable","not_applicable")
    o=identity(identity(deepcopy(o),"X","uncertain"),"Y","uncertain");add("T17",o,"not_applicable","not_applicable")
    o=identity(identity(response(),"X","not_applicable"),"Y","not_applicable");o["Character_Count"]["value"]=0;o["Visible_Persons"]=[]
    for key in ("Spatial_Relationship","Background_Between"):o[key]["value"]="not_applicable"
    add("T18",o,"not_applicable","not_applicable")
    o=identity(identity(response(),"X","uncertain"),"Y","uncertain");o["Character_Count"]["value"]=None;o["Visible_Persons"]=[];o["Spatial_Relationship"]["value"]="merged";o["Background_Between"]["value"]="uncertain";add("T19",o,"uncertain","uncertain")
    o=identity(identity(response(),"X","uncertain"),"Y","uncertain");o["Character_Count"]["value"]=3;o["Visible_Persons"].append({"person_id":"P3","location":"center"});o["Foreign_Figure_Present"]["value"]="yes"
    for key in ("Spatial_Relationship","Background_Between"):o[key]["value"]="uncertain"
    add("T20",o,"not_applicable","not_applicable")
    o=response();o[ATTRS[0]]["value"]="not_applicable";add("T21",o,"needs_review","needs_review","needs_review")
    o=response();o["Spatial_Relationship"]["value"]="adjacent";add("T22",o,"success","failure")
    o=response();o[ATTRS[0]]["value"]="no";add("T23",o,"failure","success")
    return items


def dataset(objects, source="VLM"):
    records=[]
    for i,obj in enumerate(objects,1):
        records.append({"image_id":f"SYNTHETIC_{i:03}", "condition":"COUPLE",
                        "image_sha256":sha(f"SYNTHETIC_ASSET_{i}".encode()), "transport_status":"returned",
                        "raw_response":json.dumps(obj,ensure_ascii=False,allow_nan=False)})
    return {**bindings(source), "data_kind":"SYNTHETIC", "source":source, "source_id":"SYNTHETIC_ONLY",
            "run_id":"SYNTHETIC_v04_test", "expected_image_ids":[r["image_id"] for r in records], "records":records}
