"""Opt-in Gemini handshake only. Never submits project content or chooses a model from task text."""
import os, re, json, urllib.request, urllib.error
from gemini_preflight import check, reserve
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def handle(task):
    if task.get('agent')!='gemini' or task.get('project')!='AI-Hub-Handshake': return 'blocked','Only synthetic handshake tasks permitted.'
    instruction=task.get('instruction','')
    match=re.fullmatch(r'RETURN_NONCE ([a-f0-9]{32})',instruction) if isinstance(instruction,str) else None
    if not match: return 'blocked','Invalid handshake instruction.'
    key=os.environ.get('GEMINI_API_KEY'); model=os.environ.get('GEMINI_MODEL','')
    if not check()['ready_for_single_attempt']: return 'blocked','Free-only operator attestation, secret, model or durable ledger missing/invalid.'
    nonce=match.group(1)
    if not reserve(nonce,os.environ['GEMINI_ATTEMPT_LEDGER']): return 'blocked','Attempt already reserved or durable ledger unavailable; no automatic retry.'
    url='https://generativelanguage.googleapis.com/v1beta/models/'+model+':generateContent'
    req=urllib.request.Request(url,data=json.dumps({'contents':[{'parts':[{'text':'Return only this nonce: '+nonce}]}],'generationConfig':{'maxOutputTokens':128}}).encode(),headers={'Content-Type':'application/json','x-goog-api-key':key},method='POST')
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(req,timeout=20) as response:
            raw=response.read(65537)
            if len(raw)>65536:return 'blocked','Response too large.'
        data=json.loads(raw); candidate=data['candidates'][0]; result=''.join(p.get('text','') for p in candidate['content']['parts'] if not p.get('thought')).strip()
        if result!=nonce:return 'blocked','Nonce mismatch; model response not accepted.'
        return 'completed',json.dumps({'nonce':nonce,'model_reported':data.get('modelVersion',model),'provider':'Gemini Developer API','evidence':'nonce matched; provider response self-report'},ensure_ascii=False)
    except urllib.error.HTTPError as e:return 'blocked','Provider HTTP '+str(e.code)+'; no retry or paid fallback.'
    except Exception as e:return 'blocked','Provider request failed: '+type(e).__name__
