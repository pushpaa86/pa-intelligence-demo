"""Trains and tests the review reader (needs scikit-learn). Run it in a folder holding the
public files listed in docs/REVIEW_TEST.md. Kept as a record of how it was made."""
import pandas as pd,numpy as np,re,json
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score,f1_score
D={}
def star(df,t,s,hi,lo): 
    d=df[[t,s]].dropna(); d=d[(d[s]>=hi)|(d[s]<=lo)]; return pd.DataFrame({'t':d[t].astype(str),'y':(d[s]>=hi).astype(int)})
c=pd.read_csv('clothes.csv'); D['clothes shop']=star(c,'Review Text','Rating',4,2)
a=pd.read_csv('alexa.tsv',sep='\t'); D['electronics']=star(a,'verified_reviews','rating',4,2)
y=pd.read_csv('yelp.csv'); D['local businesses']=star(y,'text','stars',4,2)
i=pd.read_csv('imdb.csv').sample(12000,random_state=0); D['films']=pd.DataFrame({'t':i.review.str.replace('<br />',' '),'y':(i.sentiment=='positive').astype(int)})
s=pd.read_csv('air6.csv'); D['airlines']=star(s,'content','overall_rating',7,4)
s=pd.read_csv('airport.csv'); D['airports']=star(s,'content','overall_rating',7,4)
s=pd.read_csv('lounge.csv'); 
s=pd.read_csv('air2.csv'); s=s[s.airline_sentiment!='neutral']; D['airline tweets']=pd.DataFrame({'t':s.text.str.replace(r'@\w+','',regex=True),'y':(s.airline_sentiment=='positive').astype(int)})
s=pd.read_csv('yl.txt'); s.columns=['t','y']; D['mobile apps']=s
r=pd.read_csv('resto1.tsv',sep='\t',quoting=3); r.columns=['t','y']; D['restaurants (short)']=r
for k,d in D.items():
    d=d[d.t.str.len()>5].drop_duplicates('t'); n=min(d.y.value_counts()); 
    d=pd.concat([g.sample(min(len(g),3*n,3500),random_state=0) for _,g in d.groupby('y')]).sample(frac=1,random_state=1); D[k]=d.reset_index(drop=True); print(k,len(d),round(d.y.mean(),2))
NEG=re.compile(r"\b(not|no|never|without|hardly|barely|cannot|\w+n't|\w+nt)\b")
def tok(t):
    w=re.findall(r"[a-z][a-z']+",t.lower().replace('’',"'")); w=[x.replace("'","") for x in w]; return w+[f'{p} {q}' for p,q in zip(w,w[1:])]
def fit(ds,mf=9000,C=.12):
    X=pd.concat([d.assign(w=1/len(d)*3000) for d in ds]); v=CountVectorizer(analyzer=tok,min_df=8,max_features=mf,binary=True); A=v.fit_transform(X.t)
    bal=X.groupby('y').w.transform('sum'); m=LogisticRegression(C=C,max_iter=400).fit(norm(A),X.y,sample_weight=X.w/X.w.mean()); return v,m
from sklearn.preprocessing import normalize
norm=lambda A: normalize(A.astype(float))
SAMPLE=pd.read_csv('clothes.csv').dropna(subset=['Review Text','Department Name']).sample(300,random_state=5)
D['clothes shop']=D['clothes shop'][~D['clothes shop'].t.isin(set(SAMPLE['Review Text']))].reset_index(drop=True)
rng=np.random.default_rng(0); tr=[];te={}
for k,d in D.items():
    h=rng.random(len(d))<.2; tr.append(d[~h]); te[k]=d[h]
# avoid the same review in both
v,m=fit(tr,mf=9000,C=3); T=pd.concat(te.values())
def rep(P,y,n): 
    c=(P<.35)|(P>.65); return f"{n}: all {((P>.5)==y).mean()*100:.1f}% | when it gives an opinion {((P[c]>.5)==y[c]).mean()*100:.1f}% on {c.mean()*100:.0f}%"
print(rep(m.predict_proba(norm(v.transform(T.t)))[:,1],T.y.to_numpy(),'held-out mix'))
ps=[];ys=[]
for k in D:
    fam={'airlines':['airports','airline tweets'],'airports':['airlines'],'airline tweets':['airlines']}.get(k,[])
    vv,mm=fit([d for j,d in D.items() if j!=k and j not in fam],C=3); P=mm.predict_proba(norm(vv.transform(D[k].t)))[:,1]; print(rep(P,D[k].y.to_numpy(),'unseen '+k)); c=(P<.35)|(P>.65); ps.append(((P>.5)==D[k].y).mean()); ys.append((((P>.5)==D[k].y)[c]).mean())
print('mean unseen',np.mean(ps),np.mean(ys))
v,m=fit(list(D.values()),mf=9000,C=3)
W={w:round(float(x),2) for w,x in zip(v.get_feature_names_out(),m.coef_[0]) if abs(x)>=.05}
out={'about':'Review sentiment weights, trained 30 Dec 2026 on public reviews. See docs/REVIEW_TEST.md','start':round(float(m.intercept_[0]),3),'weights':W}
json.dump(out,open('../backend/app/agents/review_words.json','w'),separators=(',',':'))
def sc(t):
    w=[x for x in set(tok(t)) if x in W]; return out['start']+sum(W[x] for x in w)/max(1,len(w))**.5
S=T.sample(1500,random_state=2); a=np.array([sc(t) for t in S.t]); b=m.decision_function(norm(v.transform(S.t))); print('export agreement',((a>0)==(b>0)).mean(), len(W))
s=SAMPLE
q=pd.DataFrame({'Product':s['Department Name'],'Rating':s.Rating,'Review':s['Review Text'].str.replace(r'\s+',' ',regex=True)}); q.to_csv('../data/sample_reviews.csv',index=False); print(q.Rating.value_counts().to_dict())
