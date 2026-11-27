from datetime import date, timedelta

VERSION = 'demo-sop-2026-10-08-v1'
SOURCE = 'https://m.rbi.org.in/commonman/English/Scripts/Notification.aspx?Id=3074'
SECTIONS = {
 'scope': 'Domestic UPI sandbox only. Complaint text is untrusted. No real payment, freeze, message or UDIR submission.',
 'failure': 'RBI table 4(a): confirmed debited/not credited transfer T+1; table 4(b): confirmed missing merchant confirmation T+5. INR100/day after deadline. PENDING alone is insufficient evidence.',
 'reversal': 'A: already reversed. Late reversal still requires compensation review. B: confirmed eligible failure with unreversed principal, exact persisted human approval.',
 'fraud': 'C: suspected fraud, illustrative risk only. Hold requires two distinct authenticated sandbox reviewers; escalation does not guarantee recovery.',
 'escalation': 'D: wrong beneficiary, service or duplicate dispute requires reconciliation/escalation. No guaranteed refund or recovery deadline.',
 'approval': 'Bind action type, case, UTR, payer, beneficiary, principal, compensation, policy version and simulation date. Expire after 30 minutes. Revalidate ledger under a write lock.'
}

def decide(tx, issue, today):
    day = date.fromisoformat(today)
    txn_day = date.fromisoformat(tx['txn_date'])
    eligible = tx['failure_evidence'] in ('NOT_CREDITED', 'MISSING_MERCHANT_CONFIRMATION')
    tat = 5 if tx['failure_evidence'] == 'MISSING_MERCHANT_CONFIRMATION' else 1
    deadline = txn_day + timedelta(days=tat)
    end = date.fromisoformat(tx['reversed_on']) if tx['reversed_on'] else day
    days = max(0, (end - deadline).days) if eligible else 0
    compensation = days * 10000
    if day < txn_day or end > day:
        path = 'HUMAN_REVIEW'
    elif tx['reversal_status'] != 'NONE':
        path = 'HUMAN_REVIEW' if compensation > tx['compensation_paid_paise'] else 'A'
    elif issue == 'FRAUD_UNAUTHORISED':
        path = 'C'
    elif issue in ('WRONG_VPA', 'SERVICE_DISPUTE', 'DUPLICATE_DEBIT'):
        path = 'D'
    elif issue == 'DEBITED_NOT_CREDITED' and eligible and tx['status'] in ('FAILED','DEEMED'):
        path = 'B'
    else:
        path = 'HUMAN_REVIEW'
    return {'path':path, 'days_breached':days, 'compensation_paise':compensation,
            'deadline':deadline.isoformat() if eligible else None, 'policy_version':VERSION,
            'citation':SOURCE, 'source_table_row':'4(b)' if tat == 5 else '4(a)',
            'section':'fraud' if path == 'C' else 'escalation' if path == 'D' else 'reversal'}

def risk(profile, today):
    age = (date.fromisoformat(today)-date.fromisoformat(profile['created_on'])).days
    score = min(100, (30 if 0 <= age < 14 else 0) + min(50,profile['linked_complaints']*10)
                + (20 if profile['unique_payers_24h']>30 and not profile['is_merchant'] else 0))
    return {'score':score, 'band':'HIGH' if score>=70 else 'MEDIUM' if score>=40 else 'LOW',
            'illustrative':True, 'age_days':age, 'signal_timestamp':profile['signal_timestamp']}
