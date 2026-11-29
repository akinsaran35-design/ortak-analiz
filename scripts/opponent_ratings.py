"""Opponent-adjusted online Poisson ratings. Research only; no future or same-day updates."""
import math
from collections import defaultdict

class OpponentRatings:
    def __init__(self,rate=.035,decay=.002):
        self.attack=defaultdict(float)
        self.defense=defaultdict(float)
        self.rate=rate
        self.decay=decay
    def predict(self,h,a,lh,la):
        return (max(.15,min(4.,lh*math.exp(self.attack[h]+self.defense[a]))),
                max(.15,min(4.,la*math.exp(self.attack[a]+self.defense[h]))))
    def update_day(self,batch,lh,la):
        changes_a=defaultdict(list);changes_d=defaultdict(list)
        for h,a,hg,ag in batch:
            x,y=self.predict(h,a,lh,la)
            eh=max(-3.,min(3.,hg-x));ea=max(-3.,min(3.,ag-y))
            changes_a[h].append(eh);changes_d[a].append(eh)
            changes_a[a].append(ea);changes_d[h].append(ea)
        for ratings,changes in ((self.attack,changes_a),(self.defense,changes_d)):
            for team,values in changes.items():
                ratings[team]=max(-1.,min(1.,(1-self.decay)*ratings[team]+self.rate*sum(values)/len(values)))
