from common import csv
from text_features import materials

KEY = ["museum", "object_id"]


def transform(objects):
    links = objects[KEY].assign(material=objects.medium.fillna("").map(materials)).explode("material")
    links = links.dropna(subset=["material"]).reset_index(drop=True)
    counts = (
        objects.groupby(["dynasty", "museum"], dropna=False).size().reset_index(name="object_count")
    )
    flags = objects.loc[
        objects.uncertain, KEY + ["date_text", "start_year", "end_year", "era", "raw_id"]
    ]
    result = {
        "objects": objects,
        "object_material": links,
        "objects_by_dynasty_museum": counts,
        "uncertain_dates": flags,
    }
    for name, frame in result.items():
        csv(frame, "interim", "publish_" + name)
    return result
