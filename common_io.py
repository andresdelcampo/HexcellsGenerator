import json
def official(fn='levels.json'):
    raw=json.load(open(fn))
    out={}
    for k,lev in raw.items():
        cells={(c['x'],c['y']):dict(blue=c['blue'],revealed=c['revealed'],clue=tuple(c['clue']) if c['clue'] and c['clue'][0]!='?' else None) for c in lev['cells']}
        cols=[dict(x=c['x'],y=c['y'],step=tuple(c['step']),clue=tuple(c['clue'])) for c in lev['cols']]
        out[int(k)]=dict(cells=cells,cols=cols)
    return out
