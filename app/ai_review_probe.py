"""Operator-triggered model connectivity probe. No real submissions or credentials in logs."""
import json
import os
from .ai_gateway import select_provider, review_json, NVIDIA_ULTRA_MODEL
from .database import DBSession, AuditLog


def main():
    run_id = os.getenv('NCET_AI_PROBE_RUN_ID', '').strip()
    if not run_id or len(run_id)>80:
        return
    with DBSession() as db:
        if db.query(AuditLog.id).filter(AuditLog.event=='task.ai_provider_probe',
                AuditLog.detail.like(run_id+':%')).first():
            return
        provider = select_provider(db)
    model = provider.model if provider else 'unconfigured'
    status = 'failed'
    reason = 'Model not configured as requested.'
    try:
        if not provider or model != NVIDIA_ULTRA_MODEL:
            raise RuntimeError(reason)
        payload = {'reference': 'Required heading: Academic Report',
                   'submission': 'Academic Report\nSynthetic QA example: three groups of four equal twelve.',
                   'rule': 'Check the arithmetic and required heading.'}
        for index in range(2):
            result = review_json(provider,
                'This is a synthetic connectivity test. Verify the heading and arithmetic. '
                'Return keys result (pass or issue) and evidence (exact submission quote).',
                payload, max_tokens=4096)
            if result.get('result') != 'pass' or 'three groups of four equal twelve' not in str(result.get('evidence','')):
                raise ValueError('Unexpected assessment result')
        status = 'passed'
        reason = 'Two real structured responses validated.'
    except Exception as exc:
        reason = type(exc).__name__
    with DBSession() as db:
        db.add(AuditLog(actor_id=None,event='task.ai_provider_probe',
                        detail=run_id+':'+json.dumps({'model':model,'status':status,'reason':reason})))
        db.commit()
    print('AI REVIEW PROBE',run_id,model,status,reason,flush=True)


if __name__=='__main__':
    main()
