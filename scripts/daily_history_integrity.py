"""Keep source display names while deduplicating canonical historical match identities."""
from collections import defaultdict,Counter
from prospective_capture_window import identity
from prospective_history import canonical_history

def clean_history(league,rows,today):
    normalized,audit=canonical_history(league,rows,today)
    # Choose a stable original name for each canonical team from accepted scores only.
    accepted={(d,h,a,hg,ag) for d,h,a,hg,ag in normalized}
    names=defaultdict(Counter)
    seen=set()
    for d,h,a,hg,ag in rows:
        try:
            _,_,hk,ak=identity(league,d.isoformat(),h,a)
            if (d,hk,ak,hg,ag) not in accepted:continue
            token=(d,h,a,hg,ag)
            if token in seen:continue
            seen.add(token)
            names[hk][h]+=1
            names[ak][a]+=1
        except (KeyError,TypeError,ValueError,AttributeError):continue
    display={k:sorted(v,key=lambda n:(-v[n],n))[0] for k,v in names.items()}
    clean=sorted((d,display[h],display[a],hg,ag) for d,h,a,hg,ag in normalized)
    return clean,normalized,{**audit,"inputRows":len(rows),"acceptedRows":len(clean),"removedRows":len(rows)-len(clean)}
