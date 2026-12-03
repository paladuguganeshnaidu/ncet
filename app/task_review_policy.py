"""Task review policy. Similarity is an investigation signal, not proof of plagiarism."""
from __future__ import annotations

from .document_intelligence import _shingles, word_count, MAX_COMPARISON_TOKENS

THRESHOLD = 75
MATCH_ALERT_PERCENT = 30
MAX_CORPUS_DOCUMENTS = 20
MAX_CORPUS_BYTES = 12 * 1024 * 1024


def compare_corpus(submitted, reference, candidates):
    """Bounded same-department comparison against other faculty's prior submissions.
    Exclude supplied template passages; do not send other faculty PDFs to the LLM.
    """
    from .verification import extract_document
    text = '\n'.join(submitted.pages)
    template = _shingles('\n'.join(reference.pages)) if reference else set()
    target = _shingles(text) - template
    report = {'scope': 'same_department_prior_submissions', 'external_search': False,
              'status': 'limited', 'compared_documents': 0, 'matches': [],
              'threshold_percent': MATCH_ALERT_PERCENT, 'max_documents': MAX_CORPUS_DOCUMENTS,
              'max_words_per_document': MAX_COMPARISON_TOKENS,
              'note': 'Similarity is not proof of plagiarism; references, quotations and common phrasing may be legitimate. External sources are not searched.'}
    if submitted.needs_ocr_review or len(target) < 5:
        report['reason'] = 'Insufficient non-template text for comparison.'
        return report
    used = 0
    skipped = False
    report['target_truncated'] = word_count(text) > MAX_COMPARISON_TOKENS
    for candidate_id, filename, content in candidates:
        if used + len(content) > MAX_CORPUS_BYTES:
            skipped = True
            break
        used += len(content)
        try:
            other = extract_document(filename, content)
        except Exception:
            skipped = True
            continue
        if other.needs_ocr_review:
            skipped = True
            continue
        other_text = '\n'.join(other.pages)
        if word_count(other_text) > MAX_COMPARISON_TOKENS:
            skipped = True
        other_words = _shingles(other_text) - template
        if not other_words:
            continue
        report['compared_documents'] += 1
        overlap = round(100 * len(target & other_words) / len(target), 1)
        if overlap >= MATCH_ALERT_PERCENT:
            report['matches'].append({'submission_id': candidate_id, 'overlap_percent': overlap})
    report['matches'].sort(key=lambda m: m['overlap_percent'], reverse=True)
    report['status'] = ('potential_overlap' if report['matches'] else
                        'checked_limited' if report['compared_documents'] and
                        (skipped or report['target_truncated'] or len(candidates) >= MAX_CORPUS_DOCUMENTS) else
                        'checked' if report['compared_documents'] else 'limited')
    return report


def automatic_decision(rubric, *, uncertain, extraction_complete, ai_used, similarity):
    """A missing/uncertain result never becomes a numeric grade or misconduct finding."""
    if not ai_used or uncertain or not extraction_complete or rubric.get('score') is None:
        return 'manual_review', None, 'Assessment incomplete or uncertain.'
    score = rubric['score']
    if similarity.get('status') == 'potential_overlap':
        return 'manual_review', score, 'Potential source overlap needs independent review; no plagiarism finding.'
    # Mandatory requirements are non-compensable; 75 is the explicit boundary.
    if rubric.get('mandatory_failed'):
        return 'correction_required', score, 'One or more mandatory HOD requirements were not met.'
    if score > THRESHOLD:
        return 'approved', score, 'Verified checklist score above 75%; automatically approved.'
    return 'correction_required', score, 'Verified checklist score at or below 75%; correction required.'
