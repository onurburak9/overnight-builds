"""Builds the static SVG scatter (agent seconds vs tests passed) for rung V finals from the page's D array."""
import json,re,sys
def svg(D):
    V=[r for r in D if r['rung']=='V']
    W,H,L,R,T,B=640,300,46,14,16,40
    x0,x1,y0,y1=0,700,95,135
    X=lambda v:L+(v-x0)/(x1-x0)*(W-L-R); Y=lambda v:T+(y1-v)/(y1-y0)*(H-T-B)
    o=[f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:{W}px;display:block" role="img" aria-label="Scatter of agent seconds against hidden tests passed for the {len(V)} final brief builds">']
    for t in range(100,136,5):
        o.append(f'<line x1="{L}" x2="{W-R}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="var(--line)"/><text x="{L-6}" y="{Y(t)+4:.1f}" text-anchor="end" font-size="11" fill="var(--mut)">{t}</text>')
    for t in range(0,701,100):
        o.append(f'<text x="{X(t):.1f}" y="{H-B+16}" text-anchor="middle" font-size="11" fill="var(--mut)">{t}</text>')
    o.append(f'<text x="{(L+W-R)/2}" y="{H-6}" text-anchor="middle" font-size="11" fill="var(--mut)">agent seconds per build</text>')
    o.append(f'<text x="12" y="{(T+H-B)/2}" transform="rotate(-90 12 {(T+H-B)/2})" text-anchor="middle" font-size="11" fill="var(--mut)">tests passed of 167</text>')
    names={'A':'Solo','B':'Factory','C':'Solo + review','D':'Grounded review'}
    col='light-dark(#1240e0,#7d9bff)'
    for p in 'ABCD':
        g=[r for r in V if r['p']==p]
        for r in g:
            b=r['b'].replace('turn_replay-','')
            o.append(f'<a href="builds_saved/{r["b"]}/turn_replay.py"><circle cx="{X(r["sec"]):.1f}" cy="{Y(r["pass"]):.1f}" r="5" style="fill:{col};fill-opacity:.55;stroke:{col}"><title>{b}: {r["pass"]}/167, {r["sec"]:.0f} s</title></circle></a>')
        mx=sum(r['sec'] for r in g)/len(g); my=sum(r['pass'] for r in g)/len(g)
        o.append(f'<line x1="{X(min(r["sec"] for r in g))-6:.1f}" x2="{X(max(r["sec"] for r in g))+6:.1f}" y1="{Y(my):.1f}" y2="{Y(my):.1f}" stroke="var(--acc)" stroke-width="2"/>')
        ty=Y(max(r['pass'] for r in g))-10
        o.append(f'<text x="{X(mx):.1f}" y="{max(ty,T+2):.1f}" text-anchor="middle" font-size="11" fill="var(--ink)">{names[p]} ({len(g)}), mean {my:.0f}</text>')
    o.append('</svg>')
    return ''.join(o)
