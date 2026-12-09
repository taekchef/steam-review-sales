#!/usr/bin/env python3
"""Small penalized interval regression; no midpoint pseudo-response is fitted."""
from __future__ import annotations
import numpy as np
from scipy.optimize import minimize
from scipy.special import log_ndtr

LOG2PI = np.log(2*np.pi)

def count_bounds(lower,upper):
    lower=np.asarray(lower,float); upper=np.asarray(upper,float)
    if np.any(~np.isfinite(lower)) or np.any(~np.isfinite(upper)) or np.any(lower<0) or np.any(upper<lower):
        raise ValueError('Invalid nonnegative finite count interval')
    if np.any(abs(lower-np.round(lower))>1e-8) or np.any(abs(upper-np.round(upper))>1e-8):
        raise ValueError('This rounded-count likelihood requires integer bounds')
    a=np.where(lower>0,np.log(lower+.5),-np.inf)
    b=np.log(upper+1.5)
    return a,b

def log_probability(a,b):
    """log(Phi(b)-Phi(a)), using survival tails when both positive."""
    a=np.asarray(a,float); b=np.asarray(b,float)
    right=a>=0
    hi=np.where(right,log_ndtr(-a),log_ndtr(b))
    lo=np.where(right,log_ndtr(-b),log_ndtr(a))
    # expm1 retains precision for narrow finite intervals.
    delta=np.minimum(lo-hi,-np.finfo(float).eps)
    return hi+np.log(-np.expm1(delta))

class Preprocess:
    def __init__(self,columns): self.columns=list(columns)
    def fit(self,df):
        x=df[self.columns].to_numpy(float) if self.columns else np.zeros((len(df),0))
        self.fill=np.array([np.nanmedian(col) if np.isfinite(col).any() else 0 for col in x.T])
        self.missing_cols=np.flatnonzero(np.isnan(x).any(axis=0))
        x=np.column_stack([np.where(np.isnan(x),self.fill,x),np.isnan(x[:,self.missing_cols]).astype(float)])
        self.mean=x.mean(0); self.scale=x.std(0);self.scale[self.scale<1e-10]=1
        self.names=self.columns+[self.columns[i]+'_missing' for i in self.missing_cols]
        return self
    def transform(self,df):
        x=df[self.columns].to_numpy(float) if self.columns else np.zeros((len(df),0))
        x=np.column_stack([np.where(np.isnan(x),self.fill,x),np.isnan(x[:,self.missing_cols]).astype(float)])
        return np.column_stack([np.ones(len(df)),(x-self.mean)/self.scale])
    def to_dict(self):
        return {'columns':self.columns,'fill':self.fill.tolist(),'missing_cols':self.missing_cols.tolist(),'mean':self.mean.tolist(),'scale':self.scale.tolist(),'names':self.names}

class IntervalGaussian:
    def __init__(self,alpha=.01): self.alpha=float(alpha)
    def objective(self,params,X,lo,hi):
        beta=params[:-1]; sigma=np.exp(params[-1]);mu=X@beta
        a=(lo-mu)/sigma;b=(hi-mu)/sigma
        lp=log_probability(a,b)
        ra=np.exp(-.5*a*a-.5*LOG2PI-lp); rb=np.exp(-.5*b*b-.5*LOG2PI-lp)
        ra=np.where(np.isfinite(a),ra,0)
        db=(rb-ra)/sigma
        az=np.zeros_like(a); np.multiply(a,ra,out=az,where=np.isfinite(a))
        ds=rb*b-az
        value=-lp.mean()+self.alpha*np.dot(beta[1:],beta[1:])/2
        grad=np.r_[X.T@db/len(X),ds.mean()]
        grad[1:-1]+=self.alpha*beta[1:]
        return float(value),grad
    def fit(self,X,lower,upper):
        lo,hi=count_bounds(lower,upper)
        # Fit a constant interval model to initialize, never regress midpoint labels.
        start=np.array([np.median(np.log1p(np.asarray(upper))),np.log(2.)])
        con=minimize(lambda z:self.objective(z,np.ones((len(X),1)),lo,hi),start,jac=True,method='L-BFGS-B',bounds=[(-15,30),(-3,4)],options={'maxiter':700,'ftol':1e-11,'gtol':1e-7})
        p=np.zeros(X.shape[1]+1);p[0]=con.x[0];p[-1]=con.x[-1]
        fit=minimize(lambda z:self.objective(z,X,lo,hi),p,jac=True,method='L-BFGS-B',bounds=[(-35,35)]*X.shape[1]+[(-3,4)],options={'maxiter':1800,'ftol':1e-11,'gtol':1e-7,'maxls':50})
        self.coef=fit.x[:-1];self.sigma=float(np.exp(fit.x[-1]));self.optimization={'success':bool(fit.success),'message':str(fit.message),'iterations':int(fit.nit),'objective':float(fit.fun),'gradient_inf':float(np.max(abs(fit.jac)))}
        if not np.isfinite(fit.fun): raise ValueError('Nonfinite model fit')
        if not fit.success:
            raise RuntimeError('Interval optimization did not converge: '+str(fit.message))
        return self
    def predict(self,X):
        mu=X@self.coef
        return np.maximum(0,np.expm1(np.clip(mu,-35,35)))
    def nll(self,X,lower,upper):
        lo,hi=count_bounds(lower,upper);mu=X@self.coef
        return -log_probability((lo-mu)/self.sigma,(hi-mu)/self.sigma)
    def to_dict(self): return {'alpha':self.alpha,'coef':self.coef.tolist(),'sigma':self.sigma,'optimization':self.optimization}

def absolute_error_bounds(pred,lower,upper):
    p=np.log1p(pred);lo=np.log1p(lower);hi=np.log1p(upper)
    return np.maximum(np.maximum(lo-p,p-hi),0),np.maximum(abs(p-lo),abs(p-hi))

def paired_error_difference_bounds(extended,baseline,lower,upper):
    """Tight gamewise bounds over the shared unknown y, for |e-y|-|b-y|."""
    e=np.log1p(extended);b=np.log1p(baseline);lo=np.log1p(lower);hi=np.log1p(upper)
    y=np.column_stack([lo,hi,np.clip(e,lo,hi),np.clip(b,lo,hi)])
    differences=abs(e[:,None]-y)-abs(b[:,None]-y)
    return differences.min(axis=1),differences.max(axis=1)

def bootstrap_mean(values,n_boot=2000,seed=20261209):
    values=np.asarray(values,float); rng=np.random.default_rng(seed);n=len(values)
    if not n: return [None,None]
    samples=[]
    for start in range(0,n_boot,100):
        indices=rng.integers(0,n,size=(min(100,n_boot-start),n))
        samples.extend(values[indices].mean(axis=1))
    return [float(x) for x in np.quantile(samples,[.025,.975])]

def cluster_bootstrap_mean(values,clusters,n_boot=2000,seed=20261209):
    """Resample whole clusters and retain the game-weighted mean per draw.

    A draw contains the original number of clusters, sampled with replacement.
    Unequal cluster sizes are retained; averaging cluster means would target a
    different estimand. No model is refitted in this uncertainty diagnostic.
    """
    values=np.asarray(values,float);clusters=np.asarray(clusters)
    if len(values)!=len(clusters) or not np.isfinite(values).all():
        raise ValueError('Invalid cluster bootstrap inputs')
    groups,inverse=np.unique(clusters,return_inverse=True);ng=len(groups)
    if ng<2:return [None,None]
    totals=np.bincount(inverse,weights=values,minlength=ng)
    counts=np.bincount(inverse,minlength=ng)
    rng=np.random.default_rng(seed);samples=[]
    for start in range(0,n_boot,100):
        chosen=rng.integers(0,ng,size=(min(100,n_boot-start),ng))
        samples.extend(totals[chosen].sum(axis=1)/counts[chosen].sum(axis=1))
    return [float(x) for x in np.quantile(samples,[.025,.975])]

def disjoint_pair_concordance(pred,lower,upper):
    pred=np.asarray(pred);lower=np.asarray(lower);upper=np.asarray(upper)
    comparable=0;correct=0;ties=0
    # Only ordered pair with definitely lower interval first; each pair at most once.
    for i in range(len(pred)):
        j=np.flatnonzero(upper[i]<lower)
        comparable+=len(j);correct+=int((pred[i]<pred[j]).sum());ties+=int((pred[i]==pred[j]).sum())
    return {'comparable_pairs':int(comparable),'total_unordered_pairs':int(len(pred)*(len(pred)-1)//2),'concordance':float((correct+.5*ties)/comparable) if comparable else None,'tied_predictions':int(ties)}
