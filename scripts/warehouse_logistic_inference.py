"""Portable research-only logistic inference. No fitting or pickle loading."""
import math
from team_strength_research import MODELS

FEATURES=tuple(f"{model}:{side}" for model in MODELS for side in ("home","away"))

def predict(parameters,rates):
    vectors=[parameters[k] for k in ("mean","scale","coef")]
    if any(not isinstance(v,list) or len(v)!=len(FEATURES) or any(type(x) not in (int,float) or not math.isfinite(x) for x in v) for v in vectors):raise ValueError("invalid model vectors")
    mean,scale,coef=vectors
    if any(s<=0 for s in scale):raise ValueError("invalid scale")
    if set(rates)!=set(MODELS):raise ValueError("feature identities")
    x=[]
    for model in MODELS:
        pair=rates[model]
        if len(pair)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) or not .15<=v<=4 for v in pair):raise ValueError("invalid rate")
        x.extend(pair)
    bias=parameters["intercept"]
    if type(bias) not in (float,int) or not math.isfinite(bias):raise ValueError("invalid intercept")
    z=bias+sum(c*(v-m)/s for c,v,m,s in zip(coef,x,mean,scale))
    return 1/(1+math.exp(-z)) if z>=0 else math.exp(z)/(1+math.exp(z))
