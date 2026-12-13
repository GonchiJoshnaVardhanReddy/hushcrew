"""Send an already sanitized record from a local app to its connected folder."""
import argparse
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4


def publish(folder, event_id, title, summary, priority="Normal"):
    path=Path(folder).expanduser()
    if not path.is_dir() or path.is_symlink():
        raise ValueError("Select the folder created by Integrations → Custom app.")
    for value,limit in [(event_id,100),(title,130),(summary,3000)]:
        if not isinstance(value,str) or not value.strip() or len(value)>limit:
            raise ValueError("Check the event ID, title and summary lengths.")
    if priority not in ("Urgent","High","Normal","Low"):
        raise ValueError("Choose Urgent, High, Normal or Low.")
    record=dict(id=event_id,title=title,summary=summary,priority=priority)
    target=path/(uuid4().hex+".json")
    # A reader should only see complete records.
    with NamedTemporaryFile(mode="w",encoding="utf-8",dir=path,suffix=".tmp",delete=False) as f:
        json.dump(record,f,ensure_ascii=False)
    os.replace(f.name,target)
    return target


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",help="Paste the Custom app folder path from Integrations.")
    parser.add_argument("--id",default="billing-42")
    parser.add_argument("--title",default="Audit export delayed")
    parser.add_argument("--summary",default="The billing audit export has no receipt for this period.")
    parser.add_argument("--priority",default="High",choices=["Urgent","High","Normal","Low"])
    args=parser.parse_args()
    print(publish(args.folder,args.id,args.title,args.summary,args.priority))
