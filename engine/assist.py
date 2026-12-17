"""Local ML label classifier. It selects a schema key, never generates a value."""
from functools import lru_cache
from sklearn.feature_extraction.text import TfidfVectorizer

@lru_cache(maxsize=1)
def classifier():
 from .extract import FIELD_ALIASES,label,FIELDS
 training=[(label(a),f) for f in FIELDS for a in FIELD_ALIASES[f] if len(a)>=5]
 words,keys=zip(*training)
 v=TfidfVectorizer(analyzer='char_wb',ngram_range=(2,4),sublinear_tf=True)
 return v,v.fit_transform(words),keys

def field_guess(cleaned):
 if not 5<=len(cleaned)<=35 or any(c.isdigit() for c in cleaned):return None
 v,m,keys=classifier()
 similarities=(m @ v.transform([cleaned]).T).toarray().ravel()
 best={}
 for score,key in zip(similarities,keys):best[key]=max(best.get(key,0),float(score))
 (key,score),(_,runner_up),*_ = sorted(best.items(),key=lambda x:x[1],reverse=True)
 return (key,score) if score>=0.59 and score-runner_up>=0.19 else None
