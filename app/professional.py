"""0.6.2 professional contracts: feature health, mini-window state,
scope authorization. Reuses existing bugbounty scope engine; no duplicate
scanner/state store."""
from __future__ import annotations
import ipaddress, time
from enum import Enum
from urllib.parse import urlparse
from pydantic import BaseModel
from . import bugbounty

class FeatureState(str, Enum):
    CONNECTED="connected"; CONFIGURATION_REQUIRED="configuration_required"
    DISCONNECTED="disconnected"; NOT_TESTED="not_tested"
    NEEDS_PERMISSION="needs_permission"; UNSUPPORTED="unsupported"; ERROR="error"
class FeatureHealth(BaseModel):
    feature:str; state:FeatureState; detail:str|None=None; checked_at:str|None=None
def health(feature,state,detail=None):
    return FeatureHealth(feature=feature,state=state,detail=detail,
        checked_at=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())).model_dump()

WINDOW_STATES=("main","mini","hidden","exiting")
# Idempotent transitions; minimize never opens mini, close main->mini,
# mini hide keeps backend, explicit exit only from any state once.
_TRANSITIONS={("main","minimize"):"main",("main","close"):"mini",
 ("main","exit"):"exiting",("mini","click"):"main",("mini","hide"):"hidden",
 ("mini","close"):"hidden",("mini","exit"):"exiting",
 ("hidden","click"):"main",("hidden","exit"):"exiting",
 ("exiting","exit"):"exiting",("mini","close_main"):"mini",
 ("main","emergency_stop"):"main",("mini","emergency_stop"):"mini",
 ("hidden","emergency_stop"):"hidden"}
def window_transition(state:str,event:str)->str:
    if state not in WINDOW_STATES: raise ValueError(f"unknown window state {state}")
    try: return _TRANSITIONS[(state,event)]
    except KeyError: raise ValueError(f"invalid window transition {state}+{event}") from None
def clamp_position(x,y,width,height,screen_width,screen_height,scale=1.0):
    """Keep popup fully inside available bounds after DPI/resolution change."""
    scale=max(float(scale or 1),0.25)
    w=min(float(width)*scale,float(screen_width)); h=min(float(height)*scale,float(screen_height))
    return {"x":round(min(max(float(x),0),max(float(screen_width)-w,0))),
            "y":round(min(max(float(y),0),max(float(screen_height)-h,0))),
            "width":round(w),"height":round(h)}

def authorize_target(target:str,program:dict|None,operation:str="scan",allow_local_lab:bool=False):
    """Deny-by-default before any network access. Existing in_scope()
    remains authority for allowed/excluded/exact-host/path rules."""
    if program and program.get("expires_at") and float(program["expires_at"]) < time.time():
        raise PermissionError("scope expired: denied")
    if not program or not program.get("allowed"):
        raise PermissionError("scope missing or ambiguous: denied")
    if not target or "://" not in target:
        raise PermissionError("target must be an absolute URL: denied")
    u=urlparse(target); host=(u.hostname or "").lower()
    if u.scheme not in ("http","https") or not host or u.username or u.password:
        raise PermissionError("invalid target URL: denied")
    private=False
    if host=="localhost": private=True
    else:
        try:
            ip=ipaddress.ip_address(host); private=ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified or host in ("169.254.169.254","fd00:ec2::254")
        except ValueError: pass
    if private and not allow_local_lab:
        raise PermissionError("private/loopback target requires explicit local-lab permission")
    if not bugbounty.in_scope(program,target):
        raise PermissionError(f"out of scope for {operation}: {host}")
    return {"allowed":True,"host":host,"operation":operation,"private":private,
            "reason":"in scope; redirect/DNS/IP revalidation still required per hop"}
