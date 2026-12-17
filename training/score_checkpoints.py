"""Score prior checkpoints on exactly the expanded evaluation population."""
import argparse

import numpy as np
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from training.common import data, measures, publish, targets
from training.train_transformer import windows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task",choices=("clause","risk"),required=True)
    parser.add_argument("--model",required=True)
    parser.add_argument("--name",required=True)
    args=parser.parse_args()
    torch.set_num_threads(2)
    splits,labels=data(args.task,benchmark_limit=32,expanded=True,train_budget=1100)
    rows=splits["test"]
    tokenizer=AutoTokenizer.from_pretrained(args.model,local_files_only=True)
    model=AutoModelForSequenceClassification.from_pretrained(args.model,local_files_only=True).eval()
    length=model.config.contractguard_window
    stride=model.config.contractguard_stride
    items=windows(tokenizer,rows,labels,args.task,length,stride)
    results=[[] for _ in rows]
    multi=args.task=="clause"
    with torch.inference_mode():
        for start in range(0,len(items),16):
            batch=items[start:start+16]
            logits=model(**tokenizer.pad([row[0] for row in batch],return_tensors="pt")).logits
            values=logits.sigmoid() if multi else logits.softmax(-1)
            for row,value in zip(batch,values.numpy(),strict=True):
                results[row[3]].append(value)
    scores=np.array([.7*np.max(items,axis=0)+.3*np.mean(items,axis=0) if multi else
                     np.mean(items,axis=0) for items in results])
    report=measures(rows,labels,args.task,targets(rows,labels,args.task),scores,model.config.contractguard_threshold)
    publish(args.name,{"model":args.model,"task":args.task,"train_records":None,
                       "scope":"Prior checkpoint evaluated on the expanded comparison test set.","results":report})


if __name__=="__main__":
    main()
