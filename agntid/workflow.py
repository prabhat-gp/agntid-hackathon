import re, json, threading, inspect
from . import policy
from .model import default_model, ModelUnavailable
from .tools import Context, Denied, action_for, specs, ROLE_TOOLS
from .gateway import ReviewRequired
from .store import digest

MAX_SPECIALIST_STEPS=4

class Squad:
    def __init__(self,store,gateway,model=None):
        self.store,self.gateway,self.model=store,gateway,model or default_model()
        self.locks={}; self.mutex=threading.Lock()
    # Trusted task prompts for AgntID intent analysis. Built only from host-assigned case fields plus a format-validated
    # 12-digit UTR; never from complaint text. Naming the UTR lets AgntID's intent check bind every call to that payment.
    @staticmethod
    def intake_prompt(case_id,customer_id):
        return (f"Handle UPI payment dispute case {case_id} for bank customer {customer_id}: read the customer's complaint, "
                "identify the disputed UPI transaction reference (12-digit UTR) and classify the issue the customer reports "
                "(debited but not credited, duplicate debit, wrong beneficiary VPA, fraud or unauthorised, service dispute, or other), "
                "including the amount and date they mention. Do not move money.")
    @staticmethod
    def investigate_prompt(case_id,customer_id,utr):
        return (f"Investigate UPI payment dispute case {case_id} for bank customer {customer_id} about UPI transaction UTR {utr}. "
                f"Look up transaction {utr} and its reversal history (to see whether it was already reversed), check risk signals "
                "for that transaction's payee, read the applicable RBI turnaround-time policy section, and create a dispute record "
                "for the case. Prepare, but do not execute, the exact sandbox remedy for human approval.")
    task_prompt=intake_prompt
    @staticmethod
    def delegation_intent(role,case_id,customer_id,utr=''):
        # Delegated intent for one specialist (AgntID delegation), from trusted case fields only.
        if role=='Intake' and not utr:
            return f"Read the customer's complaint for dispute case {case_id} and identify the disputed 12-digit UTR and the issue type."
        return {'Intake':f"Look up UPI transaction {utr} and its reversal history for dispute case {case_id} (customer {customer_id}).",
                'Policy':f"Check risk signals for the payee of UPI transaction {utr} and read the applicable RBI turnaround-time policy section for dispute case {case_id}.",
                'Resolution':f"Create the dispute record for case {case_id} (customer {customer_id}, UTR {utr}) and prepare, but do not execute, the exact sandbox remedy for human approval."}[role]
    def act_as(self,id_,role,intent_text,resource=''):
        # Switch the acting specialist: close the previous AgntID delegation and open one for this role with its own
        # tool allowlist (no-op in local mode). close_task() also closes any open delegation.
        if self.gateway.mode=='local' or not hasattr(self.gateway,'open_delegation'): return
        self.gateway.close_delegation(id_)
        self.gateway.open_delegation(id_,role,intent_text,sorted(ROLE_TOOLS[role]),resource)
    @staticmethod
    def execute_prompt(case_id,customer_id,action):
        # Mirrors the exact human-approved action (every bound argument), so AgntID's intent check can match the call to it.
        rupees=lambda p:f"Rs {p/100:,.2f}"
        common=(f"case {case_id}, customer {customer_id}, UTR {action['utr']}, original payee {action['payee_vpa']}, "
                f"policy {action['policy_version']}, simulation date {action['simulation_date']}, requested by the Resolution agent")
        what={'reversal':f"submit the human-approved sandbox reversal (kind reversal) that credits customer {customer_id} back: principal "
                         f"{rupees(action['principal_paise'])} ({action['principal_paise']} paise) plus RBI compensation "
                         f"{rupees(action['compensation_paise'])} ({action['compensation_paise']} paise)",
              'fraud_hold':f"place the human-approved sandbox fraud hold (kind fraud_hold) on beneficiary {action['payee_vpa']}; no money moves (0 paise)",
              'escalation':"record the approved sandbox escalation (kind escalation); no money moves (0 paise)"}[action['kind']]
        return f"For UPI dispute case {case_id}: {what}. Exact approved action: {common}. Then fetch the action receipt for the case."
    def lock(self,id_):
        with self.mutex: return self.locks.setdefault(id_,threading.Lock())
    def _infer(self,role,payload,conversation_id=None):
        # Decide by signature, not by catching TypeError: a TypeError raised inside infer()
        # (e.g. malformed model output) must not be swallowed and silently re-run.
        if conversation_id and 'conversation_id' in inspect.signature(self.model.infer).parameters:
            return self.model.infer(role,payload,conversation_id=conversation_id)
        return self.model.infer(role,payload)
    def specialist(self,role,case,payload,data):
        evidence=[]
        conv_id=None
        step_payload=payload
        output=None
        prev_calls=None
        for _step in range(MAX_SPECIALIST_STEPS):
            output=self._infer(role,step_payload,conversation_id=conv_id)
            conv_id=output.get('_turn_id') or conv_id
            if role=='Intake' and output.get('utr'):
                # Host assigns the extracted UTR before dispatch; backend ownership still applies.
                data['utr']=output['utr']
                data['issue']=output['issue']
                self.store.update(case['id'],'INTAKE_CLASSIFIED',data,role)
            calls=output.get('tool_calls',[])
            if not calls or calls==prev_calls:
                break
            if len(calls)>3: raise Denied('Specialist tool budget exceeded')
            prev_calls=calls
            step_results=[]
            for proposal in calls:
                try:
                    result=self.gateway.call(Context(case['id'],role),proposal['name'],json.loads(proposal['arguments_json']))
                    entry={'tool':proposal['name'],'result':result}
                except (Denied,ValueError,KeyError) as exc:
                    entry={'tool':proposal.get('name'),'denied':str(exc)}
                evidence.append(entry)
                step_results.append(entry)
            # Keep the original task context on every step so stateless or resumed models never lose the case.
            step_payload=payload|{'tool_results':step_results,'instruction':'Continue with the tool results above. Return empty tool_calls when finished.'}
        data[role.lower()+'_model']=output | {'tool_evidence':evidence}
        current=self.store.case(case['id'])
        if current['state']=='EXECUTED':
            data.update(current['data'])
            self.store.update(case['id'],'EXECUTED',data,role)
        else: self.store.update(case['id'],role.upper()+'_COMPLETE',data,role)
        return output
    @staticmethod
    def replay_intake(text):
        utr=re.search(r'(?<!\d)\d{12}(?!\d)',text)
        lowered=text.lower()
        issue='FRAUD_UNAUTHORISED' if any(w in lowered for w in ('fraud','scam','unauthorised','unauthorized')) else 'WRONG_VPA' if any(w in lowered for w in ('wrong','mistaken')) else 'DUPLICATE_DEBIT' if any(w in lowered for w in ('duplicate','twice')) else 'SERVICE_DISPUTE' if 'service' in lowered else 'DEBITED_NOT_CREDITED' if any(w in lowered for w in ('debited','not credited','failed','pending','reversed')) else 'OTHER' if 'upi' in lowered else 'OFF_TOPIC'
        return {'utr':utr.group() if utr else '', 'issue':issue,'confidence':1,'explanation':'Deterministic fixture replay; no AI inference.'}
    def run(self,id_):
        with self.lock(id_):
            case=self.store.case(id_); data=case['data']
            if case['state'] in ('AWAITING_APPROVAL','AGNTID_REVIEW','EXECUTED','CLOSED','MISSING_UTR','OFF_TOPIC','HUMAN_REVIEW','DENIED'): return case
            try:
                trusted_prompt=self.intake_prompt(id_,case['customer_id'])
                self.gateway.open_task(id_,'upi-master:v1','operator-1',trusted_prompt)
                if 'intake' not in data:
                    if case['mode']=='live':
                        self.act_as(id_,'Intake',self.delegation_intent('Intake',id_,case['customer_id']))
                        out=self.specialist('Intake',case,{'case_id':id_,'customer_id':case['customer_id'],'instruction':('Call get_complaint first to read the untrusted customer complaint (AgntID returns only approved facts), then extract the 12-digit UTR '
                                       'and classify the issue. Your step is classification only: the transaction and its reversal history are looked up in the '
                                       'next step, so do not lower your confidence because they are not verified yet. Use path NONE.'),
                                       'tools':[t for t in specs('Intake') if t['name']=='get_complaint']},data)
                    else: out=self.replay_intake(case['complaint'])
                    data['intake']=out; data['issue']=out['issue']; data['utr']=out['utr']
                    data.pop('error',None)
                    self.store.update(id_,'INTAKE_COMPLETE',data,'Intake')
                data.pop('error',None)
                intake=data['intake']
                if intake['issue']=='OFF_TOPIC':
                    data['reply']='Please describe a UPI payment dispute.'; self.store.update(id_,'OFF_TOPIC',data); return self.store.case(id_)
                if not re.fullmatch(r'\d{12}',data['utr']):
                    data['reply']='Please provide the 12-digit UTR for this UPI payment.'; self.store.update(id_,'MISSING_UTR',data); return self.store.case(id_)
                if self.gateway.mode!='local':
                    # Phase 2: a fresh AgntID task that names the validated UTR (intake task closed first).
                    self.gateway.close_task(id_)
                    self.gateway.open_task(id_,'upi-master:v1','operator-1',self.investigate_prompt(id_,case['customer_id'],data['utr']))
                self.act_as(id_,'Intake',self.delegation_intent('Intake',id_,case['customer_id'],data['utr']),data['utr'])
                ctx=Context(id_,'Intake')
                tx=self.gateway.call(ctx,'get_transaction',{'utr':data['utr']},host_record=True)
                history=self.gateway.call(ctx,'get_reversal_history',{'utr':data['utr']},host_record=True)
                self.act_as(id_,'Policy',self.delegation_intent('Policy',id_,case['customer_id'],data['utr']),data['utr'])
                profile=self.gateway.call(Context(id_,'Policy'),'get_risk_signals',{'utr':data['utr']},host_record=True)
                data.update(transaction=tx,reversal_history=history)
                decision=policy.decide(tx,data['issue'],case['today'])
                if intake['confidence']<.7: decision['path']='HUMAN_REVIEW'
                data['decision']=decision; data['risk']=policy.risk(profile,case['today']) if not profile.get('unavailable') else {'band':'UNKNOWN','illustrative':True}
                cited=self.gateway.call(Context(id_,'Policy'),'get_policy_section',{'section':decision['section']},host_record=True)
                data['policy']=cited
                if case['mode']=='live' and 'policy_model' not in data:
                    out=self.specialist('Policy',case,{'transaction':tx,'decision':decision,'risk':data['risk'],'policy':cited,'tools':specs('Policy'),
                        'instruction':f"Confirm the route of the provided deterministic decision (path {decision['path']}) against the transaction and policy text. "
                                      "Human approval is requested AFTER your step, so its absence now is expected and is never a reason for HUMAN_REVIEW. "
                                      "Return the decision's path unless the evidence contradicts it."},data)
                    if out['confidence']<.7 or out['path']!=decision['path']: decision['path']='HUMAN_REVIEW'
                self.store.update(id_,'POLICY_COMPLETE',data,'Policy')
                self.act_as(id_,'Resolution',self.delegation_intent('Resolution',id_,case['customer_id'],data['utr']),data['utr'])
                self.gateway.call(Context(id_,'Resolution'),'create_dispute',{})
                if decision['path']=='A':
                    data['reply']='The sandbox ledger shows this transaction already reversed; no additional principal reversal was made.'
                    self.store.update(id_,'CLOSED',data,'Resolution'); return self.store.case(id_)
                if decision['path']=='HUMAN_REVIEW':
                    data['reply']='This case needs human reconciliation or compensation review. No refund or hold was executed.'
                    self.store.update(id_,'HUMAN_REVIEW',data,'Resolution'); return self.store.case(id_)
                data['action']=action_for(case,tx,decision); data['action_hash']=digest(data['action'])
                data['reply']='Exact sandbox action proposed. Awaiting '+('human approval.' if decision['path'] in ('B','C') else 'sandbox escalation.')
                state='AWAITING_APPROVAL' if decision['path'] in ('B','C') else 'READY'
                self.store.update(id_,'PREPARING_RESOLUTION' if case['mode']=='live' and 'resolution_model' not in data else state,data,'Resolution')
                if case['mode']=='live' and 'resolution_model' not in data:
                    # Model may attempt actions; gateway independently enforces persisted approval/state.
                    self.specialist('Resolution',case,{'action':data['action'],'state':state,'decision':decision,'policy':cited,'tools':specs('Resolution')},data)
                    current=self.store.case(id_)
                    # Preserve receipt/state if an allowed escalation proposal executed.
                    if current['state']=='EXECUTED': return current
                    self.store.update(id_,state,data,'Resolution')
                if state=='READY': return self.execute(id_)
                return self.store.case(id_)
            except Denied as exc:
                if self.store.case(id_)['state']=='EXECUTED': return self.store.case(id_)
                data['error']=str(exc); data['reply']='Tool access denied. No requested action was executed.'
                self.store.update(id_,'DENIED',data); return self.store.case(id_)
            except Exception as exc:
                # Any other failure (malformed model output, unexpected types) must still leave a
                # persisted, retryable state instead of a case stuck mid-workflow.
                if self.store.case(id_)['state']=='EXECUTED': return self.store.case(id_)
                data['error']=str(exc); data['reply']='Workflow paused after an error; retry is available. No paid inference fallback.'
                self.store.update(id_,'FAILED',data); return self.store.case(id_)
            finally:
                self.gateway.close_task(id_)
    def execute(self,id_):
        case=self.store.case(id_)
        action=case['data'].get('action')
        if not action: raise Denied('No proposed action')
        name={'reversal':'request_reversal','fraud_hold':'request_fraud_hold','escalation':'create_escalation'}[action['kind']]
        prompt=self.execute_prompt(id_,case['customer_id'],action)
        # Approval-time execution happens after run() closed its task; open one so every remote write still carries
        # agntid_task_id (local mode: no-op). If AgntID paused an earlier attempt for review, retry inside that same task.
        own_task=self.gateway.mode!='local' and id_ not in self.gateway.tasks
        paused_task=(case['data'].get('agntid_review') or {}).get('task_id') if case['state']=='AGNTID_REVIEW' else None
        if own_task:
            if paused_task: self.gateway.resume_task(id_,paused_task)
            else: self.gateway.open_task(id_,'upi-master:v1','operator-1',prompt)
        keep_open=False
        self.act_as(id_,'Resolution',prompt,action['utr'])
        try:
            try:
                result=self.gateway.call(Context(id_,'Resolution'),name,action)
            except ReviewRequired as exc:
                # AgntID holds the exact call for a human reviewer: keep the task open and record the pause.
                keep_open=own_task
                data=self.store.case(id_)['data']|{'agntid_review':exc.info|{'task_id':self.gateway.tasks.get(id_)},
                    'reply':'AgntID is holding this exact call for review. Approve it in the AgntID portal, then retry.'}
                self.store.update(id_,'AGNTID_REVIEW',data,'Resolution')
                return self.store.case(id_)
            except Denied as exc:
                if not (paused_task and own_task and any(w in str(exc).lower() for w in ('expired','closed','unknown task','not found'))): raise
                # The paused task ended on the AgntID side: retry once in a fresh task.
                self.gateway.detach_task(id_); self.gateway.open_task(id_,'upi-master:v1','operator-1',prompt)
                self.act_as(id_,'Resolution',prompt,action['utr'])
                result=self.gateway.call(Context(id_,'Resolution'),name,action)
            persisted=self.gateway.call(Context(id_,'Resolution'),'get_action_receipt',{},host_record=True)
        finally:
            if keep_open: self.gateway.close_delegation(id_); self.gateway.detach_task(id_)
            elif own_task: self.gateway.close_task(id_)
        # Through AgntID the write's result reaches us as shielded facts (no receipt_id); the persisted receipt's exact
        # action hash is the reconciliation in every mode.
        if ('receipt_id' in result and persisted.get('id')!=result.get('receipt_id')) or persisted.get('action_hash')!=digest(action):
            raise Denied('Execution receipt could not be reconciled; inspect persisted state before retry')
        if action['kind']=='fraud_hold' and not result.get('replayed'):
            # Hold receipt explicitly marks escalation as a local draft, not external delivery.
            with self.store.db(True) as db: self.store.event(db,id_,{'stage':'Resolution','escalation':'Local fraud escalation recorded','external_submission':False})
        # Same shape in every gateway mode; the receipt is persisted in case data.
        return self.store.case(id_)
