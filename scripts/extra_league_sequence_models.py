"""CPU sequence-model pilot; descriptive reused historical holdout only."""
import json
from datetime import datetime
from pathlib import Path
import numpy as np
import torch
from torch import nn
from extra_league_features import feature_rows, SEQUENCE_LENGTH, SEQUENCE_CHANNELS
from extra_league_training_inventory import build
from extra_league_retraining import partition, label, metrics, MIN_TRAIN, MIN_TUNE, MIN_TEST
from extra_league_score_audit import score_class, xgb_market_probabilities
from results_source_pilot import TR

SEED=654
EPOCHS=60
PATIENCE=6
WIDTH=16

def raw(rows):
    x=np.asarray([[r["sequences"][s] for s in ("home","away")] for r in rows],dtype=np.float32)
    if x.shape!=(len(rows),2,SEQUENCE_LENGTH,len(SEQUENCE_CHANNELS)) or np.isinf(x).any():
        raise ValueError("invalid sequence tensor")
    return x

def fit_scaler(x):
    flat=x.reshape(-1,x.shape[-1])
    med=np.array([np.median(col[np.isfinite(col)]) if np.isfinite(col).any() else 0. for col in flat.T],dtype=np.float32)
    filled=np.where(np.isnan(flat),med,flat)
    mu=filled.mean(axis=0)
    sd=filled.std(axis=0)
    return med,mu,np.where(sd>1e-6,sd,1.)

def transform(x,scaler):
    med,mu,sd=scaler
    missing=np.isnan(x)
    scaled=np.clip((np.where(missing,med,x)-mu)/sd,-10,10)
    return torch.tensor(np.concatenate((scaled,missing.astype(np.float32)),axis=-1),dtype=torch.float32)

class SequenceNet(nn.Module):
    def __init__(self,kind):
        super().__init__()
        self.kind=kind
        n=2*len(SEQUENCE_CHANNELS)
        if kind=="lstm":
            self.encoder=nn.LSTM(n,WIDTH,batch_first=True)
        elif kind=="transformer":
            self.project=nn.Linear(n,WIDTH)
            self.positions=nn.Parameter(torch.zeros(1,SEQUENCE_LENGTH,WIDTH))
            layer=nn.TransformerEncoderLayer(WIDTH,2,32,dropout=0.1,batch_first=True)
            self.encoder=nn.TransformerEncoder(layer,1)
        else:
            raise ValueError("unknown model")
        self.head=nn.Sequential(nn.Linear(2*WIDTH,WIDTH),nn.ReLU(),nn.Dropout(.1),nn.Linear(WIDTH,5))
    def forward(self,x):
        n=x.shape[0]
        x=x.reshape(n*2,SEQUENCE_LENGTH,-1)
        if self.kind=="lstm":
            z=self.encoder(x)[0][:,-1]
        else:
            z=self.encoder(self.project(x)+self.positions)[:,-1]
        return self.head(z.reshape(n,2*WIDTH))

def internal_split(train):
    """Reserve the latest 20% of distinct training dates, never the outer tune/test."""
    dates=sorted({r["date"] for r in train})
    if len(dates)<5:
        raise ValueError("insufficient distinct training dates")
    cut=dates[min(len(dates)-1,max(1,int(len(dates)*.8)))]
    return [r for r in train if r["date"]<cut],[r for r in train if r["date"]>=cut]

def fit(train,tune,test,kind,epochs=EPOCHS,diagnostics=None):
    torch.manual_seed(SEED)
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    inner,valid=internal_split(train)
    scaler=fit_scaler(raw(inner))
    x=transform(raw(inner),scaler)
    xv=transform(raw(valid),scaler)
    y=torch.tensor([score_class(label(r)) for r in inner],dtype=torch.long)
    yv=torch.tensor([score_class(label(r)) for r in valid],dtype=torch.long)
    if set(y.tolist())!=set(range(5)):
        raise ValueError("missing training class")
    model=SequenceNet(kind)
    optimizer=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.01)
    loss_fn=nn.CrossEntropyLoss()
    rng=torch.Generator().manual_seed(SEED)
    best=None
    best_loss=float("inf")
    best_epoch=0
    for epoch in range(1,epochs+1):
        model.train()
        for idx in torch.randperm(len(x),generator=rng).split(64):
            optimizer.zero_grad()
            loss=loss_fn(model(x[idx]),y[idx])
            if not torch.isfinite(loss):
                raise ValueError("nonfinite training loss")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),1.)
            optimizer.step()
        model.eval()
        with torch.no_grad():
            val=float(loss_fn(model(xv),yv))
        if not np.isfinite(val):
            raise ValueError("nonfinite validation loss")
        if val<best_loss-1e-5:
            best_loss=val
            best_epoch=epoch
            best={k:v.detach().clone() for k,v in model.state_dict().items()}
        if epoch-best_epoch>=PATIENCE:
            break
    model.load_state_dict(best)
    if diagnostics is not None:
        diagnostics.update(fitMatches=len(inner),internalValidationMatches=len(valid),
            fitLastDate=max(r["date"] for r in inner),validationFirstDate=min(r["date"] for r in valid),
            bestEpoch=best_epoch,epochsRun=epoch,internalValidationLogLoss=round(best_loss,6))
    model.eval()
    with torch.no_grad():
        return [[xgb_market_probabilities(p) for p in model(transform(raw(g),scaler)).softmax(dim=-1).tolist()] for g in (tune,test)]

def ready(r):
    return all(r.get("sequences",{}).get(s) is not None for s in ("home","away"))

def compare(rows):
    groups=partition(rows)
    train,tune,test=[[r for r in g if ready(r)] for g in groups]
    report=dict(mode="historical_sequence_research_only",repeatedHoldout=True,
        independentValidation=False,productionModelValidated=False,existingArchivesModified=False,
        xgIncluded=False,trainingSourceVerification="single_source_only",seed=SEED,epochs=EPOCHS,
        trainingMatches=len(train),tuningMatches=len(tune),testMatches=len(test),
        sequenceExcluded=sum(len(g) for g in groups)-len(train)-len(tune)-len(test),status="insufficient_data")
    if len(train)<MIN_TRAIN or len(tune)<MIN_TUNE or len(test)<MIN_TEST:
        return report
    from extra_league_model_comparison import choose
    diagnostics={kind:{} for kind in ("lstm","transformer")}
    predictions={kind:fit(train,tune,test,kind,diagnostics=diagnostics[kind]) for kind in diagnostics}
    loss,selected,w=choose(tune,{name:p[0] for name,p in predictions.items()})
    report.update(status="evaluated",candidateRevision="chronological-early-stop-1",trainingDiagnostics=diagnostics,selectedModel=selected,selectedWeight=w,tuningMeanBrier=round(loss,6),
        candidateMetrics={kind:metrics(test,p[1],1,model_name=kind) for kind,p in predictions.items()})
    return report

if __name__=="__main__":
    inventory,rows=build()
    if inventory["successfulSources"]!=inventory["requestedSources"]:
        raise SystemExit("incomplete historical source inventory")
    report=compare(feature_rows(rows,include_sequences=True))
    report["updatedAt"]=datetime.now(TR).isoformat()
    Path("sequence_model_research.json").write_text(json.dumps(report,indent=2)+"\n")
    print("SEQUENCE_MODEL_RESEARCH",json.dumps(report))
    if report["status"]!="evaluated":
        raise SystemExit("insufficient sequence sample")
