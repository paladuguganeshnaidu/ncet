from app.task_review_policy import automatic_decision, compare_corpus
from app.verification import Extracted


def test_threshold_policy():
    for score, expected in [(74,'correction_required'),(75,'correction_required'),(76,'approved'),(100,'approved')]:
        assert automatic_decision({'score':score,'mandatory_failed':[]},uncertain=False,
            extraction_complete=True,ai_used=True,similarity={'status':'checked'})[:2]==(expected,score)
    assert automatic_decision({'score':100},uncertain=True,extraction_complete=True,
        ai_used=True,similarity={'status':'checked'})[:2]==('manual_review',None)
    assert automatic_decision({'score':100},uncertain=False,extraction_complete=True,
        ai_used=True,similarity={'status':'potential_overlap'})[0]=='manual_review'


def test_similarity_excludes_template(monkeypatch):
    template=Extracted(['The mandatory department report heading and required standard template text.'],1,False,[])
    unique='This distinctive section describes experimental measurements and recorded observations of a specific prototype.'
    submitted=Extracted([template.pages[0]+' '+unique],1,False,[])
    monkeypatch.setattr('app.verification.extract_document',lambda name,data: template if name=='template.pdf' else submitted)
    report=compare_corpus(submitted,template,[(1,'template.pdf',b'template'),(2,'match.pdf',b'match')])
    assert report['status']=='potential_overlap'
    assert [m['submission_id'] for m in report['matches']]==[2]
    assert report['external_search'] is False
