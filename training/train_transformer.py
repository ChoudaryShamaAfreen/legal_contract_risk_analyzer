"""Fine-tune a windowed LegalBERT or BERT clause/risk head."""
import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup, set_seed

from backend.app.config import ROOT
from scripts.download_datasets import save_json
from scripts.preprocess_datasets import LEDGAR, UNFAIR
from training.common import data, measures, model_text, publish, targets, validation_threshold


def windows(tokenizer, rows, labels, task, length, stride, context=False):
    y = targets(rows,labels,task)
    encoded = tokenizer([model_text(r,context) for r in rows],truncation=True,max_length=length,stride=stride,
                        return_overflowing_tokens=True)
    owners = encoded.pop("overflow_to_sample_mapping")
    def mask(row):
        supported={
            "ledgar":set(LEDGAR.values()),
            "contract_nli":{"confidentiality","intellectual_property"},
            "cuad":set(row["clause_category"]),
            "unfair_tos":set(UNFAIR.values()),
        }.get(row["source_dataset"]) if task=="clause" else None
        return np.array([supported is None or label in supported for label in labels],dtype=np.float32)
    masks=[mask(row) for row in rows]
    return [(dict((key,value[i]) for key,value in encoded.items()),y[owner],masks[owner],owner)
            for i,owner in enumerate(owners)]


def main(default_task="clause"):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task",choices=("clause","risk"),default=default_task)
    parser.add_argument("--base",default="nlpaueb/legal-bert-base-uncased")
    parser.add_argument("--name")
    parser.add_argument("--device",choices=("auto","cpu","cuda","mps"),default="auto")
    parser.add_argument("--epochs",type=int,default=3)
    parser.add_argument("--lr",type=float,default=2e-5)
    parser.add_argument("--batch-size",type=int,default=8)
    parser.add_argument("--max-length",type=int,default=512)
    parser.add_argument("--stride",type=int,default=96)
    parser.add_argument("--patience",type=int,default=2)
    parser.add_argument("--benchmark-per-label",type=int,default=100)
    parser.add_argument("--seed",type=int,default=27)
    parser.add_argument("--limit",type=int,default=0)
    parser.add_argument("--threads",type=int,default=4)
    parser.add_argument("--freeze-encoder",action="store_true",help="Fit only the classification head for an inexpensive smoke run.")
    parser.add_argument("--local-files-only",action="store_true")
    parser.add_argument("--expanded",action="store_true",help="Include the independent NDA evidence test cohort.")
    parser.add_argument("--train-budget",type=int,default=0,help="Balanced training sample size. Zero uses the entire split.")
    parser.add_argument("--real-test-limit",type=int,default=240,help="Zero evaluates every eligible held-out NDA span.")
    parser.add_argument("--context",action="store_true",help="Add the available referenced terms to provisional severity inputs.")
    parser.add_argument("--trainable-layers",type=int,help="Unfreeze only this many final encoder layers and the head.")
    parser.add_argument("--resume",action="store_true",help="Resume the most recently completed epoch for this run.")
    parser.add_argument("--auxiliary-per-label",type=int,default=0)
    parser.add_argument("--positive-weight-cap",type=float,default=12)
    args = parser.parse_args()
    if args.context and args.task!="risk":
        parser.error("Reference context is only supported for severity pilots.")
    if args.trainable_layers is not None and args.trainable_layers<0:
        parser.error("Use a nonnegative number of trainable layers.")
    if args.epochs < 1 or args.batch_size < 1 or not 0 <= args.stride < args.max_length-2:
        parser.error("Use positive epochs and batch size with a valid overlap.")
    set_seed(args.seed)
    torch.set_num_threads(args.threads)
    device = args.device if args.device != "auto" else ("cuda" if torch.cuda.is_available() else
                                                        "mps" if torch.backends.mps.is_available() else "cpu")
    splits, labels = data(args.task,args.limit,args.seed,args.benchmark_per_label,
                          expanded=args.expanded,train_budget=args.train_budget,real_test_limit=args.real_test_limit,
                          auxiliary_per_label=args.auxiliary_per_label)
    if not all(splits.values()):
        raise SystemExit("Prepare nonempty training, validation and test splits first.")
    n = len(labels)
    multi = args.task == "clause"
    tokenizer = AutoTokenizer.from_pretrained(args.base,local_files_only=args.local_files_only)
    model = AutoModelForSequenceClassification.from_pretrained(
        args.base,num_labels=n,id2label=dict(enumerate(labels)),label2id={label:i for i,label in enumerate(labels)},
        problem_type="multi_label_classification" if multi else "single_label_classification",
        local_files_only=args.local_files_only).to(device)
    frozen=args.freeze_encoder or args.trainable_layers is not None
    layers=[]
    if frozen:
        model.base_model.requires_grad_(False)
        if args.trainable_layers and not args.freeze_encoder:
            layers=list(model.base_model.encoder.layer[-args.trainable_layers:])
            for layer in layers:
                layer.requires_grad_(True)
    encoded = {split:windows(tokenizer,rows,labels,args.task,args.max_length,args.stride,args.context)
               for split,rows in splits.items()}
    def collate(records):
        inputs, y, masks, owners = zip(*records)
        features = tokenizer.pad(list(inputs),return_tensors="pt")
        return {k:v.to(device) for k,v in features.items()},torch.tensor(np.array(y),device=device),torch.tensor(np.array(masks),device=device),owners
    loaders = {split:DataLoader(rows,batch_size=args.batch_size,shuffle=split=="train",collate_fn=collate)
               for split,rows in encoded.items()}
    y = targets(splits["train"],labels,args.task)
    if multi:
        positive = y.sum(axis=0)
        weights = torch.tensor(np.clip((len(y)-positive)/np.maximum(positive,1),1,args.positive_weight_cap),
                               device=device,dtype=torch.float32)
        criterion = torch.nn.BCEWithLogitsLoss(pos_weight=weights,reduction="none")
    else:
        counts = np.bincount(y,minlength=n)
        weights = torch.tensor(np.clip(len(y)/(n*np.maximum(counts,1)),.2,8),device=device,dtype=torch.float32)
        criterion = torch.nn.CrossEntropyLoss(weight=weights)
    trainable={name:param for name,param in model.named_parameters() if param.requires_grad}
    optimizer = torch.optim.AdamW(trainable.values(),lr=args.lr)
    steps=len(loaders["train"])*args.epochs
    scheduler=get_linear_schedule_with_warmup(optimizer,int(steps*.08),steps) if args.expanded else None

    def evaluate(split):
        model.eval()
        grid = [[] for _ in splits[split]]
        with torch.inference_mode():
            for inputs, _, _, owners in loaders[split]:
                logits = model(**inputs).logits
                for owner, row in zip(owners,(logits.sigmoid() if multi else logits.softmax(-1)).cpu().numpy()):
                    grid[owner].append(row)
        return np.array([.7*np.max(g,axis=0)+.3*np.mean(g,axis=0) if multi else np.mean(g,axis=0) for g in grid])

    name = args.name or ("legalbert-" + args.task)
    output = ROOT / "models" / name
    history, best, stale = [], -1., 0
    resume_path=output/"resume.pt"
    settings={key:value for key,value in vars(args).items() if key!="resume"}
    if not args.auxiliary_per_label:
        settings.pop("auxiliary_per_label")
    if args.positive_weight_cap == 12:
        settings.pop("positive_weight_cap")
    signature=hashlib.sha256(json.dumps([settings,{key:[(r["record_id"],model_text(r,args.context),r["risk_level"],r["clause_category"])
                                                  for r in rows] for key,rows in splits.items()}],sort_keys=True).encode()).hexdigest()
    output.mkdir(parents=True,exist_ok=True)
    if args.resume and resume_path.exists():
        saved=torch.load(resume_path,map_location="cpu",weights_only=True)
        if saved["signature"]!=signature:
            raise SystemExit("Resume settings or data changed. Use a new run name.")
        model.load_state_dict(saved["weights"],strict=False)
        optimizer.load_state_dict(saved["optimizer"])
        if scheduler:
            scheduler.load_state_dict(saved["scheduler"])
        torch.set_rng_state(saved["rng"])
        if device == "cuda" and saved.get("cuda_rng") is not None:
            torch.cuda.set_rng_state_all(saved["cuda_rng"])
        history,best,stale=saved["history"],saved["best"],saved["stale"]
    start = time.perf_counter()
    for epoch in range(len(history)+1,args.epochs+1):
        if stale>=args.patience:
            break
        model.train()
        if frozen:
            model.base_model.eval()
            for layer in layers:
                layer.train()
        losses = []
        for inputs,y_batch,mask,_ in loaders["train"]:
            optimizer.zero_grad(set_to_none=True)
            logits = model(**inputs).logits
            loss = criterion(logits,y_batch)
            if multi:
                loss = (loss*mask).sum()/mask.sum().clamp_min(1)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),1.)
            optimizer.step()
            if scheduler:
                scheduler.step()
            losses.append(loss.item())
        valid_targets = targets(splits["validation"],labels,args.task)
        valid_values = evaluate("validation")
        threshold = validation_threshold(valid_targets,valid_values) if multi else .5
        validation = measures(splits["validation"],labels,args.task,valid_targets,valid_values,threshold)
        score = validation["all"]["macro_f1"]
        history.append({"epoch":epoch,"loss":float(np.mean(losses)),"validation_macro_f1":score})
        print(json.dumps(history[-1]),flush=True)
        if score > best:
            best, stale = score, 0
            model.config.contractguard_threshold = threshold
            model.config.contractguard_window = args.max_length
            model.config.contractguard_stride = args.stride
            model.save_pretrained(output, safe_serialization=True)
            tokenizer.save_pretrained(output)
            save_json(output/"training_config.json",{**vars(args),"device_used":device,"best_epoch":epoch})
        else:
            stale += 1
        if args.expanded:
            # Save only trainable parameters for partial fine-tuning.
            checkpoint=resume_path.with_suffix(".part")
            torch.save({"signature":signature,"weights":{name:param.detach().cpu() for name,param in trainable.items()},
                        "optimizer":optimizer.state_dict(),"scheduler":scheduler.state_dict() if scheduler else None,
                        "history":history,"best":best,"stale":stale,"rng":torch.get_rng_state(),
                        "cuda_rng":torch.cuda.get_rng_state_all() if device == "cuda" else None},checkpoint)
            checkpoint.replace(resume_path)
    train_seconds = time.perf_counter()-start
    model = AutoModelForSequenceClassification.from_pretrained(output,local_files_only=True).to(device)
    start = time.perf_counter()
    probabilities = evaluate("test")
    elapsed = time.perf_counter()-start
    test = splits["test"]
    publish(name,{"model":args.base,"task":args.task,"train_records":len(splits["train"]),
                  "validation_records":len(splits["validation"]),"config":vars(args),"device":device,
                  "train_seconds":train_seconds,"inference_ms_per_clause":elapsed*1000/len(test),
                  "history":history,"split_fingerprint":signature,"validation_selected_threshold":model.config.contractguard_threshold,
                  "results":measures(test,labels,args.task,targets(test,labels,args.task),probabilities,model.config.contractguard_threshold)})


if __name__ == "__main__":
    main()
